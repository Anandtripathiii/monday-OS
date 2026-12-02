# MONDAY — Security & Privacy Threat Model

## 1. Assets Protected
- Local user filesystem & personal documents
- Microphone audio stream & voice transcripts
- Paired device authentication tokens & session credentials
- Personal memory & notes
- External account credentials / AI API keys

## 2. Threats & Mitigations

| Threat | Mitigation |
|---|---|
| **Path traversal / escaping authorized folder** | Canonical `Path.resolve()` containment checks in `PermissionEngine`; symlinks escaping scope are rejected before any file read/write. |
| **Prompt injection from untrusted documents/webpages** | External text is tagged as untrusted data; AI model cannot call `PermissionEngine.grant()` or elevate tool risk levels; high-risk tools require explicit UI/PIN confirmation. |
| **Self-activation from MONDAY's own TTS voice** | `VoiceStateMachine` enters `speaking` state and activates an echo-suppression gate + 800ms post-speech cooldown in `WakeWordEngine`. |
| **Continuous ambient microphone spying** | Pre-activation audio runs strictly in local ring buffer for wake-word scoring; zero ambient audio is written to disk or sent to cloud endpoints. |
| **False activation from TV / background chatter** | Energy VAD + zero-crossing/spectral speech gate + acoustic/phonetic verification + configurable sensitivity threshold. |
| **AI hallucinating task completion** | Every tool defines a `Verifier` step (e.g., reopening generated `.xlsx` with `openpyxl` to assert sheets, formula cells, and chart objects exist). |
| **Duplicate side effects on retry/restart** | Idempotency keys per task; uncertain financial/external actions never auto-retry. |
| **Unauthorized remote device control** | Short-lived pairing codes (5-min expiry, single-use), SHA-256 hashed bearer tokens, outbound-only agent connections (no open public inbound ports), remote revocation. |
| **Secret leakage** | API keys read from env/OS keyring; never bundled into Electron renderer; audit logs redact secret patterns. |
