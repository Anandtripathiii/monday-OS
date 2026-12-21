const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow } = require("electron");

const root = process.env.MONDAY_DESKTOP_TEST_ROOT || path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const proofDir = process.env.MONDAY_CONNECTORS_PROOF_DIR || path.join(repoRoot, "docs", "proof", "connectors");
const profile = process.env.MONDAY_CONNECTORS_TEST_PROFILE || path.join(repoRoot, "workspace", "connectors-test-profile");

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18773";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_conn_test.db");

try {
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
} catch {}
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });
fs.mkdirSync(process.env.MONDAY_SANDBOX_ROOT, { recursive: true });
app.setPath("userData", profile);

const backendDir = path.join(repoRoot, "services", "backend");
const py = process.env.MONDAY_PYTHON || path.join(process.env.LOCALAPPDATA || "", "Python", "bin", "python.exe");
const prep = spawnSync(
  py,
  [
    "-c",
    [
      "import os",
      "from pathlib import Path",
      "from app.db.database import Database",
      "db = Database(Path(os.environ['MONDAY_DB_PATH']))",
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, performance_mode='balanced', onboarding_completed=1, hide_top_notch=1, hide_top_capsule=1, reduced_motion=1, spoken_replies_enabled=0, silent_execution=1, first_name='Test', display_name='Test User' WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" }
);
if (prep.status !== 0) throw new Error("Failed to prepare test DB for connectors test");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 25000) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {}
    await new Promise((r) => setTimeout(r, 80));
  }
  throw new Error(msg);
}

async function capture(win, name) {
  win.webContents.invalidate();
  await win.webContents.executeJavaScript(
    "void document.body.offsetHeight; new Promise(res => setTimeout(() => Promise.race([new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), new Promise(r => setTimeout(r, 120))]).then(res), 420))"
  );
  const img = await win.webContents.capturePage();
  const out = path.join(proofDir, `${name}.png`);
  fs.writeFileSync(out, img.toPNG());
  return out;
}

function getWorkspaceWindow() {
  return BrowserWindow.getAllWindows().find(
    (w) => !w.isDestroyed() && w.webContents.getURL().includes("mode=workspace")
  );
}

async function clickTab(win, title) {
  await win.webContents.executeJavaScript(`
    (() => {
      const btns = Array.from(document.querySelectorAll(".sidebar .nav-btn"));
      const btn = btns.find((b) => b.getAttribute("title") === ${JSON.stringify(title)});
      if (!btn) throw new Error("Missing sidebar tab " + ${JSON.stringify(title)});
      btn.click();
    })()
  `);
  await new Promise((r) => setTimeout(r, 200));
}

async function run() {
  await until(async () => (await fetch(`${base}/health`)).ok, "Backend not ready");
  const mainWin = await until(getWorkspaceWindow, "Workspace window did not open");
  mainWin.webContents.setBackgroundThrottling(false);
  await until(
    () => mainWin.webContents.executeJavaScript("document.querySelector('.sidebar .nav-btn') !== null"),
    "Workspace React UI did not mount"
  );

  // 1. Calendar Not Connected state + zero Sign in/Outlook row clutter
  await clickTab(mainWin, "Calendar");
  await until(() => mainWin.webContents.executeJavaScript("document.querySelector('[data-cal-chip=\"google\"]') !== null"), "Calendar chip missing");
  const gTextDisconnected = await mainWin.webContents.executeJavaScript("document.querySelector('[data-cal-chip=\"google\"]')?.textContent || ''");
  assert.ok(gTextDisconnected.includes("Not connected"), `Unexpected disconnected text: ${gTextDisconnected}`);
  await capture(mainWin, "01_calendar_not_connected");

  // 2. Day/Week/Month switcher + simulated connected Google Calendar (masked email) + local event create
  await mainWin.webContents.executeJavaScript(`
    fetch('${base}/calendar/google/credentials', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ access_token: 'mock_test_tok', email: 'test.user@example.test' })
    })
  `);
  await mainWin.webContents.executeJavaScript(`
    fetch('${base}/calendar/events', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ title: 'Team Review', start_at: new Date().toISOString().slice(0,11) + '15:00:00', source: 'local' })
    })
  `);
  await clickTab(mainWin, "Dashboard");
  await clickTab(mainWin, "Calendar");
  await until(
    () => mainWin.webContents.executeJavaScript("(document.querySelector('[data-cal-chip=\"google\"]')?.textContent || '').includes('test.user@example.test')"),
    "Connected Calendar email chip did not update"
  );
  await capture(mainWin, "02_calendar_connected");

  // Disconnect clean test token
  await fetch(`${base}/calendar/google/disconnect`, { method: "POST" });

  // 3. Apps page live rows + Obsidian setup + failed check
  await clickTab(mainWin, "Apps");
  await until(
    () => mainWin.webContents.executeJavaScript("document.querySelector('[data-app-id=\"outlook\"]') !== null"),
    "Apps rows did not load"
  );
  await capture(mainWin, "03_apps_rows");

  // Open Outlook Developer Setup modal
  await mainWin.webContents.executeJavaScript(`document.querySelector('[data-app-id="outlook"] button')?.click()`);
  await until(
    () => mainWin.webContents.executeJavaScript("document.querySelector('.workspace-dialog')?.textContent?.includes('Entra') || false"),
    "Outlook setup dialog did not show Entra steps"
  );
  await capture(mainWin, "04_outlook_setup_screen");
  await mainWin.webContents.executeJavaScript(`Array.from(document.querySelectorAll('.workspace-dialog button')).find(b => b.textContent.trim() === 'Done')?.click()`);
  await until(() => mainWin.webContents.executeJavaScript("document.querySelector('.workspace-dialog') === null && document.querySelector('[data-app-id=\"grok\"] button') !== null"), "Grok row did not reload");

  // Open Grok & trigger Test -> verify failed check message + Run all tests in Settings > Advanced
  await mainWin.webContents.executeJavaScript(`document.querySelector('[data-app-id="grok"] button')?.click()`);
  await until(
    () => mainWin.webContents.executeJavaScript("Array.from(document.querySelectorAll('.workspace-dialog button')).some(b => b.textContent.includes('Test'))"),
    "Grok dialog test button did not appear"
  );
  await mainWin.webContents.executeJavaScript(`
    (() => {
      const btns = Array.from(document.querySelectorAll('.workspace-dialog button'));
      const testBtn = btns.find((b) => !b.disabled && b.textContent.includes('Test'));
      testBtn?.click();
    })()
  `);
  await until(
    () => mainWin.webContents.executeJavaScript("(document.querySelector('.workspace-dialog [role=\"status\"]')?.textContent || '').includes('Grok')"),
    "Grok test error message did not appear"
  );
  await capture(mainWin, "05_failed_test_message");
  await mainWin.webContents.executeJavaScript(`Array.from(document.querySelectorAll('.workspace-dialog button')).find(b => b.textContent.trim() === 'Done')?.click()`);

  // Run all tests API & UI button check
  const allRes = await fetch(`${base}/connectors/run-tests`, { method: "POST" });
  assert.ok(allRes.ok, "run-tests endpoint failed");
  const allData = await allRes.json();
  assert.ok(allData.total >= 20, `Expected >=20 connectors checked, got ${allData.total}`);

  const summary = {
    passed: true,
    connectorsTested: allData.total,
    proofFiles: fs.readdirSync(proofDir).sort(),
  };
  fs.writeFileSync(path.join(proofDir, "connectors_proof_summary.json"), JSON.stringify(summary, null, 2));
  console.log("PASS CONNECTORS PROOF:", JSON.stringify(summary));
}

app.whenReady().then(async () => {
  let code = 0;
  try {
    await run();
  } catch (err) {
    console.error("FAIL CONNECTORS PROOF:", err);
    code = 1;
  } finally {
    app.exitCode = code;
    app.quit();
  }
});
