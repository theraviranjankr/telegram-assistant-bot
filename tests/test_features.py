import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import content as content_mod  # noqa: E402
import quiz as quiz_mod  # noqa: E402
from bot import Bot, State  # noqa: E402

BERLIN = ZoneInfo("Europe/Berlin")


def ts(year, month, day, hour=12, minute=0):
    return datetime.datetime(year, month, day, hour, minute,
                             tzinfo=BERLIN).timestamp()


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

    def messages(self, needle=None):
        out = [c[1].get("text", "") for c in self.calls if c[0] == "sendMessage"]
        return [t for t in out if needle is None or needle in t]


class FeaturesTest(unittest.TestCase):
    def make_bot(self, now, state=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = FakeClient()
        bot = Bot(client, state or State(), Path(tmp.name) / "state.json",
                  owner_id=111, now=lambda: now)
        return bot, client

    def test_content_valid(self):
        self.assertGreaterEqual(len(content_mod.WORDS), 50)
        self.assertGreaterEqual(len(content_mod.GRAMMAR_TIPS), 24)
        for quiz_set in content_mod.QUIZ_SETS:
            self.assertEqual(len(quiz_set), 10)
            for question, options, correct, explanation in quiz_set:
                self.assertLessEqual(len(question) + 8, 300)
                self.assertEqual(len(options), 4)
                self.assertTrue(all(len(o) <= 100 for o in options))
                self.assertTrue(0 <= correct < 4)
                self.assertLessEqual(len(explanation), 200)

    def test_old_state_file_without_features_loads(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "state.json"
        path.write_text(json.dumps({
            "connections": {}, "welcomed": {"business:1": 5},
            "profiles": {}, "offset": 42,
            "quiz": {"active": True, "started_at": 100, "ends_at": 200,
                     "chat_id": "@theraviranjankr2", "polls": {},
                     "participants": {}, "ranking_posted": False},
        }))
        state = State.load(path)
        self.assertTrue(state.quiz["active"])       # current quiz preserved
        self.assertEqual(state.offset, 42)
        self.assertEqual(state.features, {})

    def test_daily_word_starts_next_morning_not_on_deploy_evening(self):
        bot, client = self.make_bot(ts(2026, 12, 28, 21, 5))  # Mon evening
        self.assertFalse(bot.maybe_daily_post())
        self.assertEqual(client.messages("Wort des Tages"), [])
        bot.now = lambda: ts(2026, 12, 29, 8, 59)   # before 09:00
        self.assertFalse(bot.maybe_daily_post())
        bot.now = lambda: ts(2026, 12, 29, 9, 0)
        self.assertTrue(bot.maybe_daily_post())
        posts = client.messages("Wort des Tages")
        self.assertEqual(len(posts), 1)
        self.assertIn("Grammatik-Tipp", posts[0])
        # Only once per day.
        self.assertFalse(bot.maybe_daily_post())
        self.assertEqual(len(client.messages("Wort des Tages")), 1)
        # Next day: a new word.
        bot.now = lambda: ts(2026, 12, 30, 9, 30)
        self.assertTrue(bot.maybe_daily_post())
        self.assertEqual(len(client.messages("Wort des Tages")), 2)

    def test_auto_quiz_after_due_ranking_uses_next_set_and_league(self):
        # Simulate the currently running first quiz (set 0).
        bot, client = self.make_bot(ts(2026, 12, 28, 20, 42))
        bot.start_quiz()
        self.assertEqual(bot.state.features["quiz_set_index"], 0)
        bot.handle_poll_answer({
            "poll_id": "poll-1",
            "user": {"id": 7, "first_name": "Anna", "username": "anna"},
            "option_ids": [quiz_mod.QUESTIONS[0][2]],
        })
        # Jump past the deadline: ranking + league + next quiz (set 1).
        bot.now = lambda: ts(2027, 1, 4, 20, 43)
        bot.finish_quiz_if_due()
        self.assertEqual(len(client.messages("Finale Rangliste")), 1)
        league = client.messages("Monatsliga")
        self.assertEqual(len(league), 1)
        self.assertIn("@anna — 1 Punkte (1 Quiz)", league[0])
        self.assertTrue(bot.state.quiz["active"])          # new quiz running
        self.assertEqual(bot.state.features["quiz_set_index"], 1)
        polls = [c for c in client.calls if c[0] == "sendPoll"]
        self.assertEqual(len(polls), 20)                   # 10 + 10
        self.assertIn("Präposition", polls[10][1]["question"])
        # Idempotent: calling again posts nothing new.
        bot.finish_quiz_if_due()
        self.assertEqual(len(client.messages("Finale Rangliste")), 1)
        self.assertEqual(len([c for c in client.calls if c[0] == "sendPoll"]), 20)

    def test_manual_endquiz_does_not_auto_start(self):
        bot, client = self.make_bot(ts(2026, 12, 28, 20, 42))
        bot.start_quiz()
        bot.handle_direct_message({
            "chat": {"id": 111, "type": "private"},
            "from": {"id": 111, "is_bot": False},
            "text": "/endquiz",
        })
        self.assertFalse(bot.state.quiz["active"])
        self.assertEqual(len([c for c in client.calls if c[0] == "sendPoll"]), 10)

    def test_stats_command_owner_only_and_weekly_monday(self):
        bot, client = self.make_bot(ts(2026, 12, 28, 21, 5))  # Monday evening
        bot.start_quiz()
        bot.state.profiles["-1:7"] = {"tag": "ca. B1"}
        bot.state.welcomed["business:5"] = 1
        bot.handle_direct_message({
            "chat": {"id": 111, "type": "private"},
            "from": {"id": 111, "is_bot": False},
            "text": "/stats",
        })
        stats = client.messages("Statistik")
        self.assertEqual(len(stats), 1)
        self.assertIn("ca. B1: 1", stats[0])
        self.assertIn("1 DM + 0 direkt", stats[0])
        # Weekly stats: initialised on deploy day, sent next Monday 10:00.
        self.assertFalse(bot.maybe_weekly_stats())
        bot.now = lambda: ts(2027, 1, 4, 10, 0)  # next Monday
        self.assertTrue(bot.maybe_weekly_stats())
        self.assertEqual(len(client.messages("Statistik")), 2)
        self.assertFalse(bot.maybe_weekly_stats())  # once per Monday


if __name__ == "__main__":
    unittest.main()


class CongratulationDmTest(unittest.TestCase):
    def test_top3_get_dm_once_and_failure_is_not_fatal(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        class FlakyClient(FakeClient):
            def call(self, method, params=None):
                if method == "sendMessage" and (params or {}).get("chat_id") == 8:
                    self.calls.append((method, params or {}))
                    from bot import TelegramError
                    raise TelegramError("Forbidden: bot can't initiate conversation")
                return super().call(method, params)

        client = FlakyClient()
        bot = Bot(client, State(), Path(tmp.name) / "state.json",
                  owner_id=111, now=lambda: ts(2026, 12, 28, 20, 42))
        bot.start_quiz()
        # Anna 10 correct, Ben 5, Carla 1, Dan 0 (user 8 = Ben, DM fails).
        for user_id, name, correct_count in [(7, "Anna", 10), (8, "Ben", 5),
                                             (9, "Carla", 1), (10, "Dan", 0)]:
            for poll_id, poll in bot.state.quiz["polls"].items():
                chosen = poll["correct"] if poll["index"] < correct_count \
                    else (poll["correct"] + 1) % 4
                bot.handle_poll_answer({
                    "poll_id": poll_id,
                    "user": {"id": user_id, "first_name": name,
                             "username": name.lower()},
                    "option_ids": [chosen],
                })
        bot.now = lambda: ts(2027, 1, 4, 20, 43)
        bot.finish_quiz_if_due()
        dms = [c[1] for c in client.calls
               if c[0] == "sendMessage" and isinstance(c[1].get("chat_id"), int)
               and "Glückwunsch" in c[1].get("text", "")]
        # Top 3 attempted (7, 8, 9); Dan (place 4) gets none.
        self.assertEqual(sorted(d["chat_id"] for d in dms), [7, 8, 9])
        self.assertIn("@anna", dms[0]["text"])
        self.assertIn("Platz 1", dms[0]["text"])
        # Ranking + league + next quiz still happened despite Ben's failure.
        self.assertEqual(len(client.messages("Finale Rangliste")), 1)
        self.assertTrue(bot.state.quiz["active"])
        # No duplicate congratulations on a second call.
        bot.finish_quiz_if_due()
        dms2 = [c for c in client.calls
                if c[0] == "sendMessage" and isinstance(c[1].get("chat_id"), int)
                and "Glückwunsch" in c[1].get("text", "")]
        self.assertEqual(len(dms2), 3)


class QuizTimingTest(unittest.TestCase):
    def test_same_marks_faster_time_wins_and_time_shown(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = FakeClient()
        clock = {"now": ts(2026, 12, 28, 20, 42)}
        bot = Bot(client, State(), Path(tmp.name) / "state.json",
                  owner_id=111, now=lambda: clock["now"])
        bot.start_quiz()
        polls = list(bot.state.quiz["polls"].items())
        # Slow player: all 10 correct over 2 hours.
        # Fast player: all 10 correct over 10 minutes. Same marks.
        for idx, (poll_id, poll) in enumerate(polls):
            clock["now"] = ts(2026, 12, 28, 20, 42) + idx * 800  # ~2h total
            bot.handle_poll_answer({
                "poll_id": poll_id,
                "user": {"id": 21, "first_name": "Slow", "username": "slow"},
                "option_ids": [poll["correct"]],
            })
        for idx, (poll_id, poll) in enumerate(polls):
            clock["now"] = ts(2026, 12, 29, 9, 0) + idx * 66  # ~10 min total
            bot.handle_poll_answer({
                "poll_id": poll_id,
                "user": {"id": 22, "first_name": "Fast", "username": "fast"},
                "option_ids": [poll["correct"]],
            })
        rows = quiz_mod.ranking(bot.state.quiz)
        self.assertEqual([r["username"] for r in rows[:2]], ["fast", "slow"])
        self.assertEqual(rows[0]["points"], rows[1]["points"])
        self.assertLess(rows[0]["duration"], rows[1]["duration"])
        text = quiz_mod.ranking_text(bot.state.quiz)
        self.assertIn("⏱ 9 Min 54 Sek", text)
        self.assertIn("⏱ 2 Std", text)
        self.assertIn("schnellere Zeit", text)

    def test_format_duration(self):
        self.assertEqual(quiz_mod.format_duration(None), "–")
        self.assertEqual(quiz_mod.format_duration(45), "45 Sek")
        self.assertEqual(quiz_mod.format_duration(600), "10 Min")
        self.assertEqual(quiz_mod.format_duration(3720), "1 Std 02 Min")
        self.assertEqual(quiz_mod.format_duration(90000), "1 T 1 Std")

    def test_incomplete_quiz_has_no_completion_time(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = FakeClient()
        clock = {"now": ts(2026, 12, 28, 20, 42)}
        bot = Bot(client, State(), Path(tmp.name) / "state.json",
                  owner_id=111, now=lambda: clock["now"])
        bot.start_quiz()
        polls = list(bot.state.quiz["polls"].items())
        # Partial: 8 correct, answered very fast, then stops.
        for idx, (poll_id, poll) in enumerate(polls[:8]):
            clock["now"] = ts(2026, 12, 28, 20, 42) + idx * 10
            bot.handle_poll_answer({
                "poll_id": poll_id,
                "user": {"id": 31, "first_name": "Partial", "username": "partial"},
                "option_ids": [poll["correct"]],
            })
        # Complete: also 8 points (8 correct, 2 wrong), much slower.
        for idx, (poll_id, poll) in enumerate(polls):
            clock["now"] = ts(2026, 12, 29, 9, 0) + idx * 600
            chosen = poll["correct"] if idx < 8 else (poll["correct"] + 1) % 4
            bot.handle_poll_answer({
                "poll_id": poll_id,
                "user": {"id": 32, "first_name": "Complete", "username": "complete"},
                "option_ids": [chosen],
            })
        rows = quiz_mod.ranking(bot.state.quiz)
        # Same 8 points: the player who finished all 10 ranks first,
        # even though the partial player was faster.
        self.assertEqual([r["username"] for r in rows[:2]],
                         ["complete", "partial"])
        self.assertIsNotNone(rows[0]["duration"])
        self.assertIsNone(rows[1]["duration"])
        text = quiz_mod.ranking_text(bot.state.quiz)
        self.assertIn("@partial — 8 Punkte (8/10 beantwortet) · ⏱ –", text)
