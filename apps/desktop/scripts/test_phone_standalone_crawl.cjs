const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { app, BrowserWindow, protocol } = require("electron");

const root = path.resolve(__dirname, "..");
const distDir = path.join(root, "dist");
const profile = path.join(root, "..", "..", "workspace", "phone-crawl-profile");
fs.rmSync(profile, { recursive: true, force: true });
fs.mkdirSync(profile, { recursive: true });
app.setPath("userData", profile);

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".webmanifest": "application/manifest+json",
  ".json": "application/json",
};

async function run() {
  await app.whenReady();

  protocol.handle("https", (req) => {
    const u = new URL(req.url);
    if (u.hostname === "appassets.androidplatform.net" && u.pathname.startsWith("/assets/www/")) {
      const rel = u.pathname.slice("/assets/www/".length) || "index.html";
      const filePath = path.join(distDir, rel);
      if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
        const ext = path.extname(filePath).toLowerCase();
        return new Response(fs.readFileSync(filePath), {
          headers: { "content-type": MIME[ext] || "application/octet-stream" },
        });
      }
      return new Response("Not found", { status: 404 });
    }
    return new Response("Blocked offline", { status: 503 });
  });

  const win = new BrowserWindow({
    width: 390,
    height: 844,
    show: false,
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  const pageErrors = [];
  win.webContents.on("console-message", (_ev, level, msg) => {
    if (level >= 3) pageErrors.push(msg);
  });

  await win.loadURL("https://appassets.androidplatform.net/assets/www/index.html");
  await new Promise((r) => setTimeout(r, 900));

  // Dismiss first-run Phone Permissions modal if present
  await win.webContents.executeJavaScript(`
    (() => {
      const btn = Array.from(document.querySelectorAll('button')).find(b => (b.textContent || '').includes('Continue to MONDAY'));
      if (btn) btn.click();
    })()
  `);
  await new Promise((r) => setTimeout(r, 250));

  // Send a command from Home input ("add task buy milk") and verify History + Tasks update
  const homeSent = await win.webContents.executeJavaScript(`
    (() => {
      const form = document.querySelector('form');
      const inp = form?.querySelector('input');
      if (!inp) return false;
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(inp, 'add task buy milk');
      inp.dispatchEvent(new Event('input', { bubbles: true }));
      form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
      return true;
    })()
  `);
  assert.equal(homeSent, true, "Home command form not found");
  await new Promise((r) => setTimeout(r, 400));

  const tabsToVisit = [
    "Home",
    "Dashboard",
    "Tasks",
    "Calendar",
    "Notes",
    "Expenses",
    "Dictation",
    "Apps",
    "History",
    "Insights",
  ];

  const visited = [];
  for (const label of tabsToVisit) {
    const clicked = await win.webContents.executeJavaScript(`
      (() => {
        const btns = Array.from(document.querySelectorAll('button, [role="button"]'));
        const btn = btns.find(b => (b.textContent || '').trim() === ${JSON.stringify(label)});
        if (btn) { btn.click(); return true; }
        return false;
      })()
    `);
    await new Promise((r) => setTimeout(r, 250));
    const bodyText = await win.webContents.executeJavaScript("document.body.innerText || ''");
    assert.equal(bodyText.includes("MONDAY could not load"), false, `Crashed on tab ${label}: ${bodyText}`);
    if (label === "Tasks" || label === "History") {
      assert.equal(bodyText.toLowerCase().includes("buy milk"), true, `Expected 'buy milk' in ${label}`);
    }
    visited.push({ label, clicked });
  }

  // Test Phone Dynamic Island + Quick Bubble presence
  const hasIslandAndBubble = await win.webContents.executeJavaScript(`
    (() => ({
      hasIsland: Boolean(document.querySelector('.phone-island')),
      hasBubble: Boolean(document.querySelector('.phone-quick-bubble')),
    }))()
  `);
  assert.equal(hasIslandAndBubble.hasIsland, true, "Missing Phone Dynamic Island");
  assert.equal(hasIslandAndBubble.hasBubble, true, "Missing Phone Quick Bubble");

  // Test sending a command via Dynamic Island -> standalone store
  const cmdOk = await win.webContents.executeJavaScript(`
    (() => {
      document.querySelector('.phone-island')?.click();
      return new Promise(resolve => setTimeout(() => {
        const inp = document.querySelector('.phone-island-form input');
        const form = document.querySelector('.phone-island-form');
        resolve(Boolean(inp && form));
      }, 150));
    })()
  `);
  assert.equal(cmdOk, true, "Dynamic Island did not expand on tap");

  console.log("PHONE_STANDALONE_CRAWL_OK", JSON.stringify({ visitedCount: visited.length, hasIslandAndBubble, pageErrors }));
}

run()
  .catch((err) => {
    console.error("PHONE_STANDALONE_CRAWL_FAILED", err);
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
