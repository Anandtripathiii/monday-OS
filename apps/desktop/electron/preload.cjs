const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("mondayDesktop", {
  isDesktop: true,
  layoutCapsule: (state) => ipcRenderer.invoke("monday:capsule-layout", state),
  checkCodingCli: (id) => ipcRenderer.invoke("monday:check-coding-cli", id),
  checkCodingCliAuth: (id) => ipcRenderer.invoke("monday:check-coding-cli-auth", id),
  managedConnection: (id, action) => ipcRenderer.invoke("monday:managed-connection", id, action),
  saveFeedback: (details) => ipcRenderer.invoke("monday:save-feedback", details),
  backendPort: Number(process.env.MONDAY_PORT || 8765),
  logRendererError: (details) => ipcRenderer.invoke("monday:log-renderer-error", details),
  openPath: (targetPath) => ipcRenderer.invoke("monday:open-path", targetPath),
  toggleCompact: () => ipcRenderer.invoke("monday:toggle-compact"),
  toggleIsland: () => ipcRenderer.invoke("monday:toggle-island"),
  resizeIsland: (expanded, sizePreset, islandMode) => ipcRenderer.invoke("monday:resize-island", { expanded, sizePreset, islandMode }),
  setIslandPositionPreset: (position, sizePreset) => ipcRenderer.invoke("monday:island-preset", { position, sizePreset }),
  setIslandOptions: (opts) => ipcRenderer.invoke("monday:island-options", opts),
  setIslandFocusable: (focusable) => ipcRenderer.invoke("monday:island-focusable", Boolean(focusable)),
  startIslandDrag: () => ipcRenderer.invoke("monday:island-drag-start"),
  moveIslandDrag: (totalDx, totalDy) => ipcRenderer.invoke("monday:island-drag-move", { totalDx, totalDy }),
  endIslandDrag: () => ipcRenderer.invoke("monday:island-drag-end"),
  moveIslandBy: (dx, dy) => ipcRenderer.invoke("monday:move-island-by", { dx, dy }),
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
  }
});
