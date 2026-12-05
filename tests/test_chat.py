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
        for url in ("/", "/chat"):
            self.assertEqual(self.client.get(url).status_code, 200)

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
