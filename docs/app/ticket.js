/* The ticket of an offer: one posting drawn as a departure ticket, an image to send to a friend. It holds what the posting
   says and nothing of who sends it: no CV, no score, no search. Drawn here, on the person's own device, with the site's
   Archivo, in units of a poster 590 wide and four by five; every word on it comes ready from app.js, in the page's language.

   JSA_TICKET.draw(canvas, facts) with facts = {
     id,                        the posting's, which gives each ticket its own bars
     from, to,                  two country codes, "IT" and "LT"; or `word`, one board across: "ITALIA", "REMOTO"
     title, line,               the job; the company and where
     pay, worth,                {label, amount, unit}, or null
     cells,                     up to three [label, value]
     name, tagline, address     the site, at the foot
   } */
(function () {
'use strict';

const W = 590, H = 737.5, SCALE = 1080 / W;
const FACE = 'Archivo, "Helvetica Neue", Arial, sans-serif';
const RED = '#D7261E', BOARD = '#1C2026', INK = '#121519', BODY = '#3E464F', MUTED = '#5E6670';
const WIDE = 478, PAD = 28, INNER = WIDE - 2 * PAD, LEFT = (W - WIDE) / 2;
const TOP = 26, BOTTOM = 50;                    // the red left above the ticket, and under it with the address in it
const PLANE = 'M22 16v-2l-8.5-5V3.5a1.5 1.5 0 0 0-3 0V9L2 14v2l8.5-2.5V19L8 20.5V22l4-1 4 1v-1.5L13.5 19v-5.5z';

const font = (weight, size, condensed = false) => `${weight} ${condensed ? 'condensed ' : ''}${size}px ${FACE}`;

// The two files Archivo comes in, latin and the rest of Europe, are asked for by the letters that need them.
async function ready(facts) {
  const words = [facts.title, facts.line, facts.word, facts.name, facts.tagline, ...[facts.pay, facts.worth].flatMap((x) => (x ? Object.values(x) : [])), ...facts.cells.flat()].join(' ');
  await Promise.all([font(800, 44, true), font(400, 19), font(700, 19)].map((f) => document.fonts.load(f, words).catch(() => [])));
}

function setText(ctx, look, colour, align = 'left') {
  ctx.font = look;
  ctx.fillStyle = colour;
  ctx.textAlign = align;
  ctx.textBaseline = 'alphabetic';
}

// Words into lines no wider than this; what does not fit in the last one ends with an ellipsis. A word wider than a line
// ("Softwareentwicklungsingenieur") is broken where the line ends.
function wrapped(ctx, text, width, most) {
  const lines = [];
  let line = '';
  for (const word of String(text).split(/\s+/).filter(Boolean)) {
    const longer = line ? `${line} ${word}` : word;
    if (ctx.measureText(longer).width <= width) { line = longer; continue; }
    if (line) lines.push(line);
    line = word;
    while (ctx.measureText(line).width > width && line.length > 1) {
      let cut = line.length - 1;
      while (cut > 1 && ctx.measureText(`${line.slice(0, cut)}-`).width > width) cut -= 1;
      lines.push(`${line.slice(0, cut)}-`);
      line = line.slice(cut);
    }
  }
  if (line) lines.push(line);
  if (lines.length <= most) return {lines, cut: false};
  let last = lines[most - 1];
  while (last && ctx.measureText(`${last}…`).width > width) last = last.slice(0, -1).trimEnd();
  return {lines: [...lines.slice(0, most - 1), `${last.replace(/[-,;:(/|–]+$/, '').trimEnd()}…`], cut: true};
}

// The largest size at which the title is whole: short titles stand large, long ones take three lines.
function titleOf(ctx, text, room) {
  let found = null;
  for (const [size, most] of [[52, 2], [44, 2], [38, 3], [33, 3], [28, 3]]) {
    ctx.font = font(800, size, true);
    found = {size, ...wrapped(ctx, text, INNER, most)};
    const broken = found.lines.some((line) => line.endsWith('-') && !text.includes(line));
    if (!found.cut && !broken && found.lines.length * size <= room) break;
  }
  return found;
}

function flap(ctx, ch, x, y, w, h) {
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, w * 0.16);
  ctx.clip();
  ctx.fillStyle = '#2B3038'; ctx.fillRect(x, y, w, h / 2);
  ctx.fillStyle = '#252A31'; ctx.fillRect(x, y + h / 2, w, h / 2);
  ctx.fillStyle = '#111418'; ctx.fillRect(x, y + h / 2 - Math.max(1, h * 0.018), w, Math.max(2, h * 0.036));
  setText(ctx, font(700, h * 0.73, true), '#F4F4F1', 'center');
  ctx.fillText(ch, x + w / 2, y + h * 0.755);
  ctx.restore();
}

function flaps(ctx, word, x, y, w, h, gap) {
  [...word].forEach((ch, i) => { if (ch !== ' ') flap(ctx, ch, x + i * (w + gap), y, w, h); });
}

// From here to there, on the big flaps of the board; or a name across it, as large as it goes: a long one of more words
// ("United Kingdom") on two rows.
function board(ctx, facts, x, y) {
  const h = 112, w = 74, gap = 5;
  if (facts.word) {
    const word = facts.word.toUpperCase(), split = [...word].length > 11 ? word.indexOf(' ') : -1;
    const rows = split > 0 ? [word.slice(0, split), word.slice(split + 1)] : [word];
    const n = Math.max(...rows.map((row) => [...row].length));
    const high = Math.min((h - (rows.length - 1) * 8) / rows.length, (INNER - (n - 1) * gap) / n * 1.62), wide = Math.min(w, high / (rows.length > 1 ? 1.2 : 1.51));
    rows.forEach((row, i) => {
      const m = [...row].length;
      flaps(ctx, row, x + (INNER - m * wide - (m - 1) * gap) / 2, y + (h - rows.length * high - (rows.length - 1) * 8) / 2 + i * (high + 8), wide, high, gap);
    });
    return;
  }
  const pair = 2 * w + gap;
  flaps(ctx, facts.from, x, y, w, h, gap);
  flaps(ctx, facts.to, x + INNER - pair, y, w, h, gap);
  const from = x + pair + 14, to = x + INNER - pair - 14, mid = (from + to) / 2, line = y + h / 2;
  ctx.save();
  ctx.strokeStyle = '#7A838D';
  ctx.lineWidth = 3;
  ctx.setLineDash([3, 3]);
  ctx.beginPath();
  ctx.moveTo(from, line); ctx.lineTo(mid - 25, line);
  ctx.moveTo(mid + 25, line); ctx.lineTo(to, line);
  ctx.stroke();
  ctx.translate(mid, line);
  ctx.rotate(Math.PI / 2);
  ctx.scale(38 / 24, 38 / 24);
  ctx.translate(-12, -12);
  ctx.fillStyle = '#FF7D6B';
  ctx.fill(new Path2D(PLANE));
  ctx.restore();
}

// Bars of its own for every posting, always the same for the same one. They are a drawing: there is nothing to scan.
function bars(ctx, id, x, y, h) {
  let seed = [...String(id)].reduce((sum, ch) => Math.imul(sum ^ ch.charCodeAt(0), 16777619) >>> 0, 2166136261);
  const next = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
  const widths = Array.from({length: 52}, () => 2 + Math.floor(next() * next() * 6));
  const gaps = widths.slice(1).map(() => 2 + Math.floor(next() * 3));
  const total = (list) => list.reduce((a, b) => a + b, 0);
  const stretch = (INNER - total(widths)) / total(gaps);
  ctx.fillStyle = INK;
  let at = x;
  widths.forEach((w, i) => { ctx.fillRect(at, y, w, h); at += w + (gaps[i] || 0) * stretch; });
}

// The mark of the site (docs/brand/mark.svg), drawn rather than fetched.
function mark(ctx, x, y, size) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(size / 40, size / 40);
  ctx.fillStyle = '#2E343D'; ctx.fill(new Path2D('M9 2h22a7 7 0 0 1 7 7v10.3H2V9a7 7 0 0 1 7-7z'));
  ctx.fillStyle = '#1C2026'; ctx.fill(new Path2D('M2 20.7h36V31a7 7 0 0 1-7 7H9a7 7 0 0 1-7-7z'));
  ctx.fillStyle = '#F4F4F1'; ctx.fill(new Path2D('M12.2 31.5 18 8.5h4l5.8 23h-4.1l-1.2-5h-5l-1.2 5zm5.6-8.6h4.4L20 14.6z'), 'evenodd');
  ctx.fillStyle = '#111418'; ctx.fillRect(2, 19.3, 36, 1.4);
  ctx.fillStyle = RED;
  for (const at of [0, 36]) { ctx.beginPath(); ctx.roundRect(at, 17.5, 4, 5, 1.2); ctx.fill(); }
  ctx.restore();
}

// A figure as large as its half of the ticket lets it be.
function figure(ctx, {label, amount, unit}, x, y, width, colour) {
  setText(ctx, font(400, 15), MUTED);
  ctx.fillText(label, x, y + 15);
  let size = 30;
  do { ctx.font = font(800, size, true); size -= 1; } while (size > 18 && ctx.measureText(amount).width > width);
  ctx.fillStyle = colour;
  ctx.fillText(amount, x, y + 49);
  setText(ctx, font(400, 14), MUTED);
  ctx.fillText(unit, x, y + 71);
}

async function draw(canvas, facts) {
  await ready(facts);
  canvas.width = Math.round(W * SCALE);
  canvas.height = Math.round(H * SCALE);
  const ctx = canvas.getContext('2d');
  ctx.scale(SCALE, SCALE);
  ctx.fillStyle = RED;
  ctx.fillRect(0, 0, W, H);

  // How high it is, before it is drawn: the title takes what the rest leaves.
  const head = 168, stub = 150;
  const cells = facts.cells.slice(0, 3);
  const rest = 24 + (facts.pay ? 98 : 0) + (cells.length ? 66 : 0) + 26;
  const room = H - TOP - BOTTOM - head - stub - rest - 8;
  const title = titleOf(ctx, facts.title, room - 27);
  ctx.font = font(400, 19);
  const under = wrapped(ctx, facts.line, INNER, title.lines.length * title.size + 54 <= room ? 2 : 1).lines;
  const middle = rest + title.lines.length * title.size + 8 + under.length * 27;
  const high = head + middle + stub;
  const y = TOP + (H - TOP - BOTTOM - high) / 2, x = LEFT + PAD, tear = y + head + middle;
  // One with less to say is drawn a little larger, not lost in the red.
  const larger = Math.min(1.1, (H - TOP - BOTTOM) / high);
  ctx.save();
  ctx.translate(W / 2, y + high / 2);
  ctx.scale(larger, larger);
  ctx.translate(-W / 2, -y - high / 2);

  // White paper with a graphite head, and a half-circle bitten out of each side where it tears.
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(LEFT, y, WIDE, high, 26);
  ctx.clip();
  ctx.fillStyle = '#FFFFFF'; ctx.fillRect(LEFT, y, WIDE, high);
  ctx.fillStyle = BOARD; ctx.fillRect(LEFT, y, WIDE, head);
  ctx.restore();
  ctx.fillStyle = RED;
  for (const side of [LEFT, LEFT + WIDE]) { ctx.beginPath(); ctx.arc(side, tear, 18, 0, 2 * Math.PI); ctx.fill(); }
  ctx.strokeStyle = '#C3C9D0';
  ctx.lineWidth = 3;
  ctx.setLineDash([9, 5]);
  ctx.beginPath(); ctx.moveTo(LEFT + 20, tear); ctx.lineTo(LEFT + WIDE - 20, tear); ctx.stroke();
  ctx.setLineDash([]);

  board(ctx, facts, x, y + PAD);

  let at = y + head + 24;
  setText(ctx, font(800, title.size, true), INK);
  for (const line of title.lines) { ctx.fillText(line, x, at + title.size * 0.84); at += title.size; }
  at += 8;
  setText(ctx, font(400, 19), BODY);
  for (const line of under) { ctx.fillText(line, x, at + 20); at += 27; }
  if (facts.pay) {
    at += 22;
    const half = (INNER - 16) / 2;
    figure(ctx, facts.pay, x, at, facts.worth ? half : INNER, INK);
    if (facts.worth) figure(ctx, facts.worth, x + half + 16, at, half, RED);
    at += 76;
  }
  if (cells.length) {
    at += 18;
    const third = INNER / 3;
    cells.forEach(([label, value], i) => {
      setText(ctx, font(400, 15), MUTED);
      ctx.fillText(label, x + i * third, at + 15);
      setText(ctx, font(700, 19), INK);
      ctx.fillText(wrapped(ctx, value, third - 8, 1).lines[0], x + i * third, at + 41);
    });
  }

  bars(ctx, facts.id, x, tear + 23, 58);
  mark(ctx, x, tear + 97, 28);
  setText(ctx, font(700, 21, true), INK);
  ctx.fillText(facts.name, x + 38, tear + 118);
  setText(ctx, font(400, 15), MUTED, 'right');
  ctx.fillText(facts.tagline, x + INNER, tear + 116);
  ctx.restore();
  setText(ctx, font(600, 15), '#FFFFFF', 'center');
  ctx.fillText(facts.address, W / 2, H - 20);
}

window.JSA_TICKET = {draw};
})();
