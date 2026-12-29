/* The map of where the jobs are, drawn as departures: a route from Italy to every country that has some, the heavier the
   more it has, with the number at its end. What to draw comes from app.js, the outlines from map.js.

   JSA_ROUTES.make(host, {choose, over, text}) draws an empty map inside `host` and answers
     draw(counts, chosen)   how many jobs each country has, {FR: 539, …}, and the one chosen, or ''
     light(code)            the route to light up, while the pointer is on the country's name in the list
   `choose(code)` is called for a tap on a country with jobs, `over(code)` when a mouse enters one, '' when it leaves, and
   `text(n)` writes a number as the page does.

   The map says nothing that the list beside it does not: it is hidden from screen readers, and a tap does what the list's
   buttons do. */
(function () {
'use strict';

const MAP = window.JSA_MAP;
const HOME = 'IT', START = {x: 505, y: 715};
const PLANE = 'M22 16v-2l-8.5-5V3.5a1.5 1.5 0 0 0-3 0V9L2 14v2l8.5-2.5V19L8 20.5V22l4-1 4 1v-1.5L13.5 19v-5.5z';
const NEARLY_ALL = 0.92;        // the countries in sight hold at least this share of the jobs
const CLOSEST = 560;            // the map never shows less than this, in its own units: a country needs its neighbours
const TINY = 14;                // the size under which a country is too small for a finger
const MOVE = 420, FLIGHT = 1000;
const still = window.matchMedia('(prefers-reduced-motion: reduce)');
const ease = (t) => 1 - (1 - t) ** 3;

function node(tag, attrs, ...children) {
  const made = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) made.setAttribute(k, v);
  made.append(...children);
  return made;
}

// Every route bows to the north, as on the airlines' own maps, whichever way it goes.
function curve(code) {
  const {x, y} = MAP.countries[code];
  const dx = x - START.x, dy = y - START.y;
  const bow = dx < 0 ? 0.26 : -0.26;
  return {x, y, cx: START.x + dx / 2 - dy * bow, cy: START.y + dy / 2 + dx * bow};
}
const drawn = ({x, y, cx, cy}) => `M${START.x} ${START.y}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x} ${y}`;

// A point of the route and the way a plane there is heading.
function along({x, y, cx, cy}, t) {
  const at = (a, b, c) => (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c;
  const way = (a, b, c) => (1 - t) * (b - a) + t * (c - b);
  return {x: at(START.x, cx, x), y: at(START.y, cy, y), turn: Math.atan2(way(START.y, cy, y), way(START.x, cx, x)) * 180 / Math.PI + 90};
}

// What to show: Italy, the countries with nearly all the jobs and the one chosen, in the shape of the panel. A route to
// one of the others runs off the edge, and its country is in the list.
function frameFor(counts, chosen, shape) {
  const box = {l: 425, t: 645, r: 600, b: 850};
  const here = Object.entries(counts).filter(([code]) => MAP.countries[code]).sort((a, b) => b[1] - a[1]);
  const all = here.reduce((sum, [, n]) => sum + n, 0);
  let seen = 0;
  for (const [code, n] of here) {
    if (seen >= all * NEARLY_ALL && code !== chosen) continue;
    seen += n;
    const {x, y, size} = MAP.countries[code];
    const half = Math.min(size * 0.5, 60);
    Object.assign(box, {l: Math.min(box.l, x - half), t: Math.min(box.t, y - half - 30), r: Math.max(box.r, x + half), b: Math.max(box.b, y + half)});
  }
  const w = Math.min(Math.max(box.r - box.l + 50, (box.b - box.t + 40) * shape, CLOSEST), MAP.height * shape);
  const h = w / shape;
  // Wider than the map is drawn, it is all sea that is added, on the west.
  const x = w > MAP.width ? MAP.width - w : Math.min(Math.max((box.l + box.r - w) / 2, 0), MAP.width - w);
  return {x, y: Math.min(Math.max((box.t + box.b - h) / 2, 0), MAP.height - h), w, h};
}

function make(host, {choose, over, text}) {
  const lands = new Map(), routes = new Map();
  const lines = node('g', {class: 'routes'}), flight = node('g', {class: 'flight'});
  const start = node('circle', {class: 'start', cx: START.x, cy: START.y, r: 8});
  const ground = node('g', {});
  const svg = node('svg', {focusable: 'false', preserveAspectRatio: 'xMidYMid slice'}, node('path', {class: 'around', d: MAP.around}), ground, lines, start, flight);
  const layer = document.createElement('div');
  layer.className = 'map-counts';
  let counts = {}, chosen = '', frame = null, turn = 0, plane = null;

  const alive = (code) => counts[code] > 0 || code === chosen;
  const tap = (code) => { if (alive(code)) choose(code); };
  // Where there is no mouse the browser makes one up after a tap, where the finger was, and the map has moved under it by then.
  const hovers = window.matchMedia('(hover: hover)');
  const enter = (code, e) => { if (hovers.matches && e.pointerType === 'mouse' && alive(code)) { light(code); over(code); } };
  const leave = () => { light(''); over(''); };
  const listen = (el, code) => {
    el.addEventListener('click', () => tap(code));
    el.addEventListener('pointerenter', (e) => enter(code, e));
    el.addEventListener('pointerleave', leave);
  };

  for (const [code, c] of Object.entries(MAP.countries)) {
    const land = node('g', {class: 'land', 'data-code': code}, node('path', {d: c.d}));
    if (c.size < TINY) land.append(node('circle', {cx: c.x, cy: c.y, r: 16}));
    if (code === HOME) land.classList.add('home');
    listen(land, code);
    lands.set(code, land);
    ground.append(land);
  }
  host.replaceChildren(svg, layer);

  function light(code) {
    for (const [c, route] of routes) route.classList.toggle('lit', c === code && hovers.matches);
  }

  // The lines keep their weight on the screen however much of the map is in sight.
  function look(to) {
    frame = to;
    svg.setAttribute('viewBox', [to.x, to.y, to.w, to.h].map((v) => v.toFixed(1)).join(' '));
    const unit = to.w / (host.clientWidth || 1);
    const most = Math.max(1, ...[...routes.keys()].map((code) => counts[code] || 0));
    for (const [code, route] of routes) {
      route.children[0].setAttribute('stroke-width', ((1.25 + 3.25 * Math.sqrt((counts[code] || 0) / most)) * unit).toFixed(2));
      route.children[1].setAttribute('r', (3.2 * unit).toFixed(2));
    }
    start.setAttribute('r', (5 * unit).toFixed(2));
    start.setAttribute('stroke-width', (2.5 * unit).toFixed(2));
    if (!plane) return;
    const [line, end, craft] = flight.children;
    line.setAttribute('stroke-width', (3.5 * unit).toFixed(2));
    end.setAttribute('r', (5 * unit).toFixed(2));
    const {x, y, turn: way} = along(plane.route, plane.at);
    craft.setAttribute('transform', `translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${way.toFixed(1)}) scale(${(1.15 * unit).toFixed(3)}) translate(-12 -12)`);
    // To a country next door there is no room for it.
    craft.classList.toggle('grounded', Math.hypot(plane.route.x - START.x, plane.route.y - START.y) / unit < 64);
  }

  // The map and the plane move once, together, when something changed; the numbers come back when they stop.
  function go(to, fly) {
    const mine = turn += 1;
    const from = frame;
    const move = from && !still.matches && ['x', 'y', 'w', 'h'].some((k) => Math.abs(from[k] - to[k]) > 1);
    const lift = fly && !still.matches;
    if (plane) plane.at = lift ? 0 : 0.5;
    if (!move && !lift) { host.classList.remove('moving'); look(to); label(); return; }
    host.classList.toggle('moving', Boolean(move));
    if (!move) { look(to); label(); }
    const began = performance.now();
    const tick = (now) => {
      if (mine !== turn) return;
      const past = Math.max(0, now - began);
      const m = move ? ease(Math.min(1, past / MOVE)) : 1;
      if (lift && plane) plane.at = 0.5 * ease(Math.min(1, past / FLIGHT));
      look(m < 1 ? Object.fromEntries(Object.keys(to).map((k) => [k, from[k] + (to[k] - from[k]) * m])) : to);
      if (m === 1 && host.classList.contains('moving')) { host.classList.remove('moving'); label(); }
      if (m < 1 || (lift && past < FLIGHT)) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  // The numbers, the chosen country's first and then the largest, each beside its point where it covers nothing.
  function label() {
    layer.replaceChildren();
    const width = host.clientWidth, height = host.clientHeight;
    if (!width || !frame) return;
    const unit = frame.w / width;
    const at = ({x, y}) => ({x: (x - frame.x) / unit, y: (y - frame.y) / unit});
    const around = ({x, y}, r) => ({l: x - r, t: y - r, r: x + r, b: y + r});
    const taken = [around(at(START), 7)];
    if (plane && !flight.children[2].classList.contains('grounded')) taken.push(around(at(along(plane.route, 0.5)), 13));
    const order = Object.entries(counts).filter(([code, n]) => n > 0 && MAP.countries[code]).sort((a, b) => (b[0] === chosen) - (a[0] === chosen) || b[1] - a[1]);
    for (const [code, n] of order) {
      const said = text(n), on = code === chosen;
      const h = on ? 26 : 22, w = said.length * (on ? 9.4 : 8.2) + 12;
      const p = at(code === HOME ? {x: 520, y: 778} : MAP.countries[code]);
      const ways = code === HOME ? [[0, 0]] : [[0, -(h / 2 + 8)], [w / 2 + 8, 0], [-(w / 2 + 8), 0], [0, h / 2 + 8]];
      const spot = ways.map(([dx, dy]) => ({l: p.x + dx - w / 2, t: p.y + dy - h / 2, r: p.x + dx + w / 2, b: p.y + dy + h / 2}))
        .find((q) => q.l > 3 && q.t > 3 && q.r < width - 3 && q.b < height - 3 && !taken.some((o) => q.l < o.r + 2 && q.r > o.l - 2 && q.t < o.b + 2 && q.b > o.t - 2));
      if (!spot) continue;
      taken.push(spot);
      const tag = document.createElement('span');
      tag.textContent = said;
      tag.dataset.code = code;
      tag.classList.toggle('on', on);
      Object.assign(tag.style, {left: `${spot.l}px`, top: `${spot.t}px`, width: `${w}px`});
      listen(tag, code);
      layer.append(tag);
    }
  }

  function draw(now, pick) {
    const fly = pick !== chosen;
    counts = now;
    chosen = pick;
    for (const [code, land] of lands) {
      land.classList.toggle('live', alive(code));
      land.classList.toggle('on', code === chosen);
    }
    // Its outline lies over its neighbours'.
    if (lands.has(chosen) && ground.lastChild !== lands.get(chosen)) ground.append(lands.get(chosen));
    for (const [code, route] of routes) if (!(counts[code] > 0)) { route.remove(); routes.delete(code); }
    for (const code of Object.keys(counts)) {
      if (!(counts[code] > 0) || code === HOME || !MAP.countries[code] || routes.has(code)) continue;
      const way = curve(code);
      const route = node('g', {class: 'route new', 'data-code': code}, node('path', {d: drawn(way), pathLength: 1}), node('circle', {cx: way.x, cy: way.y}));
      route.addEventListener('animationend', (e) => { if (e.target === route.children[1]) route.classList.remove('new'); });
      routes.set(code, route);
      lines.append(route);
    }
    if (fly) {
      plane = null;
      flight.replaceChildren();
      if (chosen !== HOME && lands.has(chosen)) {
        plane = {route: curve(chosen), at: 0.5};
        flight.append(node('path', {class: 'way', d: drawn(plane.route), pathLength: 1}), node('circle', {class: 'end', cx: plane.route.x, cy: plane.route.y}),
          node('path', {class: 'plane', d: PLANE}));
      }
    }
    fit(fly);
  }

  function fit(fly = false) {
    if (host.clientWidth && host.clientHeight) go(frameFor(counts, chosen, host.clientWidth / host.clientHeight), fly);
  }

  // Unfolded on a phone, or in a window made narrower.
  let was = '';
  new ResizeObserver(() => {
    const size = `${host.clientWidth}x${host.clientHeight}`;
    if (size === was) return;
    was = size;
    frame = null;
    fit();
  }).observe(host);

  return {draw, light};
}

window.JSA_ROUTES = {make};
}());
