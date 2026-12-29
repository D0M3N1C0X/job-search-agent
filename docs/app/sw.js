/* What keeps the app's own pages on the device, for who opens them with no network: the applications, a moving plan and
   the preparation of an interview need nothing else. phone.js asks for it only once there is something of the person's
   to open, or the app is on the home screen, and takes it away with "Forget everything".

   With a network every page and script comes from the network, always: nobody is left on an old version. The copy
   answers when the network does not, or is so slow that nothing has come in SLOW milliseconds; from then on that page is
   given the rest from the copy too, so that its parts are all of one version.

   Only the files named here are ever kept. The engine, the postings and whatever the person does pass by untouched, and
   nothing of theirs is written here: that is in the browser's local storage, where app.js keeps it. */
'use strict';

const BUILD = 'dev';            // tools/build_web.py writes here what these files are, so a change to one brings a new copy
const SLOW = 5000;
const SHELL = [
  'index.html', 'app.css', 'i18n.js', 'map.js', 'routes.js', 'plan.js', 'plan.json', 'money.js', 'interview.js', 'interview.json',
  'resume.js', 'ticket.js', 'phone.js', 'app.js', 'worker.js', 'app.webmanifest',
  '../fonts/archivo-latin.woff2', '../fonts/archivo-latin-ext.woff2', '../brand/mark.svg', '../brand/icon-192.png',
];
const NAME = `abroadway-${BUILD}`;
const here = (path) => new URL(path, self.registration.scope).href;
const kept = new Set();         // the pages that were opened from the copy

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(NAME)
    .then((cache) => cache.addAll(SHELL.map((path) => new Request(here(path), {cache: 'no-cache'}))))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((names) => Promise.all(names.filter((n) => n.startsWith('abroadway-') && n !== NAME).map((n) => caches.delete(n)))));
});

// The file of ours a request is for, without its ?v= or its #: '' for any other.
function ours(request) {
  if (request.method !== 'GET') return '';
  const url = new URL(request.url);
  const path = url.origin + url.pathname;
  if (path === here('./')) return here('index.html');
  return SHELL.some((name) => here(name) === path) ? path : '';
}

self.addEventListener('fetch', (event) => {
  const path = ours(event.request);
  if (path) event.respondWith(answer(event, path));
});

async function answer(event, path) {
  const copy = () => caches.open(NAME).then((cache) => cache.match(path));
  const page = event.request.mode === 'navigate' ? event.resultingClientId : event.clientId;
  if (event.request.mode !== 'navigate' && kept.has(page)) {
    const same = await copy();
    if (same) return same;
  }
  const network = fetch(event.request);
  const late = event.request.mode === 'navigate' ? new Promise((resolve) => { setTimeout(resolve, SLOW, null); }) : new Promise(() => {});
  const first = await Promise.race([network.catch(() => null), late]);
  if (first && first.ok) return first;
  const same = await copy();
  if (!same) return first || network;       // nothing kept: what the network says, an error included
  if (event.request.mode === 'navigate') kept.add(page);
  return same;
}
