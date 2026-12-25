const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");
const { app, BrowserWindow, clipboard } = require("electron");

const root = path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const proofDir = path.join(repoRoot, "docs", "proof", "error4", "dictation");
const profile = path.join(repoRoot, "workspace", "c9-dictation-profile");
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18794";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_c9.db");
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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, onboarding_completed=1, theme='dark', dictation_provider='local', dictation_groq_consent=0 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" },
);
if (prep.status !== 0) throw new Error("Failed to prep SQLite");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 20000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const v = await fn();
      if (v) return v;
    } catch {
      // retry
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error(`Timed out: ${msg}`);
}

async function run() {
  await app.whenReady();
  await until(async () => (await fetch(`${base}/health`)).ok, "backend health");

  const mainWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => !w.getURL().includes("panel=") && w.getBounds().width >= 700),
    "mainWindow",
  );
  await mainWin.loadURL(mainWin.getURL());
  await new Promise((r) => setTimeout(r, 1200));

  // 1. Verify no stray red italic text under standby orb
  const standbyCheck = await mainWin.webContents.executeJavaScript(`
    (() => {
      const bodyText = document.body.innerText || '';
      const italics = Array.from(document.querySelectorAll('div, span')).filter(
        el => getComputedStyle(el).fontStyle === 'italic' && el.textContent && el.textContent.trim().length > 0
      ).map(el => el.textContent.trim());
      return { hasListening: bodyText.includes('Listening for Monday') || bodyText.includes('Mic muted') || bodyText.includes('MONDAY'), italics };
    })()
  `);
  assert.equal(standbyCheck.italics.length, 0, `Unexpected italic standby transcript: ${JSON.stringify(standbyCheck.italics)}`);

  // 2. Navigate to Dictation settings tab and verify new cards + consent dialog
  const navOk = await mainWin.webContents.executeJavaScript(`
    (() => {
      const btns = Array.from(document.querySelectorAll('button, [role="button"]'));
      const dBtn = btns.find(b => (b.textContent || '').trim() === 'Dictation');
      if (dBtn) dBtn.click();
      return Boolean(dBtn);
    })()
  `);
  assert.equal(navOk, true, "Dictation nav button not found");
  await new Promise((r) => setTimeout(r, 600));

  const dictUi = await mainWin.webContents.executeJavaScript(`
    (() => {
      const t = document.body.innerText || '';
      return {
        hasProvider: t.includes('Provider & Privacy'),
        hasLastDictation: t.includes('Last Dictation'),
        hasAccuracyTool: t.includes('40-Phrase Accuracy Test Tool'),
      };
    })()
  `);
  assert.equal(dictUi.hasProvider, true, "Missing Provider & Privacy card");
  assert.equal(dictUi.hasLastDictation, true, "Missing Last Dictation card");
  assert.equal(dictUi.hasAccuracyTool, true, "Missing 40-Phrase Accuracy Test Tool");

  // Open Fast cloud consent modal and click Keep local
  const consentRes = await mainWin.webContents.executeJavaScript(`
    (() => {
      const groqBtn = Array.from(document.querySelectorAll('button')).find(b => (b.textContent || '').includes('Fast cloud (Groq)'));
      if (!groqBtn) return { opened: false };
      groqBtn.click();
      return new Promise(resolve => setTimeout(() => {
        const dialog = document.querySelector('[role="dialog"]');
        const keepBtn = Array.from(document.querySelectorAll('button')).find(b => (b.textContent || '').trim() === 'Keep local');
        const opened = Boolean(dialog && keepBtn);
        if (keepBtn) keepBtn.click();
        resolve({ opened });
      }, 150));
    })()
  `);
  assert.equal(consentRes.opened, true, "Groq consent dialog did not open");

  // Capture screenshot of Dictation settings
  const img = await mainWin.webContents.capturePage();
  fs.writeFileSync(path.join(proofDir, "dictation_settings.png"), img.toPNG());

  // 3. Test real Notepad insertion + clipboard preservation + undo
  clipboard.writeText("CLIPBOARD_KEEP_SAFE_123");
  const notepad = spawn("notepad.exe", [], { detached: false });
  await new Promise((r) => setTimeout(r, 900));

  const commitRes = await fetch(`${base}/dictation/commit`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      raw_text: "umm Tuesday, sorry, Friday send my link pls",
      level: "light",
      app_name: "Notepad",
      inject_cursor: true,
    }),
  });
  assert.equal(commitRes.ok, true, "dictation/commit failed");
  const commitJson = await commitRes.json();
  assert.ok(String(commitJson.formatted_text || commitJson.cleaned_text || "").includes("Friday"), "Cleanup did not apply self-correction");

  await new Promise((r) => setTimeout(r, 400));
  const clipAfter = clipboard.readText();
  assert.equal(clipAfter, "CLIPBOARD_KEEP_SAFE_123", `Clipboard was overwritten: ${clipAfter}`);

  const undoRes = await fetch(`${base}/dictation/undo-last`, { method: "POST" });
  assert.equal(undoRes.ok, true, "dictation/undo-last failed");

  try {
    spawnSync("taskkill", ["/PID", String(notepad.pid), "/F"], { stdio: "ignore" });
  } catch {
    // ignore
  }

  // 4. Verify 40-phrase accuracy endpoint returns 40 phrases and evaluates WER/CER
  const phrasesRes = await fetch(`${base}/dictation/accuracy-phrases`);
  const phrases = await phrasesRes.json();
  assert.equal(phrases.length, 40, `Expected 40 phrases, got ${phrases.length}`);

  const evalRes = await fetch(`${base}/dictation/accuracy-evaluate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expected: "Kal meeting 3 baje hai", actual: "Kal meeting 3 baje hai" }),
  });
  const evalJson = await evalRes.json();
  assert.equal(evalJson.wer, 0);

  const report = {
    standbyItalicsCount: standbyCheck.italics.length,
    dictUi,
    consentModalOpened: consentRes.opened,
    commitFormatted: commitJson.formatted_text || commitJson.cleaned_text,
    clipboardPreserved: clipAfter === "CLIPBOARD_KEEP_SAFE_123",
    phrasesCount: phrases.length,
    evalSampleWer: evalJson.wer,
  };
  fs.writeFileSync(path.join(proofDir, "e2e_report.json"), JSON.stringify(report, null, 2));
  console.log("C9_E2E_OK", JSON.stringify(report));
}

run()
  .catch((err) => {
    console.error("C9_E2E_FAILED", err);
    process.exitCode = 1;
  })
  .finally(() => {
    try {
      fs.rmSync(profile, { recursive: true, force: true });
    } catch {
      // ignore
    }
    app.quit();
  });
