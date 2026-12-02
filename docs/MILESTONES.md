# MONDAY — Implementation Milestones

## Milestone 1: Core Vertical Slice & Windows Desktop (Current Target)
- [x] Monorepo initialization & architectural specs
- [ ] FastAPI backend, SQLite persistence, Voice & Task State Machines
- [ ] Granular `PermissionEngine` + JIT approval flow + audit logging
- [ ] Provider-independent AI Gateway (Offline EN/HI/Hinglish NLU + optional Gemini/Anthropic/OpenAI-compatible)
- [ ] Real automation tools + verifiers:
  - Excel workbooks (multi-sheet, formulas, charts, conditional formatting, validation)
  - Word / PowerPoint / PDF creation & extraction
  - Scoped filesystem search, organization, safe backup/undo
  - Built-in Notes & Reminders
- [ ] Local Wake-Word ("Hey Monday") + VAD + calibration + TTS/STT bridge + self-activation suppression
- [ ] Installable Windows Desktop App (Electron + React + TypeScript: System Tray, Compact Floating Mode, Full Workspace, Global Shortcuts, Onboarding, NSIS Installer)
- [ ] Automated Unit, Integration & E2E Tests passing against real workflows

## Milestone 2: Cross-Device & Android Foundation
- [ ] Secure device pairing (6-digit code / QR payload + token auth)
- [ ] Device capability advertisement & remote task routing/queuing
- [ ] Kotlin / Jetpack Compose Android app foundation (PTT, voice/text commands, notes sync, permissions)

## Milestone 3: Extended Automation & Proactive Workflows
- [ ] Browser automation (Playwright) & shopping comparison adapters
- [ ] Recurring/event-driven workflow scheduler & visual builder
- [ ] Developer workspace tools (git status, test runner, log inspection)
