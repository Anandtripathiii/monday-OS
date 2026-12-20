const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow } = require("electron");

const root = process.env.MONDAY_DESKTOP_TEST_ROOT || path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const proofDir = path.join(repoRoot, "docs", "proof", "google-signin");
const profile = path.join(repoRoot, "workspace", "auth-test-profile");
const connectorsCfg = path.join(profile, "connectors.config.json");

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18781";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_auth_test.db");
process.env.MONDAY_CONNECTORS_CONFIG = connectorsCfg;

fs.rmSync(profile, { recursive: true, force: true });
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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, onboarding_completed=1, theme='dark', hide_top_notch=1 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" }
);
if (prep.status !== 0) throw new Error("Failed to prepare auth test SQLite");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 18000) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {
      // waiting
    }
    await new Promise((r) => setTimeout(r, 80));
  }
  throw new Error(msg);
}

async function capture(win, filename) {
  await win.webContents.executeJavaScript("new Promise(r => setTimeout(() => requestAnimationFrame(() => requestAnimationFrame(r)), 280))");
  const img = await win.webContents.capturePage();
  assert(!img.isEmpty(), `Empty capture ${filename}`);
  fs.writeFileSync(path.join(proofDir, filename), img.toPNG());
}

async function run() {
  const health = await until(async () => (await fetch(`${base}/health`)).ok, "Backend did not start");
  assert(health);

  const win = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=workspace")),
    "Workspace window did not start"
  );
  const ev = (code) => win.webContents.executeJavaScript(code);
  await until(() => ev("document.querySelectorAll('.nav-btn').length > 10"), "Workspace nav did not load");

  // Open Settings -> Account
  await ev('document.querySelector("button[title=Profile]").click()');
  await until(() => ev(`[...document.querySelectorAll('.profile-actions button')].some(b => b.innerText.includes('Settings'))`), "Profile actions missing");
  await ev(`[...document.querySelectorAll('.profile-actions button')].find(b => b.innerText.includes('Settings')).click()`);
  await until(() => ev('Boolean(document.querySelector("dialog[open][aria-label=Settings]"))'), "Settings did not open");
  await ev(`[...document.querySelectorAll('.settings-nav button')].find(b => b.innerText.includes('Account')).click()`);
  await until(() => ev('Boolean(document.querySelector("[data-google-state=missing_setup]"))'), "Missing setup prompt did not render");
  await capture(win, "01-missing-setup.png");

  // Open Setup Screen (Advanced)
  await ev('document.querySelector("[data-google-state=missing_setup] button").click()');
  await until(() => ev('Boolean(document.querySelector("[data-google-setup]"))'), "Google setup screen did not open in Advanced");
  await capture(win, "02-setup-screen.png");

  // Save Desktop Client ID + Test Secret
  const saveRes = await fetch(`${base}/account/google/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      client_id: "fixture-desktop-client.apps.googleusercontent.com",
      client_secret: "fixture-only-never-real-secret",
    }),
  });
  assert.equal(saveRes.status, 200);
  const cfgSaved = JSON.parse(fs.readFileSync(connectorsCfg, "utf-8"));
  assert.equal(cfgSaved.google_signin.client_id, "fixture-desktop-client.apps.googleusercontent.com");
  assert.equal("client_secret" in cfgSaved.google_signin, false);

  // Back to Account -> Ready Sign in with Google button (Dark & Light)
  await ev(`[...document.querySelectorAll('.settings-nav button')].find(b => b.innerText.includes('Account')).click()`);
  await until(() => ev('Boolean(document.querySelector("[data-google-state=ready] .google-signin-btn"))'), "Official Google button did not appear");
  assert.equal(await ev('document.querySelector(".google-signin-btn").getAttribute("data-google-theme")'), "dark");
  await capture(win, "03-button-dark.png");

  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ theme: "light" }),
  });
  await until(() => ev('document.documentElement.getAttribute("data-theme") === "light"'), "Light theme did not apply");
  await until(() => ev('document.querySelector(".google-signin-btn")?.getAttribute("data-google-theme") === "light"'), "Google button did not switch to light variant");
  await capture(win, "04-button-light.png");

  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ theme: "dark" }),
  });
  await until(() => ev('document.documentElement.getAttribute("data-theme") === "dark"'), "Dark theme did not restore");

  // Click Sign in with Google -> Waiting state
  await ev('document.querySelector(".google-signin-btn").click()');
  await until(() => ev('Boolean(document.querySelector("[data-google-state=waiting]"))'), "Waiting state did not render");
  await capture(win, "05-waiting-state.png");

  // Simulate rejected callback with mismatched state -> Error state + Try again button
  const startInfo = await (await fetch(`${base}/account/google/status`)).json();
  assert.equal(startInfo.state, "waiting");
  await fetch(`${base}/account/google/cancel`, { method: "POST" });
  await until(() => ev('Boolean(document.querySelector("[data-google-state=ready]"))'), "Cancel did not restore ready state");

  // Trigger real invalid callback port failure or error log via backend status -> Error state capture
  await ev('document.querySelector(".google-signin-btn").click()');
  await until(() => ev('Boolean(document.querySelector("[data-google-state=waiting]"))'), "Waiting state #2 did not render");
  const portMatch = (await (await fetch(`${base}/account/google/status`)).json()).logs
    .map((l) => l.message)
    .reverse()
    .find((m) => m.includes("127.0.0.1:"))
    ?.match(/127\.0\.0\.1:(\d+)\//);
  assert(portMatch, "Loopback port missing from flow log");
  await fetch(`http://127.0.0.1:${portMatch[1]}/callback?error=access_denied&state=invalid`);
  await until(() => ev('Boolean(document.querySelector("[data-google-state=error]"))'), "Error state did not render");
  await capture(win, "06-error-state.png");

  // Verify Sign out prompt & Delete account typed guard render cleanly
  await ev(`[...document.querySelectorAll('dialog[open] button')].find(b => b.innerText.includes('Sign out')).click()`);
  await until(() => ev('Boolean(document.querySelector("[data-signout-prompt]"))'), "Sign out disconnect confirmation did not render");
  await ev(`[...document.querySelectorAll('dialog[open] button')].find(b => b.innerText.includes('Delete account')).click()`);
  await until(() => ev('Boolean(document.querySelector("[data-delete-prompt]"))'), "Delete account confirmation prompt did not render");
  await capture(win, "07-account-controls.png");

  // Clean up test secret from Credential Manager cleanly
  await fetch(`${base}/account/google/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: "", client_secret: "" }),
  });
  console.log("PASS GOOGLE SIGN-IN BACKGROUND ELECTRON PROOF");
}

const watchdog = setTimeout(() => {
  console.error("Google sign-in Electron proof timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, 60000);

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
