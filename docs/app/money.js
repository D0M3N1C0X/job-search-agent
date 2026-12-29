/* What it takes to leave: the deposit, the months before the first pay and what is left of the pay after that, with the
   person's own numbers. The rent is always theirs: Eurostat publishes none by town, so none is made up here. The taxes,
   the prices and the rule on the deposit come with plan.json (tools/build_plan.py); the numbers typed stay on the device,
   in the country's moving plan (`S.plans[code].money`).

   A budget is {pay, per: 'year' gross | 'month' net, cur, rent, deposit, living, wait, once}, null where nothing was said.
   Pay and rent are in `cur`, what is spent in Italy and the costs paid once in euros. `of` is the offer the pay came from.

   JSA_MONEY.clean(kept)            a budget as a device or a copy holds it, less whatever is not as this version writes it
   JSA_MONEY.read(text)             the number in a field, "1.200", "1,200.50" and "1 200 €" alike, or null
   JSA_MONEY.netAt(gross, points)   the net of a gross salary: jsa/worth.py's net_at, said again here
   JSA_MONEY.sum(budget, facts)     {before: {deposit, rent, living, once, total}, month: {net, rent, living, left}, …}
   JSA_MONEY.make(tools)            the screen, with app.js's own helpers: {open(code, from), card(code, from)} */
(function () {
'use strict';

// Beyond these a number is a slip of the finger; a rent in forints has six figures.
const MOST = {pay: 2e8, rent: 2e7, living: 5e4, once: 1e5, deposit: 12};
const WAITS = [1, 2, 3];
const BLANK = {pay: null, per: 'year', cur: 'EUR', rent: null, deposit: null, living: null, wait: 1, once: null, of: ''};
const USUAL_DEPOSIT = 3;        // where no rule has been read: the prudent side

const number = (v, most) => (typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= most ? v : null);

function clean(kept) {
  if (!kept || typeof kept !== 'object') return null;
  const out = {...BLANK, per: kept.per === 'month' ? 'month' : 'year', cur: /^[A-Z]{3}$/.test(kept.cur) ? kept.cur : 'EUR', wait: WAITS.includes(kept.wait) ? kept.wait : 1};
  for (const [name, most] of Object.entries(MOST)) out[name] = number(kept[name], most);
  out.of = typeof kept.of === 'string' ? kept.of.slice(0, 200) : '';
  return ['pay', 'rent', 'living', 'once'].some((name) => out[name] != null) ? out : null;
}

// A point or a comma before three figures parts the thousands; any other parts the cents.
function read(text) {
  const plain = String(text).replace(/[\s'’€$£]/g, '');
  if (!plain) return null;
  const whole = /^\d{1,3}([.,]\d{3})+$/.test(plain) ? plain.replace(/[.,]/g, '') : /^\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*[.,]\d{1,2}$/.test(plain)
    ? plain.replace(/[.,](?=\d{3})/g, '').replace(',', '.') : plain.replace(',', '.');
  return /^\d+(\.\d*)?$/.test(whole) ? Number(whole) : null;
}

function netAt(gross, points) {
  const [first] = points, last = points.length - 1;
  if (gross <= first[0]) return gross * first[1] / first[0];
  let i = 1;
  while (i < last && gross > points[i][0]) i += 1;
  const [[g0, n0], [g1, n1]] = [points[i - 1], points[i]];
  return n0 + (n1 - n0) * (gross - g0) / (g1 - g0);
}

// Tens of euros for what is an estimate, whole euros for what the person typed: the lines add up to the totals shown.
const tens = (n) => Math.round(n / 10) * 10;

/* `facts` is {points, prices, home, rate, deposit}: the country's pay levels (null where Eurostat has none), its price level
   and Italy's (null alike), how many of `cur` make a euro, the months of deposit counted when the person says none. */
function sum(budget, {points, prices, home, rate = 1, deposit}) {
  const months = budget.deposit ?? deposit;
  const inEuro = (n) => (budget.cur === 'EUR' ? n : n / rate);
  const rent = budget.rent == null ? null : Math.round(inEuro(budget.rent));
  const living = budget.living == null ? null : prices && home ? tens(budget.living * prices / home) : Math.round(budget.living);
  const net = budget.pay == null ? null : budget.per === 'month' ? Math.round(inEuro(budget.pay)) : points ? tens(netAt(inEuro(budget.pay), points) / 12) : null;
  const out = {months, rent, living, net, before: null, month: null};
  if (rent == null || living == null) return out;
  const before = {deposit: Math.round(rent * months), rent: rent * budget.wait, living: living * budget.wait, once: Math.round(budget.once || 0)};
  out.before = {...before, total: before.deposit + before.rent + before.living + before.once};
  if (net == null) return out;
  const left = net - rent - living;
  out.month = {left, share: net ? rent / net : null, again: left > 0 ? Math.ceil(out.before.total / left) : null, even: Math.max(0, net - living)};
  return out;
}

function make({$, el, T, S, HOME, num, euros, turnFlaps, codeFlaps, country, locale, icon, day, planner, planButton, extra, how, showDialog, back, close}) {
  const said = (x) => x[S.lang] || x.it;
  const money = (code) => planner.facts(code);          // {points, prices, home, …} once plan.json is read
  const rateOf = (cur) => ((S.feed && S.feed.rates && S.feed.rates.eur_per) || {})[cur] || planner.rates()[cur] || 1;
  const factsOf = (code, budget) => { const facts = money(code); return {...facts, rate: rateOf(budget.cur), deposit: facts.rule ? facts.rule.deposit : USUAL_DEPOSIT}; };
  const percent = (n, sign = false) => new Intl.NumberFormat(locale(), {style: 'percent', maximumFractionDigits: 0, ...(sign ? {signDisplay: 'exceptZero'} : {})}).format(n);
  const months = (n) => T(n === 1 ? 'money_one_rent' : 'money_rents', {n: new Intl.NumberFormat(locale(), {maximumFractionDigits: 1}).format(n)});
  const called = (cur) => { try { return new Intl.DisplayNames([locale()], {type: 'currency'}).of(cur); } catch { return cur; } };
  const newTab = () => el('span', {class: 'visually-hidden', text: ` ${T('new_tab_note')}`});

  const kept = (code) => (S.plans[code] && S.plans[code].money) || null;

  // Opened from an offer, its pay takes the place of another's: the rest of the numbers are the person's own life. What
  // they changed on this same offer stays, and so does the pay they expect where the offer says none.
  function begin(code, from) {
    const budget = {...BLANK, ...kept(code)}, facts = money(code);
    if (![facts.cur, 'EUR'].includes(budget.cur)) budget.cur = 'EUR';
    if (from && from.paid && from.id !== budget.of) {
      const {low, high, net} = from.paid, least = low || high;
      Object.assign(budget, {of: from.id, per: net ? 'month' : 'year', pay: Math.round((net ? least / 12 : least) * (budget.cur === 'EUR' ? 1 : rateOf(budget.cur)))});
    } else if (from && !from.paid && budget.of) Object.assign(budget, {of: '', pay: null});
    // Without the country's taxes only a net pay can be counted.
    if (!facts.points && budget.per === 'year') Object.assign(budget, {per: 'month', pay: null});
    return budget;
  }

  /* `from` is an offer: {id, p, town, job: {title, company, location}, paid: {low, high, net} in euros a year or null, said: its
     pay in words}. Nothing for the plan's screen. */
  async function open(code, from = null) {
    const wait = el('p', {class: 'note-line', role: 'status', text: T('money_wait_file')});
    const top = [el('div', {class: 'l-bar'}, el('button', {type: 'button', class: 'tile l-back', onclick: () => (from ? back(from.id) : close())}, icon('back'), T(from ? 'letter_back' : 'money_back_plan'))),
      el('h2', {id: 'd-title', tabindex: '-1', text: T('money_h', {country: country(code)})})];
    $('#d-body').replaceChildren(...top, wait);
    showDialog(T('money_h', {country: country(code)}));
    $('#d-title').focus();
    try { await planner.load(); } catch { if (wait.isConnected) wait.textContent = T('money_failed'); return; }
    if (!wait.isConnected) return;                       // closed, or elsewhere, in the meantime
    const budget = begin(code, from);
    wait.replaceWith(...view(code, budget, from));
    draw(code, budget);
  }

  /* ---------------------------------------------------------- the numbers */
  function view(code, budget, from) {
    const facts = money(code), local = facts.cur;
    const rule = facts.rule, usual = rule ? rule.deposit : USUAL_DEPOSIT;
    const changed = () => { planner.keep(code, {...budget}, from && from.job); draw(code, budget); };
    const field = (name, label, value, help = null) => {
      const input = el('input', {type: 'text', id: `m-${name}`, inputmode: 'decimal', autocomplete: 'off', 'aria-describedby': help ? `m-${name}-help` : null,
        oninput: (e) => {
          budget[name] = number(read(e.target.value), MOST[name]);
          e.target.toggleAttribute('aria-invalid', false);
          if (budget[name] == null && e.target.value.trim()) e.target.setAttribute('aria-invalid', 'true');
          changed();
        }});
      input.value = value == null ? '' : num(value);
      return el('div', {class: 'm-field'}, el('label', {for: `m-${name}`, text: label}), input, help ? el('p', {id: `m-${name}-help`, class: 'small'}, help) : null);
    };
    const pick = (name, label, options, value, onpick, hide = false) => el('div', {class: 'm-field'}, el('label', {class: hide ? 'visually-hidden' : null, for: `m-${name}`, text: label}),
      el('select', {id: `m-${name}`, onchange: (e) => { onpick(e.target.value); changed(); }}, options.map(([v, text]) => el('option', {value: String(v), selected: String(v) === String(value), text}))));
    const part = (key, ...content) => el('section', {class: 'part', 'aria-labelledby': `m-h-${key}`}, el('h3', {id: `m-h-${key}`, text: T(`money_${key}_h`)}), content);

    // Another currency: the numbers already there are worth the same.
    const exchange = (cur) => {
      const by = rateOf(cur) / rateOf(budget.cur);
      for (const name of ['pay', 'rent']) if (budget[name] != null) { budget[name] = Math.round(budget[name] * by); $(`#m-${name}`).value = num(budget[name]); }
      budget.cur = cur;
    };
    const paid = from && from.paid;
    const payHelp = [!from ? '' : !paid ? T('money_pay_none') : T(paid.low && paid.high && paid.low !== paid.high ? 'money_pay_range' : 'money_pay_one', {pay: from.said}),
      facts.points ? '' : T('money_no_taxes')].filter(Boolean).join(' ');
    const pers = [facts.points ? ['year', T('money_per_year')] : null, ['month', T('money_per_month')]].filter(Boolean);

    return [
      el('p', {class: 'small l-note', text: T(S.remember ? 'money_private' : 'money_private_page')}),
      el('div', {class: 'apps-board m-board'},
        el('p', {class: 'p-route', 'aria-hidden': 'true'}, codeFlaps(HOME), el('span', {class: 'p-way'}), codeFlaps(code)),
        el('ul', {id: 'm-sum', class: 'apps-sum'}, ['total', 'left', 'again'].map((name) => el('li', {id: `m-${name}`, class: `m-${name}`}, el('b'), el('span'))))),
      el('div', {class: 'l-grid m-grid'},
        el('div', {class: 'l-parts'},
          part('pay',
            local === 'EUR' ? null : pick('cur', T('money_cur'), [['EUR', called('EUR')], [local, called(local)]], budget.cur, exchange),
            el('div', {class: 'm-two'}, field('pay', T('money_pay'), budget.pay, payHelp || null),
              pick('per', T('money_per'), pers, budget.per, (v) => { budget.per = v; }, true))),
          part('home',
            field('rent', T('money_rent'), budget.rent, from && from.town ? T('money_rent_help', {town: from.town}) : T('money_rent_help_any')),
            field('deposit', T('money_deposit'), budget.deposit ?? usual, rule
              ? [`${said(rule)} `, el('a', {href: rule.url, target: '_blank', rel: 'noopener noreferrer'}, T('plan_source', {source: S.lang === 'it' ? rule.source : rule.source_en}), newTab()), ` ${T('plan_read', {date: day(rule.checked)})} ${T('money_deposit_change')}`]
              : T('money_no_rule', {n: usual}))),
          part('life',
            field('living', T(facts.prices ? 'money_living' : 'money_living_there'), budget.living, facts.prices ? T('money_living_help', {pct: percent(facts.prices / facts.home - 1, true)}) : null),
            pick('wait', T('money_first'), WAITS.map((n) => [n, T(`money_first_${n}`)]), budget.wait, (v) => { budget.wait = Number(v); }),
            field('once', T('money_once'), budget.once))),
        el('div', {class: 'l-side'},
          el('section', {class: 'worth m-lines', 'aria-labelledby': 'm-h-before'}, el('h3', {id: 'm-h-before', text: T('money_before_h')}), el('div', {id: 'm-before'})),
          el('section', {class: 'worth m-lines', 'aria-labelledby': 'm-h-month'}, el('h3', {id: 'm-h-month', text: T('money_month_h')}), el('div', {id: 'm-month'})),
          el('div', {class: 'l-actions'},
            el('button', {type: 'button', id: 'm-copy', class: 'btn btn-light', onclick: () => copy(code, budget)}, T('money_copy')),
            from ? planButton(code, from.p, 'btn btn-light') : null,
            el('p', {id: 'l-said', class: 'small', role: 'status'})),
          el('p', {class: 'small', id: 'm-note'}))),
      el('p', {id: 'm-said', class: 'visually-hidden', role: 'status'})];
  }

  /* ---------------------------------------------------------- the account */
  // The same lines on the screen and in the copied text: [text, amount, small print].
  function lines(budget, made) {
    const {before, month} = made;
    return {
      before: before && [[T('money_l_deposit', {n: months(made.months)}), before.deposit], [T('money_l_rent'), before.rent], [T('money_l_living'), before.living],
        before.once ? [T('money_l_once'), before.once] : null, [T('money_l_total'), before.total, '', true]].filter(Boolean),
      month: month && [[T(budget.per === 'year' ? 'money_l_net_about' : 'money_l_net'), made.net], [T('money_l_month_rent'), -made.rent, month.share == null ? '' : T('money_l_share', {pct: percent(month.share)})],
        [T('money_l_month_living'), -made.living], [T(month.left < 0 ? 'money_l_short' : 'money_l_left'), Math.abs(month.left), '', true]],
    };
  }

  function draw(code, budget) {
    const facts = factsOf(code, budget), made = sum(budget, facts), {before, month} = made;
    const figure = (name, n, label) => {
      const at = $(`#m-${name}`);
      turnFlaps(at.querySelector('b'), n == null ? '––' : num(n));
      at.classList.toggle('none', n == null);
      at.querySelector('span').textContent = label;
    };
    const short = Boolean(month && month.left < 0);
    figure('total', before && before.total, T('money_f_total'));
    figure('left', month && Math.abs(month.left), T(short ? 'money_f_short' : 'money_f_left'));
    $('#m-left').classList.toggle('short', short);
    figure('again', month && month.again, T(month && month.again === 1 ? 'money_f_again_one' : 'money_f_again'));
    $('#m-again').hidden = short;

    const signed = (n) => (n < 0 ? `−${euros(-n)}` : euros(n));
    const list = (rows) => el('dl', {}, rows.map(([text, n, small, sumUp]) => el('div', {class: sumUp ? 'sum' : null}, el('dt', {}, text, small ? el('span', {class: 'small', text: small}) : null), el('dd', {text: signed(n)}))));
    const shown = lines(budget, made);
    $('#m-before').replaceChildren(...(before ? [list(shown.before), before.deposit ? el('p', {class: 'small', text: T('money_deposit_back', {amount: euros(before.deposit)})}) : null].filter(Boolean)
      : [el('p', {class: 'small', text: T('money_ask')})]));
    const own = extra(code);
    $('#m-month').replaceChildren(...(month ? [list(shown.month), short ? el('p', {class: 'm-warn', text: T(month.even > 0 ? 'money_even' : 'money_even_none', {amount: euros(month.even)})}) : null,
      own && budget.per === 'year' ? el('p', {class: 'small', text: own}) : null].filter(Boolean) : [el('p', {class: 'small', text: T(before ? 'money_ask_pay' : 'money_ask')})]));
    const estimate = facts.points && budget.per === 'year';
    $('#m-note').replaceChildren(...[estimate ? `${T('worth_note', {year: facts.year, prices: facts.prices_year})} ${T('money_twelve')}` : facts.prices ? T('money_note_prices', {prices: facts.prices_year}) : '',
      budget.cur === 'EUR' ? '' : ` ${T('money_rate', {rate: `${new Intl.NumberFormat(locale(), {maximumFractionDigits: 2}).format(facts.rate)} ${budget.cur}`})}`,
      facts.prices ? ' ' : '', facts.prices ? el('a', {href: how, target: '_blank', rel: 'noopener'}, T('worth_how'), newTab()) : null].filter(Boolean));
    $('#l-said').textContent = '';
    $('#m-copy').disabled = !before;
    // On a phone the figures scroll away with the board: the bar on top says them.
    if ($('#d-bar-in .d-bar-title')) $('#d-bar-in .d-bar-title').textContent = !before ? T('money_h', {country: country(code)}) : month ? T(short ? 'money_bar_short' : 'money_bar_left', {total: euros(before.total), left: euros(Math.abs(month.left))})
      : T('money_s_total', {amount: euros(before.total)});
    clearTimeout(draw.later);
    draw.later = setTimeout(() => { const at = $('#m-said'); if (at) at.textContent = spoken(made); }, 900);
  }

  // The result as a sentence: for the plan's card, and for who hears the page.
  function spoken(made) {
    if (!made || !made.before) return '';
    const first = T('money_s_total', {amount: euros(made.before.total)});
    return made.month ? `${first} ${T(made.month.left < 0 ? 'money_s_short' : 'money_s_left', {amount: euros(Math.abs(made.month.left))})}` : first;
  }

  async function copy(code, budget) {
    const made = sum(budget, factsOf(code, budget)), shown = lines(budget, made);
    const block = (title, rows) => (rows ? `${title}\n${rows.map(([text, n]) => `${text}: ${n < 0 ? `−${euros(-n)}` : euros(n)}`).join('\n')}` : '');
    try {
      await navigator.clipboard.writeText([T('money_h', {country: country(code)}), block(T('money_before_h'), shown.before), block(T('money_month_h'), shown.month), T('money_copied_note')].filter(Boolean).join('\n\n'));
      $('#l-said').textContent = T('money_copied');
    } catch {
      $('#l-said').textContent = T('letter_no_copy');
    }
  }

  // What the plan's screen and an offer say of it, with the button that opens it. An offer counts with its own pay.
  function card(code, from = null) {
    const line = el('p', {class: 'small', text: T('money_invite')});
    const say = () => {
      const budget = begin(code, from), result = spoken(sum(budget, factsOf(code, budget)));
      if (result) { line.className = 'm-result'; line.textContent = result; }
    };
    if (kept(code)) { if (money(code)) say(); else planner.load().then(say, () => {}); }
    return [line, el('button', {type: 'button', class: 'btn btn-light m-open', onclick: () => open(code, from)}, T(kept(code) ? 'money_again' : 'money_make'), el('span', {class: 'visually-hidden', text: `: ${country(code)}`}))];
  }

  return {open, card};
}

window.JSA_MONEY = {make, clean, read, netAt, sum};
})();
