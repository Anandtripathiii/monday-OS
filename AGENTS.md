# monday OS — Repository & GitHub Auto-Sync Rules

- **Project Name:** `monday OS`
- **GitHub Remote:** `origin` -> `https://github.com/Anandtripathiii/monday-OS.git` (private repository, default branch `main`)

## Automatic Commit & Push Policy

1. **Always sync changes to GitHub without asking:** Whenever you make any changes in this workspace (code, docs, UI, scripts, datasets, configs, reports) — or find uncommitted changes already made by the user (`git status -s`) — automatically stage, commit with a clear descriptive commit message, and run `git push origin main` without asking permission or waiting for the user to ask you to push.
2. **Respect `.gitignore` and secrets safety:** Never force-add or commit real secrets (`.env`, OAuth credentials, API keys), local runtime databases (`*.db*`), virtualenvs, or intermediate training checkpoints.
3. **Preserve Git LFS tracking:** `*.safetensors` model weight files are tracked with Git LFS (see `.gitattributes`). On Windows inside sandboxed environments where MSYS/network or `git-lfs` fails, run `git add` / `git commit` / `git push` with `BypassSandbox: true`.
4. **Keep history clean:** Commit logical units cleanly with normal commits on `main`; never force-push or rewrite history unless explicitly instructed.
