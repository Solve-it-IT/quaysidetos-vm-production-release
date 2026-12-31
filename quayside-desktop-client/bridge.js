'use strict';
/* Quayside Device Bridge — Node port, embedded in the merged Electron app.
 * No Python on the customer PC. Same HTTP contract as the standalone
 * Python bridge (device-bridge/scale_bridge.py), which remains as an
 * optional headless download for server / no-screen PCs.
 *
 *   GET  http://127.0.0.1:8787/health   /weight   /devices   /config
 *   GET  http://127.0.0.1:8787/camera/snapshot?name=gate1
 *   GET  http://127.0.0.1:8787/camera/stream?name=gate1  (needs ffmpeg)
 *   POST http://127.0.0.1:8787/printer/print|test  /rfid/scan  /config
 *   GET  http://127.0.0.1:8787/rfid/last
 *
 * Scale transports: listen (IND570 Print Client -> this PC TCP 15131),
 * connect (bridge -> indicator, IND570 :1701 experimental), simulate,
 * off. Serial COM scales use the app's built-in Web Serial picker
 * (navigator.serial) instead of a native module — no driver install.
 * Parsers ported 1:1 from the Python bridge; same honesty labels:
 * MT Continuous/SICS/generic simulate-verified, NOT yet proven on a
 * real IND570; Toledo/Avery/CAS/Rice Lake parser-only synthetic tests.
 * Security: HTTP binds 127.0.0.1 only; camera/printer targets come
 * from local config only; camera passwords never logged or returned.
 */
const net = require('net');
const http = require('http');
const https = require('https');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');

const VERSION = '1.0.0';

const DEFAULTS = {
  role: '', // office | weighbridge | gate-camera (first-run wizard)
  http_port: 8787,
  allowed_origins: ['https://quayside-tos-web.vercel.app'],
  scale: {
    enabled: true, transport: 'listen', protocol: 'auto',
    listen_port: 15131, connect_host: '192.168.1.50', connect_port: 1701,
    connect_command: '', serial_port: 'COM3', baudrate: 9600, unit: 'kg'
  },
  cameras: [{ name: 'gate1', snapshot_url: '', rtsp_url: '', username: '', password: '' }],
  printer: { enabled: false, host: '192.168.1.80', port: 9100 },
  rfid: { mode: 'keyboard-wedge', serial_port: 'COM4', baudrate: 9600 },
  ffmpeg_path: ''
};

function deepMerge(base, user) {
  const out = JSON.parse(JSON.stringify(base));
  for (const [k, v] of Object.entries(user || {})) {
    if (v && typeof v === 'object' && !Array.isArray(v) &&
        out[k] && typeof out[k] === 'object' && !Array.isArray(out[k])) {
      out[k] = deepMerge(out[k], v);
    } else out[k] = v;
  }
  return out;
}

function stripUrlUserinfo(url) {
  if (!url) return '';
  try {
    const u = new URL(url);
    u.username = ''; u.password = '';
    return u.toString();
  } catch { return ''; }
}

function redactConfig(cfg) {
  const out = JSON.parse(JSON.stringify(cfg));
  for (const cam of out.cameras || []) {
    cam.password_set = !!cam.password;
    delete cam.password;
    cam.snapshot_url = stripUrlUserinfo(cam.snapshot_url || '');
    cam.rtsp_url = stripUrlUserinfo(cam.rtsp_url || '');
  }
  return out;
}

// ---------------------------------------------------------------- parsing
function numField(field, dp = 0) {
  const f = String(field).trim();
  if (!f || !/^[+-]?\d+(?:\.\d+)?$/.test(f)) return null;
  let v = parseFloat(f);
  if (!f.includes('.') && dp) v = v / (10 ** dp);
  return v;
}
function result(kg, format, stable = true, tare = null, netMode = null, unitHint = null) {
  return { kg_raw: kg, tare_kg_raw: tare, stable: !!stable, motion: !stable,
           net_mode: netMode, format, unit_hint: unitHint };
}

function parseMtFrame(data) {
  if (!Buffer.isBuffer(data) || data.length < 5 || data[0] !== 0x02) return null;
  let body = data.subarray(1);
  if (body[body.length - 1] === 0x0d) body = body.subarray(0, -1);
  if (body.length < 9) return null;
  const swa = body[0], swb = body[1];
  const rest = body.subarray(3).toString('ascii');
  let dp = swa & 0x07; if (dp > 4) dp = 0;
  let weight = numField(rest.slice(0, 6), dp);
  if (weight === null) return null;
  const tare = rest.length >= 12 ? numField(rest.slice(6, 12), dp) : null;
  if ((swb & 0x02) && weight > 0) weight = -weight;
  return { kg_raw: weight, tare_kg_raw: tare,
           stable: !(swb & 0x08), motion: !!(swb & 0x08),
           net_mode: !!(swb & 0x01),
           format: rest.length > 12 ? 'mt-continuous-extended' : 'mt-continuous' };
}

const UNIT = '(kg|t|lb|lbs|g)';
const NUM = '([+-]?\\d+(?:\\.\\d+)?)';
function parseAsciiLine(line, protocol = 'auto') {
  const s = String(line || '').trim().replace(/^[\x02\x03]+|[\x02\x03]+$/g, '');
  if (!s) return null;
  const proto = String(protocol || 'auto').toLowerCase();
  let m = s.match(new RegExp(`^S\\s+([SDI])\\s+${NUM}\\s*([a-zA-Z]*)`));
  if (m) return result(parseFloat(m[2]), 'sics', m[1] === 'S', null, null,
                       (m[3] || '').toLowerCase() || null);
  m = s.match(new RegExp(`^(ST|US|OL)\\s*,\\s*(GS|NT|TR)\\s*,\\s*${NUM}\\s*${UNIT}?\\b`, 'i'));
  if (m) return result(parseFloat(m[3]), proto === 'cas' ? 'cas' : 'ascii-st-gs',
                       m[1].toUpperCase() === 'ST', null, m[2].toUpperCase() === 'NT',
                       (m[4] || '').toLowerCase() || null);
  m = s.match(new RegExp(`^${NUM}\\s*${UNIT}\\s+([GN])\\b(.*)$`, 'i'));
  if (m) return result(parseFloat(m[1]),
                       (proto === 'rice-lake' || proto === 'auto') ? 'rice-lake' : 'ascii',
                       !/\b(M|motion|unstable)\b/i.test(m[4] || ''), null,
                       m[3].toUpperCase() === 'N', m[2].toLowerCase());
  m = s.match(new RegExp(`\\b(GROSS|NET|WT|WEIGHT)\\b[:\\s]*${NUM}\\s*${UNIT}?\\b`, 'i'));
  if (m) return result(parseFloat(m[2]), proto === 'avery' ? 'avery' : 'ascii-labelled',
                       !/\bUS\b|motion|unstable/i.test(s), null,
                       m[1].toUpperCase() === 'NET', (m[3] || '').toLowerCase() || null);
  m = s.match(new RegExp(`${NUM}\\s*${UNIT}?\\b`, 'i'));
  if (!m) return null;
  let stable = !/\bUS\b|motion|unstable/i.test(s);
  if (/^\s*ST\b/i.test(s)) stable = true;
  const fmt = { toledo: 'toledo-ascii', avery: 'avery', cas: 'cas',
                'rice-lake': 'rice-lake' }[proto] || 'ascii';
  return result(parseFloat(m[1]), fmt, stable, null, null,
                (m[2] || '').toLowerCase() || null);
}

function toKg(v, unit) {
  if (v === null || v === undefined) return null;
  const u = String(unit || 'kg').toLowerCase();
  if (u === 't') return v * 1000;
  if (u === 'lb' || u === 'lbs') return v * 0.45359237;
  if (u === 'g') return v / 1000;
  return v;
}

class ScaleState {
  constructor(unit = 'kg') {
    this.unit = unit; this.kg = null; this.tareKg = null;
    this.stable = false; this.raw = ''; this.ts = 0;
    this.connected = false; this.format = null;
    this.transport = null; this.error = null;
    this._lastKg = null; this._sameSince = 0; this._sameCount = 0;
  }
  update(parsed, rawText) {
    const now = Date.now() / 1000;
    const unit = parsed.unit_hint || this.unit;
    const kg = Math.round(toKg(parsed.kg_raw, unit) * 100) / 100;
    let tare = toKg(parsed.tare_kg_raw, unit);
    if (tare !== null) tare = Math.round(tare * 100) / 100;
    if (kg === this._lastKg) this._sameCount += 1;
    else { this._lastKg = kg; this._sameSince = now; this._sameCount = 1; }
    const repeatStable = this._sameCount >= 3 && (now - this._sameSince) >= 1.0;
    this.kg = kg; this.tareKg = tare;
    this.stable = !!parsed.stable || repeatStable;
    if (parsed.motion && !repeatStable) this.stable = false;
    this.raw = rawText; this.ts = now; this.connected = true;
    this.format = parsed.format; this.error = null;
  }
  setConnected(on, error) {
    this.connected = !!on;
    if (error !== undefined) this.error = error;
    if (!on) this.stable = false;
  }
  snapshot() {
    const age = this.ts ? Date.now() / 1000 - this.ts : null;
    const fresh = age !== null && age <= 3.0;
    return { kg: fresh ? this.kg : null, tare_kg: fresh ? this.tareKg : null,
             stable: !!(this.stable && fresh), unit: 'kg', raw: this.raw,
             ts: this.ts || null, age_s: age === null ? null : Math.round(age * 100) / 100,
             connected: !!(this.connected && fresh), format: this.format,
             transport: this.transport, error: this.error };
  }
}

class ScanState {
  constructor() { this.code = null; this.ts = 0; this.source = null; this.error = null; }
  update(code, source) { this.code = code; this.ts = Date.now() / 1000; this.source = source; this.error = null; }
  snapshot() { return { code: this.code, ts: this.ts || null, source: this.source, error: this.error }; }
}

function feedBytes(state, buf, protocol = 'auto') {
  while (buf.length) {
    if (buf[0] === 0x02) {
      const idx = buf.indexOf(0x0d);
      if (idx === -1) return buf.length > 128 ? Buffer.alloc(0) : buf;
      const frame = buf.subarray(0, idx + 1);
      let rest = buf.subarray(idx + 1);
      if (rest.length >= 2 && rest[0] !== 0x02 && rest[1] === 0x02) rest = rest.subarray(1);
      else if (rest.length === 1 && rest[0] !== 0x02 && rest[0] !== 0x0a) {
        const parsed = parseMtFrame(frame) ||
          parseAsciiLine(frame.toString('ascii'), protocol);
        if (parsed) state.update(parsed, frame.toString('ascii').trim());
        return Buffer.from(rest);
      }
      const parsed = parseMtFrame(frame) ||
        parseAsciiLine(frame.toString('ascii'), protocol);
      if (parsed) state.update(parsed, frame.toString('ascii').trim());
      buf = rest;
    } else {
      const m = buf.toString('latin1').search(/[\r\n]/);
      if (m === -1) return buf.length > 256 ? Buffer.alloc(0) : buf;
      const line = buf.subarray(0, m).toString('ascii');
      buf = buf.subarray(m + 1);
      if (line.trim()) {
        const parsed = parseAsciiLine(line, protocol);
        if (parsed) state.update(parsed, line.trim());
      }
    }
  }
  return buf;
}

// ---------------------------------------------------------------- devices
function findCamera(cfg, name) {
  const cams = cfg.cameras || [];
  if (name) return cams.find((c) => c.name === name) || null;
  return cams[0] || null;
}

function httpGet(urlStr, headers, timeoutMs = 8000) {
  return new Promise((resolve, reject) => {
    const u = new URL(urlStr);
    const mod = u.protocol === 'https:' ? https : http;
    const req = mod.get(u, { headers, timeout: timeoutMs }, (res) => {
      const chunks = []; let size = 0;
      res.on('data', (c) => { size += c.length; if (size <= 10 * 1024 * 1024) chunks.push(c); });
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers,
                                     body: Buffer.concat(chunks) }));
    });
    req.on('timeout', () => req.destroy(new Error('timeout')));
    req.on('error', reject);
  });
}

async function fetchSnapshot(cam) {
  let url = String(cam.snapshot_url || '').trim();
  if (!url) throw new Error('camera snapshot_url is empty in config');
  let user = cam.username || '', pw = cam.password || '';
  const p = new URL(url);
  if (p.username) {
    user = decodeURIComponent(p.username);
    pw = decodeURIComponent(p.password || '');
    url = stripUrlUserinfo(url);
  }
  const headers = { 'User-Agent': 'QuaysideDeviceBridge/1.0' };
  if (user) headers.Authorization =
    'Basic ' + Buffer.from(`${user}:${pw}`).toString('base64');
  let r = await httpGet(url, headers);
  if (r.status === 401 && user) {
    // Digest auth (Hikvision/Dahua default on many models)
    const chal = String(r.headers['www-authenticate'] || '');
    const get = (k) => (chal.match(new RegExp(`${k}="([^"]*)"`)) || [])[1] || '';
    const realm = get('realm'), nonce = get('nonce'), qop = get('qop');
    if (/digest/i.test(chal) && nonce) {
      const u = new URL(url);
      const uri = u.pathname + u.search;
      const ha1 = crypto.createHash('md5').update(`${user}:${realm}:${pw}`).digest('hex');
      const ha2 = crypto.createHash('md5').update(`GET:${uri}`).digest('hex');
      const nc = '00000001', cnonce = crypto.randomBytes(8).toString('hex');
      const resp = qop
        ? crypto.createHash('md5').update(`${ha1}:${nonce}:${nc}:${cnonce}:${qop}:${ha2}`).digest('hex')
        : crypto.createHash('md5').update(`${ha1}:${nonce}:${ha2}`).digest('hex');
      headers.Authorization =
        `Digest username="${user}", realm="${realm}", nonce="${nonce}", uri="${uri}", ` +
        (qop ? `qop=${qop}, nc=${nc}, cnonce="${cnonce}", ` : '') +
        `response="${resp}"`;
      r = await httpGet(url, headers);
    }
  }
  if (r.status < 200 || r.status >= 300) throw new Error(`camera HTTP ${r.status}`);
  return { body: r.body, ctype: String(r.headers['content-type'] || 'image/jpeg').split(';')[0] };
}

function ffmpegPath(cfg) {
  const configured = String(cfg.ffmpeg_path || '').trim();
  if (configured) return fs.existsSync(configured) ? configured : null;
  const probe = spawnSync(process.platform === 'win32' ? 'where' : 'which',
                          ['ffmpeg'], { encoding: 'utf8' });
  const found = String(probe.stdout || '').split(/\r?\n/)[0].trim();
  return probe.status === 0 && found ? found : null;
}

function escposBytes(text, cut = true) {
  const body = Buffer.from(String(text || '').replace(/\r\n/g, '\n'), 'latin1');
  const parts = [Buffer.from([0x1b, 0x40]), body];
  if (!body.length || body[body.length - 1] !== 0x0a) parts.push(Buffer.from('\n'));
  parts.push(Buffer.from('\n\n\n'));
  if (cut) parts.push(Buffer.from([0x1d, 0x56, 0x00]));
  return Buffer.concat(parts);
}

function printNetwork(host, port, text, timeoutMs = 8000) {
  return new Promise((resolve, reject) => {
    const data = escposBytes(text);
    const sock = net.createConnection({ host, port: Number(port) }, () => {
      sock.end(data, () => resolve(data.length));
    });
    sock.setTimeout(timeoutMs, () => sock.destroy(new Error('printer timeout')));
    sock.on('error', reject);
  });
}

// ---------------------------------------------------------------- bridge
class Bridge {
  constructor(cfg, opts = {}) {
    this.cfg = deepMerge(DEFAULTS, cfg || {});
    this.configPath = opts.configPath || null;
    this.log = opts.log || (() => {});
    this.scale = new ScaleState((this.cfg.scale || {}).unit || 'kg');
    this.scan = new ScanState();
    this.servers = []; this.sockets = new Set(); this.timers = [];
    this.httpServer = null; this.simulate = false; this.stopped = true;
  }

  devices() {
    const cfg = this.cfg, ff = ffmpegPath(cfg);
    return {
      ok: true, bridge: 'quayside-device-bridge', version: VERSION,
      embedded: true, role: cfg.role || null,
      scale: { ...this.scale.snapshot(),
               transport: (cfg.scale || {}).transport,
               protocol: (cfg.scale || {}).protocol,
               serial_available: false,
               serial_note: 'serial COM scale: use the app Web Serial picker' },
      cameras: (cfg.cameras || []).map((c) => ({
        name: c.name, snapshot_url: stripUrlUserinfo(c.snapshot_url || ''),
        rtsp_url: stripUrlUserinfo(c.rtsp_url || ''),
        username: c.username || '', password_set: !!c.password })),
      camera_stream: { ffmpeg_found: !!ff,
        note: ff ? 'RTSP->MJPEG via ffmpeg'
                 : 'snapshot-only: install ffmpeg for /camera/stream' },
      printer: { ...(cfg.printer || {}) },
      rfid: { ...(cfg.rfid || {}), last: this.scan.snapshot(),
              serial_available: false,
              note: 'keyboard-wedge needs no driver; serial reader via Web Serial' }
    };
  }

  saveConfigFile() {
    if (!this.configPath) return;
    fs.mkdirSync(path.dirname(this.configPath), { recursive: true });
    const tmp = this.configPath + '.tmp';
    fs.writeFileSync(tmp, JSON.stringify(this.cfg, null, 2) + '\n', 'utf8');
    fs.renameSync(tmp, this.configPath);
  }

  applyConfig(incoming) {
    const oldCams = {};
    for (const c of this.cfg.cameras || []) oldCams[c.name] = c;
    this.cfg = deepMerge(this.cfg, incoming || {});
    for (const cam of this.cfg.cameras || []) {
      const old = oldCams[cam.name] || {};
      if (!cam.password) cam.password = old.password || '';
      if (!cam.username) cam.username = old.username || '';
      if (!cam.snapshot_url) cam.snapshot_url = old.snapshot_url || '';
      if (!cam.rtsp_url) cam.rtsp_url = old.rtsp_url || '';
    }
    this.saveConfigFile();
    return this.cfg;
  }

  _track(sock) {
    this.sockets.add(sock);
    sock.on('close', () => this.sockets.delete(sock));
    return sock;
  }

  _runListen(port, protocol) {
    this.scale.transport = 'listen';
    const srv = net.createServer((conn) => {
      this._track(conn);
      this.log(`[bridge] Scale connected from ${conn.remoteAddress}:${conn.remotePort}`);
      this.scale.setConnected(true);
      let buf = Buffer.alloc(0);
      conn.setTimeout(30000, () => conn.destroy());
      conn.on('data', (d) => { buf = feedBytes(this.scale, Buffer.concat([buf, d]), protocol); });
      conn.on('error', () => {});
      conn.on('close', () => { this.scale.setConnected(false); this.log('[bridge] Scale disconnected'); });
    });
    srv.on('error', (e) => {
      this.scale.setConnected(false, `listen ${port}: ${e.code || e.message}`);
      this.log(`[bridge] Scale listen failed: ${e.message}`);
    });
    srv.listen(port, '0.0.0.0', () =>
      this.log(`[bridge] Scale LISTEN: indicator Print Client -> this PC TCP ${port}`));
    this.servers.push(srv);
  }

  _runConnect(host, port, command, protocol) {
    this.scale.transport = 'connect';
    let delay = 2000;
    const attempt = () => {
      if (this.stopped) return;
      const sock = this._track(net.createConnection({ host, port: Number(port) }));
      let buf = Buffer.alloc(0);
      sock.setTimeout(30000, () => sock.destroy());
      sock.on('connect', () => {
        this.log('[bridge] Connected to scale indicator');
        this.scale.setConnected(true); delay = 2000;
        if (command) {
          sock.write(Buffer.from(
            String(command).replace(/\\r/g, '\r').replace(/\\n/g, '\n'), 'latin1'));
        }
      });
      sock.on('data', (d) => { buf = feedBytes(this.scale, Buffer.concat([buf, d]), protocol); });
      sock.on('error', (e) =>
        this.scale.setConnected(false, `connect ${host}:${port}: ${e.code || e.message}`));
      sock.on('close', () => {
        this.scale.setConnected(false);
        if (!this.stopped) {
          this.timers.push(setTimeout(attempt, delay));
          delay = Math.min(delay * 2, 30000);
        }
      });
    };
    attempt();
  }

  _runSimulate() {
    this.scale.transport = 'simulate';
    this.scale.setConnected(true);
    const seq = [[0, true], [0, true], [0, true], [12480, false], [12495, false],
                 [12500, false], [12500, true], [12500, true], [12500, true],
                 [12500, true], [12500, true], [12500, true],
                 [0, false], [0, true], [0, false], [0, true]];
    let i = 0;
    const tick = () => {
      if (this.stopped) return;
      const [kg, stable] = seq[i++ % seq.length];
      this.scale.update({ kg_raw: kg, tare_kg_raw: null, stable,
                          motion: !stable, format: 'simulate' },
                        `SIM ${kg} kg ${stable ? 'ST' : 'US'}`);
      this.timers.push(setTimeout(tick, 500));
    };
    tick();
  }

  start(simulate = false) {
    this.stopped = false;
    this.simulate = !!simulate;
    const scfg = this.cfg.scale || {};
    if (simulate) this._runSimulate();
    else if (scfg.enabled !== false) {
      const t = String(scfg.transport || 'listen').toLowerCase();
      const protocol = scfg.protocol || 'auto';
      if (t === 'listen') this._runListen(Number(scfg.listen_port || 15131), protocol);
      else if (t === 'connect') this._runConnect(scfg.connect_host || '',
        Number(scfg.connect_port || 1701), scfg.connect_command || '', protocol);
      else if (t === 'serial') {
        this.scale.transport = 'serial';
        this.scale.setConnected(false,
          'serial COM scale: use the app Web Serial picker (no native driver)');
      } else this.scale.transport = 'off';
    }
    return this._startHttp();
  }

  _cors(req, res) {
    const allowed = this.cfg.allowed_origins || [];
    const origin = req.headers.origin || '';
    if (origin && (allowed.includes(origin) || allowed.includes('*'))) {
      res.setHeader('Access-Control-Allow-Origin', origin);
      res.setHeader('Vary', 'Origin');
    } else if (!origin) res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Private-Network', 'true');
    res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', '*');
  }

  _json(req, res, code, obj) {
    const body = Buffer.from(JSON.stringify(obj));
    this._cors(req, res);
    res.writeHead(code, { 'Content-Type': 'application/json',
      'Cache-Control': 'no-store', 'Content-Length': body.length });
    res.end(body);
  }

  _startHttp() {
    const port = Number(this.cfg.http_port || 8787);
    const server = http.createServer(async (req, res) => {
      const u = new URL(req.url, 'http://127.0.0.1');
      const p = u.pathname.replace(/\/+$/, '') || '/';
      const readBody = () => new Promise((resolve, reject) => {
        const chunks = []; let size = 0;
        req.on('data', (c) => { size += c.length; if (size > 65536) reject(new Error('body too large')); else chunks.push(c); });
        req.on('end', () => {
          try { resolve(JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}')); }
          catch (e) { reject(e); }
        });
        req.on('error', reject);
      });
      try {
        if (req.method === 'OPTIONS') return this._json(req, res, 204, {});
        if (req.method === 'GET' && p === '/') {
          const body = Buffer.from(guiHtml());
          this._cors(req, res);
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8',
            'Cache-Control': 'no-store', 'Content-Length': body.length });
          return res.end(body);
        }
        if (req.method === 'GET' && p === '/health') {
          const snap = this.scale.snapshot();
          return this._json(req, res, 200, { ok: true, bridge: 'quayside-device-bridge',
            version: VERSION, embedded: true, connected: snap.connected,
            mode: (this.cfg.scale || {}).transport, simulate: this.simulate });
        }
        if (req.method === 'GET' && p === '/weight') return this._json(req, res, 200, this.scale.snapshot());
        if (req.method === 'GET' && p === '/devices') return this._json(req, res, 200, this.devices());
        if (req.method === 'GET' && p === '/config') return this._json(req, res, 200, redactConfig(this.cfg));
        if (req.method === 'GET' && p === '/rfid/last') return this._json(req, res, 200, this.scan.snapshot());
        if (req.method === 'GET' && p === '/camera/snapshot') {
          const cam = findCamera(this.cfg, u.searchParams.get('name') || '');
          if (!cam) return this._json(req, res, 404, { ok: false, error: 'camera not in config' });
          const { body, ctype } = await fetchSnapshot(cam);
          this._cors(req, res);
          res.writeHead(200, { 'Content-Type': ctype, 'Cache-Control': 'no-store',
            'Content-Length': body.length });
          return res.end(body);
        }
        if (req.method === 'GET' && p === '/camera/stream') return this._stream(req, res, u.searchParams.get('name') || '');
        if (req.method === 'POST' && p === '/printer/test') {
          const pcfg = this.cfg.printer || {};
          const n = await printNetwork(pcfg.host || '', pcfg.port || 9100,
            'Quayside Device Bridge\nPrinter test OK\n');
          return this._json(req, res, 200, { ok: true, bytes: n,
            printer: `${pcfg.host}:${pcfg.port || 9100}` });
        }
        if (req.method === 'POST' && p === '/printer/print') {
          const data = await readBody();
          const text = String(data.text || '');
          if (!text) return this._json(req, res, 400, { ok: false, error: 'text required' });
          const pcfg = this.cfg.printer || {}; // host from local config ONLY
          const n = await printNetwork(pcfg.host || '', pcfg.port || 9100, text);
          return this._json(req, res, 200, { ok: true, bytes: n });
        }
        if (req.method === 'POST' && p === '/rfid/scan') {
          const code = String((await readBody()).code || '').trim();
          if (!code) return this._json(req, res, 400, { ok: false, error: 'code required' });
          this.scan.update(code.slice(0, 256), 'keyboard-wedge-gui');
          return this._json(req, res, 200, { ok: true, ...this.scan.snapshot() });
        }
        if (req.method === 'POST' && p === '/config') {
          this.applyConfig(await readBody());
          return this._json(req, res, 200, { ok: true,
            note: 'saved. Restart the app after scale transport/port changes.' });
        }
        return this._json(req, res, 404, { ok: false,
          error: 'use /, /health, /weight, /devices, /camera/snapshot, /camera/stream, /printer/print, /rfid/last' });
      } catch (e) {
        return this._json(req, res, 502, { ok: false,
          error: `${e.constructor.name}: device request failed (check config/IP/auth)` });
      }
    });
    this.httpServer = server;
    return new Promise((resolve) => {
      server.once('error', (e) => {
        this.log(`[bridge] HTTP ${port} unavailable (${e.code || e.message}) — another bridge/app copy may be running`);
        resolve(false);
      });
      server.listen(port, '127.0.0.1', () => {
        this.log(`[bridge] Device Bridge GUI http://127.0.0.1:${port}/ weight http://127.0.0.1:${port}/weight`);
        resolve(true);
      });
    });
  }

  _stream(req, res, name) {
    const cam = findCamera(this.cfg, name);
    if (!cam) return this._json(req, res, 404, { ok: false, error: 'camera not in config' });
    const ff = ffmpegPath(this.cfg);
    let rtsp = String(cam.rtsp_url || '').trim();
    if (!ff) return this._json(req, res, 501, { ok: false,
      error: 'snapshot-only: ffmpeg not found on this PC. Install ffmpeg for RTSP stream, or use /camera/snapshot.' });
    if (!rtsp) return this._json(req, res, 400, { ok: false, error: 'rtsp_url empty in config' });
    if (cam.username && !new URL(rtsp).username) {
      const u = new URL(rtsp);
      u.username = cam.username; u.password = cam.password || '';
      rtsp = u.toString();
    }
    const proc = spawn(ff, ['-rtsp_transport', 'tcp', '-i', rtsp, '-an',
      '-f', 'mpjpeg', '-q:v', '5', '-r', '5', 'pipe:1'],
      { stdio: ['ignore', 'pipe', 'ignore'] });
    this._cors(req, res);
    res.writeHead(200, { 'Content-Type': 'multipart/x-mixed-replace; boundary=ffmpeg',
      'Cache-Control': 'no-store' });
    proc.stdout.pipe(res);
    req.on('close', () => { try { proc.kill(); } catch {} });
    proc.on('error', () => { try { res.end(); } catch {} });
  }

  stop() {
    this.stopped = true;
    for (const t of this.timers) clearTimeout(t);
    this.timers = [];
    for (const s of this.sockets) { try { s.destroy(); } catch {} }
    for (const s of this.servers) { try { s.close(); } catch {} }
    if (this.httpServer) { try { this.httpServer.close(); } catch {} }
    this.servers = []; this.httpServer = null;
  }
}

function guiHtml() {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Quayside Device Bridge</title>
<style>body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;max-width:900px}
.card{border:1px solid #ccc;border-radius:10px;padding:16px;margin:14px 0}
pre{background:#111;color:#d6ffd6;padding:12px;border-radius:8px;overflow:auto}
.muted{color:#666;font-size:13px}button{padding:9px 16px;cursor:pointer}</style></head>
<body><h1>Quayside Device Bridge <span class="muted">v${VERSION} (inside Quayside app)</span></h1>
<p class="muted">This page is only on this PC (127.0.0.1). The bridge runs
inside the Quayside app — closing the app window keeps it in the tray.
Configure role/devices in the app: tray icon → Device Bridge Settings,
or Server menu → Device Bridge Settings.</p>
<div class="card"><h2>Status</h2><pre id="s">loading...</pre>
<button onclick="r()">Refresh</button></div>
<script>async function r(){const x=await (await fetch('/devices')).json();
document.getElementById('s').textContent=JSON.stringify(x,null,2)}r();setInterval(r,3000)</script>
</body></html>`;
}

module.exports = { VERSION, DEFAULTS, deepMerge, redactConfig, stripUrlUserinfo,
  parseMtFrame, parseAsciiLine, toKg, ScaleState, ScanState, feedBytes,
  findCamera, fetchSnapshot, escposBytes, printNetwork, Bridge };
