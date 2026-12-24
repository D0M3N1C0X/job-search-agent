"""The page "Dove ti conviene andare" (docs/dove/, and docs/where/ in English): one job, every country, one answer.

tools/build_site.py writes both pages from here; docs/dove/where.js fills them with the night's figures, which
tools/build_where.py works out. Nothing typed on the page leaves the device: the job is looked up in the file.
"""
from __future__ import annotations

import base64
import hashlib
import json
from html import escape
from typing import Any

REGISTER = "https://ec.europa.eu/growth/tools-databases/regprof/"
SOURCES = "https://github.com/D0M3N1C0X/job-search-agent/blob/main/relocation/PAY_LEVELS.md"

# The languages people work in, where the postings nobody can read here are written.
LANGUAGES = {
    "AT": ["de"], "BE": ["nl", "fr"], "BG": ["bg"], "CH": ["de", "fr"], "CY": ["el"], "CZ": ["cs"], "DE": ["de"], "DK": ["da"],
    "EE": ["et"], "ES": ["es"], "FI": ["fi"], "FR": ["fr"], "GR": ["el"], "HR": ["hr"], "HU": ["hu"], "IE": ["en"], "IS": ["is"],
    "LI": ["de"], "LT": ["lt"], "LU": ["fr", "de"], "LV": ["lv"], "MT": ["en"], "NL": ["nl"], "NO": ["no"], "PL": ["pl"],
    "PT": ["pt"], "RO": ["ro"], "SE": ["sv"], "SI": ["sl"], "SK": ["sk"],
}
TRY = ("infermiere", "cuoco", "sviluppatore-software", "commesso", "ingegnere-meccanico", "magazziniere", "contabile")

COPY: dict[str, dict[str, Any]] = {
    "it": {
        "folder": "dove", "other": "../where/", "other_name": "English", "home": "../index.html",
        "title": "Dove ti conviene andare a lavorare in Europa",
        "description": "Scrivi il tuo lavoro e vedi in quale Paese europeo conviene andare: quanto vale lo stipendio rispetto "
                       "all’Italia, quante offerte ci sono oggi, quante sono in inglese o in italiano.",
        "nav": "Sezioni", "nav_countries": "Tutti i paesi", "nav_app": "Apri l’app",
        "h1": "Dove ti conviene andare",
        "lede": "Scrivi il tuo lavoro. Per ogni Paese vedi quanto vale lo stipendio rispetto all’Italia, quante offerte "
                "ci sono oggi e quante sono scritte in inglese o in italiano.",
        "ask": "Che lavoro fai?", "example": "Per esempio: idraulico", "try": "Prova con", "clear": "Cancella",
        "noscript": "Per confrontare i Paesi serve JavaScript, che in questo browser è spento.",
        "how_h": "Come si calcola",
        "how_p": "La regola è la stessa per tutti i lavori. Ogni Paese prende fino a 100 punti; quelli dove lo stipendio vale meno che in Italia vengono dopo gli altri.",
        "weights": [("50", "Stipendio", "Quello che ti resta in tasca, tolte le tasse e i prezzi, rispetto all’Italia."),
                    ("30", "Offerte", "Quante ne troviamo oggi con quel lavoro nel titolo."),
                    ("20", "Lingua", "Quante sono scritte in inglese o in italiano.")],
        "facts": [
            ("Gli stipendi sono di Eurostat, anno 2022.",
             "È l’ultimo anno in cui tutti i Paesi hanno contato le paghe allo stesso modo. Valgono per il gruppo di mestieri, "
             "non per il singolo: un infermiere e un ingegnere stanno nello stesso gruppo. Il netto è di chi vive solo, senza figli."),
            ("Le offerte sono quelle di oggi.",
             "Le leggiamo ogni notte dalle pagine delle aziende, non da tutti i siti di annunci: in un Paese possono essercene "
             "altre. Con meno di 8 offerte un Paese resta fuori dalla classifica."),
            ("Si confrontano i Paesi dove lavori senza permesso.",
             "Sono l’Unione europea, la Svizzera, la Norvegia, l’Islanda e il Liechtenstein. Gli altri sono contati a parte."),
            ("Non sa tutto di te.",
             "Non conta l’affitto della città, la famiglia, le lingue che parli o il tempo per farti riconoscere un titolo."),
        ],
        "sources": "Tabelle, passaggi e limiti", "final_h": "Trova le offerte adatte al tuo CV",
        "final_p": "L’app le confronta con quello che sai fare, sul tuo dispositivo.", "final_cta": "Apri l’app",
        "foot": "Licenza MIT.", "privacy": ("../privacy.html", "Privacy"), "terms": ("../termini.html", "Termini d’uso"),
        "share_h": "Condividi", "share_wide": "Orizzontale", "share_tall": "Verticale", "share_do": "Condividi l’immagine",
        "share_save": "Scarica l’immagine", "share_copy": "Copia il link", "share_close": "Chiudi",
        "share_shape": "Formato", "share_alt": "Anteprima dell’immagine",
        "cols": ["Paese", "Stipendio", "Offerte", "Ingl. o ital.", "Punti"],
        "order": "Ordina per", "orders": [("points", "Punti"), ("pay", "Stipendio"), ("offers", "Offerte"), ("read", "Lingua")],
        "words": {
            "go": {"": "{job}: ti conviene andare in", "NL": "{job}: ti conviene andare nei", "MT": "{job}: ti conviene andare a",
                   "CY": "{job}: ti conviene andare a"},
            "date": "Offerte del {date}",
            "few_h": "{job}: oggi ci sono troppo poche offerte per dirlo",
            "few_p": "Sotto trovi solo dove lo stipendio vale di più. All’estero oggi contiamo {n}.",
            "few_none": "Sotto trovi solo dove lo stipendio vale di più. Oggi all’estero non troviamo offerte con questo lavoro nel titolo.",
            "none_h": "{job}: dove oggi c’è lavoro si guadagna meno che in Italia",
            "none_p": "Contiamo i Paesi con almeno 8 offerte. Quelli con meno offerte sono in fondo.",
            "offers": ["{n} offerta", "{n} offerte"], "no_offers": "nessuna offerta",
            "fig_pay": "quello che compri con lo stipendio, rispetto all’Italia",
            "fig_offers": ["offerta oggi", "offerte oggi"],
            "fig_read": "delle offerte è in inglese o in italiano",
            "need": "Per le altre serve {langs}.", "need_all": "Serve {langs}.", "or": " o ",
            "fig_unknown": "Pochi testi per dire in che lingua sono le offerte.",
            "search": "Cerca queste offerte", "see": "Vedi le offerte", "share": "Condividi", "guide": "Guida al trasferimento",
            "row": "{country}: stipendio {pay} rispetto all’Italia, {offers}, {points}",
            "row_read": "{r}% in inglese o italiano", "row_points": "{p} punti su 100",
            "row_unranked": "fuori classifica", "italy": "Italia, il punto di partenza",
            "net": "In {country} il netto è circa {net} l’anno. Con i prezzi di lì compri quanto in Italia con {worth}. "
                   "In Italia lo stesso gruppo prende circa {home}.",
            "net_in": {"NL": "Nei Paesi Bassi", "MT": "A Malta", "CY": "A Cipro"},
            "extra": {"CH": "In Svizzera l’assicurazione sanitaria si paga a parte: è da togliere da questo netto.",
                      "NL": "Nei Paesi Bassi l’assicurazione sanitaria di base si paga a parte: è da togliere da questo netto."},
            "all": "Mostra tutti i {n} Paesi",
            "group": "Stima per il gruppo «{group}», dati {year}.",
            "stand_in": "I dirigenti sono confrontati come professionisti, perché l’Italia ne conta molti meno degli altri.",
            "stated": "Negli annunci che scrivono lo stipendio ({n}) la metà offre più di {pay} lordi l’anno.",
            "regulated": "Prima di lavorare, in molti Paesi serve il riconoscimento del titolo.",
            "regulated_link": "Controlla sul registro europeo",
            "under": "Meno di 8 offerte", "permit": "Serve un permesso di lavoro",
            "unknown": "Non abbiamo ancora contato «{text}».", "unknown_link": "Cercalo nell’app",
            "missing": "I dati di oggi non sono arrivati. Riprova più tardi, oppure cerca nell’app.",
            "copied": "Link copiato", "copy_failed": "Copia non riuscita: {url}",
            "share_text": "{go} {country}. Lì lo stipendio vale il {pay} rispetto all’Italia e oggi ci sono {offers}. Prova con il tuo lavoro:",
            "card_source": "Stipendi: Eurostat {year}. {date}.",
        },
    },
    "en": {
        "folder": "where", "other": "../dove/", "other_name": "Italiano", "home": "../index.en.html",
        "title": "Where it pays to move for work in Europe",
        "description": "Type your job and see which European country is worth moving to: what the pay buys compared with Italy, "
                       "how many openings there are today, how many are in English or Italian.",
        "nav": "Sections", "nav_countries": "All countries", "nav_app": "Open the app",
        "h1": "Where it pays to go",
        "lede": "Type your job. For each country you see what the pay buys compared with Italy, how many openings there are "
                "today, and how many are written in English or Italian.",
        "ask": "What do you do?", "example": "For example: plumber", "try": "Try", "clear": "Clear",
        "noscript": "Comparing countries needs JavaScript, which is off in this browser.",
        "how_h": "How it is worked out",
        "how_p": "The rule is the same for every job. Each country gets up to 100 points; those where the pay is worth less than in Italy come after the others.",
        "weights": [("50", "Pay", "What is left in your pocket after tax and prices, compared with Italy."),
                    ("30", "Openings", "How many we find today with that job in the title."),
                    ("20", "Language", "How many are written in English or Italian.")],
        "facts": [
            ("Pay comes from Eurostat, for 2022.",
             "It is the last year every country counted pay the same way. The figures are for a group of jobs, not for one: a "
             "nurse and an engineer are in the same group. Net pay is for a single person without children."),
            ("Openings are today’s.",
             "We read them every night from employers’ own pages, not from every job site: a country may have more. With fewer "
             "than 8 openings a country is left out of the ranking."),
            ("It ranks the countries where an EU citizen needs no permit.",
             "They are the European Union, Switzerland, Norway, Iceland and Liechtenstein. The others are counted apart."),
            ("It does not know you.",
             "It leaves out the rent in your city, your family, the languages you speak and the time a title takes to be recognised."),
        ],
        "sources": "Tables, steps and limits", "final_h": "Find the jobs that fit your CV",
        "final_p": "The app compares them with what you can do, on your own device.", "final_cta": "Open the app",
        "foot": "MIT licence.", "privacy": ("../privacy.en.html", "Privacy"), "terms": ("../terms.en.html", "Terms of use"),
        "share_h": "Share", "share_wide": "Wide", "share_tall": "Tall", "share_do": "Share the image",
        "share_save": "Download the image", "share_copy": "Copy the link", "share_close": "Close",
        "share_shape": "Shape", "share_alt": "Preview of the image",
        "cols": ["Country", "Pay", "Openings", "Eng. or Ital.", "Points"],
        "order": "Sort by", "orders": [("points", "Points"), ("pay", "Pay"), ("offers", "Openings"), ("read", "Language")],
        "words": {
            "go": {"": "{job}: it pays to go to", "NL": "{job}: it pays to go to the"},
            "date": "Openings on {date}",
            "few_h": "{job}: too few openings today to say",
            "few_p": "Below is only where the pay is worth most. Outside Italy we count {n} today.",
            "few_none": "Below is only where the pay is worth most. Today we find no openings outside Italy with this job in the title.",
            "none_h": "{job}: the countries hiring today pay less than Italy",
            "none_p": "We count the countries with at least 8 openings. Those with fewer are at the bottom.",
            "offers": ["{n} opening", "{n} openings"], "no_offers": "no openings",
            "fig_pay": "what the pay buys, compared with Italy",
            "fig_offers": ["opening today", "openings today"],
            "fig_read": "of the openings are in English or Italian",
            "need": "For the rest you need {langs}.", "need_all": "You need {langs}.", "or": " or ",
            "fig_unknown": "Too few texts to say which language the openings are in.",
            "search": "Search these openings", "see": "See the openings", "share": "Share", "guide": "Moving guide, in Italian",
            "row": "{country}: pay {pay} compared with Italy, {offers}, {points}",
            "row_read": "{r}% in English or Italian", "row_points": "{p} points out of 100",
            "row_unranked": "not ranked", "italy": "Italy, the starting point",
            "net": "In {country} net pay is about {net} a year. At prices there it buys what {worth} buys in Italy. "
                   "In Italy the same group takes home about {home}.",
            "net_in": {"NL": "In the Netherlands"},
            "extra": {"CH": "In Switzerland health insurance is paid apart: take it off this net pay.",
                      "NL": "In the Netherlands basic health insurance is paid apart: take it off this net pay."},
            "all": "Show all {n} countries",
            "group": "An estimate for the group “{group}”, {year} data.",
            "stand_in": "Managers are compared as professionals, because Italy counts far fewer of them than the others.",
            "stated": "Of the postings that state their pay ({n}), half offer more than {pay} gross a year.",
            "regulated": "In many countries your title has to be recognised before you can work.",
            "regulated_link": "Check the European register",
            "under": "Fewer than 8 openings", "permit": "A work permit is needed",
            "unknown": "We have not counted “{text}” yet.", "unknown_link": "Search for it in the app",
            "missing": "Today’s figures have not arrived. Try again later, or search in the app.",
            "copied": "Link copied", "copy_failed": "Could not copy: {url}",
            "share_text": "{go} {country}. The pay there is worth {pay} compared with Italy, and today there are {offers}. Try your own job:",
            "card_source": "Pay: Eurostat {year}. {date}.",
        },
    },
}

CSS = """
[hidden]{display:none!important}
.bar .btn-s{white-space:nowrap}
.w-hero{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:20px 48px;align-items:end;padding-top:44px;padding-bottom:26px}
.w-hero h1{margin:0;font-size:clamp(46px,6.6vw,96px);line-height:.92;font-stretch:72%}
.w-ask{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;margin-bottom:22px}
.w-ask label{font-size:20px;font-weight:700;font-stretch:85%}
.w-combo{position:relative}
.w-combo input{width:100%;height:66px;border:2px solid var(--ink);border-radius:12px;background:var(--card);color:var(--ink);
 font:700 26px/1 Archivo,sans-serif;font-stretch:80%;padding:0 60px 0 20px}
.w-combo input::placeholder{color:var(--muted);font-weight:500}
.w-combo input::-webkit-search-cancel-button{display:none}
.w-combo input:focus-visible{outline-offset:1px}
.w-x{position:absolute;right:9px;top:9px;width:48px;height:48px;border:0;border-radius:8px;background:none;color:var(--muted);font:400 28px/1 Archivo,sans-serif;cursor:pointer}
.w-combo input:placeholder-shown~.w-x{display:none}
.w-x:hover{background:var(--hall);color:var(--ink)}
.w-list{position:absolute;z-index:5;left:0;right:0;top:72px;margin:0;padding:6px;list-style:none;max-height:min(360px,52vh);overflow:auto;border-radius:14px;
 background:var(--card);border:1px solid var(--field);box-shadow:0 24px 48px -16px rgba(10,12,16,.4)}
.w-list li{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:12px 14px;border-radius:8px;font-size:18px;font-weight:600;cursor:pointer}
.w-list li small{font-size:14px;font-weight:400;color:var(--muted);white-space:nowrap}
.w-list li[aria-selected=true],.w-list li:hover{background:var(--hall)}
.w-try{display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:16px;color:var(--muted)}
.w-try button{height:44px;padding:0 14px;border-radius:8px;border:1px solid var(--field);background:var(--card);color:var(--ink);
 font:600 15px Archivo,sans-serif;cursor:pointer}
.w-try button:hover{border-color:var(--ink)}
.w-try button[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.w-msg{margin:0;font-size:17px}.w-msg a{color:var(--link);font-weight:600}

.w-board{min-height:560px}
.w-board .sign h2{font-size:clamp(24px,3vw,38px);line-height:1.06}
.w-answer{padding:22px 4px 24px;container-type:inline-size}
.w-word{gap:clamp(2px,.4cqw,5px);text-decoration:none}
.w-word i{--flap:#F4F4F1;--flap-lo:#E9E9E5;--seam:#C4C9CF;color:#121519;width:.76em;height:1.3em;border-radius:5px;font-weight:750;
 font-size:min(132px,calc((100cqw - var(--n,8)*5px)/(var(--n,8)*.76)))}
.w-word i.sp{background:none}
.w-figs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px 32px;margin:26px 0 0}
.w-figs div{display:flex;flex-direction:column;gap:4px}
.w-figs dt{order:2;font-size:16px;line-height:1.4;color:var(--night-ink);max-width:24em}
.w-figs dd{margin:0;font-size:clamp(40px,4.6vw,60px);font-weight:800;font-stretch:72%;line-height:1;font-variant-numeric:tabular-nums}
.w-answer .ctas{margin-top:26px}
.w-lead{margin:0;font-size:18px;color:var(--night-text);max-width:44em}
.w-warn{margin:22px 0 0;font-size:16px;color:var(--night-text)}
.w-warn a,.w-more a:not(.btn){color:var(--flap-ink);font-weight:600;text-underline-offset:3px}
.w-order{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:18px 4px 0;border-top:1px solid var(--night3);font-size:15px;color:var(--night-ink)}
.w-order div{display:flex;gap:2px;padding:3px;border-radius:10px;background:var(--night2)}
.w-order button{height:40px;padding:0 14px;border:0;border-radius:8px;background:none;color:var(--night-ink);font:600 15px Archivo,sans-serif;cursor:pointer}
.w-order button:hover{color:var(--flap-ink)}
.w-order button[aria-pressed=true]{background:var(--flap-ink);color:#121519}
.w-board :focus-visible{outline-color:var(--flap-ink)}
.w-board .btn-accent:focus-visible{outline-color:var(--flap-ink)}
.w-cols,.w-row{display:grid;grid-template-columns:14px minmax(0,1fr) 136px 126px 112px minmax(170px,.62fr);gap:clamp(10px,1.6vw,26px);align-items:center}
.w-cols{padding:16px 4px 8px;font-size:14px;color:var(--flap-dim)}
.w-cols span:nth-child(3),.w-cols span:nth-child(4),.w-cols span:nth-child(5){text-align:right}
.w-rows{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:4px}
.w-row{width:100%;border:0;background:none;padding:5px 4px;border-radius:8px;cursor:pointer;color:inherit;font:inherit;text-align:left}
.w-row:hover{background:rgba(255,255,255,.05)}
.w-rows .fl i{font-size:clamp(17px,1.9vw,25px)}
.w-row .num{justify-content:flex-end;text-align:right}
.w-row.first .lamp{background:var(--accent);box-shadow:0 0 0 4px rgba(215,38,30,.3)}
.w-row .t{font-size:18px;font-weight:600;font-variant-numeric:tabular-nums;color:var(--night-text)}
.w-meter{display:grid;grid-template-columns:minmax(0,1fr) 2.2em;gap:10px;align-items:center;font-size:18px;font-weight:700;font-variant-numeric:tabular-nums}
.w-meter span{height:8px;border-radius:4px;background:var(--night3);overflow:hidden}
.w-meter span i{display:block;height:100%;border-radius:4px;background:var(--flap-ink)}
.w-meter b{text-align:right}
.w-base{cursor:default;border-top:1px solid var(--night3);border-radius:0;margin-top:6px;padding-top:12px}
.w-base:hover{background:none}
.w-base .fl i{color:var(--flap-dim)}
.w-sub{display:none}
.w-all{display:block;width:100%;min-height:48px;margin-top:6px;border:1px solid var(--night3);border-radius:10px;background:none;color:var(--flap-ink);
 font:600 16px Archivo,sans-serif;cursor:pointer}
.w-all:hover{background:var(--night2)}
.w-more{padding:6px 4px 18px 40px;max-width:52em;font-size:16px;line-height:1.55;color:var(--night-text)}
.w-more p{margin:0 0 8px}.w-more .small{font-size:14px;color:var(--night-muted)}
.w-more .cp-ctas{margin-top:14px;align-items:center;gap:10px 18px}
.w-rest{margin:18px 0 0;padding:16px 4px 0;border-top:1px solid var(--night3);display:grid;gap:8px;font-size:15px;line-height:1.5;color:var(--night-ink)}
.w-rest p{margin:0}.w-rest b{color:var(--flap-ink)}

.w-how{padding-top:84px;padding-bottom:84px}
.w-how>p{margin:14px 0 0;font-size:18px;color:var(--body)}
.w-rule{display:grid;grid-template-columns:50fr 30fr 20fr;gap:6px;list-style:none;margin:30px 0 0;padding:0}
.w-rule li::before{content:"";height:14px;margin-bottom:10px;background:var(--ink)}
.w-rule li{display:flex;flex-direction:column;gap:4px;font-size:16px;color:var(--body)}
.w-rule b{font-size:clamp(34px,4vw,52px);line-height:1;font-weight:800;font-stretch:72%;color:var(--ink);font-variant-numeric:tabular-nums}
.w-rule strong{font-size:20px;font-stretch:85%;color:var(--ink)}
.w-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:28px 48px;margin-top:48px}
.w-facts h3{margin:0 0 6px;font-size:22px;line-height:1.15}
.w-facts p{margin:0;font-size:17px;color:var(--body)}
.w-src{margin:30px 0 0}.w-src a{color:var(--link);font-weight:600;text-underline-offset:3px}
.w-final{background:var(--hall);padding:64px 0}
.w-final .wrap{display:flex;justify-content:space-between;align-items:center;gap:20px 40px;flex-wrap:wrap}
.w-final p{margin:8px 0 0;font-size:18px;color:var(--body)}

/* The share sheet floats over the page: glass. */
.w-share{width:min(680px,calc(100vw - 24px));max-height:calc(100dvh - 24px);overflow:auto;padding:22px;border:1px solid var(--glass-edge);border-radius:22px;color:var(--ink);background:var(--glass);
 box-shadow:0 40px 80px -20px rgba(10,12,16,.5),inset 0 1px 0 var(--glass-hi);-webkit-backdrop-filter:blur(28px) saturate(180%);backdrop-filter:blur(28px) saturate(180%)}
.w-share::backdrop{background:rgba(16,19,23,.45)}
.w-share header{display:flex;justify-content:space-between;align-items:center;gap:12px}
.w-share h2{font-size:32px}
.w-close{width:44px;height:44px;border-radius:10px;border:1px solid var(--field);background:var(--card);color:var(--ink);font:400 24px/1 Archivo,sans-serif;cursor:pointer}
.w-shape{display:flex;gap:2px;padding:3px;margin:16px 0 14px;border-radius:10px;background:var(--card-2);width:max-content}
.w-shape button{height:40px;padding:0 16px;border:0;border-radius:8px;background:none;color:var(--body);font:600 15px Archivo,sans-serif;cursor:pointer}
.w-shape button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.w-share canvas{display:block;margin:0 auto;max-width:100%;max-height:min(56dvh,560px);border-radius:12px}
.w-share .ctas{margin-top:18px}.w-share .btn{cursor:pointer}.w-share .btn-line{background:none}.w-share .btn-line:hover{background:var(--ink)}
.w-said{margin:12px 0 0;min-height:1.5em;font-size:15px;color:var(--body);overflow-wrap:anywhere}

@media (max-width:900px){.w-hero{grid-template-columns:minmax(0,1fr);gap:14px;padding-top:30px}
 .w-cols,.w-row{grid-template-columns:14px minmax(0,1fr) 136px 92px 78px 102px}}
@media (max-width:720px){
 .w-combo input{height:58px;font-size:22px;padding-left:16px}.w-x{top:5px;right:5px}.w-list{top:64px}
 .w-try{flex-wrap:nowrap;overflow-x:auto;margin:0 -16px;padding:2px 16px 4px;scrollbar-width:none}.w-try>*{flex:none}
 .w-figs{grid-template-columns:minmax(0,1fr);gap:0;margin-top:20px}
 .w-figs div{display:grid;grid-template-columns:5.6em minmax(0,1fr);align-items:center;gap:14px;padding:12px 0;border-top:1px solid var(--night3)}
 .w-figs dt{order:0;grid-column:2;grid-row:1;font-size:15px}.w-figs dd{grid-column:1;font-size:38px}
 .w-cols{display:none}
 .w-order{flex-direction:column;align-items:stretch;padding-bottom:12px}
 .w-order div{display:grid;grid-template-columns:repeat(4,auto)}.w-order button{padding:0 6px;height:44px}
 .w-row{grid-template-columns:10px minmax(0,1fr) auto;gap:4px 10px;padding:9px 2px}
 .w-row>.t,.w-row>.c-n,.w-row>.w-meter{display:none}
 .w-sub{display:block;grid-column:2/-1;font-size:15px;color:var(--night-ink)}
 .w-rows .fl i{font-size:20px}
 .w-more{padding-left:22px}
 nav.links .w-lang{display:inline-flex;padding:0 8px}
 .w-rule{grid-template-columns:minmax(0,1fr);gap:24px}.w-rule li:nth-child(2)::before{width:60%}.w-rule li:nth-child(3)::before{width:40%}
 .w-final .btn{flex:1 1 100%}
 .w-share{padding:16px}}
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){.w-share{background:var(--bg)}}
@media (prefers-reduced-transparency:reduce),(prefers-contrast:more){.w-share{background:var(--bg);-webkit-backdrop-filter:none;backdrop-filter:none}}
@media (forced-colors:active){.w-row.first{outline:2px solid Highlight}.w-meter span{border:1px solid CanvasText}.w-meter span i{background:CanvasText}
 .w-order button[aria-pressed=true],.w-shape button[aria-pressed=true],.w-try button[aria-pressed=true]{outline:2px solid Highlight}}
"""


def where_page(lang: str, *, css: str, mark: str, name: str, repo: str, guides: dict[str, str], groups: dict[str, str]) -> str:
    """The page in one language. `guides` are the moving guides by country, `groups` the ISCO major groups' names."""
    c = COPY[lang]
    style = css.replace("url(fonts/", "url(../fonts/") + CSS
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    data = {**c["words"], "lang": lang, "other": c["other"],
            "languages": LANGUAGES, "guides": guides, "groups": groups, "try": TRY, "register": REGISTER, "name": name}
    words = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    e = escape
    weights = "".join(f"<li><b>{n}</b><strong>{e(t)}</strong>{e(p)}</li>" for n, t, p in c["weights"])
    facts = "".join(f"<div><h3>{e(t)}</h3><p>{e(p)}</p></div>" for t, p in c["facts"])
    orders = "".join(f'<button type="button" data-order="{k}" aria-pressed="{str(k == "points").lower()}">{e(t)}</button>'
                     for k, t in c["orders"])
    cols = "".join(f"<span>{e(t)}</span>" for t in c["cols"])
    image = repo.replace("github.com", "raw.githubusercontent.com") + f"/main/docs/img/where-{lang}.png"
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; connect-src 'self'; img-src 'self' blob:; style-src 'sha256-{digest}'; font-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(c['title'])}: {name}</title>
<meta name="description" content="{e(c['description'])}">
<meta property="og:title" content="{e(c['title'])}">
<meta property="og:description" content="{e(c['description'])}">
<meta property="og:image" content="{image}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{name}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<link rel="icon" href="../brand/mark.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="../brand/apple-touch-icon.png">
<link rel="alternate" hreflang="{'en' if lang == 'it' else 'it'}" href="{c['other']}index.html">
<link rel="preload" href="../fonts/archivo-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="../app/feed/where.json" as="fetch" crossorigin>
<style>{style}</style></head><body>
<header class="top"><div class="wrap bar">
  <a class="brand" href="{c['home']}">{mark}<span>{name}</span></a>
  <nav class="links" aria-label="{e(c['nav'])}">
{'<!-- lavoro:nav -->' + chr(10) if lang == 'it' else ''}    <a class="lnk" href="{c['home']}#paesi">{e(c['nav_countries'])}</a>
    <a class="lnk w-lang" id="other" href="{c['other']}" hreflang="{'en' if lang == 'it' else 'it'}">{c['other_name']}</a>
    <a class="btn btn-accent btn-s" href="../app/?lang={lang}">{e(c['nav_app'])}</a></nav>
</div></header>
<main id="top">
<section class="wrap w-hero"><h1>{e(c['h1'])}</h1><p class="lede">{e(c['lede'])}</p></section>
<section class="wrap">
  <form class="w-ask" id="ask" role="search">
    <label for="job">{e(c['ask'])}</label>
    <div class="w-combo">
      <input id="job" type="search" role="combobox" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search" aria-autocomplete="list" aria-expanded="false" aria-controls="jobs" placeholder="{e(c['example'])}">
      <button type="button" class="w-x" id="clear" aria-label="{e(c['clear'])}">×</button>
      <ul class="w-list" id="jobs" role="listbox" aria-label="{e(c['ask'])}" hidden></ul>
    </div>
    <p class="w-msg" id="msg" role="status" hidden></p>
    <div class="w-try" id="try"><span>{e(c['try'])}</span></div>
  </form>
  <noscript><p class="note">{e(c['noscript'])}</p></noscript>
  <div class="board w-board" id="board" aria-busy="true">
    <div class="sign"><h2 id="say" aria-live="polite"></h2><span id="date"></span></div>
    <div class="w-answer" id="answer"></div>
    <div class="w-order" id="order" hidden><span id="order-l">{e(c['order'])}</span><div role="group" aria-labelledby="order-l">{orders}</div></div>
    <div class="w-cols" aria-hidden="true" hidden id="cols"><span></span>{cols}</div>
    <ul class="w-rows" id="rows"></ul>
    <div class="w-rest" id="rest" hidden></div>
  </div>
</section>
<section class="wrap w-how">
  <h2>{e(c['how_h'])}</h2><p>{e(c['how_p'])}</p>
  <ul class="w-rule">{weights}</ul>
  <div class="w-facts">{facts}</div>
  <p class="w-src"><a href="{SOURCES}">{e(c['sources'])}</a></p>
</section>
<section class="w-final"><div class="wrap"><div><h2>{e(c['final_h'])}</h2><p>{e(c['final_p'])}</p></div>
  <a class="btn btn-accent" href="../app/?lang={lang}">{e(c['final_cta'])}</a></div></section>
</main>
<dialog class="w-share" id="share" aria-labelledby="share-h">
  <header><h2 id="share-h">{e(c['share_h'])}</h2><button type="button" class="w-close" id="share-close" aria-label="{e(c['share_close'])}">×</button></header>
  <div class="w-shape" role="group" aria-label="{e(c['share_shape'])}"><button type="button" data-shape="wide">{e(c['share_wide'])}</button><button type="button" data-shape="tall">{e(c['share_tall'])}</button></div>
  <canvas id="card" role="img" aria-label="{e(c['share_alt'])}"></canvas>
  <div class="ctas"><button type="button" class="btn btn-accent" id="share-do" hidden>{e(c['share_do'])}</button>
    <button type="button" class="btn btn-line" id="share-save">{e(c['share_save'])}</button>
    <button type="button" class="btn btn-line" id="share-copy">{e(c['share_copy'])}</button></div>
  <p class="w-said" id="said" role="status"></p>
</dialog>
<footer><div class="wrap">
  <span>{e(c['foot'])} <a href="{repo}">{repo.replace('https://', '')}</a></span>
  <span><a href="{c['privacy'][0]}">{c['privacy'][1]}</a>, <a href="{c['terms'][0]}">{e(c['terms'][1])}</a></span>
</div></footer>
<script type="application/json" id="words">{words}</script>
<script src="../dove/where.js" defer></script>
</body></html>
"""
