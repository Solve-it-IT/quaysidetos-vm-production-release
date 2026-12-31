'use strict';

const { app, BrowserWindow, ipcMain, Menu, session, shell, dialog, Tray, nativeImage } = require('electron');
const { Bridge, fetchSnapshot, printNetwork, redactConfig } = require('./bridge');
const path = require('path');
const fs = require('fs');
const http = require('http');
const https = require('https');

const CONFIG_PATH = path.join(app.getPath('userData'), 'quayside-client-config.json');
const BRIDGE_CONFIG_PATH = path.join(app.getPath('userData'), 'device-bridge-config.json');

function loadConfig() {
  try {
    if (fs.existsSync(CONFIG_PATH)) {
      return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
    }
  } catch {}
  return { active: null, profiles: [], autoConnect: true, setupDone: false,
           role: '', autoStart: true, simulate: false };
}

function saveConfig(cfg) {
  try {
    fs.mkdirSync(path.dirname(CONFIG_PATH), { recursive: true });
    fs.writeFileSync(CONFIG_PATH, JSON.stringify(cfg, null, 2), 'utf8');
  } catch (e) {
    console.error('Failed to save config:', e);
  }
}

function getOrigin(urlStr) {
  try {
    return new URL(urlStr).origin;
  } catch {
    return '';
  }
}

// Collect all saved HTTP origins and register them BEFORE app.whenReady()
// so Web Serial, Camera, and crypto.randomUUID work on LAN / HTTP VPS without chrome://flags.
const bootConfig = loadConfig();
const httpOrigins = new Set();
const addIfHttp = (u) => {
  const o = getOrigin(u);
  if (o && o.startsWith('http://')) httpOrigins.add(o);
};
if (bootConfig.active && bootConfig.active.url) addIfHttp(bootConfig.active.url);
for (const p of bootConfig.profiles || []) {
  if (p && p.url) addIfHttp(p.url);
}
if (httpOrigins.size > 0) {
  app.commandLine.appendSwitch(
    'unsafely-treat-insecure-origin-as-secure',
    [...httpOrigins].join(',')
  );
}

let mainWin = null;
let pickerWin = null;
let currentMode = 'launcher'; // 'launcher' | 'app' | 'setup'
let tray = null;
let bridge = null;
let quitting = false;

function loadBridgeConfig() {
  try {
    if (fs.existsSync(BRIDGE_CONFIG_PATH)) {
      return JSON.parse(fs.readFileSync(BRIDGE_CONFIG_PATH, 'utf8'));
    }
  } catch {}
  return {};
}

function installerRole() {
  // NSIS role page writes role.txt beside the exe (Windows).
  try {
    const candidates = [
      path.join(path.dirname(app.getPath('exe')), 'role.txt'),
      path.join(__dirname, 'role.txt')
    ];
    for (const f of candidates) {
      if (fs.existsSync(f)) {
        const r = fs.readFileSync(f, 'utf8').trim();
        if (['office', 'weighbridge', 'gate-camera'].includes(r)) return r;
      }
    }
  } catch {}
  return '';
}

function bridgeWanted(cfg) {
  return cfg.simulate || cfg.role === 'weighbridge' || cfg.role === 'gate-camera';
}

async function restartBridge() {
  const cfg = loadConfig();
  if (bridge) { bridge.stop(); bridge = null; }
  if (!bridgeWanted(cfg)) { updateTray(); return null; }
  const bcfg = loadBridgeConfig();
  bcfg.role = cfg.role;
  bcfg.allowed_origins = [...new Set([
    'https://quayside-tos-web.vercel.app',
    ...(bcfg.allowed_origins || []),
    ...(cfg.active && cfg.active.url ? [getOrigin(cfg.active.url)] : [])
  ].filter(Boolean))];
  bridge = new Bridge(bcfg, { configPath: BRIDGE_CONFIG_PATH,
                              log: (m) => console.log(m) });
  await bridge.start(!!cfg.simulate);
  updateTray();
  return bridge;
}

function bridgeStatusText() {
  if (!bridge) return 'Device Bridge: off (Office role)';
  const snap = bridge.scale.snapshot();
  return snap.connected
    ? `Device Bridge: ${snap.kg} kg ${snap.stable ? 'STABLE' : 'moving'}`
    : 'Device Bridge: running, scale not connected';
}

function showMainWindow() {
  if (!mainWin || mainWin.isDestroyed()) { createWindow(); return; }
  if (mainWin.isMinimized()) mainWin.restore();
  mainWin.show();
  mainWin.focus();
}

function updateTray() {
  if (!tray) return;
  tray.setToolTip(`Quayside TOS\n${bridgeStatusText()}`);
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'Open Quayside', click: showMainWindow },
    { label: bridgeStatusText(), enabled: false },
    { label: 'Device Bridge Settings…', click: () => { showMainWindow(); showSetup(); } },
    { type: 'separator' },
    { label: 'Quit Quayside', click: () => { quitting = true; app.quit(); } }
  ]));
}

function createTray() {
  if (tray) return;
  const iconPath = path.join(__dirname, 'build', 'icon.png');
  let icon = nativeImage.createFromPath(iconPath);
  if (!icon.isEmpty()) icon = icon.resize({ width: 16, height: 16 });
  tray = new Tray(icon.isEmpty() ? nativeImage.createEmpty() : icon);
  tray.on('click', showMainWindow);
  tray.on('double-click', showMainWindow);
  updateTray();
  setInterval(updateTray, 5000);
}

function applyAutoStart(cfg) {
  try {
    app.setLoginItemSettings({
      openAtLogin: cfg.autoStart !== false && bridgeWanted(cfg),
      openAsHidden: true
    });
  } catch {}
}

// Keep a single instance so operators don't open duplicate weighbridge windows
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWin) {
      if (mainWin.isMinimized()) mainWin.restore();
      mainWin.show();
      mainWin.focus();
    }
  });
}

function normalizeUrl(mode, rawHost, protocol) {
  let s = String(rawHost || '').trim();
  if (!s) throw new Error('Please enter a server IP address or domain.');
  s = s.replace(/\/+$/, '');

  if (/^https?:\/\//i.test(s)) {
    const u = new URL(s);
    return u.origin;
  }

  let proto = protocol || (mode === 'local' ? 'http' : 'https');
  if (mode === 'cloud') proto = 'https';

  // For Local VM, default port 8080 if no port was typed
  if (mode === 'local' && !s.includes(':')) {
    s = s + ':8080';
  }
  const u = new URL(`${proto}://${s}`);
  return u.origin;
}

function probeServer(baseUrl) {
  const tryUrl = (target) =>
    new Promise((resolve) => {
      const mod = target.startsWith('https://') ? https : http;
      const req = mod.get(target, { timeout: 6000 }, (res) => {
        let data = '';
        res.on('data', (c) => {
          if (data.length < 16384) data += c;
        });
        res.on('end', () => resolve({ ok: res.statusCode >= 200 && res.statusCode < 400, status: res.statusCode, body: data }));
      });
      req.on('timeout', () => {
        req.destroy();
        resolve({ ok: false, error: 'Connection timed out (6s)' });
      });
      req.on('error', (err) => {
        resolve({ ok: false, error: err.message || 'Unreachable' });
      });
    });

  return (async () => {
    // 1. Check /api/branding (exists on both Cloud and VM)
    const b = await tryUrl(`${baseUrl}/api/branding`);
    if (b.ok) {
      let name = 'Quayside TOS';
      try {
        const j = JSON.parse(b.body);
        if (j && j.app_name) name = j.app_name;
      } catch {}
      return { ok: true, name, status: b.status };
    }
    // 2. Fallback to /healthz (VM health endpoint)
    const h = await tryUrl(`${baseUrl}/healthz`);
    if (h.ok) return { ok: true, name: 'Quayside TOS (VM)', status: h.status };
    // 3. Fallback to root /
    const r = await tryUrl(`${baseUrl}/`);
    if (r.ok) return { ok: true, name: 'Quayside TOS', status: r.status };
    return { ok: false, error: b.error || r.error || `HTTP ${r.status || 'Error'}` };
  })();
}

function openSerialPicker(portList, callback) {
  if (!portList || portList.length === 0) {
    dialog.showMessageBox(mainWin, {
      type: 'info',
      title: 'No Serial Devices Found',
      message: 'No COM / USB serial devices detected.',
      detail: 'Plug in your weighbridge scale, ESC/POS printer, or RFID reader and try again.'
    });
    return callback('');
  }

  let settled = false;
  const finish = (portId) => {
    if (settled) return;
    settled = true;
    ipcMain.removeAllListeners('serial-picker-choice');
    if (pickerWin && !pickerWin.isDestroyed()) pickerWin.close();
    pickerWin = null;
    callback(portId || '');
  };

  ipcMain.once('serial-picker-choice', (_e, portId) => finish(portId));

  pickerWin = new BrowserWindow({
    parent: mainWin,
    modal: true,
    width: 460,
    height: 400,
    resizable: false,
    minimizable: false,
    maximizable: false,
    title: 'Select Serial Device',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });
  pickerWin.setMenuBarVisibility(false);
  pickerWin.on('closed', () => finish(''));
  pickerWin.loadFile(path.join(__dirname, 'serial-picker.html'));
  pickerWin.webContents.once('did-finish-load', () => {
    pickerWin.webContents.send('serial-ports', portList);
  });
}

function setupPermissions() {
  const ses = session.defaultSession;

  // Auto-grant camera, serial, clipboard, and notification permissions
  ses.setPermissionCheckHandler((_wc, permission) => {
    const allowed = ['media', 'serial', 'clipboard-read', 'clipboard-sanitized-write', 'notifications', 'fullscreen'];
    return allowed.includes(permission);
  });

  ses.setPermissionRequestHandler((_wc, permission, callback) => {
    const allowed = ['media', 'serial', 'clipboard-read', 'clipboard-sanitized-write', 'notifications', 'fullscreen'];
    callback(allowed.includes(permission));
  });

  // Allow previously paired serial devices to auto-reconnect via navigator.serial.getPorts()
  ses.setDevicePermissionHandler((details) => {
    if (details.deviceType === 'serial') return true;
    return false;
  });

  // Show serial port picker when Quayside calls navigator.serial.requestPort()
  ses.on('select-serial-port', (event, portList, _webContents, callback) => {
    event.preventDefault();
    openSerialPicker(portList, callback);
  });
}

function buildMenu() {
  const isMac = process.platform === 'darwin';
  const template = [
    ...(isMac ? [{ role: 'appMenu' }] : []),
    {
      label: 'Server',
      submenu: [
        {
          label: 'Switch Server (Local / VPS / Cloud)…',
          accelerator: 'CmdOrCtrl+Shift+S',
          click: () => showLauncher()
        },
        {
          label: 'Device Bridge Settings…',
          click: () => showSetup()
        },
        {
          label: 'Reload',
          accelerator: 'CmdOrCtrl+R',
          click: () => mainWin && mainWin.webContents.reload()
        },
        {
          label: 'Hard Reload (Clear Cache)',
          accelerator: 'CmdOrCtrl+Shift+R',
          click: async () => {
            if (!mainWin) return;
            await session.defaultSession.clearCache();
            mainWin.webContents.reloadIgnoringCache();
          }
        },
        { type: 'separator' },
        isMac ? { role: 'close' } : { role: 'quit' }
      ]
    },
    { role: 'editMenu' },
    {
      label: 'View',
      submenu: [
        { role: 'togglefullscreen' },
        { type: 'separator' },
        { role: 'resetZoom' },
        { role: 'zoomIn' },
        { role: 'zoomOut' },
        { type: 'separator' },
        { role: 'toggleDevTools' }
      ]
    },
    { role: 'windowMenu' }
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function showLauncher(errorMessage = '') {
  currentMode = 'launcher';
  if (!mainWin) return;
  mainWin.setTitle('Quayside TOS — Connect to Server');
  mainWin.loadFile(path.join(__dirname, 'launcher.html')).then(() => {
    if (errorMessage) {
      mainWin.webContents.send('launcher-error', errorMessage);
    }
  });
}

function showSetup() {
  currentMode = 'setup';
  if (!mainWin) return;
  mainWin.setTitle('Quayside TOS — Setup');
  mainWin.loadFile(path.join(__dirname, 'setup.html'));
}

function connectToUrl(targetUrl, profileName = '') {
  const origin = getOrigin(targetUrl);
  // If this is a brand-new HTTP origin not yet registered on Chromium's command line,
  // relaunch Electron once (~0.5s) so Web Serial & Camera are unlocked immediately.
  if (origin.startsWith('http://') && !httpOrigins.has(origin)) {
    app.relaunch();
    app.exit(0);
    return;
  }
  currentMode = 'app';
  mainWin.setTitle(profileName ? `Quayside TOS — ${profileName}` : 'Quayside TOS');
  mainWin.loadURL(targetUrl);
}

function createWindow() {
  mainWin = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 960,
    minHeight: 620,
    title: 'Quayside TOS',
    backgroundColor: '#e4eaf1',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false
    }
  });

  // Handle popups (e.g. Print Preview "New Tab" or photo links)
  mainWin.webContents.setWindowOpenHandler(({ url }) => {
    if (!url || url === 'about:blank') {
      return {
        action: 'allow',
        overrideBrowserWindowOptions: {
          width: 980,
          height: 820,
          autoHideMenuBar: true,
          webPreferences: { contextIsolation: true, nodeIntegration: false }
        }
      };
    }
    const curOrigin = getOrigin(mainWin.webContents.getURL());
    if (curOrigin && getOrigin(url) === curOrigin) {
      return {
        action: 'allow',
        overrideBrowserWindowOptions: {
          width: 1080,
          height: 820,
          autoHideMenuBar: true,
          webPreferences: { contextIsolation: true, nodeIntegration: false }
        }
      };
    }
    shell.openExternal(url);
    return { action: 'deny' };
  });

  // If the saved server fails to load (e.g. VM offline / IP changed), return to launcher with clear message
  mainWin.webContents.on('did-fail-load', (_e, code, desc, validatedURL, isMainFrame) => {
    if (!isMainFrame || currentMode !== 'app' || code === -3) return;
    showLauncher(`Could not reach ${validatedURL} (${desc || code}). Check the server or switch connection.`);
  });

  // Closing the window minimises to tray; the embedded Device Bridge
  // keeps running for the scale/camera. Quit from the tray menu.
  mainWin.on('close', (e) => {
    const cfg2 = loadConfig();
    if (!quitting && bridgeWanted(cfg2)) {
      e.preventDefault();
      mainWin.hide();
    }
  });

  const cfg = loadConfig();
  if (!cfg.setupDone) {
    showSetup();
  } else if (cfg.autoConnect !== false && cfg.active && cfg.active.url) {
    connectToUrl(cfg.active.url, cfg.active.name || '');
  } else {
    showLauncher();
  }
}

// ---------- IPC Handlers ----------
ipcMain.handle('cfg:get', () => loadConfig());

ipcMain.handle('cfg:test', async (_e, { mode, host, protocol }) => {
  try {
    const url = normalizeUrl(mode, host, protocol);
    const res = await probeServer(url);
    return { ...res, url };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

ipcMain.handle('cfg:connect', async (_e, { mode, host, protocol, name, autoConnect }) => {
  const url = normalizeUrl(mode, host, protocol);
  const cfg = loadConfig();
  const label = (name || '').trim() || (mode === 'local' ? `Local Server (${host})` : mode === 'vps' ? `Cloud VPS (${host})` : `Quayside Cloud (${host})`);
  const entry = {
    id: `${mode}:${url}`,
    mode,
    host: String(host || '').trim(),
    protocol: url.startsWith('https://') ? 'https' : 'http',
    url,
    name: label,
    lastUsed: new Date().toISOString()
  };

  cfg.active = entry;
  cfg.autoConnect = autoConnect !== false;
  cfg.profiles = [entry, ...(cfg.profiles || []).filter((p) => p.url !== url)].slice(0, 10);
  saveConfig(cfg);

  const needsRelaunch = url.startsWith('http://') && !httpOrigins.has(url);
  setTimeout(() => connectToUrl(url, label), 120);
  return { ok: true, url, needsRelaunch };
});

ipcMain.handle('cfg:delete-profile', (_e, url) => {
  const cfg = loadConfig();
  cfg.profiles = (cfg.profiles || []).filter((p) => p.url !== url);
  if (cfg.active && cfg.active.url === url) cfg.active = null;
  saveConfig(cfg);
  return cfg;
});

// ---------- Setup wizard / Device Bridge IPC ----------
ipcMain.handle('setup:get', () => {
  const cfg = loadConfig();
  if (!cfg.role) cfg.role = installerRole();
  return { ...cfg, bridge: redactConfig(loadBridgeConfig()) };
});

async function saveSetup(payload) {
  const cfg = loadConfig();
  cfg.role = payload.role || 'office';
  cfg.autoStart = payload.autoStart !== false;
  cfg.autoConnect = payload.autoConnect !== false;
  cfg.simulate = !!payload.simulate;
  cfg.setupDone = true;
  saveConfig(cfg);
  // Bridge config (camera password blank = keep saved, handled in Bridge)
  const tmp = new Bridge(loadBridgeConfig(), { configPath: BRIDGE_CONFIG_PATH });
  tmp.applyConfig({ ...(payload.bridge || {}), role: cfg.role });
  applyAutoStart(cfg);
  await restartBridge();
  return cfg;
}

ipcMain.handle('setup:save', async (_e, payload) => {
  const cfg = await saveSetup(payload);
  if (payload.host) {
    const url = normalizeUrl(payload.mode || 'local', payload.host,
                             payload.mode === 'local' ? 'http' : 'https');
    const entry = { id: `${payload.mode}:${url}`, mode: payload.mode || 'local',
      host: String(payload.host).trim(),
      protocol: url.startsWith('https://') ? 'https' : 'http', url,
      name: cfg.role === 'weighbridge' ? 'Weighbridge' :
            cfg.role === 'gate-camera' ? 'Gate / Camera' : 'Office',
      lastUsed: new Date().toISOString() };
    const c2 = loadConfig();
    c2.active = entry;
    c2.profiles = [entry, ...(c2.profiles || []).filter((p) => p.url !== url)].slice(0, 10);
    saveConfig(c2);
    await restartBridge();
    setTimeout(() => connectToUrl(url, entry.name), 120);
    return { ok: true, message: 'Saved. Opening Quayside…' };
  }
  showLauncher();
  return { ok: true, message: 'Saved. Enter the server address to connect.' };
});

ipcMain.handle('bridge:test', async (_e, payload) => {
  await saveSetup({ ...payload, host: payload.host || '' });
  if (!bridge) return { ok: false, message: 'Bridge is off for Office role. Choose Weighbridge or Gate / Camera.' };
  await new Promise((r) => setTimeout(r, 1600));
  const snap = bridge.scale.snapshot();
  return snap.connected
    ? { ok: true, message: `Bridge OK — scale ${snap.kg} kg ${snap.stable ? 'STABLE' : '(moving)'} [${snap.format}] via http://127.0.0.1:8787/weight` }
    : { ok: false, message: `Bridge running on http://127.0.0.1:8787 but no scale data yet. ${snap.error || 'Check IND570 Print Client -> this PC IP:15131, or tick Simulate.'}` };
});

ipcMain.handle('bridge:camera-test', async (_e, payload) => {
  await saveSetup({ ...payload, host: payload.host || '' });
  const cam = ((loadBridgeConfig().cameras) || [])[0];
  if (!cam || !cam.snapshot_url) return { ok: false, message: 'Enter a camera snapshot URL first.' };
  try {
    const { body, ctype } = await fetchSnapshot(cam);
    return { ok: true, message: `Camera OK — snapshot ${body.length} bytes (${ctype}).` };
  } catch (e) {
    return { ok: false, message: `Camera failed: ${e.message}. Check snapshot URL, username/password, same LAN/reachable subnet.` };
  }
});

ipcMain.handle('bridge:printer-test', async (_e, payload) => {
  await saveSetup({ ...payload, host: payload.host || '' });
  const pcfg = loadBridgeConfig().printer || {};
  if (!pcfg.host) return { ok: false, message: 'Enter a printer IP first.' };
  try {
    const n = await printNetwork(pcfg.host, pcfg.port || 9100,
      'Quayside TOS\nPrinter test OK\n');
    return { ok: true, message: `Printer OK — sent ${n} bytes to ${pcfg.host}:${pcfg.port || 9100}.` };
  } catch (e) {
    return { ok: false, message: `Printer failed: ${e.message}. Check printer IP/port 9100 and network.` };
  }
});

app.whenReady().then(async () => {
  setupPermissions();
  buildMenu();
  createTray();
  const bootCfg = loadConfig();
  applyAutoStart(bootCfg);
  await restartBridge();
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  // With the bridge running, closing the window keeps the app in the
  // tray (see mainWin close handler). Only quit when bridge is off.
  if (process.platform !== 'darwin' && !bridgeWanted(loadConfig())) app.quit();
});

app.on('before-quit', () => {
  quitting = true;
  if (bridge) bridge.stop();
});
