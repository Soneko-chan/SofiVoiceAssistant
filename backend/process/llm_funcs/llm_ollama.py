"""Ollama /api/generate client with riko-style JSON history (capped to last N turns)."""
import json
import re
import time
import requests

from config import (CONTEXT_TURNS, HISTORY_FILE, LLM_MODEL_ORDER, LLM_TEMPERATURE, OLLAMA_URL, SYSTEM_PROMPT, log)

_model = None

LAT = re.compile("[\u0041-\u007A]")
CYR = re.compile("[\u0400-\u04FF]")

# Latin <-> Cyrillic homoglyph/transliteration pairs for cosmetic cleanup of mixed words.
_LAT2CYR = str.maketrans("abcekhioptyx u gdvfzsnrl".replace(" ", ""),
                         "авсекніорпух у гдвфзснрл".replace(" ", ""))
_CYR2LAT = str.maketrans("авсекніорпухугдвфзснрл", "abcekhioptyxugdvfzsnrl")

_LANG_DIRECTIVES = {
    "ru": (
        "\n\nLanguage rule: the user ABOVE wrote in Russian, so you MUST reply in "
        "Russian. Write in pure Russian Cyrillic letters ONLY. Never replace Russian "
        "letters with English look-alikes (like 'p' for 'p', 'a' for 'a', 'c' for 'c', "
        "'e' for 'e', 'o' for 'o', 'x' for 'x'); every character of every word must be "
        "a real Cyrillic letter. Never mix English/Latin words into Russian sentences; "
        "transliterate foreign names into Cyrillic (senpai -> сенпай)."
    ),
    "en": (
        "\n\nLanguage rule: you MUST reply in English using pure Latin letters. Never "
        "mix Cyrillic characters into English words or replace Latin letters with "
        "Cyrillic look-alikes. All characters must be real English letters."
    ),
}

_RETRY_RULE = {
    "ru": "RULE VIOLATION: your previous reply mixed Latin letters into Russian. "
          "Rewrite the ENTIRE answer in perfect pure Russian Cyrillic and reply ONLY with "
          "the corrected text (no explanations). Every Russian letter must be Cyrillic.",
    "en": "RULE VIOLATION: your previous reply mixed Cyrillic characters into English. "
          "Rewrite the ENTIRE answer in perfect pure English Latin letters and reply ONLY "
          "with the corrected text (no explanations).",
}


def _mixed_word_count(text, lang):
    """Count words containing BOTH cyrillic and latin letters (the 'dressing' the pet owner hates)."""
    if lang == "ru":
        own, foreign = CYR, LAT
    else:
        own, foreign = LAT, CYR
    n = 0
    for m in re.finditer(r"[A-Za-z\u0400-\u04FF]+", text or ""):
        w = m.group(0)
        if own.search(w) and foreign.search(w):
            n += 1
    return n


def _sanitize_homoglyphs(text, lang):
    """Best-effort: convert look-alike foreign letters only INSIDE mixed words."""
    if lang == "ru":
        table, foreign, own = _LAT2CYR, LAT, CYR
    else:
        table, foreign, own = _CYR2LAT, CYR, LAT

    def fix(m):
        word = m.group(0)
        if own.search(word) and foreign.search(word):
            return word.translate(table)
        return word

    return re.sub(r"[\w']+", fix, text)


def _enforce_language(text, lang, user_input, model):
    """Clean reply for the forced language. One corrective re-prompt if bad, then homoglyphs."""
    for attempt in (1, 2):
        if _mixed_word_count(text, lang) == 0:
            return text.strip()
        if attempt == 1:
            # Minimal prompt — no long history, so the model can't echo old replies.
            mini = f"System: {SYSTEM_PROMPT}\nUser: {user_input}\nUser: {_RETRY_RULE[lang]}\nAssistant:"
            mini += _LANG_DIRECTIVES[lang]
            try:
                retry = _post(mini, model)
            except Exception as e:
                log.warning("language-retry failed: %s", e)
                break
            if retry:
                text = retry.strip()
    return _sanitize_homoglyphs(text, lang).strip()


def _post(prompt, model):
    body = {"model": model, "prompt": prompt, "stream": False,
            "temperature": LLM_TEMPERATURE, "options": {"num_ctx": 4096, "num_predict": 110}}
    r = requests.post(f"{OLLAMA_URL}/api/generate", json=body, timeout=180)
    r.raise_for_status()
    try:
        return r.json().get("response", "").strip()
    except ValueError as e:
        log.error("ollama non-JSON response: %s", e)
        raise RuntimeError("bad ollama response") from e


def warmup():
    """Pre-load the selected LLM so the first user chat isn't stuck on cold load."""
    model = detect_model(force=True)
    if not model:
        return
    try:
        t0 = time.monotonic()
        _post("System: hi\nUser: say ok\nAssistant:", model)
        log.info("LLM warm in %.1fs (%s)", time.monotonic() - t0, model)
    except Exception as e:
        log.warning("LLM warmup failed: %s", e)


def detect_model(force=False):
    global _model
    if _model and not force:
        return _model
    try:
        tags = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5).json().get("models", [])
    except Exception as e:
        log.warning("Ollama not reachable: %s", e)
        return None
    have = {m.get("name") for m in tags}
    for cand in LLM_MODEL_ORDER:
        if cand in have:
            _model = cand
            log.info("LLM model: %s", cand)
            return _model
    log.warning("none of %s installed in Ollama", LLM_MODEL_ORDER)
    return None


def load_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            log.warning("history load failed: %s", e)
    return [{"role": "system", "content": SYSTEM_PROMPT}]


def save_history(history):
    trimmed = history[:1] + history[1:][-CONTEXT_TURNS:]
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(trimmed, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.warning("save_history failed: %s", e)


def _format_prompt(history):
    role_map = {"system": "System", "user": "User", "assistant": "Assistant"}
    lines = [f"{role_map.get(m['role'], 'User')}: {m['content']}" for m in history]
    return "\n".join(lines) + "\nAssistant:"


def llm_response(user_input, lang="auto"):
    model = detect_model()
    if not model:
        raise RuntimeError("no Ollama model available")
    strict = lang in ("ru", "en")
    history = load_history()
    user_msg = {"role": "user", "content": user_input}
    prompt = _format_prompt(history + [user_msg])
    if strict:
        prompt += _LANG_DIRECTIVES[lang]
    reply = _post(prompt, model) or ""
    if strict:
        reply = _enforce_language(reply, lang, user_input, model)
    else:
        # auto mode: cosmetic cleanup of Latin-inside-Russian look-alikes only.
        reply = _sanitize_homoglyphs(reply, "ru").strip()
    history.append(user_msg)
    history.append({"role": "assistant", "content": reply})
    save_history(history)
    return reply