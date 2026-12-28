"""Which postings have which words.

A search is over a hundred thousand postings and nearly all of them are other jobs. Reading each to find that out took
most of the wait, and every change of a filter took it again. The words of a posting do not change with who searches:
they are read once, when its list comes, and a search asks the index only for the words it has.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from .models import canonical

_RUN = re.compile(r"\w+")


class WordIndex:
    """The postings by their words, as numbers given in the order they come: those of the title as the title rule reads
    it, and those of everything the lists say (title, company, place)."""

    def __init__(self) -> None:
        self.size = 0
        self.titles: dict[str, list[int]] = {}
        self.texts: dict[str, list[int]] = {}
        self._seen: dict[str, tuple[str, ...]] = {}       # companies and places come back thousands of times
        self._sets: dict[tuple[bool, str], frozenset[int]] = {}

    def add(self, title_c: str, title: str, company: str, place: str, text: str = "") -> int:
        """Number the next posting. `title_c` is its title as `score.job_title` writes it; the others as they came."""
        self.forget()
        number = self.size
        self.size += 1
        for word in set(_RUN.findall(title_c)):
            self.titles.setdefault(word, []).append(number)
        words = set(_RUN.findall(canonical(title)))
        for often in (company, place):
            if often not in self._seen:
                self._seen[often] = tuple(_RUN.findall(canonical(often)))
            words.update(self._seen[often])
        if text:
            words.update(_RUN.findall(canonical(text)))
        for word in words:
            self.texts.setdefault(word, []).append(number)
        return number

    def forget(self) -> None:
        """Let go of what a search has asked: the next one has other words, and new postings change the answers."""
        self._sets.clear()

    def having(self, word: str, rest: Iterable[str], title: bool) -> Collection[int]:
        """The postings with `word` and all the words of `rest`, in the title or anywhere."""
        found: Collection[int] = (self.titles if title else self.texts).get(word, ())
        for other in rest:
            if not found:
                break
            found = self._set(other, title).intersection(found)
        return found

    def _set(self, word: str, title: bool) -> frozenset[int]:
        key = title, word
        if key not in self._sets:
            self._sets[key] = frozenset((self.titles if title else self.texts).get(word, ()))
        return self._sets[key]
