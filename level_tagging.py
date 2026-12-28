#!/usr/bin/env python3
"""
Automatic German-level member tagging for the discussion group.

How it works
------------
* The bot (group admin with ONLY the "Edit Member Tags" right) reads group
  messages and keeps, per member, only aggregate counters — never message
  text. Counters: German/English word counts, sentence length, and hits
  for grammar/vocabulary markers typical of CEFR levels.
* A level is estimated only with enough evidence (>= 6 German messages
  and >= 100 German words, mostly German). The tag then reads "ca. B1"
  to show it is an estimate.
* A member's own statement always wins: "Mein Niveau ist B1" / "I am B1
  level" sets the exact tag "B1" immediately and is never overwritten by
  the estimator.
* "kein Tag" / "no tag" opts out: tag removed, never auto-tagged again.
* Existing manual tags (set by a human admin) are never overwritten.

Stdlib only. Pure functions where possible, unit-tested in
tests/test_level_tagging.py.
"""

from __future__ import annotations

import re

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
AUTO_LEVELS = ["A1", "A2", "B1", "B2", "C1"]  # estimator never claims C2

MIN_MESSAGES = 6
MIN_GERMAN_WORDS = 100
MIN_GERMAN_RATIO = 0.5
# Evidence (German words) must grow by this much before an auto tag changes.
RETAG_WORD_GROWTH = 60

# --- marker word lists (small, high-signal) --------------------------------

_GERMAN_COMMON = {
    "ich", "du", "er", "sie", "es", "wir", "ihr", "und", "oder", "aber",
    "ist", "sind", "bin", "bist", "war", "waren", "habe", "hast", "hat",
    "haben", "der", "die", "das", "den", "dem", "des", "ein", "eine",
    "einen", "einem", "einer", "nicht", "auch", "mit", "für", "von",
    "zu", "in", "im", "am", "an", "auf", "aus", "bei", "nach", "vor",
    "über", "unter", "durch", "ohne", "um", "als", "wie", "so", "sehr",
    "mehr", "noch", "schon", "nur", "ja", "nein", "bitte", "danke",
    "hallo", "gut", "heute", "morgen", "gestern", "hier", "da", "dort",
    "was", "wer", "wo", "wann", "warum", "wie", "welche", "welcher",
    "mein", "meine", "dein", "deine", "sein", "seine", "ihr", "ihre",
    "kein", "keine", "alle", "viele", "wenig", "immer", "nie", "oft",
    "jetzt", "dann", "weil", "dass", "wenn", "ob", "kann", "kannst",
    "muss", "musst", "will", "willst", "möchte", "möchtest", "soll",
    "darf", "gehen", "geht", "kommen", "kommt", "machen", "macht",
    "lernen", "lerne", "sprechen", "spricht", "verstehen", "weiß",
    "deutsch", "deutsche", "deutschen", "frage", "antwort", "buch",
    "wort", "satz", "schule", "arbeit", "zeit", "tag", "woche",
}

_ENGLISH_COMMON = {
    "the", "is", "are", "am", "i", "you", "he", "she", "we", "they",
    "and", "or", "but", "not", "with", "for", "from", "to", "in", "on",
    "at", "of", "a", "an", "this", "that", "what", "where", "when",
    "why", "how", "can", "could", "would", "should", "please", "thanks",
    "thank", "hello", "hi", "yes", "no", "my", "your", "me", "it",
    "have", "has", "do", "does", "want", "need", "learn", "learning",
    "german", "question", "help", "know", "understand",
}

# Subordinate-clause conjunctions (verb-final) — solid B1 signal.
_SUBORDINATE = {
    "weil", "dass", "wenn", "obwohl", "damit", "sodass", "während",
    "bevor", "nachdem", "seitdem", "bis", "falls", "indem", "ohne",
    "anstatt", "sobald", "solange", "sofern", "weshalb", "deswegen",
}
# Konjunktiv II — B1/B2 signal. ("möchte" excluded: A1 polite form.)
_KONJUNKTIV = {
    "würde", "würdest", "würden", "wäre", "wären", "hätte", "hätten",
    "könnte", "könntest", "könnten", "müsste", "sollte", "dürfte",
    "gäbe", "käme", "ginge", "wüsste",
}
# B2+ connectors / prepositions.
_CONNECTORS_B2 = {
    "jedoch", "dennoch", "trotzdem", "folglich", "daher", "deshalb",
    "außerdem", "einerseits", "andererseits", "hingegen", "allerdings",
    "inzwischen", "mittlerweile", "aufgrund", "bezüglich", "hinsichtlich",
    "trotz", "wegen", "innerhalb", "außerhalb", "mithilfe", "anhand",
    "beispielsweise", "insbesondere", "schließlich", "zunächst",
    "anschließend", "vorausgesetzt", "beziehungsweise",
}
# B1 vocabulary markers.
_VOCAB_B1 = {
    "erfahrung", "entscheidung", "möglichkeit", "unterschied", "bedeutung",
    "meinung", "vorschlag", "einladung", "prüfung", "ausbildung", "beruf",
    "gesundheit", "umwelt", "gesellschaft", "regierung", "entwicklung",
    "beziehung", "situation", "problem", "lösung", "ergebnis", "grund",
    "ziel", "plan", "termin", "reise", "urlaub", "wohnung", "miete",
    "vertrag", "antrag", "behörde", "universität", "studium", "student",
    "wichtig", "schwierig", "einfach", "möglich", "nötig", "bereit",
    "bekannt", "berühmt", "zufrieden", "interessant", "langweilig",
    "erklären", "beschreiben", "vergleichen", "entscheiden", "vorschlagen",
    "bedeuten", "passieren", "funktionieren", "vorbereiten", "teilnehmen",
    "stattfinden", "ankommen", "abfahren", "umziehen", "bewerben",
}
# B2/C1 vocabulary markers.
_VOCAB_B2 = {
    "voraussetzung", "auswirkung", "zusammenhang", "herausforderung",
    "verantwortung", "wahrnehmung", "einstellung", "betrachtung",
    "untersuchung", "darstellung", "bewertung", "folgerung", "annahme",
    "widerspruch", "kompromiss", "perspektive", "konsequenz", "tatsache",
    "umstand", "bedingung", "maßnahme", "verfahren", "grundlage",
    "wesentlich", "erheblich", "beträchtlich", "umfassend", "geeignet",
    "erforderlich", "unabhängig", "verantwortlich", "bewusst", "gezielt",
    "berücksichtigen", "gewährleisten", "feststellen", "hervorheben",
    "auseinandersetzen", "beitragen", "vermeiden", "erreichen",
    "durchführen", "unterstützen", "beeinflussen", "darstellen",
}
_NOMINAL_SUFFIXES = ("ung", "heit", "keit", "schaft", "tum", "nis")
_PASSIV_AUX = {"wird", "werden", "wurde", "wurden", "worden"}
_PERFECT_AUX = {"habe", "hast", "hat", "haben", "habt", "bin", "bist", "ist", "sind", "seid"}
_MODALS = {"kann", "kannst", "können", "muss", "musst", "müssen", "will",
           "willst", "wollen", "soll", "sollst", "sollen", "darf", "darfst",
           "dürfen", "mag", "möchte"}

_WORD_RE = re.compile(r"[a-zà-ÿß]+", re.IGNORECASE)
_SENTENCE_RE = re.compile(r"[.!?…]+")

_SELF_DECLARATION_RES = [
    re.compile(
        r"\b(?:mein|my)\s+(?:deutsch\s*)?(?:niveau|level|sprachlevel|sprachstand)\s*"
        r"(?:ist|is|:|=)?\s*(a1|a2|b1|b2|c1|c2)\b", re.IGNORECASE),
    re.compile(
        r"\bich\s+bin\s+(?:auf\s+)?(?:niveau\s+)?(a1|a2|b1|b2|c1|c2)\b",
        re.IGNORECASE),
    re.compile(
        r"\bi(?:'m| am)\s+(?:at\s+)?(?:level\s+)?(a1|a2|b1|b2|c1|c2)\b",
        re.IGNORECASE),
    re.compile(
        r"\b(?:niveau|level)\s*[:=]\s*(a1|a2|b1|b2|c1|c2)\b", re.IGNORECASE),
]
_OPT_OUT_RE = re.compile(
    r"\b(?:kein\s+tag|keinen\s+tag|no\s+tag|tag\s+entfernen|remove\s+(?:my\s+)?tag)\b",
    re.IGNORECASE,
)
_AUTO_TAG_RE = re.compile(r"^ca\.\s*(a1|a2|b1|b2|c1)$", re.IGNORECASE)
_LEVEL_TAG_RE = re.compile(r"^(a1|a2|b1|b2|c1|c2)$", re.IGNORECASE)


def parse_self_declaration(text: str | None) -> str | None:
    """Return the CEFR level a member states for themselves, or None."""
    if not text:
        return None
    for pattern in _SELF_DECLARATION_RES:
        match = pattern.search(text)
        if match:
            return match.group(1).upper()
    return None


def parse_opt_out(text: str | None) -> bool:
    return bool(text and _OPT_OUT_RE.search(text))


def new_profile() -> dict:
    return {
        "msgs": 0, "de_words": 0, "en_words": 0, "total_words": 0,
        "sentences": 0, "subord": 0, "konjunktiv": 0, "passiv": 0,
        "perfect": 0, "modals": 0, "connectors_b2": 0, "vocab_b1": 0,
        "vocab_b2": 0, "nominal": 0, "long_words": 0,
        "tag": None, "tag_source": None, "tag_at_words": 0,
        "opted_out": False, "skip": False,
    }


def _is_german_word(word: str) -> bool:
    if word in _GERMAN_COMMON or word in _SUBORDINATE or word in _KONJUNKTIV:
        return True
    if word in _CONNECTORS_B2 or word in _VOCAB_B1 or word in _VOCAB_B2:
        return True
    if re.search(r"[äöüß]", word):
        return True
    # Common German endings, only for longer words to avoid English noise.
    return len(word) >= 5 and word.endswith(
        ("en", "er", "es", "em", "heit", "keit", "ung", "lich", "isch", "bar")
    ) and word not in _ENGLISH_COMMON


def update_profile(profile: dict, text: str) -> dict:
    """Fold one message into the aggregate counters. Text is not stored."""
    words = [w.lower() for w in _WORD_RE.findall(text or "")]
    if not words:
        return profile
    german = [w for w in words if _is_german_word(w)]
    english = [w for w in words if w in _ENGLISH_COMMON]
    profile["total_words"] += len(words)
    profile["en_words"] += len(english)
    # Only count a message as German evidence if it is mostly German.
    if len(german) < 3 or len(german) < len(words) * 0.4:
        return profile
    profile["msgs"] += 1
    profile["de_words"] += len(german)
    profile["sentences"] += max(1, len(_SENTENCE_RE.findall(text)))
    word_set = words
    profile["subord"] += sum(w in _SUBORDINATE for w in word_set)
    profile["konjunktiv"] += sum(w in _KONJUNKTIV for w in word_set)
    profile["connectors_b2"] += sum(w in _CONNECTORS_B2 for w in word_set)
    profile["vocab_b1"] += sum(w in _VOCAB_B1 for w in word_set)
    profile["vocab_b2"] += sum(w in _VOCAB_B2 for w in word_set)
    profile["modals"] += sum(w in _MODALS for w in word_set)
    profile["nominal"] += sum(
        len(w) >= 6 and w.endswith(_NOMINAL_SUFFIXES) for w in word_set
    )
    profile["long_words"] += sum(len(w) >= 11 for w in german)
    # Perfect tense: aux + ge- participle somewhere in the message.
    if any(w in _PERFECT_AUX for w in word_set) and any(
        w.startswith("ge") and len(w) >= 6 for w in word_set
    ):
        profile["perfect"] += 1
    # Passive: werden-form + participle-like word.
    if any(w in _PASSIV_AUX for w in word_set) and any(
        (w.startswith("ge") and len(w) >= 6) or w.endswith(("iert", "t"))
        and len(w) >= 7 for w in word_set
    ):
        profile["passiv"] += 1
    return profile


def estimate_level(profile: dict) -> tuple[str, int] | None:
    """
    Return (level, score) or None when evidence is insufficient.

    Deliberately conservative: no tag at all beats a wrong tag.
    """
    msgs = profile.get("msgs", 0)
    de = profile.get("de_words", 0)
    total = profile.get("total_words", 0)
    if msgs < MIN_MESSAGES or de < MIN_GERMAN_WORDS:
        return None
    if total and de / total < MIN_GERMAN_RATIO:
        return None

    per100 = 100.0 / de
    avg_sentence = de / max(1, profile.get("sentences", 1))
    score = 0
    # Sentence length
    if avg_sentence >= 18:
        score += 4
    elif avg_sentence >= 13:
        score += 3
    elif avg_sentence >= 9:
        score += 2
    elif avg_sentence >= 6:
        score += 1
    # Subordinate clauses per message
    subord_rate = profile.get("subord", 0) / msgs
    if subord_rate >= 0.7:
        score += 3
    elif subord_rate >= 0.3:
        score += 2
    elif profile.get("subord", 0) >= 2:
        score += 1
    # Grammar markers (presence repeated = real control, not one copy)
    if profile.get("konjunktiv", 0) >= 3:
        score += 3
    elif profile.get("konjunktiv", 0) >= 1:
        score += 1
    if profile.get("passiv", 0) >= 2:
        score += 2
    elif profile.get("passiv", 0) >= 1:
        score += 1
    if profile.get("perfect", 0) >= 2:
        score += 1
    if profile.get("modals", 0) >= 3:
        score += 1
    # Vocabulary / connectors, density per 100 German words
    if profile.get("connectors_b2", 0) * per100 >= 2.0:
        score += 3
    elif profile.get("connectors_b2", 0) >= 2:
        score += 2
    elif profile.get("connectors_b2", 0) >= 1:
        score += 1
    if profile.get("vocab_b2", 0) * per100 >= 2.0:
        score += 3
    elif profile.get("vocab_b2", 0) >= 2:
        score += 2
    if profile.get("vocab_b1", 0) * per100 >= 3.0:
        score += 2
    elif profile.get("vocab_b1", 0) >= 3:
        score += 1
    if profile.get("nominal", 0) * per100 >= 2.5:
        score += 2
    elif profile.get("nominal", 0) >= 3:
        score += 1
    if profile.get("long_words", 0) * per100 >= 4.0:
        score += 1

    if score <= 2:
        level = "A1"
    elif score <= 6:
        level = "A2"
    elif score <= 11:
        level = "B1"
    elif score <= 17:
        level = "B2"
    else:
        level = "C1"
    return level, score


def decide_auto_tag(profile: dict, current_tag: str | None) -> str | None:
    """
    Decide the auto tag to set, or None to leave things as they are.

    Never overwrites: opt-outs, self-declared tags, or manual tags set by
    a human admin (anything that is not our own "ca. Xn" pattern).
    """
    if profile.get("opted_out") or profile.get("skip"):
        return None
    if profile.get("tag_source") == "self":
        return None
    if current_tag and not _AUTO_TAG_RE.match(current_tag.strip()):
        return None  # manual or self tag already there — hands off
    estimate = estimate_level(profile)
    if estimate is None:
        return None
    level, _score = estimate
    new_tag = f"ca. {level}"
    if current_tag and current_tag.strip().lower() == new_tag.lower():
        return None
    if profile.get("tag_source") == "auto":
        # Avoid flapping: require fresh evidence before changing a tag,
        # and move at most one level at a time.
        if profile.get("de_words", 0) - profile.get("tag_at_words", 0) < RETAG_WORD_GROWTH:
            return None
        old = _AUTO_TAG_RE.match((profile.get("tag") or "").strip())
        if old:
            old_idx = AUTO_LEVELS.index(old.group(1).upper())
            new_idx = AUTO_LEVELS.index(level)
            if abs(new_idx - old_idx) > 1:
                level = AUTO_LEVELS[old_idx + (1 if new_idx > old_idx else -1)]
                new_tag = f"ca. {level}"
                if current_tag and current_tag.strip().lower() == new_tag.lower():
                    return None
    return new_tag
