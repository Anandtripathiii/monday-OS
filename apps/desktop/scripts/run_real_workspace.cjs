const fs = require("node:fs");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");
const { spawn } = require("node:child_process");

async function run() {
  const root = path.resolve(__dirname, "..");
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "monday-real-ui-"));
  const profile = path.join(temp, "profile");
  const entry = path.join(temp, "entry");
  fs.mkdirSync(profile);
  fs.mkdirSync(entry);
  fs.copyFileSync(path.join(__dirname, "test_real_workspace.cjs"), path.join(entry, "main.cjs"));
  fs.writeFileSync(path.join(entry, "package.json"), JSON.stringify({ name: "monday-proof", main: "main.cjs" }));
  const port = await new Promise((resolve, reject) => {
    const server = net.createServer();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close((error) => error ? reject(error) : resolve(port));
    });
  });
  const python = process.env.MONDAY_PYTHON || path.join(process.env.LOCALAPPDATA, "Python", "bin", "python.exe");
  const env = {
    ...process.env,
    MONDAY_PYTHON: python,
    MONDAY_PORT: String(port),
    MONDAY_DB_PATH: path.join(temp, "proof.db"),
    MONDAY_SANDBOX_ROOT: path.join(temp, "workspace"),
    MONDAY_DESKTOP_TEST_ROOT: root,
    MONDAY_DESKTOP_TEST_PROFILE: profile,
    MONDAY_DESKTOP_TEST_PROOF: path.resolve(root, "../../docs/proof"),
    PYTHONDONTWRITEBYTECODE: "1",
  };
  delete env.MONDAY_GOOGLE_DESKTOP_CLIENT_ID;
  delete env.MONDAY_COMPOSIO_GMAIL_AUTH_CONFIG;
  const child = spawn(require("electron"), ["--disable-gpu", entry], { cwd: root, env, stdio: "inherit" });
  child.on("error", (error) => {
    console.error(error);
    process.exitCode = 1;
  });
  child.on("exit", (status) => { process.exitCode = status ?? 1; });
}

run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
