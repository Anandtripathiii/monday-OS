const { app, BrowserWindow, Tray, Menu, globalShortcut, ipcMain, Notification, shell, screen } = require("electron");
const path = require("path");
const { execFile, spawn } = require("child_process");
const fs = require("fs");
const { randomUUID } = require("node:crypto");
const connectorChannel = randomUUID();
let openingConnector = false;

let mainWindow = null;
let compactWindow = null;
let islandWindow = null;
let sidePanelWindow = null;
let sidePanelExpanded = false;
let mainWindowCloseToTray = true;
let mainDragState = null;
let tray = null;
let backendProc = null;
let isQuitting = false;
let islandAnchorCenterX = null;
let islandTopY = null;

function getIslandPosFile() {
  return path.join(app.getPath("userData"), "island-pos.json");
}

function loadSavedIslandPos() {
  try {
    const f = getIslandPosFile();
    if (fs.existsSync(f)) {
      const data = JSON.parse(fs.readFileSync(f, "utf-8"));
      if (typeof data.centerX === "number" && typeof data.topY === "number") {
        islandAnchorCenterX = data.centerX;
        islandTopY = data.topY;
      }
    }
  } catch {
    // ignore
  }
}

function saveIslandPos() {
  try {
    if (islandAnchorCenterX !== null && islandTopY !== null) {
      fs.writeFileSync(
        getIslandPosFile(),
        JSON.stringify({ centerX: islandAnchorCenterX, topY: islandTopY }),
        "utf-8"
      );
    }
  } catch {
    // ignore
  }
}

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
  };
  if (app.isPackaged) {
    env.MONDAY_DB_PATH = path.join(app.getPath("userData"), "monday.db");
  }

  backendProc = spawn(
    py,
    ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", BACKEND_PORT],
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

function createWorkspaceWindow() {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.show();
    mainWindow.focus();
    return;
  }

  const wa = screen.getPrimaryDisplay().workArea;
  const initW = snapDip(Math.min(1240, Math.max(760, wa.width - 40)));
  const initH = snapDip(Math.min(820, Math.max(520, wa.height - 40)));
  mainWindow = new BrowserWindow({
    width: initW,
    height: initH,
    minWidth: 740,
    minHeight: 500,
    frame: false,
    titleBarStyle: "hidden",
    title: "MONDAY",
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    backgroundColor: "#0F1012",
    ...(process.platform === "win32" ? { backgroundMaterial: "acrylic" } : {}),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.loadURL(getAppUrl("workspace"));

  // Respect Close-to-Tray preference (or quit cleanly when turned off)
  mainWindow.on("close", (e) => {
    if (!isQuitting && mainWindowCloseToTray) {
      e.preventDefault();
      mainWindow.hide();
      if (Notification.isSupported()) {
        new Notification({
          title: "MONDAY is still running in the background",
          body: "Use the top Voice Bar or press Ctrl+Shift+M anytime.",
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
  const clamped = clampIslandToScreen(startX + Math.round(totalDx), startY + Math.round(totalDy), width, height);
  mainWindow.setBounds({ x: clamped.x, y: clamped.y, width, height }, false);
}

function endMainWindowDrag() {
  if (!mainDragState) return;
  mainDragState.active = false;
  mainDragState = null;
}

let islandSizePreset = "medium";
let lastIslandMode = "compact";
let islandLogicalBounds = { width: 244, height: 46 };
let islandDragState = null;
let pendingResizeDuringDrag = null;

function clampIslandToScreen(x, y, width, height) {
  const probePoint = {
    x: Math.round(x + width / 2),
    y: Math.round(y + height / 2),
  };
  const targetDisplay = screen.getDisplayNearestPoint(probePoint).workArea;
  const minX = Math.ceil((targetDisplay.x + 4) / 4) * 4;
  const minY = Math.ceil((targetDisplay.y + 4) / 4) * 4;
  const maxX = Math.max(minX, Math.floor((targetDisplay.x + targetDisplay.width - width - 4) / 4) * 4);
  const maxY = Math.max(minY, Math.floor((targetDisplay.y + targetDisplay.height - height - 4) / 4) * 4);
  // Align x/y to 4-DIP boundaries so 125% and 150% Windows DPI scaling never introduce subpixel rounding growth
  const snappedX = Math.round(x / 4) * 4;
  const snappedY = Math.round(y / 4) * 4;
  return {
    x: Math.max(minX, Math.min(snappedX, maxX)),
    y: Math.max(minY, Math.min(snappedY, maxY)),
    display: targetDisplay,
  };
}

function snapDip(val) {
  return Math.max(44, Math.round(val / 4) * 4);
}

function getIslandDims(expanded = false, sizePreset = islandSizePreset, islandMode = undefined) {
  const scale = sizePreset === "compact" ? 0.88 : sizePreset === "large" ? 1.12 : 1.0;
  const mode = islandMode || (expanded ? "expanded" : "compact");
  if (mode === "notification") {
    return {
      width: snapDip(376 * scale),
      height: snapDip(84 * scale),
    };
  }
  if (mode === "activity") {
    return {
      width: snapDip(380 * scale),
      height: snapDip(104 * scale),
    };
  }
  return {
    width: snapDip((mode === "expanded" ? 468 : 244) * scale),
    height: snapDip((mode === "expanded" ? 336 : 48) * scale),
  };
}

function positionIsland(expanded = false, sizePreset = islandSizePreset, islandMode = undefined) {
  if (!islandWindow || islandWindow.isDestroyed()) return;
  if (sizePreset) islandSizePreset = sizePreset;
  const mode = islandMode || (expanded ? "expanded" : "compact");
  if (islandDragState && islandDragState.active) {
    pendingResizeDuringDrag = { expanded, sizePreset: islandSizePreset, islandMode: mode };
    return;
  }
  lastIslandMode = mode;
  const display = screen.getPrimaryDisplay().workArea;
  const { width, height } = getIslandDims(expanded, islandSizePreset, mode);
  islandLogicalBounds = { width, height };
  const centerX = islandAnchorCenterX ?? Math.round(display.x + display.width / 2);
  const rawX = Math.round(centerX - width / 2);
  const rawY = islandTopY ?? (display.y + 8);
  const clamped = clampIslandToScreen(rawX, rawY, width, height);

  islandWindow.setResizable(true);
  islandWindow.setMinimumSize(188, 44);
  islandWindow.setMaximumSize(1200, 900);
  islandWindow.setBounds({ x: clamped.x, y: clamped.y, width, height }, false);
  islandWindow.setResizable(false);
}

function setIslandPreset(position = "top", sizePreset = islandSizePreset) {
  if (!islandWindow || islandWindow.isDestroyed()) return;
  if (sizePreset) islandSizePreset = sizePreset;
  const b = islandWindow.getBounds();
  const targetDisplay = screen.getDisplayNearestPoint({ x: b.x + b.width / 2, y: b.y + b.height / 2 }).workArea;
  const mode = lastIslandMode || (b.height > 150 ? "expanded" : b.height > 70 ? "activity" : "compact");
  const { width, height } = getIslandDims(mode === "expanded", islandSizePreset, mode);
  if (position === "bottom") {
    islandAnchorCenterX = Math.round(targetDisplay.x + targetDisplay.width / 2);
    islandTopY = Math.round(targetDisplay.y + targetDisplay.height - height - 10);
  } else if (position === "left") {
    islandAnchorCenterX = Math.round(targetDisplay.x + width / 2 + 12);
    islandTopY = Math.round(targetDisplay.y + 12);
  } else if (position === "right") {
    islandAnchorCenterX = Math.round(targetDisplay.x + targetDisplay.width - width / 2 - 12);
    islandTopY = Math.round(targetDisplay.y + 12);
  } else if (position === "top" || position === "center") {
    islandAnchorCenterX = Math.round(targetDisplay.x + targetDisplay.width / 2);
    islandTopY = targetDisplay.y + 8;
  }
  saveIslandPos();
  positionIsland(mode === "expanded", islandSizePreset, mode);
}

function startIslandDrag() {
  if (!islandWindow || islandWindow.isDestroyed()) return null;
  // Re-apply authoritative dimensions once before reading start coordinates so DPI alignment is settled.
  const b0 = islandWindow.getBounds();
  const fixedWidth = islandLogicalBounds.width || snapDip(b0.width);
  const fixedHeight = islandLogicalBounds.height || snapDip(b0.height);
  islandLogicalBounds = { width: fixedWidth, height: fixedHeight };
  islandWindow.setResizable(true);
  islandWindow.setMinimumSize(fixedWidth, fixedHeight);
  islandWindow.setMaximumSize(fixedWidth, fixedHeight);
  islandWindow.setBounds({ x: Math.round(b0.x), y: Math.round(b0.y), width: fixedWidth, height: fixedHeight }, false);
  islandWindow.setResizable(false);
  const settled = islandWindow.getBounds();
  islandDragState = {
    active: true,
    startX: Math.round(settled.x),
    startY: Math.round(settled.y),
    accDx: 0,
    accDy: 0,
    width: fixedWidth,
    height: fixedHeight,
  };
  return { x: islandDragState.startX, y: islandDragState.startY, width: fixedWidth, height: fixedHeight };
}

function applyDragCoordinates(targetX, targetY) {
  if (!islandWindow || islandWindow.isDestroyed() || !islandDragState) return;
  const { width, height } = islandDragState;
  const clamped = clampIslandToScreen(targetX, targetY, width, height);
  islandAnchorCenterX = Math.round(clamped.x + width / 2);
  islandTopY = clamped.y;
  islandWindow.setBounds({ x: clamped.x, y: clamped.y, width, height }, false);
}

function moveIslandDrag(totalDx, totalDy) {
  if (!islandWindow || islandWindow.isDestroyed()) return;
  if (!islandDragState || !islandDragState.active) {
    startIslandDrag();
  }
  applyDragCoordinates(
    islandDragState.startX + Math.round(totalDx),
    islandDragState.startY + Math.round(totalDy)
  );
}

function endIslandDrag() {
  if (!islandDragState) return;
  islandDragState.active = false;
  islandDragState = null;
  if (islandWindow && !islandWindow.isDestroyed()) {
    islandWindow.setResizable(true);
    islandWindow.setMinimumSize(190, 44);
    islandWindow.setMaximumSize(1200, 900);
    islandWindow.setResizable(false);
  }
  saveIslandPos();
  if (pendingResizeDuringDrag) {
    const p = pendingResizeDuringDrag;
    pendingResizeDuringDrag = null;
    positionIsland(p.expanded, p.sizePreset, p.islandMode);
  }
}

function moveIslandBy(dx, dy) {
  if (!islandWindow || islandWindow.isDestroyed()) return;
  if (islandDragState && islandDragState.active) {
    islandDragState.accDx += dx;
    islandDragState.accDy += dy;
    applyDragCoordinates(
      islandDragState.startX + Math.round(islandDragState.accDx),
      islandDragState.startY + Math.round(islandDragState.accDy)
    );
    return;
  }
  const b = islandWindow.getBounds();
  const width = islandLogicalBounds.width || b.width;
  const height = islandLogicalBounds.height || b.height;
  const clamped = clampIslandToScreen(b.x + dx, b.y + dy, width, height);
  islandAnchorCenterX = Math.round(clamped.x + width / 2);
  islandTopY = clamped.y;
  islandWindow.setBounds({ x: clamped.x, y: clamped.y, width, height }, false);
  saveIslandPos();
}

function createIslandWindow() {
  if (islandWindow && !islandWindow.isDestroyed()) {
    if (islandWindow.isVisible()) {
      islandWindow.hide();
    } else {
      islandWindow.showInactive();
    }
    return;
  }

  loadSavedIslandPos();
  const display = screen.getPrimaryDisplay().workArea;
  const { width, height } = getIslandDims(false, islandSizePreset, "compact");
  islandLogicalBounds = { width, height };
  const centerX = islandAnchorCenterX ?? Math.round(display.x + display.width / 2);
  const clamped = clampIslandToScreen(
    Math.round(centerX - width / 2),
    islandTopY ?? (display.y + 8),
    width,
    height
  );
  islandWindow = new BrowserWindow({
    width,
    height,
    minWidth: 190,
    minHeight: 44,
    x: clamped.x,
    y: clamped.y,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    hasShadow: false,
    focusable: false,
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  islandWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  islandWindow.setAlwaysOnTop(true, "screen-saver");
  islandWindow.setBounds({ x: clamped.x, y: clamped.y, width, height }, false);
  islandWindow.loadURL(getAppUrl("island"));
}

function positionSidePanel(expanded = sidePanelExpanded) {
  if (!sidePanelWindow || sidePanelWindow.isDestroyed()) return;
  const wasExpanded = sidePanelExpanded;
  sidePanelExpanded = Boolean(expanded);
  sidePanelWindow.webContents.send("monday:side-panel-expanded", sidePanelExpanded);
  if (!sidePanelExpanded) {
    sidePanelWindow.hide();
    sidePanelWindow.setFocusable(false);
    return;
  }

  if (!wasExpanded) {
    const area = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
    sidePanelWindow.setBounds({
      x: area.x + 12, y: area.y + 12,
      width: 320, height: Math.max(80, area.height - 24),
    }, false);
    sidePanelWindow.setFocusable(true);
    sidePanelWindow.show();
    sidePanelWindow.focus();
  }
}

function createSidePanelWindow() {
  if (sidePanelWindow && !sidePanelWindow.isDestroyed()) {
    positionSidePanel(!sidePanelExpanded);
    return;
  }
  sidePanelWindow = new BrowserWindow({
    width: 320,
    height: 480,
    show: false,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    hasShadow: false,
    focusable: false,
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  sidePanelWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  sidePanelWindow.setAlwaysOnTop(true, "screen-saver");
  sidePanelWindow.loadURL(getAppUrl("sidepanel"));
  sidePanelWindow.on("blur", () => positionSidePanel(false));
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
    frame: false,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  compactWindow.loadURL(getAppUrl("compact"));
}

function triggerPushToTalk() {
  if (!islandWindow || islandWindow.isDestroyed()) {
    createIslandWindow();
  } else {
    islandWindow.show();
  }
  positionIsland(true);
  islandWindow.webContents.send("monday:shortcut", { action: "ptt_activate" });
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
  const menu = Menu.buildFromTemplate([
    { label: "Open MONDAY Workspace", click: () => createWorkspaceWindow() },
    { label: "Show / Hide Dynamic Island", click: () => createIslandWindow() },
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
  tray.on("double-click", () => createWorkspaceWindow());
}

app.whenReady().then(() => {
  startBackendSidecar();
  createWorkspaceWindow();
  createIslandWindow();
  createSidePanelWindow();
  setupTray();

  globalShortcut.register("CommandOrControl+Shift+M", () => triggerPushToTalk());
  globalShortcut.register("CommandOrControl+Shift+X", () => triggerEmergencyStop());
  if (!globalShortcut.register("Alt+`", () => positionSidePanel(!sidePanelExpanded))) {
    console.warn("[MONDAY] Could not register Alt+Backquote for History.");
  }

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
  ipcMain.handle("monday:toggle-island", async () => createIslandWindow());
  ipcMain.handle("monday:capsule-layout", (event, state) => {
    if (!islandWindow || islandWindow.isDestroyed() || event.sender !== islandWindow.webContents) return;
    const { active, interactive, hidden } = state;
    if (hidden || (!active && mainWindow?.isFocused())) {
      islandWindow.hide();
      return;
    }
    const area = screen.getPrimaryDisplay().workArea;
    const width = active ? Math.min(480, area.width) : 196;
    islandWindow.setBounds({
      x: area.x + Math.round((area.width - width) / 2), y: area.y + 24,
      width, height: active ? 256 : 56,
    }, false);
    islandWindow.setFocusable(Boolean(interactive));
    islandWindow.setIgnoreMouseEvents(!interactive, { forward: true });
    if (!islandWindow.isVisible()) islandWindow.showInactive();
  });

  ipcMain.handle("monday:resize-island", async (_e, arg) => {
    const expanded = typeof arg === "object" && arg !== null ? Boolean(arg.expanded) : Boolean(arg);
    const sizePreset = typeof arg === "object" && arg !== null ? arg.sizePreset : undefined;
    const islandMode = typeof arg === "object" && arg !== null ? arg.islandMode : undefined;
    positionIsland(expanded, sizePreset, islandMode);
    if (islandWindow && !islandWindow.isDestroyed()) {
      islandWindow.setFocusable(Boolean(expanded));
    }
    return true;
  });
  ipcMain.handle("monday:island-preset", async (_e, { position, sizePreset }) => {
    setIslandPreset(position || "top", sizePreset);
    return true;
  });
  ipcMain.handle("monday:island-focusable", async (_e, focusable) => {
    if (!islandWindow || islandWindow.isDestroyed()) return false;
    islandWindow.setFocusable(Boolean(focusable));
    if (focusable) {
      islandWindow.focus();
    }
    return true;
  });
  ipcMain.handle("monday:island-options", async (_e, opts) => {
    if (!islandWindow || islandWindow.isDestroyed()) return false;
    if (typeof opts?.alwaysOnTop === "boolean") {
      islandWindow.setAlwaysOnTop(opts.alwaysOnTop, opts.alwaysOnTop ? "screen-saver" : "normal");
    }
    if (typeof opts?.clickThrough === "boolean") {
      islandWindow.setIgnoreMouseEvents(opts.clickThrough, { forward: true });
    }
    if (typeof opts?.hideInRecordings === "boolean") {
      islandWindow.setContentProtection(opts.hideInRecordings);
      if (sidePanelWindow && !sidePanelWindow.isDestroyed()) {
        sidePanelWindow.setContentProtection(opts.hideInRecordings);
      }
    }
    if (typeof opts?.visible === "boolean") {
      opts.visible ? islandWindow.showInactive() : islandWindow.hide();
    }
    return true;
  });
  ipcMain.handle("monday:island-drag-start", async () => {
    return startIslandDrag();
  });
  ipcMain.handle("monday:island-drag-move", async (_e, { totalDx, totalDy }) => {
    moveIslandDrag(Number(totalDx) || 0, Number(totalDy) || 0);
    return true;
  });
  ipcMain.handle("monday:island-drag-end", async () => {
    endIslandDrag();
    return true;
  });
  ipcMain.handle("monday:move-island-by", async (_e, { dx, dy }) => {
    moveIslandBy(Number(dx) || 0, Number(dy) || 0);
    return true;
  });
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
      if (islandWindow && !islandWindow.isDestroyed()) islandWindow.setContentProtection(opts.hideInRecordings);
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
      positionSidePanel(sidePanelExpanded);
    }
    return true;
  });
  ipcMain.handle("monday:set-auto-launch", async (_e, enabled) => {
    app.setLoginItemSettings({ openAtLogin: Boolean(enabled) });
    return app.getLoginItemSettings().openAtLogin;
  });
  ipcMain.handle("monday:get-auto-launch", async () => app.getLoginItemSettings().openAtLogin);
  ipcMain.handle("monday:notify", async (_e, { title, body }) => {
    if (Notification.isSupported()) {
      new Notification({ title: title || "MONDAY", body: body || "" }).show();
    }
    return true;
  });
});

app.on("window-all-closed", (e) => {
  // Keep running in system tray on Windows even if all windows are hidden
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
