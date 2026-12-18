const { app, BrowserWindow, screen } = require("electron");
const fs = require("fs");
const path = require("path");

const scaleArg = process.argv.find((a) => a.startsWith("--test-scale="));
const TEST_SCALE = scaleArg ? scaleArg.split("=")[1] : "1";
const outArg = process.argv.find((a) => a.startsWith("--out="));
const OUT_FILE = outArg ? outArg.split("=")[1] : path.join(__dirname, `drag_result_${TEST_SCALE}.json`);
const DURATION_MS = 10100;

app.commandLine.appendSwitch("force-device-scale-factor", TEST_SCALE);

function snapDip(val) {
  return Math.max(44, Math.round(val / 4) * 4);
}

function clampToScreen(x, y, width, height) {
  const probe = { x: Math.round(x + width / 2), y: Math.round(y + height / 2) };
  const wa = screen.getDisplayNearestPoint(probe).workArea;
  const minX = Math.ceil((wa.x + 4) / 4) * 4;
  const minY = Math.ceil((wa.y + 4) / 4) * 4;
  const maxX = Math.max(minX, Math.floor((wa.x + wa.width - width - 4) / 4) * 4);
  const maxY = Math.max(minY, Math.floor((wa.y + wa.height - height - 4) / 4) * 4);
  const sx = Math.round(x / 4) * 4;
  const sy = Math.round(y / 4) * 4;
  return { x: Math.max(minX, Math.min(sx, maxX)), y: Math.max(minY, Math.min(sy, maxY)) };
}

async function runDragLoop(win, initialW, initialH, label) {
  const fixedW = snapDip(initialW);
  const fixedH = snapDip(initialH);
  const before = win.getBounds();
  win.setResizable(true);
  win.setMinimumSize(fixedW, fixedH);
  win.setMaximumSize(fixedW, fixedH);
  win.setBounds({ x: Math.round(before.x), y: Math.round(before.y), width: fixedW, height: fixedH }, false);
  win.setResizable(false);

  const b0 = win.getBounds();
  const startedAt = Date.now();
  let steps = 0;
  let maxW = b0.width, maxH = b0.height, minW = b0.width, minH = b0.height, oob = 0;
  while (Date.now() - startedAt < DURATION_MS) {
    steps += 1;
    const ang = steps * 0.16;
    const tx = b0.x + Math.round(Math.sin(ang) * 850);
    const ty = b0.y + Math.round(Math.cos(ang * 0.7) * 600);
    const cl = clampToScreen(tx, ty, fixedW, fixedH);
    win.setBounds({ x: cl.x, y: cl.y, width: fixedW, height: fixedH }, false);
    const cur = win.getBounds();
    maxW = Math.max(maxW, cur.width);
    maxH = Math.max(maxH, cur.height);
    minW = Math.min(minW, cur.width);
    minH = Math.min(minH, cur.height);
    const wa = screen.getDisplayNearestPoint({ x: cur.x + Math.round(cur.width / 2), y: cur.y + Math.round(cur.height / 2) }).workArea;
    if (cur.x < wa.x || cur.y < wa.y || cur.x + cur.width > wa.x + wa.width || cur.y + cur.height > wa.y + wa.height) {
      oob += 1;
    }
    await new Promise((r) => setTimeout(r, 25));
  }
  const after = win.getBounds();
  return {
    label,
    before: `${b0.width}x${b0.height}`,
    after: `${after.width}x${after.height}`,
    minObserved: `${minW}x${minH}`,
    maxObserved: `${maxW}x${maxH}`,
    outOfBounds: oob,
    steps,
    sizeChanged: b0.width !== after.width || b0.height !== after.height || minW !== maxW || minH !== maxH,
  };
}

app.whenReady().then(async () => {
  const wa = screen.getPrimaryDisplay().workArea;

  // Measure Voice Bar appear latency + drag invariance
  const barT0 = performance.now();
  const barWin = new BrowserWindow({
    width: 244, height: 48, x: wa.x + 200, y: wa.y + 8,
    frame: false, transparent: true, alwaysOnTop: true, resizable: false, focusable: false, show: false,
  });
  await barWin.loadURL("data:text/html,<body style='margin:0;background:#14161A;'></body>");
  barWin.showInactive();
  const coldAppearMs = Math.round((performance.now() - barT0) * 10) / 10;
  barWin.hide();
  const warmT0 = performance.now();
  barWin.showInactive();
  const warmAppearMs = Math.round((performance.now() - warmT0) * 10) / 10;

  // Frameless main workspace window clamped cleanly to current DPI workArea
  const mainW = snapDip(Math.min(1120, Math.max(740, wa.width - 40)));
  const mainH = snapDip(Math.min(700, Math.max(500, wa.height - 40)));
  const mainWin = new BrowserWindow({
    width: mainW, height: mainH, minWidth: 740, minHeight: 500,
    x: wa.x + 12, y: wa.y + 12,
    frame: false, backgroundColor: "#0F1012", show: false,
  });
  await mainWin.loadURL("data:text/html,<body style='margin:0;background:#0F1012;'></body>");
  mainWin.showInactive();

  const barRes = await runDragLoop(barWin, 244, 48, "voice_bar");
  const mainRes = await runDragLoop(mainWin, mainW, mainH, "main_frameless");

  const payload = {
    scale: TEST_SCALE,
    voiceBarWarmAppearMs: warmAppearMs,
    voiceBarColdAppearMs: coldAppearMs,
    results: [barRes, mainRes],
  };
  fs.writeFileSync(OUT_FILE, JSON.stringify(payload, null, 2), "utf-8");
  console.log(JSON.stringify(payload));
  app.exit(barRes.sizeChanged || mainRes.sizeChanged || barRes.outOfBounds > 0 || mainRes.outOfBounds > 0 ? 1 : 0);
});
