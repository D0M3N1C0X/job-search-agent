/* Abroadway as an app of the phone, and Abroadway with no network.

   The copy of the app's own pages that opens without a network (sw.js) is asked for only once there is something of the
   person's to open, or the app is on the home screen; who only looks around downloads nothing more. It goes with
   "Forget everything" and with the choice to remember nothing.

   On an iPhone the app on the home screen has a storage of its own, empty at first, which Safari does not share
   (bugs.webkit.org/show_bug.cgi?id=181849): hence the copy to download before and to restore after. And Safari deletes
   what a site keeps after seven days of use without a visit, which the app on the home screen is spared
   (webkit.org/blog/10218): hence the word about it.

   JSA_PHONE.make(tools)  {sync(), render(), strip(), refuse(), check()} with app.js's own helpers */
(function () {
'use strict';

const WORKS = 'serviceWorker' in navigator && 'caches' in window;
const UA = navigator.userAgent;
const APPLE = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1);     // an iPad says it is a Mac
const SAFARI = APPLE && /Version\/[\d.]+.* Safari\//.test(UA);         // not another browser, nor the page inside another app
const ANDROID = /Android/.test(UA);
const installed = () => navigator.standalone === true || window.matchMedia('(display-mode: standalone)').matches;

// Chrome says when the app can be added, once and before the page is drawn; the button is ours.
let offer = null, changed = () => {};
window.addEventListener('beforeinstallprompt', (event) => { event.preventDefault(); offer = event; changed(); });
window.addEventListener('appinstalled', () => { offer = null; changed(true); });

function make({$, el, T, S, icon, say, kept, download, openApps, restore, returned}) {
  let on = null;                  // whether the copy is asked for; null, not looked at yet

  function sync() {
    const wanted = WORKS && S.remember && (kept() || installed());
    if (!WORKS || wanted === on) return;
    on = wanted;
    if (wanted) navigator.serviceWorker.register('sw.js', {scope: './'}).catch((e) => { on = null; console.warn('sw:', e.message); });
    else away().catch(() => {});
    if (wanted && installed() && navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  }
  async function away() {
    const reg = await navigator.serviceWorker.getRegistration('./');
    if (reg) await reg.unregister();
    for (const name of await caches.keys()) if (name.startsWith('abroadway-')) await caches.delete(name);
  }

  /* ----------------------------------------------- with no network */
  // Any answer of the site, even a refusal, is a network.
  async function check() {
    let there = true;
    try { await fetch('build.json', {cache: 'no-store'}); } catch { there = false; }
    set(!there);
    return there;
  }
  function set(gone) {
    if (S.away === gone) return;
    S.away = gone;
    strip();
    if (!gone) { say(T('away_back')); returned(); }
  }
  const lost = () => set(true);

  function strip() {
    $('#away').hidden = !S.away;
    if (!S.away) { $('#away-text').textContent = ''; return; }
    const own = ['apps', 'plan', 'prep'].includes(S.view);          // the screens that need nothing but the device
    $('#away').classList.toggle('short', own);
    $('#away-text').textContent = own ? T('away_own') : [T('away_text'), S.waiting ? T('away_waiting') : ''].filter(Boolean).join(' ');
    $('#away-apps').hidden = own || !kept();
  }

  // Asked for a search all the same: the line that says why not, in sight and with the way to try again.
  function refuse() {
    strip();
    say('');
    $('#away').scrollIntoView({block: 'nearest'});
    $('#away-again').focus();
  }

  /* ------------------------------------------------- on the phone */
  const step = (...parts) => el('li', {}, el('div', {}, ...parts));
  function steps() {
    if (!APPLE) return [];
    const [before, after] = T('phone_step_share', {icon: '|'}).split('|');
    const mine = kept();
    return [
      SAFARI ? null : step(T('phone_step_safari')),
      mine ? step(T('phone_step_copy'), el('button', {type: 'button', class: 'btn btn-light small-btn', onclick: download}, T('apps_export'))) : null,
      step(before, el('span', {class: 'share'}, icon('send')), after),
      step(T('phone_step_add')),
      mine ? step(T('phone_step_restore')) : null,
    ].filter(Boolean);
  }

  function render() {
    const way = !installed() && (offer || APPLE || ANDROID);
    $('#apps-phone').hidden = !way;
    $('#foot-phone').hidden = !way;
    $('#phone-first').hidden = !(APPLE && installed() && S.remember && !kept());
    if (!way) return;
    $('#phone-add').hidden = !offer;
    const list = offer ? [] : steps();
    $('#phone-steps').hidden = !list.length;
    $('#phone-steps').replaceChildren(...list);
    const note = SAFARI ? 'phone_safari' : !offer && ANDROID ? 'phone_android' : '';
    $('#phone-note').hidden = !note;
    $('#phone-note').textContent = note ? T(note) : '';
  }

  async function add() {
    if (!offer) return;
    const asked = offer;
    offer = null;                 // it can be used once: another comes if the answer was no
    asked.prompt();
    await asked.userChoice.catch(() => {});
    render();
  }

  changed = (done = false) => { render(); if (done) { sync(); say(T('phone_added')); } };
  window.addEventListener('offline', lost);
  window.addEventListener('online', check);
  $('#away-again').addEventListener('click', async () => { if (!await check()) say(T('away_still')); });
  $('#away-apps').addEventListener('click', openApps);
  $('#phone-add').addEventListener('click', add);
  $('#phone-restore').addEventListener('click', () => { openApps(); restore(); });
  $('#foot-phone').addEventListener('click', () => {
    if (S.view !== 'apps') openApps();
    $('#apps-phone').scrollIntoView({block: 'center'});
    $('#h-phone').focus({preventScroll: true});
  });

  return {sync, render, strip, refuse, check};
}

window.JSA_PHONE = {make};
})();
