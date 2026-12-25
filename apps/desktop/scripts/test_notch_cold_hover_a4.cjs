const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync, spawn } = require("node:child_process");
const { app, BrowserWindow, screen, powerMonitor } = require("electron");

const root = path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const py = process.env.MONDAY_PYTHON || path.join(process.env.LOCALAPPDATA || "", "Python", "bin", "python.exe");
const sendMousePy = path.join(repoRoot, "scripts", "send_mouse_os.py");

const modeArg = process.argv.find((a) => a.startsWith("--mode="));
const runArg = process.argv.find((a) => a.startsWith("--run="));
const mode = modeArg ? modeArg.split("=")[1] : "cold";
const runIdx = runArg ? Number(runArg.split("=")[1]) : 1;

const proofDir = path.join(repoRoot, "docs", "proof", "error4", "notch");
const profile = path.join(repoRoot, "workspace", `a4-profile-${mode}-${runIdx}`);
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = String(18800 + (runIdx % 40));
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_a4.db");
fs.mkdirSync(process.env.MONDAY_SANDBOX_ROOT, { recursive: true });
app.setPath("userData", profile);

const backendDir = path.join(repoRoot, "services", "backend");
const prep = spawnSync(
  py,
  [
    "-c",
    [
      "import os; from pathlib import Path; from app.db.database import Database",
      "db = Database(Path(os.environ['MONDAY_DB_PATH']))",
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, onboarding_completed=1, theme='dark', reduced_motion=0, top_notch_mode='hover', hide_top_notch=0 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" },
);
if (prep.status !== 0) throw new Error("Failed to prep SQLite");

const mouseDaemon = spawn(py, [sendMousePy, "--stdin"], { stdio: ["pipe", "pipe", "ignore"], windowsHide: true });
function osMoveCursor(x, y) {
  return new Promise((resolve) => {
    const onData = (chunk) => {
      if (chunk.toString().includes("OK")) {
        mouseDaemon.stdout.off("data", onData);
        resolve();
      }
    };
    mouseDaemon.stdout.on("data", onData);
    mouseDaemon.stdin.write(`${Math.round(x)} ${Math.round(y)}\n`);
  });
}

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {}
    await new Promise((r) => setTimeout(r, 25));
  }
  throw new Error(msg);
}

async function measureRevealMs(notchWin, centerX, topY, captureSeqDir = null) {
  for (let attempt = 0; attempt < 3; attempt++) {
    // Ensure cursor is safely outside first
    await osMoveCursor(centerX, topY + 320);
    await until(
      () => notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.getAttribute("data-notch-state") === "bump"'),
      "Notch did not return to bump state",
      5000,
    );
    await new Promise((r) => setTimeout(r, 120));

    await osMoveCursor(centerX, topY + 3);
    const t0 = Date.now();

    let revealedAt = null;
    let step = 0;
    while (Date.now() - t0 < 800) {
      const st = await notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.getAttribute("data-notch-state")');
      if (st === "idle" && revealedAt === null) {
        revealedAt = Date.now() - t0;
        if (!captureSeqDir) break;
      }
      if (captureSeqDir) {
        fs.writeFileSync(
          path.join(captureSeqDir, `hover_${String(step).padStart(2, "0")}_${Date.now() - t0}ms.png`),
          (await notchWin.webContents.capturePage()).toPNG(),
        );
        step += 1;
        if (Date.now() - t0 > 620) break;
      }
      await new Promise((r) => setTimeout(r, 16));
    }
    const endCursor = screen.getCursorScreenPoint();
    const endState = await notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.getAttribute("data-notch-state")');
    await osMoveCursor(centerX, topY + 320);
    if (revealedAt !== null && revealedAt <= 400) {
      return revealedAt;
    }
    // If physical mouse hardware moved cursor away mid-dwell, retry cleanly
    if (endCursor.y > 20 && attempt < 2) {
      continue;
    }
    assert.ok(
      revealedAt !== null && revealedAt <= 400,
      `Expected reveal within 400ms, got ${revealedAt}ms (endState=${endState}, cursor=${JSON.stringify(endCursor)})`,
    );
  }
}

async function run() {
  await until(async () => (await fetch(`${base}/health`)).ok, "Backend did not start");
  const notchWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=island")),
    "Notch window missing",
  );
  const mainWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=workspace")),
    "Main window missing",
  );
  notchWin.webContents.setBackgroundThrottling(false);
  notchWin.setOpacity(0);
  notchWin.showInactive();

  await until(
    () => notchWin.webContents.executeJavaScript('Boolean(document.querySelector(".notch-viewport"))'),
    "Notch DOM did not mount",
  );

  // Move cursor away before 3s cold wait
  const disp = screen.getPrimaryDisplay();
  const scale = disp.scaleFactor || 1;
  const centerPhysX = Math.round((disp.bounds.x + disp.bounds.width / 2) * scale);
  const topPhysY = Math.round(disp.bounds.y * scale);
  await osMoveCursor(centerPhysX, topPhysY + 320);

  // Wait 3 full seconds after cold start without touching/focusing the notch
  await new Promise((r) => setTimeout(r, 3000));

  const seqDir = mode === "cold" && runIdx === 1 ? path.join(proofDir, "first_hover_seq") : null;
  if (seqDir) {
    fs.rmSync(seqDir, { recursive: true, force: true });
    fs.mkdirSync(seqDir, { recursive: true });
  }

  const coldMs = await measureRevealMs(notchWin, centerPhysX, topPhysY, seqDir);
  const result = { mode, runIdx, coldRevealMs: coldMs, displays: screen.getAllDisplays().length };

  if (mode === "scenarios") {
    // Wait retract
    await new Promise((r) => setTimeout(r, 750));

    // 1. Main window covering top edge (maximized)
    mainWin.setOpacity(0);
    mainWin.showInactive();
    mainWin.maximize();
    await new Promise((r) => setTimeout(r, 250));
    result.mainCoveringTopMs = await measureRevealMs(notchWin, centerPhysX, topPhysY);

    await new Promise((r) => setTimeout(r, 750));

    // 2. Main window minimized
    mainWin.minimize();
    await new Promise((r) => setTimeout(r, 250));
    result.mainMinimizedMs = await measureRevealMs(notchWin, centerPhysX, topPhysY);

    await new Promise((r) => setTimeout(r, 750));

    // 3. External window (separate OS process / PowerShell WinForms window) in front
    const ext = spawn(
      "powershell",
      [
        "-NoProfile",
        "-Command",
        "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.Form; $f.WindowState = 'Maximized'; $f.Show(); [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Seconds 3",
      ],
      { stdio: "ignore", windowsHide: true },
    );
    await new Promise((r) => setTimeout(r, 800));
    result.externalWindowInFrontMs = await measureRevealMs(notchWin, centerPhysX, topPhysY);
    try { ext.kill(); } catch {}

    await new Promise((r) => setTimeout(r, 750));

    // 4. Simulated resume / unlock-screen
    powerMonitor.emit("resume");
    powerMonitor.emit("unlock-screen");
    await new Promise((r) => setTimeout(r, 250));
    result.afterResumeMs = await measureRevealMs(notchWin, centerPhysX, topPhysY);
  }

  const outFile = path.join(proofDir, `run_${mode}_${runIdx}.json`);
  fs.writeFileSync(outFile, JSON.stringify(result, null, 2));
  console.log("A4_RESULT", JSON.stringify(result));
  try { mouseDaemon.kill(); } catch {}
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}

const watchdog = setTimeout(() => {
  console.error("A4 cold hover test timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, 60000);

app.whenReady().then(run).then(
  () => { clearTimeout(watchdog); app.quit(); },
  (err) => { clearTimeout(watchdog); console.error(err); app.once("will-quit", () => app.exit(1)); app.quit(); },
);
