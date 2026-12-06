"""Chat, quiz and history checks. Run:  python -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as nova  # noqa: E402
import chat_store  # noqa: E402
import content  # noqa: E402


class ChatTests(unittest.TestCase):
    def setUp(self):
        nova.app.config["TESTING"] = True
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = nova.app.config["CHAT_DATABASE"]
        with patch.dict(os.environ, {"CHAT_DATABASE": os.path.join(self.temp.name, "test.sqlite3")}):
            chat_store.init_store(nova.app)
        self.client = nova.app.test_client()
        # No network in tests: Gemini is "down", and quizzes always pick the first question.
        self.patches = [patch("ai.answer", return_value=None),
                        patch("ai.flashcards", return_value=None),
                        patch("app.random.choice", side_effect=lambda seq: seq[0])]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        nova.app.config["CHAT_DATABASE"] = self.old_db
        self.temp.cleanup()

    def send(self, message, conversation_id=None, **extra):
        response = self.client.post("/api/chat", json={"message": message, "conversation_id": conversation_id, **extra})
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def first_answer(self, topic):
        return next(t for t in content.TOPICS if t["name"] == topic)["quiz"][0]["answer"]

    # --- pages -------------------------------------------------------------
    def test_pages_load(self):
        for url in ("/", "/chat", "/code"):
            self.assertEqual(self.client.get(url).status_code, 200)

    # --- landing page ------------------------------------------------------
    def test_landing_numbers_are_real(self):
        html = self.client.get("/").get_data(as_text=True)
        questions = sum(len(t["quiz"]) for t in content.TOPICS)
        self.assertIn(f'data-count="{questions}"', html)
        self.assertIn(f'data-count="{len(content.TOPICS)}"', html)
        self.assertIn(content.LANDING["cta"], html)
        self.assertIn(content.TOPICS[-1]["name"] + " come with", html)     # {topics} filled into the FAQ
        self.assertNotIn("{", nova.landing_text()["features"][-1]["text"])

    def test_try_question_never_leaks_the_answer_first(self):
        q = self.client.get("/api/try?topic=SQL").get_json()
        self.assertEqual(q["topic"], "SQL")
        self.assertEqual(set(q), {"topic", "question", "options"})
        first = next(t for t in content.TOPICS if t["name"] == "SQL")["quiz"][0]
        self.assertEqual(q["question"], first["question"])
        result = self.client.post("/api/try", json={"choice": first["answer"]}).get_json()
        self.assertTrue(result["right"])
        self.assertEqual(result["why"], first["why"])
        # one answer per question served: no looking up answers afterwards
        self.assertEqual(self.client.post("/api/try", json={"choice": "A"}).status_code, 400)

    def test_try_question_rejects_bad_input(self):
        self.client.get("/api/try?topic=Nope")              # unknown topic -> any topic
        self.assertEqual(self.client.post("/api/try", json={"choice": "Z"}).status_code, 400)

    def test_code_field_page(self):
        html = self.client.get("/code").get_data(as_text=True)
        self.assertIn(content.CODE_FIELD["name"], html)
        for lang in content.CODE_FIELD["languages"]:
            self.assertIn(f'data-lang="{lang["id"]}"', html)
        self.assertIn('sandbox="allow-scripts allow-modals"', html)   # HTML preview can't touch the app
        self.assertIn('href="/code"', self.client.get("/chat").get_data(as_text=True))

    def test_code_field_is_cross_origin_isolated_for_live_input(self):
        response = self.client.get("/code")
        self.assertEqual(response.headers["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertEqual(response.headers["Cross-Origin-Embedder-Policy"], "credentialless")
        self.assertNotIn("Cross-Origin-Embedder-Policy", self.client.get("/chat").headers)

    # --- Code Field: Nova code buddy + live check (AI is always faked here) ----
    def test_code_buddy_answers_about_the_code(self):
        with patch("ai.gemini_ready", return_value=True), \
                patch("ai.code_answer", return_value="Line 2 needs a colon.") as fake:
            data = self.client.post("/api/code/assist", json={
                "language": "python", "question": "Why does it fail?", "code": "x = 1\nif x\n    print(x)",
                "output": "SyntaxError", "problems": ["Line 2: missing colon"], "history": [["user", "hi"]],
            }).get_json()
        self.assertEqual(data["reply"], "Line 2 needs a colon.")
        kwargs = fake.call_args.kwargs
        self.assertIn("2 | if x", kwargs["context"])                  # code is sent with line numbers
        self.assertIn("SyntaxError", kwargs["context"])
        self.assertIn("Python", kwargs["rules"])
        self.assertIn("Only help with THIS code", kwargs["rules"])

    def test_code_buddy_without_ai_says_so(self):
        with patch("ai.gemini_ready", return_value=False):
            data = self.client.post("/api/code/assist", json={"language": "python", "question": "hi"}).get_json()
        self.assertEqual(data["reply"], content.CODE_BUDDY["offline"])
        self.assertTrue(data["offline"])

    def test_code_buddy_rejects_unknown_language(self):
        self.assertEqual(self.client.post("/api/code/assist", json={"language": "cobol", "question": "hi"}).status_code, 400)

    def test_live_check_returns_problems_and_caches_them(self):
        nova._check_cache.clear()
        nova._check_last.clear()
        found = [{"line": 2, "message": "Missing colon", "fix": "if x:"}]
        with patch("ai.gemini_ready", return_value=True), patch("ai.code_check", return_value=found) as fake:
            body = {"language": "python", "code": "x = 1\nif x\n    print(x)", "cursor_line": 3}
            first = self.client.post("/api/code/check", json=body).get_json()
            again = self.client.post("/api/code/check", json=body).get_json()      # same code: no second AI call
        self.assertEqual(first["problems"], found)
        self.assertEqual(again["problems"], found)
        self.assertEqual(fake.call_count, 1)
        self.assertEqual(fake.call_args.kwargs["cursor_line"], 3)

    def test_live_check_is_rate_limited(self):
        nova._check_cache.clear()
        nova._check_last.clear()
        with patch("ai.gemini_ready", return_value=True), patch("ai.code_check", return_value=[]) as fake:
            self.client.post("/api/code/check", json={"language": "python", "code": "a = 1"})
            busy = self.client.post("/api/code/check", json={"language": "python", "code": "a = 2"}).get_json()
        self.assertTrue(busy["busy"])
        self.assertEqual(fake.call_count, 1)

    def test_live_check_without_ai_is_off(self):
        with patch("ai.gemini_ready", return_value=False):
            data = self.client.post("/api/code/check", json={"language": "python", "code": "print(1)"}).get_json()
        self.assertEqual(data, {"problems": [], "ai": False})

    def test_code_check_cleans_up_the_ai_reply(self):
        import ai
        raw = '```json\n[{"line": 2, "message": "Missing colon", "fix": "if x:"}, {"line": 99, "message": "x"}, {"oops": 1}]\n```'
        with patch("ai._generate", return_value=raw):
            problems = ai.code_check("x = 1\nif x\n    print(x)", rules="r", cursor_line=1)
        self.assertEqual(problems, [{"line": 2, "message": "Missing colon", "fix": "if x:"}])   # bad lines dropped

    def test_code_page_has_the_buddy(self):
        html = self.client.get("/code").get_data(as_text=True)
        for marker in ('id="buddy"', 'id="buddyPanel"', 'id="checkPill"', 'buddy-mask watch', 'id="marks"'):
            self.assertIn(marker, html)

    def test_static_urls_carry_a_version(self):
        html = self.client.get("/code").get_data(as_text=True)
        self.assertRegex(html, r'/static/js/code\.js\?v=\d+')

    def test_chat_page_has_topic_rail_with_an_icon_per_topic(self):
        html = self.client.get("/chat").get_data(as_text=True)
        self.assertIn('id="topicRail"', html)
        for topic in content.TOPICS:
            self.assertIn(f'data-value="{topic["name"]}"', html)
        self.assertEqual(html.count('class="rail-icon"'), len(content.TOPICS) + 1)
        self.assertNotIn('class="mono"', html)          # every built-in topic has a drawn icon

    # --- quiz --------------------------------------------------------------
    def test_quiz_matches_each_topic(self):
        for topic in content.TOPICS:
            with self.subTest(topic=topic["name"]):
                reply = self.send(f"give me a {topic['name']} quiz")["reply"]
                self.assertTrue(reply.startswith(f"**{topic['name']} quiz**"), reply)

    def test_java_and_javascript_are_different(self):
        self.assertIn("**Java quiz**", self.send("java quiz")["reply"])
        self.assertIn("**JavaScript quiz**", self.send("javascript quiz")["reply"])

    def test_quiz_uses_selected_topic_when_message_has_none(self):
        self.assertIn("**SQL quiz**", self.send("quiz me", subject="SQL")["reply"])

    def test_unknown_quiz_topic_asks_which_topic(self):
        self.assertEqual(self.send("give me a physics quiz")["reply"], content.QUIZ_TOPIC_PROMPT)

    def test_right_and_wrong_answers(self):
        cid = self.send("python quiz")["conversation_id"]
        self.assertIn("Correct!", self.send(self.first_answer("Python"), cid)["reply"])
        cid = self.send("python quiz")["conversation_id"]
        self.assertIn("Not quite.", self.send("A", cid)["reply"])

    def test_answer_offers_next_steps_and_next_quiz_differs(self):
        cid = self.send("python quiz")["conversation_id"]
        result = self.send("B", cid)
        self.assertIn("Another Python quiz", result["followups"])
        second = self.send("Another Python quiz", cid)["reply"]
        self.assertNotIn(content.TOPICS[0]["quiz"][0]["question"], second)

    def test_quiz_state_is_separate_per_conversation(self):
        python = self.send("python quiz")["conversation_id"]
        html = self.send("html quiz")["conversation_id"]
        self.assertIn("Correct!", self.send(self.first_answer("Python"), python)["reply"])
        self.assertIn("Correct!", self.send(self.first_answer("HTML"), html)["reply"])

    def test_new_conversation_does_not_inherit_quiz(self):
        self.send("python quiz")
        self.assertNotIn("Correct!", self.send("B")["reply"])

    # --- answers -----------------------------------------------------------
    def test_offline_notes_when_ai_is_down(self):
        self.assertIn("high-level", self.send("What is Python?")["reply"])

    def test_unknown_topic_offline(self):
        self.assertEqual(self.send("Explain photosynthesis")["reply"], content.UNKNOWN_REPLY)

    def test_greeting_and_study_plan(self):
        self.assertEqual(self.send("hello nova")["reply"], content.GREETING)
        self.assertEqual(self.send("make me a study plan")["reply"], content.STUDY_PLAN)

    def test_ai_answer_gets_history(self):
        with patch("ai.answer", return_value="AI reply") as fake:
            cid = self.send("What is SQL?")["conversation_id"]
            self.assertEqual(self.send("And joins?", cid)["reply"], "AI reply")
        history = fake.call_args.kwargs["history"]
        self.assertEqual(history, [("user", "What is SQL?"), ("assistant", "AI reply")])

    def test_ai_gets_prompt_sheet(self):
        with patch("ai.answer", return_value="Hey friend!") as fake:
            self.assertEqual(self.send("hey", subject="SQL", level="Advanced")["reply"], "Hey friend!")
        rules = fake.call_args.kwargs["rules"]
        self.assertIn("You are Nova", rules)
        self.assertIn("Student level: Advanced. Topic picked: SQL.", rules)
        self.assertIn("Mistake Bank", rules)
        self.assertNotIn("{", rules)

    # --- attachments (AI always faked) --------------------------------------
    PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

    def test_attached_code_and_picture_reach_the_ai(self):
        with patch("ai.answer", return_value="Line 2 is missing a colon.") as fake:
            data = self.send("Why does this fail?", attachments=[
                {"name": "main.py", "text": "x = 1\nif x\n    print(x)"},
                {"name": "error.png", "type": "image/png", "data": self.PNG},
            ])
        self.assertEqual(data["reply"], "Line 2 is missing a colon.")
        kwargs = fake.call_args.kwargs
        self.assertEqual(kwargs["texts"], [{"name": "main.py", "text": "x = 1\nif x\n    print(x)"}])
        self.assertEqual(kwargs["media"][0]["mime"], "image/png")
        self.assertTrue(kwargs["media"][0]["data"].startswith(b"\x89PNG"))
        # the saved message remembers what was attached
        saved = self.client.get(f"/api/conversations/{data['conversation_id']}").get_json()["messages"][0]["content"]
        self.assertTrue(saved.endswith(content.ATTACH["stored"].format(names="main.py, error.png")))

    def test_follow_up_questions_still_see_the_code(self):
        with patch("ai.answer", return_value="ok"):
            cid = self.send("", attachments=[{"name": "Main.java", "text": "class Main {}"}])["conversation_id"]
        with patch("ai.answer", return_value="It defines a class.") as fake:
            self.send("What does line 1 do?", cid)
        self.assertEqual(fake.call_args.kwargs["texts"], [{"name": "Main.java", "text": "class Main {}"}])

    def test_attachment_without_ai_says_what_arrived(self):
        data = self.send("", attachments=[{"name": "notes.txt", "text": "a\nb\nc"}])   # ai.answer is None here
        self.assertIn("notes.txt (3 lines)", data["reply"])
        self.assertEqual(data["reply"], content.ATTACH["offline"].format(files="notes.txt (3 lines)"))

    def test_bad_attachments_are_refused(self):
        bad = [
            [{"name": "virus.exe", "text": "MZ"}],                                         # not a code / text type
            [{"name": "fake.png", "type": "image/png", "data": "aGVsbG8="}],               # not really a PNG
            [{"name": "big.py", "text": "x" * (content.ATTACH["max_text_kb"] * 1024 + 1)}],
            [{"name": f"f{i}.py", "text": "x"} for i in range(content.ATTACH["max_files"] + 1)],
        ]
        for attachments in bad:
            response = self.client.post("/api/chat", json={"message": "hi", "attachments": attachments})
            self.assertEqual(response.status_code, 400, attachments[0]["name"])

    def test_old_databases_get_the_files_column(self):
        import sqlite3
        path = os.path.join(self.temp.name, "old.sqlite3")
        db = sqlite3.connect(path)
        db.executescript("CREATE TABLE conversations (id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,"
                         " subject TEXT NOT NULL, level TEXT NOT NULL, quiz TEXT, updated_at TEXT);"
                         "CREATE TABLE messages (id INTEGER PRIMARY KEY, conversation_id TEXT, role TEXT, content TEXT);")
        db.close()
        with patch.dict(os.environ, {"CHAT_DATABASE": path}):
            chat_store.init_store(nova.app)
        db = sqlite3.connect(path)
        columns = {row[1] for row in db.execute("PRAGMA table_info(conversations)")}
        db.close()
        self.assertIn("files", columns)
        with patch.dict(os.environ, {"CHAT_DATABASE": os.path.join(self.temp.name, "test.sqlite3")}):
            chat_store.init_store(nova.app)

    def test_guardian_riddle(self):
        self.assertEqual(self.send("Who guards the stars?")["reply"], content.EASTER_EGG["chat_reply"])

    def test_empty_message_rejected(self):
        self.assertEqual(self.client.post("/api/chat", json={"message": "  "}).status_code, 400)

    # --- history -----------------------------------------------------------
    def test_saved_chat_can_be_loaded_continued_and_deleted(self):
        cid = self.send("python quiz")["conversation_id"]
        loaded = self.client.get(f"/api/conversations/{cid}").get_json()
        self.assertEqual([m["role"] for m in loaded["messages"]], ["user", "assistant"])
        self.send("B", cid)
        self.assertEqual(len(self.client.get(f"/api/conversations/{cid}").get_json()["messages"]), 4)
        self.assertEqual(self.client.get("/api/conversations").get_json()["conversations"][0]["id"], cid)
        self.client.delete(f"/api/conversations/{cid}")
        self.assertEqual(self.client.get(f"/api/conversations/{cid}").status_code, 404)

    def test_other_browser_cannot_read_or_append(self):
        cid = self.send("hello")["conversation_id"]
        stranger = nova.app.test_client()
        self.assertEqual(stranger.get("/api/conversations").get_json()["conversations"], [])
        self.assertEqual(stranger.get(f"/api/conversations/{cid}").status_code, 404)
        self.assertEqual(stranger.post("/api/chat", json={"message": "hi", "conversation_id": cid}).status_code, 404)

    def test_expired_chat_is_deleted(self):
        old = self.send("python quiz")["conversation_id"]
        fresh = self.send("hello")["conversation_id"]
        with nova.app.app_context(), chat_store.connect() as db:
            db.execute("UPDATE conversations SET updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now','-6 hours') WHERE id=?", (old,))
        listed = self.client.get("/api/conversations").get_json()["conversations"]
        self.assertEqual([row["id"] for row in listed], [fresh])

    # --- flashcards --------------------------------------------------------
    def test_offline_flashcards_for_known_topic(self):
        cards = self.client.post("/api/flashcards", json={"topic": "SQL"}).get_json()["cards"]
        self.assertEqual(cards, next(t for t in content.TOPICS if t["name"] == "SQL")["flashcards"])

    def test_flashcards_unknown_topic_offline(self):
        self.assertEqual(self.client.post("/api/flashcards", json={"topic": "Biology"}).status_code, 404)

    def test_flashcards_use_ai_when_available(self):
        with patch("ai.flashcards", return_value=[{"front": "Q", "back": "A"}]):
            cards = self.client.post("/api/flashcards", json={"topic": "Biology"}).get_json()["cards"]
        self.assertEqual(cards, [{"front": "Q", "back": "A"}])


if __name__ == "__main__":
    unittest.main()
