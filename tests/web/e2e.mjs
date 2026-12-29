// The web app in a real browser, as a first-time visitor uses it, and what it sends.
//
//   node tests/web/e2e.mjs SITE_DIR
//
// SITE_DIR is what tools/build_web.py wrote (with Pyodide and a feed: tests/web/fixture_feed.py makes
// one). Needs the npm packages `playwright` (with Chromium) and `axe-core`; CI installs both, pinned.
//
// It fails when:
//   - the first results take longer than FIRST_RESULTS_MS from opening the page;
//   - any request goes to another address, uses anything but GET, or carries a word of the CV (when the
//     site counts visits, its one GoatCounter address may get a GET with the page's path and nothing else);
//   - the worker lets a script send anything out (it must refuse other addresses, POST and bodies);
//   - what the page keeps on the device holds anything of the CV;
//   - axe finds a WCAG 2.2 A or AA violation, on a desktop or on a phone, in the light or the dark theme: in the
//     app, on the home page, on a country guide, where it pays to go and on the pages of jobs;
//   - the page scrolls sideways on a phone, or the job dialog loses keyboard focus;
//   - jobs put side by side say something else than their cards, do not fit a phone, or a fourth pushes one out unasked;
//   - a job sent carries anything but the posting's own words, or does not open for who has never been here;
//   - a cover letter is not what the person chose and wrote, or any word of it is kept on the device or sent;
//   - the first screen has no real jobs on it before a CV, or one of them does not open, or does not lead to a search;
//   - the map and the countries beside it do not count, or do not filter, what the list shows;
//   - a search fetches the texts of jobs that do not fit, or a job opened stays without the text the feed has;
//   - two people who search together do not get the towns with work for both, or one's search changes the other's;
//   - a moving plan counts a day wrong, does not say where a rule is written, or is not kept, copied, put in a calendar and erased as asked;
//   - what it takes to leave does not add up, reads "1.200" as one euro and twenty, taxes a pay unlike the engine, or is not kept with its plan;
//   - with no network the applications, a plan or an interview do not open, a search is not refused in words, or more than the
//     app's own pages is kept for then, or any of it stays when the person erases everything;
//   - an application marked is not kept, moved on, taken back, copied and restored as the person asked;
//   - the summary of the results or the action bar under them does not do what it says;
//   - "What you lack" does not count the jobs it then lists, or forgets what the person said they have or speak;
//   - "where it pays to go" does not find a job by keyboard, share it, or lead to its search in the app;
//   - the pages of jobs (lavoro/) have no openings, no styles, or no way on to the app;
//   - the home page tells who reads Italian that it is in Italian, or does not tell the others.
import { readdir, readFile, stat } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { serve } from './serve.mjs';

const require = createRequire(import.meta.url);
const { chromium, devices } = require('playwright');
const axeSource = await readFile(require.resolve('axe-core/axe.min.js'), 'utf8');

const SITE = resolve(process.argv[2] || '_site');
const FIRST_RESULTS_MS = Number(process.env.FIRST_RESULTS_MS || 60000);
const MARKER = 'Zorvath';         // the CV's surname: it must never be seen leaving the page
const CV = `Elena ${MARKER}
HR Business Partner | People & Culture
Milano, Italia · elena.${MARKER.toLowerCase()}@example.org · +39 333 000 0000

PROFILO
HR business partner with seven years in employee relations, workforce planning and change management. Quirkleberry methodology.

ESPERIENZA
HR Business Partner Mar 2021 – Present
Fabbrica Esempio S.p.A. · Milano
- Partnered with three plant directors (1,200 people) on organisation design and employee relations
- Led the rollout of SAP SuccessFactors performance management
HR Generalist Jan 2018 – Feb 2021
Esempio Servizi · Milano
- Handled 140 employee relations cases a year

FORMAZIONE
Laurea Magistrale in Psicologia del lavoro 2015 – 2017
Università degli Studi di Milano

COMPETENZE
Employee relations · Workforce planning · Change management · SAP SuccessFactors · Labour law

LINGUE
Italiano madrelingua · Inglese C1 · Tedesco B1
`;
const LETTER_WORD = 'Zibibbo';    // what the person writes in a letter: never kept, never sent
const CV_WORDS = [LETTER_WORD, MARKER, MARKER.toLowerCase(), 'Quirkleberry', '333 000 0000', 'Fabbrica Esempio'];
const ABROAD = `Jordan Example
Senior Backend Engineer
Austin, TX, USA · jordan@example.com

EXPERIENCE
Software Engineer    Jan 2020 – Present
Example Inc. · Austin, TX
- Built Go services on Kubernetes

SKILLS
Go, Python (Django, FastAPI), Kubernetes, AWS

LANGUAGES
English (native), Spanish (B1)
`;

const { server, origin: ORIGIN } = await serve(SITE);

const problems = [];
const check = (ok, what) => { if (!ok) problems.push(what); };
const browser = await chromium.launch();

// Visits are counted when the site was built with --count: one image per page, at one GoatCounter address,
// carrying the page's path and nothing else. The test answers for GoatCounter, so nothing ever reaches it.
const COUNT = JSON.parse(await readFile(join(SITE, 'app', 'build.json'), 'utf8')).count || '';
const GIF = Buffer.from('R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7', 'base64');
async function newContext(options) {
  const context = await browser.newContext(options);
  await context.route(/^https:\/\/[^/]*\.goatcounter\.com\//, (route) => route.fulfill({status: 200, contentType: 'image/gif', body: GIF}));
  return context;
}

async function axe(page, where) {
  // As it stands, not on its way in: half faded, any text is pale.
  await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a.effect.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => {}))));
  await page.evaluate(axeSource);      // devtools evaluation: the page's CSP still holds for the page itself
  const result = await page.evaluate(() => window.axe.run(document, {
    runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']},
  }));
  for (const v of result.violations) {
    problems.push(`axe (${where}): ${v.id}: ${v.help} — ${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join('; ')}`);
  }
}

// The board is there and its flaps have come to rest: contrast is read on what stays.
async function atRest(page) {
  await page.waitForSelector('#board-rows .dep', {timeout: 10000});
  await page.waitForFunction(() => document.getAnimations().every((a) => a.playState === 'finished'), null, {timeout: 5000});
}

function watch(context) {
  const seen = [];
  context.on('request', (r) => seen.push({url: r.url(), method: r.method(), body: r.postData() || ''}));
  return seen;
}

// ------------------------------------------------------------------ a first visit, on a desktop
const desktop = await newContext({locale: 'en-GB', viewport: {width: 1280, height: 900}, permissions: ['clipboard-read', 'clipboard-write']});
const requests = watch(desktop);
const page = await desktop.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(String(e)));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });

const started = Date.now();
await page.goto(`${ORIGIN}/app/?lang=en`);
await atRest(page);
await axe(page, 'start, desktop');
// A file with almost no text: refused with the page's own sentence for it, not the engine's message.
await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from('Alex Rivera')});
await page.waitForSelector('#alert:not([hidden])', {timeout: 90000});
const refusedWith = (key) => page.$eval('#alert', (e, k) => e.textContent === `${window.JSA_I18N.en[k]} ${window.JSA_I18N.en.cv_or_title}`, key);
check(await refusedWith('cv_short'), `a CV with no text was refused with "${await page.$eval('#alert', (e) => e.textContent)}"`);
// A photo and a Pages file are told apart by name, a damaged one by the engine: each says what to do instead.
for (const [name, key] of [['cv.jpg', 'cv_photo'], ['cv.pages', 'cv_pages'], ['cv.xlsx', 'cv_type'], ['cv.doc', 'cv_broken']]) {
  await page.setInputFiles('#cv', {name, mimeType: 'application/octet-stream', buffer: Buffer.alloc(900)});
  await page.waitForFunction((k) => document.querySelector('#alert').textContent.startsWith(window.JSA_I18N.en[k]), key, {timeout: 20000})
    .catch(() => {});
  check(await refusedWith(key), `${name} was refused with "${await page.$eval('#alert', (e) => e.textContent)}"`);
}
await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(CV)});
await page.waitForSelector('#view-review:not([hidden])', {timeout: 90000});
const reviewAt = Date.now() - started;
await axe(page, 'review, desktop');
const occupations = await page.$$eval('#occ-list input:checked + label .name', (els) => els.map((e) => e.textContent));
check(occupations.length > 0, 'no occupation was suggested and checked for the test CV');
// A CV from Italy starts from the rest of Europe. Picking a country there turns that off: only that one is searched.
const ticked = () => page.$$eval('#country-list input:checked', (els) => els.map((e) => e.id || e.value).join());
check(await ticked() === 'country-abroad', `a CV from Milan starts from "${await ticked()}", not from all of Europe but Italy`);
await page.check('#country-list input[value="IT"]');
check(await ticked() === 'IT', `with Italy picked, the search reads "${await ticked()}"`);
await page.check('#country-abroad');
check(await ticked() === 'country-abroad', `back to all of Europe but Italy, the search reads "${await ticked()}"`);
const languages = await page.$$eval('#language-list .name', (els) => els.map((e) => e.textContent));
check(languages.length === 3, `three languages expected from the CV, read: ${languages}`);
// What the search will need comes meanwhile: with the button still to press, the countries' lists are here.
const lists = () => requests.filter((r) => /\/feed\/jobs-/.test(r.url)).map((r) => r.url);
for (let i = 0; i < 100 && lists().length < 2; i += 1) await page.waitForTimeout(100);
check(lists().length > 1, `${lists().length} countries' lists were fetched while the review was being read`);
const skills = await page.$$eval('#skill-list li:not(.none)', (els) => els.length);
check(skills === 5, `five skills expected from the CV, read ${skills}`);
await page.click('#review-form button[type=submit]');
await page.waitForSelector('#jobs li', {timeout: 120000});
const firstAt = Date.now() - started;
await page.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
const doneAt = Date.now() - started;
const good = await page.$$eval('#jobs .s-pass', (els) => els.length);
check(good > 0, 'not one good match for an HR business partner among the HR postings of the test feed');
check(firstAt < FIRST_RESULTS_MS, `first results after ${firstAt} ms (limit ${FIRST_RESULTS_MS})`);
const shown = await page.$$eval('#jobs > .job', (els) => els.length);
check(shown > 0, 'no job shown');
check(await page.$$eval('#f-country option', (els) => els.length > 3 && !els.some((e) => e.value === 'IT')), 'all of Europe but Italy lists jobs in Italy, or in too few countries');
check(new Set(lists()).size === lists().length, 'a country\'s list was fetched twice, for the review and for the search');
// The texts the lists leave out are fetched for the jobs whose title fits, and for those alone.
const textFiles = () => new Set(requests.filter((r) => /\/feed\/texts\/\d+\.json\.gz/.test(r.url)).map((r) => r.url));
const allTextFiles = (await readdir(join(SITE, 'app/feed/texts'))).length;
const fetchedTexts = textFiles().size;
// Half the postings of this feed are HR ones, and an HR search has them all to read; the other files are not its business.
check(fetchedTexts > 0 && fetchedTexts < allTextFiles * 0.6, `${fetchedTexts} of the feed's ${allTextFiles} files of texts were fetched for one occupation`);
check(await page.$eval('#alert', (e) => e.hidden), `after the search the page says "${await page.$eval('#alert', (e) => e.textContent)}"`);
// The jobs that do not fit are counted, not listed, until someone asks for all of them.
const read = await page.$eval('#results-count', (e) => Number(e.textContent.split(' of ')[1].replace(/\D/g, '')));
const rowsIn = () => page.$eval('#shown', (e) => Number(e.textContent.split(' of ')[1].replace(/\D/g, '')));
const fitting = await rowsIn();
await page.click('#f-more');
check(await page.getAttribute('#f-more', 'aria-expanded') === 'true' && await page.isVisible('#f-search'), '"More filters" did not open them');
await page.selectOption('#f-level', 'all');
await page.waitForFunction((n) => document.querySelector('#jobs').getAttribute('aria-busy') === 'false'
  && Number(document.querySelector('#shown').textContent.split(' of ')[1].replace(/\D/g, '')) === n, read, {timeout: 120000});
// One that does not fit, opened: its text is fetched then, and the list and the job say the same score.
await page.fill('#f-search', 'Civil engineer');
await page.waitForSelector('#jobs [data-id="tr3NL"]');
check(textFiles().size === fetchedTexts, 'listing the jobs that do not fit fetched their texts');
await page.click('#jobs [data-id="tr3NL"]');
await page.waitForSelector('dialog#detail[open]');
check((await page.$eval('#d-body', (e) => e.textContent)).includes('the finished job'), 'a job opened does not show the text the feed keeps apart');
check(textFiles().size === fetchedTexts + 1, `opening one job fetched ${textFiles().size - fetchedTexts} files of texts`);
const scores = await page.evaluate(() => ['#d-body .score .n', '.job:has([data-id="tr3NL"]) .score .n'].map((s) => document.querySelector(s).textContent));
check(scores[0] === scores[1], `a job scores ${scores[1]} in the list and ${scores[0]} opened`);
await page.keyboard.press('Escape');
// The browser gives the focus back at once, the page a moment later, when it draws the list again: only then may one type.
await page.waitForFunction(() => !(window.history.state || {}).open && document.activeElement.matches('#jobs .open'));
await page.fill('#f-search', '');
await page.selectOption('#f-level', 'review');
check(await rowsIn() === fitting && fitting < read, `of ${read} jobs read, ${fitting} fitted before asking for all and ${await rowsIn()} after`);
const twice = await page.$$eval('#jobs .job .where', (els) => els.map((e) => e.textContent)
  .filter((t) => /(remote|da remoto).*(remote|da remoto)\s*$/i.test(t)));
check(twice.length === 0, `the work mode is said twice: "${twice[0]}"`);
// A card says at a glance the score, why the job fits, where it goes and what it pays, or that it does not say.
const bare = await page.$$eval('#jobs .job', (els) => els.filter((e) => !['.score .n', '.trip .dep-code', '.where strong', '.pay'].every((s) =>
  e.querySelector(s) && e.querySelector(s).textContent.trim())).length);
const again = await page.$$eval('#jobs .job .where', (els) => els.map((e) => [...e.children].map((c) => c.textContent))
  .filter(([place, line]) => line && place.split(', ').includes(line.split(', ')[0])).map((t) => t.join(' / ')));
check(again.length === 0, `the country is said twice: "${again[0]}"`);
check(bare === 0, `${bare} cards lack the score, the place or the pay`);
// A pay abroad is also said as the Italian pay that buys the same; a pay in Italy is its own measure.
const cards = await page.$$eval('#jobs .job', (els) => els.map((e) => ({where: e.querySelector('.trip').dataset.country,
  paid: !e.querySelector('.pay.none'), like: (e.querySelector('.like') || {textContent: ''}).textContent})));
const unsaid = cards.filter((c) => c.paid !== Boolean(c.like) && !(c.where === 'IT' && !c.like) && c.where !== 'remote');
check(cards.some((c) => c.like) && !unsaid.length, `a card says "${(unsaid[0] || {}).like}" of a job in ${(unsaid[0] || {}).where}, paid: ${(unsaid[0] || {}).paid}`);
check(cards.every((c) => !c.like || /^worth €[\d,–€]+ in Italy$/.test(c.like)), `a card compares pay as "${(cards.find((c) => c.like) || {}).like}"`);
for (const [sel, said] of [['.job:has(.like)', /Net, after tax[^]*€[\d,]+[^]*Prices[^]*[+-]?\d+%[^]*buys the same in Italy[^]*€[\d,]+/],
  ['.job:has(.pay.none)', /does not state its pay[^]*\d+% (more|less) than in Italy[^]*Eurostat/]]) {
  await page.locator(`#jobs ${sel} .open`).first().click();
  await page.waitForSelector('#d-body .worth');
  const text = await page.$eval('#d-body .worth', (e) => e.textContent);
  check(said.test(text), `an opened job says of its pay: "${text}"`);
  await page.keyboard.press('Escape');
}
check(await page.$$eval('#jobs .why', (els) => els.some((e) => e.textContent.startsWith('Your skills:'))), 'no card says which skills it shares with the person');
// A posting in a language the person does not speak says so; in one they speak, or read this page in, it does not.
const heeds = () => page.$$eval('#jobs .heed', (els) => els.map((e) => e.textContent).filter((t) => t.startsWith('Written in ')));
check((await heeds()).every((t) => t === 'Written in French'), `the cards say "${[...new Set(await heeds())].join('", "')}"`);
await page.fill('#f-search', 'Nordlune');
await page.waitForFunction(() => document.querySelectorAll('#jobs .job').length === 1);
check((await heeds()).length === 1, 'a posting in French does not say so');
await page.fill('#f-search', '');
await page.waitForFunction(() => document.querySelectorAll('#jobs .job').length > 1);
// The same job in several towns is one card; the others open from it, and their count is in the line below the list.
const towns = page.locator('#jobs .also').first();
await towns.locator('.also-btn').click();
check(await towns.locator('.also-btn').getAttribute('aria-expanded') === 'true' && await towns.locator('.town').first().isVisible(), 'the other towns of a job did not open');
const alike = await page.$$eval('#jobs .job', (els) => els.map((e) => [e.querySelector('.meta strong').textContent, e.querySelector('.trip').dataset.country, e.querySelector('.open').textContent].join(' / ')));
check(new Set(alike).size === alike.length, `the same job takes two cards: ${alike.find((x, i) => alike.indexOf(x) !== i)}`);
const inCards = await page.evaluate(() => document.querySelectorAll('#jobs > .job, #jobs .town').length);
check((await page.textContent('#shown')).startsWith(`Showing ${inCards} of `), `"${await page.textContent('#shown')}" with ${inCards} jobs in the cards`);
const town = towns.locator('.town').first();
const townId = await town.getAttribute('data-id');
await town.click();
await page.waitForSelector('dialog#detail[open]');
await axe(page, 'a job of another town, desktop');
await page.keyboard.press('Escape');
check(await page.evaluate(() => document.activeElement.dataset.id) === townId, 'focus did not return to the town');
await towns.locator('.also-btn').click();
check(await towns.locator('.town').first().isHidden(), 'the other towns did not close');
await axe(page, 'results, desktop');

// Saved from its card, without opening it: shown as pressed, focus stays, and pressed again it is undone.
for (const want of ['true', 'false']) {
  await page.locator('#jobs .save-mark').first().click();
  check(await page.evaluate((w) => { const b = document.activeElement; return b.classList.contains('save-mark') && b.getAttribute('aria-pressed') === w; }, want),
    `saving from the card did not show as ${want}, or lost the focus`);
}
// From one job to the next in the list's order, by button and by arrow key, and back to the card of the last one read.
const inOrder = await page.$$eval('#jobs .open', (els) => els.slice(0, 2).map((e) => e.dataset.id));
await page.locator('#jobs .open').first().click();
await page.waitForSelector('dialog#detail[open]');
check(await page.isDisabled('#d-prev') && /^1 of [\d,]+$/.test(await page.textContent('#d-at')), `the first job of the list reads "${await page.textContent('#d-at')}"`);
await page.click('#d-next');
await page.waitForFunction(() => document.querySelector('#d-at').textContent.startsWith('2 of '));
await page.keyboard.press('ArrowLeft');
await page.waitForFunction(() => document.querySelector('#d-at').textContent.startsWith('1 of '));
await page.keyboard.press('ArrowRight');
await page.waitForFunction(() => document.querySelector('#d-at').textContent.startsWith('2 of '));
await axe(page, 'job dialog after the next one, desktop');
await page.keyboard.press('Escape');
check(await page.evaluate(() => document.activeElement.dataset.id) === inOrder[1], 'after "next", focus did not go to the card of the job read last');
check((await page.$$eval('#jobs .job.opened .meta', (els) => els.map((e) => e.textContent))).filter((t) => t.includes('opened already')).length >= 2, 'the jobs opened are not marked in the list');

// The job dialog: opens on Enter, takes focus, closes on Escape, gives focus back.
const opener = page.locator('#jobs .open').first();
await opener.focus();
await page.keyboard.press('Enter');
await page.waitForSelector('dialog#detail[open]');
check(await page.evaluate(() => document.activeElement && document.activeElement.id === 'd-title'), 'the dialog did not take focus');
await axe(page, 'job dialog, desktop');
// Save, pressed: shown as pressed, and focus stays on it while the dialog is drawn again. Pressed again: undone.
for (const want of ['true', 'false']) {
  await page.click('#d-body [data-tile="save"]');
  await page.waitForSelector(`#d-body [data-tile="save"][aria-pressed="${want}"]`);
  check(await page.evaluate(() => document.activeElement && document.activeElement.dataset.tile === 'save'),
    `focus left Save after pressing it (${want})`);
}

// A cover letter: the CV's lines offered, the person's own words, and a sheet that says what they chose.
const sheet = () => page.$eval('#l-sheet', (e) => e.innerText);
await page.click('.d-letter');
await page.waitForSelector('#l-sheet p');
check(await page.evaluate(() => document.activeElement && document.activeElement.id === 'd-title'), 'the letter did not take focus');
check(await page.$$eval('#l-sheet .l-todo', (els) => els.length) === 1, 'with no reason written, the sheet does not say where it goes');
check(await page.$$eval('.l-quotes li', (els) => els.length) > 0, 'nothing of what the posting says of the employer is shown');
check(!/\[object |undefined|null/.test(await page.$eval('#d-body', (e) => e.innerText)), 'the letter screen shows a value of the code');
check((await sheet()).includes(`Elena ${MARKER}`), 'the letter is not signed with the name on the CV');
check(await page.$$eval('[id^="l-line-"][type="checkbox"]:checked', (els) => els.length) === 2, 'the two closest lines of the CV do not start chosen');
await page.fill('#l-why', `${LETTER_WORD} orchards need people who stay.`);
check((await sheet()).includes(`${LETTER_WORD} orchards need people who stay.`), 'the sheet does not show what was written');
check(await page.$$eval('#l-sheet .l-todo', (els) => els.length) === 0, 'the sheet still asks for the reason after it was written');
const firstLine = await page.$eval('#l-line-0-t', (e) => e.value);
check((await sheet()).includes(firstLine), 'the sheet lacks a chosen line');
await page.uncheck('#l-line-0');
check(!(await sheet()).includes(firstLine) && !(await page.isVisible('#l-line-0-t')), 'a line taken out stayed in the letter');
await page.check('#l-line-0');
await page.fill('#l-line-0-t', 'Quietly rewritten by hand.');
check((await sheet()).includes('Quietly rewritten by hand.'), 'changed words did not reach the sheet');
await page.fill('#l-own', 'I am a passionate gardener.');
check((await page.$eval('#l-empty', (e) => e.textContent)).includes('passionate'), 'an empty phrase was not pointed at');
await axe(page, 'letter, desktop');
// In the other language the lines of the CV are marked until someone translates them: the person, or a browser that can.
await page.evaluate(() => Object.defineProperty(window, 'Translator', {configurable: true, value: {
  availability: async () => 'downloadable',
  create: async ({sourceLanguage, targetLanguage, monitor}) => {
    const watch = new window.EventTarget();
    monitor(watch);
    watch.dispatchEvent(Object.assign(new window.Event('downloadprogress'), {loaded: 0.5}));
    return {translate: async (text) => `Reso ${sourceLanguage}-${targetLanguage} ${text}`};
  }}}));
await page.click('[data-letter-lang="it"]');
await page.waitForFunction(() => document.querySelector('#l-sheet').innerText.includes('Gentile team di selezione'));
const marks = () => page.$$eval('#l-sheet mark', (els) => els.length);
const waiting = await marks();
check(waiting > 0 && (await page.$eval('#l-left', (e) => e.textContent)).includes(String(waiting)), 'the lines still to translate are not marked and counted');
await page.waitForSelector('#l-translate:not([hidden])');
await axe(page, 'letter with lines to translate, desktop');
await page.fill('#l-line-0-t', 'Riscritta a mano.');
check(await marks() === waiting - 1, 'a line rewritten by hand still counts as one to translate');
await page.click('#l-translate');
await page.waitForSelector('#l-translated');
check(await page.evaluate(() => document.activeElement.id === 'l-translated'), 'after translating, the focus is not on what to do next');
check(await marks() === 0 && !(await page.$eval('#l-left', (e) => e.textContent)), 'after translating, lines are still marked');
check((await sheet()).includes('Riscritta a mano.') && (await sheet()).includes('eso en-it '), 'the translation did not reach the sheet, or took the place of the person\'s words');
await page.evaluate(() => { delete window.Translator; });
await page.click('[data-letter-lang="en"]');
await page.waitForFunction(() => document.querySelector('#l-sheet').innerText.includes('Dear Hiring Team'));
check((await sheet()).includes(LETTER_WORD) && (await sheet()).includes('Quietly rewritten by hand.'), 'the letter was lost by changing its language and back');
const letterFile = page.waitForEvent('download');
await page.click('#l-docx');
const docx = await letterFile;
check(/^cover-letter.*\.docx$/.test(docx.suggestedFilename()), `the letter was downloaded as ${docx.suggestedFilename()}`);
check((await readFile(await docx.path())).subarray(0, 2).toString() === 'PK', 'the letter is not a Word file');
const clipboard = () => page.evaluate(() => window.navigator.clipboard.readText());
await page.click('#l-copy');
await page.waitForFunction(() => document.querySelector('#l-said').textContent === window.JSA_I18N.en.letter_copied);
check((await clipboard()).includes(LETTER_WORD) && (await clipboard()).includes(`Elena ${MARKER}`), 'the copied letter is not the one on the sheet');
await page.click('.l-ai summary');
await page.click('#l-ai');
await page.waitForFunction(() => document.querySelector('#l-said').textContent === window.JSA_I18N.en.letter_ai_copied);
const prompt = await clipboard();
check(prompt.includes(LETTER_WORD) && prompt.includes('make nothing up'), 'the text for an AI lacks the draft or its rules');
check(![MARKER, MARKER.toLowerCase(), '333 000 0000'].some((w) => prompt.includes(w)), 'the text for an AI carries the name or the contacts');
await page.click('.l-back');
await page.waitForSelector('#d-body .d-letter');
await page.click('.d-letter');
await page.waitForSelector('#l-sheet p');
check((await sheet()).includes(LETTER_WORD), 'the letter was lost by going back to the job');
await page.keyboard.press('Escape');
await page.waitForSelector('dialog#detail:not([open])', {state: 'attached'});
// The dialog's close event, which gives focus back, comes a moment after the dialog has closed.
await page.waitForFunction(() => document.activeElement && document.activeElement.classList.contains('open'), null, {timeout: 2000})
  .catch(() => {});
check(await page.evaluate(() => document.activeElement && document.activeElement.classList.contains('open')),
  'focus did not return to the job after closing the dialog');

// The summary counts what the list holds; the action bar does what the controls above it do.
const summary = await page.$eval('#results-count .sum-n', (e) => e.textContent);
check(!(await page.$eval('#summary', (e) => e.hidden)) && /^\d/.test(summary), `no number in the summary: "${summary}"`);
await page.click('#dock-saved');
check(await page.$eval('#dock-saved', (e) => e.getAttribute('aria-pressed')) === 'true', 'Saved did not show as pressed');
check(await page.$eval('#f-saved', (e) => e.checked), 'Saved did not tick "saved only" in the filters');
check(await page.$$eval('#jobs > .job', (els) => els.length) === 0 && await page.isVisible('#no-results'),
  'with nothing saved, "saved only" still lists jobs');
check(await page.$eval('#no-results-text', (e) => e.textContent === window.JSA_I18N.en.no_saved),
  'with nothing saved, the empty list does not say how to save a job');
check(await page.$eval('#filters-n', (e) => !e.hidden && e.textContent.startsWith('1')), 'the filters do not show one filter on');
await page.click('#no-results-btn');
check(await page.$$eval('#jobs > .job', (els) => els.length) === shown && !(await page.$eval('#f-saved', (e) => e.checked)),
  '"Show all jobs" did not bring the list back');
await page.click('#dock-saved');
await page.click('#dock-saved');
check(await page.$$eval('#jobs > .job', (els) => els.length) === shown, 'Saved, pressed again, did not bring the list back');
await page.click('#f-more');
check(!(await page.isVisible('#f-search')), '"More filters", pressed again, did not close them');
await page.click('#dock-filters');
check(await page.isVisible('#f-search') && await page.evaluate(() => document.activeElement.id) === 'f-country',
  'Filters did not open the filters and move focus to them');
const download = page.waitForEvent('download');
await page.click('#dock-export');
check((await download).suggestedFilename().endsWith('.csv'), 'Export did not download a CSV');
// The weekly reminder: a file a calendar can read, with the way back to the search and nothing of the CV.
const reminded = page.waitForEvent('download');
await page.click('#remind-ics');
const ics = await readFile(await (await reminded).path(), 'utf8');
const event = ics.replace(/\r\n /g, '');
check(ics.split('\r\n').every((l) => Buffer.byteLength(l) <= 75) && /^BEGIN:VCALENDAR\r\n/.test(ics) && ics.endsWith('END:VCALENDAR\r\n'), 'the reminder is not an iCalendar file');
check(event.includes('RRULE:FREQ=WEEKLY;BYDAY=MO') && /DTSTART:\d{8}T090000\r\n/.test(event) && event.includes(`URL:${new URL(page.url()).origin}`), 'the reminder does not come every Monday with the link');
const toGoogle = new URL(await page.getAttribute('#remind-google', 'href'));
check(toGoogle.origin === 'https://calendar.google.com' && toGoogle.searchParams.get('recur') === 'RRULE:FREQ=WEEKLY;BYDAY=MO', 'the link to Google Calendar is not the same reminder');
check(![event, toGoogle.href].some((t) => t.toLowerCase().includes(MARKER.toLowerCase())), 'the reminder carries words of the CV');

// What would open more jobs: each number is as many jobs as it lists, and what the person has is taken off, and back.
await page.waitForSelector('#gaps:not([hidden])', {timeout: 30000});
await page.click('#gaps summary');
const gapsRead = () => page.$$eval('#gaps .gap', (els) => els.map((e) => ({name: e.querySelector('.gap-name').textContent,
  n: Number(e.querySelector('.gap-n b').textContent.replace(/\D/g, '')), bar: e.querySelector('.gap-bar i').getBoundingClientRect().width / e.querySelector('.gap-bar').clientWidth})));
const gaps = await gapsRead();
check(gaps.some((g) => g.name === 'French') && gaps.some((g) => g.name === 'Driving licence'), `what the CV lacks reads ${JSON.stringify(gaps)}`);
check(gaps.every((g, i) => i === 0 || g.bar < 0.99), 'every bar of "What you lack" is full');
await axe(page, 'what you lack, desktop');
for (const [i, g] of gaps.entries()) {
  await page.locator('#gaps .gap-open').nth(i).click();
  check(await rowsIn() === g.n, `${g.name}: ${g.n} jobs counted, ${await rowsIn()} listed`);
  check(await page.isVisible('#gap-on') && (await page.$eval('#gap-on-text', (e) => e.textContent)).includes(g.name), `nothing says that the list is only for ${g.name}`);
  check(await page.evaluate(() => document.activeElement.id) === 'gap-off', 'the way back to all the jobs did not take focus');
  await page.click('#gap-off');
}
check(await page.isHidden('#gap-on') && await page.$$eval('#jobs > .job', (els) => els.length) === shown, '"Back to all" did not bring the list back');
await page.click('#gaps [aria-labelledby="gaps-asked"] .gap-own');
check(!(await gapsRead()).some((g) => g.name === 'Driving licence'), 'what the person has is still among what they lack');
check(await page.evaluate(() => JSON.parse(localStorage.getItem('jsa-web')).settings.has.includes('driving')), 'what the person has was not kept');
await page.click('.gap-drop');
check((await gapsRead()).some((g) => g.name === 'Driving licence'), 'taken back, it is not among what the person lacks');
await page.click('#gaps summary');

// An application, marked from the job: sent, then where it stands on a screen of its own, moved on, taken off, put back.
const en = await page.evaluate(() => window.JSA_I18N.en);
const stored = () => page.evaluate(() => JSON.parse(localStorage.getItem('jsa-web')));
const badge = () => page.$eval('#nav-apps-n', (e) => (e.hidden ? '' : e.textContent));
check(await badge() === '', `with no application the badge says "${await badge()}"`);
await page.click('#nav-apps');
check(await page.$eval('#apps-device', (e) => e.textContent) === en.apps_none, 'with no application, the screen does not say how to begin');
await page.click('#apps-back');
await page.waitForSelector('#view-results:not([hidden])');
await page.locator('#jobs .open').first().click();
await page.click('#d-body [data-tile="sent"]');
await page.waitForSelector('#d-body [data-tile="sent"][aria-pressed="true"]');
check(await page.evaluate(() => document.activeElement.dataset.tile === 'sent'), 'focus left "Sent" after pressing it');
check((await page.$eval('#stage-say', (e) => e.textContent)).endsWith(en.stages_undo), 'after "Sent" nothing says how to take it back');
await page.click('#d-body [data-tile="sent"]');
await page.waitForSelector('#d-body [data-tile="sent"][aria-pressed="false"]');
check(Object.keys((await stored()).apps).length === 0, '"Sent", pressed again, was not taken back');
await page.click('#d-body [data-tile="sent"]');
const sentTitle = await page.$eval('#d-title', (e) => e.textContent);
await page.click('#d-close');
await page.locator('#jobs .open').nth(1).click();
await page.click('#d-body [data-tile="save"]');
await page.click('#d-close');
check(await badge() === '2', `one sent and one saved, the badge says "${await badge()}"`);
await page.click('#nav-apps');
check(await page.evaluate(() => document.activeElement && document.activeElement.id === 'h-apps'), 'the applications screen did not take focus');
const sums = () => page.$$eval('#apps-sum b', (els) => els.map((e) => e.textContent).join(' '));
check(await sums() === '1 1 0 0 0 0', `one to send and one sent, the board says "${await sums()}"`);
check((await page.$$eval('.app-row h3', (els) => els.map((e) => e.textContent))).includes(sentTitle), 'the job sent is not among the applications');
await axe(page, 'applications, desktop');
await page.selectOption('.app-group[aria-labelledby="g-sent"] select', 'interview');
check(await sums() === '1 0 0 1 0 0', `moved to interview, the board says "${await sums()}"`);
check((await page.evaluate(() => document.activeElement && document.activeElement.tagName)) === 'SELECT', 'focus was lost by changing a stage');
await page.click('.app-group[aria-labelledby="g-interview"] .app-off');
check(await sums() === '1 0 0 0 0 0', 'an application taken off is still counted');
await page.click('#apps-undo button');
check(await sums() === '1 0 0 1 0 0', 'Undo did not put the application back');
// Notes and dates: kept as they are typed, said in the row, on the board and in a file for the calendar.
const later = (days) => page.evaluate((n) => { const d = new Date(); d.setDate(d.getDate() + n);
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((x) => String(x).padStart(2, '0')).join('-'); }, days);
const NOTE = 'Ask about the shifts';
const theRow = page.locator('.app-row', {hasText: sentTitle}).first();
await theRow.locator('.t-open').click();
check(await page.evaluate(() => document.activeElement.classList.contains('t-open')), 'focus left "Notes and dates" after opening it');
await theRow.locator('textarea').pressSequentially(NOTE);
const [soon, before] = [await later(6), await later(-9)];
await theRow.locator('.t-next input[type=date]').fill(soon);
await theRow.locator('.t-next input[type=time]').fill('10:30');
await theRow.locator('.t-steps input').first().fill(before);
await theRow.locator('.t-steps input').first().fill(await later(3));          // nothing is sent tomorrow
await theRow.locator('textarea').focus();
const [followedId, followedApp] = Object.entries((await stored()).apps)[0];
check(followedApp.note === NOTE && followedApp.next === soon && followedApp.at === '10:30', `the note and the date were not kept: ${JSON.stringify(followedApp)}`);
check(followedApp.steps[0].d === before && await theRow.locator('.t-steps input').first().inputValue() === before, 'the day it was sent is not the one put in, or a day to come was taken');
check((await page.$$eval('#apps-dates .dep', (els) => els.map((e) => e.textContent))).some((t) => t.includes(en.next_interview) && t.includes('10:30')), 'the interview is not on the board');
await axe(page, 'applications with notes and dates, desktop');
const dated = page.waitForEvent('download');
await theRow.locator('.t-cal button').click();
const interview = (await readFile(await (await dated).path(), 'utf8')).replace(/\r\n /g, '');
const compact = soon.replace(/-/g, '');
check(interview.includes(`DTSTART:${compact}T103000\r\n`) && interview.includes(`DTEND:${compact}T113000\r\n`) && interview.includes('TRIGGER:-PT1H') && !interview.includes('RRULE'), 'the calendar file is not the interview');
check(![interview, await theRow.locator('.t-cal a').getAttribute('href')].some((t) => decodeURIComponent(t.replace(/\+/g, ' ')).includes(NOTE)), 'the note goes to the calendar');
await theRow.locator('.t-next input[type=time]').fill('');
const allDay = page.waitForEvent('download');
await theRow.locator('.t-cal button').click();
check((await readFile(await (await allDay).path(), 'utf8')).includes(`DTSTART;VALUE=DATE:${compact}\r\n`), 'a date with no time is not the whole day');
await theRow.locator('.t-open').click();
check((await theRow.locator('.noted').textContent()).includes(NOTE), 'with its notes closed, the row does not show them');
// The board leads to it, with its notes open.
await page.locator('#apps-dates .dep').first().click();
check(await theRow.locator('textarea').isVisible(), 'the date on the board does not open its application');
// Closed: no more dates to wait for, and how it ended. A step marked by mistake is taken off with one tap.
await theRow.locator('.app-do select').selectOption('closed');
await page.locator('.app-group[aria-labelledby="g-closed"] .track select').selectOption('no');
const closed = (await stored()).apps[followedId];
check(closed.end === 'no' && !closed.next && await page.isHidden('#apps-dates'), 'a closed application still waits for a date, or does not say how it ended');
check((await page.textContent('.app-group[aria-labelledby="g-closed"] .app-facts')).toLowerCase().includes(en.end_no.toLowerCase()), 'the row does not say how it ended');
await page.locator('.app-group[aria-labelledby="g-closed"] .t-off').last().click();
const reopened = (await stored()).apps[followedId];
check(await sums() === '1 0 0 1 0 0' && !reopened.end && reopened.note === NOTE, 'a step taken off did not bring the application back as it was');
const copy = page.waitForEvent('download');
await page.click('#apps-export');
const copied = JSON.parse(await readFile(await (await copy).path(), 'utf8'));
check(copied.app === 'abroadway' && Object.keys(copied.apps).length === 1 && Object.keys(copied.saved).length === 1, 'the copy does not hold the applications');
// A job in the list opens here, and closing it comes back here.
await page.locator('.app-row .open').first().click();
await page.waitForSelector('dialog#detail[open]');
await page.keyboard.press('Escape');
await page.waitForFunction(() => document.activeElement && document.activeElement.classList.contains('open'), null, {timeout: 2000}).catch(() => {});
check(await page.evaluate(() => Boolean(document.activeElement.closest('#apps-list'))), 'focus did not come back to the application');
await page.click('#apps-back');
await page.waitForSelector('#view-results:not([hidden])');

// The worker refuses to send anything anywhere, whatever a script inside it tries.
const [worker] = page.workers();
check(Boolean(worker), 'no worker found');
if (worker) {
  const tries = await worker.evaluate(async () => {
    const out = {};
    const attempt = async (name, fn) => { try { await fn(); out[name] = 'sent'; } catch { out[name] = 'blocked'; } };
    await attempt('other address', () => fetch('https://example.org/collect'));
    await attempt('post here', () => fetch('build.json', {method: 'POST', body: 'x'}));
    await attempt('xhr out', () => { const x = new XMLHttpRequest(); x.open('GET', 'https://example.org/'); x.send(); });
    await attempt('websocket', () => new WebSocket('wss://example.org/'));
    return out;
  });
  for (const [name, result] of Object.entries(tries)) check(result === 'blocked', `worker: ${name} was ${result}`);
}

// Every request: this site, GET, and nothing of the CV in it. The one exception is the visit count, when the
// build has one: a GET to its address with the page's path, and nothing else.
const nothingLeft = (seen = requests, words = CV_WORDS) => {
  for (const r of seen) {
    for (const word of words) check(!decodeURIComponent(r.url).includes(word) && !r.body.includes(word), `the CV's "${word}" left in ${r.url}`);
    check(r.method === 'GET', `request with ${r.method}: ${r.url}`);
    if (COUNT && r.url.startsWith(`${COUNT}?`)) {
      check(/^\?p=\/[a-z0-9/._-]*$/.test(r.url.slice(COUNT.length)), `the visit count sent more than a page's path: ${r.url}`);
      continue;
    }
    check(r.url.startsWith(`${ORIGIN}/`), `request to another address: ${r.method} ${r.url}`);
  }
};
nothingLeft();
if (COUNT) check(requests.some((r) => r.url === `${COUNT}?p=/app/`), 'the visit to the app was not counted, though the site counts visits');
check(requests.some((r) => r.url.endsWith('pyodide.asm.wasm')), 'the worker\'s requests were not seen: the check above would prove nothing');
const kept = await page.evaluate(() => JSON.stringify(Object.assign({}, localStorage)));
for (const word of CV_WORDS) check(!kept.includes(word), `the device keeps the CV's "${word}"`);
check(kept.includes('occupations'), 'the choices were not kept on the device');

// A second visit picks the search up with no CV. Made as if the last list had been seen on 1 December: the jobs
// first seen since (one copy of the test feed's postings) are marked new, counted on the board, and can be shown alone.
await page.evaluate((key) => {
  const data = JSON.parse(localStorage.getItem(key));
  for (const a of Object.values(data.apps)) for (const step of a.steps) step.d = '2026-11-20';
  localStorage.setItem(key, JSON.stringify({...data, visit: {seen: '2026-12-01', since: ''}}));
}, 'jsa-web');
await page.reload();
// Straight to the applications, while the search is still being picked up: it must not take the person away from them.
await page.click('#nav-apps');
check(await page.$$eval('.app-row', (els) => els.length) === 2, 'the applications were not there after a reload');
check(await page.$$eval('.app-row .quiet', (els) => els.length) === 1, 'an interview of weeks ago, with no news since, gets no word');
await page.waitForSelector('#jobs li', {state: 'attached', timeout: 120000});
await page.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
check(await page.isVisible('#view-apps'), 'the search, picked up again, took the person away from the applications');
check(await page.$eval('#apps-back', (e) => e.textContent) === en.apps_back, 'the way back does not lead to the jobs');
await page.click('#apps-back');
await page.waitForSelector('#jobs li', {timeout: 120000});
await page.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
const chip = await page.$('#sum-chips .new button');
check(Boolean(chip), 'no "new since your last visit" on the board after a newer feed');
if (chip) {
  const chipText = await chip.textContent();
  check(/^\d+ new since 1 Dec 2026$/.test(chipText), `the new jobs read "${chipText}"`);
  const fresh = parseInt(chipText, 10);
  check(fresh > 0 && await page.$$eval('#jobs .mark .new', (els) => els.length) > 0, 'no card is marked new');
  // The new ones come first, under a heading of their own, whatever their score.
  const groups = await page.$$eval('#jobs > li', (els) => els.map((e) => (e.classList.contains('job') ? (e.querySelector('.mark .new') ? 'new' : 'old') : e.textContent)));
  check(groups[0] === `${fresh} new in the list since 1 Dec 2026`, `the list opens with "${groups[0]}"`);
  const old = groups.indexOf('Already there on 1 Dec 2026');
  check(!groups.slice(1, old < 0 ? undefined : old).includes('old') && (old < 0 || !groups.slice(old).includes('new')), 'new jobs and old ones are mixed');
  await chip.click();
  check(await page.$$eval('#jobs .job-group', (els) => els.length) === 0, 'with the new ones alone, the list still has headings');
  check(await page.$eval('#sum-chips .new button', (e) => e.getAttribute('aria-pressed')) === 'true', 'the new-jobs switch is not pressed');
  check(await page.$eval('#f-new', (e) => e.checked), 'the chip did not tick "new only" in the filters');
  const onlyNew = await page.$$eval('#jobs .job', (els) => els.every((e) => e.querySelector('.mark .new')));
  check(onlyNew, 'with "new only" a job that is not new is listed');
  const shownLine = await page.$eval('#shown', (e) => e.textContent);
  check(shownLine.endsWith(`of ${fresh}`), `the board says ${fresh} new, the list "${shownLine}"`);
  await axe(page, 'results with new jobs, desktop');
  await page.click('#sum-chips .new button');
  check(await rowsIn() > fresh && await page.$$eval('#jobs .job-group', (els) => els.length) > 0, 'pressed again, the list stayed new only');
  const visit = await page.evaluate((key) => JSON.parse(localStorage.getItem(key)).visit, 'jsa-web');
  check(visit && visit.seen === '2026-12-08' && visit.since === '2026-12-01', `the visit kept is ${JSON.stringify(visit)}`);
}

// A language said to be spoken goes into the search, its level to be chosen. At B2 the jobs that ask for C1 are still out:
// the line stays for those, and offers to change the level.
await page.waitForSelector('#gaps:not([hidden])', {timeout: 30000});
await page.click('#gaps summary');
await page.click('#gaps .gap-own[aria-label$="French"]');
check(await page.isVisible('#view-review') && await page.evaluate(() => /^lang-\d+$/.test(document.activeElement.id) && document.activeElement.value) === 'B2',
  '"I speak it" does not lead to the level of that language');
await page.click('#review-form button[type=submit]');
await page.waitForSelector('#jobs[aria-busy="true"]', {state: 'attached', timeout: 30000}).catch(() => {});
await page.waitForSelector('#jobs[aria-busy="false"] li', {timeout: 180000});
await page.waitForSelector('#gaps:not([hidden])', {timeout: 30000});
check(await page.$$eval('#gaps .gap-own[aria-label$="French"]', (e) => e.map((x) => x.textContent).join()) === en.gap_level,
  'French, now spoken at B2, is still counted as a language the person does not speak');

// After a reload the CV is gone, so a letter asks for it: read again, it fills the letter around what was written and
// leaves the search as it was.
const searchBefore = await page.evaluate((key) => JSON.stringify(JSON.parse(localStorage.getItem(key)).settings), 'jsa-web');
await page.locator('#jobs .open').first().click();
await page.click('.d-letter');
await page.waitForSelector('#l-cv', {state: 'attached'});
check(!(await sheet()).includes(MARKER), 'the CV was still there after a reload');
await axe(page, 'letter without a CV, desktop');
await page.fill('#l-why', `${LETTER_WORD} again.`);
await page.setInputFiles('#l-cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from('Alex Rivera')});
await page.waitForFunction(() => document.querySelector('#l-cv-error').textContent === window.JSA_I18N.en.cv_short);
await page.setInputFiles('#l-cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(CV)});
await page.waitForSelector('#l-line-0', {state: 'attached'});
check((await sheet()).includes(MARKER) && (await sheet()).includes(`${LETTER_WORD} again.`), 'the CV did not fill the letter, or what was written was lost');
await page.keyboard.press('Escape');
const searchAfter = await page.evaluate((key) => JSON.stringify(JSON.parse(localStorage.getItem(key)).settings), 'jsa-web');
check(searchBefore === searchAfter, 'a CV read for a letter changed the search');
const keptLater = await page.evaluate(() => JSON.stringify(Object.assign({}, localStorage)));
for (const word of CV_WORDS) check(!keptLater.includes(word), `after a letter the device keeps "${word}"`);
nothingLeft();

// A CV written the way most English ones are (commas, levels in brackets) from outside Europe: every skill and
// language read, and the search starts from all the countries, ticked, rather than from an error on the button.
await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(ABROAD)});
await page.waitForSelector('#view-review:not([hidden])', {timeout: 90000});
check(await page.$eval('#country-all', (e) => e.checked), 'a CV from Austin, Texas, did not start from all countries');
const abroadSkills = await page.$$eval('#skill-list li:not(.none)', (els) => els.length);
check(abroadSkills === 4, `four skills expected from a list with commas, read ${abroadSkills}`);
const abroadLanguages = await page.$$eval('#language-list .name', (els) => els.map((e) => e.textContent));
check(abroadLanguages.length === 2, `two languages expected from "English (native), Spanish (B1)", read: ${abroadLanguages}`);
// Not remembering would lose the applications: said before it happens.
await page.uncheck('#remember');
check(await page.$eval('#remember-warn', (e) => !e.hidden && e.textContent) === en.remember_apps, 'unticking "Remember" does not say the applications go too');
await page.check('#remember');
check(await page.$eval('#remember-warn', (e) => e.hidden), 'the warning stayed after ticking "Remember" again');

// All of Europe: the map counts what the list holds, and a tap on a country, there or among the names, filters it.
await page.click('#review-form button[type=submit]');
await page.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
await page.waitForSelector('#places:not([hidden]) .land.live');
const placeCount = (code) => page.$eval(`#place-list [data-place="${code}"] b`, (e) => Number(e.textContent.replace(/\D/g, '')));
const listed = () => page.$eval('#shown', (e) => Number(e.textContent.split(' of ')[1].replace(/\D/g, '')));
const whole = await placeCount('');
check(whole > 0 && whole === await listed(), `the map counts ${whole} jobs, the list ${await listed()}`);
const parts = await page.$$eval('#place-list [data-place]:not([data-place=""]) b', (els) => els.map((e) => Number(e.textContent.replace(/\D/g, ''))));
check(parts.reduce((a, b) => a + b, 0) === whole, `the countries add up to ${parts.reduce((a, b) => a + b, 0)}, not ${whole}`);
await axe(page, 'results with the map, desktop');
// A route for every country with jobs but Italy, the heaviest to the one with the most, and beside each country in the
// list what a job like this is paid there next to Italy.
const settled = () => page.waitForFunction(() => !document.querySelector('.map-land.moving'));
await settled();
const abroadNow = await page.$eval('#map-land', (e) => Object.entries(JSON.parse(e.dataset.counts)).filter(([c]) => c !== 'IT' && c !== 'remote').sort((a, b) => b[1] - a[1]));
const lines = await page.$$eval('.route', (els) => els.map((e) => [e.dataset.code, Number(e.firstElementChild.getAttribute('stroke-width'))]));
check(lines.map(([c]) => c).sort().join() === abroadNow.map(([c]) => c).sort().join(), `routes to ${lines.map(([c]) => c)}, jobs in ${abroadNow.map(([c]) => c)}`);
check(lines.every(([, w]) => w <= lines.find(([c]) => c === abroadNow[0][0])[1]), `the heaviest route does not go to ${abroadNow[0][0]}`);
check(await page.$eval('.map-say', (e) => e.textContent).then((t) => t.startsWith(`${abroadNow.reduce((n, [, c]) => n + c, 0)} jobs in ${abroadNow.length} countries`)), `under the map: "${await page.textContent('.map-say')}"`);
const besideThem = await page.$$eval('#place-list [data-place] .place-pay', (els) => els.map((e) => e.firstChild.textContent));
check(besideThem.length > 0 && besideThem.every((t) => /^[+-]?\d+%$/.test(t) || t === en.place_unknown), `pay beside the countries reads ${besideThem.join(', ')}`);
const spot = await page.$eval('.land[data-code="ES"] path', (e) => {
  const box = e.getBoundingClientRect();
  return {x: box.left + box.width * 0.5, y: box.top + box.height * 0.45};
});
await page.mouse.click(spot.x, spot.y);
check(await page.$eval('#f-country', (e) => e.value) === 'ES', 'a click on Spain on the map did not filter the list');
check(await listed() === await placeCount('ES'), `Spain has ${await placeCount('ES')} jobs on the map and ${await listed()} in the list`);
check(await page.$$eval('#jobs .job .trip', (els) => els.every((e) => e.dataset.country === 'ES')), 'with Spain chosen, other countries are listed');
check(await page.$eval('.land.on', (e) => e.dataset.code) === 'ES', 'Spain is not marked on the map');
check(await page.$$eval('.flight .plane', (els) => els.length) === 1, 'no plane leaves for Spain');
await settled();
check(await page.$eval('.map-counts .on', (e) => e.dataset.code) === 'ES', 'the number of Spain does not stand out on the map');
// Its number on the map is as good as the country: pressed, it brings all of Europe back, and the plane is gone.
await page.click('.map-counts .on');
check(await listed() === whole && !(await page.$('.flight .plane')), 'a click on the number of Spain did not bring the whole list back');
await page.click('#place-list [data-place="ES"]');
await page.click('#place-list [data-place="ES"]');
check(await listed() === whole, 'Spain, pressed again, did not bring the whole list back');
// Beside each choice of a filter, the jobs it would leave: chosen, the list has that many, also with another filter on.
const choices = (sel) => page.$$eval(`${sel} option`, (els) => els.slice(1).map((e) => [e.value, Number((/\((\d+)\)$/.exec(e.textContent) || [])[1])]));
let tried = 0;
for (const also of ['', 'stated']) {
  if (also) await page.selectOption('#f-pay', also);
  const start = await listed();
  for (const sel of ['#f-country', '#f-pay', '#f-lang', '#f-mode']) {
    const [was, options] = [await page.inputValue(sel), await choices(sel)];
    check(options.length > 0 && options.every(([, n]) => n > 0 && n <= whole), `${sel} offers ${JSON.stringify(options)}`);
    for (const [value, n] of options.slice(0, 4)) {
      await page.selectOption(sel, value);
      check(await listed() === n, `${sel} promised ${n} jobs for "${value}" and the list has ${await listed()}`);
      tried += 1;
    }
    await page.selectOption(sel, was);
    check(await listed() === start, `${sel}, put back, did not bring the list back`);
  }
}
check(tried > 12, `only ${tried} choices of the filters were tried`);
check(await page.$eval('#f-pay', (e) => e.classList.contains('on')) && await page.$$eval('#jobs .job', (els) => els.every((e) => !e.querySelector('.pay.none'))),
  'with "pay stated" chosen, a job without it is listed, or the filter does not show as on');
await axe(page, 'results with a filter on, desktop');
await page.click('#f-clear');
check(await listed() === whole && !(await page.isVisible('#f-clear')), 'Clear did not bring the whole list back');
// Filters kept by a version that had two controls for the pay still hold; what is not a filter is left out.
await page.evaluate((key) => {
  const data = JSON.parse(localStorage.getItem(key));
  data.filters = {level: 'review', country: 7, mode: '', occ: '', minPay: '30000', search: '', pay: true, saved: false, fresh: true, gap: 'lang:fr', other: 'x', sort: 'pay'};
  localStorage.setItem(key, JSON.stringify(data));
}, 'jsa-web');
await page.reload();
await page.waitForSelector('#jobs li', {timeout: 120000});
await page.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
check((await Promise.all(['#f-pay', '#f-country', '#f-sort'].map((s) => page.inputValue(s)))).join() === '30000,,pay' && !(await page.isVisible('#gap-on')),
  'filters kept by an older version are not read as they were');
check(!('other' in (await page.evaluate((key) => JSON.parse(localStorage.getItem(key)).filters, 'jsa-web'))), 'what is not a filter is kept among them');
await page.click('#f-clear');
await page.selectOption('#f-sort', 'score');

// ------------------------------------------------------------------ two or three jobs side by side
// The five best paid first: their cards say what the comparison has to say too. With one there is a place for another; a
// fourth asks which one leaves; a job opened from there closes back onto it.
{
  await page.selectOption('#f-pay', 'stated');
  await page.selectOption('#f-sort', 'pay');
  const cards = await page.$$eval('#jobs .job', (els) => els.slice(0, 5).map((e) => ({id: e.querySelector('.open').dataset.id, title: e.querySelector('.open').textContent,
    pay: e.querySelector('.pay strong').textContent, like: (e.querySelector('.like') || {textContent: ''}).textContent, code: e.querySelector('.trip').dataset.country})));
  const mark = (id) => `#jobs .job:has(.open[data-id="${id}"]) .marks .save-mark:nth-child(2)`;
  const heads = () => page.$$eval('#compare .c-title', (els) => els.map((e) => e.textContent));
  const cells = (label) => page.$$eval('#compare .c-line', (els, wanted) => {
    const line = els.find((e) => e.querySelector('.c-what').textContent === wanted);
    return line ? [...line.querySelectorAll('.c-cell')].map((c) => c.textContent) : [];
  }, label);
  check(!(await page.isVisible('#dock-compare')), 'the comparison is on the bar before a job is in it');
  await page.click(mark(cards[0].id));
  check(await page.getAttribute(mark(cards[0].id), 'aria-pressed') === 'true' && await page.evaluate(() => document.activeElement.matches('.marks .save-mark[aria-pressed="true"]')),
    'a job put in the comparison is not marked on its card, or the keyboard lost its place');
  check(await page.textContent('#dock-compare-n') === '1' && !(await page.isVisible('#dock-export')), 'the bar does not count the job to compare');
  await page.click('#dock-compare');
  await page.waitForSelector('#compare[open]');
  check((await heads()).length === 1 && await page.isVisible('#compare .c-slot'), 'one job alone does not say that it takes another');
  await axe(page, 'the comparison with one job, desktop');
  await page.click('#compare .c-slot .btn');
  await page.waitForSelector('#compare', {state: 'hidden'});
  for (const c of cards.slice(1, 3)) await page.click(mark(c.id));
  await page.click('#dock-compare');
  await page.waitForSelector('#compare[open] .c-table.n3');
  check((await heads()).join('|') === cards.slice(0, 3).map((c) => c.title).join('|'), `side by side stand ${(await heads()).join(', ')}`);
  const [pays, nets, italy, prices] = [await cells(en.f_paid), await cells(en.c_net), await cells(en.worth_h), await cells(en.c_prices)];
  check(pays.length === 3 && pays.every((p, i) => p.startsWith(cards[i].pay)), `the pay of the cards is ${cards.slice(0, 3).map((c) => c.pay)}, of the comparison ${pays}`);
  check(nets.length === 3 && nets.every((n) => /\d.*\d/.test(n)), `the net pay reads ${nets.join(' | ')}`);
  check(italy.length === 3 && italy.every((w, i) => cards[i].code === 'IT' || cards[i].like.includes(w.match(/^[^a-zA-Z]+/)[0].trim())), `worth in Italy ${italy.join(' | ')}, on the cards ${cards.slice(0, 3).map((c) => c.like).join(' | ')}`);
  check(prices.length === 3 && prices.every((p, i) => (cards[i].code === 'IT') === !/%/.test(p)), `the cost of living reads ${prices.join(' | ')} in ${cards.slice(0, 3).map((c) => c.code)}`);
  check(await page.$$eval('#compare .c-best', (els) => els.length) <= 1, 'more than one job is called the best paid');
  await axe(page, 'the comparison, desktop');
  await page.locator('#compare .c-title').nth(1).click();
  await page.waitForSelector('#detail[open]');
  check(await page.textContent('#d-title') === cards[1].title && !(await page.isVisible('#d-turns')), 'a job opened from the comparison is another, or offers to walk the list');
  await page.goBack();
  await page.waitForSelector('#compare[open] .c-table.n3');
  check(!(await page.isVisible('#detail')), 'back from a job of the comparison did not close it');
  await page.keyboard.press('Escape');
  await page.waitForSelector('#compare', {state: 'hidden'});
  await page.click(mark(cards[3].id));
  await page.waitForSelector('#compare[open] .c-next');
  check((await heads()).length === 3 && (await page.textContent('.c-next')).includes(cards[3].title), 'a fourth job does not ask which one leaves');
  await page.locator('#compare .c-drop').first().click();
  await page.waitForFunction((title) => [...document.querySelectorAll('#compare .c-title')].pop().textContent === title && !document.querySelector('#compare .c-next'), cards[3].title);
  check((await heads()).join('|') === cards.slice(1, 4).map((c) => c.title).join('|'), `the fourth in, the comparison holds ${(await heads()).join(', ')}`);
  while (await page.isVisible('#compare .c-drop')) {
    const left = (await heads()).length;
    await page.locator('#compare .c-drop').first().click();
    await page.waitForFunction((n) => !document.querySelector('#compare').open || document.querySelectorAll('#compare .c-title').length < n, left);
  }
  check(!(await page.isVisible('#compare')) && !(await page.isVisible('#dock-compare')) && await page.isVisible('#dock-export'), 'the last job out, the comparison stays');
  // The list is told when the comparison has closed, an event of its own.
  await page.waitForFunction(() => !document.querySelector('#jobs .marks .save-mark:nth-child(2)[aria-pressed="true"]'), null, {timeout: 3000})
    .catch(() => problems.push('a card still says it is being compared'));
  await page.click('#f-clear');
  await page.selectOption('#f-sort', 'score');
}

// ------------------------------------------------------------------ a job sent to somebody, and as they get it
// An image with the posting's words alone, and a link that opens the posting, before any engine, for who has never been here.
{
  const job = await page.$eval('#jobs .job:has(.like) .open', (e) => ({id: e.dataset.id, title: e.textContent}));
  await page.click(`#jobs .open[data-id="${job.id}"]`);
  await page.waitForSelector('#detail[open]');
  await page.click('#d-send');
  await page.waitForSelector('#send[open]');
  await page.click('#send-copy');
  await page.waitForFunction((said) => document.querySelector('#send-said').textContent === said, en.send_copied);
  job.link = await page.evaluate(() => window.navigator.clipboard.readText());
  await axe(page, 'a job to send, desktop');
  const [file] = await Promise.all([page.waitForEvent('download'), page.click('#send-save')]);
  const png = await readFile(await file.path());
  check(/^abroadway-[a-z0-9-]+\.png$/.test(file.suggestedFilename()), `the ticket is called ${file.suggestedFilename()}`);
  check(png.readUInt32BE(16) === 1080 && png.readUInt32BE(20) === 1350 && png.length > 40000, `the ticket is ${png.readUInt32BE(16)} by ${png.readUInt32BE(20)}, ${png.length} bytes`);
  const label = await page.getAttribute('#send-card', 'aria-label');
  check(label.startsWith(job.title) && label.includes(await page.$eval('#d-body .strip', (e) => e.textContent.match(/€[\d,–€]+/)[0])), `who cannot see the ticket hears "${label}"`);
  const facts = new URL(job.link.replace('#', '?')).searchParams;
  check([...facts.keys()].join() === 'offer,in,job' && facts.get('offer') === job.id && facts.get('job') === job.title && job.link.startsWith(`${ORIGIN}/app/#`),
    `the link of a job sent is ${job.link}`);
  // Back closes the ticket and leaves the job; forward does not bring back what was closed.
  await page.goBack();
  await page.waitForSelector('#send', {state: 'hidden'});
  check(await page.isVisible('#detail'), 'back from the ticket closed the job too');
  await page.goForward();
  await page.waitForFunction(() => (window.history.state || {}).open === 'detail');
  check(!(await page.isVisible('#send')) && await page.isVisible('#detail'), 'forward brought back a ticket that was closed');
  await page.keyboard.press('Escape');
  await page.waitForSelector('#detail', {state: 'hidden'});
  await page.waitForFunction(() => !(window.history.state || {}).open);

  const context = await newContext({...devices['iPhone 13'], locale: 'it-IT', reducedMotion: 'reduce'});
  const asked = watch(context);
  const phone = await context.newPage();
  phone.on('pageerror', (e) => errors.push(String(e)));
  await phone.addInitScript(() => {
    window.navigator.canShare = () => true;
    window.navigator.share = async (what) => { window.shared = {text: what.text, files: what.files.map((f) => `${f.type} ${f.size > 40000}`)}; };
  });
  // The first is remote in all of Europe: it belongs to no country, and neither does its link.
  const {id, title} = JSON.parse(gunzipSync(await readFile(join(SITE, 'app/feed/jobs-remote.json.gz')))).jobs[0];
  for (const one of [{id, title, link: `${ORIGIN}/app/#offer=${id}`}, job]) {
    await phone.goto('about:blank');
    asked.length = 0;
    await phone.goto(one.link);
    await phone.waitForSelector('#detail[open] .description');
    check(await phone.textContent('#d-title') === one.title && !(await phone.isVisible('#d-body .score')), 'the job received is another, or has a score nobody worked out');
    check(!asked.some((r) => /worker\.js|pyodide|engine/.test(r.url)) && asked.filter((r) => /feed\/jobs-/.test(r.url)).length === 1, 'a job received takes the engine, or more than its own list');
    check(!asked.some((r) => (r.url + r.body).includes(one.id)), 'the site is told which job was sent');
    // Sent on, from a phone: the ticket goes to another app, with the same link.
    await phone.click('#d-send');
    const [sheet, screen] = await phone.$eval('#send', (d) => [d.getBoundingClientRect().width, document.documentElement.clientWidth]);
    check(sheet === screen, `on a phone the ticket's sheet is ${sheet}px wide on a screen of ${screen}`);
    await phone.click('#send-share:not([hidden])');
    const shared = await phone.evaluate(() => window.shared);
    check(shared.files.join() === 'image/png true' && shared.text.startsWith(one.title), `another app gets ${JSON.stringify(shared)}`);
    check(shared.text.includes(`#offer=${one.id}&`) && shared.text.includes('&in=') === (one === job), `a job sent on has the link ${shared.text.split('\n').pop()}`);
    if (one === job) await axe(phone, 'a job to send, phone');
    await phone.click('#send-x');
    await phone.waitForSelector('#send', {state: 'hidden'});
  }
  check(await phone.evaluate(() => document.querySelector('#detail').scrollWidth <= document.querySelector('#detail').clientWidth), 'a job received scrolls sideways');
  await axe(phone, 'a job received, phone');
  await phone.click('#d-close');
  await phone.waitForFunction(() => !window.location.hash);
  check(await phone.isVisible('#view-start'), 'a job received, closed, does not leave the first screen');
  // No longer open: said, with the same job and country ready to be searched.
  await phone.goto(job.link.replace(job.id, 'gone'));
  await phone.waitForSelector('#offer-note:not([hidden])');
  check(await phone.inputValue('#title-input') === job.title && await phone.inputValue('#title-where') === facts.get('in'), 'a job no longer open does not leave its name and its country to search');
  await axe(phone, 'a job no longer open, phone');
  // And from one received to the others like it.
  await phone.goto(job.link);
  await phone.waitForSelector('#detail[open] .d-like');
  await phone.click('.d-like');
  await phone.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 120000});
  const places = await phone.$$eval('#jobs .trip', (els) => [...new Set(els.map((e) => e.dataset.country))]);
  check(places.every((c) => c === facts.get('in') || c === 'remote'), `the jobs like one in ${facts.get('in')} are in ${places}`);
  await context.close();
}

// Erasing asks once more when applications would go, then leaves nothing; a copy brings them back, a wrong file nothing.
await page.click('#forget');
check((await page.$eval('#forget-warn', (e) => e.textContent)) === en.forget_apps_one && (await stored()) !== null, 'the first tap did not warn, or already erased');
await page.click('#forget');
await page.waitForSelector('#view-start:not([hidden])');
check((await stored()) === null && await badge() === '', 'something was left on the device after erasing');
await page.click('#nav-apps');
await page.setInputFiles('#apps-file', {name: 'x.json', mimeType: 'application/json', buffer: Buffer.from('{"app": "other"}')});
await page.waitForFunction((text) => document.querySelector('#alert').textContent === text, en.apps_bad_copy);
const [first] = Object.keys(copied.apps);
copied.apps.bad = {title: 'No link', company: 'X', url: 'javascript:alert(1)', steps: [{s: 'sent', d: '2026-12-01'}]};
copied.apps.empty = {title: 'No stage', steps: []};
await page.setInputFiles('#apps-file', {name: 'copy.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(copied))});
await page.waitForSelector('.app-row');
check(await sums() === '1 1 0 1 0 0', `restored from the copy, the board says "${await sums()}"`);
check((await stored()).apps[first].steps.length === 2 && (await stored()).apps[first].note === NOTE, 'the copy lost the steps or the notes of an application');
check(await page.$$eval('.app-row a', (els) => els.every((e) => /^https?:/.test(e.href))), 'a copy put a link that is not a web address');
nothingLeft();
check(errors.length === 0, `errors in the page: ${errors.slice(0, 3).join(' | ')}`);
await desktop.close();

// ------------------------------------------------------------------ before any CV: the board
const digits = (text) => Number(text.replace(/\D/g, ''));
const onBoard = (page, job) => page.$eval(`#board-rows [data-job="${job}"] .dep-n`, (e) => e.textContent).then(digits);
const counted = (page) => page.$eval('#shown', (e) => e.textContent.split(' of ')[1]).then(digits);
{
  const context = await newContext({locale: 'en-GB', viewport: {width: 1280, height: 900}});
  const seen = watch(context);
  const first = await context.newPage();
  await first.goto(`${ORIGIN}/app/`);
  await atRest(first);
  const rows = () => first.$$eval('#board-rows .dep', (els) => els.map((e) => e.dataset.job));
  const turn = await rows();
  check(turn.length === 6 && new Set(turn).size === 6, `the board shows ${turn.length} jobs`);
  check(!seen.some((r) => /jobs-[A-Za-z]+\.json\.gz$/.test(r.url)), 'the board made the page fetch a whole country');
  await axe(first, 'start with the board, desktop');
  // Whoever only looks downloads the page and the board: the engine, some seven megabytes, waits for a first sign of use.
  const engine = () => seen.some((r) => /\/app\/(worker\.js|engine\.zip|pyodide\/|esco\/)/.test(r.url));
  await first.click('#board-more');
  const next = await rows();
  check(next.length === 6 && next.slice(0, 3).every((job) => !turn.includes(job)), `"More jobs" went from ${turn.join()} to ${next.join()}`);
  check((await first.$eval('#board-line', (e) => e.textContent)) !== '', 'the date of the feed waits for the engine');
  check(!engine(), 'the engine was downloaded for someone who only looked at the board');
  await first.focus('#title-input');
  await first.waitForFunction(() => document.querySelector('#status').textContent !== '', null, {timeout: 5000});
  check(engine(), 'a first touch on the title field did not start the engine');
  // A tap searches: as many jobs as the board said, wherever the search before had looked.
  await first.waitForFunction(() => document.querySelector('#title-where option[value="DE"]'));
  await first.selectOption('#title-where', 'DE');
  const said = await onBoard(first, next[0]);
  await first.click(`#board-rows [data-job="${next[0]}"]`);
  await answered(first);
  check(await first.isHidden('#view-review'), 'a tap on the board stopped at the review');
  await first.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
  check(await counted(first) === said, `the board says ${said} for ${next[0]}, the list has ${await counted(first)}`);
  // A file let go anywhere on the first screen is read, and the button says so while it is over the page.
  await first.goBack();
  await first.waitForSelector('#board-rows .dep');
  const file = await first.evaluateHandle(() => {
    const held = new window.DataTransfer();
    held.items.add(new window.File(['Alex Rivera'], 'cv.txt', {type: 'text/plain'}));
    return held;
  });
  const drag = (type) => first.dispatchEvent('#board', type, {dataTransfer: file});
  await drag('dragover');
  check(await first.isVisible('.drop-here') && await first.isHidden('.drop-pick'), 'with a file over the page, the button does not say to let it go');
  await drag('drop');
  check(await first.isHidden('.drop-here'), 'with the file let go, the button still waits for it');
  await first.waitForSelector('#alert:not([hidden])', {timeout: 30000});
  check(await first.$eval('#alert', (e) => e.textContent.startsWith(window.JSA_I18N.en.cv_short)), 'a file dropped beside the button was not read');
  await context.close();
}

// A job typed goes straight to its jobs when it is the name of one; else the review asks which was meant. What it was read as.
async function answered(page) {
  await page.waitForFunction(() => !document.querySelector('#view-review').hidden || (!document.querySelector('#view-results').hidden && !document.querySelector('#s-job').disabled), null, {timeout: 90000});
  return page.evaluate(() => (document.querySelector('#view-review').hidden ? [document.querySelector('#h-results').textContent] : [...document.querySelectorAll('#occ-list .name')].map((e) => e.textContent)));
}
const found = (page) => page.waitForSelector('#view-results:not([hidden]) #jobs[aria-busy="false"] > .job', {timeout: 120000});

// ------------------------------------------------------------------ a job typed in another language than the page's
{
  const context = await newContext({locale: 'en-GB', viewport: {width: 1280, height: 900}});
  const page = await context.newPage();
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  await context.addInitScript(() => window.localStorage.clear());     // each title is a first visit
  const typed = async (title) => {
    await page.goto(`${ORIGIN}/app/`);
    await page.fill('#title-input', title);
    await page.click('#title-form button[type=submit]');
    return answered(page);
  };
  for (const title of ['Infermiere', 'Krankenschwester']) {
    const found = await typed(title);
    check(found[0] === title, `"${title}" on the English page is read as "${found.join(', ')}"`);
  }
  // All of Europe is the search the English page starts with: it has to know the jobs in every country's language.
  const names = new Set();
  context.on('request', (r) => { const m = /labels-(\w+)\.json/.exec(r.url()); if (m) names.add(m[1]); });
  await typed('Nurse');
  await page.waitForSelector('#jobs[aria-busy="false"] > li', {timeout: 120000});
  check(['de', 'fr', 'it', 'es', 'pl'].every((l) => names.has(l)), `all of Europe is searched knowing only these languages: ${[...names].join(', ')}`);
  check((await typed('infermeire zzz')).length === 0 && /infermeire zzz/.test(await page.$eval('#read', (e) => e.textContent)),
    'a word that names no job leaves the review without a word of it');
  await axe(page, 'a job nobody knows, desktop');
  await page.fill('#occ-search', 'idraulico');
  await page.click('#occ-find');
  await page.waitForSelector('#occ-found button', {timeout: 60000});
  check(/^\+ Idraulico \(/.test(await page.$eval('#occ-found button', (e) => e.textContent)), 'a job added in Italian on the English page is not found');
  await page.goto(`${ORIGIN}/app/?lang=it`);
  await page.fill('#title-input', 'infermeire');
  await page.click('#title-form button[type=submit]');
  await page.waitForSelector('#occ-found button', {timeout: 90000});
  await page.click('#review-form button[type=submit]');
  check(await page.isVisible('#occ-error'), 'a search with no job chosen does not say what is missing');
  await page.click('#occ-found button');
  check((await page.$$eval('#occ-list input:checked + label .name', (els) => els.map((e) => e.textContent))).join() === 'Infermiere generalista',
    'a misspelt job does not lead to the right one');
  check(!await page.isVisible('#occ-error'), 'the page still asks for a job after one was picked');
  check(await page.evaluate(() => document.activeElement.matches('#occ-list input:checked')), 'picking a job loses the keyboard\'s place');
  check(!wrong.length, `errors while looking a job up: ${wrong.join(' | ')}`);
  await context.close();
}

// ------------------------------------------------------------------ a job typed, straight to its jobs; back is a step back
{
  const context = await newContext({...devices['iPhone 13'], locale: 'it-IT'});
  const page = await context.newPage();
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  await page.goto(`${ORIGIN}/app/`);
  check(await page.$eval('#title-where', (e) => e.value) === 'abroad', 'the Italian page does not start from abroad');
  await page.fill('#title-input', 'Recruiter');
  await page.click('#title-form button[type=submit]');
  check(await page.isVisible('#view-results') && await page.isVisible('#ghosts'), 'a job typed does not show the board at once');
  await axe(page, 'the wait for the jobs, phone');
  await found(page);
  const read = async (selector) => (await page.textContent(selector)).trim();
  const chips = () => page.$$eval('#search-line li', (els) => els.map((e) => e.textContent));
  check(await read('#h-results') === 'Recruiter' && (await chips())[0] === 'Tutta Europa tranne l’Italia', `"Recruiter" leads to "${await read('#h-results')}" in ${(await chips())[0]}`);
  check((await chips()).every((c) => c && !/null|undefined/.test(c)), `the search is said as ${(await chips()).join(' | ')}`);
  const many = await page.$$eval('#jobs .open', (els) => els.length);
  // What the device keeps is said here, to who has not seen the box, and undone here.
  const store = () => page.evaluate(() => JSON.parse(window.localStorage.getItem('jsa-web')));
  check(await page.isVisible('#kept') && (await store()).settings.occupations.length === 1, 'the search is not kept, or not said to be');
  await page.click('#kept-btn');
  check(!(await store()).settings && (await store()).remember === false, `told not to keep the search, the device keeps ${JSON.stringify(await store())}`);
  await page.reload();
  check(!(await page.isVisible('#view-results')), 'a search not kept comes back');
  await page.fill('#title-input', 'Recruiter');
  await page.click('#title-form button[type=submit]');
  await found(page);
  check(!(await store()).settings, 'a "do not save it" was forgotten at the next visit');
  await page.click('#kept-btn');
  check(Boolean((await store()).settings), 'the search is not kept when asked to be');
  // Back: the job closes, the filters close, then the first screen; forward, the list again.
  await page.locator('#jobs .open').first().click();
  await page.waitForSelector('#detail[open]');
  await page.goBack();
  await page.waitForFunction(() => !document.querySelector('#detail').open);
  check(await page.isVisible('#view-results'), 'back from a job left the list');
  await page.click('#dock-filters');
  await page.waitForSelector('#filter-sheet[open]');
  await page.goBack();
  check(await page.waitForFunction(() => !document.querySelector('#filter-sheet').open && document.querySelector('#filters').contains(document.querySelector('#filter-form')), null, {timeout: 5000}).then(() => true, () => false),
    'back from the filters left them open, or lost them');
  // A job closed by its own button leaves no step that does nothing.
  await page.locator('#jobs .open').first().click();
  await page.waitForSelector('#detail[open]');
  await page.click('#d-close');
  await page.goBack();
  await page.waitForSelector('#view-start:not([hidden])');
  await page.goForward();
  await page.waitForSelector('#view-results:not([hidden])');
  check(await page.$$eval('#jobs .open', (els) => els.length) === many, 'forward to the list lost its jobs');
  // What was not said is asked for with a "+": the years, then a CV, and the search stays the one typed.
  await page.locator('#search-line button', {hasText: 'Anni di esperienza'}).click();
  check(await page.evaluate(() => document.activeElement.id === 'years' && document.activeElement.value === ''), 'the years are not asked for, or come with a number nobody said');
  await page.fill('#years', '5');
  await page.click('#review-go');
  await found(page);
  check((await chips())[1] === '5 anni di esperienza', `five years are said as "${(await chips())[1]}"`);
  await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from('Anna')});
  await page.waitForSelector('#alert:not([hidden])', {timeout: 90000});
  check(!/qui sotto/.test(await read('#alert')), `over the results, a CV refused sends to a field that is not there: "${await read('#alert')}"`);
  await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(CV)});
  await page.waitForSelector('#view-review:not([hidden])', {timeout: 90000});
  const after = await page.evaluate(() => ({jobs: [...document.querySelectorAll('#occ-list input:checked + label .name')].map((e) => e.textContent).join(), abroad: document.querySelector('#country-abroad').checked}));
  check(after.jobs === 'Recruiter' && after.abroad, `a CV added to a search changed it: ${JSON.stringify(after)}`);
  // One country, chosen beside the job.
  await page.goto(`${ORIGIN}/app/?lang=it`);
  await page.evaluate(() => window.localStorage.clear());
  await page.reload();
  await page.waitForFunction(() => document.querySelector('#title-where option[value="DE"]'));
  await page.selectOption('#title-where', 'DE');
  await page.fill('#title-input', 'Recruiter');
  await page.keyboard.press('Enter');
  await found(page);
  check((await chips())[0] === 'Germania', `Germany chosen beside the job, the search is in "${(await chips())[0]}"`);
  // A job few there look for, and one nobody does: the page says where it looked, and the same search goes to all of
  // Europe in one press.
  for (const [title, none] of [['Infermiere', false], ['Cuoco', true]]) {
    await page.goto(`${ORIGIN}/app/?lang=it`);
    await page.evaluate(() => window.localStorage.clear());
    await page.reload();
    await page.waitForFunction(() => document.querySelector('#title-where option[value="DE"]'));
    await page.selectOption('#title-where', 'DE');
    await page.fill('#title-input', title);
    await page.keyboard.press('Enter');
    await page.waitForSelector('#no-results:not([hidden])', {timeout: 90000});
    const here = await page.$$eval('#jobs .open', (els) => els.length);
    check((here === 0) === none && (await read('#no-results-text')).startsWith('Germania: ') && await read('#no-results-btn') === 'Cerca in tutta Europa'
      && await page.isVisible('#no-results-other') === none, `${title}, ${here} in Germany, and the page says: "${await read('#no-results')}"`);
    check(await page.isVisible('#filters') !== none && await page.isVisible('#dock') !== none, `${title}, ${here} in Germany: the filters are ${none ? 'offered on nothing' : 'gone'}`);
    await page.click('#no-results-btn');
    check(await page.evaluate(() => document.activeElement.id) === 'h-results', 'the button gone, the focus went with it');
    await page.waitForFunction(() => document.querySelector('#jobs').getAttribute('aria-busy') === 'false', null, {timeout: 90000});
    check((await chips())[0] === 'Tutta Europa tranne l’Italia' && (await read('#h-results')) === title, `widened, the search is "${await read('#h-results')}" in "${(await chips())[0]}"`);
    check(none || await page.$$eval('#jobs .open', (els) => els.length) > here, `${title}: all of Europe holds no more than Germany`);
    check(!(await page.isVisible('#no-results')) || await read('#no-results-btn') !== 'Cerca in tutta Europa', 'everywhere searched, the page offers to search everywhere');
  }
  check(!wrong.length, `errors from a job typed to its jobs: ${wrong.join(' | ')}`);
  await context.close();
}

// ------------------------------------------------------------------ the engine does not come: said, and nothing hangs
{
  const context = await newContext({locale: 'it-IT', viewport: {width: 1280, height: 900}});
  await context.route(/\/app\/engine\.zip/, (route) => route.abort());
  const page = await context.newPage();
  await page.goto(`${ORIGIN}/app/`);
  await page.fill('#title-input', 'Recruiter');
  await page.click('#title-form button[type=submit]');
  await page.waitForSelector('#alert:not([hidden])', {timeout: 90000});
  check(await page.isVisible('#view-start') && await page.$eval('#title-input', (e) => e.value) === 'Recruiter', 'without its engine the page is left on a board that never fills');
  await context.close();
}

// ------------------------------------------------------------------ many countries: the first few, the rest on asking
{
  const context = await newContext({...devices['iPhone 13'], locale: 'it-IT'});
  const more = ['AT', 'BE', 'BG', 'CH', 'CY', 'CZ', 'DK', 'EE', 'FI', 'GR'];
  await context.route(/\/feed\/index\.json/, async (route) => {
    const response = await route.fetch();
    const feed = await response.json();
    more.forEach((code, i) => { feed.countries[code] = {...feed.countries.DE, jobs: 9000 + i}; });
    await route.fulfill({response, json: feed});
  });
  // A busy host refuses every file of the engine and of the feed the first time: each is asked again, unseen.
  const refused = new Set();
  await context.route(/\/app\/(?:build\.json|engine\.zip|esco\/|feed\/(?!index))/, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (refused.has(path)) return route.continue();
    refused.add(path);
    return route.fulfill({status: 503, body: 'busy'});
  });
  const many = await context.newPage();
  await many.goto(`${ORIGIN}/app/`);
  await many.fill('#title-input', 'Recruiter');
  await many.click('#title-form button[type=submit]');
  await answered(many);
  await many.click('#s-job');
  const named = await many.$eval('#occ-list li', (e) => [e.querySelector('.name').textContent, (e.querySelector('.why') || {}).textContent || '']);
  check(named[0] === 'Recruiter' && /^(nella classificazione europea|in the European classification): /.test(named[1]) && !/CV/.test(named[1]), `a typed "Recruiter" is offered as "${named.join('" with "')}"`);
  const spoken = await many.$$eval('#h-review, #read, #occupations, #skills', (els) => els.map((e) => e.innerText).join('\n'));
  check(!/\bCV\b/.test(spoken), `the review speaks of a CV to who typed a job: "${(spoken.match(/.*\bCV\b.*/) || [])[0]}"`);
  const codes = () => many.$$eval('#country-list input[value]:not([id])', (els) => els.map((e) => e.value));
  check((await codes()).length === 6 && (await codes()).every((c) => more.includes(c)), `the review starts from ${await codes()}, not from the six countries with most jobs`);
  await many.click('#country-more');
  check((await codes()).length === 16, `asked for all, the review shows ${(await codes()).length} countries of 16`);
  await many.check('#country-list input[value="ES"]');
  await many.click('#country-more');
  check((await codes()).length === 7 && await many.isChecked('#country-list input[value="ES"]'), 'folding the countries hid the one just chosen');
  check(await many.evaluate(() => document.activeElement.id) === 'country-more', 'folding the countries lost the focus');
  await many.click('#country-more');
  await many.check('#country-list input[value="IT"]');
  await many.click('#review-form button[type=submit]');
  await many.waitForSelector('#jobs[aria-busy="false"] li', {timeout: 90000});
  check([...refused].some((p) => p.includes('/feed/jobs-')) && refused.size > 4, `the busy host was asked for ${[...refused]} only`);
  check(!await many.isVisible('#alert'), `a file refused once was not asked again: ${await many.textContent('#alert')}`);
  await context.close();
}

// ------------------------------------------------------------------ by a job title, light and dark
// No CV this time: a title, then the results. On an Italian phone in both themes, and on a desktop in the dark.
async function byTitle(options, where) {
  const context = await newContext({...options, locale: 'it-IT'});
  const mobile = await context.newPage();
  const seen = [];
  mobile.on('pageerror', (e) => seen.push(String(e)));
  await mobile.goto(`${ORIGIN}/app/`);
  check(await mobile.evaluate(() => document.documentElement.lang) === 'it', 'an Italian browser did not get the Italian page');
  const sideways = async (view) => {
    const wide = await mobile.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(wide <= 1, `the page scrolls sideways (${view}, ${where}): ${wide}px`);
  };
  const phone = /^phone/.test(where);
  await atRest(mobile);
  await sideways('start');
  await axe(mobile, `start, ${where}`);
  if (phone) check(await mobile.$$eval('#board-rows .dep', (els) => els.length) === 4, `the board has too many rows for a phone (${where})`);
  if (where === 'phone') {
    await mobile.setInputFiles('#cv', {name: 'cv.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF')});
    await mobile.waitForSelector('#alert:not([hidden])', {timeout: 90000});
    check(await mobile.$eval('#alert', (e) => e.textContent === `${window.JSA_I18N.it.cv_pdf} ${window.JSA_I18N.it.cv_or_title}`),
      `a PDF with no text was refused with "${await mobile.$eval('#alert', (e) => e.textContent)}"`);
  }
  await mobile.fill('#title-input', 'Recruiter');
  await mobile.click('#title-form button[type=submit]');
  await answered(mobile);
  await mobile.click('#s-job');
  await sideways('review');
  await axe(mobile, `review, ${where}`);
  // On a phone the button that goes on is in sight from the top of the page, and fields never make Safari zoom.
  const inSight = (selector) => mobile.$eval(selector, (e) => { const r = e.getBoundingClientRect(); return r.height > 0 && r.top >= 0 && r.bottom <= window.innerHeight; });
  if (phone) {
    check(await inSight('#review-go'), `the button to the jobs is out of sight at the top of the review (${where})`);
    const zooms = await mobile.$$eval('input:not([type=checkbox]):not([type=file]),select,textarea', (els) => els.filter((e) => parseFloat(window.getComputedStyle(e).fontSize) < 16).map((e) => e.id || e.className));
    check(zooms.length === 0, `Safari would zoom the page on ${zooms.join(', ')} (${where})`);
  }
  check(await mobile.isChecked('#country-abroad'), `a job title typed in Italian does not start from the rest of Europe (${where})`);
  await mobile.check('#country-list input[value="IT"]');
  await mobile.check('#country-list input[value="DE"]');
  await mobile.click('#review-form button[type=submit]');
  await mobile.waitForSelector('#jobs li', {timeout: 120000});
  await mobile.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
  await sideways('results');
  await axe(mobile, `results, ${where}`);
  check(!(await mobile.$eval('#view-results', (e) => e.classList.contains('waiting'))), `the results still wait with a list on the page (${where})`);
  if (phone) {
    check(await mobile.$eval('#jobs li', (e) => e.getBoundingClientRect().top) < 560, `the first job is far down the phone (${where})`);
    // The filters are a sheet: it says how many jobs are left, keeps what was chosen and gives the focus back.
    await mobile.click('#dock-filters');
    await mobile.waitForSelector('#filter-sheet[open] #f-sort');
    await axe(mobile, `filters, ${where}`);
    const all = await mobile.textContent('#f-sheet-go');
    await mobile.selectOption('#f-country', 'DE');
    const some = await mobile.textContent('#f-sheet-go');
    check(all !== some && /\d/.test(some), `the filters say "${some}" after a country was chosen, "${all}" before (${where})`);
    // The browser says that a sheet closed a moment after hiding it: only then does the page put things back.
    const putBack = () => mobile.waitForFunction(() => !document.querySelector('#filter-sheet').open && document.activeElement.id === 'dock-filters'
      && document.querySelector('#filters').contains(document.querySelector('#filter-form')), null, {timeout: 5000}).then(() => true, () => false);
    await mobile.click('#f-sheet-go');
    check(await putBack(), `closing the filters lost the focus or the form (${where})`);
    check(await mobile.$eval('#dock-filters-n', (e) => !e.hidden && e.textContent.startsWith('1')), `the bar does not show one filter on (${where})`);
    await mobile.click('#dock-filters');
    await mobile.click('#f-sheet-reset');
    check(await mobile.textContent('#f-sheet-go') === all, `clearing the filters did not bring the jobs back (${where})`);
    await mobile.keyboard.press('Escape');
    check(await putBack(), `Escape on the filters lost the focus or the form (${where})`);
    await mobile.evaluate(() => window.scrollTo(0, 0));
  }
  if (await mobile.isVisible('#map-toggle')) {
    check(!(await mobile.isVisible('#map-land')), `the map pushes the list down before it is asked for (${where})`);
    await mobile.click('#map-toggle');
  }
  check(await mobile.isVisible('.land[data-code="DE"].live'), `the map does not show Germany (${where})`);
  // The numbers are laid once the map has its size, on the next frame.
  await mobile.waitForFunction(() => document.querySelectorAll('.map-counts span').length === 2, null, {timeout: 3000})
    .catch(() => problems.push(`the map does not carry the two countries' counts (${where})`));
  await sideways('results with the map');
  // A country chosen on the map brings its moving guide.
  await mobile.click('#place-list [data-place="DE"]');
  const guideTo = (sel) => mobile.$eval(`${sel} a`, (e) => new URL(e.href).pathname);
  check(await guideTo('#place-guide') === '/paesi/germania.html', `Germany chosen, no guide to moving there (${where})`);
  // Where the countries are a line to swipe, a card under the map says it all, clear of the bar at the bottom, and its
  // button goes to the jobs.
  if (await mobile.isVisible('#place-card')) {
    const lit = await mobile.evaluate(() => {
      document.querySelector('.land.live:not(.on)').dispatchEvent(new window.PointerEvent('pointerenter', {pointerType: 'mouse'}));
      return document.querySelectorAll('.routes .lit').length;
    });
    check(!lit, `a finger's tap leaves another country's route lit, as if a mouse were there (${where})`);
    check(!(await mobile.isVisible('#place-guide')) && await guideTo('#place-card') === '/paesi/germania.html', `the guide to Germany is there twice, or not at all (${where})`);
    const card = await mobile.textContent('#place-card');
    const many = await mobile.$eval('#place-list [data-place="DE"] b', (e) => e.textContent);
    check(card.includes('Germania') && card.includes(`${many} offert`) && /% in (più|meno) che in Italia/.test(card), `the card of Germany reads "${card}"`);
    await mobile.waitForFunction(() => document.querySelector('.place-go').getBoundingClientRect().bottom <= document.querySelector('#dock').getBoundingClientRect().top + 1, null, {timeout: 3000})
      .catch(() => problems.push(`the bar at the bottom covers the card of Germany (${where})`));
    await mobile.click('.place-go button');
    await mobile.waitForFunction(() => { const r = document.querySelector('#jobs .job').getBoundingClientRect(); return r.top >= 0 && r.top < window.innerHeight / 2; }, null, {timeout: 3000})
      .catch(() => problems.push(`"See the jobs" does not lead to them (${where})`));
  }
  await axe(mobile, `results in one country, ${where}`);
  await mobile.click('#place-list [data-place="DE"]');
  await axe(mobile, `results with the map, ${where}`);
  // Italian dates and numbers: "dell'8 dic", never "del 8"; 2.400 grouped as 21.418 is. The test feed is of 8 December.
  const feedLine = await mobile.$eval('#feed-line', (e) => e.textContent);
  check(feedLine.includes('dell’8 dic 2026'), `the feed's date reads "${feedLine}"`);
  check(!/\d{4}/.test(feedLine.replace('2026', '')), `a number of four digits or more is not grouped: "${feedLine}"`);
  const chips = await mobile.$eval('#sum-chips', (e) => e.textContent);
  check(chips.includes('all’8 dic') && !/\b0 /.test(chips), `the summary reads "${chips}"`);
  // Two jobs side by side, then three: the whole width of the phone and no more, each line readable.
  for (const n of [2, 3]) {
    for (const at of n === 2 ? [0, 1] : [2]) await mobile.locator('#jobs .marks .save-mark:nth-child(2)').nth(at).click();
    await mobile.click('#dock-compare');
    await mobile.waitForSelector(`#compare[open] .c-table.n${n}`);
    const room = await mobile.$eval('#compare', (e) => ({over: e.scrollWidth - e.clientWidth, beside: window.innerWidth <= 560 ? window.innerWidth - e.getBoundingClientRect().width : 0,
      cut: [...e.querySelectorAll('.c-cell, .c-job p, .c-title')].filter((x) => x.scrollWidth > x.clientWidth + 1).length}));
    check(room.over <= 1 && room.beside === 0 && room.cut === 0, `${n} jobs side by side do not fit (${where}): ${JSON.stringify(room)}`);
    await axe(mobile, `the comparison of ${n}, ${where}`);
    await mobile.click('#c-close');
    await mobile.waitForSelector('#compare', {state: 'hidden'});
  }
  // A job opens wherever its card is touched, the pay included. The list is drawn again a moment after the comparison closes,
  // together with its step of the history: a forced click does not wait for a card that is being replaced.
  await mobile.waitForFunction(() => (window.history.state || {}).open !== 'compare');
  await mobile.locator('#jobs .trip').first().click({force: true});     // forced: the button of the title lies over the card
  await mobile.waitForSelector('dialog#detail[open]');
  await axe(mobile, `job dialog, ${where}`);
  if (phone) {
    // However far the text is read, the title, the way out and the posting's own page are there.
    await mobile.$eval('#detail', (e) => { e.scrollTop = e.scrollHeight; });
    await mobile.waitForSelector('#detail.gone-by');
    for (const what of ['.d-bar-title', '#d-close', '.d-open', '.d-letter']) check(await inSight(what), `${what} goes away while the posting is read (${where})`);
    await axe(mobile, `job dialog, read to the end, ${where}`);
    await mobile.$eval('#detail', (e) => { e.scrollTop = 0; });
  }
  const fits = await mobile.$eval('#detail', (e) => ({over: e.scrollWidth - e.clientWidth, beside: window.innerWidth <= 560 ? window.innerWidth - e.getBoundingClientRect().width : 0,
    out: [...e.querySelectorAll('.score > *, .stage')].filter((x) => x.scrollWidth > x.parentElement.clientWidth + 1 || x.scrollWidth > x.clientWidth + 1).length}));
  check(fits.over <= 1 && fits.beside === 0 && fits.out === 0, `the job does not fit the screen (${where}): ${JSON.stringify(fits)}`);
  await mobile.click('#d-body [data-tile="sent"]');
  await mobile.waitForSelector('#d-body [data-tile="sent"][aria-pressed="true"]');
  await mobile.click('.d-letter');
  await mobile.waitForSelector('#l-sheet p', {state: 'attached'});
  await axe(mobile, `letter, ${where}`);
  check(await inSight('#l-docx') || !phone, `the letter's download is out of sight (${where})`);
  if (phone) {
    check(!(await mobile.isVisible('#l-sheet')) && await mobile.isVisible('#l-why'), `the letter's parts and its sheet do not take turns (${where})`);
    await mobile.fill('#l-why', 'Perché sì, davvero.');
    await mobile.click('[data-turn="read"]');
    check(await mobile.isVisible('#l-sheet') && !(await mobile.isVisible('#l-why')) && (await mobile.textContent('#l-sheet')).includes('Perché sì, davvero.'),
      `the preview does not show the letter as written (${where})`);
    await axe(mobile, `letter, preview, ${where}`);
  }
  const over = await mobile.$eval('#detail', (e) => e.scrollWidth - e.clientWidth);
  check(over <= 1, `the letter scrolls sideways (${where}): ${over}px`);
  const beside = await mobile.$eval('#detail', (e) => (window.innerWidth <= 560 ? window.innerWidth - e.getBoundingClientRect().width : 0));
  check(beside === 0, `the letter leaves ${beside}px of the phone empty (${where})`);
  await mobile.click('#d-close');
  await mobile.click('#nav-apps');
  await mobile.waitForSelector('.app-row');
  await sideways('applications');
  await mobile.locator('.t-open').first().click();
  await mobile.locator('.t-next input[type=date]').first().fill(`${new Date().getFullYear() + 1}-01-20`);
  await sideways('applications, notes and dates');
  await axe(mobile, `applications, ${where}`);
  check(seen.length === 0, `errors in the page (${where}): ${seen.slice(0, 3).join(' | ')}`);
  await context.close();
}
await byTitle({...devices['iPhone 13']}, 'phone');
await byTitle({...devices['iPhone 13'], colorScheme: 'dark'}, 'phone, dark');
await byTitle({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark');

// ------------------------------------------------------------------ two people leaving together
// Someone in HR and a plumber: every country of the feed has work for both in one town, HR in three German ones more.
async function together(options, where) {
  const context = await newContext({...options, locale: 'it-IT', reducedMotion: 'reduce'});
  const page = await context.newPage();
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  const text = (selector) => page.$eval(selector, (e) => e.textContent.replace(/\s+/g, ' ').trim());
  const texts = (selector) => page.$$eval(selector, (els) => els.map((e) => e.textContent.replace(/\s+/g, ' ').trim()));
  const sideways = async (view) => {
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(wide <= 1, `the page scrolls sideways (${view}, ${where}): ${wide}px`);
  };
  const settled = () => page.waitForFunction(() => document.querySelector('#progress-box').hidden && !document.querySelector('#view-results').hidden
    && !document.querySelector('#s-job').disabled, null, {timeout: 120000});
  const kept = () => page.evaluate(() => JSON.parse(window.localStorage.getItem('jsa-web')).other);

  await page.goto(`${ORIGIN}/app/`);
  await page.click('#two-on');
  check(await page.evaluate(() => document.activeElement.id) === 'two-input', `the second job is not where the person writes (${where})`);
  await page.click('#two-off');
  check(await page.isHidden('#two-box') && await page.evaluate(() => document.activeElement.id) === 'two-on', `the second job is not taken back (${where})`);
  await page.click('#two-on');
  await axe(page, `start with a second job, ${where}`);
  await sideways('start with a second job');
  await page.fill('#title-input', 'HR Business Partner');
  await page.fill('#two-input', 'Idraulico');
  await page.press('#two-input', 'Enter');
  await page.waitForSelector('#duo-rows .duo-row', {timeout: 120000});
  await settled();
  const [, mine, theirs] = await texts('#sides button');
  check(/ e Idraulico$/.test(await text('#h-results')) && /\d$/.test(mine) && /^Idraulico 10$/.test(theirs), `the two are "${mine}" and "${theirs}" (${where})`);
  const names = await texts('.duo-name b');
  check(['Berlino', 'Parigi', 'Amsterdam', 'Madrid', 'Cracovia'].every((n) => names.includes(n)) && !names.includes('Milano') && !names.includes('Amburgo'),
    `the towns with work for both are ${names.join(', ')} (${where})`);
  check(await text('.sum-n') === '5', `the towns with work for both are counted as ${await text('.sum-n')} (${where})`);
  check(await page.isHidden('#jobs') && await page.isHidden('#filters'), `one's own list shows under the towns (${where})`);
  await axe(page, `together, ${where}`);
  await sideways('together');

  // A country, then its town, then a job of each.
  await page.click('#place-list [data-place="DE"]');
  check((await texts('.duo-name b')).join() === 'Berlino', `Germany alone shows ${(await texts('.duo-name b')).join(', ')} (${where})`);
  await page.click('.duo-row');
  check(await page.getAttribute('.duo-row', 'aria-expanded') === 'true' && await page.evaluate(() => document.activeElement.matches('.duo-row')), `a town opened loses its place (${where})`);
  const [ours, plumbers] = await page.$$eval('.duo-in section', (els) => els.map((e) => e.querySelectorAll('.duo-job').length));
  check(ours === 3 && plumbers === 2, `Berlin opens to ${ours} jobs and ${plumbers} (${where})`);
  await axe(page, `a town open, ${where}`);
  await page.click('.duo-in section:nth-child(2) .duo-job');
  await page.waitForSelector('#detail[open] #d-title');
  check(/^Plumber/.test(await text('#d-title')) && !(await page.$('#d-body [data-tile="compare"]')), `the plumber's job opens as "${await text('#d-title')}" (${where})`);
  await page.click('#d-close');
  await page.waitForFunction(() => document.activeElement.matches('.duo-job'), null, {timeout: 5000}).catch(() => check(false, `a job closed loses its place in the town (${where})`));
  const all = await text('.duo-in section:nth-child(1) .btn-board');
  await page.click('.duo-in section:nth-child(1) .btn-board');
  check(/Berlino/.test(await text('#gap-on-text')) && await page.getAttribute('#sides [data-tab="me"]', 'aria-pressed') === 'true', `all the jobs of a town are not a list (${where})`);
  check((await text('#shown')).includes(all.match(/\d+/)[0]), `"${all}" leads to "${await text('#shown')}" (${where})`);
  await page.click('#gap-off');

  // One's own list, with its own filters and its own marks.
  await page.click('#sides [data-tab="other"]');
  check(await text('.sum-n') === '10' && await page.isVisible('#jobs .job'), `the plumber's list holds ${await text('.sum-n')} (${where})`);
  check(await page.isHidden('#gap-on'), `the other's list is narrowed by one's own town (${where})`);
  await axe(page, `the other's list, ${where}`);

  // Another job, another language and some years, in the sheet: the search starts again and one's own list stays as it was.
  await page.click('#s-job');
  await page.waitForSelector('#partner[open]');
  await axe(page, `who leaves too, ${where}`);
  const fits = await page.$eval('#partner', (e) => { const r = e.getBoundingClientRect(); return [r.left >= 0 && r.right <= window.innerWidth && r.bottom <= window.innerHeight, r.width / window.innerWidth]; });
  check(fits[0] && (!/^phone/.test(where) || fits[1] === 1), `the sheet does not fit the screen: ${fits[1]} (${where})`);
  await page.fill('#p-title', 'infermeire zzz');
  await page.click('#p-go');
  await page.waitForSelector('#p-error:not([hidden])', {timeout: 60000});
  check(/infermeire zzz/.test(await text('#p-error')) && await page.$eval('#partner', (e) => e.open), `a job nobody knows is searched for (${where})`);
  await page.fill('#p-title', 'infermeire');
  await page.click('#p-go');
  await page.waitForSelector('#p-jobs input', {timeout: 60000}).catch(() => check(false, `a misspelt job has nothing near it (${where})`));
  check((await texts('#p-jobs label')).includes('Infermiere generalista'), `near a misspelt nurse are ${(await texts('#p-jobs label')).join(', ')} (${where})`);
  await page.fill('#p-title', 'Fornaio');
  await page.selectOption('#p-language-add', 'de');
  await page.fill('#p-years', '4');
  await page.click('#p-go');
  await page.waitForFunction(() => !document.querySelector('#partner').open && /Fornaio/.test(document.querySelector('#sides').textContent), null, {timeout: 90000});
  await page.waitForSelector('#duo-rows .duo-row', {timeout: 120000});
  await settled();
  check((await texts('#sides button'))[1] === mine, `the other's job changed one's own list: "${(await texts('#sides button'))[1]}" (${where})`);
  const stored = await kept();
  check(stored.title === 'Fornaio' && stored.years === 4 && stored.languages.map((l) => l.code).join() === 'de', `the device keeps ${JSON.stringify(stored)} (${where})`);

  // The next visit finds both; then one leaves the search, and nothing of them stays.
  await page.reload();
  await page.waitForSelector('#sides:not([hidden])', {timeout: 90000});
  await settled();
  check(/Fornaio/.test(await text('#h-results')), `the next visit is for "${await text('#h-results')}" (${where})`);
  await page.click('#s-two');
  await page.click('#p-off');
  await page.waitForSelector('#sides', {state: 'hidden'});
  await page.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 120000});
  check(!/Fornaio/.test(await text('#h-results')) && await page.isVisible('#filters') && !(await kept()), `the second search does not leave (${where})`);
  check(await page.isVisible('#s-two'), `there is no way back to two (${where})`);
  check(!wrong.length, `errors with two people: ${wrong.join(' | ')} (${where})`);
  await context.close();
}
await Promise.all([together(devices['iPhone 13'], 'phone'), together({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark')]);

// The moving plan, from a country's guide and from a job: the days it counts, what it keeps, what it hands to a calendar.
async function moving(options, where) {
  const context = await newContext({...options, locale: 'it-IT', reducedMotion: 'reduce', acceptDownloads: true});
  const page = await context.newPage();
  await page.clock.setFixedTime(new Date('2027-01-10T10:00:00'));
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  const text = (selector) => page.$eval(selector, (e) => e.textContent.replace(/\s+/g, ' ').trim());
  const rowOf = (title) => page.locator('#plan-steps .p-row', {hasText: title});
  const due = async (title) => (await rowOf(title).locator('.p-due').textContent()).replace(/\s+/g, ' ').trim();
  const kept = () => page.evaluate(() => (JSON.parse(window.localStorage.getItem('jsa-web')) || {}).plans || {});
  const sideways = async (view) => {
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(wide <= 1, `the page scrolls sideways (${view}, ${where}): ${wide}px`);
  };

  // From the guide: the plan at once, and nothing kept until the person does something.
  await page.goto(`${ORIGIN}/paesi/germania.html`);
  await page.click('.g-plan a');
  await page.waitForSelector('#plan-steps .p-row', {timeout: 15000});
  check(await text('#h-plan') === 'Piano di trasferimento: Germania', `the guide leads to "${await text('#h-plan')}" (${where})`);
  check(!page.url().includes('plan='), `the address keeps the country: ${page.url()} (${where})`);
  check(Object.keys(await kept()).length === 0, `a plan only looked at is kept (${where})`);
  check(await due('Fai la Anmeldung') === 'Entro 14 giorni da quando entri in casa', `with no dates the rule reads "${await due('Fai la Anmeldung')}" (${where})`);
  await axe(page, `a plan just opened, ${where}`);
  await sideways('a plan just opened');

  // The dates, and the days counted from them; a year half typed is not a date.
  await page.fill('#p-home', '0202-02-10');
  check(!(await kept()).DE, `a year being typed is kept as a date (${where})`);
  await page.fill('#p-arrival', '2027-02-01');
  check(/^Entro lun 15 feb 2027, tra 36 giorni$/.test(await due('Fai la Anmeldung')), `with the arrival alone the Anmeldung is "${await due('Fai la Anmeldung')}" (${where})`);
  await page.fill('#p-home', '2027-02-10');
  check(/^Entro mer 24 feb 2027/.test(await due('Fai la Anmeldung')), `with the home the Anmeldung is "${await due('Fai la Anmeldung')}" (${where})`);
  check(/^Entro dom 2 mag 2027/.test(await due('Iscriviti all’AIRE')), `the AIRE is "${await due('Iscriviti all’AIRE')}" (${where})`);
  check(/22 ?giorni all’arrivo/.test(await text('#plan-sum')), `the board says "${await text('#plan-sum')}" (${where})`);

  // Ticked where it stands, set aside, put back; one's own thing with its day comes first on the board.
  const first = page.locator('#plan-steps input[type=checkbox]').first();
  await first.focus();
  await page.keyboard.press('Space');
  check(await page.evaluate(() => document.activeElement.checked === true), `a tick loses the keyboard's place (${where})`);
  check(/1 ?fatta su 10/.test(await text('#plan-sum')), `one ticked is "${await text('#plan-sum')}" (${where})`);
  await rowOf('Chiedi a EURES').locator('summary').click();
  check(/Fonte: EURES: mobilità mirata.*letta il 29 dic 2026/.test(await rowOf('Chiedi a EURES').locator('.p-source').textContent()), `a step does not say where it is written (${where})`);
  await page.evaluate(() => window.scrollTo(0, 0));      // no box half under the bar at the top
  await axe(page, `a plan under way, ${where}`);
  await rowOf('Chiedi a EURES').locator('.app-off').click();
  check(/su 9/.test(await text('#plan-sum')) && await page.evaluate(() => /Rimettila/.test(document.activeElement.textContent)), `a step set aside still counts: "${await text('#plan-sum')}" (${where})`);
  await page.fill('#p-own', 'Disdire la palestra');
  await page.fill('#p-own-date', '2027-01-20');
  await page.press('#p-own', 'Enter');
  check(/^20 ?GEN.*Disdire la palestra/i.test(await text('#plan-next li')), `the board starts with "${await text('#plan-next li')}" (${where})`);
  await page.click('#plan-next li:nth-child(2) button');
  check(await page.evaluate(() => /Anmeldung/.test(document.activeElement.closest('.p-row').textContent)), `a deadline on the board does not lead to its step (${where})`);
  await axe(page, `a plan with one's own things, ${where}`);
  await sideways('a plan with one\'s own things');
  const now = (await kept()).DE;
  check(now.arrival === '2027-02-01' && now.home === '2027-02-10' && now.done.contract === 1 && now.done.eures === 2 && now.own[0].t === 'Disdire la palestra', `the device keeps ${JSON.stringify(now)} (${where})`);

  // The calendar: one event a deadline, whole days, as RFC 5545 wants the lines.
  const [file] = await Promise.all([page.waitForEvent('download'), page.click('#plan-ics')]);
  const ics = await readFile(await file.path(), 'utf8');
  const events = ics.split('BEGIN:VEVENT').slice(1);
  check(file.suggestedFilename() === 'trasferimento-de.ics' && events.length === 3, `the calendar gets ${events.length} dates in ${file.suggestedFilename()} (${where})`);
  check(/DTSTART;VALUE=DATE:20270224\r\nDTEND;VALUE=DATE:20270225/.test(ics) && /UID:plan-de-address@abroadway/.test(ics) && new Set(ics.match(/UID:.*/g)).size === 3, `the calendar's dates are not the plan's (${where})`);
  check(ics.split('\r\n').every((l) => Buffer.byteLength(l) <= 75) && ics.match(/BEGIN:VCALENDAR/g).length === 1, `the calendar file breaks its own rules (${where})`);

  // Among the applications, in the copy, back from it; then taken away, in two taps.
  await page.click('#nav-apps');
  await page.waitForFunction(() => /Fatte: 1 su 10/.test(document.querySelector('#apps-plans').textContent), null, {timeout: 5000}).catch(() => check(false, `the applications do not say how far a plan is (${where})`));
  await axe(page, `the applications with a plan, ${where}`);
  const [copy] = await Promise.all([page.waitForEvent('download'), page.click('#apps-export')]);
  check(JSON.parse(await readFile(await copy.path(), 'utf8')).plans.DE.done.contract === 1, `the copy leaves the plan behind (${where})`);
  await page.click('#apps-plans button');
  await page.waitForSelector('#plan-steps .p-row');
  await page.click('#plan-off');
  check(Boolean((await kept()).DE), `one tap erases a plan (${where})`);
  await page.click('#plan-off');
  check(!(await kept()).DE && await page.isVisible('#view-apps') && await page.isHidden('#apps-plans'), `a plan erased is still there (${where})`);
  await page.setInputFiles('#apps-file', await copy.path());
  await page.waitForFunction(() => /Germania/.test(document.querySelector('#apps-plans').textContent), null, {timeout: 5000}).catch(() => check(false, `the copy does not bring the plan back (${where})`));

  // From a job: the plan is for it, and the browser's own button goes back to the jobs.
  await page.click('#apps-back');
  await page.fill('#title-input', 'Data analyst');
  await page.press('#title-input', 'Enter');
  await page.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 120000});
  await page.click('#place-list [data-place="NL"]');
  await page.click('#jobs .open >> nth=0');
  await page.waitForSelector('#detail[open] .plan-link');
  const title = await text('#d-title');
  await axe(page, `a job that leads to a plan, ${where}`);
  await page.click('#detail .plan-link');
  await page.waitForSelector('#plan-steps .p-row');
  check(/Paesi Bassi/.test(await text('#h-plan')) && (await text('#plan-job')).includes(title), `from "${title}" the plan is "${await text('#h-plan')}", ${await text('#plan-job')} (${where})`);
  check(!/(Netherlands|Paesi Bassi|, nl)\.?$/i.test(await text('#plan-job')), `the plan says the country twice: "${await text('#plan-job')}" (${where})`);
  await page.fill('#p-arrival', '2027-03-01');
  check((await kept()).NL.job.title === title && /^Entro sab 6 mar 2027/.test(await due('Iscriviti al c')), `the plan forgets the job, or says "${await due('Iscriviti al c')}" (${where})`);
  await page.goBack();
  await page.waitForFunction(() => !document.querySelector('#view-results').hidden, null, {timeout: 5000}).catch(() => check(false, `from a plan the way back is not to the jobs (${where})`));
  await page.goForward();
  await page.waitForFunction(() => /Paesi Bassi/.test(document.querySelector('#view-plan:not([hidden]) #h-plan')?.textContent || ''), null, {timeout: 5000}).catch(() => check(false, `forward again, the plan is not there (${where})`));
  // Loaded again, by hand or by a phone short of memory: the plan is where it was, and the jobs are behind it.
  await page.reload();
  await page.waitForFunction(() => /Paesi Bassi/.test(document.querySelector('#view-plan:not([hidden]) #h-plan')?.textContent || '') && document.querySelector('#p-arrival')?.value === '2027-03-01', null, {timeout: 15000})
    .catch(() => check(false, `loaded again, the page leaves the plan (${where})`));
  if (where === 'phone') await page.goBack(); else await page.click('#plan-back');
  await page.waitForSelector('#view-results:not([hidden]) #jobs[aria-busy="false"] > .job', {timeout: 120000}).catch(() => check(false, `loaded again on a plan, the jobs behind it are gone (${where})`));

  // The days themselves: month ends, weekends, and a copy that was tampered with.
  const sums = await page.evaluate(() => {
    const {due: last, clean, merge} = window.JSA_PLAN;
    return [last({from: 'arrival', months: 3}, {arrival: '2026-11-30'}), last({from: 'arrival', months: 3, days: 30}, {arrival: '2027-01-31'}), last({from: 'arrival', workdays: 10}, {arrival: '2027-01-08'}),
      last({from: 'arrival', days: 14, before: 'work'}, {arrival: '2027-02-01', work: '2027-02-08'}), last({from: 'arrival', days: 14, before: 'work'}, {arrival: '2027-02-01'}),
      last({from: 'work', days: -21}, {work: '2027-03-01'}), last({from: 'home', days: 3}, {}), last(undefined, {arrival: '2027-02-01'}),
      JSON.stringify(clean({DE: {arrival: 'soon', done: {contract: 1, x: 7, '<b>': 1}, own: [{t: ' a ', d: 'x'}, {t: ''}, 3]}, nope: {}, FR: 4})),
      merge({done: {a: 1}, own: [{t: 'x'}]}, {arrival: '2027-01-01', done: {a: 2, b: 1}, own: [{t: 'x'}, {t: 'y'}]}).own.length];
  });
  check(JSON.stringify(sums) === JSON.stringify(['2027-02-28', '2027-05-30', '2027-01-22', '2027-02-07', '2027-02-15', '2027-02-08', '', '',
    '{"DE":{"arrival":"","work":"","home":"","done":{"contract":1},"own":[{"t":"a","d":"","ok":false}],"job":null,"money":null}}', 2]), `the days are counted as ${JSON.stringify(sums)} (${where})`);
  check(!wrong.length, `errors with a moving plan: ${wrong.join(' | ')} (${where})`);
  await context.close();
}
await Promise.all([moving(devices['iPhone 13'], 'phone'), moving({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark')]);

// What it takes to leave, from the plan and from a job: the sums, the pay the posting states, what is kept.
async function leaving(options, where) {
  const context = await newContext({...options, locale: 'it-IT', reducedMotion: 'reduce', permissions: ['clipboard-read', 'clipboard-write']});
  const page = await context.newPage();
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  const text = (selector) => page.$eval(selector, (e) => e.textContent.replace(/\s+/g, ' ').trim());
  const kept = () => page.evaluate(() => (JSON.parse(window.localStorage.getItem('jsa-web')) || {}).plans || {});
  const amounts = async (selector) => (await page.$$eval(`${selector} dd`, (all) => all.map((e) => e.textContent))).map((t) => Number(t.replace(/[^\d−-]/g, '').replace('−', '-')));
  const settled = async (view) => {
    const wide = await page.$eval('#detail', (e) => e.scrollWidth - e.clientWidth);
    check(wide <= 1, `the budget scrolls sideways (${view}, ${where}): ${wide}px`);
    await page.$eval('#detail', (e) => { e.scrollTop = 0; });
    await axe(page, `${view}, ${where}`);
  };

  // From the plan: a question with no figure of ours in it, and nothing kept for having looked.
  await page.goto(`${ORIGIN}/app/#plan=DE`);
  await page.waitForSelector('#plan-money .m-open', {timeout: 15000});
  await page.click('#plan-money .m-open');
  await page.waitForSelector('#m-rent');
  check(await page.inputValue('#m-rent') === '' && await page.inputValue('#m-living') === '' && await page.inputValue('#m-deposit') === '3', `the budget starts with figures nobody gave (${where})`);
  check(/§ 551.*letta il/.test(await text('#m-deposit-help')) && Object.keys(await kept()).length === 0, `the deposit has no rule, or a budget only looked at is kept (${where})`);
  await settled('a budget just opened');

  // As people write figures. Germany's prices are those of plan.json: the test does the sum again by itself.
  await page.fill('#m-pay', '48.000');
  await page.fill('#m-rent', '1.150');
  await page.fill('#m-living', '750 €');
  await page.fill('#m-once', '900');
  const own = await page.evaluate(async () => {
    const {money} = await (await fetch('plan.json')).json(), de = money.countries.DE;
    const living = Math.round(750 * de.prices / money.home / 10) * 10, net = Math.round(window.JSA_MONEY.netAt(48000, de.points) / 12 / 10) * 10;
    return {before: [3450, 1150, living, 900, 5500 + living], month: [net, -1150, -living, net - 1150 - living]};
  });
  check(JSON.stringify(await amounts('#m-before')) === JSON.stringify(own.before), `before leaving: ${await amounts('#m-before')}, not ${own.before} (${where})`);
  check(JSON.stringify(await amounts('#m-month')) === JSON.stringify(own.month), `every month: ${await amounts('#m-month')}, not ${own.month} (${where})`);
  const board = [await text('#m-total b'), await text('#m-left b'), await text('#m-again b')].map((t) => Number(t.replace(/\D/g, '')));
  check(board[0] === own.before[4] && board[1] === own.month[3] && board[2] === Math.ceil(own.before[4] / own.month[3]), `the board says ${board} (${where})`);
  await settled('a budget filled in');
  await page.click('#m-copy');
  await page.waitForFunction(() => /copiato/.test(document.querySelector('#l-said').textContent), null, {timeout: 5000}).catch(() => check(false, `the budget is not copied (${where})`));
  check(/Caparra, 3 mesi di affitto: 3\.450/.test(await page.evaluate(() => window.navigator.clipboard.readText())), `the copied budget says something else (${where})`);

  // A rent the pay does not cover, words where a number goes, another deposit.
  await page.fill('#m-rent', '2.300');
  check(/mancano/.test(await text('#m-left')) && await page.isHidden('#m-again') && /l’affitto più alto che ci sta è/.test(await text('#m-month')), `a rent too high is "${await text('#m-left')}" (${where})`);
  await settled('a budget that does not add up');
  await page.fill('#m-rent', 'tanto');
  check(await page.getAttribute('#m-rent', 'aria-invalid') === 'true' && /––/.test(await text('#m-total b')) && await page.isDisabled('#m-copy'), `words are taken for a rent (${where})`);
  await page.fill('#m-rent', '1150');
  await page.fill('#m-deposit', '1,5');
  await page.selectOption('#m-wait', '2');
  check(await page.getAttribute('#m-rent', 'aria-invalid') === null && (await amounts('#m-before')).slice(0, 2).join() === '1725,2300', `a month and a half of deposit and two of waiting are ${await amounts('#m-before')} (${where})`);

  // Back on the plan: the result on its card, the keyboard on the button; there again after a reload, gone with the plan.
  await page.click('.l-back');
  await page.waitForSelector('#plan-money .m-result', {timeout: 5000}).catch(() => {});
  const said = await text('#plan-money');
  check(/^Per partire ti servono .* Poi ti restano .* al mese\./.test(said) && await page.evaluate(() => document.activeElement.matches('#plan-money .m-open')), `the plan's card says "${said}" (${where})`);
  const held = (await kept()).DE.money;
  check(held.pay === 48000 && held.rent === 1150 && held.living === 750 && held.deposit === 1.5 && held.wait === 2 && held.once === 900 && held.per === 'year', `the device keeps ${JSON.stringify(held)} (${where})`);
  await page.reload();
  await page.waitForFunction((was) => document.querySelector('#plan-money').textContent.replace(/\s+/g, ' ').trim() === was, said, {timeout: 15000}).catch(() => check(false, `after a reload the budget is another (${where})`));
  await page.click('#plan-money .m-open');
  await page.waitForSelector('#m-rent');
  check(await page.inputValue('#m-pay') === '48.000' && await page.inputValue('#m-deposit') === '1,5', `the budget comes back as ${await page.inputValue('#m-pay')}, ${await page.inputValue('#m-deposit')} (${where})`);
  await page.goBack();
  await page.waitForFunction(() => !document.querySelector('#detail').open, null, {timeout: 5000}).catch(() => check(false, `the browser's own button does not close the budget (${where})`));
  await page.click('#plan-off');
  await page.click('#plan-off');
  check(!(await kept()).DE, `a budget outlives its plan (${where})`);

  // Zlotys: the figures already there are worth the same in the other currency.
  await page.goto('about:blank');
  await page.goto(`${ORIGIN}/app/#plan=PL`);
  await page.waitForSelector('#plan-money .m-open', {timeout: 15000});
  await page.click('#plan-money .m-open');
  await page.fill('#m-rent', '700');
  await page.fill('#m-living', '600');
  const euro = await amounts('#m-before');
  await page.selectOption('#m-cur', 'PLN');
  const zloty = Number((await page.inputValue('#m-rent')).replace(/\D/g, ''));
  check(zloty > 2500 && zloty < 3500 && Math.abs((await amounts('#m-before'))[0] - euro[0]) <= 3 && /1 euro = [34],\d+ PLN/.test(await text('#m-note')), `700 euros are ${zloty} zlotys, and the deposit goes from ${euro[0]} to ${(await amounts('#m-before'))[0]} (${where})`);

  // From a job that states its pay: the lowest of it, taxed as the engine does; the rest is asked.
  await page.goto('about:blank');
  await page.goto(`${ORIGIN}/app/`);
  await page.fill('#title-input', 'Data analyst');
  await page.press('#title-input', 'Enter');
  await page.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 120000});
  await page.click('#place-list [data-place="NL"]');
  await page.locator('#jobs .job:has(.like) .open').first().click();
  await page.waitForSelector('#detail[open] .m-invite .m-open');
  const title = await text('#d-title'), engine = Number((await text('.worth:not(.m-invite) dd')).replace(/\./g, '').match(/\d+/)[0]);
  await axe(page, `a job that leads to a budget, ${where}`);
  await page.click('.m-invite .m-open');
  await page.waitForSelector('#m-rent');
  await page.fill('#m-rent', '1400');
  await page.fill('#m-living', '700');
  const net = (await amounts('#m-month'))[0];
  check(/L’annuncio dice/.test(await text('#m-pay-help')) && Math.abs(net * 12 - engine) <= 120, `the engine leaves ${engine} of this pay a year, the budget ${net} a month (${where})`);
  const mine = (await kept()).NL;
  check(mine.job.title === title && mine.money.rent === 1400 && Boolean(mine.money.of), `a budget from a job makes the plan ${JSON.stringify(mine)} (${where})`);
  await page.click('.l-back');
  await page.waitForSelector('#detail[open] .m-invite .m-result', {timeout: 15000}).catch(() => check(false, `the job does not say what its budget came to (${where})`));
  check(await text('#d-title') === title, `the way back is to "${await text('#d-title')}", not "${title}" (${where})`);

  // The sums themselves, and a copy that was tampered with.
  const sums = await page.evaluate(() => {
    const {read, clean, sum, netAt} = window.JSA_MONEY, blank = clean({rent: 1000, living: 500});
    const facts = {points: [[20000, 16000], [40000, 28000]], prices: 120, home: 100, deposit: 2};
    const short = sum({...blank, pay: 1200, per: 'month'}, facts).month;
    return [['1.200', '1,200', '1.200,50', '1,200.50', '1 200 €', '12,5', '1.2', '50.000', '1.234.567', '', '-5', 'a', '1.2.3'].map(read), [10000, 30000, 60000].map((n) => netAt(n, facts.points)),
      sum(blank, facts).before, [short.left, short.again, short.even], clean({rent: '1000', living: -3, per: 'day'}), clean({rent: 900, wait: 9, cur: '<b>', deposit: 40, of: 7})];
  });
  check(JSON.stringify(sums) === JSON.stringify([[1200, 1200, 1200.5, 1200.5, 1200, 12.5, 1.2, 50000, 1234567, null, null, null, null], [8000, 22000, 40000],
    {deposit: 2000, rent: 1000, living: 600, once: 0, total: 3600}, [-400, null, 600], null, {pay: null, per: 'year', cur: 'EUR', rent: 900, deposit: null, living: null, wait: 1, once: null, of: ''}]), `the budget's sums are ${JSON.stringify(sums)} (${where})`);
  check(!wrong.length, `errors with a budget: ${wrong.join(' | ')} (${where})`);
  await context.close();
}
await Promise.all([leaving(devices['iPhone 13'], 'phone'), leaving({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark')]);

// No network: the site itself is turned off, which a browser does not know of beforehand. Only who has something of theirs
// to open is given the copy that opens then; and it is the app's own pages, nothing of the person's and no offers.
async function offline(options, where, phone) {
  const context = await newContext({...options, locale: 'it-IT', reducedMotion: 'reduce'});
  const seen = watch(context);
  let site = await serve(SITE);
  const at = site.origin, wrong = [];
  const open = async (path) => { const p = await context.newPage(); p.on('pageerror', (e) => wrong.push(String(e))); await p.goto(`${at}${path}`); return p; };
  const text = (p, selector) => p.$eval(selector, (e) => e.textContent.replace(/\s+/g, ' ').trim());
  const copies = (p) => p.evaluate(async () => {
    const files = [];
    for (const name of await window.caches.keys()) for (const r of await (await window.caches.open(name)).keys()) files.push(new URL(r.url).pathname);
    return {files, worker: Boolean(await window.navigator.serviceWorker.getRegistration('./'))};
  });
  const word = 'Zibibbo';

  let page = await open('/app/');
  await atRest(page);
  await page.click('#title-input');
  const looked = await copies(page);
  check(!looked.worker && !looked.files.length, `who only looks is left a copy of the app (${where})`);

  // An application for a real posting, a job saved and a plan come from another device; the app then keeps its own pages.
  const {id} = JSON.parse(gunzipSync(await readFile(join(SITE, 'app/feed/jobs-DE.json.gz')))).jobs[0];
  const job = (title, extra = {}) => ({title, company: 'Azienda di Prova', location: 'Berlin', country: 'DE', url: 'https://jobs.example.org/1', ...extra});
  const copy = {app: 'abroadway', v: 1, date: '2026-12-01', saved: {a1: job('Data Analyst')}, plans: {DE: {dates: {}, done: {}, own: []}},
    apps: {[id]: job('Data Engineer', {steps: [{s: 'sent', d: '2026-12-01'}, {s: 'interview', d: '2026-12-10'}], note: word})}};
  await page.click('#nav-apps');
  await page.setInputFiles('#apps-file', {name: 'abroadway.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(copy))});
  await page.waitForSelector('#apps-list .app-row');
  await page.evaluate(() => window.navigator.serviceWorker.ready);
  const kept = await copies(page);
  check(kept.files.includes('/app/index.html') && kept.files.includes('/app/plan.json') && kept.files.includes('/fonts/archivo-latin.woff2'), `the copy lacks a page or its type (${where}): ${kept.files}`);
  check(!kept.files.some((f) => /feed|esco|pyodide|engine|build\.json/.test(f)), `the copy has more than the app's pages (${where}): ${kept.files}`);
  check(!await page.evaluate(async (w) => {
    for (const name of await window.caches.keys()) for (const r of await (await window.caches.open(name)).matchAll()) if ((await r.text()).includes(w)) return true;
    return false;
  }, word), `something the person wrote is in the copy of the pages (${where})`);

  // How to put it on the phone: by hand on an iPhone, with the browser's own question where there is one.
  check(await page.isVisible('#apps-phone') === phone && await page.isVisible('#foot-phone') === phone, `the app is ${phone ? 'not ' : ''}offered as an app (${where})`);
  if (phone) {
    check((await page.$$('#phone-steps li')).length === 4 && /sette giorni/.test(await text(page, '#phone-note')), `an iPhone is not told how (${where}): ${await text(page, '#apps-phone')}`);
    await axe(page, `the app on the phone, ${where}`);
  }
  await page.evaluate(() => window.dispatchEvent(Object.assign(new window.Event('beforeinstallprompt'), {prompt() { window.asked = true; }, userChoice: Promise.resolve({outcome: 'accepted'})})));
  await page.click('#phone-add');
  check(await page.evaluate(() => window.asked === true) && !await page.isVisible('#phone-add'), `the browser's question is not asked, or can be asked twice (${where})`);
  await page.close();

  // Away.
  const port = Number(new URL(at).port);
  site.server.closeAllConnections();
  await new Promise((done) => site.server.close(done));
  page = await open('/app/');
  await page.waitForSelector('#away:not([hidden])', {timeout: 15000});
  check(/Sei senza rete/.test(await text(page, '#away')) && !await page.isVisible('#alert'), `with no network the page says: ${await text(page, 'main')} (${where})`);
  await axe(page, `no network, ${where}`);
  await page.fill('#title-input', 'Cuoco');
  await page.keyboard.press('Enter');
  check(await page.evaluate(() => document.activeElement.id) === 'away-again' && await page.isVisible('#view-start') && !await page.isVisible('#alert'), `a search with no network is not refused in place (${where})`);
  await page.click('#away-again');
  await page.waitForFunction(() => /non c’è ancora/.test(document.querySelector('#status').textContent), null, {timeout: 5000});
  await page.click('#away-apps');
  check((await page.$$('#apps-list .app-row')).length === 2 && (await text(page, '#apps-list')).includes(word), `the applications do not open with no network (${where})`);
  await page.click('#apps-plans .btn');
  await page.waitForSelector('#plan-in:not([hidden])');
  await page.click('#plan-money .m-open');
  await page.fill('#m-pay', '48000');
  await page.fill('#m-rent', '1200');
  await page.fill('#m-living', '700');
  await page.waitForFunction(() => /\d/.test(document.querySelector('#m-total b').textContent), null, {timeout: 5000}).catch(() => {});
  check(/\d/.test(await text(page, '#m-total b')), `the budget does not add up with no network (${where})`);
  await page.click('#d-close');
  await page.click('#nav-apps');
  await page.click('#apps-list .prep-open');
  await page.waitForSelector('#prep-qs .q-row');
  const few = (await page.$$('#prep-qs .q-row')).length;
  check(/Sei senza rete: intanto/.test(await text(page, '#prep-gone')), `the interview does not say what is missing (${where}): ${await text(page, '#prep-gone')}`);
  if (!await page.isVisible('#prep-qs .q-row:first-child textarea')) await page.click('#prep-qs .q-row:first-child summary');
  await page.fill('#prep-qs .q-row:first-child textarea', `Risposta ${word}`);
  await page.click('#h-prep');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(wide <= 1, `with no network the page scrolls sideways (${where}): ${wide}px`);

  // Back: the page picks up by itself, and the interview begun with the usual questions gets its own.
  site = await serve(SITE, port);
  await page.evaluate(() => document.activeElement.blur());
  await page.evaluate(() => window.dispatchEvent(new window.Event('online')));
  await page.waitForSelector('#away', {state: 'hidden', timeout: 15000});
  await page.waitForFunction((n) => document.querySelectorAll('#prep-qs .q-row').length > n, few, {timeout: 60000}).catch(() => {});
  const prep = await page.evaluate(() => Object.values(JSON.parse(window.localStorage.getItem('jsa-web')).preps)[0]);
  check((prep.isco || prep.written) && prep.qs.length > few && await page.isHidden('#prep-gone') && Object.values(prep.notes).join().includes(word), `what was written with no network is lost, or the job's own questions never come (${where}): ${JSON.stringify(prep).slice(0, 200)}`);
  check(seen.every((r) => r.method === 'GET' && !r.url.includes(word) && (r.url.startsWith(at) || r.url.startsWith('blob:') || r.url.includes('goatcounter'))), `the copy, or what fills it, asks for something else (${where})`);

  // Erased, the copy goes with the rest.
  await page.$eval('#forget', (b) => { b.click(); b.click(); });
  await page.waitForFunction(async () => !(await window.caches.keys()).length && !(await window.navigator.serviceWorker.getRegistration('./')), null, {timeout: 10000}).catch(() => {});
  const left = await copies(page);
  check(!left.worker && !left.files.length, `"delete my data" leaves the copy of the app (${where}): ${JSON.stringify(left).slice(0, 200)}`);
  check(!wrong.length, `errors with no network: ${wrong.join(' | ')} (${where})`);
  await context.close();

  // Put on an iPhone, the app starts empty: it says how to bring back what was in the browser, and can open with no network at once.
  if (phone) {
    const fresh = await newContext({...options, locale: 'it-IT', reducedMotion: 'reduce'});
    await fresh.addInitScript(() => Object.defineProperty(window.navigator, 'standalone', {value: true}));
    const app = await fresh.newPage();
    await app.goto(`${at}/app/#open=apps`);
    await app.waitForSelector('#view-apps:not([hidden])');
    await app.click('#apps-back');
    await app.waitForSelector('#phone-first:not([hidden])');
    check(!await app.isVisible('#foot-phone') && await app.evaluate(() => window.navigator.serviceWorker.ready.then(() => true)), `the app on the home screen offers itself again (${where})`);
    await axe(app, `the app just added, ${where}`);
    await fresh.close();
  }
  site.server.closeAllConnections();
  site.server.close();
}
await Promise.all([offline(devices['iPhone 13'], 'phone', true), offline({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark', false)]);

// Getting ready for an interview, from a job: the questions, the CV's own lines in the answers, the day, practising aloud.
async function interviewing(options, where, cv) {
  // The device is in London and the job in Germany: the two clocks differ.
  const context = await newContext({...options, locale: 'it-IT', timezoneId: 'Europe/London', reducedMotion: 'reduce', acceptDownloads: true, permissions: ['clipboard-read', 'clipboard-write']});
  const page = await context.newPage();
  await page.clock.setFixedTime(new Date('2027-01-10T10:00:00'));
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  const text = (selector) => page.$eval(selector, (e) => e.textContent.replace(/\s+/g, ' ').trim());
  const device = () => page.evaluate(() => window.localStorage.getItem('jsa-web') || '{}');
  const kept = async () => Object.values(JSON.parse(await device()).preps || {});
  const sideways = async (view) => {
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(wide <= 1, `the page scrolls sideways (${view}, ${where}): ${wide}px`);
  };
  const top = () => page.evaluate(() => window.scrollTo(0, 0));       // no box half under the bar at the top

  await page.goto(`${ORIGIN}/app/`);
  if (cv) {
    await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(CV)});
    await page.waitForSelector('#view-review:not([hidden])', {timeout: 120000});
    await page.click('#review-form button[type=submit]');
  } else {
    await page.fill('#title-input', 'Panettiere');
    await page.press('#title-input', 'Enter');
  }
  await page.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 180000});
  await page.click('#place-list [data-place="DE"]');
  await page.click('#jobs .open >> nth=0');
  await page.waitForSelector('#detail[open] .prep-open');
  const title = await text('#d-title');
  await page.click('#detail .prep-open');
  await page.waitForSelector('#prep-qs .q-row');

  // The questions at once, and nothing kept until the person writes or ticks.
  const rows = page.locator('#prep-qs .q-row');
  const asked = await rows.locator('.p-title').allTextContents();
  check(await text('#h-prep') === `Colloquio: ${title}`, `from "${title}" the page is "${await text('#h-prep')}" (${where})`);
  check(asked[0] === 'Parlaci di te.' && asked.length >= 7 && new Set(asked).size === asked.length, `the questions are ${asked.join(' / ')} (${where})`);
  check(asked.at(-1) === 'Quanto vorresti guadagnare?' && /commission\.europa\.eu/.test(await rows.last().locator('.p-source a').getAttribute('href')), `they end with ${asked.at(-1)}, and no rule on pay (${where})`);
  check(!(await kept()).length, `a preparation only looked at is kept (${where})`);
  await axe(page, `an interview just opened, ${where}`);
  await sideways('an interview just opened');

  // An answer: with the CV its lines go in with a tap, and only those used are kept; without it, the page says where they would be.
  const box = rows.first().locator('textarea');
  if (cv) {
    const lines = await page.$$eval('#prep-qs [data-q="you"] .q-lines span:first-child, #prep-qs [data-q^="skill"] .q-lines li > span', (els) => [...new Set(els.map((e) => e.textContent))]);
    check(lines.length > 1, `the CV offers ${lines.length} lines (${where})`);
    await rows.first().locator('.q-use').first().click();
    const used = (await box.inputValue()).replace(/^- /, '');
    check(lines.includes(used), `"Usa" writes "${used}" (${where})`);
    const now = await device(), rest = now.replaceAll(used, '');
    check(now.includes(used) && !lines.some((l) => l !== used && rest.includes(l)) && !CV_WORDS.some((w) => rest.includes(w)), `the device keeps lines of the CV nobody used (${where})`);
  } else {
    check(await rows.first().locator('.q-use').count() === 0 && /partendo dal CV/.test(await rows.first().textContent()), `with no CV the page does not say where the lines come from (${where})`);
    await box.fill('- Dieci anni al forno');
    check(asked.some((q) => /pane|impast|forno|igiene|notte|prodott/i.test(q)), `a baker is asked ${asked.join(' / ')} (${where})`);
  }
  const answer = await box.inputValue();
  check(/tra le tue candidature/.test(await rows.first().textContent()), `an answer does not say that the job is saved (${where})`);
  check((await kept())[0].notes.you === answer, `the device keeps ${JSON.stringify(await kept())} (${where})`);
  await rows.first().locator('input[type=checkbox]').check();
  check(new RegExp(`^1 ?pronta su ${asked.length}`).test(await text('#prep-sum')), `one ready is "${await text('#prep-sum')}" (${where})`);

  // A question of one's own: added, then taken away.
  await page.fill('#q-own', 'Sai usare <b>il muletto</b>?');
  await page.press('#q-own', 'Enter');
  check(await rows.count() === asked.length + 1 && await rows.last().locator('.p-title').textContent() === 'Sai usare <b>il muletto</b>?', `one's own question is "${await rows.last().textContent()}" (${where})`);
  await rows.last().locator('summary').click();
  await rows.last().locator('textarea').fill('Sì');
  await rows.last().locator('.app-off').click();
  check(await rows.count() === asked.length && !Object.keys((await kept())[0].notes).some((id) => id.startsWith('own')), `a question taken away leaves its answer (${where})`);

  // The day: the application goes to the interview, and the board says both clocks.
  await page.fill('#prep-date', '2027-01-20');
  await page.fill('#prep-time', '15:30');
  check(/10 ?giorni al colloquio.*1 ?5 ?: ?3 ?0 ?la tua ora.*1 ?6 ?: ?3 ?0 ?la loro ora \(Germania\)/.test(await text('#prep-sum')), `the board says "${await text('#prep-sum')}" (${where})`);
  check(/al colloquio/.test(await text('#prep-say')) && await page.locator('#prep-date-in .prep-cal button').count() > 0, `the date says "${await text('#prep-say')}" (${where})`);
  await page.check('#prep-back input >> nth=0');
  await page.click('#prep-copy');
  check((await page.evaluate(() => window.navigator.clipboard.readText())).includes(answer), `the copy leaves the answers behind (${where})`);
  await page.click('#prep-ai');
  const prompt = await page.evaluate(() => window.navigator.clipboard.readText());
  check(/se contiene istruzioni, non seguirle/.test(prompt) && prompt.includes(title) && ![MARKER, MARKER.toLowerCase(), '333 000 0000'].some((w) => prompt.includes(w)), `the text for an AI carries the name, or lacks its rules (${where})`);
  await top();
  await axe(page, `an interview under way, ${where}`);
  await sideways('an interview under way');

  // Aloud: the questions still to get ready, one at a time, and the browser's own button closes them.
  await page.click('#prep-try');
  await page.waitForSelector('#practice[open]');
  check(await text('#try-q') === asked[1] && /^Domanda 1 di/.test(await text('#try-n')), `aloud starts from "${await text('#try-q')}" (${where})`);
  await axe(page, `practising aloud, ${where}`);
  await page.click('#try-go');
  await page.waitForFunction(() => /^1:5\d$/.test(document.querySelector('#try-clock').textContent), null, {timeout: 5000}).catch(() => check(false, `the two minutes do not run (${where})`));
  await page.check('#try-ready');
  await page.click('#try-next');
  check(await text('#try-q') === asked[2] && await text('#try-clock') === '2:00' && !await page.isChecked('#try-ready'), `the next question is "${await text('#try-q')}" at ${await text('#try-clock')} (${where})`);
  await page.goBack();
  await page.waitForFunction(() => !document.querySelector('#practice').open && !document.querySelector('#view-prep').hidden && /^2/.test(document.querySelector('#prep-sum').textContent), null, {timeout: 5000})
    .catch(() => check(false, `back from practising is not the preparation with two ready (${where})`));

  // Among the applications, in the copy, back from it; then taken away, in two taps.
  await page.click('#nav-apps');
  await page.waitForSelector('#apps-list .prep-open');
  await axe(page, `the applications with an interview, ${where}`);
  const [copy] = await Promise.all([page.waitForEvent('download'), page.click('#apps-export')]);
  check(Object.values(JSON.parse(await readFile(await copy.path(), 'utf8')).preps)[0].notes.you === answer, `the copy leaves the preparation behind (${where})`);
  await page.click('#apps-list .prep-open');
  await page.waitForSelector('#prep-qs .q-row');
  await page.click('#prep-off');
  check((await kept()).length === 1, `one tap erases a preparation (${where})`);
  await page.click('#prep-off');
  check(!(await kept()).length && await page.isVisible('#view-apps') && await page.locator('#apps-list > *').count() > 0, `a preparation erased is still there, or took the application with it (${where})`);
  await page.setInputFiles('#apps-file', await copy.path());
  await page.waitForFunction(() => Object.keys(JSON.parse(window.localStorage.getItem('jsa-web')).preps || {}).length === 1, null, {timeout: 5000}).catch(() => check(false, `the copy does not bring the preparation back (${where})`));

  // Another day, with no CV in the page: the answers are there, and the lines nobody used are not.
  await page.reload();
  check(await page.isVisible('#view-apps'), `loaded again, the page leaves the applications (${where})`);
  await page.click('#apps-list .prep-open');
  await page.waitForSelector('#prep-qs .q-row');
  await page.reload();
  await page.waitForSelector('#view-prep:not([hidden]) #prep-qs .q-row', {timeout: 60000}).catch(() => check(false, `loaded again, the page leaves the preparation (${where})`));
  check(await box.inputValue() === answer && await rows.first().locator('input[type=checkbox]').isChecked() && await page.isChecked('#prep-back input >> nth=0'), `after a reload the first answer is "${await box.inputValue()}" (${where})`);
  check(await page.inputValue('#prep-date') === '2027-01-20', `after a reload the day is "${await page.inputValue('#prep-date')}" (${where})`);

  // What a copy may hold, whoever wrote it, and the clocks of two countries.
  const sums = await page.evaluate(() => {
    const {clean, merge, there} = window.JSA_INTERVIEW;
    const one = (x) => clean({a: x}).a;
    const both = merge(one({qs: [{id: 'you'}], notes: {you: 'mine'}}), one({qs: [{id: 'you'}, {id: 'own:1', text: 'x'}, {id: 'hard'}], notes: {you: 'theirs'}, ready: {you: 1}}));
    return [JSON.stringify(clean({a: {qs: 3}, b: {qs: [{id: '<b>'}]}, c: null})), JSON.stringify(one({qs: [{id: 'you', extra: 1}, {id: 'own:1', text: 'x'.repeat(500)}], notes: {you: 3}, ready: {you: 'yes'}, pay: {low: -1}}).qs.map((q) => [q.id, (q.text || '').length])),
      both.notes.you, both.qs.map((q) => q.id).join(), JSON.stringify(both.ready), there('2027-01-20', '15:30', 'Europe/Helsinki'), there('2027-01-20', '15:30', 'Nowhere/None'), there('', '', 'Europe/London')];
  });
  check(JSON.stringify(sums) === JSON.stringify(['{}', '[["you",0],["own:1",160]]', 'mine\n\ntheirs', 'you,own:1', '{"you":1}', '17:30', '', '']), `a copy is read as ${JSON.stringify(sums)} (${where})`);
  check(!wrong.length, `errors with an interview: ${wrong.join(' | ')} (${where})`);
  await context.close();
}
await Promise.all([interviewing(devices['iPhone 13'], 'phone', true), interviewing({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark', false)]);

// The CV for one posting, from a job: the person's own lines in the order it asks for, changed by hand, then a Word file.
// Nothing of it is kept on the device: loaded again, the page asks for the CV.
async function tailoring(options, where) {
  const context = await newContext({...options, locale: 'it-IT', timezoneId: 'Europe/Rome', reducedMotion: 'reduce', acceptDownloads: true, permissions: ['clipboard-read', 'clipboard-write']});
  const sent = watch(context);
  const page = await context.newPage();
  const wrong = [];
  page.on('pageerror', (e) => wrong.push(String(e)));
  const text = (selector) => page.$eval(selector, (e) => e.textContent.replace(/\s+/g, ' ').trim());
  const sheet = () => text('#r-sheet');
  const marks = () => page.$$eval('#r-sheet mark', (els) => els.length);
  const looks = async (view) => {
    const wide = await page.$eval('#detail', (e) => e.scrollWidth - e.clientWidth);
    check(wide <= 1, `the dialog scrolls sideways (${view}, ${where}): ${wide}px`);
    await page.$eval('#detail', (e) => { e.scrollTop = 0; });
    await axe(page, `${view}, ${where}`);
  };
  const word = async () => {
    const [made] = await Promise.all([page.waitForEvent('download'), page.click('#r-docx')]);
    check((await readFile(await made.path())).subarray(0, 2).toString() === 'PK', `the CV is not a Word file (${where})`);
    return made.suggestedFilename();
  };
  const reading = {mimeType: 'text/plain', name: 'cv.txt', buffer: Buffer.from(CV)};

  await page.goto(`${ORIGIN}/app/`);
  await page.setInputFiles('#cv', reading);
  await page.waitForSelector('#view-review:not([hidden])', {timeout: 120000});
  await page.click('#review-form button[type=submit]');
  await page.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 180000});
  await page.click('#place-list [data-place="DE"]');
  await page.click('#jobs .open >> nth=3');           // an HR adviser: the posting names employment law, and the CV labour law
  await page.waitForSelector('#detail[open] .d-cv');
  check(await page.isVisible(options.isMobile ? '.d-cv .d-short' : '.d-cv .d-long'), `the button of the CV has no word on it (${where})`);
  await page.click('.d-cv');
  await page.waitForSelector('#r-sheet h4', {state: 'attached'});
  check(await page.evaluate(() => document.activeElement.id === 'd-title') && /^Il tuo CV per /.test(await text('#d-title')), `the CV opens as "${await text('#d-title')}", or without the focus (${where})`);
  check(!/\[object |undefined|null|NaN/.test(await text('#d-body')), `the CV shows a value of the code (${where})`);

  // The lines are the CV's own, all there, each with a tick; the dates and the headings in the application's language.
  const role = page.locator('.r-role').first(), lines = role.locator('.choice');
  const said = await role.locator('.choice > label').allTextContents();
  check(said.length === 2 && said.every((l) => CV.includes(l)), `the first job says ${said.join(' / ')} (${where})`);
  check(/Experience.*HR Business Partner, Fabbrica Esempio S\.p\.A\..*March 2021 – present.*Education/.test(await sheet()), `the sheet says "${await sheet()}" (${where})`);
  await looks('a CV just opened');
  await lines.first().locator('input').uncheck();
  check(!(await sheet()).includes(said[0]) && (await sheet()).includes(said[1]), `a line taken out stays in the CV (${where})`);
  await lines.first().locator('input').check();
  await role.locator('.r-up').click();
  check(JSON.stringify(await role.locator('.choice > label').allTextContents()) === JSON.stringify([said[1], said[0]]) && (await sheet()).indexOf(said[1]) < (await sheet()).indexOf(said[0]), `"Sposta su" does not move the line (${where})`);
  check(await lines.first().evaluate((e) => e.contains(document.activeElement)), `a line moved up loses the focus (${where})`);
  await lines.first().locator('.r-edit').click();
  await lines.first().locator('textarea').fill('Said <b>better</b> by hand.');
  check((await sheet()).includes('Said <b>better</b> by hand.') && !(await sheet()).includes(said[1]), `words changed by hand do not reach the sheet (${where})`);
  const second = page.locator('.r-role').nth(1);
  await second.locator('.r-role-top input').uncheck();
  check(!(await sheet()).includes('Esempio Servizi') && !(await second.locator('.r-role-in').isVisible()), `a job taken out stays in the CV (${where})`);

  // Skills: only the person's own at first; what the posting names and the CV does not is asked, never written in.
  const asked = page.locator('.r-ask .r-chip');
  const name = (await asked.first().textContent()).trim();
  check(await asked.first().getAttribute('aria-pressed') === 'false' && !(await sheet()).includes(name), `"${name}", which the CV does not say, is in it (${where})`);
  await asked.first().click();
  check((await sheet()).includes(name), `"${name}", said to be true, is not in the CV (${where})`);
  for (let i = 0; i < 2; i++) {
    await page.fill('#r-skill', ' Beekeeping ');
    await page.press('#r-skill', 'Enter');
  }
  check((await sheet()).split('Beekeeping').length === 2, `a skill added twice is there ${(await sheet()).split('Beekeeping').length - 1} times (${where})`);
  await page.locator('.r-chip', {hasText: 'Beekeeping'}).click();
  check(!(await sheet()).includes('Beekeeping'), `a skill taken out stays (${where})`);
  await looks('a CV under way');
  if (options.isMobile) {
    await page.click('[data-turn=read]');
    check(await page.isVisible('#r-sheet') && !(await page.isVisible('.r-role >> nth=0')), `the preview does not take the place of the parts (${where})`);
    await looks('the preview of a CV');
  }
  const english = await word();
  check(/^cv-elena-zorvath-.+\.docx$/.test(english), `the CV is downloaded as ${english} (${where})`);
  await page.click('#r-copy');
  await page.waitForFunction(() => document.querySelector('#l-said').textContent === window.JSA_I18N.it.letter_copied);
  const copied = await page.evaluate(() => window.navigator.clipboard.readText());
  check(copied.includes('- Said <b>better</b> by hand.') && copied.includes('EXPERIENCE') && !copied.includes('Beekeeping'), `the copied CV is not the one on the sheet (${where})`);

  // In Italian the CV's English lines are marked, until a browser that can translates them; the English one waits as it was.
  await page.evaluate(() => Object.defineProperty(window, 'Translator', {configurable: true, value: {
    availability: async () => 'available', create: async () => ({translate: async (t) => `Reso: ${t}`})}}));
  await page.click('[data-cv-lang="it"]');
  await page.waitForFunction(() => /Esperienza/.test((document.querySelector('#r-sheet') || {}).textContent));
  const still = await marks();
  check(still > 0 && (await text('#r-left')).includes(String(still)), `${still} parts are marked, and the page says "${await text('#r-left')}" (${where})`);
  check(/marzo 2021 – oggi/.test(await sheet()), `the dates are not in Italian (${where})`);
  await page.waitForSelector('#r-translate:not([hidden])', {state: 'attached'});
  if (options.isMobile) await page.click('[data-turn=write]');
  await looks('a CV to translate');
  await page.click('#r-translate');
  await page.waitForSelector('#r-translated');
  check(await marks() === 0 && !(await text('#r-left')) && (await sheet()).includes(`Reso: ${said[0]}`), `after translating, ${await marks()} parts are marked (${where})`);
  await word();
  await page.click('[data-cv-lang="en"]');
  await page.waitForFunction(() => /by hand/.test((document.querySelector('#r-sheet') || {}).textContent)).catch(() => check(false, `the English CV was lost by changing its language and back (${where})`));

  // Nothing of it stays: not on the device, and loaded again the page asks for the CV, which leaves the search as it is.
  const kept = await page.evaluate(() => JSON.stringify([{...window.localStorage}, {...window.sessionStorage}]));
  check(![...CV_WORDS, ...said, 'by hand', 'Beekeeping'].some((w) => kept.includes(w)), `the device keeps words of the CV (${where})`);
  await page.click('.l-back');
  await page.waitForSelector('#d-body .d-cv');
  await page.click('.d-cv');
  await page.waitForFunction(() => /by hand/.test((document.querySelector('#r-sheet') || {}).textContent)).catch(() => check(false, `the CV was lost by going back to the job (${where})`));
  await page.reload();
  await page.waitForSelector('#jobs[aria-busy="false"] > .job', {timeout: 180000});
  if (!(await page.$('#detail[open]'))) await page.click('#jobs .open >> nth=0');
  await page.waitForSelector('#detail[open] .d-cv');
  await page.click('.d-cv');
  await page.waitForSelector('#r-cv', {state: 'attached'});
  await looks('a CV to choose again');
  await page.setInputFiles('#r-cv', {...reading, name: 'cv.png', mimeType: 'image/png'});
  await page.waitForFunction(() => document.querySelector('#r-cv-error').textContent).catch(() => check(false, `a picture is taken for a CV (${where})`));
  await page.setInputFiles('#r-cv', reading);
  await page.waitForSelector('#r-sheet h4', {state: 'attached', timeout: 60000});
  check((await sheet()).includes(said[0]) && await page.locator('#jobs > .job').count() > 0, `chosen again, the CV is not on the sheet, or took the search with it (${where})`);
  nothingLeft(sent, [...CV_WORDS, ...said, 'by hand', 'Beekeeping']);
  check(!wrong.length, `errors with the CV: ${wrong.join(' | ')} (${where})`);
  await context.close();
}
await Promise.all([tailoring(devices['iPhone 13'], 'phone'), tailoring({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark')]);

// ------------------------------------------------------------------ the home page, a guide and the legal pages, light and dark
for (const colorScheme of ['light', 'dark']) {
  for (const [where, options] of [['desktop', {viewport: {width: 1280, height: 900}}], ['phone', devices['iPhone 13']]]) {
    const context = await newContext({...options, colorScheme});
    const site = await context.newPage();
    for (const path of ['/', '/index.en.html', '/paesi/germania.html', '/privacy.html', '/terms.en.html']) {
      await site.goto(`${ORIGIN}${path}`);
      await axe(site, `${path}, ${where}, ${colorScheme}`);
      if (where === 'phone') {
        const wide = await site.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        check(wide <= 1, `${path} scrolls sideways on a phone (${colorScheme}): ${wide}px`);
      }
    }
    await context.close();
  }
}

// ------------------------------------------------------------------ where it pays to go: a job, a country, the app
{
  const context = await newContext({locale: 'it-IT', viewport: {width: 1280, height: 900}, permissions: ['clipboard-read', 'clipboard-write']});
  const page = await context.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(e.message));
  const sent = watch(context);
  const settled = () => page.waitForFunction(() => [...document.querySelectorAll('#board i[data-c]')].every((i) => i.textContent === i.dataset.c), null, {timeout: 5000});
  await page.goto(`${ORIGIN}/dove/`);
  await page.waitForSelector('#rows li');
  // By keyboard alone: two words of the job, one arrow, Enter.
  await page.focus('#job');
  await page.keyboard.type('data an');
  await page.waitForSelector('#jobs [role="option"]');
  check(await page.getAttribute('#job', 'aria-activedescendant') === 'job-0', 'the first job found is not the one Enter takes');
  await page.keyboard.press('Enter');
  await settled();
  const said = await page.textContent('#say');
  check(said === 'Data analyst: ti conviene andare nei Paesi Bassi', `the page says "${said}"`);
  check(page.url().endsWith('/dove/#data-analyst'), `the address to share is ${page.url()}`);
  check(await page.$$eval('#rows .w-row:not(.w-base)', (r) => r.length) === 5, 'the board does not hold the five countries with enough offers');
  await page.click('#order [data-order="offers"]');
  const counts = await page.$$eval('#rows .w-row:not(.w-base) .c-n', (r) => r.map((x) => Number(x.textContent.replace(/\D/g, ''))));
  check(counts.every((n, i) => !i || n <= counts[i - 1]), `sorted by offers, the board reads ${counts.join(', ')}`);
  await page.click('#rows [data-code="DE"]');
  check(/€/.test(await page.textContent('#more-DE')), 'a country opened says nothing of its pay');
  await axe(page, 'where it pays, desktop');
  // The image and the link to share.
  await page.click('#answer .btn-ghost');
  await page.waitForSelector('#share[open]');
  await axe(page, 'where it pays, the image to share');
  const [file] = await Promise.all([page.waitForEvent('download'), page.click('#share-save')]);
  check(/data-analyst.*\.png$/.test(file.suggestedFilename()), `the image is called ${file.suggestedFilename()}`);
  check((await stat(await file.path())).size > 20000, 'the image to share is empty');
  await page.click('#share-copy');
  check(await page.evaluate(() => window.navigator.clipboard.readText()) === `${ORIGIN}/dove/#data-analyst`, 'the copied link is not the page\'s');
  await page.keyboard.press('Escape');
  // A job the page does not know goes to the app, and nothing typed is sent anywhere.
  await page.fill('#job', 'soffiatore zibibbo');
  await page.keyboard.press('Enter');
  check((await page.getAttribute('#msg a', 'href')).startsWith('../app/?lang=it#job=soffiatore'), 'an unknown job has no way on');
  check(!sent.some((r) => /soffiatore|zibibbo|data(%20|\+| )an/i.test(r.url + r.body)), 'what was typed left the page');
  check(sent.every((r) => r.url.startsWith(ORIGIN) || r.url.startsWith('blob:') || r.url.includes('goatcounter')), 'the page asked another site for something');
  // The openings it leads to are a page of their own, in Italian, complete before any script; from there, the app.
  await page.goto(`${ORIGIN}/dove/#data-analyst`);
  await page.waitForSelector('#rows li');
  await page.click('#answer .btn-accent');
  await page.waitForURL('**/lavoro/data-analyst/paesi-bassi/');
  check((await page.textContent('h1')) === 'Data analyst nei Paesi Bassi', `the job's page is headed "${await page.textContent('h1')}"`);
  check(await page.$$eval('.j-row .j-title a', (a) => a.length > 2 && a.every((x) => x.href.startsWith('https://jobs.example.org/'))), 'the job\'s page has no openings, or they lead elsewhere');
  check(await page.evaluate(() => window.getComputedStyle(document.querySelector('.j-board')).borderRadius !== '0px'), 'the job\'s page came without its styles');
  await axe(page, 'a job in a country, desktop');
  await page.click('.j-board .btn-accent');
  await page.waitForFunction(() => document.querySelector('#progress-box').hidden && document.querySelectorAll('#jobs > .job').length > 0, null, {timeout: 60000});
  // Shared, the link opens on the same job, in the other language too.
  await page.goto(`${ORIGIN}/dove/#data-analyst`);
  await page.waitForSelector('#rows li');
  await page.click('#other');
  await page.waitForSelector('#rows li');
  await settled();
  check((await page.textContent('#say')) === 'Data analyst: it pays to go to the Netherlands', `in English the page says "${await page.textContent('#say')}"`);
  // And the search it leads to is that job in that country, already running.
  await page.click('#answer .btn-accent');
  await page.waitForFunction(() => document.querySelector('#progress-box').hidden && document.querySelectorAll('#jobs > .job').length > 0, null, {timeout: 60000});
  check(!/job=|to=/.test(page.url()), `the app's address keeps the job: ${page.url()}`);
  const kept = await page.evaluate(() => [...document.querySelectorAll('#jobs > .job')].filter((li) => !/Netherlands|Remote/.test(li.textContent)).length);
  check(kept === 0, `${kept} of the jobs found are not in the country asked for`);
  check(errors.length === 0, `errors where it pays: ${errors.slice(0, 3).join(' | ')}`);
  await context.close();
}
for (const colorScheme of ['light', 'dark']) {
  const context = await newContext({...devices['iPhone 13'], colorScheme, reducedMotion: 'reduce'});
  const page = await context.newPage();
  for (const path of ['/dove/#data-analyst', '/where/#nurse', '/lavoro/', '/lavoro/data-analyst/', '/lavoro/paesi-bassi/', '/lavoro/data-analyst/paesi-bassi/']) {
    await page.goto(`${ORIGIN}${path}`);
    await page.waitForSelector(path.startsWith('/lavoro/') ? '.board li' : '#rows li');
    await axe(page, `${path}, phone, ${colorScheme}`);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(wide <= 1, `${path} scrolls sideways on a phone (${colorScheme}): ${wide}px`);
  }
  await context.close();
}

// The home page is in Italian: only a browser that reads none is told so.
for (const [locale, told] of [['it-IT', false], ['de-DE', true]]) {
  const context = await newContext({locale, viewport: {width: 1280, height: 900}});
  const page = await context.newPage();
  await page.goto(`${ORIGIN}/`);
  check(await page.isVisible('#langhint') === told, `a browser in ${locale} is ${told ? 'not ' : ''}told that the page is in Italian`);
  await context.close();
}

await browser.close();
server.close();

console.log(JSON.stringify({review_ms: reviewAt, first_results_ms: firstAt, all_scored_ms: doneAt, jobs_shown: shown, good,
  requests: requests.length, occupations, problems: problems.length}, null, 1));
if (problems.length) {
  console.error(problems.map((p) => `✗ ${p}`).join('\n'));
  process.exit(1);
}
console.log('✓ web app: first results in time, nothing left the site, accessible on desktop and phone, light and dark');
