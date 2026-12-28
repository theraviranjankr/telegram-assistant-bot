#!/usr/bin/env python3
"""Content for daily word/tip posts and rotating weekly quizzes.

WORDS: (word with article/form, level, English meaning, example DE, example EN)
GRAMMAR_TIPS: (title, tip, example)
QUIZ_SETS: extra 10-question sets; set 0 is quiz.QUESTIONS (the first quiz).
Each question: (question, options, correct_index, explanation).
"""

WORDS = [
    ("der Alltag (kein Plural)", "A2", "everyday life", "Im Alltag spreche ich oft Deutsch.", "In everyday life I often speak German."),
    ("die Erfahrung, -en", "B1", "experience", "Sie hat viel Erfahrung im Beruf.", "She has a lot of experience in her job."),
    ("der Vorschlag, Vorschläge", "B1", "suggestion", "Dein Vorschlag ist sehr gut.", "Your suggestion is very good."),
    ("zuverlässig", "B1", "reliable", "Er ist immer pünktlich und zuverlässig.", "He is always punctual and reliable."),
    ("die Entscheidung, -en", "B1", "decision", "Die Entscheidung war nicht leicht.", "The decision was not easy."),
    ("der Termin, -e", "A1", "appointment", "Ich habe morgen einen Termin beim Arzt.", "I have a doctor's appointment tomorrow."),
    ("die Umgebung, -en", "B1", "surroundings / environment", "Die Umgebung von Coburg ist schön.", "The area around Coburg is beautiful."),
    ("behaupten", "B2", "to claim", "Er behauptet, alles zu wissen.", "He claims to know everything."),
    ("der Fortschritt, -e", "B1", "progress", "Du machst große Fortschritte!", "You are making great progress!"),
    ("die Geduld (kein Plural)", "B1", "patience", "Beim Lernen braucht man Geduld.", "You need patience when learning."),
    ("der Zweifel, -", "B2", "doubt", "Ich habe keine Zweifel daran.", "I have no doubts about it."),
    ("sich freuen auf + Akkusativ", "A2", "to look forward to", "Ich freue mich auf das Wochenende.", "I'm looking forward to the weekend."),
    ("die Möglichkeit, -en", "A2", "possibility / opportunity", "Es gibt viele Möglichkeiten zu üben.", "There are many ways to practise."),
    ("der Vorteil, -e", "B1", "advantage", "Ein Vorteil ist der niedrige Preis.", "One advantage is the low price."),
    ("der Nachteil, -e", "B1", "disadvantage", "Der Nachteil ist die lange Fahrt.", "The disadvantage is the long journey."),
    ("vermeiden", "B2", "to avoid", "Versuche, Fehler zu vermeiden.", "Try to avoid mistakes."),
    ("die Gewohnheit, -en", "B1", "habit", "Lesen ist eine gute Gewohnheit.", "Reading is a good habit."),
    ("der Erfolg, -e", "A2", "success", "Viel Erfolg bei der Prüfung!", "Good luck / success in the exam!"),
    ("die Zukunft (kein Plural)", "A2", "future", "In Zukunft möchte ich in Berlin leben.", "In the future I would like to live in Berlin."),
    ("abhängen von + Dativ", "B2", "to depend on", "Es hängt vom Wetter ab.", "It depends on the weather."),
    ("der Beitrag, Beiträge", "B2", "contribution / post", "Danke für deinen Beitrag in der Gruppe!", "Thanks for your post in the group!"),
    ("die Verantwortung (kein Plural)", "B2", "responsibility", "Sie übernimmt Verantwortung für das Team.", "She takes responsibility for the team."),
    ("begeistert", "B1", "enthusiastic / excited", "Die Studenten sind von dem Kurs begeistert.", "The students are enthusiastic about the course."),
    ("der Unterschied, -e", "A2", "difference", "Was ist der Unterschied zwischen „seit“ und „ab“?", "What is the difference between 'seit' and 'ab'?"),
    ("sich entscheiden für + Akkusativ", "B1", "to decide on", "Ich habe mich für Deutsch entschieden.", "I decided on German."),
    ("die Übung, -en", "A1", "exercise / practice", "Übung macht den Meister.", "Practice makes perfect."),
    ("der Wettbewerb, -e", "B2", "competition", "Der Wettbewerb beginnt nächste Woche.", "The competition starts next week."),
    ("allerdings", "B2", "however / though", "Er ist müde, arbeitet allerdings weiter.", "He is tired, but keeps working though."),
    ("die Meinung, -en", "A2", "opinion", "Meiner Meinung nach ist Üben wichtig.", "In my opinion, practising is important."),
    ("der Grund, Gründe", "A2", "reason", "Was ist der Grund dafür?", "What is the reason for that?"),
    ("wahrscheinlich", "A2", "probably", "Morgen wird es wahrscheinlich regnen.", "It will probably rain tomorrow."),
    ("die Fähigkeit, -en", "B2", "ability / skill", "Sprechen ist eine wichtige Fähigkeit.", "Speaking is an important skill."),
    ("der Versuch, -e", "B1", "attempt / try", "Beim zweiten Versuch hat es geklappt.", "It worked on the second attempt."),
    ("sich gewöhnen an + Akkusativ", "B2", "to get used to", "Ich gewöhne mich an das Wetter.", "I'm getting used to the weather."),
    ("die Ausnahme, -n", "B1", "exception", "Jede Regel hat eine Ausnahme.", "Every rule has an exception."),
    ("der Zweck, -e", "B2", "purpose", "Was ist der Zweck dieser Übung?", "What is the purpose of this exercise?"),
    ("zufrieden mit + Dativ", "A2", "satisfied with", "Ich bin mit meinem Ergebnis zufrieden.", "I am satisfied with my result."),
    ("die Gelegenheit, -en", "B2", "opportunity / occasion", "Nutze jede Gelegenheit zum Sprechen!", "Use every opportunity to speak!"),
    ("der Inhalt, -e", "B1", "content", "Der Inhalt des Buches ist interessant.", "The content of the book is interesting."),
    ("trotzdem", "B1", "nevertheless / still", "Es regnet, trotzdem gehen wir spazieren.", "It's raining, but we're going for a walk anyway."),
    ("die Voraussetzung, -en", "B2", "requirement / prerequisite", "Gute Deutschkenntnisse sind eine Voraussetzung.", "Good German skills are a requirement."),
    ("der Bereich, -e", "B2", "area / field", "Er arbeitet im Bereich Informatik.", "He works in the field of computer science."),
    ("sich vorstellen", "A1", "to introduce oneself", "Darf ich mich vorstellen? Ich bin Ravi.", "May I introduce myself? I'm Ravi."),
    ("die Bewerbung, -en", "B1", "application (job/uni)", "Die Bewerbung muss bis Freitag fertig sein.", "The application must be ready by Friday."),
    ("der Lebenslauf, Lebensläufe", "B1", "CV / résumé", "Bitte senden Sie Ihren Lebenslauf.", "Please send your CV."),
    ("die Frist, -en", "B2", "deadline", "Die Frist endet am 15. Januar.", "The deadline ends on 15 January."),
    ("zuverlässig / pünktlich", "A2", "reliable / punctual", "In Deutschland ist Pünktlichkeit wichtig.", "Punctuality is important in Germany."),
    ("die Unterkunft, Unterkünfte", "B1", "accommodation", "Ich suche eine günstige Unterkunft.", "I'm looking for cheap accommodation."),
    ("der Nachbar, -n / die Nachbarin, -nen", "A1", "neighbour", "Meine Nachbarin ist sehr nett.", "My neighbour is very nice."),
    ("sich ausruhen", "A2", "to rest", "Nach der Arbeit ruhe ich mich aus.", "After work I rest."),
    ("die Herausforderung, -en", "B2", "challenge", "Deutsch ist eine Herausforderung, aber machbar!", "German is a challenge, but doable!"),
    ("der Schritt, -e", "A2", "step", "Schritt für Schritt zum Ziel.", "Step by step to the goal."),
    ("regelmäßig", "B1", "regularly", "Lerne regelmäßig, am besten jeden Tag.", "Learn regularly, ideally every day."),
    ("die Aussprache (kein Plural)", "B1", "pronunciation", "Deine Aussprache wird immer besser.", "Your pronunciation keeps getting better."),
    ("der Wortschatz (kein Plural)", "B1", "vocabulary", "Ein großer Wortschatz hilft beim Lesen.", "A large vocabulary helps with reading."),
    ("sich merken", "B1", "to memorise / remember", "Merke dir dieses Wort!", "Remember this word!"),
    ("die Grammatik (kein Plural)", "A1", "grammar", "Grammatik üben wir im Quiz.", "We practise grammar in the quiz."),
    ("der Satz, Sätze", "A1", "sentence", "Bilde einen Satz mit dem neuen Wort!", "Make a sentence with the new word!"),
    ("die Frage, -n", "A1", "question", "Hast du eine Frage? Stelle sie in der Gruppe!", "Do you have a question? Ask it in the group!"),
    ("gemeinsam", "A2", "together", "Gemeinsam lernen wir schneller.", "Together we learn faster."),
]

GRAMMAR_TIPS = [
    ("weil vs. denn", "Nach „weil“ steht das Verb am Ende, nach „denn“ normal auf Position 2.", "Ich lerne Deutsch, weil ich in Deutschland studieren möchte. / Ich lerne Deutsch, denn ich möchte in Deutschland studieren."),
    ("seit + Dativ", "„Seit“ benutzt man für etwas, das in der Vergangenheit begann und noch dauert.", "Ich lerne seit zwei Jahren Deutsch."),
    ("um … zu + Infinitiv", "Für ein Ziel mit gleichem Subjekt: um … zu + Infinitiv.", "Ich übe jeden Tag, um besser zu sprechen."),
    ("Artikel bei -ung", "Nomen auf -ung sind immer feminin: die.", "die Übung, die Prüfung, die Entscheidung"),
    ("Artikel bei -chen / -lein", "Diminutive auf -chen und -lein sind immer neutral: das.", "das Mädchen, das Brötchen, das Büchlein"),
    ("Perfekt mit sein", "Bewegung und Zustandsänderung bilden das Perfekt mit „sein“.", "Ich bin gefahren. Er ist eingeschlafen."),
    ("Modalverb + Infinitiv", "Das Modalverb steht auf Position 2, der Infinitiv am Satzende.", "Ich muss heute viel lernen."),
    ("Dativ nach mit / nach / von / zu / bei", "Diese Präpositionen verlangen immer den Dativ.", "mit dem Bus, nach der Schule, von meinem Freund"),
    ("Akkusativ nach für / ohne / durch / gegen / um", "Diese Präpositionen verlangen immer den Akkusativ.", "für dich, ohne Geld, durch den Park"),
    ("Wechselpräpositionen", "in, an, auf … : Wohin? → Akkusativ. Wo? → Dativ.", "Ich lege das Buch auf den Tisch. Das Buch liegt auf dem Tisch."),
    ("Trennbare Verben", "Die Vorsilbe geht ans Satzende.", "Ich stehe um 7 Uhr auf. (aufstehen)"),
    ("Reflexive Verben", "sich freuen, sich interessieren, sich erinnern brauchen ein Reflexivpronomen.", "Ich freue mich. Interessierst du dich für Musik?"),
    ("Komparativ mit als", "Vergleich: Komparativ + als. Gleichheit: so … wie.", "Berlin ist größer als Coburg. Er ist so groß wie ich."),
    ("Superlativ", "am + -sten: am größten, am besten, am schnellsten.", "Das ist am besten. Sie läuft am schnellsten."),
    ("Nebensatz: dass", "Nach „dass“ steht das Verb am Ende.", "Ich glaube, dass Deutsch wichtig ist."),
    ("Nebensatz: wenn", "„Wenn“ für Bedingungen und wiederholte Zeit.", "Wenn ich Zeit habe, übe ich Deutsch."),
    ("Nebensatz: als vs. wenn (Vergangenheit)", "Einmalig in der Vergangenheit: als. Wiederholt: wenn.", "Als ich Kind war, … / Immer wenn es regnete, …"),
    ("Konjunktiv II: würde + Infinitiv", "Höfliche Bitten und irreale Wünsche mit würde.", "Ich würde gern einen Kaffee trinken."),
    ("Passiv: werden + Partizip II", "Das Passiv betont die Handlung, nicht die Person.", "Das Haus wird gebaut. Der Brief wurde geschrieben."),
    ("Relativsatz", "Das Relativpronomen richtet sich nach Genus des Nomens und Kasus im Relativsatz.", "Das ist der Mann, der hier arbeitet. Das ist die Frau, die ich kenne."),
    ("Genitiv: dessen / deren", "Genitiv im Relativsatz: dessen (m/n), deren (f/Plural).", "Der Student, dessen Buch hier liegt, …"),
    ("Adjektivendung nach der/die/das", "Nach bestimmtem Artikel: -e im Nominativ, -en in fast allen anderen Fällen.", "der große Hund, den großen Hund, dem großen Hund"),
    ("Adjektivendung nach ein/eine", "Maskulin Nominativ: -er, neutral Nominativ/Akkusativ: -es.", "ein großer Hund, ein großes Haus"),
    ("Negation: nicht vs. kein", "„Kein“ negiert Nomen ohne Artikel, „nicht“ den Rest.", "Ich habe kein Geld. Ich komme nicht."),
    ("Fragewörter", "Wer? (Nominativ) Wen? (Akkusativ) Wem? (Dativ) Wessen? (Genitiv)", "Wer hilft dir? Wen siehst du? Wem gehört das?"),
    ("Zeitangaben: am / im / um", "am + Tag, im + Monat/Jahreszeit, um + Uhrzeit.", "am Montag, im Januar, um 9 Uhr"),
    ("„Es gibt“ + Akkusativ", "Nach „es gibt“ steht immer der Akkusativ.", "Es gibt einen Park in der Nähe."),
    ("Verbposition im Hauptsatz", "Das konjugierte Verb steht immer auf Position 2.", "Heute lerne ich Deutsch. (nicht: Heute ich lerne …)"),
    ("Infinitiv mit zu nach Verben", "Nach vielen Verben steht zu + Infinitiv am Ende.", "Ich versuche, jeden Tag zu üben."),
    ("Nominalstil (B2/C1)", "Verben werden zu Nomen: durchführen → die Durchführung.", "Die Durchführung des Projekts dauert lange."),
]

# Extra quiz sets (set 1, 2, 3). Set 0 lives in quiz.QUESTIONS.
QUIZ_SETS = [
    [  # Set 1 — Präpositionen & Fälle
        ("Präposition: Ich warte ___ den Bus.", ["auf", "an", "über", "für"], 0,
         "Warten auf + Akkusativ."),
        ("Präposition: Sie interessiert sich ___ Musik.", ["an", "für", "auf", "über"], 1,
         "Sich interessieren für + Akkusativ."),
        ("Dativ: Das gehört ___ Schwester. (meine)", ["meine", "meiner", "meinem", "meinen"], 1,
         "Gehören + Dativ, feminin: meiner Schwester."),
        ("Wechselpräposition: Ich hänge das Bild ___ Wand.", ["an der", "an die", "in der", "auf dem"], 1,
         "Wohin? → Akkusativ: an die Wand."),
        ("Wechselpräposition: Das Bild hängt ___ Wand.", ["an die", "an der", "in die", "auf den"], 1,
         "Wo? → Dativ: an der Wand."),
        ("Genitiv: Das ist das Auto ___ Vaters.", ["der", "des", "dem", "den"], 1,
         "Genitiv maskulin: des Vaters."),
        ("Akkusativ: Hast du ___ Schlüssel gesehen?", ["der", "den", "dem", "des"], 1,
         "Sehen + Akkusativ, maskulin: den Schlüssel."),
        ("Präposition: Er kommt ___ Indien.", ["von", "aus", "bei", "nach"], 1,
         "Herkunft Land: aus Indien."),
        ("Präposition: Wir fahren ___ Berlin.", ["zu", "nach", "in", "bei"], 1,
         "Stadt ohne Artikel: nach Berlin."),
        ("Dativ Plural: Ich helfe ___ Kindern.", ["die", "den", "der", "das"], 1,
         "Helfen + Dativ Plural: den Kindern."),
    ],
    [  # Set 2 — Verben & Zeiten
        ("Präteritum: Gestern ___ ich zu Hause. (sein)", ["bin", "war", "ist", "waren"], 1,
         "Präteritum von sein, ich: war."),
        ("Perfekt: Sie ___ das Buch gelesen.", ["ist", "hat", "war", "wird"], 1,
         "Lesen bildet Perfekt mit haben: hat gelesen."),
        ("Trennbares Verb: Der Zug ___ um 8 Uhr ___. (abfahren)", ["fährt … ab", "abfährt", "fährt ab …", "ab … fährt"], 0,
         "Trennbar: fährt … ab."),
        ("Modalverb: ___ du mir helfen?", ["Kannst", "Kann", "Können", "Konnte"], 0,
         "Du kannst = you can."),
        ("Imperativ: ___ bitte leise! (ihr)", ["Sei", "Seid", "Sind", "Wart"], 1,
         "Imperativ ihr von sein: Seid leise!"),
        ("Futur: Morgen ___ es regnen.", ["wird", "wurde", "ist", "hat"], 0,
         "Futur I: wird regnen."),
        ("Konjunktiv II: Wenn ich Zeit ___, käme ich.", ["habe", "hätte", "hatte", "haben"], 1,
         "Irreal: wenn ich Zeit hätte."),
        ("Passiv Präsens: Das Fenster ___ geöffnet.", ["ist", "wird", "hat", "war"], 1,
         "Passiv Präsens: wird geöffnet."),
        ("Reflexiv: Ich erinnere ___ an den Tag.", ["mir", "mich", "sich", "dich"], 1,
         "Ich erinnere mich."),
        ("Partizip II: Er hat den Brief ___. (schreiben)", ["geschreibt", "geschrieben", "schrieb", "geschriebenen"], 1,
         "Schreiben – schrieb – geschrieben."),
    ],
    [  # Set 3 — Satzbau & Konnektoren
        ("Nebensatz: Ich weiß nicht, ___ er kommt.", ["ob", "als", "denn", "aber"], 0,
         "Indirekte Ja/Nein-Frage: ob."),
        ("Konnektor: ___ es regnet, bleibe ich zu Hause.", ["Weil", "Denn", "Aber", "Oder"], 0,
         "Grund mit Verb am Ende: weil."),
        ("Konnektor: Er lernt Deutsch, ___ er in Deutschland arbeiten will.", ["denn", "weil", "dass", "ob"], 0,
         "Denn + Hauptsatz (Verb Position 2)."),
        ("Relativsatz: Das ist die Stadt, ___ ich wohne.", ["die", "in der", "das", "den"], 1,
         "Wohnen in + Dativ: in der ich wohne."),
        ("Finalsatz: Ich übe, ___ besser zu sprechen.", ["um", "damit", "weil", "dass"], 0,
         "Gleiches Subjekt: um … zu."),
        ("Konzessiv: ___ er müde ist, arbeitet er weiter.", ["Obwohl", "Weil", "Damit", "Als"], 0,
         "Gegensatz: obwohl."),
        ("Temporal: ___ ich nach Hause kam, war es dunkel.", ["Als", "Wenn", "Ob", "Denn"], 0,
         "Einmalig Vergangenheit: als."),
        ("Vergleich: Er ist so groß ___ sein Bruder.", ["als", "wie", "denn", "ob"], 1,
         "Gleichheit: so … wie."),
        ("Infinitivsatz: Es ist wichtig, jeden Tag ___ üben.", ["zu", "um", "dass", "als"], 0,
         "Es ist wichtig, … zu üben."),
        ("Wortstellung: Heute ___ ich Deutsch.", ["lerne", "ich lerne", "lernen", "gelernt"], 0,
         "Verb auf Position 2: Heute lerne ich Deutsch."),
    ],
]


def word_post(day_index: int) -> str:
    word, level, meaning, example_de, example_en = WORDS[day_index % len(WORDS)]
    tip_title, tip, tip_example = GRAMMAR_TIPS[day_index % len(GRAMMAR_TIPS)]
    return (
        "📚 <b>Wort des Tages / Word of the day</b>\n\n"
        f"<b>{word}</b>  ({level})\n"
        f"{meaning}\n"
        f"{example_de}\n"
        f"   {example_en}\n\n"
        f"<b>Grammatik-Tipp: {tip_title}</b>\n"
        f"{tip}\n"
        f"{tip_example}\n\n"
        "Schreibt einen eigenen Satz mit dem Wort in die Gruppe!\n"
        "Write your own sentence with the word in the group!"
    )
