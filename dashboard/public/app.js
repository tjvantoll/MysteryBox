import { lineChart } from './chart.js';

const REFRESH_MS = 60_000;
const MINUTE = 60_000;
const MAX_READING_ROWS = 500;

const EVENT_NAMES = { delivery: 'Mail delivered', collected: 'Mail collected', opened: 'Door opened, nothing changed' };
const SETTINGS = [
  ['empty_mm', 'Distance to the empty box floor', 'mm'],
  ['mail_mm', 'How much closer counts as mail', 'mm'],
  ['motion_mg', 'Door motion threshold', 'mg'],
  ['report_mins', 'Time between condition reports', 'min'],
  ['hot_c', 'Heat alert', '°C'],
  ['damp_rh', 'Damp alert', '%'],
];

const $ = (id) => document.getElementById(id);
const isNumber = Number.isFinite;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const dateTime = new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const when = (e) => (e.approx ? 'about ' : '') + dateTime.format(e.time);
const withUnit = (v, unit, digits = 0) => (isNumber(v) ? `${v.toFixed(digits)} ${unit}` : '–');

function ago(ms) {
  const mins = Math.max(0, Math.round((Date.now() - ms) / MINUTE));
  const format = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });
  if (mins < 1) return 'just now';
  if (mins < 60) return format.format(-mins, 'minute');
  if (mins < 48 * 60) return format.format(-Math.round(mins / 60), 'hour');
  return format.format(-Math.round(mins / 1440), 'day');
}

function fillTable(id, rows, emptyText) {
  const table = $(id);
  const columns = [...table.tHead.rows[0].cells];
  const body = table.tBodies[0];
  if (!rows.length) {
    const cell = el('td', emptyText, 'empty');
    cell.colSpan = columns.length;
    const row = el('tr');
    row.append(cell);
    body.replaceChildren(row);
    return;
  }
  body.replaceChildren(...rows.map((cells) => {
    const row = el('tr');
    row.append(...cells.map((c, i) => el('td', c, columns[i].className)));
    return row;
  }));
}

function renderState({ device, latest }) {
  if (!device) {
    $('state').textContent = 'No mailbox yet';
    $('state-detail').textContent = 'This Notehub project has no devices.';
  } else if (!latest) {
    $('state').textContent = 'Nothing reported yet';
    $('state-detail').textContent = 'This mailbox has not sent any mail or condition events.';
  } else {
    $('state').textContent = latest.mail ? 'You’ve got mail' : 'The box is empty';
    const why = latest.type === 'mail' ? EVENT_NAMES[latest.event] ?? latest.event : 'Last condition report';
    $('state-detail').textContent = `${why}, ${when(latest)} (${ago(latest.time)}).`;
  }
}

function renderStats({ device, events, settings }) {
  const mail = events.filter((e) => e.type === 'mail');
  const count = (name) => mail.filter((e) => e.event === name).length;
  const reading = events.findLast((e) => e.type === 'conditions');
  const quiet = device.lastActivity && Date.now() - device.lastActivity > Math.max(60, 3 * settings.report_mins.value) * MINUTE;
  const stats = [
    ['Deliveries', count('delivery')],
    ['Collections', count('collected')],
    ['Other door openings', count('opened')],
    ['Temperature', withUnit(reading?.temp, '°C', 1), reading?.hot && '⚠ Too hot'],
    ['Humidity', withUnit(reading?.humidity, '%'), reading?.damp && '⚠ Damp'],
    ['Last contact', device.lastActivity ? ago(device.lastActivity) : 'never', quiet && '⚠ Overdue'],
  ];
  $('stats').replaceChildren(...stats.map(([label, value, warning]) => {
    const item = el('div');
    const dd = el('dd', value);
    if (warning) dd.append(el('small', warning));
    item.append(el('dt', label), dd);
    return item;
  }));
}

function renderCharts({ events, settings, from, to }) {
  const conditions = events.filter((e) => e.type === 'conditions');
  const maxGap = Math.max(60, 3 * settings.report_mins.value) * MINUTE;
  const describe = (p) => el('span', [p.event && (EVENT_NAMES[p.event] ?? p.event), when(p)].filter(Boolean).join(', '));
  const series = (list, field) => list.filter((e) => isNumber(e[field])).map((e) => ({ ...e, value: e[field] }));
  const { hot_c: hot, damp_rh: damp } = settings;

  const charts = [
    { title: 'Temperature (°C)', note: `Heat alert at ${hot.value} °C.`, points: series(conditions, 'temp'), unit: '°C', digits: 1, minSpan: 4, limit: { name: 'Heat alert', value: hot.value } },
    { title: 'Humidity (%)', note: `Damp alert at ${damp.value} %.`, points: series(conditions, 'humidity'), unit: '%', minSpan: 10, limit: { name: 'Damp alert', value: damp.value } },
    { title: 'Distance to whatever is in the box (mm)', note: 'Shorter means something is in the box.', points: series(events, 'distanceMm'), unit: 'mm', minSpan: 50, zero: true, legend: true },
  ];
  const root = $('charts');
  while (root.children.length < charts.length) root.append(el('div', null, 'chart'));
  charts.forEach(({ note, legend, ...options }, i) => {
    const box = root.children[i];
    if (options.points.length) lineChart(box, { ...options, from, to, maxGap, describe });
    else box.replaceChildren(el('h3', options.title), el('p', 'No readings in this time range.', 'empty'));
    const line = el('p', note, 'note');
    if (legend) line.append(el('span', null, 'key line'), 'Distance', el('span', null, 'key dot'), 'Mail event');
    box.querySelector('h3').after(line);
  });
}

function renderTables({ events, settings }) {
  const newest = events.toReversed();
  fillTable('events', newest.filter((e) => e.type === 'mail').map((e) => [
    when(e), EVENT_NAMES[e.event] ?? e.event, e.mail ? 'Mail' : 'Empty',
    withUnit(e.distanceMm, 'mm'), withUnit(e.emptyMm, 'mm'), e.door ? 'Yes' : 'No',
  ]), 'No mail activity in this time range.');

  const shown = newest.slice(0, MAX_READING_ROWS);
  $('readings-note').textContent = newest.length > shown.length
    ? `The newest ${shown.length} of ${newest.length} readings.` : `${newest.length} readings, newest first.`;
  fillTable('readings', shown.map((e) => [
    when(e), withUnit(e.temp, '°C', 1), withUnit(e.humidity, '%', 1), withUnit(e.distanceMm, 'mm'), e.mail ? 'Yes' : 'No',
    [e.hot && 'Too hot', e.damp && 'Damp'].filter(Boolean).join(', ') || '–',
  ]), 'No readings in this time range.');

  fillTable('settings', SETTINGS.map(([name, label, unit]) => {
    const { value, isDefault } = settings[name];
    return [label, name, value == null ? 'Measured at power-up' : `${value} ${unit}`, isDefault ? 'Firmware default' : 'Notehub'];
  }));
}

let data = null;
let request = 0;

function render() {
  renderState(data);
  $('main').hidden = !data.device;
  if (!data.device) return;
  $('device-label').hidden = data.devices.length < 2;
  $('device').replaceChildren(...data.devices.map((d) => new Option(d.location ? `${d.location} (${d.name})` : d.name, d.uid, false, d.uid === data.device.uid)));
  $('truncated').hidden = !data.truncated;
  renderStats(data);
  renderCharts(data);
  renderTables(data);
  const { name, location } = data.device;
  $('updated').textContent = `${name}${location ? `, ${location}` : ''}. Updated ${dateTime.format(data.to)}.`;
}

async function load() {
  const id = ++request;
  const params = new URLSearchParams({ hours: document.querySelector('[name=hours]:checked').value });
  if ($('device').value) params.set('device', $('device').value);
  $('main').classList.add('loading');
  try {
    const res = await fetch(`/api/dashboard?${params}`);
    const body = await res.json();
    if (id !== request) return; // a newer request has started
    if (!res.ok) throw new Error(body.error);
    data = body;
    $('error').hidden = true;
    render();
  } catch (err) {
    if (id !== request) return;
    console.error(err);
    $('error').textContent = err instanceof TypeError ? 'Could not reach the dashboard server. Is it still running?' : err.message;
    $('error').hidden = false;
    if (!data) $('state').textContent = 'Can’t check the mailbox';
  } finally {
    if (id === request) $('main').classList.remove('loading');
  }
}

$('range').addEventListener('change', load);
$('device').addEventListener('change', load);
$('refresh').addEventListener('click', load);
setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);

let lastWidth = 0;
new ResizeObserver(([entry]) => {
  if (data?.device && entry.contentRect.width !== lastWidth) renderCharts(data);
  lastWidth = entry.contentRect.width;
}).observe($('charts'));

load();
