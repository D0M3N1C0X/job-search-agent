"""The privacy notice and the terms of use of the public site, in Italian and English.

tools/build_site.py writes them to docs/ with the site's own look:

    docs/privacy.html     docs/privacy.en.html
    docs/termini.html     docs/terms.en.html

Every sentence here has to stay true of the code. What the page says about the app (the CV is read in the
browser, nothing leaves the site, only the confirmed choices are kept on the device) is what
tests/web/e2e.mjs checks on every change; what it says about counting visits is what tools/build_web.py --count
does. When either changes, this file changes in the same commit, with UPDATED moved to that day.

Where the site is hosted follows jsa/public_site.py: GitHub Pages alone until DOMAIN is set, then Cloudflare
on that domain with GitHub Pages as a copy. Setting DOMAIN changes these pages, so it comes with UPDATED moved.

CONTACT is the one public address for privacy and everything else. Until it is set, the pages print
CONTACT_MISSING and tests/test_legal.py says so; it does not fail, so the drafts can be reviewed, but the site
must not go out with it.
"""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jsa import public_site  # noqa: E402

CONTACT = ""                         # the public address, e.g. privacy@<the Abroadway domain>
CONTACT_MISSING = "[indirizzo email da definire]"
UPDATED = {"it": "30 dicembre 2026", "en": "30 December 2026"}
OWNER = "Domenico Perroni"
REPO = "https://github.com/D0M3N1C0X/job-search-agent"
E2E = f"{REPO}/blob/main/tests/web/e2e.mjs"
SCORING = f"{REPO}/blob/main/docs/scoring.md#how-often-it-is-right"
GITHUB_PAGES = ("https://docs.github.com/en/pages/getting-started-with-github-pages/"
                "what-is-github-pages#data-collection")
GITHUB_PRIVACY = "https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement"
CLOUDFLARE_PRIVACY = "https://www.cloudflare.com/privacypolicy/"
GOATCOUNTER = "https://www.goatcounter.com/help/privacy"
GARANTE = "https://www.garanteprivacy.it"
EDPB = "https://www.edpb.europa.eu/about-edpb/about-edpb/members_en"
ESCO = "https://esco.ec.europa.eu"


def contact() -> str:
    if not CONTACT:
        return CONTACT_MISSING
    return f'<a href="mailto:{escape(CONTACT)}">{escape(CONTACT)}</a>'


def forwarded() -> bool:
    """The contact address is on the site's own domain, so Cloudflare's email forwarding carries the mail."""
    return bool(public_site.DOMAIN) and CONTACT.lower().endswith("@" + public_site.DOMAIN.lower())


def hosting(lang: str) -> list[str]:
    """Who serves the site, and what they see of a visit: GitHub Pages alone, or Cloudflare on the own domain."""
    domain = public_site.DOMAIN
    pages = public_site.PAGES.replace("https://", "")
    if lang == "it":
        github = (f"su GitHub Pages {a(GITHUB_PAGES, 'l’indirizzo IP di chi visita viene registrato per motivi di sicurezza')}. "
                  f"Quel registro è di GitHub, che lo tratta secondo la {a(GITHUB_PRIVACY, 'propria informativa')}; "
                  "noi non vi abbiamo accesso.")
        if not domain:
            return [f"Il sito è servito da GitHub Pages, di GitHub, Inc. Come scrive GitHub, quando si visita un sito {github}",
                    "Se il sito passerà a un altro servizio di hosting, questa pagina lo dirà prima del passaggio."]
        said = [f"Il sito {escape(domain)} è servito da Cloudflare, Inc. (Stati Uniti), che lo distribuisce dalla sua "
                "rete. Per consegnare le pagine e proteggerle dagli abusi, Cloudflare tratta l’indirizzo IP di chi visita "
                f"per nostro conto, come responsabile del trattamento, secondo la {a(CLOUDFLARE_PRIVACY, 'propria informativa')}. "
                "Cloudflare aderisce al Data Privacy Framework tra Unione europea e Stati Uniti. Non attiviamo i registri "
                "delle richieste che Cloudflare può tenere per noi, e non vediamo chi visita.",
                f"Una copia identica resta su GitHub Pages ({escape(pages)}). Come scrive GitHub, quando si visita un sito {github}"]
        if forwarded():
            said.append(f"I messaggi a {escape(CONTACT)} passano dall’inoltro email di Cloudflare, che li consegna alla "
                        f"casella di {OWNER}.")
        return said
    github = (f"visited {a(GITHUB_PAGES, 'the visitor’s IP address is logged and stored for security purposes')}. "
              f"That log is GitHub’s, handled under {a(GITHUB_PRIVACY, 'its own privacy statement')}; we have no "
              "access to it.")
    if not domain:
        return [f"The site is served by GitHub Pages, from GitHub, Inc. As GitHub puts it, when a GitHub Pages site is {github}",
                "If the site moves to another host, this page will say so before the move."]
    said = [f"The site {escape(domain)} is served by Cloudflare, Inc. (United States), from its network. To deliver the "
            "pages and protect them from abuse, Cloudflare processes the visitor’s IP address on our behalf, as a "
            f"processor, under {a(CLOUDFLARE_PRIVACY, 'its own privacy policy')}. Cloudflare takes part in the EU-U.S. "
            "Data Privacy Framework. We do not turn on the request logs Cloudflare can keep for us, and we do not see "
            "who visits.",
            f"An identical copy stays on GitHub Pages ({escape(pages)}). As GitHub puts it, when a GitHub Pages site is {github}"]
    if forwarded():
        said.append(f"Messages to {escape(CONTACT)} go through Cloudflare’s email forwarding, which delivers them to "
                    f"{OWNER}’s mailbox.")
    return said


def a(href: str, text: str) -> str:
    return f'<a href="{escape(href)}" rel="noopener">{text}</a>'


# One page = a title, a lede, and sections of (heading, [paragraph or ("ul", [items])]).
def privacy(lang: str) -> dict:
    mail = contact()
    if lang == "it":
        return {
            "title": "Privacy",
            "kicker": "Informativa privacy",
            "lede": "Abroadway legge il tuo CV nel browser e non lo manda a nessuno. Niente account, niente cookie, "
                    "niente profili. Qui sotto, nel dettaglio, cosa passa e dove.",
            "sections": [
                ("In breve", [("ul", [
                    "Il CV resta sul tuo dispositivo: lo legge il programma che gira nella pagina, non un server.",
                    "Il dispositivo ricorda la tua ricerca, per ritrovarla con le offerte nuove: si spegne con un tocco. Il CV mai.",
                    "Il sito non usa cookie e non ti segue su altri siti.",
                    "Le visite si contano in forma aggregata, per pagina e paese, senza conservare il tuo indirizzo IP.",
                ])]),
                ("Chi è il titolare", [
                    f"Il titolare del trattamento è {OWNER}, persona fisica, che cura Abroadway come progetto gratuito "
                    f"e a codice aperto. Per qualsiasi domanda su questa pagina o sui tuoi dati: {mail}.",
                ]),
                ("Il CV e le scelte nell’app", [
                    "Quando carichi un CV nell’app, il file viene letto nella pagina da Python eseguito nel browser. "
                    "La pagina scarica dal sito solo ciò che le serve (il programma, la classificazione ESCO, le "
                    "offerte della notte) e non invia nulla: nessun server riceve il CV né quello che ne ricavi. "
                    "Quali file di offerte scarica dipende dai paesi e dai mestieri che cerchi: chi ospita il sito "
                    "vede gli indirizzi dei file richiesti, come per qualsiasi sito.",
                    f"Non è solo una promessa: a ogni modifica del codice {a(E2E, 'una prova automatica')} apre "
                    "l’app in Chromium, carica un CV con parole di controllo e fallisce se una richiesta esce dal "
                    "sito, se usa altro che una semplice lettura o se porta con sé una di quelle parole.",
                    "Perché tu ritrovi la ricerca, con le offerte nuove in cima, il browser conserva nella sua memoria "
                    "locale ciò che hai scritto o confermato: mestieri, competenze, patenti, certificati e programmi che hai, paesi, "
                    "lavoro da remoto, lingue, anni di esperienza, città, le offerte segnate come simili o non adatte, i filtri, le offerte salvate e quelle aperte, le "
                    "candidature che segni (l’offerta, a che punto è, le date e le note che scrivi), se cerchi in coppia il mestiere, le lingue e gli anni di esperienza di chi parte con te, "
                    "i piani di trasferimento (il Paese, le date che scrivi, ciò che spunti e ciò che aggiungi, l’offerta da cui parti, i numeri del conto per partire: stipendio, affitto, spese), "
                    "i colloqui che prepari (le domande, quanto paga l’offerta, ciò che spunti e le tue risposte, con le righe del CV che ci metti tu), e la "
                    "data dell’ultima lista di offerte che hai visto, per segnarti alla visita dopo quelle nuove. "
                    "Il file del CV non viene mai conservato. L’app lo dice sotto i risultati e lo spegni lì, con «Non salvarla», o "
                    "nella schermata della ricerca, togliendo la spunta a «Ricorda le mie scelte su questo dispositivo»: "
                    "restano solo la lingua della pagina e il fatto che hai detto di no. Questi dati non lasciano il dispositivo e noi non li vediamo; li cancelli "
                    "con il pulsante nell’app o svuotando i dati del sito nel browser. «Scarica una copia» salva offerte, "
                    "candidature, piani e colloqui in un file sul tuo computer o telefono, che resta tuo.",
                    "Perché candidature, piani e colloqui si aprano anche senza rete, da quando salvi qualcosa, o aggiungi l’app "
                    "alla schermata iniziale, il browser tiene anche una copia delle pagine dell’app (meno di 1 MB): è uguale per tutti "
                    "e non contiene niente di tuo, né il CV né le offerte. «Cancella i miei dati» toglie anche quella. L’app sulla schermata "
                    "iniziale di un iPhone ha una memoria separata da quella di Safari: per portarci ciò che hai salvato serve la copia scaricata.",
                    "Il promemoria settimanale è un file per il calendario creato dal tuo dispositivo: noi non sappiamo che "
                    "esiste. Lo stesso vale per la data di una candidatura, come un colloquio, e per le scadenze di un piano di trasferimento. «Apri in Google Calendar» apre una "
                    "pagina di Google con quei dati nel suo indirizzo (il mestiere e il link, oppure l’offerta, l’azienda e la data, "
                    "mai le note), e Google li riceve secondo la sua informativa, solo se premi quel pulsante. "
                    "Quando mandi un’offerta a qualcuno, il tuo dispositivo disegna un biglietto con ciò che dice l’annuncio, e niente "
                    "di te. Il link che lo accompagna nomina solo l’offerta, dopo il «#»: una parte dell’indirizzo che il browser "
                    "non invia a chi ospita il sito. A chi lo mandi, noi non lo sappiamo.",
                    "Se scrivi una lettera di presentazione nell’app, o adatti il CV a un’offerta, il testo, le righe del CV, il nome e i contatti "
                    "restano nella pagina finché è aperta: non vengono conservati né inviati. Il file Word lo crea il "
                    "browser. «Traducile con il browser» e «Traduci il CV con il browser», dove il browser lo offre, traducono sul dispositivo: chi "
                    "produce il browser riceve solo la richiesta di scaricare le lingue, la prima volta. "
                    "Nella lettera, il pulsante «Copia per la tua IA» mette negli appunti la bozza, le righe del CV e "
                    "l’annuncio, senza nome né contatti nella firma; se li incolli in un altro servizio, li riceve chi "
                    "lo gestisce, secondo la sua informativa.",
                ]),
                ("Il servizio che ospita il sito", hosting("it")),
                ("Il conteggio delle visite", [
                    f"Per sapere quali pagine servono, ogni pagina può chiedere a {a(GOATCOUNTER, 'GoatCounter')} di "
                    "contare una visita. La richiesta porta solo il percorso della pagina: per esempio /app/, o "
                    "/lavoro/cuoco/svizzera/ se apri le offerte per cuochi in Svizzera. "
                    "GoatCounter non usa cookie né altra memoria del browser e non conserva l’indirizzo IP: lo usa per "
                    "ricavare il paese e, per riconoscere una visita ripetuta, tiene in memoria per al massimo otto ore "
                    "il nome del sito, l’IP e il browser. Conserva solo conteggi: pagine, paesi, tipo di browser e di "
                    "sistema, larghezza dello schermo, lingua.",
                    "GoatCounter è gestito da Martin Tournoij, in Irlanda, con server di Hetzner Online in Finlandia e "
                    "Germania. La base giuridica è il legittimo interesse (art. 6, par. 1, lett. f del GDPR) a capire "
                    "come viene usato un servizio gratuito, con dati che non identificano chi visita.",
                ]),
                ("Le offerte di lavoro", [
                    "Le offerte vengono dalle bacheche pubbliche che le aziende pubblicano sui loro sistemi di "
                    "selezione. Alcune contengono il nome o il contatto di chi seleziona, come lo ha scritto "
                    "l’azienda. Ne mostriamo una copia, rinnovata ogni notte: un’offerta tolta dall’azienda sparisce "
                    "dal sito con l’aggiornamento successivo. La base giuridica è il legittimo interesse ad aiutare "
                    f"chi cerca lavoro a trovare offerte già pubbliche. Se il tuo nome compare in un’offerta e vuoi "
                    f"che lo togliamo, scrivi a {mail}.",
                ]),
                ("L’app sul computer", [
                    "Il programma che si installa sul computer (il comando jsa e la dashboard) lavora tutto sul "
                    "computer di chi lo usa: profilo, CV, candidature e database restano lì e non arrivano a noi. "
                    "Se colleghi un tuo bot di Telegram o una tua chiave Adzuna, quei servizi ricevono ciò che serve "
                    "al collegamento, secondo le loro condizioni.",
                ]),
                ("Abroadway in un assistente di intelligenza artificiale", [
                    "Se aggiungi Abroadway a un assistente come Claude, la ricerca gira sul tuo computer e scarica da questo "
                    "sito solo i file con le offerte: chi ospita il sito vede quali file chiede, non che lavoro cerchi. Non "
                    "legge il profilo né le candidature del programma jsa e non conserva le domande. Quello che scrivi "
                    "all’assistente e le offerte che gli rispondiamo li riceve chi gestisce l’assistente, secondo la sua "
                    "informativa.",
                ]),
                ("Link ad altri siti", [
                    "Aprendo un’offerta arrivi sul sito dell’azienda o della sua piattaforma di selezione, che ha la "
                    "propria informativa. L’app chiede al browser di non dire a quel sito da quale pagina arrivi.",
                ]),
                ("I tuoi diritti", [
                    "Puoi chiedere di accedere ai dati che ti riguardano, correggerli, cancellarli, limitarne l’uso, "
                    "opporti al trattamento e riceverli in un formato leggibile (articoli 15-22 del GDPR). Poiché "
                    "il sito non conserva dati che ti identificano, spesso la risposta sarà che non abbiamo nulla "
                    f"di tuo; scrivi comunque a {mail} e rispondiamo entro un mese.",
                    f"Puoi anche presentare reclamo al {a(GARANTE, 'Garante per la protezione dei dati personali')} "
                    f"o all’{a(EDPB, 'autorità del paese in cui vivi o lavori')}.",
                ]),
                ("Modifiche", [
                    "Gli avvisi via email non sono ancora attivi. Prima che lo siano, questa pagina dirà quali dati "
                    "conservano, per quanto tempo e come cancellarsi. Lo stesso vale per ogni altro cambiamento: la "
                    "pagina cambia prima del servizio, non dopo.",
                ]),
            ],
        }
    return {
        "title": "Privacy",
        "kicker": "Privacy notice",
        "lede": "Abroadway reads your CV in the browser and sends it to no one. No account, no cookies, no "
                "profiles. Below, in detail, what goes where.",
        "sections": [
            ("In short", [("ul", [
                "Your CV stays on your device: the program running in the page reads it, not a server.",
                "Your device remembers your search, to bring it back with the new jobs: one tap turns it off. Never the CV.",
                "The site uses no cookies and does not follow you to other sites.",
                "Visits are counted in aggregate, by page and country, without keeping your IP address.",
            ])]),
            ("Who is responsible", [
                f"The data controller is {OWNER}, a private individual, who runs Abroadway as a free and open-source "
                f"project. For any question about this page or your data: {mail}.",
            ]),
            ("Your CV and your choices in the app", [
                "When you drop a CV into the app, the file is read inside the page by Python running in the browser. "
                "The page downloads from the site only what it needs (the program, the ESCO classification, the "
                "night's postings) and sends nothing: no server receives the CV or anything taken from it. "
                "Which files of postings it downloads depends on the countries and occupations you search: whoever "
                "hosts the site sees the addresses of the files requested, as with any site.",
                f"That is checked, not promised: on every change to the code {a(E2E, 'an automated test')} opens the "
                "app in Chromium, drops a CV with marker words in it, and fails if any request leaves the site, does "
                "anything but read, or carries one of those words.",
                "So that you find your search again, with the new jobs first, the browser keeps in its local storage what you "
                "typed or confirmed: occupations, skills, the licences, certificates and programs you have, countries, remote work, languages, "
                "years of experience, city, the "
                "postings you marked as more like this or not for me, filters, the postings you saved and those you opened, the applications you mark (the "
                "posting, where it stands, the dates and the notes you write), if you search as a couple the job, languages and years of experience of whoever moves with you, "
                "the moving plans (the country, the dates you give, what you tick and what you add, the posting you start from, the numbers of the budget to leave: pay, rent, spending), "
                "the interviews you prepare (the questions, what the posting pays, what you tick and your answers, with the lines of the CV you put in them), and the date of the last "
                "list of postings you saw, to mark the new ones on your next visit. The CV itself is never kept. The app says so under the results, and you turn it "
                "off there, with “Do not save it”, or on the search screen, by unticking “Remember my choices on this "
                "device”: only the page’s language and your no are kept. None of it leaves "
                "the device and we never see it; delete it with the button in the app or by clearing the site’s data "
                "in your browser. “Download a copy” saves your postings, applications, plans and interviews to a file on your own device.",
                "So that applications, plans and interviews open with no network too, from when you save something, or add the app to "
                "the home screen, the browser also keeps a copy of the app’s own pages (less than 1 MB): it is the same for everyone "
                "and holds nothing of yours, neither the CV nor the postings. “Delete my data” removes it as well. The app on an "
                "iPhone’s home screen has a memory apart from Safari’s: to bring there what you saved you need the downloaded copy.",
                "The weekly reminder is a calendar file your device makes: we do not know that it exists. So is the date of an "
                "application, such as an interview, and so are the deadlines of a moving plan. “Open in Google Calendar” opens a page of Google’s with those facts in its "
                "address (the job’s name and the link, or the posting, the company and the date, never your notes), and Google "
                "receives them under its own privacy notice, only if you press it. When you send a job to somebody, "
                "your device draws a ticket with what the posting says, and nothing of yours. The link that goes with it names the posting "
                "alone, after the “#”: a part of the address the browser does not send to the site’s host. Whom you send it to, "
                "we do not know.",
                "If you write a cover letter in the app, or tailor your CV to a posting, the text, the lines of your CV, your name and your contacts "
                "stay in the page while it is open: they are neither kept nor sent. The browser makes the Word file. "
                "“Translate them with the browser” and “Translate the CV with the browser”, where a browser offers it, translate on the device: whoever "
                "makes the browser receives only the request to download the languages, the first time. "
                "In the letter, the “Copy for your AI” button puts the draft, the lines of your CV and the posting on the clipboard, "
                "without the name and contacts of the signature; if you paste them into another service, whoever runs "
                "it receives them, under its own privacy notice.",
            ]),
            ("The service that hosts the site", hosting("en")),
            ("Counting visits", [
                f"To know which pages are used, each page can ask {a(GOATCOUNTER, 'GoatCounter')} to count one visit. "
                "The request carries the page’s path and nothing else: for example /app/, or "
                "/lavoro/cuoco/svizzera/ for the page of cooks’ jobs in Switzerland. GoatCounter uses no "
                "cookies or other browser storage and does not keep the IP address: it uses it to derive the country "
                "and, to recognise a repeat visit, holds the site name, IP and browser in memory for up to eight "
                "hours. It keeps only counts: pages, countries, browser and system type, screen width, language.",
                "GoatCounter is run by Martin Tournoij, in Ireland, on servers of Hetzner Online in Finland and "
                "Germany. The legal basis is legitimate interest (Article 6(1)(f) GDPR) in understanding how a free "
                "service is used, with data that does not identify the visitor.",
            ]),
            ("The job postings", [
                "Postings come from the public job boards employers publish on their applicant tracking systems. Some "
                "carry the name or contact of a recruiter, as the employer wrote it. We show a copy, renewed every "
                "night: a posting the employer takes down leaves the site with the next update. The legal basis is "
                "legitimate interest in helping people find postings that are already public. If your name appears in "
                f"a posting and you want it removed, write to {mail}.",
            ]),
            ("The desktop app", [
                "The program you install on a computer (the jsa command and the dashboard) works entirely on that "
                "computer: profile, CV, applications and database stay there and never reach us. If you connect your "
                "own Telegram bot or Adzuna key, those services receive what the connection needs, under their terms.",
            ]),
            ("Abroadway in an AI assistant", [
                "If you add Abroadway to an assistant such as Claude, the search runs on your computer and downloads from "
                "this site only the files with the postings: whoever hosts the site sees which files it asks for, not what "
                "job you are looking for. It does not read the profile or the applications of the jsa program and does not "
                "keep your questions. What you write to the assistant, and the postings it gets back, are received by "
                "whoever runs the assistant, under its own privacy notice.",
            ]),
            ("Links to other sites", [
                "Opening a posting takes you to the employer’s site or its recruiting platform, which has its own "
                "privacy notice. The app asks your browser not to tell that site which page you came from.",
            ]),
            ("Your rights", [
                "You can ask to access the data about you, correct it, erase it, restrict its use, object to its use "
                "and receive it in a readable format (Articles 15 to 22 GDPR). Since the site keeps no data that "
                "identifies you, the answer will often be that we hold nothing of yours; write to "
                f"{mail} anyway and you will have an answer within a month.",
                f"You can also complain to the Italian {a(GARANTE, 'Garante per la protezione dei dati personali')} "
                f"or to {a(EDPB, 'the authority of the country where you live or work')}.",
            ]),
            ("Changes", [
                "Email alerts are not live yet. Before they are, this page will say what they keep, for how long and "
                "how to unsubscribe. The same goes for any other change: the page changes before the service does, "
                "not after.",
            ]),
        ],
    }


def terms(lang: str) -> dict:
    mail = contact()
    if lang == "it":
        return {
            "title": "Termini d’uso",
            "kicker": "Le regole del servizio",
            "lede": "Abroadway è gratuito, senza account e a codice aperto. Queste sono le poche regole che valgono "
                    "per il sito e per l’app nel browser.",
            "sections": [
                ("Cos’è", [
                    f"Abroadway raccoglie offerte di lavoro pubblicate dalle aziende europee e le ordina per quanto "
                    f"somigliano al tuo CV. Lo cura {OWNER} come progetto gratuito; il codice è pubblico "
                    f"({a(REPO, 'github.com/D0M3N1C0X/job-search-agent')}) con licenza MIT. Usare il sito non crea "
                    "nessun rapporto di lavoro, di agenzia o di intermediazione.",
                ]),
                ("Le offerte", [
                    "Le offerte sono copiate ogni notte dalle bacheche pubbliche delle aziende. Non le scriviamo e non "
                    "le verifichiamo una per una: possono essere chiuse, cambiate o imprecise. Prima di candidarti, "
                    "apri l’offerta sul sito dell’azienda e controlla lì. Abroadway non invia candidature per te e non "
                    "chiede nulla né a te né alle aziende.",
                ]),
                ("Il punteggio", [
                    "Il punteggio è calcolato con regole fisse e leggibili, e l’app mostra da dove viene ogni punto. È "
                    f"un’indicazione, non un consiglio: {a(SCORING, 'la misura pubblicata')} dice quante volte coincide "
                    "con il giudizio di una persona e dove sbaglia ancora. La decisione su dove candidarti resta tua.",
                ]),
                ("Retribuzioni, paesi e guide", [
                    "La retribuzione è riportata come la scrive l’offerta; la conversione in euro lordi annui è una "
                    "stima per confrontare paesi diversi. I numeri dei paesi sono medie Eurostat. Le guide e i "
                    "piani di trasferimento sono informazioni generali, con la fonte ufficiale di ogni regola: le scadenze sono calcolate dalle "
                    "date che scrivi tu, le regole cambiano, e niente di questo sostituisce un consulente fiscale, legale o previdenziale. "
                    "Il conto per partire è una stima fatta con i numeri che scrivi tu, le tasse e i prezzi medi del Paese. "
                    "Le domande per il colloquio sono quelle probabili, ricavate dall’annuncio con regole nostre: nessuna azienda ce le ha date.",
                ]),
                ("Uso corretto", [
                    "Puoi usare il sito e i suoi dati pubblici per cercare lavoro, per studio e per costruire altri "
                    "strumenti, nel rispetto delle licenze qui sotto. Non usarlo in modi che ne compromettano il "
                    "funzionamento per gli altri, per esempio con richieste automatiche a raffica.",
                ]),
                ("Disponibilità e responsabilità", [
                    "Il servizio è offerto così com’è, senza garanzia che sia sempre disponibile, completo o privo di "
                    "errori, e può cambiare o fermarsi. Nei limiti consentiti dalla legge non rispondiamo delle "
                    "decisioni prese sulla base delle offerte o dei punteggi. Nulla in questi termini limita i diritti "
                    "che la legge ti riconosce come consumatore.",
                ]),
                ("Licenze e fonti", [("ul", [
                    f"Il codice: licenza MIT ({a(REPO + '/blob/main/LICENSE', 'testo')}).",
                    f"Questo servizio usa la classificazione ESCO della Commissione europea ({a(ESCO, 'esco.ec.europa.eu')}).",
                    "I dati dei paesi: Eurostat, riutilizzabili citando la fonte.",
                    f"Le città e dove si trovano: {a('https://www.geonames.org/', 'GeoNames')}, licenza "
                    f"{a('https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0')}, ridotte a quelle che servono; i loro nomi nelle altre lingue: "
                    "Natural Earth, di pubblico dominio.",
                    "Le offerte: dalle bacheche pubbliche delle aziende, che ne restano titolari.",
                    "Le foto: Unsplash, con i nomi degli autori in fondo alla pagina principale. Il carattere Archivo: "
                    "SIL Open Font License.",
                ])]),
                ("Legge e contatti", [
                    "Questi termini sono regolati dalla legge italiana, salve le norme inderogabili del paese in cui "
                    f"vivi se usi il servizio come consumatore. Per domande o segnalazioni: {mail}.",
                    "Se questi termini cambiano, la nuova versione è pubblicata qui con la data in fondo alla pagina.",
                ]),
            ],
        }
    return {
        "title": "Terms of use",
        "kicker": "The rules of the service",
        "lede": "Abroadway is free, needs no account and is open source. These are the few rules that apply to the "
                "site and the app in the browser.",
        "sections": [
            ("What it is", [
                f"Abroadway gathers job postings published by European employers and ranks them by how closely they "
                f"match your CV. {OWNER} runs it as a free project; the code is public "
                f"({a(REPO, 'github.com/D0M3N1C0X/job-search-agent')}) under the MIT licence. Using the site creates no "
                "employment, agency or recruitment relationship.",
            ]),
            ("The postings", [
                "Postings are copied every night from employers’ public job boards. We do not write them and do not "
                "check them one by one: they may be closed, changed or inaccurate. Before applying, open the posting "
                "on the employer’s site and check it there. Abroadway sends no application on your behalf and charges "
                "nothing to you or to employers.",
            ]),
            ("The score", [
                "The score is computed by fixed rules anyone can read, and the app shows where every point came from. "
                f"It is an indication, not advice: {a(SCORING, 'the published measurement')} says how often it agrees "
                "with a person’s judgement and where it is still wrong. The decision to apply stays yours.",
            ]),
            ("Pay, countries and guides", [
                "Pay is shown as the posting states it; the gross yearly figure in euros is an estimate so that "
                "countries compare. Country figures are Eurostat averages. The relocation guides and moving plans are general "
                "information, with the official source of every rule: deadlines are counted from the dates you give, rules change, and none of it replaces a tax, legal or social "
                "security adviser. The budget to leave is an estimate from the numbers you write, the country’s taxes and its average prices. "
                "Interview questions are likely ones, drawn from the posting by rules of ours: no employer gave them to us.",
            ]),
            ("Fair use", [
                "You may use the site and its public data to look for work, for study and to build other tools, "
                "within the licences below. Do not use it in ways that stop it working for others, such as bursts of "
                "automated requests.",
            ]),
            ("Availability and liability", [
                "The service is provided as is, with no guarantee that it is always available, complete or free of "
                "errors, and it may change or stop. To the extent the law allows, we are not liable for decisions "
                "taken on the basis of the postings or the scores. Nothing in these terms limits the rights the law "
                "gives you as a consumer.",
            ]),
            ("Licences and sources", [("ul", [
                f"The code: MIT licence ({a(REPO + '/blob/main/LICENSE', 'text')}).",
                f"This service uses the ESCO classification of the European Commission ({a(ESCO, 'esco.ec.europa.eu')}).",
                "Country data: Eurostat, reusable with the source credited.",
                f"Towns and where they are: {a('https://www.geonames.org/', 'GeoNames')}, licensed "
                f"{a('https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0')}, cut down to the ones needed; their names in other languages: "
                "Natural Earth, in the public domain.",
                "Postings: from employers’ public job boards; they remain the employers’.",
                "Photos: Unsplash, with the photographers named at the foot of the home page. The Archivo typeface: "
                "SIL Open Font License.",
            ])]),
            ("Law and contact", [
                "These terms are governed by Italian law, without prejudice to the mandatory rules of the country "
                f"where you live if you use the service as a consumer. For questions or reports: {mail}.",
                "If these terms change, the new version is published here with its date at the foot of the page.",
            ]),
        ],
    }


# (kind, lang) -> file name under docs/, and the page in the other language.
FILES = {("privacy", "it"): "privacy.html", ("privacy", "en"): "privacy.en.html",
         ("terms", "it"): "termini.html", ("terms", "en"): "terms.en.html"}

LEGAL_CSS = """
.legal{max-width:780px;padding-top:48px;padding-bottom:24px}
.legal .kicker{font-size:17px;font-weight:700;color:var(--link)}
.legal h1{margin:8px 0 0;font-size:clamp(44px,6vw,80px);line-height:.94;font-stretch:72%}
.legal .lede{margin-top:18px;max-width:none}
.legal h2{margin:44px 0 0;font-size:clamp(26px,3vw,34px)}
.legal p,.legal li{font-size:17px;line-height:1.65;color:var(--body)}
.legal p{margin:12px 0 0}
.legal ul{margin:12px 0 0;padding-left:22px}
.legal li+li{margin-top:6px}
.legal a{color:var(--link)}
.legal .updated{margin-top:44px;font-size:14px;color:var(--muted)}
footer.l-foot{margin-top:56px}
"""


def body(page: dict) -> str:
    out = []
    for heading, parts in page["sections"]:
        out.append(f"<h2>{escape(heading)}</h2>")
        for part in parts:
            if isinstance(part, tuple):
                out.append("<ul>" + "".join(f"<li>{item}</li>" for item in part[1]) + "</ul>")
            else:
                out.append(f"<p>{part}</p>")
    return "\n".join(out)


def legal_page(kind: str, lang: str, css: str, mark: str, name: str) -> str:
    page = (privacy if kind == "privacy" else terms)(lang)
    other = "en" if lang == "it" else "it"
    home = "index.html" if lang == "it" else "index.en.html"
    words = {"it": ("Sezioni", "Apri l’app", "Aggiornata il", "Read it in English", "Privacy", "Termini d’uso"),
             "en": ("Sections", "Open the app", "Last updated", "Leggi in italiano", "Privacy", "Terms of use")}[lang]
    nav, app, updated, switch, p_name, t_name = words
    title = f"{page['title']}: {name}"
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{escape(title)}</title>
<meta name="description" content="{escape(page['lede'])}">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#101317" media="(prefers-color-scheme: dark)">
<link rel="icon" href="brand/mark.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="brand/apple-touch-icon.png">
<link rel="alternate" hreflang="{other}" href="{FILES[(kind, other)]}">
<link rel="preload" href="fonts/archivo-latin.woff2" as="font" type="font/woff2" crossorigin>
<style>{css}{LEGAL_CSS}</style></head><body>
<header class="top"><div class="wrap bar">
  <a class="brand" href="{home}">{mark}<span>{name}</span></a>
  <nav class="links" aria-label="{nav}"><a class="lnk" href="{FILES[(kind, other)]}" hreflang="{other}" lang="{other}">{switch}</a>
    <a class="btn btn-accent btn-s" href="app/">{app}</a></nav>
</div></header>
<main class="wrap legal">
<span class="kicker">{escape(page['kicker'])}</span>
<h1>{escape(page['title'])}</h1>
<p class="lede">{escape(page['lede'])}</p>
{body(page)}
<p class="updated">{updated} {UPDATED[lang]}.</p>
</main>
<footer class="l-foot"><div class="wrap">
  <span><a href="{FILES[('privacy', lang)]}">{p_name}</a> · <a href="{FILES[('terms', lang)]}">{t_name}</a></span>
  <span><a href="{FILES[(kind, other)]}" hreflang="{other}" lang="{other}">{switch}</a></span>
  <span><a href="{REPO}">{REPO.replace('https://', '')}</a></span>
</div></footer>
</body></html>
"""
