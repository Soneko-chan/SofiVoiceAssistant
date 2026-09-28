# 📋 Техническое задание (ТЗ): Модуль «Японский Репетитор» для голосового помощника Sofi

> Ветка: `JapaneseTeacher`. Направление: **японский + английский** (русский НЕ используется).
> TTS озвучивает только японскую часть; разбор ошибок — английским текстом.

## 🎯 Цель
Дать пользователю возможность практиковать разговорный японский с Sofi: диалог,
исправление ошибок в реальном времени и объяснение грамматики на английском.

## 🛠 Технический стек (адаптирован под текущий проект)
*   Язык: Python (FastAPI, тот же бэкенд).
*   STT: существующий `sherpa-onnx whisper` (+ расширить поддержку языка `ja`).
*   LLM: локальный Ollama (яп.-совместимая модель) — либо OpenAI API (по выбору, см. план).
*   TTS: GPT-SoVITS v2 (голос Sofi, `text_language=ja`) — японскую реплику озвучивает она.
*   UI: Electron-фронтенд — режим-переключатель «Tutor» в панели чата.

## ⚙️ Функциональные требования
1.  **Ввод/STT** — активация режима переключателем в UI (опц.: голосовой командой),
    запись с микрофона, транскрибация японской речи (`lang=ja`).
2.  **LLM** — системный промпт репетитора (ниже), структурированный ответ:
    японская реплика + разбор ошибок на English + вопрос-продолжение на японском.
3.  **TTS/вывод** — озвучивается ТОЛЬКО японская часть; текст (японский + разбор) в чат.

## 🧠 Системный промпт (адаптация: язык разбора — English)
```text
You are a friendly and encouraging Japanese language tutor assisting an English speaker.
The user is practicing speaking Japanese with you. Their current level is N4 (intermediate beginner).

Rules:
1. ALWAYS reply in Japanese for the conversational part. Keep sentences short and natural.
2. If the user makes a grammatical, vocabulary, or particle error, you MUST correct them.
3. Format your response EXACTLY like this:
   [JAPANESE_REPLY]: (natural reply in Japanese)
   [CORRECTION]: (explain mistakes briefly and clearly in ENGLISH. If no mistakes, write "No mistakes, great job!")
   [QUESTION]: (follow-up question in Japanese to keep the conversation going)
4. Use simple kanji (N5-N4) or hiragana/katakana; add furigana (reading) in brackets for harder words.
   The user communicates in English; reply to any English meta-questions in English.
```

## 🗺 Сценарий
1. Пользователь включает режим Tutor (и/или говорит «Давай попрактикуем японский»).
2. Sofi: «Sure! What do you want to talk about today?» (озвучка яп./англ.).
3. Пользователь говорит по-японски в микрофон (допустим, с ошибкой в частице).
4. Sofi: озвучивает японскую реплику голосом + выводит в чат: твой ответ /
   разбор ошибок (EN) / вопрос-продолжение.
5. Выход из режима — фраза «Хватит/Stop» или переключатель.

## 🚀 План разработки
### Этап 1: MVP (текст, без голоса)
- [ ] `backend/japanese_tutor.py`: промпт, запрос к LLM, парсинг [JAPANESE_REPLY]/[CORRECTION]/[QUESTION].
- [ ] Отдельная история диалога репетитора (файл, cap N turns).
- [ ] Консольный/текстовый прототип проверки.
### Этап 2: Голос
- [ ] `asr_stt`: поддержка `lang=ja`.
- [ ] `tts_engine`: маршрут `ja` → GPT-SoVITS (уже есть), синтез только японской части.
- [ ] Endpoint `/api/tutor` (или `mode` в `/api/chat`): audio → текст → репетитор → {ja_text, correction, question}.
### Этап 3: Интеграция в UI
- [ ] Переключатель режима в панели чата (Tutor on/off), отображение японского + разбора (EN).
- [ ] Озвучка только японского блока; статусы записи/ожидания.
- [ ] Выход из режима по «stop/хватит» или переключателю.
### Этап 4: Улучшения
- [ ] Сохранение уроков в файл (для повторения). [ ] Выбор уровня (N5/N4/N3).
- [ ] Проверка произношения/сессий. [ ] Больше моделей LLM для качества.

## 🔮 Будущее: третий модуль SmartAssistant (зафиксированная цель)
Отдельная ветка/модуль `SmartAssistant` — полноценный помощник уровня опенсорсных агентов
(наравне с opencode/CLI-ассистентами): умеет помогать с кодом, давать инструкции, отвечать
на технические вопросы как «мозг» на равных. НЕ в текущую ветку JapaneseTeacher.

- **Идея версионирования моделей** (пожелание пользователя): каждая версия-дистрибутив пинит
  свою, наиболее подходящую модель, а не общий список:
  - `tutor` (эта ветка) → qwen2.5:7b только (мощная, японский + формат разбора).
  - `base` (обычный разговорный питомец) → qwen3:4b только (быстрая болтовня).
  - `SmartAssistant` → своя тяжёлая кодинг-модель (Qwen2.5-Coder / её преемник), добавлять
    инструменты (выполнение команд, файлы, веб) как у открытых агентов.
- Механика `SOFI_EDITION` в `backend/config.py` уже заложена под это.

## ✅ Сделано в ходе полировки «базовых функций» (после ТЗ выше)
- Мозг всегда горячий: `OLLAMA_KEEP_ALIVE=-1` + warmup при старте (`ensure_ollama` сам
  запускает ollama serve после ребута). First reply мгновенный; память освобождается при
  закрытии питомца (`/api/shutdown`).
- GPT-SoVITS авто-сон: `SOVITS_IDLE_SLEEP_MIN` (по умолч. 15 мин) → супервизор sovits
  тащится tree-kill'ом (−3.5 GB), ленивый re-spawn через WMI на запрос EN/ja/zh/ko/yue.
  Голос НЕ меняется (`sovits_service.py`).
- VAD ранняя остановка записи (`frontend/src/mic.js`): ~1 с тишины после речи — обмены
  быстрее фиксированных 8-12 с.
- Protection от двойного нажатия enter в чате; таймаут чата 240 с вместо 600000 мс.

## ⚠️ Проблемы и решения
- Whisper может плохо слышать японскую речь → инструкция в промпте: «если фраза
  бессмысленна — попроси повторить».
- Латентность → быстрая модель LLM; TTS(nov) только японской части.
- TTS не должен читать разбор → в TTS уходит только JAPANESE_REPLY.
- Слабый яп. у llama3.2:3b → поставить яп.-модель в Ollama ИЛИ OpenAI API.