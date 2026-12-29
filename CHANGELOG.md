# Changelog

What changed in each release, for the people running it. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/): a new major version means something
you set up by hand (profile, tracks, database) needs attention.

## [Unreleased]

### Added

- **The app on the phone, and with no network.** Once something is saved, the applications, a
  moving plan, the budget and an interview open with no connection: the browser keeps the
  app's own pages, about 1 MB, the same for everyone, and nothing of the person's
  (`docs/app/sw.js`). With a network every page still comes from the network, so nobody is
  left on an old version. A search says that it needs the connection and starts by itself
  when it is back; an interview begun offline has the usual questions and gets the posting's
  own later. On a phone the app says how to put it on the home screen, step by step on an
  iPhone and with the browser's own question on Android, and on an iPhone it says to bring
  the downloaded copy, since the app there has a memory apart from Safari's. Who only looks
  is left nothing, and "Delete my data" takes the copy away too.
- **What you need to leave.** From a job abroad or a moving plan, a budget in two sums: what
  to have set aside before leaving (the deposit, the rent and the living until the first pay,
  the journey) and what is left of the pay every month after that. The rent is always the
  person's, since nobody publishes one by town that could be trusted; the rest is ready: the
  lowest pay the posting states, taxed as the country taxes it, the prices there against
  Italy's, and the rule on the deposit of 18 countries with the page it was read on. Where
  no rule was read it says so and counts three months. A rent the pay does not cover is said
  as such, with the highest that would fit. Pay and rent can be given in the local currency.
  The numbers stay on the device, in the country's plan (`docs/app/money.js`).
- **Your CV for this posting.** From a job, "Tailor the CV" puts the person's own CV in the
  order the posting asks for: in each job the lines that answer it first, with the words of
  the posting that say why, then the others, one tick away. It works across languages: an
  Italian line about *saldatura* meets a posting about welding, through word pairs learnt
  from the names ESCO gives the same skills and jobs (`jsa/bridge.py`), and only the pairs
  that are sure are shown as a reason. A skill the posting names and the CV does not is a
  question to the person, never written in. Lines can be taken out, moved and reworded;
  headings, months and known job titles are said in English or Italian, and what is still in
  the other language is marked and counted until someone translates it, or the browser does
  on the device. The sheet shows it as it changes, about how many pages it takes, and it
  comes out as a Word file with plain headings, no tables and no pictures, or as text. The CV
  stays in the page: nothing of it is kept or sent (`jsa/tailor.py`).
- **Ready for the interview.** From a job or an application, the questions this posting is
  likely to raise: the skills it names, two typical of the kind of job (39 families), the
  papers, the language and the years it asks for beyond yours, the move, the pay. Each says
  why it is likely, how to answer, how it could be put in English, and offers the lines of
  the CV or of the posting that answer it. What the posting does not say (the range, the
  contract, the shifts, help with the move) becomes what to ask them, with the European
  rule on pay and its source. The day goes into the application and the calendar, the
  board shows the hour here and there, and "Practise aloud" gives two minutes a question.
  It is all by rule (`jsa/interview.py`), on the device alone; a button copies it for an AI
  you already use, without your name or contacts. The page says that the questions are
  likely, not certain, and that no employer gave them.
- **A moving plan, from the offer to the first months.** For 26 countries, the steps to
  take before leaving, on arrival and later, from the job, the country's guide or an
  application marked as offered. Three dates of yours (arrival, first day of work, home)
  turn each legal deadline into a day: fourteen days from the home for the German
  *Anmeldung*, ninety from the arrival for the Italian register of residents abroad. The
  next ones stand on the departure board and go to a calendar in one file. Steps are
  ticked, set aside or added, and the plan is kept on the device alone and carried in the
  copy of the applications. Every step says which official page it was read on and when,
  and what was not checked is listed as such: `relocation/plans/`, `relocation/guides/`
  and their [register](relocation/guides/REGISTER.md). The 21 guides link their plan;
  Portugal's now says where a residence is really registered.
- **Two jobs, one move.** "Search as a couple", under the job on the first screen, asks
  what the person leaving with you does. The results open on the towns where both of you
  would find work, those with the most for whoever has less first: each town counts the
  places within 30 km, opens to a few jobs of each, and leads to the whole list of one
  or the other narrowed to it. The map and the countries count those towns. Beside
  "Together" each of you has a list of your own, with its filters, its comparison and
  its letters, and what one marks does not move the other's. Whoever moves with you can
  have their languages and years of experience; the three stay on the device, and the
  privacy page says so. The towns are GeoNames', 49,000 of them in half a megabyte that
  only a search for two downloads, and nine postings in ten that say where they are find
  theirs, whatever language they write it in.
- **A drawing for every country guide.** The 21 guides open on a poster of their own,
  in the colours of the departure board: a tram between tiled walls for Portugal, the
  hairpin road for Romania, the island of Bled from above for Slovenia. Under it four
  pairs of bars set the country against Italy: net pay, what it is worth at Italian
  prices, prices, unemployment. The home pages show all the guides as a wall of
  posters, the pages of jobs carry the poster of their country, and a guide's link
  shared in a chat shows its own picture. The drawings are code, in
  `tools/guide_art.py`, 15 KB for the 21 of them once compressed.
- **A first screen that asks one thing.** One field, your job, with where to look under
  it, and a button for a CV; a file can also be let go anywhere on the page. Beside it
  the departure board shows jobs people look for, each with how many are open tonight:
  the count is made with the engine that makes the results, so a tap on a row opens as
  many jobs as the row said.
- **From a job to its openings in one step.** Type a job, choose where beside it, and
  the board fills at once: the flaps turn while the lists come, and the first jobs are
  there before the rest is read. The page that checks what was understood comes only
  when the words name no occupation exactly. The search is said in one line above the
  results: where, years, languages, skills. Each part opens where it is changed, and
  what you have not said is asked for with a "+", a CV included, which then adds to the
  search instead of replacing it.
- **Back is a step back.** The browser's own button closes a job or the filters, then
  goes to the screen before, and each list is where you left it.
- **Filters that answer at once.** Country, pay, language of the posting and work mode
  are one line above the list, and beside each choice stands the number of jobs it
  would leave, counted with the other filters as they are. A pay is picked from steps
  that change something, a language can be one alone ("the postings in English") or
  the ones you know, and what would leave nothing is not offered. On a phone the line
  scrolls sideways, and "Filters" on the action bar opens them all.
- **Nothing here, look everywhere.** When the countries asked for hold no job that
  fits, or five at most, the list says so, naming them, and one press runs the same
  search over all of Europe. With nothing found, the filters and the action bar step
  aside: they had nothing to act on.
- **Applications with notes and dates.** Each job you follow now holds a note, the next
  date (send by, interview, answer by), the day of every step, which you can correct,
  and how it ended. The dates to come stand on the departure board, the nearest first,
  and go to your calendar as a file or a link: the same job keeps the same event, so a
  date you change moves it. A step marked by mistake comes off with one tap. All of it
  is on your device alone and in the copy you download, and two copies are joined
  without losing a note; the privacy page says so.
- **Two or three jobs side by side.** A mark on every card, or "Compare" in an opened
  job, puts it next to the others: the pay, what is left of it a year and a month, the
  cost of living and what it is worth in Italy, the language of the posting and the one
  it asks for against yours, how you would work, the years, why it fits, and the moving
  guide. The highest worth is marked, what a posting does not say is said not to be
  there, and a job opened from the comparison closes back onto it.
- **Send a job to somebody.** "Send", on an opened job, makes a ticket of it: an image
  with the route on the flaps, the title, the employer, the pay and what it is worth in
  Italy, to hand to another app or to save, and a link. The link opens the posting on
  any phone in an instant, before the engine: whoever gets it can save it, or look for
  similar jobs, which are those of the occupation the feed read in its title. If the job
  is gone by then, the page says so, with its name and country ready to be searched.
  The ticket has nothing of yours on it, and the link names the posting alone, in the
  part of the address that is not sent to the server; the privacy page says so.
- **The map is a map of departures.** Every country with jobs for you is a route from
  Italy, the heavier the more it has, with the number at its end; the map comes in as
  close as the countries that hold nearly all of them allow. Choose one and a plane
  sets off for it, the list keeps its jobs alone, and on a phone a card says how many
  they are, what work like that is paid there next to Italy, tax and prices counted,
  and where its moving guide is. On a computer the same figure stands beside every
  country in the list. Whoever asks their device for less motion sees it all in place.
- **What is new since your last visit comes first.** With "Remember my choices" on,
  the list opens with the jobs that were not there last time, under a heading with
  the date, and then the ones you had seen, each group best first. When there is
  nothing new, the board says so.
- **From one job to the next.** An opened job has Previous and Next, in the list's
  order, also on the arrow keys. Closing it takes you back to the card of the job you
  read last, which from then on says "opened already". A bookmark on every card saves
  a job without opening it. What you opened is kept only on the device, with the rest
  of your choices, and the privacy page says so.
- **What a pay abroad is worth in Italy.** An offer that states its pay also says
  the Italian gross that buys the same, on its card and, opened, step by step: what
  that country's tax and contributions leave, how its prices compare, and the way
  back on the Italian line. An offer that does not state it gets the average of its
  kind of job there, and says so. The list sorts by it, and `jsa mcp` answers with
  it. 31 countries: Eurostat's newest taxes and prices, and for the United Kingdom,
  where Eurostat stops at 2019, the rates and thresholds of 2026 to 2027. It is for
  someone who lives alone, without children; what Switzerland and the Netherlands
  leave to pay apart is written beside the figure. `jsa/worth.py` works it out on
  the device, `relocation/PAY_LEVELS.md` has every source.
- **A reminder in your calendar.** Below the list, one press adds an event every
  Monday morning with the link that opens the search again, as an `.ics` file the
  device makes or in Google Calendar. No address to leave and nothing kept by
  anyone: it stands in for alerts by email, which need a domain of the project's own.
- **What you lack.** Above the list, the web app counts what would open more of the
  jobs it just read: the languages, with the jobs written in each and those left out
  because they ask for it, and the licences, certificates and programs the postings
  keep naming that are not among your skills. Every number opens the jobs behind it.
  "I speak it" adds the language to the search, "I have it" takes a line off, and can
  be taken back. Three employers at least must ask for a thing, and a chain hiring
  300 weighs as one that hires ten. `jsa/data/requirements.json` holds 75 papers and
  tools in the words postings use for them; no model is asked, and nothing is sent.
- **Where it pays to go.** A new page, in Italian and in English
  (`docs/dove/`, `docs/where/`): type your job, out of 119, and see which country
  to go to, with what the pay buys there compared with Italy, how many openings
  there are today and how many are written in English or Italian. The rule is on
  the page: up to 100 points, half for the pay, three tenths for the openings, two
  for the language; a country needs 8 openings to be ranked, and none is suggested
  where the pay is worth less than in Italy. The pay is net, by kind of job, in 30
  countries, from three Eurostat datasets of the same year
  (`relocation/PAY_LEVELS.md` has every query and every gap). An image to share,
  drawn in the page, and a link that opens on the same job. What you type is looked
  up on your device and sent nowhere. `tools/build_where.py` counts the openings
  each night.
- **A link that starts a search.** `app/#job=Cook&to=NL` opens the web app on the
  jobs for that title in that country; the page above uses it. The job stands after
  the `#`, which a browser keeps to itself, so the host never learns it.
- **Abroadway in an AI assistant.** `jsa mcp` is a server of the Model Context
  Protocol: Claude, Cursor and others can search the public feed by job title in
  any European language, read a posting and compare the countries for a job. The
  search is the web app's own and runs on your computer; it only reads, needs no
  key, and works from the last feed when there is no connection. The site offers
  `abroadway.mcpb`, one file to open in Claude Desktop, and
  [docs/assistants.md](docs/assistants.md) says how to add it to the others, what
  it cannot do and what goes where. The privacy notice says so too.

- **A page for every job and country.** `lavoro/` on the site: one page per job
  ("Infermiere all'estero"), one per country ("Lavoro in Svizzera") and one per job
  in a country, with the openings as the employers wrote them, who is hiring and
  where, the pay next to Italy's and the language of the postings. They are written
  each night from the feed, in Italian, and carry no script. Search engines are
  offered those with at least eight different openings from two employers; the
  others exist from three, and ask to stay out of search. The home page, the
  country guides and "Where it pays to go" lead to them, and the sitemap gives
  them the day of the feed. `tools/build_jobs.py` decides what there is,
  `tools/jobs_page.py` writes it.
- **The countries with the fewest postings.** 112 more employers, each board read
  live before it went in: 1,001 in all, and some 4,400 more postings. Cyprus and
  Malta double, Lithuania gains half as much again, Latvia, Slovenia, Estonia,
  Iceland, Finland and Greece between a sixth and two fifths. 2,400 employers were
  looked up by name; `catalogue/candidates/thin_countries.txt` says what stayed out.
- **More employers across Europe.** 90 more, each board read live before it went
  in: shops, clinics, hotels and factories beside the offices, and companies that
  look for Italian speakers. Two employers that had moved to another system are
  read from the new one, and three boards that no longer answered are gone. The
  catalogue reached 889.

- **A CV in the format you have.** LibreOffice's `.odt`, `.rtf` from WordPad or
  TextEdit, and the `.doc` that Word wrote until 2003 are read like a `.docx`, in the
  web app and by `jsa import`: 64 trial CVs saved in each of them come back with the
  same words and the same profile. What the file is decides, not its name, so a
  `.doc` that is really Rich Text or a web page opens too, and a text file from
  Notepad keeps its accents. A photo, a Pages file, a password or a damaged file is
  refused with what to do instead. `jsa/cvfiles.py`, standard library only.

### Changed

- **Cards that read at a glance.** Where a job is and what it pays now share one strip,
  with the country's code on two flaps of the departure board, the town, the pay and
  what it is worth in Italy. Below, a line each: which of your skills the posting
  names, the language it is written in when it is not one of yours, more years asked
  than you have, and what may rule you out. Titles as long as a paragraph stop at
  three lines.
- **Less waiting, and hardly any for another filter.** The web app read every posting
  of the lists to find the few of your job, and read them all again when you changed
  the years, a language or a country. Now each posting's words are put in an index
  while you check your CV, and the search asks it only for the words it has; what a
  posting asks for is read once and kept for the next search; and the feed says which
  jobs each title names (`names`, ESCO codes), worked out once a night for everyone.
  In all of Europe, on a desktop-class machine: a nurse's whole list in 5 s where it
  took 17, an accountant's in 11 for 26, a Python developer's in 25 for 65; with
  another filter 2, 3 and 4 s where it took 14, 25 and 67. With the whole browser
  held to a share of one core, as a stand-in for a phone, the nurse's list takes 9 s
  for 28 and another filter 2 for 25. In all of Europe the lists are the same, posting
  by posting. In a search of a few countries a title is now read with the names of all
  27 languages, as it was in all of Europe: three postings more in 2,900.
- **A typed job is read in your own languages first.** On the Italian page, which
  names the countries it searches, the names in all their languages were read too:
  "Estetista" was also a philosopher, and "Cashier" the casino's. The others are
  tried when yours do not know the word, so "Kellner" is still a waiter.
- **One way to count pay, on every page.** The home page and the moving guides took
  Eurostat's "average worker" of 2023, which each country counts in its own way, and
  the pages by job the common survey of 2022: Germany was worth 39% more than Italy on
  one and 10% to 32%, by job, on the others. A country's figure is now the average of
  all full-time jobs in that same survey, with the same taxes and the same prices:
  22% for Germany. Switzerland goes from 78% to 76%, the Netherlands from 49% to 38%,
  France from 17% to 4%. The boards drawn on the cover and on the share card follow,
  and a test keeps them in step.
- **An English letter from an Italian CV.** The opening is a whole sentence ("I have
  7 years of experience as an accountant, now at ..."), with the job in the letter's
  language and a note to check it; lines still in the CV's language are marked, in
  the list and in the preview, until they are translated or rewritten. Where the
  browser can translate on the device (Chrome and Edge on a computer), one button
  does it: the lines go nowhere. What the employer says of itself is picked better
  from the posting, and the town is named only when it is one.
- **The web app, screen by screen, on a phone.** The button that goes on stays at
  the bottom of the screen while you check what was read of your CV, read a posting
  or write a letter. The first job is on the first screen of the results. Filters
  are a sheet that says how many jobs are left before you close it. A posting keeps
  its title and the way out in sight, a job opens wherever its card is touched, and
  a letter is written in one tab and read in the other. Only the six countries with
  the most jobs show until you ask for the rest, so checking a CV takes 4.3 screens
  of a small phone instead of 6.4. Fields no longer make Safari zoom the page. On a
  computer the screens stay as they were, with the job title field beside the CV and
  the countries folded. The browser test walks all of it on a phone, light and dark.
- **Your own word for your job.** Who writes "mulettista" read "operatore di carrelli
  elevatori a forcella", the classification's name for it. The review, the list and the
  reminder now use the person's word when it is a name of that job, and the review
  still says the official one below it. Who typed a job and gave no CV no longer reads
  "roles in the CV" and "taken from your CV" there.
- **A job typed in Italian on the English page.** "Infermiere" found nothing there, and
  the review opened empty without a word. A word that names no job in the languages at
  hand is now looked up in Italian and then in German, French, Spanish, Portuguese,
  Romanian, Polish and Dutch. When nothing answers, the page says so and offers the
  closest names it knows: "infermeire" gets "infermiere".
- **One job in nine towns takes one card.** The same title of the same employer in one
  country was a card for every town: 22 of a civil engineer's first 40 results, and
  half of a cook's 938. Now the best one leads and "Same job in 8 other places" opens
  the others, each with its own pay where it differs and its own posting. What you
  saved or applied to keeps its own card.
- **A search finds more of its own job and less of the others'.** The 119 jobs of
  "Where it pays to go", each searched on the 85,452 postings of 24 December: the
  postings of the job itself that the app shows go from 20,943 to 24,191, those of
  other jobs from 26,900 to 20,900. The matcher knows 1,157 more titles, in sixteen
  languages; it takes the longest name a title holds, so "Data Protection Officer"
  is no guard; a word that says a job only when it stands alone ("Driver") counts
  only then; and the employer's own name in a title, or the town's, is not read as a
  job: a guard in Tata, Hungary, is no nanny ("tata" in Italian).
  `evaluation/README.md` has the figures, what was fitted to these postings and what
  is still wrong.
- **The results are there sooner.** The lists of the countries come while you check
  what the CV said, not after the button, and a second search finds them read: on a
  simulated phone at 9 megabits a second, with twelve seconds spent on the review, the
  first jobs show 5 seconds after the button instead of 14, and the whole list 24
  instead of 38. (The page was slowed four times and the engine, in a thread of its
  own, was not: a real phone takes longer.) The same jobs with the same scores. A connection that asks to save
  data still waits for the button.
- **The same search takes less time.** A list of a thousand titles was hashed again for
  every posting; it is now recognised. On 93,116 postings scoring takes about a fifth
  less, with the same results.
- **No posting over a year old.** The nightly feed leaves out what was published
  more than a year ago, about 3 in 100, and says how many in `index.json`
  (`too_old`). A posting without a date stays.
- **More of the postings are counted for the job they are.** Titles longer than
  the job's name ("Infirmier en neurologie", "Elektriker im Sondermaschinenbau")
  count in "Where it pays to go" by the word that says the job: electricians go
  from 37 to 344, accountants from 132 to 496. A guard is no longer a security
  expert, nor a chef de rang a cook.
- **The median pay of a job leaves out part-time ones** written as if they were a
  year's.
- **Tried in Firefox and Safari's engine too.** Every pull request that touches the app walks from a CV to a saved letter
  in both, on a desktop and on a phone, besides the full test in Chromium.

### Fixed

- **`jsa import` no longer leaves the example's invented person in your profile.** It started
  from the example, so whatever a CV did not say (a degree, certificates, projects, a phone
  number, links, some of the skills) stayed there as if it were yours, and `answers.json` was
  copied whole. A new profile now starts empty: the example gives only the settings, and the
  answers a CV cannot give are marked TODO. **If you ran `jsa import` or `jsa init` before,
  run `jsa doctor`:** it names what is still the example's, and `jsa apply`, `jsa docs` and the
  daily round build no document until it is replaced. The web app was never affected: it has
  always started from an empty profile.
- A section of the generated CV with nothing in it no longer leaves its heading behind.
- **Loaded again, the page stays where it was.** A phone short of memory loads a page again
  on its own, and the moving plan, the applications and the preparation for an interview
  then gave way to the first screen or to the results. Each now comes back as it was, with
  the last search read behind it, and "back" leads where it led before.
- The plan made from a job named its country twice when the posting wrote only its code
  ("Le Plessis-Robinson, fr").
- The board of dates in "Your applications" printed a job's title one word to a line, over
  the words beside it, since the first screen was redrawn. It reads again as it did.
- "What would open more jobs" counted Spark where a company's ideas "spark innovation" or
  the air of a building flows, and admission to the bar for surveyors with "3 years PQE",
  which every British profession writes. On the feed of 27 December 169 such readings go.
- The guide for the Netherlands says "nei Paesi Bassi", as Italian does.
- **An error says what happened, in one line.** When something in the engine failed, the
  page showed Python's whole account of it; now it shows the line that says why, and
  the rest goes to the browser's console.
- **A job typed alone was read as a beginner's.** Who had not said their years of
  experience counted as having none, and lost the postings that ask for some. On the
  feed of 27 December an accountant saw 667 jobs instead of 853, a Python developer
  2,413 instead of 3,519. Years nobody told now turn nothing down: a posting that asks
  for three or more says so on its card, and the search line asks for yours.
- **What the device keeps is said where you see it.** The search is saved so that you
  find it again; a line under the results says so and turns it off with one tap, which
  the next visits respect. The privacy page describes it as it is.
- **"What you lack: English", said in English.** Whoever started from a job title alone
  was told that English would open more jobs, on the English page. The language you
  read the page in now counts as yours, until you say at which level you have it.
- **All of Europe, on the English page, was a search in English.** The page starts there
  with every country, which was kept as an empty list: the titles in the countries' own
  languages were not known, each country lost points as "outside the targets", and remote
  jobs of other continents got in. On the feed of 27 December a nurse saw 7 postings
  instead of 468, a cook 19 instead of 1,016, an electrician 14 instead of 244 and a
  software developer 2,650 instead of 3,997. It is now the same search as naming every
  country. The Italian page starts from "abroad", which names them, and was right.
- **"Choose at least one job" goes away once you have.** The message stayed under the job
  just picked, and the keyboard lost its place with the button it had pressed.
- **More trades lead to their own jobs.** Sixty-three invented people of 60 trades were searched for on the 92,659
  postings of 27 December and their first results read. A PLC programmer got Java jobs, a wind turbine technician 926
  postings for mechanics, a head of engineering a theatre technician's, an anti-money-laundering analyst nothing: each now
  gets their own. The matcher knows 1,400 more titles, and 34,753 of those postings name no job it knows, from 41,078.
  On the 119 jobs of "Where it pays to go" the app shows 28,481 postings of the job itself, from 26,055, and 23,810 of other
  jobs, from 25,472.
  A CV title of two jobs ("Massaggiatrice e operatrice spa") is read as both, "Technicien·ne" as one word, and a
  Salesforce developer no longer gets React jobs for the JavaScript in their CV.
- **Apprenticeships and senior posts at their own level.** An apprenticeship, a student's job or a summer one is told
  from a job in many more of the ways Europe writes it, and is no good match for who has years behind them. "Senior", "Head
  of" or "Director" in a title counts as years asked for when the text states none, so someone at the start sees those as
  a stretch.
- **Open applications told from vacancies in more languages.** A posting that is not
  a vacancy but an open application is marked "always open"; 130 more are now, most of
  them Norwegian, Swedish, Finnish, Danish and French, out of 462 on 92,659 postings.
- **Years said of the job they were.** A letter gave nine years as an "HR Business
  Partner" to who had been one for four, after five as an HR generalist. It now says "as
  an HR Generalist and HR Business Partner", and leaves out of the count a role that
  nobody can name in the letter's language.
- **"Esperienza come MULETTISTA".** Many CVs write their roles in capitals, and the
  letter repeated them so. It now says "mulettista" and "HR business partner".
- **"S.p.A.." in a letter.** An employer whose name ends with a full stop no longer gets a second one.
- **A developer sees jobs in the languages they write.** "Java Developer" and "Python
  Developer" are one occupation in ESCO, and three tools in common (Docker, Git, AWS)
  were full marks: of the first 20 results for a Python developer, 13 were in Java,
  C# or other languages. A title that names languages the person does not list now
  costs 30 points, a text that names only others 15; on six invented developers' CVs
  the first 20 went from 4 to 13 such postings to none, and no posting in the person's
  language scores less. "Java developer" typed with no CV starts from Java, a "Java
  Developer" in a CV has it among the skills, and ".NET" keeps its dot. Between
  equal scores, the posting that names more of the person's skills comes first.
- **A busy moment no longer costs a search its texts.** A search asks the site for some
  150 files; one that is refused for a moment is asked again, twice, before the app
  says that some postings could not be read in full.
- **Net pay called gross.** The few postings that state what is left after tax now
  say "net" on their card.
- **Benefits counted as pay.** "Where it pays to go" took Eurostat's net earnings as
  they are, with the one-off payments Austria and Germany made in 2022 and the
  benefit France adds to low pay. Net is now gross less tax and contributions:
  Austria's lead over Italy is two or three points smaller, Germany's one or two.
- **French read as Norwegian.** 182 French postings with few of the words the
  language was told by, most of them in France and Switzerland, counted as written
  in another language, so the pages and "written in" said the wrong thing.
- **A CV is read as Italians write it.** Europass in its versions, dates before or
  after the job, "da marzo 2019 a oggi", two columns, headings with no colon, a city
  with its province: on 12 CVs the reader had never seen it now finds the name 12
  times (10 before), the job titles 9 (3), the employers 9 (0), the years of
  experience 12 (6) and the languages 10 (3). All 40 CVs of `evaluation/cvs.json`,
  all of invented people, are read right, and the same from Word and PDF.
- **Pay that was not read, or was read wrong.** On the texts of 61,816 postings,
  659 more have a pay (7,749, from 7,139), 420 have another figure and 49 that
  were no pay are gone (a premium for a referral, a contract's value, "40/h per
  vecka"). It reads pay in Finnish, the Baltic languages, Czech and Slovak,
  "2500EUR", "CHF93,800", "35-50.000 €", "£26, 523", fourteen payments a year and
  pay every four weeks; an hourly pay becomes a year's with the hours of a full
  week in that country; and where a posting gives the pay of several countries, it
  takes that of its own. The feed carries them from its next night.
- **The home page told Italians it was in Italian.** A stray character in its
  script showed every visitor the way to the English page; now only a browser
  that reads no Italian sees it.
- **Pay read wrong.** A yearly figure called a month's no longer becomes twelve
  times as much (a technician was at €420,000), and bonuses for a referral, a
  start or a meal are not the pay of the job.
- **Nurses in Germany and Switzerland.** Postings for a "Pflegefachkraft", a
  "Pflegefachperson" or a "Pflegefachassistenz" were no known job, so a nurse's
  search passed them over. Of the 246 nursing postings in the German-speaking
  countries on 23 December, 224 are now read as what they are; 132 were.

## [1.4.0] — 2026-12-23

The web app opens on real jobs, shows them on a map of Europe, writes cover
letters, keeps track of your applications and says at a glance why a job fits.
Nothing you set up by hand needs attention.

### Added

- **Real jobs before any CV.** The web app opens on a board of tonight's
  postings, chosen by rule: recent, with a text, one per employer and per kind of
  work, those in a language the page speaks first and then those that state their
  pay, in all of Europe or in one country.
  Open one, save it, or ask for "Jobs like this", which starts a search from its
  occupation and country. `tools/build_board.py` writes it, light enough for a
  phone to open at once.
- **A map of Europe beside the results.** Each country carries how many jobs fit
  under the filters you set, and a tap on it, on the map or in the list of names,
  shows those alone. On a phone the names come first and the map opens on
  request. `tools/build_map.py` draws it from Natural Earth's outlines. A country
  chosen there, and a job abroad, link the site's guide to moving there.
- **Your applications.** Mark a job as sent, answered, at interview, offered or
  closed, and find them all on one screen with the jobs you saved, what needs you
  first at the top, and a word when ten days pass with no news. They live on your
  device alone, and only with "Remember my choices" ticked: a file you download
  carries them to another one. The privacy notice says so, and erasing your data
  asks twice when it would take them.
- **Teamtailor boards.** `jsa` reads the public feed every Teamtailor careers
  site has (`"provider": "teamtailor"`, the handle being the part before
  `.teamtailor.com`), and so does the nightly feed. Lever boards on Lever's
  European host work too, as `handle@eu`.
- **The countries Italians move to most.** 159 more employers with jobs in the
  United Kingdom, Ireland, Spain, the Netherlands, Belgium, France and Germany,
  each board read live before it went in. The catalogue now has 802.
- **The posting's text for every employer.** SmartRecruiters and Workday, most
  of the feed, list postings without their text, so the web app could judge them
  only by title and place. The nightly feed now reads those texts a share at a
  time, newest postings first, and keeps them in small files apart from the
  country files (`texts/<n>.json.gz`, similar jobs together), so the web app can
  load only those of the jobs whose title fits.
- **Cover letters in the web app.** "Write the letter" on any posting opens a
  sheet built from what is true: the lines of your CV closest to the posting, as
  sentences to choose and change; the posting's skills you have; what it asks for
  that you lack, if you want to say it first. Why this employer is yours to
  write, with what the posting says of them beside it. English or Italian, a Word
  file or text to paste. "Copy for your AI" hands the draft, your CV lines and
  the posting to an assistant you already use, without your name or contacts and
  with the instruction to make nothing up. No server and no language model: the
  letter stays in the page, is never kept, and the browser test checks it.
- **New since your last visit.** Coming back to the web app, the board
  counts the fitting jobs first seen since the last list you looked at
  ("3 new since 18 Dec 2026"), each card says "New", and the chip or a
  filter shows those alone. The device keeps two feed dates for it, never
  a list of jobs, and only with "Remember my choices" ticked; the privacy
  notice says so. It stands in for email alerts until the project has an
  address of its own.

### Changed

- **Lighter country files.** Every posting's text now sits in the feed's text
  files, where a search fetches those of the jobs whose title fits. On the feed
  of 22 December the country files go from 12.3 MB to 3.3 MB.
- **Made for leaving Italy.** A CV from Italy, or a job title typed on the Italian
  page, starts from "All of Europe but Italy", and the first screen in Italian shows
  jobs abroad. Italy, all of Europe or a single country are one tap away, and picking
  a country no longer needs "All of Europe" unticked first.
- **All of Europe in under half a minute, down from more than two and a half.** On
  the feed of 22 December (44,263 postings outside Italy) the same search took 160
  seconds in the browser and now takes 25 to 29, with the same jobs and the same
  scores, checked on four occupations. The postings whose title names the occupation
  are read first, so the list is nearly complete within seconds; one that cannot
  reach the list whatever its last lines say is set aside unread, and scored in full
  if you ask to see the set-aside ones. `score_all(..., floor=45)` does it.
- **Looking costs next to nothing.** Opening the web app downloads 0.2 MB, down from 7:
  the engine is fetched when you touch the title field or the CV button, drag a file
  over the page, or come back to a search you had made. The page shows the feed's date
  without waiting for it.
- **The texts of the jobs that fit, and of no others.** All the postings' texts
  together weigh some 70 MB. When the feed keeps them in small files of similar
  jobs (`text_in` in a posting), the web app fetches those of the postings whose
  title names your occupation, then, with the first results already on the page,
  those of the jobs next to it, the nearest first, 120 files or a twelfth of them
  all at most: 0.8 to 9.4 MB for all of Europe on the feed of 23 December, and the
  text of any other when you open it. A text it cannot fetch is said, not passed over.
  The privacy notice says that the host sees which files are asked for.
- **The same answers in half the scoring time** when every posting has a text.
  Keywords are looked up by the word their list shares least, a posting is set
  aside by its words before any search, and its language is told word by word.
  Twelve occupations on 58,699 postings each give the same scores, reasons included.
- **The job screen starts with what decides.** Title, score, place, yearly pay, how
  it is worked and since when on one strip; under it, in plain words, what speaks
  for the job and what stands in the way. The posting's text has its headings and
  lists back, with your own skills marked in it; the points of the score fold away
  on a phone.
- A search picked up from your last visit no longer takes you away from your
  applications while you are reading them.
- **Job cards read at a glance.** Under the score and the title, the skills the
  posting shares with you and what stands in the way; below a rule, the country
  by name with the place and how the job is worked there, and the yearly pay as
  one range, or that the posting does not state it.

### Fixed

- **Jobs outside Europe listed in it.** "Lake Zurich, Illinois" was shown in
  Switzerland, "Porto Alegre, Brazil" in Portugal and "Cambridge, MA - Hybrid" in
  Britain. How an address ends now counts more than a town's name.
- Italian towns written with their province ("Milano, MI") are no longer read as
  American, and Cagliari, Varese, Como, Messina and other towns are recognised.
- Titles a board escapes twice no longer show "&amp;".
- **The job you type is the job it searches.** "Sviluppatore software" was read as a
  cloud engineer, "Medico" as an army captain, "OSS" as nothing. Titles are compared
  without the words that only join the others, Italian ones in the feminine too; a guess
  is the occupation with the name most like yours; and some 300 Italian titles ESCO lacks
  are listed. On 94 titles kept aside, the first suggestion went from 63 right to 68, and
  to 88 once those misses were listed as well.
- **The jobs in the list are of the kind you asked for.** A cook was shown the 400
  French "Chef de projet", "Chef d'équipe" and "Chef de clinique"; a waiter "Data
  Steward"; who works in marketing, the sales jobs. A name now counts for the
  occupation it belongs to, a longer name of another job is that job, and the near jobs
  are those that share the work, by ESCO's skills, not those filed on the same shelf.
  On the feed of 22 December, outside Italy, a cook's list goes from 515 jobs to 133, a
  marketing manager's from 826 to 302, a nurse's from 130 to 128.
  Maintenance and service technicians, read as welders or as nothing, have their
  occupation: 769 jobs where there were 46.
- **A job of another trade is set aside, and says so.** A posting could reach the
  list by its text alone: "data", "design" and "scale" counted as skills, and a
  Full Stack Engineer who works with data passed for a data analyst. Such ordinary
  words no longer count, what the text says of your field counts only beside a skill
  or a title of yours, and a posting whose title names a job that shares nothing with
  yours is set aside with that job's name on the card. On the feed of 23 December,
  outside Italy, a civil engineer's list goes from 1,171 jobs to 453, a data
  analyst's from 2,144 to 810, an accountant's from 1,191 to 872.
- **Ten years of experience no longer empty the list.** From ten years on, the web
  app read a title that names no level, as most do, as one below yours. On the feed
  of 23 December, outside Italy, a cook with ten years saw 217 jobs where one with
  nine saw 893, a nurse 57 and 427; now they see the same.
- **Modern titles are read as the job they are.** "Développeur Java" was an
  e-learning developer, "Solutions Architect" a building's architect, "Security
  Engineer" nothing. With 73 more titles ESCO lacks, a developer finds 2,677 jobs
  named by their title where there were 2,278.
- **Titles written for both genders are read whole.** "Chargé(e) de recrutement",
  "Technicien·ne de maintenance", "Impiegato/a amministrativo/a" and "Techniker:in"
  hid the occupation's name from the search.
- **Training is for who starts.** Apprenticeships, internships, working students' jobs
  and theses are recognised in sixteen languages, 5,465 postings of 62,214, and
  set aside from two years of experience on. "At every stage of the product" in a text
  no longer makes a job an internship.
- **A posting in German is no longer taken for one in English.** The language of a
  text is told among fifteen, not five; what it could not tell it called English.
- A skill named both by you and by ESCO ("IFRS", "ifrs") counts once in the score and
  is written once in the reasons.
- American towns no longer land in Europe: "Mobile, AL" was filed under Albania,
  "Long Island, New York" under Iceland.
- **Lever postings show when they were published.** Lever counts milliseconds,
  and the date came out as a meaningless number.
- **Abandoned boards are out of the catalogue.** A board whose newest posting is
  over a year old is refused, and the 16 already in are gone.
- **A meal voucher is not a salary.** Bonuses, relocation help, sales quotas and
  vouchers named a few words before a figure are no longer read as the pay, nor is
  "IFRS 15"; "14 mensilità" and "40 uur per week" no longer make a yearly or monthly
  figure monthly or weekly. On the feed of 22 December this corrects or drops 55
  salaries and finds 5 that were missed.
- **A release published by hand on GitHub** gets its packages from the release
  workflow, which used to stop because the release was already there; and the notes
  read as paragraphs, not as lines cut at eighty columns.
- **Pasted text no longer breaks a Word file.** Control characters and halves of
  an emoji, which XML cannot hold, are left out of the CVs and letters the tool
  writes; Word refused to open such a file.
- **A CV is read the same from the file people upload.** The seven CVs, turned
  into Word files and PDFs from LibreOffice and Chrome, in one column and in
  two (35 files), came back with roles missing or swapped, "machine" and
  "learning" as two skills, "German" without its "(B2)" and "Berlin, Germany ·"
  as the place; now all 35 read as their plain text does. A line break in a
  Word paragraph written `<w:br />` (pandoc, Google Docs) is a line break; a
  list a narrow column wrapped is one list; and a role's title and employer
  are found above its dates, below them (Europass), beside them with "|",
  "·" or "at", in either order.

## [1.3.0] — 2026-12-22

Abroadway: the web app that runs this engine in the browser, its nightly feed of
about twenty thousand postings from employers' own boards, and the site around it.
Nothing you set up by hand needs attention: the database migrates itself.

### Added

- **The way in for someone who reads no Italian.** The Italian home page,
  the site's front door, shows "This page is in Italian. Read it in English"
  to a browser whose languages include no Italian; nobody is redirected.
- **Ways to help that take five minutes**: an "Add an employer" issue form
  and one line in `catalogue/candidates/` for a pull request, both explained
  in the README's new "Help it grow" with translating the app and reporting
  a wrong score (the form now takes the web app's breakdown too). A code of
  conduct, and everything a contributor reads in English: the hosted beta's
  notes (`cloud/README.md`, switched off and saying so) and the registers of
  the relocation figures and guides (`relocation/SOURCES.md`,
  `relocation/guides/REGISTER.md`, formerly `REGISTRO.md`).
- **Ready for the own domain in one change.** `jsa/public_site.py` names the
  site's public address: GitHub Pages until `DOMAIN` is set, then the domain,
  which `wrangler.jsonc` routes on Cloudflare (apex and www, DNS records and
  certificate made by Cloudflare); a test fails if the two disagree. Every
  page of the build now says its canonical address and `og:url`, links its
  other language as a full address, and the build writes `robots.txt` and
  `sitemap.xml`. The privacy notice says who hosts the site from the same
  setting, Cloudflare included once the domain is set.
- **A page for addresses that do not exist** (`docs/404.html`), in Italian and
  English, served with a 404 status by Cloudflare and GitHub Pages at any
  depth, and left out of search engines.
- **Each Cloudflare deploy is checked where people will see it**
  (`tools/live_check.py`): the public address must serve this build's id, the
  home page and the 404 page, with a few minutes' grace for a new
  certificate. A failed Cloudflare deploy no longer holds GitHub Pages back;
  the run ends red instead. Cloudflare keeps no request logs for the site
  (`observability` off in `wrangler.jsonc`).

- **A privacy notice and terms of use** for the site and the web app, in
  Italian and English (`privacy.html`, `privacy.en.html`, `termini.html`,
  `terms.en.html`), linked from the foot of every page and of the app.
  `tools/build_site.py` writes them from `tools/legal.py`; what they say the
  app keeps is tied to `app.js` by a test, and the browser test checks them
  for accessibility like the other pages. The contact address is still to be
  set.
- **A one-page brief** for anyone reviewing the project,
  `deliverables/brief.pdf`, rendered from `deliverables/brief.html` by
  `tools/render_brief.py`. A test fails if the PDF was not rendered from the
  current HTML or if its scoring figure is no longer what `jsa evaluate`
  prints.
- **The README opens for a reader with five minutes**: the problem, the
  results in numbers, the app in three screens, the architecture, the
  decisions and what is not solved yet. The held-out figures quoted lower
  down now match round 4 (21 of 30, 67% precision) and the 160 labelled
  postings.

- **The site can also go up on Cloudflare**, ready for the project's own
  domain: `wrangler.jsonc` serves the folder `tools/build_web.py` writes, as
  static files only, and the Site workflow publishes it after the browser test
  passes, once the repository has the secrets `CLOUDFLARE_API_TOKEN` and
  `CLOUDFLARE_ACCOUNT_ID`. Until then it says so and GitHub Pages alone serves
  the site, as before. Every run, pull requests included, does a dry run of
  that publish with Cloudflare's own command line, pinned, and no account.
  `docs/_headers` adds what a `<meta>` tag cannot: no other site may show the
  pages in a frame.
- **Visits counted without cookies, when the repository asks for it**: with
  the variable `GOATCOUNTER_CODE` set, each page carries one image that asks
  GoatCounter to count a visit to that page's path. No script, no cookie,
  nothing typed and no referrer; the app's Content-Security-Policy opens to
  that one address for images and nothing more. The browser test builds the
  site with counting on, answers for GoatCounter itself, and fails if the
  count carries anything but the path. Without the variable nothing is counted.
- **`jsa export` says where each application got to.** Five columns join the
  eleven it always had: `furthest_stage` (from the status history, so a
  rejection after the interview no longer reads like one after the CV),
  `outcome` (open, offer, rejected, withdrawn, ghosted), `first_reply_at` (the
  employer's first move past "submitted"), `source` and `country`. The file
  loads as it is into the job-search funnel check of
  [recruiting-funnel-analytics](https://d0m3n1c0x.github.io/recruiting-funnel-analytics/tool/job-search.html),
  which reads it in the browser.
- **One look for the public site, light or dark as the system asks**: the web
  app, the home page and the country guides. Glass only on what floats over
  the page (the top bar, the summary of the results, a new action bar under
  them with Filters, Saved and Export); the postings stay on solid cards. The
  summary leads with how many postings are worth a look out of how many were
  read. Every colour pair keeps WCAG 2.2 AA in both themes, also on glass with
  black or white passing under it: `tests/test_web_app.py` reads the colours
  from the stylesheets and checks them. The glass turns solid where the browser
  cannot blur, or where the person asks for less transparency or more
  contrast, and colours give way to the system's in forced-colours mode. The
  browser test now runs axe in the dark theme too, and on the home page and a
  guide for the first time. The desktop dashboard is unchanged.
- **The web app: live postings for any CV, in the browser, with nothing to
  install** (`docs/app/`, at https://d0m3n1c0x.github.io/job-search-agent/app/).
  Drop a CV (PDF, Word or text) or type a job title; the page shows what it
  read (occupations, skills, countries, languages, years) for the person to
  correct, then scores last night's feed with it and lists the postings best
  first, each with the breakdown of its score. Filters for country, remote,
  pay and occupation, "more like this" and "not for me", saved postings, the
  list as CSV and the occupations as a `tracks.json` for the desktop app.
  Italian and English, WCAG 2.2 AA, usable on a phone. The CV is read by the
  same Python engine, which Pyodide runs in the browser (`jsa/web.py`): the
  page and its worker fetch from the site itself and nowhere else, with GET
  only, and the worker refuses any other request whatever a script inside it
  tries. Only the settings the person confirmed are kept on the device, and
  that can be switched off; never the CV. A browser test
  (`tests/web/e2e.mjs`) checks all of this on every change, axe included, on
  a desktop and a phone. On the feed of 8 December, the first results appear
  10 seconds after the page opens.
- **The site is built and published by `.github/workflows/site.yml`**:
  `docs/`, the engine, ESCO, Pyodide (pinned, and checked against its
  published digest) and the night's feed, all on the same address
  (`tools/build_web.py`). It runs after every feed and on every change to
  the site or the engine, runs the browser test on a feed made from the
  hand-written test postings, and publishes to GitHub Pages only when it
  passes.
- **CVs in eight languages**, for `jsa import` and the web app alike: section
  headings, date ranges ("03/2019 – heute", "sty 2020 – obecnie", "janv. 2021
  – aujourd'hui"), language names and levels ("Englisch verhandlungssicher",
  "Polski ojczysty") in English, Italian, German, French, Spanish, Polish,
  Dutch and Portuguese. Years of experience are counted from the roles'
  dates, overlapping roles once, and written to the profile.
- Tracks made from ESCO count the titles postings use, from the market list,
  as strong titles beside ESCO's own names: "HR Business Partner" now scores
  as a human resources officer's title. The market list gained "HR Business
  Partner" and "HRBP" (see `evaluation/README.md` on what that does to the
  held-out figure).
- **Pay, where a posting states it.** Read from the board's own salary field
  (Ashby with compensation, Lever's `salaryRange`, Adzuna when the figure is
  not its own prediction) or from the text, in thirteen languages and in
  euros, złoty, pounds, francs, kronor, koruny, forints and lei: ranges,
  "from" and "up to", "k", per year, month, week, day or hour, gross or net.
  A bonus, a budget, revenue or funding is never read as pay, and a figure
  whose gross year is not a plausible salary is dropped. Shown on the cards,
  in the table and in `jsa show`, with the gross year in euros (months paid a
  year counted per country: fourteen in Austria, thirteen in Italy unless the
  posting says otherwise). A **Pay stated** filter.
- **Freshness and trust signals** on every posting: its age, when it was last
  seen on the board, **reposted** when it left the board and came back twice
  or more, **talent pool** when the title or an explicit sentence says it is
  not a vacancy, **agency** when an intermediary posts it without naming the
  employer. A filter hides old postings and talent pools. The database now
  records a `reopened` event when a closed posting is listed again.
- **The public nightly feed** (`tools/build_feed.py`, `.github/workflows/feed.yml`):
  every catalogue board read once a night, one gzip file per European country
  plus one for remote roles, with pay and freshness on each posting, the state
  of every board in `sources.json`, and ECB reference rates. A board that fails
  keeps its postings for three days with the date they were last seen; a night
  when fewer than 60% of boards answer publishes nothing. Published to the
  `feed` branch; on a pull request the same run reads every board and reports
  without publishing. It is what the coming web app scores in the browser.
- **ESCO, the EU classification of occupations and skills, read for the matcher**
  (`tools/build_esco.py`, `.github/workflows/esco.yml`): about three thousand
  occupations with their ISCO-08 codes, their names in the 28 ESCO languages
  and the skills each needs, crawled from the European Commission's web
  service into one dump, then packed offline into one structure file and one
  file of names per language. A crawl that reads too little fails instead of
  writing a thin dataset. The ground for matching any CV, in any language.
- **Occupations, from any CV in any EU language** (`jsa occupations`): the
  ESCO occupations a profile points to, ranked from its job titles and the
  skills it names, each with the words that earned it; `jsa occupations
  "<title>"` names the occupation a job title is ("Personalreferentin (m/w/d)"
  and "HR Officer" are the same one); `--add CODE` writes a track for it into
  `tracks.json`: its names in English, the profile's languages and those of
  the countries it searches as titles, the rest of its occupational group as
  good titles, its skills as keywords. A track like any other, so the scorer
  and its explanations read it unchanged. The ESCO data ships with the tool
  (`jsa/data/esco/`, 4.6 MB, with what was changed from ESCO in its README),
  and so does a list of about 680 job titles in eight languages that postings
  use and ESCO lacks ("HR Advisor", "Chargée RH", "Registered Nurse"). A lone
  word that names hundreds of occupations ("Specialist", "Manager") names
  none. On a held-out set of 61 titles in thirteen languages, written before
  any of this was tuned, an occupation named is right 33 times in 36; a title
  with no name gets no occupation, and `jsa occupations "<title>"` shows a
  guess from its rarer words, labelled as one.
- Matching now keeps every letter: "ł", "ø", "ß" and the like are spelled out
  ("płac" was read as "p ac") and Greek and Cyrillic words are kept instead of
  dropped, in titles, keywords and descriptions alike.
- **"More like this" and "Not for me"** in the dashboard's drawer and with
  `jsa feedback <id> more|less|clear`. A posting gains up to ten points for
  resembling one marked "more like this" and loses up to ten for resembling
  one marked "not for me" (the posting itself, the same role elsewhere, the
  same or a neighbouring ESCO occupation, a title sharing most of its words),
  and the breakdown says which posting it resembles and how. A posting marked
  "not for me" is rejected. "Not for me" on a Today card marks it too. The
  next `jsa score` rescores everything when the marks have changed; the
  dashboard starts it at once. **Scorer 1.3.0**: without marks every score is
  as in 1.2.0.
- The demo shows pay and ages: about half its postings state pay in the
  local style, and their dates are relative to today.

- **`--json` on `jsa top`, `jsa show` and `jsa stats`**: data on stdout and
  nothing else, so `jsa top --json | jq` works; messages such as "nothing
  above the threshold" go to stderr in that mode.

### Changed — the site and the app

- **The public site and the web app are now Abroadway**, with their own look:
  a departures board. On the home page the board lists eight cities with what
  the average net salary buys compared with Italy (Eurostat 2023), and any
  country can be picked below it; the 21 country guides and the app follow
  the same design. One typeface, Archivo, served from the site under the SIL
  Open Font License, condensed for titles and figures, with signal red for
  the one button to press, in light and dark. Liquid Glass stays on what
  floats over the page (the top bars, the app's action bar, the figures laid
  on a city photo) and turns solid where the browser cannot blur or the
  person asks for less transparency or more contrast; what is read sits on
  solid surfaces. The app's summary shows the count on split flaps and its
  action bar is a strip of the board, in glass. The engine, this repository and the `jsa`
  command keep their names; saved choices in the browser are kept.
- **A country panel on the home page.** Tapping a country tile opens,
  right under that row, its figures next to Italy's: net and gross pay,
  the share of gross kept, consumer prices, housing and bills, unemployment
  (Eurostat, each with its year), how many employers in the catalogue hire
  there with how many open jobs and who has the most, and links to the
  country's moving guide and to the app. The board and the menu above move
  with it; Escape or the close button folds it and gives focus back.
- **The local dashboard and the demo wear the same look.** `jsa dashboard`,
  `jsa serve` and the public demo now carry Abroadway's mark and Archivo
  (inlined, so an exported file still needs no network), the graphite board
  with the count to triage on split flaps, a flap score on each card with its
  verdict under it, solid cards, and glass only on the top bar and, on a phone,
  the tab bar at the bottom. Verdicts, statuses and the funnel's stages are in
  the page's language. Rows in All postings, sort headings and Pipeline cards
  are reachable with the keyboard, the scrolling table is a named region, and
  axe finds nothing on any view, light or dark, phone or desktop. Inter leaves
  the package.
- New logo and icons in `docs/brand/`, and a new card for shared links,
  `docs/img/social-preview.png`, drawn from `docs/social-preview.html`.
- The board's rows are named by their words rather than an `aria-label`, so
  what a screen reader or voice control hears matches what the flaps show.
- Italian copy on the site uses typographic apostrophes (dell’azienda), also
  in the guides' steps and sources, applied when the pages are built.

### Changed — your database

- **Schema changes now arrive as migrations.** The database records its
  version in `PRAGMA user_version`; opening a file from an older release
  copies it to `jobs.db.before-v<N>` and applies the missing steps one by one,
  each in a transaction, so a failure leaves the file as it was. A database
  written by a newer release is refused with a message instead of being
  changed. Existing workspaces are adopted as version 1 with nothing altered.

### Changed — for contributors

- **The scorer is twice as fast, with the same results**: 594 postings a
  second on two tracks against 285, on the real feed. A keyword list is
  matched only where a posting has one of its first words, with the
  precedence the regular expression would use; the detectors of language,
  seniority and years are cached per posting; accents are folded only where
  a text has any. Every score, verdict and breakdown was compared before and
  after on 1,751 postings, each read with eight ESCO tracks and with the
  example's own, and a test now checks the shortcut against the expression
  on random lists and texts. `SCORER_VERSION` stays
  1.3.0.
- `read_json_gz` reads a shard that a web server has already unzipped;
  `cvimport.read_bytes`, `pdftext.extract_bytes` and `docx.extract_text`
  read a file held in memory.
- The old cloud beta's page moved from `docs/app/` to `cloud/web/`.
- **The dashboard's stylesheet and script are real files**: `jsa/assets/dashboard.css`
  and `jsa/assets/dashboard.js`, no longer 760 lines of strings inside
  `jsa/webapp.py` (now 259 lines). The page is byte-for-byte the same and still
  one self-contained file; CI now runs `node --check` and ESLint on the script.
- **The command line is a package**, `jsa/cli/`, instead of one 1,586-line
  `__main__.py`: `workspace`, `pipeline`, `review`, `applications`, `parser`
  and `common`, none over 600 lines (a test keeps it that way). Every command
  and option is unchanged — the `--help` of all of them is identical — and
  `python3 -m jsa` and the `jsa` script work as before.
- **The scorer is a set of small rules** (`title_rule`, `skills_rule`,
  `domain_rule`, `location_rule`, `seniority_rule`, `penalty_rule`,
  `verdict_for`), each tested on its own in `tests/test_score_rules.py`;
  `score_job` only adds them up. Every score, verdict and breakdown is
  unchanged on the 160 labelled postings and 400 synthetic ones, on every
  track, so `SCORER_VERSION` stays 1.2.0.
- **`mypy --strict` on the whole package**, enforced in CI.

### Fixed

- **CVs written the usual English way are read whole.** Skills and languages
  listed with commas ("Go, Python (Django, FastAPI), AWS"; "English (native),
  Spanish (B1)") were read as one item, or not at all: seven English CVs of
  seven trades, dropped on the web app, came back with no skill and half
  their languages. A comma now separates items, except inside brackets; a
  level written twice ("German (fluent, C1)") keeps the CEFR one; and a job
  title alone under the name is the headline. On the night's real feed the
  five European CVs with postings to find went from 11 good matches to 48.
- **A "Product Designer" is a user interface designer**, not an industrial
  one, and a "Frontend Developer" or a "Solutions Engineer" is named at all:
  the market's titles for them are in `jsa/data/market_titles.json`
  (recorded in `evaluation/README.md`, since one is in the held-out set).
- **A CV from outside Europe starts from all its countries**, ticked, instead
  of stopping at "pick at least one country" on the button: someone in
  Austin moving to Europe now gets 1,008 postings that fit, 289 of them good.
- **One employer does not fill the first screen.** Postings with the same
  score are listed one employer at a time, so eight openings of one company
  tied at 70 no longer push everyone else below the fold.
- **"Remote · Remote" is said once.** A posting whose location already names
  its work mode ("Remote Germany", "Munich Hybrid"), 689 of the night's
  19,913, no longer gets the mode added after it on the card and in the
  detail.
- **The CI on main stays the code's verdict.** Since December 2026 GitHub's
  macOS machines are often too busy to take a job, which turned main red with
  nothing wrong. macOS now runs on every pull request, one test job and the
  installer, not again on the merge; `ci-retry.yml` tries a job again, twice
  at most, when no machine took it and nothing else failed.
- `jsa import` no longer puts the email address and phone number into the
  location when the CV writes them on the city's line.
- **The web app, gone over screen by screen**, on a phone and a desktop, light
  and dark. A CV it cannot read is refused in one sentence in the page's
  language, one per reason (a scanned PDF, a broken .docx, too little text):
  `UnreadableCV.reason` names the case, and the English message stays for
  the command line. Italian dates read "dell'8 dic", not "del 8 dic", and
  2.400 is grouped as 21.418 always was. The platform under an employer's
  page is written as its maker writes it (Greenhouse, SmartRecruiters). An
  empty list says why and offers the one step back: how to save a job when
  none is saved, "Clear the filters", or the set-aside ones. Missing jobs for
  the night are said on the first screen. The detail's actions are the
  posting's link and three tiles that show their state by being pressed, and
  focus stays on the one pressed, then goes back to the job when the dialog
  closes. Filters show how many are on and a chevron that turns; on a phone
  they wait closed behind the action bar so the list comes first. The tools
  under the list are in three groups, deleting the data set apart. Smaller:
  no "0 good" chip, titles balanced on their lines, thinner score bars in the
  accent colour, the score's word on one line.

## [1.2.0] — 2026-11-15

### Added — installing and updating

- **One line installs it**, with no git and no terminal knowledge beyond
  pasting: `curl -fsSL https://raw.githubusercontent.com/D0M3N1C0X/job-search-agent/main/install.sh | bash`.
  It finds a Python 3.10 or newer (skipping the macOS 3.9 stub, which would
  open a dialog box), downloads the code into `~/job-search-agent`, runs
  `jsa install`, and the first time asks whether to read your CV (drag the file
  into the window), ask you questions, or show the demo, then opens the
  dashboard. It never installs Python itself and never asks for a password.
  Run again, it updates the code and leaves `profile/` alone; a folder it did
  not create is refused rather than overwritten.
- **`Install.command`**: the same, by double-click, for a downloaded ZIP.
- **`jsa update`** brings the code up to date however it was installed: `git
  pull --ff-only` in a clone, a fresh download for an installer copy (`jsa/`
  replaced whole, so a removed module cannot linger; `profile/` never written),
  and the pipx or pip command for a package. `jsa update --check` only says
  whether a newer version exists. Downloaded archives are refused whole if any
  entry is a link or would land outside their folder.
- The two launchers find Python the same way as the installer.
- CI runs the installer on Ubuntu and macOS, twice: a fresh install, then an
  update over a workspace that must come through untouched.

### Added — sources

- **Arbeitnow**: a free public API of European postings, read by `jsa fetch`
  with no setup. It has no search, so the newest 900 postings are read and only
  those whose title names a job one of your tracks scores, in a country your
  profile accepts, are kept; the fetch line says how many were read and how many
  kept. `search.arbeitnow: false` turns it off, `search.arbeitnow_pages` reads
  more or fewer pages.
- **Adzuna**: search across ten European markets with a free key of your own,
  from `JSA_ADZUNA_APP_ID` / `JSA_ADZUNA_APP_KEY` or `secrets.json` in the
  workspace (git-ignored), never `profile.json`. Queries go in `search.adzuna`.
  Without a key the source is skipped with a line saying where to get one. The
  parser follows Adzuna's documented response; it has not yet been run against
  a live answer.
- `jsa fetch --source feeds` runs only these two.

Not added: the Bundesagentur für Arbeit API answered 403 to every request from
the build environment; StepStone, Pracuj and InfoJobs have no public API, and
are not scraped.

### Changed

- **Scorer 1.2.0.** Language requirements written as a duty ("you must be able
  to work in French every day", "German and English, both at business level,
  are a must") or in Italian as "conoscenza fluente dell'italiano"; "eight or
  more years"; pay written as a story ("no fixed salary; your income is your
  commission"). Tracks gain `titles.avoid`: a title that names another job
  ("Payroll & HR Administrator", "Customer Success Manager, HR Tech") earns no
  title points. **Measured honestly, it does not generalise:** on a new
  held-out set written after these fixes, 1.2.0 scores 21 of 30 as labelled,
  exactly as 1.1.0 does. `docs/scoring.md` says what that means.

### Added

- **`jsa evaluate`: how often the scorer is right, measured.** 130 labelled
  postings in `evaluation/`, each with what a person reading it for the example
  candidate would do (apply, maybe, skip), the gate that should fire and the
  track it should go on. The report prints precision, recall, which gates fired
  where they should and where they should not, and every posting scored
  differently from its label. 30 of the postings are held out: written after the
  last change to the rules and scored once. On them the scorer goes from 15 to
  20 as labelled, precision from 54% to 73%, and no posting labelled apply is
  rejected. `docs/scoring.md` lists what it still gets wrong.
- `jsa evaluate --mine` compares the scorer with your own decisions: what you
  drafted or sent against what you skipped, and the pass mark that would have
  agreed with you most often.
- **Language requirements are recognised without setup**, for sixteen
  languages, asked for in English or in the language itself, with the level
  before or after the name ("fluent Dutch", "Dutch (fluent)", "French mother
  tongue"). A language named without being required — "Dutch is a plus", "free
  Dutch lessons", "our Dutch entities", "fluent German or English" for someone
  with English — no longer counts. The profile's own `language_gates` still add
  to them; `preferences.language_gates_builtin: false` turns the built-in ones
  off. Before, only the languages the setup wizard had written a rule for were
  checked: of 18 language requirements in the benchmark, 3 were caught.
- An `experience` gate: a posting asking five or more years beyond the profile
  is rejected; three or four years beyond can reach review, not pass.
- An internship is rejected for a profile with two years of experience or more.

- CI runs mypy on the package and measures test coverage (78%, with a floor);
  both are CI-only, so the tool still installs nothing.
- A shared employer catalogue, used with no setup: `catalogue/companies.json`
  lists 265 European employers whose job boards were verified to answer, with
  where they hire and how many roles mention Italian. `jsa fetch` adds every
  board that hires in a country your profile accepts; your own watchlist comes
  first. `preferences.catalogue: false` or `jsa fetch --no-catalogue` turns it
  off. Built by `tools/catalogue.py`, which keeps a board only when it has
  roles in Europe and its declared name matches the company.
- Boards are fetched eight at a time: about 270 boards take under a minute.
- Country facts for moving abroad (`relocation/`): net pay, price levels,
  purchasing power against Italy and unemployment for 21 countries, read from
  Eurostat by `tools/relocation.py`, with a register of every rejected value.
- `jsa apply` adds a typeset CV PDF when Chrome, Edge or Chromium is installed.

### Fixed

- **"Years of experience" read numbers that were not about experience**: a
  company "trading for 25 years" asked 25 years of the candidate, and "in the
  past 3 years our headcount tripled" asked three. A number now counts only
  with "experience", "at least", a "+" or similar next to it; a range counts from
  its lower end; numbers up to fifteen may be written out, and "a decade" is ten.
- **A role reporting to a director read as a director's role**: "you will report
  to the Director of People" in the body made an untitled People Operations role
  a `head` and rejected it. The body can still make a role senior or junior,
  never a head of function.
- Keywords now match their plain plural: "dashboard" finds "dashboards", "HR
  policy" finds "HR policies". Terms under four letters do not, so "hr" never
  finds "hrs".
- An anti-keyword in the title weighs three times as much as one in the body:
  "Software Engineer, HR Tech" is the job, not a mention.
- The example tracks list the advisory work they were missing (absence,
  performance management, works council, investigations) and the neighbouring
  jobs they should push away (software, data engineering, software sales).
- The shared employer catalogue was missing from the installed package: an
  installed copy fetched only its own watchlist. It now ships inside it, with
  the labelled postings.

- **Alert emails saved as .mbox gave no jobs.** mbox files were read as legacy
  messages without `get_content()`, the error was swallowed, and every body came
  out empty; .eml files were unaffected. Both now go through the same parser.
- **One posting removed mid-run could end `jsa daily`.** A job deleted between
  reading the ranking and loading it reached the preparation step as `None`,
  and the handler meant to absorb the failure then failed itself.
- US state abbreviations no longer read as European countries: "Wilmington, DE"
  was Germany and "Birmingham, AL" Britain.
- HTTPS to sites using recent root certificates (ec.europa.eu) on older macOS:
  the keychain's roots are read on the first verification failure.
- PDFs printed by browsers are read as words, not single letters.

- Your own CVs, attached unchanged: `jsa cv add <file> --track <id>` or
  `--company <name>`. A CV written for the company wins, then the one for the
  winning track; the generated CV is used only when neither exists
  (`jsa apply --generated-cv` asks for it anyway). The ATS check reads PDFs.
- Cover letters built on your own model: `letter.json` in the workspace holds
  your anchor sentence, your evidence tagged by topic, and your close. The
  draft uses the evidence the posting asks about, in your order, and leaves
  why-this-company and the honest gap as `[[WRITE: …]]` parts, with the
  track's skills the posting asks for and your CV does not show as hints. The
  packet and the helper page say how many are left. Dates are written out
  ("18 September 2026").
- `jsa autoprepare --min-score 80 --per-week 5`: the daily run prepares
  packets for the best untouched postings, up to a weekly cap that counts
  packets made by hand too, and the notification leads with what is ready.
  You still read each one and press send.


## [1.1.0] — 2026-09-26

Nothing you set up by hand needs to change: profiles, tracks and databases
from 1.0.0 work as they are.

### Added

- `jsa setup` builds the profile from questions and a library of eight
  positioning tracks, instead of 500 lines of hand-written JSON.
- `jsa import` reads the CV you already have (`.docx`, `.pdf`, text) and fills
  the profile in.
- `jsa apply` builds the packet in one step: tailored CV, draft cover letter,
  standard answers, an ATS keyword check and a local page with a form-filling
  bookmarklet. Nothing is ever submitted. `jsa next` names the single next
  thing to do.
- `jsa daily` runs the pipeline and notifies only when something new clears
  the threshold or something is overdue; `jsa install --daily 08:30`
  schedules it on macOS.
- `jsa doctor` checks the whole setup and explains anything wrong.
- The dashboard speaks Italian and English, switchable on the page.
- A public site in `docs/` with a live demo of the dashboard on synthetic data.
- Installable as a package: `pipx install git+https://github.com/D0M3N1C0X/job-search-agent`,
  or the wheel attached to each release from now on. An installed copy keeps
  the workspace in `~/.jsa` and scratch files in `~/.cache/job-search-agent`;
  a clone keeps `./profile`.
- `jsa fetch` flags a board that suddenly returns nothing after listing open
  roles, instead of printing it as a normal empty board.
- `SECURITY.md`, this changelog, and releases published from a tag.

### Security

- A web page open in another tab could write to `jsa serve` (cross-site
  request forgery): start a run, or change a status or a note. Writes now need
  a per-server token that only the served page has.
- A posting title containing `</script>` could run script in the dashboard.
  Embedded data is now escaped, and the page has a Content-Security-Policy.
- `javascript:` and `file:` links from feeds reached links and macOS `open`;
  only http(s) links are kept.
- On Windows, job titles were interpolated into a PowerShell command; the
  notification call is removed.

### Fixed

- The unpaid-work gate rejected well-paid jobs whose benefits mention
  volunteering days (671 of its 719 rejections in an audit were wrong).
- Job descriptions keep their accented letters: only a handful of HTML
  entities were decoded, so a Greenhouse posting read "M&uuml;nchen" and
  "Krak&oacute;w" on screen, and keyword matching saw "m and uuml nchen".
  Entities are also decoded once rather than twice. Postings stored by 1.0.0
  are cleaned in place by running `jsa reindex` once (then
  `jsa score --rescore`).
- A stored description lost any text between `<` and `>` every time it was
  read back from the database.
- `jsa export` wrote titles and companies from feeds into cells a spreadsheet
  would run as formulas.
- Location matching covers every European country and the cities postings
  actually use; "Limassol" no longer resolves to Peru, and "Łódź" is found.
- `jsa init` copies `answers.json`, so the packet carries your standard answers.
- The dashboard's *Run pipeline* button ran against the default workspace
  instead of the one on screen (visible with `jsa demo` or `--home`).
- `jsa setup`, `init` and `import` ignored `JSA_HOME` and wrote to `./profile`
  while every other command read from `JSA_HOME`. Background jobs installed on
  macOS now carry `JSA_HOME` too, since launchd does not inherit the shell's.
- A non-editable install (`pipx install .`) could not find its example profile
  and would have put the workspace inside site-packages.
- A failed source shows why it failed rather than a truncated URL, and LinkedIn
  counts as failed when every query fails instead of reporting "0 listed".
- The form-filling bookmarklet altered answers containing `%` (a browser
  percent-decodes the link before running it), and a `%22` broke it outright.
- `jsa demo` no longer inherits a `jobs.db` left in the example profile.
- Oversized HTTP responses, gzip bombs, and PDF or DOCX files that inflate past
  any plausible CV are refused; a `.docx` that is not one gets an explanation
  instead of a traceback.

### Platforms and CI

- macOS and Linux are supported and tested; Windows is best effort.
- CI runs on Linux (Python 3.10–3.13) and macOS, with ruff and CodeQL, and
  installs the built wheel to check it runs and writes nothing into its own
  package directory.

## [1.0.0] — 2026-09-04

The first public release.

- `jsa run` fetches, enriches, scores, shortlists and rebuilds the dashboard in
  one command.
- Sources: seven applicant tracking systems (Greenhouse, Lever, Ashby,
  SmartRecruiters, Recruitee, Workable, Personio) through their public board
  APIs, job-alert emails saved as `.eml`/`.mbox`, LinkedIn guest search on a
  best-effort basis, and `jsa add` by hand. `jsa probe` finds which board a
  company uses.
- Deterministic, explainable 0–100 scoring per positioning track, with hard
  gates for language level, country, seniority and unpaid or commission-only
  roles.
- Tailored `.docx` CVs and cover letters from the profile and an overlay
  (`jsa brief`, `jsa docs`), checked against the profile so nothing is
  invented, with a submission packet per application.
- An application tracker with follow-up horizons (`jsa status`, `jsa due`) and
  funnel numbers by track (`jsa stats`).
- The dashboard: `jsa dashboard` exports it; `jsa serve` runs it locally with
  statuses and notes written to SQLite. `jsa demo` shows it on synthetic data.
- `jsa install` puts `jsa` on PATH and, on macOS, adds a Dock app.

[Unreleased]: https://github.com/D0M3N1C0X/job-search-agent/compare/v1.4.0...HEAD
[1.4.0]: https://github.com/D0M3N1C0X/job-search-agent/compare/65d8aab...v1.4.0
[1.3.0]: https://github.com/D0M3N1C0X/job-search-agent/compare/d9be4e4...65d8aab
[1.2.0]: https://github.com/D0M3N1C0X/job-search-agent/compare/v1.1.0...d9be4e4
[1.1.0]: https://github.com/D0M3N1C0X/job-search-agent/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/D0M3N1C0X/job-search-agent/releases/tag/v1.0.0
