const { app, BrowserWindow, Tray, Menu, globalShortcut, ipcMain, Notification, shell, screen, dialog, powerMonitor } = require("electron");
const path = require("path");
const { execFile, spawn } = require("child_process");
const fs = require("fs");
const { randomUUID } = require("node:crypto");

const connectorChannel = randomUUID();
let openingConnector = false;
const HEADLESS_TEST = process.env.MONDAY_HEADLESS_TEST === "1";

const NOTCH_CANVAS_WIDTH = 680;
const NOTCH_CANVAS_HEIGHT = 236;
const SIDEPANEL_CANVAS_WIDTH = 340;
const MIN_MAIN_WIDTH = 900;
const MIN_MAIN_HEIGHT = 600;
let windowBoundsSaveTimer = null;
let isReclampingBounds = false;

let mainWindow = null;
let compactWindow = null;
let notchWindow = null;
let sidePanelWindow = null;
let sidePanelExpanded = false;
let sidePanelHideMode = "show";
let sidePanelHiddenUntil = "";
let sidePanelShortcutLabel = "Alt+`";
let sidePanelSnoozeTimer = null;
let mainWindowDestroyTimer = null;
let mainWindowCloseToTray = true;
let mainDragState = null;
let tray = null;
let backendProc = null;
let isQuitting = false;

let notchPrefHidden = false;
let notchFullscreenHidden = false;
let notchManualHidden = false;
let notchActiveMonitor = null;

const BACKEND_PORT = process.env.MONDAY_PORT || "8765";
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`;

function resolvePythonExecutable() {
  const candidates = [
    process.env.MONDAY_PYTHON,
    path.join(process.env.LOCALAPPDATA || "", "Python", "bin", "python.exe"),
    path.join(process.env.LOCALAPPDATA || "", "Python", "pythoncore-3.14-64", "python.exe"),
    "python",
  ].filter(Boolean);

  for (const c of candidates) {
    if (c === "python" || fs.existsSync(c)) {
      return c;
    }
  }
  return "python";
}

function resolveBackendPaths() {
  if (app.isPackaged) {
    return {
      backendDir: path.join(process.resourcesPath, "backend"),
      brandPath: path.join(process.resourcesPath, "design-system", "brand.json"),
      dataRoot: path.join(app.getPath("userData"), "monday-data"),
    };
  }
  const repoRoot = path.resolve(__dirname, "..", "..", "..");
  return {
    backendDir: path.join(repoRoot, "services", "backend"),
    brandPath: path.join(repoRoot, "packages", "design-system", "brand.json"),
    dataRoot: path.join(repoRoot, "workspace"),
  };
}

function startBackendSidecar() {
  const py = resolvePythonExecutable();
  const { backendDir, brandPath, dataRoot } = resolveBackendPaths();
  fs.mkdirSync(dataRoot, { recursive: true });

  const env = {
    ...process.env,
    PYTHONPATH: backendDir,
    MONDAY_PORT: BACKEND_PORT,
    MONDAY_CONNECTOR_CHANNEL: connectorChannel,
    MONDAY_BRAND_CONFIG: brandPath,
    MONDAY_SANDBOX_ROOT: process.env.MONDAY_SANDBOX_ROOT || dataRoot,
    MONDAY_UI_DIST_DIR: path.join(__dirname, "..", "dist"),
  };
  if (app.isPackaged) {
    env.MONDAY_DB_PATH = path.join(app.getPath("userData"), "monday.db");
  }

  const bindHost = process.env.MONDAY_REMOTE_ACCESS === "0" ? "127.0.0.1" : "0.0.0.0";
  backendProc = spawn(
    py,
    ["-m", "uvicorn", "app.main:app", "--host", bindHost, "--port", BACKEND_PORT],
    { cwd: backendDir, env, stdio: "pipe", windowsHide: true }
  );

  backendProc.stdout.on("data", (d) => console.log(`[MONDAY-Backend] ${d.toString().trim()}`));
  backendProc.stderr.on("data", (d) => console.error(`[MONDAY-Backend] ${d.toString().trim()}`));
}

function getAppUrl(mode = "workspace") {
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  if (devUrl) {
    return `${devUrl}?mode=${mode}`;
  }
  const indexFile = path.join(__dirname, "..", "dist", "index.html");
  return `file://${indexFile}?mode=${mode}`;
}

function snapDip(val) {
  return Math.max(44, Math.round(val / 4) * 4);
}

function clampWindowToScreen(x, y, width, height) {
  const probePoint = {
    x: Math.round(x + width / 2),
    y: Math.round(y + height / 2),
  };
  const targetDisplay = screen.getDisplayNearestPoint(probePoint).workArea;
  const minX = Math.ceil((targetDisplay.x + 4) / 4) * 4;
  const minY = Math.ceil((targetDisplay.y + 4) / 4) * 4;
  const maxX = Math.max(minX, Math.floor((targetDisplay.x + targetDisplay.width - width - 4) / 4) * 4);
  const maxY = Math.max(minY, Math.floor((targetDisplay.y + targetDisplay.height - height - 4) / 4) * 4);
  const snappedX = Math.round(x / 4) * 4;
  const snappedY = Math.round(y / 4) * 4;
  return {
    x: Math.max(minX, Math.min(snappedX, maxX)),
    y: Math.max(minY, Math.min(snappedY, maxY)),
    display: targetDisplay,
  };
}

function getMonitorKey(display) {
  const b = display?.bounds || { width: 1920, height: 1080 };
  const scale = Number(display?.scaleFactor || 1).toFixed(2);
  return `${display?.id || "primary"}:${b.width}x${b.height}@${scale}`;
}

function getWindowBoundsStorePath() {
  return path.join(app.getPath("userData"), "window-bounds.json");
}

function loadWindowBoundsStore() {
  try {
    const raw = fs.readFileSync(getWindowBoundsStorePath(), "utf8");
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : { monitors: {} };
  } catch {
    return { monitors: {} };
  }
}

function clampMainBoundsToWorkArea(rawBounds, display) {
  const wa = (display || screen.getPrimaryDisplay()).workArea;
  const effMinW = Math.min(MIN_MAIN_WIDTH, wa.width);
  const effMinH = Math.min(MIN_MAIN_HEIGHT, wa.height);
  const width = Math.max(effMinW, Math.min(snapDip(rawBounds.width || 1240), wa.width));
  const height = Math.max(effMinH, Math.min(snapDip(rawBounds.height || 820), wa.height));
  const maxX = wa.x + Math.max(0, wa.width - width);
  const maxY = wa.y + Math.max(0, wa.height - height);
  const fallbackX = wa.x + Math.round((wa.width - width) / 2);
  const fallbackY = wa.y + Math.round((wa.height - height) / 2);
  const rawX = typeof rawBounds.x === "number" ? Math.round(rawBounds.x) : fallbackX;
  const rawY = typeof rawBounds.y === "number" ? Math.round(rawBounds.y) : fallbackY;
  return {
    x: Math.max(wa.x, Math.min(rawX, maxX)),
    y: Math.max(wa.y, Math.min(rawY, maxY)),
    width,
    height,
    minWidth: effMinW,
    minHeight: effMinH,
  };
}

function saveMainWindowBoundsNow() {
  if (!mainWindow || mainWindow.isDestroyed() || mainDragState?.active) return;
  try {
    const isMax = mainWindow.isMaximized();
    const raw = isMax && typeof mainWindow.getNormalBounds === "function"
      ? mainWindow.getNormalBounds()
      : mainWindow.getBounds();
    const display = screen.getDisplayMatching(raw);
    const key = getMonitorKey(display);
    const clamped = clampMainBoundsToWorkArea(raw, display);
    const store = loadWindowBoundsStore();
    store.monitors = store.monitors && typeof store.monitors === "object" ? store.monitors : {};
    store.lastMonitorKey = key;
    store.monitors[key] = {
      x: clamped.x,
      y: clamped.y,
      width: clamped.width,
      height: clamped.height,
      maximized: isMax,
    };
    fs.mkdirSync(path.dirname(getWindowBoundsStorePath()), { recursive: true });
    fs.writeFileSync(getWindowBoundsStorePath(), JSON.stringify(store, null, 2), "utf8");
  } catch {
    // Non-fatal persistence safeguard
  }
}

function scheduleSaveMainWindowBounds() {
  clearTimeout(windowBoundsSaveTimer);
  windowBoundsSaveTimer = setTimeout(saveMainWindowBoundsNow, 180);
}

function reclampMainWindowToScreen() {
  if (!mainWindow || mainWindow.isDestroyed() || mainWindow.isMaximized() || mainDragState?.active || isReclampingBounds) return;
  const b = mainWindow.getBounds();
  const display = screen.getDisplayMatching(b);
  const clamped = clampMainBoundsToWorkArea(b, display);
  mainWindow.setMinimumSize(clamped.minWidth, clamped.minHeight);
  if (b.x !== clamped.x || b.y !== clamped.y || b.width !== clamped.width || b.height !== clamped.height) {
    isReclampingBounds = true;
    try {
      mainWindow.setBounds({ x: clamped.x, y: clamped.y, width: clamped.width, height: clamped.height }, false);
    } finally {
      isReclampingBounds = false;
    }
  }
}

function createWorkspaceWindow() {
  clearTimeout(mainWindowDestroyTimer);
  if (mainWindow && !mainWindow.isDestroyed()) {
    reclampMainWindowToScreen();
    if (!HEADLESS_TEST) {
      mainWindow.show();
      mainWindow.focus();
    }
    return;
  }

  const displays = screen.getAllDisplays();
  const store = loadWindowBoundsStore();
  let targetDisplay = screen.getPrimaryDisplay();
  if (store.lastMonitorKey) {
    const matched = displays.find((d) => getMonitorKey(d) === store.lastMonitorKey);
    if (matched) targetDisplay = matched;
  }
  const key = getMonitorKey(targetDisplay);
  const saved = store.monitors?.[key];
  const wa = targetDisplay.workArea;
  const defaultBounds = {
    width: Math.min(1240, Math.max(Math.min(MIN_MAIN_WIDTH, wa.width), wa.width - 40)),
    height: Math.min(820, Math.max(Math.min(MIN_MAIN_HEIGHT, wa.height), wa.height - 40)),
  };
  const initial = clampMainBoundsToWorkArea(saved || defaultBounds, targetDisplay);

  mainWindow = new BrowserWindow({
    x: initial.x,
    y: initial.y,
    width: initial.width,
    height: initial.height,
    minWidth: initial.minWidth,
    minHeight: initial.minHeight,
    show: !HEADLESS_TEST,
    frame: false,
    titleBarStyle: "hidden",
    title: "MONDAY",
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    backgroundColor: "#0B0909",
    ...(process.platform === "win32" ? { backgroundMaterial: "acrylic" } : {}),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: true,
    },
  });
  if (saved?.maximized && !HEADLESS_TEST) {
    mainWindow.maximize();
  }

  mainWindow.loadURL(getAppUrl("workspace"));

  const syncMainVisibility = (hidden) => {
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("monday:window-visibility", !hidden);
    }
    if (hidden) {
      saveMainWindowBoundsNow();
      clearTimeout(mainWindowDestroyTimer);
      mainWindowDestroyTimer = setTimeout(() => {
        if (mainWindow && !mainWindow.isDestroyed() && !mainWindow.isVisible() && mainWindowCloseToTray && !isQuitting) {
          mainWindow.destroy();
          mainWindow = null;
        }
      }, 3000);
    } else {
      clearTimeout(mainWindowDestroyTimer);
    }
    fetch(`${BACKEND_URL}/api/v1/desktop/window-visibility`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ main_window_hidden: Boolean(hidden) }),
    }).catch(() => {});
  };

  mainWindow.on("move", () => { reclampMainWindowToScreen(); scheduleSaveMainWindowBounds(); });
  mainWindow.on("resize", () => { reclampMainWindowToScreen(); scheduleSaveMainWindowBounds(); });
  mainWindow.on("moved", () => { reclampMainWindowToScreen(); scheduleSaveMainWindowBounds(); });
  mainWindow.on("resized", () => { reclampMainWindowToScreen(); scheduleSaveMainWindowBounds(); });
  mainWindow.on("maximize", scheduleSaveMainWindowBounds);
  mainWindow.on("unmaximize", scheduleSaveMainWindowBounds);
  mainWindow.on("hide", () => { syncMainVisibility(true); reassertNotchZOrder(); });
  mainWindow.on("minimize", () => { syncMainVisibility(true); reassertNotchZOrder(); });
  mainWindow.on("show", () => { syncMainVisibility(false); reassertNotchZOrder(); });
  mainWindow.on("focus", () => { reassertNotchZOrder(); });
  mainWindow.on("restore", () => { syncMainVisibility(false); reassertNotchZOrder(); });

  mainWindow.on("close", (e) => {
    saveMainWindowBoundsNow();
    if (!isQuitting && mainWindowCloseToTray) {
      e.preventDefault();
      mainWindow.hide();
      syncMainVisibility(true);
      if (!HEADLESS_TEST && Notification.isSupported()) {
        new Notification({
          title: "MONDAY is still running in the background",
          body: "Use the top Notch or press Ctrl+Shift+M anytime.",
        }).show();
      }
    } else if (!isQuitting && !mainWindowCloseToTray) {
      isQuitting = true;
      app.quit();
    }
  });
}

function startMainWindowDrag() {
  if (!mainWindow || mainWindow.isDestroyed()) return null;
  if (mainWindow.isMaximized()) return null;
  const b0 = mainWindow.getBounds();
  const fixedW = snapDip(b0.width);
  const fixedH = snapDip(b0.height);
  mainWindow.setBounds({ x: Math.round(b0.x), y: Math.round(b0.y), width: fixedW, height: fixedH }, false);
  const settled = mainWindow.getBounds();
  mainDragState = {
    active: true,
    startX: Math.round(settled.x),
    startY: Math.round(settled.y),
    width: fixedW,
    height: fixedH,
  };
  return mainDragState;
}

function moveMainWindowDrag(totalDx, totalDy) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (!mainDragState || !mainDragState.active) {
    if (!startMainWindowDrag()) return;
  }
  const { width, height, startX, startY } = mainDragState;
  const clamped = clampWindowToScreen(startX + Math.round(totalDx), startY + Math.round(totalDy), width, height);
  mainWindow.setBounds({ x: clamped.x, y: clamped.y, width, height }, false);
}

function endMainWindowDrag() {
  if (!mainDragState) return;
  mainDragState.active = false;
  mainDragState = null;
}

function resolveNotchDisplay() {
  if (notchActiveMonitor && typeof notchActiveMonitor.width === "number" && notchActiveMonitor.width > 0) {
    try {
      const center = {
        x: Math.round(notchActiveMonitor.x + notchActiveMonitor.width / 2),
        y: Math.round(notchActiveMonitor.y + notchActiveMonitor.height / 2),
      };
      return screen.getDisplayNearestPoint(center);
    } catch {
      // fall back to cursor/primary below
    }
  }
  try {
    return screen.getDisplayNearestPoint(screen.getCursorScreenPoint());
  } catch {
    return screen.getPrimaryDisplay();
  }
}

function positionNotchWindow() {
  if (!notchWindow || notchWindow.isDestroyed()) return;
  const display = resolveNotchDisplay();
  const bounds = display.bounds;
  const width = Math.min(NOTCH_CANVAS_WIDTH, bounds.width);
  const height = NOTCH_CANVAS_HEIGHT;
  const x = Math.round(bounds.x + (bounds.width - width) / 2);
  const y = bounds.y;
  notchWindow.setBounds({ x, y, width, height }, false);
}

let notchBumpCursorTimer = null;
let notchLastCursorInside = null;
let notchIsBumpMode = true;

function reassertNotchZOrder() {
  if (!notchWindow || notchWindow.isDestroyed()) return;
  if (notchPrefHidden || notchFullscreenHidden || notchManualHidden) return;
  try {
    notchWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
    notchWindow.setAlwaysOnTop(true, "screen-saver");
    if (typeof notchWindow.moveTop === "function" && notchWindow.isVisible()) {
      notchWindow.moveTop();
    }
  } catch {}
}

function updateNotchBumpCursorWatch(isBump) {
  notchIsBumpMode = Boolean(isBump);
  if (!notchWindow || notchWindow.isDestroyed()) {
    if (notchBumpCursorTimer) {
      clearInterval(notchBumpCursorTimer);
      notchBumpCursorTimer = null;
    }
    return;
  }
  if (notchBumpCursorTimer) return;
  notchLastCursorInside = null;
  // Lightweight 20 Hz (50ms) cursor watch: triggers hotzone entry in bump state AND prevents missed mouseleave when open
  notchBumpCursorTimer = setInterval(() => {
    if (!notchWindow || notchWindow.isDestroyed() || notchPrefHidden || notchFullscreenHidden || notchManualHidden) {
      return;
    }
    try {
      const pt = screen.getCursorScreenPoint();
      const disp = screen.getDisplayNearestPoint(pt);
      const b = disp.bounds;
      const cx = b.x + b.width / 2;
      const relY = pt.y - b.y;
      if (notchIsBumpMode) {
        const inside =
          (relY >= -2 && relY <= 8 && Math.abs(pt.x - cx) <= 120) ||
          (relY >= -2 && relY <= 14 && Math.abs(pt.x - cx) <= 72);
        if (inside !== notchLastCursorInside) {
          notchLastCursorInside = inside;
          notchWindow.webContents.send("monday:notch-hotzone", { inside, forceLeaveDom: !inside });
        }
      } else {
        const outsideOpenNotch = relY > 236 || Math.abs(pt.x - cx) > 340;
        if (outsideOpenNotch && notchLastCursorInside !== false) {
          notchLastCursorInside = false;
          notchWindow.webContents.send("monday:notch-hotzone", { inside: false, forceLeaveDom: true });
        }
      }
    } catch {}
  }, 50);
}

function syncNotchVisibility() {
  if (!notchWindow || notchWindow.isDestroyed()) return;
  const shouldHide = notchPrefHidden || notchFullscreenHidden || notchManualHidden;
  if (shouldHide) {
    if (notchWindow.isVisible()) notchWindow.hide();
    updateNotchBumpCursorWatch(false);
    return;
  }
  positionNotchWindow();
  if (!HEADLESS_TEST && !notchWindow.isVisible()) {
    notchWindow.showInactive();
  }
  reassertNotchZOrder();
}

function createNotchWindow() {
  if (notchWindow && !notchWindow.isDestroyed()) {
    notchManualHidden = notchWindow.isVisible();
    syncNotchVisibility();
    return;
  }

  const display = resolveNotchDisplay();
  const bounds = display.bounds;
  const width = Math.min(NOTCH_CANVAS_WIDTH, bounds.width);
  const height = NOTCH_CANVAS_HEIGHT;
  const x = Math.round(bounds.x + (bounds.width - width) / 2);
  const y = bounds.y;

  notchWindow = new BrowserWindow({
    width,
    height,
    minWidth: width,
    minHeight: height,
    maxWidth: width,
    maxHeight: height,
    x,
    y,
    show: false,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    movable: false,
    skipTaskbar: true,
    hasShadow: false,
    focusable: false,
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: true,
    },
  });

  notchWindow.loadURL(getAppUrl("island"));
  const applyNotchWinFlags = () => {
    if (!notchWindow || notchWindow.isDestroyed()) return;
    notchWindow.setBounds({ x, y, width, height }, false);
    notchWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
    notchWindow.setAlwaysOnTop(true, "screen-saver");
    if (!HEADLESS_TEST) {
      notchWindow.showInactive();
    }
    notchWindow.setIgnoreMouseEvents(true, { forward: true });
    reassertNotchZOrder();
  };
  notchWindow.once("ready-to-show", applyNotchWinFlags);
  notchWindow.webContents.once("did-finish-load", () => {
    applyNotchWinFlags();
    updateNotchBumpCursorWatch(true);
  });
}

function positionSidePanelWindow() {
  if (!sidePanelWindow || sidePanelWindow.isDestroyed()) return;
  const display = resolveNotchDisplay();
  const wa = display.workArea;
  const width = Math.min(SIDEPANEL_CANVAS_WIDTH, wa.width);
  const height = Math.max(120, wa.height);
  const cur = sidePanelWindow.getBounds();
  if (cur.x !== wa.x || cur.y !== wa.y || cur.width !== width || cur.height !== height) {
    sidePanelWindow.setBounds({ x: wa.x, y: wa.y, width, height }, false);
  }
  const payload = {
    monitorKey: getMonitorKey(display),
    x: wa.x,
    y: wa.y,
    width: wa.width,
    height,
    scaleFactor: display.scaleFactor || 1,
  };
  try {
    sidePanelWindow.webContents.send("monday:sidepanel-monitor-info", payload);
  } catch {}
}

function isSidePanelSnoozedNow() {
  if (sidePanelHideMode === "hidden") return true;
  if (!sidePanelHiddenUntil) return false;
  const ts = Date.parse(sidePanelHiddenUntil);
  return Number.isFinite(ts) && ts > Date.now();
}

function syncSidePanelVisibility() {
  if (!sidePanelWindow || sidePanelWindow.isDestroyed()) return;
  const shouldHide = notchFullscreenHidden || (isSidePanelSnoozedNow() && !sidePanelExpanded);
  if (shouldHide) {
    if (sidePanelWindow.isVisible()) sidePanelWindow.hide();
    return;
  }
  positionSidePanelWindow();
  if (!HEADLESS_TEST && !sidePanelWindow.isVisible()) {
    sidePanelWindow.showInactive();
  }
}

function updateTrayMenu() {
  if (!tray) return;
  const snoozed = isSidePanelSnoozedNow();
  let sideLabel = `Open Side History (${sidePanelShortcutLabel})`;
  if (snoozed) {
    if (sidePanelHiddenUntil && Date.parse(sidePanelHiddenUntil) > Date.now()) {
      const untilStr = new Date(sidePanelHiddenUntil).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
      sideLabel = `Show side handle (hidden until ${untilStr})`;
    } else {
      sideLabel = "Show side handle";
    }
  }
  const menu = Menu.buildFromTemplate([
    { label: "Open MONDAY Workspace", click: () => createWorkspaceWindow() },
    { label: "Show / Hide Top Notch", click: () => createNotchWindow() },
    {
      label: sideLabel,
      click: async () => {
        if (snoozed) {
          sidePanelHideMode = "show";
          sidePanelHiddenUntil = "";
          clearTimeout(sidePanelSnoozeTimer);
          await fetch(`${BACKEND_URL}/api/v1/settings`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ side_panel_visibility: "show", side_panel_hidden_until: "" }),
          }).catch(() => {});
          syncSidePanelVisibility();
          updateTrayMenu();
        } else {
          positionSidePanel(true);
        }
      },
    },
    { label: "Toggle Compact Card", click: () => createCompactWindow() },
    { label: "Activate Voice (Ctrl+Shift+M)", click: () => triggerPushToTalk() },
    { type: "separator" },
    {
      label: "Launch at Windows Startup",
      type: "checkbox",
      checked: app.getLoginItemSettings().openAtLogin,
      click: (item) => {
        app.setLoginItemSettings({ openAtLogin: item.checked });
      },
    },
    { type: "separator" },
    { label: "Emergency Stop (Ctrl+Shift+X)", click: () => triggerEmergencyStop() },
    {
      label: "Quit MONDAY Completely",
      click: () => {
        isQuitting = true;
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
}

function positionSidePanel(expanded = sidePanelExpanded) {
  if (!sidePanelWindow || sidePanelWindow.isDestroyed()) return;
  sidePanelExpanded = Boolean(expanded);
  sidePanelWindow.webContents.send("monday:side-panel-expanded", sidePanelExpanded);
  if (sidePanelExpanded) {
    positionSidePanelWindow();
    if (!HEADLESS_TEST && !sidePanelWindow.isVisible()) {
      sidePanelWindow.showInactive();
    }
  } else {
    syncSidePanelVisibility();
  }
}

function createSidePanelWindow() {
  if (sidePanelWindow && !sidePanelWindow.isDestroyed()) {
    syncSidePanelVisibility();
    return;
  }
  const display = resolveNotchDisplay();
  const wa = display.workArea;
  const width = Math.min(SIDEPANEL_CANVAS_WIDTH, wa.width);
  const height = Math.max(120, wa.height);
  sidePanelWindow = new BrowserWindow({
    width,
    height,
    x: wa.x,
    y: wa.y,
    show: !HEADLESS_TEST,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    movable: false,
    skipTaskbar: true,
    hasShadow: false,
    focusable: false,
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: true,
    },
  });
  sidePanelWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  sidePanelWindow.setAlwaysOnTop(true, "screen-saver");
  sidePanelWindow.setIgnoreMouseEvents(true, { forward: true });
  sidePanelWindow.setBounds({ x: wa.x, y: wa.y, width, height }, false);
  sidePanelWindow.loadURL(getAppUrl("sidepanel"));
  if (!HEADLESS_TEST) {
    sidePanelWindow.once("ready-to-show", () => {
      syncSidePanelVisibility();
    });
  }
  sidePanelWindow.on("blur", () => {
    if (sidePanelExpanded) {
      sidePanelWindow.webContents.send("monday:shortcut", { action: "side_panel_blur_check" });
    }
  });
}

function createCompactWindow() {
  if (compactWindow && !compactWindow.isDestroyed()) {
    if (compactWindow.isVisible()) {
      compactWindow.hide();
    } else {
      compactWindow.show();
      compactWindow.focus();
    }
    return;
  }

  const display = screen.getPrimaryDisplay().workAreaSize;
  compactWindow = new BrowserWindow({
    width: 400,
    height: 220,
    x: display.width - 420,
    y: display.height - 240,
    show: !HEADLESS_TEST,
    frame: false,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: true,
    },
  });

  compactWindow.loadURL(getAppUrl("compact"));
}

function triggerPushToTalk() {
  notchManualHidden = false;
  if (!notchWindow || notchWindow.isDestroyed()) {
    createNotchWindow();
  } else {
    syncNotchVisibility();
  }
  notchWindow?.webContents.send("monday:shortcut", { action: "ptt_activate" });
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send("monday:shortcut", { action: "ptt_activate" });
  }
}

async function triggerEmergencyStop() {
  try {
    await fetch(`${BACKEND_URL}/api/v1/emergency-stop`, { method: "POST" });
  } catch (err) {
    console.error("Emergency stop error:", err);
  }
}

function setupTray() {
  const iconPath = path.join(__dirname, "..", "assets", "icon.png");
  tray = new Tray(iconPath);
  tray.setToolTip("MONDAY — Running in background (Ctrl+Shift+M)");
  updateTrayMenu();
  tray.on("double-click", () => createWorkspaceWindow());
}

app.whenReady().then(() => {
  startBackendSidecar();
  const launchHidden = process.argv.includes("--tray") || process.argv.includes("--hidden");
  if (!launchHidden) {
    createWorkspaceWindow();
  }
  createNotchWindow();
  createSidePanelWindow();
  if (!HEADLESS_TEST) {
    setupTray();
  }

  for (const evt of ["display-metrics-changed", "display-added", "display-removed"]) {
    screen.on(evt, () => {
      positionNotchWindow();
      reassertNotchZOrder();
      positionSidePanelWindow();
      reclampMainWindowToScreen();
    });
  }
  for (const pEvt of ["resume", "unlock-screen"]) {
    powerMonitor.on(pEvt, () => {
      syncNotchVisibility();
      syncSidePanelVisibility();
    });
  }

  globalShortcut.register("CommandOrControl+Shift+M", () => triggerPushToTalk());
  globalShortcut.register("CommandOrControl+Shift+X", () => triggerEmergencyStop());

  ipcMain.handle("monday:notch-interactive", (event, inside) => {
    if (!notchWindow || notchWindow.isDestroyed() || event.sender !== notchWindow.webContents) return;
    notchWindow.setIgnoreMouseEvents(!inside, { forward: true });
  });

  ipcMain.handle("monday:notch-focusable", (event, focusable) => {
    if (!notchWindow || notchWindow.isDestroyed() || event.sender !== notchWindow.webContents) return;
    const enable = Boolean(focusable);
    notchWindow.setFocusable(enable);
    if (enable) {
      if (!HEADLESS_TEST) notchWindow.show();
      notchWindow.focus();
    } else if (notchWindow.isFocused()) {
      notchWindow.blur();
    }
  });

  ipcMain.handle("monday:notch-hidden", (_event, hidden) => {
    notchPrefHidden = Boolean(hidden);
    syncNotchVisibility();
  });

  ipcMain.handle("monday:notch-bump-state", (event, isBump) => {
    if (!notchWindow || notchWindow.isDestroyed() || event.sender !== notchWindow.webContents) return;
    updateNotchBumpCursorWatch(Boolean(isBump));
  });

  ipcMain.handle("monday:notch-context", (_event, ctx) => {
    if (!ctx || typeof ctx !== "object") return;
    if (typeof ctx.fullscreen === "boolean") {
      notchFullscreenHidden = ctx.fullscreen;
    }
    if (ctx.monitor && typeof ctx.monitor === "object") {
      notchActiveMonitor = ctx.monitor;
    }
    syncNotchVisibility();
    syncSidePanelVisibility();
  });

  ipcMain.handle("monday:toggle-notch", async () => createNotchWindow());

  ipcMain.handle("monday:pick-directory", async () => {
    const res = await dialog.showOpenDialog(mainWindow || undefined, {
      properties: ["openDirectory", "createDirectory"],
      title: "Select your Obsidian Vault folder",
    });
    return res.canceled ? "" : (res.filePaths[0] || "");
  });

  ipcMain.handle("monday:open-external", async (_event, rawUrl) => {
    try {
      const parsed = new URL(String(rawUrl || ""));
      if (parsed.protocol === "https:" || parsed.protocol === "http:") {
        await shell.openExternal(parsed.href);
        return true;
      }
    } catch {
      // ignore invalid URL
    }
    return false;
  });

  ipcMain.handle("monday:managed-connection", async (event, id, action) => {
    if (event.sender !== mainWindow?.webContents || event.senderFrame !== event.sender.mainFrame
        || typeof id !== "string" || !/^[a-z_]+$/.test(id) || !["link", "status"].includes(action)) {
      return { message: "Managed connection is unavailable here." };
    }
    if (action === "link" && openingConnector) return { message: "Another sign-in is starting." };
    if (action === "link") openingConnector = true;
    try {
      if (id === "manus" && action !== "status") return { message: "Manus uses an API key." };
      const endpoint = id === "manus" ? "key-status" : action;
      const response = await fetch(`${BACKEND_URL}/api/v1/managed-connections/${id}/${endpoint}`, {
        method: action === "link" ? "POST" : "GET",
        headers: { "X-Monday-Connector": connectorChannel },
        signal: AbortSignal.timeout(10000),
      });
      const data = await response.json();
      if (!response.ok) return { message: typeof data.detail === "string" ? data.detail : "Connection check failed." };
      if (action === "status") return { status: data.status };
      const url = new URL(data.redirect_url);
      if (url.origin !== "https://connect.composio.dev" || url.username || url.password || !url.pathname.startsWith("/link/")) {
        return { message: "Composio returned an invalid sign-in link." };
      }
      await shell.openExternal(url.href);
      return { status: "pending" };
    } catch {
      return { message: "Unable to complete the managed connection request." };
    } finally {
      if (action === "link") openingConnector = false;
    }
  });

  ipcMain.handle("monday:check-coding-cli-auth", (event, id) => {
    if (event.sender !== mainWindow?.webContents || event.senderFrame !== event.sender.mainFrame
        || process.platform !== "win32" || !process.env.SystemRoot) return "unavailable";

    const cli = id === "codex" ? { executable: "codex.exe", args: ["login", "status"] }
      : id === "claude_code" ? { executable: "claude.exe", args: ["auth", "status"] } : null;
    if (!cli) return "unavailable";

    const locator = path.join(process.env.SystemRoot, "System32", "where.exe");
    const options = { windowsHide: true, timeout: 5000, maxBuffer: 32768 };
    return new Promise((resolve) => {
      execFile(locator, ["$PATH:" + cli.executable], options, (lookupError, stdout) => {
        if (lookupError) return resolve(lookupError.code === 1 ? "missing" : "unavailable");
        const executable = stdout.split(/\r?\n/).map((line) => line.trim())
          .find((candidate) => path.isAbsolute(candidate) && path.basename(candidate).toLowerCase() === cli.executable);
        if (!executable) return resolve("missing");
        execFile(executable, cli.args, { ...options, cwd: app.getPath("temp") }, (error) => {
          resolve(!error ? "signed_in" : error.code === 1 ? "unconfirmed" : "unavailable");
        });
      });
    });
  });

  ipcMain.handle("monday:check-coding-cli", (_event, id) => {
    const name = id === "codex" ? "codex" : id === "claude_code" ? "claude" : null;
    if (!name || process.platform !== "win32" || !process.env.SystemRoot) return "unavailable";
    const locator = path.join(process.env.SystemRoot, "System32", "where.exe");
    return new Promise((resolve) => {
      execFile(locator, [name], { windowsHide: true, timeout: 3000 }, (error) => {
        resolve(!error ? "found" : error.code === 1 ? "missing" : "unavailable");
      });
    });
  });

  ipcMain.handle("monday:save-feedback", async (_event, details) => {
    const kind = details?.kind;
    const message = typeof details?.message === "string" ? details.message.trim() : "";
    if (!["Problem", "Suggestion", "Question"].includes(kind) || !message || message.length > 8000) {
      throw new Error("Feedback must include a valid type and message.");
    }
    const folder = path.join(app.getPath("userData"), "feedback");
    await fs.promises.mkdir(folder, { recursive: true });
    const name = `feedback-${randomUUID()}.json`;
    await fs.promises.writeFile(path.join(folder, name),
      JSON.stringify({ kind, message, createdAt: new Date().toISOString() }, null, 2), { flag: "wx" });
    return { name };
  });

  ipcMain.handle("monday:log-renderer-error", async (_event, details) => {
    const fields = ["area", "message", "stack"];
    if (!details || fields.some((field) => typeof details[field] !== "string")) return;
    const record = Object.fromEntries(fields.map((field) => [field, details[field].slice(0, 2000)]));
    await fs.promises.appendFile(
      path.join(app.getPath("userData"), "renderer-errors.log"),
      JSON.stringify({ timestamp: new Date().toISOString(), ...record }) + "\n",
    );
  });

  ipcMain.handle("monday:open-path", async (_e, targetPath) => shell.openPath(targetPath));
  ipcMain.handle("monday:toggle-compact", async () => createCompactWindow());
  ipcMain.handle("monday:open-workspace", async () => createWorkspaceWindow());
  ipcMain.handle("monday:window-minimize", async () => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.minimize();
    return true;
  });
  ipcMain.handle("monday:window-maximize", async () => {
    if (!mainWindow || mainWindow.isDestroyed()) return false;
    if (mainWindow.isMaximized()) mainWindow.unmaximize();
    else mainWindow.maximize();
    return mainWindow.isMaximized();
  });
  ipcMain.handle("monday:window-close", async () => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.close();
    return true;
  });
  ipcMain.handle("monday:window-is-maximized", async () => {
    return Boolean(mainWindow && !mainWindow.isDestroyed() && mainWindow.isMaximized());
  });
  ipcMain.handle("monday:main-drag-start", async () => startMainWindowDrag());
  ipcMain.handle("monday:main-drag-move", async (_e, { totalDx, totalDy }) => {
    moveMainWindowDrag(Number(totalDx) || 0, Number(totalDy) || 0);
    return true;
  });
  ipcMain.handle("monday:main-drag-end", async () => {
    endMainWindowDrag();
    return true;
  });
  ipcMain.handle("monday:window-prefs", async (_e, opts) => {
    if (typeof opts?.closeToTray === "boolean") {
      mainWindowCloseToTray = opts.closeToTray;
    }
    if (typeof opts?.hideInRecordings === "boolean") {
      if (notchWindow && !notchWindow.isDestroyed()) notchWindow.setContentProtection(opts.hideInRecordings);
      if (sidePanelWindow && !sidePanelWindow.isDestroyed()) sidePanelWindow.setContentProtection(opts.hideInRecordings);
      if (mainWindow && !mainWindow.isDestroyed()) mainWindow.setContentProtection(opts.hideInRecordings);
    }
    return true;
  });
  ipcMain.handle("monday:side-panel-expanded", () => sidePanelExpanded);
  ipcMain.handle("monday:toggle-side-panel", async (_e, expanded) => {
    if (!sidePanelWindow || sidePanelWindow.isDestroyed()) {
      createSidePanelWindow();
    }
    const nextExp = typeof expanded === "boolean" ? expanded : !sidePanelExpanded;
    positionSidePanel(nextExp);
    return nextExp;
  });
  ipcMain.handle("monday:side-panel-options", async (_e, opts) => {
    if (typeof opts?.hideInRecordings === "boolean" && sidePanelWindow && !sidePanelWindow.isDestroyed()) {
      sidePanelWindow.setContentProtection(opts.hideInRecordings);
    }
    if (sidePanelWindow && !sidePanelWindow.isDestroyed()) {
      positionSidePanelWindow();
    }
    return true;
  });
  ipcMain.handle("monday:sidepanel-interactive", (event, inside) => {
    if (!sidePanelWindow || sidePanelWindow.isDestroyed() || event.sender !== sidePanelWindow.webContents) return;
    sidePanelWindow.setIgnoreMouseEvents(!inside, { forward: true });
  });
  ipcMain.handle("monday:sidepanel-focusable", async (event, payload) => {
    if (!sidePanelWindow || sidePanelWindow.isDestroyed() || event.sender !== sidePanelWindow.webContents) return false;
    const enable = Boolean(payload?.focusable);
    const restorePrevious = Boolean(payload?.restorePrevious);
    if (enable) {
      await fetch(`${BACKEND_URL}/api/v1/desktop/sidepanel-focus`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "capture" }),
      }).catch(() => {});
      sidePanelWindow.setFocusable(true);
      if (!HEADLESS_TEST) sidePanelWindow.show();
      sidePanelWindow.focus();
      sidePanelExpanded = true;
    } else {
      sidePanelExpanded = false;
      if (sidePanelWindow.isFocused()) sidePanelWindow.blur();
      sidePanelWindow.setFocusable(false);
      syncSidePanelVisibility();
      if (restorePrevious) {
        await fetch(`${BACKEND_URL}/api/v1/desktop/sidepanel-focus`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "restore" }),
        }).catch(() => {});
      }
    }
    return true;
  });
  ipcMain.handle("monday:sidepanel-monitor-info", () => {
    const display = resolveNotchDisplay();
    const wa = display.workArea;
    return {
      monitorKey: getMonitorKey(display),
      x: wa.x,
      y: wa.y,
      width: wa.width,
      height: wa.height,
      scaleFactor: display.scaleFactor || 1,
    };
  });
  ipcMain.handle("monday:sidepanel-hide-schedule", (_e, opts) => {
    if (typeof opts?.visibility === "string") {
      sidePanelHideMode = opts.visibility === "hidden" ? "hidden" : "show";
    }
    if (typeof opts?.hiddenUntil === "string") {
      sidePanelHiddenUntil = opts.hiddenUntil;
    }
    if (typeof opts?.shortcut === "string" && opts.shortcut.trim()) {
      sidePanelShortcutLabel = opts.shortcut.trim();
    }
    clearTimeout(sidePanelSnoozeTimer);
    if (sidePanelHiddenUntil && sidePanelHideMode !== "hidden") {
      const msLeft = Date.parse(sidePanelHiddenUntil) - Date.now();
      if (Number.isFinite(msLeft) && msLeft > 0) {
        sidePanelSnoozeTimer = setTimeout(() => {
          sidePanelHiddenUntil = "";
          fetch(`${BACKEND_URL}/api/v1/settings`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ side_panel_visibility: "show", side_panel_hidden_until: "" }),
          }).catch(() => {});
          syncSidePanelVisibility();
          updateTrayMenu();
        }, msLeft + 50);
      }
    }
    syncSidePanelVisibility();
    updateTrayMenu();
    return true;
  });
  ipcMain.handle("monday:open-conversation-workspace", async (_e, conversationId) => {
    createWorkspaceWindow();
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.webContents.send("monday:workspace-select-conversation", String(conversationId || ""));
    }
    return true;
  });
  ipcMain.handle("monday:set-auto-launch", async (_e, enabled) => {
    app.setLoginItemSettings({ openAtLogin: Boolean(enabled) });
    return app.getLoginItemSettings().openAtLogin;
  });
  ipcMain.handle("monday:get-auto-launch", async () => app.getLoginItemSettings().openAtLogin);
  ipcMain.handle("monday:notify", async (_e, { title, body }) => {
    if (!HEADLESS_TEST && Notification.isSupported()) {
      new Notification({ title: title || "MONDAY", body: body || "" }).show();
    }
    return true;
  });
});

app.on("window-all-closed", (e) => {
  if (!isQuitting) {
    e.preventDefault();
  }
});

app.on("before-quit", () => {
  isQuitting = true;
  globalShortcut.unregisterAll();
  if (backendProc && !backendProc.killed) {
    backendProc.kill();
  }
});
