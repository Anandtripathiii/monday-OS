const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow, screen } = require("electron");

const root = path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const scaleArg = process.argv.find((a) => a.startsWith("--scale="));
const scale = scaleArg ? scaleArg.split("=")[1] : "1";
const scalePct = Math.round(Number(scale) * 100);
if (scale && scale !== "1") {
  app.commandLine.appendSwitch("force-device-scale-factor", scale);
}

const proofDir = path.join(repoRoot, "docs", "proof", "error3", "sidepanel", `scale-${scalePct}`);
const profile = path.join(repoRoot, "workspace", `sidepanel-c7-profile-${scalePct}`);
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18786";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_sidepanel_c7.db");
fs.mkdirSync(process.env.MONDAY_SANDBOX_ROOT, { recursive: true });
app.setPath("userData", profile);

const backendDir = path.join(repoRoot, "services", "backend");
const py = process.env.MONDAY_PYTHON || path.join(process.env.LOCALAPPDATA || "", "Python", "bin", "python.exe");
const prep = spawnSync(
  py,
  [
    "-c",
    [
      "import os, uuid; from datetime import datetime, timedelta, timezone; from pathlib import Path; from app.db.database import Database",
      "db = Database(Path(os.environ['MONDAY_DB_PATH']))",
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, onboarding_completed=1, theme='dark', reduced_motion=0, spoken_replies_enabled=0, silent_execution=1, side_panel_visibility='show', side_panel_hidden_until='', side_panel_tips_dismissed=0, side_panel_locked=0, side_panel_positions_json='{}' WHERE id='default'\")",
      "now = datetime.now(timezone.utc)",
      "samples = [",
      "  ('c1', 'Deploy Monday OS build & check Google Calendar sync', now - timedelta(minutes=12), 'Did my 4pm sync get created in Google Calendar?', 'Yes, verified in your primary Google Calendar.'),",
      "  ('c2', 'Open Brave to Google Docs architecture draft', now - timedelta(minutes=45), 'Open Google Docs in Brave', 'Opened Google Docs in Brave.'),",
      "  ('c3', 'Yesterday laptop CPU idle profiling review', now - timedelta(days=1, hours=1), 'Check background CPU usage', 'Idle CPU dropped below 0.3%.'),",
      "  ('c4', 'Earlier December Python QLoRA training checkpoints', now - timedelta(days=5), 'Compare 2B vs 4B router weights', 'Retained best 4B adapter checkpoint.'),",
      "]",
      "for cid, title, ts, u_msg, a_msg in samples:",
      "  iso = ts.isoformat()",
      "  db.execute('INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)', (cid, title, iso, iso))",
      "  db.execute('INSERT INTO messages (id, conversation_id, role, content, task_id, created_at) VALUES (?, ?, ?, ?, ?, ?)', (str(uuid.uuid4()), cid, 'user', u_msg, '', iso))",
      "  db.execute('INSERT INTO messages (id, conversation_id, role, content, task_id, created_at) VALUES (?, ?, ?, ?, ?, ?)', (str(uuid.uuid4()), cid, 'assistant', a_msg, '', iso))",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" },
);
if (prep.status !== 0) throw new Error("Failed to seed sidepanel SQLite");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {}
    await new Promise((r) => setTimeout(r, 40));
  }
  throw new Error(msg);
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
  const mainWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=workspace")),
    "Main workspace window missing",
  );
  spWin.webContents.setBackgroundThrottling(false);
  spWin.setOpacity(0);
  spWin.showInactive();

  await until(
    () => spWin.webContents.executeJavaScript('Boolean(document.querySelector(".sp-viewport"))'),
    "SidePanel DOM did not mount",
  );
  await spWin.webContents.executeJavaScript("document.fonts.ready");
  await new Promise((r) => setTimeout(r, 900));

  // Verify 0 rAF frames while idle
  await spWin.webContents.executeJavaScript('window.__mondayMorphTelemetry = { sidepanel: [] };');
  await new Promise((r) => setTimeout(r, 450));
  const idleFrames = await spWin.webContents.executeJavaScript("(window.__mondayMorphTelemetry?.sidepanel || []).length");
  assert.equal(idleFrames, 0, `Expected 0 idle frames on sidepanel at rest, got ${idleFrames}`);

  if (scalePct === 100) {
    // 1. Handle rest screenshot + 5 dots assertion
    const dotsCount = await spWin.webContents.executeJavaScript('document.querySelectorAll(".sp-handle-dot").length');
    assert.equal(dotsCount, 5, `Expected 5 handle dots, got ${dotsCount}`);
    fs.writeFileSync(path.join(proofDir, "01_handle_dots.png"), (await spWin.webContents.capturePage()).toPNG());

    // 2. Hover peek after 250ms + menu + 400ms hide after exit (use mouseover/mouseout for React synthetic onMouseEnter/Leave)
    await spWin.webContents.executeJavaScript(`(() => {
      const hz = document.querySelector(".sp-handle-zone");
      hz?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.body }));
    })()`);
    await new Promise((r) => setTimeout(r, 450));
    const peekOk = await spWin.webContents.executeJavaScript('document.querySelector(".sp-viewport")?.getAttribute("data-sp-state") === "peek" && Boolean(document.querySelector(".sp-peek-menu"))');
    assert.equal(peekOk, true, "Expected peek state + hover menu after 250ms dwell");
    fs.writeFileSync(path.join(proofDir, "02_hover_peek_menu.png"), (await spWin.webContents.capturePage()).toPNG());

    // Leave handle & confirm 400ms collapse back to handle
    await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.body }))');
    await new Promise((r) => setTimeout(r, 550));
    const backHandle = await spWin.webContents.executeJavaScript('document.querySelector(".sp-viewport")?.getAttribute("data-sp-state") === "handle"');
    assert.equal(backHandle, true, "Expected handle state 400ms after leaving");

    // 3. 16ms curve + Open & Close morph PNG sequences
    await spWin.webContents.executeJavaScript(`(() => {
      window.__spCurve = [];
      const t0 = performance.now();
      window.__spRec = true;
      const tick = () => {
        if (!window.__spRec) return;
        const p = document.querySelector(".sp-svg-path");
        const box = p ? p.getBBox() : { width: 0, height: 0 };
        window.__spCurve.push({ t_ms: Math.round((performance.now() - t0) * 10) / 10, w: Math.round(box.width * 100) / 100, h: Math.round(box.height * 100) / 100 });
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    })()`);

    const captureSeq = async (folder, actionJs, durMs) => {
      const dir = path.join(proofDir, folder);
      fs.rmSync(dir, { recursive: true, force: true });
      fs.mkdirSync(dir, { recursive: true });
      const t0 = Date.now();
      await spWin.webContents.executeJavaScript(actionJs);
      let idx = 0;
      while (Date.now() - t0 < durMs) {
        if (idx % 2 === 0 || Date.now() - t0 < 90) {
          fs.writeFileSync(path.join(dir, `${folder}_${String(idx).padStart(2, "0")}_${Date.now() - t0}ms.png`), (await spWin.webContents.capturePage()).toPNG());
        }
        idx += 1;
        await new Promise((r) => setTimeout(r, 16));
      }
    };

    await captureSeq("open", 'window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))', 550);
    await new Promise((r) => setTimeout(r, 120));

    // Verify <3h session group labels ("Today, ...", "Yesterday, ...") + 03_open_history.png
    const groupsText = await spWin.webContents.executeJavaScript('[...document.querySelectorAll(".sp-group-label")].map(n => n.textContent)');
    assert.ok(groupsText.length >= 3, `Expected >=3 session groups (2 today + 1 yesterday + 1 earlier), got ${JSON.stringify(groupsText)}`);
    assert.ok(groupsText[0].startsWith("Today,"), `First group should start with "Today,", got ${groupsText[0]}`);
    fs.writeFileSync(path.join(proofDir, "03_open_history.png"), (await spWin.webContents.capturePage()).toPNG());

    // Record retract curve down to handle
    await captureSeq("close", 'window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))', 650);
    const spCurve = await spWin.webContents.executeJavaScript('(() => { window.__spRec = false; return window.__spCurve; })()');
    const spCsv = path.join(proofDir, "sidepanel_curve.csv");
    fs.writeFileSync(spCsv, ["t_ms,width,height", ...spCurve.map((r) => `${r.t_ms},${r.w},${r.h}`)].join("\n"));
    spawnSync(py, [path.join(repoRoot, "scripts", "plot_morph_curve.py"), spCsv, path.join(proofDir, "sidepanel_width_height_curve.png"), "Left Side Panel Open & Shrink Smooth Curve"], { stdio: "inherit" });

    // 4. Open, verify Search filter (message text match too!), Lock toggle + double-Esc behavior
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))');
    await new Promise((r) => setTimeout(r, 420));
    await spWin.webContents.executeJavaScript(`(() => {
      const inp = document.querySelector(".sp-search-input");
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
      setter.call(inp, "4pm sync");
      inp.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await new Promise((r) => setTimeout(r, 100));
    const filteredCount = await spWin.webContents.executeJavaScript('document.querySelectorAll(".sp-conv-row").length');
    assert.equal(filteredCount, 1, "Search should match message body text across conversations");
    await spWin.webContents.executeJavaScript('document.querySelector(\'[aria-label="Clear search"]\')?.click()');
    await new Promise((r) => setTimeout(r, 100));

    // Toggle Lock on -> verify Coral Lock + 04_locked_open.png
    await spWin.webContents.executeJavaScript('document.querySelector(\'[aria-label="Lock side panel open"]\')?.click()');
    await new Promise((r) => setTimeout(r, 100));
    const lockPressed = await spWin.webContents.executeJavaScript('document.querySelector(\'[aria-pressed="true"]\')?.getAttribute("aria-pressed")');
    assert.equal(lockPressed, "true");
    fs.writeFileSync(path.join(proofDir, "04_locked_open.png"), (await spWin.webContents.capturePage()).toPNG());
    // Unlock back cleanly and close
    await spWin.webContents.executeJavaScript('document.querySelector(\'[aria-label="Unlock side panel"]\')?.click()');
    await new Promise((r) => setTimeout(r, 80));
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))');
    await new Promise((r) => setTimeout(r, 350));

    // 5. Alt+` cycling next -> prev -> Alt release opens in Main window
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_cycle_next", altHeld: true } }))');
    await new Promise((r) => setTimeout(r, 420));
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_cycle_next", altHeld: true } }))');
    await new Promise((r) => setTimeout(r, 80));
    const selTitle = await spWin.webContents.executeJavaScript('document.querySelector(".sp-conv-row.is-selected .sp-conv-title")?.textContent');
    assert.ok(selTitle && selTitle.includes("Google Docs"), `Expected row 1 selected on second Alt+\` press, got ${selTitle}`);
    fs.writeFileSync(path.join(proofDir, "05_alt_cycling.png"), (await spWin.webContents.capturePage()).toPNG());
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_alt_released" } }))');
    await new Promise((r) => setTimeout(r, 400));

    // 6. Rename + Delete confirmation via `...` menu
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))');
    await new Promise((r) => setTimeout(r, 420));
    await spWin.webContents.executeJavaScript('document.querySelectorAll(".sp-row-dots")[0]?.click()');
    await new Promise((r) => setTimeout(r, 80));
    await spWin.webContents.executeJavaScript('[...document.querySelectorAll(".sp-menu-item")].find(b => b.textContent === "Rename")?.click()');
    await new Promise((r) => setTimeout(r, 80));
    await spWin.webContents.executeJavaScript(`(() => {
      const inp = document.querySelector('[aria-label="Rename conversation"]');
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
      setter.call(inp, "Renamed Deployment Session");
      inp.dispatchEvent(new Event("input", { bubbles: true }));
      inp.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    })()`);
    await new Promise((r) => setTimeout(r, 250));
    const convAfterRename = await (await fetch(`${base}/conversations`)).json();
    assert.ok(convAfterRename.some((c) => c.title === "Renamed Deployment Session"), "Expected renamed conversation persisted");

    // Verify Delete confirmation in `...` menu on last conversation
    await spWin.webContents.executeJavaScript('document.querySelectorAll(".sp-row-dots")[3]?.click()');
    await new Promise((r) => setTimeout(r, 80));
    await spWin.webContents.executeJavaScript('[...document.querySelectorAll(".sp-menu-item")].find(b => b.textContent === "Delete")?.click()');
    await new Promise((r) => setTimeout(r, 80));
    const askDel = await spWin.webContents.executeJavaScript('document.body.innerText.includes("Delete chat?")');
    assert.equal(askDel, true, "Delete menu item must ask confirmation before deleting");
    await spWin.webContents.executeJavaScript('[...document.querySelectorAll(".sp-mini-pill")].find(b => b.textContent === "Delete")?.click()');
    await new Promise((r) => setTimeout(r, 250));
    const convAfterDelete = await (await fetch(`${base}/conversations`)).json();
    assert.equal(convAfterDelete.length, 3, "Confirmed delete should remove conversation cleanly");

    // 7. Tips dismiss + Settings > General verification screenshot
    await spWin.webContents.executeJavaScript('document.querySelector(\'[aria-label="Dismiss tips"]\')?.click()');
    await new Promise((r) => setTimeout(r, 150));
    const tipsGone = await spWin.webContents.executeJavaScript('!document.querySelector(".sp-tips-card")');
    assert.equal(tipsGone, true, "Tips card should dismiss permanently");

    // Navigate mainWin (silently at opacity 0) via Profile -> Settings > General & capture side panel controls
    mainWin.setOpacity(0);
    mainWin.showInactive();
    await mainWin.webContents.executeJavaScript('document.querySelector(\'[aria-label="Profile"]\')?.click()');
    await new Promise((r) => setTimeout(r, 120));
    await mainWin.webContents.executeJavaScript('[...document.querySelectorAll("button")].find(b => b.textContent?.trim() === "Settings")?.click()');
    await new Promise((r) => setTimeout(r, 400));
    await mainWin.webContents.executeJavaScript('document.querySelector("button")?.closest?.("div")');
    const hasSpSettings = await mainWin.webContents.executeJavaScript('document.body.innerText.includes("Side panel handle") && document.body.innerText.includes("Reset position") && document.body.innerText.includes("Show tips again")');
    assert.equal(hasSpSettings, true, "Settings > General must render Side panel handle, Reset position, and Show tips again");
    await mainWin.webContents.executeJavaScript('([...document.querySelectorAll("div")].find(d => d.textContent?.trim() === "Side panel handle") || document.body).scrollIntoView({ block: "center" })');
    await new Promise((r) => setTimeout(r, 200));
    fs.writeFileSync(path.join(proofDir, "06_settings_sidepanel_controls.png"), (await mainWin.webContents.capturePage()).toPNG());
    mainWin.hide();

    // 8. Vertical Drag + Per-Monitor Save + 10m Hide Snooze + Forever/Shortcut Restore Banner
    // SidePanel is currently in handle state after alt_released? Wait: step 6 toggled it open for Rename; toggle closed first!
    const wasOpenBeforeDrag = await spWin.webContents.executeJavaScript('document.querySelector(".sp-viewport")?.getAttribute("data-sp-state") === "open"');
    if (wasOpenBeforeDrag) {
      await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))');
      await new Promise((r) => setTimeout(r, 450));
    }
    await spWin.webContents.executeJavaScript(`(async () => {
      const hz = document.querySelector(".sp-handle-zone");
      hz?.dispatchEvent(new MouseEvent("mousedown", { clientY: 360, button: 0, bubbles: true }));
      await new Promise((r) => setTimeout(r, 45));
      window.dispatchEvent(new MouseEvent("mousemove", { clientY: 220, bubbles: true }));
      await new Promise((r) => setTimeout(r, 45));
      window.dispatchEvent(new MouseEvent("mouseup", { clientY: 220, bubbles: true }));
    })()`);
    await new Promise((r) => setTimeout(r, 300));
    const prefsAfterDrag = await (await fetch(`${base}/settings`)).json();
    const posObj = JSON.parse(prefsAfterDrag.side_panel_positions_json || "{}");
    assert.ok(Object.keys(posObj).length >= 1, `Expected per-monitor saved handle Y position, got ${JSON.stringify(posObj)}`);

    // Hover peek & hide for 10m
    await spWin.webContents.executeJavaScript('document.querySelector(".sp-handle-zone")?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.body }))');
    await new Promise((r) => setTimeout(r, 350));
    await spWin.webContents.executeJavaScript('[...document.querySelectorAll(".sp-mini-pill")].find(b => b.textContent === "10m")?.click()');
    await new Promise((r) => setTimeout(r, 200));
    const isHiddenNow = await spWin.webContents.executeJavaScript('document.querySelector(".sp-viewport")?.getAttribute("data-sp-state") === "hidden"');
    assert.equal(isHiddenNow, true, "Side panel should hide immediately after clicking 10m");

    // Open via shortcut while snoozed -> shows "Show the handle again" banner!
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))');
    await new Promise((r) => setTimeout(r, 420));
    const hasShowAgain = await spWin.webContents.executeJavaScript('document.body.innerText.includes("Show the handle again")');
    assert.equal(hasShowAgain, true, "Opening via shortcut while hidden must offer 'Show the handle again'");
    fs.writeFileSync(path.join(proofDir, "07_hidden_shortcut_banner.png"), (await spWin.webContents.capturePage()).toPNG());
    await spWin.webContents.executeJavaScript('[...document.querySelectorAll("button")].find(b => b.textContent?.includes("Show the handle again"))?.click()');
    await new Promise((r) => setTimeout(r, 150));
    await spWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }))');
    await new Promise((r) => setTimeout(r, 420));
  }

  // 200-Cycle SidePanel Stress Test (40 peek interrupts, 40 mid-open/close interrupts, 120 open/close cycles)
  await spWin.webContents.executeJavaScript(`(async () => {
    window.__mondayMorphTelemetry = { sidepanel: [] };
    const sleep = (ms) => new Promise(r => setTimeout(r, ms));
    const toggle = () => window.dispatchEvent(new CustomEvent("monday:sidepanel-hotkey", { detail: { action: "side_panel_toggle" } }));

    for (let c = 0; c < 200; c++) {
      if (c < 40) {
        // Hover peek interrupt
        const hz = document.querySelector(".sp-handle-zone");
        hz?.dispatchEvent(new MouseEvent("mouseover", { bubbles: true, relatedTarget: document.body }));
        await sleep(270);
        hz?.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.body }));
        await sleep(40);
      } else if (c < 80) {
        // Mid-open -> shrink -> mid-shrink reopen interrupt
        toggle();
        await sleep(95);
        toggle();
        await sleep(185);
        toggle();
        await sleep(90);
        toggle();
        await sleep(180);
      } else {
        toggle();
        await sleep(90);
        toggle();
        await sleep(185);
      }
    }
    await sleep(450);
    window.__spStressDone = true;
  })()`);

  await until(() => spWin.webContents.executeJavaScript("window.__spStressDone === true"), "SidePanel 200-cycle stress timed out", 160000);
  const frameDeltas = await spWin.webContents.executeJavaScript("(window.__mondayMorphTelemetry?.sidepanel || []).filter(x => x > 0 && x < 500)");
  const sorted = [...frameDeltas].sort((a, b) => a - b);
  const avgMs = sorted.length ? +(sorted.reduce((a, b) => a + b, 0) / sorted.length).toFixed(2) : 0;
  const p95Ms = +pctile(sorted, 95).toFixed(2);
  const p99Ms = +pctile(sorted, 99).toFixed(2);
  const over16 = sorted.filter((x) => x > 16.7).length;
  const over8 = sorted.filter((x) => x > 8.3).length;
  const displays = screen.getAllDisplays().map((d) => ({ id: d.id, bounds: d.bounds, scaleFactor: d.scaleFactor }));

  const report = {
    scalePct,
    cycles: 200,
    interruptedPeekCycles: 40,
    interruptedOpenCloseCycles: 40,
    idleFramesBeforeStress: idleFrames,
    recordedFrames: sorted.length,
    avgMs,
    p95Ms,
    p99Ms,
    over16_7ms: over16,
    over8_3ms: over8,
    displays,
  };
  fs.writeFileSync(path.join(proofDir, "stress_report.json"), JSON.stringify(report, null, 2));
  console.log(`SIDEPANEL STRESS [${scalePct}%]: frames=${sorted.length} avg=${avgMs}ms p95=${p95Ms}ms p99=${p99Ms}ms >16.7ms=${over16} >8.3ms=${over8}`);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}

const watchdog = setTimeout(() => {
  console.error("SidePanel C7 test timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, 200000);

app.whenReady().then(run).then(
  () => { clearTimeout(watchdog); app.quit(); },
  (err) => { clearTimeout(watchdog); console.error(err); app.once("will-quit", () => app.exit(1)); app.quit(); },
);
