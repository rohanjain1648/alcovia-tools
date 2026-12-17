"""Matches a question to FAQ entries.

An entry is returned only if its own question shares a word with the query, and it
covers at least half of what the query asks about, with rare words counting for more
than common ones. Otherwise the result is empty: the tool says "the FAQ does not answer
this" rather than offering its nearest guess.
"""

import math
import re
from collections import Counter

MIN_COVERAGE = 0.5      # share of the query's (weighted) words an entry must cover
ANSWER_WEIGHT = 0.6     # a word found only in the answer counts for less than one in the question
MAX_RESULTS = 3

_STOPWORDS = frozenset("""
    a about after all also am an and any are as at be been being but by can cant could did do does doesnt doing
    dont during for from get gets getting got had has have hello hey hi how hows i if im in into is isnt it its ive
    just know let like many me much my need next of ok okay on or our over please really should so some still tell
    than thank thanks that the their them then there these they this those to today tomorrow us very want was we
    week weekend were what whats when whens where wheres which who why will with wont would you your
""".split())

# Everyday words for things the FAQ names differently. Applied to queries and entries alike.
_SYNONYMS = {
    "move": "reschedule", "shift": "reschedule", "postpone": "reschedule", "rearrange": "reschedule",
    "rebook": "reschedule", "program": "programme", "holiday": "break", "holidays": "break",
    "vacation": "break", "christmas": "break", "duration": "long", "length": "long", "talk": "contact",
    "reach": "contact", "speak": "contact", "message": "contact", "college": "university",
    "safe": "protected", "secure": "protected", "security": "protected", "privacy": "protected",
    "certification": "certificate",
}
_PHRASES = {"money back": "refund"}


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    if len(word) > 5 and word.endswith("ing"):
        word = word[:-3]
    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]
    if len(word) > 4 and word.endswith("e"):
        word = word[:-1]
    return word


def terms(text: str) -> set:
    text = text.lower().replace("'", "").replace("’", "")
    for phrase, word in _PHRASES.items():
        text = text.replace(phrase, word)
    return {_stem(_SYNONYMS.get(w, w)) for w in re.findall(r"[a-z0-9]+", text) if w not in _STOPWORDS}


class FaqIndex:
    def __init__(self, faqs: list):
        self.entries = [(faq, terms(faq["question"]), terms(f"{faq['answer']} {faq['category']}")) for faq in faqs]
        doc_freq = Counter(term for _, question, answer in self.entries for term in question | answer)
        size = len(self.entries)
        self._idf = lambda term: math.log((size + 1) / (doc_freq.get(term, 0) + 0.5))

    def search(self, query: str, include_internal: bool) -> list:
        wanted = terms(query)
        if not wanted:
            return []
        total = sum(self._idf(t) for t in wanted)
        ranked = []
        for faq, question, answer in self.entries:
            if faq["audience"] != "all" and not include_internal:
                continue  # internal staff FAQs never reach teens or parents
            if not wanted & question:
                continue  # the entry is about something else, even if its answer mentions these words
            found = sum(self._idf(t) * (1.0 if t in question else ANSWER_WEIGHT if t in answer else 0.0)
                        for t in wanted)
            coverage = found / total
            if coverage < MIN_COVERAGE:
                continue
            # Among equally good matches, prefer the entry whose question is mostly about this query.
            focus = len(wanted & question) / len(question) if question else 0.0
            ranked.append((coverage + 0.25 * focus, faq["updated_at"], faq))
        ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [faq for _, _, faq in ranked[:MAX_RESULTS]]
