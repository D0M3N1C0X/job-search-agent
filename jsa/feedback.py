""""More like this" and "not for me": what the person says about postings, read back into the score.

Deterministic like the rest of the scorer: a posting gains up to ten points
for resembling one marked "more like this" and loses up to ten for resembling
one marked "not for me", and the breakdown names the posting it resembles and
how. Resemblance is, best first: the posting itself; the same title at the
same company (a repost); the same ESCO occupation, or a close one; a title
sharing most of its words. Below half a resemblance nothing moves.

A posting marked "not for me" is rejected outright: the person has read it.
The dashboard's "Not for me" on a card marks it so as well as dismissing it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .models import Job, canonical

if TYPE_CHECKING:
    from .esco import Esco
    from .store import Store

MORE, LESS = "more", "less"
VALUES = (MORE, LESS)
POINTS = 10.0
COUNTS_FROM = 0.5
_STOP = frozenset("and or of the for in at with to a an der die das und fur di del della e et de la le en y "
                  "senior junior lead head mid principal intern trainee m w d f x h remote hybrid".split())
_HOW = {1.0: "same occupation", 0.9: "a narrower or broader occupation", 0.75: "same ISCO unit group",
        0.5: "same ISCO minor group"}


def title_words(title: str) -> frozenset[str]:
    return frozenset(w for w in re.findall(r"[a-z0-9+#]+", canonical(title)) if len(w) > 1 and w not in _STOP)


@dataclass(frozen=True)
class Example:
    job_id: str
    value: str          # MORE or LESS
    title: str
    company: str
    words: frozenset[str]
    occupation: int | None


class Feedback:
    def __init__(self, marks: list[tuple[Job, str]], esco: Esco | None = None):
        self.esco = esco
        self.examples = [Example(job.id, value, job.title, job.company, title_words(job.title),
                                 self._occupation(job.title)) for job, value in marks if value in VALUES]

    @classmethod
    def from_store(cls, store: Store, profile: dict[str, Any]) -> Feedback | None:
        """The marks in this database, with ESCO in the profile's languages when it is installed; None if no marks."""
        marks = [(job, value) for job_id, value in store.feedback().items()
                 if (job := store.get_job(job_id)) is not None]
        if not marks:
            return None
        from .esco import Esco, search_languages

        return cls(marks, Esco.load(search_languages(profile)))

    def _occupation(self, title: str) -> int | None:
        if self.esco is None:
            return None
        matches = self.esco.classify(title)
        return matches[0].occupation if matches else None

    def resemblance(self, job: Job, words: frozenset[str], occupation: int | None,
                    example: Example) -> tuple[float, str]:
        if job.id == example.job_id:
            return 1.0, "this posting"
        if canonical(job.company) == canonical(example.company) and words == example.words:
            return 1.0, "same role, same company"
        if self.esco is not None and occupation is not None and example.occupation is not None:
            near = self.esco.proximity(occupation, example.occupation)
            if near >= COUNTS_FROM:
                return near, _HOW.get(near, "a close occupation")
        if words and example.words:
            shared = len(words & example.words) / len(words | example.words)
            if shared >= COUNTS_FROM:
                return round(shared, 2), "same title" if shared == 1 else "similar title"
        return 0.0, ""

    def adjust(self, job: Job) -> tuple[float, dict[str, Any] | None, bool]:
        """Points for this posting, the breakdown entry, and whether the person turned this very posting down."""
        if not self.examples:
            return 0.0, None, False
        words = title_words(job.title)
        occupation = self._occupation(job.title)
        best: dict[str, tuple[float, str, Example]] = {}
        for example in self.examples:
            near, how = self.resemblance(job, words, occupation, example)
            if near >= COUNTS_FROM and near > best.get(example.value, (0.0, "", example))[0]:
                best[example.value] = (near, how, example)
        if not best:
            return 0.0, None, False
        points = POINTS * (best[MORE][0] if MORE in best else 0.0) - POINTS * (best[LESS][0] if LESS in best else 0.0)
        detail: dict[str, Any] = {"points": round(points, 1), "max": POINTS}
        for value, (near, how, example) in best.items():
            detail[value] = {"job_id": example.job_id, "title": example.title, "company": example.company,
                             "how": how, "resemblance": near}
        turned_down = LESS in best and best[LESS][1] == "this posting"
        return points, detail, turned_down
