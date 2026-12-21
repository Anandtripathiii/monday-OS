const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");
const { app, BrowserWindow, contentTracing } = require("electron");

const args = process.argv.slice(1);
function getArg(name, defVal) {
  const idx = args.indexOf(`--${name}`);
  return idx >= 0 && args[idx + 1] ? args[idx + 1] : defVal;
}

const state = getArg("state", "tray");
const prefix = getArg("prefix", "before");
const duration = Number(getArg("duration", "120")) || 120;
const runPySpy = getArg("pyspy", "0") === "1";

const root = path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const perfDir = path.join(repoRoot, "docs", "perf");
const profile = path.join(repoRoot, "workspace", `perf-profile-${prefix}-${state}`);

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18792";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_perf.db");

fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(perfDir, { recursive: true });
fs.mkdirSync(process.env.MONDAY_SANDBOX_ROOT, { recursive: true });
app.setPath("userData", profile);

const py = process.env.MONDAY_PYTHON || path.join(process.env.LOCALAPPDATA || "", "Python", "bin", "python.exe");
const pySpyExe = path.join(path.dirname(py), "..", "pythoncore-3.14-64", "Scripts", "py-spy.exe");
const backendDir = path.join(repoRoot, "services", "backend");

// Only mark onboarding completed; keep realistic runtime settings untouched for accurate profiling
const prep = spawnSync(
  py,
  [
    "-c",
    [
      "import os",
      "from pathlib import Path",
      "from app.db.database import Database",
      "db = Database(Path(os.environ['MONDAY_DB_PATH']))",
      "db.execute(\"UPDATE users_preferences SET onboarding_completed=1 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" }
);
if (prep.status !== 0) throw new Error("Failed to prepare perf SQLite");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 25000) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {
      // retry
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(msg);
}

function runAsync(cmd, cmdArgs, opts = {}) {
  return new Promise((resolve) => {
    const p = spawn(cmd, cmdArgs, { ...opts, windowsHide: true });
    let out = "";
    let err = "";
    p.stdout?.on("data", (d) => (out += d.toString()));
    p.stderr?.on("data", (d) => (err += d.toString()));
    p.on("close", (code) => resolve({ code, out, err }));
  });
}

async function run() {
  await until(async () => (await fetch(`${base}/health`)).ok, "Backend did not start");

  // Wait up to 8s for initial workspace window (may be lazy in Task 1.2)
  let win = BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=workspace"));
  if (state !== "tray") {
    if (!win) {
      // Force workspace open cleanly when testing open page states
      win = await until(
        () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=workspace")),
        "Workspace window did not start"
      );
    }
    const ev = (code) => win.webContents.executeJavaScript(code);
    await until(() => ev("document.querySelectorAll('.nav-btn').length > 10"), "Workspace nav did not load");
    const targetTitle = state === "dashboard" ? "Dashboard" : state === "notifications" ? "Notifications" : "Calendar";
    await ev(`document.querySelector('.sidebar nav button[title="${targetTitle}"]')?.click()`);
    await new Promise((r) => setTimeout(r, 2500));
  } else {
    if (win && !win.isDestroyed()) {
      win.close();
    }
    await new Promise((r) => setTimeout(r, 4500));
  }

  // Wait briefly for startup tasks to settle and capture 10s Chromium trace BEFORE 120s idle sample
  await new Promise((r) => setTimeout(r, 4000));
  const tracePath = path.join(perfDir, `${prefix}_${state}_chromium_trace.json`);
  try {
    await contentTracing.startRecording({
      included_categories: ["toplevel", "blink.user_timing", "cc", "gpu", "renderer.scheduler", "v8"],
    });
    await new Promise((r) => setTimeout(r, 10000));
    const outTrace = await contentTracing.stopRecording(tracePath);
    console.log("Chromium trace saved:", outTrace);
  } catch (e) {
    console.warn("Trace capture failed:", e);
  }

  const windowsInfo = BrowserWindow.getAllWindows().map((w) => ({
    id: w.id,
    visible: w.isVisible(),
    url: w.webContents.getURL(),
    osPid: w.webContents.getOSProcessId(),
  }));
  const metricsStart = app.getAppMetrics();

  const samplerPromise = runAsync(
    py,
    [
      path.join(repoRoot, "scripts", "measure_idle.py"),
      "--state",
      state,
      "--prefix",
      prefix,
      "--duration",
      String(duration),
      "--root-pid",
      String(process.pid),
      "--out-dir",
      perfDir,
    ],
    { cwd: repoRoot }
  );

  // Locate python_backend child pid for py-spy if requested
  let pySpyPromise = Promise.resolve(null);
  if (runPySpy && fs.existsSync(pySpyExe)) {
    const backendPidRes = spawnSync(
      py,
      [
        "-c",
        `import psutil; root=psutil.Process(${process.pid}); print(next((c.pid for c in root.children(recursive=True) if 'python' in (c.name() or '').lower() and 'app.main:app' in ' '.join(c.cmdline()).lower()), 0))`,
      ],
      { encoding: "utf-8" }
    );
    const bPid = Number((backendPidRes.stdout || "").trim());
    if (bPid > 0) {
      pySpyPromise = runAsync(
        pySpyExe,
        [
          "record",
          "--pid",
          String(bPid),
          "--duration",
          "60",
          "--rate",
          "50",
          "--format",
          "speedscope",
          "--output",
          path.join(perfDir, `${prefix}_pyspy.json`),
        ],
        { cwd: repoRoot }
      );
    }
  }

  const [samplerRes, pySpyRes] = await Promise.all([samplerPromise, pySpyPromise]);
  const metricsEnd = app.getAppMetrics();

  fs.writeFileSync(
    path.join(perfDir, `${prefix}_${state}_electron_metrics.json`),
    JSON.stringify({ state, prefix, windowsInfo, metricsStart, metricsEnd }, null, 2),
    "utf-8"
  );

  if (pySpyRes) {
    console.log("py-spy exit:", pySpyRes.code, pySpyRes.err.slice(0, 300));
  }
  assert.equal(samplerRes.code, 0, `measure_idle.py failed: ${samplerRes.err}`);
  console.log(`PASS PERF PROBE [${prefix}/${state}]:`, samplerRes.out.trim());
}

const watchdog = setTimeout(() => {
  console.error("Perf probe timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, (duration + 90) * 1000);

app.whenReady().then(run).then(
  () => {
    clearTimeout(watchdog);
    app.quit();
  },
  (err) => {
    clearTimeout(watchdog);
    console.error(err);
    app.once("will-quit", () => app.exit(1));
    app.quit();
  }
);
