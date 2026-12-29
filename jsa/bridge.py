"""Which words of two languages say the same thing, learnt from the names ESCO gives the same skills and jobs in both.

An Italian CV and an English posting share almost no word, so a rule that counts shared words sees nothing in common
between "saldatura di condotte" and "pipe welding". ESCO names some thousands of skills and jobs in every language of
the Union, each with the same number. Two words that keep turning up in the names of the same things ("saldatura" and
"welding") mean the same, and how often they do so says how sure that is. No dictionary, no model.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from .esco import Esco
from .models import canonical

# Of all the things either of two words names, the share they name together (Dice). A pair is `SURE` when each is among
# the other's CLOSEST words of the whole language, and more than one thing says so: "guida", driving, meets "training"
# in one name out of five, and "training" is closer to other words; "turno", shift, meets "overnight" in the one name
# that has it; "assistenza" meets "disability" more than any word but one, and still in few of its names. What is only LIKELY helps to order lines a person then reads, and is never shown as a reason.
SURE = 0.2
LIKELY = 0.15
CLOSEST = 3
SAME_START, SURE_START = 6, 7       # "infusione" and "infusion"; "medicazioni" are no "medication", at the seventh letter
# Words that hold a sentence together or say nothing of a job, in the languages most CVs and postings are written in.
_EMPTY = frozenset(canonical(w) for w in """
    dalla dalle degli della delle dello negli nella nelle nello sulla sulle sullo questo questa anche come dopo entro
    durante presso tramite verso circa oltre altri altre tutti tutte ogni sono stato stata essere mediante nonche
    about after also with your their them this that these those from into over under will would such other others than
    then when while which where what have been being more most must able both each very work working works worked team
    teams role join offer year years experience esperienza lavoro anni attivita azienda aziende company great good
    nach oder sowie unsere unser ihre eine einer einen einem nicht auch sind werden durch zwischen
    dans avec pour vous votre notre nous sont leur cette aussi chez
    para como sobre entre desde esta este nuestro nuestra
""".split())


def stem(word: str) -> str:
    """A word without the letter that says how many or whose: "paziente" and "pazienti"."""
    return word[:-1] if len(word) > 5 else word


def content(text: str) -> dict[str, str]:
    """The words of a text that say something, by their stem, each as it is first written."""
    out: dict[str, str] = {}
    for word in re.findall(r"[^\W\d_]+", text):
        if len(key := canonical(word)) > 3 and " " not in key and key not in _EMPTY:
            out.setdefault(stem(key), word)
    return out


def _keys(names: Any) -> Iterator[str]:
    if isinstance(names, str):
        yield names
    elif isinstance(names, list):
        for name in names:
            yield from _keys(name)


@dataclass(frozen=True)
class Pair:
    word: str               # as the other text writes it
    sure: bool


class _Vocabulary:
    """The words of ESCO's names in one language: which things each names, and which words name each thing."""

    def __init__(self, esco: Esco, language: str) -> None:
        self.things: dict[str, set[tuple[str, int]]] = defaultdict(set)
        self.words: dict[tuple[str, int], set[str]] = defaultdict(set)
        for kind in ("skills", "titles"):
            for i, names in enumerate(esco.names[language].get(kind, [])):
                for word in {w for key in _keys(names) for w in key.split()}:
                    if len(word) > 3 and word not in _EMPTY:
                        self.things[stem(word)].add((kind, i))
                        self.words[(kind, i)].add(stem(word))

    def closest(self, things: set[tuple[str, int]]) -> list[tuple[float, int, str]]:
        """The words that name most of these things and little else: the share, how many they name together, the word."""
        both = Counter(word for thing in things for word in self.words.get(thing, ()))
        return sorted(((2 * n / (len(things) + len(self.things[word])), n, word) for word, n in both.items()), reverse=True)


class Bridge:
    """ESCO's names, read as pairs of words. A language's names are read once, when a text in it is first compared."""

    def __init__(self, esco: Esco) -> None:
        self.esco = esco
        self._read: dict[str, _Vocabulary] = {}
        self._skills: dict[str, dict[str, int]] = {}

    def _in(self, language: str) -> _Vocabulary:
        if language not in self._read:
            self._read[language] = _Vocabulary(self.esco, language)
        return self._read[language]

    def foreign(self, text: str, our_language: str, their_language: str) -> bool:
        """Whether a phrase of a word or two is in our language and not in theirs: "saldatura" is, "budget" is in both,
        and "AutoCAD" in neither, so nobody has to translate it."""
        if our_language == their_language or not {our_language, their_language} <= set(self.esco.names):
            return False
        here, there = self._in(our_language).things, self._in(their_language).things
        return any(key in here and key not in there for key in content(text))

    def in_english(self, skill: str, language: str) -> str:
        """A skill's English name, when the whole of it is one name ESCO knows; "" otherwise. English alone, because the
        names are kept without accents."""
        if language == "en" or not {language, "en"} <= set(self.esco.names):
            return ""
        if language not in self._skills:
            known: dict[str, int] = {}
            for i, names in enumerate(self.esco.names[language].get("skills", [])):
                for name in _keys(names):
                    known.setdefault(name, i)
            self._skills[language] = known
        found = self._skills[language].get(canonical(skill))
        return next(iter(self.esco.skill_labels(found, ["en"])), "") if found is not None else ""

    def pairs(self, ours: Iterable[str], theirs: dict[str, str], our_language: str, their_language: str) -> dict[str, Pair]:
        """Of the stems `ours`, those that say a word of `theirs`."""
        if our_language == their_language or not {our_language, their_language} <= set(self.esco.names):
            return {}
        here, there = self._in(our_language), self._in(their_language)
        out: dict[str, Pair] = {}
        for key in ours:
            things = here.things.get(key)
            if not things:
                continue
            near = there.closest(things)
            for rank, (share, n, other) in enumerate(near):
                if other not in theirs or share < LIKELY:
                    continue
                sure = rank < CLOSEST and share >= SURE and n > 1 and key in {
                    word for _, _, word in here.closest(there.things[other])[:CLOSEST]}
                if sure or key not in out:
                    out[key] = Pair(theirs[other], sure)
                if sure:
                    break
        return out


def same(ours: str, theirs: str, our_language: str, their_language: str, bridge: Bridge | None = None) -> dict[str, Pair]:
    """The words of `ours` that `theirs` says too, in its language: by stem, the word of `theirs`."""
    mine, others = content(ours), content(theirs)
    out = {s: Pair(others[s], True) for s in mine if s in others}
    left = [s for s in mine if s not in out]
    starts: dict[str, Pair] = {}
    for length, sure in ((SURE_START, True), (SAME_START, False)):
        for word in others.values():
            if len(whole := canonical(word)) >= length:
                starts.setdefault(whole[:length], Pair(word, sure))
    alike = {key: pair for key in left if (whole := canonical(mine[key]))
             and (pair := starts.get(whole[:SURE_START]) or starts.get(whole[:SAME_START]))}
    known = bridge.pairs(left, others, our_language, their_language) if bridge else {}
    for key in left:
        by_name, by_start = known.get(key), alike.get(key)
        if found := next((p for p in (by_name, by_start) if p and p.sure), by_name or by_start):
            out[key] = found
    return out
