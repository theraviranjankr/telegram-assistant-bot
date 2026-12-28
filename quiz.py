#!/usr/bin/env python3
"""
10-question German grammar quiz for the discussion group.

Flow
----
* Owner sends /startquiz to the bot in a private chat.
* Bot posts an intro + 10 quiz polls (non-anonymous, so answers can be
  scored) in the group. Polls stay open 7 days; anyone can play anytime.
* 1 point per correct answer, max 10. Answers are final (quiz mode).
* After 7 days the bot automatically posts the final Top 20 ranking
  with points in the group.
* Owner can ask /quizstatus (private) or finish early with /endquiz.

State lives in state.json under "quiz". Only names/usernames and
correct/wrong per question are stored — no message text.
"""

from __future__ import annotations

import html

QUIZ_DAYS = 7
POINTS_PER_CORRECT = 1
TOP_N = 20

# (question, options, correct_index, explanation) — mixed A1..B2 grammar.
QUESTIONS = [
    (
        "1/10 · Artikel: ___ Hund ist groß.",
        ["Der", "Die", "Das", "Den"],
        0,
        "„Hund“ ist maskulin: der Hund.",
    ),
    (
        "2/10 · Akkusativ: Ich sehe ___ Mann.",
        ["der", "den", "dem", "des"],
        1,
        "Sehen + Akkusativ, maskulin: den Mann.",
    ),
    (
        "3/10 · Perfekt: Gestern ___ ich ins Kino gegangen.",
        ["habe", "bin", "ist", "war"],
        1,
        "Gehen bildet das Perfekt mit „sein“: ich bin gegangen.",
    ),
    (
        "4/10 · Modalverb: Du ___ hier nicht rauchen.",
        ["darfst", "darf", "dürfen", "durfte"],
        0,
        "Du darfst (nicht) = es ist (nicht) erlaubt.",
    ),
    (
        "5/10 · Dativ: Ich fahre mit ___ Bus.",
        ["den", "der", "dem", "das"],
        2,
        "Mit + Dativ, maskulin: mit dem Bus.",
    ),
    (
        "6/10 · Nebensatz: Ich bleibe zu Hause, weil ich krank ___.",
        ["bin", "ist", "sein", "war ich"],
        0,
        "Nach „weil“ steht das Verb am Ende: …, weil ich krank bin.",
    ),
    (
        "7/10 · Komparativ: Berlin ist ___ als Coburg.",
        ["groß", "größer", "am größten", "großer"],
        1,
        "Komparativ von groß: größer als.",
    ),
    (
        "8/10 · Konjunktiv II: Wenn ich reich wäre, ___ ich ein Haus kaufen.",
        ["werde", "würde", "wurde", "wird"],
        1,
        "Irrealer Wunsch: ich würde … kaufen.",
    ),
    (
        "9/10 · Passiv: Das Haus ___ 1990 gebaut.",
        ["wird", "wurde", "ist werden", "hat"],
        1,
        "Passiv Vergangenheit: wurde gebaut.",
    ),
    (
        "10/10 · Relativsatz: Das ist der Mann, ___ Auto rot ist.",
        ["der", "den", "dessen", "dem"],
        2,
        "Genitiv maskulin im Relativsatz: dessen Auto.",
    ),
]


def new_quiz_state() -> dict:
    return {
        "active": False,
        "started_at": None,
        "ends_at": None,
        "chat_id": None,
        "polls": {},          # poll_id -> {"index": int, "correct": int}
        "participants": {},   # user_id -> {name, username, answers, last_at}
        "ranking_posted": False,
    }


def intro_text(ends_at_str: str) -> str:
    return (
        "🎯 <b>Grammatik-Quiz der Woche!</b>\n\n"
        "<b>10 Fragen, von A1 bis B2.</b> Ihr könnt jederzeit mitspielen — "
        f"das Quiz ist 7 Tage offen (bis {ends_at_str}).\n"
        "<b>1 Punkt</b> für jede richtige Antwort, maximal <b>10 Punkte</b>.\n"
        "Nach 7 Tagen posten wir hier die finale <b>Top-20-Rangliste</b> "
        "mit Punkten.\n"
        "Hinweis: Die Abstimmung ist nicht anonym, damit der Bot eure "
        "Punkte zählen kann.\n\n"
        "<b>Grammar quiz of the week!</b> 10 questions (A1–B2), open for "
        "7 days, play anytime. 1 point per correct answer. Final "
        "Top 20 ranking with points will be posted here after 7 days. "
        "Voting is not anonymous so the bot can count your points.\n\n"
        "Viel Erfolg!"
    )


def announce_text(ends_at_str: str, quiz_link: str) -> str:
    """Channel announcement that lands subscribers on the quiz intro."""
    return (
        "🎯 <b>Grammatik-Quiz der Woche — jetzt mitspielen!</b>\n\n"
        "<b>10 Fragen von A1 bis B2</b> in unserer Diskussionsgruppe. "
        "Ihr könnt jederzeit mitspielen — das Quiz ist offen bis "
        f"{ends_at_str}.\n\n"
        "<b>1 Punkt</b> für jede richtige Antwort (max. 10)\n"
        "Bei gleichen Punkten entscheidet die <b>schnellere Zeit</b>\n"
        "Finale <b>Top-20-Rangliste</b> mit Punkten nach 7 Tagen\n"
        "Die <b>Top 3</b> bekommen eine Glückwunsch-Nachricht per DM\n\n"
        f"<b>Direkt zum Quiz:</b> {quiz_link}\n\n"
        "<b>Grammar quiz of the week — join now!</b> 10 questions "
        "(A1–B2), open for 7 days, 1 point per correct answer, "
        "faster time wins ties, final Top 20 ranking afterwards.\n\n"
        "Viel Erfolg!"
    )


def record_answer(state: dict, poll_id: str, user: dict,
                  option_ids: list, now: float) -> bool:
    """Record one poll_answer. Returns True if it belonged to the quiz."""
    poll = (state.get("polls") or {}).get(str(poll_id))
    if not poll or not state.get("active"):
        return False
    user_id = str(user.get("id"))
    if user_id == "None":
        return False
    participants = state.setdefault("participants", {})
    entry = participants.get(user_id) or {
        "name": " ".join(
            x for x in [user.get("first_name"), user.get("last_name")] if x
        ) or "Unbekannt",
        "username": user.get("username"),
        "answers": {},
        "first_at": now,
        "answer_times": {},
        "last_at": now,
    }
    entry.setdefault("first_at", now)
    entry.setdefault("answer_times", {})
    # Quiz answers are final in Telegram; if an update repeats, the
    # latest recorded value for that poll simply overwrites.
    entry["answers"][str(poll_id)] = bool(
        option_ids and int(option_ids[0]) == int(poll["correct"])
    )
    # Completion time = first answer -> last answer. Keep the first
    # timestamp per poll (quiz answers are final anyway).
    entry["answer_times"].setdefault(str(poll_id), now)
    entry["first_at"] = min(entry["first_at"], now)
    entry["last_at"] = max(entry.get("last_at") or now, now)
    if user.get("username"):
        entry["username"] = user["username"]
    participants[user_id] = entry
    return True


def duration_seconds(entry: dict) -> float | None:
    """Completion time: first answer -> final (10th) answer.

    Only counts when ALL questions are answered: someone who answers
    8 easy questions fast and skips the rest has no completion time
    (shown as "–") and cannot win a time tie-break against a player
    who completed the quiz. Also needs timestamps for all answers;
    answers given before timing was deployed have none, so those
    durations are None and ranking falls back to finish time.
    """
    answers = entry.get("answers") or {}
    times = [float(t) for t in (entry.get("answer_times") or {}).values()]
    if len(answers) < len(QUESTIONS) or len(times) < len(QUESTIONS):
        return None
    return max(times) - min(times)


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} Sek"
    minutes, sec = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} Min {sec:02d} Sek" if sec else f"{minutes} Min"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} Std {minutes:02d} Min" if minutes else f"{hours} Std"
    days, hours = divmod(hours, 24)
    return f"{days} T {hours} Std" if hours else f"{days} T"


def ranking(state: dict, top_n: int = TOP_N) -> list[dict]:
    """Top participants: points desc, answered desc, then FASTER
    completion time first (tie-breaker for equal marks), then earlier
    finish. Unknown duration sorts last within equal points/answered."""
    rows = []
    for user_id, entry in (state.get("participants") or {}).items():
        answers = entry.get("answers") or {}
        points = sum(1 for ok in answers.values() if ok) * POINTS_PER_CORRECT
        rows.append({
            "user_id": user_id,
            "name": entry.get("name") or "Unbekannt",
            "username": entry.get("username"),
            "points": points,
            "answered": len(answers),
            "duration": duration_seconds(entry),
            "last_at": entry.get("last_at") or 0,
        })
    rows.sort(key=lambda r: (
        -r["points"], -r["answered"],
        r["duration"] if r["duration"] is not None else float("inf"),
        r["last_at"],
    ))
    return rows[:top_n]


def ranking_text(state: dict) -> str:
    total = len(state.get("participants") or {})
    rows = ranking(state)
    lines = [
        "🏆 <b>Finale Rangliste — Grammatik-Quiz</b>",
        f"Teilnehmer: {total} · Maximal: {len(QUESTIONS)} Punkte",
        "",
    ]
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    if not rows:
        lines.append("Leider hat niemand teilgenommen.")
    for i, row in enumerate(rows, start=1):
        who = html.escape(f"@{row['username']}" if row["username"] else row["name"])
        lines.append(
            f"{medals.get(i, f'{i}.')} {who} — {row['points']} Punkte "
            f"({row['answered']}/{len(QUESTIONS)} beantwortet) "
            f"· ⏱ {format_duration(row.get('duration'))}"
        )
    lines += [
        "",
        "<b>Glückwunsch an alle!</b> Neues Quiz kommt bald.",
        "<b>Congratulations to everyone!</b> A new quiz is coming soon.",
        "Bei gleichen Punkten entscheidet die <b>schnellere Zeit</b> "
        "(erste bis letzte Antwort).",
        "Die <b>Top 3</b> bekommen eine Glückwunsch-Nachricht per DM — "
        "dafür einmal @theraviranjan_assistant_bot starten.",
    ]
    return "\n".join(lines)
