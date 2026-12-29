# Abroadway · job-search-agent

<a href="https://d0m3n1c0x.github.io/job-search-agent/app/"><img src="site-assets/cover.svg" alt="Abroadway finds you a job abroad. Real jobs from 1,001 European employers, and what each salary is really worth." width="100%"></a>

[![Open the app](https://img.shields.io/badge/%E2%96%B6%20Open%20the%20app-D7261E?style=for-the-badge)](https://d0m3n1c0x.github.io/job-search-agent/app/)
[![The dashboard](https://img.shields.io/badge/%E2%97%B1%20The%20dashboard-30363d?style=for-the-badge)](https://d0m3n1c0x.github.io/job-search-agent/demo/)
[![One-page brief](https://img.shields.io/badge/One--page%20brief-PDF-30363d?style=for-the-badge)](deliverables/brief.pdf)
[![CI](https://github.com/D0M3N1C0X/job-search-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/D0M3N1C0X/job-search-agent/actions/workflows/ci.yml)

**Drop a CV, get the open roles across Europe that fit it, each with the reason for its score.**
Abroadway reads ninety thousand live postings a night straight from employers' own job boards,
scores them against the CV with rules anyone can read, and does it inside the browser: no
account, nothing installed, and the CV never leaves the page. Behind it is `jsa`, the same engine
as a desktop tool that runs a whole search, from the shortlist to the tailored CV and the
funnel of replies. Free, open source, standard library only.

**[Find jobs for your CV →](https://d0m3n1c0x.github.io/job-search-agent/app/)** ·
**[See where your job pays to go →](https://d0m3n1c0x.github.io/job-search-agent/where/)** ·
**[Try the dashboard on synthetic data →](https://d0m3n1c0x.github.io/job-search-agent/demo/)** ·
**[Read the one-page brief (PDF) →](deliverables/brief.pdf)**

## In five minutes

**The problem.** Looking for work abroad means a dozen portals, each with its own search, half the
postings stale or duplicated, and no way to tell which of three hundred titles is the job you do.
The usual fixes make it worse: scrapers that break silently, and a language model asked "is this a
good fit?" that answers differently on Tuesday.

**What I built.** One Python engine with four doors: a web app that runs it in the browser, a
nightly feed built by GitHub Actions, a desktop tool with a dashboard, and a server for AI assistants. Supply comes from the
public JSON that employers' applicant tracking systems already serve. Fit is a pure function with
a breakdown. Job titles in any of 28 languages are read through ESCO, the European Commission's
classification of occupations.

**What it achieves, measured:**

| | |
|---|---|
| **Supply** | 96,703 open roles from the boards of 1,001 employers in 42 European countries, rebuilt every night (feed of 28 Dec 2026: 994 boards answered, 7 empty, none in error; every state is reported) |
| **Speed** | In all of Europe, first results 2 to 3 s after starting a search and the whole list in 5 to 25 s; with another filter, 2 to 4 s. Three jobs, 92,659 real postings, in Chromium on a desktop-class machine with the site served locally: the download comes on top |
| **Privacy, tested** | On every change a browser test drops a CV with marker words and fails if any request leaves the site or carries one of them |
| **Scoring** | 21 of 30 held-out postings scored as a person labelled them, and none worth applying to rejected ([the misses are published](docs/scoring.md#how-often-it-is-right)) |
| **Any job title** | Names the right ESCO occupation 33 times in 36 on 61 titles in 13 languages, and 63 in 79 on 94 titles as Italians write them, both sets written before the matcher was tuned on them |
| **Accessibility** | No WCAG 2.2 AA problem found by axe on desktop and phone, light and dark, on every build |
| **Engineering** | 1072 offline tests in a few seconds, zero runtime dependencies, CI on Python 3.10–3.14 and on macOS, CodeQL, ruff, `mypy --strict` |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/app-flow-dark.webp">
  <img alt="The web app on a phone, four screens for a Python developer: the start, with one field for a job title and a departures board of jobs in demand; the 4,251 jobs that fit out of 88,799 read, best first; the routes from Italy to every country that has some, with a plane on its way to Germany and what the pay is worth there; and a job in Budapest that scored 98 out of 100, with its pay and what that pay is worth in Italy." src="docs/img/app-flow-light.webp">
</picture>

<sub>An invented Python developer in Milan who wants to move, against the real feed of 27 December 2026.</sub>

**No CV, one question: where does my job pay to go?** [A page of its own](https://d0m3n1c0x.github.io/job-search-agent/where/)
answers for 119 jobs in 30 countries, from what the pay buys there (Eurostat), tonight's openings and the language they are
written in. The rule is on the page, the result is an image to share, and one tap opens those jobs in the app.

**Every job has its page.** The site lists tonight's openings by job and by country, about 1,200 pages from
[jobs abroad](https://d0m3n1c0x.github.io/job-search-agent/lavoro/) to one trade in one country, with who is hiring, in which
towns, what it pays and in which language the postings are. In Italian, because that is who they are for, and without a script.

**Or ask your assistant.** Claude, Cursor and others can search the same postings from a conversation, compare the
countries and read you a posting: [one file to open, or one line](docs/assistants.md). Free, no key, and the search runs on
your computer.

<a href="https://d0m3n1c0x.github.io/job-search-agent/where/"><img src="docs/img/where-en.png" alt="Where it pays to go: for a cook, the pay buys 61% more than in Italy in Switzerland, 37% in the Netherlands, 22% in Ireland, 16% in Germany and 15% in Austria." width="720"></a>

### How it works

```mermaid
flowchart LR
  boards["1,001 employer job boards<br/>Greenhouse · Lever · Ashby · Workday …"] -->|every night, GitHub Actions| feed["Feed<br/>one file per country"]
  esco["ESCO<br/>3,039 occupations, 28 languages"] --> app
  feed --> app["Web app<br/>the Python engine in the browser (Pyodide)"]
  cv(["CV, read in the page"]) --> app
  app --> ranked["Postings ranked,<br/>with the reason for each score"]
  boards --> cli["Desktop: jsa run"]
  cli --> db[("SQLite<br/>every posting, score, status")]
  db --> dash["Dashboard · tailored CV and letter · funnel"]
```

### Decisions worth a conversation

| Decision | Instead of | Why |
|---|---|---|
| Read employers' applicant tracking systems | Scraping job portals | Portals defend themselves and a scraper fails silently; the ATS JSON is what the employer's own careers page reads, so it stays stable |
| Score with rules and show the breakdown | Asking a language model per posting | Same posting, same CV, same number, so it can be tested; a cover letter is drafted by rule too, and a model is only ever the person's own |
| Run the engine in the browser | A server that receives CVs | Nothing to host, nothing to leak, nothing to consent to; the cost is a heavier first visit (about 11.5 MB, cached afterwards, and 9 to 24 MB of postings for all of Europe) |
| ESCO for occupations and titles | A hand-written list for one profession | Works for any CV in any EU language, not only for HR |
| Hold out a test set, publish what it gets wrong | Quoting accuracy on the data it was tuned on | Round 4 showed that adding phrases had stopped generalising, which is the finding that decides the next step |
| Prepare the application, never send it | Auto-apply | A form is a signature; the packet is ready, the person presses send |

### What it does not do yet

- **Pay is stated on few postings**: 14,493 of 96,703 (15%), more in Austria (73%), where the law asks for it, than in Germany (10%) or France (9%). The others show the average for that kind of job in that country, and say it is one.
- **Coverage is uneven**: 20,446 postings in France, 3,887 in Poland, 2,626 in Switzerland, 130 in Malta.
- **German apprenticeship titles** (Ausbildungsberufe) are not in ESCO, so the matcher names 0 of 6.
- **No email alerts yet**: the web app marks the jobs that are new since your last visit, from a date kept on your device, and puts a weekly reminder in your calendar. An email needs the project's own address first, and the [privacy notice](https://d0m3n1c0x.github.io/job-search-agent/privacy.en.html) will say what it keeps before it exists.

### Why an HR advisor built it

The scoring rules are the screening an HR advisor does by hand, written down so they can be tested:
the hard gates on language level and seniority, the gap between a title and the work, the posting
that is a talent pool and not a vacancy. Building it meant treating the job search itself as a
dataset (every posting, status change and reply in SQLite) and measuring the scorer the way a
selection process should be measured: against held-out cases, with the errors in the open.

---

## Run it yourself

The web app needs nothing. The desktop tool installs with one line and runs the whole
search as a pipeline instead of a browser-tab habit: postings from sources that do not
break, scored against your profile with rules you can read, your own boards and alerts,
a tailored CV and cover letter for each application, and the record of what you sent and
which positioning gets replies.

**Zero dependencies.** Python 3.10+ and the standard library. No `pip install`,
no LaTeX, no headless browser, no API keys. Runs on macOS and Linux; Windows
works on a best-effort basis.

**Install it with one line** — paste it into Terminal (macOS: ⌘-Space, "Terminal"):

```bash
curl -fsSL https://raw.githubusercontent.com/D0M3N1C0X/job-search-agent/main/install.sh | bash
```

It needs Python 3.10 or newer and says where to get it if you do not have it;
it does not need git, an administrator password, or anything outside your home
directory. It puts the code in `~/job-search-agent`, a `jsa` command on your
PATH and, on macOS, a **Job Pipeline** app; then it asks whether to read the CV
you already have (drag the file into the window), ask you questions instead, or
show the demo, and opens the dashboard. [`install.sh`](install.sh) is short
enough to read first, and that is the point of it.

Run the same line again, or `jsa update`, to update: the code is replaced and
`profile/` — your CV, tracks and database — is never touched. Downloaded the ZIP
from GitHub instead? Double-click **`Install.command`** inside it.

To work on the code, clone it as usual:

```bash
git clone https://github.com/D0M3N1C0X/job-search-agent && cd job-search-agent
python3 -m jsa demo       # see it working on synthetic data — nothing is fetched
python3 -m jsa install    # from here on `jsa` works from any directory
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/dashboard-dark.png">
  <img alt="The dashboard: the roles worth an hour, why one scored 94, every posting with its verdict, and the application funnel" src="docs/img/dashboard.webp">
</picture>

Then point it at your own search (the installer starts the first two for you):

```bash
jsa import ~/cv.pdf       # start from the CV you already have (.pdf, .docx, .doc, .odt, .rtf, .txt)
jsa setup                 # or answer questions instead — no JSON either way
jsa run                   # fetch, enrich, score, shortlist, dashboard — the whole loop
jsa serve                 # the dashboard, editable: statuses and notes save to the database
```

`jsa daily` runs the pipeline and notifies you **only** when something new clears
your threshold or something has gone overdue — silence otherwise, because an
alert that arrives every morning stops being an alert. `jsa install --daily
08:30,13:00,19:00` schedules it, as often as you like: an overdue reminder still
interrupts only once a day. `jsa notify telegram` connects a Telegram bot you
create, so the same notice reaches your phone with links to the postings.

`jsa doctor` checks the whole setup — interpreter, profile, database, network,
PATH — and explains anything that is wrong. It keeps working when the workspace
is the broken part, which is when you need it.

`run` is the command you actually use. Everything below it exists for when you
want one piece on its own.

### No terminal

`python3 -m jsa install` does two things. It writes a `jsa` command into the
first writable directory on your PATH (`/usr/local/bin`, else `~/.local/bin`),
so the tool stops caring which directory you are in — and it tells you plainly
if that directory is not on your PATH, with the line to fix it.

On macOS it also builds a real application in `~/Applications`:
click it and the dashboard opens, starting the local server first if it is not
already up. Add `--login` to keep the server running from login, or
`jsa uninstall` to remove all of it. `jsa where` says what is installed, where
your data lives, and whether the dashboard is reachable.

`jsa update` brings the code up to date however you installed it: `git pull
--ff-only` in a clone (it refuses, and changes nothing, if you edited the code
yourself), a fresh download for a copy the installer made, and the right pipx
or pip command for a package. `jsa update --check` only says whether there is a
newer version.

If you would rather not keep a clone at all, install it as a package:

```bash
pipx install git+https://github.com/D0M3N1C0X/job-search-agent
jsa demo
```

An installed copy keeps your workspace in `~/.jsa` instead of `./profile`, and
the demo and scratch files in `~/.cache/job-search-agent`; nothing is written
into the package itself. From a clone, `pip install -e .` gives you the same
`jsa` command with the workspace staying in `./profile`. There are no runtime
dependencies either way.

### Two launchers, if you prefer files

If you would rather not type anything, the repository ships three launchers.
Double-click them in Finder:

| | |
|---|---|
| **`Install.command`** | Runs `install.sh` on this folder: the command, the app, your profile |
| **`Run pipeline.command`** | Runs the whole loop, then opens the dashboard |
| **`Open dashboard.command`** | Opens the dashboard on what is already in the database |

They work from wherever the repository lives — nothing is hard-coded — and
find a Python 3.10 or newer the way the installer does. On the first
double-click macOS asks whether you trust the file (the one-line install avoids
the question, since nothing it downloads is marked as from the internet); the equivalents on
Linux and Windows are `jsa run --serve` and `jsa serve`.

Once the dashboard is open there is a **Run pipeline** button beside the title,
so a refresh never needs the terminal either: it streams the run's output into
the page and offers to reload when it finishes.

---

## What it does

| Stage | Command | What happens |
|---|---|---|
| **Set up** | `jsa import` | Reads the CV you already have — PDF, Word, LibreOffice, .rtf or text — and fills the profile in |
| | `jsa setup` | Or builds it from questions, picking positioning tracks from a library of eight |
| **Discover** | `jsa fetch` | Pulls from ATS boards, job-alert emails and LinkedIn guest search; deduplicates across all of them |
| **Enrich** | `jsa enrich` | Fetches full descriptions only for postings whose title already looks plausible |
| **Score** | `jsa score` | Deterministic 0–100 fit per positioning track, with hard gates and an explainable breakdown |
| **Shortlist** | `jsa top` / `jsa show` | Ranked list; per-job breakdown of exactly why it scored what it scored |
| **Apply** | `jsa apply <id>` | One command: your CV for that role, a cover letter built on your own model, packet, and a local page that fills the employer's form |
| | `jsa autoprepare` | Let `jsa daily` prepare the best few on its own each week — you still read each one and press send |
| **Decide** | `jsa next` | The single next thing to do — one posting, not a list |
| **Tailor** | `jsa brief` → `jsa docs` | Or the long way: a brief for the model, then documents from a hand-written overlay |
| **Package** | (part of `jsa docs`) | One folder per application: documents, standard form answers, submission checklist |
| **Track** | `jsa status` / `jsa due` | Application state machine with follow-up and ghosting horizons |
| **Measure** | `jsa stats` / `jsa dashboard` | Funnel, response rate by track, source mix — as text or a self-contained HTML page |
| **Check the scorer** | `jsa evaluate` | Precision and recall on labelled postings, or against your own apply and skip decisions |
| **Work** | `jsa serve` | The dashboard as a local app: filter, read the full breakdown, change a status, keep a note — written straight to SQLite |

All of it in one command: `jsa run` (add `--serve` to open the dashboard when it finishes).

### In the browser

[The web app](https://d0m3n1c0x.github.io/job-search-agent/app/) is the same
engine with nothing to install. Type a job, or drop a CV; it shows what it
read (occupations, skills, countries, languages, years) so you can correct it,
then scores the postings of the night's feed, from employers' own boards, in the
countries you chose and lists them best first, with the reason for each score. It is
made for people in Italy who want to work abroad: a CV from there starts from all of
Europe but Italy, one from anywhere else from all of it. A map beside the list
draws a route from Italy to every country with jobs that fit, with how many there are
and how such work is paid next to Italy; a tap on one shows those alone, with the
guide to moving there. Filters for country, pay, language and work mode that say
how many jobs each choice leaves, "more like this" and "not for me", and the list as a
CSV. Italian and English, keyboard and screen reader friendly, usable on a phone.

**Something to look at before you give anything.** The first screen asks one thing,
your job, and beside it a departure board shows jobs people look for with how many
are open tonight. The count is made by the same engine as the results, so a tap on
"Nurse, 470" opens a list of 470.

**The applications, on your device alone.** Save a job, mark it as sent, answered,
at interview, offered or closed; one screen lists them all, what needs you first,
with a word when ten days pass with no news. Each one holds your notes and its next
date, which stands on the departure board and goes to your calendar with one tap.
There is no account: a file you download carries them to another device.

**Ready for the interview.** For each job, the questions it is likely to raise, worked out by
rule from the posting, the kind of job and what your profile lacks, with the lines of your CV
that answer each one a tap away. What the posting leaves unsaid becomes what to ask them. Say
when it is and the board shows your clock and theirs; then practise aloud, two minutes a
question. Your answers stay on your device, and no language model is involved unless you copy
the lot into the one you use.

**Two or three jobs side by side.** A mark on each card puts it next to the others: the
pay, what is left of it, the cost of living, the language it asks for against yours, and
the guide to moving there.

**Two jobs, one move.** Say what the person leaving with you does, and the app shows the
towns where both of you would find work, nearby places counted, with the jobs of each a
tap away. Each keeps a list, languages and years of their own.

**From the offer to the move.** For 26 countries, a list of what to do before leaving, on
arrival and later: registering, tax number, health cover, home, bank. Say when you arrive,
when you start and when you have a home, and each legal deadline becomes a day, on the
board and in your calendar. Every step links the official page it was read on and says when;
what was not checked is said too. What you tick stays on your device.

**What you need to leave.** Give the rent and what you spend today: the app adds up the
deposit, the first months and the journey, then says what is left of that offer's pay every
month, after the country's taxes and at its prices. The rule on the deposit comes with its
source; the rent is always yours to give, because nobody publishes one worth trusting.

**On the home screen, and with no network.** Put it on your phone like an app. Once you have
saved something, your applications, the moving plan, the budget and the interview open on a
train with no signal too; only a search needs the connection.

**A job to send.** Every posting becomes a ticket, an image with its route, pay and
employer, and a link that opens it for a friend in an instant, account or not. Neither
says anything of whoever sends it.

**What a pay is worth back home.** An offer that states its pay also says the Italian
gross that buys the same: what that country's tax and contributions leave, how its
prices compare, and the way back, step by step, for 31 countries. The sources are in
[`relocation/PAY_LEVELS.md`](relocation/PAY_LEVELS.md). It is worked out for someone
who lives alone, without children.

**What would open more jobs.** The app counts it on the postings it just read:
the languages they are written in or ask for, and the licences, certificates and
programs they keep naming that you have not said you have. Each number lists the
jobs behind it.

**A reason to come back, without leaving an address.** The jobs new since your last
visit are marked, and one press puts a reminder in your calendar every Monday, with
the link that opens the same search.

**A cover letter for any posting, without a server or a language model.** The app
offers the lines of your CV closest to the posting as sentences to choose and
change, says what the posting asks for that you lack, and leaves you the part no
rule should write: why this employer, with what they say of themselves beside it.
English or Italian, as a Word file or as text. A button copies the draft, your CV
lines and the posting for an AI you already use, without your name or contacts
and with the instruction to make nothing up.

**Your CV, tailored to the posting, with nothing made up.** In each job, the lines
that answer the posting go first, each with the posting's words that put it there,
also when the CV is in Italian and the posting in English or German: which words
say the same is learnt from the names ESCO gives the same skills in both. Skills
the posting names and the CV does not come as a question, never written in. Take
lines out, move them, say them better, see the sheet as it changes, and download a
Word file with the headings and dates in English or Italian. What is still in the
other language is marked until somebody translates it.

The CV is read in the browser by the Python package itself, run by
[Pyodide](https://pyodide.org). The page and its worker fetch from the site and
nowhere else, with GET only, and the worker refuses anything else a script inside
it tries: no server ever receives the CV, and only the settings you confirmed are
kept on your device. That is checked, not promised: on every change,
[`tests/web/e2e.mjs`](tests/web/e2e.mjs) opens the app in Chromium, drops a CV with
marker words in it, and fails if any request leaves the site or carries one of
them (or of the letter you write), if the device keeps one, if the first results take more than a minute, or if
[axe](https://github.com/dequelabs/axe-core) finds a WCAG 2.2 AA problem on a
desktop or a phone.

The desktop app adds what a browser tab cannot: your own boards and alerts, the
documents kept with each application, and the record of what you sent.

### In an AI assistant

`jsa mcp` lets an assistant that speaks the Model Context Protocol search the public
feed. It has three tools: `search_jobs` finds postings by job title in any European
language, `get_job` reads one, `compare_countries` says where a job pays to go.

> *I'm an Italian cook, I speak Italian and B2 English. Where should I move, and which jobs are open there?*

The matching is the web app's own, by rule; the assistant puts the question and the
answer into words. It only reads: applying stays with you, on the employer's site.
The host of the feed sees which files are fetched, never what you searched; your
assistant's provider sees the conversation, as always. For Claude Desktop it is one
file to open, for Claude Code one line, for the others a few lines of JSON:
**[how to add it](docs/assistants.md)**.

### The dashboard

It opens on **Start here**: the handful of postings worth your next hour, each
with a plain-language reason it scored what it did, the catch stated honestly,
and three buttons — read it, keep it, dismiss it. Triage first; the full table,
the pipeline board and the funnel charts are one tab away.

Two modes, one page. `jsa dashboard` exports a static file you can archive or
send; `jsa serve` runs the same page on `127.0.0.1` so it can also write back.
Filter by track, verdict, country, source or status; click any posting for the
full score breakdown with the matched keywords, the gate that rejected it, the
posting text and a notes field. Light and dark, no CDN, no build step, no
dependency — `http.server` and 450 lines of hand-written CSS.

Notes and statuses go into SQLite, not into browser storage: a second copy of
the truth in `localStorage` is a copy nobody reconciles.

### Positioning tracks

The same person is several candidates depending on who is reading. This repo
makes that explicit: a **track** bundles a summary, a skill ordering, a section
order, a bullet selection and a cover-letter angle. Every posting is scored
against every track, and the winning track decides how the CV is written.

```
People Analytics Analyst  →  people_analytics  →  projects before experience, Python/SQL first
HR Advisor with Italian   →  hr_advisory       →  case work and jurisdictions first
Human Capital Consultant  →  big4_consulting   →  advisory framing, client language
```

### Any CV, any language

Tracks need not be written by hand. `jsa occupations` reads the profile against
**ESCO**, the European Commission's classification of about three thousand
occupations in 28 languages, and ranks the occupations it points to, each with
the job titles and skills that earned it. `jsa occupations --add 2423.3` turns
one into a track: its names in English, in the profile's languages and in the
languages of the countries it searches, so "Personalreferentin (m/w/d)",
"Addetta alle risorse umane" and "HR Officer" are all the same title to the
scorer; the occupations that share its work as near titles; its skills as
keywords. A name that belongs to another job counts for that one: "chef de
projet" is no cook, "Data Steward" no waiter. In the web app, a posting that shares your words
but whose title names a job with nothing in common with yours is set aside, and the card
says which job it is. `jsa occupations "Buchhalter"` names the occupation of any title.

ESCO names occupations ("human resources officer"), postings use job titles
("HR Advisor", "Chargée RH"), so a list of about 3,700 titles in eighteen
languages that ESCO lacks maps each to its occupation
(`jsa/data/market_titles.json`). Measured on 61 titles in thirteen languages
written before the matcher was tuned (`evaluation/occupations-holdout.json`):
when it names an occupation it is right 33 times in 36, and it names one for
36 of the 61. On 94 titles as Italians write them, kept aside the same way,
it named 79 and was right 63 times; their misses have joined the list since.
Titles as employers write them are harder: of 122 drawn at random from the live
feed in December 2026 it names 79 and is right 59 times, and says nothing for
the rest ([how it was measured](evaluation/README.md#occupations)).

Then the person teaches it. **More like this** and **Not for me**, in the
dashboard or with `jsa feedback`, move similar postings up or down by up to ten
points: the same role elsewhere, the same or a neighbouring occupation, a title
sharing most of its words. The breakdown says which posting it resembles and
how, and a posting marked not for me is set aside.

This service uses the ESCO classification of the European Commission. The
copy in `jsa/data/esco/` keeps only the names the matcher uses, rewritten into
the form it compares; its README lists the changes.

### Hard gates

Some things are not a matter of degree. A role demanding native Polish from a
candidate at A2 is rejected whatever else it scores, and the rejection says
which sentence in the posting triggered it. Gates cover language level,
country, seniority, years of experience asked far beyond the profile's, and
unpaid or commission-only terms. Sixteen languages are recognised as
requirements with no setup, and a language that is only named ("Dutch is a
plus", "free Dutch lessons") is not one.

### Pay, age and whether a posting is real

Every posting shows the pay it states, when it states one: read from the
board's own salary field (Ashby, Lever, Adzuna) or from the text, in the
languages of Europe — "RAL 30-35k", "12 000 – 15 000 zł brutto/mies.",
"Mindestgehalt € 3.200 brutto monatlich", "45-55 k€ brut annuel". The figure
is shown as written, in its own currency and period, with the gross year in
euros beside it so postings in different countries compare. Nothing is
guessed: a bonus, a learning budget or a funding round is not pay, a salary
Adzuna predicts is not one the employer stated, and when a posting gives no
period the page says the period was estimated. "Pay stated" filters the rest out.

Beside it, the facts that decide whether a posting is worth an hour: how many
days old it is, when it was last seen on the employer's board, whether it left
the board and came back more than once, whether it is a talent pool rather
than a vacancy, and whether an agency posts it without naming the employer.

### Measured, not asserted

`jsa evaluate` scores 160 synthetic postings, labelled by hand, and says how often the verdict
matches what a person would decide. On the 30 held out from the last change to
the rules, 21 are scored as labelled, 67% of passes are postings worth applying
to, and no posting worth applying to is rejected; [docs/scoring.md](docs/scoring.md#how-often-it-is-right)
lists what it still gets wrong. `jsa evaluate --mine` does the same against
your own decisions.

### Nothing is invented

A tailoring overlay may reorder, drop, select and reword — but every bullet it
selects is checked against the profile, character for character. A bullet that
is not in the profile is dropped and reported, never printed. The ATS keyword
check works the same way: missing keywords are listed so you can see the gap,
never silently stuffed into the document.

### Your own CVs and your own letter

If you have CVs you wrote yourself — one per positioning, one for a company you
are courting — attach them and they are sent as they are:

```bash
jsa cv add ~/CVs/CV_HR_Advisory.pdf --track hr_advisory
jsa cv add ~/CVs/CV_Revolut.pdf --company Revolut     # wins over the track
jsa cv                                                  # what is attached for what
```

A cover letter is built from `letter.json` in your workspace: your own letter,
taken apart into the sentences that are true on any posting — an anchor, the
evidence (each tagged with what it is about, so the posting picks which to
use) and the close. `profile.example/letter.json` shows the shape. The two
paragraphs no engine should write — why this company, and the honest gap — are
left as `[[WRITE: …]]` parts with hints, and the packet and the helper page say
so until they are written.

`jsa autoprepare --min-score 80 --per-week 5` has the daily run build packets
for the best new postings, at most five a week, and notify you. A `tracks` list
under `preferences.prepare` keeps the packets to the kind of role you are after.
Nothing is ever submitted: a form is a signature, and yours.

**The form's own questions.** Greenhouse, Ashby and Lever publish the questions
of an application form next to the posting. The packet reads them and lists
them on the helper page in the form's order, each with a status: *from profile*
(name, EU work authorisation), *read it* (a written answer), *write it* (only you
can: motivation, a figure still TODO), *your choice* (diversity, consent — never
filled). Open questions that recur — "a process you improved", "a project from
start to finish" — are answered from `answer_bank.json`, answers you write once
from facts in the profile (`profile.example/answer_bank.json` shows the shape).
A choice that would state something untrue is never picked because it starts
with "Yes": "Yes, I'm based in Barcelona" is left for you.

---

## Sources

| Source | Access | Reliability |
|---|---|---|
| Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee, Workable, Personio, Workday, Teamtailor | Public JSON/XML board APIs, no key | **High** — this is the backbone |
| Arbeitnow | Free public API of European postings, no key | **High** — the newest 900 postings, kept only where a track's title and an accepted country match |
| Adzuna | Search API across ten European markets, a free key of your own | **High** once the key is set; skipped, and says so, without one |
| Job-alert emails | Local `.eml` / `.mbox` files you save | **High** — lets the portal do the searching, no scraping |
| LinkedIn guest search | Unauthenticated endpoints | Best effort — rate-limited, degrades without stopping the run |
| Manual | `jsa add` | Always works |

Building the company watchlist does not involve guessing which ATS a company
uses:

```bash
jsa probe revolut monzo personio --add
# revolut   greenhouse   84 open roles   → added to watchlist
```

Arbeitnow runs by default (`"arbeitnow": false` under `search` in your profile
turns it off). Adzuna runs when `search.adzuna` lists queries, such as
`[{"what": "hr advisor", "country": "nl"}]`, and a key is set: register at
developer.adzuna.com, then set `JSA_ADZUNA_APP_ID` and `JSA_ADZUNA_APP_KEY`, or
write `{"adzuna": {"app_id": "…", "app_key": "…"}}` to `secrets.json` in your
workspace. The key never goes in `profile.json`. Portals without a public API
(StepStone, Pracuj, InfoJobs without a developer account) are not scraped; save
their alert emails instead.

Job postings and emails are treated as **data, never instructions**: text
inside them is parsed for content and never executed or followed.

**An employer missing?** The public feed reads the boards listed in
[`catalogue/candidates/`](catalogue/candidates), one company per line, and keeps
only those that answer with roles placed in Europe. Add a line in a pull request,
or [suggest one](https://github.com/D0M3N1C0X/job-search-agent/issues/new?template=add_employer.yml)
with its careers page and it is checked for you.

---

## Security

Everything the pipeline fetches is written by strangers, so it is handled as
hostile wherever it is shown: the dashboard escapes it, cannot be broken out of,
and runs under a Content-Security-Policy; only http(s) links survive; and
nothing from a posting ever reaches a shell. `jsa serve` answers this machine
only, and accepts a change only from the page it served — a web page open in
another tab cannot write to it.

[SECURITY.md](SECURITY.md) has the full picture, what is out of scope, and how
to report a problem privately.

---

## Install and set up

```bash
curl -fsSL https://raw.githubusercontent.com/D0M3N1C0X/job-search-agent/main/install.sh | bash
jsa setup                   # answer questions; it writes the profile for you
jsa probe <company-slugs> --add
jsa run
```

`jsa import` reads a CV and fills in identity, experience, education, skills and
languages. What the CV does not say is left empty, and the questions forms ask
that only you can answer are marked TODO in `answers.json`: nothing of the
example's invented person comes along, and a profile that still holds some of it
(an older import, a half-edited `jsa init`) is told so and gets no documents until
it is yours. The PDF reader is a real one: it follows each font's `/ToUnicode`
map and reconstructs lines from the text cursor, because a PDF stores glyph
codes at coordinates rather than words in lines — read naively, a Word export
comes out as unbroken gibberish. Scanned PDFs still cannot be read, and it says
so instead of importing nonsense.

`jsa setup` asks about your experience, skills, languages, where you will work
and what would rule a posting out, then writes `profile.json`, `tracks.json`
and `answers.json`. The keyword lists a scorer needs are the part nobody should
write by hand, so they come from a library of ready-made **positioning tracks**:

| | |
|---|---|
| `hr_advisory` | Employee relations, HR operations, case work |
| `people_analytics` | Attrition, engagement, pay equity, reporting |
| `hr_consulting` | HR transformation and advisory |
| `talent_acquisition` | Recruiting and sourcing |
| `learning_development` | L&D and instructional design |
| `compensation_benefits` | Reward, grading, pay transparency |
| `hrbp` | HR business partnering |
| `hr_systems` | HRIS and people technology |

Pick two or three. Everything it writes is plain JSON you edit afterwards —
especially the tracks, once you have seen what the scoring gets wrong. If you
would rather start from a file, `jsa init` copies the example instead.

`./profile/` is git-ignored. The engine is public; your CV, your applications
and your database are not. `profile.example/` holds a synthetic persona so a
fresh clone runs end to end before anyone types a personal detail.

The workspace is `./profile` in a clone and `~/.jsa` when installed as a
package. To keep it somewhere else, set `JSA_HOME=/path/to/profile` or pass
`--home`; `jsa setup`, `init` and `import` write to the same place every other
command reads from, and `jsa where` tells you which one that is.

---

## With Claude Code

The repository is also a Claude Code workspace. The CLI does the deterministic
work; the slash commands wrap the parts that need judgement.

| Command | What it does |
|---|---|
| `/hunt` | Fetch, enrich, score, and present the shortlist with a read on each |
| `/apply <id>` | Evaluate honestly, write the overlay and cover letter, build the packet, ATS-check it |
| `/interview <id>` | Company research, likely questions, STAR answers drawn from your real history |
| `/followup` | What is overdue, with drafted follow-up messages |
| `/report` | Rebuild the dashboard and read the funnel back to you |
| `/watchlist <names>` | Find each company's ATS and add it |
| `/tune` | Review scoring mistakes and adjust the tracks that caused them |

**Submitting is left to you.** Applicant tracking systems do not expose public
endpoints for sending applications, and a form is a signature: the packet gets
everything ready — documents, answers, checklist — and you press send.

---

## Architecture

```
jsa/
├── models.py      Job, Score; cross-source fingerprinting and dedup
├── cli/           The commands, one module per area of work; `--json` where another program reads them
├── store.py       SQLite: jobs, scores, applications, event log; versioned migrations
├── score.py       Deterministic scoring: one small rule per part, gates, language and seniority detection
├── pay.py         The pay a posting states: board fields or text, one footing in euros
├── freshness.py   Age, last seen, reposts, talent pools, agencies
├── feed.py        The public nightly feed: every catalogue board, one file per country
├── esco.py        Occupations in 28 languages: what a title is, what a CV points to, tracks from them
├── esco_build.py  ESCO read from the Commission's web service, packed into jsa/data/esco/
├── web.py         The web app's engine: the same scorer, run in the browser by Pyodide
├── mcp.py         The server for AI assistants, on standard input and output; its three tools are in mcp_tools.py
├── public_feed.py The public feed fetched from the site and kept by the night, for the server
├── towns.py       Which town a posting is in, and the towns two searches share; tools/build_towns.py makes the list
├── worth.py       What an offer's pay abroad is worth in Italy, after tax and at Italian prices
├── gaps.py        What would open more jobs: languages, papers and programs, counted on the postings read
├── letters.py     The web app's cover letters: true parts by rule, the reason left to the person
├── tailor.py      The web app's CV for one posting: the person's own lines in the order it asks for
├── bridge.py      Which words of two languages say the same, learnt from ESCO's names
├── interview.py   What a posting is likely to make them ask, which CV lines answer it, and what it leaves unsaid
├── feedback.py    "More like this" / "not for me", read back into the score with its reason
├── render.py      CV and cover letter from profile + track + overlay; ATS check
├── docx.py        .docx writer built on zipfile — no python-docx
├── cvfiles.py     The words of an .odt, an .rtf or an old .doc, told apart by what is inside, not by the name
├── packet.py      Per-application submission folder
├── dashboard.py   Funnel analytics and the page payload
├── webapp.py      The dashboard page; its CSS and JS live in assets/, no framework
├── serve.py       Local writable dashboard (stdlib http.server, loopback only)
├── config.py      Profile resolution (./profile, $JSA_HOME, or the demo)
└── sources/
    ├── ats.py       Eight ATS providers, fetch split from parse
    ├── linkedin.py  Guest search, best effort
    └── mailbox.py   Job-alert email parsing

docs/dove/         "Where it pays to go": the page's script and its Italian page; docs/where/ is the English one
tools/jobs_page.py The pages of jobs abroad, written each night from the feed; tools/build_jobs.py says which there are
docs/assistants.md How to add Abroadway to an AI assistant; tools/build_bundle.py makes the file for Claude Desktop
docs/app/          The web app's page, its worker, its words and its map; tools/build_web.py puts the site together
```

Every adapter separates fetching from parsing, so the whole source layer is
tested offline against captured payloads.

```bash
python3 -m unittest discover -s tests -t .
```

No network, no fixtures on disk, runs in a few seconds. CI runs the suite on
Linux (Python 3.10 through 3.14) and, on every pull request, on macOS, alongside
ruff, mypy and CodeQL; the web app is tested in Chromium before each publication.
What changed in each release is in [CHANGELOG.md](CHANGELOG.md).

---

## Help it grow

The things that make the biggest difference, smallest first:

- **Add an employer.** One line in [`catalogue/candidates/`](catalogue/candidates), or
  [suggest one](https://github.com/D0M3N1C0X/job-search-agent/issues/new?template=add_employer.yml)
  with its careers page. Every board that answers adds its openings to the feed the next night.
- **Report a wrong score.** A posting that scored in a way you can show is wrong is a rule
  to fix: [open one](https://github.com/D0M3N1C0X/job-search-agent/issues/new?template=wrong_score.yml)
  with the posting and the "Why N out of 100" list the app shows.
- **Translate the web app.** Its words are in [`docs/app/i18n.js`](docs/app/i18n.js), one object
  per language; a language appears in the switcher once every key has a translation.
- **Teach it another job board.** A platform that serves its postings without a key is the most
  valuable contribution there is: [the template](https://github.com/D0M3N1C0X/job-search-agent/issues/new?template=ats_provider.yml)
  says what is needed, and [CONTRIBUTING.md](CONTRIBUTING.md) how a provider is written.

Questions go to [Discussions](https://github.com/D0M3N1C0X/job-search-agent/discussions);
everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).

---

## Prior art

Adapted in spirit from [MadsLorentzen/ai-job-search](https://github.com/MadsLorentzen/ai-job-search)
(MIT), which established the slash-command shape of the workflow. This is a
rewrite rather than a fork, and it differs where that design did not survive
contact with a non-Danish market:

| | ai-job-search | job-search-agent |
|---|---|---|
| Supply | Scraped job portals | ATS board APIs, alert emails, portals last |
| Fit scoring | Model judgement per job | Deterministic, explainable, tested |
| Documents | LaTeX toolchain | `.docx` from the standard library |
| State | CSV tracker | SQLite with an event log |
| Feedback | Outcomes recorded | Response rate by track, channel and time |
| Positioning | One CV, per-job overlay | Named tracks selected by the score |
| Privacy | Personal data in the repo | Engine public, profile git-ignored |
| Dependencies | LaTeX, Bun, Python packages | None |

<!-- portfolio-map:start · generated from d0m3n1c0x.github.io/map/portfolio.json by tools/map.py; edit there, not here -->
## Part of one system

<a href="https://d0m3n1c0x.github.io/map/#map-job-search-agent"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://d0m3n1c0x.github.io/map/img/job-search-agent-dark.svg">
  <img alt="Map of the portfolio with job-search-agent highlighted: takes from nothing, it is a starting point; gives to strategic-workforce-plan, recruiting-funnel-analytics." src="https://d0m3n1c0x.github.io/map/img/job-search-agent-light.svg" width="100%">
</picture></a>

**On its own:** The other side of the hiring table: live postings from European employers' public job boards, scored against a CV with rules anyone can read, in the browser, free.
**In the system:** Its ESCO skills base is the one the workforce plan uses, and its export reads as a candidate's own recruiting funnel.

| | |
|---|---|
| **Takes from** | nothing: it is a starting point |
| **Gives to** | [strategic-workforce-plan](https://github.com/D0M3N1C0X/strategic-workforce-plan) (ESCO skills base) · [recruiting-funnel-analytics](https://github.com/D0M3N1C0X/recruiting-funnel-analytics) (a candidate's own funnel) |

[See the whole map →](https://d0m3n1c0x.github.io/map/) · every arrow checked against the code
<!-- portfolio-map:end -->

## About

Built by **Domenico Perroni** — HR advisory, people analytics and media education, based in Kraków.
[GitHub profile](https://github.com/D0M3N1C0X) · [LinkedIn](https://www.linkedin.com/in/domenico-perroni)

## Licence

MIT.
