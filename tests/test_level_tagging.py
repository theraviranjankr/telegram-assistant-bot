import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import level_tagging as lt  # noqa: E402
from bot import Bot, State  # noqa: E402

A1_MSG = (
    "Hallo, ich bin Anna. Ich komme aus Indien und ich wohne in Berlin. "
    "Ich lerne Deutsch und das Buch ist gut. Ich habe eine Frage und "
    "ich brauche Hilfe. Danke, das ist sehr gut."
)
B1_MSG = (
    "Ich lerne Deutsch, weil ich in Deutschland studieren möchte. "
    "Gestern habe ich einen Brief geschrieben und ich habe ihn zur "
    "Behörde gebracht. Wenn ich Zeit habe, übe ich mit meinen Freunden, "
    "damit ich besser sprechen kann und die Prüfung bestehe."
)
B2_MSG = (
    "Obwohl die Entscheidung schwierig war, wurde aufgrund der Entwicklung "
    "eine neue Maßnahme durchgeführt. Jedoch wäre es besser, wenn die "
    "Voraussetzungen stärker berücksichtigt würden, weil die Auswirkungen "
    "auf die Gesellschaft erheblich sind und die Verantwortung groß ist."
)


def profile_from(msg, times=8):
    profile = lt.new_profile()
    for _ in range(times):
        lt.update_profile(profile, msg)
    return profile


class EstimatorTest(unittest.TestCase):
    def test_insufficient_evidence_no_tag(self):
        profile = profile_from(B2_MSG, times=2)
        self.assertIsNone(lt.estimate_level(profile))
        self.assertIsNone(lt.decide_auto_tag(profile, None))

    def test_a1_simple_chat(self):
        level, _ = lt.estimate_level(profile_from(A1_MSG))
        self.assertIn(level, ("A1", "A2"))

    def test_b1_subordinate_and_perfect(self):
        level, _ = lt.estimate_level(profile_from(B1_MSG))
        self.assertIn(level, ("B1", "B2"))

    def test_b2_connectors_konjunktiv_passiv(self):
        level, _ = lt.estimate_level(profile_from(B2_MSG))
        self.assertIn(level, ("B2", "C1"))

    def test_english_chat_not_tagged(self):
        msg = ("Hello, I want to learn German and I have a question. "
               "Please help me, I do not understand this word. Thank you.")
        profile = profile_from(msg)
        self.assertIsNone(lt.estimate_level(profile))

    def test_manual_tag_never_overwritten(self):
        profile = profile_from(B1_MSG)
        self.assertIsNone(lt.decide_auto_tag(profile, "Tutor"))
        self.assertIsNone(lt.decide_auto_tag(profile, "B2"))  # self/manual

    def test_opt_out_and_self_source_block_auto(self):
        profile = profile_from(B1_MSG)
        profile["opted_out"] = True
        self.assertIsNone(lt.decide_auto_tag(profile, None))
        profile["opted_out"] = False
        profile["tag_source"] = "self"
        self.assertIsNone(lt.decide_auto_tag(profile, None))


class DeclarationTest(unittest.TestCase):
    def test_self_declaration_variants(self):
        self.assertEqual(lt.parse_self_declaration("Mein Niveau ist B1"), "B1")
        self.assertEqual(lt.parse_self_declaration("ich bin auf A2"), "A2")
        self.assertEqual(lt.parse_self_declaration("I am B2 level"), "B2")
        self.assertEqual(lt.parse_self_declaration("Level: c1"), "C1")
        self.assertIsNone(lt.parse_self_declaration("Ich lerne für B1 Prüfung"))

    def test_opt_out(self):
        self.assertTrue(lt.parse_opt_out("Bitte kein Tag für mich"))
        self.assertTrue(lt.parse_opt_out("no tag please"))
        self.assertFalse(lt.parse_opt_out("Das Tag ist gut"))


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        return True


def group_msg(text, user_id=42, username="theraviranjankr2", tag=None):
    msg = {
        "chat": {"id": -1001, "type": "supergroup", "username": username},
        "from": {"id": user_id, "is_bot": False},
        "text": text,
    }
    if tag:
        msg["sender_tag"] = tag
    return msg


class GroupHandlerTest(unittest.TestCase):
    def make_bot(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        client = FakeClient()
        bot = Bot(client, State(), Path(tmp.name) / "state.json")
        return bot, client

    def test_auto_tag_after_enough_german(self):
        bot, client = self.make_bot()
        for _ in range(8):
            bot.handle_group_message(group_msg(B1_MSG))
        tag_calls = [c for c in client.calls if c[0] == "setChatMemberTag"]
        self.assertEqual(len(tag_calls), 1)
        self.assertTrue(tag_calls[0][1]["tag"].startswith("ca. "))

    def test_self_declaration_tags_immediately(self):
        bot, client = self.make_bot()
        bot.handle_group_message(group_msg("Hallo, mein Niveau ist A2"))
        self.assertEqual(client.calls[-1][0], "setChatMemberTag")
        self.assertEqual(client.calls[-1][1]["tag"], "A2")

    def test_opt_out_removes_tag(self):
        bot, client = self.make_bot()
        bot.handle_group_message(group_msg("Mein Niveau ist B1"))
        bot.handle_group_message(group_msg("Bitte kein Tag", tag="B1"))
        self.assertEqual(client.calls[-1][1]["tag"], "")

    def test_other_group_ignored(self):
        bot, client = self.make_bot()
        for _ in range(8):
            bot.handle_group_message(group_msg(B1_MSG, username="someothergroup"))
        self.assertEqual(client.calls, [])

    def test_no_message_text_stored(self):
        bot, _client = self.make_bot()
        bot.handle_group_message(group_msg(B1_MSG))
        profile = next(iter(bot.state.profiles.values()))
        self.assertNotIn("text", profile)
        self.assertFalse(any(B1_MSG[:20] in str(v) for v in profile.values()))


if __name__ == "__main__":
    unittest.main()
