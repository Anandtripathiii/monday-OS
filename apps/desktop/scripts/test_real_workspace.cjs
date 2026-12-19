const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawn, spawnSync } = require("node:child_process");
const { app, BrowserWindow, globalShortcut } = require("electron");

const root = process.env.MONDAY_DESKTOP_TEST_ROOT;
const proof = process.env.MONDAY_DESKTOP_TEST_PROOF;
const profile = process.env.MONDAY_DESKTOP_TEST_PROFILE;
app.setPath("userData", profile);
const backend = path.resolve(root, "../../services/backend");
const env = { ...process.env, PYTHONPATH: backend };
const setup = spawnSync(process.env.MONDAY_PYTHON, ["-c", [
  "from app.core.config import Settings",
  "from app.db.database import Database",
  "db = Database(Settings().db_path)",
  "db.execute(\"UPDATE users_preferences SET wake_enabled=0, mic_muted=1, feature_tuned_router=0, onboarding_completed=1 WHERE id='default'\")",
].join("\n")], { cwd: backend, env, stdio: "inherit" });
if (setup.status !== 0) throw new Error("Temporary SQLite setup failed");

require(path.join(root, "electron", "main.cjs"));
const verifyStability = process.env.MONDAY_VERIFY_COLOR_STABILITY === "1";
const base = `http://127.0.0.1:${process.env.MONDAY_PORT}/api/v1`;

async function until(action, description, milliseconds = 15000) {
  const deadline = Date.now() + milliseconds;
  while (Date.now() < deadline) {
    try {
      const result = await action();
      if (result) return result;
    } catch {
      // A starting sidecar and a navigating renderer can briefly reject a check.
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(description);
}

async function run() {
  const health = await until(async () => (await fetch(base + "/health")).ok,
    "Real Python sidecar did not respond");
  assert(health);
  const workspace = await until(() => BrowserWindow.getAllWindows().find((window) =>
    window.webContents.getURL().includes("mode=workspace")), "Workspace was not created");
  const evaluate = (code) => workspace.webContents.executeJavaScript(code);
  await until(() => evaluate("document.querySelectorAll('.nav-btn').length > 10"),
    "Workspace navigation did not load");

  const pages = ["Dashboard", "Insights", "History", "Dictation", "Agent", "Apps",
    "Calendar", "Tasks", "Expenses", "Notifications", "Notes & Files"];
  const pageIds = ["home", "insights", "history", "dictation", "agent", "apps",
    "calendar", "tasks", "expenses", "notifications", "notes"];
  async function visit(label) {
    await evaluate(`document.querySelector(${JSON.stringify(`.nav-btn[title="${label}"]`)}).click()`);
    const page = pageIds[pages.indexOf(label)];
    await until(() => evaluate(`Boolean(document.querySelector('[data-page="${page}"]')?.innerText.trim())`),
      `${label} was blank`);
    assert.equal(await evaluate("Boolean(document.querySelector('.page-error'))"), false, label);
    if (label === "Apps") {
      await until(() => evaluate('document.querySelector("[data-page=apps]").innerText.includes("Google Calendar")'),
        "Apps did not display the real SQLite-backed catalog");
    }
  }
  for (const order of [pages, [...pages].reverse(), pages.slice(4).concat(pages.slice(0, 4))]) {
    for (const label of order) await visit(label);
  }
  console.log("PASS 33 page visits in real Electron with the Python sidecar");
  console.log("PASS Apps loaded the real backend catalog on all visits");
  await visit("Apps");
  const sticky = await evaluate(`(() => {
    const content = document.querySelector("main.content");
    const header = document.querySelector('[data-page="apps"] .page-header-anim');
    const top = content.getBoundingClientRect().top;
    content.scrollTop = content.scrollHeight;
    const result = { scroll: content.scrollTop, offset: header.getBoundingClientRect().top - top, height: content.clientHeight, full: content.scrollHeight };
    content.scrollTop = 0;
    return result;
  })()`);
  assert(sticky.scroll > 0 && sticky.offset >= -2 && sticky.offset < 34, "App Store heading position " + JSON.stringify(sticky));
  console.log("PASS App Store heading stays visible while the workspace scrolls");
  if (process.env.MONDAY_TEST_DEVICE_SCALE) {
    const expected = Number(process.env.MONDAY_TEST_DEVICE_SCALE);
    assert.equal(await evaluate("window.devicePixelRatio"), expected);
    console.log(`PASS Electron reports ${expected * 100}% device scale`);
  }
  if (process.env.MONDAY_TEST_WIDTHS === "1") {
    const initial = workspace.getBounds();
    try {
      await visit("Apps");
      for (const width of [900, 1100, 1400, 1920]) {
        workspace.setSize(width, initial.height);
        await until(() => evaluate(`Math.abs(innerWidth - ${width}) <= 2`),
          `Native workspace did not resize to ${width} CSS pixels`);
        const layout = await evaluate(`(() => {
          const sidebar = document.querySelector(".sidebar");
          const main = document.querySelector(".main-area");
          return {
            railOffset: main.getBoundingClientRect().left - sidebar.getBoundingClientRect().left,
            labelsFit: [...sidebar.querySelectorAll(".sidebar-nav .nav-label")].every(
              label => label.getBoundingClientRect().right <= sidebar.getBoundingClientRect().right
            )
          };
        })()`);
        assert(Math.abs(layout.railOffset - 64) <= 1 && layout.labelsFit, `Invalid sidebar rail at ${width}px`);
        await evaluate(`window.dispatchEvent(new KeyboardEvent("keydown", { key: "b", ctrlKey: true }))`);
        await until(() => evaluate('document.querySelector(".sidebar").dataset.expanded === "true"'), "Ctrl+B did not open sidebar");
        const opened = await evaluate(`(() => {
          const sidebar = document.querySelector(".sidebar");
          return {
            left: document.querySelector(".main-area").getBoundingClientRect().left - sidebar.getBoundingClientRect().left,
            fits: [...sidebar.querySelectorAll(".sidebar-nav .nav-label")].every(
              label => label.getBoundingClientRect().width > 0 && label.getBoundingClientRect().right <= sidebar.getBoundingClientRect().right
            )
          };
        })()`);
        assert(Math.abs(opened.left - 64) <= 1 && opened.fits, `Sidebar clipped or shifted content at ${width}px`);
        await evaluate(`window.dispatchEvent(new KeyboardEvent("keydown", { key: "b", ctrlKey: true }))`);
      }
      console.log("PASS real Apps layout at 900, 1100, 1400 and 1920 CSS pixels");
    } finally {
      workspace.setBounds(initial);
      await until(() => evaluate(`Math.abs(innerWidth - ${initial.width}) <= 2`),
        "Native workspace did not restore its initial width");
    }
  }

  if (process.env.MONDAY_TEST_LAYOUT_ONLY === "1") return;
  fs.mkdirSync(proof, { recursive: true });
  await evaluate('document.querySelector("button[title=Profile]").click()');
  await until(() => evaluate(`Boolean([...document.querySelectorAll('.profile-actions button')].find(e => e.innerText.trim() === 'Settings'))`),
    "The profile menu did not render its Settings action");
  await evaluate(`[...document.querySelectorAll('.profile-actions button')].find(e => e.innerText.trim() === 'Settings').click()`);
  await until(() => evaluate('Boolean(document.querySelector("dialog[open][aria-label=Settings]"))'), "Settings did not open as a dialog");
  const inputs = await evaluate(`navigator.mediaDevices.enumerateDevices().then(devices => devices.filter(x => x.kind === "audioinput").length)`);
  assert.equal(typeof inputs, "number");
  assert(await evaluate(`Boolean(document.querySelector('section[aria-label="Mic Check"] meter'))`));
  const audio = await fetch(base + "/voice/device", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ device_index: null }),
  });
  assert.equal(audio.status, 200);
  const state = await (await fetch(base + "/state")).json();
  assert.equal(state.mic_daemon_running, false);
  const savedSettings = await (await fetch(base + "/settings")).json();
  assert.equal(savedSettings.mic_device_index, -1);
  console.log(`PASS Mic Check renders, Chromium enumerated ${inputs} input devices, and saved selection kept the daemon off`);
  await evaluate(`[...document.querySelectorAll('.settings-nav button')].find(e => e.innerText === 'Advanced').click()`);
  await until(() => evaluate(`Boolean(document.querySelector('dialog[open] input[placeholder^="Search settings"]'))`), "Advanced controls did not render");
  fs.writeFileSync(path.join(proof, "settings-rebuild-dark.png"), (await workspace.webContents.capturePage()).toPNG());
  workspace.webContents.sendInputEvent({ type: "keyDown", keyCode: "Escape" });
  workspace.webContents.sendInputEvent({ type: "keyUp", keyCode: "Escape" });
  await until(() => evaluate('!document.querySelector("dialog[open]")'), "Escape did not close Settings");
  console.log("PASS real Settings dialog, Advanced section and Escape");
  await visit("Apps");
  const appButton = (label) => evaluate(`[...document.querySelectorAll('[data-page=apps] button')].find(e => e.innerText === ${JSON.stringify(label)}).click()`);
  await evaluate(`document.querySelector('[data-app-id="gmail"]')
    .querySelector("button").click()`);
  await until(() => evaluate(`document.querySelector('dialog[open]')?.innerText.includes('Enable Gmail API')`),
    "Gmail did not show its connector setup");
  await evaluate(`[...document.querySelectorAll("dialog[open] button")].find(button => button.textContent === "Connect with Composio").click()`);
  await until(() => evaluate(`document.querySelector("[data-managed-status]")?.textContent.includes("Composio auth configuration")`),
    "The managed sidecar did not report missing setup");
  const unauthenticated = await fetch(base + "/managed-connections/gmail/link", { method: "POST" });
  assert.equal(unauthenticated.status, 403);
  console.log("PASS Composio setup reports missing configuration and rejects calls outside the desktop channel");
  await evaluate(`document.querySelector('button[aria-label="Close Gmail setup"]').click()`);
  await evaluate(`document.querySelector('[data-app-id="calendar"]')
    .querySelector("button").click()`);
  await until(() => evaluate('Boolean(document.querySelector("[data-page=calendar]"))'), "Google Calendar card did not open Calendar");
  await evaluate(`[...document.querySelectorAll('[data-page=calendar] button')].find(e => e.innerText === 'Connect Google Calendar').click()`);
  await evaluate(`[...document.querySelectorAll('[data-page=calendar] button')].find(e => e.innerText === 'Sign in with Google').click()`);
  await until(() => evaluate('document.body.innerText.includes("MONDAY_GOOGLE_DESKTOP_CLIENT_ID")'),
    "Real Calendar service did not report the missing OAuth client");
  console.log("PASS Gmail setup guidance and real Google Calendar missing-client response (no external sign-in)");
  await visit("Apps");
  assert.equal(await evaluate('document.querySelectorAll("[data-page=apps] [role=switch]").length'), 0);
  console.log("PASS App Store rows show setup instead of an unverified Enabled toggle");
  await evaluate(`Promise.all(Array.from(document.querySelectorAll(".app-store-mark img"), image => image.decode()))`);
  assert.equal(await evaluate(`document.querySelector('[data-app-id="spotify"] img').naturalWidth > 0`), true);
  assert.equal(await evaluate(`document.querySelector('[data-app-id="gmail"] .app-store-mark').textContent`), "G");
  console.log("PASS decoded local Spotify logo and Gmail letter fallback in the real catalog");
  for (const id of ["circleback", "grok", "manus", "slack"]) {
    assert(await evaluate(`document.querySelector('[data-app-id="${id}"] img')?.naturalWidth > 0`), `${id} logo did not decode`);
  }
  console.log("PASS publisher icons decoded for Circleback, Grok, Manus and Slack");
  await evaluate(`document.querySelector('[data-app-id="drive"] button').click()`);
  await until(() => evaluate(`Boolean(document.querySelector('button[title="Connect to Google Drive"] img'))`), "Google Drive setup logo did not render");
  await evaluate(`document.querySelector('button[title="Connect to Google Drive"] img').decode()`);
  await evaluate(`document.querySelector('button[aria-label="Close Google Drive setup"]').click()`);
  console.log("PASS official Google Drive mark decoded on its connection action");
  await evaluate(`document.querySelector('[data-app-id="codex"] button').click()`);
  await evaluate(`[...document.querySelectorAll("dialog[open] button")].find(button => button.textContent === "Check installation").click()`);
  await until(() => evaluate(`Boolean(document.querySelector('[data-cli-status="found"], [data-cli-status="missing"]'))`),
    "The real Windows CLI lookup did not return a result");
  console.log("PASS Codex setup checked Windows PATH without launching the CLI");
  await evaluate(`document.querySelector('button[aria-label="Close Codex setup"]').click()`);
  if (process.env.MONDAY_VERIFY_CLI_SIGN_IN === "1") {
    for (const [id, name] of [["codex", "Codex"], ["claude_code", "Claude Code"]]) {
      await evaluate(`document.querySelector('[data-app-id="${id}"] button').click()`);
      await evaluate(`[...document.querySelectorAll("dialog[open] button")].find(button => button.textContent === "Check sign-in").click()`);
      await until(() => evaluate(`Boolean(document.querySelector('[data-cli-auth="signed_in"]'))`),
        `${name} did not confirm its CLI sign-in`);
      await evaluate(`document.querySelector('button[aria-label="Close ${name} setup"]').click()`);
      console.log(`PASS ${name} sign-in confirmed by its own CLI without executing any task`);
    }
  }
  if (process.env.MONDAY_VERIFY_UNCONFIGURED_MANUS === "1") {
    await evaluate(`document.querySelector('[data-app-id="manus"] button').click()`);
    await evaluate(`[...document.querySelectorAll("dialog[open] button")].find(button => button.textContent === "Verify Manus API key").click()`);
    await until(() => evaluate(`document.querySelector("[data-managed-status]")?.textContent.includes("Add a Manus test API key")`),
      "The real Manus setup did not report a missing credential");
    await evaluate(`document.querySelector('button[aria-label="Close Manus setup"]').click()`);
    console.log("PASS Manus setup reports the missing Windows credential");
  }
  await appButton("Documentation");
  await until(() => evaluate('document.querySelector("dialog[open]")?.innerText.includes("Troubleshooting")'), "Documentation did not open in MONDAY");
  await evaluate(`document.querySelector('button[aria-label="Close MONDAY Help"]').click()`);
  await appButton("Feedback");
  await until(() => evaluate('Boolean(document.querySelector("dialog[open] textarea"))'), "Feedback did not open in MONDAY");
  await evaluate(`
    const text = document.querySelector("dialog[open] textarea");
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(text, "Isolated desktop test");
    text.dispatchEvent(new Event("input", { bubbles: true }));
  `);
  await evaluate('document.querySelector("dialog[open] form").requestSubmit()');
  await until(() => evaluate('document.querySelector("dialog[open]")?.innerText.includes("Saved locally as")'), "Feedback was not saved through Electron IPC");
  const saved = fs.readdirSync(path.join(profile, "feedback"));
  assert.equal(saved.length, 1);
  assert.equal(JSON.parse(fs.readFileSync(path.join(profile, "feedback", saved[0]), "utf8")).message, "Isolated desktop test");
  await evaluate(`document.querySelector('button[aria-label="Close MONDAY Help"]').click()`);
  console.log("PASS real in-app documentation and feedback persisted to an isolated local file");
  await visit("Dashboard");
  const seed = await fetch(base + "/conversations/new", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Keyboard test conversation" }),
  });
  assert.equal(seed.status, 200);
  const panelStarted = performance.now();
  await evaluate(`[...document.querySelectorAll('[data-page=home] button')].find(e => e.innerText.startsWith('Open Side Panel')).click()`);
  const side = await until(() => BrowserWindow.getAllWindows().find((item) =>
    item.webContents.getURL().includes("mode=sidepanel")), "Native history panel was not created");
  await until(() => side.webContents.executeJavaScript('document.body.innerText.includes("New chat")'),
    "Side panel renderer did not expand with its window");
  await until(() => side.webContents.executeJavaScript('document.activeElement?.getAttribute("aria-label") === "Search conversations"'),
    "The opened History window did not focus search");
  console.log(`PASS History opened and focused search in ${Math.round(performance.now() - panelStarted)} ms from the workspace control`);
  await side.webContents.executeJavaScript(`[...document.querySelectorAll("button")].find(e => e.innerText === "New chat").click()`);
  await until(async () => (await (await fetch(base + "/conversations")).json()).some(c => c.title === "New Chat"),
    "New chat did not persist to SQLite");
  assert(side.getBounds().width > 250);
  fs.writeFileSync(path.join(proof, "sidepanel-rebuild-dark.png"), (await side.webContents.capturePage()).toPNG());
  await until(() => side.webContents.executeJavaScript('document.activeElement?.getAttribute("aria-label") === "Search conversations"'),
    "Native opening did not focus History search");
  assert(globalShortcut.isRegistered("Alt+`"), "Windows did not register the History shortcut");
  await side.webContents.executeJavaScript(`[...document.querySelectorAll("button")].find(e => e.innerText === "All chats").click()`);
  await side.webContents.executeJavaScript(`document.querySelector('[aria-label="Search conversations"]').focus()`);
  const highlighted = () => side.webContents.executeJavaScript('document.querySelector("button[aria-current=true]")?.textContent || ""');
  const press = (keyCode) => {
    side.webContents.sendInputEvent({ type: "keyDown", keyCode });
    side.webContents.sendInputEvent({ type: "keyUp", keyCode });
  };
  await until(highlighted, "History did not mark a highlighted conversation");
  const initial = await highlighted();
  press("Down");
  await until(async () => (await highlighted()) !== initial, "ArrowDown did not move the highlighted chat");
  press("Up");
  await until(async () => (await highlighted()) === initial, "ArrowUp did not restore the initial chat");
  press("Down");
  await until(async () => (await highlighted()).includes("Keyboard test conversation"), "The seed chat was not highlighted");
  press("Enter");
  await until(() => side.webContents.executeJavaScript(`document.body.innerText.includes("Keyboard test conversation") && Boolean(document.querySelector('input[placeholder="Continue chat..."]'))`),
    "Keyboard navigation did not open the saved chat");
  console.log("PASS Windows registered the History shortcut and Electron Arrow keys and Enter opened a saved chat");
  side.webContents.sendInputEvent({ type: "keyDown", keyCode: "Escape" });
  side.webContents.sendInputEvent({ type: "keyUp", keyCode: "Escape" });
  await until(() => !side.isVisible(), "The real side panel did not hide");
  if (process.env.MONDAY_VERIFY_EXTERNAL_SHORTCUT === "1") {
    const command = [
      "Add-Type -AssemblyName System.Windows.Forms",
      "$form = New-Object Windows.Forms.Form",
      "$form.Text = 'MONDAY shortcut test window'",
      "$timer = New-Object Windows.Forms.Timer",
      "$timer.Interval = 200",
      "$timer.Add_Tick({",
      "  $timer.Stop()",
      "  if (!$form.ContainsFocus) { $form.Close(); return }",
      "  [Windows.Forms.SendKeys]::SendWait('%[KEY]')",
      "  [Console]::WriteLine('shortcut sent')",
      "})",
      "$form.Add_Shown({ $form.Activate(); $timer.Start() })",
      "[void]$form.ShowDialog()",
    ].join("\n").replace("[KEY]", String.fromCharCode(96));
    const external = spawn("powershell.exe", ["-NoProfile", "-EncodedCommand",
      Buffer.from(command, "utf16le").toString("base64")], { windowsHide: true });
    try {
      let sent = false;
      external.stdout.on("data", (data) => { if (String(data).includes("shortcut sent")) sent = true; });
      await until(() => sent && side.isVisible() && side.isFocused(), "Alt+Backquote from the external test window did not focus History");
      console.log("PASS Alt+Backquote from a separate Windows Forms process focused History");
      side.webContents.sendInputEvent({ type: "keyDown", keyCode: "Escape" });
      side.webContents.sendInputEvent({ type: "keyUp", keyCode: "Escape" });
      await until(() => !side.isVisible(), "Escape did not dismiss externally opened History");
    } finally {
      external.kill();
    }
  }
  const capsule = await until(() => BrowserWindow.getAllWindows().find((item) =>
    item.webContents.getURL().includes("mode=island")), "Native capsule was not created");
  await until(() => capsule.webContents.executeJavaScript('Boolean(document.querySelector(".voice-capsule-orb"))'),
    "The real capsule did not render its orb");
  assert.equal(await capsule.webContents.executeJavaScript('document.querySelectorAll(".voice-capsule button").length'), 0);
  console.log("PASS real idle capsule renders only the orb with no interactive controls");
  console.log("PASS native side-panel expansion, backend chat creation, focused search and Escape dismissal");
  async function snapshot(theme, step) {
    const folder = path.join(proof, "stability", theme, step);
    fs.mkdirSync(folder, { recursive: true });
    const signatures = {};
    for (const label of pages) {
      await visit(label);
      await evaluate("document.querySelector('main.content').scrollTop = 0");
      await new Promise((resolve) => setTimeout(resolve, 260));
      const layout = await evaluate(`(() => {
        const root = document.documentElement;
        const targets = [document.querySelector('main.content'), document.querySelector('.sidebar'),
          document.querySelector('[data-page] .card')];
        const points = targets.map((node) => {
          if (!node) return null;
          const rect = node.getBoundingClientRect();
          return { x: rect.right - 18, y: rect.top + 16 };
        });
        const styles = [root, ...targets].map((node) => {
          if (!node) return null;
          const style = getComputedStyle(node);
          return [style.backgroundColor, style.color, style.getPropertyValue('--accent')];
        });
        return { points, styles, width: innerWidth, height: innerHeight };
      })()`);
      const image = await workspace.webContents.capturePage();
      assert(!image.isEmpty(), `Empty stability screenshot for ${label}`);
      const size = image.getSize();
      const bitmap = image.toBitmap();
      const pixels = layout.points.map((point) => {
        if (!point) return null;
        const x = Math.floor(point.x * size.width / layout.width);
        const y = Math.floor(point.y * size.height / layout.height);
        if (x < 0 || x >= size.width || y < 0 || y >= size.height) return null;
        const offset = (y * size.width + x) * 4;
        return bitmap.subarray(offset, offset + 4).toString("hex");
      });
      const id = pageIds[pages.indexOf(label)];
      signatures[id] = { styles: layout.styles, pixels };
      fs.writeFileSync(path.join(folder, `${id}.png`), image.toPNG());
    }
    return signatures;
  }

  for (const theme of ["dark", "light", "auto"]) {
    const response = await fetch(base + "/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ theme }),
    });
    assert.equal(response.status, 200);
    if (theme !== "auto") {
      await until(() => evaluate(`document.documentElement.dataset.theme === "${theme}"`),
        `WebSocket did not apply the saved ${theme} theme`);
    } else {
      await until(() => evaluate('document.documentElement.dataset.theme === (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark")'),
        "Auto theme did not match the OS");
    }
    await visit("Apps");
    assert.equal(await evaluate("getComputedStyle(document.querySelector('.app-frame')).backgroundImage"), "none");
    const before = await evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()");
    assert.equal(before, "#F59E0B");
    const image = await workspace.webContents.capturePage();
    assert(!image.isEmpty(), `Empty ${theme} screenshot`);
    fs.writeFileSync(path.join(proof, `apps-rebuild-${theme}.png`), image.toPNG());
    if (verifyStability) {
      const before = await snapshot(theme, "before");
      console.log(`PROGRESS ${theme}: captured all 11 pages; waiting two minutes`);
      await new Promise((resolve) => setTimeout(resolve, 120000));
      const after = await snapshot(theme, "after");
      assert.deepEqual(after, before, `${theme} page color signatures changed while idle`);
      console.log(`PASS ${theme}: 11 page color signatures stable after 120 seconds in real Electron`);
    }
  }
  if (process.env.MONDAY_CAPTURE_WALKTHROUGH === "1") {
    const folder = path.join(proof, "walkthrough");
    fs.mkdirSync(folder, { recursive: true });
    for (const [index, label] of pages.entries()) {
      const start = performance.now();
      await visit(label);
      await new Promise((resolve) => setTimeout(resolve, Math.max(0, 500 - (performance.now() - start))));
      const filename = `${String(index + 1).padStart(2, "0")}-${pageIds[index]}.png`;
      fs.writeFileSync(path.join(folder, filename), (await workspace.webContents.capturePage()).toPNG());
    }
    console.log("PASS captured 11 real-page walkthrough frames targeting a 500 ms page cadence");
  }
  console.log("PASS dark/light/auto token checks and screenshot capture, fixed accent and no dotted background");
}

const timeout = setTimeout(() => {
  console.error("Real Electron proof timed out");
  app.once("will-quit", () => app.exit(1));
  app.quit();
}, verifyStability ? 480000 : 75000);
app.whenReady().then(run).then(() => {
  clearTimeout(timeout);
  app.quit();
}, (error) => {
  clearTimeout(timeout);
  console.error(error);
  app.once("will-quit", () => app.exit(1));
  app.quit();
});
