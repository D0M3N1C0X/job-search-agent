"""Lead people, and search engines, to the pages of tools/jobs_page.py from the pages that were there before.

Those pages are committed; the ones they lead to exist only on the built site, on a night with a feed. So the committed
pages keep a place, `<!-- lavoro:home -->` (or nav, missing, the code of a country: build_site.jobs_place), which the
build fills with links, or empties: docs/ alone has no dead link.
"""
from __future__ import annotations

import re
from html import escape as e
from pathlib import Path
from typing import Any

import build_jobs as data
import build_site as site
from jobs_page import FOLDER, Site, job_links, openings, some, there

PLACE = re.compile(r"[ \t]*<!-- lavoro:(\w+) -->\n?")
JOBS = 12           # jobs on the home page and on a country's guide; their own pages have them all
COUNTRIES = 9


def home(s: Site) -> str:
    most = sorted(s.by_job, key=lambda j: (-sum(p.count for p in s.by_job[j]), j))[:JOBS]
    total = sum(p.count for same in s.by_job.values() for p in same)
    lands = sorted(s.by_country, key=lambda c: (-sum(p.count for p in s.by_country[c]), c))[:COUNTRIES]
    countries = "".join(f'<a href="{FOLDER}/{data.path_of(c)}/">{e(data.name(c))}</a>' for c in lands)
    return f"""<section class="wrap byjob" aria-labelledby="byjob-h">
  <div class="head"><h2 id="byjob-h">Le offerte, mestiere per mestiere</h2><p>{openings(total)} per {some(len(s.by_job), 'mestiere', 'mestieri')} in {some(len(s.by_country), 'Paese', 'Paesi')}, trovate il {s.day} sulle pagine delle aziende.</p></div>
  <ul class="j-list">{job_links([s.by_job[j][0].job for j in most], s, f"{FOLDER}/")}</ul>
  <div class="guides-row"><span>Per Paese</span>{countries}<a class="all" href="{FOLDER}/">Tutti i mestieri e i Paesi</a></div>
</section>
"""


def guide(country: str, s: Site) -> str:
    """The jobs of one country, on its guide."""
    same = s.by_country.get(country, [])
    if not same:
        return ""
    where, total = data.COUNTRIES[country], sum(p.count for p in same)
    known = ("Abbiamo riconosciuto un mestiere" if len(same) == 1 else f"Abbiamo riconosciuto {len(same)} mestieri")
    return f"""<section class="wrap g-sec g-jobs"><h2>Offerte {where}</h2>
<p class="sub">{known} in {openings(total)}, trovate il {s.day}. Scegli il tuo e leggi gli annunci.</p>
<ul class="j-list">{there([p.job for p in same[:JOBS]], country, s, f"../{FOLDER}/")}</ul>
<p class="ctas"><a class="btn btn-line" href="../{FOLDER}/{data.path_of(country)}/">Tutti i lavori {where}</a></p></section>
"""


def fill(out: Path, s: Site | None) -> int:
    """Fill the places kept in the pages at `out`, or empty them when there are no pages of jobs; how many were filled."""
    filled = 0

    def links(match: re.Match[str], up: str) -> str:
        nonlocal filled
        name = match.group(1)
        if s is None:
            return ""
        text = (home(s) if name == "home" else
                f'    <a class="lnk" href="{up}{FOLDER}/">Offerte</a>\n' if name == "nav" else
                f'      <a class="btn btn-line" href="{site.SITE}/{FOLDER}/">Le offerte, mestiere per mestiere</a>\n' if name == "missing" else
                guide(name, s))
        filled += bool(text)
        return text.replace(" €", "\u00a0€")

    for page in sorted(out.rglob("*.html")):
        rel = page.relative_to(out)
        if rel.parts[0] == FOLDER:
            continue
        html = page.read_text(encoding="utf-8")
        if "<!-- lavoro:" in html:
            up = "../" * (len(rel.parts) - 1)
            page.write_text(PLACE.sub(lambda m, up=up: links(m, up), html), encoding="utf-8")
    return filled


def mark(where: dict[str, Any], s: Site) -> None:
    """Say in feed/where.json which cells have a page, for the comparison to open it."""
    for same in s.by_job.values():
        for p in same:
            same[0].job["in"][p.country]["page"] = 1
    where["pages"] = {country: data.path_of(country) for country in sorted(s.by_country)}
