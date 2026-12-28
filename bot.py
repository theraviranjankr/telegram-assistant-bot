#!/usr/bin/env python3
"""
RAVI Assistant (@theraviranjan_assistant_bot) — Telegram Secretary Mode backend.

What it does
------------
* Long-polls the Telegram Bot API (no public webhook / domain needed).
* Handles `business_connection` updates (Secretary Mode / Chat Automation)
  and remembers, per connection, whether replying is allowed
  (`rights.can_reply`, with fallback to the older top-level `can_reply`).
* On the first `business_message` from a chat (non-contacts, as configured
  in Telegram Settings > Chat Automation > Only Selected Chats >
  Non-Contacts) it sends ONE bilingual German/English welcome message on
  Raviranjan's behalf via `sendMessage` + `business_connection_id`.
* It does not auto-reply to later messages. Raviranjan answers personally.
* Direct messages to the bot itself (/start) get the same welcome, sent
  as the bot (no business_connection_id).

Security
--------
* The bot token is read ONLY from the TELEGRAM_BOT_TOKEN environment
  variable. It is never hard-coded, never printed, and log lines are
  scrubbed of it. Do not paste the token into chat, code, or git.
* Message text is never stored. State holds only chat IDs, timestamps
  and connection metadata needed to avoid duplicate welcomes.
* State file is written atomically with 0600 permissions where possible.

Stdlib only — no pip install required. Python 3.10+.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import html
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import content as content_mod
import level_tagging
import quiz as quiz_mod

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover
    BERLIN = datetime.timezone.utc

log = logging.getLogger("ravi-assistant-bot")

API_BASE = "https://api.telegram.org"
ALLOWED_UPDATES = ["business_connection", "business_message", "message",
                   "poll_answer"]

# --------------------------------------------------------------------------
# Welcome texts (edit freely — keep both languages)
# --------------------------------------------------------------------------

_COMMUNITIES = """<b>Communities</b>
German Notes A1–B2: https://t.me/theraviranjankr1
Discussion Group: https://t.me/theraviranjankr2
Aufnahmeprüfung: https://t.me/aufnahmeprufung
Copyright: https://t.me/theraviranjankr1/1085"""

_DE = """<b>Hallo und willkommen!</b> 👋
Danke für deine Nachricht — ich bin Raviranjan und antworte persönlich, sobald ich kann. Schreib bitte kurz, wobei du Hilfe brauchst.

Bis dahin: Im Kanal findest du Lernmaterial, Bücher/PDFs rund ums Deutschlernen (nur das Team postet) — such dort zuerst mit Stichwörtern, meist ist es schon da. Nicht gefunden? Poste den vollständigen Titel oder ein Foto in der Gruppe; dort gehören auch Fragen & Diskussionen hin. Viel Erfolg beim Deutschlernen!"""

_EN = """<b>Hello and welcome!</b> 👋
Thanks for your message — I'm Raviranjan and I'll reply personally as soon as I can; please briefly say what you need. Until then: search the channel (team posts only) by keyword for learning material/books/PDFs; if it's not there, post the full title or a photo in the group, where questions & discussion belong. Good luck learning German!"""

WELCOME_DE_FIRST = chr(10).join([_DE, "", "—", "", _EN, "", _COMMUNITIES])
WELCOME_EN_FIRST = chr(10).join([_EN, "", "—", "", _DE, "", _COMMUNITIES])

_GERMAN_HINTS = {
    "hallo", "danke", "ich", "und", "ist", "nicht", "kann", "kannst",
    "bitte", "frage", "deutsch", "lernen", "gruppe", "hilfe", "wie",
    "was", "wo", "wann", "warum", "guten", "morgen", "abend", "tag",
    "möchte", "brauche", "suche", "sprechen", "üben", "prüfung",
}
_ENGLISH_HINTS = {
    "hello", "hi", "thanks", "thank", "please", "help", "question",
    "learn", "learning", "german", "group", "how", "what", "where",
    "when", "why", "want", "need", "can", "you", "speak", "speaking",
}


def detect_language(text: str | None) -> str:
    """Return 'de' or 'en' (default 'de' — the group is German-learning)."""
    if not text:
        return "de"
    lowered = text.lower()
    if re.search(r"[äöüß]", lowered):
        return "de"
    words = set(re.findall(r"[a-zà-ÿ]+", lowered))
    de = len(words & _GERMAN_HINTS)
    en = len(words & _ENGLISH_HINTS)
    if en > de:
        return "en"
    return "de"


def welcome_text(text: str | None) -> str:
    return WELCOME_EN_FIRST if detect_language(text) == "en" else WELCOME_DE_FIRST


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------

@dataclass
class State:
    # connection_id -> {"owner_id": int|None, "can_reply": bool, "is_enabled": bool}
    connections: dict = field(default_factory=dict)
    # "business:<chat_id>" or "direct:<chat_id>" -> unix ts of last welcome
    welcomed: dict = field(default_factory=dict)
    # "<chat_id>:<user_id>" -> aggregate level-tagging profile (no text)
    profiles: dict = field(default_factory=dict)
    quiz: dict = field(default_factory=dict)
    # daily word / auto-quiz rotation / league / stats bookkeeping
    features: dict = field(default_factory=dict)
    offset: int = 0

    @classmethod
    def load(cls, path: Path) -> "State":
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return cls(
                    connections=data.get("connections", {}),
                    welcomed=data.get("welcomed", {}),
                    profiles=data.get("profiles", {}),
                    quiz=data.get("quiz", {}),
                    features=data.get("features", {}),
                    offset=int(data.get("offset", 0)),
                )
            except (ValueError, OSError) as exc:
                log.warning("State file unreadable (%s); starting fresh.", exc)
        return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(
                {
                    "connections": self.connections,
                    "welcomed": self.welcomed,
                    "profiles": self.profiles,
                    "quiz": self.quiz,
                    "features": self.features,
                    "offset": self.offset,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)


# --------------------------------------------------------------------------
# Telegram API client (stdlib urllib)
# --------------------------------------------------------------------------

class TelegramError(RuntimeError):
    pass


class TelegramClient:
    def __init__(self, token: str, timeout: int = 65):
        if not token or ":" not in token:
            raise TelegramError(
                "TELEGRAM_BOT_TOKEN is missing or malformed. "
                "Set it in the environment / .env file (never in chat or code)."
            )
        self._token = token
        self._timeout = timeout

    def _scrub(self, text: str) -> str:
        return text.replace(self._token, "<redacted-token>")

    def call(self, method: str, params: dict | None = None) -> object:
        params = dict(params or {})
        # Bold highlighting via HTML where templates use <b>...</b>.
        if (method == "sendMessage" and "<b>" in str(params.get("text", ""))
                and "parse_mode" not in params):
            params["parse_mode"] = "HTML"
        url = f"{API_BASE}/bot{self._token}/{method}"
        data = urllib.parse.urlencode(
            {
                k: (json.dumps(v) if isinstance(v, (list, dict)) else v)
                for k, v in params.items()
                if v is not None
            }
        ).encode()
        request = urllib.request.Request(url, data=data, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:500]
            raise TelegramError(
                self._scrub(f"{method} failed: HTTP {exc.code} {body}")
            ) from None
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise TelegramError(self._scrub(f"{method} failed: {exc}")) from None
        if not payload.get("ok"):
            raise TelegramError(
                self._scrub(f"{method} failed: {payload.get('description', payload)}")
            )
        return payload.get("result")


# --------------------------------------------------------------------------
# Update handling (pure logic, unit-tested with a fake client)
# --------------------------------------------------------------------------

def _chat_ref(chat_id: object) -> str:
    """Short non-reversible ref for logs (avoid logging raw chat IDs)."""
    return hashlib.sha256(str(chat_id).encode()).hexdigest()[:8]


class Bot:
    def __init__(
        self,
        client,
        state: State,
        state_path: Path,
        cooldown_days: float = 30.0,
        owner_id: int | None = None,
        dry_run: bool = False,
        group_username: str = "theraviranjankr2",
        tagging_enabled: bool = True,
        daily_enabled: bool = True,
        daily_hour: int = 9,
        auto_quiz_enabled: bool = True,
        stats_enabled: bool = True,
        channel_username: str = "theraviranjankr1",
        announce_enabled: bool = True,
        now=time.time,
    ):
        self.client = client
        self.state = state
        self.state_path = state_path
        self.cooldown_seconds = cooldown_days * 86400
        self.owner_id = owner_id
        if self.owner_id is None:
            # Learn owner from the persisted business connection, so
            # owner commands still work after a restart (no new
            # business_connection update arrives then).
            for conn in (state.connections or {}).values():
                if isinstance(conn, dict) and conn.get("owner_id"):
                    self.owner_id = int(conn["owner_id"])
                    break
        self.dry_run = dry_run
        self.group_username = (group_username or "").lstrip("@").lower()
        self.tagging_enabled = tagging_enabled
        self.daily_enabled = daily_enabled
        self.daily_hour = daily_hour
        self.auto_quiz_enabled = auto_quiz_enabled
        self.stats_enabled = stats_enabled
        self.channel_username = (channel_username or "").lstrip("@").lower()
        self.announce_enabled = announce_enabled
        self.now = now

    # -- helpers -----------------------------------------------------------
    def _save(self) -> None:
        self.state.save(self.state_path)

    def _already_welcomed(self, key: str) -> bool:
        last = self.state.welcomed.get(key)
        if last is None:
            return False
        if self.cooldown_seconds <= 0:  # welcome only once, ever
            return True
        return (self.now() - float(last)) < self.cooldown_seconds

    def _send_welcome(self, chat_id, text, business_connection_id=None) -> bool:
        if self.dry_run:
            log.info(
                "[dry-run] would send welcome to chat %s (business=%s)",
                _chat_ref(chat_id),
                bool(business_connection_id),
            )
            return True
        params = {"chat_id": chat_id, "text": welcome_text(text)}
        if business_connection_id:
            params["business_connection_id"] = business_connection_id
        self.client.call("sendMessage", params)
        return True

    # -- update handlers ---------------------------------------------------
    def handle_business_connection(self, conn: dict) -> None:
        conn_id = conn.get("id")
        if not conn_id:
            return
        rights = conn.get("rights") or {}
        can_reply = rights.get("can_reply", conn.get("can_reply", False))
        owner = (conn.get("user") or {}).get("id")
        self.state.connections[conn_id] = {
            "owner_id": owner,
            "can_reply": bool(can_reply),
            "is_enabled": bool(conn.get("is_enabled", True)),
        }
        if owner and self.owner_id is None:
            self.owner_id = int(owner)
        log.info(
            "Business connection updated: enabled=%s can_reply=%s",
            bool(conn.get("is_enabled", True)),
            bool(can_reply),
        )
        self._save()

    def handle_business_message(self, msg: dict) -> None:
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        conn_id = msg.get("business_connection_id")
        sender = msg.get("from") or {}
        sender_id = sender.get("id")

        if chat_id is None or not conn_id:
            return
        # Never react to Raviranjan's own messages, bot-sent messages,
        # or Telegram's own offline/greeting messages.
        if sender.get("is_bot") or msg.get("sender_business_bot"):
            return
        if msg.get("is_from_offline"):
            return
        conn = self.state.connections.get(conn_id, {})
        owner_id = self.owner_id or conn.get("owner_id")
        if owner_id is not None and sender_id == owner_id:
            return
        # Only private chats (Chat Automation scope is private DMs).
        if chat.get("type") not in (None, "private"):
            return
        # Respect the rights Raviranjan granted in Telegram. If we have
        # not seen the connection update yet, ask Telegram for it once.
        if conn_id not in self.state.connections and not self.dry_run:
            try:
                fresh = self.client.call(
                    "getBusinessConnection", {"business_connection_id": conn_id}
                )
                if isinstance(fresh, dict):
                    self.handle_business_connection(fresh)
                    conn = self.state.connections.get(conn_id, {})
            except TelegramError as exc:
                log.warning("getBusinessConnection failed: %s", exc)
        if conn and (not conn.get("is_enabled", True) or not conn.get("can_reply")):
            log.info("Skipping welcome: connection disabled or can_reply off.")
            return

        key = f"business:{chat_id}"
        if self._already_welcomed(key):
            log.info("Already welcomed chat %s; staying silent.", _chat_ref(chat_id))
            return
        try:
            self._send_welcome(chat_id, msg.get("text") or msg.get("caption"), conn_id)
        except TelegramError as exc:
            log.error("Welcome send failed for chat %s: %s", _chat_ref(chat_id), exc)
            return
        self.state.welcomed[key] = self.now()
        self._save()
        log.info("Welcome sent to chat %s.", _chat_ref(chat_id))

    def handle_direct_message(self, msg: dict) -> None:
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        sender = msg.get("from") or {}
        if chat_id is None or sender.get("is_bot"):
            return
        if chat.get("type") not in (None, "private"):
            return
        text = (msg.get("text") or "").strip()
        if text.split()[0].lower() in ("/startquiz", "/quizstatus", "/endquiz", "/stats") \
                if text else False:
            self._handle_quiz_command(chat_id, sender, text.split()[0].lower())
            return
        key = f"direct:{chat_id}"
        # /start always gets the welcome; other first messages too (once
        # per cooldown), so people who open the bot link aren't ignored.
        if not text.startswith("/start") and self._already_welcomed(key):
            return
        try:
            self._send_welcome(chat_id, text)
        except TelegramError as exc:
            log.error("Direct welcome failed for chat %s: %s", _chat_ref(chat_id), exc)
            return
        self.state.welcomed[key] = self.now()
        self._save()
        log.info("Direct welcome sent to chat %s.", _chat_ref(chat_id))


    # -- German-level member tagging (discussion group only) --------------
    def _set_member_tag(self, chat_id, user_id, tag: str) -> bool:
        if self.dry_run:
            log.info("[dry-run] would set tag %r for chat %s", tag, _chat_ref(chat_id))
            return True
        try:
            self.client.call(
                "setChatMemberTag",
                {"chat_id": chat_id, "user_id": user_id, "tag": tag},
            )
            return True
        except TelegramError as exc:
            # Admins/owner cannot be tagged this way, and a missing
            # can_manage_tags right fails too. Log once per profile via
            # the caller's skip flag; never crash the bot over a tag.
            log.warning("setChatMemberTag failed for chat %s: %s",
                        _chat_ref(chat_id), exc)
            return False

    def handle_group_message(self, msg: dict) -> None:
        """Estimate German level from chatting and tag the member.

        Only in the configured discussion group, only aggregate counters
        are stored (never message text). Self-declared level always wins;
        "kein Tag" / "no tag" opts out; manual admin tags are untouched.
        """
        if not self.tagging_enabled:
            return
        chat = msg.get("chat") or {}
        chat_id = chat.get("id")
        sender = msg.get("from") or {}
        sender_id = sender.get("id")
        if chat_id is None or sender_id is None or sender.get("is_bot"):
            return
        if chat.get("type") not in ("group", "supergroup"):
            return
        # Only Raviranjan's discussion group, never any other group the
        # bot might be added to.
        if self.group_username and (chat.get("username") or "").lower() != self.group_username:
            return
        if self.owner_id is not None and sender_id == self.owner_id:
            return
        text = msg.get("text") or msg.get("caption") or ""
        if not text.strip():
            return
        key = f"{chat_id}:{sender_id}"
        profile = self.state.profiles.get(key) or level_tagging.new_profile()
        current_tag = msg.get("sender_tag") or profile.get("tag")

        if level_tagging.parse_opt_out(text):
            profile["opted_out"] = True
            if current_tag and self._set_member_tag(chat_id, sender_id, ""):
                profile["tag"] = None
                profile["tag_source"] = None
            self.state.profiles[key] = profile
            self._save()
            return

        declared = level_tagging.parse_self_declaration(text)
        if declared:
            profile["opted_out"] = False
            if self._set_member_tag(chat_id, sender_id, declared):
                profile["tag"] = declared
                profile["tag_source"] = "self"
                profile["tag_at_words"] = profile.get("de_words", 0)
            else:
                profile["skip"] = True
            self.state.profiles[key] = profile
            self._save()
            log.info("Self-declared level tag set in chat %s.", _chat_ref(chat_id))
            return

        level_tagging.update_profile(profile, text)
        new_tag = level_tagging.decide_auto_tag(profile, current_tag)
        if new_tag:
            if self._set_member_tag(chat_id, sender_id, new_tag):
                profile["tag"] = new_tag
                profile["tag_source"] = "auto"
                profile["tag_at_words"] = profile.get("de_words", 0)
                log.info("Auto level tag %r set in chat %s.",
                         new_tag, _chat_ref(chat_id))
            else:
                profile["skip"] = True
        self.state.profiles[key] = profile
        self._save()


    # -- 10-question grammar quiz (7 days, Top 20 ranking) ----------------
    def _quiz_state(self) -> dict:
        if not self.state.quiz:
            self.state.quiz = quiz_mod.new_quiz_state()
        return self.state.quiz

    def _reply_private(self, chat_id, text: str) -> None:
        if self.dry_run:
            log.info("[dry-run] would reply privately: %s", text[:80])
            return
        try:
            self.client.call("sendMessage", {"chat_id": chat_id, "text": text})
        except TelegramError as exc:
            log.error("Private reply failed: %s", exc)

    def _handle_quiz_command(self, chat_id, sender: dict, command: str) -> None:
        if self.owner_id is None or sender.get("id") != self.owner_id:
            self._reply_private(chat_id, "Nur Raviranjan kann das Quiz steuern.")
            return
        if command == "/stats":
            self._reply_private(chat_id, self.stats_text())
        elif command == "/startquiz":
            self._reply_private(chat_id, self.start_quiz())
        elif command == "/quizstatus":
            state = self._quiz_state()
            total = len(state.get("participants") or {})
            if state.get("active"):
                import datetime
                ends = datetime.datetime.fromtimestamp(
                    state["ends_at"]).strftime("%d.%m.%Y %H:%M")
                self._reply_private(
                    chat_id,
                    f"Quiz läuft bis {ends}. Teilnehmer bisher: {total}.")
            else:
                self._reply_private(
                    chat_id,
                    f"Kein aktives Quiz. Letzte Teilnehmerzahl: {total}. "
                    "Start mit /startquiz")
        elif command == "/endquiz":
            state = self._quiz_state()
            if state.get("active") and not state.get("ranking_posted"):
                ok = self._post_ranking()
                self._reply_private(
                    chat_id,
                    "Quiz beendet, Rangliste gepostet." if ok
                    else "Rangliste konnte nicht gepostet werden.")
            else:
                self._reply_private(chat_id, "Kein aktives Quiz.")

    def _quiz_questions(self, set_index: int):
        if set_index == 0:
            return quiz_mod.QUESTIONS
        return content_mod.QUIZ_SETS[set_index - 1]

    def _total_quiz_sets(self) -> int:
        return 1 + len(content_mod.QUIZ_SETS)

    def _next_set_index(self) -> int:
        feats = self.state.features or {}
        if "quiz_next_set" in feats:
            return int(feats["quiz_next_set"]) % self._total_quiz_sets()
        # First quiz ever uses set 0; if a quiz already ran (the current
        # one), the next automatic quiz continues with set 1.
        quiz = self.state.quiz or {}
        ran_before = bool(quiz.get("started_at") or quiz.get("active"))
        return 1 % self._total_quiz_sets() if ran_before else 0

    def start_quiz(self, set_index: int | None = None) -> str:
        """Post intro + 10 quiz polls in the group; open for 7 days."""
        state = self._quiz_state()
        if state.get("active") and not state.get("ranking_posted"):
            return "Ein Quiz läuft schon. Status: /quizstatus"
        if not self.group_username:
            return "GROUP_USERNAME ist nicht gesetzt."
        chat_id = f"@{self.group_username}"
        now = self.now()
        ends_at = now + quiz_mod.QUIZ_DAYS * 86400
        import datetime
        try:
            from zoneinfo import ZoneInfo
            ends_str = datetime.datetime.fromtimestamp(
                ends_at, ZoneInfo("Europe/Berlin")).strftime("%d.%m.%Y, %H:%M Uhr")
        except Exception:
            ends_str = datetime.datetime.fromtimestamp(
                ends_at).strftime("%d.%m.%Y, %H:%M Uhr")
        if set_index is None:
            set_index = self._next_set_index()
        questions = self._quiz_questions(set_index)
        polls = {}
        intro_message_id = None
        try:
            if not self.dry_run:
                intro = self.client.call("sendMessage", {
                    "chat_id": chat_id,
                    "text": quiz_mod.intro_text(ends_str),
                })
                if isinstance(intro, dict):
                    intro_message_id = intro.get("message_id")
            for index, (question, options, correct, explanation) in enumerate(
                    questions):
                if not question[:1].isdigit():
                    question = f"{index + 1}/10 · {question}"
                if self.dry_run:
                    polls[f"dry-{index}"] = {"index": index, "correct": correct}
                    continue
                result = self.client.call("sendPoll", {
                    "chat_id": chat_id,
                    "question": question,
                    "options": [{"text": option} for option in options],
                    "is_anonymous": False,
                    "type": "quiz",
                    "correct_option_ids": [correct],
                    "explanation": explanation,
                    "close_date": int(ends_at),
                    "hide_results_until_closes": True,
                })
                poll = (result or {}).get("poll") or {}
                if poll.get("id"):
                    polls[str(poll["id"])] = {"index": index, "correct": correct}
        except TelegramError as exc:
            log.error("Quiz start failed: %s", exc)
            return f"Quiz konnte nicht gestartet werden: {exc}"
        self.state.quiz = {
            "active": True,
            "started_at": now,
            "ends_at": ends_at,
            "chat_id": chat_id,
            "intro_message_id": intro_message_id,
            "polls": polls,
            "participants": {},
            "ranking_posted": False,
        }
        self.state.features["quiz_set_index"] = set_index
        self.state.features["quiz_next_set"] = (
            set_index + 1) % self._total_quiz_sets()
        self._save()
        # Pin the intro silently and announce on the channel with the
        # direct link, so channel subscribers land on the quiz.
        # Failures here never fail the quiz itself.
        if not self.dry_run and intro_message_id:
            try:
                self.client.call("pinChatMessage", {
                    "chat_id": chat_id,
                    "message_id": intro_message_id,
                    "disable_notification": True,
                })
            except TelegramError as exc:
                log.warning("Quiz intro pin failed: %s", exc)
        if (not self.dry_run and self.announce_enabled
                and self.channel_username):
            if intro_message_id:
                quiz_link = (f"https://t.me/{self.group_username}/"
                             f"{intro_message_id}")
            else:
                quiz_link = f"https://t.me/{self.group_username}"
            try:
                self.client.call("sendMessage", {
                    "chat_id": f"@{self.channel_username}",
                    "text": quiz_mod.announce_text(ends_str, quiz_link),
                })
                log.info("Quiz announced on @%s with link %s.",
                         self.channel_username, quiz_link)
            except TelegramError as exc:
                log.warning("Quiz channel announcement failed: %s", exc)
        log.info("Grammar quiz started in %s, %d polls, ends %s.",
                 chat_id, len(polls), ends_str)
        return (f"Quiz gestartet: 10 Fragen in @{self.group_username}, "
                f"offen bis {ends_str}. Top-20-Rangliste danach automatisch.")

    def handle_poll_answer(self, answer: dict) -> None:
        state = self._quiz_state()
        user = answer.get("user") or {}
        if quiz_mod.record_answer(state, answer.get("poll_id"), user,
                                  answer.get("option_ids") or [], self.now()):
            self._save()

    def _league_update_and_text(self, state: dict) -> str | None:
        """Add this quiz to the monthly league once; return league text."""
        feats = self.state.features
        marker = str(state.get("started_at"))
        ends = state.get("ends_at") or self.now()
        month = datetime.datetime.fromtimestamp(ends, BERLIN).strftime("%Y-%m")
        league = feats.setdefault("league", {})
        month_table = league.setdefault(month, {})
        if feats.get("league_counted_for") != marker:
            for user_id, entry in (state.get("participants") or {}).items():
                answers = entry.get("answers") or {}
                points = sum(1 for ok in answers.values() if ok)
                row = month_table.setdefault(str(user_id), {
                    "name": entry.get("name") or "Unbekannt",
                    "username": entry.get("username"),
                    "points": 0, "quizzes": 0,
                })
                row["points"] += points
                row["quizzes"] += 1
                if entry.get("username"):
                    row["username"] = entry["username"]
                if entry.get("name"):
                    row["name"] = entry["name"]
            feats["league_counted_for"] = marker
        rows = sorted(month_table.values(),
                      key=lambda r: (-r["points"], -r["quizzes"]))[:10]
        if not rows:
            return None
        month_name = datetime.datetime.fromtimestamp(
            ends, BERLIN).strftime("%B %Y")
        lines = [f"<b>Monatsliga / Monthly league — {month_name}</b>", ""]
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        for i, row in enumerate(rows, start=1):
            who = html.escape(f"@{row['username']}" if row.get("username") else row["name"])
            lines.append(
                f"{medals.get(i, f'{i}.')} {who} — {row['points']} Punkte "
                f"({row['quizzes']} Quiz)")
        return "\n".join(lines)

    def _send_congratulations(self, state: dict) -> None:
        """DM the Top 3 winners. Telegram only allows this if the user
        has started the bot before; failures are logged, never fatal,
        and each quiz is congratulated at most once."""
        marker = str(state.get("started_at"))
        if self.state.features.get("congrats_sent_for") == marker:
            return
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        for i, row in enumerate(quiz_mod.ranking(state, top_n=3), start=1):
            who = html.escape(f"@{row['username']}" if row.get("username") else row["name"])
            text = (
                f"🎉 <b>Glückwunsch, {who}!</b> {medals[i]}\n\n"
                f"Du hast <b>Platz {i}</b> im Grammatik-Quiz erreicht — "
                f"<b>{row['points']} Punkte</b> ({row['answered']}/10 beantwortet) "
                f"in {quiz_mod.format_duration(row.get('duration'))}. "
                "Starke Leistung!\n"
                "Die finale Top-20-Rangliste steht in der Gruppe, und das "
                "nächste Quiz startet gleich. Viel Erfolg!\n\n"
                f"<b>Congratulations, {who}!</b> You reached <b>place {i}</b> in the "
                f"grammar quiz with {row['points']} points "
                f"(time: {quiz_mod.format_duration(row.get('duration'))}). "
                "The final "
                "Top 20 ranking is in the group and the next quiz is "
                "starting now. Good luck!"
            )
            if self.dry_run:
                log.info("[dry-run] would DM congratulations to %s", who)
                continue
            try:
                self.client.call("sendMessage", {
                    "chat_id": int(row["user_id"]), "text": text})
                log.info("Congratulation DM sent to place %d.", i)
            except (TelegramError, ValueError, TypeError) as exc:
                # Usually: user never started the bot, so Telegram
                # forbids the bot from opening a DM.
                log.info("Congratulation DM to place %d not possible: %s", i, exc)
        self.state.features["congrats_sent_for"] = marker

    def _post_ranking(self) -> bool:
        state = self._quiz_state()
        text = quiz_mod.ranking_text(state)
        if self.dry_run:
            log.info("[dry-run] would post ranking:\n%s", text)
        else:
            try:
                self.client.call("sendMessage", {
                    "chat_id": state.get("chat_id") or f"@{self.group_username}",
                    "text": text,
                })
            except TelegramError as exc:
                log.error("Ranking post failed: %s", exc)
                return False
        self._send_congratulations(state)
        league_text = self._league_update_and_text(state)
        if league_text and not self.dry_run:
            try:
                self.client.call("sendMessage", {
                    "chat_id": state.get("chat_id") or f"@{self.group_username}",
                    "text": league_text,
                })
            except TelegramError as exc:
                log.warning("League post failed: %s", exc)
        state["ranking_posted"] = True
        state["active"] = False
        self._save()
        log.info("Quiz ranking posted (%d participants).",
                 len(state.get("participants") or {}))
        return True

    def finish_quiz_if_due(self) -> None:
        state = self._quiz_state()
        if (state.get("active") and not state.get("ranking_posted")
                and state.get("ends_at") and self.now() >= state["ends_at"]):
            if self._post_ranking() and self.auto_quiz_enabled:
                # Weekly quiz continues by itself with the next question
                # set. A manually ended quiz (/endquiz) does not do this.
                result = self.start_quiz()
                log.info("Auto weekly quiz: %s", result)

    # -- daily Wort des Tages + grammar tip (group, 09:00 Berlin) --------
    def _berlin_now(self) -> datetime.datetime:
        return datetime.datetime.fromtimestamp(self.now(), BERLIN)

    def maybe_daily_post(self) -> bool:
        if not self.daily_enabled or not self.group_username:
            return False
        daily = self.state.features.setdefault("daily", {})
        today = self._berlin_now().date()
        if "last_word_date" not in daily:
            # First run after deployment: start tomorrow morning, do not
            # post immediately in the evening.
            daily["last_word_date"] = today.isoformat()
            self._save()
            return False
        if self._berlin_now().hour < self.daily_hour:
            return False
        if daily.get("last_word_date") == today.isoformat():
            return False
        if self.now() - float(daily.get("last_attempt", 0)) < 3600:
            return False  # retry at most hourly after a failure
        daily["last_attempt"] = self.now()
        text = content_mod.word_post(today.toordinal())
        if self.dry_run:
            log.info("[dry-run] would post daily word:\n%s", text)
        else:
            try:
                self.client.call("sendMessage", {
                    "chat_id": f"@{self.group_username}", "text": text})
            except TelegramError as exc:
                log.warning("Daily word post failed: %s", exc)
                self._save()
                return False
        daily["last_word_date"] = today.isoformat()
        self._save()
        log.info("Daily word posted for %s.", today.isoformat())
        return True

    # -- owner stats (private DM, /stats + Monday 10:00 Berlin) ----------
    def stats_text(self) -> str:
        state = self._quiz_state()
        participants = state.get("participants") or {}
        lines = ["<b>RAVI Assistant — Statistik</b>", ""]
        if state.get("active"):
            ends = datetime.datetime.fromtimestamp(
                state["ends_at"], BERLIN).strftime("%d.%m.%Y %H:%M")
            lines.append(f"<b>Quiz</b> läuft bis {ends} · Teilnehmer: {len(participants)}")
        else:
            lines.append(f"<b>Quiz:</b> keins aktiv · letzte Teilnehmer: {len(participants)}")
        top = quiz_mod.ranking(state, top_n=3)
        for i, row in enumerate(top, start=1):
            who = html.escape(f"@{row['username']}" if row["username"] else row["name"])
            lines.append(f"   {i}. {who} — {row['points']} Punkte")
        tags: dict = {}
        for profile in (self.state.profiles or {}).values():
            if isinstance(profile, dict) and profile.get("tag"):
                tags[profile["tag"]] = tags.get(profile["tag"], 0) + 1
        tag_str = ", ".join(f"{k}: {v}" for k, v in sorted(tags.items())) or "noch keine"
        lines.append(f"<b>Level-Tags</b> ({sum(tags.values())}): {tag_str}")
        lines.append(f"<b>Profile beobachtet:</b> {len(self.state.profiles or {})}")
        welcomed = self.state.welcomed or {}
        business = sum(1 for k in welcomed if k.startswith("business:"))
        direct = sum(1 for k in welcomed if k.startswith("direct:"))
        lines.append(f"<b>Willkommensnachrichten:</b> {business} DM + {direct} direkt")
        month = self._berlin_now().strftime("%Y-%m")
        league = ((self.state.features.get("league") or {}).get(month) or {})
        if league:
            rows = sorted(league.values(),
                          key=lambda r: (-r["points"], -r["quizzes"]))[:3]
            lines.append(f"<b>Monatsliga {month}:</b>")
            for i, row in enumerate(rows, start=1):
                who = html.escape(f"@{row['username']}" if row.get("username") else row["name"])
                lines.append(f"   {i}. {who} — {row['points']} Punkte")
        return "\n".join(lines)

    def maybe_weekly_stats(self) -> bool:
        if not self.stats_enabled or not self.owner_id:
            return False
        daily = self.state.features.setdefault("daily", {})
        now_berlin = self._berlin_now()
        today = now_berlin.date()
        if "last_stats_date" not in daily:
            daily["last_stats_date"] = today.isoformat()
            self._save()
            return False
        if now_berlin.weekday() != 0 or now_berlin.hour < 10:
            return False
        if daily.get("last_stats_date") == today.isoformat():
            return False
        self._reply_private(self.owner_id, self.stats_text())
        daily["last_stats_date"] = today.isoformat()
        self._save()
        log.info("Weekly stats sent to owner.")
        return True

    def handle_update(self, update: dict) -> None:
        if "poll_answer" in update:
            self.handle_poll_answer(update["poll_answer"] or {})
        elif "business_connection" in update:
            self.handle_business_connection(update["business_connection"] or {})
        elif "business_message" in update:
            self.handle_business_message(update["business_message"] or {})
        elif "message" in update:
            msg = update["message"] or {}
            if (msg.get("chat") or {}).get("type") in ("group", "supergroup"):
                self.handle_group_message(msg)
            else:
                self.handle_direct_message(msg)
        # edited_business_message / deleted_business_messages: ignored
        # on purpose — no welcome for edits or deletions.

    # -- main loop ---------------------------------------------------------
    def run_forever(self, poll_timeout: int = 50) -> None:
        me = self.client.call("getMe")
        username = me.get("username") if isinstance(me, dict) else "?"
        can_connect = me.get("can_connect_to_business") if isinstance(me, dict) else None
        log.info("Logged in as @%s (can_connect_to_business=%s)", username, can_connect)
        if can_connect is False:
            log.warning(
                "Secretary Mode looks OFF for this bot. Enable it in "
                "@BotFather > Bot Settings, then reconnect the bot in "
                "Telegram Settings > Chat Automation."
            )
        backoff = 1.0
        while True:
            try:
                updates = self.client.call(
                    "getUpdates",
                    {
                        "offset": self.state.offset,
                        "timeout": poll_timeout,
                        "allowed_updates": ALLOWED_UPDATES,
                    },
                )
                backoff = 1.0
            except TelegramError as exc:
                log.error("getUpdates error: %s (retry in %.0fs)", exc, backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, 60.0)
                continue
            self.finish_quiz_if_due()
            self.maybe_daily_post()
            self.maybe_weekly_stats()
            for update in updates or []:
                try:
                    self.handle_update(update)
                except Exception:  # keep the bot alive on one bad update
                    log.exception("Failed to handle update %s", update.get("update_id"))
                self.state.offset = max(self.state.offset, int(update["update_id"]) + 1)
                self._save()


def load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines). Existing env wins."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env", help="Path to .env (default .env)")
    parser.add_argument(
        "--state-file",
        default=os.environ.get("BOT_STATE_FILE", "state.json"),
        help="Where welcomed-chat state is stored (default state.json)",
    )
    parser.add_argument(
        "--cooldown-days",
        type=float,
        default=float(os.environ.get("WELCOME_COOLDOWN_DAYS", "30")),
        help="Days before the same chat can be welcomed again; 0 = once ever",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log welcomes instead of sending (still needs a valid token for getMe)",
    )
    parser.add_argument(
        "--delete-webhook",
        action="store_true",
        help="Delete any webhook first (required before long polling if one was set)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Only call getMe, print bot username + Secretary Mode status, then exit",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    load_dotenv(Path(args.env_file))

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print(
            "ERROR: TELEGRAM_BOT_TOKEN is not set.\n"
            "Copy .env.example to .env, put the token from your @BotFather "
            "chat into .env (chmod 600 .env), and run again.\n"
            "Never paste the token into chat or commit it to git.",
            file=sys.stderr,
        )
        return 2

    client = TelegramClient(token)
    if args.check:
        me = client.call("getMe")
        print(f"Bot: @{me.get('username')}  can_connect_to_business={me.get('can_connect_to_business')}")
        return 0
    if args.delete_webhook:
        client.call("deleteWebhook", {"drop_pending_updates": False})
        log.info("Webhook deleted; long polling can start.")

    owner_raw = os.environ.get("OWNER_TELEGRAM_ID", "").strip()
    bot = Bot(
        client=client,
        state=State.load(Path(args.state_file)),
        state_path=Path(args.state_file),
        cooldown_days=args.cooldown_days,
        owner_id=int(owner_raw) if owner_raw.isdigit() else None,
        dry_run=args.dry_run,
        group_username=os.environ.get("GROUP_USERNAME", "theraviranjankr2"),
        tagging_enabled=os.environ.get("LEVEL_TAGGING_ENABLED", "1") not in ("0", "false", "no"),
        daily_enabled=os.environ.get("DAILY_WORD_ENABLED", "1") not in ("0", "false", "no"),
        daily_hour=int(os.environ.get("DAILY_WORD_HOUR", "9")),
        auto_quiz_enabled=os.environ.get("AUTO_QUIZ_ENABLED", "1") not in ("0", "false", "no"),
        stats_enabled=os.environ.get("STATS_ENABLED", "1") not in ("0", "false", "no"),
        channel_username=os.environ.get("CHANNEL_USERNAME", "theraviranjankr1"),
        announce_enabled=os.environ.get("QUIZ_ANNOUNCE_ENABLED", "1") not in ("0", "false", "no"),
    )
    try:
        bot.run_forever()
    except KeyboardInterrupt:
        log.info("Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
