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
const coming = new Map();   // where a file goes -> its download, begun or done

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
  return call('load_esco', [langs]);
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
async function readTexts(ids = null) {
  return fetchTexts(call('texts_wanted', [ids]));
}

async function fetchTexts(wanted) {
  const failed = [];
  await Promise.all(wanted.map((n) =>
    bring(`feed/texts/${n}.json.gz`, `/feed/texts/${n}.json.gz`).catch(() => { failed.push(n); })));
  const here = wanted.filter((n) => !failed.includes(n));
  return failed.concat(here.length ? call('load_texts', [here]).missing : []);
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
  async run({settings, feed, ids}, id) {
    await ensureEsco(settings);
    const configured = call('configure', [settings]);
    if (!configured.ok) return {ok: false, error: 'no occupation'};
    const available = Object.keys((feed && feed.countries) || {});
    const shards = call('shards', [available]);
    post({type: 'progress', id, stage: 'feed', shards});
    const failed = await ensureFeed(shards, feed.countries);
    const loaded = call('load_feed', [shards.filter((s) => !failed.includes(s))]);
    const unread = await readTexts();
    let step = {done: false, scored: 0, total: loaded.postings};
    let shownAt = 0;
    let near = false;
    const started = performance.now();
    while (!step.done) {
      step = call('score', [200]);
      post({type: 'progress', id, stage: 'score', read: step.read, near: step.near});
      // The likeliest jobs come first, so the first results are shown at once, then again every few seconds.
      if (!step.done && (shownAt === 0 || performance.now() - shownAt > 4000)) {
        shownAt = performance.now();
        post({type: 'partial', id, rows: call('results'), scored: step.scored, total: step.total});
      }
      // Then the texts of the jobs next to these, while the person already reads the list.
      if (step.named && !step.done && !near) {
        near = true;
        unread.push(...await fetchTexts(call('texts_near')));
      }
      await new Promise((resolve) => setTimeout(resolve, 0));   // lets a newer command in
    }
    return {ok: true, rows: call('results'), here: call('holds', [ids]), tracks: configured.tracks,
      missing: failed.concat(loaded.missing), unread: unread.length, total: step.total,
      seconds: Math.round((performance.now() - started) / 100) / 10};
  },
  // The jobs the search set aside, scored in full for whoever asks to see them all.
  async rest(_, id) {
    let step = {done: false};
    while (!step.done) {
      step = call('score_low', [400]);
      post({type: 'progress', id, stage: 'rest', read: step.scored, near: step.total});
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    return {rows: call('results', [true])};
  },
  // What would open more jobs, counted over the list just made, in steps: the person is already reading it.
  async gaps() {
    let step = {done: false};
    while (!step.done) {
      step = call('gaps', [150]);
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    return step;
  },
  async detail({id}) {
    await readTexts([id]);
    return call('detail', [id]);
  },
  async compare({ids}) {
    await readTexts(ids);
    return call('compare', [ids]);
  },
  async letter({id, settings, language}) {
    await readTexts([id]);
    return call('letter', [id, settings, language]);
  },
  // A CV read for its lines alone: what it says goes into the letter, and the search it would suggest is left out.
  async letterCv({name, data, id, settings, language}) {
    const read = call('read_cv', [name], data);
    await readTexts([id]);
    return read.ok ? {ok: true, letter: call('letter', [id, settings, language])} : {ok: false, reason: read.reason};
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
    const result = await commands[cmd](args || {}, id);
    post({type: 'result', id, ok: true, result});
  } catch (e) {
    post({type: 'result', id, ok: false, error: reason(e)});
  }
};
