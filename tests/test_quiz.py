import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import quiz as quiz_mod  # noqa: E402
from bot import Bot, State  # noqa: E402


class FakeClient:
    def __init__(self):
        self.calls = []
        self.poll_no = 0

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "sendPoll":
            self.poll_no += 1
            return {"poll": {"id": f"poll-{self.poll_no}"}}
        return True


class QuizTest(unittest.TestCase):
    def make_bot(self, now=1_800_000_000.0):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = FakeClient()
        bot = Bot(client, State(), Path(tmp.name) / "state.json",
                  owner_id=111, now=lambda: now)
        return bot, client

    def test_questions_valid(self):
        self.assertEqual(len(quiz_mod.QUESTIONS), 10)
        for question, options, correct, explanation in quiz_mod.QUESTIONS:
            self.assertLessEqual(len(question), 300)
            self.assertEqual(len(options), 4)
            self.assertTrue(all(len(o) <= 100 for o in options))
            self.assertTrue(0 <= correct < len(options))
            self.assertLessEqual(len(explanation), 200)

    def test_start_posts_intro_and_10_nonanonymous_quiz_polls(self):
        bot, client = self.make_bot()
        result = bot.start_quiz()
        self.assertIn("Quiz gestartet", result)
        polls = [c for c in client.calls if c[0] == "sendPoll"]
        self.assertEqual(len(polls), 10)
        for _method, params in polls:
            self.assertFalse(params["is_anonymous"])
            self.assertEqual(params["type"], "quiz")
            self.assertEqual(len(params["correct_option_ids"]), 1)
            # 7 days open
            self.assertEqual(params["close_date"] - 1_800_000_000, 7 * 86400)
        self.assertTrue(bot.state.quiz["active"])
        # Second start is refused while active.
        self.assertIn("läuft schon", bot.start_quiz())

    def test_scoring_and_top20_ranking(self):
        bot, _client = self.make_bot()
        bot.start_quiz()
        polls = bot.state.quiz["polls"]
        # 25 participants; user i answers first (i % 11) correctly.
        for i in range(25):
            user = {"id": 1000 + i, "first_name": f"User{i}",
                    "username": f"user{i}"}
            for poll_id, poll in polls.items():
                correct = poll["index"] < (i % 11)
                chosen = poll["correct"] if correct else (poll["correct"] + 1) % 4
                bot.handle_poll_answer({
                    "poll_id": poll_id, "user": user,
                    "option_ids": [chosen],
                })
        rows = quiz_mod.ranking(bot.state.quiz)
        self.assertEqual(len(rows), 20)
        self.assertEqual(rows[0]["points"], 10)
        self.assertTrue(all(rows[i]["points"] >= rows[i + 1]["points"]
                            for i in range(len(rows) - 1)))
        text = quiz_mod.ranking_text(bot.state.quiz)
        self.assertIn("Teilnehmer: 25", text)
        self.assertIn("🥇", text)

    def test_ranking_posted_after_7_days(self):
        bot, client = self.make_bot()
        bot.start_quiz()
        bot.handle_poll_answer({
            "poll_id": "poll-1",
            "user": {"id": 7, "first_name": "Anna", "username": "anna"},
            "option_ids": [quiz_mod.QUESTIONS[0][2]],
        })
        # Not due yet.
        bot.finish_quiz_if_due()
        self.assertFalse(bot.state.quiz["ranking_posted"])
        # Jump past the deadline.
        bot.now = lambda: 1_800_000_000 + 7 * 86400 + 60
        bot.finish_quiz_if_due()
        # Ranking posted, then the next weekly quiz auto-started (set 1),
        # so state now holds the new active quiz.
        self.assertTrue(bot.state.quiz["active"])
        self.assertEqual(bot.state.features["quiz_set_index"], 1)
        ranking_msgs = [c for c in client.calls
                        if c[0] == "sendMessage"
                        and "Finale Rangliste" in c[1].get("text", "")]
        self.assertEqual(len(ranking_msgs), 1)
        self.assertIn("@anna — 1 Punkte", ranking_msgs[0][1]["text"])
        # Idempotent: no second ranking.
        bot.finish_quiz_if_due()
        ranking_msgs = [c for c in client.calls
                        if c[0] == "sendMessage"
                        and "Finale Rangliste" in c[1].get("text", "")]
        self.assertEqual(len(ranking_msgs), 1)

    def test_start_pins_intro_and_announces_on_channel(self):
        class MsgClient(FakeClient):
            def __init__(self):
                super().__init__()
                self.msg_no = 13444

            def call(self, method, params=None):
                self.calls.append((method, params or {}))
                if method == "sendPoll":
                    self.poll_no += 1
                    return {"poll": {"id": f"poll-{self.poll_no}"}}
                if method == "sendMessage":
                    self.msg_no += 1
                    return {"message_id": self.msg_no}
                return True

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = MsgClient()
        bot = Bot(client, State(), Path(tmp.name) / "state.json",
                  owner_id=111, now=lambda: 1_800_000_000.0)
        bot.start_quiz()
        pins = [c for c in client.calls if c[0] == "pinChatMessage"]
        self.assertEqual(len(pins), 1)
        self.assertEqual(pins[0][1]["message_id"], 13445)
        self.assertTrue(pins[0][1]["disable_notification"])
        channel = [c for c in client.calls
                   if c[0] == "sendMessage"
                   and c[1].get("chat_id") == "@theraviranjankr1"]
        self.assertEqual(len(channel), 1)
        self.assertIn("https://t.me/theraviranjankr2/13445",
                      channel[0][1]["text"])

    def test_only_owner_can_start_via_dm(self):
        bot, client = self.make_bot()
        bot.handle_direct_message({
            "chat": {"id": 999, "type": "private"},
            "from": {"id": 999, "is_bot": False},
            "text": "/startquiz",
        })
        self.assertEqual([c for c in client.calls if c[0] == "sendPoll"], [])
        bot.handle_direct_message({
            "chat": {"id": 111, "type": "private"},
            "from": {"id": 111, "is_bot": False},
            "text": "/startquiz",
        })
        self.assertEqual(
            len([c for c in client.calls if c[0] == "sendPoll"]), 10)


if __name__ == "__main__":
    unittest.main()


class OwnerAfterRestartTest(unittest.TestCase):
    def test_owner_learned_from_persisted_business_connection(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = FakeClient()
        state = State(connections={
            "conn-1": {"owner_id": 111, "can_reply": True, "is_enabled": True},
        })
        # No owner_id passed, as after a restart with empty env.
        bot = Bot(client, state, Path(tmp.name) / "state.json")
        self.assertEqual(bot.owner_id, 111)
        bot.handle_direct_message({
            "chat": {"id": 111, "type": "private"},
            "from": {"id": 111, "is_bot": False},
            "text": "/startquiz",
        })
        self.assertEqual(
            len([c for c in client.calls if c[0] == "sendPoll"]), 10)
