# Sofi — Web/Desktop Voice Assistant Pet — Session Reference

Structured reference distilled from the original prompt + verified environment facts
+ deep-study of the `riko_project` (base codebase we build on).
Project root: `D:\SofiVoiceAssistant\` (OUTSIDE the original VPet git repo).
Riko reference clone: `D:\SofiVoiceAssistant\reference\riko_project` (keep in-repo for consulting; gitignore the clone inside the final repo).

---

## 1. Iron rules (source protection)

- Source repo: `D:\SonekoPet\VPet-Simulator.Windows` and everything under `D:\SonekoPet` is **READ-ONLY**.
  Copy assets out, NEVER modify/delete/move originals.
- Character assets (mod\0000_core, images, fonts, voice models) are remove-protected by AGENTS.md.
- Models (.onnx, .gguf, whisper/vosk trees, `Voices/`, `Models/`, `Piper/`) are gitignored — reference via absolute paths, do not copy into the repo.

## 2. Verified environment (2026-09-19)

| Item | Value |
|---|---|
| Python | 3.14.5 (`python` on PATH), pip 26.2.1 |
| Node / npm | v20.18.1 / 10.8.2 |
| Ollama (running) | `llama3.2:3b` (2.0 GB), `llama3.2:1b` — **qwen2.5:3b NOT installed** → `ollama pull qwen2.5:3b` or fall back to llama3.2:3b |
| LLM GGUF (in-process, optional for later) | `D:\SonekoPet\Models\qwen2.5-3b-instruct-q4_k_m.gguf`, `qwen2.5-1.5b-instruct-q4_k_m.gguf` |
| Whisper (sherpa-onnx format, int8) | `Voices\sherpa-onnx-whisper-medium\`, `Voices\sherpa-onnx-whisper-small\` (encoder/decoder int8.onnx + tokens.txt) |
| Vosk wake-word | `Voices\vosk-model-small-en-us-0.15\` |
| Piper | `Piper\piper.exe` + `ru_RU-irina-medium.onnx(.json)`, `en_US-amy-medium.onnx(.json)` in `Voices\` |
| Live2D files (.moc3/.model3.json) | **NONE exist** → use PNG-frame Canvas fallback (see §4) |

## 3. riko_project study (BASE CODEBASE — build on this)

Repo: `https://github.com/rayenfeng/riko_project` (MIT, 1.1k★). Tested on **Python 3.10, Windows>10 / Linux Ubuntu**. Local clone: `reference\riko_project`.

### 3.1 What it IS
Terminal-only loop app. Pipeline (README + `server/main_chat.py`):
```
push-to-talk mic (ENTER to start/stop) → Faster-Whisper ASR → OpenAI LLM (with saved history)
→ GPT-SoVITS TTS (external server :9880) → play wav (sounddevice) → cleanup audio/ folder
```

### 3.2 File-by-file findings (VERIFIED by reading source)

| File | Content & key reusable details |
|---|---|
| `server/main_chat.py` | Main `while True` loop. `WhisperModel("base.en", device="cpu", compute_type="float32")`. `audio/` folder for temp wavs; uuid filenames; deletes all `audio/*.wav` after play. Uses `soundfile` for duration. |
| `server/process/asr_func/asr_push_to_talk.py` | `record_and_transcribe(model, output_file, samplerate=44100)`: `sd.rec(int(60*samplerate), samplerate, channels=1, dtype='float64')` → `input()` stop → `sd.stop()` → `sf.write` → `model.transcribe(file)` → `" ".join(seg.text for seg in segments)`. **Proves sounddevice+soundfile+faster-whisper work on Windows.** |
| `server/process/llm_funcs/llm_scr.py` | OpenAI `client.responses.create()` (BETA `responses` API, NOT chat.completions). Config from YAML: `OPENAI_API_KEY`, `history_file`, `model`, `presets.default.system_prompt`. **History pattern to reuse**: `load_history()` (json array, seeded with system prompt) → append user `{"role":"user","content":[{"type":"input_text","text":...}]}` → append assistant reply → `save_history()`. `HISTORY_FILE=chat_history.json`. |
| `server/process/tts_func/sovits_ping.py` | **EXACT GPT-SoVITS payload (resolves earlier doubt)**: `POST http://127.0.0.1:9880/tts`, JSON `{"text", "text_lang", "ref_audio_path", "prompt_text", "prompt_lang"}` → `response.content` = wav bytes → write file. `play_audio()` = `sf.read` + `sd.play` + `sd.wait()`. Timed test in `__main__`. |
| `character_config.yaml` | Single YAML → personality + servers. `OPENAI_API_KEY`, `history_file`, `model`, `presets.<name>.system_prompt` (Riko = "snarky anime girl... refer to user as senpai"), `sovits_ping_config` (langs, `ref_audio_path` → `character_files/main_sample.wav`, `prompt_text`). |
| `character_files/main_sample.wav` | Reference voice sample for GPT-SoVITS cloning. Sofi needs its own `samples/` when GPT-SoVITS is used. |
| `client/` | EMPTY (`still_in_development.txt`). GUI/web is their TODO — this is where our Vue/Electron frontend slots in. |
| `requirements.txt` | Heavy GPT-SoVITS-server deps (torch, librosa, funasr, tensorboard, gradio, etc.) — for running GPT-SoVITS itself. |
| `extra-req.txt` | LIGHT pipeline deps: `faster-whisper`, `sounddevice`, `openai`. |
| `install_reqs.sh` | `pip install uv`; torch cu126 pin; `uv pip install -r extra-req.txt --no-deps`; then full requirements; downloads nltk tagger+cmudict. |

### 3.3 What we ADOPT (riko → Sofi)

1. **Modular pipeline layout** `server/process/{asr_func, llm_funcs, tts_func}` → we use `backend/process/asr_func/, llm_funcs/, tts_func/`.
2. **faster-whisper as STT** (rike-proven on Windows; matches original prompt). `WhisperModel` warmed once at startup; model `small` or `medium.en` (riko used `base.en` float32; we use int8 to save RAM). Reuse `;[segment.text]` join.
3. **YAML-based personality config** `character_config.yaml` — system_prompt, model resolution list, history file, TTS block. (Sofi adds `.env` for absolute model PATHS, since riko hardcodes paths and we must stay portable-ish.)
4. **JSON chat-history persistence** pattern (`chat_history.json` load/append/save) — keep, but only persist across app lifetime + slimmed (cap to last N turns to bound context).
5. **GPT-SoVITS client** (`sovits_ping.py`) — reuse EXACT payload/endpoint as the **PRIMARY** TTS path. `ref_audio_path` must point to a Sofi voice sample → place at `backend/samples/sofi_ref.wav` (temporary placeholder = riko `character_files/main_sample.wav`; user should record Sofi's real voice — voice identity).
6. **Multiple presets** idea from YAML (`presets.default`) — Sofi will have `presets.sofi` (RU/EN, "senpai", snarky-cute per spec).

### 3.4 What we REPLACE / EXTEND (riko → Sofi)

| Riko | Sofi |
|---|---|
| OpenAI GPT (paid API) | **Ollama local** `/api/generate` (qwen2.5:3b → llama3.2:3b → llama3.2:1b), openai-compatible client optional |
| Terminal push-to-talk (ENTER) | Web mic (MediaRecorder) → `/api/chat` multipart wav; keep sounddevice routine for local wake-word |
| No wake word | **Vosk** wake "Sofi/Софи" (N-best=10) + Push-to-talk fallback |
| GPT-SoVITS as only TTS | **GPT-SoVITS PRIMARY** (anime voice-clone via `ref_audio_path`+`prompt_text`) + **Piper auto-fallback** (timeout/error) |
| No lip-sync / visuals | `lip_sync.py` (numpy RMS) + Canvas pet frames |
| Terminal app | FastAPI (`/api/health`, `/api/chat`, `/api/wake/poll`) + Vue3 + Electron |
| `audio/` temp on disk | In-memory bytes + base64 to frontend; temp files in `%TEMP%` only |

### 3.5 Dependency lesson (split reqs like riko)
- **Light runtime** (ours): `fastapi uvicorn python-multipart python-dotenv PyYAML numpy sounddevice soundfile sherpa-onnx requests vosk` (requirements.txt, verified 3.11 venv). Piper = prebuilt exe, no pip. DP/faster-whisper dropped in favor of local sherpa-onnx offline models.
- **Heavy/optional** (piper bins + GPT-SoVITS server http only — no server deps needed here since GPU-SoVITS runs externally on :9880). Piper = prebuilt exe, no pip.

## 4. Key decisions (deltas from original prompt)

1. **No Live2D** → `PetSprite.vue`: Canvas player replaying VPet PNG frames with the C# sprite convention.
2. **Pet sprite format** (discovered): `mod\0000_core\pet\vup\<Dir>\<Sub>\<Name>_<idx>_<dur_ms>.png`
   - Idle loops: `pet\vup\Default\Nomal\{1,2,3}\_NNN_<dur>.png`
   - Talking: `pet\vup\Say\Self\{A,B_1,B_2,B_3,C}\` → mouth-open frames → free lip-sync.
   - Copy `Default\*` + `Say\Self\*` → `frontend\src\assets\pet\`.
3. **STT = sherpa-onnx OfflineRecognizer** (local int8 `small`, offline, zero download; whisper quality equal to faster-whisper — same OpenAI weights). Per-language recognizers cached: `language` = ru/en/auto from `/api/chat` `lang` hint. For better RU, point `.env` `WHISPER_STT_*` at `sherpa-onnx-whisper-medium`.
4. **TTS = GPT-SoVITS PRIMARY** (user decision 2026-09-19). Zero-shot anime voice-clone via riko's exact endpoint/payload (`POST {GPT_SOVITS_URL}/tts`, `{text, text_lang, ref_audio_path, prompt_text, prompt_lang}`). Voice identity = `samples/sofi_ref.wav` + `prompt_text`. **Piper = always-on automatic fallback** (timeout/HTTP-error → bet/hour). Architecture is written GPT-SoVITS-first from the start so NO rework later.
5. **Python 3.14 wheel risks**: `pyaudio` avoided → `sounddevice`+`soundfile` (riko path). numpy-RMS lip-sync (no librosa).
6. **LLM = Ollama**: model auto-detect order `qwen2.5:3b` → `llama3.2:3b` → `llama3.2:1b`.
7. **Personality in YAML** (`character_config.yaml`, riko pattern) + paths in `.env` (no hardcoded `D:\` in code — riko's lesson: hardcoded paths break).

## 5. Architecture (target tree, riko-inspired)

```text
D:\SofiVoiceAssistant\
├─ REFERENCE.md                     # this file
├─ README.md
├─ .gitignore                       # reference/riko_project, Voices/, Models/, Piper/, *.onnx, *.gguf, *.wav, node_modules, dist, __pycache__, .venv
├─ reference\riko_project\          # riko clone (consult-only)
├─ backend\
│  ├─ main.py                       # FastAPI app, CORS, /api/health, /api/chat, /api/wake/poll
│  ├─ character_config.yaml         # personality presets, model list, history file, sovits config
│  ├─ .env                          # absolute model paths, TTS_BACKEND, OLLAMA_URL
│  ├─ config.py                     # loads .env + yaml; resolves all paths
│  ├─ process\                      # = riko's server/process/
│  │  ├─ asr_func\
│  │  │  ├─ asr_fasterwhisper.py    # WhisperModel warm + transcribe(wav_bytes)->text
│  │  │  └─ wake_vosk.py            # Vosk "Sofi/Софи" N-best=10; local mic (sounddevice)
│  │  ├─ llm_funcs\
│  │  │  └─ llm_ollama.py           # /api/generate client, history load/append/save (riko pattern), sys prompt from yaml
│  │  └─ tts_func\
│  │     ├─ tts_engine.py            # resolve(tts) dispatch: gptsovits PRIMARY -> piper FALLBACK (auto)
│  │     ├─ tts_piper.py             # Piper subprocess streaming -> wav bytes (fallback)
│  │     └─ sovits_ping.py           # GPT-SoVITS client (exact riko payload) = PRIMARY
│  ├─ lip_sync.py                   # numpy RMS envelope -> [{t, mouth_open}]
│  ├─ requirements.txt              # light runtime deps only
│  └─ samples\sofi_ref.wav          # Sofi voice reference for GPT-SoVITS (voice identity) — REQUIRED
├─ frontend\                        # Vue 3 + Vite
│  ├─ src\
│  │  ├─ main.js / App.vue
│  │  ├─ components\
│  │  │  ├─ PetSprite.vue           # Canvas frame player + blink + talk-mode lip-sync
│  │  │  ├─ ChatWindow.vue
│  │  │  ├─ VoiceButton.vue         # push-to-talk + wake indicator
│  │  │  └─ SettingsPanel.vue       # lang, volume, alwaysOnTop, quit
│  │  └─ assets\pet\                # COPIED frames (Default\*, Say\Self\*)
│  └─ electron\{main.js,preload.js} + package.json scripts
└─ scripts\                         # copy_pet_assets.ps1, setup.ps1, run.ps1
```

## 6. Backend file spec

### config.py
- Load `.env` (python-dotenv) + `character_config.yaml` (yaml). `BASE = Path(__file__).resolve().parent`.
- Resolve: `VOSK_DIR`, `PIPER_BIN` (`%(SONEKO_HOME)\Piper\piper.exe`), `PIPER_VOICE_RU`, `PIPER_VOICE_EN`, `WHISPER_MODEL` (faster-whisper size), `OLLAMA_URL` (`http://localhost:11434`), `LLM_MODEL_ORDER`, `GPT_SOVITS_URL` (`http://127.0.0.1:9880`), `SOVITS_*` (from `character_config.yaml` `sovits_ping_config`). No OFF switch: GPT-SoVITS first, Piper auto-fallback.
- Log: `%TEMP%\VPetVoiceAssistantWeb.log` (rotating).

### asr_func/asr_fasterwhisper.py
- `WhisperModel(size, device="cpu", compute_type="int8")` warmed at startup (small; medium.en if env). `transcribe(pcm_wav_bytes)` → text via segment join (riko pattern). Guard <2 chars → empty.
### asr_func/wake_vosk.py
- Vosk model dir from config; `KaldiRecognizer(16k)`; N-best=10; triggers on "sofi"/"софи"; return remainder as command hint.
### llm_funcs/llm_ollama.py
- `detect_model()`: GET `{OLLAMA_URL}/api/tags`, pick first of LLM_MODEL_ORDER. `llm_response(user_input)` mirrors riko: load history (json) → append user → POST `/api/generate` `{model, prompt=SYSTEM+history, stream:false}` → append assistant → save history (cap last 20 turns). SYSTEM from `presets.sofi.system_prompt` (RU/EN, "сенпай", short replies).
### tts_func/sovits_ping.py (PRIMARY)
- riko's `sovits_gen` contract kept: `POST {GPT_SOVITS_URL}/tts` `{"text","text_lang","ref_audio_path","prompt_text","prompt_lang"}` ← from `sovits_ping_config` in yaml → returns wav bytes (no disk). `text_lang`/`prompt_lang` by detected lang or fixed auto.
### tts_func/tts_piper.py (FALLBACK)
- Subprocess `piper.exe --model <voice>.onnx --output_raw` → int16 PCM → pack WAV(16k mono). Voice by lang: ru→`ru_RU-irina-medium.onnx`, en→`en_US-amy-medium.onnx`. Timeout 60s.
### tts_func/tts_engine.py
- `synthesize(text, lang) -> wav_bytes`: always try **GPT-SoVITS first** (timeout 12 s), on ANY exception/timeout → log + **Piper** always. GPT-SoVITS readiness probe: `GET {GPT_SOVITS_URL}/health` cached each `synthesize` (fast fail before POST). tts reported by `get_active_backend()` for `/api/health`.
### lip_sync.py
- numpy-only RMS, window 20–40 ms, log-normalized → `[{t, mouth_open 0..1}]`.
### main.py
- CORS: `http://localhost:5173`, `file://`, `app://`.
- `GET /api/health` → `{"status":"ok","model":...,"tts":backend}`.
- `POST /api/chat` (multipart audio+lang): temp wav → ASR → <2 chars → canned «Не расслышала, сенпай~» → LLM → TTS → lip_params → `{"user_text","assistant_text","audio_base64","lip_params"}`; `finally` cleanup; global try/except → log + `500`.

## 7. API contract (frontend ⇄ backend)

```json
POST /api/chat   (multipart: audio=<wav 16k mono>, lang="ru"|"en"|"auto")
→ 200 {"user_text":"...","assistant_text":"...","audio_base64":"data:audio/wav;base64,...","lip_params":[{"t":0.0,"mouth_open":0.5},...]}
   (short/empty text) same shape, canned reply, audio_base64:""
GET /api/health → {"status":"ok","model":"llama3.2:3b","tts":"piper"}
GET /api/wake/poll → {"woken":true,"command":"..."}
```

## 8. Build & run sequence (this session)

```powershell
# 0. copy pet sprites
./scripts/copy_pet_assets.ps1        # Default\*, Say\Self\* -> frontend\src\assets\pet\

# 1. backend (python -m venv .venv; activate)
pip install -r requirements.txt      # fastapi uvicorn python-multipart python-dotenv PyYAML
                                     # numpy sounddevice soundfile faster-whisper vosk requests
uvicorn main:app --port 8000 --reload
# sanity: Invoke-RestMethod http://localhost:8000/api/health

# 2. frontend
cd frontend; npm create vite@latest . -- --template vue; npm i; npm i -D electron; npm run dev

# 3. desktop
npm start     # electron loads :5173
```

## 9. Accept checklist

| # | Check | Expect |
|---|---|---|
| 1 | `GET /api/health` | `{"status":"ok",...}` |
| 2 | Wake "Sofi/Софи" | indicator lights / auto-listen |
| 3 | Voice cmd RU | correct transcript in chat |
| 4 | Voice cmd EN | correct transcript in chat |
| 5 | TTS reply | GPT-SoVITS anime voice (primary); Piper voice if GPT-SoVITS down — both audible |
| 6 | Lip-sync | mouth frames follow lip_params/audio RMS |
| 7 | Idle/blink | Default/Nomal loop + periodic blink |
| 8 | Transparent window | desktop visible through Electron |
| 9 | AlwaysOnTop | over other windows |
| 10 | Click-through | transparent areas pass clicks |

## 10. Pitfalls / watch-outs

- Never write into `VPet-Simulator.Windows\mod\0000_core` (AGENTS.md).
- faster-whisper: int8 on CPU; if `small` download slow → `medium.en` only if RAM ≥ 16 GB.
- Vosk wake on local mic uses sounddevice; if port busy in browser (Electron) → wake runs server-side only.
- Piper raw int16 sample rate per voice; read `<voice>.onnx.json` for true rate when building wav header.
- GPT-SoVITS is PRIMARY TTS: `GET {GPT_SOVITS_URL}/health` probe before each synth (fast fail), 12 s POST timeout, then Piper fallback. If server is simply not running → every reply uses Piper (no crash).
- GPT-SoVITS server REQUIRES its own Python 3.10/3.11 (NOT 3.14) and two HuggingFace model downloads (GPT-SoVITS v2 base). See §11.
- Python 3.14: if `faster-whisper`/`ctranslate2` or `sounddevice` wheels missing → create 3.12 venv instead (rikro tested 3.10; safest 3.11/3.12).
- Electron CSP: allow mic + localhost:5173 + http://localhost:8000 in dev.
- `import.meta.glob` eager for ~200 frames; keep frames lean to avoid Vite asset bloat.
- riko hardcodes paths (`ref_audio_path`, `character_config.yaml` cwd-relative) — Sofi must load config via `Path(__file__)` + env, run uvicorn from `backend/` only.

## 12. Backend IMPLEMENTED & E2E VERIFIED (2026-09-25)

Backend lives in `backend/` (own Python 3.11 venv `backend/.venv`; run uvicorn from `backend/`).

- `main.py` — FastAPI: `GET /api/health`, `GET /api/wake/poll`, `POST /api/chat` (multipart `audio` wav + `lang` ru|en|auto). STT warmed in background thread at startup; `/api/chat` returns 503 while still warming.
- `process/` — `wav_utils.py` (decode WAV→float mono + linear resample); `asr_func/asr_stt.py` (sherpa-onnx whisper, cache per language); `asr_func/wake_vosk.py` (optional server-mic Vosk, `WAKE_ENABLED=true`); `llm_funcs/llm_ollama.py` (riko history pattern, cap `CONTEXT_TURNS`); `tts_func/sovits_ping.py` (exact riko payload); `tts_func/tts_piper.py` (subprocess `--output_raw` int16→wav at voice sample rate, utf-8 stdin); `tts_func/tts_engine.py` (**language routing**: cyrillic→Piper-ru, en/zh/ja/yue/ko→GPT-SoVITS, any sovits failure→Piper-en auto).
- `lip_sync.py` — numpy RMS → `[{t, mouth_open 0..1}]` (floor 0.15).
- `config.py` — `.env` (absolute paths, forward slashes) + `character_config.yaml` (system_prompt, presets, sovits prompt_text); rotating log → `%TEMP%\VPetVoiceAssistantWeb.log`.
- Placement: `sovits_ping_config` in YAML holds content (`prompt_text`/`prompt_lang`); absolute paths (`ref_audio_path`, model dirs, pipe binaries) live in `.env` — no `D:\` hardcoding in code.

**E2E PASS**: real RU audio → STT (small, lang=ru) → `llama3.2:3b` (replied in-character, in RU, "сенпай…Ня~") → Piper-ru synthesizes reply → JSON `{user_text, assistant_text, audio_base64, lip_params(767)}`. `/api/health` → `{"status":"ok","stt_ready":true,"model":"llama3.2:3b","tts":"piper"}`.

Curl smoke test:
`& curl.exe -s -m 280 -F "audio=@in.wav;type=audio/wav;filename=in.wav" -F "lang=ru" http://127.0.0.1:8000/api/chat`

Known limits (documented, not blockers): whisper-small RU accuracy only fair on noisy/synthetic audio (real mic speech is cleaner); switch to `medium` for RU-focused QA. Ollama first-load latency ~10-30 s for `llama3.2:3b`.

## 13. NEXT / TODO

1. End-to-end mic → wav(16k mono) → `/api/chat` → audio play + lip-sync (USER to test in the running Electron window — see §14).
2. Accept list §9 walk-through (wake word optional, gated by `WAKE_ENABLED`).
3. Re-record Sofi's real voice → replace `backend\samples\sofi_ref.wav` (must update `prompt_text` = verbatim transcript).

## 14. Frontend READY — running now (2026-09-25)

Vue3+Vite app in `frontend/` + Electron shell. **Running state right now** (USER: look at the desktop):

- Vite dev server `127.0.0.1:5173` (IPv4 only!) + Electron window (transparent, frameless, always-on-top `screen-saver`, skipTaskbar). Backend :8000 + GPT-SoVITS :9880 + Ollama also live.
- Files: `App.vue` (orchestrator), `components/PetSprite.vue` (Canvas PNG player — idle loops from `idle/1..3`, talk mode maps `lip_params.mouth_open` → talk-frame index across `talk/{A,B1,B2,B3,C}`, drag emits move-by), `ChatWindow.vue` (log + busy indicator), `VoiceButton.vue` (hold-to-talk → `startMicRecording` → 16k mono wav), `SettingsPanel.vue` (lang ru/en/auto, volume, always-on-top, click-through, backend URL). `api.js` (fetchHealth/chatWithAudio), `mic.js` (ScriptProcessor → WAV builder), `electron/main.cjs` + `preload.cjs` (`window.sapi`: quit/setTop/setPass/moveBy via IPC).
- Sprites: `scripts/copy_pet_assets.ps1` copies 78 frames (24 idle + 54 talk) from read-only `vup\`; renamed `<idx>_<dur>.png`.
- 16k WAV client-side: `AudioContext` 48k → ScriptProcessor → linear downsample → 16-bit PCM WAV blob; keyboard test path sends 0.3 s silence via `silenceWav`.
- Known: click-through is default ON; hovering the pet re-enables interactivity via `setIgnoreMouseEvents(forward:true)`. First mic use may prompt an Electron permission dialog — allow it.
- Run: `npm run dev` (vite) then `electron electron/main.cjs --dev`; prod `npm start`. Backend URL configurable in Settings (default `http://127.0.0.1:8000`).

## 11. GPT-SoVITS server setup (PRIMARY TTS — DONE 2026-09-25)

Verified constraints: no GPU (CPU-only inference), Python 3.11 installed via winget (3.14 incompatible), D:\ free 138 GB.

**INSTALLED & VERIFIED RUNNING:**
1. Python 3.11.9 (winget, `C:\Users\Soneko\AppData\Local\Programs\Python\Python311\python.exe`).
2. Repo cloned → `D:\SofiVoiceAssistant\vender\GPT-SoVITS`; venv at `vender\GPT-SoVITS\venv`.
3. Deps: torch 2.14.0+cpu + torchaudio + torchcodec 0.16.0+cpu via `--index-url https://download.pytorch.org/whl/cpu`; then repo requirements.txt (all OK incl. opencc, pyopenjtalk, funasr).
4. Models from `XXXXRT/GPT-SoVITS-Pretrained`: `pretrained_models.zip` (4.25 GB, contains v1/v2/v2Pro/v3/v4 + BERT/HuBERT + bigvgan25), `G2PWModel.zip`, `nltk_data.zip`, `open_jtalk_dic_utf_8-1.11.tar.gz`. Extracted: pretrained→`GPT_SoVITS/`, G2PW→`GPT_SoVITS/text/`, nltk→`venv/`, jtalk→`venv\Lib\site-packages\pyopenjtalk\`.
5. **CPU config**: `GPT_SoVITS\configs\tts_infer_cpu_v3.yaml` (copy with `custom: device cpu, is_half false, version v3, s1v3.ckpt + s2Gv3.pth`).
6. **Start**: `vender\GPT-SoVITS\start_api.cmd` → `python api_v2.py -c GPT_SoVITS/configs/tts_infer_cpu_v3.yaml -a 127.0.0.1 -p 9880`. Server verified: EN + RU (text_lang="auto") return real speech.
7. **Voice sample**: `backend\samples\sofi_ref.wav` = riko `main_sample.wav` placeholder (44.1k mono 8.5 s) — USER must record Sofi's real voice later.

**CRITICAL Windows gotchas (cost ~1 hour, documented for future):**
- torchaudio 2.11 defaults to **torchcodec** backend → needs **FFmpeg SHARED** (DLLs) build, NOT Gyan full_build (has only exe). Fix: `winget install BtbN.FFmpeg.GPL.Shared.9.0` → bin dir added to PATH inside `start_api.cmd`.
- Classis error: `Failed to create AudioDecoder ... Could not load libtorchcodec` → verify with `python -c "from torchcodec.decoders import AudioDecoder; AudioDecoder(<wav>)"` with ffmpeg bin on PATH.
- **Console cp1251 crashes TTS**: v3 prints Chinese (`推理`) → `UnicodeEncodeError` unless `PYTHONUTC=1`/`PYTHONIOENCODING=utf-8` (+ `chcp 65001`). Without it → partial/garbage wav (identical 1-sec clips).
- api_v2 root path: run from GPT-SoVITS dir (relative config `GPT_SoVITS/configs/...`).
- **No `/health` endpoint** → Sofi client uses GET `/` (FastAPI 404) to probe liveness, or POST probe with 400 = alive.

**PERF CAVEAT (CPU, UPDATED 2026-09-26)**: **GPT-SoVITS is now on the v2 engine** (`start_api.cmd` -> `tts_infer_cpu_v2.yaml`, s1bert25hz-5kh+v2 s2G). **Steady EN synthesis: ~4.1 s** (was ~85 s on v3). Cold first-after-reload: ~13.5 s. Quality verified by whisper regression (output == target text verbatim). Other knobs: STT = whisper-**small** (config.en `.env`), LLM = **llama3.2:1b** (~5.5 s vs 16 s for 3b) + `num_predict:110` cap. **End-to-end: EN chat ~22 s, RU chat ~13 s** (was ~370 s / ~17 s). Revert levers if ever needed: model order `.env` `LLM_MODEL_ORDER=llama3.2:3b,llama3.2:1b`, or -c tts_infer_cpu_v3.yaml.

**VERIFIED 2026-09-25 (listen checks)**: 
- **EN synthesis = clean** (whisper-transcribed the output as EXACT target text: «Hi Senpai, how are you doing today?»). Earlier "gibberish" was caused by **mismatched prompt_text** (I truncated the README text; the sample actually says the longer phrase «…kind of cute, **but just make sure this doesn't have long silences.**»). Correct rule: **prompt_text MUST equal the verbatim transcript of ref_audio** — get it by transcribing the sample with local whisper (`Voices\sherpa-onnx-whisper-small`), reuse this trick as a TTS regression check in the backend.
- **RU in GPT-SoVITS = NOT supported** (empirically confirmed: output = coughs/sighs). Root cause: `GPT_SoVITS\text\cleaner.py` `language_module_map` = `{zh,ja,en,ko,yue}` only; for any other lang it does `language="en"; text=" "` → model has nothing to say. The v3 "17 languages" claim isn't wired into this repo's phonemization. **FINAL DECISION: language routing** — GPT-SoVITS for `en/zh/ja/yue/ko`, **Piper `ru_RU-irina-medium` for RU** (RTF 0.12, ~5 s/sentence audibly OK; voice = Russian female, different from Sofi's anime voice — accepted tradeoff, revisit only if a RU-capable GPT-SoVITS text module appears). Multilingual speaker: use `text_lang` per detected script; keep `prompt_lang="en"` + EN sample.
## 15. EVENING HARDENING (2026-09-25): wake isolated, hidden supervisors, voice-by-file

- NO-VBS: Windows WSH is broken on this machine (WScript.Shell CreateObject -> "invalid property assignment") -> VBS launchers DO NOT work. Use only the pythonw supervisor below.
- VENV WRAPPER QUIRK (important): `.venv\Scripts\python*.exe` is a wrapper that relaunches the base interpreter (C:\Users\Soneko\AppData\Local\Programs\Python\Python311\python.exe) as a child -> every command appears as TWO processes (wrapper + real child). Real work happens in the base child. Never count python processes to detect duplicates; match cmdline + port instead. This explains the old "2 api_v2 / 2 uvicorn" confusion: wrappers are harmless pairs; real conflicts only happen when two separate invocations race for one port (yielded port 000 + tqdm hanging).
- Hidden supervisors (now running): `backend\supervisor.py`, launched with `backend\.venv\Scripts\pythonw.exe` (GUI subsystem -> zero windows) via Win32_Process.Create. It loops per role `backend|wake|sovits`: subprocess.Popen(cmd.exe /c ..., creationflags=0x08000000 CREATE_NO_WINDOW) -> child consoles invisible too (no flash). stdout/stderr -> `server.out.log` / `wake_process.log` / `sovits_supervisor.log` via >> redirection.
- Console-based wake_supervisor.cmd / sovits_supervisor.cmd kept only as fallback; visible-cmd launching is obsolete (that was the user's "console opens on every launch" complaint).
- STT bug fixed: sherpa-whisper language="auto" literal crashes (Invalid language: auto) -> map to "" (auto-detect). Root cause of all "backend died silently" events after warmup.
- Vosk wake crash: libvosk.dll access-violates the whole process under heavy load/mic overflow. Wake moved OUT of the API into backend/wake_process.py (own vosk+sounddevice, posts POST /api/wake/push with X-Wake-Token from .env). API now has zero vosk imports -> a wake crash can never take down chat/tz.
- Match rule: whole-word only via \bsofi\b regex to stop "sofisticated"-style false wakes. Frontend adds 15 s wake cooldown + 8 s auto-record.
- Voice from file (no mic needed): drop any audio (wav/mp3/m4a/ogg/flac/webm) into backend/samples/incoming/ -> backend watcher normalizes to 16k mono, auto-transcribes (whisper), updates samples/sofi_ref.wav + character_config.yaml prompt_text/prompt_lang, moves source to samples/done/, writes samples/voice_status.txt. fmt via soundfile (safest); convert aac/opus/webm to wav if read fails.
- New endpoints: GET /api/voice (ref/duration/prompt_text/drop_dir), POST /api/voice/ref (direct upload; same pipeline), POST /api/wake/push (internal, token-gated).
- Known: Vosk hears lots of ambient English (room audio) - logged as INFO; harmless now because of whole-word + cooldown. wake_process log: backend/wake_process.log.

