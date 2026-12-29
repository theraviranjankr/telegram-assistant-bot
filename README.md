# Telegram Assistant Bot

A Python Telegram bot that helps run the **German Notes** learning community — 15,600+ channel subscribers and 2,000+ group members. It runs 24/7 on a small cloud server.

## What it does

- **Welcome messages** — greets new members with a bilingual German/English welcome (German-first or English-first, matching their first message), once per person with a configurable cooldown.
- **German level tags** — tags members with their German level (A1–C2) so learners can find peers at their level.
- **Weekly grammar quiz** — a scheduled grammar quiz in the group with a ranking of participants.
- **Wort des Tages** — a daily German word of the day.
- **Polls and admin tools** — small helpers for running the community.

Privacy by design: the bot stores no message text — only chat IDs and timestamps needed to avoid repeat welcomes.

## Tech

- Python 3.10+ (standard library only, no dependencies to install)
- Telegram Bot API (long polling via `getUpdates`, no webhook/domain needed)

## Run it yourself

```bash
git clone https://github.com/theraviranjankr/telegram-assistant-bot.git
cd telegram-assistant-bot
cp .env.example .env
# edit .env and add your own bot token from @BotFather
chmod 600 .env
python3 bot.py --check    # validate configuration
python3 bot.py --dry-run  # simulate without sending
python3 bot.py            # run
```

Keep your bot token secret: store it only in `.env` (never commit it) or in your host's secret manager. If a token ever leaks, revoke it with @BotFather and issue a new one.

## Tests

```bash
python3 -m unittest discover -s tests
```

## About

Built by [Raviranjan Kumar](https://theraviranjankr.github.io/) for his German-learning community. Building something people use every day taught me more than any tutorial.
