import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bot import Bot, State, detect_language, welcome_text  # noqa: E402


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, method, params=None):
        self.calls.append((method, params or {}))
        if method == "getBusinessConnection":
            return {
                "id": (params or {}).get("business_connection_id"),
                "user": {"id": 111},
                "is_enabled": True,
                "rights": {"can_reply": True},
            }
        return {"ok": True}


def make_bot(tmp, **kw):
    state_path = Path(tmp) / "state.json"
    return Bot(
        client=FakeClient(),
        state=State(),
        state_path=state_path,
        owner_id=111,
        now=lambda: 1_000_000.0,
        **kw,
    )


def business_msg(chat_id=222, sender_id=222, text="Hallo, ich brauche Hilfe", **extra):
    msg = {
        "chat": {"id": chat_id, "type": "private"},
        "from": {"id": sender_id, "is_bot": False},
        "text": text,
        "business_connection_id": "conn-1",
    }
    msg.update(extra)
    return msg


class LanguageTest(unittest.TestCase):
    def test_german(self):
        self.assertEqual(detect_language("Hallo, ich möchte Deutsch lernen"), "de")
        self.assertEqual(detect_language("Übung bitte"), "de")

    def test_english(self):
        self.assertEqual(detect_language("Hello, I need help please"), "en")

    def test_welcome_is_bilingual(self):
        for text in ("Hallo", "Hello"):
            w = welcome_text(text)
            self.assertIn("willkommen", w.lower())
            self.assertIn("welcome", w.lower())
            self.assertIn("Raviranjan", w)


class BusinessMessageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bot = make_bot(self.tmp.name)
        self.bot.handle_business_connection(
            {"id": "conn-1", "user": {"id": 111}, "is_enabled": True,
             "rights": {"can_reply": True}}
        )
        self.bot.client.calls.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def sends(self):
        return [p for m, p in self.bot.client.calls if m == "sendMessage"]

    def test_first_message_gets_one_welcome_with_connection_id(self):
        self.bot.handle_business_message(business_msg())
        sends = self.sends()
        self.assertEqual(len(sends), 1)
        self.assertEqual(sends[0]["business_connection_id"], "conn-1")
        self.assertEqual(sends[0]["chat_id"], 222)

    def test_second_message_stays_silent(self):
        self.bot.handle_business_message(business_msg())
        self.bot.handle_business_message(business_msg(text="Noch eine Frage"))
        self.assertEqual(len(self.sends()), 1)

    def test_own_message_ignored(self):
        self.bot.handle_business_message(business_msg(sender_id=111))
        self.assertEqual(self.sends(), [])

    def test_bot_and_offline_messages_ignored(self):
        self.bot.handle_business_message(
            business_msg(sender_business_bot={"id": 999}))
        self.bot.handle_business_message(business_msg(is_from_offline=True))
        self.assertEqual(self.sends(), [])

    def test_can_reply_off_means_no_send(self):
        self.bot.handle_business_connection(
            {"id": "conn-1", "user": {"id": 111}, "is_enabled": True,
             "rights": {"can_reply": False}}
        )
        self.bot.handle_business_message(business_msg())
        self.assertEqual(self.sends(), [])

    def test_unknown_connection_is_fetched(self):
        self.bot.state.connections.clear()
        self.bot.handle_business_message(business_msg())
        methods = [m for m, _ in self.bot.client.calls]
        self.assertIn("getBusinessConnection", methods)
        self.assertEqual(len(self.sends()), 1)

    def test_state_persists_welcomed(self):
        self.bot.handle_business_message(business_msg())
        loaded = State.load(Path(self.tmp.name) / "state.json")
        self.assertIn("business:222", loaded.welcomed)


class DirectMessageTest(unittest.TestCase):
    def test_start_gets_welcome_without_connection_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            bot = make_bot(tmp)
            bot.handle_direct_message(
                {"chat": {"id": 333, "type": "private"},
                 "from": {"id": 333, "is_bot": False}, "text": "/start"}
            )
            sends = [p for m, p in bot.client.calls if m == "sendMessage"]
            self.assertEqual(len(sends), 1)
            self.assertNotIn("business_connection_id", sends[0])


if __name__ == "__main__":
    unittest.main()
