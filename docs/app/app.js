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
  for (const child of children.flat()) {
    if (child != null && child !== false) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
};
// Posting URLs are written by strangers: only http(s) links are followed.
const safeUrl = (u) => (/^https?:\/\//i.test(u || '') ? u : '');

/* ------------------------------------------------------------- state */
const S = {
  lang: pickLang(),
  ready: false, build: {}, feed: null,
  remember: true,
  settings: {countries: [], remote: true, languages: [], years: 0, city: '', skills: [], occupations: [], marks: {}},
  choices: [],            // occupations offered in the review: {code, name, titles, skills, checked}
  read: null,             // what the CV gave, for the review
  rows: [], tracks: [], scoring: false, total: 0,
  filters: {level: 'review', country: '', mode: '', occ: '', minPay: '', search: '', sort: 'score', pay: false, saved: false},
  limit: PAGE, saved: {}, marksChanged: 0,
  opener: null, runId: 0,
};

function pickLang() {
  const asked = new URLSearchParams(location.search).get('lang');
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem(STORE) || '{}').lang; } catch { stored = null; }
  const browser = (navigator.language || 'en').slice(0, 2).toLowerCase();
  return [asked, stored, browser, 'en'].find((l) => l && I18N[l]) || 'en';
}

const T = (key, vars = {}) => String((I18N[S.lang] || I18N.en)[key] ?? I18N.en[key] ?? key)
  .replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ''));
const locale = () => LOCALES[S.lang] || 'en-GB';
const num = (n) => new Intl.NumberFormat(locale()).format(n);
const euros = (n) => new Intl.NumberFormat(locale(), {style: 'currency', currency: 'EUR', maximumFractionDigits: 0}).format(n);
const day = (iso) => {
  const d = new Date(`${String(iso).slice(0, 10)}T12:00:00Z`);
  return Number.isNaN(d.getTime()) ? String(iso) : new Intl.DateTimeFormat(locale(), {dateStyle: 'medium'}).format(d);
};
let regionNames = null, languageNames = null;
const country = (code) => {
  try { regionNames = regionNames || new Intl.DisplayNames([locale()], {type: 'region'}); return regionNames.of(code) || code; } catch { return code; }
};
const language = (code) => {
  try { languageNames = languageNames || new Intl.DisplayNames([locale()], {type: 'language'}); return languageNames.of(code) || code; } catch { return code; }
};

/* ------------------------------------------------------------- saving */
function saved() {
  const {countries, remote, languages, years, city, skills, occupations, marks} = S.settings;
  return {v: 1, lang: S.lang, remember: true, filters: S.filters, saved: S.saved,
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
    Object.assign(S.filters, data.filters || {});
    S.saved = data.saved || {};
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
  document.title = `${T('title')} · job-search-agent`;
  document.querySelectorAll('[data-i18n]').forEach((node) => { node.textContent = T(node.dataset.i18n); });
  document.querySelectorAll('[data-i18n-ph]').forEach((node) => { node.placeholder = T(node.dataset.i18nPh); });
  document.querySelectorAll('[data-i18n-aria]').forEach((node) => { node.setAttribute('aria-label', T(node.dataset.i18nAria)); });
  const pick = $('#lang');
  pick.replaceChildren(...Object.keys(I18N).map((code) => el('option', {value: code, selected: code === S.lang}, I18N[code].lang_name)));
  renderFoot();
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
    if (!out.ok) { fail(`${T('cv_failed', {msg: out.error})} ${T('cv_hint')}`); say(''); return; }
    S.read = out.read;
    const keep = S.settings.marks;
    S.settings = {skills: [], ...out.settings, occupations: [], marks: keep || {}};
    if (S.feed && S.settings.countries.some((c) => !(S.feed.countries || {})[c])) {
      S.settings.countries = S.settings.countries.filter((c) => (S.feed.countries || {})[c]);
    }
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
async function run() {
  clearAlert();
  if (!S.feed || !S.feed.countries || !Object.keys(S.feed.countries).length) {
    show('results');
    fail(T('feed_none'));
    return;
  }
  const id = seq + 1;     // the id ask() is about to use: progress and partial results carry it
  S.runId = id;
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
    $('#h-results').focus();
  } catch (e) {
    S.scoring = false;
    $('#progress-box').hidden = true;
    renderResults();
    fail(T('error', {msg: e.message}));
  }
}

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
    if (q && !`${r.title} ${r.company}`.toLowerCase().includes(q)) return false;
    return true;
  });
  if (f.sort === 'new') rows.sort((a, b) => String(b.posted || b.verified).localeCompare(String(a.posted || a.verified)) || b.score - a.score);
  if (f.sort === 'pay') rows.sort((a, b) => ((payOf(b) || {}).high || (payOf(b) || {}).low || 0) - ((payOf(a) || {}).high || (payOf(a) || {}).low || 0) || b.score - a.score);
  return rows;
}

function renderFilters() {
  const f = S.filters;
  $('#f-level').value = f.level;
  $('#f-mode').value = f.mode;
  $('#f-sort').value = f.sort;
  $('#f-min-pay').value = f.minPay;
  $('#f-search').value = f.search;
  $('#f-pay').checked = f.pay;
  $('#f-saved').checked = f.saved;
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
  $('#results-count').replaceChildren(el('span', {class: 'sum-n', text: num(good + review)}), ' ',
    el('span', {text: T('sum_of', {total: num(S.rows.length)})}));
  $('#sum-chips').replaceChildren(...[
    el('li', {class: 'good', text: T('sum_good', {n: num(good)})}),
    el('li', {class: 'review', text: T('sum_review', {n: num(review)})}),
    S.feed && S.feed.generated ? el('li', {text: T('sum_feed', {date: day(S.feed.generated)})}) : null,
  ].filter(Boolean));
  if (partial) say(T('partial'));
  else if (!S.scoring) say('');
  $('#jobs').setAttribute('aria-busy', S.scoring ? 'true' : 'false');
  const rows = filtered();
  const shown = rows.slice(0, S.limit);
  $('#jobs').replaceChildren(...shown.map(card));
  $('#no-results').hidden = rows.length > 0 || S.scoring;
  $('#shown').textContent = rows.length ? T('shown', {shown: num(shown.length), total: num(rows.length)}) : '';
  const more = $('#more');
  more.hidden = rows.length <= S.limit;
  more.textContent = T('more', {n: num(Math.min(PAGE, rows.length - S.limit))});
  renderMarks();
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

function card(row) {
  const place = [row.location || (row.country ? country(row.country) : ''), row.remote === 'remote' ? T('remote') : row.remote === 'hybrid' ? T('hybrid') : '']
    .filter(Boolean).join(' · ');
  const facts = [payText(row), ageText(row), ...(row.flags || []).map((f) => T(`flag_${f}`)),
    S.tracks.length > 1 && S.tracks[row.track] ? T('occupation', {name: S.tracks[row.track].label}) : '',
    S.saved[row.id] ? T('saved_badge') : ''].filter(Boolean);
  const titleId = `t-${row.id}`;
  return el('li', {class: 'job'},
    el('article', {'aria-labelledby': titleId},
      el('p', {class: `score s-${row.verdict}`}, el('span', {class: 'n', text: String(row.score)}), el('span', {class: 'v', text: T(VERDICT[row.verdict])})),
      el('div', {class: 'body'},
        el('h2', {id: titleId}, el('button', {type: 'button', class: 'open', 'data-id': row.id, onclick: (e) => openDetail(row.id, e.currentTarget)}, row.title)),
        el('p', {class: 'meta'}, el('strong', {text: row.company}), place ? ` · ${place}` : ''),
        facts.length ? el('p', {class: 'facts'}, facts.map((f) => el('span', {text: f}))) : null)));
}

/* -------------------------------------------------------------- detail */
async function openDetail(id, opener) {
  S.opener = opener;
  const d = await ask('detail', {id});
  if (!d) return;
  const body = $('#d-body');
  body.replaceChildren(...detailView(id, d));
  const dialog = $('#detail');
  if (!dialog.open) dialog.showModal();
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
    ` · ${[p.location || (p.country ? country(p.country) : ''), p.remote === 'remote' ? T('remote') : p.remote === 'hybrid' ? T('hybrid') : ''].filter(Boolean).join(' · ')}`));
  const actions = el('div', {class: 'actions'});
  if (url) actions.append(el('a', {class: 'btn btn-coral', href: url, target: '_blank', rel: 'noopener noreferrer'}, T('detail_open'), el('span', {class: 'visually-hidden', text: ` ${T('detail_open_note')}`})));
  actions.append(el('button', {type: 'button', class: 'btn btn-light', 'aria-pressed': S.saved[id] ? 'true' : 'false',
    onclick: () => { toggleSaved(id, p); refreshDetail(id); }}, S.saved[id] ? T('unsave') : T('save')));
  actions.append(el('button', {type: 'button', class: 'btn btn-light', 'aria-pressed': mark === 'more' ? 'true' : 'false',
    onclick: () => { setMark(id, p, mark === 'more' ? '' : 'more'); refreshDetail(id); }}, T('more_like')));
  actions.append(el('button', {type: 'button', class: 'btn btn-light', 'aria-pressed': mark === 'less' ? 'true' : 'false',
    onclick: () => { setMark(id, p, mark === 'less' ? '' : 'less'); refreshDetail(id); }}, T('not_for_me')));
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
  if (p.source) facts.push(T('fact_source', {source: p.source}));
  out.push(el('ul', {class: 'facts-list'}, facts.map((f) => el('li', {text: f}))));
  out.push(el('h3', {text: T('description_h')}), el('div', {class: 'description', text: p.description || ''}));
  if (p.description_cut) out.push(el('p', {class: 'small', text: T('description_cut')}));
  return out;
}

async function refreshDetail(id) {
  const d = await ask('detail', {id});
  if (d) $('#d-body').replaceChildren(...detailView(id, d));
  renderResults();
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
  S.settings = {countries: [], remote: true, languages: [], years: 0, city: '', skills: [], occupations: [], marks: {}};
  S.choices = [];
  S.rows = [];
  S.saved = {};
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
    '#f-pay': ['pay', 'checked'], '#f-saved': ['saved', 'checked'],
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
  dialog.addEventListener('close', () => { if (S.opener && document.contains(S.opener)) S.opener.focus(); });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) closeDetail(); });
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
