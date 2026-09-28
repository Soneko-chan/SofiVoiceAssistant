# AGENTS.md (D:\SofiVoiceAssistant)

## Rules
- Serving "Sofi" voice assistant: python backend (FastAPI) + electron/Vue frontend.
- Git repo detects `.env`, `.venv`, `node_modules/`, `frontend/dist/`, `vender/GPT-SoVITS/`,
  `Voices/`, `Models/`, `Piper/`, `backend/samples/`, `backend/.run/` — never commit them.
- External models/voices stay OUTSIDE the repo; the single root is `SOFI_DATA_ROOT`
  (in `backend/.env`). Relative paths in `.env` resolve against it. DO NOT put absolute
  machine-specific paths back into `backend/.env.example`.
- Keep the master branch working: before pushing, verify `scripts\setup.ps1` would
  succeed and `backend\smoke_test.py` passes against running services.
- This machine has NO working WSH/VBS — launch hidden services via pythonw + supervisor
  or `start_sofi.ps1` (`-ExecutionPolicy Bypass`). Never spawn a new supervisor role while
  another is alive (PID lock in `backend/.run/` prevents it).

## Build / run / test
- Start: `powershell -ExecutionPolicy Bypass -File start_sofi.ps1`
  (starts backend 8000, wake listener, GPT-SoVITS 9880, electron window).
- Bootstrap fresh clone: `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1`
  (venv + pip deps + npm ci + frontend build + .env creation).
- Smoke test (services must be up): `backend\.venv\Scripts\python.exe backend\smoke_test.py`
- Logs: `%TEMP%\VPetVoiceAssistantWeb.log` (python), `backend\server.out.log`,
  `backend\wake_process.log`, `vender\GPT-SoVITS\sovits_supervisor.log`.
- Stop roles before rebuilding: kill `pythonw.exe` supervisors / `python.exe -m uvicorn`
  / `python.exe api_v2` processes.

## Backend architecture
- `backend/config.py` — env + `character_config.yaml`, all paths resolved, missing-asset log.
  `SOFI_EDITION` pins the per-version LLM: `tutor` -> qwen2.5:7b only; `base` -> qwen3:4b (+
  tiny fallbacks). Explicit `LLM_MODEL_ORDER` in .env beats the edition default.
- `backend/main.py` — FastAPI: /api/health, /api/chat, /api/wake/*, /api/voice.
  Lifespan threads: STT warmup, LLM warmup (Ollama), TTS warmup (GPT-SoVITS), voice-drop watcher,
  sovits idle-sleep monitor. POST /api/shutdown (pet quit) unloads the model + spawns
  `shutdown_worker.py` to stop the whole stack.
- `backend/process/asr_func/asr_stt.py` — sherpa-onnx whisper-small primary, whisper-medium
  fallback when <2 chars (VAD gate in main.py keeps silence out).
- `backend/process/llm_funcs/llm_ollama.py` — Ollama generate client; lang directives (ru/en),
  mixed-word re-prompt + homoglyph sanitizers, model fallback, warmup(), ensure_ollama() (self-
  starts `ollama serve` after a reboot). `OLLAMA_KEEP_ALIVE=-1` in .env keeps the model hot for
  the whole session (freed on quit).
- `backend/process/tts_func/tts_engine.py` — RU -> Piper; en/zh/ja/yue/ko -> GPT-SoVITS
  (primary) -> Piper-en fallback.
- `backend/process/tts_func/sovits_ping.py` — exact riko payload to :9880/tts.
- `backend/process/tts_func/sovits_service.py` — GPT-SoVITS lifecycle: after
  `SOVITS_IDLE_SLEEP_MIN` minutes without use it kills the sovits SUPERVISOR tree (frees
  ~3.5 GB, the machine-independent way - the voice never changes), and lazily re-spawns it via
  WMI on the next EN/ja/zh/ko/yue synthesis.
- `backend/supervisor.py` — per-role restart watcher: `backend|wake|sovits`, PID-locked
  via `backend/.run/<role>.pid`. sovits sleep = killing THIS supervisor's tree.
- `backend/wake_process.py` — isolated Vosk wake listener posting to /api/wake/push.
- Frontend i18n: `frontend/src/i18n.js` (auto/ru/en drives UI + chat lang).
- Frontend `frontend/src/mic.js` — VAD early-stop: recording ends ~1 s after the user stops
  talking (peak-energy gate), instead of waiting out the full fixed window.

## Language rules (Sofi speaks the configured UI lang)
- ru: pure Cyrillic, never Latin look-alikes; en: pure Latin. See `_LANG_DIRECTIVES` in
  llm_ollama.py. TTS routing follows the same lang.