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

`occupations.json` is the benchmark for the occupation matcher (`jsa occupations`, `jsa/esco.py`), written on
8 December 2026 before the real ESCO data had been read, so nothing in the matcher was fitted to it:

- **44 job titles** in seven languages, each labelled with the ISCO-08 unit groups a person who knows the job
  would accept ("Buchhalter" is 2411, 3313 or 4311). Right means the occupation named for the title is in one.
- **5 synthetic CVs** in five sectors and countries: a Spanish nurse looking at Germany, a Polish Java developer,
  an Italian accountant, a Dutch warehouse team leader, a French digital marketer. Right means an accepted group
  is among the first three occupations suggested.

`python3 tools/bench_occupations.py` prints both figures, per language, and every miss.
