const DATA = window.__JSA__;
const I18N = window.__I18N__ || {en: {}};

/* Language: an explicit ?lang= wins, then the stored choice, then the browser,
   then English. Both languages ship inside the page, so switching is instant
   and works on a file opened from disk with no server behind it. */
const urlLang = new URLSearchParams(location.search).get('lang');
const storedLang = (() => { try { return localStorage.getItem('jsa-lang'); } catch { return null; } })();
const browserLang = (navigator.language || 'en').slice(0, 2);
let LANG = [urlLang, storedLang, browserLang, 'en'].find(l => l && I18N[l]) || 'en';
let T = I18N[LANG];

const fmt = (key, vars = {}) =>
  String(T[key] ?? key).replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '');

function applyLang(lang) {
  LANG = I18N[lang] ? lang : 'en';
  T = I18N[LANG];
  try { localStorage.setItem('jsa-lang', LANG); } catch {}
  document.documentElement.lang = LANG;
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const v = T[el.dataset.i18n]; if (v !== undefined) el.textContent = v;
  });
  document.querySelectorAll('[data-i18n-html]').forEach(el => {
    const v = T[el.dataset.i18nHtml]; if (v !== undefined) el.innerHTML = v;
  });
  document.querySelectorAll('[data-i18n-ph]').forEach(el => {
    const v = T[el.dataset.i18nPh]; if (v !== undefined) el.placeholder = v;
  });
  document.querySelectorAll('[data-i18n-aria]').forEach(el => {
    const v = T[el.dataset.i18nAria]; if (v !== undefined) el.setAttribute('aria-label', v);
  });
  document.querySelectorAll('[data-i18n-title]').forEach(el => {
    const v = T[el.dataset.i18nTitle]; if (v !== undefined) el.title = v;
  });
  renderFooter();
  renderTable();
  renderToday();
  renderCountries();
  if (!$('[data-view="pipeline"]').hidden) renderBoard();
  if (selected) openJob(selected);
}

function renderFooter() {
  const c = DATA.counts, s = DATA.stats;
  $('#foot').textContent =
    `${T.f_generated} ${DATA.generated.slice(0, 16).replace('T', ' ')} · ` +
    `${c.jobs} ${T.f_from} ${Object.keys(s.by_source || {}).length} ${T.f_sources_w} · ` +
    `${T.f_scoring}${DATA.scorer_version} · ${T.f_offline}`;
}
const $ = (s, r=document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* A number on the board: one split flap per character. */
const stName = s => T['s_' + s] || s;
const flaps = n => [...String(n)].map(ch => `<i>${esc(ch)}</i>`).join('');
// Posting URLs are written by strangers; a javascript: link would run here.
const safeUrl = u => /^https?:\/\//i.test(u || '') ? u : '';
// Writes carry the token the server put in this page. A page on another origin
// cannot read it, and cannot set the header without a preflight that fails.
const WRITE = {'Content-Type': 'application/json', 'X-JSA-Token': DATA.token || ''};
const DIMS = ['title','skills','domain','location','seniority'];
const LANDS = DATA.countries || {};
const landName = code => (LANDS[code] && (LANDS[code][LANG] || LANDS[code].en)) || code;
const signed = n => (n > 0 ? '+' : n < 0 ? '\u2212' : '\u00b1') + Math.abs(n) + '%';
const euros = n => new Intl.NumberFormat(LANG === 'it' ? 'it-IT' : 'en-GB',
  {style: 'currency', currency: 'EUR', maximumFractionDigits: 0}).format(n);
/* The country beside a posting: what the salary is worth there, against Italy. */
function landBadge(j) {
  const c = LANDS[j.country];
  if (!c || c.vs === null || c.vs === undefined) return '';
  return `<span class="badge country">${esc(landName(j.country))} <b>${signed(c.vs)}</b></span>`;
}
let sortKey = 'score', sortAsc = false, selected = null;

/* Pay as the posting states it, in the posting's currency and period; the
   gross year in euros only as a note, because a conversion is an estimate. */
function money(v, cur) {
  try {
    return new Intl.NumberFormat(LANG === 'it' ? 'it-IT' : 'en-GB',
      {style: 'currency', currency: cur, maximumFractionDigits: v < 100 ? 2 : 0}).format(v);
  } catch { return `${cur} ${Math.round(v)}`; }
}
/* One currency sign per range, where the language puts it: "€45,000–55,000", "45.000–55.000 €". */
function moneyRange(lo, hi, cur) {
  try {
    const nf = new Intl.NumberFormat(LANG === 'it' ? 'it-IT' : 'en-GB',
      {style: 'currency', currency: cur, maximumFractionDigits: hi < 100 ? 2 : 0});
    const bare = v => nf.formatToParts(v).filter(x => !['currency', 'literal'].includes(x.type) ||
      (x.type === 'literal' && x.value.trim())).map(x => x.value).join('');
    return nf.formatToParts(lo)[0].type === 'currency'
      ? `${nf.format(lo)}–${bare(hi)}` : `${bare(lo)}–${nf.format(hi)}`;
  } catch { return `${money(lo, cur)}–${money(hi, cur)}`; }
}
function payText(p) {
  if (!p) return '';
  const lo = p.low, hi = p.high, cur = p.currency;
  const amount = lo != null && hi != null && lo !== hi ? moneyRange(lo, hi, cur)
    : lo != null && hi == null ? fmt('pay_from', {v: money(lo, cur)})
    : hi != null && lo == null ? fmt('pay_upto', {v: money(hi, cur)})
    : money(lo ?? hi, cur);
  return `${amount} ${T['per_' + p.period] || ''}${p.basis === 'net' ? ' · ' + T.pay_net : ''}`;
}
function payYear(p) {
  if (!p || p.currency === 'EUR' && p.period === 'year') return '';
  const v = [p.annual_low_eur, p.annual_high_eur].filter(x => x != null);
  if (!v.length) return '';
  const span = v.length === 2 && v[0] !== v[1] ? moneyRange(v[0], v[1], 'EUR') : money(v[0], 'EUR');
  return fmt('pay_year_eur', {v: span});
}
/* Facts that change whether an hour on this posting is well spent. */
function freshFlags(j) {
  const f = j.fresh || {}, out = [];
  for (const flag of f.flags || []) out.push({flag, n: f.reopened});
  if (f.label === 'old') out.push({flag: 'old', n: f.age_days});
  return out;
}
function freshBadges(j) {
  const f = j.fresh || {};
  const age = f.age_days == null ? '' : f.age_days === 0 ? T.age_today
    : f.age_days === 1 ? T.age_yesterday
    : fmt(f.label === 'old' ? 'age_old' : 'age_days', {n: f.age_days});
  const warn = freshFlags(j).filter(x => x.flag !== 'old')
    .map(x => `<span class="badge warn">${esc(fmt('flag_' + x.flag, {n: x.n}))}</span>`).join('');
  return (age ? `<span class="badge${f.label === 'old' ? ' warn' : ''}">${esc(age)}</span>` : '') + warn;
}

/* ---------------------------------------------------------------- theme */
/* ?theme=light|dark forces the palette for this load — handy for a shared
   link or a screenshot; otherwise the stored choice, otherwise the system. */
const urlTheme = new URLSearchParams(location.search).get('theme');
const savedTheme = (() => { try { return localStorage.getItem('jsa-theme'); } catch { return null; } })();
const startTheme = ['light', 'dark'].includes(urlTheme) ? urlTheme : savedTheme;
if (startTheme) document.documentElement.dataset.theme = startTheme;
$('#lang').value = LANG;
$('#lang').onchange = e => applyLang(e.target.value);

$('#theme').onclick = () => {
  const dark = getComputedStyle(document.body).backgroundColor.match(/\d+/g)[0] < 60;
  const next = dark ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem('jsa-theme', next); } catch {}
};

/* ----------------------------------------------------------------- tabs */
document.querySelectorAll('.tab').forEach(tab => tab.onclick = () => {
  document.querySelectorAll('.tab').forEach(t => t.setAttribute('aria-selected', t === tab));
  document.querySelectorAll('[data-view]').forEach(v => v.hidden = v.dataset.view !== tab.dataset.target);
  if (tab.dataset.target === 'pipeline') renderBoard();
  if (tab.dataset.target === 'today') renderToday();
  if (tab.dataset.target === 'countries') renderCountries();
  window.scrollTo({top: 0});
});
function showTab(name) {
  document.querySelector(`.tab[data-target="${name}"]`).click();
}

/* ------------------------------------------------------------ start here */
const TOP_N = 6;

/* Turn a score breakdown into something a person can act on in three seconds.
   The bars are fine once you know the model; this is for the moment you open
   the page. Short sentences, concrete nouns, the honest catch last. */
function plainReason(j) {
  const b = j.breakdown || {}, t = b.title, sk = b.skills, dm = b.domain, lo = b.location, se = b.seniority;
  const city = (j.location || '').split(',')[0].trim();
  const parts = [], gaps = [];

  /* Lead with title and place — the two things that decide whether you read on. */
  const titleFit = !t ? '' : t.points >= t.max ? 'exact' : t.points >= t.max * 0.6 ? 'close' : '';
  const place = lo && lo.why === 'remote' ? T.p_remote : city ? fmt('p_in', {city}) : '';
  if (titleFit === 'exact') parts.push(fmt('r_title_exact', {place: place || T.p_written}));
  else if (titleFit === 'close') parts.push(fmt('r_title_close', {place: place || T.p_desc}));
  else parts.push(fmt('r_title_none', {place: place ? ' — ' + place : ''}));

  /* Then the concrete overlap, named. */
  const skills = [...((sk && sk.must_have) || []), ...((sk && sk.nice_to_have) || [])];
  if (skills.length >= 3) {
    const shown = skills.slice(0, 4).join(', ');
    parts.push(skills.length > 4
      ? fmt('r_asks_more', {list: shown, n: skills.length - 4})
      : fmt('r_asks', {list: shown}));
  } else if (skills.length) {
    parts.push(fmt('r_overlaps', {list: skills.join(', ')}));
  } else {
    parts.push(T.r_thin);
  }

  if (dm && dm.points >= dm.max && sk && sk.points >= sk.max * 0.7)
    parts.push(T.r_squarely);

  /* The catch, if there is one. */
  if (se && se.years_required > (se.years_profile || 0) + 1)
    gaps.push(fmt('g_years', {n: se.years_required, have: se.years_profile}));
  if (se && ['senior', 'head'].includes(se.detected)) gaps.push(fmt('g_senior', {level: se.detected}));
  if (b.penalties) gaps.push(fmt('g_mentions', {list: (b.penalties.matched || []).slice(0, 2).join(', ')}));
  if (j.verdict === 'review') gaps.push(T.g_borderline);

  return {why: parts.join(' '), gaps};
}

function renderToday() {
  const pool = DATA.jobs
    .filter(j => j.verdict !== 'reject' && !j.status && !j.closed)
    .sort((a, b) => b.score - a.score);
  const picks = pool.slice(0, TOP_N);

  $('#herocount').innerHTML = flaps(pool.length);
  $('#todayhead').textContent = !picks.length ? T.lead_none
    : picks.length === 1 ? T.lead_one : fmt('lead_many', {n: picks.length});
  $('#todaysub').textContent = picks.length ? fmt('lead_sub', {n: pool.length}) : T.lead_sub_none;

  if (!picks.length) {
    $('#deck').innerHTML = `<div class="done"><b>${T.inbox_zero}</b>
      ${DATA.interactive ? T.inbox_live : T.inbox_static}</div>`;
    return;
  }

  $('#deck').innerHTML = picks.map(j => {
    const r = plainReason(j);
    const badges = (j.pay ? `<span class="badge pay">${esc(payText(j.pay))}</span>` : '')
      + (j.italian ? `<span class="badge it">${T.badge_italian}</span>` : '') + landBadge(j) + freshBadges(j);
    return `<article class="pick" data-id="${esc(j.id)}">
      <div class="verdict"><div class="score">${j.score}</div><span class="vlabel c-${j.verdict}">${esc(T['v_' + j.verdict] || j.verdict)}</span></div>
      <div>
        <h3>${esc(j.title)}</h3>
        <div class="where">${esc(j.company)} · ${esc(j.location || T.loc_none)}${
          j.remote !== 'unknown' ? ' · ' + esc(j.remote) : ''}</div>
        ${badges ? `<div class="badges">${badges}</div>` : ''}
        <p class="why">${esc(r.why)}</p>
        ${r.gaps.length ? `<p class="gap"><b>${T.catch}</b> ${esc(r.gaps.join('; '))}.</p>` : ''}
        <div class="acts">
          ${safeUrl(j.url) ? `<a class="btn pri" href="${esc(safeUrl(j.url))}" target="_blank" rel="noopener noreferrer">${T.btn_read}</a>` : ''}
          ${DATA.interactive ? `<button class="btn" data-act="shortlisted">${T.btn_keep}</button>
                                <button class="btn" data-act="withdrawn">${T.btn_skip}</button>` : ''}
          <button class="btn" data-act="detail">${T.btn_why}</button>
        </div>
      </div>
    </article>`;
  }).join('');

  $('#deck').querySelectorAll('.pick').forEach(card => {
    card.querySelectorAll('[data-act]').forEach(btn => btn.onclick = async () => {
      const id = card.dataset.id;
      if (btn.dataset.act === 'detail') return openJob(id);
      const job = DATA.jobs.find(x => x.id === id);
      card.classList.add('gone');
      try {
        const res = await fetch('api/job/' + id, {
          method: 'POST', headers: WRITE,
          // "Not for me" on a card is the same judgement as in the drawer: the next scoring learns from it.
          body: JSON.stringify(btn.dataset.act === 'dismissed'
            ? {status: 'dismissed', feedback: 'less'} : {status: btn.dataset.act}),
        });
        if (!res.ok) throw new Error(await res.text());
        Object.assign(job, await res.json());
        toast(btn.dataset.act === 'shortlisted'
          ? T.t_kept
          : T.t_dismissed);
      } catch (err) {
        card.classList.remove('gone');
        toast(T.t_not_saved + err.message);
        return;
      }
      setTimeout(() => { renderToday(); renderTable(); }, 200);
    });
  });
}

try {
  if (localStorage.getItem('jsa-steps') === 'hidden') $('#steps').hidden = true;
} catch {}
$('#hidesteps').onclick = () => {
  $('#steps').hidden = true;
  try { localStorage.setItem('jsa-steps', 'hidden'); } catch {}
};

/* -------------------------------------------------------------- filters */
function visible() {
  const q = $('#q').value.trim().toLowerCase();
  const f = id => $('#' + id).value;
  return DATA.jobs.filter(j => {
    if (q && !(j.company + ' ' + j.title + ' ' + (j.location||'') + ' ' + (j.notes||'')).toLowerCase().includes(q)) return false;
    if (f('fTrack') && j.track !== f('fTrack')) return false;
    if (f('fVerdict') && j.verdict !== f('fVerdict')) return false;
    if (f('fCountry') && (j.country || '–') !== f('fCountry')) return false;
    if (f('fSource') && j.source !== f('fSource')) return false;
    if ($('#fItalian').checked && !j.italian) return false;
    if ($('#fPay').checked && !j.pay) return false;
    if ($('#fFresh').checked && freshFlags(j).some(x => x.flag === 'old' || x.flag === 'evergreen')) return false;
    if (f('fStatus') === '__none' ? j.status : (f('fStatus') && j.status !== f('fStatus'))) return false;
    return true;
  }).sort((a, b) => {
    const x = a[sortKey] ?? '', y = b[sortKey] ?? '';
    const n = (typeof x === 'number' && typeof y === 'number') ? x - y : String(x).localeCompare(String(y));
    return sortAsc ? n : -n;
  });
}

function renderTable() {
  const rows = visible();
  $('#count').textContent = `${rows.length} ${T.of} ${DATA.jobs.length}`;
  $('#tbody').innerHTML = rows.map(j => `
    <tr data-id="${esc(j.id)}" class="${selected === j.id ? 'sel' : ''}">
      <td><span class="chip c-${j.verdict}">${j.score}</span></td>
      <td><div class="role"><button type="button" class="rowopen">${esc(j.title)}</button></div><div class="sub">${esc(j.company)}${
        j.italian ? ` <span class="tag it">${T.badge_italian}</span>` : ''}${
        j.pay ? ` <span class="tag pay">${esc(payText(j.pay))}</span>` : ''}</div></td>
      <td class="hide">${esc(j.location || '–')}${j.remote !== 'unknown' ? ` <span class="sub">${esc(j.remote)}</span>` : ''}</td>
      <td class="hide"><span class="tag">${esc(j.track)}</span></td>
      <td class="hide"><span class="tag">${esc(j.source)}</span></td>
      <td>${j.status ? `<span class="tag st">${esc(stName(j.status))}</span>` : ''}${j.notes ? ' <span class="notedot" title="has a note">&#9679;</span>' : ''}</td>
      <td class="nowrap hide">${esc((j.first_seen || '').slice(0, 10))}</td>
    </tr>`).join('') || `<tr><td colspan="7" class="empty">${T.no_match}</td></tr>`;
  $('#tbody').querySelectorAll('tr[data-id]').forEach(tr => tr.onclick = () => openJob(tr.dataset.id));
}

document.querySelectorAll('th[data-sort]').forEach(th => {
  th.onclick = () => {
    const k = th.dataset.sort;
    if (k === sortKey) sortAsc = !sortAsc; else { sortKey = k; sortAsc = k !== 'score'; }
    renderTable();
  };
  // Reachable from the keyboard too: Tab to a heading, Enter or Space to sort by it.
  th.tabIndex = 0;
  th.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); th.click(); } };
});
['q','fTrack','fVerdict','fCountry','fSource','fStatus','fItalian','fPay','fFresh'].forEach(id => {
  const el = $('#' + id);
  el.addEventListener(el.tagName === 'INPUT' && el.type !== 'checkbox' ? 'input' : 'change', renderTable);
});

/* --------------------------------------------------------------- board */
function renderBoard() {
  const cols = DATA.statuses.filter(s => !['withdrawn','ghosted'].includes(s));
  $('#board').innerHTML = cols.map(s => {
    const items = DATA.jobs.filter(j => j.status === s);
    return `<div class="col"><h3>${esc(stName(s))}<span>${items.length}</span></h3>
      ${items.map(j => `<button type="button" class="jc" data-id="${esc(j.id)}"><b>${esc(j.title)}</b>
        <span>${esc(j.company)} · ${esc(j.location || '–')}</span></button>`).join('')
      || '<div class="empty">—</div>'}</div>`;
  }).join('');
  $('#board').querySelectorAll('.jc').forEach(c => c.onclick = () => openJob(c.dataset.id));
}

/* ----------------------------------------------------------- countries */
function renderCountries() {
  const codes = Object.keys(LANDS);
  if (!codes.length) { $('#lands').innerHTML = `<div class="done">${T.countries_empty}</div>`; return; }
  const open = DATA.jobs.filter(j => !j.closed);
  const tally = code => {
    const here = open.filter(j => j.country === code);
    return {n: here.length, strong: here.filter(j => j.verdict === 'pass').length,
            it: here.filter(j => j.italian).length};
  };
  const order = codes.sort((a, b) => (LANDS[b].vs ?? 0) - (LANDS[a].vs ?? 0));
  $('#lands').innerHTML = order.map(code => {
    const c = LANDS[code], t = tally(code), ref = c.vs === null || c.vs === undefined;
    return `<button type="button" class="land" data-code="${esc(code)}">
      <span class="nm">${esc(landName(code))}</span>
      <span class="vs${ref ? ' ref' : c.vs < 0 ? ' neg' : ''}">${ref ? T.land_ref : signed(c.vs)}</span>
      <span class="facts">${T.net_avg} ${euros(c.net)} · ${T.prices_vs} ${signed(c.prices)}</span>
      <span class="jobs">${t.n ? fmt('land_jobs', {n: t.n, p: `<b>${t.strong}</b>`}) : T.land_none}</span>
    </button>`;
  }).join('');
  const year = LANDS[order[0]].year;
  $('#landnote').textContent = fmt('eurostat', {year});
  $('#lands').querySelectorAll('.land').forEach(b => b.onclick = () => {
    const sel = $('#fCountry');
    if (![...sel.options].some(o => o.value === b.dataset.code)) {
      sel.add(new Option(b.dataset.code, b.dataset.code));
    }
    sel.value = b.dataset.code;
    showTab('shortlist');
    renderTable();
  });
}

/* -------------------------------------------------------------- drawer */
function openJob(id) {
  const j = DATA.jobs.find(x => x.id === id);
  if (!j) return;
  selected = id;
  const b = j.breakdown || {};
  // Named apart from the `dim` holding each breakdown object below.
  const dimLabel = d => T['dim_' + d] || d;
  const bars = DIMS.filter(d => b[d]).map(d => {
    const dim = b[d], pct = Math.round(100 * dim.points / dim.max);
    const hits = d === 'title' ? [...(dim.strong||[]), ...(dim.good||[]), ...(dim.weak||[])]
      : d === 'skills' ? [...(dim.must_have||[]), ...(dim.nice_to_have||[])]
      : d === 'domain' ? (dim.matched || [])
      : d === 'location' ? [dim.why] : [`${dim.detected}, ${dim.years_required}y asked`];
    return `<div class="bar"><span>${dimLabel(d)}</span><span class="track"><span class="fill${pct < 40 ? ' low' : ''}" style="width:${pct}%"></span></span>
      <span class="num">${dim.points}/${dim.max}</span></div>
      ${hits.length ? `<div class="hits">${esc(hits.slice(0, 8).join(' · '))}</div>` : ''}`;
  }).join('');
  const gates = (b.gates || []).map(g => `<div class="gate"><b>${esc(g.gate)}</b> — ${esc(g.reason)}</div>`).join('');
  const pen = b.penalties ? `<div class="gate">${T.d_penalty} ${b.penalties.points} — ${esc((b.penalties.matched||[]).join(', '))}</div>` : '';
  const marks = ['more', 'less'].filter(k => b.feedback && b.feedback[k]).map(k => {
    const m = b.feedback[k];
    return `<div class="gate">${esc(fmt('fb_' + k + '_why', {title: m.title, company: m.company, how: T[HOW[m.how]] || m.how}))}
      (${b.feedback.points > 0 ? '+' : ''}${b.feedback.points})</div>`;
  }).join('');

  $('#dtitle').textContent = j.title;
  $('#dscore').innerHTML = `<b>${flaps(j.score)}</b><span>/ 100 · ${esc(T['v_' + j.verdict] || j.verdict)}</span>`;
  const land = LANDS[j.country];
  const living = land && land.vs !== null && land.vs !== undefined ? `
    <div class="dsec"><div class="living">
      <div><h3 style="margin:0">${fmt('living_in', {country: esc(landName(j.country))})}</h3>
        <small>${T.vs_italy}</small></div>
      <span class="vs${land.vs < 0 ? ' neg' : ''}">${signed(land.vs)}</span></div>
      <dl class="meta">
        <dt>${T.net_avg}</dt><dd>${euros(land.net)}</dd>
        <dt>${T.prices_vs}</dt><dd>${signed(land.prices)}</dd>
        ${land.unemployment !== null && land.unemployment !== undefined
          ? `<dt>${T.unemp}</dt><dd>${String(land.unemployment).replace('.', LANG === 'it' ? ',' : '.')}%</dd>` : ''}
      </dl>
      <p class="note" style="margin:10px 0 0">${fmt('eurostat', {year: land.year})}</p>
      ${safeUrl(land.guide) ? `<a class="btn" style="margin-top:12px" href="${esc(safeUrl(land.guide))}" target="_blank" rel="noopener noreferrer">${T.guide_link}</a>` : ''}</div>` : '';
  $('#dco').innerHTML = `${esc(j.company)} · ${esc(j.location || '–')}${safeUrl(j.url)
    ? ` · <a href="${esc(safeUrl(j.url))}" target="_blank" rel="noopener noreferrer">${T.open_posting}</a>` : ''}`;
  $('#dbody').innerHTML = `
    <div class="dsec"><h3>${T.why_score}</h3>${bars}${gates}${pen}${marks}
      <dl class="meta">
        <dt>${T.d_track}</dt><dd>${esc(j.track)}</dd>
        <dt>${T.d_source}</dt><dd>${esc(j.source)}</dd>
        ${j.pay ? `<dt>${T.d_pay}</dt><dd>${esc(payText(j.pay))}${payYear(j.pay)
          ? `<br><small>${esc(payYear(j.pay))}</small>` : ''}${j.pay.period_inferred
          ? `<br><small>${esc(T.pay_estimated)}</small>` : ''}</dd>` : ''}
        ${j.posted_at ? `<dt>${T.d_posted}</dt><dd>${esc(j.posted_at.slice(0,10))}</dd>` : ''}
        <dt>${T.d_first_seen}</dt><dd>${esc((j.first_seen||'').slice(0,10))}</dd>
        ${j.fresh && j.fresh.verified ? `<dt>${T.d_verified}</dt><dd>${esc(j.fresh.verified)}</dd>` : ''}
        <dt>${T.d_language}</dt><dd>${esc(b.language || '–')}</dd>
      </dl></div>
    ${freshFlags(j).length ? `<div class="dsec"><h3>${T.d_signals}</h3>${freshFlags(j).map(x =>
      `<p class="signal"><b>${esc(fmt('flag_' + x.flag, {n: x.n}) || x.flag)}</b> — ${esc(fmt('why_' + x.flag, {n: x.n}))}</p>`).join('')}</div>` : ''}
    ${living}
    <div class="dsec"><h3>${T.your_notes}</h3>
      ${DATA.interactive
        ? `<textarea id="note" placeholder="${T.notes_ph}">${esc(j.notes || '')}</textarea>
           <div class="row" style="margin-top:8px">
             <select id="dstatus">${['', ...DATA.statuses].map(s =>
               `<option value="${s}"${s === (j.status||'') ? ' selected' : ''}>${s ? esc(stName(s)) : T.no_status}</option>`).join('')}</select>
             <button class="btn pri" id="save">${T.save}</button>
             <span id="saved" style="color:var(--ink-3);font-size:12px"></span>
           </div>`
        : `<div class="readonly">${T.readonly}</div>
           ${j.notes ? `<div class="desc" style="margin-top:9px">${esc(j.notes)}</div>` : ''}`}
    </div>
    ${DATA.interactive ? `<div class="dsec"><h3>${T.d_feedback}</h3>
      <div class="row">
        <button class="btn${j.feedback === 'more' ? ' on' : ''}" id="fbmore" aria-pressed="${j.feedback === 'more'}">${T.fb_more}</button>
        <button class="btn${j.feedback === 'less' ? ' on' : ''}" id="fbless" aria-pressed="${j.feedback === 'less'}">${T.fb_less}</button>
      </div>
      <p class="note" style="margin:8px 2px 0">${T.fb_hint}</p></div>` : ''}
    <div class="dsec"><h3>${T.next_step}</h3>
      <code class="cmd">${esc(DATA.command || 'jsa')} apply ${esc(j.id.slice(0,8))}</code>
      <p class="note" style="margin:8px 2px 10px">${T.apply_hint}</p>
      <button class="btn" id="copy">${T.copy_id}</button></div>
    ${j.description ? `<div class="dsec"><h3>${T.posting}</h3><div class="desc">${esc(j.description)}</div></div>` : ''}`;

  $('#copy').onclick = async () => {
    try { await navigator.clipboard.writeText(j.id); toast(T.t_copied); }
    catch { toast(T.t_copy_failed); }
  };
  if (DATA.interactive) {
    $('#save').onclick = () => save(j);
    $('#fbmore').onclick = () => mark(j, 'more');
    $('#fbless').onclick = () => mark(j, 'less');
  }
  $('#scrim').classList.add('open'); $('#drawer').classList.add('open');
  renderTable();
}

function closeDrawer() {
  $('#scrim').classList.remove('open'); $('#drawer').classList.remove('open');
  selected = null; renderTable();
}
$('#scrim').onclick = closeDrawer; $('#dclose').onclick = closeDrawer;
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); });

async function save(j) {
  const status = $('#dstatus').value, notes = $('#note').value;
  $('#save').disabled = true;
  try {
    const res = await fetch('api/job/' + j.id, {
      method: 'POST', headers: WRITE,
      body: JSON.stringify({status: status || null, notes}),
    });
    if (!res.ok) throw new Error(await res.text());
    const updated = await res.json();
    Object.assign(j, updated);
    toast(T.t_saved);
    renderTable();
  } catch (err) {
    toast(T.t_not_saved + err.message);
  } finally { $('#save').disabled = false; }
}

// The resemblance named by the scorer, in English, to its key in the page's language.
const HOW = {'this posting': 'how_this', 'same role, same company': 'how_repost', 'same occupation': 'how_same',
  'a narrower or broader occupation': 'how_narrower', 'same ISCO unit group': 'how_unit',
  'same ISCO minor group': 'how_minor', 'a close occupation': 'how_close', 'similar title': 'how_title',
  'same title': 'how_same_title'};

async function mark(j, value) {
  const next = j.feedback === value ? '' : value;      // a second press takes the mark back
  try {
    const res = await fetch('api/job/' + j.id, {
      method: 'POST', headers: WRITE, body: JSON.stringify({feedback: next}),
    });
    if (!res.ok) throw new Error(await res.text());
    Object.assign(j, await res.json());
    openJob(j.id);
    const run = await fetch('api/rescore', {method: 'POST', headers: WRITE});
    if (run.ok) { toast(T.t_fb_rescoring); paintRun(await run.json()); watchRun(); }
    else toast(T.t_fb_saved);                          // a run is going: the next scoring reads the mark
  } catch (err) {
    toast(T.t_not_saved + err.message);
  }
}

/* ------------------------------------------------------------------ run */
$('#reload').onclick = () => location.reload();
const runBtn = $('#run'), runLog = $('#runlog'), runOut = $('#runout'), runState = $('#runstate');
const RUN_ICON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg>';

function paintRun(s) {
  runLog.hidden = false;
  runOut.textContent = s.lines.join('\n');
  runOut.scrollTop = runOut.scrollHeight;
  if (s.running) {
    runState.textContent = T.run_running;
    runBtn.disabled = true;
    runBtn.innerHTML = '<span class="spin"></span><span class="lbl">' + T.running + '</span>';
  } else {
    runBtn.disabled = false;
    runBtn.innerHTML = RUN_ICON + '<span class="lbl" data-i18n="run">' + T.run + '</span>';
    if (s.returncode === 0) {
      runState.innerHTML = T.run_done;
      $('#rl').onclick = e => { e.preventDefault(); location.reload(); };
    } else if (s.returncode !== null) {
      runState.textContent = fmt('run_failed', {code: s.returncode});
    }
  }
  return s.running;
}

let poll;
async function watchRun() {
  clearInterval(poll);
  poll = setInterval(async () => {
    try {
      const s = await (await fetch('api/run')).json();
      if (!paintRun(s)) clearInterval(poll);
    } catch { clearInterval(poll); }
  }, 1200);
}

if (DATA.interactive) {
  runBtn.onclick = async () => {
    runBtn.disabled = true;
    runBtn.innerHTML = '<span class="spin"></span><span class="lbl">' + T.starting + '</span>';
    try {
      const res = await fetch('api/run', {method: 'POST', headers: WRITE});
      if (res.status === 409) { toast(T.t_in_progress); }
      else if (!res.ok) throw new Error(await res.text());
      paintRun(await res.json());
      watchRun();
    } catch (err) {
      toast(T.t_cannot_start + err.message);
      runBtn.disabled = false; runBtn.innerHTML = RUN_ICON + '<span class="lbl" data-i18n="run">' + T.run + '</span>';
    }
  };
  // A run started before this page loaded (or in another tab) keeps streaming.
  fetch('api/run').then(r => r.json()).then(s => { if (s.running) { paintRun(s); watchRun(); } }).catch(() => {});
}

let toastTimer;
function toast(msg) {
  const t = $('#toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 2600);
}

/* One entry point: translating also re-renders everything that carries text. */
applyLang(LANG);
