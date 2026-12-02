# MONDAY — Universal Voice-Activated AI Automation Assistant

**Primary Tagline:** *Just ask. Consider it done.*  
**Secondary Tagline:** *Your voice. Your devices. Your work, automated.*

MONDAY is a real, installable, permission-first voice-activated AI automation assistant.

## Repository Layout
- `apps/desktop/` — Windows Desktop Application (Electron + React + TypeScript + System Tray + Compact Floating Voice Assistant + NSIS Installer)
- `apps/android/` — Native Android Client Foundation (Kotlin + Jetpack Compose + Foreground Microphone Service + Share Sheet + Device Pairing)
- `services/backend/` — Core FastAPI + Python Modular Monolith (Voice & Task State Machines, Granular Permission Engine, Provider-Independent AI Gateway, Typed Tool Registry, Local Wake-Word/VAD Engine, SQLite Persistence, WebSocket Event Bus)
- `packages/design-system/` — Decoupled MONDAY brand & light/dark theme tokens
- `packages/shared-types/` — Canonical state/permission/language schemas
- `docs/` — PRD, System Architecture, Database Schema, API Contracts, Permission Model, Threat Model, Milestones, Implementation Status
- `tests/` — Comprehensive automated unit, integration, and end-to-end tests
- `scripts/` — Startup and packaging scripts

## Quick Start (Development)
1. Start Core Backend:
   ```powershell
   .\scripts\start_backend.ps1
   ```
2. Launch Desktop App (in another terminal):
   ```powershell
   cd apps\desktop
   npm run build:ui
   npm start
   ```
3. Run Test Suite:
   ```powershell
   .\scripts\run_tests.ps1
   ```
