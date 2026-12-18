const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { app, BrowserWindow } = require("electron");

console.log("MONDAY renderer crawl: Electron entry loaded");
const fixtureRoot = fs.mkdtempSync(path.join(os.tmpdir(), "monday-crawl-"));
app.setPath("userData", fixtureRoot);
const pages = [
  "Home", "Insights", "History", "Dictation", "Agent", "Apps", "Calendar",
  "Tasks", "Expenses", "Notifications", "Notes & Files", "Settings",
];

async function until(check, description) {
  const deadline = Date.now() + 8000;
  while (Date.now() < deadline) {
    if (await check()) return;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw new Error(description);
}

async function run() {
  const build = process.env.MONDAY_TEST_RENDERER;
  assert(build, "Point MONDAY_TEST_RENDERER at a built renderer directory");
  const window = new BrowserWindow({
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "renderer_crawl_preload.cjs"),
      contextIsolation: false,
      backgroundThrottling: false,
    },
  });
  const contents = window.webContents;
  window.webContents.session.webRequest.onBeforeRequest(
    { urls: ["http://*/*", "https://*/*", "ws://*/*", "wss://*/*"] },
    (_request, callback) => callback({ cancel: true }),
  );
  window.webContents.session.setPermissionRequestHandler(
    (_contents, _permission, callback) => callback(false),
  );
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  const evaluate = (script) => contents.executeJavaScript(script);
  const open = (mode) => window.loadFile(path.join(build, "index.html"), { query: { mode } });
  const crawl = () => evaluate(`
    [...document.querySelectorAll('button, input, select, textarea, a[href], [role="button"], [role="switch"], [tabindex="0"]')]
      .filter(el => el.getClientRects().length)
      .map(el => ({
        control: el.getAttribute('aria-label') || el.title || el.placeholder ||
          el.innerText?.trim().replace(/\\s+/g, ' ') || el.name || el.type || el.tagName,
        disabled: el.disabled === true,
      }))
  `);
  const clickPage = async (page) => {
    const selector = `.nav-btn[title="${page}"]`;
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
    await until(() => evaluate(`document.querySelector(${JSON.stringify(selector + ".active")}) !== null`),
      `Failed to activate ${page}`);
  };

  await open("workspace");
  await until(() => evaluate("Boolean(document.querySelector('.nav-btn'))"), "Workspace failed to render");
  for (const page of pages) {
    await clickPage(page);
    console.log(`PASS workspace navigation — ${page}`);
    console.log(`CRAWL ${page} ${JSON.stringify(await crawl())}`);
  }
  await clickPage("Calendar");
  await evaluate(`[...document.querySelectorAll("button")].find(el => el.innerText.includes("Connect Google Calendar")).click()`);
  await evaluate(`[...document.querySelectorAll("button")].find(el => el.innerText.includes("Sign in with Google")).click()`);
  await until(() => evaluate(`document.body.innerText.includes("Fixture: Google account unavailable")`),
    "Calendar did not show the mocked sign-in setup response");
  assert.equal(await evaluate(`document.querySelector('input[placeholder*="OAuth"]')`), null);
  console.log("PASS Calendar sign-in requests the browser flow and displays the mocked setup response");
  await clickPage("Dictation");
  await evaluate(`
    [...document.querySelectorAll('button')].find(el => el.innerText.includes('Full Polish')).click()
  `);
  await until(() => evaluate(`JSON.parse(localStorage.getItem('mock-settings') || '{}').dictation_cleanup_level === 'polished'`),
    "Dictation control did not submit the expected settings PATCH");
  await open("workspace");
  await clickPage("Dictation");
  await until(() => evaluate(`[...document.querySelectorAll('button.btn-primary')].some(el => el.innerText.includes('Full Polish'))`),
    "Mock settings did not restore the selected cleanup level after reload");
  console.log("PASS dictation settings PATCH and restore after renderer reload (mock persistence)");
  await clickPage("Home");
  const clickText = async (label) => {
    await evaluate(`[...document.querySelectorAll("button")].find(el =>
      el.innerText.trim() === ${JSON.stringify(label)}
    ).click()`);
  };
  await clickText("Setup Guide");
  for (let step = 2; step <= 4; step++) {
    await clickText("Continue");
    await until(() => evaluate(`document.body.innerText.includes("STEP ${step} OF 12")`),
      `Onboarding did not reach step ${step}`);
  }
  await clickText("Open Google Sign-In in Browser");
  await until(() => evaluate(`document.body.innerText.includes("Fixture: Google account unavailable")`),
    "Onboarding did not show the mocked Google configuration error");
  assert.equal(await evaluate(`document.querySelector('input[placeholder*="Google email"]')`), null);
  await clickText("Back");
  await until(() => evaluate(`document.body.innerText.includes("STEP 3 OF 12")`),
    "Onboarding Back did not return to language selection");
  console.log("PASS Onboarding Google setup and Back navigation with mocked provider");
  await open("workspace");
  await clickPage("Home");
  await evaluate(`
    const input = document.querySelector('input[placeholder^="Ask Monday anything"]');
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, "fixture command");
    input.dispatchEvent(new Event("input", { bubbles: true }));
  `);
  await evaluate(`document.querySelector('input[placeholder^="Ask Monday anything"]').form.requestSubmit()`);
  await until(() => evaluate(`Boolean(document.querySelector('[aria-label="Action preview"]'))`),
    "Workspace did not render the mocked action preview");
  await clickText("Cancel");
  await until(() => evaluate(`sessionStorage.getItem("fixture-preview-action") === "cancel"
    && !document.querySelector('[aria-label="Action preview"]')`),
    "Workspace did not cancel and clear the mocked preview");
  console.log("PASS workspace preview cancellation (mock API)");
  for (const mode of ["compact", "island", "sidepanel"]) {
    await open(mode);
    console.log(`CRAWL ${mode} ${JSON.stringify(await crawl())}`);
  }
  const timings = path.join(build, "index.html");
  await window.loadFile(timings, { query: { mode: "island", reducedMotionFixture: "1" } });
  await until(() => evaluate('document.documentElement.dataset.motion === "reduced"'),
    "OS reduced-motion override was not applied");
  console.log("PASS Electron renderer honors mocked OS reduced motion");
  await open("island");
  await until(() => evaluate(`Boolean(document.querySelector('[title="Click to expand or drag to move anywhere"]'))`),
    "Collapsed capsule was not rendered");
  await evaluate(`
    window.testCapsuleOpenStart = performance.now();
    document.querySelector('[title="Click to expand or drag to move anywhere"]')
      .dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
  `);
  await until(() => evaluate(`Boolean(document.querySelector('[title="Drag anywhere to move Island"]'))`),
    "Capsule did not expand from its keyboard control");
  const elapsed = await evaluate("Math.round(performance.now() - window.testCapsuleOpenStart)");
  console.log(`PASS capsule renderer expansion; DOM found within ${elapsed} ms (50 ms poll, no native paint)`);
  console.log("PASS 18 renderer checks; network blocked; renderer API mocked");
}

app.whenReady().then(run).then(() => app.exit(0), (error) => {
  console.error(error);
  app.exit(1);
});

