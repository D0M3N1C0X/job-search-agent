// Where it pays to go: one job, every country. The figures come from one file of the night's feed
// (tools/build_where.py); what is typed here is looked up in it and goes nowhere.
'use strict';

const W = JSON.parse(document.getElementById('words').textContent);
const $ = (id) => document.getElementById(id);
const IT = W.lang === 'it';
const locale = IT ? 'it-IT' : 'en-GB';
const regionNames = new Intl.DisplayNames(locale, {type: 'region'});
const languageNames = new Intl.DisplayNames(locale, {type: 'language'});
const place = (code) => regionNames.of(code);
// Italian writes 2.400 as it writes 21.418: the browser's default leaves four-digit numbers ungrouped there.
const number = new Intl.NumberFormat(locale, {useGrouping: IT ? 'always' : true});
const money = new Intl.NumberFormat(locale, {style: 'currency', currency: 'EUR', maximumFractionDigits: 0, useGrouping: IT ? 'always' : true});
const signed = (n) => `${n > 0 ? '+' : n < 0 ? '−' : '±'}${Math.abs(n)}%`;
const fill = (text, vars) => text.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '');
const count = (forms, n) => fill(forms[n === 1 ? 0 : 1], {n: number.format(n)});
const plain = (text) => text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const still = matchMedia('(prefers-reduced-motion: reduce)');
const phone = matchMedia('(max-width: 720px)');

const SHOWN = 8;
const S = {data: null, job: null, order: 'points', open: '', shape: '', all: false, found: [], at: -1, turn: 0};

function el(tag, attrs = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'text') node.textContent = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (v !== null && v !== false) node.setAttribute(k, v === true ? '' : v);
  }
  node.append(...kids.filter(Boolean));
  return node;
}

/* ---------------------------------------------------------------- flaps */
const ABC = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';

function flaps(text, width = 0, right = false, cls = '') {
  const word = right ? text.toUpperCase().padStart(width) : text.toUpperCase().padEnd(width);
  return el('span', {class: `fl ${cls}`, 'aria-hidden': 'true'},
    ...[...word].map((ch) => (ch === ' ' ? el('i', {class: 'sp'}) : el('i', {'data-c': ch, text: ch}))));
}

// The one moment of motion: a new job turns the board, and every flap lands on its own.
function turn(root) {
  if (still.matches) return;
  const id = S.turn += 1;
  const moving = [...root.querySelectorAll('i[data-c]')].map((node, k) => ({node, left: 3 + (k % 9)}));
  const tick = () => {
    for (const m of moving) {
      if (m.left < 0) continue;
      m.left -= 1;
      m.node.textContent = m.left < 0 || id !== S.turn ? m.node.dataset.c : ABC[(Math.random() * ABC.length) | 0];
    }
    if (id === S.turn && moving.some((m) => m.left >= 0)) setTimeout(tick, 55);
  };
  tick();
}

/* ------------------------------------------------------- what a job says */
const mine = (job) => job[W.lang];
const goTo = (job, code) => fill(W.go[code] || W.go[''], {job: mine(job)[1]});
const pay = (job, code) => ((S.data.countries[code] || {}).groups || {})[job.group] || null;
const abroad = (job) => Object.entries(job.in).reduce((sum, [c, cell]) => sum + (c === 'IT' ? 0 : cell.n), 0);
const free = (code) => S.data.free.includes(code);

function rowsOf(job) {
  const ranked = Object.entries(job.in).filter(([, cell]) => 'p' in cell)
    .map(([code, cell]) => ({code, n: cell.n, points: cell.p, read: cell.r ?? null, stated: cell.m || null, pay: pay(job, code)}));
  if (ranked.length) return ranked;
  // Too few postings to rank anything: what is known everywhere is the pay.
  return Object.keys(S.data.countries).filter((c) => c !== 'IT' && free(c) && pay(job, c))
    .map((code) => ({code, n: (job.in[code] || {n: 0}).n, points: null, read: (job.in[code] || {}).r ?? null, stated: null, pay: pay(job, code)}))
    .sort((a, b) => b.pay.vs - a.pay.vs).slice(0, 8);
}

const ORDERS = {
  // As the winner is chosen: first where the pay is worth at least Italy's, then by points.
  points: (a, b) => (b.pay.vs >= 0) - (a.pay.vs >= 0) || b.points - a.points || b.n - a.n,
  pay: (a, b) => b.pay.vs - a.pay.vs || b.n - a.n,
  offers: (a, b) => b.n - a.n || b.pay.vs - a.pay.vs,
  read: (a, b) => (b.read ?? -1) - (a.read ?? -1) || b.n - a.n,
};

// Italian puts the article before a language: "serve il tedesco", "lo spagnolo", "l'olandese".
const article = (name) => (!IT ? name : /^[aeiou]/.test(name) ? `l’${name}` : /^(s[^aeiou]|z|gn)/.test(name) ? `lo ${name}` : `il ${name}`);
const listOf = (code) => (W.languages[code] || []).map((l) => article(languageNames.of(l))).join(W.or);
// What follows the # stays in the browser: no server learns which job, or which country, somebody looks at.
const toApp = (words, code) => `../app/?lang=${W.lang}#${new URLSearchParams({job: words, ...(code ? {to: code} : {})})}`;
const appLink = (job, code) => toApp(job.search[W.lang] || mine(job)[1], code);
// The job in that country has a page of its own on most nights, in Italian (tools/jobs_page.py): it opens at once. The app has the rest.
const openings = (job, code) => (IT && job.in[code]?.page
  ? {href: `../lavoro/${job.it[0]}/${S.data.pages[code]}/`, text: W.see} : {href: appLink(job, code), text: W.search});
const fullDate = () => new Intl.DateTimeFormat(locale, {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'}).format(new Date(`${S.data.generated.slice(0, 10)}T00:00:00Z`));
const dated = () => fill(W.date, {date: fullDate()});

/* --------------------------------------------------------------- the page */
function answer(job) {
  const box = $('answer');
  const best = job.best;
  if (!best) {
    const some = Object.values(job.in).some((c) => 'p' in c);
    const n = abroad(job);
    $('say').textContent = fill(some ? W.none_h : W.few_h, {job: mine(job)[1]});
    box.replaceChildren(
      el('p', {class: 'w-lead', text: some ? W.none_p : n ? fill(W.few_p, {n: count(W.offers, n)}) : W.few_none}),
      el('div', {class: 'ctas'}, el('a', {class: 'btn btn-accent', href: appLink(job), text: W.unknown_link})),
      ...warning(job));
    return;
  }
  const cell = job.in[best];
  $('say').replaceChildren(`${goTo(job, best)} `, el('span', {class: 'sr', text: place(best)}));
  const word = flaps(place(best), 0, false, 'w-word');
  word.style.setProperty('--n', place(best).length);
  const need = listOf(best);
  // English and Italian are read already: naming a language makes sense where another one is spoken.
  const other = cell.r === undefined || cell.r >= 90 || best === 'IE' || best === 'MT' ? '' : ` ${fill(cell.r ? W.need : W.need_all, {langs: need})}`;
  const figure = (value, text) => el('div', {}, el('dt', {text}), el('dd', {text: value}));
  box.replaceChildren(word,
    el('dl', {class: 'w-figs'},
      figure(signed(pay(job, best).vs), W.fig_pay),
      figure(number.format(cell.n), W.fig_offers[cell.n === 1 ? 0 : 1]),
      cell.r === undefined ? figure('–', `${W.fig_unknown}`) : figure(`${cell.r}%`, `${W.fig_read}.${other}`)),
    el('div', {class: 'ctas'},
      el('a', {class: 'btn btn-accent', ...openings(job, best)}),
      el('button', {type: 'button', class: 'btn btn-ghost', text: W.share, onclick: openShare})),
    ...warning(job));
}

const warning = (job) => (job.regulated ? [el('p', {class: 'w-warn'}, `${W.regulated} `, el('a', {href: W.register, text: W.regulated_link}), '.')] : []);

function details(job, row) {
  const p = row.pay;
  const vars = {country: place(row.code), net: money.format(p.net), worth: money.format(p.worth), home: money.format(pay(job, 'IT').net)};
  const text = fill(W.net_in[row.code] ? W.net.replace(/^In \{country\}/, W.net_in[row.code]) : W.net, vars);
  const guide = W.guides[row.code];
  return el('div', {class: 'w-more', id: `more-${row.code}`},
    el('p', {text}),
    W.extra[row.code] && el('p', {text: W.extra[row.code]}),
    row.stated && el('p', {text: fill(W.stated, {n: row.stated[0], pay: money.format(row.stated[1])})}),
    el('p', {class: 'small', text: `${fill(W.group, {group: W.groups[S.data.stand_in[job.group] || job.group], year: S.data.year})}${S.data.stand_in[job.group] ? ` ${W.stand_in}` : ''}`}),
    el('div', {class: 'cp-ctas'},
      el('a', {class: 'btn btn-ghost btn-s', ...openings(job, row.code)}),
      guide && el('a', {href: `../paesi/${guide}.html`, text: W.guide})));
}

function row(job, r, width, first) {
  const name = place(r.code);
  const read = r.read === null ? '' : `, ${fill(W.row_read, {r: r.read})}`;
  const offers = r.n ? count(W.offers, r.n) : W.no_offers;
  const label = fill(W.row, {country: name, pay: signed(r.pay.vs), offers: offers + read, points: r.points === null ? W.row_unranked : fill(W.row_points, {p: r.points})});
  const open = S.open === r.code;
  const bar = el('i');
  bar.style.width = `${r.points || 0}%`;
  return el('li', {},
    el('button', {type: 'button', class: `w-row${first ? ' first' : ''}`, 'aria-expanded': String(open), 'aria-controls': `more-${r.code}`,
      'data-code': r.code, onclick: () => { S.open = open ? '' : r.code; rows(job); $('rows').querySelector(`[data-code="${r.code}"]`).focus(); }},
    el('span', {class: 'sr', text: label}), el('span', {class: 'lamp'}), flaps(name, width.name),
    flaps(signed(r.pay.vs), width.pay, true, `num${r.pay.vs < 0 ? ' neg' : ''}`),
    flaps(number.format(r.n), width.n, true, 'num c-n'),
    el('span', {class: 't num', 'aria-hidden': 'true', text: r.read === null ? '–' : `${r.read}%`}),
    el('span', {class: 'w-meter', 'aria-hidden': 'true'}, el('span', {}, bar), el('b', {text: r.points ?? '–'})),
    el('span', {class: 'w-sub', 'aria-hidden': 'true', text: offers + read})),
    open && details(job, r));
}

function rows(job) {
  const list = rowsOf(job);
  const ranked = list.some((r) => r.points !== null);
  if (ranked) list.sort(ORDERS[S.order]);
  $('order').hidden = !ranked || list.length < 2;
  $('cols').hidden = false;
  for (const b of $('order').querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.order === S.order));
  const home = (job.in.IT || {n: 0}).n;
  const most = (values) => Math.max(...values.map((v) => v.length));
  const width = {name: most([...list.map((r) => place(r.code)), place('IT')]), pay: most([...list.map((r) => signed(r.pay.vs)), '±0%']),
    n: most([...list.map((r) => number.format(r.n)), number.format(home)])};
  // Eight fill a screen; the rest, up to thirty, are a tap away.
  const shown = S.all || list.length <= SHOWN + 2 ? list : list.slice(0, SHOWN);
  $('rows').replaceChildren(...shown.map((r) => row(job, r, width, r.code === job.best)),
    ...(shown.length < list.length ? [el('li', {}, el('button', {type: 'button', class: 'w-all', text: fill(W.all, {n: list.length}), onclick: () => {
      S.all = true;
      rows(job);
      $('rows').querySelectorAll('button.w-row')[SHOWN].focus();
    }}))] : []),
    el('li', {}, el('div', {class: 'w-row w-base'},
      el('span', {class: 'sr', text: `${W.italy}: ${home ? count(W.offers, home) : W.no_offers}`}), el('span'), flaps(place('IT'), width.name),
      flaps('±0%', width.pay, true, 'num'), flaps(number.format(home), width.n, true, 'num c-n'), el('span'), el('span'),
      el('span', {class: 'w-sub', 'aria-hidden': 'true', text: home ? count(W.offers, home) : W.no_offers}))));
  rest(job, ranked);
}

// The countries that are not on the board, and why.
function rest(job, ranked) {
  const others = Object.entries(job.in).filter(([c, cell]) => c !== 'IT' && !('p' in cell)).sort((a, b) => b[1].n - a[1].n);
  const line = (label, list) => (list.length ? el('p', {}, el('b', {text: `${label}: `}), `${list.map(([c, cell]) => `${place(c)} ${number.format(cell.n)}`).join(', ')}.`) : null);
  const kids = [ranked && line(W.under, others.filter(([c]) => free(c))), line(W.permit, others.filter(([c]) => !free(c)))].filter(Boolean);
  $('rest').hidden = !kids.length;
  $('rest').replaceChildren(...kids);
}

function address(job) {
  const url = new URL(location.href);
  url.search = '';
  url.hash = mine(job)[0];
  return url.href;
}

function choose(job, {typed = true} = {}) {
  S.job = job;
  S.open = '';
  S.order = 'points';
  S.all = false;
  message('');
  $('board').hidden = false;
  answer(job);
  rows(job);
  turn($('board'));
  if (typed) {
    $('job').value = mine(job)[1];
    history.replaceState(null, '', address(job));
  }
  document.title = `${job.best ? `${goTo(job, job.best)} ${place(job.best)}` : mine(job)[1]}: ${W.name}`;
  $('other').href = `${W.other}#${job[IT ? 'en' : 'it'][0]}`;
  for (const b of $('try').querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.job === job.it[0]));
}

function message(text, link) {
  $('msg').hidden = !text;
  $('msg').replaceChildren(text, ...(link ? [' ', link] : []));
}

/* ------------------------------------------------------------- the search */
// Every word typed starts a word of the job's name, in either language, or of another name for it.
function find(text) {
  const asked = plain(text).split(' ').filter(Boolean);
  if (!asked.length) return [];
  const whole = asked.join(' ');
  const scored = [];
  for (const job of S.data.jobs) {
    let best = 0;
    [mine(job)[1], job[IT ? 'en' : 'it'][1], ...job.also].forEach((name, i) => {
      const said = plain(name);
      const words = said.split(' ');
      if (said === whole) best = Math.max(best, 100 - Math.min(i, 9));
      else if (asked.every((a) => words.some((w) => w.startsWith(a)))) best = Math.max(best, (said.startsWith(whole) ? 60 : 40) - Math.min(i, 9));
    });
    if (best) scored.push([best, abroad(job), job]);
  }
  return scored.sort((a, b) => b[0] - a[0] || b[1] - a[1]).slice(0, 8).map((s) => s[2]);
}

function suggest(open) {
  const list = $('jobs');
  S.found = open && S.data ? find($('job').value) : [];
  S.at = S.found.length ? 0 : -1;
  list.replaceChildren(...S.found.map((job, i) => {
    const n = abroad(job);
    return el('li', {role: 'option', id: `job-${i}`, 'aria-selected': String(i === 0), onmousedown: (e) => { e.preventDefault(); pick(i); }},
      el('span', {text: mine(job)[1]}), el('small', {text: n ? count(W.offers, n) : W.no_offers}));
  }));
  list.hidden = !S.found.length;
  $('job').setAttribute('aria-expanded', String(!list.hidden));
  mark(S.at);
}

function mark(at) {
  S.at = at;
  [...$('jobs').children].forEach((li, i) => li.setAttribute('aria-selected', String(i === at)));
  if (at >= 0) { $('job').setAttribute('aria-activedescendant', `job-${at}`); $('jobs').children[at].scrollIntoView({block: 'nearest'}); } else $('job').removeAttribute('aria-activedescendant');
}

function pick(i) {
  const job = S.found[i];
  suggest(false);
  if (job) { choose(job); if (phone.matches) $('job').blur(); return; }
  const text = $('job').value.trim();
  if (text) message(fill(W.unknown, {text}), el('a', {href: toApp(text), text: W.unknown_link}));
}

function wire() {
  const input = $('job');
  input.addEventListener('input', () => { message(''); suggest(true); });
  input.addEventListener('focus', () => input.select());
  input.addEventListener('blur', () => suggest(false));
  input.addEventListener('keydown', (e) => {
    const n = S.found.length;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!n) { suggest(true); return; }
      mark((S.at + (e.key === 'ArrowDown' ? 1 : n - 1)) % n);
    } else if (e.key === 'Escape' && n) { e.preventDefault(); suggest(false); }
  });
  $('ask').addEventListener('submit', (e) => {
    e.preventDefault();
    if (!S.data) return;
    if (!S.found.length) S.found = find(input.value);
    pick(Math.max(S.at, 0));
  });
  $('clear').addEventListener('click', () => { input.value = ''; message(''); suggest(false); input.focus(); });
  $('order').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (b) { S.order = b.dataset.order; rows(S.job); }
  });
  $('share-close').addEventListener('click', () => $('share').close());
  $('share').addEventListener('click', (e) => { if (e.target === $('share')) $('share').close(); });
  for (const b of $('share').querySelectorAll('[data-shape]')) b.addEventListener('click', () => { S.shape = b.dataset.shape; drawShare(); });
  $('share-copy').addEventListener('click', copyLink);
  $('share-save').addEventListener('click', saveImage);
  $('share-do').addEventListener('click', shareImage);
}

/* ------------------------------------------------------- the shared image */
const SHAPES = {wide: [1200, 630], tall: [1080, 1350]};
const FACE = 'Archivo, sans-serif';

function openShare() {
  S.shape = S.shape || (phone.matches ? 'tall' : 'wide');
  $('said').textContent = '';
  $('share').showModal();
  drawShare();
}

// One flap: two halves and the seam between them.
function drawFlap(ctx, ch, x, y, w, h, light) {
  const [top, low, seam, ink] = light ? ['#F4F4F1', '#E9E9E5', '#C4C9CF', '#121519'] : ['#2B3038', '#252A31', '#111418', '#F4F4F1'];
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, Math.max(2, w * 0.05));
  ctx.clip();
  ctx.fillStyle = top; ctx.fillRect(x, y, w, h / 2);
  ctx.fillStyle = low; ctx.fillRect(x, y + h / 2, w, h / 2);
  ctx.fillStyle = seam; ctx.fillRect(x, y + h / 2 - 1, w, 2);
  ctx.fillStyle = ink;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  ctx.font = `750 condensed ${Math.round(h * 0.76)}px ${FACE}`;
  ctx.fillText(ch, x + w / 2, y + h * 0.77);
  ctx.restore();
}

function drawWord(ctx, text, x, y, size, light, right = false) {
  const w = size * 0.6;
  const gap = Math.max(2, size * 0.04);
  const word = [...text.toUpperCase()];
  let at = right ? x - word.length * (w + gap) + gap : x;
  for (const ch of word) {
    if (ch !== ' ') drawFlap(ctx, ch, at, y, w, size, light);
    at += w + gap;
  }
}
const wordWidth = (text, size) => text.length * (size * 0.6 + Math.max(2, size * 0.04)) - Math.max(2, size * 0.04);

function lines(ctx, text, width) {
  const out = [''];
  for (const word of text.split(' ')) {
    const next = `${out[out.length - 1]} ${word}`.trim();
    if (ctx.measureText(next).width > width && out[out.length - 1]) out.push(word);
    else out[out.length - 1] = next;
  }
  return out;
}

const markImage = new Promise((done) => {
  const img = new Image();
  img.onload = () => done(img);
  img.onerror = () => done(null);
  img.src = '../brand/mark.svg';
});

async function drawShare() {
  const job = S.job;
  for (const b of $('share').querySelectorAll('[data-shape]')) b.setAttribute('aria-pressed', String(b.dataset.shape === S.shape));
  const [w, h] = SHAPES[S.shape];
  const tall = S.shape === 'tall';
  const logo = await markImage;
  await Promise.all(['750 condensed 72px', '800 condensed 72px', '700 condensed 40px', '500 28px'].map((f) => document.fonts.load(`${f} Archivo`)));
  const canvas = $('card');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  const pad = tall ? 72 : 64;
  const inner = w - 2 * pad;
  const say = (text, x, y, font, color, align = 'left') => {
    ctx.font = `${font} ${FACE}`; ctx.fillStyle = color; ctx.textAlign = align; ctx.textBaseline = 'alphabetic';
    ctx.fillText(text, x, y);
  };
  ctx.fillStyle = '#1C2026';
  ctx.fillRect(0, 0, w, h);
  if (logo) {
    ctx.drawImage(logo, pad, pad - 12, 56, 56);
    // The mark's lower half is the card's own graphite: a thin edge keeps its shape.
    ctx.strokeStyle = '#4A525D';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.roundRect(pad + 2.8, pad - 9.2, 50.4, 50.4, 9.8);
    ctx.stroke();
  }
  say(W.name, pad + 70, pad + 30, '750 condensed 40px', '#F4F4F1');
  say(fullDate(), w - pad, pad + 28, '500 26px', '#9DA6B0', 'right');

  const best = place(job.best);
  const cell = job.in[job.best];
  let y = pad + (tall ? 150 : 112);
  ctx.font = `700 condensed ${tall ? 64 : 54}px ${FACE}`;
  // On two lines, the job has the first and the advice the second.
  let title = lines(ctx, goTo(job, job.best), inner);
  if (title.length > 1) title = goTo(job, job.best).split(/(?<=:) /).flatMap((part) => lines(ctx, part, inner));
  for (const line of title) {
    say(line, pad, y, `700 condensed ${tall ? 64 : 54}px`, '#F4F4F1');
    y += tall ? 70 : 60;
  }
  y -= tall ? 36 : 34;
  let size = tall ? 210 : title.length > 1 ? 116 : 164;
  while (wordWidth(best, size) > inner) size -= 2;
  drawWord(ctx, best, pad, y, size, true);
  y += size + (tall ? 104 : 82);

  const figures = [[signed(pay(job, job.best).vs), W.fig_pay], [number.format(cell.n), W.fig_offers[cell.n === 1 ? 0 : 1]]];
  if (cell.r !== undefined) figures.push([`${cell.r}%`, W.fig_read]);
  const step = inner / figures.length;
  figures.forEach(([value, text], i) => {
    say(value, pad + i * step, y, `800 condensed ${tall ? 92 : 78}px`, '#FFFFFF');
    ctx.font = `500 ${tall ? 27 : 24}px ${FACE}`;
    lines(ctx, text, step - 28).forEach((line, k) => say(line, pad + i * step, y + (tall ? 42 : 36) + k * (tall ? 34 : 30), `500 ${tall ? 27 : 24}px`, '#C3C9D0'));
  });

  if (tall) {
    const next = rowsOf(job).sort(ORDERS.points).filter((r) => r.code !== job.best).slice(0, 4);
    y += 216;
    if (next.length) {
      ctx.fillStyle = '#3A414B';
      ctx.fillRect(pad, y - 58, inner, 2);
      for (const r of next) {
        drawWord(ctx, place(r.code), pad, y - 26, 66, false);
        drawWord(ctx, signed(r.pay.vs), pad + 690, y - 26, 66, false, true);
        say(count(W.offers, r.n), w - pad, y + 18, '500 30px', '#D9DDE2', 'right');
        y += 80;
      }
    }
  }
  const foot = h - pad + 14;
  say(`${location.host}${location.pathname.replace(/\/(index\.html)?$/, '')}`, pad, foot, '700 25px', '#F4F4F1');
  if (tall) say(fill(W.card_source, {year: S.data.year, date: dated()}), pad, foot - 40, '500 23px', '#9DA6B0');
  else say(fill(W.card_source, {year: S.data.year, date: ''}).replace(/\s*\.$/, '').trim(), w - pad, foot, '500 23px', '#9DA6B0', 'right');

  const file = await imageFile();
  const can = Boolean(file && navigator.canShare && navigator.canShare({files: [file]}));
  $('share-do').hidden = !can;
  // Where the browser cannot hand the image to another app, saving it is the thing to press.
  $('share-save').className = `btn ${can ? 'btn-line' : 'btn-accent'}`;
}

const imageFile = () => new Promise((done) => {
  $('card').toBlob((blob) => done(blob && new File([blob], `abroadway-${mine(S.job)[0]}.png`, {type: 'image/png'})), 'image/png');
});

const shareText = () => {
  const job = S.job;
  return fill(W.share_text, {go: goTo(job, job.best), country: place(job.best), pay: signed(pay(job, job.best).vs), offers: count(W.offers, job.in[job.best].n)});
};

async function shareImage() {
  try {
    await navigator.share({files: [await imageFile()], text: `${shareText()} ${address(S.job)}`});
  } catch (e) {
    if (e.name !== 'AbortError') copyLink();
  }
}

async function saveImage() {
  const file = await imageFile();
  const url = URL.createObjectURL(file);
  el('a', {href: url, download: file.name}).click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

async function copyLink() {
  const url = address(S.job);
  try {
    await navigator.clipboard.writeText(url);
    $('said').textContent = W.copied;
  } catch {
    $('said').textContent = fill(W.copy_failed, {url});
  }
}

/* ------------------------------------------------------------------ start */
async function start() {
  wire();
  try {
    const answered = await fetch('../app/feed/where.json');
    if (!answered.ok) throw new Error(String(answered.status));
    S.data = await answered.json();
    if (!S.data.jobs.length) throw new Error('empty');
  } catch {
    $('board').hidden = true;
    message(W.missing, el('a', {href: `../app/?lang=${W.lang}`, text: W.search}));
    return;
  }
  $('date').textContent = dated();
  const by = new Map(S.data.jobs.flatMap((j) => [[j.it[0], j], [j.en[0], j]]));
  // A link names a job in either language; any other words are looked up as if they had been typed.
  const open = () => {
    let asked = location.hash.slice(1);
    try { asked = decodeURIComponent(asked); } catch { /* a stray % is taken as written */ }
    const job = by.get(asked.toLowerCase()) || find(asked.replaceAll('-', ' '))[0];
    choose(job || by.get(W.try[0]) || S.data.jobs[0], {typed: Boolean(job)});
    if (asked && !job) {
      $('job').value = asked;
      message(fill(W.unknown, {text: asked}), el('a', {href: toApp(asked), text: W.unknown_link}));
    }
  };
  $('try').append(...W.try.filter((slug) => by.has(slug)).map((slug) => el('button', {type: 'button', 'data-job': slug, text: mine(by.get(slug))[1], onclick: () => choose(by.get(slug))})));
  $('board').removeAttribute('aria-busy');
  open();
  addEventListener('hashchange', open);
}

start();
