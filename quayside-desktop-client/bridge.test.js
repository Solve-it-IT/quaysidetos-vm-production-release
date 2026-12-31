'use strict';
/* Node bridge tests: node bridge.test.js  (no Electron needed) */
const assert = require('assert');
const http = require('http');
const net = require('net');
const b = require('./bridge');

let count = 0, fails = [];
function check(name, cond) {
  count += 1;
  console.log((cond ? 'PASS ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}
function mt(weight, tare = '000000', swa = 0x20, swb = 0x20, extra = Buffer.alloc(0), checksum = false) {
  let frame = Buffer.concat([Buffer.from([0x02, swa, swb, 0x20]),
    Buffer.from(weight), Buffer.from(tare), extra, Buffer.from('\r')]);
  if (checksum) {
    const sum = [...frame].reduce((a, c) => a + c, 0);
    frame = Buffer.concat([frame, Buffer.from([((-sum) & 0x7f) || 0x01])]);
  }
  return frame;
}

// Parser vectors ported from device-bridge/test_bridge.py + test_device_bridge.py
let p = b.parseMtFrame(mt(' 12500'));
check('mt stable weight', p && p.kg_raw === 12500 && p.stable && !p.motion);
p = b.parseMtFrame(mt(' 12500', '000000', 0x20, 0x28));
check('mt motion', p && p.motion && !p.stable);
p = b.parseMtFrame(mt('   120', '000000', 0x20, 0x22));
check('mt negative', p && p.kg_raw === -120);
p = b.parseMtFrame(mt('125005', '000000', 0x21));
check('mt decimal', p && Math.abs(p.kg_raw - 12500.5) < 0.001);
p = b.parseMtFrame(mt('  8500', '  4000', 0x20, 0x21));
check('mt tare+net', p && p.kg_raw === 8500 && p.tare_kg_raw === 4000 && p.net_mode);
p = b.parseMtFrame(mt(' 12500', '000000', 0x20, 0x20, Buffer.from('EXTRA123')));
check('mt extended', p && p.kg_raw === 12500 && p.format === 'mt-continuous-extended');

let st = new b.ScaleState();
b.feedBytes(st, Buffer.concat([mt(' 10000', '000000', 0x20, 0x20, Buffer.alloc(0), true),
                               mt(' 10000', '000000', 0x20, 0x20, Buffer.alloc(0), true)]));
check('stream checksum frames', st.snapshot().kg === 10000 && st.snapshot().connected);
st = new b.ScaleState();
const f = mt('  7777');
let buf = b.feedBytes(st, f.subarray(0, 5));
b.feedBytes(st, Buffer.concat([buf, f.subarray(5)]));
check('stream split frame', st.snapshot().kg === 7777);

p = b.parseAsciiLine('S S      12500.0 kg');
check('sics stable', p && p.kg_raw === 12500.0 && p.stable);
p = b.parseAsciiLine('S D       12480 kg');
check('sics dynamic', p && p.motion && !p.stable);
check('cas ST', b.parseAsciiLine('ST,GS,  12500 kg', 'cas').stable);
p = b.parseAsciiLine('US,NT,  8500 kg', 'cas');
check('cas US net', p && !p.stable && p.net_mode);
check('rice-lake gross', b.parseAsciiLine('12500 kg G', 'rice-lake').kg_raw === 12500);
check('rice-lake net', b.parseAsciiLine('8500 kg N', 'rice-lake').net_mode);
check('avery gross', b.parseAsciiLine('GROSS 12500 kg', 'avery').kg_raw === 12500);
check('toledo ascii', b.parseAsciiLine('12500 kg', 'toledo').format === 'toledo-ascii');
check('generic US', !b.parseAsciiLine('US,GS,  12480 kg').stable);
check('tonnes to kg', b.toKg(12.5, 't') === 12500);
check('lb to kg', Math.abs(b.toKg(100, 'lb') - 45.359) < 0.01);

st = new b.ScaleState();
st.update({ kg_raw: 5000, tare_kg_raw: null, stable: true, motion: false, format: 'test' }, 'x');
st.ts -= 10;
check('stale offline', st.snapshot().kg === null && !st.snapshot().connected);

check('escpos bytes', b.escposBytes('hi')[0] === 0x1b);
check('redact password', (() => {
  const r = b.redactConfig({ cameras: [{ name: 'g', password: 'x',
    snapshot_url: 'http://u:p@192.168.1.64/snap', rtsp_url: '' }] });
  return !('password' in r.cameras[0]) && r.cameras[0].password_set &&
         !r.cameras[0].snapshot_url.includes('p@');
})());

function get(port, path, opts = {}) {
  return new Promise((resolve, reject) => {
    const req = http.request({ host: '127.0.0.1', port, path,
      method: opts.method || 'GET', headers: opts.headers || {} }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers,
                                    body: Buffer.concat(chunks) }));
    });
    req.on('error', reject);
    if (opts.body) req.write(opts.body);
    req.end();
  });
}

(async () => {
  // Mock camera (basic auth) + mock printer
  const JPEG = Buffer.from([0xff, 0xd8, 0xff, 0xd9]);
  const camSrv = http.createServer((req, res) => {
    const auth = req.headers.authorization || '';
    const expect = 'Basic ' + Buffer.from('admin:secret').toString('base64');
    if (auth !== expect) { res.writeHead(401); return res.end(); }
    res.writeHead(200, { 'Content-Type': 'image/jpeg' }); res.end(JPEG);
  });
  await new Promise((r) => camSrv.listen(0, '127.0.0.1', r));
  const camPort = camSrv.address().port;

  const printed = [];
  const printSrv = net.createServer((s) => s.on('data', (d) => printed.push(d)));
  await new Promise((r) => printSrv.listen(0, '127.0.0.1', r));
  const printPort = printSrv.address().port;

  const bridge = new b.Bridge({
    role: 'weighbridge', http_port: 0,
    scale: { transport: 'listen', listen_port: 0 },
    cameras: [{ name: 'gate1', username: 'admin', password: 'secret',
                snapshot_url: `http://127.0.0.1:${camPort}/snap.jpg`, rtsp_url: '' }],
    printer: { enabled: true, host: '127.0.0.1', port: printPort },
    ffmpeg_path: '/nonexistent/ffmpeg'
  });
  // http_port 0 = ephemeral for tests; listen scale on ephemeral too
  bridge.cfg.http_port = 18787;
  bridge.cfg.scale.listen_port = 15199;
  const ok = await bridge.start(true); // simulate
  check('bridge http starts', ok === true);
  await new Promise((r) => setTimeout(r, 1200));

  let r = await get(18787, '/health');
  let j = JSON.parse(r.body);
  check('health ok embedded', r.status === 200 && j.ok && j.embedded && j.simulate);
  check('cors pna header', r.headers['access-control-allow-private-network'] === 'true');
  r = await get(18787, '/weight');
  j = JSON.parse(r.body);
  check('simulate weight', typeof j.kg === 'number' && j.format === 'simulate');
  r = await get(18787, '/devices');
  j = JSON.parse(r.body);
  check('devices no password', j.cameras[0].password_set === true &&
        !JSON.stringify(j).includes('secret'));
  r = await get(18787, '/camera/snapshot?name=gate1');
  check('snapshot proxy + basic auth', r.status === 200 && r.body.equals(JPEG));
  r = await get(18787, '/camera/snapshot?name=nope');
  check('snapshot unknown camera 404', r.status === 404);
  r = await get(18787, '/camera/stream?name=gate1');
  check('stream snapshot-only 501', r.status === 501 &&
        r.body.toString().includes('snapshot-only'));
  r = await get(18787, '/printer/test', { method: 'POST' });
  await new Promise((res) => setTimeout(res, 200));
  check('printer escpos bytes', r.status === 200 && printed.length &&
        printed[printed.length - 1][0] === 0x1b);
  r = await get(18787, '/rfid/scan', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: 'ABC123' }) });
  check('rfid scan', JSON.parse(r.body).code === 'ABC123');
  r = await get(18787, '/config', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cameras: [{ name: 'gate1', password: '',
      snapshot_url: `http://127.0.0.1:${camPort}/snap.jpg` }] }) });
  check('config save keeps password', r.status === 200 &&
        bridge.cfg.cameras[0].password === 'secret');
  r = await get(18787, '/camera/snapshot?name=gate1');
  check('snapshot still works after save', r.status === 200 && r.body.equals(JPEG));

  bridge.stop(); camSrv.close(); printSrv.close();
  console.log(fails.length ? `\nFAILED: ${fails.join(', ')}` : `\n${count}/${count} passed`);
  process.exit(fails.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
