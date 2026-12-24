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

Three hand-labelled sets for the occupation matcher (`jsa occupations`, `jsa/esco.py`). Each title is labelled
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
  too: the script now prints 40 of 61. The measurement is still 33.

  A fourth, on 24 December 2026: an assistant searching the feed asked for "Pflegefachkraft", a title German
  postings for nurses use every day, and was told nobody knows it. It joined the market list with the assistants'
  titles, and it is in this set: the script now prints 41 of 61. The measurement is still 33.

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

`python3 tools/bench_occupations.py [--set holdout|italian] [--languages all]` prints the figures, per
language, and every miss.
