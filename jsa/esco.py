"""Occupations, in any of Europe's languages: what a posting is, and what a CV has been.

Reads the ESCO files in `jsa/data/esco/` (made by `tools/build_esco.py pack`).
Three uses, all deterministic:

* `classify(title)` names the ESCO occupation a job title is, from the longest
  run of its words that is a name of an occupation in any loaded language:
  "Senior Personalreferent (m/w/d)" and "HR Officer" are the same occupation.
* `suggest(profile)` ranks the occupations a CV points to, from its job titles
  and the skills it names, each with the words that earned it.
* `track_for(...)` writes a positioning track for chosen occupations: their
  names in every language the search covers as titles, their essential and
  optional skills as keywords. It is a track like any hand-written one, so the
  scorer and its explanations are unchanged.
"""

from __future__ import annotations

import difflib
import json
import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .feed import read_json_gz
from .models import canonical, normalize_title, one_gender

DATA_DIR = Path(__file__).resolve().parent / "data" / "esco"
# Titles as postings write them that ESCO lacks ("HR Advisor"), by ESCO code: jsa/data/market_titles.json.
MARKET_FILE = Path(__file__).resolve().parent / "data" / "market_titles.json"

# The languages a country's postings are written in, as ESCO names them. English everywhere is added by callers.
COUNTRY_LANGUAGES: dict[str, tuple[str, ...]] = {
    "AT": ("de",), "BE": ("nl", "fr", "de"), "BG": ("bg",), "CH": ("de", "fr", "it"), "CY": ("el",),
    "CZ": ("cs",), "DE": ("de",), "DK": ("da",), "EE": ("et",), "ES": ("es",), "FI": ("fi", "sv"),
    "FR": ("fr",), "GB": ("en",), "GR": ("el",), "HR": ("hr",), "HU": ("hu",), "IE": ("en", "ga"),
    "IS": ("is",), "IT": ("it",), "LI": ("de",), "LT": ("lt",), "LU": ("fr", "de"), "LV": ("lv",),
    "MC": ("fr",), "MD": ("ro",), "MT": ("mt",), "NL": ("nl",), "NO": ("no",), "PL": ("pl",), "PT": ("pt",),
    "RO": ("ro",), "SE": ("sv",), "SI": ("sl",), "SK": ("sk",), "SM": ("it",), "UA": ("uk",),
}
# A skill that one occupation in twenty asks for ("work in teams", "English") says nothing about which one.
GENERIC_SHARE = 0.05
KEYWORD_MAX_WORDS = 4
# A skill (as against knowledge) is named by what one does, "manage employee grievances": postings rarely
# write it so. Its short names ("HR policy", "debugging") are kept.
SKILL_MAX_WORDS = 2
TITLE_MAX_WORDS = 8
# The packed files hold every name already in the form `title_key` gives, so loading does no text work.
# Bump this whenever `title_key`, `split_label` or `canonical` would turn a name into another key: the
# packed data then has to be packed again (tools/build_esco.py pack), and older packs are refused.
TITLE_KEYS = 1
# A word in the names of this many occupations ("specialist", "manager", "operator") names none of them alone.
GENERIC_TITLE_WORD = 40
# An occupation that a title names only by one of ESCO's other names, against one whose own name it is:
# "magazziniere" is the warehouse worker's, and a further name of the inventory manager's.
OTHER_NAME = 0.5
# Languages that put the job first and what kind after it ("infermiere specialista"); the others do the reverse.
_JOB_FIRST = frozenset(("ar", "es", "fr", "ga", "it", "mt", "pl", "pt", "ro"))
# Words about seniority, not about the job: "Senior Accountant" is an accountant.
_SENIORITY = re.compile(r"\b(?:senior|junior|sr|jr|medior|mlodszy|mlodsza|starszy|starsza)\b")
# Endings written after a slash for the feminine form: German "/in", Czech "/ka", Spanish "/a", Romanian "/ă".
_ENDINGS = frozenset({"in", "innen", "ka", "a", "ă", "r", "n", "e"})
_PAREN_GENDER = re.compile(r"\((?:[^()/\s]{1,3}/)+[^()/\s]{1,3}\)")
_GENDER = re.compile(r"\b(?:m w d|w m d|m f d|f m d|f m x|m f x|h f|f h|m w|m f|w m|d f m|all genders?)\b")


def _stem(phrase: str) -> str:
    """A plain plural off every word of four letters or more: 'dashboards' meets 'dashboard'."""
    return " ".join(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in phrase.split())


def ngrams(text: str, longest: int) -> Iterable[str]:
    """Every run of one to `longest` words of an already canonical text."""
    words = text.split()
    for n in range(1, longest + 1):
        for start in range(len(words) - n + 1):
            yield " ".join(words[start:start + n])


def split_label(label: str) -> list[str]:
    """The names a label with a slash stands for; ESCO writes gendered forms so, in several ways.

    'Personalreferent/Personalreferentin' is two names; 'tecnico/tecnica alimentare' and 'dog/cat kennel
    supervisor' share their tail, 'cnc setter/operator' its head; 'Dozent/in für Chemie' and 'redactor/a de
    revista' add an ending. 'Import-/Exportmanager' is one name. With more than two parts the longest are
    the names and the rest pieces of them.
    """
    label = _PAREN_GENDER.sub(" ", label)
    parts = [part.strip() for part in label.split("/") if part.strip()]
    if len(parts) < 2:
        return parts
    if len(parts) > 2:
        longest = max(len(p.split()) for p in parts)
        return [p for p in parts if len(p.split()) >= max(2, longest - 1)] or parts
    first, second = parts
    head, tail = first.split(), second.split()
    if tail[0] in _ENDINGS:
        out = [" ".join([first, *tail[1:]]), " ".join([first + tail[0], *tail[1:]])]
    elif first.endswith("-"):
        out = [second]
    elif len(head) < len(tail):
        out = [" ".join(head + tail[len(head):]), second]
    elif len(head) > len(tail):
        out = [first, " ".join(head[:len(head) - len(tail)] + tail)]
    else:
        out = [first, second]
    return list(dict.fromkeys(out))


# Words that only join the others: ESCO writes "sviluppatore di software" and "responsabile della qualita",
# a CV "sviluppatore software" and "responsabile qualita". Left out of both before they are compared; not
# "ai", "av", "die" and "e", which are also "AI engineer", "AV technician", "die maker" and "e-commerce".
_JOINING = frozenset(
    "of for and in the to at "                                                             # English
    "di del dello della dei degli delle dell d a al allo alla agli alle all da per con ed nel nella il lo gli "
    "de du des la le les l en au aux et pour "                                             # French
    "las los el y para do da dos das em "                                                  # Spanish, Portuguese
    "fur der das den im und von vom zum zur mit "                                      # German
    "van voor het "                                                                        # Dutch
    "ds do w i z na och "                                                               # Polish, Swedish
    .split())


def _bare(key: str) -> str:
    """A title key without its joining words; whole when nothing else is left."""
    words = key.split()
    if _JOINING.isdisjoint(words):            # nearly all of them, and there are hundreds of thousands
        return " ".join(words) if words else key
    return " ".join([w for w in words if w not in _JOINING]) or key


# How an Italian job said of a man ends, and of a woman. ESCO gives most Italian names in the first form alone.
_ITALIAN_WOMAN = (("essore", "essoressa"), ("dottore", "dottoressa"), ("tore", "trice"), ("iere", "iera"), ("o", "a"))


def _said_of_a_woman(key: str) -> list[str]:
    """An Italian name as a woman writes it: "tecnico informatico" is also "tecnica informatica".

    The job is its first word; the words up to the first joining one may agree with it or not ("addetta
    vendite", "impiegata amministrativa"), so both forms are made. Nothing for a name that does not change.
    """
    def turned(word: str) -> str:
        return next((word[:-len(his)] + hers for his, hers in _ITALIAN_WOMAN if word.endswith(his)), word)

    words = key.split()
    if not words or turned(words[0]) == words[0]:
        return []
    end = next((i for i, word in enumerate(words) if word in _JOINING), len(words))
    alone = [turned(words[0]), *words[1:]]
    agreeing = [*(turned(w) for w in words[:end]), *words[end:]]
    return list(dict.fromkeys((" ".join(alone), " ".join(agreeing))))


def title_key(text: str) -> str:
    """The form both a job title and an occupation's name take before they are compared."""
    return " ".join(_SENIORITY.sub(" ", _GENDER.sub(" ", normalize_title(one_gender(text)).replace("/", " "))).split())


@dataclass(frozen=True)
class Occupation:
    index: int
    uuid: str
    code: str          # ESCO's own code, e.g. 2423.3
    isco: str          # the ISCO-08 unit group, e.g. 2423
    parent: int        # position of the broader ESCO occupation, -1 when it hangs from an ISCO group
    essential: tuple[int, ...]
    optional: tuple[int, ...]

    @property
    def uri(self) -> str:
        return "http://data.europa.eu/esco/occupation/" + self.uuid


@dataclass
class Match:
    occupation: int
    label: str          # the name that matched, as compared
    words: int          # how many of the title's words it covers
    title_words: int
    preferred: bool
    market: bool = False    # a title from market_titles.json, not one of ESCO's names
    exact: bool = True      # False: no name matched, only rare words of the title did
    standing: float = 1.0   # what this reading is worth against the title's best one

    @property
    def confidence(self) -> float:
        """The share of the title's words the name covers, halved when only some of its rare words matched."""
        return round(self.words / max(1, self.title_words) * (1.0 if self.exact else 0.5), 2)


@dataclass
class Suggestion:
    occupation: int
    score: float
    titles: list[tuple[str, str]] = field(default_factory=list)    # (CV title, name it matched)
    skills: list[str] = field(default_factory=list)


class Esco:
    def __init__(self, core: dict[str, Any], names: dict[str, dict[str, Any]], index: dict[str, Any],
                 market: dict[str, dict[str, list[str]]] | None = None, alone: Iterable[str] = ()):
        self.index = index
        self.market = market or {}
        self.alone = frozenset(title_key(t) for t in alone)     # titles of the market list that say a job only by themselves
        self.languages = tuple(sorted(names))
        self.occupations = [Occupation(i, row[0], row[1], row[2], row[3], tuple(row[4]), tuple(row[5]))
                            for i, row in enumerate(core["occupations"])]
        self.skill_types: list[str] = core["skills"]
        self.groups: list[str] = core["groups"]
        self.names = names
        uses = [0] * len(self.skill_types)
        for occ in self.occupations:
            for s in set(occ.essential + occ.optional):
                uses[s] += 1
        limit = max(3, GENERIC_SHARE * len(self.occupations))
        self.generic = {s for s, n in enumerate(uses) if n > limit}
        self._titles: dict[str, list[tuple[int, bool, bool]]] | None = None
        self._word_df: dict[str, int] = {}
        self._word_names: dict[str, list[str]] = {}
        self._jobs: dict[str, set[str]] = {}        # of each name, the word that is the job
        self._opens: dict[str, bool] = {}           # whether a name's language puts the job first
        self._longest: dict[str, int] = {}          # how many words the longest name that opens with this one has
        self._skills: dict[str, set[int]] | None = None
        self._skill_worth: dict[int, float] | None = None
        self._by_uuid = {o.uuid: o.index for o in self.occupations}
        self._by_code: dict[str, int] = {}
        for occ in self.occupations:
            self._by_code.setdefault(occ.code, occ.index)
        self._by_isco: dict[str, list[int]] = {}
        for occ in self.occupations:
            self._by_isco.setdefault(occ.isco, []).append(occ.index)

    @classmethod
    def load(cls, languages: Iterable[str] | None = None, directory: Path | None = None,
             market: Path | None = MARKET_FILE) -> Esco | None:
        """The packed ESCO files, with the names of these languages (all packed ones by default); None if absent.

        `market` is the file of titles ESCO lacks; None leaves them out."""
        directory = directory or DATA_DIR
        try:
            index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if index.get("title_keys") != TITLE_KEYS:     # packed for another version of the matcher
            return None
        core = read_json_gz(directory / "core.json.gz")
        if not isinstance(core, dict) or not core.get("occupations"):
            return None
        available = sorted(n[len("labels-"):-len(".json.gz")] for n in index.get("files", {}) if n.startswith("labels-"))
        wanted = [lang for lang in (languages or available) if lang in available]
        names = {lang: data for lang in wanted
                 if isinstance(data := read_json_gz(directory / f"labels-{lang}.json.gz"), dict)}
        listed: dict[str, Any] = {}
        if market is not None:
            try:
                listed = json.loads(market.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                listed = {}
        return cls(core, names, index, listed.get("titles", {}), listed.get("alone", ()))

    # ------------------------------------------------------------ names

    def name(self, occupation: int, language: str = "en") -> str:
        """The preferred name, in this language if it has one, else in English, else in any."""
        for lang in (language, "en", *self.languages):
            names = self.names.get(lang, {}).get("occupations", [])
            if occupation < len(names) and names[occupation]:
                return str(names[occupation])
        return self.occupations[occupation].code

    def labels(self, occupation: int, languages: Iterable[str] | None = None) -> list[str]:
        """Every name of an occupation in these languages as compared (`title_key`), preferred ones first."""
        out: list[str] = []
        for lang in languages or self.languages:
            for preferred, others in self.names.get(lang, {}).get("titles", [])[occupation:occupation + 1]:
                out += [key for key in [*preferred, *others] if key not in out]
        return out

    def market_labels(self, occupation: int, languages: Iterable[str] | None = None) -> list[str]:
        """The titles postings use for an occupation that ESCO lacks (market_titles.json), as compared."""
        by_language = self.market.get(self.occupations[occupation].code, {})
        out: list[str] = []
        for lang in languages or self.languages:
            out += [key for key in (title_key(t) for t in by_language.get(lang, [])) if key and key not in out]
        return out

    def skill_labels(self, skill: int, languages: Iterable[str] | None = None) -> list[str]:
        """A skill's names in these languages, in `canonical` form."""
        out: list[str] = []
        for lang in languages or self.languages:
            for label in self.names.get(lang, {}).get("skills", [])[skill:skill + 1]:
                out += [text for text in label if text not in out]
        return out

    def group_name(self, isco: str, language: str = "en") -> str:
        for lang in (language, "en"):
            names = self.names.get(lang, {}).get("groups", [])
            if isco in self.groups and self.groups.index(isco) < len(names) and names[self.groups.index(isco)]:
                return str(names[self.groups.index(isco)])
        return isco

    def find(self, key: str) -> int | None:
        """An occupation by its ESCO code ("2423.3"), UUID or URI."""
        key = key.strip().rsplit("/", 1)[-1]
        return self._by_uuid.get(key, self._by_code.get(key))

    def names_in(self, title: str) -> str:
        """The occupations a title names, as the feed writes them for the web app: their codes, the best first, after a
        "?" when the title does not say one for sure (`told`). "" for a title that names none.

        Reading a title takes the names of all the occupations in all the languages, seconds of a phone's time to put in
        order: the feed's builder does it once a night for everyone."""
        named = self.classify(title)
        codes = " ".join(self.occupations[m.occupation].code for m in named)
        return codes if told(named) is not None or not named else f"?{codes}"

    # ------------------------------------------------------------ what a title is

    def _title_index(self) -> dict[str, list[tuple[int, bool, bool]]]:
        """Every name, as compared, with its occupations: (occupation, preferred somewhere, from the market list)."""
        if self._titles is None:
            index: dict[str, list[tuple[int, bool, bool]]] = {}
            words_of: dict[str, list[str]] = {}       # a name comes back in many languages and for many occupations

            def add(written: str, lang: str, occ: int, preferred: bool, market: bool) -> None:
                first = lang in _JOB_FIRST
                for name in (written, *(_said_of_a_woman(written) if lang == "it" else ())):
                    key = _bare(name)
                    entries = index.get(key)
                    if entries is None:
                        words = key.split()
                        if len(key) < 3 or len(words) > TITLE_MAX_WORDS:
                            continue
                        words_of[key] = words
                        self._jobs[key] = {words[0 if first else -1]}
                        self._opens[key] = first
                        index[key] = [(occ, preferred, market)]
                        self._longest[words[0]] = max(len(words), self._longest.get(words[0], 0))
                        continue
                    self._jobs[key].add(words_of[key][0 if first else -1])
                    self._opens[key] = self._opens[key] and first
                    for i, (o, p, m) in enumerate(entries):
                        if o == occ:
                            entries[i] = (o, p or preferred, m or market)
                            break
                    else:
                        entries.append((occ, preferred, market))

            for lang in self.languages:
                for occ, (preferred, others) in enumerate(self.names[lang].get("titles", [])):
                    for key in preferred:
                        add(key, lang, occ, True, False)
                    for key in others:
                        add(key, lang, occ, False, False)
            # How many occupations each word names, and the names that have it: from ESCO only.
            df: dict[str, set[int]] = {}
            for key, entries in index.items():
                occs = [occ for occ, _, _ in entries]
                for word in set(words_of[key]):
                    if word in df:
                        self._word_names[word].append(key)
                        df[word].update(occs)
                    else:
                        self._word_names[word] = [key]
                        df[word] = set(occs)
            self._word_df = {word: len(named) for word, named in df.items()}
            for code, by_language in self.market.items():
                found = self.find(code)
                if found is None:
                    continue
                for lang, titles in by_language.items():
                    if lang in self.languages:
                        for title in titles:
                            add(title_key(title), lang, found, True, True)
            self._titles = index
        return self._titles

    def classify(self, title: str) -> list[Match]:
        """The occupations a job title names, best first.

        The longest run of the title's words that is a name of one, a market title before an ESCO name of
        the same length, and instead of ESCO's own readings of that very title ("enfermera" is a nurse, not a
        phlebotomist); a lone word that names many occupations ("Specialist") counts only as a market title.
        Of names of one length, one where the title says the job comes first: a "manutentore meccanico" is a
        maintenance worker before a car mechanic, as Italian opens with the job and English closes with it.
        No name, no occupation: `guess` has the weaker reading.
        """
        words = _bare(title_key(title)).split()
        index = self._title_index()
        longest = [self._longest.get(word, 0) for word in words]        # no name to look up where none opens
        for n in range(min(len(words), max(longest, default=0)), 0, -1):
            found: list[Match] = []
            aside: set[int] = set()      # occupations named by words that only say what kind of job it is
            for start in range(len(words) - n + 1):
                if longest[start] < n:
                    continue
                phrase = " ".join(words[start:start + n])
                generic = n == 1 and self._word_df.get(phrase, 0) >= GENERIC_TITLE_WORD
                entries = index.get(phrase, [])
                if any(market for _, _, market in entries):    # the market list corrects ESCO for this title
                    entries = [e for e in entries if e[2]]
                for occ, preferred, market in entries:
                    if (market or not generic) and all(m.occupation != occ for m in found):
                        found.append(Match(occ, phrase, n, len(words), preferred, market))
                        if start != (0 if self._opens.get(phrase) else len(words) - n):
                            aside.add(occ)
            if found:
                found.sort(key=lambda m: (not m.market, m.occupation in aside, not m.preferred,
                                          self.occupations[m.occupation].code.count("."),
                                          self.occupations[m.occupation].code))
                if found[0].preferred:
                    for m in found:
                        m.standing = 1.0 if m.preferred else OTHER_NAME
                return found
        return []

    def guess(self, title: str, limit: int = 5) -> list[Match]:
        """For a title no name matches: the occupations with the name most like it.

        A name must hold a word of the title that few occupations share. Of those, the closest is the one that
        has most of the title and little else, each word weighing more the fewer occupations it names, and
        where the title's word is the job: for "Medico", "medico specialista" and not "assistente medico".
        An occupation's own name comes before its others, and one called so by several names before one
        called so once.
        A hint to show as one, never an answer: evaluation/README.md has how often it is right.
        """
        index = self._title_index()     # counts how many occupations each word names
        words = list(dict.fromkeys(_bare(title_key(title)).split()))
        rare = [w for w in words if len(w) > 2 and 0 < self._word_df.get(w, 0) < GENERIC_TITLE_WORD]
        total = len(self.occupations)

        def weight(some: Iterable[str]) -> float:
            return sum(math.log(total / self._word_df[w]) for w in some if self._word_df.get(w))

        asked = weight(words)
        best: dict[int, tuple[float, str]] = {}
        named: dict[int, int] = {}
        for key in dict.fromkeys(name for word in rare for name in self._word_names[word]):
            has = set(key.split())
            shared = weight(w for w in words if w in has)
            likeness = 2 * shared / (asked + weight(has)) * (1.0 if self._jobs[key].intersection(words) else OTHER_NAME)
            for occ, preferred, _ in index[key]:
                named[occ] = named.get(occ, 0) + 1
                mine = likeness * (1.0 if preferred else 0.85)
                if mine > best.get(occ, (0.0, ""))[0]:
                    best[occ] = (mine, key)
        ranked = sorted(best, key=lambda o: (-round(best[o][0], 6), -named[o], self.occupations[o].code))[:limit]
        out = []
        for occ in ranked:
            shares = [w for w in words if w in best[occ][1].split()]
            out.append(Match(occ, " ".join(shares), len(shares), len(words), False, exact=False,
                             standing=best[occ][0] / best[ranked[0]][0]))
        return out

    def respelled(self, title: str) -> str:
        """A title with its misspelt words put right, "infermeire" as "infermiere"; "" when there is nothing to put right.

        Only a word of five letters or more that no name has, for the one most like it of those that open alike, and the
        commonest of two. A word a single name has gives way to one twenty times as common: ESCO misspells too, "enginer".
        """
        self._title_index()
        uses = self._word_df
        out, mended = [], False
        for word in _bare(title_key(title)).split():
            if len(word) >= 5 and uses.get(word, 0) <= 1:
                least = 20 if uses.get(word) else 1
                near = [w for w, n in uses.items() if n >= least and w[:1] == word[:1] and abs(len(w) - len(word)) <= 2]
                like = difflib.get_close_matches(word, near, n=5, cutoff=0.8)
                if like:
                    word = max(like, key=lambda w: (round(difflib.SequenceMatcher(None, w, word).ratio(), 2), uses[w]))
                    mended = True
            out.append(word)
        return " ".join(out) if mended else ""

    def proximity(self, a: int, b: int) -> float:
        """1 for the same occupation, then by how much of the ISCO code and the ESCO tree they share."""
        if a == b:
            return 1.0
        oa, ob = self.occupations[a], self.occupations[b]
        if oa.parent == b or ob.parent == a:
            return 0.9
        for digits, value in ((4, 0.75), (3, 0.5), (2, 0.25)):
            if oa.isco[:digits] == ob.isco[:digits] and len(oa.isco) >= digits:
                return value
        return 0.0

    def siblings(self, occupation: int) -> list[int]:
        """The other occupations of the same ISCO unit group, its own narrower ones apart."""
        return [o for o in self._by_isco.get(self.occupations[occupation].isco, [])
                if o != occupation and self.occupations[o].parent != occupation]

    def children(self, occupation: int) -> list[int]:
        return [o.index for o in self.occupations if o.parent == occupation]

    def alike(self, occupation: int) -> list[float]:
        """How much of its work every occupation shares with this one, 0 to 1: the cosine of their skills, an optional
        one counting half and a skill few occupations have counting more. ESCO's tree does not say it: the bid manager
        is filed beside the marketing manager with nothing in common, the chef in another major group than the cook."""
        if self._skill_worth is None:
            uses = Counter(s for o in self.occupations for s in {*o.essential, *o.optional})
            self._skill_worth = {s: math.log(len(self.occupations) / n) ** 2 for s, n in uses.items()}
        worth = self._skill_worth
        this = self.occupations[occupation]
        mine = {**dict.fromkeys(this.optional, 0.5), **dict.fromkeys(this.essential, 1.0)}
        size = math.sqrt(sum(share * share * worth[s] for s, share in mine.items()))
        out = []
        for other in self.occupations:
            theirs = {**dict.fromkeys(other.optional, 0.5), **dict.fromkeys(other.essential, 1.0)}
            common = sum(share * mine[s] * worth[s] for s, share in theirs.items() if s in mine)
            out.append(common / size / math.sqrt(sum(share * share * worth[s] for s, share in theirs.items()))
                       if common else 0.0)
        return out

    def skills_named(self, text: str) -> dict[int, str]:
        """The skills a canonical text names, generic ones left out, each with the words that named it."""
        if self._skills is None:
            index: dict[str, set[int]] = {}
            for lang in self.languages:
                for skill, names in enumerate(self.names[lang].get("skills", [])):
                    if skill in self.generic:
                        continue
                    longest = KEYWORD_MAX_WORDS if self.skill_types[skill] == "knowledge" else SKILL_MAX_WORDS
                    for key in names:
                        if len(key) >= 3 and key.count(" ") < longest:
                            index.setdefault(_stem(key), set()).add(skill)
            self._skills = index
        found: dict[int, str] = {}
        for phrase in ngrams(text, KEYWORD_MAX_WORDS):
            for skill in self._skills.get(_stem(phrase), ()):
                found.setdefault(skill, phrase)
        return found

    def keywords(self, skills: Iterable[int], languages: Iterable[str]) -> list[str]:
        """Skill names short enough to appear in a posting as written; generic skills and ordinary words left out."""
        langs = list(languages)
        out: list[str] = []
        for skill in skills:
            if skill in self.generic:
                continue
            longest = KEYWORD_MAX_WORDS if self.skill_types[skill] == "knowledge" else SKILL_MAX_WORDS
            for key in self.skill_labels(skill, langs):
                if len(key) >= 3 and key.count(" ") < longest and key not in _ORDINARY and key not in out:
                    out.append(key)
        return out


# ---------------------------------------------------------------- a CV, read as occupations


def _cv_titles(profile: dict[str, Any]) -> list[tuple[str, float]]:
    """The job titles a profile claims, with a weight: what it targets and its latest role weigh most."""
    titles: list[tuple[str, float]] = []
    for title in (profile.get("preferences", {}).get("target_titles") or []):
        titles.append((str(title), 1.2))
    for part in str(profile.get("identity", {}).get("headline", "")).split("|"):
        if part.strip():
            titles.append((part.strip(), 1.0))
    weight = 1.0
    for role in profile.get("experience", []):
        if role.get("title"):
            titles.append((str(role["title"]), weight))
            weight = max(0.3, weight * 0.75)
    return titles


def _cv_text(profile: dict[str, Any]) -> str:
    parts: list[str] = [str(s) for s in profile.get("summaries", {}).values()]
    for group in profile.get("skill_groups", {}).values():
        parts += [str(item) for item in group.get("items", [])]
    projects = profile.get("projects") or {}
    items = projects.get("items", []) if isinstance(projects, dict) else projects
    for role in [*profile.get("experience", []), *items]:
        if not isinstance(role, dict):
            continue
        parts += [str(role.get("title", "")), str(role.get("stack", ""))]
        parts += [str(b.get("text", "") if isinstance(b, dict) else b) for b in role.get("bullets", [])]
    parts += [str(c) for c in profile.get("certifications", [])]
    return canonical(" \n ".join(parts))


# What a job is made of, in the words its names and a CV use: a few skills of any laboratory are also those of the
# footwear quality technician, and who never named a shoe is not one.
_MATERIALS = tuple(re.compile(p, re.I) for p in (
    r"footwear|shoe|calzatur|scarp", r"leather|pellett|pelle\b|tann(?:ing|er)|conci(?:a|ator)", r"textile|tessil|tessut",
    r"tobacco|tabacc", r"clothing|garment|apparel|abbigliament|sartor", r"fish(?:ery|ing)|aquacultur|pesc[ah]|acquacoltur"))


def _never_named(esco: Esco, occupation: int, cv: str) -> bool:
    """Whether the occupation works a material that the CV never names."""
    name = esco.name(occupation, "en")
    return any(m.search(name) and not m.search(cv) for m in _MATERIALS)


_AND = re.compile(r"\s*[/,+&]\s*|\s+(?:e|ed|and|et|y|und|en|och|og|i)\s+", re.I)


def _readings(esco: Esco, title: str) -> list[Match]:
    """The occupations a CV's title names. One that joins two jobs is read as the two of them: the longest name in
    "Massaggiatrice e operatrice spa" is the spa attendant's, and alone it would hide the masseur."""
    each = [esco.classify(part) for part in _AND.split(title.strip()) if part]
    if len(each) == 2 and all(each):
        return list({m.occupation: m for matches in reversed(each) for m in matches[:2]}.values())
    return esco.classify(title)[:3]


def suggest(esco: Esco, profile: dict[str, Any], limit: int = 8) -> list[Suggestion]:
    """The occupations a CV points to, best first, each with the titles and skills that earned it.

    Titles weigh 65%: each CV title adds its weight times the share of its
    words the occupation's name covers (half that for a title no name
    matches, read by `guess`: the person picks from this list), less for a
    reading that is worse than the title's best. Skills weigh 35%: two points for an
    essential skill the CV names, one for an optional one, eight points for
    the full share. Generic skills earn nothing.
    """
    found: dict[int, Suggestion] = {}
    title_points: dict[int, float] = {}
    for title, weight in _cv_titles(profile):
        for match in _readings(esco, title) or esco.guess(title)[:3]:   # a guess counts half
            points = weight * match.confidence * match.standing
            title_points[match.occupation] = title_points.get(match.occupation, 0.0) + points
            found.setdefault(match.occupation, Suggestion(match.occupation, 0.0)).titles.append((title, match.label))
    cv = _cv_text(profile)
    names_of = esco.skills_named(cv)
    named = set(names_of)
    for occ in esco.occupations:
        essential = named.intersection(occ.essential)
        optional = named.intersection(occ.optional) - essential
        skill_share = min(1.0, (2 * len(essential) + len(optional)) / 8)
        title_share = min(1.0, title_points.get(occ.index, 0.0))
        if not title_share and len(essential) + len(optional) < 3 or _never_named(esco, occ.index, cv):
            continue
        entry = found.setdefault(occ.index, Suggestion(occ.index, 0.0))
        entry.score = round(0.65 * title_share + 0.35 * skill_share, 3)
        entry.skills = sorted({names_of[s] for s in essential | optional})
    ranked = sorted(found.values(), key=lambda s: (-s.score, -title_points.get(s.occupation, 0.0),
                                                   esco.occupations[s.occupation].code))
    return [s for s in ranked if s.score > 0][:limit]


def search_languages(profile: dict[str, Any]) -> list[str]:
    """English, the languages the profile speaks, and those of the countries it searches."""
    langs = ["en"] + [str(lang.get("code", "")) for lang in profile.get("languages", []) if isinstance(lang, dict)]
    for country in profile.get("preferences", {}).get("countries_allowed") or []:
        langs += COUNTRY_LANGUAGES.get(str(country).upper(), ())
    return list(dict.fromkeys(lang for lang in langs if re.fullmatch(r"[a-z]{2}", lang)))


# How much work two occupations share (`Esco.alike`) for one to be, to who does the other: the same job by another
# name or a kind of it; a job next to it, when ISCO files the two together and when it does not; another job.
KIND_OF, NEAR_IN_GROUP, NEAR, ANOTHER = 0.3, 0.1, 0.5, 0.1
# Below this a title that names a job names one with nothing in common: the software developer for a data analyst (0.04),
# not the financial analyst for an accountant (0.09).
FOREIGN = 0.05

# Families ESCO makes one: it files the sales manager under the marketing manager and gives them the same skills, the area
# sales manager among the shop managers, and who looks for laundered money among the accountants. Who looks for one job is
# not looking for the other. The category manager stays near both of the first two. A code with a star stands for all the
# codes below it too.
_APART = (
    (("1221.4", "1221.3.2.1", "1221.3.2.1.4"),                          # commerce, sales, sales online
     ("1221.3", "1221.3.2", "1221.3.3", "1221.5", "2432.5")),           # marketing, promotion, communities
    (("1420.6",), ("1420.1*", "1420.2*", "1420.4*", "1420.5*")),      # an area's sales, a shop
    (("2411.1.9",), ("2411.1", "2411.1.1", "2411.1.2", "2411.1.4", "2411.1.5", "2411.1.7", "2411.1.8",
                     "2411.1.12")),                                      # money laundering and fraud, the accounts
)

# ISCO's groups of the jobs it files nowhere else: the radiographer is there with the occupational therapist, the project
# manager with the security manager. Being filed together says nothing of two jobs in these.
_LEFTOVERS = ("9", "3435")

# Work only who holds the licence may do, by ISCO group: the care worker's skills are half the nurse's, the nurse's job is
# still not theirs. Doctors of both groups are one. Who has a licence sees the jobs next to it as anyone does.
_LICENSED = {"2211": "doctor", "2212": "doctor", "2221": "nurse", "2222": "midwife", "2250": "vet", "2261": "dentist",
             "2262": "pharmacist", "2264": "physiotherapist", "2265": "dietitian", "2266": "speech therapist",
             "2267": "optometrist", "2611": "lawyer", "2612": "judge", "2634": "psychologist"}

# A word in the names of this many occupations, less than this share of them near the job searched, does not say the job
# by itself: "architect" is in 17 names, 4 of buildings. It counts when the title has nothing else (`score.title_parts`).
SAYS_LITTLE_IN, SAYS_LITTLE_SHARE = 12, 0.35

# Names ESCO gives an occupation that name no job, or a hundred: any of them would fill the list with other jobs. ESCO's
# "steward" and "hôtesse" fly; the postings' wash dishes and stand at a shop's door.
_NO_NAME = frozenset(("apprentice", "ayudante", "azafata", "commander", "conseiller", "conseillere",
                      "development engineer", "engineering manager", "field engineer", "hostess", "hotesse",
                      "import", "ingenieur", "mozo", "obsluha", "patron", "sen", "service manager", "speaker",
                      "steward", "system engineer", "team manager", "technical support", "tournant"))

# Words ESCO lists among the further names of a skill ("scale" is a drawing's) that any posting has. Chosen by hand among
# the commonest in 11,600 texts of the feed of 22 December 2026: "data" is in half of them, "scale" in a third. Two of
# them were enough to send a financial controller's job to a civil engineer.
_ORDINARY = frozenset("""
    absorb access accompany administration argument avec balance bas beratung board bon box boxen brainstorm
    brainstorming brands breaking call cap choose clean collections color colour communicatie communicating
    communication computer comunicacao comunicacion comunicare comunicazione conduct confidence consultation
    consultations conversation cooperate coordination copying correspondence craft crafting craftsmanship
    current data debate decide decider delight deployment design detect did dies durchsetzungsvermogen dust
    ecosystems email empathise end energy engineering equipment ethics ethique form forma formati frames gold
    google grundlag haar har hearing highlighting histoire historie history http idiomas innovate instrument
    integrity interaccion interaction interview kant kommunikasjon kommunikation komunikace komunikacia
    komunikacja language lassen latin lecture less light literature logic lov machines marken mastering
    measurement mechanisms mindfulness moral morale multitasking operation ort par paris patterns pelo plan pole
    politica political politics politique pragen prediction press processes puzzle qualitatsstandards quel rad
    recovery reflexion relax reporting reproduction reserve resistance rights sad sai salt scale scratch
    security separation signing silver sizes sounds source space standard storia survey sustainability tailoring
    tal teambuilding tec term terminology texture tie titoli unity valores vocabulary wild
""".split())

# How other jobs are written around a word that is a job by itself. ESCO knows "chef de projet" but not every other one.
_GOES_ON = {"chef": ("chef de", "chef d", "chef du", "chef des", "chef cheffe de", "chef cheffe d", "chef ou cheffe de",
                     "chef ou cheffe d", "chef barman", "chef for", "chef inom", "chef till"),
            "advocate": ("developer advocate", "customer advocate", "designer advocate"),
            "farmaceutica": ("industria farmaceutica",),
            "maitre": ("maitre chocolatier", "maitre d oeuvre", "maitre d ouvrage", "maitre de conference")}


def _in_family(code: str, family: tuple[str, ...]) -> bool:
    return any(code == c.rstrip("*") or (c.endswith("*") and code.startswith(f"{c[:-1]}.")) for c in family)


def _alike(esco: Esco, occupations: list[int]) -> list[float]:
    """The work each occupation shares with the nearest of these, none where ESCO's skills say more than the job does."""
    alike = [max(row) for row in zip(*(esco.alike(o) for o in occupations), strict=True)]
    codes = {esco.occupations[o].code for o in occupations}
    for pair in _APART:
        for one, other in (pair, pair[::-1]):
            if any(_in_family(c, one) for c in codes) and not any(_in_family(c, other) for c in codes):
                alike = [0.0 if _in_family(esco.occupations[o].code, other) else share for o, share in enumerate(alike)]
    held = {None, *(_LICENSED.get(code[:4]) for code in codes)}
    return [share if _LICENSED.get(esco.occupations[o].code[:4]) in held else 0.0 for o, share in enumerate(alike)]


def _track_titles(esco: Esco, occupations: list[int], langs: list[str]) -> dict[str, list[str]]:
    """The titles a track looks for, and those that hide them.

    strong: the names of the occupations and of their kinds. good: those of the jobs near them, by the work they share.
    A name that belongs to another occupation (its preferred or its market name) counts for that one: "steward" is
    a further name of the waiter, but it is the steward's. others: the longer names of other jobs with one of these words
    in them, which `title_rule` reads as that job. alone: the words of `strong` and `good` that say the job only when the
    title says nothing else.
    """
    alike = _alike(esco, occupations)
    below = {c for o in occupations for c in esco.children(o) if alike[c] >= KIND_OF}
    own = list(dict.fromkeys([*occupations, *sorted(below)]))
    group = {s for o in occupations for s in [*esco.siblings(o), *esco.children(o)]
             if not esco.occupations[o].isco.endswith(_LEFTOVERS)}
    near = [o for o in range(len(alike)) if o not in own and alike[o] >= (NEAR_IN_GROUP if o in group else NEAR)]
    rank = {**dict.fromkeys(near, 1), **dict.fromkeys(own, 0)}

    names = {o: list(dict.fromkeys([*esco.labels(o, langs), *esco.market_labels(o, langs)])) for o in rank}
    wanted = {t for listed in names.values() for t in listed}
    # Who else has each name: as its own, or among the further ones.
    owners: dict[str, set[int]] = {}
    sharers: dict[str, set[int]] = {}
    alone = {t for t in wanted if " " not in t}
    # The longer ones by their first word: "protection officer" is in "data protection officer" as "chef" is in "chef de projet".
    phrases: dict[str, list[str]] = {}
    for t in wanted - alone:
        phrases.setdefault(t.split(" ", 1)[0], []).append(f" {t} ")
    first = phrases.keys()

    def holds(key: str, words: list[str]) -> bool:
        if not alone.isdisjoint(words):
            return True
        return not first.isdisjoint(words) and any(t in f" {key} " for w in words if w in first for t in phrases[w])

    others: dict[str, None] = {}
    little: set[str] = set()                  # the words that say little in one of the languages read
    for lang in langs:
        having: dict[str, set[int]] = {}
        for occ, (preferred, further) in enumerate(esco.names.get(lang, {}).get("titles", [])):
            far = occ not in rank and alike[occ] < ANOTHER
            for key in (*preferred, *further):
                if " " not in key:
                    if key in alone:
                        having.setdefault(key, set()).add(occ)
                    continue
                words = key.split()
                if not alone.isdisjoint(words):
                    for word in alone.intersection(words):
                        having.setdefault(word, set()).add(occ)
                if far and key not in wanted and holds(key, words):
                    others[key] = None
            for key in preferred:
                if key in wanted:
                    owners.setdefault(key, set()).add(occ)
            for key in further:
                if key in wanted:
                    sharers.setdefault(key, set()).add(occ)
        little.update(word for word, occs in having.items() if len(occs) >= SAYS_LITTLE_IN
                      and sum(alike[o] >= ANOTHER for o in occs) < SAYS_LITTLE_SHARE * len(occs))
    held = {_LICENSED.get(esco.occupations[o].code[:4]) for o in occupations}
    reserved: set[str] = set()                # what the market calls who holds a licence that this job does not
    for occ_code, by_language in esco.market.items():
        owner = esco.find(occ_code)
        if owner is not None:
            written = {title_key(t) for lang in langs for t in by_language.get(lang, [])}
            for key in wanted & written:
                owners.setdefault(key, set()).add(owner)
            if _LICENSED.get(occ_code[:4]) not in {None, *held}:
                reserved |= written
            if owner not in rank and alike[owner] < ANOTHER:
                others.update((key, None) for key in sorted(written - wanted) if " " in key and holds(key, key.split()))

    strong: dict[str, None] = {}
    good: dict[str, None] = {}
    for occ in [*own, *near]:
        market = set(esco.market_labels(occ, langs))
        for key in names[occ]:
            words = key.split()
            if key in _NO_NAME or key in reserved:
                continue
            if len(words) > 1 and words[0] in _JOINING and key not in market:         # "in operations", not "van driver"
                continue
            if rank[occ] and len(key) < 4:                                        # "sef", "sen": a word of something else
                continue
            whose = owners.get(key, set())
            best = min((rank[o] for o in whose if o in rank), default=2)
            if rank[occ] == 0 and (best == 0 or not whose):
                strong[key] = None
            elif best < 2 or (rank[occ] == 1 and not whose and sharers.get(key, set()) <= rank.keys()):
                good[key] = None
    for word, longer in _GOES_ON.items():
        if word in strong or word in good:
            others.update(dict.fromkeys(longer))
    # A title the market list gives the occupation says it, "medico" is a doctor, but for the few it marks itself.
    little -= {t for o in own for t in esco.market_labels(o, langs)} | _GOES_ON.keys()
    little |= esco.alone
    return {"strong": list(strong), "good": [t for t in good if t not in strong], "weak": [], "avoid": [],
            "others": [t for t in others if t not in strong and t not in good],
            "alone": sorted(little & (strong.keys() | good.keys()))}


def told(named: list[Match]) -> int | None:
    """The occupation a title says for sure, of those `Esco.classify` read in it.

    One word of a longer title is no job (a "Principal Engineer" is not a headteacher), nor is a name that says too
    little: neither is enough to call a posting this job's or another's."""
    if named and named[0].words >= min(2, named[0].title_words) and named[0].label not in _NO_NAME:
        return named[0].occupation
    return None


class Nearness:
    """How near the job a title names is to the occupations searched. Many postings share a title: each is read once."""

    def __init__(self, esco: Esco, occupations: Iterable[int]) -> None:
        self.esco = esco
        self._near = _alike(esco, list(occupations))
        self._read: dict[str, tuple[float, int | None]] = {}

    def _of(self, title: str, codes: str | None) -> tuple[float, int | None]:
        if title not in self._read:
            if codes is None:                      # a feed of before it said them
                named = self.esco.classify(title)
                occupations, sure = [m.occupation for m in named], told(named)
            else:
                occupations = [o for o in map(self.esco.find, codes.lstrip("?").split()) if o is not None]
                sure = occupations[0] if occupations and not codes.startswith("?") else None
            self._read[title] = max((self._near[o] for o in occupations), default=0.0), sure
        return self._read[title]

    def of(self, title: str, codes: str | None = None) -> float:
        """The share of its work with the nearest of them (`Esco.alike`); 0 for a title that names no job. `codes`: what
        `Esco.names_in` says of it, when the feed has it."""
        return self._of(title, codes)[0]

    def another(self, title: str, codes: str | None = None) -> int | None:
        """The occupation the title names, when it has nothing to do with any of them."""
        near, occupation = self._of(title, codes)
        return occupation if near < FOREIGN else None


def track_for(esco: Esco, occupations: list[int], languages: Iterable[str],
              base: dict[str, Any] | None = None) -> dict[str, Any]:
    """A positioning track for these occupations, in the shape of tracks.json.

    Titles: see `_track_titles`. Keywords: short names of their
    essential skills (must-have) and optional skills (nice-to-have); the
    knowledge their unit group shares is the domain. `base` lends the parts
    that are about the CV, not the occupation (sections, skill groups).
    """
    langs = list(dict.fromkeys(["en", *languages]))
    main = occupations[0]
    own = list(dict.fromkeys(o for occ in occupations for o in [occ, *esco.children(occ)]))
    near = [o for occ in occupations for o in esco.siblings(occ) if o not in own]
    essential = [s for o in occupations for s in esco.occupations[o].essential]
    optional = [s for o in occupations for s in esco.occupations[o].optional]
    group_knowledge = [s for o in [*own, *near] for s in esco.occupations[o].essential
                       if esco.skill_types[s] == "knowledge"]
    must = esco.keywords(essential, langs)
    nice = [k for k in esco.keywords(optional, langs) if k not in must]
    domain = [k for k in esco.keywords(group_knowledge, langs) if k not in must]
    base = base or {}
    slug = re.sub(r"[^a-z0-9]+", "_", canonical(esco.name(main))).strip("_")[:40]
    return {
        "id": f"esco_{slug}",
        "label": esco.name(main).capitalize(),
        "summary_key": base.get("summary_key", ""),
        "sections": base.get("sections", ["summary", "skills", "experience", "projects", "education",
                                          "additional", "languages"]),
        "skill_groups": base.get("skill_groups", []),
        "cover_angle": base.get("cover_angle", ""),
        "titles": _track_titles(esco, occupations, langs),
        "must_have_any": must,
        "must_have_target": 3,
        "nice_to_have": nice,
        "nice_to_have_target": 4,
        "domain": domain,
        "domain_target": 2,
        "anti": [],
        "esco": {"occupations": [esco.occupations[o].code for o in occupations],
                 "uris": [esco.occupations[o].uri for o in occupations],
                 "languages": langs, "version": esco.index.get("version", ""),
                 "built": esco.index.get("built", "")},
    }
