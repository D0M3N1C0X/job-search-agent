/* Getting ready for an interview: what this posting is likely to make them ask, what of the CV answers it, and what to
   ask back. Which questions, and which lines, the engine says by rule (jsa/interview.py); their words are in
   interview.json; the answers are the person's, and stay on their device, in `S.preps` of app.js.

   What is kept of a job is {made, isco, written, qs: [{id, what, need, asked, have, text}], back: [id], pay, notes: {id: text},
   ready: {id: 1}, done: {id: 1}}. Never the lines of the CV: those come from the engine each time, while it holds a CV.

   JSA_INTERVIEW.clean(kept)    the preparations as a device or a copy holds them, less whatever is not as this version writes it
   JSA_INTERVIEW.merge(a, b)    one job prepared on two devices: no answer is lost
   JSA_INTERVIEW.there(d, t, z) the hour in zone `z` when it is `t` of day `d` on this device
   JSA_INTERVIEW.make(tools)    the screen, with app.js's own helpers: {open(id, posting), render(id), wire(), load()} */
(function () {
'use strict';

const NOTE_LONG = 1500, OWN_LONG = 160, MOST = 40, KEPT = 40;
const TURN = 120;               // seconds for an answer, when trying it aloud
const FIRST = [{id: 'you'}, {id: 'why'}, {id: 'trade'}, {id: 'hard'}, {id: 'pay'}];      // when the engine is not there to say more
const BACK = ['range', 'contract', 'help', 'tongue', 'first', 'next'];

const plain = (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
const text = (v, most) => (typeof v === 'string' ? v.slice(0, most) : '');
const whole = (v) => (Number.isFinite(v) && v > 0 && v < 1e7 ? Math.round(v) : 0);

function clean(kept) {
  const out = {};
  const ticks = (v) => Object.fromEntries(Object.entries(plain(v) ? v : {}).filter(([id, on]) => id.length <= 100 && on === 1).slice(0, 80));
  for (const [job, p] of Object.entries(plain(kept) ? kept : {}).slice(-KEPT)) {
    if (!plain(p) || !Array.isArray(p.qs)) continue;
    const qs = p.qs.filter((q) => plain(q) && /^[a-z]+(:.{1,90})?$/.test(q.id || '')).slice(0, MOST).map((q) => ({id: q.id,
      ...(plain(q.what) ? {what: {it: text(q.what.it, 90), en: text(q.what.en, 90)}} : {}),
      ...(/^[ABC][12]$/.test(q.need || '') ? {need: q.need} : {}), ...(whole(q.asked) ? {asked: whole(q.asked), have: whole(q.have)} : {}),
      ...(text(q.text, OWN_LONG) ? {text: text(q.text, OWN_LONG)} : {})}));
    if (!qs.length) continue;
    const notes = Object.entries(plain(p.notes) ? p.notes : {}).filter(([id, v]) => id.length <= 100 && text(v, 1)).slice(0, MOST).map(([id, v]) => [id, text(v, NOTE_LONG)]);
    out[job] = {made: /^\d{4}-\d{2}-\d{2}$/.test(p.made || '') ? p.made : '', isco: /^\d{1,4}$/.test(p.isco || '') ? p.isco : '', written: /^[a-z]{2}$/.test(p.written || '') ? p.written : '',
      qs, back: (Array.isArray(p.back) ? p.back : []).filter((x) => /^[a-z]{2,12}$/.test(x)).slice(0, 12),
      pay: plain(p.pay) && (whole(p.pay.low) || whole(p.pay.high)) ? {low: whole(p.pay.low), high: whole(p.pay.high), net: p.pay.net === true, wlow: whole(p.pay.wlow), whigh: whole(p.pay.whigh)} : null,
      notes: Object.fromEntries(notes), ready: ticks(p.ready), done: ticks(p.done)};
  }
  return out;
}

function merge(mine, other) {
  const ids = new Set(mine.qs.map((q) => q.id));
  const notes = {...other.notes};
  for (const [id, said] of Object.entries(mine.notes)) {
    const theirs = notes[id] || '';
    notes[id] = !theirs || said.includes(theirs) ? said : theirs.includes(said) ? theirs : `${said}\n\n${theirs}`.slice(0, NOTE_LONG);
  }
  return {...mine, qs: [...mine.qs, ...other.qs.filter((q) => !ids.has(q.id) && (q.text || other.notes[q.id]))].slice(0, MOST), notes,
    ready: {...other.ready, ...mine.ready}, done: {...other.done, ...mine.done}};
}

function there(day, time, zone) {
  if (!zone || !/^\d{4}-\d{2}-\d{2}$/.test(day || '') || !/^\d{2}:\d{2}$/.test(time || '')) return '';
  const at = new Date(`${day}T${time}:00`);
  if (Number.isNaN(at.getTime())) return '';
  try { return new Intl.DateTimeFormat('en-GB', {timeZone: zone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).format(at); } catch { return ''; }
}

function make({$, el, T, S, HOME, persist, today, day, num, flaps, turnFlaps, country, icon, ask, record, follow, where, trackOf, stageOf, setStage, paid, paySaid, planButton,
  calendar, openOver, closedOver, leave, copy}) {
  let data = null, asking = null;
  let now = {id: '', job: null, found: null, lines: false};       // the job on the screen, and what the engine said of it
  let sure = false;               // "Delete" has been tapped once
  let round = null;               // trying it aloud: {list, at, left, clock}

  function load() {
    asking = asking || fetch(`interview.json?v=${encodeURIComponent(S.build.id || '')}`).then((answer) => {
      if (!answer.ok) throw new Error(`interview.json: HTTP ${answer.status}`);
      return answer.json();
    }).then((read) => { data = read; }).catch((e) => { asking = null; throw e; });
    return asking;
  }

  const said = (x) => x[S.lang] || x.it;
  const prepOf = () => S.preps[now.id] || now.found;
  const jobOf = () => trackOf(now.id) || now.job;
  const tongue = (code, lang) => { try { return new Intl.DisplayNames([lang], {type: 'language'}).of(code) || code; } catch { return code; } };

  /* -------------------------------------------------------- questions */
  // The two questions of the kind of job: the longest group its code begins with.
  function trade(isco) {
    let best = null, long = 0;
    for (const t of data.trades) for (const code of t.isco) if (code.length > long && (isco || '').startsWith(code)) [best, long] = [t, code.length];
    return best;
  }

  // A question as it is read: its words in the page's language, why it is likely, how to answer; `other` is how it may be said there.
  function told(q) {
    const [kind, rest] = q.id.split(/:(.*)/s);
    if (kind === 'own') return {id: q.id, q: q.text, own: true};
    if (kind === 'trade') {
      const [family, i] = rest.split(':');
      const words = (data.trades.find((t) => t.id === family) || {ask: []}).ask[Number(i)];
      return words ? {id: q.id, kind, q: said(words.q), en: words.q.en, why: T('prep_trade_why'), how: said(words.how)} : null;
    }
    const words = data.questions[kind];
    if (!words) return null;
    const fill = (line, lang) => line.replace('{what}', q.what ? q.what[lang] || q.what.it : ['language', 'written'].includes(kind) ? tongue(rest, lang) : '')
      .replace('{asked}', q.asked ? num(q.asked) : '');
    return {id: q.id, kind, q: fill(said(words.q), S.lang), en: fill(words.q.en, 'en'), it: fill(words.q.it, 'it'), why: said(words.why), how: said(words.how)};
  }

  function questions() {
    const prep = prepOf();
    const family = trade(prep.isco);
    return prep.qs.flatMap((q) => (q.id === 'trade' ? (family ? family.ask.map((_, i) => ({id: `trade:${family.id}:${i}`})) : []) : [q])).map((q) => told(q)).filter(Boolean);
  }

  // The interview may not be in the page's language: the same question as it could be asked there.
  function elsewhere(q) {
    const job = jobOf();
    if (q.own || (job.country || HOME) === (S.lang === 'it' ? 'IT' : 'none')) return null;
    if (S.lang === 'it') return el('p', {class: 'q-other'}, `${T('prep_in_en')} `, el('span', {lang: 'en', text: q.en}));
    return prepOf().written === 'it' && q.it ? el('p', {class: 'q-other'}, `${T('prep_in_it')} `, el('span', {lang: 'it', text: q.it})) : null;
  }

  // Whatever the person writes or ticks makes the preparation theirs: until then nothing is kept. The job is saved with it.
  function edit(change) {
    let first = false;
    if (!S.preps[now.id]) {
      const {qs, isco, written, back, pay} = now.found;
      S.preps[now.id] = {made: today(), isco, written, qs, back, pay, notes: {}, ready: {}, done: {}};
      if (!trackOf(now.id)) { follow(now.id, now.job); first = true; }
    }
    change(S.preps[now.id]);
    persist();
    $('#prep-off').hidden = false;
    $('#prep-remember').hidden = S.remember;
    return first;
  }
  const tick = (kind, id, on) => edit((prep) => { if (on) prep[kind][id] = 1; else delete prep[kind][id]; });

  /* ------------------------------------------------------------- rows */
  // What answers a question: lines of the CV, of the posting, a figure. Each goes into the answer with a tap.
  function material(q) {
    const {found} = now;
    const raw = found && found.fresh ? found.fresh.questions.find((x) => x.id === q.id) : null;
    const use = (line) => el('li', {}, el('span', {text: line}), el('button', {type: 'button', class: 'q-use', onclick: () => {
      const box = $(`#q-t-${key(q)}`);
      box.value = [box.value.trimEnd(), `- ${line}`].filter(Boolean).join('\n').slice(0, NOTE_LONG);
      box.dispatchEvent(new Event('input'));
      box.focus();
    }}, T('prep_use'), el('span', {class: 'visually-hidden', text: `: ${line}`})));
    const box = (title, lines) => (lines.length ? [el('h3', {text: title}), el('ul', {class: 'q-lines'}, lines.map(use))] : []);
    const fresh = found && found.fresh;
    const out = [];
    if (fresh) {
      const lines = ((raw && raw.lines) || []).map((i) => fresh.lines.find((x) => x.id === i)).filter(Boolean).map((x) => x.line);
      if (q.id === 'you') out.push(...box(T('prep_from_cv'), [fresh.opening && fresh.opening.text, ...lines].filter(Boolean)));
      else if (q.id === 'why') out.push(...box(T('prep_from_posting'), fresh.quotes));
      else out.push(...box(T('prep_from_cv'), lines));
      if (q.id === 'you' && !fresh.has_cv) out.push(el('p', {class: 'small', text: T('prep_no_cv')}));
    }
    if (q.kind === 'pay') out.push(...money());
    const move = ['move', 'permit'].includes(q.kind) && planButton(jobOf().country, jobOf(), 'btn btn-light small-btn');
    if (move) out.push(move);
    return out;
  }

  function money() {
    const {pay} = prepOf();
    const rule = data.rules.find((r) => r.only.includes(jobOf().country));
    return [el('p', {text: pay ? T('prep_pay', {pay: paySaid(pay.low, pay.high, pay.net)}) + (pay.wlow || pay.whigh ? ` ${T('prep_worth', {pay: paySaid(pay.wlow, pay.whigh)})}` : '') : T('prep_pay_none')}),
      rule ? el('p', {text: said(rule)}) : null,
      rule ? el('p', {class: 'p-source'}, el('a', {href: rule.url, target: '_blank', rel: 'noopener noreferrer'}, T('plan_source', {source: S.lang === 'it' ? rule.source : rule.source_en}),
        el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`})), ` ${T('plan_read', {date: day(rule.checked)})}`) : null].filter(Boolean);
  }

  const key = (q) => q.id.replace(/[^\w-]+/g, '_');

  function row(q, open) {
    const prep = prepOf(), notes = prep.notes || {}, ready = Boolean((prep.ready || {})[q.id]);
    const id = `q-${key(q)}`;
    const box = el('textarea', {id: `q-t-${key(q)}`, rows: '4', maxlength: String(NOTE_LONG), placeholder: T('prep_answer_hint'), oninput: (e) => {
      const {value} = e.target;
      if (edit((p) => { if (value.trim()) p.notes[q.id] = value; else delete p.notes[q.id]; })) saved.textContent = T('prep_saved');
      begun.hidden = !value.trim();
    }});
    box.value = notes[q.id] || '';
    const saved = el('p', {class: 'small q-kept', role: 'status'});
    const begun = el('p', {class: 'q-begun', hidden: !box.value.trim()}, icon('note'), T('prep_begun'));
    const check = el('input', {type: 'checkbox', id, checked: ready, onchange: (e) => { tick('ready', q.id, e.target.checked); line.classList.toggle('done', e.target.checked); board(); }});
    const line = el('li', {class: `p-row q-row${ready ? ' done' : ''}`, 'data-q': q.id}, check,
      el('div', {class: 'p-what'}, el('label', {class: 'p-title', for: id}, q.q), q.why ? el('p', {class: 'p-due', text: q.why}) : null, begun,
        el('details', {open}, el('summary', {}, el('span', {class: 'visually-hidden', text: `${T('prep_answer')}: ${q.q}`})),
          q.how ? el('p', {text: q.how}) : null, elsewhere(q), el('div', {class: 'q-material'}, material(q)),
          el('div', {class: 't-field q-answer'}, el('label', {for: `q-t-${key(q)}`, text: T('prep_answer')}), box, saved),
          q.own ? el('button', {type: 'button', class: 'app-off', onclick: () => {
            edit((p) => { p.qs = p.qs.filter((x) => x.id !== q.id); delete p.notes[q.id]; delete p.ready[q.id]; });
            list();
            board();
            $('#q-own').focus();
          }}, T('remove'), el('span', {class: 'visually-hidden', text: `: ${q.q}`})) : null)));
    return line;
  }

  function list() {
    const all = questions(), open = new Set([...document.querySelectorAll('#prep-qs details[open]')].map((x) => x.closest('.q-row').dataset.q));
    const first = !open.size && !S.preps[now.id] ? all[0].id : '';
    $('#prep-qs').replaceChildren(...all.map((q) => row(q, open.has(q.id) || q.id === first)));
    $('#prep-add').hidden = prepOf().qs.length >= MOST;
  }

  function addOwn(e) {
    e.preventDefault();
    const what = $('#q-own').value.trim().slice(0, OWN_LONG);
    if (!what) { $('#q-own').focus(); return; }
    edit((prep) => {
      const last = Math.max(0, ...prep.qs.filter((q) => q.id.startsWith('own:')).map((q) => Number(q.id.slice(4)) || 0));
      prep.qs = [...prep.qs, {id: `own:${last + 1}`, text: what}];
    });
    $('#q-own').value = '';
    list();
    board();
    $('#q-own').focus();
  }

  // What to ask them, and what to do before the day: ticked with a thumb, the wording for there underneath.
  function ticks(node, kind, ids) {
    const prep = prepOf();
    $(node).replaceChildren(...ids.filter((id) => data[kind][id]).map((id) => {
      const at = `${kind}-${id}`, words = data[kind][id], on = Boolean((prep.done || {})[at]);
      const line = el('li', {class: `p-row${on ? ' done' : ''}`},
        el('input', {type: 'checkbox', id: at, checked: on, onchange: (e) => { tick('done', at, e.target.checked); line.classList.toggle('done', e.target.checked); }}),
        el('div', {class: 'p-what'}, el('label', {class: 'p-title', for: at, text: said(words)}), kind === 'back' ? elsewhere({en: words.en, it: words.it}) : null));
      return line;
    }));
  }

  /* ------------------------------------------------------------ board */
  function board() {
    const all = questions(), prep = prepOf(), job = jobOf(), track = trackOf(now.id) || {};
    const ready = all.filter((q) => (prep.ready || {})[q.id]).length;
    const asked = stageOf(now.id) === 'interview' ? track.next || '' : '';
    const left = asked ? Math.round((Date.parse(`${asked}T12:00:00Z`) - Date.parse(`${today()}T12:00:00Z`)) / 864e5) : -1;
    const figure = (cells, label) => el('li', {}, el('b', {}, cells), el('span', {text: label}));
    const clock = (time) => [...time].map((ch) => el('i', {class: /\d/.test(ch) ? null : 'mark', text: ch}));
    const zone = data.zones[job.country], theirs = asked && track.at ? there(asked, track.at, zone) : '';
    $('#prep-sum').replaceChildren(...[
      figure(flaps(ready), T(ready === 1 ? 'prep_one_ready' : 'prep_ready', {n: num(all.length)})),
      left > 0 ? figure(flaps(left), T(left === 1 ? 'prep_day_left' : 'prep_days_left')) : null,
      left >= 0 && track.at ? figure(clock(track.at), T(theirs && theirs !== track.at ? 'prep_your_time' : left ? 'prep_time' : 'prep_time_today')) : null,
      theirs && theirs !== track.at && left >= 0 ? figure(clock(theirs), T('prep_their_time', {country: country(job.country)})) : null].filter(Boolean));
    $('#prep-try').textContent = T('prep_try');
  }

  // The date is the application's own (its next date), so the calendar and the list of applications know it too.
  function when() {
    const stage = stageOf(now.id), over = ['offer', 'closed'].includes(stage);
    $('#prep-when').hidden = over;
    if (over) return;
    const track = () => trackOf(now.id) || {};
    const known = stage === 'interview' ? track() : {};
    const date = el('input', {type: 'date', id: 'prep-date', value: known.next || '', onchange: (e) => {
      const v = e.target.value;
      if (v && !(v >= '2000-01-01' && v <= '2100-01-01')) return;
      if (v && stageOf(now.id) !== 'interview') { edit(() => {}); setStage(now.id, jobOf(), 'interview'); $('#prep-say').textContent = T('prep_marked'); }
      const job = track();
      if (v) job.next = v;
      else { delete job.next; delete job.at; time.value = ''; }
      persist();
      after();
    }});
    const time = el('input', {type: 'time', id: 'prep-time', value: known.at || '', disabled: !known.next, onchange: (e) => {
      const job = track();
      if (e.target.value) job.at = e.target.value;
      else delete job.at;
      persist();
      after();
    }});
    const box = el('div', {class: 'prep-cal'});
    const after = () => { time.disabled = !track().next || stageOf(now.id) !== 'interview'; box.replaceChildren(...(time.disabled ? [] : [calendar(now.id)])); board(); };
    $('#prep-date-in').replaceChildren(el('div', {class: 't-field'}, el('label', {for: 'prep-date', text: T('prep_date')}), date),
      el('div', {class: 't-field'}, el('label', {for: 'prep-time', text: T('prep_hour')}), time), box);
    after();
  }

  /* ----------------------------------------------------------- screen */
  function head() {
    const job = jobOf();
    $('#h-prep').textContent = T('prep_h', {title: job.title});
    $('#prep-job').textContent = [job.company, ...where(job)].filter(Boolean).join(', ');
  }

  function paint() {
    sure = false;
    head();
    $('#prep-off').textContent = T('prep_off');
    $('#prep-off').hidden = !S.preps[now.id];
    $('#prep-remember').hidden = S.remember || !S.preps[now.id];
    const gone = Boolean(now.found && now.found.gone);
    sayGone();
    $('#prep-back-note').hidden = gone;
    list();
    when();
    ticks('#prep-back', 'back', prepOf().back);
    ticks('#prep-before', 'before', Object.keys(data.before));
    board();
  }

  // Why what the posting says is not here: it is no longer in the list, or there is no network to read it.
  function sayGone() {
    const line = $('#prep-gone'), away = Boolean(now.found && now.found.away);
    line.hidden = !(now.found && now.found.gone);
    line.dataset.i18n = away ? (S.preps[now.id] ? 'prep_away' : 'prep_away_first') : 'prep_gone';
    line.textContent = T(line.dataset.i18n);
  }

  // The engine's answer, as this screen holds it. Without an engine there are still the questions of every interview.
  function take(fresh) {
    const {isco, written, back} = fresh;
    return {fresh, isco, written, back, pay: paid(now.id), gone: !fresh.posting,
      qs: fresh.questions.map(({id, what, need, asked, have}) => ({id, ...(what ? {what} : {}), ...(need ? {need} : {}), ...(asked ? {asked, have} : {})}))};
  }

  async function render(id) {
    const turn = {};
    now = {...(now.id === id ? now : {id, job: null, found: null}), turn};
    const here = () => S.view === 'prep' && now.turn === turn;
    if (!jobOf()) { leave(); return; }
    head();
    $('#prep-say').textContent = '';
    const kept = Boolean(S.preps[id]);
    $('#prep-in').hidden = !data || !prepOf();
    $('#prep-wait').textContent = data && prepOf() ? '' : T('prep_wait');
    try { await load(); } catch { if (here()) $('#prep-wait').textContent = T('prep_failed'); return; }
    if (!here()) return;
    const show = () => { $('#prep-in').hidden = false; $('#prep-wait').textContent = ''; paint(); };
    if (prepOf()) show();
    if (now.found && now.found.fresh) return;
    const fresh = await ask(id, trackOf(id) || now.job).catch(() => null);
    if (!here()) return;
    now.found = fresh ? take(fresh) : now.found || {qs: FIRST, isco: '', written: '', back: BACK, pay: null, gone: true, fresh: null};
    now.found.away = !fresh && S.away;
    // Begun with no engine to say more, it had only the questions of every interview: now it has its own too.
    const prep = S.preps[id];
    if (kept && prep && fresh && !prep.isco && !prep.written && (now.found.isco || now.found.written) && !$('#view-prep').contains(document.activeElement)) {
      const {isco, written, back, pay, qs} = now.found;
      S.preps[id] = merge({...prep, isco, written, back, pay, qs}, prep);
      persist();
      show();
      return;
    }
    if (!kept) { show(); return; }
    // Already on the screen, and perhaps being written in: only what the CV and the posting offer is added.
    for (const line of document.querySelectorAll('#prep-qs .q-row')) {
      const q = questions().find((x) => x.id === line.dataset.q);
      if (q) line.querySelector('.q-material').replaceChildren(...material(q));
    }
    sayGone();
  }

  function open(id, posting) {
    now = {id, job: posting ? {...record(posting)} : null, found: null};
    render(id);
  }

  /* ------------------------------------------------------ trying aloud */
  const clockSaid = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

  function begin() {
    const all = questions(), ready = prepOf().ready || {};
    const todo = all.filter((q) => !ready[q.id]);
    round = {list: todo.length ? todo : all, at: 0, left: TURN, clock: 0};
    openOver($('#practice'));
    turn(0);
  }

  function stop() { if (round) { window.clearInterval(round.clock); round.clock = 0; } }

  function turn(to) {
    stop();
    round.at = to;
    round.left = TURN;
    const q = round.list[to], note = (prepOf().notes || {})[q.id] || '';
    $('#try-n').textContent = T('try_n', {n: num(to + 1), all: num(round.list.length)});
    $('#try-q').textContent = q.q;
    const there = elsewhere(q);
    $('#try-other').replaceChildren(...(there ? [there] : []));
    $('#try-clock').replaceChildren(...[...clockSaid(TURN)].map((ch) => el('i', {class: /\d/.test(ch) ? null : 'mark', text: ch})));
    $('#try-over').textContent = '';
    $('#try-note').hidden = true;
    $('#try-note').textContent = note || T('try_no_note');
    $('#try-show').textContent = T('try_show');
    $('#try-show').setAttribute('aria-expanded', 'false');
    $('#try-ready').checked = Boolean((prepOf().ready || {})[q.id]);
    $('#try-prev').hidden = !to;
    $('#try-next').textContent = T(to + 1 < round.list.length ? 'try_next' : 'try_end');
    $('#try-go').textContent = T('try_go');
    $('#try-q').focus();
  }

  // Two minutes, told on the flaps and never aloud: the person is talking.
  function run() {
    if (round.clock) { stop(); $('#try-go').textContent = T('try_go'); return; }
    if (!round.left) { turn(round.at); }
    $('#try-go').textContent = T('try_pause');
    round.clock = window.setInterval(() => {
      round.left -= 1;
      turnFlaps($('#try-clock'), clockSaid(round.left));
      if (round.left > 0) return;
      stop();
      $('#try-go').textContent = T('try_again');
      $('#try-over').textContent = T('try_over');
    }, 1000);
  }

  function wirePractice() {
    const dialog = $('#practice');
    $('#prep-try').addEventListener('click', begin);
    $('#try-go').addEventListener('click', run);
    $('#try-prev').addEventListener('click', () => turn(round.at - 1));
    $('#try-next').addEventListener('click', () => { if (round.at + 1 < round.list.length) turn(round.at + 1); else dialog.close(); });
    $('#try-show').addEventListener('click', (e) => {
      const note = $('#try-note');
      note.hidden = !note.hidden;
      e.target.textContent = T(note.hidden ? 'try_show' : 'try_hide');
      e.target.setAttribute('aria-expanded', String(!note.hidden));
    });
    $('#try-ready').addEventListener('change', (e) => tick('ready', round.list[round.at].id, e.target.checked));
    $('#try-x').addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => { stop(); closedOver(dialog); if (S.view === 'prep') { list(); board(); $('#prep-try').focus(); } });
  }

  /* ------------------------------------------------------------- away */
  const answers = () => questions().map((q) => [q.q, (prepOf().notes || {})[q.id] || '-'].join('\n')).join('\n\n');

  function copyAll() {
    const job = jobOf(), back = prepOf().back.filter((id) => data.back[id]).map((id) => `- ${said(data.back[id])}`).join('\n');
    copy([[job.title, job.company].filter(Boolean).join(', '), answers(), `${T('prep_back_h')}\n${back}`].join('\n\n'), T('prep_copied'));
  }

  // For the assistant a person already uses, if they choose to: no name, no contacts, and the rules that keep it honest.
  function copyPrompt() {
    const job = jobOf(), fresh = now.found && now.found.fresh, prep = prepOf();
    const lines = fresh ? fresh.lines.map((l) => `- ${l.line} (${[l.title, l.company].filter(Boolean).join(', ')})`).join('\n') : '';
    copy(T('prep_ai_prompt', {lang: tongue(prep.written || (S.lang === 'it' ? 'en' : S.lang), S.lang), title: job.title, company: job.company || '-', answers: answers(), lines: lines || '-',
      posting: (fresh && fresh.posting) || '-'}), T('prep_ai_copied'));
  }

  function remove() {
    if (!sure) {
      sure = true;
      $('#prep-off').textContent = T('prep_off_sure');
      return;
    }
    delete S.preps[now.id];
    persist();
    leave();
  }

  function wire() {
    $('#prep-add').addEventListener('submit', addOwn);
    $('#prep-off').addEventListener('click', remove);
    $('#prep-off').addEventListener('blur', () => { sure = false; $('#prep-off').textContent = T('prep_off'); });
    $('#prep-quit').addEventListener('click', leave);
    $('#prep-copy').addEventListener('click', copyAll);
    $('#prep-ai').addEventListener('click', copyPrompt);
    $('#prep-keep').addEventListener('click', () => { S.remember = true; persist(); $('#prep-remember').hidden = true; });
    wirePractice();
  }

  return {open, render, wire, load, id: () => now.id};
}

window.JSA_INTERVIEW = {make, clean, merge, there};
})();
