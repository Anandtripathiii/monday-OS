const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const testDir = fs.mkdtempSync(path.join(os.tmpdir(), "monday-renderer-test-"));
try {
  const build = path.join(testDir, "dist");
  const vite = path.join(path.dirname(require.resolve("vite/package.json")), "bin", "vite.js");
  const compilation = spawnSync(process.execPath, [vite, "build", "--outDir", build], {
    cwd: root,
    stdio: "inherit",
  });
  if (compilation.error) throw compilation.error;
  assert.equal(compilation.status, 0, "Renderer build failed");
  const entry = path.join(testDir, "entry");
  fs.mkdirSync(entry);
  fs.writeFileSync(path.join(entry, "package.json"), JSON.stringify({
    name: "monday-crawl", main: "test_renderer_crawl.cjs",
  }));
  for (const name of ["test_renderer_crawl.cjs", "renderer_crawl_preload.cjs"]) {
    fs.copyFileSync(path.join(__dirname, name), path.join(entry, name));
  }
  const result = spawnSync(require("electron"), ["--disable-gpu", entry], {
    cwd: root,
    env: { ...process.env, MONDAY_TEST_RENDERER: build },
    stdio: "inherit",
    timeout: 30000,
  });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, "Electron regression failed");
} finally {
  fs.rmSync(testDir, { recursive: true, force: true });
}
