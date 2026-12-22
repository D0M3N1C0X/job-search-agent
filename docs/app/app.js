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
const MAX_OCCUPATIONS = 4;
const PAGE = 40;
const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2', 'native'];
const LANGUAGE_CODES = ['en', 'it', 'de', 'fr', 'es', 'pt', 'nl', 'pl', 'ro', 'cs', 'sk', 'hu', 'el', 'sv', 'da',
  'fi', 'no', 'bg', 'hr', 'sl', 'lt', 'lv', 'et', 'ga', 'mt', 'uk', 'ru', 'tr', 'ar', 'zh', 'ja', 'ko', 'hi'];
// The names the scorer writes in its reasons ("requires German at ~C1"), to show them in the page's language.
// Why the engine refused a CV (REASONS in jsa/cvimport.py), as a whole sentence in the page's language.
const CV_REFUSED = {missing: 'cv_missing', too_large: 'cv_too_big', docx_broken: 'cv_docx', pdf_unreadable: 'cv_pdf',
  unsupported: 'cv_type', too_short: 'cv_short', unreadable: 'cv_failed'};
// The platforms the employers' jobs pages run on (jsa/sources/ats.py), written as their makers write them.
const PLATFORMS = {greenhouse: 'Greenhouse', lever: 'Lever', ashby: 'Ashby', smartrecruiters: 'SmartRecruiters',
  recruitee: 'Recruitee', workable: 'Workable', personio: 'Personio', workday: 'Workday',
  teamtailor: 'Teamtailor'};
// The filters as a first visit has them: what "Clear the filters" goes back to. The order of the list is not a filter.
const FILTERS_CLEAR = {level: 'review', country: '', mode: '', occ: '', minPay: '', search: '', pay: false, saved: false, fresh: false};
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
  save: 'M6 4h12v16l-6-4-6 4z',
  more: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM12 8v8M8 12h8',
  less: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM8 12h8',
  open: 'M14 4h6v6M20 4l-9 9M19 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h4',
  fits: 'M5 12.5l4.5 4.5L19 7.5',
  stop: 'M12 3l10 18H2zM12 10v5M12 18h.01',
  letter: 'M3 6h18v12H3zM3 7l9 7 9-7',
  back: 'M20 12H5M11 6l-6 6 6 6',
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
const S = {
  lang: pickLang(),
  ready: false, build: {}, feed: null,
  remember: true,
  settings: {countries: [], remote: true, languages: [], years: 0, city: '', skills: [], occupations: [], marks: {}},
  choices: [],            // occupations offered in the review: {code, name, titles, skills, checked}
  read: null,             // what the CV gave, for the review
  rows: [], tracks: [], scoring: false, total: 0,
  filters: {...FILTERS_CLEAR, sort: 'score'},
  limit: PAGE, saved: {}, marksChanged: 0,
  // The feed's date the last time a list was shown here (seen), and the one before (since): a job first seen
  // after `since` is new to this device. Dates only, no job ids: the device learns no more than it already keeps.
  visit: {seen: '', since: ''},
  // Letters being written, by language and posting, the language each was last read in, and who signs them: in
  // this page's memory, never on the device.
  letters: {}, letterLang: {}, signature: {},
  opener: null, runId: 0,
};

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
  const {countries, remote, languages, years, city, skills, occupations, marks} = S.settings;
  return {v: 1, lang: S.lang, remember: true, filters: S.filters, saved: S.saved, visit: S.visit,
    settings: {countries, remote, languages: languages.map(({code, level}) => ({code, level})), years, city, skills, occupations, marks},
    names: Object.fromEntries(S.choices.filter((c) => occupationsChosen().includes(c.code)).map((c) => [c.code, c.name]))};
}

function persist() {
  try {
    if (S.remember) localStorage.setItem(STORE, JSON.stringify(saved()));
    else localStorage.setItem(STORE, JSON.stringify({v: 1, lang: S.lang}));
  } catch { /* private mode: nothing is kept, which is fine */ }
}

function restore() {
  try {
    const data = JSON.parse(localStorage.getItem(STORE) || 'null');
    if (!data || data.v !== 1 || !data.remember || !data.settings) return false;
    Object.assign(S.settings, data.settings);
    // "New only" is for the visit it was ticked in: the next one starts from the whole list.
    Object.assign(S.filters, data.filters || {}, {fresh: false});
    S.saved = data.saved || {};
    const visit = data.visit || {};
    S.visit = {seen: day10(visit.seen), since: day10(visit.since)};
    S.choices = (S.settings.occupations || []).map((code) => ({code, name: (data.names || {})[code] || code, checked: true, titles: [], skills: []}));
    return S.settings.occupations && S.settings.occupations.length > 0;
  } catch {
    return false;
  }
}

/* -------------------------------------------------------------- worker */
const worker = new Worker('worker.js', {type: 'module'});
let seq = 0;
const pending = new Map();
function ask(cmd, args = {}, transfer = []) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, {resolve, reject});
    worker.postMessage({id, cmd, args}, transfer);
  });
}
worker.onmessage = (event) => {
  const m = event.data;
  if (m.type === 'result') {
    const p = pending.get(m.id);
    pending.delete(m.id);
    if (p) (m.ok ? p.resolve(m.result) : p.reject(new Error(m.error)));
  } else if (m.type === 'status') {
    onStatus(m);
  } else if (m.type === 'progress') {
    onProgress(m);
  } else if (m.type === 'partial' && m.id === S.runId) {
    S.rows = m.rows;
    S.total = m.total;
    renderResults(true);
  }
};
worker.onerror = (event) => fail(T('engine_failed', {msg: event.message || 'worker'}));

function onStatus(m) {
  if (m.stage === 'ready') {
    S.ready = true;
    S.build = m.build || {};
    S.feed = m.feed;
    say(T('engine_ready'));
    renderFoot();
    renderFeedNote();
    if (S.autostart) { S.autostart = false; run(); }
  } else if (m.stage === 'failed') {
    fail(T('engine_failed', {msg: m.error}));
  } else if (m.stage === 'loading') {
    say(T('engine_loading'));
  }
}

function onProgress(m) {
  if (m.id !== S.runId) return;
  const box = $('#progress-box');
  box.hidden = false;
  if (m.stage === 'feed') {
    $('#progress-label').textContent = T('loading_jobs');
    $('#progress').removeAttribute('value');
  } else {
    $('#progress-label').textContent = T('scoring', {done: num(m.scored), total: num(m.total)});
    $('#progress').max = Math.max(1, m.total);
    $('#progress').value = m.scored;
  }
}

/* ------------------------------------------------------------ messages */
function say(text) { $('#status').textContent = text; }
function fail(text) {
  const box = $('#alert');
  box.textContent = text;
  box.hidden = false;
}
function clearAlert() { $('#alert').hidden = true; $('#alert').textContent = ''; }

function show(view) {
  for (const v of ['start', 'review', 'results']) $(`#view-${v}`).hidden = v !== view;
  S.view = view;
  const heading = view === 'start' ? null : $(`#h-${view}`);
  if (heading) heading.focus();
  window.scrollTo(0, 0);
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
  renderFoot();
  renderFeedNote();
  if (S.view === 'review') renderReview();
  if (S.view === 'results') renderResults();
}

/* --------------------------------------------------------------- start */
async function readFile(file) {
  clearAlert();
  if (!file) return;
  const ext = (file.name.split('.').pop() || '').toLowerCase();
  if (!['pdf', 'docx', 'txt', 'md'].includes(ext)) { fail(T('cv_type')); return; }
  if (file.size > MAX_BYTES) { fail(T('cv_too_big')); return; }
  say(T('reading'));
  const data = new Uint8Array(await file.arrayBuffer());
  try {
    const out = await ask('readCv', {name: file.name, data, settings: {ui: S.lang}}, [data.buffer]);
    if (!out.ok) { fail(T(CV_REFUSED[out.reason] || 'cv_failed')); say(''); return; }
    S.read = out.read;
    const keep = S.settings.marks;
    S.settings = {skills: [], ...out.settings, occupations: [], marks: keep || {}};
    if (S.feed && S.settings.countries.some((c) => !(S.feed.countries || {})[c])) {
      S.settings.countries = S.settings.countries.filter((c) => (S.feed.countries || {})[c]);
    }
    // A CV from outside the feed's countries (Austin, Toronto, Mumbai) is someone looking at Europe as a
    // whole: start from all of it, ticked and in sight, rather than from an error on the button.
    S.countriesAll = !S.settings.countries.length;
    offer(out.suggestions);
    say('');
    renderReview();
    show('review');
  } catch (e) {
    fail(T('error', {msg: e.message}));
  } finally {
    $('#cv').value = '';
  }
}

async function fromTitle(title) {
  clearAlert();
  say(T('reading'));
  try {
    const out = await ask('fromTitle', {title, settings: {...S.settings, ui: S.lang}});
    S.read = {titles: [title], skills: 0, roles: 0, missing: []};
    offer(out.suggestions);
    say('');
    renderReview();
    show('review');
  } catch (e) {
    fail(T('error', {msg: e.message}));
  }
}

function offer(suggestions) {
  const best = suggestions[0] ? suggestions[0].score : 0;
  S.choices = suggestions.map((s, i) => ({...s, checked: i === 0 || (i < 2 && s.score >= best * 0.6)}));
}

/* -------------------------------------------------------------- review */
function occupationsChosen() { return S.choices.filter((c) => c.checked).map((c) => c.code); }

function renderReview() {
  const read = S.read || {titles: [], missing: []};
  const box = $('#read');
  box.replaceChildren();
  if (read.titles && read.titles.length) {
    box.append(el('h2', {text: T('read_titles')}), el('ul', {class: 'tags'}, read.titles.map((t) => el('li', {text: t}))));
  } else if (S.read) {
    box.append(el('p', {class: 'small', text: T('read_none')}));
  }
  renderChoices();
  renderSkills();
  renderCountries();
  renderLanguages();
  $('#years').value = S.settings.years || 0;
  $('#city').value = S.settings.city || '';
  $('#remote').checked = S.settings.remote !== false;
  $('#remember').checked = S.remember;
}

function renderChoices() {
  const list = $('#occ-list');
  list.replaceChildren(...S.choices.map((c, i) => {
    const id = `occ-${i}`;
    const why = [c.titles && c.titles.length ? T('occ_why_titles', {list: c.titles.join(', ')}) : '',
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
      el('label', {for: id}, el('span', {class: 'name', text: capital(c.name)}), el('span', {class: 'code', text: ` ${c.code}`})),
      why ? el('p', {id: `${id}-why`, class: 'small why', text: why}) : null);
  }));
}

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
  const found = await ask('find', {title, settings: {...S.settings, ui: S.lang}});
  out.replaceChildren();
  if (!found.length) { out.append(el('p', {class: 'small', text: T('occ_none')})); return; }
  out.append(el('p', {class: 'small', text: found[0].exact ? T('occ_found') : T('occ_guess')}),
    el('ul', {class: 'found'}, found.map((f) => el('li', {},
      el('button', {type: 'button', class: 'btn btn-light small-btn', onclick: () => addChoice(f)}, `+ ${capital(f.name)} (${f.code})`)))));
}

function addChoice(f) {
  const existing = S.choices.find((c) => c.code === f.code);
  const room = occupationsChosen().length < MAX_OCCUPATIONS;
  if (existing) existing.checked = existing.checked || room;
  else S.choices.push({...f, titles: [], skills: [], checked: room});
  if (!room) fieldError('#occ-error', T('occ_max'));
  $('#occ-found').replaceChildren();
  $('#occ-search').value = '';
  renderChoices();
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

function renderCountries() {
  const box = $('#country-list');
  const countries = Object.entries((S.feed && S.feed.countries) || {}).filter(([code]) => code !== 'remote')
    .sort((a, b) => country(a[0]).localeCompare(country(b[0]), locale()));
  const all = !S.settings.countries.length && S.countriesAll;
  const allBox = el('label', {class: 'chip'}, el('input', {type: 'checkbox', id: 'country-all', checked: all,
    onchange: (e) => { S.countriesAll = e.target.checked; if (e.target.checked) S.settings.countries = []; renderCountries(); }}),
  ` ${T('countries_all')}`);
  box.replaceChildren(allBox, ...countries.map(([code, info]) => el('label', {class: 'chip'},
    el('input', {type: 'checkbox', value: code, checked: S.settings.countries.includes(code), disabled: all,
      onchange: (e) => {
        S.settings.countries = e.target.checked ? [...S.settings.countries, code] : S.settings.countries.filter((c) => c !== code);
        fieldError('#country-error', '');
      }}),
    ` ${country(code)} `, el('span', {class: 'count', text: num(info.jobs)}))));
  if (!countries.length) box.append(el('p', {class: 'small', text: T('feed_none')}));
}

function renderLanguages() {
  const list = $('#language-list');
  list.replaceChildren(...S.settings.languages.map((l, i) => {
    const id = `lang-${i}`;
    return el('li', {class: 'lang-row'},
      el('label', {for: id, class: 'name', text: language(l.code)}),
      el('select', {id, 'aria-label': `${T('level')}: ${language(l.code)}`,
        onchange: (e) => { l.level = e.target.value; }},
      LEVELS.map((lv) => el('option', {value: lv, selected: lv === l.level}, lv === 'native' ? T('level_native') : lv))),
      el('button', {type: 'button', class: 'btn btn-light small-btn', 'aria-label': `${T('remove')}: ${language(l.code)}`,
        onclick: () => { S.settings.languages.splice(i, 1); renderLanguages(); }}, T('remove')));
  }));
  const add = $('#language-add');
  const have = new Set(S.settings.languages.map((l) => l.code));
  add.replaceChildren(el('option', {value: ''}, `+ ${T('language_add')}`),
    ...LANGUAGE_CODES.filter((c) => !have.has(c)).map((c) => [c, language(c)])
      .sort((a, b) => a[1].localeCompare(b[1], locale()))
      .map(([c, name]) => el('option', {value: c}, name)));
}

function readReviewForm() {
  S.settings.years = Math.max(0, Math.min(50, parseInt($('#years').value, 10) || 0));
  S.settings.city = $('#city').value.trim();
  S.settings.remote = $('#remote').checked;
  S.remember = $('#remember').checked;
  S.settings.occupations = occupationsChosen();
}

function submitReview(e) {
  e.preventDefault();
  readReviewForm();
  let bad = null;
  if (!S.settings.occupations.length) { fieldError('#occ-error', T('occ_pick')); bad = bad || '#occ-search'; }
  if (!S.settings.countries.length && !S.countriesAll) { fieldError('#country-error', T('countries_pick')); bad = bad || '#country-all'; }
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

async function run() {
  clearAlert();
  if (!hasFeed()) {
    show('results');
    fail(T('feed_none'));
    return;
  }
  const id = seq + 1;     // the id ask() is about to use: progress and partial results carry it
  S.runId = id;
  turnVisit();            // before the first partial list, so a card is marked new by the same date throughout
  S.rows = [];
  S.scoring = true;
  S.limit = PAGE;
  S.marksChanged = 0;
  $('#marks-box').hidden = true;
  $('#progress-box').hidden = false;
  $('#progress-label').textContent = T('loading_jobs');
  $('#progress').removeAttribute('value');
  show('results');
  renderResults();
  try {
    const out = await ask('run', {settings: {...S.settings, ui: S.lang}, feed: S.feed});
    if (S.runId !== id) return;
    S.scoring = false;
    if (!out.ok) { $('#progress-box').hidden = true; renderResults(); fail(T('error', {msg: out.error})); return; }
    S.rows = out.rows;
    S.tracks = out.tracks;
    S.total = out.total;
    for (const t of out.tracks) {
      const choice = S.choices.find((c) => c.code === t.code);
      if (choice) choice.name = t.label;
    }
    if (out.missing && out.missing.length) fail(T('feed_missing', {list: out.missing.map((c) => (c === 'remote' ? T('remote') : country(c))).join(', ')}));
    persist();
    $('#progress-box').hidden = true;
    renderResults();
    const fresh = freshCount();
    if (fresh) say(T('fresh_say', {n: num(fresh), date: day(S.visit.since)}));
    $('#h-results').focus();
  } catch (e) {
    S.scoring = false;
    $('#progress-box').hidden = true;
    renderResults();
    fail(T('error', {msg: e.message}));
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

function filtered() {
  const f = S.filters;
  const min = parseInt(f.minPay, 10) || 0;
  const q = f.search.trim().toLowerCase();
  const rows = S.rows.filter((r) => {
    if (f.level === 'good' && r.score < 70) return false;
    if (f.level === 'review' && (r.verdict === 'reject')) return false;
    if (f.country && (f.country === 'remote' ? r.country : r.country !== f.country)) return false;
    if (f.mode === 'remote' && r.remote !== 'remote') return false;
    if (f.mode === 'flex' && !['remote', 'hybrid'].includes(r.remote)) return false;
    if (f.occ !== '' && String(r.track) !== f.occ) return false;
    const pay = payOf(r);
    if (f.pay && !pay) return false;
    if (min && !(pay && (pay.high || pay.low || 0) >= min)) return false;
    if (f.saved && !S.saved[r.id]) return false;
    if (f.fresh && !isNew(r)) return false;
    if (q && !`${r.title} ${r.company}`.toLowerCase().includes(q)) return false;
    return true;
  });
  if (f.sort === 'new') rows.sort((a, b) => String(b.posted || b.verified).localeCompare(String(a.posted || a.verified)) || b.score - a.score);
  if (f.sort === 'pay') rows.sort((a, b) => ((payOf(b) || {}).high || (payOf(b) || {}).low || 0) - ((payOf(a) || {}).high || (payOf(a) || {}).low || 0) || b.score - a.score);
  return f.sort === 'new' || f.sort === 'pay' ? rows : spread(rows);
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

function activeFilters() {
  const f = S.filters;
  return [f.level !== 'review', f.country, f.mode, f.occ !== '', f.minPay, f.search.trim(), f.pay, f.saved, f.fresh].filter(Boolean).length;
}

function badge(node, n) {
  node.hidden = !n;
  node.replaceChildren(num(n), el('span', {class: 'visually-hidden', text: ` ${n === 1 ? T('f_active_one') : T('f_active_other')}`}));
}

function renderFilters() {
  const f = S.filters;
  badge($('#filters-n'), activeFilters());
  badge($('#dock-filters-n'), activeFilters());
  $('#f-level').value = f.level;
  $('#f-mode').value = f.mode;
  $('#f-sort').value = f.sort;
  $('#f-min-pay').value = f.minPay;
  $('#f-search').value = f.search;
  $('#f-pay').checked = f.pay;
  $('#f-saved').checked = f.saved;
  $('#f-new').checked = f.fresh;
  $('#f-new-box').hidden = !freshCount() && !f.fresh;
  $('#dock-saved').setAttribute('aria-pressed', String(f.saved));
  const countries = [...new Set(S.rows.map((r) => r.country || 'remote'))].sort((a, b) => country(a).localeCompare(country(b), locale()));
  $('#f-country').replaceChildren(el('option', {value: ''}, T('f_any')),
    ...countries.map((c) => el('option', {value: c, selected: c === f.country}, c === 'remote' ? T('remote') : country(c))));
  const occBox = $('#f-occ-box');
  occBox.hidden = S.tracks.length < 2;
  $('#f-occ').replaceChildren(el('option', {value: ''}, T('f_any')),
    ...S.tracks.map((t, i) => el('option', {value: String(i), selected: String(i) === f.occ}, capital(t.label))));
}

function renderResults(partial = false) {
  renderFilters();
  const good = S.rows.filter((r) => r.verdict === 'pass').length;
  const review = S.rows.filter((r) => r.verdict === 'review').length;
  // The summary: how many are worth a look, out of how many read, and how fresh the feed is.
  $('#summary').hidden = !S.rows.length && S.scoring;
  // The count on the board's flaps, one character to a flap; read aloud, it is still one number.
  $('#results-count').replaceChildren(el('span', {class: 'sum-n'}, ...[...num(good + review)].map((ch) => el('i', {text: ch}))), ' ',
    el('span', {text: T('sum_of', {total: num(S.rows.length)})}));
  const fresh = S.scoring ? 0 : freshCount();
  $('#sum-chips').replaceChildren(...[
    good ? el('li', {class: 'good', text: T('sum_good', {n: num(good)})}) : null,
    review ? el('li', {class: 'review', text: T('sum_review', {n: num(review)})}) : null,
    // New since the last visit: the one chip that does something, showing those alone or all again.
    fresh ? el('li', {class: 'new'}, el('button', {type: 'button', 'aria-pressed': String(S.filters.fresh), onclick: toggleFresh},
      T('sum_new', {n: num(fresh), date: day(S.visit.since)}))) : null,
    S.feed && S.feed.generated ? el('li', {text: T('sum_feed', {date: day(S.feed.generated)})}) : null,
  ].filter(Boolean));
  if (partial) say(T('partial'));
  else if (!S.scoring) say('');
  $('#jobs').setAttribute('aria-busy', S.scoring ? 'true' : 'false');
  const rows = filtered();
  const shown = rows.slice(0, S.limit);
  $('#jobs').replaceChildren(...shown.map(card));
  $('#no-results').hidden = rows.length > 0 || S.scoring;
  if (!rows.length && !S.scoring) renderEmpty();
  $('#shown').textContent = rows.length ? T('shown', {shown: num(shown.length), total: num(rows.length)}) : '';
  const more = $('#more');
  more.hidden = rows.length <= S.limit;
  more.textContent = T('more', {n: num(Math.min(PAGE, rows.length - S.limit))});
  renderMarks();
}

function toggleFresh() {
  S.filters.fresh = !S.filters.fresh;
  S.limit = PAGE;
  renderResults();
  persist();
  const chip = $('#sum-chips .new button');
  if (chip) chip.focus();
}

function renderEmpty() {
  const f = S.filters;
  let text = 'no_results', action = 'f_reset';
  if (f.saved && !Object.keys(S.saved).length) [text, action] = ['no_saved', 'show_all'];
  else if (!S.rows.length) [text, action] = ['no_results', 'change'];
  else if (!activeFilters()) [text, action] = ['no_results_none', 'show_rejected'];
  $('#no-results-text').textContent = T(text);
  const button = $('#no-results-btn');
  button.dataset.action = action;
  button.textContent = T(action);
}

function emptyAction(action) {
  if (action === 'change') { renderReview(); show('review'); return; }
  if (action === 'show_all') S.filters.saved = false;
  else if (action === 'show_rejected') S.filters.level = 'all';
  else Object.assign(S.filters, FILTERS_CLEAR);
  S.limit = PAGE;
  renderResults();
  persist();
  ($('#jobs .open') || $('#h-results')).focus();
}

function renderMarks() {
  const box = $('#marks-box');
  box.hidden = !S.marksChanged || S.scoring;
  $('#marks-text').textContent = T('marks_pending', {n: num(S.marksChanged)});
}

const VERDICT = {pass: 'v_pass', review: 'v_review', reject: 'v_reject'};

function payText(row) {
  const pay = payOf(row);
  if (!pay || (!pay.low && !pay.high)) return '';
  const amount = pay.low && pay.high && pay.low !== pay.high ? `${euros(pay.low)}–${euros(pay.high)}` : euros(pay.high || pay.low);
  return T('per_year', {amount});
}

function ageText(row) {
  if (row.age == null) return '';
  if (row.age <= 0) return T('age_today');
  const rtf = new Intl.RelativeTimeFormat(locale(), {numeric: 'auto'});
  return T('age_days', {when: row.age < 60 ? rtf.format(-row.age, 'day') : rtf.format(-Math.round(row.age / 30), 'month')});
}

// Where the job is and how it is worked, in one line. A posting whose location
// already says so ("Remote Germany", "Munich Hybrid") does not get the mode twice.
function placeLine(row) {
  const where = row.location || (row.country ? country(row.country) : '');
  const mode = row.remote === 'remote' || row.remote === 'hybrid' ? row.remote : '';
  const label = mode ? T(mode).replace(/[.*+?^${}()|[\]\\]/g, '\\$&') : '';
  const said = mode && new RegExp(`\\b(${mode}|${label})\\b`, 'i').test(where);
  return [where, mode && !said ? T(mode) : ''].filter(Boolean).join(' · ');
}

// The pay as a figure and its unit apart, so a column of them can be read down like times on a board.
function payParts(row) {
  const pay = payOf(row);
  if (!pay || (!pay.low && !pay.high)) return null;
  return {amount: pay.low && pay.high && pay.low !== pay.high ? euroRange(pay.low, pay.high) : euros(pay.high || pay.low), unit: T('pay_unit')};
}

// The destination: the country by name in the page's language, then the place as the posting writes it and how
// the job is worked there.
function whereParts(row) {
  const name = row.country ? country(row.country) : (row.remote === 'remote' ? T('remote_europe') : '');
  const mode = row.remote === 'remote' || row.remote === 'hybrid' ? row.remote : '';
  // The country is said above in the page's language: "Greece" alone, or after the city, says nothing more.
  const above = [name, englishCountry(row.country)].filter(Boolean).map((c) => c.toLowerCase());
  const parts = row.location && !(mode === 'remote' && !row.country) ? String(row.location).split(/,\s*/) : [];
  if (parts.length && above.includes(parts[parts.length - 1].trim().toLowerCase())) parts.pop();
  const place = parts.join(', ');
  const said = mode && new RegExp(`\\b(${mode}|${T(mode).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})\\b`, 'i').test(place);
  return {name, line: [place, mode && !said && (row.country || mode !== 'remote') ? T(mode).toLowerCase() : ''].filter(Boolean).join(' · ')};
}

function card(row) {
  // Quiet beside the employer: when, and for which occupation. A chip is kept for what should stop the eye.
  const about = [ageText(row), S.tracks.length > 1 && S.tracks[row.track] ? T('occupation', {name: S.tracks[row.track].label}) : ''].filter(Boolean);
  const facts = [S.saved[row.id] ? T('saved_badge') : '', ...(row.flags || []).map((f) => T(`flag_${f}`))].filter(Boolean);
  const titleId = `t-${row.id}`;
  const pay = payParts(row);
  const where = whereParts(row);
  const skills = row.skills || [];
  return el('li', {class: 'job'},
    el('article', {'aria-labelledby': titleId},
      el('p', {class: `score s-${row.verdict}`}, el('span', {class: 'n', text: String(row.score)}), el('span', {class: 'v', text: T(VERDICT[row.verdict])})),
      el('div', {class: 'body'},
        el('h2', {id: titleId}, el('button', {type: 'button', class: 'open', 'data-id': row.id, onclick: (e) => openDetail(row.id, e.currentTarget)}, row.title)),
        el('p', {class: 'meta'}, el('strong', {text: row.company}), about.map((a) => el('span', {text: a}))),
        skills.length ? el('p', {class: 'why'}, icon('fits'), el('span', {}, el('span', {class: 'visually-hidden', text: `${T('why_label')} `}),
          skills.join(', '))) : null,
        row.gate ? el('p', {class: 'stop'}, icon('stop'), el('span', {text: gateText(row.gate)})) : null,
        facts.length || isNew(row) ? el('p', {class: 'facts'}, isNew(row) ? el('span', {class: 'new', text: T('new_badge')}) : null,
          facts.map((f) => el('span', {text: f}))) : null),
      el('div', {class: 'trip'},
        el('p', {class: 'where'}, el('strong', {text: where.name || where.line}), where.name && where.line ? el('span', {text: where.line}) : null),
        pay ? el('p', {class: 'pay'}, el('strong', {text: pay.amount}), el('span', {text: pay.unit}))
          : el('p', {class: 'pay none'}, el('span', {text: T('fact_pay_none')})))));
}

/* -------------------------------------------------------------- detail */
async function openDetail(id, opener) {
  S.opener = opener;
  S.openerId = id;
  const d = await ask('detail', {id});
  if (!d) return;
  const body = $('#d-body');
  body.replaceChildren(...detailView(id, d));
  const dialog = $('#detail');
  dialog.classList.remove('wide');
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  $('#d-title').focus();
}

function closeDetail() {
  const dialog = $('#detail');
  if (dialog.open) dialog.close();
}

function detailView(id, d) {
  const p = d.posting;
  const b = d.breakdown;
  const row = S.rows.find((r) => r.id === id) || {};
  const url = safeUrl(p.url);
  const mark = (S.settings.marks[id] || {}).value || '';
  const out = [];
  out.push(el('p', {class: `score s-${d.verdict} big`}, el('span', {class: 'n', text: String(d.score)}), el('span', {class: 'v', text: T(VERDICT[d.verdict])})));
  out.push(el('h2', {id: 'd-title', tabindex: '-1', text: p.title}));
  out.push(el('p', {class: 'meta'}, el('strong', {text: p.company}),
    ` · ${placeLine(p)}`));
  const actions = el('div', {class: 'd-actions'});
  const write = el('button', {type: 'button', class: 'btn btn-light d-letter', onclick: () => openLetter(id, p)}, icon('letter'), T('letter_open'));
  if (url) {
    actions.append(el('a', {class: 'btn btn-accent d-open', href: url, target: '_blank', rel: 'noopener noreferrer'}, T('detail_open'),
      icon('open'), el('span', {class: 'visually-hidden', text: ` ${T('detail_open_note')}`})));
  }
  actions.append(write);
  const tile = (name, label, pressed, onclick) => el('button', {type: 'button', class: 'tile', 'data-tile': name,
    'aria-pressed': pressed ? 'true' : 'false', onclick}, icon(name, pressed && name === 'save'), el('span', {text: label}));
  actions.append(el('div', {class: 'quick'},
    tile('save', T('save'), Boolean(S.saved[id]), () => { toggleSaved(id, p); refreshDetail(id, 'save'); }),
    tile('more', T('more_like'), mark === 'more', () => { setMark(id, p, mark === 'more' ? '' : 'more'); refreshDetail(id, 'more'); }),
    tile('less', T('not_for_me'), mark === 'less', () => { setMark(id, p, mark === 'less' ? '' : 'less'); refreshDetail(id, 'less'); })));
  out.push(actions);
  if (mark) out.push(el('p', {class: 'small', role: 'status', text: mark === 'more' ? T('marked_more') : T('marked_less')}));

  out.push(el('h3', {text: T('why', {score: d.score})}));
  if (S.tracks.length > 1) out.push(el('p', {class: 'small', text: T('why_track', {name: d.track})}));
  out.push(el('ul', {class: 'dims'}, dims(b)));
  if (d.others && d.others.length) out.push(el('p', {class: 'small', text: T('others', {list: d.others.map((o) => `${o.track} ${o.score}`).join(', ')})}));
  if (b.gates && b.gates.length) {
    out.push(el('h3', {text: T('gates_h')}), el('ul', {class: 'gates'}, b.gates.map((g) => el('li', {text: gateText(g)}))));
  }
  out.push(el('h3', {text: T('facts_h')}));
  const facts = [payText(row) ? T('pay_stated', {amount: payText(row)}) : T('fact_pay_none')];
  if (p.verified) facts.push(T('fact_verified', {date: day(p.verified)}));
  if (p.posted_at) facts.push(T('fact_posted', {date: day(p.posted_at)}));
  else if (p.first_seen) facts.push(T('fact_first', {date: day(p.first_seen)}));
  if (p.source) facts.push(T('fact_source', {source: PLATFORMS[String(p.source).toLowerCase()] || capital(String(p.source))}));
  out.push(el('ul', {class: 'facts-list'}, facts.map((f) => el('li', {text: f}))));
  out.push(el('h3', {text: T('description_h')}), el('div', {class: 'description', text: p.description || ''}));
  if (p.description_cut) out.push(el('p', {class: 'small', text: T('description_cut')}));
  return out;
}

async function refreshDetail(id, tile) {
  const d = await ask('detail', {id});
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
    let text = s.years_required ? T('sen_line', {level, asked: s.years_required, have: s.years_profile}) : T('sen_none', {level});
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
  return T('gate_other', {reason});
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
    name: S.signature.name ?? name, contact: S.signature.contact ?? contact,
    asks: {on: Boolean(parts.asks), said: null},
    lines: parts.evidence.map((e) => ({...e, on: e.chosen, said: null})),
    gaps: parts.gaps.map((g) => ({...g, on: false, said: null})),
    ends: parts.closings.map((c) => ({...c, on: c.chosen, said: null}))};
}

async function openLetter(id, p, lang = null) {
  const parts = await ask('letter', {id, settings: letterSettings(), language: lang || S.letterLang[id] || null});
  if (!parts) return;
  const key = `${parts.language} ${id}`;
  const before = S.letters[key];
  // A letter begun before a CV was read is made again with its lines, around what the person wrote.
  if (!before || (!before.parts.has_cv && parts.has_cv)) S.letters[key] = newDraft(id, p, parts, before);
  S.letterLang[id] = parts.language;
  showLetter(S.letters[key]);
}

const letterSettings = () => ({skills: S.settings.skills, city: S.settings.city});

function showLetter(draft) {
  $('#d-body').replaceChildren(...letterView(draft));
  drawLetter(draft);
  const dialog = $('#detail');
  dialog.classList.add('wide');
  dialog.scrollTop = 0;
  $('#d-title').focus();
}

// What each chosen CV line says in the letter: the person's words, or ours; the second line of one job in a row
// does not name that job again.
function lineTexts(draft) {
  let last = null;
  return draft.lines.map((line) => {
    if (!line.on) return line.said ?? line.text;
    const text = line.said ?? (last === line.role ? line.again : line.text);
    last = line.role;
    return text;
  });
}

function letterParagraphs(draft) {
  const texts = lineTexts(draft);
  const chosen = (items) => items.filter((i) => i.on).map((i) => i.said ?? i.text);
  const skills = [draft.asks.on ? draft.asks.said ?? draft.parts.asks : '', ...draft.lines.map((l, i) => (l.on ? texts[i] : ''))];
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

  const lines = [];
  if (parts.asks) lines.push(choice(Object.assign(draft.asks, {text: parts.asks}), 'asks', T('letter_asks')));
  draft.lines.forEach((line, i) => lines.push(choice(line, `line-${i}`, line.line,
    el('p', {class: 'small'}, [line.title, line.company].filter(Boolean).join(', ')))));
  const cv = parts.has_cv ? null : el('div', {class: 'l-cv'}, el('p', {text: T('letter_cv_none')}),
    el('input', {type: 'file', id: 'l-cv', class: 'file', accept: '.pdf,.docx,.txt,.md', onchange: (e) => letterCv(draft, e.target)}),
    el('label', {class: 'btn btn-light', for: 'l-cv', text: T('letter_cv_btn')}),
    el('p', {id: 'l-cv-error', class: 'field-error', role: 'alert'}));

  return [
    el('div', {class: 'l-bar'},
      el('button', {type: 'button', class: 'tile l-back', onclick: () => openDetail(id, S.opener)}, icon('back'), T('letter_back')),
      el('div', {class: 'l-langs', role: 'group', 'aria-label': T('letter_lang')}, LETTER_LANGS.map((code) => el('button', {type: 'button',
        class: 'tile', 'data-letter-lang': code, 'aria-pressed': code === parts.language ? 'true' : 'false', lang: code,
        onclick: () => { if (code !== parts.language) openLetter(id, p, code); }}, I18N[code].lang_name)))),
    el('h2', {id: 'd-title', tabindex: '-1', text: T('letter_h', {company: parts.company})}),
    el('p', {class: 'meta', text: parts.role}),
    el('p', {class: 'small', text: T('letter_private')}),
    el('div', {class: 'l-grid'},
      el('div', {class: 'l-parts'},
        section('why', T('letter_why_help'),
          field(draft.why, (v) => { draft.why = v; }, {id: 'l-why', rows: '4', 'aria-labelledby': 'l-h-why', lang: parts.language}),
          parts.quotes.length ? [el('p', {class: 'l-label', text: T('letter_quotes')}),
            el('ul', {class: 'l-quotes'}, parts.quotes.map((q) => el('li', {text: q})))] : null),
        section('lines', parts.evidence.length ? T('letter_lines_help') : null,
          parts.translate ? el('p', {class: 'note', text: T('letter_translate')}) : null,
          cv,
          parts.has_cv && !parts.evidence.length ? el('p', {class: 'small', text: T('letter_no_lines')}) : null,
          lines.length ? el('ul', {class: 'choices'}, lines) : null,
          el('label', {class: 'l-label', for: 'l-own', text: T('letter_own')}),
          field(draft.own, (v) => { draft.own = v; }, {id: 'l-own', lang: parts.language})),
        draft.gaps.length ? section('gaps', T('letter_gaps_help'), el('ul', {class: 'choices'}, draft.gaps.map((g, i) => choice(g, `gap-${i}`, T(`letter_gap_${g.id}`))))) : null,
        section('end', null, el('ul', {class: 'choices'}, draft.ends.map((c, i) => choice(c, `end-${i}`, T(`letter_end_${c.id}`))))),
        section('sign', null, el('div', {class: 'pair'}, ['name', 'contact'].map((key) => {
          const input = el('input', {type: 'text', id: `l-${key}`, autocomplete: key === 'name' ? 'name' : 'off', oninput: (e) => { draft[key] = S.signature[key] = e.target.value; changed(); }});
          input.value = draft[key];
          return el('div', {}, el('label', {for: `l-${key}`, text: T(`letter_${key}`)}), input);
        })))),
      el('div', {class: 'l-side'},
        el('section', {class: 'sheet', tabindex: '0', 'aria-labelledby': 'l-h-sheet'}, el('h3', {id: 'l-h-sheet', class: 'visually-hidden', text: T('letter_preview')}),
          el('div', {id: 'l-sheet', lang: parts.language})),
        el('p', {id: 'l-count', class: 'small'}),
        el('p', {id: 'l-empty', class: 'small', role: 'status'}),
        el('div', {class: 'l-actions'},
          el('button', {type: 'button', id: 'l-docx', class: 'btn btn-accent', onclick: () => letterDocx(draft)}, T('letter_docx')),
          el('button', {type: 'button', id: 'l-copy', class: 'btn btn-light', onclick: () => copyLetter(draft, letterText(draft), T('letter_copied'))}, T('letter_copy'))),
        el('p', {id: 'l-said', class: 'small', role: 'status'}),
        el('details', {class: 'l-ai'}, el('summary', {text: T('letter_ai_h')}), el('p', {class: 'small', text: T('letter_ai_help')}),
          el('button', {type: 'button', id: 'l-ai', class: 'btn btn-light small-btn', onclick: () => copyLetter(draft, letterPrompt(draft), T('letter_ai_copied'))}, T('letter_ai'))))),
  ];
}

// The sheet, and what depends on every word: how long it is, and the phrases that say nothing.
function drawLetter(draft) {
  const {parts} = draft;
  const texts = lineTexts(draft);
  draft.lines.forEach((line, i) => { const box = $(`#l-line-${i}-t`); if (box && line.said == null && box.value !== texts[i]) box.value = texts[i]; });
  const paragraphs = letterParagraphs(draft);
  $('#l-sheet').replaceChildren(...[
    draft.name ? el('p', {class: 'l-name', text: draft.name}) : null,
    draft.contact ? el('p', {class: 'l-contact', text: draft.contact}) : null,
    el('p', {}, parts.company, el('br'), parts.date),
    el('p', {}, el('strong', {text: parts.subject})),
    el('p', {text: parts.greeting}),
    draft.why.trim() ? null : el('p', {class: 'l-todo', lang: S.lang, text: T('letter_todo')}),
    ...paragraphs.map((text) => el('p', {text})),
    el('p', {}, parts.sign_off, draft.name ? [el('br'), draft.name] : null)].filter(Boolean));
  $('#l-count').textContent = T('letter_count', {n: num(paragraphs.join(' ').split(/\s+/).filter(Boolean).length)});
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
  error.textContent = '';
  if (file.size > MAX_BYTES) { error.textContent = T('cv_too_big'); return; }
  try {
    const data = new Uint8Array(await file.arrayBuffer());
    const out = await ask('letterCv', {name: file.name, data, id: draft.id, settings: letterSettings(), language: draft.parts.language}, [data.buffer]);
    if (!out.ok) { error.textContent = T(CV_REFUSED[out.reason] || 'cv_failed'); return; }
    const next = newDraft(draft.id, draft.p, out.letter, draft);
    S.letters[`${out.letter.language} ${draft.id}`] = next;
    showLetter(next);
  } catch (e) {
    error.textContent = T('error', {msg: e.message});
  } finally {
    input.value = '';
  }
}

async function letterDocx(draft) {
  const {parts} = draft;
  const file = await ask('letterFile', {letter: {name: draft.name, contact: draft.contact, company: parts.company, date: parts.date,
    subject: parts.subject, greeting: parts.greeting, paragraphs: letterParagraphs(draft), sign_off: parts.sign_off}});
  const company = parts.company.normalize('NFKD').replace(/[^\w]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase().slice(0, 40);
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
  const before = (S.settings.marks[id] || {}).value || '';
  if (value) S.settings.marks[id] = {value, title: p.title, company: p.company};
  else delete S.settings.marks[id];
  if (before !== value) S.marksChanged += 1;
  const row = S.rows.find((r) => r.id === id);
  if (row) row.mark = value;
  persist();
}

function toggleSaved(id, p) {
  if (S.saved[id]) delete S.saved[id];
  else S.saved[id] = {title: p.title, company: p.company, url: safeUrl(p.url)};
  persist();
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

async function exportTracks() {
  const data = await ask('exportTracks');
  download('tracks-web.json', 'application/json', `${JSON.stringify(data, null, 2)}\n`);
}

async function forget() {
  try { localStorage.removeItem(STORE); } catch { /* nothing stored */ }
  await ask('forget');
  Object.assign(S, {letters: {}, letterLang: {}, signature: {}});
  S.settings = {countries: [], remote: true, languages: [], years: 0, city: '', skills: [], occupations: [], marks: {}};
  S.choices = [];
  S.rows = [];
  S.saved = {};
  S.visit = {seen: '', since: ''};
  S.read = null;
  S.runId = 0;
  show('start');
  say(T('forgotten'));
}

/* -------------------------------------------------------------- footer */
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
  const drop = $('#drop');
  for (const name of ['dragenter', 'dragover']) {
    drop.addEventListener(name, (e) => { e.preventDefault(); drop.classList.add('over'); });
  }
  for (const name of ['dragleave', 'drop']) {
    drop.addEventListener(name, () => drop.classList.remove('over'));
  }
  drop.addEventListener('drop', (e) => { e.preventDefault(); readFile(e.dataTransfer.files[0]); });
  // A file dropped anywhere else must not make the browser open it and leave the page.
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => e.preventDefault());
  $('#title-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const title = $('#title-input').value.trim();
    if (title) fromTitle(title);
  });
  $('#review-form').addEventListener('submit', submitReview);
  $('#review-back').addEventListener('click', () => show('start'));
  $('#occ-find').addEventListener('click', findOccupation);
  $('#skill-add-btn').addEventListener('click', addSkill);
  $('#skill-add').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addSkill(); } });
  $('#occ-search').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); findOccupation(); } });
  $('#language-add').addEventListener('change', (e) => {
    if (e.target.value) S.settings.languages.push({code: e.target.value, name: language(e.target.value), level: 'B2'});
    renderLanguages();
    const rows = document.querySelectorAll('#language-list select');
    if (rows.length) rows[rows.length - 1].focus();
  });
  const filters = {
    '#f-level': ['level', 'value'], '#f-country': ['country', 'value'], '#f-mode': ['mode', 'value'], '#f-occ': ['occ', 'value'],
    '#f-min-pay': ['minPay', 'value'], '#f-search': ['search', 'value'], '#f-sort': ['sort', 'value'],
    '#f-pay': ['pay', 'checked'], '#f-saved': ['saved', 'checked'], '#f-new': ['fresh', 'checked'],
  };
  for (const [sel, [key, prop]] of Object.entries(filters)) {
    $(sel).addEventListener(prop === 'checked' ? 'change' : 'input', (e) => {
      S.filters[key] = e.target[prop];
      S.limit = PAGE;
      renderResults();
      persist();
    });
  }
  $('#filter-form').addEventListener('submit', (e) => e.preventDefault());
  $('#no-results-btn').addEventListener('click', (e) => emptyAction(e.currentTarget.dataset.action));
  // On a phone the list comes first: the filters wait, closed, behind their button on the action bar.
  $('#filters').open = !window.matchMedia('(max-width: 560px)').matches;
  $('#more').addEventListener('click', () => {
    const next = document.querySelectorAll('#jobs > li').length;
    S.limit += PAGE;
    renderResults();
    const first = document.querySelectorAll('#jobs .open')[next];
    if (first) first.focus();
  });
  // The action bar: the filters panel, saved only, the CSV, as the controls above do them.
  $('#dock-filters').addEventListener('click', () => {
    const box = $('#filters');
    box.open = true;
    box.querySelector('summary').focus();
  });
  $('#dock-saved').addEventListener('click', () => {
    S.filters.saved = !S.filters.saved;
    S.limit = PAGE;
    renderResults();
    persist();
  });
  $('#dock-export').addEventListener('click', exportCsv);
  $('#rescore').addEventListener('click', run);
  $('#change').addEventListener('click', () => { renderReview(); show('review'); });
  $('#new-cv').addEventListener('click', () => show('start'));
  $('#export-csv').addEventListener('click', exportCsv);
  $('#export-tracks').addEventListener('click', exportTracks);
  $('#forget').addEventListener('click', forget);
  $('#d-close').addEventListener('click', closeDetail);
  const dialog = $('#detail');
  // Focus goes back to the job it came from: the same button, or the one drawn in its place after a change in the dialog.
  dialog.addEventListener('close', () => {
    const back = (S.opener && document.contains(S.opener) && S.opener)
      || document.querySelector(`#jobs .open[data-id="${CSS.escape(String(S.openerId))}"]`) || $('#h-results');
    back.focus();
  });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) closeDetail(); });
  // A letter lives in this page alone: leaving with words typed and neither copied nor downloaded asks first.
  window.addEventListener('beforeunload', (e) => {
    if (Object.values(S.letters).some((d) => d.touched && !d.kept)) e.preventDefault();
  });
  // Bars are drawn from data-w through the CSSOM: style attributes are refused by the CSP.
  new MutationObserver(() => {
    document.querySelectorAll('.bar i[data-w]').forEach((i) => { i.style.width = `${Math.round(Number(i.dataset.w) * 100)}%`; i.removeAttribute('data-w'); });
  }).observe(document.body, {childList: true, subtree: true});
}

wire();
applyLang();
show('start');
if (restore()) {
  S.autostart = true;
  say(T('welcome_back'));
}
})();
