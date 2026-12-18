const { app, BrowserWindow, screen } = require("electron");

const scaleArg = process.argv.find((a) => a.startsWith("--test-scale="));
const TEST_SCALE = scaleArg ? scaleArg.split("=")[1] : "1";
const DURATION_MS = 10200;

app.commandLine.appendSwitch("force-device-scale-factor", TEST_SCALE);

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
  const snappedX = Math.round(x / 4) * 4;
  const snappedY = Math.round(y / 4) * 4;
  return {
    x: Math.max(minX, Math.min(snappedX, maxX)),
    y: Math.max(minY, Math.min(snappedY, maxY)),
    display: targetDisplay,
  };
}

app.whenReady().then(async () => {
  const workArea = screen.getPrimaryDisplay().workArea;
  const initialWidth = 244;
  const initialHeight = 48;
  const initialPos = clampIslandToScreen(
    Math.round(workArea.x + workArea.width / 2 - initialWidth / 2),
    workArea.y + 16,
    initialWidth,
    initialHeight
  );
  const startX = initialPos.x;
  const startY = initialPos.y;

  const win = new BrowserWindow({
    width: initialWidth,
    height: initialHeight,
    minWidth: 188,
    minHeight: 44,
    x: startX,
    y: startY,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    hasShadow: false,
    show: false,
  });

  await win.loadURL("data:text/html,<body style='margin:0;background:rgba(0,0,0,0.9);'></body>");
  win.setBounds({ x: startX, y: startY, width: initialWidth, height: initialHeight }, false);

  // Lock fixed size on drag start (exact match to electron/main.cjs startIslandDrag)
  const before = win.getBounds();
  const lockedWidth = initialWidth;
  const lockedHeight = initialHeight;
  win.setResizable(true);
  win.setMinimumSize(lockedWidth, lockedHeight);
  win.setMaximumSize(lockedWidth, lockedHeight);
  win.setResizable(false);

  const startedAt = Date.now();
  let step = 0;
  let maxW = before.width;
  let maxH = before.height;
  let minW = before.width;
  let minH = before.height;
  let outOfBounds = 0;

  while (Date.now() - startedAt < DURATION_MS) {
    step += 1;
    // Sweep wide circles + push beyond workArea margins to verify screen clamping
    const angle = step * 0.14;
    const targetX = before.x + Math.round(Math.sin(angle) * 900);
    const targetY = before.y + Math.round(Math.cos(angle * 0.7) * 650);
    const clamped = clampIslandToScreen(targetX, targetY, lockedWidth, lockedHeight);

    win.setBounds({ x: clamped.x, y: clamped.y, width: lockedWidth, height: lockedHeight }, false);
    const cur = win.getBounds();
    maxW = Math.max(maxW, cur.width);
    maxH = Math.max(maxH, cur.height);
    minW = Math.min(minW, cur.width);
    minH = Math.min(minH, cur.height);

    const wa = screen.getDisplayNearestPoint({ x: cur.x + Math.round(cur.width / 2), y: cur.y + Math.round(cur.height / 2) }).workArea;
    if (cur.x < wa.x || cur.y < wa.y || cur.x + cur.width > wa.x + wa.width || cur.y + cur.height > wa.y + wa.height) {
      outOfBounds += 1;
    }

    await new Promise((r) => setTimeout(r, 45));
  }

  // Release drag lock
  win.setResizable(true);
  win.setMinimumSize(190, 44);
  win.setMaximumSize(1200, 900);
  win.setResizable(false);

  const after = win.getBounds();
  const report = {
    scalePct: Math.round(Number(TEST_SCALE) * 100) + "%",
    durationMs: Date.now() - startedAt,
    dragSteps: step,
    before: { width: before.width, height: before.height, x: before.x, y: before.y },
    after: { width: after.width, height: after.height, x: after.x, y: after.y },
    minObservedSize: { width: minW, height: minH },
    maxObservedSize: { width: maxW, height: maxH },
    outOfBoundsCount: outOfBounds,
    sizeInvariant:
      before.width === after.width &&
      before.height === after.height &&
      minW === maxW &&
      minH === maxH,
  };
  console.log("DRAG_TEST_RESULT " + JSON.stringify(report));
  app.exit(report.sizeInvariant && outOfBounds === 0 ? 0 : 1);
});
