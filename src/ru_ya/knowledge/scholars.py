"""Whose interpretation is it? Each rule is classified by school and by the person the book is quoting.

Dream books relay each other: Ibn Shahin quotes al-Kirmani, Ibn Ghannam quotes Artemidorus and "the Christians".
A reader must not take those for the author's own words, so the speaker is read from the Arabic itself. What a book
reports from non-Muslim interpreters is left out of Ru-ya altogether.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ru_ya.ingest.normalize import normalize_arabic
from ru_ya.knowledge.rules import Rule
from ru_ya.knowledge.source_text import BookMeta

NON_MUSLIM = "non-Muslim"  # never loaded, see `from_non_muslim`


@dataclass(frozen=True)
class Source:
    school: str
    tier: int
    reported_from: str | None = None
    one_dreamer: bool = False  # an answer given to one person: may be listed, but the reading never rests on it


# (name in Arabic, who that is, school if it differs from the book's). A report is only as sound as the book it is
# in: none of these books gives a verified chain, so a famous name never raises the rank.
SPEAKERS = [
    (r"(?:ا|أ)رطا?ي?ميدورس|(?:ا|أ)رطيم?يدورس", "Artemidorus", NON_MUSLIM),
    (r"جاماسب", "Jamasp", NON_MUSLIM),
    (r"النصاري", "the Christians", NON_MUSLIM),
    (r"اليهود", "the Jews", NON_MUSLIM),
    (r"المجوس", "the Zoroastrians", NON_MUSLIM),
    (r"الروم|اليونان\w*", "the Greeks", NON_MUSLIM),
    (r"(?:انوشروان )?كسري", "Khosrow", NON_MUSLIM),
    (r"ابن سيرين", "Ibn Sīrīn (Successor, d. 110 AH)", None),
    (r"(?:سعيد )?بن المسيب", "Saʿīd ibn al-Musayyib (Successor, d. 94 AH)", None),
    (r"جعفر الصادق", "Jaʿfar al-Ṣādiq (d. 148 AH; the attribution is unverified)", None),
    (r"دانيال", "Daniel (the attribution is unverified)", None),
    (r"ابن قتيبه", "Ibn Qutayba (hadith scholar, d. 276 AH)", None),
    (r"(?:الاستاذ )?ابو سعيد(?: الواعظ)?", "Abū Saʿd al-Kharkūshī (Sufi preacher, d. 407 AH)", "sufi"),
    (r"(?:ابراهيم )?الكرماني", "al-Kirmānī (early dream interpreter)", None),
    (r"(?:جابر )?المغربي", "Jābir al-Maghribī (dream interpreter)", None),
    (r"القيرواني", "al-Qayrawānī (dream interpreter)", None),
    (r"السالمي", "al-Sālimī (dream interpreter)", None),
    (r"اسماعيل (?:بن )?الاشعث", "Ismāʿīl ibn al-Ashʿath (dream interpreter)", None),
]
_SAID = r"(?:^|\s|\()[وف]?(?:قال|قالت|وقالا|سئل|سال رجل|سال|حكي عن|حكي ان|روي عن|عن|عند|زعم|زعمت|قول|علي راي)\s+"
_SPEAKER = [(re.compile(rf"{_SAID}(?:{pattern})(?=[\s:,.،)]|$)"), who, school) for pattern, who, school in SPEAKERS]

# "A man told me: I saw the sun come back. I said: your lost cloak will return." The next man, same dream, was told
# he would recover from illness. Such an answer is not what the thing means.
_PERSON = r"(?:اخر|اخري|انسان|رجل|رجلا|امراه|بعض (?:الملوك|الامراء)|ملك|جليل القدر)"
_ONE_DREAMER = re.compile(
    rf"(?:^|\s)[وف]?قلت(?: له| لها| لهم)?\s*:|(?:^|\s)[وف]?مثله (?:قال|راي|رات)|"
    rf"^[وف]?(?:كما )?راي {_PERSON}\s.*\s[وف]?قلت\s|\sرايت\s.*\sقلت\s|"
    rf"(?:^|\s)[وف]?(?:قال|قالت)(?: لي| له)? {_PERSON}\s*:?\s*(?:اني |كاني )?رايت\s|"
    rf"(?:^|\s){_PERSON}\s.{{0,60}}?[وف]?(?:قال|قالت)(?: له| لي)?\s*:?\s*(?:يا \S+ )?(?:اني |كاني )?رايت\s"
)

# In revelation the interpreter is part of the event, and each rule's own wording names him.
_IN_REVELATION = [
    ("Yusuf", "Prophet Yūsuf, peace be upon him"),
    ("Abu Bakr", "Abū Bakr al-Ṣiddīq, Companion"),
    ("ʿUmar ibn al-Khattab", "ʿUmar ibn al-Khaṭṭāb, Companion"),
    ("Prophet", "The Prophet Muḥammad ﷺ"),
]


def from_non_muslim(rule: Rule) -> bool:
    """Is the book reporting this from Artemidorus, "the Christians" and the like?"""
    text = normalize_arabic(rule.quote)
    return any(school == NON_MUSLIM and pattern.search(text) for pattern, _, school in _SPEAKER)


def source_of(rule: Rule, book: BookMeta) -> Source:
    if book.school == "revelation":
        who = next((name for word, name in _IN_REVELATION if word in rule.meaning), None)
        return Source(book.school, book.reliability_tier, who)
    text = normalize_arabic(rule.quote)
    # The rules of the highest books were written by hand, and already say whose dream it was.
    one = book.reliability_tier > 2 and bool(_ONE_DREAMER.search(text))
    for pattern, who, school in _SPEAKER:
        if pattern.search(text):
            return Source(school or book.school, max(book.reliability_tier, 5 if school == "sufi" else 0), who, one)
    return Source(book.school, book.reliability_tier, None, one)
