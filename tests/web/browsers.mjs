// The way from a CV to a letter, in the browsers people have: Firefox and Safari's engine, on a desktop and a phone.
//
//   BROWSERS=firefox,webkit node tests/web/browsers.mjs SITE_DIR [SCREENSHOTS_DIR]
//
// e2e.mjs checks everything in Chromium. This checks that the same way works where the engine, the files and the
// layout are another browser's: the CV is read, jobs come, one opens, makes its ticket and is found again from its link,
// a letter is written and saved as a Word file, the weekly reminder downloads, the job saved is still there after a
// reload, nothing scrolls sideways, no error.
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';
import { serve } from './serve.mjs';

const playwright = createRequire(import.meta.url)('playwright');
const SITE = resolve(process.argv[2] || '_site');
const SHOTS = process.argv[3] && resolve(process.argv[3]);
const NAMES = (process.env.BROWSERS || 'firefox,webkit').split(',');
const PHONES = {firefox: {viewport: {width: 412, height: 839}, hasTouch: true}, webkit: playwright.devices['iPhone 13'],
  chromium: playwright.devices['Pixel 7']};
const CV = `Elena Prova
HR Business Partner
Milano, Italia · elena.prova@example.org

ESPERIENZA
HR Business Partner Mar 2021 – Presente
Fabbrica Esempio S.p.A. · Milano
- Partnered with three plant directors on organisation design and employee relations
HR Generalist Gen 2018 – Feb 2021
Esempio Servizi · Milano
- Handled 140 employee relations cases a year

COMPETENZE
Employee relations · Workforce planning · Change management · Labour law

LINGUE
Italiano madrelingua · Inglese C1 · Tedesco B1
`;

const { server, origin } = await serve(SITE);
const problems = [];

async function journey(name, form, options) {
  const where = `${name}, ${form}`;
  const check = (ok, what) => { if (!ok) problems.push(`${where}: ${what}`); };
  const browser = await playwright[name].launch();
  const context = await browser.newContext({...options, locale: 'it-IT', acceptDownloads: true});
  await context.route(/^https:\/\/[^/]*\.goatcounter\.com\//, (route) => route.fulfill({status: 200, body: ''}));
  const page = await context.newPage();
  page.on('pageerror', (e) => check(false, `error on the page: ${e}`));
  // In WebKit Playwright puts a <style> of its own in the page before a screenshot, and the page's policy refuses it, as it
  // should. That message is let through while a screenshot is being taken; at any other time it is the app's.
  let shooting = false;
  const shoot = async (view) => {
    if (!SHOTS) return;
    shooting = true;
    await page.screenshot({path: join(SHOTS, `${name}-${form}-${view}.png`)});
    shooting = false;
  };
  page.on('console', (m) => {
    if (m.type() !== 'error' || (shooting && m.text().startsWith('Refused to apply a stylesheet'))) return;
    check(false, `error in the console: ${m.text()}`);
  });
  const narrow = async (view) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    check(content <= screen, `${view} is ${content}px wide on a screen of ${screen}px`);
    await shoot(view);
  };
  const saved = async (press, pattern) => {
    const [file] = await Promise.all([page.waitForEvent('download', {timeout: 20000}), press()]);
    check(pattern.test(file.suggestedFilename()), `downloaded as ${file.suggestedFilename()}`);
  };
  const started = Date.now();
  const times = {};
  try {
    await page.goto(`${origin}/app/`);
    await page.waitForSelector('#board-rows .dep', {timeout: 20000});
    times.board = Date.now() - started;
    await narrow('start');
    await page.setInputFiles('#cv', {name: 'cv.txt', mimeType: 'text/plain', buffer: Buffer.from(CV)});
    await page.waitForSelector('#view-review:not([hidden])', {timeout: 120000});
    times.cv_read = Date.now() - started;
    check(await page.$$eval('#occ-list input:checked', (els) => els.length) > 0, 'no job was suggested for the CV');
    check(await page.$$eval('#language-list .name', (els) => els.length) === 3, 'the three languages of the CV were not read');
    await narrow('review');
    await page.click('#review-form button[type=submit]');
    await page.waitForSelector('#jobs li', {timeout: 120000});
    times.first_results = Date.now() - started;
    await page.waitForSelector('#jobs[aria-busy="false"] li', {timeout: 180000});
    times.all_results = Date.now() - started;
    check(await page.$$eval('#jobs .s-pass', (els) => els.length) > 0, 'no good match');
    check(!await page.isVisible('#alert'), `the page says "${await page.textContent('#alert')}"`);
    await narrow('results');
    await saved(() => page.click('#remind-ics'), /\.ics$/);
    const job = await page.$eval('#jobs .job', (e) => ({id: e.querySelector('.open').dataset.id, title: e.querySelector('.open').textContent, to: e.querySelector('.trip').dataset.country}));
    await page.locator('#jobs .open').first().click();
    await page.waitForSelector('dialog#detail[open]');
    await narrow('job');
    // As a ticket to send: drawn by this browser too, with the board's graphite, the red and the white of the paper on it.
    await page.click('#d-send');
    await page.waitForSelector('#send[open]');
    await narrow('ticket');
    await saved(() => page.click('#send-save'), /^abroadway-.*\.png$/);
    const inks = await page.$eval('#send-card', (card) => {
      const {data} = card.getContext('2d').getImageData(540, 0, 1, card.height);
      const seen = (r, g, b) => data.some((_, i) => i % 4 === 0 && Math.abs(data[i] - r) + Math.abs(data[i + 1] - g) + Math.abs(data[i + 2] - b) < 12);
      return {graphite: seen(28, 31, 38), red: seen(215, 38, 30), white: seen(255, 255, 255)};
    });
    check(inks.graphite && inks.red && inks.white, `the ticket is drawn with ${JSON.stringify(inks)}`);
    await page.click('#send-x');
    await page.waitForSelector('#send', {state: 'hidden'});
    // Its link, in a page of its own: the job is there before any engine.
    const got = await context.newPage();
    await got.goto(`${origin}/app/#offer=${job.id}&in=${job.to}&job=${encodeURIComponent(job.title)}`);
    await got.waitForSelector('#detail[open] .description', {timeout: 20000});
    check(await got.textContent('#d-title') === job.title, `the link of "${job.title}" opens "${await got.textContent('#d-title')}"`);
    await got.close();
    await page.click('#d-body [data-tile="save"]');
    await page.waitForSelector('#d-body [data-tile="save"][aria-pressed="true"]');
    await page.click('.d-letter');
    await page.fill('#l-why', 'Conosco i vostri frutteti.');
    await narrow('letter');
    // On a phone the letter is behind its tab, beside the form on a desktop.
    if (form === 'phone') await page.click('[data-turn="read"]');
    await page.waitForSelector('#l-sheet p');
    check((await page.$eval('#l-sheet', (e) => e.innerText)).includes('Conosco i vostri frutteti.'), 'the letter does not show what was written');
    await narrow('sheet');
    await saved(() => page.click('#l-docx'), /\.docx$/);
    // Back is a step back: it closes the job, and the list is where it was.
    await page.goBack();
    await page.waitForFunction(() => !document.querySelector('#detail').open && !document.querySelector('#view-results').hidden, null, {timeout: 20000});
    await page.goto(`${origin}/app/`);
    // A search kept from the visit before opens on its results.
    await page.waitForSelector('#jobs .job', {timeout: 120000});
    const kept = await page.evaluate(() => Object.values({...localStorage}).map((v) => Object.keys(JSON.parse(v).saved || {}).length));
    check(kept.includes(1), `one job was saved, and after a reload the browser holds ${kept}`);
  } catch (error) {
    check(false, `stopped after ${Date.now() - started} ms: ${String(error).split('\n')[0]}`);
    await shoot('stopped').catch(() => {});
  }
  console.log(where, JSON.stringify(times));
  await browser.close();
}

for (const name of NAMES) {
  await journey(name, 'desktop', {viewport: {width: 1280, height: 900}});
  await journey(name, 'phone', PHONES[name]);
}
server.close();
if (problems.length) {
  console.error(problems.map((p) => `✗ ${p}`).join('\n'));
  process.exit(1);
}
console.log(`✓ from a CV to a letter in ${NAMES.join(' and ')}, on a desktop and a phone`);
