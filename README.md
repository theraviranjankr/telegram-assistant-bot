# RAVI Assistant — Telegram Secretary Mode backend

Bot: **@theraviranjan_assistant_bot** (RAVI Assistant)

Already configured in Telegram (28 Dec 2026):

- Secretary Mode enabled in @BotFather.
- Settings → Chat Automation → bot `@theraviranjan_assistant_bot`,
  **Only Selected Chats → Non-Contacts** (people from the German Notes
  group/channel who DM Raviranjan and are not in his contacts).
- Message permissions on; profile/gifts/stories off.

This backend is the missing piece: Telegram only *allows* the bot to
reply. Something must run this code 24/7 for replies to actually happen.

## What it does

1. Long-polls Telegram (`getUpdates`, no domain/webhook needed).
2. Remembers each `business_connection` and its `rights.can_reply`.
3. First private message from a non-contact → sends **one** bilingual
   German/English welcome on Raviranjan's behalf
   (`sendMessage` + `business_connection_id`), German-first or
   English-first depending on the incoming message.
4. Later messages from the same person: silent (Raviranjan replies
   personally). Welcome repeats only after `WELCOME_COOLDOWN_DAYS`
   (default 30; `0` = once ever).
5. Ignores Raviranjan's own messages, bot/offline messages, edits,
   deletions, and group chats. Stores no message text — only chat IDs
   and timestamps in `state.json` (mode 0600).
6. Direct `/start` to the bot itself also gets the welcome.

Telegram limit to know: the bot can only reply in chats that had an
incoming message in the last 24 hours. That is fine here — it replies
immediately to a fresh message.

## Secure token handling (important)

- The token lives only in your @BotFather chat. **Never paste it into
  chat with Muse, into code, screenshots, or git.** Anyone with the
  token controls the bot.
- Put it in a local `.env` file (see below) with `chmod 600`, or in
  your host's secret manager / systemd `EnvironmentFile`. The code
  reads `TELEGRAM_BOT_TOKEN` from the environment and never prints it.
- If the token ever leaks: @BotFather → `/revoke` → put the new token
  in `.env` → restart. Chat Automation stays connected to the bot.

## Run it

Requires Python 3.10+. No dependencies to install (stdlib only).

```bash
cd telegram-assistant-bot
cp .env.example .env
# edit .env: TELEGRAM_BOT_TOKEN=<token from @BotFather>
chmod 600 .env

python3 bot.py --check        # prints @username + Secretary Mode status
python3 bot.py                # run (Ctrl+C to stop)
```

If a webhook was ever set for this bot, polling will fail until you run
once: `python3 bot.py --delete-webhook` (then run normally).

Test safely first: `python3 bot.py --dry-run` logs welcomes instead of
sending them.

### Where to run it 24/7

Pick one — it must stay online, or welcomes simply won't be sent while
it's off (messages are not lost; Raviranjan still sees them):

- **Small VPS** (recommended): copy this folder, create `.env` there,
  install `ravi-assistant-bot.service` (edit user/paths first):
  `sudo cp ravi-assistant-bot.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now ravi-assistant-bot`
- **Home computer / Mac**: run `python3 bot.py` in a terminal, or via
  launchd. Only works while the machine is awake and online.
- **This Muse workspace**: can run it as a background process, but it
  stops when the session/VM stops — fine for a test, not for 24/7.
  The token would need to be provided through a secure env/vault flow,
  not pasted in chat.

## Verify it works

1. `python3 bot.py --check` → `can_connect_to_business=True`.
   If `False`, Secretary Mode is off in @BotFather; enable it and
   re-save Chat Automation in Telegram.
2. From a second account that is **not** in Raviranjan's contacts,
   send him a private message (e.g. “Hallo, ich brauche Hilfe”).
3. Expect one bilingual welcome within a few seconds, appearing as if
   Raviranjan sent it. A second message gets no auto-reply.
4. Logs show `Welcome sent to chat <hash>.` (chat IDs are hashed in logs).

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Files

- `bot.py` — the whole backend (stdlib only).
- `.env.example` — config template (copy to `.env`, chmod 600).
- `tests/test_bot.py` — unit tests with a fake Telegram client.
- `ravi-assistant-bot.service` — systemd unit for a VPS.
- `state.json` — created at runtime; git-ignored; do not share.

## German-level member tags (discussion group)

If the bot is added to the discussion group (`GROUP_USERNAME`, default
`theraviranjankr2`) as admin with **only** the "Edit Member Tags" right
(`can_manage_tags`), it estimates each member's German level from their
chatting and sets a member tag like `ca. B1`:

- Only aggregate counters are stored (word/grammar-marker counts in
  `state.json`, mode 0600) — never message text.
- No tag until enough evidence: at least 6 German messages and 100
  German words, mostly German. English-heavy chat is not tagged.
- A member's own statement wins instantly: "Mein Niveau ist B1" /
  "I am B1 level" sets the exact tag and is never auto-overwritten.
- "kein Tag" / "no tag" removes the tag and opts out permanently.
- Manual tags set by human admins are never overwritten; admins and
  the owner are not tagged. Auto tags move at most one level at a time
  and only after fresh evidence, to avoid flapping.
- Disable with `LEVEL_TAGGING_ENABLED=0` in `.env`.

Members should be told the bot does this and how to correct/opt out.

## Grammar quiz (10 questions, 7 days, Top 20)

Owner-only private commands to the bot:
- `/startquiz` — posts intro + 10 non-anonymous quiz polls (A1–B2) in
  the discussion group, open 7 days, 1 point per correct answer.
- `/quizstatus` — participants so far and end date.
- `/endquiz` — finish early and post the ranking now.

Answers arrive as `poll_answer` updates and are scored in `state.json`
(names/usernames + correct/wrong only). After 7 days the bot posts the
final Top 20 ranking with points in the group automatically (checked
every polling loop, also after restarts). Questions live in `quiz.py`.

## Added 28 Dec 2026 (evening): daily word, auto quiz, stats

- **Wort des Tages + Grammatik-Tipp**: one group post daily at 09:00
  Europe/Berlin (`content.py`: 60 words, 30 tips, rotating). First post
  is the morning after deployment, never immediately on deploy evening.
- **Automatic weekly quiz**: when a quiz ends and the Top-20 ranking is
  posted, the next quiz starts by itself with the next question set
  (4 sets rotating: mixed, Präpositionen/Fälle, Verben/Zeiten,
  Satzbau/Konnektoren), plus a monthly league table after each ranking.
  A manually ended quiz (`/endquiz`) does not auto-start the next one.
- **Owner stats**: `/stats` in a private chat with the bot (owner only),
  plus an automatic summary DM Mondays 10:00 Berlin: quiz participants,
  level-tag counts, welcomed chats, monthly league.
- Deploying new code never touches `state.json`/`.env`, so a running
  quiz, its participants and its ranking date are preserved.
- **Winner congratulation DMs**: after the ranking, the Top 3 get a
  bilingual congratulation DM with place/points (only possible if they
  have started the bot before — Telegram rule; failures are logged and
  never block ranking/league/next quiz). Order on quiz end: Top-20
  ranking with usernames → congratulation DMs → monthly league → next
  quiz auto-starts.
- **Quiz completion time**: first-to-last answer duration is recorded
  per participant, shown in the ranking (⏱) and congratulation DM, and
  breaks ties: equal points + equal answered -> faster time ranks
  higher (unknown duration, e.g. answers before timing deployment,
  falls back to earlier finish time).

## Channel quiz announcement (28 Dec 2026, late evening)

Every new quiz (manual `/startquiz` or automatic weekly) now:
- pins its intro message in the group silently
  (`pinChatMessage`, `disable_notification=True`; bot needs the
  Pin Messages right in the group), and
- posts an announcement on the channel (`CHANNEL_USERNAME`,
  default `theraviranjankr1`; bot needs only the Post Messages
  right there) with the direct link
  `https://t.me/<group>/<intro_message_id>`, so channel
  subscribers land exactly on the quiz.
Pin/announce failures are logged and never fail the quiz.
Disable with `QUIZ_ANNOUNCE_ENABLED=0`.

## Message style (owner preference, 28 Dec 2026)

Few emojis, only where they suit (quiz title, ranking medals,
Wort des Tages, welcome greeting, congratulations). Highlight
with **bold** instead: templates use `<b>...</b>` and the client
adds `parse_mode=HTML` automatically for such sendMessage calls.
Dynamic names/usernames are HTML-escaped.
