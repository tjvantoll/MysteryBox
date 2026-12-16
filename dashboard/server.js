// Letter Know dashboard server. Serves public/ and proxies the few Notehub API
// calls the page needs, so the Notehub token never reaches the browser.

import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { extname, join, normalize, sep } from 'node:path';

const envFile = join(import.meta.dirname, '.env');
if (existsSync(envFile)) process.loadEnvFile(envFile);

const API = 'https://api.notefile.net/v1';
const PROJECT = process.env.NOTEHUB_PROJECT_UID || 'app:a3e1c773-da1b-4cf9-8d13-32a0575b1e44';
const TOKEN = process.env.NOTEHUB_TOKEN;
const PORT = Number(process.env.PORT) || 8090;
const PUBLIC = join(import.meta.dirname, 'public');

const MAIL = 'mail.qo';
const CONDITIONS = 'conditions.qo';
const RANGES = [1, 24, 168, 720]; // hours
const PAGE_SIZE = 5000;
const MAX_PAGES = 5;

// Body fields are named one by one: selectFields=body returns empty bodies.
const FIELDS = [
  'event', 'when', 'received', 'file',
  ...['event', 'mail', 'distance_mm', 'empty_mm', 'door', 'temp', 'humidity', 'hot', 'damp'].map((f) => `body.${f}`),
].join(',');

// Firmware defaults, from firmware/README.md. Only these variables are sent to
// the page, because other environment variables can hold secrets.
const SETTING_DEFAULTS = { empty_mm: null, mail_mm: 10, motion_mg: 100, report_mins: 15, hot_c: 40, damp_rh: 85 };

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function notehub(path, params = {}) {
  if (!TOKEN) throw new HttpError(500, 'NOTEHUB_TOKEN is not set. Copy .env.example to .env, add a token and restart.');
  const url = `${API}/projects/${encodeURIComponent(PROJECT)}${path}?${new URLSearchParams(params)}`;
  let res;
  try {
    res = await fetch(url, {
      headers: { Authorization: `Bearer ${TOKEN}` },
      signal: AbortSignal.timeout(20_000),
    });
  } catch (err) {
    throw new HttpError(502, `Could not reach Notehub (${err.name}).`);
  }
  const data = await res.json().catch(() => null);
  if (res.status === 401 || res.status === 403) {
    throw new HttpError(502, 'Notehub rejected the token. It may be deleted, suspended or limited to another project.');
  }
  if (!res.ok || !data) throw new HttpError(502, `Notehub error ${res.status}: ${data?.err ?? 'unreadable response'}`);
  return data;
}

async function getDevices() {
  const { devices } = await notehub('/devices');
  return devices
    .map((d) => ({
      uid: d.uid,
      name: d.serial_number || d.uid,
      lastActivity: d.last_activity ? Date.parse(d.last_activity) : null,
      location: d.best_location?.name ?? null,
      voltage: d.voltage ?? null,
    }))
    .sort((a, b) => (b.lastActivity ?? 0) - (a.lastActivity ?? 0));
}

// Times go to the page in milliseconds. A Note added before the Notecard knew
// the time (just after power-up) has no "when", so fall back to the time
// Notehub received it and flag it as approximate.
function toEvent(e) {
  const b = e.body ?? {};
  return {
    id: e.event,
    time: Math.round((e.when ?? e.received) * 1000),
    approx: e.when == null,
    ...(e.file === MAIL
      ? { type: 'mail', event: b.event, door: b.door, emptyMm: b.empty_mm }
      : { type: 'conditions', temp: b.temp, humidity: b.humidity, hot: b.hot, damp: b.damp }),
    mail: b.mail,
    // The firmware sends 0 when it has no distance reading.
    distanceMm: b.distance_mm || null,
  };
}

async function getEvents(deviceUID, since) {
  const query = { deviceUID, files: `${MAIL},${CONDITIONS}`, selectFields: FIELDS, sortOrder: 'desc' };
  const events = [];
  let more = true;
  for (let page = 1; more && page <= MAX_PAGES; page++) {
    // Filter on upload time: "captured" is missing from some events. Upload
    // is always later than capture, so nothing in the window is missed.
    const data = await notehub('/events', {
      ...query, startDate: Math.floor(since / 1000), dateType: 'uploaded', pageSize: PAGE_SIZE, pageNum: page,
    });
    events.push(...data.events);
    more = data.has_more;
  }
  const inRange = events.map(toEvent).filter((e) => e.time >= since).sort((a, b) => a.time - b.time);

  // The current state should show even if nothing arrived in the window.
  let latest = inRange.at(-1);
  if (!latest) {
    const data = await notehub('/events', { ...query, pageSize: 1 });
    latest = data.events[0] && toEvent(data.events[0]);
  }
  return { events: inRange, latest: latest ?? null, truncated: more };
}

async function getSettings(deviceUID) {
  const data = await notehub(`/devices/${encodeURIComponent(deviceUID)}/environment_variables`);
  const set = data.environment_variables_effective ?? {};
  return Object.fromEntries(Object.entries(SETTING_DEFAULTS).map(([name, fallback]) => {
    // The firmware ignores values that aren't positive numbers.
    const value = Number.parseFloat(set[name]);
    return [name, value > 0 ? { value, isDefault: false } : { value: fallback, isDefault: true }];
  }));
}

async function getDashboard(params) {
  const hours = Number(params.get('hours') ?? 24);
  if (!RANGES.includes(hours)) throw new HttpError(400, `hours must be one of ${RANGES.join(', ')}`);
  const devices = await getDevices();
  const wanted = params.get('device');
  const device = wanted ? devices.find((d) => d.uid === wanted) : devices[0];
  if (wanted && !device) throw new HttpError(404, 'That device is not in this project.');

  const to = Date.now();
  const from = to - hours * 3_600_000;
  if (!device) return { devices, device: null, from, to };
  const [data, settings] = await Promise.all([getEvents(device.uid, from), getSettings(device.uid)]);
  return { devices, device, from, to, settings, ...data };
}

const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
};

async function serveFile(pathname, res) {
  let file;
  try {
    file = normalize(join(PUBLIC, decodeURIComponent(pathname === '/' ? '/index.html' : pathname)));
  } catch {
    throw new HttpError(400, 'Bad path');
  }
  const type = TYPES[extname(file)];
  if (!file.startsWith(PUBLIC + sep) || !type) throw new HttpError(404, 'Not found');
  const body = await readFile(file).catch(() => { throw new HttpError(404, 'Not found'); });
  res.writeHead(200, { 'Content-Type': type, 'Cache-Control': 'no-cache' }).end(body);
}

const server = createServer(async (req, res) => {
  const sendJson = (status, data) =>
    res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }).end(JSON.stringify(data));
  try {
    if (req.method !== 'GET') throw new HttpError(405, 'Method not allowed');
    const url = new URL(req.url, 'http://localhost');
    if (url.pathname === '/api/dashboard') sendJson(200, await getDashboard(url.searchParams));
    else await serveFile(url.pathname, res);
  } catch (err) {
    if (!(err instanceof HttpError)) console.error(err);
    sendJson(err.status ?? 500, { error: err instanceof HttpError ? err.message : 'Internal error' });
  }
});

// Loopback only: the page has no sign-in of its own.
server.listen(PORT, '127.0.0.1', () => {
  console.log(`Letter Know dashboard: http://127.0.0.1:${PORT}/`);
  if (!TOKEN) console.warn('NOTEHUB_TOKEN is not set; see .env.example');
});
