"""Arena checks: accounts, XP, explain-back, Mistake Bank, daily, duels, exams, leaderboard.
Run:  python -m unittest discover -s tests"""
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as nova  # noqa: E402
import arena  # noqa: E402
import chat_store  # noqa: E402
import content  # noqa: E402
import game  # noqa: E402


class GameRuleTests(unittest.TestCase):
    def test_typed_answers(self):
        q = {"accept": ["order by"]}
        self.assertTrue(game.typed_correct(q, "ORDER BY"))
        self.assertTrue(game.typed_correct(q, "it's `order by`."))
        self.assertFalse(game.typed_correct(q, "group by"))
        self.assertFalse(game.typed_correct({"accept": ["3"]}, "3.5"))
        self.assertTrue(game.typed_correct({"accept": ["<a>"]}, "<a>"))
        self.assertTrue(game.typed_correct({"accept": ["one-to-many"]}, "one to many"))

    def test_xp_rank_grade(self):
        self.assertEqual(game.xp_for(False, 1, 5, False), content.ARENA["xp_wrong"])
        fast, slow = game.xp_for(True, 0, 0, False), game.xp_for(True, 60, 0, False)
        self.assertGreater(fast, slow)
        self.assertGreater(game.xp_for(True, 60, 0, True), slow)          # typed is worth more
        self.assertGreater(game.xp_for(True, 60, 3, False), slow)         # combo bonus
        self.assertEqual(game.rank(0)["name"], content.RANKS[0][1])
        self.assertEqual(game.grade(95), "A+")
        self.assertEqual(game.grade(10), "F")

    def test_mastery_needs_several_good_days(self):
        perfect_one_day = [(True, "2026-01-01")] * 20
        self.assertEqual(game.mastery(perfect_one_day), (100, False))
        three_days = [(True, d) for d in ("2026-01-01", "2026-01-02", "2026-01-03") for _ in range(5)]
        self.assertEqual(game.mastery(three_days), (100, True))

    def test_question_bank_is_big_enough(self):
        for topic in game.TOPIC_NAMES:
            self.assertGreaterEqual(len(game.pool(topic)), 10, topic)
        self.assertEqual(len(set(game.daily_questions("2026-12-05"))), content.ARENA["daily_questions"])
        self.assertEqual(game.daily_questions("2026-12-05"), game.daily_questions("2026-12-05"))
        self.assertEqual(len(set(game.exam_questions())), content.ARENA["exam_questions"])


class ArenaTests(unittest.TestCase):
    def setUp(self):
        nova.app.config["TESTING"] = True
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = nova.app.config["CHAT_DATABASE"]
        with patch.dict(os.environ, {"CHAT_DATABASE": os.path.join(self.temp.name, "t.sqlite3")}):
            chat_store.init_store(nova.app)
        arena.init_db(nova.app)

    def tearDown(self):
        nova.app.config["CHAT_DATABASE"] = self.old_db
        self.temp.cleanup()

    # helpers ---------------------------------------------------------------
    def player(self, name):
        client = nova.app.test_client()
        r = client.post("/api/auth/register", json={"username": name, "password": "secret1"})
        self.assertEqual(r.status_code, 200, r.get_json())
        return client

    def db(self, sql, *args):
        with nova.app.app_context(), arena.connect() as db:
            return db.execute(sql, args).fetchall()

    def question_of(self, ask_id):
        return game.QUESTIONS[self.db("SELECT qid FROM asks WHERE id=?", ask_id)[0]["qid"]]

    def next(self, client, **body):
        r = client.post("/api/arena/next", json=body)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    def answer(self, client, question, right=True):
        q = self.question_of(question["ask_id"])
        if question["typed"]:
            body = {"text": q["accept"][0] if right else "definitely wrong"}
        else:
            body = {"choice": q["answer"] if right else next(c for c in "ABCD" if c != q["answer"])}
        r = client.post("/api/arena/answer", json={"ask_id": question["ask_id"], **body})
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()

    def me(self, client):
        return client.get("/api/me").get_json()

    # accounts --------------------------------------------------------------
    def test_accounts(self):
        alice = self.player("alice")
        self.assertEqual(self.me(alice)["user"]["username"], "alice")
        self.assertEqual(nova.app.test_client().post("/api/auth/register", json={"username": "ALICE", "password": "secret1"}).status_code, 409)
        self.assertEqual(nova.app.test_client().post("/api/auth/register", json={"username": "a", "password": "secret1"}).status_code, 400)
        self.assertEqual(nova.app.test_client().post("/api/auth/register", json={"username": "bob", "password": "123"}).status_code, 400)
        self.assertEqual(nova.app.test_client().post("/api/auth/login", json={"username": "alice", "password": "nope"}).status_code, 401)
        self.assertEqual(nova.app.test_client().post("/api/auth/login", json={"username": "alice", "password": "secret1"}).status_code, 200)
        alice.post("/api/auth/logout")
        self.assertIsNone(self.me(alice)["user"])
        self.assertEqual(alice.post("/api/arena/next", json={"mode": "practice"}).status_code, 401)

    def test_question_never_leaks_answer(self):
        question = self.next(self.player("alice"), mode="practice")["question"]
        self.assertNotIn("answer", question)
        self.assertNotIn("why", question)

    # practice, XP, explain-back -------------------------------------------
    def test_correct_answer_gives_xp_and_badge(self):
        alice = self.player("alice")
        result = self.answer(alice, self.next(alice, mode="practice", topic="SQL")["question"])
        self.assertTrue(result["correct"])
        self.assertGreater(result["xp"], 0)
        self.assertIn("first_correct", [b["id"] for b in result["new_badges"]])
        self.assertEqual(self.me(alice)["user"]["day_streak"], 1)

    def test_xp_never_negative(self):
        alice = self.player("alice")
        result = self.answer(alice, self.next(alice, mode="practice")["question"], right=False)
        self.assertEqual(result["xp"], 0)
        self.assertEqual(result["rank"]["xp"], 0)

    def test_wrong_answer_must_be_fixed_before_moving_on(self):
        alice = self.player("alice")
        question = self.next(alice, mode="practice")["question"]
        result = self.answer(alice, question, right=False)
        self.assertIn("fix", result)
        again = self.next(alice, mode="practice")["question"]
        self.assertEqual(again["ask_id"], question["ask_id"])              # same question comes back
        q = self.question_of(question["ask_id"])
        wrong = next(c for c in "ABCD" if c != q["answer"])
        self.assertFalse(alice.post("/api/arena/fix", json={"ask_id": question["ask_id"], "choice": wrong}).get_json()["ok"])
        self.assertTrue(alice.post("/api/arena/fix", json={"ask_id": question["ask_id"], "choice": q["answer"]}).get_json()["ok"])
        self.assertNotEqual(self.next(alice, mode="practice")["question"]["ask_id"], question["ask_id"])

    def test_recall_is_typed(self):
        alice = self.player("alice")
        question = self.next(alice, mode="recall", topic="Python")["question"]
        self.assertTrue(question["typed"])
        self.assertIsNone(question["options"])
        self.assertTrue(self.answer(alice, question)["correct"])

    # Mistake Bank ----------------------------------------------------------
    def test_mistake_bank_needs_three_spaced_right_answers(self):
        alice = self.player("alice")
        question = self.next(alice, mode="practice")["question"]
        self.answer(alice, question, right=False)
        q = self.question_of(question["ask_id"])
        alice.post("/api/arena/fix", json={"ask_id": question["ask_id"], "choice": q["answer"]})
        self.assertEqual(self.me(alice)["mistakes"], {"due": 1, "total": 1})
        for i in range(content.ARENA["mistake_clear_after"]):
            review = self.next(alice, mode="review")["question"]
            self.assertEqual(self.question_of(review["ask_id"])["id"], q["id"])
            self.assertEqual(review["fixed"]["done"], i)
            result = self.answer(alice, review)
            self.assertTrue(result["correct"])
            self.assertEqual(result["fixed"]["done"], i + 1)
            if i < content.ARENA["mistake_clear_after"] - 1:
                self.assertTrue(self.next(alice, mode="review")["empty"])   # spaced: not due yet
                self.db("UPDATE mistakes SET due_at=0")                       # time passes
        self.assertTrue(result["cleared"])
        self.assertEqual(self.me(alice)["mistakes"]["total"], 0)
        self.assertEqual(self.next(alice, mode="review")["message"], content.ARENA_TEXT["review_empty"])

    # Daily Challenge -------------------------------------------------------
    def test_daily_challenge_same_for_everyone_and_one_attempt(self):
        alice, bob = self.player("alice"), self.player("bob")
        run_a = alice.post("/api/arena/daily").get_json()["run_id"]
        run_b = bob.post("/api/arena/daily").get_json()["run_id"]
        self.assertEqual(alice.post("/api/arena/daily").get_json()["run_id"], run_a)
        first_a = self.question_of(self.next(alice, run_id=run_a)["question"]["ask_id"])
        first_b = self.question_of(self.next(bob, run_id=run_b)["question"]["ask_id"])
        self.assertEqual(first_a["id"], first_b["id"])
        for _ in range(content.ARENA["daily_questions"]):
            result = self.answer(alice, self.next(alice, run_id=run_a)["question"])
        self.assertTrue(result["finished"])
        self.assertIn("daily_perfect", [b["id"] for b in result["new_badges"]])
        summary = self.next(alice, run_id=run_a)["summary"]
        self.assertEqual(summary["correct"], content.ARENA["daily_questions"])
        board = alice.get("/api/leaderboard?period=daily").get_json()
        self.assertEqual(board["rows"][0]["username"], "alice")
        self.assertTrue(board["me"]["me"])

    def test_timed_out_answer_is_wrong(self):
        alice = self.player("alice")
        run = alice.post("/api/arena/daily").get_json()["run_id"]
        question = self.next(alice, run_id=run)["question"]
        self.db("UPDATE asks SET served_at=? WHERE id=?", time.time() - 100, question["ask_id"])
        result = self.answer(alice, question)
        self.assertFalse(result["correct"])
        self.assertTrue(result["timed_out"])

    # Duels -----------------------------------------------------------------
    def play_run(self, client, run_id, right_count):
        total = None
        i = 0
        while True:
            data = self.next(client, run_id=run_id)
            if data.get("finished"):
                return data["summary"]
            total = data["question"]["run"]["total"]
            self.answer(client, data["question"], right=i < right_count)
            i += 1
            self.assertLessEqual(i, total)

    def test_duel_winner_takes_xp(self):
        alice, bob = self.player("alice"), self.player("bob")
        created = alice.post("/api/duels", json={"opponent": "bob", "topic": "SQL"}).get_json()
        self.assertEqual(bob.get("/api/duels").get_json()["duels"][0]["status"], "your_turn")
        joined = bob.post("/api/duels/join", json={"duel_id": created["duel_id"]}).get_json()
        a_summary = self.play_run(alice, created["run_id"], right_count=5)
        self.assertEqual(a_summary["duel"]["status"], "waiting")
        self.assertEqual(bob.get(f"/api/duels/{created['duel_id']}").get_json()["duel"]["them"]["correct"], 5)  # live score
        xp_before = {n: self.db("SELECT xp FROM users WHERE username=?", n)[0]["xp"] for n in ("alice", "bob")}
        b_summary = self.play_run(bob, joined["run_id"], right_count=4)
        self.assertEqual(b_summary["duel"]["status"], "lost")
        self.assertEqual(alice.get(f"/api/duels/{created['duel_id']}").get_json()["duel"]["status"], "won")
        alice_xp = self.db("SELECT xp FROM users WHERE username='alice'")[0]["xp"]
        self.assertEqual(alice_xp, xp_before["alice"] + content.ARENA["duel_stake"])
        self.assertIn("duelist", [b["id"] for b in self.me(alice)["badges"] if b["earned"]])

    def test_duel_by_code_and_privacy(self):
        alice, bob, carol = self.player("alice"), self.player("bob"), self.player("carol")
        open_duel = alice.post("/api/duels", json={}).get_json()
        self.assertEqual(bob.post("/api/duels/join", json={"code": open_duel["code"].lower()}).status_code, 200)
        self.assertEqual(carol.post("/api/duels/join", json={"code": open_duel["code"]}).status_code, 403)
        self.assertEqual(alice.post("/api/duels", json={"opponent": "alice"}).status_code, 400)
        self.assertEqual(alice.post("/api/duels", json={"opponent": "nobody"}).status_code, 404)

    # Exam ------------------------------------------------------------------
    def test_exam_hides_answers_then_reports(self):
        alice = self.player("alice")
        run = alice.post("/api/arena/exam").get_json()["run_id"]
        first = self.next(alice, run_id=run)["question"]
        result = self.answer(alice, first)
        self.assertNotIn("answer", result)
        self.assertNotIn("why", result)
        summary = self.play_run(alice, run, right_count=content.ARENA["exam_questions"])
        self.assertEqual(summary["total"], content.ARENA["exam_questions"])
        self.assertEqual(summary["grade"], "A+")
        self.assertEqual(len(summary["questions"]), content.ARENA["exam_questions"])
        self.assertTrue(summary["topics"])

    def test_exam_deadline_finishes_it(self):
        alice = self.player("alice")
        run = alice.post("/api/arena/exam").get_json()["run_id"]
        self.next(alice, run_id=run)
        self.db("UPDATE runs SET deadline=? WHERE id=?", time.time() - 100, run)
        summary = self.next(alice, run_id=run)["summary"]
        self.assertEqual(summary["correct"], 0)
        self.assertEqual(summary["grade"], "F")

    # Leaderboard and mastery ------------------------------------------------
    def test_weekly_leaderboard_and_topic_filter(self):
        alice, bob = self.player("alice"), self.player("bob")
        for _ in range(3):
            self.answer(alice, self.next(alice, mode="practice", topic="SQL")["question"])
        self.answer(bob, self.next(bob, mode="practice", topic="HTML")["question"])
        board = bob.get("/api/leaderboard?period=week").get_json()
        self.assertEqual([r["username"] for r in board["rows"]], ["alice", "bob"])
        self.assertEqual(board["me"]["place"], 2)
        sql_board = bob.get("/api/leaderboard?period=week&topic=SQL").get_json()
        self.assertEqual([r["username"] for r in sql_board["rows"]], ["alice"])

    def test_mastery_and_nudge(self):
        alice = self.player("alice")
        self.assertIn("haven't practised", self.me(alice)["nudge"]["text"])
        self.answer(alice, self.next(alice, mode="practice", topic="DBMS")["question"], right=False)
        info = self.me(alice)
        self.assertEqual(info["nudge"]["topic"], "DBMS")
        self.assertEqual(next(m for m in info["mastery"] if m["topic"] == "DBMS")["percent"], 0)

    # Easter egg ---------------------------------------------------------------
    def test_secret_badge_is_hidden_until_earned(self):
        alice = self.player("alice")
        badge = next(b for b in self.me(alice)["badges"] if b["id"] == "guardian")
        self.assertEqual(badge["name"], content.EASTER_EGG["secret_name"])
        self.assertFalse(self.me(alice)["guardian"])

    def test_trial_pass_unlocks_guardian(self):
        alice = self.player("alice")
        run = alice.post("/api/arena/trial").get_json()["run_id"]
        self.assertEqual(alice.post("/api/arena/trial").get_json()["run_id"], run)      # resume same day
        summary = self.play_run(alice, run, right_count=content.ARENA["trial_questions"])
        self.assertEqual(summary["correct"], summary["total"])
        info = self.me(alice)
        self.assertTrue(info["guardian"])
        self.assertEqual(next(b for b in info["badges"] if b["id"] == "guardian")["name"], "Guardian")
        self.assertEqual(alice.post("/api/arena/trial").status_code, 409)              # once a day

    def test_trial_ends_on_first_mistake(self):
        alice = self.player("alice")
        run = alice.post("/api/arena/trial").get_json()["run_id"]
        result = self.answer(alice, self.next(alice, run_id=run)["question"], right=False)
        self.assertTrue(result["finished"])
        self.assertFalse(self.me(alice)["guardian"])

    def test_trial_uses_hardest_questions(self):
        hard = game.pool("SQL")[0]
        for uid in (101, 102):                              # two players both missed this one
            self.db("INSERT INTO answers(user_id, qid, topic, mode, correct, seconds, day, created_at) "
                    "VALUES (?, ?, 'SQL', 'practice', 0, 3, '2026-01-01', 0)", uid, hard)
        carol = self.player("carol")
        run = carol.post("/api/arena/trial").get_json()["run_id"]
        qids = __import__("json").loads(self.db("SELECT qids FROM runs WHERE id=?", run)[0]["qids"])
        self.assertIn(hard, qids)
        self.assertEqual(len(set(qids)), content.ARENA["trial_questions"])

    def test_arena_page_loads(self):
        self.assertEqual(nova.app.test_client().get("/arena").status_code, 200)

    def test_arena_page_is_easy_to_follow(self):
        html = nova.app.test_client().get("/arena").get_data(as_text=True)
        for group in content.ARENA_GROUPS:                       # modes are grouped: a chip per group
            self.assertIn(f'data-group="{group["id"]}" title="{group["text"]}">{group["name"]}</button>', html)
        for mode in content.ARENA_MODES:                         # every card names its group and says what it does
            self.assertIn(f'data-mode="{mode["id"]}" data-group="{mode["group"]}"', html)
            self.assertIn(mode["cta"], html)
        self.assertIn('id="ring"', html)                         # the turning wheel of modes
        for panel in content.ARENA_RING["panels"]:               # leaderboard / badges / mastery are cards too
            self.assertIn(f'data-panel="{panel["id"]}"', html)
            self.assertIn(f'id="panel-{panel["id"]}"', html)       # ...that open full screen
        self.assertNotIn('id="nextStep"', html)                  # "Up next" was removed on request
        self.assertIn('id="signOut"', html)                      # sign out is its own button


if __name__ == "__main__":
    unittest.main()
