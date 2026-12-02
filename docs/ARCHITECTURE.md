# MONDAY — System Architecture Document

## 1. Architectural Style
MONDAY uses a **hybrid local-and-cloud modular monolith** designed for low latency, strict privacy isolation, and clean platform separation:

```
┌──────────────────────────────────────────────────────────────────────┐
│                      Client Shells (UI Layer)                        │
│  Windows Desktop (Electron + React + TS)  │  Android (Kotlin/Compose)│
│  - Compact Floating Voice Assistant       │  - Voice / PTT / Share   │
│  - Full Workspace Dashboard & Tray        │  - Persistent FG Service │
└───────────────────┬───────────────────────┴──────────────┬───────────┘
                    │ HTTP + WebSocket (Localhost / TLS)   │
┌───────────────────▼──────────────────────────────────────▼───────────┐
│                 MONDAY Core Backend (FastAPI / Python)               │
│  ┌────────────────┐  ┌──────────────────┐  ┌──────────────────────┐  │
│  │ Voice & Wake   │  │ AI Orchestrator  │  │ Dual State Machines  │  │
│  │ - Local VAD    │  │ - Gateway (Local │  │ - VoiceStateMachine  │  │
│  │ - Keyword Spot │  │   + Cloud LLMs)  │  │ - TaskStateMachine   │  │
│  │ - Self-Echo    │  │ - Planner/Router │  │ - Event Bus (WS)     │  │
│  │   Suppression  │  │ - Verifier       │  │ - Emergency Stop     │  │
│  └────────────────┘  └────────┬─────────┘  └──────────┬───────────┘  │
│                               │                       │              │
│  ┌────────────────────────────▼───────────────────────▼───────────┐  │
│  │         Independent Permission Enforcement Layer (PEP)         │  │
│  │   Scope validation • Path containment • Mode checks • Audit    │  │
│  └────────────────────────────┬───────────────────────────────────┘  │
│                               │                                      │
│  ┌────────────────────────────▼───────────────────────────────────┐  │
│  │              Typed Tool Registry & Skill Executors             │  │
│  │  Spreadsheet (OpenPyXL) │ Docs (docx/pptx/pypdf) │ Filesystem  │  │
│  │  Notes & Reminders      │ Cross-Device Sync      │ Browser/Dev │  │
│  └────────────────────────────┬───────────────────────────────────┘  │
└───────────────────────────────┼──────────────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────────────┐
│            Local Persistence (SQLite) & OS Execution Agent           │
│  - Durable tasks, checkpoints, permissions, notes, memory, audit     │
│  - Authorized folder scopes & atomic recoverable file backups        │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. Core Design Decisions & Technical Constraints
- **Desktop Shell**: Electron + React + TypeScript + Vite (chosen over Tauri because Rust/MSVC build tools are absent on target environment; packages cleanly into a Windows NSIS `.exe` installer via `electron-builder` and manages the Python FastAPI sidecar lifecycle).
- **Provider-Independent AI Gateway**: Works offline out-of-the-box with a deterministic multi-lingual (EN/HI/Hinglish) NLU & planner; seamlessly upgrades to Gemini (`google-genai`), Anthropic, or local Ollama/OpenAI-compatible models when authorized.
- **Brand Decoupling**: `packages/design-system/brand.json` stores identity, wake words, personality, and light/dark palettes separately from execution logic.
- **Device Capability Protocol**: Every device advertises capabilities (`excel_generation`, `filesystem_local`, `voice_wake_word`, `notifications`). The planner routes tasks to capable online devices or queues/explains alternatives when offline.
