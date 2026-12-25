# Third-party review

MONDAY keeps its own interface and original application code. The catalog icon sources are listed below.

- The commercial VoiceOS product is a behavioral reference. MONDAY retains its own interface and assets.
- The VoiceOS repository lists MIT. Its separate host and worker architecture offers an architectural comparison for isolation. Replacing MONDAY's existing speech or router stack without a measured improvement would widen the migration. [VoiceOS repository](https://github.com/AjayRajan05/VoiceOS)
- OpenVoiceOS core is Apache-2.0. Its skill and plugin model could inform a future component boundary. Each optional plugin would require its own licence review. MONDAY's local speech and trained router remain in place. [OpenVoiceOS core licence](https://github.com/OpenVoiceOS/ovos-core/blob/dev/LICENSE)

The Apps catalog bundles the Canvas, Claude, Codex (OpenAI), Gmail, Google Calendar, Google Docs, Google Tasks, Jira, Linear, Notion, Obsidian, Outlook, Spotify and X icons from [Simple Icons](https://www.npmjs.com/package/simple-icons). The [CC0 license](../apps/desktop/src/features/apps/marks/LICENSE.md) covers the upstream icon collection, and the marks remain subject to their respective owners' brand rules. Only Ara and Cue retain letter fallback tiles where no standalone official brand icon asset is published.

The Google Drive connection action uses the unmodified product image published in the [Google Drive API branding guide](https://developers.google.com/workspace/drive/api/guides/branding). Google Drive is a trademark of Google LLC.

The remaining publisher-provided PNGs used for service identification were obtained from [Circleback](https://circleback.ai/apple-touch-icon.png), [Grok](https://grok.com/images/android-chrome-192x192.png), [Manus](https://manus.im/icon.png?icon.1k-e-nyr3k65n.png) and the [Slack website](https://a.slack-edge.com/9cc0056/img/icons/favicon-32.png). Each mark belongs to its respective owner.

Optional local media resolution uses `yt-dlp` ([Unlicense](https://github.com/yt-dlp/yt-dlp/blob/master/LICENSE)) strictly in metadata search mode (`--dump-single-json --flat-playlist`) to look up the top video ID for YouTube browser playback without downloading media.


## Android & Speech Research Additions (2026-12-25)

| Project | Licence | Decision | Notes |
|---|---|---|---|
| `k2-fsa/sherpa-onnx` | Apache-2.0 | **Adopt (architecture/SDK)** | On-device ASR, Silero VAD, keyword spotting, and TTS for Android; verify individual bundled model licences. |
| `snakers4/silero-vad` | MIT | **Adopt** | Lightweight VAD for trimming & empty-audio skip. |
| `zachlatta/freeflow` | MIT | **Study (adopted patterns)** | Context-aware cleanup, per-step timeouts, Edit Mode concepts. |
| `nishant-Tiwari24/notype` | MIT | **Study (adopted patterns)** | Groq STT + LLM cleanup + 429 cooldown + clipboard restore. |
| `dscripka/openWakeWord` | Apache-2.0 (code) / CC BY-NC-SA 4.0 (models) | **Study / optional** | Pretrained models are non-commercial (`CC BY-NC-SA 4.0`); use custom/Apache-2.0 models for commercial distribution. |
| `j3soon/whisper-to-input` | **GPL-3.0** | **Skip code (study UI concept only)** | Copyleft GPLv3; reimplemented MONDAY IME from scratch in Kotlin. |
| `supabase-community/supabase-kt` | MIT | **Adopt** | Official Kotlin Multiplatform Supabase SDK (Ktor + kotlinx.serialization). |
| `ggml-org/whisper.cpp` | MIT | **Benchmark candidate** | Alternative on-device Whisper runtime for Android JNI if needed alongside `sherpa-onnx`. |
| `alphacep/vosk-api` | Apache-2.0 | **Benchmark candidate** | Offline Hindi/English fallback option. |
