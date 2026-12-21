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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, onboarding_completed=1, top_notch_mode='hover', hide_top_notch=0, hide_top_capsule=0, shortcut_agent='LeftCtrl+LeftAlt', reduced_motion=0, spoken_replies_enabled=0, silent_execution=1 WHERE id='default'\")",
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
    await new Promise((r) => setTimeout(r, 40));
  }
  throw new Error(msg);
}

async function captureNotch(win, name) {
  win.webContents.invalidate();
  await win.webContents.executeJavaScript(
    "Promise.race([new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), new Promise(r => setTimeout(r, 50))])"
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
  notch.webContents.setBackgroundThrottling(false);
  const evalNotch = (code) => notch.webContents.executeJavaScript(code);

  await until(() => evalNotch('Boolean(document.querySelector(".notch-viewport"))'), "Notch did not render");

  const getSize = () =>
    evalNotch(`(() => {
      const vp = document.querySelector(".notch-viewport");
      const box = document.querySelector('[data-notch-box="true"]');
      const rect = box ? box.getBoundingClientRect() : { width: 0, height: 0 };
      const shellStyle = vp ? getComputedStyle(vp.querySelector(".notch-content") || vp) : null;
      return {
        state: vp ? vp.getAttribute("data-notch-state") : null,
        targetW: vp ? Number(vp.getAttribute("data-target-width")) : 0,
        targetH: vp ? Number(vp.getAttribute("data-target-height")) : 0,
        domW: Math.round(rect.width),
        domH: Math.round(rect.height),
        chips: [...document.querySelectorAll(".notch-key-chip")].map(e => e.textContent),
        statusText: document.querySelector(".notch-status-line")?.textContent || "",
        hasUnreadGlow: Boolean(document.querySelector(".notch-bump-glow")),
        pathD: document.querySelector(".notch-svg-path")?.getAttribute("d") || "",
        pointerEvents: shellStyle ? shellStyle.pointerEvents : "",
      };
    })()`);

  // Validate scale-only mode quickly if --test-scale was passed
  if (testScale) {
    const dpr = await evalNotch("window.devicePixelRatio");
    assert.equal(dpr, Number(testScale));
    const b = notch.getBounds();
    const monBounds = screen.getPrimaryDisplay().bounds;
    assert.equal(b.y, monBounds.y, "Notch must sit flush at top edge y=0");
    assert(Math.abs(b.width - 680) <= 2, `Expected canvas width ~680, got ${b.width}`);
    assert(Math.abs(b.height - 236) <= 2, `Expected canvas height ~236, got ${b.height}`);
    const sBumpScale = await until(async () => {
      const s = await getSize();
      return s.state === "bump" && s.domW === 120 && s.domH === 10 ? s : null;
    }, "Scale test did not settle to 120x10 bump");
    const pct = Math.round(Number(testScale) * 100);
    await captureNotch(notch, `dpi-${pct}.png`);
    console.log(JSON.stringify({ scalePct: pct, dpr, bumpSize: { w: sBumpScale.domW, h: sBumpScale.domH }, windowBounds: b }));
    return;
  }

  // 1. Fixed window invariants (y=0, centered, never resizes, never steals focus)
  const monBounds = screen.getPrimaryDisplay().bounds;
  const winBounds = notch.getBounds();
  assert.equal(winBounds.y, monBounds.y);
  assert.equal(winBounds.width, 680);
  assert.equal(winBounds.height, 236);
  assert.equal(notch.isFocusable(), false, "Resting notch must never steal focus");

  // 2. Resting state = 120x10 black bump with zero text/chips and click-through behavior
  const sBump = await until(async () => {
    const s = await getSize();
    return s.state === "bump" && s.domW === 120 && s.domH === 10 ? s : null;
  }, "Notch did not settle to 120x10 resting bump");
  assert.equal(sBump.targetW, 120);
  assert.equal(sBump.targetH, 10);
  assert.equal(sBump.chips.length, 0, "Resting bump must not show shortcut chips");
  assert.equal(sBump.statusText, "", "Resting bump must not show status text");
  assert(sBump.pathD.startsWith("M "), "Notch bump must be drawn via continuous SVG path");
  await captureNotch(notch, "bump.png");

  // Click attempt in bump mode stays non-interactive / click-through (does NOT open typing)
  notch.webContents.sendInputEvent({ type: "mouseMove", x: 340, y: 6 });
  notch.webContents.sendInputEvent({ type: "mouseDown", x: 340, y: 6, button: "left", clickCount: 1 });
  notch.webContents.sendInputEvent({ type: "mouseUp", x: 340, y: 6, button: "left", clickCount: 1 });
  notch.webContents.sendInputEvent({ type: "mouseMove", x: 10, y: 180 });
  await new Promise((r) => setTimeout(r, 80));
  assert.equal((await getSize()).state, "bump", "Click during bump must pass through cleanly");

  // 3. Settle briefly after pointer test, then measure 2.0s steady idle CPU of resting bump
  await new Promise((r) => setTimeout(r, 600));
  const cpuBefore = process.cpuUsage();
  await new Promise((r) => setTimeout(r, 2000));
  const appMetricsAfter = app.getAppMetrics();
  const cpuDelta = process.cpuUsage(cpuBefore);
  const idleMainPct = Number((((cpuDelta.user + cpuDelta.system) / 1000) / 2000 * 100).toFixed(2));
  const idleAppPctTotal = Number(
    appMetricsAfter.reduce((acc, m) => acc + Number(m.cpu?.percentCPUUsage ?? 0), 0).toFixed(2)
  );
  const idleRendererPct = Number(
    (appMetricsAfter.find((m) => m.type === "Tab")?.cpu?.percentCPUUsage ?? 0).toFixed(2)
  );

  // 4. Breathing unread glow on resting bump when notification is unread
  await fetch(`${base}/notifications/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source_app: "Calendar",
      sender: "Standup",
      title: "Standup Reminder",
      body_preview: "Daily standup starts in 5 minutes",
      priority: "low",
      suppress_speech: true,
    }),
  });
  await until(async () => (await getSize()).hasUnreadGlow === true, "Unread glow did not appear on resting bump");
  await new Promise((r) => setTimeout(r, 900));
  await captureNotch(notch, "unread.png");
  await fetch(`${base}/notifications/dismiss-all`, { method: "POST" });
  await until(async () => (await getSize()).hasUnreadGlow === false, "Unread glow did not clear after dismiss-all");

  // 5. Fast fly-by over top-center hot zone (< 250ms) MUST do nothing
  notch.webContents.sendInputEvent({ type: "mouseMove", x: 340, y: 2 });
  await new Promise((r) => setTimeout(r, 90));
  notch.webContents.sendInputEvent({ type: "mouseMove", x: 340, y: 180 });
  await new Promise((r) => setTimeout(r, 240));
  const afterFlyby = await getSize();
  assert.equal(afterFlyby.state, "bump", "Quick cursor fly-by over hot zone must NOT reveal notch");

  // Enable invisible DWM surface (opacity=0, showInactive) so Chromium fires real vsync frames without displaying over desktop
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

  // 6. Real pointer dwell (250ms) over 200x4 top-center -> spring morph 120x10 -> 440x72 (~280ms)
  notch.webContents.sendInputEvent({ type: "mouseMove", x: 340, y: 2 });
  await until(async () => (await getSize()).state === "idle", "250ms dwell over top-center hot zone did not reveal notch", 3000);
  await captureNotch(notch, "reveal_0ms.png");
  await new Promise((r) => setTimeout(r, 95));
  await captureNotch(notch, "reveal_100ms.png");
  await new Promise((r) => setTimeout(r, 100));
  await captureNotch(notch, "reveal_200ms.png");
  await new Promise((r) => setTimeout(r, 120));
  await captureNotch(notch, "reveal_300ms.png");

  const sRevealed = await until(async () => {
    const s = await getSize();
    return s.state === "idle" && Math.abs(s.domW - 440) <= 2 && Math.abs(s.domH - 72) <= 2 ? s : null;
  }, "Revealed notch did not reach 440x72", 3000);
  assert(sRevealed.chips.length >= 2, "Revealed notch should display shortcut hint chips");
  await captureNotch(notch, "revealed.png");

  // 7. Pointer leaves notch -> 600ms delay -> retracts smoothly to 120x10 bump
  notch.webContents.sendInputEvent({ type: "mouseMove", x: 20, y: 210 });
  notch.webContents.sendInputEvent({ type: "mouseLeave", x: 20, y: 210 });
  await new Promise((r) => setTimeout(r, 300));
  assert.equal((await getSize()).state, "idle", "Notch retracted too early before 600ms delay");
  await until(async () => (await getSize()).state === "bump", "Notch did not retract after 600ms leave delay", 3000);
  await new Promise((r) => setTimeout(r, 130));
  await captureNotch(notch, "retract.png");
  const sBackBump = await until(async () => {
    const s = await getSize();
    return s.state === "bump" && s.domW === 120 && s.domH === 10 ? s : null;
  }, "Notch did not settle back to 120x10 bump after retract", 3000);

  // 8. Active voice listening (440x72), typed thinking, reply expansion (>72h), and 1.5s post-session hold
  await fetch(`${base}/voice/state`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "listening" }),
  });
  const sListen = await until(async () => {
    const s = await getSize();
    return s.state === "listening" && Math.abs(s.domW - 440) <= 2 && Math.abs(s.domH - 72) <= 2 ? s : null;
  }, "Listening did not expand notch from bump to 440x72", 3000);
  await captureNotch(notch, "listening.png");

  await fetch(`${base}/voice/state`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "standby" }),
  });
  // Active session ending holds revealed for ~1.5s, then shrinks to bump
  await new Promise((r) => setTimeout(r, 400));
  assert.equal((await getSize()).state, "idle", "Post-session 1.5s hold should keep pill briefly revealed");
  await until(async () => (await getSize()).state === "bump", "Did not return to bump after 1.5s post-session hold", 4000);

  // Hotkey action opens typing cleanly from resting bump
  await evalNotch('window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "agent_tap" } }))');
  await until(async () => (await getSize()).state === "typing", "Hotkey failed to reveal typing from bump");
  await evalNotch(`(() => {
    const inp = document.querySelector(".notch-type-input");
    const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    desc.call(inp, "What is the time right now?");
    inp.dispatchEvent(new Event("input", { bubbles: true }));
    inp.closest("form").requestSubmit();
  })()`);
  await until(async () => (await getSize()).state === "replying", "Notch did not expand on reply", 35000);
  const sReply = await until(async () => {
    const s = await getSize();
    return s.state === "replying" && s.domH > 72 ? s : null;
  }, "Reply height did not expand beyond 72px", 3000);
  assert.deepEqual(notch.getBounds(), winBounds, "Outer Electron window must NEVER resize during spring morph");
  await new Promise((r) => setTimeout(r, 650));
  await captureNotch(notch, "reply.png");

  // Wait for 3s reply hold + 1.5s post-session hold -> back to 120x10 bump
  await until(async () => (await getSize()).state === "bump", "Reply did not settle back to resting bump", 9000);

  const frameDeltas = await evalNotch(`(() => { window.__notchSampling = false; return window.__notchFrameTimes; })()`);
  const activeDeltas = frameDeltas.filter((d) => d > 0 && d < 250);
  const sortedDeltas = [...activeDeltas].sort((a, b) => a - b);
  const avgMs = activeDeltas.length ? activeDeltas.reduce((a, b) => a + b, 0) / activeDeltas.length : 0;
  const p95Ms = sortedDeltas.length ? sortedDeltas[Math.floor(sortedDeltas.length * 0.95)] : 0;
  const fps = avgMs > 0 ? Math.min(120, Math.round(1000 / avgMs)) : 0;

  // 9. Test 3-state visibility setting: always / hidden / hover
  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ top_notch_mode: "always" }),
  });
  const sAlways = await until(async () => {
    const s = await getSize();
    return s.state === "idle" && Math.abs(s.domW - 440) <= 2 ? s : null;
  }, "top_notch_mode=always did not keep notch revealed");

  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ top_notch_mode: "hidden" }),
  });
  await until(() => evalNotch('document.querySelector(".notch-viewport") === null'), "top_notch_mode=hidden did not hide notch DOM");

  await fetch(`${base}/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ top_notch_mode: "hover" }),
  });
  await until(async () => (await getSize()).state === "bump", "top_notch_mode=hover did not restore resting bump");

  // Fullscreen auto-hide & restore
  await evalNotch('window.mondayDesktop.updateNotchContext({ fullscreen: true })');
  assert.equal(notch.isVisible(), false, "Fullscreen must hide notch window");
  await evalNotch('window.mondayDesktop.updateNotchContext({ fullscreen: false })');

  notch.hide();
  notch.setOpacity(1);

  const summary = {
    passed: true,
    restingBumpSize: { w: sBump.domW, h: sBump.domH },
    afterFlybyState: afterFlyby.state,
    revealedSize: { w: sRevealed.domW, h: sRevealed.domH },
    retractedBumpSize: { w: sBackBump.domW, h: sBackBump.domH },
    listeningSize: { w: sListen.domW, h: sListen.domH },
    replySize: { w: sReply.domW, h: sReply.domH },
    alwaysModeSize: { w: sAlways.domW, h: sAlways.domH },
    frameTiming: {
      samples: frameDeltas.length,
      avgFrameMs: Number(avgMs.toFixed(2)),
      p95FrameMs: Number(p95Ms.toFixed(2)),
      approxFps: fps,
    },
    idleBumpMetrics: {
      mainProcessCpuPct: idleMainPct,
      rendererCpuPct: idleRendererPct,
      appMetricsTotalCpuPct: idleAppPctTotal,
      targetUnderHalfPct: idleRendererPct < 0.5 && idleMainPct < 0.5,
      processes: appMetricsAfter.map((m) => ({
        type: m.type,
        pid: m.pid,
        percentCPUUsage: Number((m.cpu?.percentCPUUsage ?? 0).toFixed(2)),
      })),
    },
    proofFiles: [
      "bump.png",
      "unread.png",
      "reveal_0ms.png",
      "reveal_100ms.png",
      "reveal_200ms.png",
      "reveal_300ms.png",
      "revealed.png",
      "retract.png",
      "listening.png",
      "reply.png",
    ],
  };
  fs.writeFileSync(path.join(proofDir, "notch_proof_summary.json"), JSON.stringify(summary, null, 2));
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
