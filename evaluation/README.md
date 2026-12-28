# Labelled postings

`postings.json` holds 160 job postings, written for this benchmark, each labelled with what a person reading it
for the example candidate (`profile.example/`) would do: **apply**, **maybe** or **skip**, the rule that ends the
conversation where there is one (`gate`), the track it should be sent on, and one line saying why.

`python3 -m jsa evaluate` scores them and prints where the scorer disagrees with the label.

## Two sets, and why

- **development** (130 postings): written in four rounds and used to find and fix the scorer's mistakes. A rule
  that scores these well has been fitted to them, so their figures flatter.
- **held-out** (30 postings): written after the last change to the rules and scored once. Nothing in the scorer
  or the tracks was changed afterwards to make any of them come out right. These are the figures to quote.

| Round | Written for | Held-out result when written | Now |
|---|---|---|---|
| 1-2 | scorer 1.0.0 | (used for development from the start) | development |
| 3 (`f-`) | scorer 1.1.0 | 1.0.0: 15 of 30 · 1.1.0: 20 of 30 | development |
| 4 (`g-`) | scorer 1.2.0 | 1.1.0: 21 of 30 · 1.2.0: 21 of 30 | **held-out** |

When the scorer changes again, the held-out set becomes development and a new held-out set is written before
the next figures are published. A held-out set that has been tuned on is just more development data.

## What the labels are and are not

- They are one person's judgement for one profile: an HR advisor with three years of experience, English at C1,
  Dutch at B1, native Spanish, open to relocating in Europe. Another candidate would label some differently.
- The postings are synthetic, written to sound like real ones and to include the cases that broke the scorer
  before: a language named but not required, a country written in its own language, a company's age read as
  years of experience. They are not a sample of the market, so the percentages say how the rules behave on
  these cases, not how often the scorer is right on a real week of postings.
- For that, `jsa evaluate --mine` compares the scorer with your own decisions: what you prepared or sent against
  what you pressed skip on.

# Occupations

Four hand-labelled sets for the occupation matcher (`jsa occupations`, `jsa/esco.py`). Each title is labelled
with the ISCO-08 unit groups a person who knows the job would accept ("Buchhalter" is 2411, 3313 or 4311);
right means the occupation named for the title is in one. Each CV is synthetic; right means an accepted group
is among the first three occupations suggested.

- **`occupations.json`**: 44 titles in seven languages and 5 CVs, written on 8 December 2026 before the real
  ESCO data had been read. Its first, blind run on ESCO v1.2.0: **25 of 44 titles right, 4 of 5 CVs**. The
  matcher was then fixed on its misses (market titles, letters, gendered names, generic words), so it is now
  development data: 43 of 44 and 5 of 5 say only that the fixes do what they were written for. One label was
  corrected (see the file's comment).
- **`occupations-holdout.json`**: 61 titles in thirteen languages, none in the first set, and 5 more CVs,
  written after the blind run and before any fix, and kept out of the market list. Its one measurement, with
  each case read in the languages a person would load:

  | | titles right | titles named | right when named | CVs |
  |---|---|---|---|---|
  | before the fixes | 32 of 61 | 44 | 73% | 4 of 5 |
  | after | 33 of 61 | 36 | **92%** | 5 of 5 |

  The fixes made the matcher precise more than they made it see more: of the titles it now names, 33 of 36 are
  right. Guessing an occupation from a title's rarer words, when no name matched, was right 6 times in 19, so
  `classify` does not guess: `guess` is shown as a hint only. German postings scored 0 of 6, mostly vocational
  titles ESCO does not name ("Pflegefachkraft", "Kaufmann für Büromanagement"). This set has now been read, so
  changes fitted to its misses make it development data too; the next honest figure needs a third set.

  One such change already: "HR Business Partner", one of its misses, was added to the market list afterwards
  (with "HRBP" and two variants), because the web app's browser test reads an HR business partner's CV and an
  occupation that common cannot go unnamed. The script now prints 34 of 61; the measurement is still 33.

  A second, on 21 December 2026: English CVs written the usual way, dropped on the web app, met an industrial
  designer for a "Product Designer" and nothing for a "Frontend Developer" or a "Solutions Engineer". The
  digital designers, the frontend titles and the presales engineers were added to the market list;
  "Frontend Developer (React)" is in this set, so the script prints one more right answer again. The
  measurement is still 33.

  A third, on 23 December 2026: listing the jobs the web app let in by their text alone showed titles read as
  another job ("Solutions Architect" as a building's architect, "Développeur Java" as an e-learning developer) or
  as none ("Security Engineer", "Laborant"). Those titles, 73 of them, joined the market list, and a few are in this set
  too: the script then printed 40 of 61. The measurement is still 33.

  A fourth, on 24 December 2026: an assistant searching the feed asked for "Pflegefachkraft", a title German
  postings for nurses use every day, and was told nobody knows it. It joined the market list with the assistants'
  titles, and it is in this set: the script then printed 41 of 61. The measurement is still 33.

  The same day the titles the live feed showed missing (next section) took it to 51 of 61, and its last misses were
  read and fixed, so it prints 61 of 61 and **measures nothing any more**. "Sjuksköterska", "Enfermeiro" and "Kaufmann
  für Büromanagement" are too common to leave out of a tool people use so that a test stays hard.

- **`occupations-italian.json`**: 94 titles as Italians write them, 75 in Italian and 19 in English, none in
  the other two sets, and 6 CVs in Italian. The web app is for Italians who want to work abroad, and trying it
  with 85 other titles had shown "Sviluppatore software" read as a cloud engineer, "Medico" as an army
  captain and "Impiegato amministrativo" as a social security administrator. The set was written on
  23 December 2026 before any fix, and only its totals were read until the fixes for those 85 were done. The
  first suggestion is what the web app ticks for the person, so it is counted too:

  | | titles right | titles named | first suggestion right | CVs |
  |---|---|---|---|---|
  | before the fixes | 56 of 94 | 71 | 63 of 94 | 5 of 6 |
  | after | 63 of 94 | 79 | **68 of 94** | 6 of 6 |

  The fixes: names are compared without the words that only join the others ("sviluppatore di software"); an
  Italian name counts in its feminine form too; a guess is the occupation with the name most like the title,
  not the one whose names hold its words between them; an occupation's own name counts more than a further
  name of another; and some 170 Italian titles joined the market list. Five of the 16 titles named wrong got
  the occupation a person would pick, which ESCO files under another group than the label (a dental hygienist
  under 2261, not 3251); the labels stay as they were written.

  Then the misses were read and their titles added to the market list, with those of 150 more common Italian
  titles, so this set is development data too: the script now prints 88 of 94, and the measurement is 63.

- **`occupations-postings.json`**: 95 titles drawn at random from the live feed of 24 December 2026, one per
  employer in 27 countries, after the last change to the matcher and labelled before it had seen them. They are as
  employers write them ("Ship/Rec/Stores Clerk II", "Client Portfolio Manager / FX Dealer"), so they are the hardest
  set and the nearest to what the matcher meets. Its one measurement:

  | | titles right | titles named | right when named |
  |---|---|---|---|
  | matcher of 1.4.0 and the work since, before 24 December's changes | 37 of 95 | 49 | 76% |
  | after | **40 of 95** | 52 | 77% |

  About half of the titles of real postings name no occupation the matcher knows, and it says so rather than guess.
  The web app does not depend on this figure alone: it starts from the job the person searches and scores every
  posting against it, by its title, its text and the jobs near it. The next section measures that.

  On 28 December its misses were read and the common ones added to the market list, so it is development data too: the
  script prints 55 of 95, and the measurement is 40.

- **`occupations-trades.json`**: 171 trades an Italian types, in Italian and in English ("Saldatore a TIG", "Croupier",
  "Macchinista"), written and labelled on 28 December 2026 before that night's work. Its one measurement is **124 of
  171** (73%), 141 named, the same with the matcher as it was and with the first 830 titles added that night, which were
  fitted to other jobs. Then its misses were read and fixed; it prints 164, which measures nothing.

- **`occupations-feed.json`**: 122 titles drawn at random from the live feed of 27 December 2026, one per employer in 43
  countries, labelled before any matcher had answered. It is the set to quote. Nobody has read which ones it misses; whoever
  wrote the titles added that night had seen the 122 while labelling them, not the answers, and took the most frequent
  unnamed titles from the same feed, so the second row leans a little in the matcher's favour:

  | | titles right | titles named | right when named |
  |---|---|---|---|
  | as published on 27 December | 54 of 122 | 70 | 77% |
  | after | **59 of 122** | 79 | 75% |

`python3 tools/bench_occupations.py [--set holdout|italian|postings|trades|feed] [--languages all]` prints the figures,
per language, and every miss.

## The same matcher, searched for 119 jobs

The 119 jobs of [`relocation/where_jobs.json`](../relocation/where_jobs.json) were each typed in Italian into the web
app's engine, for a person with four years of experience, Italian and English at B2, on the 85,452 postings of 24
December 2026. A posting counts as right when its title names the job, by the list that counts openings for "Where it
pays to go", as that list was before the change, for both rows: 31,068 openings. It was written for another purpose
and is short of synonyms, so "other jobs" holds many near ones ("Platform Engineer" for a software developer): the
direction means more than the level.

| | shown | of these, the job itself | other jobs | the job itself, missed | missed because unknown |
|---|---|---|---|---|---|
| before | 47,843 | 20,943 | 26,900 | 10,125 | 4,925 |
| after | 45,091 | **24,191** | 20,900 | 6,877 | 759 |

Most of what is still missed is left out on purpose: the posting asks for a language, an experience or a level the
searcher did not declare. What changed, and what a reader should know was fitted to these postings:

- 1,157 titles joined the market list, in up to 14 languages, each under its ESCO occupation;
- a word that names a job only when it stands alone ("Driver", "Nurse", "Admin", "Gärtner" as opposed to the company
  Gartner) counts only as a whole title or a whole part of one; the list is `alone` in `jsa/data/market_titles.json`;
- a word most of whose uses in ESCO are other jobs' ("officer", "consultant") names none by itself;
- a longer name of a far job hides the shorter one inside it: "Data Protection Officer" is no "protection officer";
- the title of a licensed job is not used for a job without that licence: "infirmier" is a care worker in Romanian and
  a nurse in French, and goes to the nurse, so a Romanian care worker's posting written with that word is missed;
- the employer's own name in a title is not part of the job.

## The night of 28 December: 63 people, and the postings no name fits

Sixty-three invented people of 60 trades, from a crane operator to a chief financial officer, one to 23 years at work, each
with the languages such a person has, were searched for in 42 countries on the 92,659 postings of 27 December 2026, and
the first results of each were read. What was wrong, and is now a rule or a title:

- a trade ESCO files under another name, or that the matcher read as a different one: "Programmatore PLC" got a list
  of Java jobs, "Tecnico manutentore turbine eoliche" 926 postings for mechanics, a head of engineering a theatre
  technician's, an AML analyst nothing;
- an apprenticeship, a working student's or a summer job shown to who has eight or twenty years behind them: they are
  written in dozens of ways across the feed's languages (`_TRAINING` in `jsa/score.py`);
- "Senior", "Head of" and "Director" in a title whose text states no years: they stand for five or eight (`level_years`),
  so someone at the start sees them as a stretch, not among the good matches. "(Senior)" and "Junior/Senior" stand for none;
- a CV title of two jobs ("Massaggiatrice e operatrice spa") read as the longer name alone: it is now both;
- "Technicien·ne" and "Consultor/a", read as two words wherever the scorer did not do the reading.

Some 1,400 titles joined the market list, the most frequent of those the feed's postings carry and the matcher did not
know. Postings whose title names no occupation went from 41,078 to 34,753 of 92,659. Many of those left name none to a
person either ("Supervisor", "Join our growing team", "Werkstudent").

The 119 jobs of the section above were searched for again, on the postings of 27 December:

| | shown | of these, the job itself | other jobs | the job itself, missed | missed because unknown |
|---|---|---|---|---|---|
| before | 51,527 | 26,055 | 25,472 | 11,164 | 3,245 |
| after | 52,291 | **28,481** | 23,810 | 9,376 | 1,013 |

What is right was judged for both rows by the list published with this change, less the last titles added that night. It is
longer than the one used on 24 December, so the two tables cannot be compared. Each row reads the titles with its own
code, which now joins "Technicien·ne" into one word: that is why the openings are 37,219 in the first row and 37,857 in the
second. Shop assistants gained most: of some 4,400 openings, 1,429 were missed and 442 are now. Reading the four jobs
that got more postings of others found one title in the wrong place, the French vehicle inspectors ("contrôleur technique
automobile") among the mechanics: it was taken out, and that job searched again.

## Developers, and the language they write

ESCO has one "software developer" for every language, so the matcher cannot tell a Java posting from a Python one. On
25 December 2026 six invented developers (Python, Java, C#, JavaScript, PHP, embedded C++; 5 to 8 skills, English at C1) were
each searched for in seven countries on the postings of the day before. The table counts, in the first 20 results, the
postings that name programming languages and none of the person's, in the title or, when the title names none, in the text:

| first 20 results in another language | Python | Java | C# | JavaScript | PHP | C++ |
|---|---|---|---|---|---|---|
| before | 13 | 8 | 9 | 4 | 7 | 12 |
| after | **0** | **0** | **0** | **0** | **0** | **0** |

The postings in the person's language are the same ones as before, with the same scores. Two limits. The languages are read
by the list the rule uses (`jsa/stack.py`), so the zeros say that the rule does what it says, not that no such posting is
left: a language missing from the list is missed by both. And one good match in five (330 of 1,574) names
no language at all, or only others' in its text, and fits by everything else; those that name others lost 15 points and
come after.

# CVs

`cvs.json` holds 40 invented CVs laid out the ways people in Italy write them: the old European form and the new
Europass, LinkedIn's export, a side column, two columns flattened by a PDF, dates before, beside and under the job,
seasons, CVs in English, German and Spanish. Each is labelled with what a person reads in it: name, city, job
titles and employers in order, years of experience, the level of each language. A field is right only when all of
it is right, so one employer read as a town makes the whole CV wrong in that field.

They were written in three rounds on 24 December 2026, each after the reader had been fixed on the one before, and
each run once before anything was changed for it. The first column of each pair is the reader as it was in 1.4.0:

| CVs right in | round 1 (16): 1.4.0, first run | round 2 (12): 1.4.0, first run | round 3 (12): 1.4.0, **first run** |
|---|---|---|---|
| name | 7, 11 | 8, 12 | 10, **12** |
| city | 7, 12 | 4, 11 | 8, **12** |
| job titles | 1, 10 | 3, 7 | 3, **9** |
| employers | 0, 9 | 0, 7 | 0, **9** |
| years of experience | 7, 13 | 5, 11 | 6, **12** |
| languages | 5, 13 | 6, 10 | 3, **10** |

Round 3 is the figure to quote: 12 of 12 names, cities and years, 9 of 12 CVs with every job title right. Its misses
were then fixed, and all 40 read right now, which says only that the fixes do what they were written for; the next honest
figure needs a fourth round. Labels corrected after a run: in round 1 and 2, four where the label and not the reader
was wrong (years counted by hand, "ottimo" as C1); in round 3, one CV's title written with its area in brackets and
the level of a language given one skill at a time.

The same CVs and 24 more were turned into files by the programs people use (Word files from LibreOffice, PDFs from
LibreOffice and Chrome, 192 files) and read as their plain text does, all of them.

`python3 tools/bench_cvs.py [id]` prints the figures and every miss; the test suite reads all 40.
