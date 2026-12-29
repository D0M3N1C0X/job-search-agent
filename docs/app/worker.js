/* The engine's thread. It runs the project's own Python (jsa/web.py) in Pyodide, so the page stays
   responsive while thousands of postings are scored.

   Everything it fetches comes from this site, with GET and nothing else: before anything is loaded,
   fetch, XMLHttpRequest, WebSocket and EventSource are replaced by versions that refuse any other
   address or method. The CV arrives from the page as bytes, is read in memory and is never sent
   anywhere: tests/web/e2e.mjs drives a real browser through the app and checks every request. */

const BASE = new URL('./', self.location.href);
const ORIGIN = BASE.origin;

function allowed(url, method) {
  const u = new URL(url, BASE);
  return u.origin === ORIGIN && u.pathname.startsWith(BASE.pathname) && method === 'GET';
}

const realFetch = self.fetch.bind(self);
self.fetch = (input, init = {}) => {
  const url = typeof input === 'string' || input instanceof URL ? String(input) : input.url;
  const method = String(init.method || (input instanceof Request ? input.method : 'GET')).toUpperCase();
  if (!allowed(url, method) || init.body != null) {
    return Promise.reject(new TypeError(`blocked by the app: ${method} ${url}`));
  }
  return patient(new URL(url, BASE), {method: 'GET', credentials: 'same-origin', redirect: 'error',
    cache: init.cache || 'default'});
};
// A search asks for some 150 files: a line that drops or a host that is busy (429, 5xx) is asked again, twice,
// a little later each time. What is not there (404) is not.
async function patient(url, options) {
  for (const wait of [400, 1600]) {
    const response = await realFetch(url, options).catch(() => null);
    if (response && response.status !== 429 && response.status < 500) return response;
    await new Promise((resolve) => { setTimeout(resolve, wait * (1 + Math.random())); });
  }
  return realFetch(url, options);
}
if (self.XMLHttpRequest) {
  const open = self.XMLHttpRequest.prototype.open;
  self.XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    if (!allowed(url, String(method).toUpperCase())) throw new TypeError(`blocked by the app: ${method} ${url}`);
    return open.call(this, method, url, ...rest);
  };
  const send = self.XMLHttpRequest.prototype.send;
  self.XMLHttpRequest.prototype.send = function (body) {
    if (body != null) throw new TypeError('blocked by the app: a request with a body');
    return send.call(this);
  };
}
for (const name of ['WebSocket', 'EventSource', 'WebTransport']) {
  if (name in self) {
    self[name] = function () { throw new TypeError(`blocked by the app: ${name}`); };
  }
}

let py = null;         // Pyodide
let call = null;       // the Python dispatcher: call(method, json) -> json
let build = {};
let named = false;        // whether the names of the jobs were read, for a search or to understand what was typed
let lists = {};           // the countries' lists of postings, by name: what the feed's index says of each
const coming = new Map();   // where a file goes -> its download, begun or done

// Whose search a question is about: the person's, or the one of who leaves with them (Engine.other).
const search = (other) => (other ? (method, args = [], data = null) => call('other', [method, args], data) : call);

const post = (msg) => self.postMessage(msg);
const status = (stage, extra = {}) => post({type: 'status', stage, ...extra});

async function bytes(path) {
  const response = await self.fetch(new URL(path, BASE), {cache: 'no-cache'});
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
}

const v = (path) => `${path}?v=${encodeURIComponent(build.id || '')}`;

// A file of the site, written where the engine reads it. Each comes once, however often it is asked for: a search joins
// the downloads that the review began. One that failed is asked for again the next time.
function bring(path, to) {
  if (!coming.has(to)) {
    const download = bytes(v(path)).then((data) => { py.FS.writeFile(to, data); });
    coming.set(to, download);
    download.catch(() => coming.delete(to));
  }
  return coming.get(to);
}

async function start() {
  status('loading');
  build = await (await self.fetch(new URL('build.json', BASE), {cache: 'no-store'})).json();
  const names = Promise.all(['index.json', 'core.json.gz'].map(async (name) => [name, await bytes(v(`esco/${name}`))]));
  names.catch(() => {});       // said below, where it is awaited
  const [{loadPyodide}, engineZip] = await Promise.all([
    import(new URL(v('pyodide/pyodide.mjs'), BASE).href),
    bytes(v('engine.zip')),
  ]);
  py = await loadPyodide({indexURL: new URL('pyodide/', BASE).href, packages: [], fullStdLib: false});
  py.unpackArchive(engineZip, 'zip', {extractDir: '/engine'});
  py.FS.mkdirTree('/esco');
  py.FS.mkdirTree('/feed/texts');
  for (const [name, data] of await names) py.FS.writeFile(`/esco/${name}`, data);
  const feedIndex = await feedIndexOrNull();
  lists = (feedIndex && feedIndex.countries) || {};
  // Python looks for forgotten objects each time some hundreds are made. Here a hundred thousand postings and names are
  // made and all are kept: looking less often builds the index of the names in two thirds of the time.
  py.runPython(`
import gc
import sys
gc.set_threshold(100_000, 20, 100)
sys.path.insert(0, "/engine")
from jsa.web import Engine, dispatch
engine = Engine("/esco", "/feed")
`);
  const dispatch = py.globals.get('dispatch');
  const engine = py.globals.get('engine');
  call = (method, args = [], data = null) => {
    // No fourth argument at all without a file: Pyodide hands a JavaScript null to Python as JsNull, not None.
    const out = data ? dispatch(engine, method, JSON.stringify(args), data) : dispatch(engine, method, JSON.stringify(args));
    return JSON.parse(out);
  };
  status('ready', {build, feed: feedIndex});
}

async function feedIndexOrNull() {
  try {
    const response = await self.fetch(new URL(v('feed/index.json'), BASE), {cache: 'no-cache'});
    if (!response.ok) return null;
    const index = await response.json();
    py.FS.writeFile('/feed/index.json', new TextEncoder().encode(JSON.stringify(index)));
    return index;
  } catch {
    return null;
  }
}

// The names of the jobs in the languages of the search. To read what the person wrote, only theirs: "cashier" is a
// cashier, and in another language the one of a casino.
async function ensureEsco(settings, more = [], reading = false) {
  const langs = call('languages_for', [settings, more, reading]);
  await Promise.all(langs.map((lang) => bring(`esco/labels-${lang}.json.gz`, `/esco/labels-${lang}.json.gz`)));
  named = true;
  return call('load_esco', [langs]);
}

// Before any search, what kind of job an application is takes the names in its country's languages. A search that starts
// meanwhile brings its own, which stay.
async function namesFor(settings, country) {
  if (named) return;
  const langs = call('languages_for', [{...settings, countries: country ? [country] : []}]);
  try {
    await Promise.all(langs.map((lang) => bring(`esco/labels-${lang}.json.gz`, `/esco/labels-${lang}.json.gz`)));
  } catch {
    return;                                       // the questions every interview asks need none
  }
  if (!named) call('load_esco', [langs]);
}

const ensureReading = (settings, more = []) => ensureEsco(settings, more, true);

// A job typed in a language that is not loaded, "Infermiere" on the English page: Italian is tried first, then the
// languages most people here write in, then those of the countries searched, which the search will load anyway. Only
// for a word that names no job in the ones at hand.
const WIDER = [['it'], ['it', 'de', 'fr', 'es', 'pt', 'ro', 'pl', 'nl'], null];
async function inOtherLanguages(settings, look) {
  let found = look();
  for (const more of WIDER) {
    if (found.length) break;
    try {
      await (more ? ensureReading(settings, more) : ensureEsco(settings));
    } catch {
      break;                                      // no connection for the other names: what is loaded has answered
    }
    found = look();
  }
  return found;
}

async function ensureFeed(shards, files) {
  const failed = [];
  await Promise.all(shards.map((shard) =>
    bring(`feed/${files[shard].file}`, `/feed/jobs-${shard}.json.gz`).catch(() => { failed.push(shard); })));
  return failed;
}

// The texts the boards' lists leave out, forty to a file: only the files that hold a likely job's are fetched.
// Says which could not be: those jobs are read by their title and place alone.
async function readTexts(ids = null, on = call) {
  return fetchTexts(on('texts_wanted', [ids]), on);
}

async function fetchTexts(wanted, on = call) {
  const failed = [];
  await Promise.all(wanted.map((n) =>
    bring(`feed/texts/${n}.json.gz`, `/feed/texts/${n}.json.gz`).catch(() => { failed.push(n); })));
  const here = wanted.filter((n) => !failed.includes(n));
  return failed.concat(here.length ? on('load_texts', [here]).missing : []);
}

// One search over the postings read: the person's own, or the one of who leaves with them. The likeliest jobs come
// first, those whose title names the occupation, and the page is told as it goes.
class Reader {
  constructor(id, other = false) {
    Object.assign(this, {id, other, on: search(other), unread: [], step: {done: false, named: false}, shownAt: 0});
  }
  // Until the jobs named are read, or all of them. The first results are shown at once, then again every few seconds.
  async read(until) {
    while (!this.step.done && !(until === 'named' && this.step.named)) {
      this.step = this.on('score', [200]);
      post({type: 'progress', id: this.id, other: this.other, stage: 'score', read: this.step.read, near: this.step.near});
      if (!this.step.done && (this.shownAt === 0 || performance.now() - this.shownAt > 4000)) this.show();
      await new Promise((resolve) => setTimeout(resolve, 0));   // lets a newer command in
    }
  }
  show() {
    this.shownAt = performance.now();
    post({type: 'partial', id: this.id, other: this.other, rows: this.on('results'), scored: this.step.scored, total: this.step.total});
  }
  async texts() { this.unread.push(...await readTexts(null, this.on)); }
  // The texts of the jobs next to the ones named, while the person already reads the list.
  async textsNear() {
    if (!this.step.done) this.unread.push(...await fetchTexts(this.on('texts_near'), this.on));
  }
  result(tracks) { return {rows: this.on('results'), tracks, unread: this.unread.length, total: this.step.total}; }
}

// The files a search of these countries reads, on their way while the job is still being looked up. Nobody waits for
// them here: the search joins each download, and says which one failed.
function ahead(settings, feed) {
  const files = (feed && feed.countries) || {};
  for (const lang of call('languages_for', [settings])) bring(`esco/labels-${lang}.json.gz`, `/esco/labels-${lang}.json.gz`).catch(() => {});
  ensureFeed(call('shards', [Object.keys(files), settings]), files);
}

const commands = {
  async readCv({name, data, settings}) {
    const read = call('read_cv', [name], data);
    if (!read.ok) return read;
    const merged = {...read.settings, ui: settings.ui};
    await ensureReading(merged);
    return {...read, suggestions: call('suggestions')};
  },
  // `names`: the occupations the feed has already read in the title, when it is a posting's.
  async fromTitle({title, names, settings, feed}) {
    if (feed) ahead(settings, feed);
    const read = call('from_title', [title]);
    await ensureReading(settings);
    const known = names ? call('occupations_of', [names]) : [];
    if (known.length) return {ok: true, skills: read.skills, suggestions: known, exact: !names.startsWith('?'), close: []};
    const close = call('find', [title]);
    const suggestions = await inOtherLanguages(settings, () => call('suggestions'));
    // The title is an occupation's own name, in a language at hand: there is nothing to ask before searching.
    const exact = call('find', [title]).some((f) => f.exact);
    return {ok: true, skills: read.skills, suggestions, exact, close: suggestions.length ? [] : close};
  },
  async find({title, settings}) {
    await ensureReading(settings);
    const close = call('find', [title]);
    const named = await inOtherLanguages(settings, () => call('find', [title]).filter((f) => f.exact));
    return named.length ? named : close;
  },
  // What the search will need, while the person checks what the CV said: the names of the jobs in the languages of the
  // countries, then the countries' lists, each read as it comes, so that whatever is asked meanwhile waits for one.
  async prepare({settings, feed}) {
    await ensureEsco(settings);
    const shards = call('shards', [Object.keys((feed && feed.countries) || {}), settings]);
    const failed = await Promise.all(shards.map(async (shard) => {
      const missing = await ensureFeed([shard], feed.countries);
      return missing.length || !call('read_shard', [shard]);
    }));
    return {files: shards.length, missing: failed.filter(Boolean).length};
  },
  // `other`: the settings of who leaves with the person, searched over the same postings. The jobs named are read for
  // both before the rest of either, so that the towns with work for both show as early as they can.
  async run({settings, feed, ids, other}, id) {
    await ensureEsco(settings, other ? other.languages.map((l) => l.code) : []);
    const configured = call('configure', [settings]);
    if (!configured.ok) return {ok: false, error: 'no occupation'};
    const available = Object.keys((feed && feed.countries) || {});
    const shards = call('shards', [available]);
    post({type: 'progress', id, stage: 'feed', shards});
    const failed = await ensureFeed(shards, feed.countries);
    const loaded = call('load_feed', [shards.filter((s) => !failed.includes(s))]);
    const me = new Reader(id);
    await me.texts();
    const started = performance.now();
    await me.read('named');
    const them = other ? new Reader(id, true) : null;
    const theirs = them && them.on('configure', [other]);
    if (them) {
      bring('towns.json.gz', '/engine/jsa/data/towns.json.gz').catch(() => {});     // asked for again by `together`
      me.show();
      await them.texts();
      await them.read('named');
      them.show();
    }
    for (const reader of [me, them].filter(Boolean)) {
      await reader.textsNear();
      await reader.read('done');
      if (them && reader === me) me.show();
    }
    return {ok: true, ...me.result(configured.tracks), other: them && them.result(theirs.tracks), here: call('holds', [ids]),
      missing: failed.concat(loaded.missing), seconds: Math.round((performance.now() - started) / 100) / 10};
  },
  // Which job they do, from what was typed. Their engine reads it: the person's own CV stays where it is.
  async otherTitle({title, settings}) {
    const on = search(true);
    await ensureReading(settings);
    const {skills} = on('from_title', [title]);
    const suggestions = await inOtherLanguages(settings, () => on('suggestions'));
    return {skills, suggestions, close: suggestions.length ? [] : on('find', [title])};
  },
  // The countries and the towns with work for both.
  async together({mine, theirs}) {
    await bring('towns.json.gz', '/engine/jsa/data/towns.json.gz');
    return call('together', [mine, theirs]);
  },
  // The jobs the search set aside, scored in full for whoever asks to see them all.
  async rest({other}, id) {
    const on = search(other);
    let step = {done: false};
    while (!step.done) {
      step = on('score_low', [400]);
      post({type: 'progress', id, other, stage: 'rest', read: step.scored, near: step.total});
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    return {rows: on('results', [true])};
  },
  // What would open more jobs, counted over the list just made, in steps: the person is already reading it.
  async gaps({other}) {
    const on = search(other);
    let step = {done: false};
    while (!step.done) {
      step = on('gaps', [150]);
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    return step;
  },
  async detail({id, other}) {
    const on = search(other);
    await readTexts([id], on);
    return on('detail', [id]);
  },
  async compare({ids, other}) {
    const on = search(other);
    await readTexts(ids, on);
    return on('compare', [ids]);
  },
  async letter({id, settings, language, other}) {
    const on = search(other);
    await readTexts([id], on);
    return on('letter', [id, settings, language]);
  },
  async resume({id, settings, language, other}) {
    const on = search(other);
    await readTexts([id], on);
    return on('resume', [id, settings, language]);
  },
  async resumeFile({resume}) { return call('resume_file', [resume]); },
  // `job` is what the device keeps of an application: its posting may be gone, or in a list that no search has read yet.
  async interview({id, settings, job, other}) {
    const on = search(other);
    await namesFor(settings, job && job.country);
    let held = on('hold', [id]);
    for (const shard of [job && job.country, 'remote']) {
      if (!held && Object.hasOwn(lists, shard) && !(await ensureFeed([shard], lists)).length) held = on('hold', [id, shard]);
    }
    await readTexts([id], on);
    return on('interview', [id, settings, job]);
  },
  // A CV read for its lines alone: what it says goes into the letter, or the CV for this posting (`what`), and the search
  // it would suggest is left out.
  async letterCv({name, data, id, settings, language, other, what = 'letter'}) {
    const on = search(other);
    const read = on('read_cv', [name], data);
    await readTexts([id], on);
    return read.ok ? {ok: true, letter: on(what, [id, settings, language])} : {ok: false, reason: read.reason};
  },
  // Lines the browser has translated come back as the sentences they make.
  async letterLine({line, title, company, language}) { return call('letter_line', [line, title, company, language]); },
  async letterOpening({title, language}) { return call('letter_opening', [title, language]); },
  async letterFile({letter}) { return call('letter_file', [letter]); },
  async exportTracks() { return call('export'); },
  async forget() { call('forget_cv'); return true; },
};

const ready = start().catch((e) => {
  status('failed', {error: reason(e)});
  throw e;
});
ready.catch(() => {});            // said above, also when nobody has asked for anything yet

// What went wrong, in a line: of Python's own account of an error the last one says it, and the rest is for the console.
function reason(e) {
  const said = String(e && e.message || e).trim();
  if (said.includes('\n')) console.warn(said);
  return said.split('\n').pop();
}

self.onmessage = async (event) => {
  const {id, cmd, args} = event.data;
  try {
    await ready;
  } catch {
    return;                       // said by start(): the page tells whoever is waiting
  }
  try {
    const result = await commands[cmd](args || {}, id);
    post({type: 'result', id, ok: true, result});
  } catch (e) {
    post({type: 'result', id, ok: false, error: reason(e)});
  }
};
