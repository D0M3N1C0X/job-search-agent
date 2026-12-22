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
//     app, on the home page and on a country guide;
//   - the page scrolls sideways on a phone, or the job dialog loses keyboard focus;
//   - a cover letter is not what the person chose and wrote, or any word of it is kept on the device or sent;
//   - the summary of the results or the action bar under them does not do what it says.
import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { extname, join, normalize, resolve } from 'node:path';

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

const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript',
  '.css': 'text/css', '.json': 'application/json', '.wasm': 'application/wasm', '.zip': 'application/zip',
  '.gz': 'application/gzip', '.woff2': 'font/woff2', '.png': 'image/png', '.svg': 'image/svg+xml', '.md': 'text/markdown'};

// A static server like GitHub Pages: files as they are, .gz without Content-Encoding.
const server = createServer(async (req, res) => {
  try {
    const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname)).replace(/^(\.\.[/\\])+/, '');
    let file = join(SITE, path);
    if ((await stat(file)).isDirectory()) file = join(file, 'index.html');
    const body = await readFile(file);
    res.writeHead(200, {'Content-Type': TYPES[extname(file)] || 'application/octet-stream'});
    res.end(body);
  } catch {
    res.writeHead(404);
    res.end('not found');
  }
});
await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
const ORIGIN = `http://127.0.0.1:${server.address().port}`;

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
  await page.evaluate(axeSource);      // devtools evaluation: the page's CSP still holds for the page itself
  const result = await page.evaluate(() => window.axe.run(document, {
    runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']},
  }));
  for (const v of result.violations) {
    problems.push(`axe (${where}): ${v.id}: ${v.help} — ${v.nodes.slice(0, 3).map((n) => n.target.join(' ')).join('; ')}`);
  }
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
await axe(page, 'start, desktop');
// A file with almost no text: refused with the page's own sentence for it, not the engine's message.
await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from('Alex Rivera')});
await page.waitForSelector('#alert:not([hidden])', {timeout: 90000});
check(await page.$eval('#alert', (e) => e.textContent === window.JSA_I18N.en.cv_short),
  `a CV with no text was refused with "${await page.$eval('#alert', (e) => e.textContent)}"`);
await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(CV)});
await page.waitForSelector('#view-review:not([hidden])', {timeout: 90000});
const reviewAt = Date.now() - started;
await axe(page, 'review, desktop');
const occupations = await page.$$eval('#occ-list input:checked + label .name', (els) => els.map((e) => e.textContent));
check(occupations.length > 0, 'no occupation was suggested and checked for the test CV');
const countries = await page.$$eval('#country-list input:checked', (els) => els.map((e) => e.value));
check(countries.includes('IT'), `the CV's country was not picked (picked: ${countries})`);
const languages = await page.$$eval('#language-list .name', (els) => els.map((e) => e.textContent));
check(languages.length === 3, `three languages expected from the CV, read: ${languages}`);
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
const shown = await page.$$eval('#jobs li', (els) => els.length);
check(shown > 0, 'no job shown');
const twice = await page.$$eval('#jobs .job .where', (els) => els.map((e) => e.textContent)
  .filter((t) => /(remote|da remoto).*(remote|da remoto)\s*$/i.test(t)));
check(twice.length === 0, `the work mode is said twice: "${twice[0]}"`);
// A card says at a glance the score, why the job fits, where it goes and what it pays, or that it does not say.
const bare = await page.$$eval('#jobs .job', (els) => els.filter((e) => !['.score .n', '.where strong', '.pay'].every((s) =>
  e.querySelector(s) && e.querySelector(s).textContent.trim())).length);
const again = await page.$$eval('#jobs .job .where', (els) => els.map((e) => [...e.children].map((c) => c.textContent))
  .filter(([name, line]) => line && line.split(' · ')[0].split(', ').includes(name)).map((t) => t.join(' / ')));
check(again.length === 0, `the country is said twice: "${again[0]}"`);
check(bare === 0, `${bare} cards lack the score, the place or the pay`);
check(await page.$$eval('#jobs .why', (els) => els.length) > 0, 'no card says which skills it shares with the person');
await axe(page, 'results, desktop');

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
await page.click('[data-letter-lang="it"]');
await page.waitForFunction(() => document.querySelector('#l-sheet').innerText.includes('Gentile team di selezione'));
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
check(await page.$$eval('#jobs li', (els) => els.length) === 0 && await page.isVisible('#no-results'),
  'with nothing saved, "saved only" still lists jobs');
check(await page.$eval('#no-results-text', (e) => e.textContent === window.JSA_I18N.en.no_saved),
  'with nothing saved, the empty list does not say how to save a job');
check(await page.$eval('#filters-n', (e) => !e.hidden && e.textContent.startsWith('1')), 'the filters do not show one filter on');
await page.click('#no-results-btn');
check(await page.$$eval('#jobs li', (els) => els.length) === shown && !(await page.$eval('#f-saved', (e) => e.checked)),
  '"Show all jobs" did not bring the list back');
await page.click('#dock-saved');
await page.click('#dock-saved');
check(await page.$$eval('#jobs li', (els) => els.length) === shown, 'Saved, pressed again, did not bring the list back');
await page.$eval('#filters', (e) => { e.open = false; });
await page.click('#dock-filters');
check(await page.$eval('#filters', (e) => e.open && document.activeElement === e.querySelector('summary')),
  'Filters did not open the filters and move focus to them');
const download = page.waitForEvent('download');
await page.click('#dock-export');
check((await download).suggestedFilename().endsWith('.csv'), 'Export did not download a CSV');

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
const nothingLeft = () => {
  for (const r of requests) {
    for (const word of CV_WORDS) check(!r.url.includes(word) && !r.body.includes(word), `the CV's "${word}" left in ${r.url}`);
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
  localStorage.setItem(key, JSON.stringify({...data, visit: {seen: '2026-12-01', since: ''}}));
}, 'jsa-web');
await page.reload();
await page.waitForSelector('#jobs li', {timeout: 120000});
await page.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
const chip = await page.$('#sum-chips .new button');
check(Boolean(chip), 'no "new since your last visit" on the board after a newer feed');
if (chip) {
  const chipText = await chip.textContent();
  check(/^\d+ new since 1 Dec 2026$/.test(chipText), `the new jobs read "${chipText}"`);
  const fresh = parseInt(chipText, 10);
  check(fresh > 0 && await page.$$eval('#jobs .facts .new', (els) => els.length) > 0, 'no card is marked new');
  await chip.click();
  check(await page.$eval('#sum-chips .new button', (e) => e.getAttribute('aria-pressed')) === 'true', 'the new-jobs switch is not pressed');
  check(await page.$eval('#f-new', (e) => e.checked), 'the chip did not tick "new only" in the filters');
  const onlyNew = await page.$$eval('#jobs .job', (els) => els.every((e) => e.querySelector('.facts .new')));
  check(onlyNew, 'with "new only" a job that is not new is listed');
  const shownLine = await page.$eval('#shown', (e) => e.textContent);
  check(shownLine.endsWith(`of ${fresh}`), `the board says ${fresh} new, the list "${shownLine}"`);
  await axe(page, 'results with new jobs, desktop');
  await page.click('#sum-chips .new button');
  check(await page.$$eval('#jobs .job', (els) => els.some((e) => !e.querySelector('.facts .new'))), 'pressed again, the list stayed new only');
  const visit = await page.evaluate((key) => JSON.parse(localStorage.getItem(key)).visit, 'jsa-web');
  check(visit && visit.seen === '2026-12-08' && visit.since === '2026-12-01', `the visit kept is ${JSON.stringify(visit)}`);
}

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
check(errors.length === 0, `errors in the page: ${errors.slice(0, 3).join(' | ')}`);
await desktop.close();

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
  await sideways('start');
  await axe(mobile, `start, ${where}`);
  if (where === 'phone') {
    await mobile.setInputFiles('#cv', {name: 'cv.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF')});
    await mobile.waitForSelector('#alert:not([hidden])', {timeout: 90000});
    check(await mobile.$eval('#alert', (e) => e.textContent === window.JSA_I18N.it.cv_pdf),
      `a PDF with no text was refused with "${await mobile.$eval('#alert', (e) => e.textContent)}"`);
  }
  await mobile.fill('#title-input', 'Recruiter');
  await mobile.click('#title-form button[type=submit]');
  await mobile.waitForSelector('#view-review:not([hidden])', {timeout: 90000});
  await sideways('review');
  await axe(mobile, `review, ${where}`);
  await mobile.check('#country-list input[value="IT"]');
  await mobile.click('#review-form button[type=submit]');
  await mobile.waitForSelector('#jobs li', {timeout: 120000});
  await mobile.waitForSelector('#jobs[aria-busy="false"]', {state: 'attached', timeout: 180000});
  await sideways('results');
  await axe(mobile, `results, ${where}`);
  // Italian dates and numbers: "dell'8 dic", never "del 8"; 2.400 grouped as 21.418 is. The test feed is of 8 December.
  const feedLine = await mobile.$eval('#feed-line', (e) => e.textContent);
  check(feedLine.includes('dell’8 dic 2026'), `the feed's date reads "${feedLine}"`);
  check(!/\d{4}/.test(feedLine.replace('2026', '')), `a number of four digits or more is not grouped: "${feedLine}"`);
  const chips = await mobile.$eval('#sum-chips', (e) => e.textContent);
  check(chips.includes('all’8 dic') && !/\b0 /.test(chips), `the summary reads "${chips}"`);
  await mobile.locator('#jobs .open').first().click();
  await mobile.waitForSelector('dialog#detail[open]');
  await axe(mobile, `job dialog, ${where}`);
  await mobile.click('.d-letter');
  await mobile.waitForSelector('#l-sheet p');
  await axe(mobile, `letter, ${where}`);
  const over = await mobile.$eval('#detail', (e) => e.scrollWidth - e.clientWidth);
  check(over <= 1, `the letter scrolls sideways (${where}): ${over}px`);
  const beside = await mobile.$eval('#detail', (e) => (window.innerWidth <= 560 ? window.innerWidth - e.getBoundingClientRect().width : 0));
  check(beside === 0, `the letter leaves ${beside}px of the phone empty (${where})`);
  check(seen.length === 0, `errors in the page (${where}): ${seen.slice(0, 3).join(' | ')}`);
  await context.close();
}
await byTitle({...devices['iPhone 13']}, 'phone');
await byTitle({...devices['iPhone 13'], colorScheme: 'dark'}, 'phone, dark');
await byTitle({viewport: {width: 1280, height: 900}, colorScheme: 'dark'}, 'desktop, dark');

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

await browser.close();
server.close();

console.log(JSON.stringify({review_ms: reviewAt, first_results_ms: firstAt, all_scored_ms: doneAt, jobs_shown: shown, good,
  requests: requests.length, occupations, problems: problems.length}, null, 1));
if (problems.length) {
  console.error(problems.map((p) => `✗ ${p}`).join('\n'));
  process.exit(1);
}
console.log('✓ web app: first results in time, nothing left the site, accessible on desktop and phone, light and dark');
