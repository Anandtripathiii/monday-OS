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

const proofDir = path.join(repoRoot, "docs", "proof", "error3", "notch", `scale-${scalePct}`);
const profile = path.join(repoRoot, "workspace", `notch-b2-profile-${scalePct}`);
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18785";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_notch_b2.db");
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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, onboarding_completed=1, theme='dark', reduced_motion=0, spoken_replies_enabled=0, silent_execution=1 WHERE id='default'\")",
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
    await new Promise((r) => setTimeout(r, 40));
  }
  throw new Error(msg);
}

function pctile(sorted, p) {
  if (!sorted.length) return 0;
  const idx = Math.min(sorted.length - 1, Math.floor((p / 100) * sorted.length));
  return sorted[idx];
}

async function run() {
  await until(async () => (await fetch(`${base}/health`)).ok, "Backend did not start");
  const notchWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=island")),
    "Notch window missing",
  );
  notchWin.webContents.setBackgroundThrottling(false);
  // Enable invisible DWM surface (opacity=0, showInactive) so Chromium runs true VSync rAF silently in background
  notchWin.setOpacity(0);
  notchWin.showInactive();
  await until(
    () => notchWin.webContents.executeJavaScript('Boolean(document.querySelector(".notch-viewport"))'),
    "Notch DOM did not mount",
  );
  // Allow fonts, settings hydration, and initial mount animation to fully settle
  await notchWin.webContents.executeJavaScript('document.fonts.ready');
  await new Promise((r) => setTimeout(r, 1200));

  // Measure idle quietness: 0 frames produced while at rest over 500ms
  await notchWin.webContents.executeJavaScript(`(() => {
    window.__mondayMorphTelemetry = { notch: [] };
  })()`);
  await new Promise((r) => setTimeout(r, 500));
  const idleFrames = await notchWin.webContents.executeJavaScript('(window.__mondayMorphTelemetry?.notch || []).length');
  assert.equal(idleFrames, 0, `Expected 0 frames while idle, got ${idleFrames}`);

  // 16ms frame sequence for Reveal & Retract + width/height CSV curve (scale 100%)
  if (scalePct === 100) {
    const captureSequence = async (prefix, triggerJs, durationMs) => {
      const seqDir = path.join(proofDir, prefix);
      fs.mkdirSync(seqDir, { recursive: true });
      const samples = [];
      const t0 = Date.now();
      await notchWin.webContents.executeJavaScript(triggerJs);
      let step = 0;
      while (Date.now() - t0 < durationMs) {
        const elapsed = Date.now() - t0;
        const dims = await notchWin.webContents.executeJavaScript(`(() => {
          const d = document.querySelector(".notch-svg-path")?.getAttribute("d") || "";
          const m = d.match(/L\\s+([\\d.]+)\\s+([\\d.]+)/g);
          const xs = (d.match(/L\\s+([\\d.]+)\\s+([\\d.]+)/) || []);
          const allX = [...d.matchAll(/L\\s+([\\d.]+)\\s+([\\d.]+)/g)].map(r => [parseFloat(r[1]), parseFloat(r[2])]);
          let w = 0, h = 0;
          if (allX.length >= 2) {
            w = Math.abs(allX[1][0] - allX[0][0]) + 12; // approx outer wall span
            const ms = [...d.matchAll(/\\s([\\d.]+)(?=\\s+[CLMZ])/g)].map(r => parseFloat(r[1]));
            h = Math.max(...allX.map(a => a[1]), 0);
          }
          const vp = document.querySelector(".notch-viewport");
          return { state: vp?.getAttribute("data-notch-state"), pathD: d, tw: Number(vp?.getAttribute("data-target-width") || 0), th: Number(vp?.getAttribute("data-target-height") || 0), w, h };
        })()`);
        samples.push({ t_ms: elapsed, d: dims.pathD, state: dims.state });
        if (step % 2 === 0 || elapsed < 120) {
          const img = await notchWin.webContents.capturePage();
          fs.writeFileSync(path.join(seqDir, `${prefix}_${String(step).padStart(2, "0")}_${elapsed}ms.png`), img.toPNG());
        }
        step += 1;
        await new Promise((r) => setTimeout(r, 16));
      }
      return samples;
    };

    // Sample smooth SVG width & height progression via getBBox() in rAF for accurate curve plotting
    await notchWin.webContents.executeJavaScript(`(() => {
      window.__b2Curve = [];
      const tStart = performance.now();
      window.__b2Rec = true;
      const tick = () => {
        if (!window.__b2Rec) return;
        const pathEl = document.querySelector(".notch-svg-path");
        const box = pathEl ? pathEl.getBBox() : { width: 0, height: 0 };
        window.__b2Curve.push({
          t_ms: Math.round((performance.now() - tStart) * 10) / 10,
          w: Math.round(box.width * 100) / 100,
          h: Math.round(box.height * 100) / 100,
        });
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    })()`);

    await captureSequence("reveal", 'window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "test_reply", text: "Calendar is connected and synced with your Google account. Your next three events are ready to review whenever you want." } }))', 600);
    await new Promise((r) => setTimeout(r, 150));
    // Clear reply and retract all the way back through 1.5s hold + 140ms fade + 260ms retract to 120x10 bump
    await captureSequence("retract", 'window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "test_clear_reply" } })); window.dispatchEvent(new MouseEvent("mousemove", { clientX: 10, clientY: 200 })); document.dispatchEvent(new Event("mouseleave"))', 2100);

    const curve = await notchWin.webContents.executeJavaScript('(() => { window.__b2Rec = false; return window.__b2Curve; })()');
    const csvLines = ["t_ms,width,height", ...curve.map((r) => `${r.t_ms},${r.w},${r.h}`)];
    const csvPath = path.join(proofDir, "notch_curve.csv");
    fs.writeFileSync(csvPath, csvLines.join("\n"));
    spawnSync(py, [path.join(repoRoot, "scripts", "plot_morph_curve.py"), csvPath, path.join(proofDir, "notch_width_height_curve.png"), "Notch 3-Line Reply Reveal & Full Retract Smooth Curve"], { stdio: "inherit" });
  }

  // 200-Cycle Stress Test (40 pointer leave/re-enter mid-reveal + 40 second reply mid-shrink)
  await notchWin.webContents.executeJavaScript(`(async () => {
    window.__mondayMorphTelemetry = { notch: [] };
    const sleep = (ms) => new Promise(r => setTimeout(r, ms));
    const hoverIn = () => window.dispatchEvent(new MouseEvent("mousemove", { clientX: 340, clientY: 2 }));
    const hoverOut = () => { window.dispatchEvent(new MouseEvent("mousemove", { clientX: 10, clientY: 200 })); document.dispatchEvent(new Event("mouseleave")); };
    const fireReply = (text) => window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "test_reply", text } }));
    const clearReply = () => window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "test_clear_reply" } }));

    for (let c = 0; c < 200; c++) {
      if (c < 40) {
        // 40 cycles: interrupt mid-reveal (hover dwell 180ms + ~70ms into reveal -> leave -> re-enter)
        hoverIn();
        await sleep(250);
        hoverOut();
        await sleep(20);
        hoverIn();
        await sleep(70);
        hoverOut();
      } else if (c < 80) {
        // 40 cycles: 3-line reply -> shrink -> second reply arrives MID-SHRINK!
        fireReply("Opened Brave and navigated straight to your active Google Docs workspace. Your document is ready and listening continues seamlessly.");
        await sleep(95);
        clearReply();
        hoverOut();
        await sleep(185); // 140ms content fade-out finished -> ~45ms into active shrink rAF!
        fireReply("Second reply arrived mid-shrink: switched to Google Calendar and verified your upcoming schedule.");
        await sleep(85);
        clearReply();
      } else {
        // Remaining 120 cycles: full grow + shrink cycle exercising real rAF frames
        fireReply("Cycle " + c + ": checked battery, memory, active workspace tasks, and Google Calendar status cleanly.");
        await sleep(85);
        clearReply();
        await sleep(190);
      }
    }
    await sleep(600);
    window.__b2StressDone = true;
  })()`);

  await until(() => notchWin.webContents.executeJavaScript("window.__b2StressDone === true"), "200-cycle stress test timed out", 140000);
  const frameDeltas = await notchWin.webContents.executeJavaScript("(window.__mondayMorphTelemetry?.notch || []).filter(x => x > 0 && x < 500)");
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
    interruptedRevealCycles: 40,
    interruptedShrinkCycles: 40,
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
  console.log(`NOTCH STRESS [${scalePct}%]: frames=${sorted.length} avg=${avgMs}ms p95=${p95Ms}ms p99=${p99Ms}ms >16.7ms=${over16} >8.3ms=${over8}`);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}

const watchdog = setTimeout(() => {
  console.error("Notch stress test timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, 180000);

app.whenReady().then(run).then(
  () => { clearTimeout(watchdog); app.quit(); },
  (err) => { clearTimeout(watchdog); console.error(err); app.once("will-quit", () => app.exit(1)); app.quit(); },
);
