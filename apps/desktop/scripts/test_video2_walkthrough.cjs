const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { app, BrowserWindow } = require("electron");

const root = process.env.MONDAY_DESKTOP_TEST_ROOT || path.resolve(__dirname, "..");
const repoRoot = path.resolve(root, "../..");
const phaseArg = process.argv.find((a) => a.startsWith("--phase="));
const phase = phaseArg ? phaseArg.split("=")[1] : "after";
const scaleArg = process.argv.find((a) => a.startsWith("--scale="));
const scale = scaleArg ? scaleArg.split("=")[1] : "1";
const scalePct = Math.round(Number(scale) * 100);
if (scale && scale !== "1") {
  app.commandLine.appendSwitch("force-device-scale-factor", scale);
}

const proofDir = path.join(repoRoot, "docs", "proof", "errors2", phase, `scale-${scalePct}`);
const profile = path.join(repoRoot, "workspace", `video2-profile-${phase}-${scalePct}`);
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
fs.mkdirSync(proofDir, { recursive: true });

process.env.MONDAY_HEADLESS_TEST = "1";
process.env.MONDAY_DISABLE_BROWSER_OPEN = "1";
process.env.MONDAY_PORT = process.env.MONDAY_PORT || (phase === "before" ? "18781" : "18782");
process.env.MONDAY_SANDBOX_ROOT = path.join(profile, "ws");
process.env.MONDAY_DB_PATH = path.join(profile, "monday_video2.db");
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
      "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, onboarding_completed=1, theme='dark', performance_mode='balanced', reduced_motion=0, spoken_replies_enabled=0, silent_execution=1 WHERE id='default'\")",
    ].join("\n"),
  ],
  { cwd: backendDir, env: { ...process.env, PYTHONPATH: backendDir }, stdio: "inherit" }
);
if (prep.status !== 0) throw new Error("Failed to prepare SQLite for walkthrough test");

require(path.join(root, "electron", "main.cjs"));
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

const checks = [];
function recordCheck(name, ok, detail = "") {
  checks.push({ name, ok: Boolean(ok), detail: String(detail || "") });
  if (!ok && phase === "after") {
    throw new Error(`CHECK FAILED [${name}]: ${detail}`);
  }
}

async function until(fn, msg, ms = 18000) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    try {
      const r = await fn();
      if (r) return r;
    } catch {
      // retry
    }
    await new Promise((r) => setTimeout(r, 60));
  }
  throw new Error(msg);
}

async function snap(win, name) {
  win.webContents.invalidate();
  await win.webContents.executeJavaScript(
    "Promise.race([new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), new Promise(r => setTimeout(r, 60))])"
  );
  const img = await win.webContents.capturePage();
  assert(!img.isEmpty(), `Empty screenshot for ${name}`);
  fs.writeFileSync(path.join(proofDir, name), img.toPNG());
}

async function checkLayoutNoOverlap(win, stepLabel) {
  const info = await win.webContents.executeJavaScript(`(() => {
    const sb = document.querySelector(".sidebar");
    const main = document.querySelector(".main-area");
    const content = document.querySelector(".content");
    const h1 = document.querySelector(".content .heading-title, .content h1");
    const hamburger = document.querySelector(".rail-toggle, .sidebar-collapse");
    const sbR = sb ? sb.getBoundingClientRect() : null;
    const mainR = main ? main.getBoundingClientRect() : null;
    const h1R = h1 ? h1.getBoundingClientRect() : null;
    const hamR = hamburger ? hamburger.getBoundingClientRect() : null;
    const cards = [...document.querySelectorAll(".content .card")].map(c => c.getBoundingClientRect());
    const minCardLeft = cards.length ? Math.min(...cards.map(c => c.left)) : (h1R ? h1R.left : 999);
    const expanded = sb ? sb.getAttribute("data-expanded") === "true" : false;
    const pinned = sb ? sb.getAttribute("data-pinned") === "true" : false;
    const titleClippedBySidebar = Boolean(sbR && h1R && h1R.left < sbR.right - 2);
    const cardClippedBySidebar = Boolean(sbR && minCardLeft < sbR.right - 2);
    const hamOverTitle = Boolean(hamR && h1R && hamR.width > 0 && !(hamR.right <= h1R.left || hamR.left >= h1R.right || hamR.bottom <= h1R.top || hamR.top >= h1R.bottom));
    return {
      sbRight: sbR ? Math.round(sbR.right) : 0,
      mainLeft: mainR ? Math.round(mainR.left) : 0,
      h1Left: h1R ? Math.round(h1R.left) : 0,
      minCardLeft: Math.round(minCardLeft),
      expanded,
      pinned,
      titleClippedBySidebar,
      cardClippedBySidebar,
      hamOverTitle,
      horizOverflow: content ? content.scrollWidth - content.clientWidth : 0,
    };
  })()`);
  recordCheck(
    `${stepLabel}:no-sidebar-overlap`,
    !info.titleClippedBySidebar && !info.cardClippedBySidebar && !info.hamOverTitle && info.horizOverflow <= 2,
    JSON.stringify(info)
  );
  return info;
}

async function evalStep(win, label, code) {
  try {
    return await win.webContents.executeJavaScript(code);
  } catch (err) {
    console.error(`RENDERER EVAL FAILED AT [${label}]:`, err?.message || err);
    throw err;
  }
}

async function navTo(win, tabLabel) {
  await evalStep(win, `navTo:${tabLabel}`, `(() => {
    const btn = [...document.querySelectorAll(".sidebar .nav-btn")].find(b => b.getAttribute("title") === ${JSON.stringify(tabLabel)} || b.textContent.trim().startsWith(${JSON.stringify(tabLabel)}));
    if (!btn) throw new Error("Nav button not found: " + ${JSON.stringify(tabLabel)});
    btn.click();
  })()`);
  await new Promise((r) => setTimeout(r, 260));
}

async function run() {
  const health = await until(async () => (await fetch(`${base}/health`)).ok, "Backend did not start");
  assert(health);

  const mainWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=workspace")),
    "Main window not created"
  );
  const notchWin = await until(
    () => BrowserWindow.getAllWindows().find((w) => w.webContents.getURL().includes("mode=island")),
    "Notch window not created"
  );
  mainWin.webContents.setBackgroundThrottling(false);
  notchWin.webContents.setBackgroundThrottling(false);

  // Force rail collapsed mode cleanly at start
  await mainWin.webContents.executeJavaScript(`(() => {
    localStorage.setItem("monday.sidebar.pinned", "false");
  })()`);
  mainWin.reload();
  await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector(".sidebar") && document.querySelector(".heading-title"))'), "Dashboard did not render");
  await new Promise((r) => setTimeout(r, 250));

  // 1. Dashboard: overlap, hover-retract, and clutter check
  await checkLayoutNoOverlap(mainWin, "01-dashboard");
  const dashText = await mainWin.webContents.executeJavaScript('document.body.innerText');
  recordCheck(
    "01-dashboard:clean-controls-wording",
    !/\bClean-up\b/.test(dashText) && !/\bVoices\b/.test(dashText) && !/\bSetup Guide\b/.test(dashText) && !dashText.includes("Ready — say"),
    "Found old clutter/unclear labels on Dashboard"
  );
  // Test hover over rail -> expand, then move far right -> collapse promptly
  mainWin.webContents.sendInputEvent({ type: "mouseMove", x: 24, y: 120 });
  await new Promise((r) => setTimeout(r, 250));
  mainWin.webContents.sendInputEvent({ type: "mouseMove", x: 600, y: 20 });
  let afterLeave = { expanded: "true", width: 240 };
  try {
    afterLeave = await until(async () => {
      const s = await mainWin.webContents.executeJavaScript(`(() => {
        const sb = document.querySelector(".sidebar");
        return { expanded: sb.getAttribute("data-expanded"), width: Math.round(sb.getBoundingClientRect().width) };
      })()`);
      return s.expanded === "false" && s.width <= 70 ? s : null;
    }, "Sidebar did not collapse", 1400);
  } catch {
    afterLeave = await mainWin.webContents.executeJavaScript(`(() => {
      const sb = document.querySelector(".sidebar");
      return { expanded: sb.getAttribute("data-expanded"), width: Math.round(sb.getBoundingClientRect().width) };
    })()`);
  }
  recordCheck("01-dashboard:sidebar-collapses-away", afterLeave.expanded === "false" && afterLeave.width <= 70, JSON.stringify(afterLeave));
  await snap(mainWin, "01-dashboard.png");

  // 2. Dictation
  await navTo(mainWin, "Dictation");
  await checkLayoutNoOverlap(mainWin, "02-dictation");
  await snap(mainWin, "02-dictation.png");

  // 3. Apps
  await navTo(mainWin, "Apps");
  await until(() => mainWin.webContents.executeJavaScript('document.querySelectorAll(".app-store-row").length >= 15 && !document.body.innerText.includes("Loading apps...")'), "Apps rows did not load");
  await new Promise((r) => setTimeout(r, 220));
  await checkLayoutNoOverlap(mainWin, "03-apps");
  const appsAudit = await mainWin.webContents.executeJavaScript(`(() => {
    const rows = [...document.querySelectorAll(".app-store-row")].map(r => ({
      id: r.getAttribute("data-app-id"),
      name: r.querySelector("strong")?.textContent || "",
      desc: r.querySelector(".app-store-description")?.textContent || "",
      status: r.querySelector("small")?.textContent || "",
      hasImg: Boolean(r.querySelector(".app-store-mark img")),
      buttons: [...r.querySelectorAll("button")].map(b => b.getBoundingClientRect().right <= r.getBoundingClientRect().right + 2),
      btnCount: r.querySelectorAll("button").length,
    }));
    const badText = rows.filter(r =>
      /Mobile voice shortcut companion|Hands-free code prompt generation|Track assignments and upcoming deadlines|Alternate model backend connector|Ambient note capture integration|Canvas LMS/i.test(r.name + " " + r.desc)
    );
    const letterTiles = rows.filter(r => !r.hasImg).map(r => r.id);
    const clippedBtns = rows.filter(r => r.buttons.some(ok => !ok)).map(r => r.id);
    return { total: rows.length, badText, letterTiles, clippedBtns, grokName: rows.find(r => r.id === "grok")?.name, canvasName: rows.find(r => r.id === "canvas")?.name };
  })()`);
  recordCheck(
    "03-apps:factual-descriptions-and-names",
    appsAudit.badText.length === 0 && appsAudit.grokName === "Grok Bot" && appsAudit.canvasName === "Canvas",
    JSON.stringify(appsAudit)
  );
  recordCheck("03-apps:real-logos-and-no-clipped-buttons", appsAudit.letterTiles.length <= 2 && appsAudit.clippedBtns.length === 0, JSON.stringify({ letterTiles: appsAudit.letterTiles, clippedBtns: appsAudit.clippedBtns }));
  await snap(mainWin, "03-apps.png");

  const closeDialog = async (stepName) => {
    await evalStep(mainWin, `closeDialog:${stepName}`, `(() => {
      const btns = [...document.querySelectorAll(".workspace-dialog button")];
      const closeBtn = btns.find(b => /^(Done|Close|Cancel)$/i.test((b.textContent || "").trim()))
        || document.querySelector(".workspace-dialog .close");
      if (!closeBtn) throw new Error("No dialog close button found in ${stepName}");
      closeBtn.click();
    })()`);
    await until(() => mainWin.webContents.executeJavaScript('!document.querySelector(".workspace-dialog")'), `Dialog did not close at ${stepName}`);
    await new Promise((r) => setTimeout(r, 150));
  };

  // 4. Open "Claude Code" setup -> wait for detail load -> close
  await evalStep(mainWin, "04-open-claude", `(() => {
    const row = document.querySelector('[data-app-id="claude_code"]');
    row.querySelector("button").click();
  })()`);
  await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector(".workspace-dialog")) && !document.querySelector(".workspace-dialog").innerText.includes("Checking...") && !document.querySelector(".workspace-dialog").innerText.includes("Loading status")'), "Claude Code dialog did not finish loading");
  const claudeDlg = await evalStep(mainWin, "04-read-claude", `(() => {
    const d = document.querySelector(".workspace-dialog");
    const txt = d ? d.innerText : "";
    const btns = [...d.querySelectorAll("button")].map(b => b.textContent.trim());
    return { hasJargon: /(adapter|saved entry|MCP)/i.test(txt), btns, txt: txt.slice(0, 300) };
  })()`);
  recordCheck(
    "04-claude-setup:plain-controls",
    !claudeDlg.hasJargon &&
      claudeDlg.btns.some((b) => /Check install/i.test(b)) &&
      claudeDlg.btns.some((b) => /Check sign-in/i.test(b)) &&
      claudeDlg.btns.some((b) => /Run a test task|Run test/i.test(b)) &&
      claudeDlg.btns.some((b) => /Log in/i.test(b)),
    JSON.stringify(claudeDlg)
  );
  await snap(mainWin, "04-claude-setup.png");
  await closeDialog("04-claude-setup");

  // 5. Open "Google Calendar" setup -> wait for detail load -> close
  await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector(\'[data-app-id="calendar"], [data-app-id="google_calendar"]\'))'), "Apps list did not reload after closing Claude Code setup");
  await evalStep(mainWin, "05-open-gcal", `(() => {
    const row = document.querySelector('[data-app-id="calendar"], [data-app-id="google_calendar"]');
    if (!row) throw new Error("Google Calendar row not found");
    const more = row.querySelector(".app-store-menu-trigger");
    if (!more) throw new Error("More menu button not found");
    more.click();
  })()`);
  await new Promise((r) => setTimeout(r, 80));
  await evalStep(mainWin, "05-open-gcal-setup", `(() => {
    const item = [...document.querySelectorAll(".app-store-menu button")].find(b => /View log & setup/i.test(b.textContent || ""));
    if (!item) throw new Error("View log & setup menu item not found");
    item.click();
  })()`);
  await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector(".workspace-dialog")) && !document.querySelector(".workspace-dialog").innerText.includes("Checking...") && !document.querySelector(".workspace-dialog").innerText.includes("Loading status")'), "Google Calendar dialog did not finish loading");
  const gcalDlg = await evalStep(mainWin, "05-read-gcal", `(() => {
    const d = document.querySelector(".workspace-dialog");
    const txt = d ? d.innerText : "";
    return { hasJargon: /(adapter|saved entry|MCP)/i.test(txt), txt: txt.slice(0, 300) };
  })()`);
  recordCheck("05-gcal-setup:no-jargon", !gcalDlg.hasJargon, JSON.stringify(gcalDlg));
  await snap(mainWin, "05-gcal-setup.png");
  await closeDialog("05-gcal-setup");

  // 6. Calendar
  await navTo(mainWin, "Calendar");
  await checkLayoutNoOverlap(mainWin, "06-calendar");
  const calInfo = await mainWin.webContents.executeJavaScript(`(() => {
    const txt = document.body.innerText;
    return { hasEnvError: txt.includes("MONDAY_GOOGLE_DESKTOP_CLIENT_ID"), hasAllowBtn: txt.includes("Allow Calendar access") || txt.includes("connected as") };
  })()`);
  recordCheck("06-calendar:no-env-error", !calInfo.hasEnvError && calInfo.hasAllowBtn, JSON.stringify(calInfo));
  // Test Calendar event create, move/reschedule, confirm-delete ("MONDAY test")
  const calRoundtrip = await mainWin.webContents.executeJavaScript(`(async () => {
    const now = new Date();
    const start = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 14, 0, 0).toISOString();
    const moved = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 16, 0, 0).toISOString();
    const created = await fetch("${base}/calendar/events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "MONDAY test", start_at: start, source: "local" }),
    }).then(r => r.json());
    const evId = created.id || created.event?.id;
    const upd = await fetch("${base}/calendar/events/" + encodeURIComponent(evId), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ start_at: moved }),
    }).then(r => r.json());
    const listed = await fetch("${base}/calendar/events?upcoming=false").then(r => r.json());
    const found = (listed.events || []).find(x => x.id === evId);
    const del = await fetch("${base}/calendar/events/" + encodeURIComponent(evId), { method: "DELETE" }).then(r => r.json());
    return { ok: Boolean(evId && found && found.title === "MONDAY test" && upd && del), evId, title: found?.title };
  })()`);
  recordCheck("06-calendar:create-move-delete", calRoundtrip.ok, JSON.stringify(calRoundtrip));
  await snap(mainWin, "06-calendar.png");

  // 7. Tasks
  await navTo(mainWin, "Tasks");
  await checkLayoutNoOverlap(mainWin, "07-tasks");
  await snap(mainWin, "07-tasks.png");

  // 8. Notch typing -> two-part command: "go to dashboard and open cse end sem course for 5 sem"
  await notchWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "agent_tap" } }))');
  await until(() => notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.getAttribute("data-notch-state") === "typing"'), "Notch did not enter typing");
  const typingStyle = await notchWin.webContents.executeJavaScript(`(() => {
    const inp = document.querySelector(".notch-type-input");
    const box = document.querySelector('[data-notch-box="true"]').getBoundingClientRect();
    const cs = getComputedStyle(inp);
    return {
      borderWidth: cs.borderTopWidth,
      outlineStyle: cs.outlineStyle,
      bg: cs.backgroundColor,
      fontSize: cs.fontSize,
      spellcheck: inp.getAttribute("spellcheck"),
      autocomplete: inp.getAttribute("autocomplete"),
      boxW: Math.round(box.width),
      boxH: Math.round(box.height),
    };
  })()`);
  recordCheck(
    "08-notch-typing:styled-borderless-input",
    typingStyle.borderWidth === "0px" &&
      typingStyle.fontSize === "16px" &&
      typingStyle.spellcheck === "false" &&
      typingStyle.autocomplete === "off" &&
      typingStyle.boxW === 440 &&
      typingStyle.boxH === 72,
    JSON.stringify(typingStyle)
  );
  await snap(notchWin, "08-notch-typing.png");

  await notchWin.webContents.executeJavaScript(`(() => {
    const inp = document.querySelector(".notch-type-input");
    const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    desc.call(inp, "go to dashboard and open cse end sem course for 5 sem");
    inp.dispatchEvent(new Event("input", { bubbles: true }));
    inp.closest("form").requestSubmit();
  })()`);
  await new Promise((r) => setTimeout(r, 900));
  const twoPartState = await Promise.all([
    mainWin.webContents.executeJavaScript('document.querySelector("[data-page]")?.getAttribute("data-page")'),
    notchWin.webContents.executeJavaScript(`(() => {
      const vp = document.querySelector(".notch-viewport");
      const btns = [...document.querySelectorAll(".notch-actions button")].map(b => b.textContent.trim());
      return { state: vp?.getAttribute("data-notch-state"), txt: vp?.innerText || "", btns };
    })()`),
  ]);
  const [activePage, notchTwoPart] = twoPartState;
  recordCheck(
    "09-notch-twopart:navigates-and-concise-choice",
    activePage === "home" && !notchTwoPart.txt.includes("searched all") && !notchTwoPart.txt.includes("Option 1"),
    JSON.stringify({ activePage, notchTwoPart })
  );
  await snap(notchWin, "09-notch-twopart.png");
  await notchWin.webContents.executeJavaScript('[...document.querySelectorAll(".notch-actions button")].find(b => /Search web|Confirm/i.test(b.textContent))?.click()');
  await new Promise((r) => setTimeout(r, 400));

  // 10. YouTube play song command
  await notchWin.webContents.executeJavaScript('window.dispatchEvent(new CustomEvent("monday:notch-hotkey", { detail: { action: "agent_tap" } }))');
  await until(() => notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.getAttribute("data-notch-state") === "typing"'), "Notch did not reopen typing");
  await notchWin.webContents.executeJavaScript(`(() => {
    const inp = document.querySelector(".notch-type-input");
    const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
    desc.call(inp, "open youtube and play the mann ki lagan song for me");
    inp.dispatchEvent(new Event("input", { bubbles: true }));
    inp.closest("form").requestSubmit();
  })()`);
  let ytReply = "";
  try {
    ytReply = await until(async () => {
      const t = await notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.innerText || ""');
      return /Playing .*Mann Ki Lagan/i.test(t) ? t : null;
    }, "YouTube notch reply did not appear", 10000);
  } catch {
    ytReply = await notchWin.webContents.executeJavaScript('document.querySelector(".notch-viewport")?.innerText || ""');
  }
  recordCheck(
    "10-notch-youtube:plays-clean-query",
    /Playing .*Mann Ki Lagan.*on YouTube/i.test(ytReply) && !/the mann ki lagan song for me/i.test(ytReply),
    ytReply
  );
  await snap(notchWin, "10-notch-youtube.png");

  // 11. Settings > Appearance
  await mainWin.webContents.executeJavaScript(`(() => {
    document.querySelector(".profile-trigger").click();
  })()`);
  await new Promise((r) => setTimeout(r, 150));
  await mainWin.webContents.executeJavaScript(`(() => {
    const b = [...document.querySelectorAll(".profile-actions button")].find(el => el.textContent.includes("Settings"));
    b.click();
  })()`);
  await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector(".workspace-dialog"))'), "Settings dialog did not open");
  await mainWin.webContents.executeJavaScript(`(() => {
    const b = [...document.querySelectorAll(".settings-nav button")].find(el => el.textContent.includes("Appearance"));
    b.click();
  })()`);
  await new Promise((r) => setTimeout(r, 250));
  const appSett = await mainWin.webContents.executeJavaScript(`(() => {
    const txt = document.querySelector(".workspace-dialog")?.innerText || "";
    const cs = getComputedStyle(document.documentElement);
    return {
      hasLeftHandle: txt.includes("Left Side Handle Surface"),
      bgWindow: cs.getPropertyValue("--bg-window").trim().toUpperCase(),
      accent: cs.getPropertyValue("--accent").trim().toUpperCase(),
    };
  })()`);
  recordCheck(
    "11-settings-appearance:no-leftover-handle-and-coral-tokens",
    !appSett.hasLeftHandle && (phase === "before" || (appSett.bgWindow === "#0B0909" && appSett.accent === "#FF5A4F")),
    JSON.stringify(appSett)
  );
  await snap(mainWin, "11-settings-appearance.png");
  await mainWin.webContents.executeJavaScript(`(() => {
    const closeBtn = [...document.querySelectorAll(".workspace-dialog button")].find(b => /^(Done|Close|Cancel)$/i.test(b.textContent.trim()))
      || document.querySelector(".workspace-dialog button[aria-label='Close']");
    if (closeBtn) closeBtn.click();
  })()`);
  await new Promise((r) => setTimeout(r, 250));

  // 12. History
  await navTo(mainWin, "History");
  await checkLayoutNoOverlap(mainWin, "12-history");
  await snap(mainWin, "12-history.png");

  // 13. Theme modes (Dark / Light / Auto) & /#/design Storybook (at 100% scale)
  if (phase === "after" && scalePct === 100) {
    const themeDir = path.join(repoRoot, "docs", "proof", "theme");
    fs.mkdirSync(themeDir, { recursive: true });
    const snapTheme = async (fname) => {
      mainWin.webContents.invalidate();
      await mainWin.webContents.executeJavaScript("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))");
      const im = await mainWin.webContents.capturePage();
      fs.writeFileSync(path.join(themeDir, fname), im.toPNG());
    };

    // Navigate to Home for clean theme captures
    await mainWin.webContents.executeJavaScript('window.location.hash = "#/home"');
    await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector("[data-page=\'home\'] .home-hero"))'), "Home page did not render");
    await new Promise((r) => setTimeout(r, 350));
    const darkState = await mainWin.webContents.executeJavaScript(`(() => {
      const cs = getComputedStyle(document.documentElement);
      return { theme: document.documentElement.getAttribute("data-theme"), bg: cs.getPropertyValue("--bg-window").trim().toUpperCase(), accent: cs.getPropertyValue("--accent").trim().toUpperCase() };
    })()`);
    recordCheck("13-theme:dark-tokens", darkState.theme === "dark" && darkState.bg === "#0B0909" && darkState.accent === "#FF5A4F", JSON.stringify(darkState));
    await snapTheme("dark.png");

    // Switch to Light via API & verify tokens + stability
    await mainWin.webContents.executeJavaScript(`(async () => {
      await fetch("${base}/settings", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ theme: "light" }) });
    })()`);
    mainWin.reload();
    await until(() => mainWin.webContents.executeJavaScript('document.documentElement.getAttribute("data-theme") === "light"'), "Light theme did not apply");
    await new Promise((r) => setTimeout(r, 300));
    const lightState = await mainWin.webContents.executeJavaScript(`(() => {
      const cs = getComputedStyle(document.documentElement);
      return { theme: document.documentElement.getAttribute("data-theme"), bg: cs.getPropertyValue("--bg-window").trim().toUpperCase(), accent: cs.getPropertyValue("--accent").trim().toUpperCase() };
    })()`);
    recordCheck("13-theme:light-tokens", lightState.theme === "light" && lightState.bg === "#FBF7F6" && lightState.accent === "#D23B32", JSON.stringify(lightState));
    await snapTheme("light.png");

    // Auto mode capture & stability back to dark
    await mainWin.webContents.executeJavaScript(`(async () => {
      await fetch("${base}/settings", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ theme: "auto" }) });
    })()`);
    mainWin.reload();
    await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector(".sidebar"))'), "Auto theme reload failed");
    await new Promise((r) => setTimeout(r, 300));
    const autoState = await mainWin.webContents.executeJavaScript(`(() => {
      const cs = getComputedStyle(document.documentElement);
      return { theme: document.documentElement.getAttribute("data-theme"), bg: cs.getPropertyValue("--bg-window").trim().toUpperCase(), accent: cs.getPropertyValue("--accent").trim().toUpperCase() };
    })()`);
    const autoOk = (autoState.theme === "dark" && autoState.bg === "#0B0909" && autoState.accent === "#FF5A4F")
      || (autoState.theme === "light" && autoState.bg === "#FBF7F6" && autoState.accent === "#D23B32");
    recordCheck("13-theme:auto-tokens-stable", autoOk, JSON.stringify(autoState));
    await snapTheme("auto.png");

    // /#/design Storybook in Dark and Light
    await mainWin.webContents.executeJavaScript(`(async () => {
      await fetch("${base}/settings", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ theme: "dark" }) });
      window.location.hash = "#/design";
    })()`);
    mainWin.reload();
    await until(() => mainWin.webContents.executeJavaScript('Boolean(document.querySelector("[data-design-storybook=\'true\']")) && document.documentElement.getAttribute("data-theme") === "dark"'), "Storybook #/design did not render in dark");
    await new Promise((r) => setTimeout(r, 350));
    const designCheck = await mainWin.webContents.executeJavaScript(`(() => {
      const rows = [...document.querySelectorAll("[data-variant-row]")].map(r => r.getAttribute("data-variant-row"));
      const btns = [...document.querySelectorAll(".ui-btn")].map(b => ({ h: Math.round(b.getBoundingClientRect().height), clipped: b.scrollWidth > b.clientWidth + 2 }));
      return { rows, btnCount: btns.length, anyClipped: btns.some(b => b.clipped), minH: Math.min(...btns.map(b => b.h)) };
    })()`);
    recordCheck("13-theme:storybook-dark", designCheck.rows.length === 5 && designCheck.btnCount >= 25 && !designCheck.anyClipped && designCheck.minH >= 32, JSON.stringify(designCheck));
    await snapTheme("design-dark.png");

    await mainWin.webContents.executeJavaScript(`(async () => {
      await fetch("${base}/settings", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ theme: "light" }) });
    })()`);
    mainWin.reload();
    await until(() => mainWin.webContents.executeJavaScript('document.documentElement.getAttribute("data-theme") === "light"'), "Storybook did not switch to light");
    await new Promise((r) => setTimeout(r, 350));
    await snapTheme("design-light.png");

    // Color stability cycle: dark -> light -> dark must restore exact Coral Black & Coral Red tokens
    await mainWin.webContents.executeJavaScript(`(async () => {
      await fetch("${base}/settings", { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ theme: "dark" }) });
    })()`);
    mainWin.reload();
    await until(() => mainWin.webContents.executeJavaScript('document.documentElement.getAttribute("data-theme") === "dark"'), "Storybook did not restore dark");
    const restored = await mainWin.webContents.executeJavaScript(`(() => {
      const cs = getComputedStyle(document.documentElement);
      return { bg: cs.getPropertyValue("--bg-window").trim().toUpperCase(), accent: cs.getPropertyValue("--accent").trim().toUpperCase() };
    })()`);
    recordCheck("13-theme:color-stability-restored", restored.bg === "#0B0909" && restored.accent === "#FF5A4F", JSON.stringify(restored));
  }

  const passedCount = checks.filter((c) => c.ok).length;
  const failed = checks.filter((c) => !c.ok);
  const summary = {
    phase,
    scalePct,
    passedCount,
    totalChecks: checks.length,
    failedCount: failed.length,
    checks,
  };
  fs.writeFileSync(path.join(proofDir, "summary.json"), JSON.stringify(summary, null, 2));
  console.log(`WALKTHROUGH [${phase} @ ${scalePct}%]: ${passedCount}/${checks.length} passed, ${failed.length} failed`);
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
}

const watchdog = setTimeout(() => {
  console.error("Walkthrough test timed out");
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
