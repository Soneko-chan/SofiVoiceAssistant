# Sofi — voice assistant (v2, standalone repo)

Python backend (FastAPI) + Electron/Vue desktop pet voice assistant. RU and EN speech,
wake-word ("Sofi"), chat with local LLM (Ollama llama3.2), TTS = Piper (RU) + GPT-SoVITS (EN/zh/ja/ko/yue).

> Forked out of `Soneko-chan/VPet-VoiceAssistant` (C# pet) into its own repo.

## Quickstart (fresh clone)

Requirements: Python 3.9–3.12, Node.js 18+, Ollama, Git LFS not required.

```
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Then edit `backend\.env` (created from `.env.example`):

| Setting | Meaning |
|---|---|
| `SOFI_DATA_ROOT` | one folder holding `Voices\`, `Piper\`, vosk model. All other paths in `.env` are relative to it. |
| `WAKE_TOKEN` | replace the placeholder with a random string. |

Start everything:
```
powershell -ExecutionPolicy Bypass -File start_sofi.ps1
```

Self-test (services must be up):
```
backend\.venv\Scripts\python.exe backend\smoke_test.py
```

## Assets you still need (lives OUTSIDE the repo)

Point `SOFI_DATA_ROOT` at a folder containing (gitignore keeps them out of the repo):

- **whisper STT** (sherpa-onnx int8): `Voices/sherpa-onnx-whisper-small/`
  + optional `Voices/sherpa-onnx-whisper-medium/` — encoder.int8.onnx / decoder.int8.onnx / tokens.txt
  (HF: `csukuangfj/sherpa-onnx-whisper-small-int8-*`).
- **Vosk wake model**: `Voices/vosk-model-small-en-us-0.15/`.
- **Piper voices**: `Voices/en_US-amy-medium.onnx(+.json)`, `Voices/ru_RU-irina-medium.onnx(+.json)`
  + `Piper\piper.exe` (binary).
- **GPT-SoVITS v2** (extract to `vender\GPT-SoVITS\` in this repo; huge, gitignored).
  `start_api.cmd` must run with a `configs\tts_infer_cpu_v2.yaml` matching your voice weights.
- **Ollama model**: `ollama pull llama3.2:3b` (1b is auto-fallback).

First-run check: the backend logs a `MISSING ASSET PATHS` list at startup
(see `%TEMP%\VPetVoiceAssistantWeb.log`) naming whatever isn't found.

## Architecture (one line each)

- `backend/config.py` — env + `character_config.yaml`, path resolution, asset check.
- `backend/main.py` — FastAPI: /api/health, /api/chat, /api/wake/*, /api/voice.
- `backend/process/asr_func/asr_stt.py` — whisper-small + medium fallback.
- `backend/process/llm_funcs/llm_ollama.py` — Ollama client, lang enforcement, fallback 3b->1b.
- `backend/process/tts_func/tts_engine.py` — RU->Piper; others->GPT-SoVITS->Piper-en fallback.
- `backend/supervisor.py` — restart watchers (`backend|wake|sovits`), PID-locked.
- `backend/wake_process.py` — isolated Vosk wake listener -> POST /api/wake/push.
- `frontend/` — Electron + Vue, i18n ru/en, chat UI with mic meter.

## Troubleshooting

- `sovits :9880` answers 404 on `/` — normal; the server idles and compiles models on the
  first synthesis (~1–1.5 min cold; the backend pre-warms it if `GPT_SOVITS_WARMUP=1`).
- LLM down -> Sofi answers with a canned "my brain is offline" phrase instead of crashing.
- Missing models -> see `MISSING ASSET PATHS` in the log; fix `SOFI_DATA_ROOT`/`.env`.
- ffmpeg off-PATH for exotic uploads -> set `SOFI_FFMPEG` to an absolute path.
- WSH/VBS broken on this machine -> never rely on .vbs launchers; use `start_sofi.ps1`.