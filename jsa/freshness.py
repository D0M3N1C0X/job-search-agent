"""Is a posting real, current and from the employer? Signals, read from facts.

A job board full of roles nobody is hiring for wastes the one thing a person
looking for work cannot spare. None of these signals decides anything on its
own, and none is a guess about intent; each is a fact the person should see
before spending an hour:

- **age**: days since the board says it was published (or since it was first
  seen, when the board does not say);
- **verified**: when it was last seen on the employer's own board;
- **reposted**: it vanished from the board and came back, more than once;
- **evergreen**: it says it is a talent pool, an open application or a role
  that is "always" open, not a vacancy;
- **agency**: an intermediary posting for an employer it does not name.
"""

from __future__ import annotations

import re
from typing import Any

from .util import days_between

FRESH_DAYS = 14
RECENT_DAYS = 45
REPOSTED_AT = 2          # back on the board at least this many times

# In the title, these words make the posting a pool rather than a vacancy. In the
# body only an explicit statement counts: "join our talent community" in a footer
# is on half the real vacancies in Europe.
_EVERGREEN_TITLE = re.compile(
    r"talent[ -]?(?:pool|community|network|pipeline)\b|(?:general|open|initiative) application|"
    r"\b(?:speculative|unsolicited|spontaneous)\b|future (?:career )?(?:opportunit|openings|vacancies|roles)|"
    r"expressions? of interest|register your interest|"
    r"initiative?bewerbung|\binitiativ (?:bewerben|legal)\b|blindbewerbung|spontanbewerbung|"
    r"(?:candidatura|autocandidatura) spontanea|autocandidatura|candidatures? spontan[ée]es?|\bvivier\b|"
    r"candidatura espont[áaâ]nea|aplikacja spontaniczna|(?:open|spontane) sollicitatie|open solliciteren|"
    r"åpen søknad|åben ansøgning|\buopfordret\b|spontan(?:an)?sökan|öppen ansökan|avoin (?:hakemus|haku)\b",
    re.I,
)
_EVERGREEN_TEXT = re.compile(
    r"(?:this|it) is an? (?:evergreen|pipeline) (?:role|position|posting|requisition|opening)|"
    r"not (?:tied to|linked to|for) an? (?:specific|current|open|active) (?:vacancy|opening|role|position)|"
    r"there is no (?:current|specific) (?:vacancy|opening)|we are building (?:a|our) talent (?:pool|pipeline)|"
    r"keine konkrete (?:stelle|vakanz)|nessuna posizione (?:aperta|specifica) al momento",
    re.I,
)
_AGENCY = re.compile(
    r"on behalf of (?:our|a|one of our) (?:client|customer|partner)|our client,? (?:a|an|is|based)|"
    r"for (?:a|our) (?:leading |well[- ]known |global |international )?client\b|"
    r"im auftrag (?:unseres|eines) (?:kunden|mandanten)|für unseren (?:kunden|mandanten)|"
    r"per conto di (?:un |una )?(?:nostro |nostra |importante )?(?:cliente|azienda)|"
    r"per (?:importante |nota )?azienda cliente|il nostro cliente,? (?:è|e'|un|una|leader|operante)|"
    r"pour le compte de (?:notre|l'un de nos) client|notre client,? (?:est|un|une|leader|spécialisé)|"
    r"para (?:importante|una importante|nuestro) (?:empresa|cliente)|nuestro cliente,? (?:es|un|una|empresa|líder)|"
    r"dla naszego klienta|nasz klient,? (?:to|jest)|voor (?:onze|een) (?:klant|opdrachtgever)|onze opdrachtgever",
    re.I,
)
_AGENCY_NAME = re.compile(
    r"\b(?:recruitment|recruiting|staffing|personnel|personalberatung|personaldienstleist|headhunt|"
    r"executive search|talent solutions|zeitarbeit|interim)\b",
    re.I,
)


def signals(job: Any, *, reopened: int = 0, today: str | None = None) -> dict[str, Any]:
    """The freshness and trust facts of one posting, for the page and the feed."""
    posted = (getattr(job, "posted_at", "") or "")[:19]
    first_seen = getattr(job, "first_seen", "") or ""
    age = days_between(posted, today) if posted else None
    age_from = "posted"
    if age is None or age < 0:
        age, age_from = days_between(first_seen, today), "first_seen"
    text = "\n".join(filter(None, [getattr(job, "title", ""), getattr(job, "description", "")]))
    flags: list[str] = []
    if reopened >= REPOSTED_AT:
        flags.append("reposted")
    if _EVERGREEN_TITLE.search(getattr(job, "title", "") or "") or _EVERGREEN_TEXT.search(text):
        flags.append("evergreen")
    if _AGENCY.search(text) or _AGENCY_NAME.search(getattr(job, "company", "") or ""):
        flags.append("agency")
    if age is None:
        label = "unknown"
    elif age <= FRESH_DAYS:
        label = "fresh"
    elif age <= RECENT_DAYS:
        label = "recent"
    else:
        label = "old"
    return {
        "age_days": age,
        "age_from": age_from,
        "label": label,
        "verified": (getattr(job, "last_seen", "") or "")[:10],
        "open": not getattr(job, "closed_at", ""),
        "reopened": reopened,
        "flags": flags,
    }
