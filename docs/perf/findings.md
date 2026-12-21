# MONDAY Performance Diagnosis Findings (`before` baseline)

Measured on Windows 11 (16 logical CPUs) running real Electron (`apps/desktop`) + Python backend (`uvicorn app.main:app`) + `worker_rpc.py` using `scripts/measure_idle.py` (120 s per state, 1 Hz sampling), `py-spy` (60 s @ 50 Hz = 1,014 samples), `app.getAppMetrics()`, and Chromium `contentTracing` (10 s recording).

## 1. Baseline Resource Measurements (120 s each)

| State | Avg Proc Count (Peak) | Total Avg CPU % (Sys) | Total Peak CPU % (Sys) | Total Avg RAM (WS MB) | Total Peak RAM (WS MB) | Backend Avg CPU / RAM | Worker Avg CPU / RAM | Electron Avg CPU / RAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| (a) `tray` (hidden) | 11.3 (15) | **11.30%** | 79.99% | **1656.1 MB** | 3247.7 MB | 9.55% / 795.0 MB | 4.96% / 824.1 MB | 0.56% / 642.1 MB |
| (b) `dashboard` | 10.8 (14) | **18.17%** | 81.56% | **1709.0 MB** | 3733.4 MB | 16.02% / 837.3 MB | 5.65% / 886.1 MB | 0.69% / 633.2 MB |
| (c) `notifications` | 10.7 (14) | **11.47%** | 91.32% | **1630.7 MB** | 3845.2 MB | 9.80% / 810.1 MB | 5.95% / 891.0 MB | 0.50% / 633.3 MB |
| (d) `calendar` | 10.5 (14) | **13.95%** | 83.48% | **1595.9 MB** | 2595.3 MB | 12.67% / 820.5 MB | 5.91% / 889.2 MB | 0.44% / 633.9 MB |

## 2. `py-spy` Top Functions (`before_pyspy.json`, 60 s idle, 1,014 samples)

- **Top Inclusive:**
  - `504` samples (`49.7%`): `SemanticCapabilityIndex.start_background_warmup.<locals>._warm` (`tools/registry.py:123`) -> imports `sentence_transformers` (`25.0%`) -> `transformers` (`22.5%`) + `torch`
  - `948` samples (`93.5%`): background `Thread._bootstrap`
- **Top Self-Time:**
  - `89` hits (`8.8%`): `torch.nn.modules.linear.Linear.forward`
  - `68 + 54` hits (`12.0%`): `ntpath.realpath` / importlib module loading
  - `29` hits (`2.9%`): `onnxruntime.capi.onnxruntime_inference_collection.Session.run` (Whisper / VAD)
  - `29` hits (`2.9%`): `GlobalShortcutMonitor._poll_loop` (`desktop/windows_native.py:533`, `time.sleep(0.025)`)
  - `23` hits (`2.3%`): `faster_whisper.feature_extractor.FeatureExtractor.__call__`
  - `17 + 13` hits (`3.0%`): `asyncio.proactor_events.BaseProactorEventLoop._write_to_self` + `websockets.PerMessageDeflate.encode` (20 Hz WebSocket telemetry frames)

## 3. Chromium `contentTracing` & `app.getAppMetrics()` (`before` Electron)

- **Process count (10–15 total):** Electron eagerly creates **3 separate renderer processes** (`Tab` x3: `workspace` ~101 MB, `island` ~97 MB, `sidepanel` ~91 MB) plus `Browser` (~100 MB), `GPU` (~128 MB), and `Network Service` (~58 MB) — ~575 MB before opening sidepanel or any interaction.
- **`backgroundThrottling: false` on all windows** (`electron/main.cjs:152, 289, 351, 387`) prevents Chromium from throttling timers or `requestAnimationFrame` when windows are hidden or idle.
- **`contentTracing` (10 s dashboard sample, 23,602 events):**
  - `toplevel:ThreadControllerImpl::RunTask`: `10,750.04 ms` across `6,032` tasks
  - `gpu:WinVSyncProvider::GetVSyncIntervalIfAvailable`: `668.23 ms` across `1,132` VSync wakes
  - `v8:v8.callFunction`: `432.60 ms` across `1,020` calls (`~102/sec`)
  - `base,toplevel:IOHandler::OnIOCompleted`: `3,931` events (WebSocket bursts + IPC)

## 4. Likely Causes Confirmed vs Ruled Out

1. **Confirmed — Heavy models eagerly loaded & kept resident when unused:**
   - `TunedCommandRouter.start()` (`main.py:524`) spawns `worker_rpc.py` on startup (`824–891 MB` WS avg, peak `2,384 MB`, `5–6%` system CPU continuously).
   - `SemanticCapabilityIndex.start_background_warmup()` (`main.py:517`, `registry.py:123`) eagerly imports `sentence_transformers` + `transformers` + `torch` and loads 103 weight tensors (`49.7%` of `py-spy` samples; +400 MB RSS in `python_backend`).
   - `WindowsVoiceListenerDaemon` eagerly starts continuous mic capture + `Faster-Whisper` model load on startup even in standby.
2. **Confirmed — Tight polling loops & unthrottled WebSocket telemetry:**
   - `GlobalShortcutMonitor._poll_loop` (`windows_native.py:533`) polls `GetAsyncKeyState` at `40 Hz` (`time.sleep(0.025)`) and polls foreground window every `0.35 s`.
   - `WindowsVoiceListenerDaemon._audio_loop` emits `audio_level` WebSocket frames at `20 Hz` even in standby, waking all 3 renderers (`PerMessageDeflate.encode` + `v8.callFunction` + `AIVoiceOrb` `requestAnimationFrame`).
   - `NotificationIntelligenceService._background_monitor_loop` polls Downloads & Reminders every `15 s` instead of directory watch events / next-due timers.
3. **Confirmed — Electron eager hidden windows + disabled throttling + continuous Orb rAF:**
   - `sidePanelWindow` created eagerly on startup (`main.cjs:451`) despite being hidden (`show: false`).
   - `backgroundThrottling: false` set on every window (`main.cjs`).
   - `AIVoiceOrb` runs continuous `requestAnimationFrame` in `island` and hidden tabs even in idle/standby.
4. **Ruled Out — Event-wait loops (`orchestrator._watch_permission_prompts`, `notif_service._speech_coordinator_loop`):**
   - Both block cleanly on `asyncio.Queue.get()` with zero idle CPU cost.
5. **Confirmed — App discovery on startup (`_warm_vocab` -> `discover_all_apps()`):**
   - Spikes CPU once at startup scanning Registry/Start Menu shortcuts; caching discovered apps avoids repeat scans.
6. **Confirmed — Hidden second `SentenceTransformer` load (`HumanTuningEngine._get_embedder()` + `App.tsx`):**
   - `App.tsx` previously called `getAiTuning()` unconditionally on startup from both `workspace` and `island` windows, triggering `HumanTuningEngine.evaluate_tuning_benchmark()` which loaded `sentence_transformers` / `torch` / `BertModel` (`94.4%` of secondary `py-spy` samples) even in idle tray mode.

---

## 5. Fixes Applied & Before / After Comparison (`after` 120 s each, `Balanced` mode)

| State (120 s avg) | Before Avg CPU % | After Avg CPU % | Before Avg RAM (WS MB) | After Avg RAM (WS MB) | Before Peak CPU / RAM | After Peak CPU / RAM | Target |
|---|---:|---:|---:|---:|---:|---:|---|
| (a) `tray` (hidden) | 11.302% | **0.267%** | 1656.1 MB | **567.2 MB** | 79.99% / 3247.7 MB | **2.42% / 586.7 MB** | `< 2%` CPU, `< 600 MB` RAM (**PASS**) |
| (b) `dashboard` (open) | 18.169% | **0.562%** | 1709.0 MB | **809.9 MB** | 81.56% / 3733.4 MB | **20.09% / 849.6 MB** | `< 5%` CPU (**PASS**) |
| (c) `notifications` (open) | 11.471% | **0.548%** | 1630.7 MB | **804.7 MB** | 91.32% / 3845.2 MB | **16.64% / 812.2 MB** | `< 5%` CPU (**PASS**) |
| (d) `calendar` (open) | 13.945% | **0.141%** | 1595.9 MB | **656.8 MB** | 83.48% / 2595.3 MB | **1.55% / 666.6 MB** | `< 5%` CPU (**PASS**) |

### `py-spy` Top Functions (`after_pyspy.json`, 60 s idle)

- **Total samples dropped from `1,014` -> `50` (95% sample reduction):**
  - `32.0%` (`16` hits): `threading.Condition.wait` (`Queue.get` blocked cleanly)
  - `30.0%` (`15` hits): `asyncio.windows_events.IocpProactor._poll` (event loop sleeping on OS IOCP)
  - `6.0%` (`3` hits): `sounddevice` passive mic ring callback (`4.0%` callback)
  - **0 samples** in `torch`, `transformers`, `onnxruntime`, `Linear.forward`, `GlobalShortcutMonitor._poll_loop`, or `websockets.PerMessageDeflate.encode`.

### Chromium Tracing (`after_tray_chromium_trace.json`, 10 s idle)

- `v8:v8.callFunction`: dropped from **1,020 calls (`432.60 ms`) -> 0 calls in top 15**.
- `cc,benchmark:MainFrame.Draw`: `10` draws total (`2.54 ms` across 10 s).
- `base,toplevel:IOHandler::OnIOCompleted`: dropped from `3,931` events -> `350` events (`8.04 ms`).
