// A small time-series line chart in SVG: one series, optional event dots and
// an optional dashed limit line.

const NS = 'http://www.w3.org/2000/svg';
const HEIGHT = 180;
const M = { top: 12, right: 16, bottom: 26, left: 48 };
const HOUR = 3_600_000;

function svgEl(name, attrs, text) {
  const node = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}

function niceTicks(min, max, count = 4) {
  const raw = (max - min) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].find((m) => m * mag >= raw) * mag;
  const ticks = [];
  for (let i = Math.floor(min / step); i <= Math.ceil(max / step); i++) ticks.push(+(i * step).toFixed(6));
  return ticks;
}

// Ticks on local clock hours or local midnights.
function timeTicks(from, to, width) {
  const room = Math.max(2, Math.floor(width / 90));
  const hours = (to - from) / HOUR;
  const step = [0.25, 0.5, 1, 2, 3, 6, 12, 24, 48, 72, 120, 168, 240].find((h) => hours / h <= room) ?? 360;
  const ticks = [];
  const d = new Date(from);
  d.setHours(0, 0, 0, 0);
  while (+d <= to) {
    if (+d >= from) ticks.push(+d);
    if (step >= 24) d.setDate(d.getDate() + step / 24);
    else d.setMinutes(d.getMinutes() + step * 60);
  }
  const format = new Intl.DateTimeFormat(undefined, step >= 24 ? { month: 'short', day: 'numeric' } : step >= 1 ? { hour: 'numeric' } : { hour: 'numeric', minute: '2-digit' });
  return ticks.map((t) => ({ t, label: format.format(t) }));
}

// points: [{ time, value, event? }], sorted by time.
// maxGap: a longer silence breaks the line, so missing data isn't drawn over.
export function lineChart(el, { title, points, from, to, unit, digits = 0, minSpan, zero, limit, maxGap, describe }) {
  el.replaceChildren();
  const width = Math.max(260, el.clientWidth);
  const values = points.map((p) => p.value);
  let lo = zero ? 0 : Math.min(...values);
  let hi = Math.max(...values);
  // Draw the limit only when readings get near it; far away it would
  // flatten the line. The chart's note always states it.
  const showLimit = limit && hi >= limit.value * 0.8;
  if (showLimit) hi = Math.max(hi, limit.value);
  if (hi - lo < minSpan) {
    const pad = (minSpan - (hi - lo)) / 2;
    if (!zero) lo -= pad;
    hi += zero ? pad * 2 : pad;
  }
  const yTicks = niceTicks(lo, hi);
  lo = yTicks[0];
  hi = yTicks.at(-1);

  const x = (t) => M.left + ((t - from) / (to - from)) * (width - M.left - M.right);
  const y = (v) => HEIGHT - M.bottom - ((v - lo) / (hi - lo)) * (HEIGHT - M.top - M.bottom);
  const svg = svgEl('svg', {
    viewBox: `0 0 ${width} ${HEIGHT}`, tabindex: 0, role: 'img',
    'aria-label': `${title}: ${points.length} readings, latest ${values.at(-1).toFixed(digits)} ${unit}. Use the arrow keys to step through them.`,
  });

  for (const v of yTicks) {
    svg.append(
      svgEl('line', { class: 'grid', x1: M.left, x2: width - M.right, y1: y(v), y2: y(v) }),
      svgEl('text', { x: M.left - 8, y: y(v) + 4, 'text-anchor': 'end' }, v.toLocaleString()),
    );
  }
  for (const { t, label } of timeTicks(from, to, width - M.left - M.right)) {
    if (x(t) < M.left + 14 || x(t) > width - 24) continue;
    svg.append(svgEl('text', { x: x(t), y: HEIGHT - 6, 'text-anchor': 'middle' }, label));
  }
  if (showLimit) {
    svg.append(svgEl('line', { class: 'limit', x1: M.left, x2: width - M.right, y1: y(limit.value), y2: y(limit.value) }));
  }

  const runs = [];
  points.forEach((p, i) => {
    if (i === 0 || p.time - points[i - 1].time > maxGap) runs.push([]);
    runs.at(-1).push(p);
  });
  for (const run of runs) {
    if (run.length > 1) {
      svg.append(svgEl('path', { class: 'series', d: 'M' + run.map((p) => `${x(p.time).toFixed(1)},${y(p.value).toFixed(1)}`).join('L') }));
    } else {
      svg.append(svgEl('circle', { class: 'point', cx: x(run[0].time), cy: y(run[0].value), r: 5 }));
    }
  }
  for (const p of points) {
    if (p.event) svg.append(svgEl('circle', { class: 'event', cx: x(p.time), cy: y(p.value), r: 6 }));
  }

  // On top of the data, with a halo, so the line can't hide it.
  if (showLimit) {
    svg.append(svgEl('text', { class: 'limit-label', x: width - M.right, y: y(limit.value) - 5, 'text-anchor': 'end' }, `${limit.name} ${limit.value} ${unit}`));
  }

  const cross = svgEl('line', { class: 'cross', y1: M.top, y2: HEIGHT - M.bottom, visibility: 'hidden' });
  svg.append(cross);
  const tip = document.createElement('div');
  tip.className = 'tip';
  tip.hidden = true;
  const head = document.createElement('h3');
  head.textContent = title;
  el.append(head, svg, tip);

  let current = points.length - 1;
  const show = (i) => {
    current = Math.min(points.length - 1, Math.max(0, i));
    const p = points[current];
    const px = x(p.time);
    cross.setAttribute('x1', px);
    cross.setAttribute('x2', px);
    cross.setAttribute('visibility', 'visible');
    const strong = document.createElement('strong');
    strong.textContent = `${p.value.toFixed(digits)} ${unit}`;
    tip.replaceChildren(strong, describe(p));
    tip.hidden = false;
    tip.style.left = `${Math.max(0, px + 12 + tip.offsetWidth > width ? px - 12 - tip.offsetWidth : px + 12)}px`;
  };
  const hide = () => {
    tip.hidden = true;
    cross.setAttribute('visibility', 'hidden');
  };
  svg.addEventListener('pointermove', (e) => {
    const px = e.clientX - svg.getBoundingClientRect().left;
    let best = 0;
    points.forEach((p, i) => { if (Math.abs(x(p.time) - px) < Math.abs(x(points[best].time) - px)) best = i; });
    show(best);
  });
  svg.addEventListener('pointerleave', hide);
  svg.addEventListener('focus', () => { if (svg.matches(':focus-visible')) show(current); });
  svg.addEventListener('blur', hide);
  svg.addEventListener('keydown', (e) => {
    const next = { ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: points.length - 1 }[e.key];
    if (next == null) return;
    e.preventDefault();
    show(next);
  });
}
