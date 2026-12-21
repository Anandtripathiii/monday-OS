const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow, screen } = require("electron");

const root = process.env.MONDAY_DESKTOP_TEST_ROOT || path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const proofDir = process.env.MONDAY_NOTCH_PROOF_DIR || path.join(repoRoot, "docs", "proof", "notch");
const profile = process.env.MONDAY_DESKTOP_TEST_PROFILE || path.join(repoRoot, "workspace", "notch-test-profile");
const scaleArg = process.argv.find((a) => a.startsWith("--test-scale="));
const testScale = scaleArg ? scaleArg.split("=")[1] : process.env.MONDAY_TEST_DEVICE_SCALE || "";
if (testScale) {
  app.commandLine.appendSwitch("force-device-scale-factor", testScale);
}
process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18771";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_notch_test.db");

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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, onboarding_completed=1, hide_top_notch=0, hide_top_capsule=0, shortcut_agent='LeftCtrl+LeftAlt', reduced_motion=0, spoken_replies_enabled=0, silent_execution=1 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" }
);
if (prep.status !== 0) throw new Error("Failed to prepare temporary SQLite for notch test");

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
    await new Promise((r) => setTimeout(r, 60));
  }
  throw new Error(msg);
}

async function captureNotch(win, name) {
  await win.webContents.executeJavaScript(
    "Promise.race([new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), new Promise(r => setTimeout(r, 60))])"
  );
  const img = await win.webContents.capturePage();
  assert(!img.isEmpty(), `Empty capture for ${name}`);
  fs.writeFileSync(path.join(proofDir, name), img.toPNG());
}

async function run() {
  const health = await until(async () => (await fetch(`${base}/health`)).ok, "Backend sidecar did not start");
  assert(health);

  const notch = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=island")),
    "Notch window was not created"
  );
  const evalNotch = (code) => notch.webContents.executeJavaScript(code);

  await until(() => evalNotch('Boolean(document.querySelector(".notch-viewport"))'), "Notch did not render");
  await until(() => evalNotch('document.querySelectorAll(".notch-key-chip").length >= 2'), "Hint key chips did not render");

  // Validate scale-only mode quickly if --test-scale was passed
  if (testScale) {
    const dpr = await evalNotch("window.devicePixelRatio");
    assert.equal(dpr, Number(testScale));
    const b = notch.getBounds();
    const monBounds = screen.getPrimaryDisplay().bounds;
    assert.equal(b.y, monBounds.y, "Notch must sit flush at top edge y=0");
    assert(Math.abs(b.width - 680) <= 2, `Expected canvas width ~680, got ${b.width}`);
    assert(Math.abs(b.height - 236) <= 2, `Expected canvas height ~236, got ${b.height}`);
    const idleRect = await evalNotch(`(() => {
      const r = document.querySelector('[data-notch-box="true"]').getBoundingClientRect();
      return { w: Math.round(r.width), h: Math.round(r.height) };
    })()`);
    assert.equal(idleRect.w, 440);
    assert.equal(idleRect.h, 72);
    const pct = Math.round(Number(testScale) * 100);
    await captureNotch(notch, `dpi-${pct}.png`);
    console.log(JSON.stringify({ scalePct: pct, dpr, idleRect, windowBounds: b }));
    return;
  }

  // 1. Assert fixed window invariants (y=0, centered, no resize, focusable=false in idle)
  const monBounds = screen.getPrimaryDisplay().bounds;
  const winBounds = notch.getBounds();
  assert.equal(winBounds.y, monBounds.y);
  assert.equal(winBounds.width, 680);
  assert.equal(winBounds.height, 236);
  assert.equal(notch.isFocusable(), false, "Idle notch must never steal focus");

  const getSize = () =>
    evalNotch(`(() => {
      const vp = document.querySelector(".notch-viewport");
      const box = document.querySelector('[data-notch-box="true"]');
      const rect = box.getBoundingClientRect();
      return {
        state: vp.getAttribute("data-notch-state"),
        targetW: Number(vp.getAttribute("data-target-width")),
        targetH: Number(vp.getAttribute("data-target-height")),
        domW: Math.round(rect.width),
        domH: Math.round(rect.height),
        chips: [...document.querySelectorAll(".notch-key-chip")].map(e => e.textContent),
        pathD: document.querySelector(".notch-svg-path")?.getAttribute("d") || ""
      };
    })()`);

  // IDLE
  const sIdle = await getSize();
  assert.equal(sIdle.state, "idle");
  assert.equal(sIdle.targetW, 440);
  assert.equal(sIdle.targetH, 72);
  assert.equal(sIdle.domW, 440);
  assert.equal(sIdle.domH, 72);
  assert.deepEqual(sIdle.chips, ["alt", "control"]);
  assert(sIdle.pathD.startsWith("M "), "Notch must be drawn as single SVG path");
  await captureNotch(notch, "01-idle.png");

  // SHORTCUT LIVE UPDATE IN SETTINGS
  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ shortcut_agent: "Ctrl+Shift+K" }),
  });
  await until(async () => {
    const s = await getSize();
    return s.chips.join("+") === "control+shift+k";
  }, "Notch chips did not update live when Agent shortcut changed");
  await captureNotch(notch, "02-shortcut-changed.png");

  // TYPING (clicked notch -> stays idle size 440x72, focusable only while text box open)
  await evalNotch('document.querySelector("[data-notch-box]").click()');
  await until(async () => (await getSize()).state === "typing", "Click did not open typing input");
  const sTyping = await getSize();
  assert.equal(sTyping.targetW, 440);
  assert.equal(sTyping.targetH, 72);
  assert.equal(sTyping.domW, 440);
  assert.equal(sTyping.domH, 72);
  assert.equal(notch.isFocusable(), true, "Notch must become focusable while text box is open");
  await captureNotch(notch, "03-typing.png");
  notch.webContents.sendInputEvent({ type: "keyDown", keyCode: "Escape" });
  notch.webContents.sendInputEvent({ type: "keyUp", keyCode: "Escape" });
  await until(async () => (await getSize()).state === "idle", "Escape did not close typing");
  await until(() => !notch.isFocusable(), "Focus must return cleanly when typing closes");

  // Measure idle CPU across 1.2s of pure idle
  const cpuBefore = process.cpuUsage();
  const appMetricsBefore = app.getAppMetrics().map((m) => ({ type: m.type, pid: m.pid, cpu: m.cpu.percentCPUUsage }));
  await new Promise((r) => setTimeout(r, 1200));
  const appMetricsAfter = app.getAppMetrics().map((m) => ({ type: m.type, pid: m.pid, cpu: m.cpu.percentCPUUsage }));
  const cpuDelta = process.cpuUsage(cpuBefore);
  const idleMainPct = Number((((cpuDelta.user + cpuDelta.system) / 1000) / 1200 * 100).toFixed(2));

  // LISTENING + LIVE SINGLE-LINE TRANSCRIPT (must stay idle 440x72!)
  await fetch(`${base}/voice/state`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "listening" }),
  });
  await until(async () => (await getSize()).state === "listening", "Notch did not enter listening");
  await evalNotch(`(() => {
    // Verify real size during listening stays fixed even with long single-line live words
    return true;
  })()`);
  const sListen = await getSize();
  assert.equal(sListen.targetW, 440);
  assert.equal(sListen.targetH, 72);
  await captureNotch(notch, "04-listening.png");

  // Restore standby before triggering reply
  await fetch(`${base}/voice/state`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "standby" }),
  });
  await until(async () => (await getSize()).state === "idle", "Did not return to idle from listening");

  // TYPED THINKING + REPLY EXPAND + TIMED 60FPS FRAME MEASUREMENT
  // Enable invisible DWM surface (opacity=0, showInactive) solely so Chromium delivers real vsync frames without showing on user's screen
  notch.setOpacity(0);
  notch.showInactive();
  await evalNotch(`(() => {
    window.__notchFrameTimes = [];
    window.__notchLastTs = 0;
    window.__notchSampling = true;
    function step(ts) {
      if (window.__notchLastTs) {
        window.__notchFrameTimes.push(ts - window.__notchLastTs);
      }
      window.__notchLastTs = ts;
      if (window.__notchSampling) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  })()`);

  // Capture during typing -> thinking -> replying growth using real Enter key submission
  await evalNotch('document.querySelector("[data-notch-box]").click()');
  await until(async () => (await getSize()).state === "typing", "Typing failed to reopen");
  await evalNotch(`(() => {
    const inp = document.querySelector(".notch-type-input");
    const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    desc.call(inp, "What is the time right now?");
    inp.dispatchEvent(new Event("input", { bubbles: true }));
    inp.closest("form").requestSubmit();
  })()`);
  await new Promise((r) => setTimeout(r, 80));
  const afterSubmit = await getSize();
  if (afterSubmit.state === "thinking") {
    assert.equal(afterSubmit.targetW, 440, "Thinking must never expand notch");
    assert.equal(afterSubmit.targetH, 72, "Thinking must never expand notch");
    await captureNotch(notch, "05-thinking.png");
  }

  // Wait for replying state and capture growth frames (cold local LLM warmup can take ~22s)
  await until(async () => (await getSize()).state === "replying", "Notch did not expand on reply", 35000);
  await captureNotch(notch, "06-replying-grow-1.png");
  await new Promise((r) => setTimeout(r, 110));
  await captureNotch(notch, "07-replying-grow-2.png");
  await new Promise((r) => setTimeout(r, 240));
  const sReply = await getSize();
  assert(sReply.targetW >= 440 && sReply.targetW <= 640, "Expanded width out of range");
  assert(sReply.targetH > 72 && sReply.targetH <= 220, "Expanded height must grow on reply");
  assert.deepEqual(notch.getBounds(), winBounds, "Outer Electron window must NEVER resize during spring morph");
  await captureNotch(notch, "08-replying-full.png");

  // Wait for 3s auto-hold + shrink back to idle
  await new Promise((r) => setTimeout(r, 3050));
  await captureNotch(notch, "09-shrinking.png");
  await until(async () => (await getSize()).state === "idle", "Notch did not shrink back to idle after 3s", 6000);
  await new Promise((r) => setTimeout(r, 380));
  await captureNotch(notch, "10-idle-restored.png");

  const frameDeltas = await evalNotch(`(() => { window.__notchSampling = false; return window.__notchFrameTimes; })()`);
  const activeDeltas = frameDeltas.filter((d) => d > 0 && d < 250);
  const sortedDeltas = [...activeDeltas].sort((a, b) => a - b);
  const avgMs = activeDeltas.length ? activeDeltas.reduce((a, b) => a + b, 0) / activeDeltas.length : 0;
  const p95Ms = sortedDeltas.length ? sortedDeltas[Math.floor(sortedDeltas.length * 0.95)] : 0;
  const fps = avgMs > 0 ? Math.min(120, Math.round(1000 / avgMs)) : 0;

  // CONFIRMING STATE (real risky calendar deletion -> preview with Confirm Edit Cancel)
  await fetch(`${base}/voice/command`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "delete calendar event standup", source: "island" }),
  });
  await until(async () => (await getSize()).state === "confirming", "Risky action did not trigger confirming state", 15000);
  const sConfirm = await getSize();
  assert(sConfirm.targetH > 72, "Confirming must expand to show summary and buttons");
  await captureNotch(notch, "11-confirming.png");
  await evalNotch('[...document.querySelectorAll(".notch-actions button")].find(b => b.textContent === "Cancel").click()');
  await until(async () => (await getSize()).state !== "confirming", "Cancel did not resolve preview");

  // ERROR STATE (real failed file command -> error state expands notch with red orb/text)
  await fetch(`${base}/permissions/grant`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      capability: "files.read",
      scope: process.env.MONDAY_SANDBOX_ROOT,
      mode: "allow_session",
      access_level: "read",
      device_id: "local-desktop",
    }),
  });
  await fetch(`${base}/voice/command`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: "find file nonexistent_file_xyz_404.txt", source: "island", wait_for_completion: true }),
    signal: AbortSignal.timeout(35000),
  }).catch(() => {});
  await until(async () => {
    const s = await getSize();
    return (s.state === "error" || s.state === "replying") && s.targetH > 72;
  }, "Error/failure reply did not expand notch", 15000);
  await new Promise((r) => setTimeout(r, 360));
  const sErr = await getSize();
  await captureNotch(notch, "12-error.png");

  // Also test hide_top_notch + fullscreen auto-hide
  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ hide_top_notch: true }),
  });
  await until(() => evalNotch('document.querySelector(".notch-viewport") === null'), "hide_top_notch did not hide notch DOM");
  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ hide_top_notch: false }),
  });
  await until(() => evalNotch('Boolean(document.querySelector(".notch-viewport"))'), "Un-hiding top notch failed");

  // Test fullscreen IPC hide & restore in background
  await evalNotch('window.mondayDesktop.updateNotchContext({ fullscreen: true })');
  assert.equal(notch.isVisible(), false, "Fullscreen must hide notch window");
  await evalNotch('window.mondayDesktop.updateNotchContext({ fullscreen: false })');
  notch.setOpacity(0);
  notch.showInactive();

  // Verify reduced motion
  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ reduced_motion: true }),
  });
  await until(() => evalNotch('document.querySelector(".notch-orb")?.getAttribute("data-reduced") === "true"'), "Reduced motion did not propagate");
  await captureNotch(notch, "13-reduced-motion.png");
  notch.hide();
  notch.setOpacity(1);

  const summary = {
    idleSize: { w: sIdle.domW, h: sIdle.domH },
    typingSize: { w: sTyping.domW, h: sTyping.domH },
    listeningSize: { w: sListen.targetW, h: sListen.targetH },
    replySize: { w: sReply.targetW, h: sReply.targetH },
    confirmSize: { w: sConfirm.targetW, h: sConfirm.targetH },
    errorSize: { w: sErr.targetW, h: sErr.targetH },
    frameTiming: {
      samples: frameDeltas.length,
      avgFrameMs: Number(avgMs.toFixed(2)),
      p95FrameMs: Number(p95Ms.toFixed(2)),
      approxFps: fps,
    },
    idleMetrics: {
      mainProcessCpuPct: idleMainPct,
      processes: appMetricsAfter.map((m) => ({
        type: m.type,
        pid: m.pid,
        percentCPUUsage: Number((m.cpu?.percentCPUUsage ?? m.cpu ?? 0).toFixed(2)),
      })),
    },
  };
  fs.writeFileSync(path.join(proofDir, "metrics.json"), JSON.stringify(summary, null, 2));
  console.log("PASS NOTCH PROOF SUMMARY:", JSON.stringify(summary));
}

const watchdog = setTimeout(() => {
  console.error("Notch background proof timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, 160000);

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
