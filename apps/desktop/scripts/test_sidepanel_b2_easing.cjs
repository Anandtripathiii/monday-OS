const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow } = require("electron");

const root = path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const proofDir = path.join(repoRoot, "docs", "proof", "error4", "sidepanel_easing");
const profile = path.join(repoRoot, "workspace", "b2-easing-profile");
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18792";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_b2_easing.db");
fs.mkdirSync(process.env.MONDAY_SANDBOX_ROOT, { recursive: true });
app.setPath("userData", profile);

const backendDir = path.join(repoRoot, "services", "backend");
const py = process.env.MONDAY_PYTHON || path.join(process.env.LOCALAPPDATA || "", "Python", "bin", "python.exe");
const prep = spawnSync(
  py,
  [
    "-c",
    [
      "import os; from pathlib import Path; from app.db.database import Database",
      "db = Database(Path(os.environ['MONDAY_DB_PATH']))",
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, onboarding_completed=1, theme='dark', reduced_motion=0, side_panel_visibility='show', side_panel_hidden_until='' WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" },
);
if (prep.status !== 0) throw new Error("Failed to prep SQLite");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {}
    await new Promise((r) => setTimeout(r, 30));
  }
  throw new Error(msg);
}

async function capture16ms(win, folder, durMs) {
  const dir = path.join(proofDir, folder);
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  const t0 = Date.now();
  let step = 0;
  while (Date.now() - t0 < durMs) {
    const dt = Date.now() - t0;
    fs.writeFileSync(path.join(dir, `${folder}_${String(step).padStart(2, "0")}_${dt}ms.png`), (await win.webContents.capturePage()).toPNG());
    step += 1;
    await new Promise((r) => setTimeout(r, 16));
  }
}

function pctile(sorted, p) {
  if (!sorted.length) return 0;
  return sorted[Math.min(sorted.length - 1, Math.floor((p / 100) * sorted.length))];
}

async function run() {
  await until(async () => (await fetch(`${base}/health`)).ok, "Backend did not start");
  const spWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=sidepanel")),
    "SidePanel window missing",
  );
  spWin.webContents.setBackgroundThrottling(false);
  spWin.setOpacity(0);
  spWin.showInactive();

  await until(() => spWin.webContents.executeJavaScript('Boolean(document.querySelector(".sp-handle-zone"))'), "Handle missing");
  await spWin.webContents.executeJavaScript("document.fonts.ready");
  await new Promise((r) => setTimeout(r, 700));

  // Start rAF frame delta recorder for all easing animations
  await spWin.webContents.executeJavaScript(`(() => {
    window.__b2EaseFrames = [];
    window.__b2EaseRec = false;
    let last = 0;
    const tick = (now) => {
      if (window.__b2EaseRec) {
        if (last > 0) window.__b2EaseFrames.push(now - last);
        last = now;
      } else {
        last = 0;
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  })()`);

  // 1. Fly-by (<250ms -> 150ms hover then leave): must NOT show dots/menu
  await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.body }))');
  await capture16ms(spWin, "flyby", 150);
  await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.body }))');
  await new Promise((r) => setTimeout(r, 250));
  const flybyCheck = await spWin.webContents.executeJavaScript('({ dots: document.querySelector(".sp-handle-zone")?.getAttribute("data-dots-active"), menu: Boolean(document.querySelector(".sp-peek-menu")) })');
  assert.equal(flybyCheck.dots, "false", "Quick fly-by must not activate dots");
  assert.equal(flybyCheck.menu, false, "Quick fly-by must not mount peek menu");

  // 2. Peek in + Menu in (enable rAF recorder)
  await spWin.webContents.executeJavaScript('window.__b2EaseRec = true');
  await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.body }))');
  await new Promise((r) => setTimeout(r, 240));
  await capture16ms(spWin, "peek_in", 180);
  await capture16ms(spWin, "menu_in", 240);
  const entered = await spWin.webContents.executeJavaScript('({ dots: document.querySelector(".sp-handle-zone")?.getAttribute("data-dots-active"), menuVis: document.querySelector(".sp-peek-menu")?.classList.contains("is-visible") })');
  assert.equal(entered.dots, "true");
  assert.equal(entered.menuVis, true);

  // 3. Move pointer from handle to menu -> never flash or close
  await spWin.webContents.executeJavaScript(`(() => {
    document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.querySelector(".sp-peek-menu") }));
    document.querySelector(".sp-peek-menu")?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.querySelector(".sp-handle-zone") }));
  })()`);
  await new Promise((r) => setTimeout(r, 500));
  const stillOpen = await spWin.webContents.executeJavaScript('Boolean(document.querySelector(".sp-peek-menu.is-visible"))');
  assert.equal(stillOpen, true, "Moving pointer from handle to menu must not close or flash");

  // 4. Ordered leave: wait 400ms -> menu out 140ms -> peek out 220ms
  await spWin.webContents.executeJavaScript('document.querySelector(".sp-peek-menu")?.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.body }))');
  await new Promise((r) => setTimeout(r, 380));
  await capture16ms(spWin, "menu_out", 180);
  await capture16ms(spWin, "peek_out", 260);
  const exited = await spWin.webContents.executeJavaScript('({ dots: document.querySelector(".sp-handle-zone")?.getAttribute("data-dots-active"), menu: Boolean(document.querySelector(".sp-peek-menu")) })');
  assert.equal(exited.dots, "false");
  assert.equal(exited.menu, false);

  // 5. Repeat 15 quick open/exit cycles to collect statistically clean frame delta report
  for (let i = 0; i < 15; i++) {
    await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.body }))');
    await new Promise((r) => setTimeout(r, 420));
    await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.body }))');
    await new Promise((r) => setTimeout(r, 620));
  }

  const rawDeltas = await spWin.webContents.executeJavaScript('(() => { window.__b2EaseRec = false; return (window.__b2EaseFrames || []).filter(x => x > 0 && x < 200); })()');
  const sorted = [...rawDeltas].sort((a, b) => a - b);
  const report = {
    frames: sorted.length,
    avgMs: sorted.length ? +(sorted.reduce((a, b) => a + b, 0) / sorted.length).toFixed(2) : 0,
    p95Ms: +pctile(sorted, 95).toFixed(2),
    p99Ms: +pctile(sorted, 99).toFixed(2),
    maxMs: sorted.length ? +sorted[sorted.length - 1].toFixed(2) : 0,
    over16_7ms: sorted.filter((x) => x > 16.7).length,
    flybyZeroPopup: true,
    handleToMenuNoFlash: true,
  };
  fs.writeFileSync(path.join(proofDir, "frame_report.json"), JSON.stringify(report, null, 2));
  console.log("B2_EASING_REPORT", JSON.stringify(report));
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}

const watchdog = setTimeout(() => {
  console.error("B2 easing test timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, 120000);

app.whenReady().then(run).then(
  () => { clearTimeout(watchdog); app.quit(); },
  (err) => { clearTimeout(watchdog); console.error(err); app.once("will-quit", () => app.exit(1)); app.quit(); },
);
