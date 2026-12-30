/* The web app: a CV in, the open jobs that fit it out, in the browser.

   The page holds the interface; worker.js runs the project's Python engine in Pyodide and does all the
   reading and scoring. What the page keeps on the device (when the person allows it) is in `saved()`:
   the choices the search starts from, never the CV. No inline handlers or styles: the page's CSP
   forbids them. */
(() => {
'use strict';

const I18N = window.JSA_I18N;
const LOCALES = {it: 'it-IT', en: 'en-GB', de: 'de-DE', fr: 'fr-FR', es: 'es-ES', pl: 'pl-PL'};
const STORE = 'jsa-web';
const MAX_BYTES = 10 * 1024 * 1024;
const CV_FILES = ['pdf', 'docx', 'doc', 'odt', 'rtf', 'txt', 'md'];         // READABLE in jsa/cvimport.py
const PHOTOS = ['jpg', 'jpeg', 'png', 'heic', 'heif', 'webp', 'gif', 'tif', 'tiff', 'bmp'];
const MAX_OCCUPATIONS = 4;
const PAGE = 40;
const BOARD_ROWS = [6, 4];      // jobs the first screen's board shows at a time: beside the search, and under it
const BOARD_FLAPS = [12, 5];    // the flaps a row has for the job and for its number (tools/build_board.py)
// Where an application stands, in the order it moves. Kept on the device under these names: do not rename them.
const STAGES = ['sent', 'reply', 'interview', 'offer', 'closed'];
// Abroadway is for people in Italy who want to work abroad: there a search starts, and the board, leave Italy out until asked.
const HOME = 'IT';
// The moving guides of the site (relocation/guides), by country: what a contract, a home and the tax office ask for there.
const GUIDES = {AT: 'austria', BE: 'belgio', BG: 'bulgaria', CH: 'svizzera', CZ: 'cechia', DE: 'germania', EE: 'estonia', ES: 'spagna', FR: 'francia',
  HR: 'croazia', HU: 'ungheria', IE: 'irlanda', LT: 'lituania', LU: 'lussemburgo', LV: 'lettonia', NL: 'paesi-bassi', PL: 'polonia', PT: 'portogallo',
  RO: 'romania', SI: 'slovenia', SK: 'slovacchia'};
const PAY_HOW = 'https://github.com/D0M3N1C0X/job-search-agent/blob/main/relocation/PAY_LEVELS.md';
const ENDS = ['yes', 'no', 'none', 'me'];      // how an application closed: accepted, refused, never answered, given up
const NOTE_MAX = 2000;
const DATES_SHOWN = 5;          // of the dates to come, on the board of the applications
const QUIET_DAYS = 10;          // days without a step before a nudge, as the desktop app has it (follow_up_days)
const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2', 'native'];
const LANGUAGE_CODES = ['en', 'it', 'de', 'fr', 'es', 'pt', 'nl', 'pl', 'ro', 'cs', 'sk', 'hu', 'el', 'sv', 'da',
  'fi', 'no', 'bg', 'hr', 'sl', 'lt', 'lv', 'et', 'ga', 'mt', 'uk', 'ru', 'tr', 'ar', 'zh', 'ja', 'ko', 'hi'];
// The names the scorer writes in its reasons ("requires German at ~C1"), to show them in the page's language.
// Why the engine refused a CV (REASONS in jsa/cvimport.py), as a whole sentence in the page's language.
const CV_REFUSED = {missing: 'cv_missing', too_large: 'cv_too_big', broken: 'cv_broken', protected: 'cv_password',
  pdf_unreadable: 'cv_pdf', unsupported: 'cv_type', too_short: 'cv_short', unreadable: 'cv_failed'};
// The platforms the employers' jobs pages run on (jsa/sources/ats.py), written as their makers write them.
const PLATFORMS = {greenhouse: 'Greenhouse', lever: 'Lever', ashby: 'Ashby', smartrecruiters: 'SmartRecruiters',
  recruitee: 'Recruitee', workable: 'Workable', personio: 'Personio', workday: 'Workday',
  teamtailor: 'Teamtailor'};
// The filters as a first visit has them: what "Clear the filters" goes back to. The order of the list is not a filter.
const PHONE = '(max-width: 560px)';
const COMPARED = 3;           // jobs side by side, at most
const TOWNS_FIRST = 8;        // of the towns with work for two, how many are shown at once
const OPENED_KEPT = 500;      // of the jobs opened, the last ones are remembered
const FILTERS_CLEAR = {level: 'review', country: '', pay: '', lang: '', mode: '', occ: '', search: '', saved: false, fresh: false, gap: ''};
// The least a year an offer may pay, as the filter lists it: only the steps that would leave some offers out are shown.
const PAY_STEPS = [20000, 25000, 30000, 35000, 40000, 50000, 60000, 80000, 100000, 150000];
const ENGLISH_NAMES = {english: 'en', german: 'de', french: 'fr', dutch: 'nl', polish: 'pl', spanish: 'es',
  italian: 'it', portuguese: 'pt', swedish: 'sv', danish: 'da', czech: 'cs', hungarian: 'hu', romanian: 'ro',
  finnish: 'fi', greek: 'el', norwegian: 'no', japanese: 'ja', chinese: 'zh', mandarin: 'zh', korean: 'ko',
  arabic: 'ar', hebrew: 'he', turkish: 'tr', russian: 'ru', ukrainian: 'uk', hindi: 'hi'};

const $ = (sel, root = document) => root.querySelector(sel);
const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const child of children.flat(Infinity)) {
    if (child != null && child !== false) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
};
const SVG = 'http://www.w3.org/2000/svg';
const ICONS = {
  send: 'M12 15V4M8 7.5l4-4 4 4M7 11.5H5V20h14v-8.5h-2',
  save: 'M6 4h12v16l-6-4-6 4z',
  more: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM12 8v8M8 12h8',
  less: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM8 12h8',
  open: 'M14 4h6v6M20 4l-9 9M19 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h4',
  fits: 'M5 12.5l4.5 4.5L19 7.5',
  stop: 'M12 3l10 18H2zM12 10v5M12 18h.01',
  letter: 'M3 6h18v12H3zM3 7l9 7 9-7',
  talk: 'M4 5h16v11h-8l-5 4v-4H4zM8 9h8M8 12.5h5',
  back: 'M20 12H5M11 6l-6 6 6 6',
  fold: 'M6 9l6 6 6-6',
  lang: 'M4 5h16v11H10l-5 4v-4H4z',
  date: 'M4 6h16v14H4zM4 10.5h16M8 3.5v4M16 3.5v4',
  note: 'M5 4h14v16H5zM8.5 9h7M8.5 12.5h7M8.5 16h4',
  compare: 'M4 5h6v14H4zM14 5h6v14h-6z',
  find: 'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0zM15.5 15.5L21 21',
};
function icon(name, filled = false) {
  const svg = document.createElementNS(SVG, 'svg');
  const attrs = {viewBox: '0 0 24 24', fill: filled ? 'currentColor' : 'none', stroke: 'currentColor', 'stroke-width': '2',
    'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', focusable: 'false'};
  for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, v);
  const path = document.createElementNS(SVG, 'path');
  path.setAttribute('d', ICONS[name]);
  svg.append(path);
  return svg;
}
// Posting URLs are written by strangers: only http(s) links are followed.
const safeUrl = (u) => (/^https?:\/\//i.test(u || '') ? u : '');
// A stored date as YYYY-MM-DD, or '' for anything else a device might hold.
const day10 = (v) => (/^\d{4}-\d{2}-\d{2}/.test(String(v || '')) ? String(v).slice(0, 10) : '');

/* ------------------------------------------------------------- state */
// One person's list and everything the page holds about it. Two people leaving together have one each: S holds the one
// being looked at (S.side), S.aside the other (turnSide).
const emptyList = () => ({
  // The jobs of the list; `everything` when the ones that do not fit are in it too. How many were read.
  rows: [], everything: false, analysed: 0, tracks: [], scoring: false, runId: 0,
  called: {},                // the jobs searched, by the classification's name: what the person calls them
  gaps: null,                // what would open more jobs: the engine's count, once the list is done
  filters: {...FILTERS_CLEAR, sort: 'score'}, limit: PAGE, marksChanged: 0,
  order: [],                 // the list's jobs in its order, for going from one to the next
});
const HALF = Object.keys(emptyList());

const S = {
  ...emptyList(),
  // Who leaves with the person: {title, choices, languages, years, skills, has, marks, close}, or null. `tab` is what the
  // results show, one's list or both together; `both` the towns with work for the two, `town` the one open.
  other: null, side: 'me', aside: null, tab: 'me',
  both: null, bothOf: '', bothCountry: '', town: '', towns: TOWNS_FIRST, turn: 0,
  draft: null,               // the same facts while they are being changed (#partner)
  lang: pickLang(),
  unfolded: new Set(),       // the cards whose other towns are open
  opened: new Set(),         // the jobs the person has opened, kept with the search: a card says so
  compare: [],               // the jobs put side by side, by id: in this page's memory alone
  compareNext: '',           // the fourth, waiting for one of the three to go
  compareBack: false,        // a job opened from the comparison goes back to it
  ready: false, build: {}, feed: null,
  remember: true,
  // What the search starts from. No years: nobody has said how many, and no job is turned down for asking some.
  settings: {countries: [], abroad: false, remote: true, languages: [], years: null, city: '', skills: [], has: [], occupations: [], marks: {}},
  choices: [],            // occupations offered in the review: {code, name, titles, skills, checked}
  read: null,             // what the CV gave, for the review
  asked: '',              // the job just typed, while the engine looks up which one it is
  here: new Set(),        // which of the saved and applied-for jobs are among those read
  saved: {},
  // The feed's date the last time a list was shown here (seen), and the one before (since): a job first seen
  // after `since` is new to this device. Dates only, no job ids: the device learns no more than it already keeps.
  visit: {seen: '', since: ''},
  // Where each application stands, by posting: {title, company, url, country, location, steps: [{s, d}]}, and what the
  // person writes about it (EXTRAS). What they mark and nothing else, on this device alone.
  apps: {}, undo: null,
  tracking: new Set(),       // the applications whose notes and dates are open in the list
  trackOpen: '',             // and the one in the opened job
  // The moves being planned, by country (plan.js), on this device alone; the one on the screen, and the job it was opened from.
  plans: {}, plan: '', planJob: null, planFrom: 'start',
  // The interviews being prepared, by posting (interview.js): what the person writes, on this device alone, as long as the job is followed.
  preps: {}, prepFrom: 'apps',
  away: navigator.onLine === false, waiting: false,      // no network; and a search that starts again when it is back (phone.js)
  unsaved: {},               // what was written about a job taken off the saved ones, for the tap that puts it back
  board: null, boardFrom: 0,
  // Letters being written, by language and posting, the language each was last read in, and who signs them: in
  // this page's memory, never on the device.
  letters: {}, letterLang: {}, signature: {me: {}, other: {}},
  resumes: {}, resumeLang: {},         // the CVs being put together, one a posting (resume.js): in this page alone
  opener: null,
  step: 0, arriving: false, // where the screen is in the browser's history; arriving from a link or a last visit, the results are the first
  passing: false,           // a step of the history gone over without stopping
  shown: null,              // the job open now, {p, row}: what its ticket says
  sending: null,            // its ticket: {url, text, name, file}
  after: null,              // what comes once an offer received is closed: the last visit's search, when there is one
};

/* ------------------------------------------------------- two people */
const half = (side) => (side === S.side ? S : S.aside);
// The list of one or of the other becomes the one the page reads and writes.
function turnSide(side) {
  if (side === S.side || !S.aside) return;
  const now = Object.fromEntries(HALF.map((key) => [key, S[key]]));
  Object.assign(S, S.aside, {side});
  S.aside = now;
}
// Whose languages, years, skills and marks count for the list being looked at.
const person = () => (S.side === 'other' ? S.other : S.settings);
const askOf = (cmd, args = {}, transfer = []) => ask(cmd, {...args, other: S.side === 'other'}, transfer);
const busy = () => S.scoring || Boolean(S.aside && S.aside.scoring);
// The jobs chosen among the ones offered.
const picked = (choices) => choices.filter((c) => c.checked);

function newOther(title) {
  return {title, choices: [], languages: null, years: null, skills: [], has: [], marks: {}, close: []};
}

function setOther(other) {
  turnSide('me');
  S.other = other;
  S.aside = other ? S.aside || emptyList() : null;
  S.tab = other ? 'both' : 'me';
  Object.assign(S, {both: null, bothOf: ''});
}

function pickLang() {
  const asked = new URLSearchParams(location.search).get('lang');
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem(STORE) || '{}').lang; } catch { stored = null; }
  const browser = (navigator.language || 'en').slice(0, 2).toLowerCase();
  return [asked, stored, browser, 'en'].find((l) => l && I18N[l]) || 'en';
}

// Italian drops the article's vowel before a day that starts with one: "dell'8 dic", "all'11", "l'1", never "del 8".
const ELIDED = {il: 'l’', al: 'all’', dal: 'dall’', del: 'dell’', nel: 'nell’', sul: 'sull’'};
const elide = (text) => text.replace(/(^|[\s(])(il|al|dal|del|nel|sul) (1|8|11)(?= \p{L})/gu, (_, before, article, n) => `${before}${ELIDED[article]}${n}`);
const T = (key, vars = {}) => {
  const text = String((I18N[S.lang] || I18N.en)[key] ?? I18N.en[key] ?? key).replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ''));
  return S.lang === 'it' && 'date' in vars ? elide(text) : text;
};
// "il 24%" but "l’8%" and "l’11%": the article goes by how the figure is said.
const withArticle = (n) => (/^(1|11|8\d?)$/.test(String(n)) ? `l’${n}` : `il ${n}`);
const locale = () => LOCALES[S.lang] || 'en-GB';
// Italian writes 2.400 as it writes 21.418: the browser's default leaves four-digit numbers ungrouped there.
const grouping = () => (S.lang === 'it' ? {useGrouping: 'always'} : {});
const num = (n) => new Intl.NumberFormat(locale(), grouping()).format(n);
const euros = (n) => new Intl.NumberFormat(locale(), {style: 'currency', currency: 'EUR', maximumFractionDigits: 0, ...grouping()}).format(n);
// "50.900–80.500 €", the currency said once, where the browser can; "€50.900–€80.500" where it cannot.
const euroRange = (low, high) => {
  const f = new Intl.NumberFormat(locale(), {style: 'currency', currency: 'EUR', maximumFractionDigits: 0, ...grouping()});
  return f.formatRange ? f.formatRange(low, high).replace(/\s*[–-]\s*/, '–') : `${f.format(low)}–${f.format(high)}`;
};
const day = (iso) => {
  const d = new Date(`${String(iso).slice(0, 10)}T12:00:00Z`);
  return Number.isNaN(d.getTime()) ? String(iso) : new Intl.DateTimeFormat(locale(), {dateStyle: 'medium'}).format(d);
};
let regionNames = null, languageNames = null;
const country = (code) => {
  try { regionNames = regionNames || new Intl.DisplayNames([locale()], {type: 'region'}); return regionNames.of(code) || code; } catch { return code; }
};
const englishNames = new Intl.DisplayNames(['en'], {type: 'region'});
const englishCountry = (code) => { try { return code ? englishNames.of(code) : ''; } catch { return ''; } };
const language = (code) => {
  try { languageNames = languageNames || new Intl.DisplayNames([locale()], {type: 'language'}); return languageNames.of(code) || code; } catch { return code; }
};

/* ------------------------------------------------------------- saving */
function saved() {
  const other = S.other && {...S.other, close: undefined, choices: picked(S.other.choices).map(({code, name, own}) => ({code, name, own}))};
  const {countries, abroad, remote, languages, years, city, skills, has, occupations, marks} = S.settings;
  return {v: 1, lang: S.lang, remember: true, filters: {...half('me').filters, gap: ''}, other, saved: S.saved, apps: S.apps, plans: S.plans, preps: followedPreps(), visit: S.visit, opened: [...S.opened].slice(-OPENED_KEPT),
    settings: {countries, abroad, remote, languages: languages.map(({code, level}) => ({code, level})), years, city, skills, has, occupations, marks},
    names: Object.fromEntries(picked(S.choices).map((c) => [c.code, c.name])),
    own: Object.fromEntries(picked(S.choices).filter((c) => c.own).map((c) => [c.code, c.own]))};
}

// Who leaves with the person, as a device holds it: whatever is not as this version writes it is left out.
function cleanOther(kept) {
  if (!kept || typeof kept !== 'object') return null;
  const list = (v) => (Array.isArray(v) ? v : []);
  const text = (v) => (typeof v === 'string' ? v.slice(0, 120) : '');
  const choices = list(kept.choices).filter((c) => c && c.code).map((c) => ({code: String(c.code), name: text(c.name) || String(c.code), own: text(c.own), checked: true}));
  if (!choices.length && !text(kept.title).trim()) return null;
  return {...newOther(text(kept.title)), choices, years: Number.isInteger(kept.years) ? kept.years : null,
    languages: Array.isArray(kept.languages) ? kept.languages.filter((l) => l && l.code && LEVELS.includes(l.level)).map(({code, level}) => ({code, level})) : null,
    skills: list(kept.skills).map(String), has: list(kept.has).map(String), marks: kept.marks && typeof kept.marks === 'object' ? kept.marks : {}};
}

function persist() {
  try {
    if (S.remember) localStorage.setItem(STORE, JSON.stringify(saved()));
    else localStorage.setItem(STORE, JSON.stringify({v: 1, lang: S.lang, remember: false}));
  } catch { /* private mode: nothing is kept, which is fine */ }
  phone.sync();
}

// The filters as this version has them, whatever kept them. "New only" is for the visit it was ticked in, and a number of
// "What you lack" for the search it was counted on: the next visit starts from the whole list.
function cleanFilters(kept) {
  const old = kept || {};
  const f = {...FILTERS_CLEAR, sort: 'score'};
  for (const [key, usual] of Object.entries(f)) if (typeof old[key] === typeof usual) f[key] = old[key];
  if (old.minPay || old.pay === true) f.pay = String(old.minPay || 'stated');     // two controls until December 2026, one since
  return Object.assign(f, {fresh: false, gap: ''});
}

function restore() {
  try {
    const data = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (data && data.v === 1 && data.remember === false) S.remember = false;     // said once, it holds
    if (!data || data.v !== 1 || !data.remember || !data.settings) return false;
    Object.assign(S.settings, data.settings);
    S.countriesAll = !S.settings.countries.length && !S.settings.abroad;
    S.filters = cleanFilters(data.filters);
    setOther(cleanOther(data.other));
    S.saved = data.saved || {};
    S.apps = cleanApps(data.apps);
    S.plans = window.JSA_PLAN.clean(data.plans);
    S.preps = window.JSA_INTERVIEW.clean(data.preps);
    const visit = data.visit || {};
    S.visit = {seen: day10(visit.seen), since: day10(visit.since)};
    S.opened = new Set((Array.isArray(data.opened) ? data.opened : []).map(String).slice(-OPENED_KEPT));
    S.choices = (S.settings.occupations || []).map((code) => ({code, name: (data.names || {})[code] || code, own: (data.own || {})[code] || '', checked: true, titles: [], skills: []}));
    return S.settings.occupations && S.settings.occupations.length > 0;
  } catch {
    return false;
  }
}

/* -------------------------------------------------------------- worker */
// The engine weighs some seven megabytes. It is fetched at the first sign that someone will use it (wire(): the title
// field, the CV button, a file dragged over the page) or for a search picked up from the last visit, never for who only
// looks at the board. ask() starts it in any case.
let worker = null;
let seq = 0;
const pending = new Map();
function ask(cmd, args = {}, transfer = []) {
  return new Promise((resolve, reject) => {
    if (S.away && !worker) { reject(new Error('away')); return; }
    const id = ++seq;
    pending.set(id, {resolve, reject});
    startEngine().postMessage({id, cmd, args}, transfer);
  });
}

function startEngine() {
  if (worker) return worker;
  worker = new Worker('worker.js', {type: 'module'});
  worker.onmessage = onEngine;
  worker.onerror = (event) => engineFailed(event.message || 'worker');
  return worker;
}

// At the first sign that someone will use it. Not with no network: it would only fail.
const warm = () => { if (!S.away) startEngine(); };
// Something could not be done: for want of a network, or for what the engine says.
const failed = (e) => { if (S.away) { say(''); phone.refuse(); } else fail(T('error', {msg: e.message})); };

// No engine, no search: whoever was waiting for one is told, on the first screen, rather than left to a board that turns.
// The next to ask starts another.
async function engineFailed(msg) {
  const searched = S.autostart;
  if (!S.ready && worker) { worker.terminate(); worker = null; }
  const there = await phone.check();
  if (!S.ready && !worker) {
    for (const {reject} of pending.values()) reject(new Error(msg));
    pending.clear();
  }
  Object.assign(S, {asked: '', scoring: false, autostart: false, waiting: !there && searched});
  if (S.aside) S.aside.scoring = false;
  if (S.view === 'results' && !half('me').analysed) show('start', 'instead');
  if (there) fail(T('engine_failed', {msg}));
  else { say(''); phone.strip(); }
}

function onEngine(event) {
  const m = event.data;
  if (m.type === 'result') {
    const p = pending.get(m.id);
    pending.delete(m.id);
    if (p) (m.ok ? p.resolve(m.result) : p.reject(new Error(m.error)));
  } else if (m.type === 'status') {
    onStatus(m);
  } else if (m.type === 'progress') {
    onProgress(m);
  } else if (m.type === 'partial' && ofRun(m)) {
    Object.assign(half(ofRun(m)), {rows: m.rows, analysed: m.scored});
    if (S.other && half('other').analysed) readBoth();
    inPlace(() => renderResults(busy()));
  }
}

// Whose list a message of the engine is about: '' for a search since replaced.
const ofRun = ({id, other}) => { const side = other ? 'other' : 'me'; return half(side) && half(side).runId === id ? side : ''; };

function onStatus(m) {
  if (m.stage === 'ready') {
    S.ready = true;
    S.build = m.build || {};
    S.feed = m.feed;
    say(T('engine_ready'));
    renderFoot();
    renderFeedNote();
    renderWhere();
    if (S.autostart) { S.autostart = false; run(S.view !== 'results'); }
  } else if (m.stage === 'failed') {
    engineFailed(m.error);
  } else if (m.stage === 'loading') {
    say(T('engine_loading'));
  }
}

function onProgress(m) {
  const side = ofRun(m);
  if (!side) return;
  renderWait();
  const whose = S.other ? `${sideName(side)}: ` : '';
  if (m.stage === 'feed') progress(T('loading_jobs'));
  else progress(whose + T(m.stage === 'rest' ? 'scoring_rest' : 'scoring', {done: num(m.read), total: num(m.near)}), m.read, m.near);
}

// The line under the count, while the engine reads: how far it is, or only that it is at work.
function progress(text, done = null, total = 1) {
  $('#progress-label').textContent = text;
  if (done === null) { $('#progress').removeAttribute('value'); return; }
  $('#progress').max = Math.max(1, total);
  $('#progress').value = done;
}

// While the engine reads, the progress takes the place of the summary's chips. Before the first job is found the page
// says what is being read, keeps back the controls that act on a list, and the board turns.
const waits = () => (S.tab === 'both' ? busy() && !S.both : S.scoring && !S.rows.length);
function renderWait() {
  const waiting = waits();
  const working = S.tab === 'both' ? busy() : S.scoring;
  $('#view-results').classList.toggle('waiting', waiting);
  $('#progress-box').hidden = !working;
  $('#sum-chips').hidden = working;
  const note = $('#progress-note');
  note.hidden = !waiting || !S.feed || !S.feed.postings;
  note.textContent = note.hidden ? '' : T('waiting', {postings: num(S.feed.postings), boards: num((S.feed.boards || {}).ok || 0)});
  turnGhosts(waiting && S.view === 'results');
}

// Three cards still to come, their flaps going through the countries being read.
const STILL = '(prefers-reduced-motion: reduce)';
let ghosts = 0;
function turnGhosts(on) {
  if (!on) { clearInterval(ghosts); ghosts = 0; return; }
  const box = $('#ghosts');
  if (!box.children.length) {
    box.append(...[1, 2, 3].map(() => el('div', {class: 'ghost'}, el('i', {class: 'g-mark'}),
      el('div', {class: 'g-body'}, el('i', {class: 'g-title'}), el('i', {class: 'g-line'})), el('div', {class: 'g-trip'}, codeFlaps('EU'), el('i', {class: 'g-place'}), el('i', {class: 'g-pay'})))));
  }
  if (ghosts || window.matchMedia(STILL).matches) return;
  let turn = 0;
  ghosts = setInterval(() => {
    const read = hasFeed() ? (searched().length ? searched() : Object.keys(S.feed.countries).filter((c) => c !== 'remote')) : ['EU'];
    const code = codeFlaps(read[turn % read.length]);
    code.classList.add('turn');
    box.children[turn % 3].querySelector('.dep-code').replaceWith(code);
    turn += 1;
  }, 240);
}

/* ------------------------------------------------------------ messages */
// `quiet`: the page shows the same thing already; said to who listens to it, it takes no room.
function say(text, quiet = S.view === 'results' && S.scoring) {
  $('#status').classList.toggle('quiet', quiet);
  $('#status').textContent = text;
}
function fail(text) {
  const box = $('#alert');
  box.textContent = text;
  box.hidden = false;
}
function clearAlert() { $('#alert').hidden = true; $('#alert').textContent = ''; }

const VIEWS = ['start', 'review', 'results', 'apps', 'plan', 'prep'];
const leftAt = {};              // how far down each screen was when it was left
// `how`: '' is a step on from this screen, 'instead' takes its place, 'back' is where the browser's own button led.
function show(view, how = '') {
  const from = S.view;
  if (from) leftAt[from] = window.scrollY;
  for (const v of VIEWS) $(`#view-${v}`).hidden = v !== view;
  S.view = view;
  $('#nav-apps').setAttribute('aria-pressed', String(view === 'apps'));
  $('#view-' + view).classList.toggle('comes', Boolean(from) && from !== view);
  if (how !== 'back' && view !== from) stepOn(standing(), how === 'instead' || !from || S.arriving);
  S.arriving = false;
  if (view === 'start') { renderWhere(); renderPairField(); }
  if (view !== 'results') turnGhosts(false);
  const heading = view === 'start' ? null : $(`#h-${view}`);
  if (heading) heading.focus({preventScroll: true});
  window.scrollTo(0, (how === 'back' && leftAt[view]) || 0);
  phone.strip();
}

/* ------------------------------------------------------------- history */
// Every screen, and a job or the filters open over it, is a step of the browser's history: "back" on a phone closes the
// job or goes to the screen before, and does not leave the app with the search in it.
const standing = () => ({view: S.view, ...(S.view === 'plan' ? {plan: S.plan} : S.view === 'prep' ? {prep: interviews.id()} : {})});
function stepOn(state, instead = false) {
  S.step = instead ? S.step : S.step + 1;
  history[instead ? 'replaceState' : 'pushState']({...state, n: S.step}, '');
}

// One takes the place of another; `above`, it opens over it, and "back" closes it alone.
function openOver(dialog, above = false) {
  if (!dialog.open) dialog.showModal();
  if ((history.state || {}).open !== dialog.id) stepOn({...standing(), open: dialog.id}, !above && Boolean((history.state || {}).open));
}

// Closed by hand: its step stays behind as one more of what is under it, passed over on the way back.
function closedOver(dialog) {
  if ((history.state || {}).open !== dialog.id) return;
  const under = $('dialog[open]');
  stepOn(under ? {...standing(), open: under.id} : standing(), true);
}

function onHistory(event) {
  const {view = 'start', open = '', n = 0} = event.state || {};
  const back = n < S.step;
  S.step = n;
  if (S.passing) { S.passing = false; return; }
  // "Forward" to a ticket since closed: it is not opened again, and the page stays where it was.
  if (open === 'send' && !$('#send').open) { S.passing = true; history.back(); return; }
  const over = [...document.querySelectorAll('dialog[open]')].filter((dialog) => dialog.id !== open);
  over.forEach((dialog) => dialog.close());
  if (over.length && view === S.view) return;
  if (view === S.view) { history[back ? 'back' : 'forward'](); return; }
  show(stillThere(view), 'back');
  if (S.view === 'results') renderList();
  else if (S.view === 'apps') renderApps();
  else if (S.view === 'review') renderReview();
  else if (S.view === 'plan') { S.plan = event.state.plan; planner.render(S.plan); }
  else if (S.view === 'prep') interviews.render(event.state.prep);
}

// The screen asked for, or the first one where there is no list or review to show: erased from the device in the
// meantime, or never read. A search about to be read again behind another screen (standAgain) counts as there.
const stillThere = (view) => ((view === 'results' && !half('me').analysed && !busy() && !S.autostart) || (view === 'review' && !S.choices.length) ? 'start' : view);
function renderList() {
  if (S.autostart) setOut();
  renderResults(busy());
}

// Out of a screen that opened over another, by its own button.
function goBackTo(view) {
  if (view === 'apps') renderApps();
  show(stillThere(view));
  if (S.view === 'results') renderList();
}

/* ------------------------------------------------------------ language */
function applyLang() {
  document.documentElement.lang = S.lang;
  regionNames = null;
  languageNames = null;
  document.title = `${T('title')} · Abroadway`;
  document.querySelectorAll('[data-i18n]').forEach((node) => { node.textContent = T(node.dataset.i18n); });
  document.querySelectorAll('[data-i18n-ph]').forEach((node) => { node.placeholder = T(node.dataset.i18nPh); });
  document.querySelectorAll('[data-i18n-aria]').forEach((node) => { node.setAttribute('aria-label', T(node.dataset.i18nAria)); });
  document.querySelectorAll('[data-i18n-href]').forEach((node) => { node.setAttribute('href', T(node.dataset.i18nHref)); });
  const pick = $('#lang');
  pick.replaceChildren(...Object.keys(I18N).map((code) => el('option', {value: code, selected: code === S.lang}, I18N[code].lang_name)));
  $('#lang-code').textContent = S.lang.toUpperCase();
  renderFoot();
  renderFeedNote();
  renderBoard();
  renderNav();
  renderWhere();
  phone.render();
  phone.strip();
  if (S.view === 'review') renderReview();
  if (S.view === 'results') renderResults();
  if (S.view === 'apps') renderApps();
  if (S.view === 'plan') planner.render(S.plan);
  if (S.view === 'prep') interviews.render(interviews.id());
}

/* --------------------------------------------------------------- board */
// Jobs people look for, each with how many are open tonight, counted by the engine the results come from
// (tools/build_board.py). The page reads them by itself, so that they are there while the engine is still loading; without
// the file the first screen stands on its own.
const besideBoard = window.matchMedia('(min-width:960px)');

async function loadBoard() {
  try {
    const response = await fetch('feed/board.json', {cache: 'no-cache'});
    if (!response.ok) return;
    const board = await response.json();
    if (board.version !== 2) return;
    S.board = board;
    renderBoard(true);
  } catch { /* no board tonight */ }
}

// The city alone, as a board has room for: "Frankfurt, Hesse, Germany" and "Berlin 🇩🇪" are Frankfurt and Berlin.
// A posting that gives the country as its place has no city to show.
function cityOf(row) {
  const city = String(row.location || '').split(/[;,(]/)[0].replace(/[^\p{L}\p{N}\s.'’/-]/gu, '').trim();
  const same = [country(row.country), englishCountry(row.country)].filter(Boolean).map((c) => c.toLowerCase());
  return same.some((c) => city.toLowerCase().includes(c)) || /^(the |remote)/i.test(city) ? '' : city;
}

function renderBoard(turn = false) {
  const jobs = (S.board && S.board[S.lang]) || [];
  document.body.classList.toggle('has-board', jobs.length > 0);
  $('#board').hidden = !jobs.length;
  if (!jobs.length) return;
  const rows = BOARD_ROWS[besideBoard.matches ? 0 : 1];
  const from = S.boardFrom % jobs.length;
  // The last turn is filled from the top of the list again, so the board never changes height.
  const shown = jobs.length <= rows ? jobs : [...jobs, ...jobs].slice(from, from + rows);
  $('#board-rows').replaceChildren(...shown.map(([job, n], row) => el('li', {},
    el('button', {type: 'button', class: 'dep', 'data-job': job, onclick: () => searchBoard(job)},
      el('span', {class: 'visually-hidden', text: T('board_row', {job, n: num(n)})}),
      boardFlaps('dep-job', job.padEnd(BOARD_FLAPS[0]), turn, row),
      boardFlaps('dep-n', num(n).padStart(BOARD_FLAPS[1]), turn, row)))));
  $('#board-line').textContent = T('board_line', {n: num(S.board.postings), employers: num(S.board.employers), date: day(S.board.generated)});
  $('#board-more').hidden = jobs.length <= rows;
}

// One flap a letter, the empty ones too: they turn from the left, each row a little after the one above.
function boardFlaps(name, text, turn, row) {
  return el('span', {class: name, 'aria-hidden': 'true'}, [...text].map((ch, i) => {
    const flap = el('i', {class: turn && ch !== ' ' ? 'turn' : null, text: ch === ' ' ? '' : ch});
    flap.style.animationDelay = `${row * 60 + i * 18}ms`;
    return flap;
  }));
}

// The number is of the whole of Europe, without Italy for who reads in Italian: so is the search, wherever the last one was.
function searchBoard(job) {
  takeOther();
  Object.assign(S.settings, {countries: [], abroad: S.lang === 'it'});
  S.countriesAll = !S.settings.abroad;
  renderWhere();
  fromTitle(job, {go: 'always'});
}

// A link from "Dove ti conviene andare" (docs/dove/) names a job and a country, #job=...&to=DE: the search was asked for
// there, so it runs, and "Change the search" leads to the review. The address forgets them: a reload does not ask again.
const linked = () => new URLSearchParams(location.hash.slice(1));

async function fromLink(facts) {
  setOther(null);
  const asked = linked();
  const job = asked.get('job').trim().slice(0, 120);
  const to = asked.get('to') || '';
  history.replaceState(null, '', location.pathname + location.search);
  startEngine();
  await facts;
  S.arriving = true;
  if (S.feed && S.feed.countries && Object.hasOwn(S.feed.countries, to)) {
    Object.assign(S.settings, {countries: [to], abroad: false});
    S.countriesAll = false;
    await fromTitle(job, {only: job, go: 'always'});
  } else {
    await fromTitle(job, {only: job});
  }
}

/* ---------------------------------------------------- an offer received */
// The link of a ticket: which posting, in which country's list, and what it was called, for when it is gone. After the #,
// so no server is told; and nothing of who sends it.
function offerLink(p) {
  const what = new URLSearchParams({offer: p.id, ...(p.country ? {in: p.country} : {}), job: String(p.title).slice(0, 120)});
  return `${location.origin}${location.pathname}#${what}`;
}

// A list of the feed, read by the page itself: one offer does not take the engine, and a phone shows it at once.
async function unpacked(path) {
  const answered = await fetch(`feed/${path}?v=${encodeURIComponent(S.build.id || '')}`, {cache: 'no-cache'});
  if (!answered.ok) throw new Error(`${path}: HTTP ${answered.status}`);
  const bytes = new Uint8Array(await answered.arrayBuffer());
  const packed = bytes[0] === 0x1f && bytes[1] === 0x8b;       // or the server has opened it already
  return new Response(packed ? new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')) : bytes).json();
}

const forgetAddress = () => history.replaceState(history.state, '', location.pathname + location.search);

async function fromOffer(facts) {
  const asked = linked();
  const id = asked.get('offer').trim();
  const to = asked.get('in') || '';
  say(T('offer_loading'));
  let p = null, why = 'offer_failed';
  try {
    await facts;
    const list = S.feed.countries[Object.hasOwn(S.feed.countries, to) ? to : 'remote'];
    p = list ? (await unpacked(list.file)).jobs.find((x) => x.id === id) : null;
    why = 'offer_gone';
  } catch (e) {
    console.warn('offer:', e.message);
  }
  say('');
  if (S.view !== 'start' || S.asked) return;         // the person has gone on to a search of their own
  if (!p) { insteadOf(asked.get('job') || '', to, why); return; }
  if (p.text_in != null) p.description = null;       // it comes apart, a moment later
  S.shown = {p, row: {}};
  S.opener = null;
  S.openerId = id;
  $('#d-body').replaceChildren(...receivedView(id, p));
  openDialog(p);
  if (p.description != null) return;
  try {
    const {text, cut} = (await unpacked(`texts/${p.text_in}.json.gz`)).texts[id];
    Object.assign(p, {description: text, description_cut: cut});
  } catch {
    p.description = '';
  }
  const text = $('#d-body .d-text');
  if (S.openerId === id && text) text.replaceWith(textView(p));
}

// Gone, or out of reach: the first screen says so, with the same job and country ready to be searched.
function insteadOf(job, to, why) {
  forgetAddress();
  $('#title-input').value = job.trim().slice(0, 120);
  if (S.feed && to !== 'remote' && Object.hasOwn(S.feed.countries || {}, to)) {
    Object.assign(S.settings, {countries: [to], abroad: false});
    S.countriesAll = false;
  }
  renderWhere();
  $('#offer-note').textContent = T(why);
  $('#offer-note').hidden = false;
}

function receivedView(id, p) {
  const url = safeUrl(p.url);
  const save = () => {
    $('#d-body').replaceChildren(...receivedView(id, p));
    $('#d-body [data-tile="save"]').focus();
  };
  return [
    ticket(p),
    el('div', {class: 'd-actions'},
      el('div', {class: 'd-main'}, url ? el('a', {class: 'btn btn-accent d-open', href: url, target: '_blank', rel: 'noopener noreferrer'}, T('detail_open'),
        icon('open'), el('span', {class: 'visually-hidden', text: ` ${T('detail_open_note')}`})) : null,
      el('button', {type: 'button', class: 'btn btn-light d-like', onclick: () => searchLike(p)}, icon('find'), T('offer_like'))),
      el('div', {class: 'quick'}, saveTile(id, p, save))),
    el('p', {class: 'small d-who', text: T('offer_who', {boards: num((S.feed.boards || {}).ok || 0)})}),
    textView(p),
    el('p', {class: 'small', text: sourceLine(p)}),
  ];
}

// The same job in the same country, or in all of Europe when it is remote. Straight to the list when the feed is sure of
// which job the title names; otherwise the review asks.
function searchLike(p) {
  S.after = null;
  setOther(null);
  closeDetail();
  Object.assign(S.settings, {countries: p.country ? [p.country] : [], abroad: false, remote: true});
  S.countriesAll = !p.country;
  fromTitle(p.title, {go: 'exact', names: p.names || ''});
}

/* --------------------------------------------------------------- start */
// What a file's name and size are enough to refuse, before the engine is asked: "" when there is nothing against it.
function refusedAtSight(file) {
  const ext = (file.name.split('.').pop() || '').toLowerCase();
  if (PHOTOS.includes(ext) || file.type.startsWith('image/')) return T('cv_photo');
  if (ext === 'pages') return T('cv_pages');
  if (!CV_FILES.includes(ext)) return T('cv_type');
  return file.size > MAX_BYTES ? T('cv_too_big') : '';
}

// On the first screen the job can be typed instead; a letter has no such field.
const orTitle = (said) => (S.view === 'start' ? `${said} ${T('cv_or_title')}` : said);

async function readFile(file) {
  clearAlert();
  if (!file) return;
  const no = refusedAtSight(file);
  if (no) { fail(orTitle(no)); return; }
  takeOther();
  say(T('reading'));
  const data = new Uint8Array(await file.arrayBuffer());
  try {
    const out = await ask('readCv', {name: file.name, data, settings: {ui: S.lang}}, [data.buffer]);
    if (!out.ok) { fail(orTitle(T(CV_REFUSED[out.reason] || 'cv_failed'))); say(''); return; }
    // Added to a job typed: where, and the job itself, are what the person said, and stay. After another CV it starts afresh.
    const before = S.view === 'results' && withoutCv() ? {...S.settings, choices: S.choices.filter((c) => c.checked)} : null;
    S.read = out.read;
    const keep = S.settings.marks;
    S.settings = {skills: [], ...out.settings, occupations: [], marks: keep || {}};
    if (S.feed && S.settings.countries.some((c) => !(S.feed.countries || {})[c])) {
      S.settings.countries = S.settings.countries.filter((c) => (S.feed.countries || {})[c]);
    }
    // Someone in Italy is here to leave it, for a while at least: a CV from there, or one that names no country on the
    // Italian page, starts from everywhere else.
    S.settings.abroad = S.settings.countries.includes(HOME) || (S.lang === 'it' && !out.settings.countries.length);
    if (S.settings.abroad) S.settings.countries = [];
    // A CV from outside the feed's countries (Austin, Toronto, Mumbai) is someone looking at Europe as a
    // whole: start from all of it, ticked and in sight, rather than from an error on the button.
    S.countriesAll = !S.settings.countries.length && !S.settings.abroad;
    offer(out.suggestions);
    if (before) addCv(before);
    say('');
    renderReview();
    show('review');
    prepare();
  } catch (e) {
    failed(e);
  } finally {
    $('#cv').value = '';
  }
}

// The search was made from a job typed. One from the last visit does not say: skills are the sign of a CV.
const withoutCv = () => (S.read ? Boolean(S.read.typed) : !S.settings.skills.length);
function addCv({countries, abroad, remote, choices, languages}) {
  Object.assign(S.settings, {countries, abroad, remote});
  S.countriesAll = !countries.length && !abroad;
  S.settings.languages.push(...languages.filter((l) => !S.settings.languages.some((m) => m.code === l.code)));
  // The CV's own suggestions are there to be ticked; what it knows of the job typed, titles and skills, goes with it.
  const typed = new Map(choices.map((c) => [c.code, c]));
  const read = S.choices.map((c) => (typed.has(c.code) ? {...c, own: typed.get(c.code).own || c.own, checked: true} : {...c, checked: false}));
  S.choices = [...choices.filter((c) => !read.some((r) => r.code === c.code)), ...read].sort((a, b) => b.checked - a.checked);
}

// The lists of the countries weigh some four megabytes: they come while the person checks the review, and the search
// finds them there. Not on a connection that asks to save data, where they wait for the search.
const early = () => hasFeed() && !(navigator.connection && navigator.connection.saveData);
function prepare() {
  if (!early()) return;
  ask('prepare', {settings: {...S.settings, countries: searched(), ui: S.lang}, feed: S.feed})
    .catch((e) => console.warn('prepare:', e.message));       // the search asks again, and says what is missing
}

/* Where to look, beside the job on the first screen. */
function renderWhere() {
  const pick = $('#title-where');
  const {abroad, countries} = S.settings;
  const known = Object.keys((S.feed && S.feed.countries) || {}).filter((code) => code !== 'remote')
    .map((code) => [code, country(code)]).sort((a, b) => a[1].localeCompare(b[1], locale()));
  const now = countries.length > 1 ? 'kept' : countries[0] || (abroad || (S.lang === 'it' && !S.countriesAll) ? 'abroad' : 'all');
  pick.replaceChildren(...[S.lang === 'it' || abroad ? ['abroad', T('where_abroad')] : null, ['all', T('where_all')],
    countries.length > 1 ? ['kept', whereSaid()] : null, ...known].filter(Boolean)
    .map(([value, text]) => el('option', {value, selected: value === now}, text)));
}

// The second field, for who does not leave alone.
function renderPairField(open = Boolean(S.other)) {
  $('#two-box').hidden = !open;
  $('#two-on').hidden = open;
  if (S.other) $('#two-input').value = S.other.title;
}

function openPairField(open) {
  if (!open) { $('#two-input').value = ''; setOther(null); }
  renderPairField(open);
  $(open ? '#two-input' : '#two-on').focus();
}

// What is written in it, when a search sets out: the same job as before keeps what was said of who does it.
function takeOther() {
  const title = $('#two-box').hidden ? '' : $('#two-input').value.trim();
  if (!title) setOther(null);
  else if (!S.other || title !== S.other.title) setOther(newOther(title));
  else setOther(S.other);
}

function takeWhere() {
  const where = $('#title-where').value;
  if (where === 'kept') return;
  S.settings.abroad = where === 'abroad';
  S.countriesAll = where === 'all';
  S.settings.countries = where.length === 2 ? [where] : [];
}

// The results at once, empty and at work, while the engine finds out which job was typed.
function expect(title) {
  S.asked = title;
  setOut();
  progress(T('loading_jobs'));
  show('results');
  renderResults();
}

// `shown`: the words to say back, when they are not the title. `only`: the occupation meant, when it is known. `go`:
// straight to the jobs, 'always' or only when the title is 'exact', the name of an occupation. Otherwise the review asks.
async function fromTitle(title, {shown = title, only = '', go = '', names = ''} = {}) {
  clearAlert();
  if (S.away && !worker) { phone.refuse(); return; }
  turnSide('me');
  $('#offer-note').hidden = true;
  if (go) {
    Object.assign(S.filters, FILTERS_CLEAR);        // another job: what narrowed the list before it would only hide some
    expect(shown);
  }
  say(T('looking'));
  try {
    // A title says nothing of where: the same start, everywhere, or everywhere but Italy for who reads in Italian.
    if (!S.settings.countries.length && !S.settings.abroad) {
      S.settings.abroad = S.lang === 'it';
      S.countriesAll = !S.settings.abroad;
    }
    // Bound for the results, the countries' lists set out at once.
    const now = go && early();
    const out = await ask('fromTitle', {title, names, settings: {...S.settings, countries: now ? searched() : S.settings.countries, ui: S.lang}, feed: now ? S.feed : null});
    // "Java developer": the language in the title is the first skill, in the place of the one an earlier title gave.
    const kept = (S.settings.skills || []).filter((s) => !(S.titled || []).includes(s));
    S.titled = out.skills.filter((s) => !kept.some((k) => k.toLowerCase() === s.toLowerCase()));
    S.settings.skills = [...S.titled, ...kept];
    S.read = {titles: [shown], skills: 0, roles: 0, missing: [], typed: true};
    offer(out.suggestions, only);
    S.asked = '';
    renderReview();
    $('#occ-found').replaceChildren();
    if (occupationsChosen().length && (go === 'always' || (go && out.exact))) {
      search();
      return;
    }
    stopped();
    say('');
    if (!out.suggestions.length) {
      $('#read').append(el('p', {text: T('read_none_typed', {title: shown})}));
      if (out.close.length) showFound(out.close);
    } else if (go) {
      $('#read').append(el('p', {text: T('read_near_typed', {title: shown})}));
    }
    show('review', go ? 'instead' : '');
    prepare();
  } catch (e) {
    S.asked = '';
    stopped();
    if (go) show('start', 'instead');
    failed(e);
  }
}

// The best occupation starts chosen, and the second when it is close; when the occupation is known, that one alone.
function offered(suggestions, only = '') {
  const best = suggestions[0] ? suggestions[0].score : 0;
  const known = suggestions.findIndex((s) => only && s.name.toLowerCase() === only.toLowerCase());
  return suggestions.map((s, i) => ({...s, checked: known >= 0 ? i === known : i === 0 || (i < 2 && s.score >= best * 0.6)}));
}
function offer(suggestions, only = '') { S.choices = offered(suggestions, only); }

/* -------------------------------------------------------------- review */
function occupationsChosen() { return picked(S.choices).map((c) => c.code); }

function renderReview() {
  const read = S.read || {titles: [], missing: []};
  const box = $('#read');
  box.replaceChildren();
  // Who typed a job gave no CV: the page does not speak of one.
  for (const [at, key] of [['#h-review', 'review_h'], ['#skills-help', 'skills_help']]) {
    $(at).dataset.i18n = read.typed || !S.read ? `${key}_typed` : key;
    $(at).textContent = T($(at).dataset.i18n);
  }
  if (!read.typed && read.titles && read.titles.length) {
    box.append(el('h2', {text: T('read_titles')}), el('ul', {class: 'tags'}, read.titles.map((t) => el('li', {text: t}))));
  } else if (S.read && !read.typed) {
    box.append(el('p', {class: 'small', text: T('read_none')}));
  }
  renderChoices();
  renderSkills();
  renderCountries();
  renderLanguages();
  $('#r-two').textContent = S.other ? otherSaid() : T('two_help');
  $('#r-two-btn').textContent = T(S.other ? 'two_change' : 'two_add');
  $('#years').value = S.settings.years ?? '';
  $('#city').value = S.settings.city || '';
  $('#remote').checked = S.settings.remote !== false;
  $('#remember').checked = S.remember;
  warnRemember();
}

function renderChoices() {
  const list = $('#occ-list');
  list.replaceChildren(...S.choices.map((c, i) => {
    const id = `occ-${i}`;
    // The name is the person's own word; the classification's is said below when it is another.
    const typed = Boolean(S.read && S.read.typed);
    const titles = (c.titles || []).filter((t) => !typed || t.toLowerCase() !== (c.own || '').toLowerCase());
    const why = [c.own && c.own.toLowerCase() !== c.name.toLowerCase() ? T('occ_official', {name: c.name}) : '',
      titles.length ? T(typed ? 'occ_why_typed' : 'occ_why_titles', {list: titles.join(', ')}) : '',
      c.skills && c.skills.length ? T('occ_why_skills', {list: c.skills.slice(0, 4).join(', ')}) : ''].filter(Boolean).join(' · ');
    const input = el('input', {type: 'checkbox', id, checked: c.checked, 'aria-describedby': why ? `${id}-why` : null,
      onchange: (e) => {
        if (e.target.checked && occupationsChosen().length >= MAX_OCCUPATIONS) {
          e.target.checked = false;
          fieldError('#occ-error', T('occ_max'));
          return;
        }
        c.checked = e.target.checked;
        fieldError('#occ-error', '');
      }});
    return el('li', {class: 'choice'}, input,
      el('label', {for: id}, el('span', {class: 'name', text: capital(jobName(c))}), el('span', {class: 'code', text: ` ${c.code}`})),
      why ? el('p', {id: `${id}-why`, class: 'small why', text: why}) : null);
  }));
}

// What the person calls the job, or else what the classification does.
const jobName = (c) => c.own || c.name;
const called = (label) => S.called[label] || label;

function capital(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : s; }

function fieldError(sel, text) {
  const node = $(sel);
  node.textContent = text;
  node.hidden = !text;
}

async function findOccupation() {
  const title = $('#occ-search').value.trim();
  const out = $('#occ-found');
  if (!title) return;
  readReviewForm();
  out.replaceChildren(el('p', {class: 'small', text: T('looking')}));
  let found;
  try {
    found = await ask('find', {title, settings: {...S.settings, ui: S.lang}});
  } catch (e) {
    out.replaceChildren();
    failed(e);
    return;
  }
  showFound(found);
}

function showFound(found) {
  const out = $('#occ-found');
  out.replaceChildren();
  if (!found.length) { out.append(el('p', {class: 'small', text: T('occ_none')})); return; }
  out.append(el('p', {class: 'small', text: found[0].exact ? T('occ_found') : T('occ_guess')}),
    el('ul', {class: 'found'}, found.map((f) => el('li', {},
      el('button', {type: 'button', class: 'btn btn-light small-btn', onclick: () => addChoice(f)}, `+ ${capital(jobName(f))} (${f.code})`)))));
}

function addChoice(f) {
  const existing = S.choices.find((c) => c.code === f.code);
  const room = occupationsChosen().length < MAX_OCCUPATIONS;
  if (existing) existing.checked = existing.checked || room;
  else S.choices.push({...f, titles: [], skills: [], checked: room});
  fieldError('#occ-error', room || existing?.checked ? '' : T('occ_max'));
  $('#occ-found').replaceChildren();
  $('#occ-search').value = '';
  renderChoices();
  // The button pressed is gone: the keyboard goes on from the job it added.
  $(`#occ-${S.choices.findIndex((c) => c.code === f.code)}`).focus();
}

function renderSkills() {
  const skills = S.settings.skills || (S.settings.skills = []);
  const list = $('#skill-list');
  list.replaceChildren(...skills.map((skill, i) => el('li', {}, skill,
    el('button', {type: 'button', 'aria-label': `${T('remove')}: ${skill}`, onclick: () => {
      skills.splice(i, 1);
      renderSkills();
      const left = document.querySelectorAll('#skill-list button');
      (left[Math.min(i, left.length - 1)] || $('#skill-add')).focus();
    }}, '×'))));
  if (!skills.length) list.append(el('li', {class: 'none', text: T('skills_none')}));
}

function addSkill() {
  const input = $('#skill-add');
  const skill = input.value.trim().replace(/\s+/g, ' ');
  const skills = S.settings.skills || (S.settings.skills = []);
  if (skill && skill.length <= 40 && !skills.some((x) => x.toLowerCase() === skill.toLowerCase()) && skills.length < 20) skills.push(skill);
  input.value = '';
  renderSkills();
  input.focus();
}

// The countries a search reads: those picked, or all the feed has but Italy. None means all of them.
const searched = () => (S.settings.abroad ? Object.keys(S.feed.countries).filter((c) => c !== HOME && c !== 'remote') : S.settings.countries);

const COUNTRIES_FIRST = 6;
function renderCountries() {
  const box = $('#country-list');
  const countries = Object.entries((S.feed && S.feed.countries) || {}).filter(([code]) => code !== 'remote')
    .sort((a, b) => country(a[0]).localeCompare(country(b[0]), locale()));
  const {abroad} = S.settings;
  // Forty countries are three screens of a phone: first those with the most jobs and those already picked, the rest on asking.
  const folds = countries.length > COUNTRIES_FIRST + 3;
  const first = new Set([...S.settings.countries, ...countries.filter(([code]) => S.lang !== 'it' || code !== HOME)
    .sort((a, b) => b[1].jobs - a[1].jobs).slice(0, COUNTRIES_FIRST).map(([code]) => code)]);
  const shown = folds && !S.allCountries ? countries.filter(([code]) => first.has(code)) : countries;
  const all = !S.settings.countries.length && !abroad && S.countriesAll;
  // Two ways to say "wherever it is", one at a time; each clears the single countries, and picking one of those turns
  // it off again, so that "only Germany" is one tap away.
  const whole = (id, label, checked, set) => el('label', {class: 'chip'}, el('input', {type: 'checkbox', id, checked,
    onchange: (e) => {
      S.settings.countries = [];
      S.settings.abroad = false;
      S.countriesAll = false;
      set(e.target.checked);
      fieldError('#country-error', '');
      renderCountries();
      $(`#${id}`).focus();
    }}), ` ${T(label)}`);
  const known = countries.some(([code]) => code === HOME) && (S.lang === 'it' || abroad);
  box.replaceChildren(...(known ? [whole('country-abroad', 'countries_abroad', abroad, (on) => { S.settings.abroad = on; })] : []),
    whole('country-all', 'countries_all', all, (on) => { S.countriesAll = on; }), ...shown.map(([code, info]) => el('label', {class: 'chip'},
    el('input', {type: 'checkbox', value: code, checked: S.settings.countries.includes(code),
      onchange: (e) => {
        S.settings.abroad = false;
        S.countriesAll = false;
        for (const id of ['#country-abroad', '#country-all']) if ($(id)) $(id).checked = false;
        S.settings.countries = e.target.checked ? [...S.settings.countries, code] : S.settings.countries.filter((c) => c !== code);
        fieldError('#country-error', '');
      }}),
    ` ${country(code)} `, el('span', {class: 'count', text: num(info.jobs)}))),
  ...(folds ? [el('button', {type: 'button', id: 'country-more', class: 'chip-more', 'aria-expanded': String(Boolean(S.allCountries)),
    onclick: () => { S.allCountries = !S.allCountries; renderCountries(); $('#country-more').focus(); }},
  S.allCountries ? T('places_less') : T('places_more', {n: num(countries.length - shown.length)}))] : []));
  if (!countries.length) box.append(el('p', {class: 'small', text: T('feed_none')}));
}

function renderLanguages() { languageRows('language', S.settings.languages); }

// The languages of one person, each with its level, and the ones that can be added: `#<name>-list` and `#<name>-add`.
function languageRows(name, spoken) {
  const list = $(`#${name}-list`);
  list.replaceChildren(...spoken.map((l, i) => {
    const id = `${name === 'language' ? 'lang' : name}-${i}`;
    return el('li', {class: 'lang-row'},
      el('label', {for: id, class: 'name', text: language(l.code)}),
      el('select', {id, 'aria-label': `${T('level')}: ${language(l.code)}`,
        onchange: (e) => { l.level = e.target.value; }},
      LEVELS.map((lv) => el('option', {value: lv, selected: lv === l.level}, lv === 'native' ? T('level_native') : lv))),
      el('button', {type: 'button', class: 'btn btn-light small-btn', 'aria-label': `${T('remove')}: ${language(l.code)}`,
        onclick: () => { spoken.splice(i, 1); languageRows(name, spoken); }}, T('remove')));
  }));
  const add = $(`#${name}-add`);
  const have = new Set(spoken.map((l) => l.code));
  add.replaceChildren(el('option', {value: ''}, `+ ${T('language_add')}`),
    ...LANGUAGE_CODES.filter((c) => !have.has(c)).map((c) => [c, language(c)])
      .sort((a, b) => a[1].localeCompare(b[1], locale()))
      .map(([c, name]) => el('option', {value: c}, name)));
}

function addLanguage(name, spoken) {
  const code = $(`#${name}-add`).value;
  if (code) spoken.push({code, name: language(code), level: 'B2'});
  languageRows(name, spoken);
  const rows = document.querySelectorAll(`#${name}-list select`);
  if (rows.length) rows[rows.length - 1].focus();
}

// Applications live where the choices do: not remembering the one forgets the other, and that is said beforehand.
function warnRemember() {
  fieldError('#remember-warn', $('#remember').checked ? '' : followed() ? T('remember_apps') : Object.keys(S.plans).length ? T('remember_plans') : '');
}

function readReviewForm() {
  const years = parseInt($('#years').value, 10);
  S.settings.years = Number.isNaN(years) ? null : Math.max(0, Math.min(50, years));
  S.settings.city = $('#city').value.trim();
  S.settings.remote = $('#remote').checked;
  S.remember = $('#remember').checked;
  S.settings.occupations = occupationsChosen();
}

function search() {
  readReviewForm();
  let bad = null;
  if (!S.settings.occupations.length) { fieldError('#occ-error', T('occ_pick')); bad = bad || '#occ-search'; }
  if (!S.settings.countries.length && !S.settings.abroad && !S.countriesAll) { fieldError('#country-error', T('countries_pick')); bad = bad || '#country-all'; }
  if (bad) { $(bad).focus(); return; }
  persist();
  run();
}

/* -------------------------------------------------------------- results */
function hasFeed() { return Boolean(S.feed && S.feed.countries && Object.keys(S.feed.countries).length); }

function renderFeedNote() {
  const note = $('#feed-note');
  note.hidden = !S.ready || hasFeed();
  note.textContent = note.hidden ? '' : T('feed_none');
}

// `behind`: the search picked up from the last visit, while the person is already looking at their applications. It runs
// without taking them away, and "Back to the jobs" leads to it.
// Every list back to nothing and at work, before the engine has begun on it.
function setOut() {
  turnSide('me');
  S.turn += 1;
  Object.assign(S, {both: null, bothOf: '', bothCountry: '', town: '', towns: TOWNS_FIRST});
  if (S.other) S.aside = S.aside || emptyList();
  for (const list of [S, S.aside].filter(Boolean)) {
    Object.assign(list, {rows: [], analysed: 0, everything: false, gaps: null, scoring: true, runId: -1, limit: PAGE, marksChanged: 0});
    list.filters.gap = '';
  }
  progress(T('loading_jobs'));
}

function stopped() {
  for (const list of [S, S.aside].filter(Boolean)) list.scoring = false;
}

// What a search answers, into the list it was made for.
function take(list, out, choices) {
  // The job filter holds a place in the list of jobs: with other jobs in it, it would point at another one.
  const same = !list.tracks.length || list.tracks.map((t) => t.code).join() === out.tracks.map((t) => t.code).join();
  if (!same || !out.tracks[list.filters.occ]) list.filters.occ = '';
  const called = (t) => (choices.find((c) => c.code === t.code) || {}).own || t.label;
  Object.assign(list, {rows: out.rows, tracks: out.tracks, analysed: out.total, scoring: false,
    called: Object.fromEntries(out.tracks.map((t) => [t.label, called(t)]))});
  for (const t of out.tracks) {
    const choice = choices.find((c) => c.code === t.code);
    if (choice) choice.name = t.label;
  }
}

async function run(behind = false) {
  clearAlert();
  if (behind) S.before = 'results';
  if (!hasFeed()) {
    if (!behind) show('results');
    fail(T('feed_none'));
    return;
  }
  turnVisit();            // before the first partial list, so a card is marked new by the same date throughout
  setOut();
  const turn = S.turn;
  // They speak what the person speaks until something else is said.
  if (S.other) S.other.languages = S.other.languages || S.settings.languages.map((l) => ({...l}));
  $('#marks-box').hidden = true;
  if (!behind) show('results');
  renderResults();
  try {
    // Their job is looked up first: the names it is read by are fewer than the ones the two searches then need.
    if (S.other && !picked(S.other.choices).length) await lookUpOther(turn);
    if (S.turn !== turn) return;
    // The page asks which job theirs is, when the title names none (renderTowns).
    const known = S.other && picked(S.other.choices).length > 0;
    if (S.other) Object.assign(half('other'), {scoring: known, runId: seq + 1});
    half('me').runId = seq + 1;       // the id ask() is about to use: progress and partial results carry it
    const out = await ask('run', {settings: {...S.settings, countries: searched(), ui: S.lang}, feed: S.feed, ids: Object.keys({...S.apps, ...S.saved}),
      other: known ? otherSettings() : null});
    if (S.turn !== turn) return;
    if (!out.ok) { stopped(); renderResults(); fail(T('error', {msg: out.error})); return; }
    take(half('me'), out, S.choices);
    S.here = new Set(out.here);
    if (out.other) take(half('other'), out.other, S.other.choices);
    if (out.unread || (out.other && out.other.unread)) fail(T('texts_unread'));
    if (out.missing && out.missing.length) fail(T('feed_missing', {list: out.missing.map((c) => (c === 'remote' ? T('remote') : country(c))).join(', ')}));
    persist();
    inPlace(() => renderResults(busy()));
    const fresh = S.side === 'me' ? freshCount() : 0;
    if (fresh) say(T('fresh_say', {n: num(fresh), date: day(S.visit.since)}), true);
    // Now that the list is here, the applications in it open here too: drawn again unless one is being changed.
    if (S.view === 'results' && !$('#view-results').contains(document.activeElement)) $('#h-results').focus({preventScroll: true});
    else if (S.view === 'apps' && !$('#apps-list').contains(document.activeElement)) renderApps();
    if (out.other) await readBoth();
    if (S.turn === turn && half('me').filters.level === 'all') await readRest('me');
    for (const side of ['me', 'other']) if (S.turn === turn && half(side) && half(side).analysed) await readGaps(side);
  } catch (e) {
    if (S.turn !== turn) return;
    stopped();
    renderResults();
    failed(e);
  }
}

async function lookUpOther(turn) {
  const other = S.other;
  const read = await ask('otherTitle', {title: other.title, settings: {...S.settings, languages: other.languages, ui: S.lang}});
  if (S.turn !== turn) return;
  Object.assign(other, {choices: offered(read.suggestions), skills: read.skills, close: read.close});
  renderResults();
}

// Their search: the same countries, another job.
function otherSettings() {
  const {languages, years, skills, has, marks, choices} = S.other;
  return {...S.settings, languages, years, skills, has, marks, countries: searched(), ui: S.lang, occupations: picked(choices).map((c) => c.code)};
}

const fitting = (side) => half(side).rows.filter((r) => r.verdict !== 'reject');

// Where both would find work: asked again as the second list grows.
async function readBoth() {
  const turn = S.turn;
  const [mine, theirs] = ['me', 'other'].map((side) => fitting(side).map((r) => r.id));
  const lists = `${mine} ${theirs}`;
  if (lists === S.bothOf) return;                  // the same jobs, in the same places
  S.bothOf = lists;
  try {
    const out = await ask('together', {mine, theirs});
    if (S.turn !== turn || !S.other) return;
    S.both = out;
    if (S.view === 'results' && S.tab === 'both') renderResults(busy());
  } catch (e) {
    if (S.turn === turn) failed(e);
  }
}

// Most of Europe's jobs are other jobs: the search sets them aside unscored. Asked for all of them, it scores those too.
async function readRest(side = S.side) {
  const list = half(side);
  if (list.everything || list.scoring || !list.analysed) return;
  const id = seq + 1;
  Object.assign(list, {runId: id, scoring: true});
  renderResults();
  let out = {scoring: false};
  try {
    out = {...out, ...await ask('rest', {other: side === 'other'}), everything: true};
  } catch (e) {
    if (half(side) === null || half(side).runId !== id) return;
    failed(e);
  }
  if (!half(side) || half(side).runId !== id) return;
  Object.assign(half(side), out);
  renderResults();
}

// What would open more jobs, asked for once the list is there. It adds to the page and takes nothing from it: if it
// fails, the list stands.
async function readGaps(side = S.side) {
  const id = half(side).runId;
  try {
    const out = await ask('gaps', {other: side === 'other'});
    if (!half(side) || half(side).runId !== id) return;
    half(side).gaps = out;
    if (side === S.tab) renderResults();
  } catch (e) {
    console.warn('gaps:', e.message);
  }
}

// A list shown from a newer feed than last time moves the visit on: what was "seen" becomes "since".
// The same feed again (a second search that day, a reload) keeps the new ones new.
function turnVisit() {
  const today = day10(S.feed && S.feed.generated);
  if (!S.remember || !today) return;
  if (!S.visit.seen) S.visit = {seen: today, since: ''};
  else if (S.visit.seen < today) S.visit = {seen: today, since: S.visit.seen};
}

const isNew = (row) => Boolean(S.visit.since) && String(row.first_seen || '') > S.visit.since;
// The new ones the summary counts: those that fit, as the list shows them before any filter.
const freshCount = () => S.rows.filter((r) => r.verdict !== 'reject' && isNew(r)).length;

function payOf(row) {
  const p = row.pay;
  if (!p) return null;
  return {low: p.annual_low_eur, high: p.annual_high_eur};
}

const topPay = (row) => { const p = payOf(row) || {}; return p.high || p.low || 0; };

// What an offer pays at Italian prices and taxes: an offer in Italy is its own measure.
const worthOf = (row) => (row.country === HOME ? payOf(row) : row.worth) || {};

// Whether a job passes the filters: one test for the list, and for the numbers beside each choice of a filter.
function passes(f, gap = null) {
  const min = parseInt(f.pay, 10) || 0;
  const q = f.search.trim().toLowerCase();
  return (r) => {
    if (gap && !gap.has(r.id)) return false;
    if (f.level === 'good' && r.score < 70) return false;
    if (f.level === 'review' && !gap && r.verdict === 'reject') return false;
    if (f.country && (f.country === 'remote' ? r.country : r.country !== f.country)) return false;
    if (f.mode === 'remote' && r.remote !== 'remote') return false;
    if (f.mode === 'flex' && !['remote', 'hybrid'].includes(r.remote)) return false;
    if (f.lang && (f.lang === 'known' ? foreign(r) : r.language !== f.lang)) return false;
    if (f.occ !== '' && String(r.track) !== f.occ) return false;
    if (f.pay && !payOf(r)) return false;
    if (min && topPay(r) < min) return false;
    if (f.saved && !S.saved[r.id]) return false;
    if (f.fresh && !isNew(r)) return false;
    if (q && !`${r.title} ${r.company}`.toLowerCase().includes(q)) return false;
    return true;
  };
}

function filtered(f = S.filters) {
  // The jobs behind a number of "What you lack": the list's, and those it leaves out for a language alone.
  const gap = f.gap ? gapIds(f.gap) : null;
  const known = gap ? new Set(S.rows.map((r) => r.id)) : null;
  const rows = (gap && S.gaps ? [...S.rows, ...S.gaps.rows.filter((r) => !known.has(r.id))] : S.rows).filter(passes(f, gap));
  if (f.sort === 'new') rows.sort((a, b) => String(b.posted || b.verified).localeCompare(String(a.posted || a.verified)) || b.score - a.score);
  if (f.sort === 'pay') rows.sort((a, b) => topPay(b) - topPay(a) || b.score - a.score);
  if (f.sort === 'worth') rows.sort((a, b) => (worthOf(b).high || worthOf(b).low || 0) - (worthOf(a).high || worthOf(a).low || 0) || b.score - a.score);
  return ['new', 'pay', 'worth'].includes(f.sort) ? rows : spread(rows);
}

// Best first, and inside a tie one employer at a time: eight openings of one company at the same score
// would otherwise fill the first screen, and the order inside a tie says nothing anyway.
function spread(rows) {
  const count = new Map();
  const turn = rows.map((r) => {
    const key = `${r.score}\u0000${r.company}`;
    const n = count.get(key) || 0;
    count.set(key, n + 1);
    return n;
  });
  return rows.map((r, i) => [r, turn[i], i]).sort((a, b) => b[0].score - a[0].score || a[1] - b[1] || a[2] - b[2]).map(([r]) => r);
}

// One job in nine towns takes one card. The same employer, country and title, whatever town or "(m/w/d)" the title
// carries: in another country the pay and the language change, and with them the choice.
const NOT_THE_JOB = new Set(['m', 'w', 'f', 'h', 'd', 'x', 'k', 'v', 'div', 'gn', 'nb']);
function jobKey(r) {
  let title = r.title.toLowerCase();
  const town = String(r.location || '').toLowerCase().split(/[,(#/;]/)[0].trim();
  if (town.length > 2) title = title.split(town).join(' ');
  const words = title.split(/[^\p{L}\p{N}+#]+/u).filter((w) => w && !NOT_THE_JOB.has(w));
  return [r.company, r.country, ...words].join('\u0000');
}

// The cards of a list, in its order: the first posting of a job leads, the others open from its card. One the person has
// saved or applied to is never folded away.
function oneCardEach(rows) {
  const cards = new Map();
  const out = [];
  for (const row of rows) {
    const key = jobKey(row);
    const lead = cards.get(key);
    if (lead && !S.saved[row.id] && !appOf(row.id)) lead.also.push(row);
    else {
      const one = {key, row, also: []};
      if (!lead) cards.set(key, one);
      out.push(one);
    }
  }
  return out;
}
const postings = (cards) => cards.reduce((n, c) => n + 1 + c.also.length, 0);

// How many filters are on: all of them, or those out of sight behind "More filters". The gap is not counted: its own bar
// above the list says it, and clears it.
const hiddenFilters = (f = S.filters) => [f.level !== 'review', f.occ !== '', f.search.trim(), f.saved, f.fresh].filter(Boolean).length;
const activeFilters = (f = S.filters) => [f.country, f.pay, f.lang, f.mode].filter(Boolean).length + hiddenFilters(f);

function badge(node, n) {
  node.hidden = !n;
  node.replaceChildren(num(n), el('span', {class: 'visually-hidden', text: ` ${n === 1 ? T('f_active_one') : T('f_active_other')}`}));
}

// A number on the board: a flap for each figure, and between the thousands only the mark.
const flaps = (n) => [...num(n)].map((ch) => el('i', {class: /\d/.test(ch) ? null : 'mark', text: ch}));

// The same on a board already there: the figures that change turn over, one after the other, and the rest stay still.
function turnFlaps(node, text) {
  const old = [...node.children];
  node.replaceChildren(...[...text].map((ch, i, all) => {
    const was = old[old.length - all.length + i];           // figures line up on the right
    if (was && was.textContent === ch) { was.classList.remove('turn'); return was; }
    const flap = el('i', {class: /\d/.test(ch) ? 'turn' : 'mark', text: ch});
    flap.style.animationDelay = `${i * 50}ms`;
    return flap;
  }));
}

/* --------------------------------------------------- the search, said */
const listed = (names) => (Intl.ListFormat ? new Intl.ListFormat(locale(), {type: 'conjunction'}).format(names) : names.join(', '));
// "Germania e Francia", "Germania e altri 3".
const few = (names, more) => (names.length <= 2 ? listed(names) : T(more, {first: names[0], n: num(names.length - 1)}));
const whereSaid = () => (S.settings.abroad ? T('countries_abroad') : S.settings.countries.length ? few(S.settings.countries.map(country), 'where_more') : T('countries_all'));

// The heading is the job; under it where, and what the person has said of themselves. What they have not is asked for
// with a "+": each opens its part of the review.
function renderSearch() {
  const mine = S.asked ? capital(S.asked) : jobsSaid(S.choices);
  $('#h-results').textContent = (S.other ? listed([mine, otherName()].filter(Boolean)) : mine) || T('results_h');
  $('#s-job').setAttribute('aria-label', T(S.side === 'other' ? 'two_change' : 'change_job'));
  const theirs = S.tab === 'other';
  const {years, skills} = theirs ? S.other : S.settings;
  const languages = (theirs ? S.other : S.settings).languages || [];
  const edit = theirs ? (field) => openPartner({'#years': '#p-years', '#language-add': '#p-language-add'}[field]) : editAt;
  const said = (l) => (l.level === 'native' ? language(l.code) : `${language(l.code)} ${l.level}`);
  // Not yet, while the job is being looked up: the line still scrolls by keyboard.
  const chip = (id, text, onclick, wanting = false) => el('li', {}, el('button', {type: 'button', id: `s-${id}`, class: wanting ? 'wanting' : null, 'aria-disabled': S.asked ? 'true' : null,
    onclick: () => { if (!S.asked) onclick(); }},
    wanting ? el('span', {'aria-hidden': 'true', text: '+ '}) : null, text));
  const focused = document.activeElement && document.activeElement.closest('#search-line') ? document.activeElement.id : '';
  $('#search-line').replaceChildren(...[
    chip('where', whereSaid(), () => editAt('#country-list input:checked')),
    ...(S.tab === 'both' ? [chip('two', T('two_chip'), () => openPartner())] : [
      chip('years', years == null ? T('years_label') : T(years ? (years === 1 ? 'years_one' : 'years_n') : 'years_none', {n: years}), () => edit('#years'), years == null),
      chip('languages', languages.length ? few(languages.map(said), 'languages_more') : T('languages_legend'), () => edit('#language-add'), !languages.length)]),
    // Skills come from a CV, or from who has added them by hand: without any, the CV is the short way.
    S.tab === 'me' && skills.length ? chip('skills', T(skills.length === 1 ? 'skills_one' : 'skills_n', {n: num(skills.length)}), () => editAt('#skill-add')) : null,
    S.tab === 'me' && withoutCv() ? chip('cv', T('your_cv'), () => $('#cv').click(), true) : null,
    S.other ? null : chip('two', T('two_on'), () => openPartner(), true),
  ].filter(Boolean));
  $('#s-job').disabled = Boolean(S.asked);
  if (focused && $(`#${focused}`)) $(`#${focused}`).focus({preventScroll: true});
}

const jobsSaid = (choices) => few(picked(choices).map((c) => capital(jobName(c))), 'jobs_more');
const otherName = () => jobsSaid(S.other.choices) || capital(S.other.title);
// What the page calls one's list: the job, and who does it when the two do the same.
function sideName(side) {
  const mine = S.asked ? capital(S.asked) : jobsSaid(S.choices);
  if (mine === otherName()) return T(side === 'me' ? 'two_you' : 'two_them', {job: mine});
  return side === 'me' ? mine : otherName();
}

function editAt(selector) {
  renderReview();
  show('review');
  const field = $(selector);
  if (field) { field.scrollIntoView({block: 'center'}); field.focus({preventScroll: true}); }
}

// Who typed a job has not seen the box that says what is kept here: it is said once, where it can be undone.
function renderKept() {
  const box = $('#kept');
  box.hidden = S.scoring || !S.analysed || !S.read || !S.read.typed || Boolean(S.visit.since);
  if (box.hidden) return;
  $('#kept-text').textContent = T(S.remember ? 'kept' : 'not_kept');
  $('#kept-btn').textContent = T(S.remember ? 'kept_stop' : 'kept_again');
}

function toggleKept() {
  S.remember = !S.remember;
  if (S.remember) turnVisit();
  persist();
  renderKept();
}

// The choices of a filter, each with the jobs it would leave: [value, text, jobs]. What would leave none is not offered,
// unless it is the one chosen. The list grows while the search goes on, and must not move under who has it open.
function fillFilter(selector, chosen, any, choices) {
  const box = $(selector);
  box.classList.toggle('on', chosen !== '');
  if (S.scoring && document.activeElement === box) return;
  const options = [['', any], ...choices.filter(([value, , n]) => n || value === chosen).map(([value, text, n]) => [value, `${text} (${num(n)})`])];
  const now = [...box.options].map((o) => [o.value, o.textContent]);
  if (JSON.stringify(now) !== JSON.stringify(options)) box.replaceChildren(...options.map(([value, text]) => el('option', {value}, text)));
  box.value = chosen;
}

function renderFilters() {
  const f = S.filters;
  badge($('#filters-n'), hiddenFilters());
  badge($('#dock-filters-n'), activeFilters());
  $('#f-clear').hidden = !activeFilters();
  // Beside each choice, the jobs it would leave with the other filters as they are.
  const others = (key) => filtered({...f, [key]: ''});
  const tally = (rows, of) => { const n = new Map(); for (const r of rows) n.set(of(r), (n.get(of(r)) || 0) + 1); return n; };
  const byName = (list) => list.sort((a, b) => a[1].localeCompare(b[1], locale()));

  const countries = tally(others('country'), (r) => r.country || 'remote');
  if (f.country && !countries.has(f.country)) countries.set(f.country, 0);
  fillFilter('#f-country', f.country, T('f_country_any'), byName([...countries.keys()].map((c) => [c, c === 'remote' ? T('remote') : country(c), countries.get(c)])));

  const stated = others('pay').filter(payOf);
  const above = (least) => stated.filter((r) => topPay(r) >= least).length;
  const steps = [];
  for (const least of [...new Set([...PAY_STEPS, parseInt(f.pay, 10) || PAY_STEPS[0]])].sort((a, b) => a - b)) {
    const n = above(least);
    if (String(least) === f.pay || (n < (steps.length ? steps[steps.length - 1][2] : stated.length))) steps.push([String(least), T('f_pay_from', {pay: euros(least)}), n]);
  }
  fillFilter('#f-pay', f.pay, T('f_pay_any'), [['stated', T('f_pay_stated'), stated.length], ...steps]);

  // The language a posting is written in: the ones the person reads together, then each one.
  const written = others('lang');
  const tongues = tally(written.filter((r) => r.language), (r) => r.language);
  if (f.lang && f.lang !== 'known' && !tongues.has(f.lang)) tongues.set(f.lang, 0);
  const read = written.filter((r) => !foreign(r)).length;
  fillFilter('#f-lang', f.lang, T('f_lang_any'), [
    ...((person().languages.length && read < written.length) || f.lang === 'known' ? [['known', T('f_lang_known'), read]] : []),
    ...[...tongues].map(([code, n]) => [code, capital(language(code)), n]).sort((a, b) => b[2] - a[2])]);

  const modes = tally(others('mode'), (r) => r.remote);
  const remote = modes.get('remote') || 0;
  const hybrid = modes.get('hybrid') || 0;
  fillFilter('#f-mode', f.mode, T('f_mode_any'), [['remote', T('f_mode_remote'), remote], ['flex', T('f_mode_flex'), hybrid || f.mode === 'flex' ? remote + hybrid : 0]]);

  const jobs = tally(others('occ'), (r) => String(r.track));
  $('#f-occ-box').hidden = S.tracks.length < 2;
  fillFilter('#f-occ', f.occ, T('f_any'), S.tracks.map((t, i) => [String(i), capital(called(t.label)), jobs.get(String(i)) || 0]));

  $('#f-level').value = f.level;
  $('#f-sort').value = f.sort;
  if ($('#f-search').value !== f.search) $('#f-search').value = f.search;
  $('#f-saved').checked = f.saved;
  $('#f-new').checked = f.fresh;
  $('#f-new-box').hidden = !freshCount() && !f.fresh;
  $('#dock-saved').setAttribute('aria-pressed', String(f.saved));
  renderDock();
}

// The filters behind "More filters": under the line, or on a phone all together in the sheet.
function moreFilters(open) {
  $('#f-rest').hidden = !open;
  $('#f-more').setAttribute('aria-expanded', String(open));
}

function clearFilters() {
  Object.assign(S.filters, FILTERS_CLEAR);
  S.limit = PAGE;
  renderResults();
  persist();
}

// The count on the board's flaps, one character to a flap; read aloud, it is still one number. Before there is one,
// three blank flaps turn.
function sumUp(n, text) {
  const count = $('#results-count');
  if (!count.children.length) count.append(el('span', {class: 'sum-n'}), ' ', el('span'));
  if (waits()) count.firstElementChild.replaceChildren(...[0, 1, 2].map(() => el('i', {class: 'blank'})));
  else turnFlaps(count.firstElementChild, num(n));
  count.lastElementChild.textContent = waits() ? T(S.tab === 'both' ? 'both_waiting' : 'sum_waiting') : text;
}
const feedChip = () => (S.feed && S.feed.generated ? el('li', {text: T('sum_feed', {date: day(S.feed.generated)})}) : null);

function renderResults(partial = false) {
  if (S.tab !== 'both') turnSide(S.tab);
  $('#view-results').classList.toggle('together', S.tab === 'both');
  renderSides();
  renderSearch();
  renderWait();
  if (S.tab === 'both') { renderBoth(); return; }
  renderFilters();
  const good = S.rows.filter((r) => r.verdict === 'pass').length;
  const review = S.rows.filter((r) => r.verdict === 'review').length;
  // The summary: how many are worth a look, out of how many read, and how fresh the feed is.
  $('#summary').hidden = !S.analysed && !S.scoring;
  sumUp(good + review, S.scoring ? T('sum_so_far') : T('sum_of', {total: num(S.analysed)}));
  const fresh = S.scoring ? 0 : freshCount();
  $('#sum-chips').replaceChildren(...[
    // New since the last visit: the one chip that does something, showing those alone or all again.
    fresh ? el('li', {class: 'new'}, el('button', {type: 'button', 'aria-pressed': String(S.filters.fresh), onclick: toggleFresh},
      T(fresh === 1 ? 'sum_new_one' : 'sum_new', {n: num(fresh), date: day(S.visit.since)})))
      : S.visit.since && !S.scoring && S.analysed ? el('li', {text: T('sum_none_new', {date: day(S.visit.since)})}) : null,
    good ? el('li', {class: 'good', text: T(good === 1 ? 'sum_good_one' : 'sum_good', {n: num(good)})}) : null,
    review ? el('li', {class: 'review', text: T('sum_review', {n: num(review)})}) : null,
    feedChip(),
  ].filter(Boolean));
  renderPlaces();
  renderGaps();
  if (partial) say(T('partial'));
  else if (!S.scoring) say('');
  $('#jobs').setAttribute('aria-busy', S.scoring ? 'true' : 'false');
  const rows = filtered();
  const fresher = rows.filter(isNew).length;
  // Back after some days, what is new comes first. An order the person chose, or the new ones alone, stays as it is.
  const apart = fresher > 0 && fresher < rows.length && S.filters.sort === 'score' && !S.filters.fresh;
  const cards = oneCardEach(apart ? [...rows.filter(isNew), ...rows.filter((r) => !isNew(r))] : rows);
  const shown = cards.slice(0, S.limit);
  S.order = cards.map((c) => c.row.id);
  const items = shown.map((c) => card(c.row, c.also, c.key));
  if (apart) {
    const before = shown.findIndex((c) => !isNew(c.row));
    const date = day(S.visit.since);
    if (before >= 0) items.splice(before, 0, el('li', {class: 'job-group'}, el('h2', {text: T('group_before', {date})})));
    items.unshift(el('li', {class: 'job-group new'}, el('h2', {text: T(fresher === 1 ? 'group_new_one' : 'group_new', {n: num(fresher), date})})));
  }
  $('#jobs').replaceChildren(...items);
  renderEmpty(rows.length);
  $('#f-sheet-go').textContent = !rows.length ? T('f_go_none') : T(rows.length === 1 ? 'f_go_one' : 'f_go', {n: num(rows.length)});
  $('#shown').classList.toggle('all', !activeFilters() && !S.filters.gap);
  $('#shown').textContent = rows.length ? T('shown', {shown: num(postings(shown)), total: num(rows.length)}) : '';
  const more = $('#more');
  more.hidden = cards.length <= S.limit;
  more.textContent = T('more', {n: num(postings(cards.slice(S.limit, S.limit + PAGE)))});
  renderMarks();
  renderKept();
  renderReminder();
}

// The list changes under who is reading it while the search goes on: the card at the top of the window stays there, and
// the one with the focus keeps it.
function inPlace(draw) {
  const cards = [...document.querySelectorAll('#jobs .open')];
  const top = $('.top').getBoundingClientRect().bottom;
  const read = S.view === 'results' && window.scrollY > 0 && cards.length && cards[0].getBoundingClientRect().top < top
    ? cards.find((b) => b.closest('.job').getBoundingClientRect().bottom > top) : null;
  const at = read ? read.getBoundingClientRect().top : 0;
  const focused = document.activeElement && document.activeElement.matches('#jobs .open') ? document.activeElement.dataset.id : '';
  const cardOf = (id) => [...document.querySelectorAll('#jobs .open')].find((b) => b.dataset.id === id);
  draw();
  const still = read && cardOf(read.dataset.id);
  if (still) window.scrollBy(0, still.getBoundingClientRect().top - at);
  const again = focused && cardOf(focused);
  if (again) again.focus({preventScroll: true});
}

/* ------------------------------------------------------- what you lack */
const GAPS_ASKED = 5;
// Whoever reads this page in a language has it, unless they said at which level and it was not enough.
const readsPage = (code) => code === S.lang && !person().languages.some((l) => l.code === code);
const foreign = (row) => (row.written && !readsPage(row.written) ? row.written : '');
const gapLanguages = () => (S.gaps ? S.gaps.languages.filter((g) => !readsPage(g.code)) : []);
const gapAsked = (have = false) => (S.gaps ? S.gaps.asked.filter((a) => (person().has || []).includes(a.id) === have) : []);
const gapTotal = (g) => g.written.length + g.asked.length;

// "lang:fr" or "need:haccp", as the filter holds it, or "town:DE Berlin" from the towns of two: the ids of its jobs.
function gapIds(key) {
  const [kind, id] = key.split(':');
  if (kind === 'town') {
    const there = bothTowns().find((t) => t.key === key);
    return new Set(there ? there[S.side] : []);
  }
  const found = S.gaps && (kind === 'lang' ? S.gaps.languages.find((g) => g.code === id) : S.gaps.asked.find((a) => a.id === id));
  return new Set(!found ? [] : kind === 'lang' ? [...found.written, ...found.asked] : found.ids);
}

// "il francese", "l’inglese", "lo spagnolo": Italian names a language with its article.
function theLanguage(code) {
  const name = language(code);
  if (S.lang !== 'it') return name;
  return /^[aeiou]/.test(name) ? `l’${name}` : `${/^(s[^aeiou]|z)/.test(name) ? 'lo' : 'il'} ${name}`;
}

const gapName = (key) => (key.startsWith('lang:') ? language(key.slice(5)) : (S.gaps.asked.find((a) => `need:${a.id}` === key) || {}).name || '');

function renderGaps() {
  const box = $('#gaps');
  const langs = gapLanguages();
  // The engine ranks them by how many employers ask; of the first, the page shows the most asked for on top.
  const asked = gapAsked().slice(0, GAPS_ASKED).sort((a, b) => b.ids.length - a.ids.length);
  const have = gapAsked(true);
  box.hidden = !langs.length && !asked.length && !have.length;
  $('#gap-on').hidden = !S.filters.gap;
  const town = S.filters.gap.startsWith('town:') && bothTowns().find((t) => t.key === S.filters.gap);
  if (town) $('#gap-on-text').textContent = T(town.around ? 'town_on' : 'town_on_alone', {name: town.name});
  else if (S.filters.gap) $('#gap-on-text').textContent = S.filters.gap.startsWith('lang:') ? T('gap_on_lang', {name: theLanguage(S.filters.gap.slice(5))}) : T('gap_on_need', {name: gapName(S.filters.gap)});
  if (box.hidden) return;
  $('#gaps-first').textContent = capital([...langs.slice(0, 2).map((g) => language(g.code)), ...asked.slice(0, 2).map((a) => a.name)].join(', '));
  const most = Math.max(...langs.map(gapTotal), 1);
  const fill = (share) => { const i = el('i'); i.style.width = `${Math.max(2, Math.round(100 * share))}%`; return i; };  // CSSOM: the CSP refuses style attributes
  const line = (key, name, n, of, says, button) => el('li', {class: 'gap'},
    el('button', {type: 'button', class: 'gap-open', 'aria-pressed': String(S.filters.gap === key), onclick: () => chooseGap(key)},
      el('span', {class: 'gap-name', text: name}), ' ', el('span', {class: 'gap-n'}, el('b', {text: num(n)}), ` ${T('gap_jobs')}`),
      el('span', {class: 'gap-bar', 'aria-hidden': 'true'}, fill(n / of))),
    el('p', {class: 'gap-says'}, el('span', {text: says}), button));
  const own = (label, name, onclick) => el('button', {type: 'button', class: 'gap-own', 'aria-label': `${label}: ${name}`, onclick}, label);
  $('#gaps-body').replaceChildren(
    ...(langs.length ? [el('section', {'aria-labelledby': 'gaps-langs'}, el('h2', {id: 'gaps-langs', text: T('gaps_langs')}),
      el('ul', {}, langs.map((g) => line(`lang:${g.code}`, capital(language(g.code)), gapTotal(g), most, languageSays(g),
        own(T(g.have ? 'gap_level' : 'gap_speak'), language(g.code), () => speakIt(g.code)))))) ] : []),
    ...(asked.length || have.length ? [el('section', {'aria-labelledby': 'gaps-asked'}, el('h2', {id: 'gaps-asked', text: T('gaps_asked')}),
      el('ul', {}, asked.map((a) => line(`need:${a.id}`, a.name, a.ids.length, S.gaps.read,
        T('gap_share', {p: Math.max(1, Math.round(100 * a.ids.length / S.gaps.read))}), own(T('gap_have'), a.name, () => haveIt(a.id))))),
      have.length ? el('p', {class: 'gap-have'}, T('gap_had'), ' ', have.map((a) => el('button', {type: 'button', class: 'gap-drop',
        'aria-label': T('gap_drop', {name: a.name}), onclick: () => haveIt(a.id, false)}, a.name, ' ', el('span', {'aria-hidden': 'true', text: '×'})))) : null,
      el('p', {class: 'small', text: T('gaps_asked_p', {n: num(S.gaps.read)})})) ] : []));
}

// "464 scritte in francese; 5 lo chiedono (C1) e restano fuori dalla lista. Francia, Svizzera."
function languageSays(g) {
  const name = language(g.code);
  const parts = [];
  if (g.written.length) parts.push(T('gap_written', {n: num(g.written.length), lang: name}));
  if (g.asked.length) parts.push(T(g.asked.length === 1 ? 'gap_asks_one' : 'gap_asks', {n: num(g.asked.length), level: g.level === 'native' ? T('level_native') : g.level}));
  return `${parts.join(', ')}. ${g.countries.map(country).join(', ')}.`;
}

function chooseGap(key) {
  const town = S.filters.gap.startsWith('town:');
  S.filters.gap = S.filters.gap === key ? '' : key;
  S.limit = PAGE;
  renderResults();
  if (S.filters.gap) { $('#gap-off').focus({preventScroll: true}); $('#gap-on').scrollIntoView({block: 'start', behavior: 'smooth'}); } else (town ? $('#h-results') : $('#gaps summary')).focus();
}

// "I have it", and the way back from it.
function haveIt(id, have = true) {
  person().has = (person().has || []).filter((x) => x !== id).concat(have ? [id] : []);
  if (S.filters.gap === `need:${id}`) S.filters.gap = '';
  renderResults();
  persist();
  say(T(have ? 'gap_noted' : 'gap_dropped'));
  ($('#gaps-asked ~ ul .gap-own') || $('#gaps summary')).focus();
}

// Said to be spoken: into the search's languages, where its level is chosen before searching again.
function speakIt(code) {
  if (S.side === 'other') { openPartner('', code); return; }
  if (!S.settings.languages.some((l) => l.code === code)) S.settings.languages.push({code, level: 'B2'});
  renderReview();
  show('review');
  const at = S.settings.languages.findIndex((l) => l.code === code);
  const field = $(`#lang-${at}`);
  if (field) { field.scrollIntoView({block: 'center'}); field.focus({preventScroll: true}); }
}

/* ----------------------------------------------------------------- map */
const REMOTE = 'remote';        // how the country filter names the jobs that belong to no country
const placeName = (code) => (code === REMOTE ? T('remote_europe') : country(code));
const PLACES_FIRST = 6;

// How many jobs each country has under the filters in force, the country's own aside: what a tap on it will show.
const chosenPlace = () => (S.tab === 'both' ? S.bothCountry : S.filters.country);
function placeCounts() {
  if (S.tab === 'both') return S.both ? S.both.countries.filter((c) => c.towns.length).map((c) => [c.country, c.towns.length]).sort((a, b) => b[1] - a[1]) : [];
  const counts = new Map();
  for (const r of filtered({...S.filters, country: ''})) counts.set(r.country || REMOTE, (counts.get(r.country || REMOTE) || 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1] || placeName(a[0]).localeCompare(placeName(b[0]), locale()));
}

// How the pay of the jobs on show compares with Italy's in each country, on average: of the occupation the list is narrowed
// to, or of all those searched when the figures put them in one group. Otherwise there is no one number to give.
function payThere() {
  const asked = S.filters.occ === '' ? S.tracks : [S.tracks[S.filters.occ]];
  const [first, ...rest] = asked.map((t) => (t && t.usual) || null);
  return first && rest.every((u) => u && u.group === first.group) ? first : null;
}
const percent = (n) => new Intl.NumberFormat(locale(), {style: 'percent', signDisplay: 'exceptZero'}).format(n / 100);

function renderPlaces() {
  const counts = placeCounts();
  const chosen = chosenPlace();
  const both = S.tab === 'both';
  // One country has nothing to compare: the map comes with the second.
  const known = new Set(both ? counts.map(([code]) => code) : S.rows.map((r) => r.country || REMOTE));
  const box = $('#places');
  const waiting = waits() && hasFeed() && S.settings.countries.length !== 1;
  box.hidden = known.size < 2 && !chosen && !waiting;
  $('#view-results').classList.toggle('has-map', !box.hidden);
  if (box.hidden) return;
  const n = Object.fromEntries(counts);
  const total = counts.reduce((sum, [, c]) => sum + c, 0);
  const pay = both ? null : payThere();
  $('#places-h').textContent = T(both ? 'both_places' : 'places_h');
  // Beside the count, what a job like this pays there next to Italy: said in full to who hears the page.
  const paid = (code) => {
    if (!pay || !code || code === REMOTE || code === HOME) return null;
    const vs = pay.vs[code];
    return el('span', {class: vs === undefined ? 'place-pay none' : 'place-pay'}, vs === undefined ? T('place_unknown') : percent(vs),
      el('span', {class: 'visually-hidden', text: ` ${T('place_pay')}`}));
  };
  const button = (code, name, count) => el('li', {}, el('button', {type: 'button', class: 'place', 'data-place': code,
    'aria-pressed': String(code === chosen), onclick: () => choosePlace(code), onpointerenter: () => routes().light(code), onpointerleave: () => routes().light('')},
  codeFlaps(code ? (code === REMOTE ? 'EU' : code) : '  '), el('span', {class: 'place-name', text: name}), ' ', el('b', {text: num(count)}), ' ', paid(code)));
  const shown = S.allPlaces ? counts : counts.slice(0, PLACES_FIRST);
  if (chosen && !shown.some(([code]) => code === chosen)) shown.push([chosen, n[chosen] || 0]);
  $('#place-list').hidden = waiting;
  $('#place-note').hidden = waiting || !pay;
  $('#place-note').textContent = pay ? T('place_note', {year: pay.year}) : '';
  $('#place-list').classList.toggle('all', Boolean(S.allPlaces));
  $('#place-list').replaceChildren(button('', T('places_all'), total), ...shown.map(([code, count]) => button(code, placeName(code), count)),
    ...(counts.length > PLACES_FIRST ? [el('li', {class: 'place-more'}, el('button', {type: 'button', class: 'place-toggle', 'aria-expanded': String(Boolean(S.allPlaces)),
      onclick: () => { S.allPlaces = !S.allPlaces; renderPlaces(); $('.place-toggle').focus(); }},
    S.allPlaces ? T('places_less') : T('places_more', {n: num(counts.length - PLACES_FIRST)})))] : []));
  const guide = guideLink(chosen);
  const move = planButton(chosen);
  $('#place-guide').hidden = !guide && !move;
  $('#place-guide').replaceChildren(...(guide || move ? [el('span', {text: `${placeName(chosen)}: `}), guide, move].filter(Boolean) : []));
  $('#map-land').dataset.counts = JSON.stringify(n);
  routes().draw(n, chosen === REMOTE ? '' : chosen);
  placeCard(chosen, n[chosen] || 0, pay);
  sayPlace('');
}

function choosePlace(code) {
  const now = chosenPlace() === code ? '' : code;
  if (S.tab === 'both') Object.assign(S, {bothCountry: now, towns: TOWNS_FIRST});
  else Object.assign(S.filters, {country: now});
  S.limit = PAGE;
  renderResults(busy());
  persist();
  const again = $(`#place-list [data-place="${now}"]`);
  if (again) again.focus({preventScroll: true});
  // On a phone the country's card, clear of the bar at the bottom.
  if (now && $('#place-card').offsetParent) $('#place-card').scrollIntoView({behavior: window.matchMedia(STILL).matches ? 'auto' : 'smooth', block: 'nearest'});
}

// The map, made the first time it is needed.
let drawing = null;
function routes() {
  drawing = drawing || window.JSA_ROUTES.make($('#map-land'), {choose: choosePlace, over: sayPlace, text: num});
  return drawing;
}

// Under the map unfolded on a phone, where the list of countries is a line to swipe: the country chosen, as an arrival.
function placeCard(code, count, pay) {
  const card = $('#place-card');
  card.hidden = !code || code === REMOTE;
  if (card.hidden) return;
  const vs = pay && code !== HOME ? pay.vs[code] : undefined;
  const both = S.tab === 'both';
  const list = both ? '#duo' : '#jobs';
  card.replaceChildren(...[codeFlaps(code), el('p', {}, el('b', {text: placeName(code)}), ' ',
    [T(`${both ? 'both_place' : 'place_jobs'}${count === 1 ? '_one' : ''}`, {n: num(count)}),
      vs === undefined ? '' : T(vs > 0 ? 'place_more' : vs < 0 ? 'place_less' : 'place_same', {n: S.lang === 'it' ? withArticle(Math.abs(vs)) : Math.abs(vs)})].filter(Boolean).join(' ')),
  el('div', {class: 'place-go'}, count ? el('button', {type: 'button', class: 'btn btn-accent', text: T(`${both ? 'both_see' : 'place_see'}${count === 1 ? '_one' : ''}`, {n: num(count)}),
    onclick: () => { $(list).scrollIntoView({behavior: window.matchMedia(STILL).matches ? 'auto' : 'smooth', block: 'start'}); const first = $(`${list} :is(.open,.duo-row)`); if (first) first.focus({preventScroll: true}); }}) : null,
  guideLink(code, T('place_guide'), 'btn btn-board'))].filter(Boolean));
}

// The line under the map: the country under the mouse, or how many jobs are abroad and what a tap does.
function sayPlace(code) {
  const n = JSON.parse($('#map-land').dataset.counts || '{}');
  const chosen = chosenPlace();
  const says = S.tab === 'both' ? 'both_map' : 'map';
  const hint = T(`${says}_hint`);
  const abroad = Object.entries(n).filter(([c]) => c !== HOME && c !== REMOTE);
  const jobs = abroad.reduce((sum, [, c]) => sum + c, 0);
  $('#map-say').textContent = code ? T(`${says}_say${n[code] === 1 ? '_one' : ''}`, {place: placeName(code), n: num(n[code] || 0)})
    : chosen ? T('map_again')
      : abroad.length > 1 ? `${T(`${says}_abroad`, {n: num(jobs), c: num(abroad.length)})} ${hint}`
        : abroad.length ? hint : T('map_wait');
}

function toggleMap() {
  const open = $('#map').classList.toggle('unfolded');
  $('#map-toggle').setAttribute('aria-expanded', String(open));
  if (open) $('#places').scrollIntoView({behavior: window.matchMedia(STILL).matches ? 'auto' : 'smooth', block: 'start'});
}

/* ------------------------------------------------ two people, together */
// The towns with work for both, a town with the ones around it: first those where the one of the two who finds less
// finds the most. A town goes by its first job, which is the same in every language of the page.
function bothTowns() {
  const least = (t) => Math.min(t.me.length, t.other.length);
  return (S.both ? S.both.countries : []).flatMap((c) => c.towns.map((t) => ({key: `town:${t.mine[0]}`, country: c.country,
    name: t.name, around: t.around, me: t.mine, other: t.theirs})))
    .sort((a, b) => least(b) - least(a) || (b.me.length + b.other.length) - (a.me.length + a.other.length));
}

// Whose list: both together, one's, or the other's, each with how many jobs fit.
function renderSides() {
  const box = $('#sides');
  box.hidden = !S.other;
  if (box.hidden) return;
  const focused = document.activeElement && document.activeElement.dataset.tab;
  const count = (side) => { const list = half(side); return list.scoring && !list.rows.length ? '…' : num(fitting(side).length); };
  box.replaceChildren(...['both', 'me', 'other'].map((tab) => el('button', {type: 'button', 'data-tab': tab, 'aria-pressed': String(tab === S.tab), onclick: () => openSide(tab)},
    tab === 'both' ? el('span', {text: T('two_tab')}) : [el('span', {text: sideName(tab)}), ' ', el('b', {text: count(tab)})])));
  if (focused) box.querySelector(`[data-tab="${focused}"]`).focus({preventScroll: true});
}

function openSide(tab) {
  S.tab = tab;
  renderResults(busy());
}

function renderBoth() {
  const towns = bothTowns();
  const countries = new Set(towns.map((t) => t.country)).size;
  $('#view-results').classList.remove('nothing');
  $('#summary').hidden = false;
  sumUp(towns.length, busy() ? T('both_so_far') : T(towns.length === 1 ? 'both_sum_one' : countries === 1 ? 'both_sum_here' : 'both_sum', {c: num(countries)}));
  $('#sum-chips').replaceChildren(...[feedChip()].filter(Boolean));
  renderPlaces();
  renderTowns(towns);
  if (busy()) say(T('partial'));
  else say('');
  renderKept();
  renderReminder();
}

function renderTowns(all) {
  const box = $('#duo');
  const unknown = !half('other').scoring && !picked(S.other.choices).length;
  const none = !busy() && (unknown || !all.length);
  box.hidden = waits() || (busy() && !all.length);
  $('#duo-none').hidden = !none;
  if (none) nothingShared(unknown);
  if (box.hidden) return;
  const towns = S.bothCountry ? all.filter((t) => t.country === S.bothCountry) : all;
  const shown = towns.slice(0, S.towns);
  // A job done from home, for any country of Europe, goes where the other one goes.
  const home = Object.fromEntries(['me', 'other'].map((side) => [side, fitting(side).filter((r) => !r.country).map((r) => r.id)]));
  const rows = [...shown, ...(!S.bothCountry && home.me.length + home.other.length ? [{key: 'home', country: '', name: T('remote_europe'), around: 0, ...home}] : [])];
  $('#duo-board').hidden = !rows.length;
  $('#duo-cols').replaceChildren(el('span'), ...['me', 'other'].map((side) => el('span', {text: sideName(side)})));
  const focused = document.activeElement && document.activeElement.closest('#duo-rows') ? document.activeElement : null;
  const again = focused && (focused.dataset.id ? `[data-id="${CSS.escape(focused.dataset.id)}"]` : `[data-town="${CSS.escape(focused.dataset.town || '')}"]`);
  $('#duo-rows').replaceChildren(...rows.map(townRow));
  if (again && $(`#duo-rows ${again}`)) $(`#duo-rows ${again}`).focus({preventScroll: true});
  const {placed, around} = S.both || {placed: [0, 0], around: 0};
  $('#duo-note').textContent = T('both_placed', {km: num(around), a: num(placed[0]), all_a: num(fitting('me').length), b: num(placed[1]), all_b: num(fitting('other').length)});
  $('#duo-more').hidden = towns.length <= S.towns;
  $('#duo-more').textContent = T('both_more', {n: num(Math.min(TOWNS_FIRST, towns.length - S.towns))});
}

// Nowhere for both, or a job the page does not know: what to do about it.
function nothingShared(unknown) {
  const apart = (S.both ? S.both.countries : []).map((c) => country(c.country));
  $('#duo-none-text').textContent = unknown ? T('two_unknown', {title: S.other.title})
    : `${T('both_none', {where: whereSaid()})}${apart.length ? ` ${T('both_apart', {list: few(apart, 'where_more')})}` : ''}`;
  const button = $('#duo-none-btn');
  button.dataset.action = unknown || !S.settings.countries.length ? 'partner' : 'wider';
  button.textContent = T(unknown ? 'two_pick' : button.dataset.action === 'wider' ? 'wider' : 'two_change');
}

function townRow(town, at) {
  const open = S.town === town.key;
  const id = `duo-${at}`;
  const where = town.country ? country(town.country) : T('both_home');
  const count = (side) => el('span', {class: 'duo-n'}, el('span', {class: 'visually-hidden', text: `, ${sideName(side)}: ${num(town[side].length)}`}),
    el('span', {'aria-hidden': 'true'}, flaps(town[side].length)));
  return el('li', {class: open ? 'duo-town is-open' : 'duo-town'},
    el('button', {type: 'button', class: 'duo-row', 'data-town': town.key, 'aria-expanded': String(open), 'aria-controls': id,
      onclick: () => { S.town = open ? '' : town.key; renderTowns(bothTowns()); }},
    codeFlaps(town.country), el('span', {class: 'duo-name'}, el('b', {text: town.name}), ' ', el('span', {text: town.around ? `${T('around')}, ${where}` : where})),
    count('me'), count('other'), icon('fold')),
    open ? el('div', {class: 'duo-in', id}, ['me', 'other'].map((side) => townJobs(town, side)),
      town.country && guideLink(town.country) ? el('p', {class: 'duo-guide'}, `${where}: `, guideLink(town.country)) : null) : el('div', {id, hidden: true}));
}

const TOWN_JOBS = 3;
function townJobs(town, side) {
  const there = new Set(town[side]);
  const cards = oneCardEach(half(side).rows.filter((r) => there.has(r.id)));
  const ids = cards.map((c) => c.row.id);
  const line = ({row}) => {
    const place = whereParts(row, false).place.split(',')[0];
    const about = [row.company, place && place !== town.name ? place : '', (payParts(row) || {}).amount].filter(Boolean).join(', ');
    return el('li', {}, el('button', {type: 'button', class: 'duo-job', 'data-id': row.id, onclick: (e) => { turnSide(side); S.order = ids; openDetail(row.id, e.currentTarget); }},
      el('span', {class: 'duo-title', text: row.title}), el('span', {text: about})));
  };
  return el('section', {}, el('h3', {text: sideName(side)}), cards.length ? el('ul', {}, cards.slice(0, TOWN_JOBS).map(line)) : el('p', {text: T('both_no_home')}),
    there.size > TOWN_JOBS ? el('button', {type: 'button', class: 'btn btn-board', onclick: () => seeTown(side, town)}, T('both_all', {n: num(there.size)})) : null);
}

// Every job of one of the two in a town: their own list, narrowed to it.
function seeTown(side, town) {
  turnSide(side);
  Object.assign(S.filters, FILTERS_CLEAR, town.country ? {gap: town.key} : {country: REMOTE});
  S.limit = PAGE;
  openSide(side);
  $('#h-results').focus({preventScroll: true});
  ($('#gap-on').hidden ? $('#shown') : $('#gap-on')).scrollIntoView({block: 'start'});
}

// Who leaves with the person, in a line: "Cuoco, 3 anni di esperienza, inglese B2".
function otherSaid() {
  const {years, languages} = S.other;
  return [otherName(), years == null ? '' : T(years ? (years === 1 ? 'years_one' : 'years_n') : 'years_none', {n: years}),
    ...(languages || []).map((l) => (l.level === 'native' ? language(l.code) : `${language(l.code)} ${l.level}`))].filter(Boolean).join(', ');
}

// Their job, languages and years, in a sheet of its own. `field`: where to start from; `speaks`: a language just said to
// be theirs.
function openPartner(field = '', speaks = '') {
  const now = S.other || newOther('');
  S.draft = {...now, choices: now.choices.map((c) => ({...c})), languages: (now.languages || S.settings.languages).map((l) => ({...l}))};
  if (speaks && !S.draft.languages.some((l) => l.code === speaks)) S.draft.languages.push({code: speaks, level: 'B2'});
  $('#p-title').value = now.title || jobsSaid(now.choices);
  $('#p-years').value = now.years ?? '';
  $('#p-off').hidden = !S.other;
  $('#p-go').textContent = T(S.view === 'review' ? 'p_done' : 'p_go');
  fieldError('#p-error', '');
  renderPartner();
  openOver($('#partner'));
  $(speaks ? `#p-language-${S.draft.languages.findIndex((l) => l.code === speaks)}` : field || (S.other ? '#p-h' : '#p-title')).focus();
}

// The jobs the title was read as, or the nearest when it names none.
function renderPartner() {
  const {choices, close} = S.draft;
  const offers = choices.length ? choices : close;
  $('#p-jobs').replaceChildren(...offers.map((c, i) => el('li', {class: 'choice'},
    el('input', {type: 'checkbox', id: `p-job-${i}`, checked: c.checked, onchange: (e) => { c.checked = e.target.checked; }}),
    el('label', {for: `p-job-${i}`, class: 'name', text: capital(jobName(c))}))));
  languageRows('p-language', S.draft.languages);
}

async function takePartner() {
  const {draft} = S;
  const title = $('#p-title').value.trim();
  const years = parseInt($('#p-years').value, 10);
  draft.years = Number.isNaN(years) ? null : Math.max(0, Math.min(50, years));
  if (!title) { fieldError('#p-error', T('two_which')); $('#p-title').focus(); return; }
  const near = picked(draft.close);
  if (near.length) Object.assign(draft, {choices: near, close: [], title});
  if (title !== draft.title && title !== jobsSaid(draft.choices)) {
    $('#p-go').disabled = true;
    try {
      const read = await ask('otherTitle', {title, settings: {...S.settings, languages: draft.languages, ui: S.lang}});
      Object.assign(draft, {title, choices: offered(read.suggestions), skills: read.skills, close: read.close, marks: {}, has: []});
    } catch (e) {
      fieldError('#p-error', S.away ? T('away_search') : T('error', {msg: e.message}));
      return;
    } finally {
      $('#p-go').disabled = false;
    }
  }
  if (S.draft !== draft) return;                       // closed in the meantime
  if (picked(draft.choices).length > MAX_OCCUPATIONS) { fieldError('#p-error', T('occ_max')); return; }
  if (!picked(draft.choices).length) {
    fieldError('#p-error', T(draft.close.length ? 'two_near' : draft.choices.length ? 'occ_pick' : 'two_none', {title}));
    renderPartner();
    return;
  }
  setOther(draft);
  leavePartner();
}

// Their search joins the person's, or leaves it.
function leavePartner() {
  $('#partner').close();
  persist();
  if (S.view === 'review') { renderReview(); return; }
  if (S.view === 'results') run();
}

function toggleFresh() {
  S.filters.fresh = !S.filters.fresh;
  S.limit = PAGE;
  renderResults();
  persist();
  const chip = $('#sum-chips .new button');
  if (chip) chip.focus();
}

// Under a list that holds nothing, or next to nothing in the countries asked for: what to do about it.
const FEW = 5;

function renderEmpty(found) {
  const f = S.filters;
  const plain = !activeFilters() && !f.gap;
  const here = plain && S.analysed > 0 && S.settings.countries.length > 0;
  const box = $('#no-results');
  box.hidden = S.scoring || found > (here ? FEW : 0);
  // Nothing found and nothing narrowing it: the filters have nothing to act on.
  $('#view-results').classList.toggle('nothing', !S.scoring && !found && plain);
  if (box.hidden) return;
  let text = 'no_results', action = 'f_reset', other = '';
  if (found) [text, action] = ['few_here', 'wider'];
  else if (f.saved && !Object.keys(S.saved).length) [text, action] = ['no_saved', 'show_all'];
  else if (!S.analysed) [text, action] = ['no_results', 'change'];
  else if (here) [text, action, other] = ['no_results_here', 'wider', 'show_rejected'];
  else if (plain) [text, action] = ['no_results_none', 'show_rejected'];
  $('#no-results-text').textContent = T(text, {where: whereSaid()});
  for (const [id, does] of [['#no-results-btn', action], ['#no-results-other', other]]) {
    const button = $(id);
    button.hidden = !does;
    button.dataset.action = does;
    button.textContent = does ? T(does) : '';
  }
}

// The same search in every country, without going back to the start. Italy stays out of it for who reads in Italian,
// unless it was one of the countries asked for.
function widen() {
  S.settings.abroad = S.lang === 'it' && !S.settings.countries.includes(HOME);
  S.countriesAll = !S.settings.abroad;
  S.settings.countries = [];
  persist();
  run();
  $('#h-results').focus();
}

function emptyAction(action) {
  if (action === 'change' && S.side === 'other') { openPartner(); return; }
  if (action === 'change') { renderReview(); show('review'); return; }
  if (action === 'wider') { widen(); return; }
  if (action === 'show_all') S.filters.saved = false;
  else if (action === 'show_rejected') S.filters.level = 'all';
  else Object.assign(S.filters, FILTERS_CLEAR);
  S.limit = PAGE;
  renderResults();
  persist();
  ($('#jobs .open') || $('#h-results')).focus();
  if (S.filters.level === 'all') readRest();
}

function renderMarks() {
  const box = $('#marks-box');
  box.hidden = !S.marksChanged || S.scoring;
  $('#marks-text').textContent = T('marks_pending', {n: num(S.marksChanged)});
}

const VERDICT = {pass: 'v_pass', review: 'v_review', reject: 'v_reject'};

function ageText(row) {
  if (row.age == null) return '';
  if (row.age <= 0) return T('age_today');
  const rtf = new Intl.RelativeTimeFormat(locale(), {numeric: 'auto'});
  return T('age_days', {when: row.age < 60 ? rtf.format(-row.age, 'day') : rtf.format(-Math.round(row.age / 30), 'month')});
}

// The pay as a figure and its unit apart, so a column of them can be read down like times on a board.
function payParts(row) {
  const pay = payOf(row);
  if (!pay || (!pay.low && !pay.high)) return null;
  return {amount: ends(pay.low, pay.high), unit: T(row.pay.basis === 'net' ? 'pay_unit_net' : 'pay_unit')};
}
const ends = (low, high) => (low && high && low !== high ? euroRange(low, high) : euros(high || low));

// The destination: the country by name in the page's language, then the place as the posting writes it and how
// the job is worked there.
function whereParts(row, how = true) {
  const name = row.country ? country(row.country) : (row.remote === 'remote' ? T('remote_europe') : '');
  const mode = how && (row.remote === 'remote' || row.remote === 'hybrid') ? row.remote : '';
  // The country is said above in the page's language: "Greece" alone, or after the city, says nothing more.
  const above = [name, englishCountry(row.country), row.country].filter(Boolean).map((c) => c.toLowerCase());
  const parts = row.location && !(row.remote === 'remote' && !row.country) ? String(row.location).split(/,\s*/) : [];
  if (parts.length && above.includes(parts[parts.length - 1].trim().toLowerCase())) parts.pop();
  // "Stockholm, Stockholm" is said once.
  const place = parts.filter((x, i) => x.trim() !== (parts[i - 1] || '').trim()).join(', ');
  const said = mode && new RegExp(`\\b(${mode}|${T(mode).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})\\b`, 'i').test(place);
  const worked = mode && !said && (row.country || mode !== 'remote') ? T(mode).toLowerCase() : '';
  return {name, place, worked, line: [place, worked].filter(Boolean).join(' · ')};
}

// The destination as the board writes it: the country's code on two flaps. Its name is always beside it.
const codeFlaps = (code) => el('span', {class: 'dep-code', 'aria-hidden': 'true'}, [...(code || 'EU')].map((ch) => el('i', {text: ch})));

// The other towns of the same job, behind one button on its card; each opens its own posting.
function towns(row, also, key) {
  const pay = (payParts(row) || {}).amount;
  // How it is worked is said only where it is not as on the card.
  const at = (r) => { const where = whereParts(r, r.remote !== row.remote); return where.line || where.name; };
  const list = also.map((r) => ({r, at: at(r), pay: (payParts(r) || {}).amount}))
    .sort((a, b) => a.at.localeCompare(b.at, locale()));
  const box = el('ul', {class: 'towns', id: `also-${row.id}`, hidden: !S.unfolded.has(key)}, list.map(({r, at: town, pay: own}) => el('li', {},
    el('button', {type: 'button', class: 'town', 'data-id': r.id, onclick: (e) => openDetail(r.id, e.currentTarget)}, town,
      own && own !== pay ? el('span', {text: ` ${own}`}) : null))));
  const button = el('button', {type: 'button', class: 'also-btn', 'aria-controls': box.id, 'aria-expanded': String(!box.hidden),
    onclick: (e) => {
      box.hidden = !box.hidden;
      S.unfolded[box.hidden ? 'delete' : 'add'](key);
      e.currentTarget.setAttribute('aria-expanded', String(!box.hidden));
    }}, icon('fold'), el('span', {text: T(also.length === 1 ? 'also_one' : 'also', {n: num(also.length)})}));
  return el('div', {class: 'also'}, button, box);
}

function card(row, also = [], key = '') {
  // Quiet beside the employer: when, for which occupation, and whether it was opened already.
  const about = [ageText(row), S.tracks.length > 1 && S.tracks[row.track] ? T('occupation', {name: called(S.tracks[row.track].label)}) : '',
    S.opened.has(row.id) ? T('opened_badge') : ''].filter(Boolean);
  const facts = [stageOf(row.id) ? stageLine(row.id) : '', ...(row.flags || []).map((f) => T(`flag_${f}`))].filter(Boolean);
  const titleId = `t-${row.id}`;
  const pay = payParts(row);
  const where = whereParts(row);
  const skills = row.skills || [];
  const asksLanguage = (row.gate || {}).gate === 'language';
  const why = (name, cls, text) => el('li', {class: cls}, icon(name), el('span', {}, text));
  // Why it fits and what stands in the way, a line each.
  const lines = [
    skills.length ? why('fits', 'why', [el('span', {class: 'why-what', text: T(row.own ? 'why_own' : 'why_trade')}), ` ${skills.join(', ')}`]) : null,
    foreign(row) && !asksLanguage ? why('lang', 'heed', T('why_written', {lang: language(foreign(row))})) : null,
    row.years && (row.gate || {}).gate !== 'experience' ? why('stop', 'heed', T(row.years[1] == null ? 'gate_years' : 'gate_experience', {asked: row.years[0], have: row.years[1]})) : null,
    row.gate ? why('stop', 'stop', gateText(row.gate)) : null,
  ].filter(Boolean);
  return el('li', {class: `job${S.opened.has(row.id) ? ' opened' : ''}`},
    el('article', {'aria-labelledby': titleId},
      el('div', {class: 'mark'},
        el('p', {class: `score s-${row.verdict}`}, el('span', {class: 'n', text: String(row.score)}), el('span', {class: 'v', text: T(VERDICT[row.verdict])})),
        isNew(row) ? el('p', {class: 'new', text: T('new_badge')}) : null),
      el('div', {class: 'body'},
        el('h2', {id: titleId}, el('button', {type: 'button', class: 'open', 'data-id': row.id, onclick: (e) => openDetail(row.id, e.currentTarget)}, row.title)),
        el('p', {class: 'meta'}, el('strong', {text: row.company}), about.map((a) => el('span', {text: a})))),
      el('div', {class: 'marks'}, saveMark(row), compareMark(row)),
      el('div', {class: `trip${pay ? ' paid' : ''}`, 'data-country': row.country || 'remote'},
        codeFlaps(row.country),
        el('p', {class: 'where'}, el('strong', {text: where.place || where.name}),
          el('span', {text: [where.place ? where.name : '', where.worked].filter(Boolean).join(', ')})),
        pay ? el('p', {class: 'pay'}, el('span', {class: 'sum'}, el('strong', {text: pay.amount}), ' ', el('span', {text: pay.unit})),
          row.worth ? el('span', {class: 'like', text: T('worth_card', {amount: ends(row.worth.low, row.worth.high)})}) : null)
          : el('p', {class: 'pay none'}, el('span', {text: T('fact_pay_none')}))),
      lines.length || facts.length ? el('div', {class: 'says'}, lines.length ? el('ul', {class: 'lines'}, lines) : null,
        facts.length ? el('p', {class: 'facts'}, facts.map((f) => el('span', {text: f}))) : null) : null,
      also.length ? towns(row, also, key) : null));
}

// Saved from the list, without opening the job.
// Into the comparison or out of it. With three in it already, it opens and asks which one leaves its place.
function pickToCompare(id) {
  if (S.compare.includes(id)) S.compare = S.compare.filter((other) => other !== id);
  else if (S.compare.length < COMPARED) S.compare.push(id);
  else { S.compareNext = id; toCompare(); return; }
  renderDock();
}

function compareMark(row) {
  const on = S.compare.includes(row.id);
  return el('button', {type: 'button', class: 'save-mark', 'aria-pressed': String(on), 'aria-label': `${T('compare')}: ${row.title}, ${row.company}`, title: T('compare'),
    onclick: (e) => {
      const button = e.currentTarget;
      pickToCompare(row.id);
      if (S.compare.includes(row.id) === on) return;
      const now = compareMark(row);
      button.replaceWith(now);
      now.focus();
    }}, icon('compare', on));
}

// The last place of the action bar is the comparison's, as long as a job is in it.
function renderDock() {
  // Another search: what is no longer in the list leaves the comparison.
  if (!S.scoring && S.rows.length) S.compare = S.compare.filter((id) => S.rows.some((r) => r.id === id));
  $('#dock-compare').hidden = !S.compare.length;
  $('#dock-export').hidden = Boolean(S.compare.length);
  $('#dock-compare-n').textContent = num(S.compare.length);
}

function saveMark(row) {
  const on = Boolean(S.saved[row.id]);
  return el('button', {type: 'button', class: 'save-mark', 'aria-pressed': String(on), 'aria-label': `${T('save')}: ${row.title}, ${row.company}`,
    onclick: (e) => {
      toggleSaved(row.id, row);
      if (S.filters.saved) { renderResults(); ($('#jobs .save-mark') || $('#dock-saved')).focus(); return; }
      const now = saveMark(row);
      e.currentTarget.replaceWith(now);
      now.focus();
    }}, icon('save', on));
}

/* -------------------------------------------------------------- detail */
// `by`: which way it was turned to from another job, 0 when opened from the list.
async function openDetail(id, opener, by = 0) {
  S.opener = opener;
  S.openerId = id;
  // From the applications: it opens as it does in the list it came from.
  if (S.view === 'apps') turnSide(S.aside && !S.rows.some((r) => r.id === id) && S.aside.rows.some((r) => r.id === id) ? (S.side === 'me' ? 'other' : 'me') : S.side);
  const d = await askOf('detail', {id});
  if (!d || S.openerId !== id) return;
  S.opened.delete(id);         // to the end of the line: the oldest go first
  S.opened.add(id);
  persist();
  // Opening a job may bring the text its employer's list left out, and with it another score: the list says the same.
  const at = S.rows.findIndex((r) => r.id === id);
  if (at >= 0 && S.rows[at].score !== d.row.score) {
    S.rows[at] = d.row;
    renderResults();
  }
  $('#d-body').replaceChildren(...detailView(id, d));
  S.shown = {p: {...d.posting, pay: d.row.pay}, row: d.row};
  openDialog(d.posting, by);
  renderTurns(id);
}

/* ------------------------------------------------------- side by side */
// From the list, or from a job open over it: that one closes first.
function toCompare() {
  if (!$('#detail').open) { openCompare(); return; }
  S.compareBack = true;
  closeDetail();
}

async function openCompare() {
  const wanted = [...S.compare, ...(S.compareNext ? [S.compareNext] : [])];
  const list = await askOf('compare', {ids: wanted});
  if (!list || !list.length) { S.compare = []; S.compareNext = ''; renderDock(); if ($('#compare').open) $('#compare').close(); return; }
  // One no longer in the list, after another search, is not in the comparison either.
  const next = list.find((x) => x.row.id === S.compareNext);
  const three = list.filter((x) => x !== next);
  S.compare = three.map((x) => x.row.id);
  $('#c-body').replaceChildren(...compareView(three, next));
  const dialog = $('#compare');
  if (!dialog.open) { openOver(dialog); dialog.scrollTop = 0; }
  $('#c-h').focus({preventScroll: true});
}

function dropCompared(id) {
  S.compare = S.compare.filter((other) => other !== id);
  if (S.compareNext) { S.compare.push(S.compareNext); S.compareNext = ''; }
  openCompare();
}

function openCompared(id) {
  S.compareBack = true;
  $('#compare').close();
  openDetail(id, null);
}

// A table with the jobs across and what to choose by down the side; on a phone what each line is about goes above it.
function compareView(list, next) {
  const paid = list.filter((x) => x.worth);
  const middle = (x) => x.worth.low + x.worth.high;
  const most = Math.max(...paid.map(middle), 0);
  const best = paid.length > 1 && paid.filter((x) => middle(x) === most).length === 1 ? paid.find((x) => middle(x) === most) : null;
  const pct = (n) => new Intl.NumberFormat(locale(), {style: 'percent', signDisplay: 'exceptZero'}).format(n / 100);
  const said = (strong, more) => [el('strong', {text: strong}), more ? el('span', {text: more}) : null];
  const line = (key, cell, cls = '', none = 'f_paid_none') => {
    const cells = list.map((x) => [cell(x)].flat(Infinity).filter(Boolean));
    return cells.some((c) => c.length) ? el('div', {class: `c-line ${cls}`.trim(), role: 'row'}, el('div', {class: 'c-what', role: 'rowheader', text: T(key)}),
      cells.map((c) => el('div', {class: 'c-cell', role: 'cell'}, c.length ? c : el('span', {class: 'none', text: T(none)})))) : null;
  };
  const head = (x) => {
    const {row} = x;
    const where = whereParts(row);
    return el('div', {class: 'c-job', role: 'columnheader'},
      el('div', {class: 'c-top'}, codeFlaps(row.country),
        el('button', {type: 'button', class: 'c-drop', 'aria-label': T('c_drop', {title: row.title}), onclick: () => dropCompared(row.id)}, '×')),
      el('button', {type: 'button', class: 'c-title', onclick: () => openCompared(row.id)}, row.title),
      el('p', {class: 'c-co', text: row.company}),
      el('p', {class: 'c-where', text: [where.place, where.name].filter(Boolean).join(', ')}),
      el('p', {class: `score s-${row.verdict}`}, el('span', {class: 'n', text: String(row.score)}), el('span', {class: 'v', text: T(VERDICT[row.verdict])})));
  };
  const top = (cells) => el('div', {class: 'c-line c-head', role: 'row'}, el('div', {class: 'c-what', role: 'columnheader'}, el('span', {class: 'visually-hidden', text: T('c_offer')})), cells);
  const notes = el('div', {class: 'c-notes'});
  const add = addSaved();
  if (list.length === 1) {
    return [el('div', {class: 'c-table n2', role: 'table', 'aria-labelledby': 'c-h'}, top([head(list[0]),
      el('div', {class: 'c-slot', role: 'columnheader'}, icon('compare'), el('p', {text: T('c_one')}), el('button', {type: 'button', class: 'btn btn-light', onclick: () => $('#compare').close()}, T('c_back')))])), add].filter(Boolean);
  }
  const year = (paid[0] || {worth: null}).worth;
  if (year) {
    notes.append(el('p', {}, T('worth_note', {year: year.year, prices: year.prices_year}), ' ',
      el('a', {href: PAY_HOW, target: '_blank', rel: 'noopener'}, T('worth_how'), el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`}))));
    for (const code of new Set(paid.map((x) => x.row.country.toLowerCase()))) if (I18N.en[`worth_extra_${code}`]) notes.append(el('p', {text: T(`worth_extra_${code}`)}));
    notes.append(el('p', {text: T('c_month_note')}));
    for (const x of paid.filter((p) => p.worth.rough)) notes.append(el('p', {text: T('c_rough', {title: x.row.title})}));
  }
  const usual = list.find((x) => x.usual);
  if (usual) notes.append(el('p', {text: T('c_usual_note', {year: usual.usual.year})}));
  return [
    next ? el('p', {class: 'c-next', role: 'status', text: T('c_full', {title: next.row.title})}) : null,
    el('div', {class: `c-table n${list.length}`, role: 'table', 'aria-labelledby': 'c-h'},
      top(list.map(head)),
      line('f_paid', ({row}) => { const pay = payParts(row); return pay ? said(pay.amount, pay.unit) : el('span', {class: 'none', text: T('f_paid_none')}); }),
      line('c_net', ({worth: w}) => {
        const month = (n) => Math.round(n / 120) * 10;
        return w && said(ends(w.net[0], w.net[1]), T('c_month', {amount: ends(month(w.net[0]), month(w.net[1]))}));
      }),
      line('c_prices', ({row, prices: p}) => (!p ? (row.country ? null : said(T('c_prices_any'))) : p.vs ? said(pct(p.vs), T('c_prices_vs')) : said(T('c_prices_same')))),
      line('worth_h', (x) => {
        if (x.worth) return [...said(ends(x.worth.low, x.worth.high), T('pay_unit')), bar(middle(x) / most), x === best ? el('span', {class: 'c-best', text: T('c_best')}) : null];
        return x.usual && said(pct(x.usual.vs), T('c_usual'));
      }, 'c-worth'),
      line('c_lang', ({row, asks}) => [row.language ? el('strong', {text: T('why_written', {lang: language(row.language)})}) : null,
        asks.map((a) => {
          const met = a.codes.some((code) => speaks(code, a.level));
          const unknown = !person().languages.length;
          return el('span', {class: `c-ask ${unknown ? '' : met ? 'met' : 'short'}`.trim()}, icon(unknown ? 'lang' : met ? 'fits' : 'stop'),
            el('span', {text: T('c_ask', {lang: a.codes.map(language).join(T('c_or')), level: a.level === 'native' ? T('level_native') : a.level})}));
        })]),
      line('f_how', ({row}) => ['remote', 'hybrid', 'onsite'].includes(row.remote) && said(T(row.remote))),
      line('c_years', ({row, years: n}) => n && said(T(n === 1 ? 'c_years_one' : 'c_years_n', {n: num(n)}), row.years && row.years[1] != null ? T('c_years_more', {n: num(row.years[1])}) : '')),
      line('c_fits', ({row}) => (row.skills || []).length && el('span', {}, el('b', {text: T(row.own ? 'why_own' : 'why_trade')}), ` ${row.skills.join(', ')}`)),
      line('c_since', ({row}) => (row.posted || row.first_seen) && said(day(row.posted || row.first_seen))),
      line('c_guide', ({row}) => (row.country ? guideLink(row.country) : el('span', {text: T('c_prices_any')})), '', 'c_guide_none'),
      el('div', {class: 'c-line c-last', role: 'row'}, el('div', {class: 'c-what', role: 'rowheader'}, el('span', {class: 'visually-hidden', text: T('c_see')})),
        list.map(({row}) => el('div', {class: 'c-cell', role: 'cell'}, el('button', {type: 'button', class: 'btn btn-light', onclick: () => openCompared(row.id)}, T('c_see'), el('span', {class: 'visually-hidden', text: `: ${row.title}`}))))),
    ),
    add, notes.childNodes.length ? notes : null,
  ].filter(Boolean);
}

const bar = (part) => el('span', {class: 'bar', 'aria-hidden': 'true'}, el('i', {'data-w': String(part)}));
const speaks = (code, level) => person().languages.some((l) => l.code === code && LEVELS.indexOf(l.level) >= LEVELS.indexOf(level));

// While there is room, the saved jobs of this list are a tap away.
function addSaved() {
  const list = S.compare.length < COMPARED ? S.rows.filter((r) => S.saved[r.id] && !S.compare.includes(r.id)).slice(0, 4) : [];
  return list.length ? el('section', {class: 'c-add'}, el('h3', {text: T('c_saved')}), el('ul', {}, list.map((r) => el('li', {},
    el('button', {type: 'button', class: 'town', onclick: () => { S.compare.push(r.id); openCompare(); }}, r.title, el('span', {text: ` ${r.company}`})))))) : null;
}

// From one job to the next without going back to the list, in the list's order.
function renderTurns(id) {
  const at = S.view === 'results' ? S.order.indexOf(id) : -1;
  const box = $('#d-turns');
  box.hidden = at < 0 || S.order.length < 2 || S.compareBack;
  if (box.hidden) return;
  $('#d-prev').disabled = at === 0;
  $('#d-next').disabled = at === S.order.length - 1;
  $('#d-at').textContent = T('turn_at', {n: num(at + 1), total: num(S.order.length)});
}

function turnTo(by) {
  if ($('#d-turns').hidden || !$('#detail').classList.contains('sheet-job')) return;
  const at = S.order.indexOf(S.openerId) + by;
  const id = S.order[at];
  if (!id) return;
  // The card has to be on the page by the time the person goes back to it.
  if (at >= S.limit) { S.limit = at + PAGE; renderResults(); }
  openDetail(id, null, by);
}

// On a phone the job fills the screen, and its top bar stays while the text goes by: the employer, then, once the
// title has gone, the title.
function openDialog(p, by = 0) {
  const dialog = $('#detail');
  dialog.classList.remove('wide', 'reading');
  dialog.classList.add('sheet-job');
  $('#d-bar-in').replaceChildren(el('p', {class: 'd-bar-co', text: p.company}), el('p', {class: 'd-bar-title', 'aria-hidden': 'true', text: p.title}));
  $('#d-turns').hidden = true;
  openOver(dialog);
  dialog.scrollTop = 0;
  const body = $('#d-body');
  body.classList.remove('next', 'prev');
  if (by) { void body.offsetWidth; body.classList.add(by > 0 ? 'next' : 'prev'); }
  // Turning keeps the finger where it is; the title is said by the line beside the arrows.
  const arrow = by && document.activeElement && document.activeElement.closest('#d-turns');
  if (!arrow) $('#d-title').focus();
}

function closeDetail() {
  const dialog = $('#detail');
  if (dialog.open) dialog.close();
}

/* ------------------------------------------------------ the ticket sent */
// What an offer's ticket says (ticket.js draws it): the posting's own facts, in the page's language, and none of the
// person's. Read in Italian it leaves from Italy; in another language, or for Italy itself, the board names the country.
function ticketFacts({p, row}) {
  const where = whereParts(p, false);
  const pay = payParts(p);
  const goes = S.lang === 'it' && p.country && p.country !== HOME;
  const at = [where.place, goes ? where.name : p.country ? '' : where.name.charAt(0).toLowerCase() + where.name.slice(1)];
  const how = p.country && {remote: 'remote', hybrid: 'hybrid', onsite: 'onsite'}[p.remote];
  const since = p.posted_at || p.first_seen;
  return {
    id: p.id, title: p.title, line: [p.company, ...at].filter(Boolean).join(', '),
    ...(goes ? {from: HOME, to: p.country} : {word: p.country ? country(p.country) : T('tk_remote')}),
    pay: pay && {label: T('f_paid'), ...pay},
    worth: row.worth ? {label: T('tk_worth'), amount: ends(row.worth.low, row.worth.high), unit: T('pay_unit')} : null,
    cells: [how ? [T('tk_how'), T(how)] : null, row.language ? [T('tk_lang'), capital(language(row.language))] : null,
      since ? [T(p.posted_at ? 'f_since' : 'f_seen'), day(since)] : null].filter(Boolean),
    name: 'Abroadway', tagline: T('tk_tagline'), address: `${location.host}${location.pathname}`.replace(/\/app\/.*$/, ''),
  };
}

const fileName = (text) => text.normalize('NFKD').replace(/[^\w]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase().slice(0, 40);

async function openSend() {
  const facts = ticketFacts(S.shown);
  const said = [facts.title, facts.line].join(', ') + (facts.pay ? `: ${facts.pay.amount} ${facts.pay.unit}` : '');
  const sending = {url: offerLink(S.shown.p), text: said, name: `abroadway-${fileName(facts.title) || 'offer'}.png`, file: null};
  S.sending = sending;
  const card = $('#send-card');
  card.setAttribute('aria-label', said);
  await window.JSA_TICKET.draw(card, facts);
  $('#send-said').textContent = '';
  openOver($('#send'), true);
  $('#send-h').focus();
  // Ready before it is asked for: a browser hands a file over only right after a tap.
  const blob = await new Promise((done) => { card.toBlob(done, 'image/png'); });
  sending.file = blob && new File([blob], sending.name, {type: 'image/png'});
  const can = Boolean(sending.file && navigator.canShare && navigator.canShare({files: [sending.file]}));
  $('#send-share').hidden = !can;
  // Where the browser cannot hand the image to another app, saving it is the thing to press.
  $('#send-save').className = `btn ${can ? 'btn-light' : 'btn-accent'}`;
}

async function shareTicket() {
  const {file, text, url} = S.sending;
  try {
    await navigator.share({files: [file], text: `${text}\n${url}`});
  } catch (e) {
    if (e.name !== 'AbortError') copyOffer();
  }
}

async function copyOffer() {
  const {url} = S.sending;
  try {
    await navigator.clipboard.writeText(url);
    $('#send-said').textContent = T('send_copied');
  } catch {
    $('#send-said').textContent = T('send_no_copy', {url});
  }
}

// The top of a job: a strip of the board with what people look for first. Its score when it has one, then where,
// how much, how and since when. A thing the posting leaves out is left out here too, except the pay: that it is
// not said is worth knowing.
function ticket(p, scored = null, worth = null) {
  const pay = payParts(p);
  const where = whereParts(p, false);
  // "Remote in Europe" has already said how.
  const how = p.country && {remote: 'remote', hybrid: 'hybrid', onsite: 'onsite'}[p.remote];
  const since = p.posted_at || p.first_seen;
  const cell = (label, value, more, link) => el('div', {}, el('dt', {text: T(label)}), el('dd', {}, el('strong', {text: value}), more ? el('span', {text: more}) : null, link));
  const goes = el('div', {class: 'goes'}, codeFlaps(p.country), el('dt', {text: T('f_where')}), el('dd', {}, el('strong', {text: where.place || where.name || where.line}),
    where.place && where.name ? el('span', {text: where.name}) : null, guideLink(p.country), planButton(p.country, p)));
  return el('header', {class: 'ticket'},
    scored ? el('p', {class: `score s-${scored.verdict} big`}, el('span', {class: 'n', text: String(scored.score)}), el('span', {class: 'v', text: T(VERDICT[scored.verdict])})) : null,
    el('div', {class: 'ticket-job'}, el('h2', {id: 'd-title', tabindex: '-1', text: p.title}), el('p', {text: p.company})),
    el('dl', {class: 'strip'},
      goes,
      cell('f_paid', pay ? pay.amount : T('f_paid_none'), pay ? pay.unit : ''),
      worth ? cell('f_worth', ends(worth.low, worth.high), T('pay_unit')) : null,
      how ? cell('f_how', T(how)) : null,
      since ? cell(p.posted_at ? 'f_since' : 'f_seen', day(since), p.verified ? T('f_verified', {date: day(p.verified)}) : '') : null));
}

// What moving there takes, from the site's guides: written for people who leave from Italy.
const guideLink = (code, said = T('guide_link'), look = 'guide-link') => (GUIDES[code] ? el('a', {class: look, href: `../paesi/${GUIDES[code]}.html`, target: '_blank', rel: 'noopener'},
  said, el('span', {class: 'visually-hidden', text: `: ${country(code)} ${T('new_tab_note')}`})) : null);

function saveTile(id, p, then) {
  const on = Boolean(S.saved[id]);
  return tile('save', T('save'), on, () => { toggleSaved(id, p); then(); });
}

const tile = (name, label, pressed, onclick) => el('button', {type: 'button', class: 'tile', 'data-tile': name,
  'aria-pressed': pressed ? 'true' : 'false', onclick}, icon(name, pressed && (name === 'save' || name === 'compare')), el('span', {text: label}));

const sourceLine = (p) => (p.source ? T('fact_source', {source: PLATFORMS[String(p.source).toLowerCase()] || capital(String(p.source))}) : '');

// Why this score, in the few lines someone reads before deciding: what speaks for it, then what stands in the way.
function reasons(b, row = {}) {
  const yes = [], no = (b.gates || []).map(gateText);
  if (foreign(row) && !(b.gates || []).some((g) => g.gate === 'language')) no.push(T('why_written', {lang: language(foreign(row))}));
  const mine = new Set((person().skills || []).map((x) => x.toLowerCase()));
  const hits = b.skills ? [...new Set([...b.skills.must_have, ...b.skills.nice_to_have])] : [];
  const own = hits.filter((h) => mine.has(h.toLowerCase()));
  if (own.length) yes.push(T('r_own', {list: own.slice(0, 6).join(', ')}));
  else if (hits.length) yes.push(T('r_trade', {list: hits.slice(0, 5).join(', ')}));
  if (b.title && b.title.strong.length) yes.push(T('r_title', {list: b.title.strong[0]}));
  else if (b.title && b.title.avoid && b.title.avoid.length) no.push(capital(T('another_job', {list: b.title.avoid.slice(0, 3).join(', ')})));
  const s = b.seniority;
  if (s && s.years_required && !(b.gates || []).some((g) => g.gate === 'experience')) {
    (s.capped ? no : yes).push(T(s.years_profile == null ? 'r_years_asked' : 'r_years', {asked: s.years_required, have: s.years_profile}));
  }
  const line = (name, text) => el('li', {class: name === 'stop' ? 'no' : 'yes'}, icon(name), el('span', {text}));
  return el('ul', {class: 'reasons'}, yes.map((t) => line('fits', t)), [...new Set(no)].map((t) => line('stop', t)));
}

function detailView(id, d) {
  const p = d.posting;
  const row = S.rows.find((r) => r.id === id) || {};
  const url = safeUrl(p.url);
  const mark = (person().marks[id] || {}).value || '';
  const wide = !window.matchMedia('(max-width: 860px)').matches;
  // The row holds the pay already in euros a year; the posting holds it as written.
  return [
    ticket({...p, pay: row.pay}, d, d.row.worth),
    reasons(d.breakdown, d.row),
    el('div', {class: 'd-actions'},
      el('div', {class: 'd-main'}, url ? el('a', {class: 'btn btn-accent d-open', href: url, target: '_blank', rel: 'noopener noreferrer', onclick: () => remindSent(id)}, T('detail_open'),
        icon('open'), el('span', {class: 'visually-hidden', text: ` ${T('detail_open_note')}`})) : null,
      el('button', {type: 'button', class: 'btn btn-light d-cv', onclick: () => resumes.open(id, p)}, icon('note'), el('span', {class: 'd-long', text: T('resume_open')}), el('span', {class: 'd-short', 'aria-hidden': 'true', text: T('resume_short')})),
      el('button', {type: 'button', class: 'btn btn-light d-letter', onclick: () => openLetter(id, p)}, icon('letter'), el('span', {class: 'd-long', text: T('letter_open')}), el('span', {class: 'd-short', 'aria-hidden': 'true', text: T('letter_short')}))),
      el('div', {class: 'quick'},
        saveTile(id, p, () => refreshDetail(id, 'save')),
        tile('more', T('more_like'), mark === 'more', () => { setMark(id, p, mark === 'more' ? '' : 'more'); refreshDetail(id, 'more'); }),
        tile('less', T('not_for_me'), mark === 'less', () => { setMark(id, p, mark === 'less' ? '' : 'less'); refreshDetail(id, 'less'); }),
        S.tab === 'both' ? null : tile('compare', T('compare'), S.compare.includes(id), () => { pickToCompare(id); if (!S.compareNext) refreshDetail(id, 'compare'); }))),
    S.compare.includes(id) ? el('p', {class: 'small', role: 'status'}, T('c_in', {n: num(S.compare.length)}), ' ', el('button', {type: 'button', class: 'as-link', onclick: toCompare}, T('c_open'))) : null,
    mark ? el('p', {class: 'small', role: 'status', text: mark === 'more' ? T('marked_more') : T('marked_less')}) : null,
    stagePicker(id, p),
    worthView(p, d),
    leaveView(id, p, d.row),
    el('div', {class: 'd-grid'},
      el('details', {class: 'd-why', open: wide}, el('summary', {}, el('h3', {text: T('why', {score: d.score})})),
        S.tracks.length > 1 ? el('p', {class: 'small', text: T('why_track', {name: called(d.track)})}) : null,
        el('ul', {class: 'dims'}, dims(d.breakdown)),
        d.others && d.others.length ? el('p', {class: 'small', text: T('others', {list: d.others.map((o) => `${called(o.track)} ${o.score}`).join(', ')})}) : null,
        el('p', {class: 'small source', text: sourceLine(p)})),
      textView(p, person().skills || [])),
  ].filter(Boolean);
}

/* What the pay is worth in Italy: this offer's, step by step, or the average of its kind of job when it states none. */
function worthView(p, d) {
  const w = d.row.worth, u = d.usual;
  if (!w && !u) return null;
  const pct = (n) => new Intl.NumberFormat(locale(), {style: 'percent', signDisplay: 'exceptZero'}).format(n / 100);
  const out = (href, key) => el('a', {href, target: '_blank', rel: 'noopener'}, T(key), el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`}));
  if (!w) {
    return el('section', {class: 'worth'}, el('h3', {text: T('worth_h')}),
      el('p', {text: T(u.vs > 0 ? 'usual_more' : u.vs < 0 ? 'usual_less' : 'usual_same', {n: S.lang === 'it' ? withArticle(Math.abs(u.vs)) : Math.abs(u.vs)})}),
      el('p', {class: 'small'}, T('usual_note', {kind: u.kind, year: u.year}), ' ', out(`../${S.lang === 'it' ? 'dove' : 'where'}/#${encodeURIComponent(d.track)}`, 'usual_link')));
  }
  const line = (key, value, cls) => el('div', {class: cls}, el('dt', {text: T(key)}), el('dd', {text: value}));
  const extra = `worth_extra_${String(p.country).toLowerCase()}`;
  return el('section', {class: 'worth'}, el('h3', {text: T('worth_h')}),
    el('dl', {},
      line('worth_net', ends(w.net[0], w.net[1])),
      line('worth_prices', pct(w.prices)),
      line('worth_same', ends(w.low, w.high), 'sum')),
    I18N.en[extra] ? el('p', {class: 'small', text: T(extra)}) : null,
    el('p', {class: 'small'}, T('worth_note', {year: w.year, prices: w.prices_year}), w.rough ? ` ${T('worth_rough')}` : '', ' ', out(PAY_HOW, 'worth_how')));
}

/* What it takes to leave for this offer (money.js): its pay, its country's rule on the deposit, the person's own numbers. */
function leaveView(id, p, row) {
  if (!/^[A-Z]{2}$/.test(p.country || '') || p.country === HOME) return null;
  const pay = payOf(row), location = whereParts(p, false).place, net = Boolean(pay && row.pay.basis === 'net');
  const paid = pay && (pay.low || pay.high) ? {low: pay.low, high: pay.high, net} : null;
  return el('section', {class: 'worth m-invite'}, el('h3', {text: T('money_card_h')}), budgets.card(p.country, {id, p, paid, town: location.split(',')[0].trim(),
    job: {title: p.title, company: p.company || '', location}, said: paid ? `${ends(paid.low, paid.high)} ${T(net ? 'pay_unit_net' : 'pay_unit')}` : ''}));
}

/* The posting's text, laid out as its author meant it: the feed keeps lines and bullets, not the headings and
   lists they stood for. Nothing is added, left out or put in another order. */
const BULLET = /^\s*(?:[•●·‣▪◦–*]|-(?=\s))\s*/;
function textBlocks(text) {
  const lines = String(text).split('\n').map((l) => l.trim()).filter(Boolean);
  const blocks = [];
  lines.forEach((line, i) => {
    const bullet = BULLET.exec(line);
    if (bullet && line.length > bullet[0].length) {
      const last = blocks[blocks.length - 1];
      if (last && last.kind === 'list') last.items.push(line.slice(bullet[0].length));
      else blocks.push({kind: 'list', items: [line.slice(bullet[0].length)]});
      return;
    }
    const next = lines[i + 1] || '';
    // A heading: a short line that is no sentence, with something under it to head.
    const heads = line.length <= 80 && next && (/:$/.test(line) || (!/[.;,!…]$/.test(line) && (BULLET.test(next) || next.length > 80)));
    blocks.push({kind: heads ? 'head' : 'para', text: line});
  });
  return blocks;
}

// The person's own skills stand out where the posting names them.
function marked(text, skills) {
  const words = skills.filter((w) => w.length > 1).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).sort((a, b) => b.length - a.length);
  if (!words.length) return [text];
  return text.split(new RegExp(`(?<![\\p{L}\\p{N}])(${words.join('|')})(?![\\p{L}\\p{N}])`, 'giu')).map((part, i) => (i % 2 ? el('mark', {text: part}) : part));
}

function textView(p, skills = []) {
  const blocks = p.description ? textBlocks(p.description) : [];
  const body = p.description == null ? [el('p', {class: 'small', role: 'status', text: T('text_loading')})]
    : !blocks.length ? [el('p', {class: 'none', text: T('text_none')})]
      : blocks.map((b) => (b.kind === 'list' ? el('ul', {}, b.items.map((item) => el('li', {}, marked(item, skills))))
        : el(b.kind === 'head' ? 'h4' : 'p', {}, marked(b.text, skills))));
  return el('section', {class: 'd-text'}, el('h3', {text: T('description_h')}), el('div', {class: 'description'}, body),
    p.description_cut ? el('p', {class: 'small', text: T('description_cut')}) : null);
}

async function refreshDetail(id, tile) {
  const d = await askOf('detail', {id});
  if (d) $('#d-body').replaceChildren(...detailView(id, d));
  renderResults();
  const again = tile && $(`#d-body [data-tile="${tile}"]`);
  if (again) again.focus();
}

function dims(b) {
  const items = [];
  const line = (key, d, detail) => items.push(el('li', {},
    el('span', {class: 'dim', text: T(key)}),
    el('span', {class: 'bar', 'aria-hidden': 'true'}, el('i', {'data-w': d.max ? Math.max(0, d.points) / d.max : 0})),
    el('span', {class: 'pts', text: T('points', {p: num(d.points), max: num(d.max)})}),
    el('span', {class: 'detail', text: detail})));
  if (b.title) {
    const t = b.title;
    const hits = [...t.strong, ...t.good, ...t.weak];
    line('d_title', t, t.avoid && t.avoid.length && !t.strong.length ? T('another_job', {list: t.avoid.slice(0, 3).join(', ')}) : (hits.slice(0, 4).join(', ') || T('no_title_hit')));
  }
  if (b.skills) line('d_skills', b.skills, [...b.skills.must_have, ...b.skills.nice_to_have].slice(0, 8).join(', ') || T('no_skill_hit'));
  if (b.domain) line('d_domain', b.domain, b.domain.matched.slice(0, 6).join(', ') || T('no_domain_hit'));
  if (b.location) line('d_location', b.location, placeText(b.location));
  if (b.seniority) {
    const s = b.seniority;
    const level = T(`lvl_${s.detected}`);
    let text = s.years_required ? T(s.years_profile == null ? 'sen_asked' : 'sen_line', {level, asked: s.years_required, have: s.years_profile}) : T('sen_none', {level});
    if (s.capped) text += ` — ${T('sen_capped')}`;
    line('d_seniority', s, text);
  }
  if (b.penalties) items.push(el('li', {}, el('span', {class: 'dim', text: T('d_penalty')}), el('span', {class: 'bar', 'aria-hidden': 'true'}),
    el('span', {class: 'pts', text: num(b.penalties.points)}), el('span', {class: 'detail', text: b.penalties.matched.join(', ')})));
  if (b.feedback) {
    const f = b.feedback;
    const like = f.more ? T('fb_like', {title: f.more.title, company: f.more.company}) : '';
    const unlike = f.less ? T('fb_unlike', {title: f.less.title, company: f.less.company}) : '';
    items.push(el('li', {}, el('span', {class: 'dim', text: T('d_feedback')}), el('span', {class: 'bar', 'aria-hidden': 'true'}),
      el('span', {class: 'pts', text: (f.points > 0 ? '+' : '') + num(f.points)}), el('span', {class: 'detail', text: [like, unlike].filter(Boolean).join('; ')})));
  }
  return items;
}

function placeText(l) {
  const why = String(l.why || '');
  let m;
  if (why === 'remote') return T('loc_remote');
  if (why === 'preferred city') return `${l.value} — ${T('loc_city')}`;
  if ((m = why.match(/^target country \((\w*)\)/))) return `${l.value} — ${T('loc_country', {c: country(m[1])})}`;
  if (why === 'location unknown') return T('loc_unknown');
  if ((m = why.match(/^outside targets \((\w*)\)/))) return `${l.value} — ${T('loc_outside', {c: country(m[1])})}`;
  return `${l.value} — ${why}`;
}

function gateText(g) {
  const reason = String(g.reason || '');
  let m;
  if (g.gate === 'language' && (m = reason.match(/requires (.+?) at ~(\w+) \(profile: (.+?)\)/))) {
    const code = ENGLISH_NAMES[m[1].toLowerCase()] || m[1].toLowerCase();
    const have = m[3] === 'none' ? T('gate_none') : (m[3] === 'native' ? T('level_native') : m[3]);
    return T('gate_language', {lang: language(code), need: m[2] === 'native' ? T('level_native') : m[2], have});
  }
  if (g.gate === 'experience' && (m = reason.match(/asks (\d+) years \(profile: (\d+)\)/))) return T('gate_experience', {asked: m[1], have: m[2]});
  if (g.gate === 'keyword' && (m = reason.match(/mentions '(.+)'/))) return T('gate_keyword', {w: m[1]});
  if (g.gate === 'location') return T('gate_location');
  if (g.gate === 'seniority') return T('gate_seniority');
  if (g.gate === 'terms') return T('gate_terms');
  if (g.gate === 'another_job') return T('gate_another_job', {job: g.job});
  return T('gate_other', {reason});
}

/* -------------------------------------------------------- applications */
// What the device keeps of a job the person saved or applied for: enough to name it and find it again.
const jobRecord = (p) => ({title: p.title, company: p.company, url: safeUrl(p.url), country: p.country || '', location: p.location || ''});
// What the person writes about a job they follow: a note, the next date and its time, how it ended.
const EXTRAS = ['note', 'next', 'at', 'end'];
const extras = (job) => Object.fromEntries(EXTRAS.filter((k) => job && job[k]).map((k) => [k, job[k]]));
const trackOf = (id) => S.apps[id] || S.saved[id] || null;
// The applications, and the jobs saved with something written about them: what there is to lose.
const followed = () => Object.keys(S.apps).length + toSend().filter((id) => S.preps[id] || Object.keys(extras(S.saved[id])).length).length;
// An interview goes with its job: once that is taken off the list it is not kept, and comes back if the job is put back.
const followedPreps = () => Object.fromEntries(Object.entries(S.preps).filter(([id]) => trackOf(id)));
const appOf = (id) => S.apps[id] || null;
const lastStep = (app) => app.steps[app.steps.length - 1];
const stageOf = (id) => (appOf(id) ? lastStep(appOf(id)).s : '');
const stageLine = (id) => { const last = lastStep(appOf(id)); return T(`on_${last.s}`, {date: day(last.d)}); };
const daysSince = (iso) => Math.max(0, Math.round((Date.parse(`${today()}T12:00:00Z`) - Date.parse(`${iso}T12:00:00Z`)) / 864e5));
// Today where the person is: an application sent at one in the morning is not yesterday's.
function today() {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((x) => String(x).padStart(2, '0')).join('-');
}

// Applications read back from the device or from a copy: anything that is not one is dropped, never shown.
function cleanApps(data) {
  const out = {};
  for (const [id, a] of Object.entries(data && typeof data === 'object' ? data : {})) {
    const steps = (Array.isArray(a && a.steps) ? a.steps : []).filter((x) => x && STAGES.includes(x.s) && day10(x.d)).map((x) => ({s: x.s, d: day10(x.d)}));
    if (steps.length && a.title) out[String(id)] = {...cleanJob(a), steps};
  }
  return out;
}
const cleanJob = (a) => {
  const text = (v) => String(v ?? '').slice(0, 300);
  const next = day10(a.next);
  return {title: text(a.title), company: text(a.company), url: String(safeUrl(a.url)), country: /^[A-Z]{2}$/.test(a.country) ? a.country : '', location: text(a.location),
    ...extras({note: String(a.note ?? '').slice(0, NOTE_MAX), next, at: next && /^\d{2}:\d{2}$/.test(a.at) ? a.at : '', end: ENDS.includes(a.end) ? a.end : ''})};
};

// The stage the person taps. The one it already has takes the last step back; an earlier or later one is the next step.
function setStage(id, p, stage) {
  const app = appOf(id);
  if (app && lastStep(app).s === stage) { dropStep(id, app.steps.length - 1); return; }
  if (app) app.steps.push({s: stage, d: today()});
  else {
    // The note goes with the application. The date does not: it was the day to send it by, and it is sent.
    const {note} = S.saved[id] || {};
    S.apps[id] = {...jobRecord(p), ...extras({note}), steps: [{s: stage, d: today()}]};
    if (note) delete S.saved[id].note;
  }
  tidyDates(id);
  persist();
  renderNav();
}

// A step marked by mistake. With the last one the application goes, and what was written about the job stays with it, saved.
function dropStep(id, at) {
  const app = appOf(id);
  app.steps.splice(at, 1);
  if (app.steps.length) tidyDates(id);
  else {
    if (app.note) S.saved[id] = {...jobRecord(app), ...S.saved[id], note: app.note};
    delete S.apps[id];
  }
  persist();
  renderNav();
}

// A new step answers the date that was waited for; what is over waits for none, and only what is over has an end.
function tidyDates(id) {
  const app = appOf(id), over = stageOf(id) === 'closed';
  if (over || (app.next && app.next < today())) { delete app.next; delete app.at; }
  if (!over) delete app.end;
}

function stagePicker(id, p) {
  const now = stageOf(id);
  return el('div', {class: 'stages', role: 'group', 'aria-labelledby': 'stages-h'},
    el('h3', {id: 'stages-h', text: T('stages_h')}),
    el('div', {class: 'stage-row'}, STAGES.map((stage) => el('button', {type: 'button', class: `stage st-${stage}`, 'data-tile': stage,
      'aria-pressed': String(stage === now), onclick: () => { setStage(id, p, stage); refreshDetail(id, stage); }}, T(`st_${stage}`)))),
    el('p', {class: 'small', id: 'stage-say', role: 'status', text: now ? `${stageLine(id)}. ${T('stages_undo')}` : T('stages_help')}),
    now === 'closed' ? null : prepButton(id, p, now === 'interview' ? 'btn btn-night small-btn' : 'btn btn-light small-btn'),
    trackOf(id) ? el('details', {class: 'stage-track', open: S.trackOpen === id || Boolean(trackOf(id).note || trackOf(id).next), ontoggle: (e) => { S.trackOpen = e.target.open ? id : ''; }},
      el('summary', {text: T('track_open')}),
      trackPanel(id, 'd', (redraw) => {
        if (redraw) refreshDetail(id, stageOf(id) || 'save');
        else if (stageOf(id)) $('#stage-say').textContent = `${stageLine(id)}. ${T('stages_undo')}`;
      })) : null);
}

/* What the person writes about a job they follow: when each step was, the next date, how it ended, a note. Kept as it is
   typed, with nothing to press. `changed(redraw)` tells the screen it stands in, and whether the stage is another one. */
function trackPanel(id, where, changed) {
  const job = trackOf(id), stage = stageOf(id) || 'save', key = (name) => `${where}-${name}-${id}`;
  const keep = (field, value) => { if (value) job[field] = value; else delete job[field]; persist(); };
  // A year being typed is a date already for the browser (0002, 0020, 0202): those are let through and never kept.
  const real = (v) => day10(v) >= '2000-01-01' && day10(v) <= '2100-01-01';
  const field = (name, label, input, cls) => el('div', {class: `t-field${cls ? ` ${cls}` : ''}`}, el('label', {for: key(name), text: label}), input);
  const steps = stage === 'save' ? [] : job.steps.map((x, i) => field(`step${i}`, T(`on_${x.s}`, {date: ''}).trim(), el('span', {class: 't-row'},
    el('input', {type: 'date', id: key(`step${i}`), value: x.d, max: today(),
      onchange: (e) => { if (real(e.target.value) && e.target.value <= today()) { x.d = e.target.value; persist(); changed(); } },
      onblur: (e) => { e.target.value = x.d; }}),
    job.steps.length > 1 ? el('button', {type: 'button', class: 't-off', 'aria-label': `${T('remove')}: ${T(`st_${x.s}`)}`,
      onclick: () => { dropStep(id, i); changed(true); }}, T('remove')) : null)));
  const calendar = el('p', {class: 't-cal', hidden: !job.next},
    el('button', {type: 'button', class: 'btn btn-light small-btn', onclick: () => download(T('next_file'), 'text/calendar;charset=utf-8', `${icsLines(nextFacts(id)).join('\r\n')}\r\n`)},
      icon('date'), T('remind_ics')),
    el('a', {href: job.next ? googleDate(nextFacts(id)) : null, target: '_blank', rel: 'noopener noreferrer'}, T('remind_google'), el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`})));
  const time = el('input', {type: 'time', id: key('at'), value: job.at || '', disabled: !job.next, onchange: (e) => { keep('at', e.target.value); dated(); }});
  function dated() {
    calendar.hidden = !job.next;
    time.disabled = !job.next;
    if (job.next) calendar.querySelector('a').href = googleDate(nextFacts(id));
    else { delete job.at; time.value = ''; persist(); }
    changed();
  }
  const next = stage === 'closed' ? null : el('div', {class: 't-next'},
    field('next', T(`next_${stage}`), el('input', {type: 'date', id: key('next'), value: job.next || '',
      onchange: (e) => { if (!e.target.value || real(e.target.value)) { keep('next', e.target.value); dated(); } },
      onblur: (e) => { e.target.value = job.next || ''; }})),
    field('at', T('track_time'), time), calendar);
  const end = stage !== 'closed' ? null : field('end', T('end_q'), el('select', {id: key('end'), onchange: (e) => { keep('end', e.target.value); changed(); }},
    ['', ...ENDS].map((x) => el('option', {value: x, selected: x === (job.end || '')}, T(`end_${x || 'any'}`)))));
  const note = field('note', T('track_note'), el('textarea', {id: key('note'), rows: '3', maxlength: String(NOTE_MAX), placeholder: T('track_note_hint'),
    'aria-describedby': key('here'), oninput: (e) => { keep('note', e.target.value); changed(); }}), 't-note');
  note.querySelector('textarea').value = job.note || '';
  return el('div', {class: 'track'}, steps.length ? el('div', {class: 't-steps'}, steps) : null, next, end, note,
    el('p', {class: 'small', id: key('here'), text: T(S.remember ? 'track_here' : 'apps_not_kept')}));
}

// The next date as a calendar has it: an hour when it has a time, or else the whole day. The same job keeps the same
// event: a date changed and added again moves the one already there.
function nextFacts(id) {
  const job = trackOf(id), plain = (iso) => iso.replace(/-/g, '');
  const title = T('next_title', {what: T(`next_${stageOf(id) || 'save'}`), title: job.title, company: job.company});
  const facts = {title, text: '', url: String(safeUrl(job.url)), uid: `job-${id.replace(/[^\w.-]+/g, '-')}`};
  const end = new Date(`${job.next}T${job.at || '12:00'}:00Z`);          // the clock on the wall, whatever the zone
  end.setTime(end.getTime() + (job.at ? 36e5 : 864e5));
  const [last, clock] = end.toISOString().split('T');
  return job.at ? {...facts, from: `${plain(job.next)}T${job.at.replace(':', '')}00`, to: `${plain(last)}T${clock.slice(0, 5).replace(':', '')}00`, alarms: ['-P1D', '-PT1H']}
    : {...facts, from: plain(job.next), to: plain(last), alarms: ['-PT15H']};
}

// Back from the employer's page, the question is whether it was sent.
function remindSent(id) {
  const say = $('#stage-say');
  if (say && !stageOf(id)) say.textContent = T('stages_sent');
}

function renderNav() {
  const open = Object.keys(S.apps).filter((id) => stageOf(id) !== 'closed').length + toSend().length;
  const node = $('#nav-apps-n');
  node.hidden = !open;
  node.textContent = num(open);
}

// Saved and not sent yet: the first thing to do.
const toSend = () => Object.keys(S.saved).filter((id) => !S.apps[id]);

/* The moving plan (plan.js) of a country: from an offer, from the country's card, from the applications, from a guide. */
const planButton = (code, p = null, look = 'guide-link') => (/^[A-Z]{2}$/.test(code || '') && code !== HOME
  ? el('button', {type: 'button', class: `${look} plan-link`, onclick: () => {
    if (!$('#detail').open) { openPlan(code, p); return; }
    S.after = () => openPlan(code, p);
    closeDetail();
  }}, T(S.plans[code] ? 'plan_open' : 'plan_make'), el('span', {class: 'visually-hidden', text: `: ${country(code)}`})) : null);

function openPlan(code, p = null) {
  S.planFrom = S.view === 'plan' ? S.planFrom : S.view;
  S.plan = code;
  if (p) S.planJob = {country: code, job: {title: p.title, company: p.company || '', location: whereParts(p, false).place}};
  planner.render(code);
  show('plan');
}

function closePlan() {
  goBackTo({results: 'results', review: 'review', apps: 'apps'}[S.planFrom] || 'start');
}

// From a plan to the jobs of its country: the first screen, with the country chosen.
function seekIn(code) {
  Object.assign(S.settings, {countries: [code], abroad: false});
  S.countriesAll = false;
  show('start');
  $('#title-input').focus();
}

/* Getting ready for a job's interview (interview.js): from the opened job, or from the applications, where the posting may be gone. */
const prepButton = (id, p, look) => el('button', {type: 'button', class: `${look} prep-open`, onclick: () => {
  const go = () => { S.prepFrom = S.view; interviews.open(id, p); show('prep'); };
  if (!$('#detail').open) { go(); return; }
  S.after = go;
  closeDetail();
}}, icon('talk'), T(S.preps[id] ? 'prep_open' : 'prep_make'), el('span', {class: 'visually-hidden', text: `: ${(p || trackOf(id)).title}`}));

function closePrep() {
  goBackTo(S.prepFrom === 'results' ? 'results' : S.prepFrom === 'apps' || Object.keys(S.apps).length ? 'apps' : 'start');
}

// What the posting pays, as the preparation keeps it: euros a year, and what they are worth in Italy.
function paidOf(id) {
  const row = S.rows.find((r) => r.id === id), pay = row && payOf(row);
  if (!pay || (!pay.low && !pay.high)) return null;
  const {low = 0, high = 0} = row.worth || {};
  return {low: pay.low || 0, high: pay.high || 0, net: row.pay.basis === 'net', wlow: low, whigh: high};
}

// The next date of an application, for the calendar the person already uses.
const toCalendar = (id) => el('p', {class: 't-cal'},
  el('button', {type: 'button', class: 'btn btn-light small-btn', onclick: () => download(T('next_file'), 'text/calendar;charset=utf-8', `${icsLines(nextFacts(id)).join('\r\n')}\r\n`)},
    icon('date'), T('remind_ics')),
  el('a', {href: googleDate(nextFacts(id)), target: '_blank', rel: 'noopener noreferrer'}, T('remind_google'), el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`})));

async function copyWords(text, done) {
  try {
    await navigator.clipboard.writeText(text);
    $('#prep-said').textContent = done;
  } catch {
    $('#prep-said').textContent = T('prep_no_copy');
  }
}

// The moves being planned, among the applications: how far each one is, and its next day.
function renderPlans() {
  const codes = Object.keys(S.plans);
  $('#apps-plans').hidden = !codes.length;
  $('#apps-plans ul').replaceChildren(...codes.map((code) => {
    const n = planner.count(code), next = planner.next(code), {job} = S.plans[code];
    return el('li', {class: 'app-row'}, el('div', {class: 'app-job'}, el('h3', {}, codeFlaps(code), country(code)),
      job ? el('p', {class: 'meta', text: [job.title, job.company].filter(Boolean).join(', ')}) : null,
      n ? el('p', {class: 'small', text: T('plan_so_far', {n: num(n.done), all: num(n.all)})}) : null,
      next ? el('p', {class: 'next'}, icon('date'), el('span', {text: `${next.text}: ${weekday(next.due)}, ${inDays(next.due)}`})) : null),
    el('div', {class: 'app-do'}, el('button', {type: 'button', class: 'btn btn-light', onclick: () => openPlan(code)}, T('plan_open'), el('span', {class: 'visually-hidden', text: `: ${country(code)}`}))));
  }));
  // How far each is comes with the rules of its country: read once, then said.
  if (codes.length && !planner.count(codes[0])) planner.load().then(() => { if (S.view === 'apps') renderPlans(); }, () => {});
}

function openApps() {
  if (S.view === 'apps') { closeApps(); return; }
  S.undo = null;
  S.before = S.view;
  renderApps();
  show('apps');
}
function closeApps() { goBackTo(S.before === 'results' || S.before === 'review' ? S.before : 'start'); }

function renderApps() {
  // What needs the person first, what is over last.
  const groups = [['offer', []], ['interview', []], ['reply', []], ['sent', []], ['save', toSend()], ['closed', []]];
  const by = Object.fromEntries(groups);
  for (const id of Object.keys(S.apps)) by[stageOf(id)].push(id);
  // The nearest date first; then the longest without news, where news is awaited; the latest first where it is over.
  const next = (id) => trackOf(id).next || '9999';
  for (const stage of STAGES) by[stage].sort((a, b) => (stage === 'closed' ? -1 : 1) * lastStep(S.apps[a]).d.localeCompare(lastStep(S.apps[b]).d));
  for (const [, ids] of groups) ids.sort((a, b) => next(a).localeCompare(next(b)));
  const any = groups.some(([, ids]) => ids.length);
  $('#apps-device').textContent = T(any ? 'apps_device' : 'apps_none');
  const kept = any || Object.keys(S.plans).length > 0;
  $('#apps-remember').hidden = S.remember || !kept;
  $('#apps-board').hidden = !any;
  $('#apps-board').classList.toggle('one', groups.filter(([, ids]) => ids.length).length === 1);   // a phone's list says it already
  renderDates();
  renderPlans();
  $('#apps-sum').replaceChildren(...['save', ...STAGES].map((stage) => el('li', {class: by[stage].length ? null : 'zero'},
    el('b', {}, flaps(by[stage].length)), el('span', {text: T(`many_${stage}`)}))));
  $('#apps-list').replaceChildren(...groups.filter(([, ids]) => ids.length).map(([stage, ids]) => el('section', {class: 'app-group', 'aria-labelledby': `g-${stage}`},
    el('h2', {id: `g-${stage}`, text: T(`many_${stage}`)}), el('ul', {class: 'app-rows'}, ids.map((id) => appRow(id, stage))))));
  const undo = $('#apps-undo');
  undo.hidden = !S.undo;
  undo.replaceChildren(...(S.undo ? [el('p', {text: T('apps_removed', {title: S.undo.job.title})}),
    el('button', {type: 'button', class: 'btn btn-light small-btn', onclick: undoRemove, text: T('apps_undo')})] : []));
  phone.render();
  $('#apps-back').textContent = T(S.before === 'results' ? 'apps_back' : 'apps_back_start');
  $('#apps-export').hidden = !kept;
}

// The dates to come, on the board, the nearest first: the day on the flaps, then who, then how long is left.
function renderDates() {
  const ids = [...Object.keys(S.apps), ...toSend()].filter((id) => trackOf(id).next >= today())
    .sort((a, b) => whenOf(trackOf(a)).localeCompare(whenOf(trackOf(b)))).slice(0, DATES_SHOWN);
  $('#apps-dates').hidden = !ids.length;
  $('#apps-board').classList.toggle('dates', ids.length > 0);
  $('#apps-dates ol').replaceChildren(...ids.map((id) => {
    const job = trackOf(id);
    return el('li', {}, el('button', {type: 'button', class: 'dep', onclick: () => openTrack(id)},
      el('span', {class: 'dep-code', 'aria-hidden': 'true'}, [...dayMonth(job.next)].map((ch) => (ch === ' ' ? el('b') : el('i', {text: ch})))),
      el('span', {class: 'dep-job'}, el('b', {text: T(`next_${stageOf(id) || 'save'}`)}), el('span', {text: [job.title, job.company].filter(Boolean).join(', ')})),
      el('span', {class: 'dep-pay'}, el('b', {text: job.at || inDays(job.next)}), job.at ? el('span', {text: inDays(job.next)}) : null,
        el('span', {class: 'visually-hidden', text: ` ${day(job.next)}`}))));
  }));
}
const weekday = (iso) => new Intl.DateTimeFormat(locale(), {weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'}).format(new Date(`${iso}T12:00:00Z`));
const whenOf = (job) => `${job.next} ${job.at || '99:99'}`;
const dayMonth = (iso) => new Intl.DateTimeFormat(locale(), {day: '2-digit', month: 'short', timeZone: 'UTC'}).formatToParts(new Date(`${iso}T12:00:00Z`))
  .filter((x) => x.type === 'day' || x.type === 'month').map((x) => x.value.replace('.', '').slice(0, 3).toUpperCase()).join(' ');
const inDays = (iso) => new Intl.RelativeTimeFormat(locale(), {numeric: 'auto'})
  .format(Math.round((Date.parse(`${iso}T12:00:00Z`) - Date.parse(`${today()}T12:00:00Z`)) / 864e5), 'day');

// From the board to the application it names, with its notes and dates open.
function openTrack(id) {
  S.tracking.add(id);
  renderApps();
  const toggle = [...document.querySelectorAll('#apps-list .t-open')].find((x) => x.dataset.track === id);
  if (!toggle) return;
  toggle.closest('.app-row').scrollIntoView({block: 'start', behavior: window.matchMedia(STILL).matches ? 'auto' : 'smooth'});
  toggle.focus({preventScroll: true});
}

// What is known of an application, under its name: the steps, how it ended, the next date, a word when nothing moves, the note.
function appFacts(id, stage) {
  const job = trackOf(id), late = job.next && job.next < today();
  const quiet = ['sent', 'reply', 'interview'].includes(stage) && !job.next ? daysSince(lastStep(job).d) : 0;
  const what = T(`next_${stage}`), date = job.next ? [weekday(job.next), job.at].filter(Boolean).join(', ') : '';
  const steps = stage === 'save' ? '' : job.steps.map((x) => T(`on_${x.s}`, {date: day(x.d)})).join(' · ');
  return [
    steps ? el('p', {class: 'small', text: job.end ? `${steps}: ${T(`end_${job.end}`).toLocaleLowerCase(locale())}` : steps}) : null,
    job.next && stage !== 'closed' ? el('p', {class: late ? 'quiet' : 'next'}, icon('date'),
      el('span', {text: late ? T(stage === 'save' ? 'next_late_save' : 'next_late', {what, date}) : `${what}: ${date} (${inDays(job.next)})`})) : null,
    quiet >= QUIET_DAYS ? el('p', {class: 'quiet'}, icon('letter'), el('span', {text: T('apps_quiet', {n: num(quiet)})})) : null,
    job.note && !S.tracking.has(id) ? el('p', {class: 'noted'}, icon('note'), el('span', {text: job.note})) : null,
    stage === 'interview' || (S.preps[id] && !['offer', 'closed'].includes(stage)) ? prepButton(id, null, `btn ${stage === 'interview' ? 'btn-night' : 'btn-light'} small-btn`) : null,
    stage === 'offer' || job.end === 'yes' ? planButton(job.country, job, 'btn btn-night small-btn') : null,
  ].filter(Boolean);
}

function appRow(id, stage) {
  const job = trackOf(id), open = S.tracking.has(id), panelId = `track-${id}`;
  const where = [cityOf(job), job.country ? country(job.country) : (/remote/i.test(job.location) ? T('remote_europe') : '')].filter(Boolean).join(', ');
  const here = S.here.has(id) || S.rows.some((r) => r.id === id);
  const selectId = `stage-${id}`;
  const facts = el('div', {class: 'app-facts'}, appFacts(id, stage));
  const again = (selector) => { renderApps(); const node = document.getElementById(selectId); const to = node && (selector ? node.closest('.app-row').querySelector(selector) : node); if (to) to.focus(); };
  return el('li', {class: 'app-row'},
    el('div', {class: 'app-job'},
      // In tonight's list, the job opens here; otherwise its own page does.
      el('h3', {}, here ? el('button', {type: 'button', class: 'open', 'data-id': id, onclick: (e) => openDetail(id, e.currentTarget)}, job.title)
        : job.url ? el('a', {class: 'open', href: safeUrl(job.url), target: '_blank', rel: 'noopener noreferrer'}, job.title, el('span', {class: 'visually-hidden', text: ` ${T('detail_open_note')}`}))
          : job.title),
      el('p', {class: 'meta'}, el('strong', {text: job.company}), where ? `, ${where}` : ''),
      facts),
    el('div', {class: 'app-do'},
      el('label', {for: selectId, class: 'visually-hidden', text: `${T('stages_h')}: ${job.title}`}),
      el('select', {id: selectId, onchange: (e) => { setStage(id, job, e.target.value); again(); }},
        stage === 'save' ? el('option', {value: '', selected: true}, T('many_save')) : null,
        STAGES.map((x) => el('option', {value: x, selected: x === stage}, T(`st_${x}`)))),
      el('button', {type: 'button', class: 't-open', 'data-track': id, 'aria-expanded': String(open), 'aria-controls': open ? panelId : null,
        'aria-label': `${T('track_open')}: ${job.title}`, onclick: () => { S.tracking[open ? 'delete' : 'add'](id); again('.t-open'); }}, T('track_open'), icon('fold')),
      el('button', {type: 'button', class: 'app-off', 'aria-label': `${T('remove')}: ${job.title}`, onclick: () => removeApp(id)}, T('remove'))),
    open ? el('div', {class: 'app-track', id: panelId}, trackPanel(id, 'a', (redraw) => {
      if (redraw) { again('.t-open'); return; }
      // Under the person's hands the row keeps its place: what it says changes, and the board with it.
      facts.replaceChildren(...appFacts(id, stage));
      renderDates();
    })) : null);
}

function removeApp(id) {
  S.undo = {id, job: S.apps[id] || S.saved[id], app: S.apps[id], saved: S.saved[id]};
  delete S.apps[id];
  delete S.saved[id];
  persist();
  renderNav();
  renderApps();
  $('#apps-undo button').focus();
}

function undoRemove() {
  const {id, app, saved: kept} = S.undo;
  if (app) S.apps[id] = app;
  if (kept) S.saved[id] = kept;
  S.undo = null;
  persist();
  renderNav();
  renderApps();
  $('#h-apps').focus();
}

// A copy to keep or to carry to another device: there is no account to do it.
function exportApps() {
  const data = {app: 'abroadway', v: 1, date: today(), saved: S.saved, apps: S.apps, plans: S.plans, preps: followedPreps()};
  download(`abroadway-${today()}.json`, 'application/json', `${JSON.stringify(data, null, 2)}\n`);
}

// One job written about on two devices: what the first says holds, the second fills what is missing, and no note is lost.
function both(first, second) {
  const notes = [first.note, second.note].filter(Boolean);
  const note = notes.length === 2 && notes[0].includes(notes[1]) ? notes[0] : notes.length === 2 && notes[1].includes(notes[0]) ? notes[1] : notes.join('\n\n');
  const date = first.next ? first : second;
  const end = first.end || (first.steps && lastStep(first).s === 'closed' ? second.end : '');
  const {next, at} = first.steps && lastStep(first).s === 'closed' ? {} : date;
  const job = {...first};
  for (const k of EXTRAS) delete job[k];
  return {...job, ...extras({note: note.slice(0, NOTE_MAX), next, at, end})};
}

async function importApps(file) {
  clearAlert();
  $('#apps-file').value = '';
  if (!file) return;
  try {
    const data = file.size < MAX_BYTES ? JSON.parse(await file.text()) : null;
    if (!data || data.app !== 'abroadway') throw new Error('not a copy');
    const apps = cleanApps(data.apps);
    // Where both know a job, the one with more steps has the news.
    for (const [id, a] of Object.entries(apps)) S.apps[id] = !S.apps[id] ? a : a.steps.length > S.apps[id].steps.length ? both(a, S.apps[id]) : both(S.apps[id], a);
    for (const [id, j] of Object.entries(data.saved || {})) if (j && j.title) S.saved[id] = S.saved[id] ? both(S.saved[id], cleanJob(j)) : cleanJob(j);
    for (const [code, p] of Object.entries(window.JSA_PLAN.clean(data.plans))) S.plans[code] = S.plans[code] ? window.JSA_PLAN.merge(S.plans[code], p) : p;
    for (const [id, p] of Object.entries(window.JSA_INTERVIEW.clean(data.preps))) S.preps[id] = S.preps[id] ? window.JSA_INTERVIEW.merge(S.preps[id], p) : p;
    S.undo = null;
    persist();
    renderNav();
    renderApps();
    say(T('apps_imported'));
  } catch {
    fail(T('apps_bad_copy'));
  }
}

/* -------------------------------------------------------------- letter */
// The engine offers true parts (jsa/letters.py), the person chooses, changes and completes them, and the sheet
// beside shows the letter they make. A draft lives in S.letters while the page is open: closing the dialog keeps
// it, closing the page does not, because it holds what the CV says.
const LETTER_LANGS = ['it', 'en'];

function newDraft(id, p, parts, before = null) {
  const {name, email, phone, location: city} = parts.sender;
  const contact = [city, email, phone].filter(Boolean).join(' · ');
  return {id, p, parts, touched: Boolean(before && before.touched), kept: false,
    why: before ? before.why : '', own: before ? before.own : '',
    name: S.signature[S.side].name ?? name, contact: S.signature[S.side].contact ?? contact,
    opens: parts.opening ? {...parts.opening, on: true, said: null} : null,
    asks: {on: Boolean(parts.asks), said: null},
    lines: parts.evidence.map((e) => ({...e, on: e.chosen, said: null})),
    gaps: parts.gaps.map((g) => ({...g, on: false, said: null})),
    ends: parts.closings.map((c) => ({...c, on: c.chosen, said: null}))};
}

async function openLetter(id, p, lang = null) {
  const parts = await askOf('letter', {id, settings: letterSettings(), language: lang || S.letterLang[id] || null});
  if (!parts) return;
  const key = letterKey(parts.language, id);
  const before = S.letters[key];
  // A letter begun before a CV was read is made again with its lines, around what the person wrote.
  if (!before || (!before.parts.has_cv && parts.has_cv)) S.letters[key] = newDraft(id, p, parts, before);
  S.letterLang[id] = parts.language;
  showLetter(S.letters[key]);
}

const letterSettings = () => ({skills: person().skills, city: S.settings.city});
const letterKey = (lang, id) => `${S.side} ${lang} ${id}`;       // two people write one each, for the same job too

function showLetter(draft) {
  $('#d-body').replaceChildren(...letterView(draft));
  drawLetter(draft);
  showWide();
  takeTurns(['letter_tab_write', 'letter_tab_read'], T('letter_tabs'));
  $('#d-title').focus();
}

// The dialog of a job, made wide for what is written beside its sheet: the letter, the CV.
function showWide() {
  $('#detail').classList.remove('sheet-job');
  $('#detail').classList.add('wide');
}

// The same sheet over the moving plan too, where no job is open: `title` is what its bar says once the heading is gone.
function showOver(title) {
  const dialog = $('#detail');
  dialog.classList.remove('reading');
  showWide();
  $('#d-bar-in').replaceChildren(el('p', {class: 'd-bar-co', text: ''}), el('p', {class: 'd-bar-title', 'aria-hidden': 'true', text: title}));
  if (!dialog.open) { S.openerId = null; $('#d-turns').hidden = true; openOver(dialog); }
  dialog.scrollTop = 0;
}

// On a phone the parts and the sheet take turns: two buttons in the top bar say which. None when there is no sheet yet.
function takeTurns(names, label, sheet = true) {
  const dialog = $('#detail');
  const turn = (reading) => {
    dialog.classList.toggle('reading', reading);
    for (const b of $('#d-bar-in').querySelectorAll('button')) b.setAttribute('aria-pressed', String((b.dataset.turn === 'read') === reading));
    dialog.scrollTop = 0;
  };
  $('#d-bar-in').replaceChildren(...(sheet ? [el('div', {class: 'l-turns', role: 'group', 'aria-label': label}, ['write', 'read'].map((name, i) => el('button',
    {type: 'button', 'data-turn': name, onclick: () => turn(name === 'read')}, T(names[i]))))] : []));
  turn(false);
}

// What each chosen CV line says in the letter: the person's words, or ours; the second line of one job in a row
// does not name that job again, nor does the first after an opening that has.
function lineTexts(draft) {
  let last = null;
  return draft.lines.map((line) => {
    if (!line.on) return line.said ?? line.text;
    const opened = last === null && draft.opens && draft.opens.on && draft.opens.role === line.role;
    const text = line.said ?? (last === line.role ? line.again : opened ? line.after : line.text);
    last = line.role;
    return text;
  });
}

// Whether a sentence still has words of the CV's language: ours until translated, the person's while they keep them.
function untranslated(item) {
  const has = (words) => item.said == null || item.said.toLowerCase().includes(words.toLowerCase());
  return Boolean((item.foreign && has(item.line)) || (item.title_foreign && has(item.title)));
}

const toTranslate = (draft) => [draft.opens, ...draft.lines].filter((x) => x && x.on && untranslated(x));

function letterParagraphs(draft) {
  const texts = lineTexts(draft);
  const chosen = (items) => items.filter((i) => i.on).map((i) => i.said ?? i.text);
  const skills = [draft.opens && draft.opens.on ? draft.opens.said ?? draft.opens.text : '', draft.asks.on ? draft.asks.said ?? draft.parts.asks : '', ...draft.lines.map((l, i) => (l.on ? texts[i] : ''))];
  const join = (list) => list.map((t) => t.trim()).filter(Boolean).join(' ');
  return [draft.why, join(skills), draft.own, join(chosen(draft.gaps)), join(chosen(draft.ends))]
    .flatMap((t) => t.split(/\n+/)).map((t) => t.trim()).filter(Boolean);
}

function letterText(draft, signed = true) {
  const {parts} = draft;
  const head = signed ? [[draft.name, draft.contact].filter(Boolean).join('\n'), `${parts.company}\n${parts.date}`] : [];
  return [...head, parts.subject, parts.greeting, ...letterParagraphs(draft), signed ? [parts.sign_off, draft.name].filter(Boolean).join('\n') : '']
    .filter(Boolean).join('\n\n');
}

function letterView(draft) {
  const {id, p, parts} = draft;
  const changed = () => { draft.touched = true; draft.kept = false; drawLetter(draft); };
  const field = (value, onvalue, attrs) => {
    const box = el('textarea', {rows: '2', ...attrs, oninput: (e) => { onvalue(e.target.value); changed(); }});
    box.value = value;
    return box;
  };
  // A sentence to take or leave; taken, its words can be changed.
  const choice = (item, key, name, source = null) => el('li', {class: 'choice'},
    el('input', {type: 'checkbox', id: `l-${key}`, checked: item.on, onchange: (e) => {
      item.on = e.target.checked;
      $(`#l-${key}-t`).hidden = !item.on;
      changed();
    }}),
    el('label', {for: `l-${key}`, text: name}), source,
    field(item.said ?? item.text, (v) => { item.said = v; }, {id: `l-${key}-t`, hidden: !item.on, 'aria-label': T('letter_words_of', {line: name}), lang: parts.language}));
  const section = (key, help, ...content) => el('section', {class: 'part', 'aria-labelledby': `l-h-${key}`},
    el('h3', {id: `l-h-${key}`, text: T(`letter_${key}_h`)}), help ? el('p', {class: 'small', text: help}) : null, content);

  // What to check about a sentence, shown while it is so (drawLetter): the job said in the letter's language, which
  // is right for most and for the person to confirm, and the words still in the CV's.
  const under = (x, key, text) => el('div', {class: 'small'}, text ? el('span', {text}) : null,
    x.said_title && x.said_title.toLowerCase() !== x.title.toLowerCase() ? el('span', {id: `l-${key}-job`, text: T('letter_title_said', {said: x.said_title})}) : null,
    x.from ? el('span', {id: `l-${key}-tongue`, class: 'l-tongue', text: T('letter_still_in', {lang: language(x.from)})}) : null);
  const lines = [];
  if (draft.opens) lines.push(choice(draft.opens, 'opens', T('letter_opens'), under(draft.opens, 'opens', '')));
  if (parts.asks) lines.push(choice(Object.assign(draft.asks, {text: parts.asks}), 'asks', T('letter_asks')));
  draft.lines.forEach((line, i) => lines.push(choice(line, `line-${i}`, line.line,
    under(line, `line-${i}`, [line.title, line.company].filter(Boolean).join(', ')))));
  const cv = parts.has_cv ? null : el('div', {class: 'l-cv'}, el('p', {text: T('letter_cv_none')}),
    el('input', {type: 'file', id: 'l-cv', class: 'file', accept: CV_FILES.map((ext) => `.${ext}`).join(), onchange: (e) => letterCv(draft, e.target)}),
    el('label', {class: 'btn btn-light', for: 'l-cv', text: T('letter_cv_btn')}),
    el('p', {id: 'l-cv-error', class: 'field-error', role: 'alert'}));

  return [
    el('div', {class: 'l-bar'},
      el('button', {type: 'button', class: 'tile l-back', onclick: () => openDetail(id, S.opener)}, icon('back'), T('letter_back')),
      el('div', {class: 'l-langs', role: 'group', 'aria-label': T('letter_lang')}, LETTER_LANGS.map((code) => el('button', {type: 'button',
        class: 'tile', 'data-letter-lang': code, 'aria-pressed': code === parts.language ? 'true' : 'false', lang: code,
        onclick: () => { if (code !== parts.language) openLetter(id, p, code); }}, I18N[code].lang_name)))),
    el('h2', {id: 'd-title', tabindex: '-1', text: T('letter_h', {company: parts.company})}),
    el('p', {class: 'meta l-note', text: parts.role}),
    el('p', {class: 'small l-note', text: T('letter_private')}),
    el('div', {class: 'l-grid'},
      el('div', {class: 'l-parts'},
        section('why', T('letter_why_help'),
          field(draft.why, (v) => { draft.why = v; }, {id: 'l-why', rows: '4', 'aria-labelledby': 'l-h-why', lang: parts.language}),
          parts.quotes.length ? [el('p', {class: 'l-label', text: T('letter_quotes')}),
            el('ul', {class: 'l-quotes'}, parts.quotes.map((q) => el('li', {text: q})))] : null),
        section('lines', parts.evidence.length ? T('letter_lines_help') : null,
          [draft.opens, ...draft.lines].some((x) => x && untranslated(x)) ? translateNote(draft) : null,
          draft.translated ? el('p', {id: 'l-translated', class: 'note', tabindex: '-1', text: T('letter_translated')}) : null,
          cv,
          parts.has_cv && !parts.evidence.length ? el('p', {class: 'small', text: T('letter_no_lines')}) : null,
          lines.length ? el('ul', {class: 'choices'}, lines) : null,
          el('label', {class: 'l-label', for: 'l-own', text: T('letter_own')}),
          field(draft.own, (v) => { draft.own = v; }, {id: 'l-own', lang: parts.language})),
        draft.gaps.length ? section('gaps', T('letter_gaps_help'), el('ul', {class: 'choices'}, draft.gaps.map((g, i) => choice(g, `gap-${i}`, T(`letter_gap_${g.id}`))))) : null,
        section('end', null, el('ul', {class: 'choices'}, draft.ends.map((c, i) => choice(c, `end-${i}`, T(`letter_end_${c.id}`))))),
        section('sign', null, el('div', {class: 'pair'}, ['name', 'contact'].map((key) => {
          const input = el('input', {type: 'text', id: `l-${key}`, autocomplete: key === 'name' ? 'name' : 'off', oninput: (e) => { draft[key] = S.signature[S.side][key] = e.target.value; changed(); }});
          input.value = draft[key];
          return el('div', {}, el('label', {for: `l-${key}`, text: T(`letter_${key}`)}), input);
        })))),
      el('div', {class: 'l-side'},
        el('section', {class: 'sheet', tabindex: '0', 'aria-labelledby': 'l-h-sheet'}, el('h3', {id: 'l-h-sheet', class: 'visually-hidden', text: T('letter_preview')}),
          el('div', {id: 'l-sheet', lang: parts.language})),
        el('p', {id: 'l-left', class: 'quiet', role: 'status'}),
        el('p', {id: 'l-count', class: 'small'}),
        el('p', {id: 'l-empty', class: 'small', role: 'status'}),
        el('div', {class: 'l-actions'},
          el('button', {type: 'button', id: 'l-docx', class: 'btn btn-accent', onclick: () => letterDocx(draft)}, T('letter_docx')),
          el('button', {type: 'button', id: 'l-copy', class: 'btn btn-light', onclick: () => copyLetter(draft, letterText(draft), T('letter_copied'))}, T('letter_copy')),
          el('p', {id: 'l-said', class: 'small', role: 'status'})),
        el('details', {class: 'l-ai'}, el('summary', {text: T('letter_ai_h')}), el('p', {class: 'small', text: T('letter_ai_help')}),
          el('button', {type: 'button', id: 'l-ai', class: 'btn btn-light small-btn', onclick: () => copyLetter(draft, letterPrompt(draft), T('letter_ai_copied'))}, T('letter_ai'))))),
  ];
}

// Some browsers translate on the device, with no service in between (the Translator API: Chrome and Edge on a computer).
// Where that is not to be had, the note alone says what to do.
function translateNote(draft) {
  const {parts} = draft;
  const from = [...new Set([draft.opens, ...draft.lines].filter((x) => x && untranslated(x)).map((x) => x.from))];
  const button = el('button', {type: 'button', id: 'l-translate', class: 'btn btn-light small-btn', hidden: true, onclick: () => translateLines(draft)}, T('letter_translate_btn'));
  const said = el('p', {id: 'l-translate-said', class: 'small', role: 'status'});
  if ('Translator' in window) {
    Promise.all(from.map((code) => window.Translator.availability({sourceLanguage: code, targetLanguage: parts.language})))
      .then((states) => { button.hidden = states.includes('unavailable'); if (!button.hidden) said.textContent = T('letter_translate_how'); })
      .catch(() => { /* a browser that says it can and cannot: the note is enough */ });
  }
  return el('div', {class: 'note l-translate'}, el('p', {text: T('letter_translate', {lang: from.map(language).join(', ')})}), button, said);
}

async function translateLines(draft) {
  const {language} = draft.parts;
  const button = $('#l-translate');
  const note = (text) => { const box = $('#l-translate-said'); if (box) box.textContent = text; };
  button.disabled = true;
  note(T('letter_translating'));
  try {
    const left = [draft.opens, ...draft.lines].filter((x) => x && untranslated(x) && x.said == null);
    for (const code of new Set(left.map((x) => x.from))) {
      const translator = await window.Translator.create({sourceLanguage: code, targetLanguage: language, monitor: (m) => {
        m.addEventListener('downloadprogress', (e) => note(T('letter_translate_load', {n: num(Math.round(e.loaded * 100))})));
      }});
      for (const x of left.filter((y) => y.from === code)) {
        const title = x.title_foreign ? lowerFirst(await translator.translate(x.title)) : x.said_title;
        if (x === draft.opens) Object.assign(x, await ask('letterOpening', {title, language}));
        else Object.assign(x, await ask('letterLine', {line: x.foreign ? await translator.translate(x.line) : x.line, title, company: x.company, language}), {said_title: title, foreign: false});
        x.title_foreign = false;
      }
      if (translator.destroy) translator.destroy();
    }
    draft.touched = true;
    draft.kept = false;
    if (S.letters[letterKey(language, draft.id)] !== draft || !$('#l-sheet')) return;      // the person has gone elsewhere
    draft.translated = true;
    showLetter(draft);
    $('#l-translated').focus();
  } catch {
    button.disabled = false;
    note(T('letter_translate_failed'));
  }
}

// 'Private client manager' stands inside a sentence as 'private client manager'; 'HR manager' stays.
const lowerFirst = (text) => (/^\p{Lu}\p{Ll}/u.test(text) ? text[0].toLowerCase() + text.slice(1) : text);

// A paragraph of the sheet, with what is still in another language marked in it.
function withMarks(text, foreign) {
  let rest = text;
  const out = [];
  for (const words of foreign) {
    const at = rest.indexOf(words);
    if (at < 0) continue;
    out.push(rest.slice(0, at), el('mark', {text: words}));
    rest = rest.slice(at + words.length);
  }
  return el('p', {}, out, rest);
}

// The sheet, and what depends on every word: how long it is, and the phrases that say nothing.
function drawLetter(draft) {
  const {parts} = draft;
  const texts = lineTexts(draft);
  draft.lines.forEach((line, i) => { const box = $(`#l-line-${i}-t`); if (box && line.said == null && box.value !== texts[i]) box.value = texts[i]; });
  const check = (x, key, text) => {
    const [job, tongue] = ['job', 'tongue'].map((what) => $(`#l-${key}-${what}`));
    if (job) job.hidden = !x.on || !text.includes(x.said_title);
    if (tongue) tongue.hidden = !untranslated(x);
  };
  if (draft.opens) check(draft.opens, 'opens', draft.opens.said ?? draft.opens.text);
  draft.lines.forEach((line, i) => check(line, `line-${i}`, texts[i]));
  const paragraphs = letterParagraphs(draft);
  const left = toTranslate(draft);
  const foreign = left.map((x) => (x === draft.opens ? x.said ?? x.text : texts[draft.lines.indexOf(x)]).trim());
  $('#l-sheet').replaceChildren(...[
    draft.name ? el('p', {class: 'l-name', text: draft.name}) : null,
    draft.contact ? el('p', {class: 'l-contact', text: draft.contact}) : null,
    el('p', {}, parts.company, el('br'), parts.date),
    el('p', {}, el('strong', {text: parts.subject})),
    el('p', {text: parts.greeting}),
    draft.why.trim() ? null : el('p', {class: 'l-todo', lang: S.lang, text: T('letter_todo')}),
    ...paragraphs.map((text) => withMarks(text, foreign)),
    el('p', {}, parts.sign_off, draft.name ? [el('br'), draft.name] : null)].filter(Boolean));
  $('#l-count').textContent = T('letter_count', {n: num(paragraphs.join(' ').split(/\s+/).filter(Boolean).length)});
  const wait = left.length ? T(left.length === 1 ? 'letter_left_one' : 'letter_left', {n: num(left.length)}) : '';
  if ($('#l-left').textContent !== wait) $('#l-left').textContent = wait;
  const plain = (text) => ` ${text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()} `;
  const said = plain(paragraphs.join(' '));
  const empty = parts.empty_phrases.find((w) => said.includes(plain(w)));
  const note = empty ? T('letter_empty', {w: empty}) : '';
  if ($('#l-empty').textContent !== note) $('#l-empty').textContent = note;
  $('#l-said').textContent = '';
}

async function letterCv(draft, input) {
  const file = input.files[0];
  const error = $('#l-cv-error');
  if (!file) return;
  error.textContent = refusedAtSight(file);
  if (error.textContent) return;
  try {
    const data = new Uint8Array(await file.arrayBuffer());
    const out = await askOf('letterCv', {name: file.name, data, id: draft.id, settings: letterSettings(), language: draft.parts.language}, [data.buffer]);
    if (!out.ok) { error.textContent = T(CV_REFUSED[out.reason] || 'cv_failed'); return; }
    const next = newDraft(draft.id, draft.p, out.letter, draft);
    S.letters[letterKey(out.letter.language, draft.id)] = next;
    showLetter(next);
  } catch (e) {
    error.textContent = T('error', {msg: e.message});
  } finally {
    input.value = '';
  }
}

async function letterDocx(draft) {
  const {parts} = draft;
  const file = await ask('letterFile', {letter: {language: parts.language, name: draft.name, contact: draft.contact, company: parts.company, date: parts.date,
    subject: parts.subject, greeting: parts.greeting, paragraphs: letterParagraphs(draft), sign_off: parts.sign_off}});
  const company = fileName(parts.company);
  download(`${parts.language === 'it' ? 'lettera' : 'cover-letter'}${company ? `-${company}` : ''}.docx`,
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document', Uint8Array.from(window.atob(file), (c) => c.charCodeAt(0)));
  draft.kept = true;
  $('#l-said').textContent = T('letter_saved');
}

async function copyLetter(draft, text, done) {
  try {
    await navigator.clipboard.writeText(text);
    draft.kept = true;
    $('#l-said').textContent = done;
  } catch {
    $('#l-said').textContent = T('letter_no_copy');
  }
}

// For the assistant a person already uses, if they choose to: no name, no contacts, and the rule that keeps it honest.
function letterPrompt(draft) {
  const {parts, p} = draft;
  const lines = draft.lines.map((l) => `- ${l.line} (${[l.title, l.company].filter(Boolean).join(', ')})`).join('\n');
  return T('letter_ai_prompt', {lang: I18N[parts.language].lang_name, letter: letterText(draft, false), lines: lines || '-',
    title: p.title, company: p.company, posting: p.description || ''});
}

/* --------------------------------------------------- marks and saving */
function setMark(id, p, value) {
  const {marks} = person();
  const before = (marks[id] || {}).value || '';
  if (value) marks[id] = {value, title: p.title, company: p.company};
  else delete marks[id];
  if (before !== value) S.marksChanged += 1;
  const row = S.rows.find((r) => r.id === id);
  if (row) row.mark = value;
  persist();
}

function toggleSaved(id, p) {
  if (S.saved[id]) {
    S.unsaved[id] = extras(S.saved[id]);
    delete S.saved[id];
  } else S.saved[id] = {...jobRecord(p), ...S.unsaved[id]};
  persist();
  renderNav();
}

/* -------------------------------------------------------------- export */
function download(name, type, text) {
  const url = URL.createObjectURL(new Blob([text], {type}));
  const a = el('a', {href: url, download: name});
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function exportCsv() {
  const cell = (v) => {
    const s = String(v ?? '');
    // A cell starting with = + - @ would run as a formula in a spreadsheet: posting text is not ours.
    const safe = /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
    return /[",\n;]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  };
  const lines = [T('csv_head')];
  for (const r of filtered()) {
    const pay = payOf(r) || {};
    lines.push([r.score, T(VERDICT[r.verdict]), r.title, r.company, r.location, r.country, r.remote,
      pay.low || '', pay.high || '', r.posted || r.verified, safeUrl(r.url)].map(cell).join(','));
  }
  download(`jobs-${new Date().toISOString().slice(0, 10)}.csv`, 'text/csv;charset=utf-8', `﻿${lines.join('\r\n')}\r\n`);
}

// A reminder every Monday at nine, for who wants to see the new jobs without leaving an address: a file for the calendar,
// made here, or the same facts in a link to Google's. The link opens the search again: with the choices this device keeps,
// or else with the job, and the country when it is one.
function reminder() {
  const job = S.choices.filter((c) => c.checked).map(jobName)[0] || '';
  const countries = S.settings.countries;
  const search = new URLSearchParams({job, ...(countries.length === 1 ? {to: countries[0]} : {})});
  const first = new Date();
  first.setDate(first.getDate() + ((8 - first.getDay()) % 7 || 7));
  const day = [first.getFullYear(), first.getMonth() + 1, first.getDate()].map((n) => String(n).padStart(2, '0')).join('');
  return {
    title: T('remind_title', {job}), text: T('remind_text'), from: `${day}T090000`, to: `${day}T091500`, rule: 'RRULE:FREQ=WEEKLY;BYDAY=MO', alarms: ['PT0M'],
    url: `${location.origin}${location.pathname}${S.remember || !job ? '' : `#${search}`}`,
  };
}

// RFC 5545: commas, semicolons and backslashes escaped, no line over 75 bytes, lines ended by CR LF.
// One date, or several in one file.
function icsLines(dates) {
  const text = (v) => v.replace(/[\\;,]/g, '\\$&').replace(/\s+/g, ' ');
  const stamp = `${new Date().toISOString().slice(0, 19).replace(/[-:]/g, '')}Z`;
  const event = (facts) => {
    const timed = facts.from.includes('T'), value = timed ? '' : ';VALUE=DATE';
    return ['BEGIN:VEVENT',
      `UID:${facts.uid || `${stamp}-${Math.random().toString(36).slice(2, 12)}`}@abroadway`, `DTSTAMP:${stamp}`,
      ...(facts.uid ? [`SEQUENCE:${Math.floor(Date.now() / 6e4)}`] : []),          // the later file wins over the one added before
      `DTSTART${value}:${facts.from}`, `DTEND${value}:${facts.to}`, ...(facts.rule ? [facts.rule] : []),
      `SUMMARY:${text(facts.title)}`, `DESCRIPTION:${text(calendarText(facts))}`, ...(facts.url ? [`URL:${facts.url}`] : []),
      `TRANSP:${facts.rule || !timed ? 'TRANSPARENT' : 'OPAQUE'}`,
      ...facts.alarms.flatMap((at) => ['BEGIN:VALARM', 'ACTION:DISPLAY', `DESCRIPTION:${text(facts.title)}`, `TRIGGER:${at}`, 'END:VALARM']),
      'END:VEVENT'];
  };
  return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Abroadway//Reminder//EN', ...[dates].flat().flatMap(event), 'END:VCALENDAR'].flatMap(folded);
}
const calendarText = (facts) => [facts.text, facts.url].filter(Boolean).join(' ');
const googleDate = (facts) => `https://calendar.google.com/calendar/render?${new URLSearchParams({
  action: 'TEMPLATE', text: facts.title, details: calendarText(facts), dates: `${facts.from}/${facts.to}`, ...(facts.rule ? {recur: facts.rule} : {})})}`;

function folded(line) {
  const bytes = new TextEncoder();
  const out = [''];
  for (const letter of line) {
    if (bytes.encode(out[out.length - 1] + letter).length > 74) out.push(' ');
    out[out.length - 1] += letter;
  }
  return out;
}

function renderReminder() {
  const facts = reminder();
  $('#remind-note').hidden = false;
  $('#remind-note').textContent = T(S.remember ? 'remind_kept' : 'remind_job');
  $('#remind-google').replaceChildren(T('remind_google'), el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`}));
  $('#remind-google').href = googleDate(facts);
}

async function exportTracks() {
  const data = await ask('exportTracks');
  download('tracks-web.json', 'application/json', `${JSON.stringify(data, null, 2)}\n`);
}

// The first tap says what would go with it when there are applications to lose; the second erases.
async function askForget() {
  const n = followed();
  const button = $('#forget');
  const moves = Object.keys(S.plans).length;
  if ((n || moves) && button.dataset.i18n !== 'forget_sure') {
    button.dataset.i18n = 'forget_sure';
    button.textContent = T('forget_sure');
    $('#forget-warn').textContent = [n ? T(n === 1 ? 'forget_apps_one' : 'forget_apps', {n: num(n)}) : '', moves ? T('forget_plans') : ''].filter(Boolean).join(' ');
    return;
  }
  button.dataset.i18n = 'forget';
  button.textContent = T('forget');
  $('#forget-warn').textContent = '';
  await forget();
}

async function forget() {
  try { localStorage.removeItem(STORE); } catch { /* nothing stored */ }
  if (worker) await ask('forget');
  Object.assign(S, {letters: {}, letterLang: {}, resumes: {}, resumeLang: {}, signature: {me: {}, other: {}}});
  setOther(null);
  $('#two-input').value = '';
  S.settings = {countries: [], abroad: false, remote: true, languages: [], years: null, city: '', skills: [], has: [], occupations: [], marks: {}};
  S.countriesAll = false;
  S.choices = [];
  Object.assign(S, emptyList(), {here: new Set(), turn: S.turn + 1});
  S.saved = {};
  S.apps = {};
  Object.assign(S, {plans: {}, plan: '', planJob: null, preps: {}});
  S.visit = {seen: '', since: ''};
  S.opened = new Set();
  S.read = null;
  phone.sync();
  phone.render();
  renderNav();
  renderPairField();
  show('start');
  say(T('forgotten'));
}

/* -------------------------------------------------------------- footer */
// What the feed and the engine are, read by the page itself: the engine says it again once it is there.
async function loadFacts() {
  const read = async (path) => {
    const response = await fetch(path, {cache: 'no-cache'});
    return response.ok ? response.json() : null;
  };
  const [build, feed] = await Promise.all(['build.json', 'feed/index.json'].map((path) => read(path).catch(() => null)));
  if (!build && !feed) phone.check();
  if (S.ready) return;
  S.build = build || S.build;
  S.feed = feed || S.feed;
  renderFoot();
  renderWhere();
}

function renderFoot() {
  const f = S.feed;
  $('#feed-line').textContent = f && f.postings
    ? T('feed_line', {date: day(f.generated), postings: num(f.postings), boards: num((f.boards || {}).ok || 0)})
    : (S.ready ? T('feed_none') : '');
  $('#engine-line').textContent = S.build.esco ? T('foot_engine', {esco: S.build.esco, scorer: S.build.scorer}) : '';
}

/* -------------------------------------------------------------- wiring */
function wire() {
  $('#lang').addEventListener('change', (e) => { S.lang = e.target.value; applyLang(); persist(); });
  $('#cv').addEventListener('change', (e) => readFile(e.target.files[0]));
  // A CV can be dropped anywhere on the first screen; on the others a file must not make the browser open it and leave.
  const start = $('#view-start');
  const over = (on) => start.classList.toggle('over', on);
  start.addEventListener('dragover', (e) => { if ([...e.dataTransfer.types].includes('Files')) over(true); });
  start.addEventListener('dragleave', (e) => { if (!start.contains(e.relatedTarget)) over(false); });
  start.addEventListener('drop', (e) => { over(false); if (e.dataTransfer.files.length) readFile(e.dataTransfer.files[0]); });
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());
  // Choosing a file or typing a title takes a few seconds: enough for most of the engine to arrive meanwhile.
  $('#drop').addEventListener('click', warm);
  $('#cv').addEventListener('focus', warm);
  $('#title-form').addEventListener('focusin', warm);
  window.addEventListener('dragenter', warm);
  $('#title-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const title = $('#title-input').value.trim();
    if (title) { takeWhere(); takeOther(); fromTitle(title, {go: 'exact'}); }
  });
  $('#two-on').addEventListener('click', () => openPairField(true));
  $('#two-off').addEventListener('click', () => openPairField(false));
  $('#r-two-btn').addEventListener('click', () => openPartner());
  $('#duo-more').addEventListener('click', () => {
    const next = document.querySelectorAll('#duo-rows .duo-row')[S.towns];
    S.towns += TOWNS_FIRST;
    renderTowns(bothTowns());
    const first = document.querySelectorAll('#duo-rows .duo-row')[S.towns - TOWNS_FIRST];
    if (first || next) (first || next).focus();
  });
  $('#duo-none-btn').addEventListener('click', (e) => (e.currentTarget.dataset.action === 'wider' ? widen() : openPartner()));
  const partner = $('#partner');
  $('#p-x').addEventListener('click', () => partner.close());
  partner.addEventListener('click', (e) => { if (e.target === partner) partner.close(); });
  partner.addEventListener('close', () => {
    closedOver(partner);
    S.draft = null;
    ($(S.view === 'review' ? '#r-two-btn' : '#s-two') || $(`#h-${S.view}`)).focus({preventScroll: true});
  });
  $('#partner-form').addEventListener('submit', (e) => { e.preventDefault(); takePartner(); });
  $('#p-language-add').addEventListener('change', () => addLanguage('p-language', S.draft.languages));
  $('#p-off').addEventListener('click', () => { setOther(null); $('#two-input').value = ''; leavePartner(); });
  $('#review-form').addEventListener('submit', (e) => { e.preventDefault(); search(); });
  $('#remember').addEventListener('change', warnRemember);
  $('#review-back').addEventListener('click', () => (S.step ? history.back() : show('start')));
  $('#kept-btn').addEventListener('click', toggleKept);
  $('#s-job').addEventListener('click', () => (S.tab === 'other' ? openPartner() : editAt('#occ-search')));
  $('#occ-find').addEventListener('click', findOccupation);
  $('#skill-add-btn').addEventListener('click', addSkill);
  $('#skill-add').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addSkill(); } });
  $('#occ-search').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); findOccupation(); } });
  $('#language-add').addEventListener('change', () => addLanguage('language', S.settings.languages));
  const filters = {
    '#f-country': ['country', 'value'], '#f-pay': ['pay', 'value'], '#f-lang': ['lang', 'value'], '#f-mode': ['mode', 'value'],
    '#f-sort': ['sort', 'value'], '#f-level': ['level', 'value'], '#f-occ': ['occ', 'value'], '#f-search': ['search', 'value'],
    '#f-saved': ['saved', 'checked'], '#f-new': ['fresh', 'checked'],
  };
  for (const [sel, [key, prop]] of Object.entries(filters)) {
    $(sel).addEventListener(prop === 'checked' ? 'change' : 'input', (e) => {
      S.filters[key] = e.target[prop];
      S.limit = PAGE;
      renderResults();
      persist();
      if (S.filters.level === 'all') readRest();
    });
  }
  $('#filter-form').addEventListener('submit', (e) => e.preventDefault());
  $('#gap-off').addEventListener('click', () => chooseGap(S.filters.gap));
  for (const id of ['#no-results-btn', '#no-results-other']) $(id).addEventListener('click', (e) => emptyAction(e.currentTarget.dataset.action));
  $('#more').addEventListener('click', () => {
    const next = document.querySelectorAll('#jobs > .job').length;
    S.limit += PAGE;
    renderResults();
    const first = document.querySelectorAll('#jobs .open')[next];
    if (first) first.focus();
  });
  // Every filter at once. On a phone they are a sheet over the list, the same form moved into it; elsewhere they open
  // under their line, and the action bar goes up to them.
  const sheet = $('#filter-sheet');
  const openSheet = (e) => {
    sheet.dataset.from = `#${e.currentTarget.id}`;
    $('#f-sheet-body').append($('#filter-form'));
    moreFilters(true);
    openOver(sheet);
    $('#f-sheet-h').focus();
  };
  const phone = () => window.matchMedia(PHONE).matches;
  $('#f-more').addEventListener('click', (e) => (phone() ? openSheet(e) : moreFilters($('#f-rest').hidden)));
  $('#f-clear').addEventListener('click', () => { clearFilters(); $('#f-country').focus({preventScroll: true}); });
  $('#dock-filters').addEventListener('click', (e) => {
    if (phone()) { openSheet(e); return; }
    moreFilters(true);
    $('#f-country').focus();
  });
  // Numbers held still while a choice was open over a search under way (fillFilter): brought up to date after it.
  $('#filter-form').addEventListener('focusout', () => { if (S.scoring) setTimeout(renderFilters); });
  for (const id of ['#f-sheet-x', '#f-sheet-go']) $(id).addEventListener('click', () => sheet.close());
  sheet.addEventListener('click', (e) => { if (e.target === sheet) sheet.close(); });
  sheet.addEventListener('close', () => {
    closedOver(sheet);
    $('#filters').append($('#filter-form'));
    moreFilters(false);
    $(sheet.dataset.from).focus({preventScroll: true});
    $('#shown').scrollIntoView({block: 'start'});
  });
  $('#f-sheet-reset').addEventListener('click', clearFilters);
  $('#dock-saved').addEventListener('click', () => {
    S.filters.saved = !S.filters.saved;
    S.limit = PAGE;
    renderResults();
    persist();
  });
  $('#dock-export').addEventListener('click', exportCsv);
  $('#dock-compare').addEventListener('click', openCompare);
  $('#rescore').addEventListener('click', () => run());
  $('#change').addEventListener('click', () => { renderReview(); show('review'); });
  $('#new-cv').addEventListener('click', () => show('start'));
  $('#export-csv').addEventListener('click', exportCsv);
  $('#remind-ics').addEventListener('click', () => download(T('remind_file'), 'text/calendar;charset=utf-8', `${icsLines(reminder()).join('\r\n')}\r\n`));
  $('#export-tracks').addEventListener('click', exportTracks);
  $('#forget').addEventListener('click', askForget);
  $('#nav-apps').addEventListener('click', openApps);
  planner.wire();
  interviews.wire();
  $('#apps-back').addEventListener('click', closeApps);
  $('#apps-export').addEventListener('click', exportApps);
  $('#apps-import').addEventListener('click', () => $('#apps-file').click());
  $('#apps-file').addEventListener('change', (e) => importApps(e.target.files[0]));
  $('#apps-keep').addEventListener('click', () => { S.remember = true; persist(); renderApps(); $('#h-apps').focus(); });
  $('#board-more').addEventListener('click', () => { S.boardFrom += $('#board-rows').children.length; renderBoard(true); });
  besideBoard.addEventListener('change', () => renderBoard());
  $('#map-toggle').addEventListener('click', toggleMap);
  const pair = $('#compare');
  $('#c-close').addEventListener('click', () => pair.close());
  pair.addEventListener('click', (e) => { if (e.target === pair) pair.close(); });
  pair.addEventListener('close', () => {
    closedOver(pair);
    S.compareNext = '';
    if (S.compareBack) return;          // to one of its jobs, and back here after it
    if (S.view === 'results') renderResults(busy());
    (S.view === 'results' && !$('#dock-compare').hidden ? $('#dock-compare') : $(`#h-${S.view}`)).focus({preventScroll: true});
  });
  $('#d-send').addEventListener('click', openSend);
  const sending = $('#send');
  $('#send-x').addEventListener('click', () => sending.close());
  sending.addEventListener('click', (e) => { if (e.target === sending) sending.close(); });
  sending.addEventListener('close', () => { closedOver(sending); $('#d-send').focus(); });
  $('#send-share').addEventListener('click', shareTicket);
  $('#send-save').addEventListener('click', () => { if (S.sending.file) download(S.sending.name, 'image/png', S.sending.file); });
  $('#send-copy').addEventListener('click', copyOffer);
  $('#d-close').addEventListener('click', closeDetail);
  $('#d-prev').addEventListener('click', () => turnTo(-1));
  $('#d-next').addEventListener('click', () => turnTo(1));
  const dialog = $('#detail');
  dialog.addEventListener('keydown', (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.target.closest('input,textarea,select')) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); turnTo(e.key === 'ArrowRight' ? 1 : -1); }
  });
  dialog.addEventListener('scroll', () => dialog.classList.toggle('gone-by', dialog.scrollTop > 96), {passive: true});
  // Focus goes back to the job it came from: the same button, or the one drawn in its place after a change in the dialog.
  dialog.addEventListener('close', () => {
    closedOver(dialog);
    if (linked().has('offer')) forgetAddress();
    // Drawn again first: the job just opened says so.
    if (S.view === 'apps') renderApps();
    else if (S.view === 'results') renderResults(busy());
    else if (S.view === 'plan') { planner.refresh(S.plan); S.opener = $('#plan-money .m-open'); }
    if (S.compareBack) { S.compareBack = false; openCompare(); return; }
    if (S.after) { const next = S.after; S.after = null; next(); return; }
    const seen = (node) => node && document.contains(node) && node.offsetParent !== null;
    const back = (seen(S.opener) && S.opener)
      || document.querySelector(`main section:not([hidden]) [data-id="${CSS.escape(String(S.openerId))}"]`) || $(`#h-${S.view}`);
    (seen(back) ? back : document.querySelector(`#apps-list [data-id="${CSS.escape(String(S.openerId))}"]`) || $(`#h-${S.view}`)).focus();
  });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) closeDetail(); });
  // A letter lives in this page alone: leaving with words typed and neither copied nor downloaded asks first.
  window.addEventListener('beforeunload', (e) => {
    if (Object.values(S.letters).some((d) => d.touched && !d.kept) || resumes.unsaved()) e.preventDefault();
  });
  // Bars are drawn from data-w through the CSSOM: style attributes are refused by the CSP.
  new MutationObserver(() => {
    document.querySelectorAll('.bar i[data-w]').forEach((i) => { i.style.width = `${Math.round(Number(i.dataset.w) * 100)}%`; i.removeAttribute('data-w'); });
  }).observe(document.body, {childList: true, subtree: true});
}

// The last search again: its board at once, and the jobs as soon as the engine has them, or the network is back.
function resume() {
  if (S.away) { S.waiting = true; phone.strip(); return; }
  S.autostart = true;
  S.arriving = true;
  startEngine();
  expect('');
  say(T('welcome_back'));
}

// The page loaded again, by hand or by a phone short of memory, on a screen that needs nothing but this device: that
// screen comes back, and the last search, where there is one, is read behind it (onStatus). False for the others.
function standAgain({view = '', plan = '', prep = ''}, facts, searched) {
  const plans = view === 'plan' && isCode(plan);
  if (!plans && view !== 'apps' && !(view === 'prep' && trackOf(prep))) return false;
  const under = searched ? 'results' : 'start';
  Object.assign(S, {arriving: true, before: under, prepFrom: 'apps', autostart: searched && !S.away, waiting: searched && S.away});
  if (searched) warm();
  if (plans) { fromPlan(facts, plan, under); return true; }
  if (view === 'apps') renderApps(); else interviews.open(prep, null);
  show(view);
  return true;
}

// The network is back: what the first screen shows is read again, and the search that waited starts, behind the screen the
// person is on unless it is the first and nothing is being typed there.
function returned() {
  loadFacts();
  loadBoard();
  if (S.view === 'prep' && !$('#view-prep').contains(document.activeElement)) interviews.render(interviews.id());
  if (!S.waiting) return;
  S.waiting = false;
  if (S.view === 'start' && !$('#title-input').value.trim() && !$('dialog[open]')) { resume(); return; }
  if (S.view === 'start') return;
  S.autostart = true;
  startEngine();
}

// A link from a country's guide, #plan=DE: the plan at once, with no engine and no search.
const isCode = (code) => /^[A-Z]{2}$/.test(code || '');
async function fromPlan(facts, code, under = 'start') {
  forgetAddress();
  S.arriving = true;
  await facts;
  openPlan(code);
  S.planFrom = under;
}

// Made last: it takes the helpers above.
const planner = window.JSA_PLAN.make({$, el, T, S, HOME, persist, today, day, weekday, dayMonth, inDays, num, flaps, codeFlaps, country, locale, icon, guideLink, download, icsLines,
  moneyCard: (code) => budgets.card(code), changed: () => {}, leave: closePlan, seek: seekIn, look: (code) => `${location.origin}${location.pathname}#plan=${code}`});

const interviews = window.JSA_INTERVIEW.make({$, el, T, S, HOME, persist, today, day, num, flaps, turnFlaps, country, icon,
  ask: (id, job) => askOf('interview', {id, settings: {...letterSettings(), languages: person().languages, ui: S.lang}, job}), record: jobRecord, where: (job) => { const at = whereParts(job, false); return [at.place, at.name]; },
  follow: (id, job) => { S.saved[id] = {...jobRecord(job), ...S.unsaved[id]}; renderNav(); }, trackOf, stageOf, setStage, paid: paidOf,
  paySaid: (low, high, net = false) => `${ends(low, high)} ${T(net ? 'pay_unit_net' : 'pay_unit')}`, planButton, calendar: toCalendar, openOver, closedOver, leave: closePrep, copy: copyWords});

const resumes = window.JSA_RESUME.make({$, el, T, S, I18N, num, icon, askOf, ask, settings: () => ({...letterSettings(), languages: person().languages}), language, takeTurns,
  showDialog: showWide, back: (id) => openDetail(id, S.opener), signature: () => S.signature[S.side], accept: CV_FILES.map((ext) => `.${ext}`).join(),
  refused: (file, reason) => (file ? refusedAtSight(file) : T(CV_REFUSED[reason] || 'cv_failed')), download, fileName});

const budgets = window.JSA_MONEY.make({$, el, T, S, HOME, num, euros, turnFlaps, codeFlaps, country, locale, icon, day, planner, planButton, how: PAY_HOW,
  extra: (code) => (I18N.en[`worth_extra_${code.toLowerCase()}`] ? T(`worth_extra_${code.toLowerCase()}`) : ''),
  showDialog: showOver, back: (id) => openDetail(id, S.opener), close: closeDetail});

const phone = window.JSA_PHONE.make({$, el, T, S, icon, say, kept: () => followed() > 0 || Object.keys(S.plans).length > 0, download: exportApps,
  openApps: () => { if (S.view !== 'apps') openApps(); }, restore: () => $('#apps-file').click(), returned});

history.scrollRestoration = 'manual';       // each screen is put back where it was left (show)
window.addEventListener('popstate', onHistory);
// Another link opened in the same tab changes only what follows the #: the page starts again from it.
window.addEventListener('hashchange', () => { if (!history.state && ['offer', 'job', 'plan', 'open'].some((x) => linked().has(x))) location.reload(); });
const stood = history.state || {};          // where this page was, when it is loaded again
S.step = stood.n || 0;
wire();
applyLang();
show('start');
loadBoard();
const facts = loadFacts();
const back = restore();
phone.sync();
phone.render();
phone.strip();
renderNav();
if (isCode(linked().get('plan'))) {
  fromPlan(facts, linked().get('plan'));
} else if ((linked().get('offer') || '').trim()) {
  S.after = back ? resume : null;
  fromOffer(facts);
} else if ((linked().get('job') || '').trim()) {
  fromLink(facts);
} else if (linked().get('open') === 'apps') {        // the icon's own shortcut (app.webmanifest)
  forgetAddress();
  standAgain({view: 'apps'}, facts, back);
} else if (!standAgain(stood, facts, back) && back) {
  resume();
}
})();
