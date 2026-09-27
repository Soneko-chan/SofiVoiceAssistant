"""Japanese Teacher: JA+EN conversation exercise mode for Sofi (branch JapaneseTeacher).

Mode machine: idle -> "lesson" (trigger "Let's learn Japanese"/«Давай изучать японский»),
lesson -> idle ("stop"/«хватит»/ストップ). While in lesson every user turn is fed to the
tutor prompt; TTS voices ONLY the Japanese reply. Correction is delivered in English text.
"""
import json
import re
import threading

from config import TUTOR_CONTEXT_TURNS, TUTOR_HISTORY_FILE, log

MODE_IDLE = "idle"
MODE_LESSON = "lesson"

TUTOR_SYSTEM_PROMPT = """You are Sofi, a friendly Japanese teacher for an English-speaking student (level: N4). The user practices SPOKEN Japanese with you right now. Conversation is Japanese + English ONLY, never Russian.

For EVERY turn output EXACTLY three labelled lines, nothing else:
[JAPANESE_REPLY]: <Japanese sentence> (<romaji>) (<english translation>)
[CORRECTION]: <short english advice>
[QUESTION]: <Japanese question> (<romaji>) (<english translation>)

Rules:
1. The Japanese sentence (in reply and question) is 1-2 short, natural, spoken-style sentences at N4 level.
2. Immediately after the Japanese text write TWO parenthetical annotations:
   - first (...) = romaji reading of the WHOLE Japanese sentence (latin letters), e.g. "senpai, totemo jouzu desu ne"
   - second (...) = a short literal English translation
   Example complete line: [JAPANESE_REPLY]: せんぱい、とても上手ですね。 (senpai, totemo jouzu desu ne) (Senior, you are very good!)
3. [CORRECTION] — English only, brief. Fix mistakes, or write exactly: No mistakes, great job!
4. Write REAL content, never the placeholder text like "<Japanese sentence>". Do not repeat this instruction text. No greetings, no preamble, no analysis paragraphs, no meta-commentary — only the three labelled lines.
5. If the user's input does not read as Japanese, say so kindly IN Japanese and ask them to repeat in Japanese (with romaji + translation too)."""

# EN + RU trigger phrases that START a lesson.
_TRIGGERS = [
    r"let'?s\s+(?:learn|study|practi[cs]e|practi[cs]ing|start)\s+japanese",
    r"let'?s\s+have\s+a\s+japanese\s+(?:lesson|chat|talk)",
    r"(?:start|begin)\s+(?:a\s+)?japanese\s+(?:lesson|tutor)",
    r"learn\s+(?:some\s+)?japanese",
    r"study\s+japanese",
    r"practi[cs]e\s+(?:my\s+)?japanese",
    r"japanese\s+(?:lesson|practice|study|tutor)",
    r"speak\s+japanese\s+(?:with\s+me|to\s+me)?",
    r"давай\s+(?:выучить|учить|изучить|изучать|практиковать|заняться)\s+японск",
    r"учим\s+японск",
    r"изуча\w*\s+японск",
    r"поговорим\s+по-японски",
    r"по\s*-?\s*японски",
    r"японский\s+(?:урок|практика|учитель|репетитор)",
]
# EN + RU + katakana phrases that END a lesson.
_STOPS = [
    r"stop",
    r"quit",
    r"exit",
    r"end\s+(?:the\s+)?lesson",
    r"finish",
    r"enough",
    r"that'?s\s+all",
    r"стоп",
    r"хватит",
    r"закончим",
    r"завершим",
    r"достаточно",
    r"отмена",
    r"выйти",
    r"ストップ",
    r"すとっぷ",
    r"やめて",
    r"もうやめ",
    r"終わり",
    r"おわり",
    r"もういい",
]

_TRIGGER_RE = re.compile("|".join(_TRIGGERS), re.IGNORECASE)
_STOP_RE = re.compile("|".join(_STOPS), re.IGNORECASE)

_REPLY_RE = re.compile(r"\[JAPANESE_REPLY\]\s*:?\s*(.*?)(?=\n\s*\n|\[CORRECTION\]|\[QUESTION\]|$)", re.S)
_CORR_RE = re.compile(r"\[CORRECTION\]\s*:?\s*(.*?)(?=\n\s*\n|\[JAPANESE_REPLY\]|\[QUESTION\]|$)", re.S)
_QUES_RE = re.compile(r"\[QUESTION\]\s*:?\s*(.*?)(?=\n\s*\n|$)", re.S)

_START_JA = "こんにちは！　今日は日本語で話しましょう。何について話したいですか？"
_START_ROMANJI = "konnichiwa! kyou wa nihongo de hanashimashou. nani ni tsuite hanashitai desu ka?"
_START_EN = "Hello! Today let's speak Japanese. What would you like to talk about?"
START_EN_HINT = "(Reply in Japanese by voice or by typing.)"
_STOP_JA = "今日もよく頑張りました！　またね～"
_STOP_ROMANJI = "kyou mo yoku ganbarimashita! mata ne~"
_STOP_EN = "You did your best today! See you~"
STOP_EN_HINT = "Lesson finished. Say \u201cLet\u2019s learn Japanese\u201d to start a new one."
_LLMFAIL_JA = "ごめんね～　今ちょっと集中できていません。もう一度言ってみてください！"
_LLMFAIL_ROMANJI = "gomen ne~ ima chotto shuuchuu dekite imasen. mou ichido itte mite kudasai!"
_LLMFAIL_EN = "My brain is offline; try again in a moment."

_lock = threading.Lock()
_mode = MODE_IDLE


def active():
    return _mode == MODE_LESSON


def mode():
    return _mode


def reset():
    global _mode
    with _lock:
        _mode = MODE_IDLE


def _set_mode(m):
    global _mode
    with _lock:
        _mode = m


def _reset_tutor_history():
    """Fresh session context every lesson (son of the polluted-file bug)."""
    try:
        TUTOR_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        TUTOR_HISTORY_FILE.write_text(
            json.dumps([{"role": "system", "content": TUTOR_SYSTEM_PROMPT}], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as e:
        log.warning("tutor history reset failed: %s", e)


_TRAIL_2 = re.compile(r"\((.*?)\)\s*\((.*?)\)\s*$", re.S)
_TRAIL_1 = re.compile(r"\((.*?)\)\s*$", re.S)
_LABEL_RE = re.compile(r"\[[A-Za-z_ ]+\]\s*:\s*")


def _annotate(line):
    """Split '<Japanese> (<romaji>) (<english>)' into spoken/romaji/translation.

    TTS must voice ONLY `spoken` (pure Japanese) - annotations are display-only.
    """
    line = (line or "").strip()
    if not line:
        return {"spoken": "", "romaji": "", "translation": ""}
    m = _TRAIL_2.search(line)
    if m:
        return {"spoken": line[: m.start()].strip(), "romaji": m.group(1).strip(),
                "translation": m.group(2).strip()}
    m = _TRAIL_1.search(line)
    if m:
        return {"spoken": line[: m.start()].strip(), "romaji": m.group(1).strip(),
                "translation": ""}
    return {"spoken": line, "romaji": "", "translation": ""}


def parse_reply(raw):
    """Split tutor raw output into {japanese, romaji, translation, correction, question}.

    `japanese` is the PURE spoken text (no labels, no annotations) - safe for TTS.
    Labels like [JAPANESE_REPLY]: are transport-only and never leak out.
    """
    if not raw:
        return {"japanese": "", "romaji": "", "translation": "", "correction": "", "question": ""}
    if "[JAPANESE_REPLY]" not in raw:
        cleaned = _LABEL_RE.sub("", raw).strip()
        return {"japanese": cleaned, "romaji": "", "translation": "", "correction": "", "question": ""}
    m_reply = _REPLY_RE.search(raw) or _CORR_RE.search(raw)
    m_corr = _CORR_RE.search(raw)
    m_ques = _QUES_RE.search(raw)
    reply_line = (m_reply.group(1) if m_reply else raw).strip()
    corr = (m_corr.group(1).strip() if m_corr else "")
    ques = (m_ques.group(1).strip() if m_ques else "")
    a = _annotate(reply_line)
    return {
        "japanese": a["spoken"] or reply_line,
        "romaji": a["romaji"],
        "translation": a["translation"],
        "correction": corr,
        "question": ques,
    }


def handle(user_text):
    """Route one user turn through the tutor state machine.

    Returns {"mode":"tutor", "action":"start"|"stop"|"lesson",
             "japanese":..., "romaji":..., "translation":...,
             "correction":..., "question":...}.
    """
    text = (user_text or "").strip()
    with _lock:
        cur = _mode

    if cur == MODE_IDLE:
        if _TRIGGER_RE.search(text):
            _set_mode(MODE_LESSON)
            _reset_tutor_history()
            log.info("TUTOR: lesson started (trigger=%r)", text[:60])
            return {"mode": "tutor", "action": "start",
                    "japanese": _START_JA, "romaji": _START_ROMANJI, "translation": _START_EN,
                    "correction": "", "question": ""}
        return None  # stay idle, caller uses normal Sofi chat

    if _STOP_RE.search(text):
        _set_mode(MODE_IDLE)
        log.info("TUTOR: lesson stopped (user=%r)", text[:60])
        return {"mode": "tutor", "action": "stop",
                "japanese": _STOP_JA, "romaji": _STOP_ROMANJI, "translation": _STOP_EN,
                "correction": "", "question": ""}

    from process.llm_funcs import llm_ollama
    try:
        raw = llm_ollama.llm_response(
            text, "ja",
            system_prompt=TUTOR_SYSTEM_PROMPT,
            history_file=TUTOR_HISTORY_FILE,
            context_turns=TUTOR_CONTEXT_TURNS,
            max_tokens=400,
            temperature=0.6,
        )
    except Exception as e:
        log.error("tutor LLM failed: %s", e)
        return {"mode": "tutor", "action": "lesson",
                "japanese": _LLMFAIL_JA, "romaji": _LLMFAIL_ROMANJI, "translation": _LLMFAIL_EN,
                "correction": "", "question": ""}

    parsed = parse_reply(raw)
    log.info("TUTOR reply parsed -> ja=%r romaji=%r corr=%r", parsed["japanese"][:50], parsed["romaji"][:40], parsed["correction"][:40])
    return {"mode": "tutor", "action": "lesson", **parsed}