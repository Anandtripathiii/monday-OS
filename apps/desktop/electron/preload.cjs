const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("mondayDesktop", {
  isDesktop: true,
  isHeadlessTest: process.env.MONDAY_HEADLESS_TEST === "1",
  setNotchInteractive: (inside) => ipcRenderer.invoke("monday:notch-interactive", Boolean(inside)),
  setNotchFocusable: (focusable) => ipcRenderer.invoke("monday:notch-focusable", Boolean(focusable)),
  setNotchHidden: (hidden) => ipcRenderer.invoke("monday:notch-hidden", Boolean(hidden)),
  updateNotchContext: (ctx) => ipcRenderer.invoke("monday:notch-context", ctx),
  toggleNotch: () => ipcRenderer.invoke("monday:toggle-notch"),
  pickDirectory: () => ipcRenderer.invoke("monday:pick-directory"),
  openExternal: (url) => ipcRenderer.invoke("monday:open-external", url),
  checkCodingCli: (id) => ipcRenderer.invoke("monday:check-coding-cli", id),
  checkCodingCliAuth: (id) => ipcRenderer.invoke("monday:check-coding-cli-auth", id),
  managedConnection: (id, action) => ipcRenderer.invoke("monday:managed-connection", id, action),
  saveFeedback: (details) => ipcRenderer.invoke("monday:save-feedback", details),
  backendPort: Number(process.env.MONDAY_PORT || 8765),
  logRendererError: (details) => ipcRenderer.invoke("monday:log-renderer-error", details),
  openPath: (targetPath) => ipcRenderer.invoke("monday:open-path", targetPath),
  toggleCompact: () => ipcRenderer.invoke("monday:toggle-compact"),
  openWorkspace: () => ipcRenderer.invoke("monday:open-workspace"),
  minimizeMainWindow: () => ipcRenderer.invoke("monday:window-minimize"),
  toggleMaximizeMainWindow: () => ipcRenderer.invoke("monday:window-maximize"),
  closeMainWindow: () => ipcRenderer.invoke("monday:window-close"),
  isMainWindowMaximized: () => ipcRenderer.invoke("monday:window-is-maximized"),
  startMainDrag: () => ipcRenderer.invoke("monday:main-drag-start"),
  moveMainDrag: (totalDx, totalDy) => ipcRenderer.invoke("monday:main-drag-move", { totalDx, totalDy }),
  endMainDrag: () => ipcRenderer.invoke("monday:main-drag-end"),
  setWindowPreferences: (opts) => ipcRenderer.invoke("monday:window-prefs", opts),
  getSidePanelExpanded: () => ipcRenderer.invoke("monday:side-panel-expanded"),
  onSidePanelExpanded: (callback) => {
    const listener = (_event, expanded) => callback(expanded === true);
    ipcRenderer.on("monday:side-panel-expanded", listener);
    return () => ipcRenderer.removeListener("monday:side-panel-expanded", listener);
  },
  toggleSidePanel: (expanded) => ipcRenderer.invoke("monday:toggle-side-panel", expanded),
  setSidePanelOptions: (opts) => ipcRenderer.invoke("monday:side-panel-options", opts),
  setAutoLaunch: (enabled) => ipcRenderer.invoke("monday:set-auto-launch", enabled),
  getAutoLaunch: () => ipcRenderer.invoke("monday:get-auto-launch"),
  notify: (title, body) => ipcRenderer.invoke("monday:notify", { title, body }),
  onShortcutAction: (cb) => {
    const listener = (_event, payload) => cb(payload);
    ipcRenderer.on("monday:shortcut", listener);
    return () => ipcRenderer.removeListener("monday:shortcut", listener);
  },
  onWindowVisibility: (cb) => {
    const listener = (_event, visible) => cb(Boolean(visible));
    ipcRenderer.on("monday:window-visibility", listener);
    return () => ipcRenderer.removeListener("monday:window-visibility", listener);
  },
});
