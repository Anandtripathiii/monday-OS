const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow, screen } = require("electron");

const root = process.env.MONDAY_DESKTOP_TEST_ROOT || path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const proofDir = process.env.MONDAY_LAYOUT_PROOF_DIR || path.join(repoRoot, "docs", "proof", "layout");
const profile = process.env.MONDAY_LAYOUT_TEST_PROFILE || path.join(repoRoot, "workspace", "layout-test-profile");

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || "18772";
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_layout_test.db");

try {
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
} catch {
  // Ignore locked logs from an interrupted previous run
}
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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, performance_mode='balanced', onboarding_completed=1, hide_top_notch=1, hide_top_capsule=1, reduced_motion=1, spoken_replies_enabled=0, silent_execution=1 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" }
);
if (prep.status !== 0) throw new Error("Failed to prepare temporary SQLite for layout test");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(fn, msg, ms = 25000) {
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

async function captureWindow(win, name) {
  win.webContents.invalidate();
  await win.webContents.executeJavaScript(
    "void document.body.offsetHeight; new Promise(res => setTimeout(() => Promise.race([new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), new Promise(r => setTimeout(r, 120))]).then(res), 220))"
  );
  const diag = await win.webContents.executeJavaScript(`(() => {
    const l = document.querySelector(".layout");
    const sb = document.querySelector(".sidebar");
    const m = document.querySelector(".main-area");
    return {
      innerW: window.innerWidth,
      motion: document.documentElement.getAttribute("data-motion"),
      gridCols: getComputedStyle(l).gridTemplateColumns,
      pinned: sb.getAttribute("data-pinned"),
      expanded: sb.getAttribute("data-expanded"),
      sbClip: getComputedStyle(sb).clipPath,
      sbPos: getComputedStyle(sb).position,
      mainLeft: Math.round(m.getBoundingClientRect().left),
    };
  })()`);
  console.log("[CAPTURE-DIAG]", name, JSON.stringify(diag));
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

const PAGES = [
  "home",
  "insights",
  "history",
  "dictation",
  "agent",
  "apps",
  "calendar",
  "tasks",
  "expenses",
  "notifications",
  "notes",
];

const WIDTHS = [900, 1100, 1400, 1920];
const SCALES = [1.0, 1.25, 1.5];

async function setSidebarState(win, target) {
  await win.webContents.executeJavaScript(`
    (() => {
      const sb = document.querySelector(".sidebar");
      const pinBtn = document.querySelector(".sidebar-collapse");
      if (!sb || !pinBtn) throw new Error("Sidebar controls missing");
      const isPinned = sb.getAttribute("data-pinned") === "true";
      const wantPinned = ${target === "pinned"};
      if (isPinned !== wantPinned) pinBtn.click();
      if (${target === "hover"}) {
        sb.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
        sb.dispatchEvent(new PointerEvent("pointerover", { bubbles: true }));
      } else {
        sb.dispatchEvent(new MouseEvent("mouseout", { bubbles: true, relatedTarget: document.body }));
        sb.dispatchEvent(new PointerEvent("pointerout", { bubbles: true, relatedTarget: document.body }));
      }
      return true;
    })()
  `);
  if (target === "hover") {
    win.webContents.sendInputEvent({ type: "mouseMove", x: 24, y: 200 });
    await until(
      () => win.webContents.executeJavaScript(`
        (() => {
          const sb = document.querySelector(".sidebar");
          const main = document.querySelector(".main-area");
          return sb?.getAttribute("data-expanded") === "true" && Math.round(main?.getBoundingClientRect().left || 0) <= 70;
        })()
      `),
      "Sidebar hover did not expand over 64px rail",
      1800
    );
  } else if (target === "collapsed") {
    win.webContents.sendInputEvent({ type: "mouseMove", x: 420, y: 200 });
    await until(
      () => win.webContents.executeJavaScript(`
        (() => {
          const sb = document.querySelector(".sidebar");
          const main = document.querySelector(".main-area");
          return sb?.getAttribute("data-expanded") === "false" && Math.round(main?.getBoundingClientRect().left || 0) <= 70;
        })()
      `),
      "Sidebar did not collapse to 64px rail",
      3500
    );
  } else {
    await until(
      () => win.webContents.executeJavaScript(`
        (() => {
          const sb = document.querySelector(".sidebar");
          const main = document.querySelector(".main-area");
          return sb?.getAttribute("data-pinned") === "true" && Math.round(main?.getBoundingClientRect().left || 0) >= 238;
        })()
      `),
      "Pinned sidebar did not push content to 240px",
      1200
    );
  }
}

async function navigateTab(win, tabId) {
  await win.webContents.executeJavaScript(`
    (() => {
      const map = {
        home: "Dashboard",
        insights: "Insights",
        history: "History",
        dictation: "Dictation",
        agent: "Agent",
        apps: "Apps",
        calendar: "Calendar",
        tasks: "Tasks",
        expenses: "Expenses",
        notifications: "Notifications",
        notes: "Notes & Files",
      };
      const label = map[${JSON.stringify(tabId)}];
      const btns = Array.from(document.querySelectorAll(".sidebar .nav-btn"));
      const btn = btns.find((b) => b.getAttribute("title") === label);
      if (!btn) throw new Error("Missing sidebar nav button for " + label);
      btn.click();
      return true;
    })()
  `);
  await until(
    () => win.webContents.executeJavaScript(`document.querySelector('[data-page="${tabId}"]') !== null`),
    `Page ${tabId} did not render`
  );
  await new Promise((r) => setTimeout(r, 80));
}

async function inspectCurrentLayout(win, page, width, scale, state) {
  return await win.webContents.executeJavaScript(`
    (() => {
      const docEl = document.documentElement;
      const overflowPx = Math.round(docEl.scrollWidth - window.innerWidth);
      const sb = document.querySelector(".sidebar");
      const main = document.querySelector(".main-area");
      const sbRect = sb.getBoundingClientRect();
      const mainRect = main.getBoundingClientRect();
      const pinned = sb.getAttribute("data-pinned") === "true";
      const expanded = sb.getAttribute("data-expanded") === "true";

      const header = document.querySelector("[data-page] .page-header-anim");
      const headerBg = header ? getComputedStyle(header).backgroundColor : "rgba(0, 0, 0, 0)";

      // Check every visible button & heading inside .content stays within .main-area bounds
      const clipped = [];
      const contentBtns = Array.from(document.querySelectorAll(".content button, .content .heading-title, .content .card"));
      for (const el of contentBtns) {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) continue;
        if (r.right > mainRect.right + 3) {
          clipped.push({ tag: el.tagName, cls: el.className, text: (el.textContent || "").slice(0, 40), right: Math.round(r.right), mainRight: Math.round(mainRect.right) });
        }
        if (r.left < mainRect.left - 3) {
          clipped.push({ tag: el.tagName, cls: el.className, text: (el.textContent || "").slice(0, 40), left: Math.round(r.left), mainLeft: Math.round(mainRect.left) });
        }
      }

      return {
        page: ${JSON.stringify(page)},
        width: ${width},
        scale: ${scale},
        state: ${JSON.stringify(state)},
        innerWidth: window.innerWidth,
        overflowPx,
        pinned,
        expanded,
        sbRight: Math.round(sbRect.right),
        mainLeft: Math.round(mainRect.left),
        mainRight: Math.round(mainRect.right),
        headerBg,
        clipped,
      };
    })()
  `);
}

async function run() {
  await until(async () => (await fetch(`${base}/health`)).ok, "Backend not ready");
  const mainWin = await until(getWorkspaceWindow, "Workspace window did not open");
  await until(
    () => mainWin.webContents.executeJavaScript("document.querySelector('.sidebar .nav-btn') !== null"),
    "Workspace React UI did not mount"
  );

  // 1. Check real OS BrowserWindow initial workArea bounds (>= 900x600 and inside workArea)
  const b0 = mainWin.getBounds();
  const wa = screen.getDisplayMatching(b0).workArea;
  assert.ok(b0.width >= Math.min(900, wa.width), `Expected width >= 900, got ${b0.width}`);
  assert.ok(b0.height >= Math.min(600, wa.height), `Expected height >= 600, got ${b0.height}`);
  assert.ok(b0.x >= wa.x && b0.y >= wa.y, `Window top/left clipped off screen: ${JSON.stringify(b0)} vs ${JSON.stringify(wa)}`);
  assert.ok(b0.x + b0.width <= wa.x + wa.width + 2, `Window right clipped: ${JSON.stringify(b0)} vs ${JSON.stringify(wa)}`);
  assert.ok(b0.y + b0.height <= wa.y + wa.height + 2, `Window bottom clipped below taskbar: ${JSON.stringify(b0)} vs ${JSON.stringify(wa)}`);

  // Test moving window below taskbar & verify reclamp + bounds persistence file
  mainWin.setBounds({ x: wa.x + 20, y: wa.y + wa.height - 100, width: 920, height: 620 }, false);
  await new Promise((r) => setTimeout(r, 350));
  const bClamped = mainWin.getBounds();
  assert.ok(bClamped.y + bClamped.height <= wa.y + wa.height + 2, `Reclamp failed below taskbar: ${JSON.stringify(bClamped)} vs ${JSON.stringify(wa)}`);
  const boundsPath = path.join(profile, "window-bounds.json");
  assert.ok(fs.existsSync(boundsPath), "window-bounds.json was not written");
  const boundsStore = JSON.parse(fs.readFileSync(boundsPath, "utf8"));
  assert.ok(boundsStore.lastMonitorKey && boundsStore.monitors[boundsStore.lastMonitorKey], "Per-monitor bounds missing");

  mainWin.webContents.setBackgroundThrottling(false);

  // 2. Test hover open/close transitions + window blur collapse (note hidden BrowserWindow uses backgroundThrottling)
  await setSidebarState(mainWin, "collapsed");
  mainWin.webContents.sendInputEvent({ type: "mouseMove", x: 24, y: 200 });
  await until(
    () => mainWin.webContents.executeJavaScript(`document.querySelector(".sidebar")?.getAttribute("data-expanded") === "true"`),
    "Sidebar did not expand on hover",
    1500
  );
  // Leaving should not instantly snap shut before 400ms (at 100ms it should still be true)
  mainWin.webContents.sendInputEvent({ type: "mouseMove", x: 450, y: 200 });
  await new Promise((r) => setTimeout(r, 100));
  const stillOpenEarly = await mainWin.webContents.executeJavaScript(`document.querySelector(".sidebar")?.getAttribute("data-expanded")`);
  assert.equal(stillOpenEarly, "true", "Sidebar closed too early on leave");
  await until(
    () => mainWin.webContents.executeJavaScript(`document.querySelector(".sidebar")?.getAttribute("data-expanded") === "false"`),
    "Sidebar remained stuck open after pointer leave",
    1800
  );
  // Window blur should collapse immediately
  mainWin.webContents.sendInputEvent({ type: "mouseMove", x: 24, y: 200 });
  await until(
    () => mainWin.webContents.executeJavaScript(`document.querySelector(".sidebar")?.getAttribute("data-expanded") === "true"`),
    "Sidebar did not reopen on hover",
    1500
  );
  await mainWin.webContents.executeJavaScript(`window.dispatchEvent(new Event("blur"))`);
  await until(
    () => mainWin.webContents.executeJavaScript(`document.querySelector(".sidebar")?.getAttribute("data-expanded") === "false"`),
    "Sidebar did not collapse on window blur",
    800
  );
  const hoverResult = { opened: true, collapsedOnLeave: true, collapsedOnBlur: true };

  // 3. Matrix verification across all pages x 4 widths x 3 sidebar states x 3 scales
  const failures = [];
  let checkedCount = 0;

  // Test all 11 pages across (collapsed, hover, pinned) at 900px and 1400px (scale 1.0), plus representative widths/scales across key pages
  for (const page of PAGES) {
    await navigateTab(mainWin, page);
    for (const width of WIDTHS) {
      // Check all 3 scales on key dense pages (home, apps, calendar, notifications, notes), and 1.0/1.25/1.5 across widths
      const scalesForThisCell =
        ["home", "apps", "calendar", "notifications", "notes"].includes(page) ? SCALES : [1.0];
      for (const scale of scalesForThisCell) {
        if (width <= wa.width) {
          mainWin.webContents.disableDeviceEmulation();
          mainWin.setBounds({ x: wa.x, y: wa.y, width, height: Math.min(780, wa.height) }, false);
          mainWin.webContents.setZoomFactor(scale);
        } else {
          mainWin.webContents.setZoomFactor(1);
          mainWin.webContents.enableDeviceEmulation({
            screenPosition: "desktop",
            screenSize: { width, height: 820 },
            viewSize: { width, height: 820 },
            deviceScaleFactor: scale,
            scale: 1,
          });
        }
        for (const state of ["collapsed", "hover", "pinned"]) {
          await setSidebarState(mainWin, state);
          const res = await inspectCurrentLayout(mainWin, page, width, scale, state);
          checkedCount += 1;

          if (res.overflowPx > 2) {
            failures.push(`Overflow ${res.overflowPx}px on ${page} (${width}@${scale} ${state})`);
          }
          if (state === "collapsed") {
            if (res.pinned || res.expanded) failures.push(`Collapsed state flag wrong on ${page}: ${JSON.stringify(res)}`);
            if (res.mainLeft < 60 || res.mainLeft > 70) failures.push(`Collapsed mainLeft=${res.mainLeft} on ${page}`);
          } else if (state === "hover") {
            if (res.pinned || !res.expanded) failures.push(`Hover state flag wrong on ${page}: ${JSON.stringify(res)}`);
            if (res.mainLeft < 60 || res.mainLeft > 70) failures.push(`Hover shifted mainLeft=${res.mainLeft} on ${page}`);
          } else if (state === "pinned") {
            if (!res.pinned || !res.expanded) failures.push(`Pinned state flag wrong on ${page}: ${JSON.stringify(res)}`);
            if (res.mainLeft < 238) failures.push(`Pinned overlap! sbRight=${res.sbRight} mainLeft=${res.mainLeft} on ${page}`);
          }
          if (res.headerBg !== "rgba(0, 0, 0, 0)" && res.headerBg !== "transparent") {
            failures.push(`Opaque dark header box (${res.headerBg}) on ${page} ${width} ${state}`);
          }
          if (res.clipped.length > 0) {
            failures.push(`Clipped elements on ${page} (${width}@${scale} ${state}): ${JSON.stringify(res.clipped)}`);
          }

          // Capture proof screenshots for key configurations (1.0 scale)
          if (scale === 1.0 && (
            (page === "notifications" && width === 900 && state === "pinned") ||
            (page === "notifications" && width === 1100 && state === "collapsed") ||
            (page === "calendar" && width === 900 && state === "pinned") ||
            (page === "calendar" && width === 1400 && state === "hover") ||
            (page === "apps" && width === 1100 && state === "collapsed") ||
            (page === "home" && width === 1920 && state === "pinned") ||
            (page === "notes" && width === 900 && state === "pinned")
          )) {
            await captureWindow(mainWin, `${page}_${state}_${width}`);
          }
        }
      }
    }
  }

  mainWin.webContents.disableDeviceEmulation();
  assert.equal(failures.length, 0, `Layout matrix failures (${failures.length}):\n${failures.slice(0, 12).join("\n")}`);

  const summary = {
    passed: true,
    checkedCount,
    pages: PAGES.length,
    widths: WIDTHS,
    scales: SCALES,
    initialBounds: b0,
    clampedBounds: bClamped,
    workArea: wa,
    hoverTiming: hoverResult,
    proofFiles: fs.readdirSync(proofDir).sort(),
  };
  fs.writeFileSync(path.join(proofDir, "layout_matrix_summary.json"), JSON.stringify(summary, null, 2));
  console.log("PASS LAYOUT MATRIX SUMMARY:", JSON.stringify(summary));
}

app.whenReady().then(async () => {
  let exitCode = 0;
  try {
    await run();
  } catch (err) {
    console.error("FAIL LAYOUT MATRIX:", err);
    exitCode = 1;
  } finally {
    app.exitCode = exitCode;
    app.quit();
  }
});
