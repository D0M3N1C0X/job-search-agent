"""How the pages of tools/build_jobs.py are written and drawn: the words, the styles, the markup.

Italian only: they are for Italians who move. Complete without JavaScript, because there is none: a page opens at once,
and a search engine reads what a person reads. The board is a station's: the day each posting went up stands where the
time of departure does.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterable
from html import escape as e
from pathlib import Path
from typing import Any
from urllib.parse import quote

import build_jobs as data
import build_site as site
import where_page
from build_where import ENOUGH, FEW, PAY, READS, Tally, slug

from jsa.esco import Esco

FOLDER = "lavoro"
BOARD = 8            # countries on the first page's board
SHOWN = 10        # rows open on arrival; the others are one touch away
MONTHS = "GEN FEB MAR APR MAG GIU LUG AGO SET OTT NOV DIC".split()
WORDS = where_page.COPY["it"]["words"]
SPOKEN = {
    "bg": "bulgaro", "cs": "ceco", "da": "danese", "de": "tedesco", "el": "greco", "en": "inglese", "es": "spagnolo", "et": "estone",
    "fi": "finlandese", "fr": "francese", "hr": "croato", "hu": "ungherese", "it": "italiano", "lt": "lituano", "lv": "lettone",
    "nl": "olandese", "no": "norvegese", "pl": "polacco", "pt": "portoghese", "ro": "romeno", "sk": "slovacco", "sl": "sloveno",
    "sr": "serbo", "sv": "svedese", "is": "islandese", "uk": "ucraino", "ga": "irlandese", "mt": "maltese",
}
# The areas of the index, each from the job of relocation/where_jobs.json it starts at.
AREAS = (
    ("Sanità e assistenza", "Infermiere"), ("Laboratorio, ricerca e scuola", "Tecnico di laboratorio"),
    ("Cucina, sala e alberghi", "Cuoco"), ("Negozi, vendite e clienti", "Commesso"), ("Informatica", "Sviluppatore software"),
    ("Gestione, conti e uffici", "Product manager"), ("Ingegneria, qualità e acquisti", "Architetto"),
    ("Cantiere, officina e fabbrica", "Capocantiere"), ("Magazzino, trasporti e servizi", "Magazziniere"),
)

CSS = """
/* The pages of jobs abroad: everything else they wear is the home page's and the comparison's. */
.j-crumbs{display:flex;flex-wrap:wrap;gap:4px 10px;padding-top:26px;font-size:15px;color:var(--muted)}
.j-crumbs a{color:var(--body);font-weight:600;text-underline-offset:3px}
.j-crumbs>*+*::before{content:"/";margin-right:10px;color:var(--muted);font-weight:400;display:inline-block}
.j-hero{padding-top:14px;padding-bottom:28px;display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:18px 48px;align-items:end}
.j-index .j-hero{padding-top:clamp(26px,3.4vw,48px)}
.j-hero h1{margin:0;font-size:clamp(46px,6.8vw,100px);line-height:.92;font-stretch:72%}
.j-hero h1.long{font-size:clamp(38px,5vw,74px)}
.j-board{padding-bottom:clamp(18px,2.4vw,30px)}
.j-board .w-figs{margin:0;padding:6px 4px 26px}
.j-board .w-figs small{display:block;font-size:14px;color:var(--night-muted)}
.j-board .sign{padding-top:20px;border-top:1px solid var(--night3)}
.j-cols,.j-row{display:grid;grid-template-columns:116px minmax(0,1.8fr) minmax(0,1fr) 92px 168px;gap:0 clamp(14px,2vw,30px);align-items:center}
.j-unpaid .j-cols,.j-unpaid .j-row{grid-template-columns:116px minmax(0,2.4fr) minmax(0,1fr) 92px}
.j-cols{padding:14px 4px 8px;font-size:14px;color:var(--flap-dim)}
.j-cols .j-pay,.j-pay{text-align:right}.j-cols .j-pay{font-size:14px;font-weight:400;color:inherit}
.j-rows{list-style:none;margin:0;padding:0}
.j-row{position:relative;padding:11px 4px;border-top:1px solid var(--night2);border-radius:8px}
.j-row:hover{background:rgba(255,255,255,.05)}
.j-row .fl i{font-size:19px}
.j-title a{font-size:18px;font-weight:650;line-height:1.3;color:var(--flap-ink);text-decoration:none;overflow-wrap:anywhere}
.j-title a::after{content:"";position:absolute;inset:0;border-radius:8px}
.j-row:hover .j-title a{text-decoration:underline;text-underline-offset:3px}
.j-title a:focus-visible{outline:0}.j-title a:focus-visible::after{outline:3px solid var(--flap-ink);outline-offset:-1px}
.j-in{display:none}.j-lang.read{font-weight:700;color:var(--flap-ink)}
.j-who{display:block;font-size:15px;color:var(--night-ink)}
.j-tag{display:inline-block;margin-left:8px;padding:1px 8px;border-radius:5px;background:var(--night3);font-size:13px;font-weight:600;color:var(--flap-ink)}
.j-where,.j-lang,.j-pay{font-size:16px;color:var(--night-text)}
.j-pay{font-variant-numeric:tabular-nums;font-weight:600}
.j-none{color:var(--night-muted);font-weight:400}
.j-more summary{display:flex;align-items:center;justify-content:center;min-height:48px;margin-top:8px;border:1px solid var(--night3);border-radius:10px;
 font-weight:600;font-size:16px;cursor:pointer;list-style:none}
.j-more summary::-webkit-details-marker{display:none}
.j-more summary:hover{background:var(--night2)}
.j-more[open] summary{display:none}
.j-board .ctas{align-items:center;gap:14px 22px;padding:0 4px}
.j-board .ctas p{margin:0;flex:1 1 20em;font-size:16px;color:var(--night-ink)}
.j-board :focus-visible{outline-color:var(--flap-ink)}

.j-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:56px clamp(40px,7vw,96px);padding-top:80px}
.j-two h2,.j-sec h2{font-size:clamp(30px,3.6vw,46px)}
.j-two p,.j-sec p{margin:14px 0 0;font-size:17px;line-height:1.6;color:var(--body);max-width:36em}
.j-two .small{font-size:15px;color:var(--muted)}
.j-two a,.j-facts a{color:var(--link);font-weight:600;text-underline-offset:3px}
.j-bars{list-style:none;margin:22px 0 0;padding:0;display:grid;gap:14px}
.j-bars li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 16px;font-size:17px;font-weight:600}
.j-bars b{font-weight:800;font-stretch:80%;font-variant-numeric:tabular-nums}
.j-bars svg{grid-column:1/-1;display:block;width:100%;height:6px}
.j-bars rect{fill:var(--card-2)}.j-bars rect+rect{fill:var(--ink)}
.j-sec{padding-top:80px}
.j-leave{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:32px clamp(32px,6vw,80px);align-items:center}
.j-facts{display:grid;gap:26px;margin-top:26px}
.j-leave.plain{grid-template-columns:minmax(0,1fr)}.j-leave.plain .j-facts{grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:26px clamp(32px,5vw,64px)}
.j-facts h3{margin:0 0 4px;font-size:22px}
.j-facts p{margin:0}
.j-photo{position:relative;display:block;aspect-ratio:4/3.6;border-radius:16px;overflow:hidden;background:var(--card-2);text-decoration:none}
.j-photo img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.j-photo span{position:absolute;left:14px;right:14px;bottom:14px;padding:14px 18px;border-radius:12px;color:#fff;font-size:19px;font-weight:700;font-stretch:85%;
 background:var(--glass-board);border:1px solid var(--glass-board-edge);box-shadow:inset 0 1px 0 rgba(255,255,255,.18),0 10px 30px rgba(0,0,0,.25);
 -webkit-backdrop-filter:blur(18px) saturate(160%);backdrop-filter:blur(18px) saturate(160%)}
.j-note{margin-top:40px}
.j-final{margin-top:88px}
.j-areas{display:flex;flex-wrap:wrap;gap:8px;padding-bottom:12px}
.j-areas a{display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border-radius:8px;border:1px solid var(--field);font-weight:600;font-size:15px;text-decoration:none}
.j-areas a:hover{background:var(--card-2)}
.j-by{padding-top:72px}.j-by h2{font-size:clamp(30px,3.6vw,46px)}.j-by .j-areas{padding-top:20px}
.j-by+.j-sec{padding-top:28px}
.j-deps .sign{border-top:0;padding-top:0}
.j-dep{display:grid;grid-template-columns:332px minmax(0,1fr) 92px;gap:0 clamp(14px,2vw,30px);align-items:center;padding:9px 4px;border-top:1px solid var(--night2)}
.j-dep-cols{padding:14px 4px 8px;border-top:0;font-size:14px;color:var(--flap-dim)}.j-dep-cols :last-child{text-align:right}
.j-dep .fl i{font-size:clamp(17px,1.9vw,25px)}
.j-dep b{text-align:right;font-size:20px;font-weight:800;font-stretch:80%;font-variant-numeric:tabular-nums}
.j-most{display:flex;flex-wrap:wrap;gap:0 20px}
.j-most a{display:inline-flex;align-items:center;min-height:34px;font-size:16px;color:var(--night-text);text-decoration:none}
.j-most a:hover{text-decoration:underline;text-underline-offset:3px;color:var(--flap-ink)}
.j-index .j-sec{padding-top:56px}
a.w-row,.j-dep>a{text-decoration:none}
.j-dep>a:hover i{color:#fff}
.j-all{display:inline-flex;align-items:center;min-height:48px;padding:0 18px;border:1px solid var(--field);border-radius:10px;font-weight:600;text-decoration:none}
.j-all:hover{background:var(--card-2)}
.j-land .j-board>.sign:first-child{border-top:0;padding-top:0}.j-land .j-sec+.j-sec{padding-top:56px}
.j-board .w-answer{padding:14px 4px 10px}.j-board .w-answer .w-figs{padding:0 0 18px;margin-top:22px}
.j-cols.j-job,.j-row.j-job{grid-template-columns:minmax(0,1fr) 176px 100px 170px}
.j-job>:not(:first-child){text-align:right}
.j-row .t{font-size:18px;font-weight:600;font-variant-numeric:tabular-nums;color:var(--night-text)}

@media (max-width:900px){.j-hero{grid-template-columns:minmax(0,1fr);gap:14px}.j-leave{grid-template-columns:minmax(0,1fr)}
 .j-cols,.j-unpaid .j-cols,.j-row .j-where{display:none}
 .j-in{display:inline}
 .j-crumbs{padding-top:14px}.j-crumbs a,.j-crumbs span{display:inline-block;padding:10px 0;line-height:24px}
 .j-row,.j-unpaid .j-row{grid-template-columns:auto minmax(0,1fr);gap:6px 14px;padding:14px 2px 16px}
 .j-row .fl{grid-column:1;grid-row:1}
 .j-row .j-lang{grid-column:2;grid-row:1;text-align:right;font-size:15px}
 .j-row .j-title{grid-column:1/-1}
 .j-row .j-pay{grid-column:1/-1;text-align:left;font-size:16px}
 .j-row .j-pay.j-none{display:none}
 .j-row .fl i{font-size:17px}
 .j-row.j-job{grid-template-columns:minmax(0,1fr);padding:12px 2px 13px}.j-row.j-job>.t,.j-cols.j-job{display:none}.j-job .w-sub{display:block;margin-top:2px}
 .j-dep-cols{display:none}.j-dep{grid-template-columns:minmax(0,1fr) auto;gap:6px 14px;padding:14px 2px 12px}
 .j-dep>a{display:inline-flex;align-items:center;min-height:44px}.j-dep .fl i{font-size:20px}.j-most{grid-column:1/-1;grid-row:2}.j-most a{min-height:44px}}
@media (max-width:720px){.j-two,.j-sec{padding-top:60px}.j-two{gap:52px}.j-board .w-figs{padding:0 4px 8px}.j-board .w-figs div:first-child{border-top:0}.j-final{margin-top:64px}}
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){.j-photo span{background:var(--night)}}
@media (prefers-reduced-transparency:reduce),(prefers-contrast:more){.j-photo span{background:var(--night);-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (forced-colors:active){.j-tag{border:1px solid CanvasText}.j-bars rect{fill:GrayText}.j-bars rect+rect{fill:CanvasText}}
"""


def stylesheet() -> str:
    """One file for every page here: it is read once and kept."""
    # Sizes that change from page to page, as classes: the pages' policy allows no style in the markup.
    sizes = "".join(f".n{n}{{--n:{n}}}" for n in range(4, 15)) + "".join(f".w-meter .p{p}{{width:{p}%}}" for p in range(0, 101, 5))
    return site.CSS.replace("url(fonts/", "url(../fonts/") + where_page.CSS + CSS + sizes + "\n"


# ------------------------------------------------------------------ words

def some(n: int, one: str, many: str) -> str:
    return f"{site.num(n, 'it')} {one if n == 1 else many}"


def openings(n: int) -> str:
    return some(n, "offerta", "offerte")


def lower(name: str) -> str:
    """A job's name inside a sentence: "infermiere", but still "UX designer"."""
    return name if re.match(r"\w?[A-Z]{2}", name) else name[0].lower() + name[1:]


def also(n: int) -> str:
    return "" if n < 1 else " e un altro" if n == 1 else f" e altri {n}"


def joined(words: list[str], last: str = " e ") -> str:
    return last.join(filter(None, (", ".join(words[:-1]), *words[-1:])))


def flaps(text: str) -> str:
    return "".join('<i class="sp"></i>' if ch == " " else f"<i>{e(ch)}</i>" for ch in text.upper())


def pay_label(pay: tuple[int | None, int | None] | None) -> str:
    """"32.200 €", "28.000–35.000 €", "da 32.200 €", "fino a 50.000 €"."""
    if not pay:
        return ""
    low, high = (site.num(int(round(v, -2)), "it") if v else "" for v in pay)
    if low and high:
        return f"{low} €" if low == high else f"{low}–{high} €"
    return f"da {low} €" if low else f"fino a {high} €"


# ------------------------------------------------------------------ parts

def head(title: str, description: str, root: str, css: str, listed: bool, crumbs: list[tuple[str, str]]) -> str:
    trail = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": f"{site.SITE}/{path}"} for i, (name, path) in enumerate(crumbs, 1)]}
    script = json.dumps(trail, ensure_ascii=False).replace("</", "<\\/")
    image = site.REPO.replace("github.com", "raw.githubusercontent.com") + "/main/docs/img/where-it.png"
    return f"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
{'' if listed else '<meta name="robots" content="noindex">'}
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:image" content="{image}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{site.NAME}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{root}brand/mark.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}brand/apple-touch-icon.png">
<link rel="preload" href="{root}fonts/archivo-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{root}{FOLDER}/{css}">
<script type="application/ld+json">{script}</script>
</head><body>
<header class="top"><div class="wrap bar">
  <a class="brand" href="{root}index.html">{site.MARK}<span>{site.NAME}</span></a>
  <nav class="links" aria-label="Sezioni"><a class="lnk" href="{root}{FOLDER}/">Tutti i lavori</a><a class="lnk" href="{root}dove/">Dove ti conviene</a>
    <a class="btn btn-accent btn-s" href="{root}app/?lang=it">Apri l’app</a></nav>
</div></header>
"""


def crumbs_nav(steps: list[tuple[str, str]], here: str) -> str:
    links = "".join(f'<a href="{href}">{e(text)}</a>' for text, href in steps)
    return f'<nav class="wrap j-crumbs" aria-label="Percorso">{links}<span aria-current="page">{e(here)}</span></nav>'


def foot(root: str, heading: str, text: str, link: str, button: str) -> str:
    return f"""<section class="w-final j-final"><div class="wrap"><div><h2>{e(heading)}</h2><p>{e(text)}</p></div>
  <a class="btn btn-accent" href="{e(link)}">{e(button)}</a></div></section>
</main>
<footer><div class="wrap">
  <span>Licenza MIT. <a href="{site.REPO}">{site.REPO.replace('https://', '')}</a></span>
  <span><a href="{root}privacy.html">Privacy</a>, <a href="{root}termini.html">Termini d’uso</a></span>
</div></footer>
</body></html>
"""


def figures(cells: list[tuple[str, str]]) -> str:
    return '<dl class="w-figs">' + "".join(f"<div><dt>{text}</dt><dd>{e(value)}</dd></div>" for value, text in cells) + "</dl>"


def rows(offers: Iterable[data.Offer], with_pay: bool) -> str:
    """The board, by day as a station's is by the hour; whoever is only learning the job after the rest."""
    out = []
    for o in sorted(sorted(offers, key=lambda o: o.posted, reverse=True), key=lambda o: o.training):
        day = f"{int(o.posted[8:10]):>2} {MONTHS[int(o.posted[5:7]) - 1]}" if re.fullmatch(r"\d{4}-\d\d-\d\d", o.posted) else ""
        date = (f'<time class="fl" datetime="{o.posted}" aria-label="{e(site.long_date(o.posted, "it"))}">{flaps(day)}</time>' if day
                else '<span class="fl" aria-hidden="true">' + flaps(" " * 6) + "</span>")
        where = o.towns[0] + (f" e altre {len(o.towns) - 1} sedi" if len(o.towns) > 2 else f" e {o.towns[1]}" if len(o.towns) == 2 else "") if o.towns else ""
        beside = f'<span class="j-in">, {e(where)}</span>' if where else ""    # on a phone, instead of the column
        lang = f' lang="{o.language}"' if o.language and o.language != "it" else ""
        read = " read" if o.language in READS else ""
        tag = '<span class="j-tag">Per imparare il mestiere</span>' if o.training else ""
        pay = f'<span class="j-pay">{pay_label(o.pay)}<span class="j-in"> lordi l’anno</span></span>' if o.pay else '<span class="j-pay j-none">non indicato</span>'
        out.append(f'<li class="j-row">{date}<div class="j-title"><a href="{e(o.url)}" rel="noopener noreferrer"{lang}>{e(o.title)}</a>{tag}'
                   f'<span class="j-who">{e(o.company)}{beside}</span></div><span class="j-where">{e(where)}</span>'
                   f'<span class="j-lang{read}">{SPOKEN.get(o.language, "")}</span>{pay if with_pay else ""}</li>')
    return "".join(out)


def bars(counted: list[tuple[str, int]], total: int) -> str:
    return '<ul class="j-bars">' + "".join(
        f'<li><span>{e(text)}</span><b>{site.num(n, "it")}</b><svg viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true">'
        f'<rect width="100" height="6"/><rect width="{max(1, round(100 * n / total))}" height="6"/></svg></li>' for text, n in counted) + "</ul>"


def app_link(root: str, job: dict[str, Any], country: str = "") -> str:
    where = f"&to={country}" if country else ""
    return f"{root}app/?lang=it#job={quote(job['search'].get('it') or job['it'][1])}{where}"


# ------------------------------------------------------------------ one job in one country

class Site:
    """What every page needs to know of the others."""

    def __init__(self, pages: list[data.Page], where: dict[str, Any], css: str) -> None:
        """`where` is feed/where.json, `css` the stylesheet's name."""
        esco = Esco.load(["it"])
        self.jobs, self.css = where["jobs"], css
        self.pay = json.loads(PAY.read_text(encoding="utf-8"))
        self.groups = {g: site.typo(esco.group_name(g, "it")) for g in "123456789"}
        self.guides = {g["country"]: g for g in site.load_guides()[1]}
        self.day = site.long_date(where["generated"][:10], "it")
        self.by_job: dict[str, list[data.Page]] = {}
        self.by_country: dict[str, list[data.Page]] = {}
        for page in pages:
            self.by_job.setdefault(page.job["it"][0], []).append(page)
            self.by_country.setdefault(page.country, []).append(page)
        for same in self.by_job.values():    # as docs/dove/ ranks them; those it leaves out by how many there are
            same.sort(key=lambda p: (-p.cell.get("p", -1), -p.count, p.country))
        for same in self.by_country.values():
            same.sort(key=lambda p: (-p.count, p.job["it"][1]))

    def earns(self, page: data.Page) -> dict[str, Any]:
        """What the job's group earns there, from Eurostat; {} where the countries cannot be compared."""
        groups = self.pay["countries"].get(page.country, {}).get("groups", {})
        return dict(groups.get(page.job["group"], {}))


def languages_of(page: data.Page) -> tuple[list[tuple[str, int]], int]:
    """The languages of the postings with a text, the common ones by name and the rest together."""
    known = Counter({SPOKEN.get(k, k): n for k, n in page.languages.items()})
    total = known.total()
    common = [(text, n) for text, n in known.most_common(4) if n >= max(2, total * .03)]
    rest = total - sum(n for _, n in common)
    return common + ([("altre lingue", rest)] if rest and common else []), total


def pay_section(page: data.Page, s: Site) -> str:
    where, earns, stated = data.COUNTRIES[page.country], s.earns(page), page.cell.get("m")
    home = s.pay["countries"][data.HOME]["groups"][page.job["group"]]["net"]
    said = []
    if earns:
        said.append(f"<p>Per questo gruppo di mestieri il netto medio {where} è di circa {site.money(earns['net'], 'it')} l’anno. Con i prezzi di lì "
                    f"compri quanto in Italia con {site.money(earns['worth'], 'it')}. In Italia lo stesso gruppo prende circa {site.money(home, 'it')}.</p>")
        if page.country in WORDS["extra"]:
            said.append(f"<p>{e(WORDS['extra'][page.country])}</p>")
    if stated:
        said.append(f"<p>Negli annunci che scrivono lo stipendio ({stated[0]}) la metà offre più di {site.money(stated[1], 'it')} lordi l’anno.</p>")
    if earns:
        said.append(f"<p class='small'>Il gruppo è «{e(s.groups[page.job['group']])}» e tiene insieme mestieri diversi: il tuo può stare sopra o sotto la media. "
                    f"Dati Eurostat {s.pay['year']}, per chi vive solo e senza figli.</p>")
    if not said:
        said.append(f"<p>Eurostat non ha uno stipendio da confrontare {where}, e pochi annunci scrivono quanto pagano.</p>")
    said.append(f"<p><a href='../../../dove/#{page.job['it'][0]}'>Confronta tutti i Paesi</a></p>")
    return f"<div><h2>Quanto si guadagna</h2>{''.join(said)}</div>"


def language_section(page: data.Page) -> str:
    counted, total = languages_of(page)
    if total < FEW:
        return ""
    read = sum(page.languages[k] for k in READS)
    say = ("Nessuno è in inglese o in italiano." if not read else
           f"{'Uno è' if read == 1 else f'{read} sono'} in inglese o in italiano." if read < total else "Sono tutti in inglese o in italiano.")
    return (f"<div><h2>In che lingua sono gli annunci</h2>{bars(counted, total)}"
            f"<p>Abbiamo letto il testo di {some(total, 'annuncio', 'annunci')} su {site.num(page.count, 'it')}. {say} "
            "Il livello di lingua richiesto lo trovi nel testo di ognuno.</p></div>")


def leaving_section(country: str, s: Site, root: str, regulated: bool = False) -> str:
    where, facts = data.COUNTRIES[country], []
    guide = s.guides.get(country)
    if data.needs_permit(country):
        facts.append(("Serve un permesso di lavoro", f"Per lavorare {where} a un cittadino italiano serve un permesso. Prima di candidarti, controlla se l’azienda lo chiede per te."))
    if regulated:
        facts.append(("Il titolo va riconosciuto", f"È un mestiere regolato in molti Paesi: prima di iniziare può servire il riconoscimento del titolo. "
                      f"<a href='{where_page.REGISTER}' rel='noopener'>Controlla sul registro europeo</a>."))
    if guide:
        for first in guide["registration"][:1]:
            facts.append(("La residenza", f"{e(site.typo(first['text']))} <a href='{e(first['url'])}' rel='noopener'>{e(site.typo(first['source']))}</a>"))
        facts.append(("Tasse, sanità, casa e banca", f"I passi, con le fonti ufficiali, sono nella <a href='{root}paesi/{guide['slug']}.html'>guida per trasferirti {where}</a>."))
    if not facts:
        return ""
    city = (guide or {}).get("city")
    photo = (f"<a class='j-photo' href='{root}paesi/{guide['slug']}.html'><img src='{root}img/cities/{city}-1-900.webp' alt='' width='900' height='1200' loading='lazy'>"
             f"<span>Trasferirsi {where}</span></a>") if guide and city else ""
    cards = "".join(f"<div><h3>{title}</h3><p>{text}</p></div>" for title, text in facts)
    return f"<section class='wrap j-sec j-leave{'' if photo else ' plain'}'><div><h2>Prima di partire</h2><div class='j-facts'>{cards}</div></div>{photo}</section>"


def country_page(page: data.Page, s: Site) -> str:
    root, name, where, country = "../../../", page.job["it"][1], data.COUNTRIES[page.country], data.name(page.country)
    earns, employers = s.earns(page), len(page.employers)
    heading = f"{name} {where}"
    parts = ["offerte di lavoro", *(["stipendio"] if earns else []), "lingua"]
    worth = f"Lo stipendio vale il {site.pct(earns['vs'], 'it')} rispetto all’Italia. " if earns else ""
    description = (f"{openings(page.count)} di lavoro come {lower(name)} {where}, dalle pagine delle aziende al {s.day}. {worth}"
                   "In che lingua sono gli annunci, chi assume e in quali città.")
    cells = []
    if earns:
        cells.append((site.pct(earns["vs"], "it"), f"{WORDS['fig_pay']} <small>Stima per il gruppo di mestieri, Eurostat {s.pay['year']}</small>"))
    cells.append((site.num(page.count, "it"), f"{'offerta aperta' if page.count == 1 else 'offerte aperte'} <small>In {some(employers, 'azienda', 'aziende')}</small>"))
    counted, total = languages_of(page)
    if total >= FEW:
        others = [text for text, _ in counted if text not in ("inglese", "italiano", "altre lingue")]
        share = round(100 * sum(page.languages[k] for k in READS) / total)
        cells.append((f"{share}%", "degli annunci è in inglese o in italiano" + (f" <small>{'Per gli altri serve' if share else 'Serve'} {joined(others, ' o ')}</small>" if others and share < 100 else "")))
    with_pay = any(o.pay for o in page.offers[:data.ROWS])
    first, more = page.offers[:SHOWN], page.offers[SHOWN:data.ROWS]
    hidden = len(page.offers) - len(first) - len(more)
    rest = (f'<details class="j-more"><summary>Mostra {"altre" if len(more) > 1 else "un’altra"} {openings(len(more)) if len(more) > 1 else "offerta"}</summary>'
            f'<ul class="j-rows">{rows(more, with_pay)}</ul></details>') if more else ""
    tail = (f"Qui ne vedi {len(first) + len(more)}: nell’app trovi anche le altre, in ordine per il tuo CV." if hidden > 0
            else "L’app le mette in ordine per il tuo CV, che resta sul tuo dispositivo.")
    who = [(n or "Senza nome", c) for n, c in page.employers.most_common(6)]
    in_towns = page.towns.most_common(6)
    where_hiring = (f"<div><h2>Chi assume</h2>{bars(who, max(c for _, c in who))}</div>"
                    + (f"<div><h2>In quali città</h2>{bars(in_towns, max(c for _, c in in_towns))}</div>" if len(in_towns) > 1 else ""))
    elsewhere = [p for p in s.by_job[page.job["it"][0]] if p is not page]
    others = [p for p in s.by_country[page.country] if p is not page][:15]
    same_job = "".join(f"<li><a href='../../{p.path}/'><span>{e(data.name(p.country))}</span><b>{openings(p.count)}</b>"
                       + (f"<small>stipendio {site.pct(s.earns(p)['vs'], 'it')} rispetto all’Italia</small>" if s.earns(p) else "") + "</a></li>" for p in elsewhere)
    same_country = "".join(f"<li><a href='../../{p.path}/'><span>{e(p.job['it'][1])}</span><b>{openings(p.count)}</b></a></li>" for p in others)
    crumbs = [("Lavori all’estero", f"{FOLDER}/"), (name, f"{FOLDER}/{page.job['it'][0]}/"), (country, f"{FOLDER}/{page.path}/")]
    return (head(f"{heading}: {joined(parts)}", description, root, s.css, page.listed, crumbs)
            + f"""<main>
{crumbs_nav([("Lavori all’estero", "../../"), (name, "../")], country)}
<section class="wrap j-hero"><h1{' class="long"' if len(heading) > 24 else ''}>{e(heading)}</h1>
  <p class="lede">{openings(page.count)} {'aperta' if page.count == 1 else 'aperte'}, {'trovata' if page.count == 1 else 'trovate'} il {s.day} sulle pagine delle aziende. Ogni titolo apre l’annuncio originale.</p></section>
<section class="wrap"><div class="board j-board{'' if with_pay else ' j-unpaid'}">
  {figures(cells)}
  <div class="sign"><h2>Offerte aperte</h2><span>{s.day}</span></div>
  <div class="j-cols" aria-hidden="true"><span>Pubblicata</span><span>Offerta</span><span>Dove</span><span>Lingua</span>{'<span class="j-pay">Lordo l’anno</span>' if with_pay else ''}</div>
  <ul class="j-rows">{rows(first, with_pay)}</ul>{rest}
  <div class="ctas"><a class="btn btn-accent" href="{e(app_link(root, page.job, page.country))}">Trova le più adatte a te</a><p>{tail}</p></div>
</div></section>
<section class="wrap j-two">{pay_section(page, s)}{language_section(page)}{where_hiring}</section>
{leaving_section(page.country, s, root, bool(page.job.get("regulated")))}
"""
            + (f"<section class='wrap j-sec'><h2>{e(name)} in altri Paesi</h2><ul class='j-list'>{same_job}</ul></section>" if same_job else "")
            + (f"<section class='wrap j-sec'><h2>Altri lavori {where}</h2><ul class='j-list'>{same_country}</ul>"
               f"<p><a class='j-all' href='../../{data.path_of(page.country)}/'>Tutti i lavori {where}</a></p></section>" if same_country else "")
            + foot(root, "Trova le offerte adatte al tuo CV", "L’app le confronta con quello che sai fare, sul tuo dispositivo.", app_link(root, page.job, page.country), "Apri l’app"))


# ------------------------------------------------------------------ one job, every country

def job_page(job: dict[str, Any], s: Site) -> str:
    root, name, same = "../../", job["it"][1], s.by_job[job["it"][0]]
    total, best = sum(p.count for p in same), next((p for p in same if p.country == job["best"]), None)
    heading = f"{name} all’estero"
    description = (f"{openings(total)} di lavoro come {lower(name)} in {len(same)} Paesi europei, dalle pagine delle aziende al {s.day}. "
                   "Quanto vale lo stipendio rispetto all’Italia, Paese per Paese, e in che lingua sono gli annunci.")
    answer = ""
    if best:
        cells = [(site.pct(s.earns(best)["vs"], "it"), WORDS["fig_pay"]), (site.num(best.count, "it"), "offerte aperte")]
        if "r" in best.cell:
            cells.append((f"{best.cell['r']}%", "degli annunci è in inglese o in italiano"))
        go = WORDS["go"].get(best.country, WORDS["go"][""]).format(job=name)
        word = data.name(best.country)
        answer = (f'<div class="sign"><h2>{e(go)} <span class="sr">{e(word)}</span></h2><span>{s.day}</span></div><div class="w-answer">'
                  f'<a class="fl w-word n{len(word)}" href="../{best.path}/" aria-hidden="true" tabindex="-1">{flaps(word)}</a>{figures(cells)}'
                  f'<div class="ctas"><a class="btn btn-accent" href="../{best.path}/">Vedi le offerte {data.COUNTRIES[best.country]}</a></div></div>')
    else:
        answer = f'<div class="sign"><h2>{"Dove c’è lavoro oggi"}</h2><span>{s.day}</span></div>'
    lines = []
    for p in same:
        earns, cell = s.earns(p), p.cell
        points = f'<span class="w-meter"><span><i class="p{round(cell["p"] / 5) * 5}"></i></span><b>{cell["p"]}</b></span>' if "p" in cell else "<span></span>"
        pay = site.pct(earns["vs"], "it") if earns else ""
        sub = joined([*([f"stipendio {pay}"] if pay else []), openings(p.count), *([f"{cell['r']}% in inglese o italiano"] if "r" in cell else [])], ", ")
        lines.append(f'<li><a class="w-row{" first" if p is best else ""}" href="../{p.path}/"><span class="lamp"></span><span class="fl">'
                     f'<span class="sr">{e(data.name(p.country))}</span><span class="fl" aria-hidden="true">{flaps(data.name(p.country))}</span></span>'
                     f'<span class="t num">{pay}</span><span class="t num">{site.num(p.count, "it")}</span>'
                     f'<span class="t num c-n">{str(cell["r"]) + "%" if "r" in cell else "–"}</span>{points}<span class="w-sub">{sub}</span></a></li>')
    cols = "".join(f"<span>{e(t)}</span>" for t in where_page.COPY["it"]["cols"])
    regulated = (f"<p class='note'>{e(WORDS['regulated'])} <a href='{where_page.REGISTER}' rel='noopener'>{e(WORDS['regulated_link'])}</a>.</p>" if job.get("regulated") else "")
    crumbs = [("Lavori all’estero", f"{FOLDER}/"), (name, f"{FOLDER}/{job['it'][0]}/")]
    listed = sum(p.listed for p in same) > 1
    return (head(f"{heading}: dove conviene andare e chi assume", description, root, s.css, listed, crumbs)
            + f"""<main>
{crumbs_nav([("Lavori all’estero", "../")], name)}
<section class="wrap j-hero"><h1{' class="long"' if len(heading) > 24 else ''}>{e(heading)}</h1>
  <p class="lede">{openings(total)} in {some(len(same), 'Paese', 'Paesi')}, trovate il {s.day} sulle pagine delle aziende. Scegli un Paese e leggi gli annunci.</p></section>
<section class="wrap"><div class="board w-board">{answer}
  <div class="w-cols" aria-hidden="true"><span></span>{cols}</div>
  <ul class="w-rows">{''.join(lines)}</ul></div>{regulated}
  <p class="note">Lo stipendio è quello che compri rispetto all’Italia: una stima per il gruppo «{e(s.groups[job['group']])}», dati Eurostat {s.pay['year']}. I punti contano per metà lo stipendio, poi le offerte e la lingua;
  li hanno i Paesi con almeno {ENOUGH} offerte dove lavori senza permesso. <a href="{root}dove/#{job['it'][0]}">Confronta con un altro lavoro</a>.</p>
</section>
""" + area_section(job, s)
            + foot(root, "Trova le offerte adatte al tuo CV", "L’app le confronta con quello che sai fare, sul tuo dispositivo.", app_link(root, job), "Apri l’app"))


# ------------------------------------------------------------------ every job

def areas(jobs: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """The jobs by area, in the order of the list."""
    starts = {first: area for area, first in AREAS}
    out: list[tuple[str, list[dict[str, Any]]]] = []
    for job in jobs:
        if job["it"][1] in starts:
            out.append((starts[job["it"][1]], []))
        out[-1][1].append(job)
    return out


def job_links(jobs: list[dict[str, Any]], s: Site, up: str) -> str:
    out = []
    for job in jobs:
        same = s.by_job.get(job["it"][0], [])
        if same:
            most = sorted(same, key=lambda p: -p.count)[:3]
            out.append(f"<li><a href='{up}{job['it'][0]}/'><span>{e(job['it'][1])}</span><b>{openings(sum(p.count for p in same))}</b>"
                       f"<small>{e(joined([data.name(p.country) for p in most], ', ' if len(same) > 3 else ' e '))}{also(len(same) - 3)}</small></a></li>")
    return "".join(out)


def area_section(job: dict[str, Any], s: Site) -> str:
    area, near = next((a, js) for a, js in areas(s.jobs) if job in js)
    links = job_links([j for j in near if j is not job], s, "../")
    return f"<section class='wrap j-sec'><h2>{e(area)}</h2><ul class='j-list'>{links}</ul></section>" if links else ""


def country_hub(country: str, s: Site) -> str:
    """Every job there is in one country."""
    root, name, where, same = "../../", data.name(country), data.COUNTRIES[country], s.by_country[country]
    total, texts = sum(p.count for p in same), Counter[str]()
    for p in same:
        texts.update(p.languages)
    heading = f"Lavoro {where}"
    description = (f"{openings(total)} di lavoro {where} per {some(len(same), 'mestiere', 'mestieri')}, dalle pagine delle aziende al {s.day}. "
                   "Per ogni mestiere quanto vale lo stipendio rispetto all’Italia e quanti annunci sono in inglese o in italiano.")
    cells = [(site.num(total, "it"), "offerte aperte"), (str(len(same)), "mestiere" if len(same) == 1 else "mestieri")]
    if texts.total() >= FEW:
        cells.append((f"{round(100 * sum(texts[k] for k in READS) / texts.total())}%", "degli annunci è in inglese o in italiano"))
    lines = []
    for p in same[:SHOWN]:
        earns, cell = s.earns(p), p.cell
        pay = site.pct(earns["vs"], "it") if earns else ""
        sub = joined([openings(p.count), *([f"stipendio {pay}"] if pay else []), *([f"{cell['r']}% in inglese o italiano"] if "r" in cell else [])], ", ")
        lines.append(f'<li class="j-row j-job"><span class="j-title"><a href="../{p.path}/">{e(p.job["it"][1])}</a><span class="w-sub">{sub}</span></span>'
                     f'<span class="t">{pay or "–"}</span><span class="t">{site.num(p.count, "it")}</span><span class="t">{str(cell["r"]) + "%" if "r" in cell else "–"}</span></li>')
    blocks = "".join(f'<section class="wrap j-sec"><h2>{e(area)}</h2><ul class="j-list">{links}</ul></section>'
                     for area, links in ((area, there(js, country, s, "../")) for area, js in areas(s.jobs)) if links) if len(same) > SHOWN else ""
    return (head(f"{heading}: offerte per italiani, mestiere per mestiere", description, root, s.css, sum(p.listed for p in same) > 1,
                 [("Lavori all’estero", f"{FOLDER}/"), (name, f"{FOLDER}/{data.path_of(country)}/")])
            + f"""<main class="j-land">
{crumbs_nav([("Lavori all’estero", "../")], name)}
<section class="wrap j-hero"><h1>{e(heading)}</h1>
  <p class="lede">{openings(total)}, trovate il {s.day} sulle pagine delle aziende. Scegli il tuo mestiere e leggi gli annunci.</p></section>
<section class="wrap"><div class="board j-board">
  <div class="sign"><h2>Si parte per</h2><span>{s.day}</span></div>
  <div class="w-answer"><span class="fl w-word n{len(name)}" role="img" aria-label="{e(name)}">{flaps(name)}</span>{figures(cells)}</div>
  <div class="sign"><h2>I lavori più richiesti</h2></div>
  <div class="j-cols j-job" aria-hidden="true"><span>Mestiere</span><span>Stipendio, sull’Italia</span><span>Offerte</span><span>In inglese o italiano</span></div>
  <ul class="j-rows">{''.join(lines)}</ul></div>
  <p class="note">Lo stipendio è quello che compri rispetto all’Italia: una stima per il gruppo di ogni mestiere, dati Eurostat {s.pay['year']}. {e(WORDS['extra'].get(country, ''))}</p></section>
{leaving_section(country, s, root)}
{blocks}
"""
            + foot(root, "Trova le offerte adatte al tuo CV", "L’app le confronta con quello che sai fare, sul tuo dispositivo.", f"{root}app/?lang=it", "Apri l’app"))


def there(jobs: list[dict[str, Any]], country: str, s: Site, up: str) -> str:
    """The pages of these jobs in one country, as a list."""
    out = []
    for job in jobs:
        for p in s.by_job.get(job["it"][0], []):
            if p.country == country:
                pay = s.earns(p)
                out.append(f"<li><a href='{up}{p.path}/'><span>{e(job['it'][1])}</span><b>{openings(p.count)}</b>"
                           + (f"<small>stipendio {site.pct(pay['vs'], 'it')} rispetto all’Italia</small>" if pay else "") + "</a></li>")
    return "".join(out)


def departures(s: Site) -> str:
    """The countries with most openings, each with the jobs most asked for there."""
    out = []
    for country, same in sorted(s.by_country.items(), key=lambda kv: -sum(p.count for p in kv[1]))[:BOARD]:
        jobs = "".join(f'<a href="{p.path}/">{e(p.job["it"][1])}</a>' for p in same[:4])
        name = data.name(country)
        out.append(f'<li class="j-dep"><a href="{data.path_of(country)}/"><span class="sr">{e(name)}</span><span class="fl" aria-hidden="true">{flaps(name)}</span></a><span class="j-most">{jobs}</span>'
                   f'<b>{site.num(sum(p.count for p in same), "it")}</b></li>')
    return "".join(out)


def index_page(s: Site) -> str:
    root = "../"
    total = sum(p.count for same in s.by_job.values() for p in same)
    groups = [(area, job_links(js, s, "")) for area, js in areas(s.jobs)]
    groups = [(area, links) for area, links in groups if links]
    jump = "".join(f'<a href="#{slug(area)}">{e(area)}</a>' for area, _ in groups)
    lands = "".join(f'<a href="{data.path_of(c)}/">{e(data.name(c))}</a>' for c in sorted(s.by_country, key=data.name))
    blocks = "".join(f'<section class="wrap j-sec" id="{slug(area)}"><h2>{e(area)}</h2><ul class="j-list">{links}</ul></section>' for area, links in groups)
    description = (f"Offerte di lavoro in {len(s.by_country)} Paesi europei per chi parte dall’Italia, divise per mestiere: "
                   f"{site.num(total, 'it')} al {s.day}, lette dalle pagine delle aziende, con stipendi e lingua degli annunci.")
    return (head("Lavori all’estero: offerte per mestiere e per Paese", description, root, s.css, True, [("Lavori all’estero", f"{FOLDER}/")])
            + f"""<main class="j-index">
<section class="wrap j-hero"><h1>Lavori all’estero</h1>
  <p class="lede">{site.num(total, 'it')} offerte per {len(s.by_job)} mestieri in {len(s.by_country)} Paesi, trovate il {s.day} sulle pagine delle aziende. Scegli il tuo mestiere e vedi dove assumono.</p></section>
<section class="wrap"><div class="board j-board j-deps">
  <div class="sign"><h2>Dove assumono di più</h2><span>{s.day}</span></div>
  <div class="j-dep j-dep-cols" aria-hidden="true"><span>Paese</span><span>I lavori più richiesti</span><span>Offerte</span></div>
  <ul class="j-rows">{departures(s)}</ul></div></section>
<section class="wrap j-by"><h2>Scegli il Paese</h2><nav class="j-areas" aria-label="Paesi">{lands}</nav></section>
<section class="wrap j-by"><h2>Scegli il mestiere</h2><nav class="j-areas" aria-label="Settori">{jump}</nav></section>
{blocks}
"""
            + foot(root, "Non trovi il tuo mestiere?", "Nell’app scrivi il titolo che vuoi, oppure parti dal tuo CV.", f"{root}app/?lang=it", "Apri l’app"))


# ------------------------------------------------------------------ the files

def _save(path: Path, html: str) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(html.replace(" €", "\u00a0€"), encoding="utf-8")    # the sign stays with its figure


def write(out: Path, tally: Tally, where: dict[str, Any]) -> Site:
    """Write lavoro/ into the site at `out`, from the postings `tally` counted and the figures of `where`."""
    folder = out / FOLDER
    folder.mkdir()
    css = stylesheet()
    # A name of its own for every version: the hosts let a browser keep a file it already has.
    file = f"lavoro-{hashlib.sha256(css.encode()).hexdigest()[:10]}.css"
    (folder / file).write_text(css, encoding="utf-8")
    s = Site(data.pages(tally, where["jobs"], json.loads(PAY.read_text(encoding="utf-8"))), where, file)
    _save(folder / "index.html", index_page(s))
    for same in s.by_job.values():
        _save(folder / same[0].job["it"][0] / "index.html", job_page(same[0].job, s))
        for page in same:
            _save(folder / page.path / "index.html", country_page(page, s))
    for country in s.by_country:
        _save(folder / data.path_of(country) / "index.html", country_hub(country, s))
    return s
