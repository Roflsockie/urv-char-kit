#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Translation helpers for URV Cards. No UI code."""

import json
import re
import time
import urllib.request
import urllib.error
import urllib.parse


FENCED_RE = re.compile(r"```.*?```", re.DOTALL)

_EMOJI_CLASS = (
    "["
    "\U0001F1E6-\U0001F1FF"
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FA6F"
    "\U0001FA70-\U0001FAFF"
    "\U00002600-\U000026FF"
    "\U00002700-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+"
)

REST_RE = re.compile(
    r"\{\{[^}]*\}\}"
    r"|\{[^}\n]*\}"
    r"|<[^>\n]+>"
    r"|\[[^\]\n]{1,100}\]"
    r"|`[^`\n]*`"
    r"|(?:https?://|mailto:)\S+"
    r"|\([^\w()\n]{1,40}\)"
    r"|[:;=8xX][\-~]?[)D(P3oO]"
    r"|[)D(P3oO][\-~]?[:;=8]"
    r"|\^[^\s]{1,4}\^"
    r"|" + _EMOJI_CLASS +
    r"|\*"
    r"|«"
    r"|»"
    r"|_"
    r"|\n+"
    r"|^[ \t]+"
    r"|[ \t]+$",
    re.MULTILINE,
)


def _card_data(card):
    if isinstance(card, dict):
        if isinstance(card.get("data"), dict):
            d = card["data"]
            if isinstance(d.get("data"), dict):
                d = d["data"]
            return d
        return card
    return {}


def _deepl_target_code(target):
    t = (target or "").strip()
    low = t.lower()
    mapping = {
        "русский": "RU", "russian": "RU", "ru": "RU",
        "английский": "EN", "english": "EN", "en": "EN",
    }
    if low in mapping:
        return mapping[low]
    if len(t) == 2:
        return t.upper()
    return "RU"


def protect_hard(text, token_store, start):
    idx = [start]

    def repl(match):
        token_store[idx[0]] = match.group(0)
        value = "\u27e6%d\u27e7" % idx[0]
        idx[0] += 1
        return value

    protected = FENCED_RE.sub(repl, text)
    nums = list(range(start, idx[0]))
    return protected, nums, idx[0]


def protect_rest(text, token_store, start):
    idx = [start]

    def repl(match):
        token_store[idx[0]] = match.group(0)
        value = "\u27e6%d\u27e7" % idx[0]
        idx[0] += 1
        return value

    protected = REST_RE.sub(repl, text)
    return protected, idx[0]


def _chunk_hard_text(text, limit, separator):
    if separator == "\n":
        parts = text.split("\n")
        joiner = "\n"
    else:
        parts = text.split("\n\n")
        joiner = "\n\n"

    chunks = []
    current = ""
    for part in parts:
        if current and len(current) + len(joiner) + len(part) > limit:
            chunks.append(current)
            current = part
        else:
            current = (current + joiner + part) if current else part
        if len(current) > limit and not current.endswith(joiner):
            # keep oversized part alone; flush before next
            pass
    if current:
        chunks.append(current)
    return [c for c in chunks if c != ""]


def _restore(text, expected_nums, token_store):
    found = [int(x) for x in re.findall(r"\u27e6(\d+)\u27e7", text)]
    if found != expected_nums:
        return None, found
    result = text
    for n in expected_nums:
        result = result.replace("\u27e6%d\u27e7" % n, token_store[n], 1)
    return result, found


def _deepl_translate(text, target_language, key):
    code = _deepl_target_code(target_language)
    base = "https://api-free.deepl.com" if str(key).endswith(":fx") else "https://api.deepl.com"
    url = base + "/v2/translate"
    data = urllib.parse.urlencode({"text": text, "target_lang": code, "preserve_formatting": "1"})
    req = urllib.request.Request(
        url,
        data=data.encode("utf-8"),
        headers={"Authorization": "DeepL-Auth-Key " + key, "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    translated = body["translations"][0]["text"]
    chars = len(text)
    usage = None
    try:
        ureq = urllib.request.Request(base + "/v2/usage", headers={"Authorization": "DeepL-Auth-Key " + key})
        with urllib.request.urlopen(ureq, timeout=15) as resp:
            ubody = json.loads(resp.read().decode("utf-8"))
        usage = {"character_count": ubody.get("character_count"), "character_limit": ubody.get("character_limit")}
    except Exception:
        usage = None
    return translated, chars, usage


def _inferway_translate(text, target_language, key, base):
    base = str(base or "").strip().rstrip("/")
    if not base:
        raise ValueError("не указан OpenAI-совместимый адрес")
    url = base + "/chat/completions"
    import urv
    model, source = urv.resolve_inferway_model()
    if not model:
        raise ValueError("не указана модель Inferway: заполните inferway_model в config.json или в настройках")
    system_content = (
        "You are a translator. Translate into %s. "
        "Keep every \u27e6n\u27e7 token exactly as written. "
        "Keep line breaks and asterisks. Do not add comments."
    ) % target_language
    user_content = (
        "Translate the following text into %s. "
        "Keep every \u27e6n\u27e7 token exactly as written. "
        "Keep line breaks and asterisks. Do not add comments.\n\n%s"
    ) % (target_language, text)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_content},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    translated = body["choices"][0]["message"]["content"]
    return translated, len(text), model


STAGE_RE = re.compile(r"\*([^*\n]+?)\*")


def _stage_word_count(content):
    trimmed = content.strip().strip(".,!?;:…—-\"'«»()[]")
    return len(trimmed.split())


def _is_short_stage(content):
    return 1 <= _stage_word_count(content) <= 5


def _short_stage_segments(text):
    return [m.group(1) for m in STAGE_RE.finditer(text) if _is_short_stage(m.group(1))]


def _inferway_stage_directions(segments, target_language, key, base):
    import urv

    base = str(base or "").strip().rstrip("/")
    if not base:
        raise ValueError("не указан OpenAI-совместимый адрес")
    model, source = urv.resolve_inferway_model()
    if not model:
        raise ValueError("не указана модель Inferway: заполните inferway_model в config.json или в настройках")
    system_content = (
        "You are a translator of short roleplay stage directions. "
        "Translate the numbered lines into %s. "
        "They are short stage directions that appear inside asterisks. "
        "Keep each translation short, idiomatic, and matching the style of the surrounding text. "
        "Return only a numbered list with one line per item, without asterisks and without commentary."
    ) % target_language
    user_lines = [
        "Translate these %d stage directions into %s." % (len(segments), target_language),
        "Return exactly %d lines, numbered 1 to %d, one per item. Do not add explanations." % (len(segments), len(segments)),
    ]
    for i, seg in enumerate(segments, 1):
        user_lines.append("%d. %s" % (i, seg.strip()))
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_content},
            {"role": "user", "content": "\n".join(user_lines)},
        ],
        "temperature": 0,
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    text = body["choices"][0]["message"]["content"]
    lines = text.splitlines()
    if any(line.strip() == "" for line in lines):
        raise ValueError("пустая строка в ответе")
    if len(lines) != len(segments):
        raise ValueError("неверное число строк: %d вместо %d" % (len(lines), len(segments)))
    cleaned = []
    for line in lines:
        s = line.strip()
        if "*" in s:
            raise ValueError("в ответе есть звёздочки")
        m = re.match(r"^\s*\d+[.)]\s*(.*)$", s)
        if not m:
            raise ValueError("строка без номера")
        value = m.group(1).strip()
        if not value:
            raise ValueError("пустая ремарка")
        cleaned.append(value)
    return cleaned

def _try_translate_field(original, target_language, token_store, deepl_key, inferway_key, openai_base, separator, limit, method="auto", extra_tokens=None):
    method = (method or "auto").strip().lower()
    if method not in ("auto", "deepl", "inferway"):
        method = "auto"

    if extra_tokens:
        token_store.update(dict(extra_tokens))
    start_idx = (max(extra_tokens) + 1) if extra_tokens else 0

    hard_text, hard_nums, idx = protect_hard(original, token_store, start_idx)
    chunks = _chunk_hard_text(hard_text, limit, separator)
    translated_chunks = []
    total_chars = 0
    total_tokens = 0
    engines = set()
    fallback_fired = False
    deepl_usage = None
    inferway_model_used = None
    inferway_models = set()
    errors = []

    for chunk in chunks:
        rest_text, idx = protect_rest(chunk, token_store, idx)
        expected_nums = [int(x) for x in re.findall(r"\u27e6(\d+)\u27e7", rest_text)]

        chunk_translated = None
        chunk_engine = None
        chunk_chars = 0
        chunk_model = None
        chunk_errors = []

        if method in ("auto", "deepl"):
            if not deepl_key:
                chunk_errors.append("DeepL: ключ не задан")
            else:
                try:
                    tr, chars, usage = _deepl_translate(rest_text, target_language, deepl_key)
                    restored, found = _restore(tr, expected_nums, token_store)
                    if restored is not None:
                        chunk_translated = restored
                        chunk_engine = "DeepL"
                        chunk_chars = chars
                        deepl_usage = usage
                    else:
                        chunk_errors.append("DeepL: токены не совпали")
                        if method == "auto":
                            fallback_fired = True
                except Exception as e:
                    chunk_errors.append("DeepL: %s" % str(e))
                    if method == "auto":
                        fallback_fired = True

        if chunk_translated is None and method in ("auto", "inferway"):
            if method == "inferway":
                if not inferway_key:
                    chunk_errors.append("Inferway: ключ не задан")
                elif not openai_base:
                    chunk_errors.append("Inferway: не указан OpenAI-совместимый адрес")
                else:
                    try:
                        tr, chars, model_used = _inferway_translate(rest_text, target_language, inferway_key, openai_base)
                        restored, found = _restore(tr, expected_nums, token_store)
                        if restored is not None:
                            chunk_translated = restored
                            chunk_engine = "Inferway"
                            chunk_chars = chars
                            chunk_model = model_used
                            if chunk_model:
                                inferway_models.add(chunk_model)
                        else:
                            chunk_errors.append("Inferway: токены не совпали")
                    except Exception as e:
                        chunk_errors.append("Inferway: %s" % str(e))
            elif inferway_key and openai_base:
                try:
                    tr, chars, model_used = _inferway_translate(rest_text, target_language, inferway_key, openai_base)
                    restored, found = _restore(tr, expected_nums, token_store)
                    if restored is not None:
                        chunk_translated = restored
                        chunk_engine = "Inferway"
                        chunk_chars = chars
                        chunk_model = model_used
                        if chunk_model:
                            inferway_models.add(chunk_model)
                    else:
                        chunk_errors.append("Inferway: токены не совпали")
                except Exception as e:
                    chunk_errors.append("Inferway: %s" % str(e))

        if chunk_translated is None:
            errors.extend(chunk_errors)
            return None, None, "; ".join(errors) if errors else "перевод не удался"

        translated_chunks.append(chunk_translated)
        total_chars += chunk_chars
        total_tokens += len(expected_nums)
        engines.add(chunk_engine)
        if fallback_fired:
            pass

    if separator == "\n":
        translated = "\n".join(translated_chunks)
    else:
        translated = "\n\n".join(translated_chunks)

    report = {
        "chars": total_chars,
        "tokens": total_tokens,
        "engines": sorted(engines),
        "fallback_fired": fallback_fired,
        "deepl_usage": deepl_usage,
    }
    if inferway_models:
        report["модель Inferway"] = ", ".join(sorted(inferway_models))
    return translated, report, None


def _translate_one_field(original, target_language, deepl_key, inferway_key, openai_base, method="auto"):
    stage_segments = _short_stage_segments(original) if method == "auto" else []
    stage_pairs = []
    stage_token_map = {}
    stage_failed_note = None
    working_original = original

    if method == "auto" and stage_segments:
        if not (inferway_key and openai_base):
            stage_failed_note = "Inferway недоступен"
        else:
            try:
                translated_segments = _inferway_stage_directions(stage_segments, target_language, inferway_key, openai_base)
                if len(translated_segments) != len(stage_segments):
                    raise ValueError("неверное число строк")
                counter = {"i": 0}

                def repl(match):
                    content = match.group(1)
                    if _is_short_stage(content):
                        idx = counter["i"]
                        counter["i"] += 1
                        stage_token_map[idx] = "*" + translated_segments[idx] + "*"
                        return "⟦%d⟧" % idx
                    return match.group(0)

                working_original = STAGE_RE.sub(repl, original)
                stage_pairs = [("*%s*" % a, "*%s*" % b) for a, b in zip(stage_segments, translated_segments)]
            except Exception as e:
                stage_failed_note = str(e)
                working_original = original
                stage_token_map = {}
                stage_pairs = []

    attempts = [
        ("\n\n", 3000),
        ("\n", 1000),
    ]
    last_error = None
    for separator, limit in attempts:
        token_store = {}
        translated, report, err = _try_translate_field(
            working_original, target_language, token_store, deepl_key, inferway_key, openai_base, separator, limit, method, stage_token_map
        )
        if translated is not None:
            if stage_pairs:
                report["этапные ремарки"] = ["%s → %s" % (a, b) for a, b in stage_pairs]
            elif stage_segments and stage_failed_note:
                report["этапные ремарки"] = ["fallback DeepL: %s" % stage_failed_note]
            return translated, report, None, token_store
        last_error = err
    return None, None, (last_error or "перевод не удался"), {}



def translate_card(card, target_language=None, method=None):
    import urv

    settings = urv._read_settings_raw()
    if target_language is None:
        target_language = str(settings.get("target_language") or "Русский").strip() or "Русский"
    if method is None:
        method = str(settings.get("translation_method") or "auto").strip().lower()
    else:
        method = str(method).strip().lower()
    if method not in ("auto", "deepl", "inferway"):
        method = "auto"

    deepl_key, _ = urv.effective_key("deepl")
    inferway_key, _ = urv.effective_key("inferway")
    openai_base = str(settings.get("openai_base_url") or "").strip()
    if not openai_base:
        try:
            openai_base = str(urv.load_config().get("inferway_base") or "").strip()
        except Exception:
            openai_base = ""

    data = _card_data(card)
    if not isinstance(data, dict):
        raise ValueError("в карточке нет данных")

    original_snapshot = json.loads(json.dumps(card, ensure_ascii=False))

    fields_sent = 0
    fields_translated = 0
    fields_skipped = 0
    fields_failed = 0
    failed_field = None
    error_message = None
    total_chars = 0
    total_tokens = 0
    engines = set()
    fallback_fired = False
    deepl_usage = None
    inferway_model_used = None

    stage_report_lines = []
    stage_check_skipped = False

    def handle_value(path, original):
        nonlocal fields_sent, fields_translated, fields_skipped, fields_failed
        nonlocal failed_field, error_message, total_chars, total_tokens
        nonlocal fallback_fired, deepl_usage, inferway_model_used
        nonlocal stage_report_lines, stage_check_skipped
        if not isinstance(original, str) or not original.strip():
            fields_skipped += 1
            return original
        if method == "deepl" and _short_stage_segments(original):
            stage_check_skipped = True
        fields_sent += 1
        translated, report, err, token_store = _translate_one_field(
            original, target_language, deepl_key, inferway_key, openai_base, method
        )
        if translated is None:
            fields_failed += 1
            if failed_field is None:
                failed_field = path
            if error_message is None:
                error_message = err
            return original
        fields_translated += 1
        total_chars += report.get("chars", 0)
        total_tokens += report.get("tokens", 0)
        engines.update(report.get("engines", []))
        if report.get("fallback_fired"):
            fallback_fired = True
        if report.get("deepl_usage"):
            deepl_usage = report.get("deepl_usage")
        if report.get("модель Inferway"):
            inferway_model_used = report.get("модель Inferway")
        stage_lines = report.get("этапные ремарки")
        if isinstance(stage_lines, list):
            stage_report_lines.extend(stage_lines)
        elif isinstance(stage_lines, str):
            stage_report_lines.append(stage_lines)
        return translated

    # Target fields.
    if isinstance(data.get("systemPrompt"), str):
        data["systemPrompt"] = handle_value("systemPrompt", data.get("systemPrompt"))
    if isinstance(data.get("description"), str):
        data["description"] = handle_value("description", data.get("description"))
    if isinstance(data.get("systemNoteDesc"), str):
        data["systemNoteDesc"] = handle_value("systemNoteDesc", data.get("systemNoteDesc"))
    if isinstance(data.get("preInstructionCustom"), str):
        data["preInstructionCustom"] = handle_value("preInstructionCustom", data.get("preInstructionCustom"))

    fm = data.get("firstMessage")
    if isinstance(fm, str):
        data["firstMessage"] = handle_value("firstMessage", fm)
    elif isinstance(fm, list):
        new_list = []
        for i, item in enumerate(fm):
            if isinstance(item, str):
                new_list.append(handle_value("firstMessage[%d]" % i, item))
            else:
                fields_skipped += 1
                new_list.append(item)
        data["firstMessage"] = new_list

    lb = data.get("lorebook")
    if isinstance(lb, dict):
        for key, entry in list(lb.items()):
            if isinstance(entry, dict) and isinstance(entry.get("content"), str):
                entry["content"] = handle_value("lorebook.%s.content" % key, entry.get("content"))
    elif isinstance(lb, list):
        for i, entry in enumerate(lb):
            if isinstance(entry, dict) and isinstance(entry.get("content"), str):
                entry["content"] = handle_value("lorebook[%d].content" % i, entry.get("content"))

    prof = data.get("profile")
    if isinstance(prof, dict):
        for pk in ("appearance", "personality", "background", "scenario", "systemNote"):
            if isinstance(prof.get(pk), str):
                prof[pk] = handle_value("profile.%s" % pk, prof.get(pk))

    # Chub / chara_card_v2 fields: translate in place when the card is not converted yet.
    for field in ("personality", "scenario", "first_mes", "mes_example", "system_prompt", "post_history_instructions"):
        if isinstance(data.get(field), str):
            data[field] = handle_value(field, data.get(field))
    ag = data.get("alternate_greetings")
    if isinstance(ag, list):
        new_ag = []
        for i, item in enumerate(ag):
            if isinstance(item, str):
                new_ag.append(handle_value("alternate_greetings[%d]" % i, item))
            else:
                fields_skipped += 1
                new_ag.append(item)
        data["alternate_greetings"] = new_ag
    cb = data.get("character_book")
    cb_entries = cb.get("entries") if isinstance(cb, dict) else (cb if isinstance(cb, list) else None)
    if isinstance(cb_entries, list):
        for i, entry in enumerate(cb_entries):
            if isinstance(entry, dict):
                for ek in ("content", "entry"):
                    if isinstance(entry.get(ek), str):
                        entry[ek] = handle_value("character_book.entries[%d].%s" % (i, ek), entry.get(ek))

    if fields_sent > 0 and fields_translated == 0 and not error_message:
        error_message = "ни одно поле не переведено"
    ok = (fields_failed == 0)
    if fields_sent > 0 and fields_translated == 0:
        ok = False
    if fields_failed > 0:
        ok = False

    engine_summary = ", ".join(sorted(engines)) if engines else "нет"
    if fallback_fired:
        engine_summary += " (fallback)"

    report = {
        "движок": engine_summary,
        "fallback": fallback_fired,
        "целевой язык": target_language,
        "отправлено полей": fields_sent,
        "переведено полей": fields_translated,
        "пропущено полей": fields_skipped,
        "ошибок полей": fields_failed,
        "символов отправлено": total_chars,
        "токенов защищено": total_tokens,
        "токены": "все на месте" if (fields_failed == 0 and fields_sent > 0) else ("нет полей" if fields_sent == 0 else "сбой"),
        "ok": ok,
    }
    if method == "deepl" and stage_check_skipped:
        report["этапные ремарки"] = "пропущено: способ Только DeepL"
    elif stage_report_lines:
        report["этапные ремарки"] = stage_report_lines
    if failed_field is not None:
        report["поле с ошибкой"] = failed_field
    if deepl_usage is not None:
        report["DeepL usage"] = deepl_usage
    if inferway_model_used is not None:
        report["модель Inferway"] = inferway_model_used
    if error_message:
        report["ошибка"] = error_message

    if not ok:
        # Revert in-memory changes so no half-translated card is written.
        card = original_snapshot

    return card, report
