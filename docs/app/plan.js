/* The moving plan: from an offer to the first months in the country it is in. What to do, by when, from which official
   source: the facts come from plan.json (tools/build_plan.py writes it from relocation/), the days are counted here from
   the dates the person gives, and what they tick stays on their device, in `S.plans` of app.js.

   A plan is {arrival, work, home, done: {id: 1 done | 2 not for me}, own: [{t, d, ok}], job: {title, company, location},
   money: money.js's budget}: only what the person gave. Days are 'YYYY-MM-DD' all along, counted at noon UTC, so no
   clock change moves them.

   JSA_PLAN.due(by, plan)       the last day for a step, or '' while the date it counts from is not known
   JSA_PLAN.clean(kept)         the plans as a device or a copy holds them, less whatever is not as this version writes it
   JSA_PLAN.make(tools)         the screen, with app.js's own helpers: {render(code), next(code), count(code), load()} */
(function () {
'use strict';

const DONE = 1, NOT_MINE = 2;
const OWN_MOST = 30, OWN_LONG = 120;
const PHASES = ['before', 'arrival', 'later'];
const TOPICS = ['registration', 'tax', 'health', 'home', 'before'];
const ON_BOARD = 4;             // of the deadlines to come, on the board

const real = (v) => /^\d{4}-\d{2}-\d{2}$/.test(v || '') && v >= '2000-01-01' && v <= '2100-01-01' && !Number.isNaN(Date.parse(`${v}T12:00:00Z`));
const at = (iso) => new Date(`${iso}T12:00:00Z`);
const iso = (date) => date.toISOString().slice(0, 10);

function addDays(from, n) {
  const d = at(from);
  d.setUTCDate(d.getUTCDate() + n);
  return iso(d);
}

// Three months from 30 November is 28 February: the last day of a shorter month, never the first of the next.
function addMonths(from, n) {
  const d = at(from), day = d.getUTCDate();
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() + n);
  d.setUTCDate(Math.min(day, new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate()));
  return iso(d);
}

// Monday to Friday. Holidays are not known here: without them the day comes earlier, never later.
function addWorkdays(from, n) {
  let day = from;
  for (let left = n; left > 0;) {
    day = addDays(day, 1);
    if (![0, 6].includes(at(day).getUTCDay())) left -= 1;
  }
  return day;
}

// Until the person says when they move into their home, the days start from the arrival: that is never too late.
const startOf = (name, plan) => (name === 'home' ? plan.home || plan.arrival : plan[name]) || '';

function due(by, plan) {
  if (!by) return '';
  const start = startOf(by.from, plan);
  if (!start) return '';
  let day = by.months ? addMonths(start, by.months) : start;
  if (by.days) day = addDays(day, by.days);
  if (by.workdays) day = addWorkdays(day, by.workdays);
  const ahead = by.before && startOf(by.before, plan);
  return ahead && addDays(ahead, -1) < day ? addDays(ahead, -1) : day;
}

function clean(kept) {
  const out = {};
  const text = (v, most) => (typeof v === 'string' ? v.slice(0, most) : '');
  for (const [code, p] of Object.entries(kept && typeof kept === 'object' ? kept : {})) {
    if (!/^[A-Z]{2}$/.test(code) || !p || typeof p !== 'object') continue;
    const done = Object.entries(p.done && typeof p.done === 'object' ? p.done : {}).filter(([id, v]) => /^[a-z-]{2,20}$/.test(id) && [DONE, NOT_MINE].includes(v));
    const own = (Array.isArray(p.own) ? p.own : []).filter((x) => x && text(x.t, OWN_LONG).trim()).slice(0, OWN_MOST)
      .map((x) => ({t: text(x.t, OWN_LONG).trim(), d: real(x.d) ? x.d : '', ok: x.ok === true}));
    const job = p.job && typeof p.job === 'object' && text(p.job.title, 300)
      ? {title: text(p.job.title, 300), company: text(p.job.company, 300), location: text(p.job.location, 300)} : null;
    out[code] = {...Object.fromEntries(['arrival', 'work', 'home'].map((k) => [k, real(p[k]) ? p[k] : ''])), done: Object.fromEntries(done), own, job, money: window.JSA_MONEY.clean(p.money)};
  }
  return out;
}

// Two copies of the same plan: what is done in either is done, and this device's own dates hold.
function merge(mine, other) {
  const said = new Set(mine.own.map((x) => x.t));
  return {arrival: mine.arrival || other.arrival, work: mine.work || other.work, home: mine.home || other.home, job: mine.job || other.job, money: mine.money || other.money,
    done: {...other.done, ...mine.done}, own: [...mine.own, ...other.own.filter((x) => !said.has(x.t))].slice(0, OWN_MOST)};
}

function make({$, el, T, S, HOME, persist, today, day, weekday, dayMonth, inDays, num, flaps, codeFlaps, country, locale, icon, guideLink, download, icsLines, changed, leave, look, seek, moneyCard}) {
  let data = null, asking = null;
  let sure = false;               // "Delete the plan" has been tapped once

  // plan.json is asked for when the first plan is opened. A failure is said, and the next opening asks again.
  function load() {
    asking = asking || fetch(`plan.json?v=${encodeURIComponent(S.build.id || '')}`).then((answer) => {
      if (!answer.ok) throw new Error(`plan.json: HTTP ${answer.status}`);
      return answer.json();
    }).then((read) => { data = read; }).catch((e) => { asking = null; throw e; });
    return asking;
  }

  const known = (code) => Boolean(data && Object.hasOwn(data.countries, code));
  const rules = (code) => (known(code) ? data.countries[code] : data.union.includes(code) ? data.eu : data.other);
  const factsOf = (code) => rules(code).facts.map((i) => data.facts[i]);
  const said = (x) => x[S.lang] || x.it;
  const blank = () => ({arrival: '', work: '', home: '', done: {}, own: [], job: null, money: null});
  const planOf = (code) => S.plans[code] || blank();

  // The steps of a country with the last day for each, the person's own after them.
  function stepsOf(code) {
    const plan = planOf(code);
    const steps = factsOf(code).flatMap((fact) => fact.do.map((step) => ({key: step.id, text: said(step), when: step.when, by: step.by, fact, due: due(step.by, plan),
      state: plan.done[step.id] || 0})));
    const own = plan.own.map((x, i) => ({key: `own-${i}`, own: i, text: x.t, when: 'own', due: x.d, state: x.ok ? DONE : 0}));
    return [...steps, ...own];
  }
  const count = (code) => {
    const steps = stepsOf(code).filter((x) => x.state !== NOT_MINE);
    return {done: steps.filter((x) => x.state === DONE).length, all: steps.length};
  };
  const waiting = (code) => stepsOf(code).filter((x) => !x.state && x.due).sort((a, b) => a.due.localeCompare(b.due));

  // Whatever the person does makes the plan theirs: until then nothing is kept.
  function edit(code, change) {
    S.plans[code] = S.plans[code] || {...blank(), job: S.planJob && S.planJob.country === code ? S.planJob.job : null};
    change(S.plans[code]);
    persist();
    changed();
  }

  /* ------------------------------------------------------------ words */
  const amount = (n, unit) => new Intl.NumberFormat(locale(), {style: 'unit', unit, unitDisplay: 'long'}).format(n);
  function ruleSaid(by) {
    if (by.from === 'work' && !by.months && (by.days || 0) <= 0) {
      return by.days < -1 ? T('plan_ahead', {n: amount(-by.days, 'day')}) : T(by.days ? 'plan_ahead_work' : 'plan_by_work');
    }
    const parts = [by.months ? amount(by.months, 'month') : '', by.days ? amount(by.days, 'day') : '', by.workdays ? T('plan_workdays', {n: num(by.workdays)}) : ''].filter(Boolean);
    return T(`plan_within_${by.from}`, {n: new Intl.ListFormat(locale(), {type: 'conjunction'}).format(parts)}) + (by.before ? T('plan_and_before') : '');
  }

  function dueLine(step) {
    if (step.state === DONE) return null;
    if (!step.due) return step.by ? el('p', {class: 'p-due rule', text: ruleSaid(step.by)}) : null;
    const late = step.due < today();
    return el('p', {class: `p-due${late ? ' late' : ''}`}, el('strong', {text: T(late ? 'plan_late' : 'plan_due', {date: weekday(step.due)})}), `, ${inDays(step.due)}`);
  }

  const sourceLine = (fact) => (fact.url
    ? el('p', {class: 'p-source'}, el('a', {href: fact.url, target: '_blank', rel: 'noopener noreferrer'}, T('plan_source', {source: S.lang === 'it' ? fact.source : fact.source_en}),
      el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`})), ` ${T('plan_read', {date: day(fact.checked)})}`)
    : el('p', {class: 'p-source', text: T('plan_advice')}));

  /* ------------------------------------------------------------- rows */
  // A tick keeps the row where it is, under the finger that made it; only what stands above it is counted again.
  function row(code, step) {
    const id = `p-${step.key}`;
    const mark = (state) => edit(code, (plan) => {
      if (step.own != null) plan.own[step.own].ok = state === DONE;
      else if (state) plan.done[step.key] = state;
      else delete plan.done[step.key];
    });
    const again = (focus) => {
      const fresh = stepsOf(code).find((x) => x.key === step.key);
      const node = row(code, fresh);
      const was = $(`#${id}-row`);
      const details = was && was.querySelector('details'), next = node.querySelector('details');
      if (details && next) next.open = details.open;
      if (was) was.replaceWith(node);
      if (focus) $(focus).focus();
      board(code);
    };
    const off = step.state === NOT_MINE;
    return el('li', {id: `${id}-row`, class: `p-row${step.state === DONE ? ' done' : ''}${off ? ' off' : ''}`},
      off ? el('span', {class: 'p-none', 'aria-hidden': 'true'})
        : el('input', {type: 'checkbox', id, checked: step.state === DONE, onchange: (e) => { mark(e.target.checked ? DONE : 0); again(`#${id}`); }}),
      el('div', {class: 'p-what'},
        off ? el('p', {class: 'p-title', text: step.text}) : el('label', {class: 'p-title', for: id, text: step.text}),
        off ? null : dueLine(step),
        step.fact ? el('details', {}, el('summary', {}, el('span', {class: 'visually-hidden', text: `${T('plan_how')}: ${step.text}`})),
          el('p', {text: said(step.fact)}), sourceLine(step.fact),
          off ? null : el('button', {type: 'button', class: 'app-off', onclick: () => { mark(NOT_MINE); again(`#${id}-back`); }}, T('plan_not_mine'),
            el('span', {class: 'visually-hidden', text: `: ${step.text}`}))) : null),
      off ? el('button', {type: 'button', class: 'app-off', id: `${id}-back`, onclick: () => { mark(0); again(`#${id}`); }}, T('plan_mine'),
        el('span', {class: 'visually-hidden', text: `: ${step.text}`})) : null,
      step.own != null ? el('button', {type: 'button', class: 'app-off', onclick: () => {
        edit(code, (plan) => plan.own.splice(step.own, 1));
        lists(code);
        board(code);
        $('#p-own').focus();
      }}, T('remove'), el('span', {class: 'visually-hidden', text: `: ${step.text}`})) : null);
  }

  // Before leaving, in the order things are done; after that, what has a day first.
  function lists(code) {
    const steps = stepsOf(code);
    const openNow = new Set([...document.querySelectorAll('#plan-steps details[open]')].map((x) => x.closest('.p-row').id));
    $('#plan-steps').replaceChildren(...[...PHASES, 'own'].map((phase) => {
      const mine = steps.filter((x) => x.when === phase);
      const last = (x) => (x.state === NOT_MINE ? 1 : 0);
      mine.sort((a, b) => last(a) - last(b) || (phase === 'before' ? 0 : (a.due || '9999').localeCompare(b.due || '9999')));
      if (!mine.length && phase !== 'own') return null;
      return el('section', {class: 'p-phase', 'aria-labelledby': `p-h-${phase}`}, el('h2', {id: `p-h-${phase}`, text: T(`plan_${phase}`)}),
        mine.length ? el('ul', {class: 'p-rows'}, mine.map((x) => row(code, x))) : null, phase === 'own' ? adder(code) : null);
    }).filter(Boolean));
    for (const id of openNow) { const kept = $(`#${id} details`); if (kept) kept.open = true; }
  }

  function adder(code) {
    const full = planOf(code).own.length >= OWN_MOST;
    if (full) return el('p', {class: 'small', text: T('plan_own_full', {n: num(OWN_MOST)})});
    return el('form', {class: 'p-add', onsubmit: (e) => {
      e.preventDefault();
      const what = $('#p-own').value.trim().slice(0, OWN_LONG), when = $('#p-own-date').value;
      if (!what) { $('#p-own').focus(); return; }
      edit(code, (plan) => plan.own.push({t: what, d: real(when) ? when : '', ok: false}));
      lists(code);
      board(code);
      $('#p-own').focus();
    }},
    el('div', {class: 't-field'}, el('label', {for: 'p-own', text: T('plan_own_what')}), el('input', {type: 'text', id: 'p-own', maxlength: String(OWN_LONG), autocomplete: 'off'})),
    el('div', {class: 't-field'}, el('label', {for: 'p-own-date', text: T('plan_own_when')}), el('input', {type: 'date', id: 'p-own-date'})),
    el('button', {type: 'submit', class: 'btn btn-light', text: T('plan_own_add')}));
  }

  /* ------------------------------------------------------------ board */
  function board(code) {
    const plan = planOf(code), {done, all} = count(code), next = waiting(code);
    const left = plan.arrival ? Math.round((at(plan.arrival) - at(today())) / 864e5) : null;
    const figure = (n, label) => el('li', {}, el('b', {}, flaps(n)), el('span', {text: label}));
    $('#plan-sum').replaceChildren(...[
      left != null && left >= 0 ? figure(left, T(left === 1 ? 'plan_day_left' : 'plan_days_left')) : null,
      figure(done, T(done === 1 ? 'plan_one_done' : 'plan_done_of', {n: num(all)})),
      next.length ? figure(next.length, T('plan_with_date')) : null].filter(Boolean));
    $('#plan-next').hidden = !next.length;
    $('#plan-next ol').replaceChildren(...next.slice(0, ON_BOARD).map((x) => el('li', {}, el('button', {type: 'button', class: 'dep', onclick: () => goTo(x)},
      el('span', {class: 'dep-code', 'aria-hidden': 'true'}, [...dayMonth(x.due)].map((ch) => (ch === ' ' ? el('b') : el('i', {text: ch})))),
      el('span', {class: 'dep-job'}, el('b', {text: x.text})),
      el('span', {class: 'dep-pay'}, el('b', {text: inDays(x.due)}), el('span', {class: 'visually-hidden', text: ` ${day(x.due)}`}))))));
    $('#plan-ics').hidden = !next.some((x) => x.due >= today());
    $('#plan-off').hidden = !S.plans[code];
    $('#plan-remember').hidden = S.remember || !S.plans[code];
  }

  function goTo(step) {
    const to = $(`#p-${step.key}-row`);
    to.scrollIntoView({block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
    to.querySelector('input').focus({preventScroll: true});
  }

  function dates(code) {
    const asks = ['arrival', 'work', ...(factsOf(code).some((f) => f.do.some((s) => s.by && s.by.from === 'home')) ? ['home'] : [])];
    $('#plan-dates').replaceChildren(...asks.map((name) => el('div', {class: 't-field'}, el('label', {for: `p-${name}`, text: T(`plan_date_${name}`)}),
      el('input', {type: 'date', id: `p-${name}`, value: planOf(code)[name],
        // A year being typed is a date already for the browser (0002, 0020): those are let through and never kept.
        onchange: (e) => { if (e.target.value && !real(e.target.value)) return; edit(code, (plan) => { plan[name] = e.target.value; }); lists(code); board(code); },
        onblur: (e) => { e.target.value = planOf(code)[name]; }}))));
  }

  /* ----------------------------------------------------------- screen */
  function paint(code) {
    const plan = planOf(code), job = plan.job || (S.planJob && S.planJob.country === code ? S.planJob.job : null);
    sure = false;
    $('#h-plan').textContent = T('plan_h', {country: country(code)});
    $('#plan-job').textContent = job ? T('plan_job', {job: [job.title, job.company, job.location].filter(Boolean).join(', ')}) : '';
    $('#plan-job').hidden = !job;
    $('#plan-route').replaceChildren(codeFlaps(HOME), el('span', {class: 'p-way', 'aria-hidden': 'true'}), codeFlaps(code));
    $('#plan-new').hidden = known(code);
    $('#plan-new').textContent = T('plan_new', {country: country(code)});
    dates(code);
    $('#plan-money').replaceChildren(...moneyCard(code));
    lists(code);
    board(code);
    const notes = factsOf(code).filter((f) => !f.do.length);
    $('#plan-know').replaceChildren(...TOPICS.map((topic) => [topic, notes.filter((f) => f.topic === topic)]).filter(([, list]) => list.length).map(([topic, list]) =>
      el('details', {class: 'p-more'}, el('summary', {text: T(`plan_topic_${topic}`)}), el('ul', {}, list.map((f) => el('li', {}, el('p', {text: said(f)}), sourceLine(f)))))),
    el('details', {class: 'p-more'}, el('summary', {text: T('plan_gaps')}), el('ul', {class: 'p-gaps'}, (rules(code).gaps[S.lang] || rules(code).gaps.it).map((g) => el('li', {text: g})))));
    $('#plan-off').textContent = T('plan_off');
    const seekable = S.feed && S.feed.countries && Object.hasOwn(S.feed.countries, code);
    $('#plan-more').replaceChildren(...[guideLink(code, T('plan_guide'), 'btn btn-light'),
      seekable ? el('button', {type: 'button', class: 'btn btn-light', onclick: () => seek(code), text: T('plan_seek')}) : null].filter(Boolean));
  }

  // What the budget reads of a country: pay and prices, the currency, the rule on the deposit.
  function facts(code) {
    if (!data) return null;
    const {countries, home, prices_year, currency} = data.money;
    const there = countries[code] || {points: null, prices: null, year: null};
    return {...there, home, prices_year, cur: currency[code] || 'EUR', rule: factsOf(code).find((f) => f.deposit) || null};
  }

  // A budget is part of the country's plan: the first number typed starts one, for the offer it was opened from.
  function keepMoney(code, money, job) {
    if (job && !S.plans[code]) S.planJob = {country: code, job: {title: job.title, company: job.company, location: job.location}};
    edit(code, (plan) => { plan.money = money; });
  }

  // The screen is there at once, with its title; the steps as soon as they are read.
  async function render(code) {
    $('#h-plan').textContent = T('plan_h', {country: country(code)});
    const ready = Boolean(data);
    $('#plan-in').hidden = !ready;
    $('#plan-wait').textContent = ready ? '' : T('plan_wait');
    if (!ready) {
      try { await load(); } catch { if (S.view === 'plan') $('#plan-wait').textContent = T('plan_failed'); return; }
      if (S.view !== 'plan' || S.plan !== code) return;
      $('#plan-in').hidden = false;
      $('#plan-wait').textContent = '';
    }
    paint(code);
  }

  function toCalendar() {
    const code = S.plan;
    const next = (d) => addDays(d, 1).replace(/-/g, '');
    const events = waiting(code).filter((x) => x.due >= today()).map((x) => ({
      uid: `plan-${code.toLowerCase()}-${x.own != null ? `own-${[...x.text].reduce((h, ch) => (h * 31 + ch.codePointAt(0)) >>> 0, 7).toString(36)}` : x.key}`,
      title: `${x.text} (${country(code)})`, text: x.fact ? said(x.fact) : '', url: x.fact && x.fact.url ? x.fact.url : look(code),
      from: x.due.replace(/-/g, ''), to: next(x.due), alarms: ['-P6DT15H', '-PT15H']}));
    download(T('plan_file', {code: code.toLowerCase()}), 'text/calendar;charset=utf-8', `${icsLines(events).join('\r\n')}\r\n`);
  }

  function remove() {
    if (!sure) {
      sure = true;
      $('#plan-off').textContent = T('plan_off_sure');
      return;
    }
    delete S.plans[S.plan];
    S.planJob = null;
    persist();
    changed();
    leave();
  }

  function wire() {
    $('#plan-ics').addEventListener('click', toCalendar);
    $('#plan-off').addEventListener('click', remove);
    $('#plan-off').addEventListener('blur', () => { sure = false; $('#plan-off').textContent = T('plan_off'); });
    $('#plan-back').addEventListener('click', leave);
    $('#plan-keep').addEventListener('click', () => { S.remember = true; persist(); board(S.plan); });
  }

  return {render, load, wire, facts, refresh: (code) => { if (data) paint(code); }, keep: keepMoney, rates: () => (data ? data.money.rates : {}), count: (code) => (data ? count(code) : null), next: (code) => (data ? waiting(code)[0] : null)};
}

window.JSA_PLAN = {make, due, clean, merge};
})();
