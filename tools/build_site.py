#!/usr/bin/env python3
"""Build the public site in docs/ — a landing page and a live demo.

GitHub Pages serves docs/ through .github/workflows/site.yml, which adds the web app's
engine, data and feed (tools/build_web.py). The landing page is generated, not
written: every number on it comes from catalogue/companies.json and
relocation/countries.json at build time, so it can never drift from the data
it describes. The demo is the real dashboard on synthetic data.

    python3 tools/build_site.py
"""

from __future__ import annotations

import json
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jsa.dashboard import build_dashboard  # noqa: E402
from jsa.demo import build  # noqa: E402
from jsa.esco import Esco  # noqa: E402
from jsa.public_site import SITE  # noqa: E402
from jsa.store import Store  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_jobs  # noqa: E402  (tools/build_jobs.py: how Italian says "in" each country)
import build_where  # noqa: E402  (tools/build_where.py: the jobs of "Dove ti conviene andare")
import guide_art  # noqa: E402  (tools/guide_art.py: the drawings of the guides)
import legal  # noqa: E402  (tools/legal.py: the privacy notice and the terms)
import where_page  # noqa: E402  (tools/where_page.py: docs/dove/ and docs/where/)

DOCS = ROOT / "docs"
REPO = "https://github.com/D0M3N1C0X/job-search-agent"
NAME = "Abroadway"
DEFAULT_COUNTRY = "DE"
# The departures board on the home page: eight destinations, the six with photos and two more.
BOARD = ("CH", "NL", "DE", "AT", "FR", "ES", "PL", "PT")
# The mark, inline so it needs no request: one flap of a departures board turning on the A (docs/brand/mark.svg).
MARK = ('<svg viewBox="0 0 40 40" aria-hidden="true" focusable="false">'
        '<path d="M9 2h22a7 7 0 0 1 7 7v10.3H2V9a7 7 0 0 1 7-7z" fill="#2E343D"/>'
        '<path d="M2 20.7h36V31a7 7 0 0 1-7 7H9a7 7 0 0 1-7-7z" fill="#1C2026"/>'
        '<path fill="#F4F4F1" fill-rule="evenodd" d="M12.2 31.5 18 8.5h4l5.8 23h-4.1l-1.2-5h-5l-1.2 5zm5.6-8.6h4.4L20 14.6z"/>'
        '<path d="M2 20h36" stroke="#111418" stroke-width="1.4"/>'
        '<rect x="0" y="17.5" width="4" height="5" rx="1.2" fill="#D7261E"/>'
        '<rect x="36" y="17.5" width="4" height="5" rx="1.2" fill="#D7261E"/></svg>')

INSTALL = """curl -fsSL https://raw.githubusercontent.com/D0M3N1C0X/job-search-agent/main/install.sh | bash"""

COUNTRY_EN = {
    "IT": "Italy", "DE": "Germany", "AT": "Austria", "CH": "Switzerland", "ES": "Spain",
    "PT": "Portugal", "FR": "France", "BE": "Belgium", "NL": "Netherlands", "LU": "Luxembourg",
    "PL": "Poland", "CZ": "Czechia", "SK": "Slovakia", "HU": "Hungary", "RO": "Romania",
    "BG": "Bulgaria", "HR": "Croatia", "SI": "Slovenia", "EE": "Estonia", "LV": "Latvia",
    "LT": "Lithuania", "IE": "Ireland",
}
MONTHS = {
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre",
    "en": "January February March April May June July August September October November December",
}

COPY = {
    "it": {
        "lang_name": "Italiano",
        "title": "Lavoro all'estero, con i conti fatti",
        "description": "Offerte di lavoro da {companies} aziende europee e, per ogni paese, quanto vale "
                       "davvero lo stipendio rispetto all'Italia. Gratis e open source.",
        "nav": "Sezioni", "nav_where": "Dove ti conviene", "nav_countries": "Paesi", "nav_italian": "Con l'italiano", "nav_code": "Codice",
        "nav_app": "Apri l’app",
        "h1": "Prima i numeri. Poi la valigia.",
        "lede": "Offerte vere da {companies} aziende europee, ordinate per quanto somigliano al tuo CV. "
                "Per ogni città, quanto vale davvero lo stipendio.",
        "cta": "Trova offerte per il tuo CV", "cta_demo": "Apri la demo", "cta_where": "Dove ti conviene andare",
        "where_h": "E con il tuo lavoro, dove ti conviene?",
        "where_p": "Lo stipendio cambia da un lavoro all’altro, e le offerte anche. Scegli il tuo tra 119.",
        "where_all": "Scrivi il tuo lavoro",
        "board_h": "Partenze da Italia", "board_src": "Stipendio netto medio e prezzi, Eurostat {year}",
        "cols": ("Destinazione", "Paese", "Vale", "Netto medio", "Prezzi"),
        "row_label": "{city}, {country}: {vs}, netto medio {net}, prezzi {prices}",
        "head": "{city}, {country}.",
        "more": "Con lo stipendio netto medio, {net} contro {net_it} in Italia, compri il {abs} in più. "
                "Prezzi {prices}.",
        "less": "Con lo stipendio netto medio, {net} contro {net_it} in Italia, compri il {abs} in meno. "
                "Prezzi {prices}.",
        "pick": "Altra destinazione",
        "board_note": "Vale: quanto compri in più o in meno con lo stipendio netto medio del paese rispetto "
                      "all'Italia, già tolti i prezzi. Stipendio medio a tempo pieno di chi vive solo, Eurostat {year}: "
                      "l'ultimo anno in cui tutti i paesi hanno contato le paghe allo stesso modo. Lo stipendio non è "
                      "tutto: {low} ha la disoccupazione più bassa, il {low_rate}.",
        "italian_lead": "offerte in Europa citano l'italiano.",
        "italian_body": "È la lingua che ti distingue. Le cerchiamo nelle bacheche di {companies} "
                        "aziende verificate, e te le mettiamo davanti per prime.",
        "italian_note": "Offerte che citano l'italiano per azienda, catalogo del {date}.",
        "countries_h": "Ogni paese, a parità di prezzi.",
        "countries_p": "Tocca un paese: sotto compaiono i suoi numeri, accanto a quelli dell'Italia.",
        "d_title": "{country}, nel dettaglio",
        "d_src": "Eurostat: stipendi e prezzi {y_pay}, casa {y_house}, disoccupazione {y_unemp}. "
                 "Stipendio medio a tempo pieno di chi vive solo.",
        "d_net": "Netto annuo", "d_gross": "Lordo annuo", "d_share": "Resta in tasca",
        "d_share_of": "del lordo", "d_prices": "Prezzi al consumo", "d_housing": "Casa e bollette",
        "d_unemp": "Disoccupazione", "d_vs_it": "rispetto all'Italia", "d_italy": "Italia: {v}",
        "d_tick": "La tacca è l'Italia: {v}",
        "d_jobs_h": "Nel nostro catalogo",
        "d_jobs": "{companies} aziende assumono qui, con {roles} offerte aperte.",
        "d_jobs_one": "Un'azienda assume qui, con {roles} offerte aperte.",
        "d_jobs_none": "Per ora nessuna azienda del catalogo ha offerte aperte qui.",
        "d_top": "Chi ha più offerte:",
        "d_guide": "Guida al trasferimento", "d_app": "Cerca offerte per il tuo CV", "d_close": "Chiudi",
        "guides_h": "Come ci si trasferisce, Paese per Paese.",
        "guides_p": "Residenza, tasse, sanità, casa e banca, con la fonte ufficiale di ogni passo.",
        "cities_h": "Sei città, sei conti diversi.",
        "cities_p": "Potere d'acquisto rispetto all'Italia. Tocca una città per vedere i suoi conti.",
        "photos": "Foto su Unsplash di",
        "how_h": "Dal CV alle offerte giuste, in tre passi.",
        "how": [
            ("Carica il CV", "PDF o Word, letto nel tuo browser. Il profilo si compila da solo e lo controlli tu."),
            ("Scegli paesi e ruoli", "Le offerte arrivano con un punteggio spiegato, voce per voce."),
            ("Apri le migliori", "Salva quelle che ti convincono e candidati sul sito dell'azienda."),
        ],
        "trust": [
            ("Solo offerte vere",
             "Ogni offerta viene dalla bacheca pubblica dell'azienda che assume: niente annunci copiati, "
             "niente intermediari."),
            ("I tuoi dati restano tuoi",
             "Il CV si legge nel tuo browser e non viene caricato da nessuna parte. Niente account, niente cookie."),
            ("Codice aperto",
             "Il motore è pubblico su GitHub: puoi leggere come calcoliamo ogni punteggio e da dove "
             "viene ogni numero."),
        ],
        "final_h": "Carica il CV e guarda dove vale di più.",
        "final_p": "Gratis e open source, nel browser. Lo stesso motore gira anche sul tuo computer, "
                   "con macOS, Windows o Linux.",
        "start_h": "Dal terminale",
        "foot": "Licenza MIT. Costruito da Domenico Perroni.",
        "foot_legal": '<a href="privacy.html">Privacy</a> · <a href="termini.html">Termini d’uso</a>',
        "foot_sources": "Paesi: Eurostat. Offerte: bacheche pubbliche delle aziende.",
    },
    "en": {
        "lang_name": "English",
        "title": "Work abroad, with the numbers done",
        "description": "Job postings from {companies} European employers and, for every country, what "
                       "a salary is really worth compared with Italy. Free and open source.",
        "nav": "Sections", "nav_where": "Where it pays", "nav_countries": "Countries", "nav_italian": "Italian-speaking", "nav_code": "Code",
        "nav_app": "Open the app",
        "h1": "Numbers first. Then the suitcase.",
        "lede": "Real postings from {companies} European employers, ranked by how closely they match your CV. "
                "For every city, what the salary is really worth.",
        "cta": "Find jobs for your CV", "cta_demo": "Open the demo", "cta_where": "Where it pays to go",
        "where_h": "And in your job, where does it pay to go?",
        "where_p": "Pay differs from one job to the next, and so do the openings. Pick yours out of 119.",
        "where_all": "Type your job",
        "board_h": "Departures from Italy", "board_src": "Average net salary and prices, Eurostat {year}",
        "cols": ("Destination", "Country", "Worth", "Average net", "Prices"),
        "row_label": "{city}, {country}: {vs}, average net {net}, prices {prices}",
        "head": "{city}, {country}.",
        "more": "With the average net salary, {net} against {net_it} in Italy, you buy {abs} more. "
                "Prices {prices}.",
        "less": "With the average net salary, {net} against {net_it} in Italy, you buy {abs} less. "
                "Prices {prices}.",
        "pick": "Another destination",
        "board_note": "Worth: how much more or less the country's average net salary buys than in Italy, "
                      "prices already accounted for. Average full-time pay of someone living alone, Eurostat {year}: "
                      "the last year every country counted pay the same way. Pay is not everything: {low} has the lowest unemployment, {low_rate}.",
        "italian_lead": "postings across Europe mention Italian.",
        "italian_body": "The language that sets you apart. We look for it on the boards of {companies} "
                        "verified employers and put those roles first.",
        "italian_note": "Postings mentioning Italian, by employer, catalogue of {date}.",
        "countries_h": "Every country, at equal prices.",
        "countries_p": "Tap a country: its figures open below, next to Italy's.",
        "d_title": "{country}, in detail",
        "d_src": "Eurostat: pay and prices {y_pay}, housing {y_house}, unemployment {y_unemp}. "
                 "Average full-time pay of someone living alone.",
        "d_net": "Net per year", "d_gross": "Gross per year", "d_share": "Kept after tax",
        "d_share_of": "of gross", "d_prices": "Consumer prices", "d_housing": "Housing and bills",
        "d_unemp": "Unemployment", "d_vs_it": "compared with Italy", "d_italy": "Italy: {v}",
        "d_tick": "The mark is Italy: {v}",
        "d_jobs_h": "In our catalogue",
        "d_jobs": "{companies} employers hire here, with {roles} open jobs.",
        "d_jobs_one": "One employer hires here, with {roles} open jobs.",
        "d_jobs_none": "No employer in the catalogue has open jobs here yet.",
        "d_top": "Most jobs:",
        "d_guide": "Moving guide (in Italian)", "d_app": "Find jobs for your CV", "d_close": "Close",
        "guides_h": "How to move, country by country.",
        "guides_p": "Registration, tax, healthcare, home and bank, each step with its official source. The guides are in Italian.",
        "cities_h": "Six cities, six different sums.",
        "cities_p": "Purchasing power compared with Italy. Tap a city to see its sums.",
        "photos": "Photos on Unsplash by",
        "how_h": "From CV to the right postings, in three steps.",
        "how": [
            ("Upload your CV", "PDF or Word, read in your browser. The profile fills itself in, and you check it."),
            ("Choose countries and roles", "Postings arrive with a score explained line by line."),
            ("Open the best", "Save the ones that convince you and apply on the employer's site."),
        ],
        "trust": [
            ("Only real postings",
             "Every posting comes from the public job board of the employer that is hiring: no copied ads, "
             "no middlemen."),
            ("Your data stays yours",
             "Your CV is read in your browser and uploaded nowhere. No account, no cookies."),
            ("Open code",
             "The engine is public on GitHub: read how every score is computed and where every "
             "number comes from."),
        ],
        "final_h": "Upload your CV and see where it is worth most.",
        "final_p": "Free and open source, in your browser. The same engine also runs on your computer, "
                   "on macOS, Windows or Linux.",
        "start_h": "From the terminal",
        "foot": "MIT licence. Built by Domenico Perroni.",
        "foot_legal": '<a href="privacy.en.html">Privacy</a> · <a href="terms.en.html">Terms of use</a>',
        "foot_sources": "Countries: Eurostat. Postings: employers' public job boards.",
    },
}

# The city each country departs to on the board. The figures beside it are national.
CITY = {
    "it": {"DE": "Berlino", "AT": "Vienna", "CH": "Zurigo", "ES": "Madrid", "PT": "Lisbona",
           "FR": "Parigi", "BE": "Bruxelles", "NL": "Amsterdam", "LU": "Lussemburgo",
           "PL": "Varsavia", "CZ": "Praga", "SK": "Bratislava", "HU": "Budapest", "RO": "Bucarest",
           "BG": "Sofia", "HR": "Zagabria", "SI": "Lubiana", "EE": "Tallinn", "LV": "Riga",
           "LT": "Vilnius", "IE": "Dublino"},
    "en": {"DE": "Berlin", "AT": "Vienna", "CH": "Zurich", "ES": "Madrid", "PT": "Lisbon",
           "FR": "Paris", "BE": "Brussels", "NL": "Amsterdam", "LU": "Luxembourg",
           "PL": "Warsaw", "CZ": "Prague", "SK": "Bratislava", "HU": "Budapest", "RO": "Bucharest",
           "BG": "Sofia", "HR": "Zagreb", "SI": "Ljubljana", "EE": "Tallinn", "LV": "Riga",
           "LT": "Vilnius", "IE": "Dublin"},
}

# Photos in docs/img/cities, chosen from Unsplash (licence and authors in credits.json).
CITIES = [
    ("amsterdam", "NL", {"it": "Amsterdam", "en": "Amsterdam"},
     {"it": ("Canale di Amsterdam al tramonto", "Case sul canale di notte"),
      "en": ("Amsterdam canal at sunset", "Canal houses at night")}),
    ("berlino", "DE", {"it": "Berlino", "en": "Berlin"},
     {"it": ("Berlino e la torre della televisione al tramonto", "La Sprea e l'Isola dei Musei"),
      "en": ("Berlin and the TV tower at sunset", "The Spree and Museum Island")}),
    ("parigi", "FR", {"it": "Parigi", "en": "Paris"},
     {"it": ("I tetti di Parigi con la Tour Eiffel", "La Tour Eiffel"),
      "en": ("Paris rooftops and the Eiffel Tower", "The Eiffel Tower")}),
    ("madrid", "ES", {"it": "Madrid", "en": "Madrid"},
     {"it": ("I tetti di Madrid al tramonto", "La Gran Vía"),
      "en": ("Madrid rooftops at sunset", "Gran Vía")}),
    ("varsavia", "PL", {"it": "Varsavia", "en": "Warsaw"},
     {"it": ("Il Palazzo della Cultura al tramonto", "La piazza della Città Vecchia"),
      "en": ("The Palace of Culture at sunset", "The Old Town square")}),
    ("lisbona", "PT", {"it": "Lisbona", "en": "Lisbon"},
     {"it": ("I tetti arancioni di Lisbona", "Il tram giallo"),
      "en": ("Lisbon's orange rooftops", "The yellow tram")}),
]

_APOSTROPHE = re.compile(r"(?<=\w)'(?=\w)")


def typo(value):
    """Typographic apostrophes in visible text: dell'azienda becomes dell’azienda."""
    if isinstance(value, str):
        return _APOSTROPHE.sub("\u2019", value)
    if isinstance(value, dict):
        return {k: typo(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(typo(v) for v in value)
    return value


COPY = typo(COPY)
CITIES = [(slug, code, names, typo(alts)) for slug, code, names, alts in CITIES]

CSS = """
/* Abroadway, the departures-board look. Archivo, served from this site (SIL Open Font License,
   fonts/OFL-Archivo.txt): one family, condensed on the board and in titles, normal width for reading.
   A white hall, a graphite board, signal red for the one thing to press. Liquid Glass only on what floats over
   the page (the top bar, the figures laid on a photo); what is read sits on solid surfaces. The glass turns solid
   where the browser cannot blur, or where the person asks for less transparency or more contrast. */
@font-face{font-family:Archivo;font-style:normal;font-weight:100 900;font-stretch:62% 125%;font-display:swap;
 src:url(fonts/archivo-latin.woff2) format("woff2");
 unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}
@font-face{font-family:Archivo;font-style:normal;font-weight:100 900;font-stretch:62% 125%;font-display:swap;
 src:url(fonts/archivo-latin-ext.woff2) format("woff2");
 unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF}
:root{color-scheme:light dark;
 --bg:#FFFFFF;--card:#FFFFFF;--card-2:#F1F2F3;--hall:#F1F2F3;--ink:#121519;--body:#3E464F;--muted:#5E6670;--line:#E3E6E9;
 --field:#7A838D;--bar:#2B3038;--bar-home:#89929C;--link:#B11E17;--accent:#D7261E;--on-accent:#FFFFFF;
 --night:#1C2026;--night2:#262B32;--night3:#3A414B;--night-text:#D9DDE2;--night-ink:#C3C9D0;--night-muted:#9DA6B0;
 --board-edge:#1C2026;--flap:#2B3038;--flap-lo:#252A31;--seam:#111418;--flap-ink:#F4F4F1;--flap-dim:#A3ACB6;
 --warn:#5B4A2E;--warn-bg:#FFF4E5;--shadow:0 1px 2px rgba(18,21,25,.06),0 8px 24px rgba(18,21,25,.06);
 --glass:rgba(255,255,255,0.74);--glass-edge:rgba(18,21,25,0.08);--glass-hi:rgba(255,255,255,0.9);
 --glass-board:rgba(28,32,38,0.8);--glass-board-edge:rgba(255,255,255,0.16)}
@media (prefers-color-scheme:dark){:root{
 --bg:#101317;--card:#191D23;--card-2:#22272F;--hall:#171B20;--ink:#F1F3F5;--body:#B9C0C8;--muted:#98A1AB;--line:#2A2F37;
 --field:#6B7480;--bar:#C3CAD1;--bar-home:#666F7A;--link:#FF7A70;--board-edge:#363C45;--warn:#F5D9A8;--warn-bg:#2E2410;
 --glass:rgba(16,19,23,0.8);--glass-edge:rgba(255,255,255,0.1);--glass-hi:rgba(255,255,255,0.06);
 --shadow:0 1px 2px rgba(0,0,0,.4),0 8px 24px rgba(0,0,0,.3)}}
*{box-sizing:border-box;min-width:0}
html{scroll-behavior:smooth;scroll-padding-top:88px}
body{margin:0;background:var(--bg);color:var(--ink);font:400 17px/1.55 Archivo,-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
 font-stretch:100%;-webkit-font-smoothing:antialiased;overflow-x:clip}
a{color:inherit}
.wrap{max-width:1240px;margin:0 auto;padding:0 clamp(16px,4vw,40px)}
.sr{position:absolute!important;width:1px;height:1px;margin:-1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}
:focus-visible{outline:3px solid var(--link);outline-offset:3px}
h1,h2,h3{font-stretch:75%;font-weight:800;letter-spacing:-.01em;text-wrap:balance}
h2{margin:0;font-size:clamp(34px,4.4vw,56px);line-height:1}

/* The top bar: solid, a hairline under it. */
header.top{position:sticky;top:0;z-index:10;background:var(--glass);border-bottom:1px solid var(--glass-edge);
 box-shadow:inset 0 -1px 0 var(--glass-hi);-webkit-backdrop-filter:blur(20px) saturate(180%);backdrop-filter:blur(20px) saturate(180%)}
.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:68px}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:750;font-stretch:78%;font-size:25px;letter-spacing:-.01em;white-space:nowrap}
.brand svg{width:34px;height:34px;flex:none}
nav.links{display:flex;gap:4px;align-items:center}
.lnk{display:inline-flex;align-items:center;height:44px;padding:0 12px;border-radius:8px;font-weight:600;font-size:16px;text-decoration:none;color:var(--body);white-space:nowrap}
.lnk:hover{background:var(--hall);color:var(--ink)}.links .btn{white-space:nowrap}
@media (max-width:1060px){.lnk.far{display:none}}
.lang{height:44px;border-radius:10px;border:1px solid var(--field);background:var(--card);padding:0 10px;
 font:600 15px Archivo,sans-serif;color:var(--ink)}
.lang-code{display:none}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:52px;padding:0 24px;border-radius:10px;
 font:700 17px/1.2 Archivo,sans-serif;text-decoration:none;border:2px solid transparent;text-align:center}
.btn-accent{background:var(--accent);color:var(--on-accent)}
.btn-accent:hover{background:#B71F18}
.btn-line{border-color:var(--ink);color:var(--ink)}
.btn-line:hover{background:var(--ink);color:var(--bg)}
.btn-s{min-height:44px;padding:0 16px;font-size:16px}
.ctas{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}

/* The opening: the line, then the board across the full width. */
.hero{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:24px 48px;align-items:end;padding-top:48px;padding-bottom:32px}
.hero h1{margin:0;font-size:clamp(52px,7.4vw,108px);line-height:.92;font-stretch:72%}
.lede{margin:0;font-size:clamp(17px,1.5vw,19px);color:var(--body);max-width:32em}
.langhint{margin-top:20px;margin-bottom:-24px;font-size:15px;color:var(--muted)}
.langhint a{color:var(--link);font-weight:600;text-underline-offset:3px}
.board{background:var(--night);border:1px solid var(--board-edge);border-radius:18px;padding:clamp(14px,2vw,26px);color:var(--flap-ink);
 box-shadow:0 30px 60px -30px rgba(10,12,16,.55),inset 0 1px 0 rgba(255,255,255,.06)}
.sign{display:flex;justify-content:space-between;align-items:baseline;gap:6px 16px;flex-wrap:wrap;padding:0 4px 14px;border-bottom:1px solid var(--night3)}
.sign h2{font-size:clamp(22px,2.4vw,30px);line-height:1.1;font-weight:700}
.sign span{font-size:14px;color:var(--flap-dim)}
.cols,.row{display:grid;grid-template-columns:22px 9fr 11fr 4fr 7fr 4fr;gap:clamp(10px,1.4vw,22px);align-items:center}
.cols{padding:14px 4px 8px;font-size:14px;color:var(--flap-dim)}
.cols span:nth-child(n+4){text-align:right}
.rows{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
.row{width:100%;border:0;background:none;padding:4px;border-radius:8px;cursor:pointer;color:inherit;font:inherit;text-align:left}
.row:hover{background:rgba(255,255,255,.05)}
.row:focus-visible{outline-color:var(--flap-ink)}
.lamp{width:12px;height:12px;border-radius:50%;background:var(--night3);justify-self:center}
.row[aria-pressed=true] .lamp{background:var(--accent);box-shadow:0 0 0 4px rgba(215,38,30,.3)}
.fl{display:flex;gap:2px}
.fl.num{justify-content:flex-end}
.fl i{flex:0 0 auto;width:.84em;height:1.42em;display:grid;place-items:center;font-style:normal;font-weight:650;font-stretch:72%;
 font-size:clamp(14px,1.9vw,27px);line-height:1;border-radius:2px;color:var(--flap-ink);font-variant-numeric:tabular-nums;
 background:linear-gradient(var(--flap) 0 calc(50% - .5px),var(--seam) calc(50% - .5px) calc(50% + .5px),var(--flap-lo) calc(50% + .5px))}
.fl i.sp{background:linear-gradient(var(--flap-lo) 0 calc(50% - .5px),var(--seam) calc(50% - .5px) calc(50% + .5px),#22262D calc(50% + .5px))}
.fl.neg i{color:var(--flap-dim)}
.row[aria-pressed=true] .fl i{--flap:#F4F4F1;--flap-lo:#E9E9E5;--seam:#C4C9CF;color:#121519}
.row[aria-pressed=true] .fl i.sp{background:linear-gradient(#A9AFB6 0 calc(50% - .5px),#7D848C calc(50% - .5px) calc(50% + .5px),#9EA4AB calc(50% + .5px))}
.detail{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:14px 28px;align-items:center;margin-top:18px;padding:18px 4px 2px;
 border-top:1px solid var(--night3)}
.detail p{margin:0;font-size:clamp(16px,1.4vw,18px);color:var(--night-text);max-width:46em}
.detail b{color:#fff}
.pick{display:flex;align-items:center;gap:10px}
.pick label{font-size:15px;color:var(--night-ink);white-space:nowrap}
.pick select{appearance:none;-webkit-appearance:none;height:44px;border:1px solid var(--flap-dim);border-radius:10px;background:var(--flap);color:var(--flap-ink);
 font:600 16px Archivo,sans-serif;padding:0 38px 0 14px;cursor:pointer;
 background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1l5 5 5-5' fill='none' stroke='%23F4F4F1' stroke-width='2'/%3E%3C/svg%3E");
 background-repeat:no-repeat;background-position:right 14px center}
.note{margin:14px 0 0;font-size:14px;line-height:1.5;color:var(--muted);max-width:60em}

/* Italian, on the board's graphite. */
.yours{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:24px 48px;align-items:center;padding-top:56px;padding-bottom:72px}
.yours h2{font-size:clamp(30px,3.4vw,44px);text-wrap:balance}
.yours p{margin:12px 0 0;color:var(--muted);font-size:18px;max-width:34em}
.yours .jobs{display:flex;flex-wrap:wrap;gap:10px}
.yours a{display:inline-flex;align-items:center;min-height:48px;padding:0 18px;border:1px solid var(--field);border-radius:10px;
 color:var(--ink);font-weight:600;text-decoration:none}
.yours a:hover{background:var(--card-2)}
.yours a.all{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.band{background:var(--night);color:#fff}
.italian{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:40px;align-items:end;padding-top:88px;padding-bottom:88px}
.huge{display:flex;gap:4px}
.huge i{width:.74em;height:1.3em;font-size:clamp(84px,11vw,150px);border-radius:6px}
.italian .lead{display:block;font-size:24px;font-weight:700;font-stretch:85%;margin-top:14px}
.italian p{margin:0 0 16px;font-size:18px;line-height:1.6;color:var(--night-ink)}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{display:inline-flex;align-items:center;gap:8px;height:38px;padding:0 14px;border-radius:8px;background:var(--night2);font-size:15px;font-weight:600}
.chip b{font-stretch:75%;font-size:18px;color:var(--flap-ink)}
.night-note{display:block;margin-top:14px;font-size:14px;color:var(--night-muted)}

/* Every country. */
section.countries{padding-top:88px;padding-bottom:88px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,150px),1fr));gap:10px;margin-top:36px}
.tile{border-radius:12px;padding:16px 18px;display:flex;flex-direction:column;gap:2px;background:var(--card);border:1px solid var(--line);
 box-shadow:var(--shadow);text-align:left;font-family:inherit;color:var(--ink);cursor:pointer}
.tile:hover{border-color:var(--field)}
.tile span{font-size:16px;color:var(--body)}
.tile b{font-size:clamp(38px,4vw,52px);font-weight:800;font-stretch:72%;line-height:1.05;font-variant-numeric:tabular-nums}
.tile.neg b{color:var(--muted)}
.tile[aria-expanded=true]{background:var(--night);border-color:var(--night)}
.tile[aria-expanded=true] span{color:var(--night-ink)}
.tile[aria-expanded=true] b{color:var(--flap-ink)}
/* The country panel: a piece of the board that opens under the touched tile's row. */
.cpanel{grid-column:1/-1;background:var(--night);color:var(--flap-ink);border:1px solid var(--board-edge);border-radius:16px;
 padding:clamp(18px,3vw,30px);display:grid;gap:22px;scroll-margin:96px 0 24px}
.cp-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}
.cp-head h3{margin:0;font-size:clamp(28px,3.2vw,40px);line-height:1;color:var(--flap-ink)}
.cp-src{margin:8px 0 0;font-size:14px;color:var(--night-muted)}
.cp-close{flex:none;width:44px;height:44px;border-radius:10px;border:1px solid var(--night3);background:var(--night2);color:var(--flap-ink);
 font:inherit;font-size:24px;line-height:1;cursor:pointer}
.cp-close:hover{border-color:var(--night-ink)}
.cpanel :focus-visible{outline-color:var(--flap-ink)}
.cp-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px 28px}
@media (max-width:720px){.cp-stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px 18px}.cp-head h3{font-size:26px}}
.stat{display:flex;flex-direction:column;gap:4px;border-top:1px solid var(--night3);padding-top:12px}
.stat span{font-size:15px;color:var(--night-ink)}
.stat b{font-size:clamp(30px,3vw,38px);font-weight:800;font-stretch:72%;line-height:1.05;font-variant-numeric:tabular-nums;color:var(--flap-ink)}
.stat small{font-size:14px;color:var(--night-muted)}
.meter{display:block;width:100%;height:12px;margin:4px 0 2px}
.meter .trk{fill:var(--night3)}.meter .fill{fill:var(--flap-ink)}.meter .tick{fill:var(--night-muted)}
.cp-jobs h4{margin:0 0 6px;font-size:20px;font-stretch:78%;font-weight:800}
.cp-jobs p{margin:0;color:var(--night-text);font-size:16px}
.cp-top{margin-top:6px!important;color:var(--night-ink)!important;font-size:15px!important}
.cp-top span:first-child{color:var(--night-muted)}
.cp-ctas{display:flex;gap:10px;flex-wrap:wrap}
.btn-ghost{background:transparent;color:var(--flap-ink);border:1.5px solid var(--flap-ink)}
.btn-ghost:hover{background:var(--night2)}

/* Six cities. */
.cities{padding-bottom:88px}
.cities .head{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.cities .head p{margin:0;color:var(--muted);font-size:16px}
.strip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:32px}
.city{position:relative;border:0;padding:0;border-radius:14px;overflow:hidden;aspect-ratio:4/5;cursor:pointer;background:var(--card-2);
 font-family:inherit;text-align:left}
.city img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block;transition:transform .4s ease}
.city:hover img{transform:scale(1.03)}
.city .label{position:absolute;left:0;right:0;bottom:0;padding:64px 20px 20px;display:flex;justify-content:space-between;align-items:flex-end;gap:10px;
 background:linear-gradient(to top,rgba(18,21,25,.85),rgba(18,21,25,0));color:#fff}
.city .label strong{font-size:clamp(22px,2.4vw,32px);font-stretch:75%;font-weight:800}
.city .label span{display:inline-flex;height:36px;align-items:center;padding:0 12px;border-radius:8px;background:var(--accent);color:#fff;
 font-size:20px;font-weight:800;font-stretch:75%;font-variant-numeric:tabular-nums}
.city .label span.neg{background:#F4F4F1;color:#121519}
.city[aria-pressed=true]{outline:3px solid var(--accent);outline-offset:3px}
@media (max-width:860px){.strip{grid-template-columns:repeat(2,minmax(0,1fr))}
 .city .label{padding:48px 12px 12px;flex-direction:column;align-items:flex-start;gap:6px}
 .city .label span{height:30px;font-size:17px;padding:0 10px}}
.guides-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:22px}
.guides-row span{font-size:16px;color:var(--muted);margin-right:4px}
.guides-row a{display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border-radius:8px;border:1px solid var(--line);background:var(--card);
 text-decoration:none;font-weight:600;font-size:15px}
.guides-row a:hover{border-color:var(--ink)}
.guides-row a.all{background:var(--ink);color:var(--bg);border-color:var(--ink)}
/* The guides, each with the drawing of its country: a wall on a wide page, a line to swipe on a phone. */
.posters{list-style:none;margin:28px 0 0;padding:0;display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:14px}
.posters a{display:block;border-radius:12px;overflow:hidden;background:#1C2026;color:#F4F4F1;text-decoration:none;
 font-weight:750;font-stretch:78%;font-size:19px;line-height:1.1}
.posters img{display:block;width:100%;height:auto;aspect-ratio:1/1.1;object-fit:cover;transition:transform .35s cubic-bezier(.2,.7,.2,1)}
.posters span{position:relative;display:block;padding:11px 12px 13px;background:#1C2026;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.posters a:hover img{transform:scale(1.05)}
.guides{padding-top:88px}.guides .note{max-width:44em}
@media (max-width:900px){.posters{grid-template-columns:none;grid-auto-flow:column;grid-template-rows:repeat(2,auto);grid-auto-columns:min(38vw,170px);gap:10px;
 margin-inline:calc(-1*clamp(16px,4vw,40px));padding:0 clamp(16px,4vw,40px) 10px;overflow-x:auto;scroll-snap-type:x proximity;scroll-padding-inline:clamp(16px,4vw,40px)}
 .posters li{scroll-snap-align:start}.guides{padding-top:64px}}
@media (prefers-reduced-motion:reduce){.posters img{transition:none}.posters a:hover img{transform:none}}
@media (forced-colors:active){.posters a{border:1px solid CanvasText}}
.j-list{list-style:none;margin:26px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,270px),1fr));gap:0 clamp(24px,4vw,56px)}
.j-list a{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 14px;align-items:baseline;min-height:48px;padding:12px 0;border-top:1px solid var(--line);
 text-decoration:none;font-size:18px;font-weight:650}
.j-list a:hover{border-top-color:var(--ink)}.j-list a:hover span{text-decoration:underline;text-underline-offset:3px}
.j-list b{font-size:16px;font-weight:600;font-variant-numeric:tabular-nums;color:var(--body);white-space:nowrap}
.j-list small{grid-column:1/-1;font-size:15px;font-weight:400;color:var(--muted)}
.byjob{padding-top:72px;padding-bottom:16px}.byjob .j-list{margin-top:18px}.byjob .guides-row{margin-top:26px}
.byjob .head{display:flex;flex-wrap:wrap;gap:10px 40px;align-items:end;justify-content:space-between}
.byjob h2{font-size:clamp(34px,4.6vw,60px)}.byjob .head p{margin:0;max-width:44em;font-size:18px;color:var(--muted)}
@media (max-width:720px){.guides-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))}.guides-row span,.guides-row a.all{grid-column:1/-1}
 .guides-row a{justify-content:center;padding:0 6px}}

/* Three steps, on the hall's grey. */
.how{background:var(--hall);padding:80px 0}
.how ol{list-style:none;margin:32px 0 0;padding:0;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-top:2px solid var(--ink)}
.how li{padding:22px 24px 0 0;display:flex;flex-direction:column;gap:6px}
.how li+li{padding-left:24px;border-left:1px solid var(--line)}
.how li>span{font-size:48px;font-weight:800;font-stretch:72%;line-height:1;color:var(--accent)}
.how strong{font-size:21px;font-stretch:85%}
.how p{margin:0;color:var(--body)}
@media (max-width:860px){.how ol{grid-template-columns:minmax(0,1fr)}.how li{padding:18px 0}
 .how li+li{padding-left:0;border-left:0;border-top:1px solid var(--line)}}

.trust{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:40px;padding-top:88px}
.trust h3{margin:0 0 8px;font-size:24px}
.trust p{margin:0;font-size:17px;line-height:1.6;color:var(--body)}

.final{padding-top:88px;padding-bottom:80px;display:flex;flex-direction:column;align-items:center;text-align:center;gap:20px}
.final h2{font-size:clamp(40px,6vw,84px);line-height:.95;font-stretch:72%;max-width:14em}
.final p{margin:0;font-size:18px;color:var(--body);max-width:40em}
.final .ctas{justify-content:center}
.collage{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;width:100%;margin-bottom:16px}
.collage img{width:100%;height:clamp(110px,16vw,220px);object-fit:cover;border-radius:12px;display:block}
.collage img:nth-child(even){margin-top:28px}
@media (max-width:700px){.collage{grid-template-columns:repeat(3,minmax(0,1fr))}.collage img:nth-child(n+4){display:none}}
.start{max-width:680px;width:100%;text-align:left;margin-top:20px}
.start h3{font-size:20px;margin:0 0 10px}
pre{margin:0;background:var(--night);color:var(--flap-ink);border-radius:12px;padding:18px 20px;overflow-x:auto;
 font:14px/1.7 ui-monospace,SFMono-Regular,Menlo,monospace}
footer{border-top:1px solid var(--line);background:var(--hall)}
footer .wrap{display:flex;justify-content:space-between;gap:12px 24px;flex-wrap:wrap;padding-top:26px;padding-bottom:40px;font-size:14px;color:var(--muted)}
.credits{font-size:13px;color:var(--muted);line-height:1.6}
.credits a{color:var(--muted)}

@media (max-width:900px){.hero{grid-template-columns:minmax(0,1fr);gap:18px}}
@media (max-width:720px){
 nav.links .lnk{display:none}
 .cols,.row{grid-template-columns:16px minmax(0,1fr) auto;gap:10px}
 .cols .c-co,.cols .c-net,.cols .c-pr,.row .c-co,.row .c-net,.row .c-pr{display:none}
 .fl i{font-size:21px;width:.86em}
 .lamp{width:10px;height:10px}
 .detail{grid-template-columns:minmax(0,1fr)}
 .pick{flex-wrap:wrap}.pick select{flex:1 1 180px}
 .ctas .btn{flex:1 1 100%}
 .huge i{font-size:84px}}
/* A phone: the language as its two letters, with the menu lying over them (Safari zooms on a field under 16px). */
@media (max-width:560px){.brand{min-height:44px}.row{min-height:44px}
 .lang-pick{position:relative;display:inline-flex;align-items:center;justify-content:center;min-width:58px;height:44px;border:1px solid var(--field);border-radius:10px;background:var(--card)}
 .lang-pick:focus-within{outline:3px solid var(--link);outline-offset:2px}
 .lang-code{display:inline-flex;align-items:center;gap:8px;font-size:15px;font-weight:700}
 .lang-code::after{content:"";width:6px;height:6px;margin-top:-4px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(45deg)}
 .lang{position:absolute;inset:0;width:100%;height:100%;opacity:0;font-size:16px;cursor:pointer}}
@media (max-width:420px){.brand{font-size:22px}.brand svg{width:30px;height:30px}.bar .btn-s{padding:0 12px}}
/* Where the glass cannot blur, or should not: solid surfaces, nothing lost. */
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){header.top{background:var(--bg)}}
@media (prefers-reduced-transparency:reduce){header.top{background:var(--bg);-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (prefers-contrast:more){:root{--line:var(--field)}.tile,.guides-row a{border-color:var(--field)}
 header.top{background:var(--bg);border-color:var(--field);-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (forced-colors:active){.board,.tile,.chip,.city .label span,.cpanel,.stat{border:1px solid CanvasText}.meter .fill{fill:CanvasText}.meter .tick{fill:Highlight}.tile[aria-expanded=true]{outline:2px solid Highlight}
 .fl i{background:Canvas;border:1px solid CanvasText;color:CanvasText}.row[aria-pressed=true]{outline:2px solid Highlight}
 .lamp{border:1px solid CanvasText}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
"""

SCRIPT = """
const DATA = %(data)s, L = %(labels)s;
const sel = document.getElementById('country');
const rows = [...document.querySelectorAll('.row')];
const cities = [...document.querySelectorAll('.city')];
const tiles = [...document.querySelectorAll('.tile')];
const panel = document.getElementById('cpanel');
const grid = panel.parentElement;
let current = sel.value;
// The panel under the tiles: it opens right below the row of the tile that was touched.
function fill(d) {
  panel.querySelectorAll('[data-k]').forEach(n => { n.textContent = d[n.dataset.k]; });
  panel.querySelector('.fill').setAttribute('width', d.share_w);
  panel.querySelector('.tick').setAttribute('x', d.share_it_w - 0.6);
  panel.querySelector('.cp-top').hidden = !d.top;
  const guide = panel.querySelector('[data-guide]');
  guide.hidden = !d.guide;
  if (d.guide) guide.href = d.guide;
}
function place(code) {
  const tile = tiles.find(t => t.dataset.code === code);
  if (!tile) return;
  grid.append(panel);
  let last = tile;
  for (const t of tiles.slice(tiles.indexOf(tile) + 1)) {
    if (t.offsetTop !== tile.offsetTop) break;
    last = t;
  }
  last.after(panel);
}
function openPanel(code) {
  fill(DATA[code].d);
  panel.hidden = false;
  place(code);
  tiles.forEach(t => t.setAttribute('aria-expanded', String(t.dataset.code === code)));
}
function closePanel() {
  panel.hidden = true;
  tiles.forEach(t => t.setAttribute('aria-expanded', 'false'));
}
function show(code) {
  const c = DATA[code];
  if (!c) return;
  current = code;
  rows.forEach(r => r.setAttribute('aria-pressed', String(r.dataset.code === code)));
  cities.forEach(t => t.setAttribute('aria-pressed', String(t.dataset.code === code)));
  if (!panel.hidden) openPanel(code);
  const say = document.getElementById('say');
  const head = document.createElement('b');
  head.textContent = L.head.replace('{city}', c.city).replace('{country}', c.name);
  say.replaceChildren(head, ' ' + (c.neg ? L.less : L.more).replace('{net}', c.net).replace('{abs}', c.abs).replace('{prices}', c.prices));
  sel.value = code;
}
sel.addEventListener('change', e => show(e.target.value));
rows.forEach(r => r.addEventListener('click', () => show(r.dataset.code)));
cities.forEach(t => t.addEventListener('click', () => {
  show(t.dataset.code);
  document.getElementById('board').scrollIntoView({behavior: 'smooth', block: 'center'});
}));
tiles.forEach(t => t.addEventListener('click', () => {
  if (t.getAttribute('aria-expanded') === 'true') { closePanel(); return; }
  show(t.dataset.code);
  openPanel(t.dataset.code);
  const r = panel.getBoundingClientRect();
  if (r.bottom > innerHeight || r.top < 0) panel.scrollIntoView({behavior: 'smooth', block: 'nearest'});
}));
panel.querySelector('.cp-close').addEventListener('click', () => {
  const tile = tiles.find(t => t.dataset.code === current);
  closePanel();
  if (tile) tile.focus();
});
panel.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  const tile = tiles.find(t => t.dataset.code === current);
  closePanel();
  if (tile) tile.focus();
});
let resizing;
addEventListener('resize', () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => { if (!panel.hidden) place(current); }, 120);
});
document.getElementById('lang').addEventListener('change', e => {
  location.href = e.target.value === 'it' ? 'index.html' : 'index.en.html';
});
// The Italian page is the site's front door. A browser that reads no Italian is shown the way to the English
// one, never sent there: the address stays the page the person asked for.
const hint = document.getElementById('langhint');
if (hint && !(navigator.languages || [navigator.language || '']).some(l => /^it\\b/i.test(l))) hint.hidden = false;
// The one moment of motion: on arrival every flap turns through the letters and lands on its own.
if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
  const ABC = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
  document.querySelectorAll('.rows i[data-c]').forEach((f, k) => {
    let n = 6 + (k %% 11);
    const t = setInterval(() => {
      if (--n <= 0) { clearInterval(t); f.textContent = f.dataset.c; return; }
      f.textContent = ABC[(Math.random() * ABC.length) | 0];
    }, 55);
  });
}
"""


def money(value: float, lang: str) -> str:
    whole = f"{round(value):,}"
    return f"{whole.replace(',', '.')} €" if lang == "it" else f"€{whole}"


def pct(value: float, lang: str, decimals: int = 0) -> str:
    text = f"{abs(value):.{decimals}f}"
    if lang == "it":
        text = text.replace(".", ",")
    sign = "+" if value > 0 else "−" if value < 0 else "±"
    return f"{sign}{text}%"


def plain_pct(value: float, lang: str) -> str:
    text = f"{value:.1f}"
    return f"{text.replace('.', ',')}%" if lang == "it" else f"{text}%"


def long_date(iso: str, lang: str) -> str:
    year, month, day = iso.split("-")
    name = MONTHS[lang].split()[int(month) - 1]
    return f"{int(day)} {name} {year}" if lang == "it" else f"{int(day)} {name} {year}"


def load_data() -> tuple[dict, dict]:
    catalogue = json.loads((ROOT / "catalogue" / "companies.json").read_text(encoding="utf-8"))
    countries = json.loads((ROOT / "relocation" / "countries.json").read_text(encoding="utf-8"))
    return catalogue, countries


def country_rows(countries: dict, lang: str) -> list[dict]:
    """Every country with a comparable purchasing-power figure, best first."""
    italy = countries["countries"]["IT"]["facts"]
    rows = []
    for code, entry in countries["countries"].items():
        facts = entry["facts"]
        if code == "IT" or "vs_italy" not in facts:
            continue
        vs = facts["vs_italy"]["value"]
        rows.append({
            "code": code,
            "name": entry["name"] if lang == "it" else COUNTRY_EN.get(code, entry["name"]),
            "vs_value": vs,
            "vs": pct(vs, lang),
            "neg": vs < 0,
            "net": money(facts["net_earnings"]["value"], lang),
            "prices": pct((facts["price_level"]["value"] / italy["price_level"]["value"] - 1) * 100, lang),
            "unemployment": facts.get("unemployment", {}).get("value"),
            "unemployment_year": facts.get("unemployment", {}).get("year"),
            "year": facts["vs_italy"]["year"],
        })
    rows.sort(key=lambda r: -r["vs_value"])
    return rows


def flaps(text: str, width: int, right: bool = False) -> str:
    """A word on the board: one flap per character, blanks to fill the column. The text is for the eye only."""
    text = text.upper()
    text = text.rjust(width) if right else text.ljust(width)
    return "".join('<i class="sp"></i>' if ch == " " else f'<i data-c="{escape(ch)}">{escape(ch)}</i>' for ch in text)


def num(value: int, lang: str) -> str:
    return f"{value:,}".replace(",", ".") if lang == "it" else f"{value:,}"


def country_details(countries: dict, catalogue: dict, guides: list[dict], lang: str) -> dict:
    """What the panel under the country tiles says about each country, next to Italy's figures."""
    c = COPY[lang]
    italy = countries["countries"]["IT"]["facts"]
    slug = {g["country"]: g["slug"] for g in guides}
    out = {}
    for code, entry in countries["countries"].items():
        f = entry["facts"]
        if code == "IT" or "vs_italy" not in f:
            continue
        hiring = sorted(((e["company"], e["countries"][code]) for e in catalogue["companies"]
                         if e.get("countries", {}).get(code)), key=lambda t: (-t[1], t[0]))
        roles = sum(n for _name, n in hiring)
        jobs = (c["d_jobs_none"] if not hiring else c["d_jobs_one"] if len(hiring) == 1 else c["d_jobs"]).format(
            companies=num(len(hiring), lang), roles=num(roles, lang))
        out[code] = {
            "title": c["d_title"].format(country=entry["name"] if lang == "it" else COUNTRY_EN.get(code, entry["name"])),
            "src": c["d_src"].format(y_pay=f["net_earnings"]["year"], y_house=f["housing_price_level"]["year"],
                                     y_unemp=f["unemployment"]["year"]),
            "net": money(f["net_earnings"]["value"], lang),
            "net_it": c["d_italy"].format(v=money(italy["net_earnings"]["value"], lang)),
            "gross": money(f["gross_earnings"]["value"], lang),
            "gross_it": c["d_italy"].format(v=money(italy["gross_earnings"]["value"], lang)),
            "share": plain_pct(f["net_share"]["value"], lang),
            "share_w": round(f["net_share"]["value"], 1), "share_it_w": round(italy["net_share"]["value"], 1),
            "share_it": c["d_tick"].format(v=plain_pct(italy["net_share"]["value"], lang)),
            "prices": pct((f["price_level"]["value"] / italy["price_level"]["value"] - 1) * 100, lang),
            "housing": pct((f["housing_price_level"]["value"] / italy["housing_price_level"]["value"] - 1) * 100, lang),
            "unemp": plain_pct(f["unemployment"]["value"], lang),
            "unemp_it": c["d_italy"].format(v=plain_pct(italy["unemployment"]["value"], lang)),
            "jobs": jobs,
            "top": " · ".join(f"{name} {num(n, lang)}" for name, n in hiring[:5]),
            "guide": f"paesi/{slug[code]}.html" if code in slug else "",
        }
    return out


def panel_html(d: dict, c: dict) -> str:
    """The panel's frame, filled for one country; the page's script refills the same slots for any other."""
    def stat(label: str, key: str, note: str = "", note_key: str = "", meter: bool = False) -> str:
        bar = ""
        if meter:
            bar = ('<svg class="meter" viewBox="0 0 100 12" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
                   '<rect class="trk" x="0" y="3" width="100" height="6" rx="3"/>'
                   f'<rect class="fill" data-w="share_w" x="0" y="3" width="{d["share_w"]}" height="6" rx="3"/>'
                   f'<rect class="tick" data-x="share_it_w" x="{d["share_it_w"] - 0.6}" y="0" width="1.2" height="12"/></svg>')
        small = (f'<small data-k="{note_key}">{escape(d[note_key])}</small>' if note_key
                 else f"<small>{escape(note)}</small>")
        return (f'<div class="stat"><span>{escape(label)}</span><b data-k="{key}">{escape(d[key])}</b>'
                f'{bar}{small}</div>')
    stats = "".join((
        stat(c["d_net"], "net", note_key="net_it"),
        stat(c["d_gross"], "gross", note_key="gross_it"),
        stat(c["d_share"], "share", note_key="share_it", meter=True),
        stat(c["d_prices"], "prices", note=c["d_vs_it"]),
        stat(c["d_housing"], "housing", note=c["d_vs_it"]),
        stat(c["d_unemp"], "unemp", note_key="unemp_it"),
    ))
    return f"""<div class="cpanel" id="cpanel" role="region" aria-labelledby="cp-h" hidden>
    <div class="cp-head"><div><h3 id="cp-h" data-k="title">{escape(d['title'])}</h3>
      <p class="cp-src" data-k="src">{escape(d['src'])}</p></div>
      <button type="button" class="cp-close" aria-label="{escape(c['d_close'])}">×</button></div>
    <div class="cp-stats">{stats}</div>
    <div class="cp-jobs"><h4>{escape(c['d_jobs_h'])}</h4><p data-k="jobs">{escape(d['jobs'])}</p>
      <p class="cp-top"{'' if d['top'] else ' hidden'}><span>{escape(c['d_top'])}</span> <span data-k="top">{escape(d['top'])}</span></p></div>
    <div class="cp-ctas"><a class="btn btn-ghost btn-s" data-guide href="{d['guide'] or '#paesi'}"{'' if d['guide'] else ' hidden'}>{escape(c['d_guide'])}</a>
      <a class="btn btn-accent btn-s" href="app/">{escape(c['d_app'])}</a></div>
  </div>"""


def page(lang: str, catalogue: dict, countries: dict) -> str:
    c = COPY[lang]
    # Shown by the script to a browser that reads no Italian; in English, since that is who reads it.
    hint = ('<p class="wrap langhint" id="langhint" lang="en" hidden>This page is in Italian. '
            '<a href="index.en.html" hreflang="en">Read it in English</a></p>\n') if lang == "it" else ""
    companies = catalogue["companies"]
    n_italian = sum(e.get("italian", 0) for e in companies)
    top_italian = sorted((e for e in companies if e.get("italian")), key=lambda e: -e["italian"])[:6]
    rows = country_rows(countries, lang)
    by_code = {r["code"]: r for r in rows}
    first = by_code[DEFAULT_COUNTRY]
    italy_net = money(countries["countries"]["IT"]["facts"]["net_earnings"]["value"], lang)
    year = first["year"]
    lowest = min((r for r in rows if r["unemployment"] is not None), key=lambda r: r["unemployment"])
    fmt = {"companies": num(len(companies), lang)}
    city_of = CITY[lang]

    def compact(net: str) -> str:
        return net.replace(" €", "€")

    board = [r for r in rows if r["code"] in BOARD]  # in the order of the figures, like the tiles below
    width = {"city": max(len(city_of[r["code"]]) for r in board), "country": max(len(r["name"]) for r in board),
             "vs": max(len(r["vs"]) for r in board), "net": max(len(compact(r["net"])) for r in board),
             "prices": max(len(r["prices"]) for r in board)}
    board_rows = "".join(
        f'<li><button type="button" class="row" data-code="{r["code"]}" '
        f'aria-pressed="{str(r["code"] == DEFAULT_COUNTRY).lower()}">'
        # Named by its words, not an aria-label: the flaps show the same words letter by letter (WCAG 2.5.3).
        f'<span class="sr">{escape(c["row_label"].format(city=city_of[r["code"]], country=r["name"], vs=r["vs"], net=r["net"], prices=r["prices"]))}</span>'
        f'<span class="lamp"></span>'
        f'<span class="fl" aria-hidden="true">{flaps(city_of[r["code"]], width["city"])}</span>'
        f'<span class="fl c-co" aria-hidden="true">{flaps(r["name"], width["country"])}</span>'
        f'<span class="fl num{" neg" if r["neg"] else ""}" aria-hidden="true">{flaps(r["vs"], width["vs"], True)}</span>'
        f'<span class="fl num c-net" aria-hidden="true">{flaps(compact(r["net"]), width["net"], True)}</span>'
        f'<span class="fl num c-pr" aria-hidden="true">{flaps(r["prices"], width["prices"], True)}</span>'
        f'</button></li>'
        for r in board
    )
    cols = "".join(f'<span class="{cls}">{escape(name)}</span>'
                   for cls, name in zip(("c-dest", "c-co", "c-vs", "c-net", "c-pr"), c["cols"]))

    def say(r: dict) -> str:
        line = (c["less"] if r["neg"] else c["more"]).format(
            net=r["net"], net_it=italy_net, abs=r["vs"].lstrip("+−"), prices=r["prices"])
        return f'<b>{escape(c["head"].format(city=city_of[r["code"]], country=r["name"]))}</b> {escape(line)}'

    options = "".join(
        f'<option value="{r["code"]}"{" selected" if r["code"] == DEFAULT_COUNTRY else ""}>'
        f'{escape(r["name"])}</option>'
        for r in sorted(rows, key=lambda r: r["name"])
    )
    langs = "".join(
        f'<option value="{code}"{" selected" if code == lang else ""}>{COPY[code]["lang_name"]}</option>'
        for code in COPY
    )
    tiles = "".join(
        f'<button type="button" class="tile{" neg" if r["neg"] else ""}" data-code="{r["code"]}" '
        f'aria-expanded="false" aria-controls="cpanel">'
        f'<span>{escape(r["name"])}</span><b>{r["vs"]}</b></button>'
        for r in rows
    )
    chips = "".join(f'<span class="chip">{escape(e["company"])}<b>{e["italian"]}</b></span>'
                    for e in top_italian)
    steps = "".join(f"<li><span>{i}</span><strong>{escape(t)}</strong><p>{escape(p)}</p></li>"
                    for i, (t, p) in enumerate(c["how"], 1))
    trust = "".join(f"<div><h3>{escape(t)}</h3><p>{escape(p)}</p></div>" for t, p in c["trust"])
    credits = {c_["file"]: c_ for c_ in json.loads(
        (DOCS / "img" / "cities" / "credits.json").read_text(encoding="utf-8"))}

    def picture(slug: str, alt: str, lazy: bool = True) -> str:
        loading = ' loading="lazy"' if lazy else ""
        return (f'<img src="img/cities/{slug}-900.webp" '
                f'srcset="img/cities/{slug}-480.webp 480w, img/cities/{slug}-900.webp 900w" '
                f'sizes="(max-width:860px) 50vw, 400px" '
                f'alt="{escape(alt)}" width="900" height="1200"{loading} decoding="async">')

    strip = "".join(
        f'<button type="button" class="city" data-code="{code}" '
        f'aria-pressed="{str(code == DEFAULT_COUNTRY).lower()}">'
        f'{picture(slug + "-1", alts[lang][0])}'
        f'<span class="label"><strong>{escape(names[lang])}</strong>'
        f'<span class="{"neg" if by_code[code]["neg"] else ""}">{by_code[code]["vs"]}</span>'
        f'</span></button>'
        for slug, code, names, alts in CITIES if code in by_code
    )
    collage = "".join(picture(slug + "-2", alts[lang][1]) for slug, _code, _names, alts in CITIES)
    authors = []
    for slug, _code, _names, _alts in CITIES:
        for n in (1, 2):
            entry = credits.get(f"{slug}-{n}")
            if entry and entry["author"] not in [a[0] for a in authors]:
                authors.append((entry["author"], entry["profile"]))
    photo_credits = ", ".join(
        f'<a href="{escape(url)}?utm_source=abroadway&amp;utm_medium=referral">{escape(name)}</a>'
        for name, url in authors)

    _common, guides = load_guides()
    details = country_details(countries, catalogue, guides, lang)
    panel = panel_html(details[DEFAULT_COUNTRY], c)
    data = {r["code"]: {"vs": r["vs"], "neg": r["neg"], "net": r["net"], "prices": r["prices"],
                        "abs": r["vs"].lstrip("+−"), "name": r["name"],
                        "city": city_of.get(r["code"], r["name"]), "d": details[r["code"]]} for r in rows}
    labels = {"head": c["head"], "more": c["more"].replace("{net_it}", italy_net),
              "less": c["less"].replace("{net_it}", italy_net)}
    other = "index.en.html" if lang == "it" else "index.html"
    # Company names come from employers' boards: "</" never reaches the page as the end of the script.
    script = SCRIPT % {"data": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),
                       "labels": json.dumps(labels, ensure_ascii=False)}
    description = c["description"].format(**fmt)
    title = f"{NAME}: {c['title']}"
    italian = flaps(str(n_italian), len(str(n_italian)))
    note = c["board_note"].format(year=year, low=lowest["name"], low_rate=plain_pct(lowest["unemployment"], lang))

    # "Dove ti conviene andare": the page of tools/where_page.py, opened on a job.
    where = where_page.COPY[lang]
    where_url = f"{where['folder']}/"
    named = json.loads((ROOT / "relocation" / "where_jobs.json").read_text(encoding="utf-8"))["jobs"]
    names_of_jobs = {build_where.slug(job["it"]): job[lang] for job in named}
    where_jobs = "".join(f'<a href="{where_url}#{build_where.slug(names_of_jobs[key])}">{escape(names_of_jobs[key])}</a>'
                         for key in where_page.TRY)
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(description)}">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:image" content="{REPO.replace('github.com', 'raw.githubusercontent.com')}/main/docs/img/social-preview.png">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{NAME}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<link rel="icon" href="brand/mark.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="brand/apple-touch-icon.png">
<link rel="alternate" hreflang="{'en' if lang == 'it' else 'it'}" href="{other}">
<link rel="preload" href="fonts/archivo-latin.woff2" as="font" type="font/woff2" crossorigin>
<style>{CSS}</style></head><body>

<header class="top"><div class="wrap bar">
  <a class="brand" href="#top">{MARK}<span>{NAME}</span></a>
  <nav class="links" aria-label="{escape(c['nav'])}">
    <a class="lnk" href="{where_url}">{c['nav_where']}</a>
{jobs_place("nav") if lang == "it" else ""}    <a class="lnk" href="#paesi">{c['nav_countries']}</a>
    <a class="lnk far" href="#italiano">{c['nav_italian']}</a>
    <a class="lnk far" href="{REPO}">{c['nav_code']}</a>
    <span class="lang-pick"><span class="lang-code" aria-hidden="true">{lang.upper()}</span>
    <select id="lang" class="lang" aria-label="Lingua / Language" data-other="{other}">{langs}</select></span>
    <a class="btn btn-accent btn-s" href="app/">{c['nav_app']}</a>
  </nav>
</div></header>

<main id="top">
{hint}<section class="wrap hero">
  <h1>{escape(c['h1'])}</h1>
  <div>
    <p class="lede">{escape(c['lede'].format(**fmt))}</p>
    <div class="ctas">
      <a class="btn btn-accent" href="app/">{c['cta']}</a>
      <a class="btn btn-line" href="{where_url}">{c['cta_where']}</a>
    </div>
  </div>
</section>

<section class="wrap" aria-labelledby="board-h">
  <div class="board" id="board">
    <div class="sign"><h2 id="board-h">{escape(c['board_h'])}</h2><span>{escape(c['board_src'].format(year=year))}</span></div>
    <div class="cols" aria-hidden="true"><span></span>{cols}</div>
    <ul class="rows">{board_rows}</ul>
    <div class="detail">
      <p id="say" aria-live="polite">{say(first)}</p>
      <div class="pick"><label for="country">{escape(c['pick'])}</label><select id="country">{options}</select></div>
    </div>
  </div>
  <p class="note">{escape(note)}</p>
</section>

<section class="wrap yours" aria-labelledby="yours-h">
  <div><h2 id="yours-h">{escape(c['where_h'])}</h2><p>{escape(c['where_p'])}</p></div>
  <div class="jobs">{where_jobs}<a class="all" href="{where_url}">{escape(c['where_all'])}</a></div>
</section>

<section class="band" id="italiano">
  <div class="wrap italian">
    <div>
      <span class="fl huge" aria-hidden="true">{italian}</span>
      <span class="lead"><span class="sr">{num(n_italian, lang)} </span>{escape(c['italian_lead'])}</span>
    </div>
    <div>
      <p>{escape(c['italian_body'].format(**fmt))}</p>
      <div class="chips">{chips}</div>
      <span class="night-note">{escape(c['italian_note'].format(date=long_date(catalogue['updated'], lang)))}</span>
    </div>
  </div>
</section>

{jobs_place("home") if lang == "it" else ""}<section class="wrap countries" id="paesi">
  <h2>{escape(c['countries_h'])}</h2>
  <p class="note">{escape(c['countries_p'])}</p>
  <div class="tiles">{tiles}
  {panel}</div>
</section>

<section class="wrap cities" aria-labelledby="cities-h">
  <div class="head"><h2 id="cities-h">{escape(c['cities_h'])}</h2><p>{escape(c['cities_p'])}</p></div>
  <div class="strip">{strip}</div>
</section>

<section class="wrap guides" aria-labelledby="guides-h">
  <h2 id="guides-h">{escape(c['guides_h'])}</h2>
  <p class="note">{escape(c['guides_p'])}</p>
  {posters_html(guides, {code: r["name"] for code, r in by_code.items()}, "")}
</section>

<section class="how" aria-labelledby="how-h">
  <div class="wrap">
    <h2 id="how-h">{escape(c['how_h'])}</h2>
    <ol>{steps}</ol>
  </div>
</section>

<section class="wrap">
  <div class="trust">{trust}</div>
</section>

<section class="wrap final">
  <div class="collage">{collage}</div>
  <h2>{escape(c['final_h'])}</h2>
  <p>{escape(c['final_p'])}</p>
  <div class="ctas">
    <a class="btn btn-accent" href="app/">{c['cta']}</a>
    <a class="btn btn-line" href="demo/">{c['cta_demo']}</a>
    <a class="btn btn-line" href="{REPO}">GitHub</a>
  </div>
  <div class="start"><h3>{c['start_h']}</h3><pre tabindex="0" aria-label="{c['start_h']}">{INSTALL}</pre></div>
</section>
</main>

<footer><div class="wrap">
  <span>{c['foot']} <a href="{REPO}">{REPO.replace('https://', '')}</a></span>
  <span>{c['foot_sources']} {c['foot_legal']}</span>
  <span class="credits">{c['photos']} {photo_credits}.</span>
</div></footer>

<script>{script}</script>
</body></html>
"""


# ------------------------------------------------------------------ guides

GUIDES = ROOT / "relocation" / "guides"
PLANS = ROOT / "relocation" / "plans"
TOPICS = [
    ("registration", "Registrarsi", "Anagrafe e documenti per restare più di tre mesi."),
    ("tax", "Tasse", "Quando diventi residente fiscale e quale numero ti serve."),
    ("health", "Sanità", "Come sei coperto quando lavori lì."),
    ("home", "Casa e banca", "Cauzione dell’affitto e conto corrente."),
]
GUIDE_CSS = """
.g-hero{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:40px clamp(40px,6vw,88px);align-items:center;
 padding-top:40px;padding-bottom:72px}
.g-hero .kicker{font-size:17px;font-weight:700;color:var(--link)}
.g-hero h1{margin:8px 0 0;font-size:clamp(48px,6.4vw,92px);line-height:.94;font-stretch:72%}
.g-hero .lede{margin-top:18px}
.g-hero .count{font-size:16px;margin-top:12px}
.g-art{display:block;width:100%;height:auto;aspect-ratio:300/380;max-height:620px;object-fit:cover;object-position:50% var(--at);border-radius:18px}
.g-money{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,7fr);gap:36px clamp(40px,6vw,88px);align-items:start;padding-bottom:72px}
.g-money h2{font-size:clamp(30px,3.6vw,46px)}
.g-money .huge{margin-top:22px}
.g-money .huge i{font-size:clamp(72px,8vw,108px)}
.g-money .say{margin:16px 0 0;font-size:19px;line-height:1.45;max-width:24em}
.g-money .cap{margin:14px 0 0;font-size:14px;line-height:1.5;color:var(--muted);max-width:34em}
.g-bars{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:34px clamp(24px,3vw,44px);margin:6px 0 0}
.g-bars h3{margin:0 0 10px;font-size:17px;font-weight:600;font-stretch:100%;letter-spacing:0;line-height:1.3;color:var(--body)}
.g-bars p{display:flex;align-items:center;gap:12px;margin:0}
.g-bars p+p{margin-top:8px}
.g-bars i{flex:none;height:32px;width:calc((100% - 104px)*var(--w));min-width:4px;border-radius:0 6px 6px 0;background:var(--bar)}
.g-bars .worth i{background:var(--accent)}
.g-bars b{font-size:21px;font-weight:750;font-stretch:85%;white-space:nowrap;font-variant-numeric:tabular-nums}
.g-bars .home i{height:14px;border-radius:0 4px 4px 0;background:var(--bar-home)}
.g-bars .home span{font-size:15px;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}
@media (forced-colors:active){.g-bars i{background:CanvasText;forced-color-adjust:none}}
.g-sec{padding-top:56px}.g-jobs{padding-top:0;padding-bottom:64px}
.g-sec h2{font-size:clamp(30px,3.6vw,46px)}
.g-sec .sub{margin:8px 0 0;color:var(--muted);font-size:17px}
.steps{list-style:none;margin:24px 0 0;padding:0;display:grid;gap:10px;counter-reset:step}
.steps li{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px 18px 72px;position:relative}
.steps li::before{counter-increment:step;content:counter(step);position:absolute;left:20px;top:20px;width:34px;height:34px;
 border-radius:6px;font-weight:800;font-stretch:75%;display:grid;place-items:center;font-size:19px;color:var(--flap-ink);
 background:linear-gradient(var(--flap) 0 calc(50% - .5px),var(--seam) calc(50% - .5px) calc(50% + .5px),var(--flap-lo) calc(50% + .5px))}
.steps p{margin:0;font-size:17px;line-height:1.6}
.steps a{display:inline-flex;align-items:center;min-height:24px;margin-top:6px;font-size:14px;color:var(--muted)}
.before{background:var(--night);color:#fff;border-radius:18px;padding:clamp(24px,4vw,40px);margin-top:8px}
.before h2{color:#fff;font-size:clamp(28px,3.2vw,40px)}
.before .steps li{background:var(--night2);border-color:var(--night3)}
.before .steps li::before{--flap:#3F4651;--flap-lo:#373D47;--seam:#1C2026}
.before .steps p{color:#fff}
.before .steps a{color:var(--night-muted)}
.gaps{margin-top:56px;background:var(--warn-bg);border-radius:12px;padding:22px 26px}
.gaps h3{margin:0 0 8px;font-size:21px}
.gaps ul{margin:0;padding-left:20px;color:var(--warn);line-height:1.6}
.disclaimer{margin:40px 0 0;font-size:14px;color:var(--muted);max-width:760px;line-height:1.6}
.others-h{font-size:clamp(28px,3.2vw,40px);margin:56px 0 0}
footer.g-foot{margin-top:72px}
@media (max-width:640px){.steps li{padding:16px 16px 14px 60px}.steps li::before{left:14px;top:16px;width:30px;height:30px;font-size:17px}
 .steps p{font-size:16px}.before{padding:20px 14px}.g-bars{grid-template-columns:minmax(0,1fr);gap:26px}}
@media (max-width:900px){.g-hero,.g-money{grid-template-columns:minmax(0,1fr)}
 .g-hero{gap:26px;padding-top:0;padding-bottom:56px}
 .g-art{order:-1;aspect-ratio:300/258;width:100vw;max-width:none;max-height:64vh;margin:0 calc(50% - 50vw);border-radius:0}}
"""

def load_guides() -> tuple[dict, list[dict]]:
    common = json.loads((GUIDES / "common.json").read_text(encoding="utf-8"))
    guides = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(GUIDES.glob("*.json"))
              if p.name != "common.json"]
    return common, guides


def posters_html(guides: list[dict], names: dict[str, str], root: str) -> str:
    """The guides as posters, in the order of the countries' names. The name says it all, so the drawing is mute."""
    shown = sorted((g for g in guides if g["country"] in names), key=lambda g: names[g["country"]])
    return "<ul class='posters'>" + "".join(
        f"<li><a href='{root}paesi/{g['slug']}.html'><img src='{root}img/countries/{g['slug']}.svg' alt='' "
        f"width='{guide_art.WIDTH}' height='{guide_art.HEIGHT}' loading='lazy'><span>{escape(names[g['country']])}</span></a></li>"
        for g in shown) + "</ul>"


def money_html(row: dict, countries: dict) -> str:
    """What pay and prices make of a move: four pairs of bars, the country's over Italy's."""
    here, home = countries["countries"][row["code"]]["facts"], countries["countries"]["IT"]["facts"]
    name, net, italy = escape(row["name"]), here["net_earnings"]["value"], home["net_earnings"]["value"]
    worth = round(italy * (1 + row["vs_value"] / 100), -2)
    prices = 100 * here["price_level"]["value"] / home["price_level"]["value"]

    def bars(title: str, value: float, against: float, say, kind: str = "") -> str:
        top = max(value, against)
        return (f"<div{kind}><h3>{title}</h3>"
                f"<p><i style='--w:{value / top:.3f}'></i><b><span class='sr'>{name}: </span>{say(value)}</b></p>"
                f"<p class='home'><i style='--w:{against / top:.3f}'></i><span>Italia {say(against)}</span></p></div>")

    def euros(value: float) -> str:
        return money(value, "it")

    charts = [bars("Netto medio in un anno", net, italy, euros),
              bars("Quanto vale ai prezzi italiani", worth, italy, euros, " class='worth'"),
              bars("Prezzi, con l’Italia a 100", prices, 100, lambda v: f"{v:.0f}")]
    out_of_work = "."
    if row["unemployment"] is not None and "unemployment" in home:
        charts.append(bars("Disoccupazione", row["unemployment"], home["unemployment"]["value"], lambda v: plain_pct(v, "it")))
        out_of_work = f", disoccupazione {row['unemployment_year']}."
    return f"""<section class="wrap g-money" aria-labelledby="money-h">
  <div><h2 id="money-h">Che cosa ti resta</h2>
    <span class="fl huge{' neg' if row['neg'] else ''}" aria-hidden="true">{flaps(row['vs'], len(row['vs']))}</span>
    <p class="say"><span class="sr">{row['vs']} </span>di potere d’acquisto rispetto all’Italia, con lo stipendio netto medio e i prezzi di lì.</p>
    <p class="cap">Eurostat: stipendi e prezzi {row['year']}{out_of_work} Medie a tempo pieno, per chi vive solo.</p></div>
  <div class="g-bars">{''.join(charts)}</div>
</section>"""


def steps_html(items: list[dict]) -> str:
    return "<ol class='steps'>" + "".join(
        f"<li><p>{escape(typo(i['text']))}</p><a href='{escape(i['url'])}' rel='noopener'>Fonte: {escape(typo(i['source']))} ↗</a></li>"
        for i in items) + "</ol>"


def guide_page(guide: dict, common: dict, guides: list[dict], catalogue: dict, countries: dict) -> str:
    code = guide["country"]
    row = {r["code"]: r for r in country_rows(countries, "it")}[code]
    where = build_jobs.COUNTRIES[code]
    hiring = [e for e in catalogue["companies"] if code in e.get("countries", {})]
    roles = sum(e["countries"][code] for e in hiring)
    read_on = sorted({i.get("checked", source["checked"]) for source in (guide, common) for key in ("before", "registration", "tax", "health", "home")
                      for i in ([] if source is common and key in guide.get("skip_common", []) else source.get(key, []))})
    checked = f"il {long_date(read_on[0], 'it')}" if len(read_on) == 1 else f"fra il {long_date(read_on[0], 'it')} e il {long_date(read_on[-1], 'it')}"
    sections = []
    for key, title, sub in TOPICS:
        shared = [] if key in guide.get("skip_common", []) else common.get(key, [])
        items = guide.get(key, []) + shared
        if items:
            sections.append(f"<section class='wrap g-sec'><h2>{title}</h2><p class='sub'>{sub}</p>{steps_html(items)}</section>")
    gaps = "".join(f"<li>{escape(typo(g))}</li>" for g in guide.get("gaps", []))
    names = {r["code"]: r["name"] for r in country_rows(countries, "it")}
    css = CSS.replace("url(fonts/", "url(../fonts/") + GUIDE_CSS
    title = f"Trasferirsi {where} da italiano: {NAME}"
    desc = (f"Registrazione, tasse, sanità, casa e banca per un italiano che va a lavorare {where}, "
            f"con le fonti ufficiali. Più i numeri: stipendio netto {row['net']}, potere d’acquisto {row['vs']} rispetto all’Italia.")
    return f"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="{escape(desc)}">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(desc)}">
<meta property="og:image" content="{SITE}/img/countries/{guide['slug']}.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<link rel="icon" href="../brand/mark.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="../brand/apple-touch-icon.png">
<link rel="preload" href="../fonts/archivo-latin.woff2" as="font" type="font/woff2" crossorigin>
<style>{css}</style></head><body>
<header class="top"><div class="wrap bar">
  <a class="brand" href="../index.html">{MARK}<span>{NAME}</span></a>
  <nav class="links" aria-label="Sezioni"><a class="lnk" href="../index.html#paesi">Tutti i paesi</a>
    <a class="btn btn-accent btn-s" href="../app/">Apri l’app</a></nav>
</div></header>
<main>
<section class="wrap g-hero">
  <div>
    <span class="kicker">Guida al trasferimento</span>
    <h1>Lavorare {escape(where)} da italiano.</h1>
    <p class="lede">I passi per sistemarti: registrazione, tasse, sanità, casa e banca. Ogni frase rimanda alla fonte ufficiale da cui è presa.</p>
    <p class="lede count">{len(hiring)} aziende del nostro catalogo assumono {escape(where)}, con {f"{roles:,}".replace(",", ".")} offerte aperte.</p>
    <div class="ctas"><a class="btn btn-accent" href="../app/">Trova offerte per il tuo CV</a>
      <a class="btn btn-line" href="../app/#plan={code}">Prepara il trasferimento</a></div>
  </div>
  <img class="g-art" style="--at:{guide_art.FOCUS.get(code, 50)}%" src="../img/countries/{guide['slug']}.svg" alt="{escape(guide_art.SAYS[code])}" width="{guide_art.WIDTH}" height="{guide_art.HEIGHT}">
</section>
{money_html(row, countries)}
{jobs_place(code)}<section class="wrap"><div class="before"><h2>Prima di partire, dall’Italia</h2>{steps_html(common['before'])}</div></section>
{''.join(sections)}
<section class="wrap"><div class="before g-plan"><h2>Fanne un piano con le tue date</h2>
  <p>Scrivi quando arrivi e quando cominci a lavorare: l’app calcola le scadenze di questa guida, e tu spunti quello che hai fatto. Resta tutto sul tuo dispositivo.</p>
  <a class="btn btn-accent" href="../app/#plan={code}">Prepara il trasferimento</a></div></section>
<section class="wrap">
  {f"<div class='gaps'><h3>Cosa non abbiamo ancora verificato</h3><ul>{gaps}</ul></div>" if gaps else ""}
  <p class="disclaimer">Informazioni generali, verificate sulle fonti ufficiali {checked}. I numeri del paese sono di Eurostat, anno {row['year']}, per un lavoratore single con retribuzione media. Questa guida non sostituisce un consulente: prima di agire, apri il link della fonte e controlla che nulla sia cambiato.</p>
  <h2 class="others-h">Altre guide</h2>
  {posters_html([g for g in guides if g is not guide], names, "../")}
</section>
</main>
<footer class="g-foot"><div class="wrap">
  <span>Licenza MIT. <a href="{REPO}">{REPO.replace('https://', '')}</a></span>
  <span>Fonti ufficiali citate in ogni passo, registro in relocation/guides.</span>
  <span><a href="../privacy.html">Privacy</a> · <a href="../termini.html">Termini d’uso</a></span>
</div></footer>
</body></html>
"""


def register(common: dict, guides: list[dict]) -> str:
    lines = ["# Register of checks: the country guides and the moving plans", "",
             "Every fact published in the guides and in the app's moving plan, with the source it is written from and "
             "the day it was last read there. Both are for Italians moving within Europe, so the sources and the gaps "
             "noted here are in Italian. The countries after the guides have a plan in the app and no page yet. "
             "Generated by `tools/build_site.py`: do not edit by hand.", ""]
    plans = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(PLANS.glob("*.json")) if p.stem != "sources"]
    general = [dict(p, country="From Italy, to any country (moving plan)") for p in plans if "country" not in p]
    others = [dict(p, country=f"{p['country']} (moving plan)") for p in plans if "country" in p]
    for g in [dict(common, country="Common to every country"), *general, *guides, *others]:
        lines += [f"## {g['country']}", "", "| Topic | Source | Read on |", "|---|---|---|"]
        for key in ("before", "registration", "tax", "health", "home"):
            for item in g.get(key, []):
                if not item.get("advice"):
                    lines.append(f"| {key} | [{item['source']}]({item['url']}) | {item.get('checked', g['checked'])} |")
        if g.get("gaps"):
            lines += ["", "**Gaps**", ""] + [f"- {x}" for x in g["gaps"]]
        lines.append("")
    return "\n".join(lines)


NOT_FOUND_CSS = """
.nf{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:32px 56px;align-items:center;padding-top:56px;padding-bottom:56px}
.nf .board{display:flex;flex-direction:column;gap:14px;align-items:flex-start;width:fit-content;max-width:100%}
.nf .board .fl:not(.huge) i{font-size:clamp(14px,1.7vw,22px)}
.nf h1{margin:0;font-size:clamp(44px,6vw,80px);line-height:.94;font-stretch:72%}
.nf .lede{margin-top:16px}
.nf .ctas{display:flex;flex-wrap:wrap;gap:12px;margin-top:24px}
.nf .other{margin-top:32px;padding-top:20px;border-top:1px solid var(--line)}
.nf .other h2{margin:0;font-size:24px;line-height:1.2}
.nf .other p{margin:8px 0 0;font-size:17px;color:var(--body)}
.nf .other a{color:var(--link)}
@media (max-width:900px){.nf{grid-template-columns:minmax(0,1fr);padding-top:32px}}
"""


def jobs_place(name: str) -> str:
    """A line of its own, where the build puts links to the pages of jobs (tools/jobs_links.py)."""
    return f"<!-- lavoro:{name} -->\n"


def not_found_page() -> str:
    """The page for an address that is not there, in both languages since the address says neither.

    Cloudflare and GitHub Pages serve it for any missing path, however deep, so every link, the stylesheet's
    fonts included, is a full address of the site rather than a relative one.
    """
    css = CSS.replace("url(fonts/", f"url({SITE}/fonts/") + NOT_FOUND_CSS
    return f"""<!doctype html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex">
<title>Pagina non trovata: {NAME}</title>
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{SITE}/brand/mark.svg" type="image/svg+xml">
<style>{css}</style></head><body>
<header class="top"><div class="wrap bar">
  <a class="brand" href="{SITE}/">{MARK}<span>{NAME}</span></a>
  <nav class="links" aria-label="Sezioni"><a class="btn btn-accent btn-s" href="{SITE}/app/">Apri l’app</a></nav>
</div></header>
<main class="wrap nf">
  <div class="board" aria-hidden="true">
    <span class="fl huge">{flaps("404", 3)}</span>
    <span class="fl">{flaps("non trovata", 11)}</span>
    <span class="fl">{flaps("not found", 11)}</span>
  </div>
  <div>
    <h1>Questa pagina non c’è</h1>
    <p class="lede">L’indirizzo è sbagliato o la pagina è stata spostata. Offerte, paesi e app partono tutti dalla pagina iniziale.</p>
    <div class="ctas">
      <a class="btn btn-accent" href="{SITE}/">Vai alla pagina iniziale</a>
{jobs_place("missing")}      <a class="btn btn-line" href="{SITE}/app/">Apri l’app</a>
    </div>
    <div class="other" lang="en">
      <h2>This page isn’t here</h2>
      <p>The address is wrong or the page has moved. <a href="{SITE}/index.en.html">Start from the home page in English</a>.</p>
    </div>
  </div>
</main>
<footer><div class="wrap">
  <span><a href="{SITE}/privacy.html">Privacy</a> · <a href="{SITE}/termini.html">Termini d’uso</a></span>
  <span><a href="{REPO}">{REPO.replace('https://', '')}</a></span>
</div></footer>
</body></html>
"""


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    catalogue, countries = load_data()
    (DOCS / "index.html").write_text(page("it", catalogue, countries), encoding="utf-8")
    (DOCS / "index.en.html").write_text(page("en", catalogue, countries), encoding="utf-8")

    common, guides = load_guides()
    (DOCS / "paesi").mkdir(exist_ok=True)
    (DOCS / "img" / "countries").mkdir(exist_ok=True)
    for guide in guides:
        (DOCS / "paesi" / f"{guide['slug']}.html").write_text(
            guide_page(guide, common, guides, catalogue, countries), encoding="utf-8")
        (DOCS / "img" / "countries" / f"{guide['slug']}.svg").write_text(guide_art.drawing(guide["country"]), encoding="utf-8")
    (GUIDES / "REGISTER.md").write_text(register(common, guides), encoding="utf-8")

    esco = Esco.load(["en", "it"])
    for lang, copy in where_page.COPY.items():
        folder = DOCS / copy["folder"]
        folder.mkdir(exist_ok=True)
        (folder / "index.html").write_text(where_page.where_page(
            lang, css=CSS, mark=MARK, name=NAME, repo=REPO, guides={g["country"]: g["slug"] for g in guides},
            groups={g: typo(esco.group_name(g, lang)) for g in "123456789"}), encoding="utf-8")

    demo = DOCS / "demo"
    demo.mkdir(exist_ok=True)
    cfg = build(count=90)
    with Store(cfg.db_path) as store:
        build_dashboard(store, cfg, demo / "index.html")
    for (kind, lang), name in legal.FILES.items():
        (DOCS / name).write_text(legal.legal_page(kind, lang, CSS, MARK, NAME), encoding="utf-8")
    (DOCS / "404.html").write_text(not_found_page(), encoding="utf-8")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")

    print(f"  docs/paesi/  {len(guides)} guide")
    for path in (DOCS / "index.html", DOCS / "index.en.html", demo / "index.html"):
        print(f"  {path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")
    print("\nGitHub Pages: Settings → Pages → Source: GitHub Actions (.github/workflows/site.yml)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
