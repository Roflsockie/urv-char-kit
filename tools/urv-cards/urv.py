#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""URV Cards - карточки персонажей (urv-char v2). Windows + Termux, без зависимостей."""
import json, os, re, sys, html, socket, threading, subprocess, webbrowser, time, base64, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs, unquote
import translate

# pythonw.exe не имеет консоли: без этой подмены print падает.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

HERE = os.path.dirname(os.path.realpath(__file__))
REF = ("Формат: *действия* курсивом, речь — через тире «...». Мысль — всегда одной строкой: "
       "```он смотрит, пусть смотрит``` — бэктики вплотную к тексту, переносов внутри нет. "
       "Каомодзи — на новой строке.")

def open_browser(url=None):
    url = url or ("http://127.0.0.1:%d" % PORT)
    for cmd in (["termux-open-url", url], ["xdg-open", url], ["open", url]):
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
    try:
        webbrowser.open(url)
    except Exception:
        pass

def load_config():
    for p in (os.path.join(HERE, "config.json"), os.path.expanduser("~/.urv/config.json")):
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return {}

def resolve_inferway_model():
    """Модель Inferway: сначала config.json, затем сохранённые настройки."""
    cfg = load_config()
    for key in ("inferway_model", "model"):
        value = cfg.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip(), "config file"
    settings = _read_settings_raw()
    value = settings.get("inferway_model")
    if isinstance(value, str) and value.strip():
        return value.strip(), "settings"
    return "", "none"


CONFIG = load_config()
PORT = int(os.environ.get("URV_PORT") or CONFIG.get("port", 7840))

def project_dir():
    """Корень проекта: рядом с рабочим клоном urv-char-kit. Ключи отсюда не читаем."""
    override = os.environ.get("URV_PROJECT_DIR")
    if override and os.path.isdir(override):
        return os.path.abspath(override)
    base = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
    if os.path.basename(base).lower() != "urv ai projects":
        alt = os.path.join(base, "URV AI projects")
        if os.path.isdir(alt):
            base = alt
    return base

def lib_root():
    """Резервный каталог: nsfw-cards-lib/cards. config.json может задать cards_dir."""
    return os.path.abspath(CONFIG.get("cards_dir") or os.path.join(PROJECT, "nsfw-cards-lib", "cards"))

PROJECT = project_dir()
INPUT_DIR = os.path.abspath(os.path.join(HERE, "input"))
OUT_DIR = os.path.join(HERE, "output")
FORKS_DIR = os.path.join(HERE, "forks")
FORKS_LIST = os.path.join(FORKS_DIR, "forks.json")
FORK_SOURCES_DIR = os.path.abspath(os.path.join(PROJECT, "input", "NSFW"))
LOG_PATH = os.path.join(HERE, "urv.log")

def has_json(folder):
    try:
        return any(n.lower().endswith(".json") for n in os.listdir(folder))
    except OSError:
        return False

def catalog_root():
    """Карточки из input рядом с программой. Если input пуст — из библиотеки."""
    return INPUT_DIR if has_json(INPUT_DIR) else lib_root()

def log_line(text):
    """У pythonw нет консоли: пишем строку в urv.log рядом с программой."""
    line = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    print(line)

def map_to_urv(card):
    """Конвертация: чужой формат (chub v2, v1, flache) -> urv-char v2.
    Существующие поля не перезаписываются. Заполняются только пустые."""
    src = card.get("data") if isinstance(card.get("data"), dict) else dict(card)
    is_foreign = not (isinstance(card, dict) and card.get("type") == "urv-char"
                      and isinstance(card.get("data"), dict))
    out = dict(src)
    filled, kept = [], []

    def fill(key, value, why):
        if value in (None, "", [], {}):
            return
        cur = out.get(key)
        if cur in (None, "", [], {}):
            out[key] = value
            filled.append("%s <- %s" % (key, why))
        else:
            kept.append(key)

    # В чужой карточке поле description уходит в systemPrompt, поэтому не считаем
    # его уже заполненным URV-описанием: даём personality заполнить description.
    if is_foreign and out.get("description") == src.get("description"):
        out.pop("description", None)

    fill("name", src.get("name") or src.get("char_name"), "name")
    if isinstance(out.get("description"), str) and out["description"].strip():
        cleaned_desc = clean_text(out["description"], single_line=False)
        if cleaned_desc:
            out["description"] = cleaned_desc
        else:
            out.pop("description", None)

    # description -> systemPrompt (+ "\n\n[Examples]\n" + mes_example)
    foreign_desc = src.get("description")
    if foreign_desc not in (None, "", [], {}):
        sp_value = foreign_desc
        ex = src.get("mes_example") or src.get("example_dialogue")
        if isinstance(ex, str) and ex.strip():
            sp_value = str(foreign_desc) + "\n\n[Examples]\n" + ex
        elif isinstance(ex, list) and ex:
            sp_value = str(foreign_desc) + "\n\n[Examples]\n" + "\n".join(str(x) for x in ex if x)
        fill("systemPrompt", sp_value, "description + mes_example")

    # personality -> description (не длиннее 2000 символов)
    pers = src.get("personality")
    if pers not in (None, "", [], {}):
        cleaned_pers = clean_text(pers, single_line=False)
        if cleaned_pers:
            fill("description", cleaned_pers[:2000], "personality")

    # personality и scenario после переноса удаляем из вывода
    # (app export их не содержит).

    # avatar: источник или null, только если поле пустое
    if out.get("avatar") in (None, "", [], {}):
        av = src.get("avatar")
        if av in (None, ""):
            av = src.get("char_avatar")
        out["avatar"] = av if av not in (None, "") else None
        if av not in (None, ""):
            filled.append("avatar <- avatar")

    # system_prompt -> preInstructionCustom, preInstruction = "custom"
    sp_custom = src.get("system_prompt")
    if sp_custom not in (None, "", [], {}):
        fill("preInstructionCustom", sp_custom, "system_prompt")
        if out.get("preInstructionCustom") == sp_custom and out.get("preInstruction") in (None, "", [], {}):
            out["preInstruction"] = "custom"
            filled.append("preInstruction <- custom")

    # scenario -> systemNoteDesc
    fill("systemNoteDesc", src.get("scenario"), "scenario")

    # post_history_instructions -> reminderMessage
    fill("reminderMessage", src.get("post_history_instructions") or src.get("postHistoryInstructions"),
         "post_history_instructions")

    fill("tags", src.get("tags") or src.get("topics"), "tags")

    # first_mes + alternate_greetings -> firstMessage[] (все приветствия, без обрезки)
    if not out.get("firstMessage"):
        msgs = []
        f = src.get("first_mes") or src.get("first_message") or src.get("char_greeting")
        if isinstance(f, list):
            for item in f:
                if item not in (None, "", [], {}):
                    msgs.append(item)
        elif f not in (None, "", [], {}):
            msgs.append(f)
        for g in (src.get("alternate_greetings") or []):
            if g not in (None, "", [], {}):
                msgs.append(g)
        if msgs:
            out["firstMessage"] = msgs
            filled.append("firstMessage <- first_mes + alternate_greetings (%d)" % len(msgs))
    else:
        kept.append("firstMessage")

    # character_book.entries -> lorebook
    cb = src.get("character_book")
    entries = None
    if isinstance(cb, dict):
        entries = cb.get("entries")
    elif isinstance(cb, list):
        entries = cb
    if isinstance(entries, list) and entries and out.get("lorebook") in (None, "", [], {}):
        ts = int(time.time() * 1000)
        lore = {}
        for i, e in enumerate(entries):
            if not isinstance(e, dict):
                continue
            # keys из keys, key, secondary_keys, keysecondary; дубли убираем без учёта регистра
            keys = []
            for field in ("keys", "key", "secondary_keys", "keysecondary"):
                val = e.get(field)
                if isinstance(val, str):
                    val = [val]
                if isinstance(val, list):
                    for k in val:
                        if isinstance(k, str) and k.strip():
                            keys.append(k.strip())
            seen_keys = set()
            uniq_keys = []
            for k in keys:
                low = k.lower()
                if low in seen_keys:
                    continue
                seen_keys.add(low)
                uniq_keys.append(k)
            # priority из priority, insertion_order или order; ограничение 1..100
            priority_raw = e.get("priority")
            if priority_raw is None:
                priority_raw = e.get("insertion_order")
            if priority_raw is None:
                priority_raw = e.get("order")
            try:
                priority = int(priority_raw)
            except (TypeError, ValueError):
                priority = 10
            priority = max(1, min(100, priority))
            # scanDepth из scanDepth, scan_depth или depth; максимум 20
            scan_raw = e.get("scanDepth")
            if scan_raw is None:
                scan_raw = e.get("scan_depth")
            if scan_raw is None:
                scan_raw = e.get("depth")
            scan_depth = None
            if scan_raw is not None:
                try:
                    scan_depth = int(scan_raw)
                except (TypeError, ValueError):
                    scan_depth = None
                if isinstance(scan_depth, int):
                    scan_depth = max(0, min(20, scan_depth))
            # name из comment или name
            name = e.get("comment")
            if name in (None, ""):
                name = e.get("name")
            if name in (None, ""):
                name = "Entry %d" % (i + 1)
            # enabled — инверсия disable
            if "disable" in e:
                enabled = not bool(e.get("disable"))
            else:
                enabled = e.get("enabled", True)
                if enabled is None:
                    enabled = True
            content = e.get("content")
            if content is None:
                content = e.get("description")
            if content is None:
                content = e.get("text")
            if content is None:
                content = ""
            constant = e.get("constant", False)
            if constant is None:
                constant = False
            vectorized = bool(e.get("vectorized", False))
            exclude_recursion = bool(e.get("excludeRecursion", False))
            entry_id = "lore_%d_%d" % (ts, i)
            lore[entry_id] = {
                "id": entry_id,
                "name": str(name).strip(),
                "keys": uniq_keys,
                "content": str(content),
                "priority": priority,
                "constant": bool(constant),
                "vectorized": vectorized,
                "enabled": bool(enabled),
                "excludeRecursion": exclude_recursion,
                "scanDepth": scan_depth,
                "keyEmbedding": e.get("keyEmbedding", None),
            }
        if lore:
            out["lorebook"] = lore
            filled.append("lorebook <- character_book.entries (%d)" % len(lore))
    else:
        if entries and out.get("lorebook") not in (None, "", [], {}):
            kept.append("lorebook")

    # extensions.urv.npcs -> npcs
    npcs_val = None
    ext = src.get("extensions")
    if isinstance(ext, dict):
        urv_ext = ext.get("urv")
        if isinstance(urv_ext, dict):
            npcs_val = urv_ext.get("npcs")
    if npcs_val is None:
        npcs_val = src.get("npcs")
    if isinstance(npcs_val, dict) and npcs_val and out.get("npcs") in (None, "", [], {}):
        out["npcs"] = npcs_val
        filled.append("npcs <- extensions.urv.npcs")
    elif out.get("npcs") not in (None, "", [], {}):
        kept.append("npcs")

    # чужие ключи, которые уже разложены по полям urv — убираем дубли
    for dup in ("spec", "spec_version", "first_mes", "alternate_greetings", "mes_example",
                "system_prompt", "post_history_instructions", "character_book",
                "creator_notes", "creator", "character_version", "extensions",
                "personality", "scenario"):
        out.pop(dup, None)

    # обязательные поля рабочей карточки
    out.setdefault("id", src.get("id") or "char_%d" % int(time.time() * 1000))
    out.setdefault("lastModified", src.get("lastModified") or int(time.time() * 1000))
    out.setdefault("systemPrompt", out.get("systemPrompt") or "")
    out.setdefault("firstMessage", out.get("firstMessage") or [])
    if out.get("exampleDialogue") in (None, "", [], {}):
        out.pop("exampleDialogue", None)
    out.setdefault("preInstruction", "roleplay")
    out.setdefault("npcs", {})
    if out.get("customSections") in (None, "", [], {}):
        out.pop("customSections", None)
    out.setdefault("bgBlur", "0")
    out.setdefault("bgOpacity", "1")
    out.setdefault("imagePrefix", "")
    out.setdefault("visualMap", "")
    out.setdefault("systemNoteDesc", out.get("systemNoteDesc") or "")
    out.setdefault("reminderMessage", out.get("reminderMessage") or "")
    # profile: полный блок; appearance из исходного description без изменений;
    # непустые значения существующих ключей не перезаписываем.
    existing_profile = out.get("profile") if isinstance(out.get("profile"), dict) else {}
    def _prof(key, default):
        cur = existing_profile.get(key)
        if cur not in (None, "", [], {}):
            return cur
        return default
    src_name = src.get("name") or src.get("char_name") or out.get("name") or ""
    if src_name in (None, "", [], {}):
        src_name = ""
    src_desc_raw = src.get("description")
    if src_desc_raw in (None, "", [], {}):
        src_desc_raw = ""
    if not isinstance(src_desc_raw, str):
        src_desc_raw = "" if src_desc_raw in (None, "", [], {}) else src_desc_raw
    out["profile"] = {
        "name": _prof("name", src_name),
        "age": _prof("age", ""),
        "gender": _prof("gender", ""),
        "appearance": _prof("appearance", src_desc_raw),
        "personality": _prof("personality", src.get("personality") if isinstance(src.get("personality"), str) else ""),
        "background": _prof("background", ""),
        "scenario": _prof("scenario", ""),
        "systemNote": _prof("systemNote", ""),
    }
    # userOverride, chatBackground: значения по умолчанию, если пусто
    if out.get("userOverride") in (None, "", [], {}):
        out["userOverride"] = {"name": "", "description": ""}
    if out.get("chatBackground") in (None, "", [], {}):
        out["chatBackground"] = ""

    result = {"type": "urv-char", "version": 2, "data": out}
    rep = {"filled": filled, "kept_untouched": sorted(set(kept))}
    return result, rep

def remove_format_rules(text):
    """Убрать из systemPrompt только правила формата ответа. Вернуть (новый текст, удалённые строки, число удалённых символов, были ли правила)."""
    original = text or ""
    lines = original.split(chr(10))
    removed = []
    # 1) Удалить блоки [Formatting ...] / [Формат ...] целиком.
    result = []
    i = 0
    n = len(lines)
    while i < n:
        s = lines[i].strip()
        if s.startswith("[Formatting") or s.startswith("[Формат"):
            removed.append(lines[i])
            i += 1
            while i < n:
                t = lines[i].strip()
                if t.startswith("[") or t.startswith("#"):
                    break
                removed.append(lines[i])
                i += 1
            continue
        result.append(lines[i])
        i += 1
    # 2) Удалить отдельные строки-правила формата вне блоков.
    filtered = []
    for line in result:
        low = line.strip().lower()
        if "в конце" in low and "каомодзи" in low and "набора" in low:
            removed.append(line)
            continue
        if "Формат ответа" in line:
            removed.append(line)
            continue
        if "Действия и описания" in line:
            removed.append(line)
            continue
        if "Речь — с новой строке" in line or "Речь - с новой строке" in line:
            removed.append(line)
            continue
        if "Мысль — блоком кода" in line or "Мысль - блоком кода" in line:
            removed.append(line)
            continue
        if "Не пиши сплошными абзацами" in line:
            removed.append(line)
            continue
        if "Не пиши речь без тире" in line:
            removed.append(line)
            continue
        if "Пример правильного ответа" in line:
            removed.append(line)
            continue
        if "Формат каждой реплики" in line:
            removed.append(line)
            continue
        filtered.append(line)
    result = filtered
    # 3) Удалить пустые заголовки markdown, оставшиеся после удаления.
    def is_heading(s):
        return s.lstrip().startswith("#")
    changed = True
    while changed:
        changed = False
        new_result = []
        i = 0
        n = len(result)
        while i < n:
            if is_heading(result[i].strip()):
                j = i + 1
                has_content = False
                while j < n and not is_heading(result[j].strip()):
                    if result[j].strip():
                        has_content = True
                    j += 1
                if not has_content:
                    removed.append(result[i])
                    i += 1
                    changed = True
                    continue
            new_result.append(result[i])
            i += 1
        result = new_result
    new_text = chr(10).join(result)
    if not new_text.strip():
        new_text = ""
    removed_chars = len(original) - len(new_text)
    has_rules = len(removed) > 0
    return new_text, removed, removed_chars, has_rules

def set_reminder(card):
    """Напоминание: убрать правила формата из systemPrompt, записать каноническую строку в reminderMessage.
    Другие поля не трогаем."""
    rep = {}
    if card.get("type") != "urv-char" or not isinstance(card.get("data"), dict):
        card, c = map_to_urv(card)
        rep["структура"] = "карточка была в чужом формате, приведена к urv-char v2"
        if c.get("filled"):
            rep["заполнено"] = c["filled"]
    data = card.setdefault("data", {})
    original_sp = data.get("systemPrompt", "") or ""
    new_sp, removed, removed_chars, has_rules = remove_format_rules(original_sp)
    data["systemPrompt"] = new_sp
    data["reminderMessage"] = REF
    rep["reminderMessage"] = "эталонная строка поставлена"
    rep["name"] = str(data.get("name") or "").strip()
    rep["removed_lines"] = removed
    rep["removed_chars"] = removed_chars
    rep["system_prompt_empty"] = not new_sp.strip()
    rep["reminder_len"] = len(REF)
    rep["has_rules"] = has_rules
    if not has_rules:
        rep["note"] = "в systemPrompt правил формата не было"
    return card, rep

def check_card(card):
    errs, data = [], (card.get("data") or {})
    if data.get("reminderMessage") and data["reminderMessage"] != REF:
        errs.append("reminderMessage не совпадает с эталоном")
    if "Капитан" in json.dumps(data, ensure_ascii=False):
        errs.append("в карточке есть «Капитан»")
    if card.get("type") and card.get("type") != "urv-char":
        errs.append("type не urv-char")
    if not data.get("id"):
        errs.append("нет поля id — приложение может не принять карточку")
    return errs

def read_card(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def write_card(card, path):
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def iter_files(target):
    if os.path.isdir(target):
        for n in sorted(os.listdir(target)):
            if n.lower().endswith(".json") and n.lower() != "forks.json":
                yield os.path.join(target, n)
    else:
        yield target

def run_cli(action, target, out=None):
    total, reps = 0, []
    for p in iter_files(target):
        try:
            card = read_card(p)
            if action == "convert":
                card, rep = map_to_urv(card)
            elif action == "translate":
                card, rep = translate.translate_card(card, target_language=str(_read_settings_raw().get("target_language") or "Русский").strip() or "Русский", method=str(_read_settings_raw().get("translation_method") or "auto").strip().lower() or "auto")
                if rep.get("ok") is False:
                    reps.append("%s: ошибка перевода: %s" % (os.path.basename(p), rep.get("ошибка") or "сбой"))
                    continue
            elif action == "run":
                card, conv_rep = map_to_urv(card)
                card, rep = translate.translate_card(card, target_language=str(_read_settings_raw().get("target_language") or "Русский").strip() or "Русский", method=str(_read_settings_raw().get("translation_method") or "auto").strip().lower() or "auto")
                if rep.get("ok") is False:
                    reps.append("%s: ошибка перевода: %s" % (os.path.basename(p), rep.get("ошибка") or "сбой"))
                    continue
                rep["конвертация"] = conv_rep
                card, remind_rep = set_reminder(card)
                rep["напоминание"] = remind_rep
            elif action == "remind":
                card, rep = set_reminder(card)
            else:
                errs = check_card(card)
                reps.append("%s: %s" % (os.path.basename(p), "OK" if not errs else "; ".join(errs)))
                continue
            rep["file"] = os.path.basename(p)
            rep["notes"] = check_card(card) or ["проверка пройдена"]
            if out:
                write_card(card, os.path.join(out, os.path.basename(p)))
            reps.append(json.dumps(rep, ensure_ascii=False, indent=2))
            total += 1
        except Exception as e:
            reps.append("%s: ОШИБКА %s" % (os.path.basename(p), e))
    print("\n".join(reps))
    print("\nфайлов обработано: %d" % total)

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}

def inside_lib(abs_path):
    rel = os.path.relpath(abs_path, catalog_root())
    return bool(rel) and rel != ".." and not rel.startswith(".." + os.sep) and not os.path.isabs(rel)

def rel_lib(abs_path):
    return os.path.relpath(abs_path, catalog_root()).replace(os.sep, "/")

def image_mime(path):
    return {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".webp": "image/webp", ".gif": "image/gif", ".avif": "image/avif",
    }.get(os.path.splitext(path)[1].lower(), "application/octet-stream")

def _strip_css_blocks(text):
    placeholders = []

    def _hold(m):
        placeholders.append(m.group(0))
        return "\x00PH_%d\x00" % (len(placeholders) - 1)

    t = re.sub(r"\{\{[^{}]*\}\}", _hold, text)
    t = re.sub(r"/\*[\s\S]*?\*/", " ", t)
    t = re.sub(r"@(?:import|charset)\b[^;]*;", " ", t, flags=re.I)

    def _is_css(sel, body):
        sel_s = sel.strip()
        return (":" in body or ";" in body or not body.strip()
                or sel_s.startswith(("@", ".", "#", ":")))

    block_re = re.compile(r"([^{}\n]*)\{([^{}]*)\}")
    for _ in range(10):
        changed = False

        def _drop(m):
            nonlocal changed
            if _is_css(m.group(1), m.group(2)):
                changed = True
                return " "
            return m.group(0)

        t = block_re.sub(_drop, t)
        if not changed:
            break

    # Срезаем обрезанные в конце файла CSS-блоки без закрывающей '}'.
    tail_re = re.compile(r"([^{}\n]*)\{([^{}]*)$")
    for _ in range(4):
        m = tail_re.search(t)
        if not m or not _is_css(m.group(1), m.group(2)):
            break
        t = t[:m.start()] + " "

    for i, val in enumerate(placeholders):
        t = t.replace("\x00PH_%d\x00" % i, val)
    return t

def clean_text(raw, single_line=True):
    """Чистим HTML и CSS из описания. Без подмены {{user}} на «Капитан»."""
    t = str(raw or "")
    t = re.sub(r"<style\b[^>]*>[\s\S]*?</style>", " ", t, flags=re.I)
    t = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", " ", t, flags=re.I)
    t = re.sub(r"<!--[\s\S]*?-->", " ", t)
    t = re.sub(r"</?[a-zA-Z!][^>]*>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"<style\b[^>]*>[\s\S]*?</style>", " ", t, flags=re.I)
    t = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", " ", t, flags=re.I)
    t = re.sub(r"</?[a-zA-Z!][^>]*>", " ", t)
    t = _strip_css_blocks(t)
    if single_line:
        return re.sub(r"\s+", " ", t).strip()
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in t.split("\n")]
    t = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", t).strip()

def clip_words(text, limit=300):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    if len(cut) < limit // 2:
        cut = t[:limit].rstrip()
    return cut + "…"

_MD_LEAD_RE = re.compile(r"^[\s#*_]+")
_SERVICE_WORDS = (
    "formatting", "rules", "instructions", "system",
    "правила", "инструкц", "системн",
)
_SERVICE_CHARS = set("[]{}<>|/=*#:`~•")

def strip_markup(text):
    """Снять ведущую markdown-разметку строк: ###, ##, #, **, *, _. Только для показа."""
    lines = []
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    for line in raw.split("\n"):
        lines.append(_MD_LEAD_RE.sub("", line).replace("**", "").replace("__", "").rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

def _mostly_marks(para):
    marks = sum(1 for ch in para if ch in _SERVICE_CHARS)
    return marks * 2 > max(len(para), 1)

def _is_service_para(para):
    """Служебный блок: скобки, заголовок, слово-команда, много пометок."""
    if para.startswith(("[", "#", "{", "<")):
        return True
    if para.lower().startswith(_SERVICE_WORDS):
        return True
    return _mostly_marks(para)

def descriptive_paragraph(text, min_len=40):
    """Первый обычный абзац описания: без служебных блоков и разметки."""
    cleaned = clean_text(text, single_line=False)
    for block in re.split(r"\n\s*\n+", cleaned):
        raw_para = re.sub(r"\s+", " ", block).strip()
        if not raw_para:
            continue
        para = re.sub(r"\s+", " ", strip_markup(raw_para)).strip()
        if len(para) < min_len or _is_service_para(raw_para) or _is_service_para(para):
            continue
        return para
    return ""

def _lore_entries(data):
    lb = data.get("lorebook")
    entries = list(lb.values()) if isinstance(lb, dict) else (lb if isinstance(lb, list) else [])
    return [e for e in entries if isinstance(e, dict) and e.get("enabled") is not False]

def _entry_mentions(entry, name):
    low = name.lower()

    def _has(value):
        if isinstance(value, str):
            return low in value.lower()
        if isinstance(value, list):
            return any(isinstance(x, str) and low in x.lower() for x in value)
        return False

    return _has(entry.get("name")) or _has(entry.get("keys"))

def lorebook_excerpt(data, own_only=False):
    """Первая включённая запись lorebook с осмысленным content.
    own_only=True — только записи, где в name или keys есть имя персонажа."""
    name = str(data.get("name") or "").strip()
    if own_only and not name:
        return ""
    for entry in _lore_entries(data):
        if own_only and not _entry_mentions(entry, name):
            continue
        para = descriptive_paragraph(entry.get("content"), 40)
        if para:
            return para
    return ""

_SECTION_WORDS = ("overview", "профиль", "описание", "character", "description", "appearance")

_ABBREV_RE = re.compile(
    r"(?:^|[\s(\[«'])"
    r"(?:т\.\s?д|т\.\s?е|т\.\s?п|и\.\s?т\.\s?д|др|проф|гг|ул|стр|рис|им|mr|mrs|ms|dr|prof|st|jr|sr|e\.g|i\.e|vs|etc)\.$",
    re.I,
)

def split_sentences(text):
    """Делит текст на целые предложения по . ! ?. Сокращения вроде «т.д.» не режет."""
    out, buf = [], ""
    for i, ch in enumerate(text):
        buf += ch
        if ch not in ".!?":
            continue
        nxt = text[i + 1:i + 2]
        if nxt and not nxt.isspace() and nxt not in "\"'»”)":
            continue
        if ch == ".":
            word = re.search(r"([A-Za-zА-Яа-яЁё]+)$", buf[:-1].rstrip())
            if _ABBREV_RE.search(buf):
                continue
            if word and len(word.group(1)) <= 1:
                continue
        chunk = buf.strip()
        if chunk:
            out.append(chunk)
        buf = ""
    tail = buf.strip()
    if tail:
        out.append(tail)
    return out

def _heading_rest(line):
    """Если строка — заголовок «### …», «## …» или «**…**», вернуть текст после слова."""
    m = re.match(r"^\s*(?:#{1,6}|\*\*)\s*(.*)$", line)
    if not m:
        return None
    rest = m.group(1).strip().lstrip("*_ \t")
    low = rest.lower()
    for word in _SECTION_WORDS:
        if low.startswith(word):
            return rest[len(word):].lstrip(" \t*_:-—")
    return None

def section_excerpt(text):
    """Первые два целых предложения раздела Overview / Профиль / Описание / …"""
    lines = clean_text(text, single_line=False).split("\n")
    body, started = [], False
    for line in lines:
        head = _heading_rest(line)
        if head is not None:
            if started:
                break
            started = True
            if head:
                body.append(head)
            continue
        if started:
            if line.strip().startswith(("[", "<", "{")):
                break
            body.append(line)
    if not started:
        return ""
    para = strip_markup(re.sub(r"\s+", " ", " ".join(body))).strip()
    para = re.sub(r"(?:^|\s)#{1,6}\s*", " ", para)
    para = re.sub(r"\s+", " ", para).strip()
    sentences = split_sentences(para)
    if not sentences:
        return ""
    first = sentences[0]
    if len(first) > 200 or len(sentences) == 1:
        return first
    return first + " " + sentences[1]

def pick_description(data):
    section = section_excerpt(data.get("systemPrompt"))
    if not section or len(section) < 20:
        section = section_excerpt(data.get("system_prompt"))
    if section and len(section) >= 20:
        return section
    profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    first_mes = data.get("first_mes")
    if isinstance(first_mes, list):
        first_mes = first_mes[0] if first_mes else ""
    candidates = [
        descriptive_paragraph(data.get("description"), 20),
        descriptive_paragraph(data.get("personality"), 20),
        descriptive_paragraph(data.get("scenario"), 20),
        descriptive_paragraph(profile.get("background"), 20),
        descriptive_paragraph(profile.get("personality"), 20),
        descriptive_paragraph(profile.get("appearance"), 20),
        descriptive_paragraph(profile.get("scenario"), 20),
        descriptive_paragraph(first_mes, 20),
        lorebook_excerpt(data, own_only=True),
        descriptive_paragraph(data.get("systemPrompt"), 40),
        descriptive_paragraph(data.get("system_prompt"), 40),
        lorebook_excerpt(data),
    ]
    for candidate in candidates:
        if len(candidate) >= 20:
            return clip_words(candidate, 300)
    return "описание не заполнено"

def resolve_avatar(value, card_dir):
    raw = value.strip() if isinstance(value, str) else ""
    if not raw:
        return None
    if re.match(r"^data:image/", raw, re.I) or re.match(r"^https?://", raw, re.I):
        return {"kind": "url", "url": raw}
    for abs_path in (
        os.path.abspath(os.path.join(card_dir, raw)),
        os.path.abspath(os.path.join(catalog_root(), raw)),
    ):
        if not inside_lib(abs_path) or os.path.splitext(abs_path)[1].lower() not in IMAGE_EXT:
            continue
        try:
            if os.path.isfile(abs_path):
                return {"kind": "local", "rel": rel_lib(abs_path)}
        except OSError:
            pass
    return None

def walk_json(dir_path, out, depth=0, ignored=None):
    try:
        entries = sorted(os.listdir(dir_path))
    except OSError:
        return
    for name in entries:
        if name == "node_modules":
            continue
        abs_path = os.path.join(dir_path, name)
        if os.path.isdir(abs_path):
            # скрытые каталоги не обходим, но сами json-файлы собираем
            if name.startswith("."):
                continue
            if depth < 3:
                walk_json(abs_path, out, depth + 1, ignored)
        else:
            if name.lower().endswith(".json"):
                out.append(abs_path)
            elif ignored is not None:
                ignored.append(abs_path)

def _card_data(card):
    if isinstance(card, dict):
        if isinstance(card.get("data"), dict):
            d = card["data"]
            if isinstance(d.get("data"), dict):
                d = d["data"]
            return d
        return card
    return {}

def _reminder_text_of(card):
    """Текст напоминания из самой карточки: работает и для urv, и для исходного формата."""
    if not isinstance(card, dict):
        return ""
    if card.get("type") == "urv-char" and isinstance(card.get("data"), dict):
        d = card["data"]
        for key in ("reminderMessage", "reminder_message"):
            val = d.get(key)
            if isinstance(val, str):
                return val
            if val not in (None, "", [], {}):
                return str(val)
        return ""
    d = _card_data(card)
    if isinstance(d, dict):
        for key in ("post_history_instructions", "postHistoryInstructions",
                    "reminderMessage", "reminder_message"):
            val = d.get(key)
            if isinstance(val, str):
                return val
            if val not in (None, "", [], {}):
                return str(val)
    for key in ("post_history_instructions", "postHistoryInstructions",
                "reminderMessage", "reminder_message"):
        val = card.get(key)
        if isinstance(val, str):
            return val
        if val not in (None, "", [], {}):
            return str(val)
    return ""

def _format_label(card):
    if not isinstance(card, dict):
        return "другой формат"
    if card.get("type") == "urv-char" and isinstance(card.get("data"), dict):
        ver = card.get("version")
        if ver is None:
            ver = card.get("data", {}).get("version")
        if ver is None:
            return "URV"
        return "URV v%s" % ver
    # spec читаем и из карточки, и из data
    spec_name = None
    for obj in (card, _card_data(card)):
        if isinstance(obj, dict):
            if spec_name is None:
                spec_name = obj.get("spec")
    if spec_name == "chara_card_v2":
        return "Character Card v2"
    if spec_name == "chara_card_v1":
        return "Character Card v1"
    # плоская v1
    for obj in (card, _card_data(card)):
        if isinstance(obj, dict) and ("char_name" in obj or "char_persona" in obj):
            return "Character Card v1"
    return "другой формат"

def _language_label(card):
    if not isinstance(card, dict):
        return "?"
    d = _card_data(card)
    if not isinstance(d, dict):
        d = {}
    parts = []
    for key in ("systemPrompt", "system_prompt", "description", "systemNoteDesc", "scenario"):
        val = d.get(key)
        if isinstance(val, str):
            parts.append(val)
    fm = (d.get("firstMessage") or d.get("first_mes") or d.get("first_message")
          or d.get("char_greeting"))
    if isinstance(fm, list):
        for x in fm:
            if isinstance(x, str):
                parts.append(x)
    elif isinstance(fm, str):
        parts.append(fm)
    alt = d.get("alternate_greetings")
    if isinstance(alt, list):
        for x in alt:
            if isinstance(x, str):
                parts.append(x)
    text = " ".join(parts)
    cyr = len(re.findall(r"[А-Яа-яЁё]", text))
    lat = len(re.findall(r"[A-Za-z]", text))
    if cyr + lat == 0:
        return "?"
    return "RU" if cyr > lat else "EN"

def build_catalog_for(root, kind="input"):
    root = os.path.abspath(root)
    files = []
    ignored = []
    if os.path.isdir(root):
        walk_json(root, files, ignored=ignored)
    log_line("Каталог: %s — найдено файлов: %d (json)%s" % (
        root, len(files),
        ("; проигнорировано: %d (%s)" % (len(ignored), ", ".join(os.path.basename(x) for x in ignored))) if ignored else ""))
    items = []
    for abs_path in files:
        rel = os.path.relpath(abs_path, root).replace(os.sep, "/")
        basename = os.path.basename(abs_path)
        stem = os.path.splitext(basename)[0]
        try:
            with open(abs_path, encoding="utf-8-sig") as f:
                card = json.load(f)
            parsed = True
        except Exception:
            parsed = False
            card = None
        if not parsed:
            if kind == "input":
                labels = ["битый JSON", "без напоминания"]
            else:
                labels = ["?", "без напоминания"]
            items.append({
                "file": rel,
                "name": stem,
                "description": "файл не читается как JSON",
                "tags": [],
                "greetings": 0,
                "avatar": None,
                "mark": "битый JSON",
                "badge": "битый JSON",
                "format": "broken",
                "tab": kind,
                "labels": labels,
            })
            continue
        d = _card_data(card)
        if not isinstance(d, dict) or not d:
            if kind == "input":
                labels = ["битый JSON", "без напоминания"]
            else:
                labels = ["?", "без напоминания"]
            items.append({
                "file": rel,
                "name": stem,
                "description": "в файле нет объекта data",
                "tags": [],
                "greetings": 0,
                "avatar": None,
                "mark": "битый JSON",
                "badge": "битый JSON",
                "format": "broken",
                "tab": kind,
                "labels": labels,
            })
            continue
        is_urv = (isinstance(card, dict) and card.get("type") == "urv-char"
                  and isinstance(card.get("data"), dict))
        profile = d.get("profile") if isinstance(d.get("profile"), dict) else {}
        name = str(d.get("name") or d.get("char_name") or profile.get("name")
                   or stem).strip()
        tags = [str(t).strip() for t in (d.get("tags") or []) if str(t).strip()] if isinstance(d.get("tags"), list) else []
        greetings = 0
        if isinstance(d.get("firstMessage"), list):
            greetings += len(d.get("firstMessage"))
        elif d.get("firstMessage"):
            greetings += 1
        foreign_first = (d.get("first_mes") or d.get("first_message")
                        or d.get("char_greeting"))
        if foreign_first and not d.get("firstMessage"):
            if isinstance(foreign_first, list):
                greetings += len(foreign_first)
            else:
                greetings += 1
        alternates = d.get("alternate_greetings")
        if isinstance(alternates, list):
            greetings += len(alternates)
        elif alternates and not d.get("firstMessage"):
            greetings = max(greetings, 1)
        mark = None if is_urv else "чужой формат"
        if kind == "input":
            labels = [_format_label(card),
                      ("напоминание есть" if _reminder_text_of(card).strip() else "без напоминания")]
        else:
            labels = [_language_label(card),
                      ("напоминание есть" if _reminder_text_of(card).strip() else "без напоминания")]
            if is_urv:
                labels = labels + ["URV v2"]
        items.append({
            "file": rel,
            "name": name or "Без имени",
            "description": pick_description(d),
            "tags": tags,
            "greetings": greetings,
            "avatar": resolve_avatar(d.get("avatar"), os.path.dirname(abs_path)),
            "mark": mark,
            "badge": mark,
            "format": "urv-char" if is_urv else "foreign",
            "tab": kind,
            "labels": labels,
        })
    items.sort(key=lambda x: x["name"].lower())
    return {"items": items, "total": len(items), "missing": not os.path.isdir(root)}

def build_catalog():
    """Совместимость: каталог входных карточек."""
    return build_catalog_for(INPUT_DIR, "input")

def inside_dir(abs_path, root):
    root = os.path.abspath(root)
    try:
        rel = os.path.relpath(abs_path, root)
    except ValueError:
        return False
    return bool(rel) and rel != ".." and not rel.startswith(".." + os.sep) and not os.path.isabs(rel)

def resolve_card_path(rel, dir_key=None):
    raw = unquote(str(rel or "")).replace("\\", "/").lstrip("/")
    roots = []
    if dir_key == "input":
        roots = [INPUT_DIR]
    elif dir_key == "output":
        roots = [OUT_DIR]
    else:
        roots = [INPUT_DIR, OUT_DIR]
    for root in roots:
        abs_path = os.path.abspath(os.path.join(root, *raw.split("/"))) if raw else root
        if inside_dir(abs_path, root) and os.path.isfile(abs_path):
            return abs_path
    raise ValueError("карточка не найдена в каталоге")

def resolve_avatar_path(rel):
    raw = unquote(str(rel or "")).replace("\\", "/").lstrip("/")
    for root in (INPUT_DIR, OUT_DIR, catalog_root()):
        abs_path = os.path.abspath(os.path.join(root, raw))
        if inside_dir(abs_path, root) and os.path.isfile(abs_path) and image_mime(abs_path) != "application/octet-stream":
            return abs_path
    raise ValueError("картинка не найдена в каталоге")

def _read_forks_list():
    try:
        with open(FORKS_LIST, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"forks": []}
    if isinstance(data, dict) and isinstance(data.get("forks"), list):
        return data
    if isinstance(data, list):
        return {"forks": data}
    return {"forks": []}

def _write_forks_list(data):
    os.makedirs(FORKS_DIR, exist_ok=True)
    tmp = FORKS_LIST + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, FORKS_LIST)

def resolve_fork_path(name):
    raw = unquote(str(name or "")).replace("\\", "/").strip()
    if not raw or "/" in raw or raw.startswith(".") or not raw.lower().endswith(".json"):
        raise ValueError("неверный файл форка")
    abs_path = os.path.abspath(os.path.join(FORKS_DIR, raw))
    if not inside_dir(abs_path, FORKS_DIR) or not os.path.isfile(abs_path):
        raise ValueError("файл форка не найден")
    return abs_path

def resolve_source_path(name):
    raw = unquote(str(name or "")).replace("\\", "/").strip()
    if not raw or "/" in raw or raw.startswith(".") or not raw.lower().endswith(".json"):
        raise ValueError("неверный файл источника")
    abs_path = os.path.abspath(os.path.join(FORK_SOURCES_DIR, raw))
    if not inside_dir(abs_path, FORK_SOURCES_DIR) or not os.path.isfile(abs_path):
        raise ValueError("исходная карточка не найдена в input\\NSFW")
    return abs_path

def list_fork_sources():
    items = []
    if os.path.isdir(FORK_SOURCES_DIR):
        for n in sorted(os.listdir(FORK_SOURCES_DIR)):
            if not n.lower().endswith(".json") or n.startswith("_"):
                continue
            p = os.path.join(FORK_SOURCES_DIR, n)
            if os.path.isfile(p):
                items.append({"file": n, "name": os.path.splitext(n)[0]})
    return {"items": items, "dir": FORK_SOURCES_DIR, "missing": not os.path.isdir(FORK_SOURCES_DIR)}

def fork_output_name(source_name, title):
    stem = os.path.splitext(os.path.basename(source_name))[0]
    if stem.lower().endswith("_source"):
        stem = stem[:-7]
    stem = re.sub(r"[^0-9A-Za-zА-Яа-яЁё._-]+", "_", stem).strip("._") or "fork"
    return stem + "_RU.json"

def build_forks_catalog():
    """Локальный каталог форков: только forks.json и файлы карточек в forks."""
    entries = _read_forks_list().get("forks", [])
    items = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        fname = str(entry.get("file") or "").strip()
        if not fname:
            continue
        abs_path = os.path.abspath(os.path.join(FORKS_DIR, fname))
        title = str(entry.get("title") or fname).strip()
        source = str(entry.get("source") or "").strip()
        source_lang = str(entry.get("source_language") or "EN").strip().upper()
        item = {
            "file": fname, "name": title, "title": title, "source": source,
            "source_language": source_lang, "description": "", "tags": [],
            "greetings": 0, "avatar": None, "labels": [], "mark": "",
            "format": "missing", "tab": "forks", "exists": False,
        }
        if not inside_dir(abs_path, FORKS_DIR) or not os.path.isfile(abs_path):
            item["labels"] = ["файл не найден"]
            item["mark"] = "файл не найден"
            items.append(item)
            continue
        try:
            card = read_card(abs_path)
        except Exception:
            item["labels"] = ["битый JSON"]
            item["mark"] = "битый JSON"
            items.append(item)
            continue
        d = _card_data(card)
        item["exists"] = True
        item["format"] = "urv-char" if (isinstance(card, dict) and card.get("type") == "urv-char") else "foreign"
        item["description"] = pick_description(d)
        item["avatar"] = resolve_avatar(d.get("avatar"), os.path.dirname(abs_path))
        fm = d.get("firstMessage")
        if isinstance(fm, list):
            item["greetings"] = len(fm)
        elif fm:
            item["greetings"] = 1
        lang = _language_label(card)
        rem_ok = isinstance(d, dict) and d.get("reminderMessage") == REF
        translated = (lang == "RU")
        labels = []
        if source_lang == "EN":
            labels.append("источник EN")
        if translated:
            labels.append("перевод RU")
        else:
            labels.append("язык: %s" % lang)
        labels.append("напоминание есть" if rem_ok else "без напоминания")
        if item["format"] == "urv-char":
            labels.append("URV v2")
        item["labels"] = labels
        if source_lang == "EN" and translated and rem_ok:
            item["mark"] = "переведено · напоминание"
        elif translated:
            item["mark"] = "нет напоминания"
        else:
            item["mark"] = "не переведено"
        items.append(item)
    return {"items": items, "total": len(items)}

def make_fork(source_file, source_url):
    """Сделать форк: Chub v2 из input\\NSFW -> urv, DeepL только, напоминание, проверка, запись в forks."""
    url = str(source_url or "").strip()
    if not re.match(r"^https?://(www\.)?chub\.ai/characters/\S+$", url):
        raise ValueError("укажите ссылку на источник Chub: https://chub.ai/characters/...")
    src_path = resolve_source_path(source_file)
    card = read_card(src_path)
    if not (isinstance(card, dict) and card.get("spec") == "chara_card_v2" and isinstance(card.get("data"), dict)):
        raise ValueError("источник должен быть карточкой Chub chara_card_v2")
    log_line("Форк: старт %s -> %s" % (os.path.basename(src_path), url))
    key, _ksrc = effective_key("deepl")
    if not key:
        msg = "DeepL: ключ не задан. Форк остановлен, файлы не записаны."
        log_line("Форк: ошибка: " + msg)
        raise ValueError(msg)
    chk = check_provider("deepl")
    if not chk.get("ok"):
        msg = "DeepL: ключ или сеть недоступны (%s). Форк остановлен, файлы не записаны." % (chk.get("message") or "ошибка")
        log_line("Форк: ошибка: " + msg)
        raise ValueError(msg)
    card, conv_rep = map_to_urv(card)
    card, tr_rep = translate.translate_card(card, target_language="Русский", method="deepl")
    if tr_rep.get("ok") is False:
        msg = "DeepL: перевод не выполнен (%s). Форк остановлен, файлы не записаны." % (tr_rep.get("ошибка") or "сбой")
        log_line("Форк: ошибка: " + msg)
        raise ValueError(msg)
    if tr_rep.get("fallback"):
        raise ValueError("для форка запрещён fallback. Форк остановлен, файлы не записаны.")
    engine = str(tr_rep.get("движок") or "")
    if "DeepL" not in engine or "Inferway" in engine:
        raise ValueError("для форка разрешён только DeepL (движок: %s). Форк остановлен, файлы не записаны." % engine)
    card, remind_rep = set_reminder(card)
    errs = check_card(card)
    if errs:
        msg = "проверка не пройдена: %s. Форк остановлен, файлы не записаны." % "; ".join(errs)
        log_line("Форк: ошибка: " + msg)
        raise ValueError(msg)
    data_obj = card.get("data") or {}
    title = str(data_obj.get("name") or "").strip() or os.path.splitext(os.path.basename(src_path))[0]
    out_name = fork_output_name(src_path, title)
    out_path = os.path.join(FORKS_DIR, out_name)
    existing = _read_forks_list().get("forks", [])
    if os.path.exists(out_path) or any(isinstance(e, dict) and e.get("file") == out_name for e in existing):
        msg = "форк %s уже есть в forks. Файл не перезаписан." % out_name
        log_line("Форк: ошибка: " + msg)
        raise ValueError(msg)
    os.makedirs(FORKS_DIR, exist_ok=True)
    write_card(card, out_path)
    forks_data = _read_forks_list()
    forks_data.setdefault("forks", [])
    forks_data["forks"].append({
        "file": out_name,
        "title": title,
        "source": url,
        "source_language": "EN",
    })
    try:
        _write_forks_list(forks_data)
    except Exception:
        try:
            os.remove(out_path)
        except OSError:
            pass
        raise
    final_errs = check_card(read_card(out_path))
    check_res = final_errs if final_errs else ["проверка пройдена"]
    log_line("Форк: %s создан (DeepL), проверка: %s" % (out_name, "; ".join(check_res)))
    return {
        "ok": True,
        "action": "fork",
        "actions": ["fork"],
        "file": os.path.basename(src_path),
        "written": "forks/" + out_name,
        "title": title,
        "source": url,
        "check": check_res,
        "log": [
            {"конвертация": conv_rep},
            {"перевод": tr_rep},
            {"напоминание": remind_rep},
            {"проверка": check_res},
        ],
        "diff": [],
        "note": "Форк записан в forks и добавлен в forks.json",
    }

def display_value(value):
    if value is None:
        return "—"
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)

def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            name = prefix + str(key)
            if isinstance(item, dict):
                for sub, val in flatten(item, name + "."):
                    yield sub, val
            else:
                yield name, item
    else:
        yield prefix or "значение", value

def diff_cards(before, after):
    a, b = dict(flatten(before)), dict(flatten(after))
    keys = list(a.keys()) + [k for k in b if k not in a]
    return [
        {"field": k, "before": display_value(a.get(k)), "after": display_value(b.get(k))}
        for k in keys
        if a.get(k) != b.get(k)
    ]

def run_batch(rel, actions, preview=False, dir_key=None):
    """Несколько действий над карточкой по порядку: конвертация, напоминание, проверка.
    Исходник не трогаем, пишем результат в output/<имя файла>."""
    abs_path = resolve_card_path(rel, dir_key)
    card = read_card(abs_path)
    before = json.loads(json.dumps(card, ensure_ascii=False))
    order = ["convert", "translate", "remind", "check"]
    run_list = []
    for a in order:
        if a in (actions or []) and a not in run_list:
            run_list.append(a)
    log = []
    check_result = None
    remind_details = {}
    has_write = False
    write_allowed = True
    note = ""
    for action in run_list:
        if action == "convert":
            card, rep = map_to_urv(card)
            log.append({"конвертация": rep})
            has_write = True
        elif action == "translate":
            card, rep = translate.translate_card(card, target_language=str(_read_settings_raw().get("target_language") or "Русский").strip() or "Русский", method=str(_read_settings_raw().get("translation_method") or "auto").strip().lower() or "auto")
            log.append({"перевод": rep})
            if rep.get("ok") is False:
                write_allowed = False
                if not note:
                    note = str(rep.get("ошибка") or "перевод не выполнен")
            else:
                has_write = True
        elif action == "remind":
            card, rep = set_reminder(card)
            log.append({"напоминание": rep})
            has_write = True
            remind_details = {
                "removed_lines": rep.get("removed_lines", []),
                "removed_chars": rep.get("removed_chars", 0),
                "system_prompt_empty": rep.get("system_prompt_empty", False),
                "reminder_len": rep.get("reminder_len", 0),
                "reminder_text": REF,
                "has_rules": rep.get("has_rules", False),
                "name": rep.get("name", ""),
            }
        elif action == "check":
            errs = check_card(card)
            res = errs if errs else ["проверка пройдена"]
            log.append({"проверка": res})
            check_result = res
        else:
            raise ValueError("неизвестное действие: " + str(action))
    if check_result is None:
        check_result = check_card(card)
        if not check_result:
            check_result = ["проверка пройдена"]
    diff = [] if not has_write else diff_cards(before, card)
    written = None
    note = ""
    if has_write and write_allowed and not preview:
        out_dir = OUT_DIR
        os.makedirs(out_dir, exist_ok=True)
        target = os.path.join(out_dir, os.path.basename(abs_path))
        fresh = json.dumps(card, ensure_ascii=False, indent=2)
        if os.path.isfile(target):
            try:
                with open(target, encoding="utf-8") as f:
                    if f.read() == fresh:
                        note = "результат уже лежит в output, файл не перезаписан"
                        diff = []
            except Exception:
                pass
        if not note:
            write_card(card, target)
        written = os.path.relpath(target, HERE).replace(os.sep, "/")
    resp = {
        "action": run_list[0] if len(run_list) == 1 else "batch",
        "actions": run_list,
        "file": rel_lib(abs_path),
        "diff": diff,
        "log": log,
        "check": check_result,
        "written": written,
        "unchanged": not diff,
        "note": note,
        "preview": preview,
    }
    if "remind" in run_list:
        resp.update(remind_details)
    return resp


def run_action(rel, action, preview=False, dir_key=None):
    return run_batch(rel, [action], preview=preview, dir_key=dir_key)




PAGE = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>URV-CHAR V2 — каталог и правка</title><style>
:root{--bg:#0a0b10;--panel:#12141c;--panel2:#181b25;--line:#272c3b;--text:#eceef6;
--muted:#9aa3bb;--accent:#8fb7ff;--accent2:#ffa7bd;--gold:#e6c78d;--ok:#8fe0b0;--bad:#ff9a9a}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:
 radial-gradient(1000px 560px at 12% -12%,rgba(143,183,255,.13),transparent 62%),
 radial-gradient(880px 480px at 92% -4%,rgba(255,167,189,.10),transparent 58%),var(--bg);
 color:var(--text);font-family:"Inter","Segoe UI",system-ui,-apple-system,Arial,sans-serif;
 font-size:17px;line-height:1.5;min-height:100vh;-webkit-font-smoothing:antialiased}
.wrap{max-width:1180px;margin:0 auto;padding:34px 22px 90px}
.kicker{font-size:16px;letter-spacing:.18em;text-transform:uppercase;color:var(--muted)}
h1{font-size:34px;line-height:1.15;margin:10px 0 8px;font-weight:700;letter-spacing:-.01em}
h1 span{color:var(--accent2)}
.sub{color:var(--muted);margin:0 0 24px;max-width:70ch}
.toolbar{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:20px}
input[type=search]{flex:1 1 300px;min-width:220px;background:var(--panel);border:1px solid var(--line);
 border-radius:12px;padding:13px 16px;color:var(--text);font-size:17px;outline:none}
input[type=search]:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(143,183,255,.16)}
.count{color:var(--muted);font-size:16px;white-space:nowrap}
.panel{background:linear-gradient(180deg,var(--panel) 0%,var(--panel2) 100%);border:1px solid var(--line);
 border-radius:16px;padding:20px;margin-bottom:22px}
.panel h2{font-size:16px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0 0 14px;font-weight:600}
.sel{display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-bottom:16px}
.sel .who{font-size:19px;font-weight:600;min-width:220px}
.sel .who small{display:block;font-weight:400;color:var(--muted);font-size:16px;margin-top:2px;word-break:break-word}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-left:auto}
.desc{color:#cfd6e6;margin:0 0 4px;max-width:90ch;overflow-wrap:anywhere}
button{font-family:inherit;font-size:17px;border-radius:12px;padding:12px 20px;cursor:pointer;
 border:1px solid transparent;background:#232a3b;color:var(--text);transition:.15s}
button:hover:not(:disabled){filter:brightness(1.14)}
button:disabled{opacity:.42;cursor:not-allowed}
button.primary{background:var(--accent);color:#0a1018;font-weight:600}
button.ghost{background:transparent;border-color:var(--line);color:#cdd6ea}
button:focus-visible{outline:2px solid var(--accent2);outline-offset:2px}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fill,minmax(200px,1fr))}
.card{background:linear-gradient(180deg,var(--panel) 0%,var(--panel2) 100%);border:1px solid var(--line);
 border-radius:16px;padding:0;overflow:hidden;text-align:left;color:inherit;display:flex;flex-direction:column}
.card:hover{border-color:#3e4a63}
.card[aria-pressed=true]{border-color:var(--accent);box-shadow:0 0 0 2px rgba(143,183,255,.35)}
.cover{position:relative;aspect-ratio:1/1;background:#0d1018;display:flex;align-items:center;justify-content:center;overflow:hidden}
.cover img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.cover .letter{font-size:56px;font-weight:700;color:#4a5470}
.name{font-size:19px;font-weight:600;margin:14px 14px 8px;line-height:1.3}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:0 14px 16px}
.tag{font-size:16px;color:#b3bdd4;background:#0f141d;border:1px solid #252e3e;border-radius:999px;padding:3px 10px}
.result{margin-top:16px;display:none}
.result.on{display:block}
.changes{width:100%;border-collapse:collapse;margin:0 0 14px;font-size:16px;table-layout:fixed}
.changes th,.changes td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
.changes th{color:var(--muted);font-weight:600}
.changes td{color:#dbe2f2}
.changes td.before{color:#f0b3b3}
.changes td.after{color:var(--ok)}
pre{background:#0b0e15;border:1px solid var(--line);border-radius:12px;padding:14px;margin:0;
 overflow:visible;max-height:none;color:#c8e6ff;font-size:16px;white-space:pre-wrap;word-break:break-word}
.note{color:var(--muted);font-size:16px}
.empty{color:var(--muted);padding:26px 0}
@media (max-width:560px){.wrap{padding:24px 16px 70px}h1{font-size:27px}.grid{grid-template-columns:1fr 1fr;gap:12px}.actions{margin-left:0;width:100%}}
.tabs{display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap}
.tab{background:transparent;border:1px solid var(--line);color:#cdd6ea;border-radius:12px;padding:10px 16px;cursor:pointer;font-size:17px}
.tab.active{background:var(--accent);color:#0a1018;font-weight:600;border-color:transparent}
.tabCount{display:inline-block;margin-left:8px;background:#0f141d;color:#b3bdd4;border-radius:999px;padding:1px 8px;font-size:15px}
.tab.active .tabCount{background:rgba(0,0,0,.18);color:#0a1018}
.labels{display:flex;flex-wrap:wrap;gap:6px;margin:0 14px 8px;font-size:14px;color:var(--muted)}
.label{background:#0f141d;border:1px solid #252e3e;border-radius:999px;padding:2px 8px;white-space:nowrap}
.resultTop,.resultBottom{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}
.resultBottom{margin-top:12px;margin-bottom:0}
.openBtns{display:flex;flex-wrap:wrap;gap:10px;margin-left:auto}
.logWrap{position:relative}
.resultScroll{max-height:none;overflow:visible;padding-right:0}
#log{max-height:none;overflow:visible;font-family:monospace,monospace}
@media (max-width:560px){.openBtns{margin-left:0;width:100%}}
.setRow{display:grid;gap:8px;padding:14px;border:1px solid var(--line);border-radius:12px;margin-bottom:10px}
.state{color:var(--muted);font-size:15px;word-break:break-word}
.settings .actions{margin-left:0}
.forkLinks{display:flex;flex-wrap:wrap;gap:10px;padding:0 14px 14px}
.srcLink{color:var(--accent);font-size:15px;text-decoration:none}
.srcLink:hover{text-decoration:underline}
.forkCard{cursor:pointer}
</style></head><body><div class="wrap">
<div class="kicker">urv-char v2 · каталог и правка</div>
<h1>Каталог <span>карточек</span></h1>
<p class="sub">Выбери карточку, потом действие. Результат пишется в папку <b>output</b> рядом с программой. Исходники не меняются.</p>

<div class="toolbar">
  <input id="q" type="search" placeholder="Поиск по имени, тегам и описанию…" aria-label="Поиск по имени, тегам и описанию">
  <button id="bRefresh" class="ghost" type="button">Обновить</button>
  <button id="bOpenInputCat" class="ghost" type="button">Открыть input</button>
  <button id="bOpenOutputCat" class="ghost" type="button">Открыть output</button>
  <button id="bOpenForksCat" class="ghost" type="button">Открыть forks</button>
  <div class="count" id="count"></div>
</div>

<div class="panel">
  <h2>Выбранная карточка</h2>
  <div class="sel">
    <div class="who" id="selName">Ничего не выбрано<small>Нажми на карточку ниже</small></div>
    <div class="actions">
      <label class="cbLabel"><input type="checkbox" id="cbConvert" disabled> Конвертация</label>
      <label class="cbLabel"><input type="checkbox" id="cbTranslate" disabled> Перевод</label>
      <label class="cbLabel"><input type="checkbox" id="cbRemind" disabled> Напоминание</label>
      <label class="cbLabel"><input type="checkbox" id="cbCheck" disabled> Проверка</label>
      <button id="bRun" class="primary" disabled>Выполнить</button>
    </div>
    <p class="note" id="cbReason"></p>
  </div>
  <p class="desc" id="selDesc"></p>
  <div class="result" id="result">
    <div class="resultTop">
      <button id="bHomeTop" class="ghost" type="button">На главную</button>
      <button id="bCopyLog" class="ghost" type="button">Копировать лог</button>
      <div class="openBtns">
        <button id="bOpenInputRes" class="ghost" type="button">Открыть input</button>
        <button id="bOpenOutputRes" class="ghost" type="button">Открыть output</button>
      </div>
    </div>
    <div class="resultScroll" id="resultScroll">
      <h2 id="resTitle">Результат</h2>
      <table class="changes" id="changes"></table>
      <pre id="log">готов</pre>
      <p class="note" id="outPath"></p>
      <p class="note" id="checkLine"></p>
      <div class="resultBottom">
        <button id="bHomeBottom" class="ghost" type="button">На главную</button>
      </div>
    </div>
  </div>
</div>

<div class="tabs" id="tabs">
  <button class="tab" type="button" data-tab="input">Входные <span class="tabCount" id="cntInput">0</span></button>
  <button class="tab" type="button" data-tab="output">Готовые <span class="tabCount" id="cntOutput">0</span></button>
  <button class="tab" type="button" data-tab="forks">Форки <span class="tabCount" id="cntForks">0</span></button>
  <button class="tab" type="button" data-tab="settings">Настройки</button>
</div>
<div class="panel" id="forksPanel" hidden>
  <h2>Сделать форк</h2>
  <div class="settings">
    <div class="setRow">
      <label for="forkSource">Исходная карточка из input\NSFW (Chub v2)</label>
      <select id="forkSource"></select>
    </div>
    <div class="setRow">
      <label for="forkUrl">Ссылка на источник Chub</label>
      <input id="forkUrl" type="text" autocomplete="off" placeholder="https://chub.ai/characters/...">
    </div>
    <div class="actions">
      <button id="bMakeFork" class="primary" type="button">Сделать форк</button>
    </div>
    <p class="note">Конвертация → DeepL (без Inferway и fallback) → напоминание → проверка. Файл пишется в forks и добавляется в forks.json. При ошибке ключа или сети ничего не пишется.</p>
  </div>
</div>
<div class="grid" id="grid"></div>
<div class="empty" id="empty" hidden>Ничего не найдено. Попробуй другое слово.</div>

<div class="panel" id="settingsPanel" hidden>
  <h2>Настройки</h2>
  <div class="settings">
    <div class="setRow">
      <label for="keyDeepL">DeepL ключ</label>
      <input id="keyDeepL" type="password" autocomplete="off" placeholder="вставьте новый ключ">
      <div class="state" id="stateDeepL"></div>
      <button id="checkDeepL" class="ghost" type="button">Проверить</button>
    </div>
    <div class="setRow">
      <label for="keyInferway">Inferway ключ</label>
      <input id="keyInferway" type="password" autocomplete="off" placeholder="вставьте новый ключ">
      <div class="state" id="stateInferway"></div>
      <button id="checkInferway" class="ghost" type="button">Проверить</button>
    </div>
    <div class="setRow">
      <label for="keyCloudflare">Cloudflare ключ</label>
      <input id="keyCloudflare" type="password" autocomplete="off" placeholder="вставьте новый ключ">
      <div class="state" id="stateCloudflare"></div>
      <button id="checkCloudflare" class="ghost" type="button">Проверить</button>
    </div>
    <div class="setRow">
      <label for="openaiBase">OpenAI-совместимый адрес</label>
      <input id="openaiBase" type="text" autocomplete="off" placeholder="https://api.example.com/v1">
    </div>
    <div class="setRow">
      <label for="inferwayModel">Inferway модель</label>
      <input id="inferwayModel" type="text" autocomplete="off" placeholder="inferway/qwen3.8-27b-uncensored">
      <div class="state" id="stateInferwayModel"></div>
    </div>
    <div class="setRow">
      <label for="translatorMethod">Способ перевода</label>
      <select id="translatorMethod">
        <option value="auto">Авто (DeepL, затем Inferway)</option>
        <option value="deepl">Только DeepL</option>
        <option value="inferway">Только Inferway</option>
      </select>
    </div>
    <div class="setRow">
      <label for="keysFolder">Папка с ключами</label>
      <input id="keysFolder" type="text" autocomplete="off">
      <p class="note">Папка должна оставаться вне репозитория.</p>
    </div>
    <div class="setRow">
      <label for="targetLang">Язык перевода</label>
      <input id="targetLang" type="text" autocomplete="off" value="Русский">
    </div>
    <p class="note" id="encryptionNote"></p>
    <div class="actions">
      <button id="bSaveSettings" class="primary" type="button">Сохранить</button>
    </div>
    <p class="note" id="settingsStatus"></p>
  </div>
</div>
</div>
<script>
var items = [], selected = null;
var itemsByTab = {input: [], output: [], forks: []};
var catalogPromise = null;
var activeTab = (function(){ try { return localStorage.getItem('urv_tab') || 'input'; } catch(e){ return 'input'; } })();
var q = document.getElementById('q'), grid = document.getElementById('grid');
var count = document.getElementById('count'), empty = document.getElementById('empty');
var selName = document.getElementById('selName'), selDesc = document.getElementById('selDesc');
var cbReason = document.getElementById('cbReason');
var cbConvert = document.getElementById('cbConvert'), cbRemind = document.getElementById('cbRemind');
var cbTranslate = document.getElementById('cbTranslate');
var cbCheck = document.getElementById('cbCheck');
var bRun = document.getElementById('bRun');
var bRefresh = document.getElementById('bRefresh');
var bHomeTop = document.getElementById('bHomeTop');
var bHomeBottom = document.getElementById('bHomeBottom');
var bCopyLog = document.getElementById('bCopyLog');
var bOpenInputCat = document.getElementById('bOpenInputCat');
var bOpenOutputCat = document.getElementById('bOpenOutputCat');
var bOpenInputRes = document.getElementById('bOpenInputRes');
var bOpenOutputRes = document.getElementById('bOpenOutputRes');
var settingsPanel = document.getElementById('settingsPanel');
var forksPanel = document.getElementById('forksPanel');
var forkSource = document.getElementById('forkSource');
var forkUrl = document.getElementById('forkUrl');
var bMakeFork = document.getElementById('bMakeFork');
var bOpenForksCat = document.getElementById('bOpenForksCat');
var keyDeepL = document.getElementById('keyDeepL');
var keyInferway = document.getElementById('keyInferway');
var keyCloudflare = document.getElementById('keyCloudflare');
var openaiBase = document.getElementById('openaiBase');
var inferwayModel = document.getElementById('inferwayModel');
var translatorMethod = document.getElementById('translatorMethod');
var stateInferwayModel = document.getElementById('stateInferwayModel');
var keysFolder = document.getElementById('keysFolder');
var targetLang = document.getElementById('targetLang');
var encryptionNote = document.getElementById('encryptionNote');
var settingsStatus = document.getElementById('settingsStatus');
var bSaveSettings = document.getElementById('bSaveSettings');
var result = document.getElementById('result'), resTitle = document.getElementById('resTitle');
var changes = document.getElementById('changes'), log = document.getElementById('log');
var outPath = document.getElementById('outPath'), checkLine = document.getElementById('checkLine');

function esc(s){return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}

function visible(){
  var t = q.value.trim().toLowerCase();
  if(!t) return items;
  return items.filter(function(i){
    return (i.name + ' ' + i.tags.join(' ') + ' ' + i.description).toLowerCase().indexOf(t) >= 0;
  });
}

function coverSrc(i){
  if(!i.avatar) return '';
  return i.avatar.kind === 'url' ? i.avatar.url : '/api/avatar?path=' + encodeURIComponent(i.avatar.rel);
}

function render(){
  var list = visible();
  count.textContent = list.length + ' из ' + items.length;
  grid.innerHTML = list.map(function(i){
    var cover = coverSrc(i) ? '<img src="' + esc(coverSrc(i)) + '" alt="" loading="lazy" onerror="this.remove()">' : '';
    var labelsHtml = (i.labels && i.labels.length) ? '<div class="labels">' + i.labels.map(function(l){ return '<span class="label">' + esc(l) + '</span>'; }).join('') + '</div>' : '';
    if(i.tab === 'forks'){
      var srcLink = i.source ? '<a class="srcLink" href="' + esc(i.source) + '" target="_blank" rel="noopener">Источник на Chub</a>' : '<span class="note">ссылка не задана</span>';
      var fileLink = i.exists ? '<a class="srcLink" href="/api/forks/file?file=' + encodeURIComponent(i.file) + '" target="_blank" rel="noopener">Открыть файл</a>' : '';
      return '<div class="card forkCard" role="button" tabindex="0" data-file="' + esc(i.file) + '" aria-pressed="' +
        (selected && selected.file === i.file ? 'true' : 'false') + '">' +
        '<div class="cover"><span class="letter">' + esc((i.name || '?').slice(0, 1).toUpperCase()) + '</span>' + cover + '</div>' +
        '<div class="name">' + esc(i.name) + '</div>' + labelsHtml +
        (i.mark ? '<div class="tags"><span class="tag">' + esc(i.mark) + '</span></div>' : '') +
        '<div class="forkLinks">' + srcLink + fileLink + '</div>' +
        '</div>';
    }
    return '<button class="card" type="button" data-file="' + esc(i.file) + '" aria-pressed="' +
      (selected && selected.file === i.file ? 'true' : 'false') + '">' +
      '<div class="cover"><span class="letter">' + esc((i.name || '?').slice(0, 1).toUpperCase()) + '</span>' + cover + '</div>' +
      '<div class="name">' + esc(i.name) + '</div>' +
      labelsHtml +
      (i.mark ? '<div class="tags"><span class="tag">' + esc(i.mark) + '</span></div>' : '<div class="tags">' + i.tags.slice(0, 4).map(function(t){return '<span class="tag">' + esc(t) + '</span>';}).join('') + '</div>') +
      '</button>';
  }).join('');
  empty.hidden = list.length > 0;
  Array.prototype.forEach.call(grid.querySelectorAll('.card'), function(el){
    el.addEventListener('click', function(){ select(el.getAttribute('data-file')); });
    el.addEventListener('keydown', function(ev){ if(ev.key === 'Enter' || ev.key === ' '){ ev.preventDefault(); select(el.getAttribute('data-file')); } });
  });
}

function select(file){
  selected = items.filter(function(i){ return i.file === file; })[0] || null;
  result.classList.remove('on');
  if(!selected) return;
  selName.innerHTML = esc(selected.name) + (selected.mark ? ' <small style="color:var(--muted)">· ' + esc(selected.mark) + '</small>' : '') + '<small>' + esc(selected.file) +
    ' · приветствий: ' + selected.greetings + '</small>';
  var isFork = selected.tab === 'forks';
  if(isFork){
    var links = '';
    if(selected.source) links += '<a class="srcLink" href="' + esc(selected.source) + '" target="_blank" rel="noopener">Источник на Chub</a> ';
    if(selected.exists) links += '<a class="srcLink" href="/api/forks/file?file=' + encodeURIComponent(selected.file) + '" target="_blank" rel="noopener">Открыть файл</a>';
    selDesc.innerHTML = links + (links ? '<br>' : '') + esc(selected.description || '');
  } else {
    selDesc.textContent = selected.description || '';
  }
  var isOutput = selected.tab === 'output';
  cbConvert.disabled = isFork || isOutput;
  cbTranslate.disabled = isFork;
  cbRemind.disabled = isFork || isOutput;
  cbCheck.disabled = isFork;
  cbConvert.title = isOutput ? 'Карточка уже обработана' : '';
  cbRemind.title = isOutput ? 'Карточка уже обработана' : '';
  if(cbReason) cbReason.textContent = isFork ? 'Готовый форк: исходник из Chub, перевод DeepL и напоминание уже внутри.' : (isOutput ? 'Карточка уже в Готовые — Конвертация и Напоминание недоступны.' : '');
  cbConvert.checked = false;
  cbTranslate.checked = false;
  cbRemind.checked = false;
  cbCheck.checked = false;
  updateRunBtn();
  Array.prototype.forEach.call(grid.querySelectorAll('.card'), function(el){
    el.setAttribute('aria-pressed', el.getAttribute('data-file') === selected.file ? 'true' : 'false');
  });
}

function row(cell, cls){ return '<td class="' + cls + '">' + esc(cell) + '</td>'; }

function show(data){
  lastResult = data;
  result.classList.add('on');
  var names = {remind:'Напоминание', convert:'Конвертация', translate:'Перевод', check:'Проверка', fork:'Форк'};
  var acts = (data.actions && data.actions.length) ? data.actions : (data.action ? [data.action] : []);
  resTitle.textContent = acts.length ? acts.map(function(a){ return names[a] || a; }).join(' + ') : 'Результат';
  if(data.diff && data.diff.length){
    changes.innerHTML = '<tr><th>Поле</th><th>Было</th><th>Стало</th></tr>' + data.diff.map(function(c){
      return '<tr>' + row(c.field, '') + row(c.before, 'before') + row(c.after, 'after') + '</tr>';
    }).join('');
  } else {
    changes.innerHTML = '<tr><td colspan="3" class="note">' + esc(data.note || 'Поля не изменились.') + '</td></tr>';
  }
  log.textContent = (data.log || []).map(function(x){ return JSON.stringify(x, null, 2); }).join('\n');
  outPath.textContent = data.written ? 'Записано: ' + data.written
    : (data.action === 'check' ? 'Файл не создавался: проверка ничего не пишет.' : '');
  var chk = data.check || [];
  checkLine.textContent = chk.length ? 'Проверка: ' + chk.join('; ') : '';
}

function updateRunBtn(){ if(bRun) bRun.disabled = !(cbConvert.checked || cbTranslate.checked || cbRemind.checked || cbCheck.checked); }
if(cbConvert) cbConvert.addEventListener('change', updateRunBtn);
if(cbTranslate) cbTranslate.addEventListener('change', updateRunBtn);
if(cbRemind) cbRemind.addEventListener('change', updateRunBtn);
if(cbCheck) cbCheck.addEventListener('change', updateRunBtn);

function runSelected(){
  if(!selected) return;
  var actions = [];
  if(cbConvert.checked) actions.push('convert');
  if(cbTranslate.checked) actions.push('translate');
  if(cbRemind.checked) actions.push('remind');
  if(cbCheck.checked) actions.push('check');
  if(!actions.length) return;
  [cbConvert, cbTranslate, cbRemind, cbCheck, bRun].forEach(function(b){ if(b) b.disabled = true; });
  resTitle.textContent = 'Работаю…';
  result.classList.add('on'); changes.innerHTML = ''; log.textContent = '…'; outPath.textContent = ''; checkLine.textContent = '';
  fetch('/api/run', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({file: selected.file, actions: actions, dir: selected.tab})})
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(d.error) throw new Error(d.error);
      show(d);
      loadCatalog();
    })
    .catch(function(e){
      resTitle.textContent = 'Ошибка';
      changes.innerHTML = ''; checkLine.textContent = '';
      log.textContent = String(e && e.message ? e.message : e);
      outPath.textContent = '';
    })
    .then(function(){
      var isOutput = selected && selected.tab === 'output';
      cbConvert.disabled = isOutput;
      cbTranslate.disabled = false;
      cbRemind.disabled = isOutput;
      cbCheck.disabled = false;
      if(cbReason) cbReason.textContent = isOutput ? 'Карточка уже в Готовые — Конвертация и Напоминание недоступны.' : '';
      updateRunBtn();
    });
}
if(bRun) bRun.addEventListener('click', runSelected);

q.addEventListener('input', render);

function applyTab(){
  items = itemsByTab[activeTab] || [];
  Array.prototype.forEach.call(document.querySelectorAll('.tab'), function(el){
    el.classList.toggle('active', el.getAttribute('data-tab') === activeTab);
  });
  try { localStorage.setItem('urv_tab', activeTab); } catch(e){}
  var isSettings = activeTab === 'settings';
  var isForks = activeTab === 'forks';
  if(settingsPanel) settingsPanel.hidden = !isSettings;
  if(forksPanel) forksPanel.hidden = !isForks;
  if(grid) grid.style.display = isSettings ? 'none' : '';
  if(count) count.style.display = isSettings ? 'none' : '';
  if(empty) empty.hidden = true;
  if(!isSettings) render();
  if(isSettings) loadSettings();
}

function goHome(){
  result.classList.remove('on');
  try { window.scrollTo(0, 0); } catch(e){}
}

function openFolder(dir){
  fetch('/api/open?dir=' + encodeURIComponent(dir))
    .then(function(r){ return r.json(); })
    .then(function(d){
      alert(d.message || (d.ok ? 'открыто' : 'ошибка'));
    })
    .catch(function(e){ alert(String(e && e.message ? e.message : e)); });
}

function selectLog(){
  try {
    var range = document.createRange();
    range.selectNodeContents(log);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  } catch(e){}
}

var lastResult = null;

function reportText(){
  if(lastResult && Array.isArray(lastResult.diff) && lastResult.diff.length){
    return lastResult.diff.map(function(c){
      var f = String(c.field == null ? '' : c.field).replace(/[\t\n]/g, ' ');
      var b = String(c.before == null ? '' : c.before).replace(/[\t\n]/g, ' ');
      var a = String(c.after == null ? '' : c.after).replace(/[\t\n]/g, ' ');
      return f + '\t' + b + '\t' + a;
    }).join('\n');
  }
  return (log.textContent || '');
}

function copyLog(){
  var text = reportText();
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(text).then(function(){
      var old = bCopyLog.textContent;
      bCopyLog.textContent = 'скопировано';
      setTimeout(function(){ bCopyLog.textContent = old; }, 1500);
    }).catch(function(){ selectLog(); });
  } else {
    selectLog();
  }
}

if(bHomeTop) bHomeTop.addEventListener('click', goHome);
if(bHomeBottom) bHomeBottom.addEventListener('click', goHome);
if(bCopyLog) bCopyLog.addEventListener('click', copyLog);
function bindOpen(btn, dir){ if(btn) btn.addEventListener('click', function(){ openFolder(dir); }); }
bindOpen(bOpenInputCat, 'input');
bindOpen(bOpenOutputCat, 'output');
bindOpen(bOpenForksCat, 'forks');
bindOpen(bOpenInputRes, 'input');
bindOpen(bOpenOutputRes, 'output');

function fillForkSources(srcs){
  if(!forkSource) return;
  var keep = forkSource.value;
  var list = (srcs && srcs.items) ? srcs.items : [];
  if(!list.length){
    forkSource.innerHTML = '<option value="">нет файлов в input\\NSFW</option>';
    return;
  }
  forkSource.innerHTML = list.map(function(s){ return '<option value="' + esc(s.file) + '">' + esc(s.name + ' (' + s.file + ')') + '</option>'; }).join('');
  if(keep){ for(var i = 0; i < list.length; i++){ if(list[i].file === keep){ forkSource.value = keep; break; } } }
}

function loadCatalog(){
  if(catalogPromise){ return catalogPromise; }
  catalogPromise = Promise.all([
    fetch('/api/catalog?_=' + Date.now(), {cache: 'no-store'}).then(function(r){ return r.json(); }),
    fetch('/api/forks?_=' + Date.now(), {cache: 'no-store'}).then(function(r){ return r.json(); }),
    fetch('/api/fork/sources?_=' + Date.now(), {cache: 'no-store'}).then(function(r){ return r.json(); }).catch(function(){ return {items: []}; })
  ])
    .then(function(res){
      var d = res[0], f = res[1], srcs = res[2];
      itemsByTab.input = (d.input && d.input.items) ? d.input.items.map(function(i){ i.tab = 'input'; return i; }) : [];
      itemsByTab.output = (d.output && d.output.items) ? d.output.items.map(function(i){ i.tab = 'output'; return i; }) : [];
      itemsByTab.forks = (f && f.items) ? f.items.map(function(i){ i.tab = 'forks'; return i; }) : [];
      var ci = document.getElementById('cntInput'); if(ci) ci.textContent = itemsByTab.input.length;
      var co = document.getElementById('cntOutput'); if(co) co.textContent = itemsByTab.output.length;
      var cf = document.getElementById('cntForks'); if(cf) cf.textContent = itemsByTab.forks.length;
      fillForkSources(srcs);
      if(selected){
        var list = itemsByTab[selected.tab] || [];
        var found = null;
        for(var i = 0; i < list.length; i++){ if(list[i].file === selected.file){ found = list[i]; break; } }
        if(found){
          selected = found;
        } else {
          selected = null;
          if(selName) selName.innerHTML = 'Ничего не выбрано<small>Нажми на карточку ниже</small>';
          if(selDesc) selDesc.textContent = '';
          if(cbReason) cbReason.textContent = '';
          cbConvert.disabled = true;
          cbTranslate.disabled = true;
          cbRemind.disabled = true;
          cbCheck.disabled = true;
          if(bRun) bRun.disabled = true;
        }
      }
      applyTab();
      if((itemsByTab[activeTab] || []).length && !selected) select(itemsByTab[activeTab][0].file);
      return d;
    })
    .catch(function(e){
      count.textContent = 'не смог прочитать каталог: ' + e;
      throw e;
    })
    .finally(function(){ catalogPromise = null; });
  return catalogPromise;
}

function capProvider(p){
  if(p === 'deepl') return 'DeepL';
  if(p === 'inferway') return 'Inferway';
  if(p === 'cloudflare') return 'Cloudflare';
  return p;
}

function loadSettings(){
  if(!settingsPanel) return;
  fetch('/api/settings')
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(d.error) throw new Error(d.error);
      if(keysFolder) keysFolder.value = d.keys_folder || '';
      if(openaiBase) openaiBase.value = d.openai_base_url || '';
      if(inferwayModel) inferwayModel.value = d.inferway_model || '';
      if(translatorMethod) translatorMethod.value = d.translation_method || 'auto';
      var methodLabel = (d.translation_method === 'deepl') ? 'Только DeepL' : (d.translation_method === 'inferway' ? 'Только Inferway' : 'Авто');
      if(stateInferwayModel) stateInferwayModel.textContent = d.inferway_model_effective
        ? ('модель: ' + d.inferway_model_effective + ' (' + (d.inferway_model_source || 'none') + '); способ: ' + methodLabel)
        : ('модель не задана (укажите в настройках или config.json); способ: ' + methodLabel);
      if(targetLang) targetLang.value = d.target_language || 'Русский';
      if(encryptionNote) encryptionNote.textContent = d.encryption_note || ('Шифрование: ' + (d.encryption || ''));
      var prov = d.providers || {};
      ['deepl','inferway','cloudflare'].forEach(function(pid){
        var info = prov[pid] || {};
        var state = info.state || 'не задан';
        var masked = info.masked || '';
        var el = document.getElementById('state' + capProvider(pid));
        if(el) el.textContent = masked ? (state + ': ' + masked) : state;
      });
      if(settingsStatus) settingsStatus.textContent = '';
    })
    .catch(function(e){ if(settingsStatus) settingsStatus.textContent = 'не смог прочитать настройки: ' + (e && e.message ? e.message : e); });
}

function saveSettings(){
  if(!bSaveSettings) return;
  var payload = {
    keys_folder: keysFolder ? keysFolder.value.trim() : '',
    target_language: targetLang ? (targetLang.value.trim() || 'Русский') : 'Русский',
    openai_base_url: openaiBase ? openaiBase.value.trim() : '',
    inferway_model: inferwayModel ? inferwayModel.value.trim() : '',
    translation_method: translatorMethod ? translatorMethod.value : 'auto',
    keys: {
      deepl: keyDeepL ? keyDeepL.value : '',
      inferway: keyInferway ? keyInferway.value : '',
      cloudflare: keyCloudflare ? keyCloudflare.value : ''
    }
  };
  if(settingsStatus) settingsStatus.textContent = 'Сохраняю…';
  fetch('/api/settings', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)})
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(d.error) throw new Error(d.error);
      if(keyDeepL) keyDeepL.value = '';
      if(keyInferway) keyInferway.value = '';
      if(keyCloudflare) keyCloudflare.value = '';
      loadSettings();
      if(settingsStatus) settingsStatus.textContent = 'сохранено';
    })
    .catch(function(e){ if(settingsStatus) settingsStatus.textContent = 'ошибка: ' + (e && e.message ? e.message : e); });
}

function checkProvider(provider){
  var cap = capProvider(provider);
  var btn = document.getElementById('check' + cap);
  var stateEl = document.getElementById('state' + cap);
  var base = stateEl ? stateEl.textContent : '';
  if(btn) btn.disabled = true;
  if(btn) btn.textContent = '…';
  fetch('/api/settings/check', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({provider: provider})})
    .then(function(r){ return r.json(); })
    .then(function(d){
      var msg = (d && d.message) ? d.message : (d && d.ok ? 'работает' : 'ошибка');
      if(stateEl) stateEl.textContent = base + ' · проверка: ' + msg;
    })
    .catch(function(e){ if(stateEl) stateEl.textContent = base + ' · ошибка: ' + (e && e.message ? e.message : e); })
    .finally(function(){ if(btn){ btn.disabled = false; btn.textContent = 'Проверить'; } });
}

if(bSaveSettings) bSaveSettings.addEventListener('click', saveSettings);
['deepl','inferway','cloudflare'].forEach(function(pid){
  var cap = capProvider(pid);
  var btn = document.getElementById('check' + cap);
  if(btn) btn.addEventListener('click', function(){ checkProvider(pid); });
});

Array.prototype.forEach.call(document.querySelectorAll('.tab'), function(el){
  el.addEventListener('click', function(){
    activeTab = el.getAttribute('data-tab');
    applyTab();
    if(activeTab === 'settings') loadSettings(); else loadCatalog();
  });
});
function makeFork(){
  if(!bMakeFork) return;
  var file = forkSource ? forkSource.value : '';
  var url = forkUrl ? forkUrl.value.trim() : '';
  if(!file){ alert('Выберите исходную карточку из input\\NSFW'); return; }
  if(!url){ alert('Укажите ссылку на источник Chub'); return; }
  bMakeFork.disabled = true;
  bMakeFork.textContent = '…';
  resTitle.textContent = 'Форк: работаю…';
  result.classList.add('on');
  changes.innerHTML = '';
  log.textContent = '…';
  outPath.textContent = '';
  checkLine.textContent = '';
  fetch('/api/fork', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({file: file, source: url})})
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(d.error) throw new Error(d.error);
      show(d);
      if(forkUrl) forkUrl.value = '';
      loadCatalog();
    })
    .catch(function(e){
      resTitle.textContent = 'Ошибка форка';
      changes.innerHTML = '';
      checkLine.textContent = '';
      log.textContent = String(e && e.message ? e.message : e);
      outPath.textContent = '';
    })
    .finally(function(){ if(bMakeFork){ bMakeFork.disabled = false; bMakeFork.textContent = 'Сделать форк'; } });
}
if(bMakeFork) bMakeFork.addEventListener('click', makeFork);

if(bRefresh) bRefresh.addEventListener('click', loadCatalog);
applyTab();
if(activeTab === 'settings') loadSettings(); else loadCatalog();
</script></body></html>
"""

PROVIDERS = [("deepl", "DeepL"), ("inferway", "Inferway"), ("cloudflare", "Cloudflare")]


def mask_key(value):
    if not value:
        return ""
    value = str(value)
    if len(value) <= 4:
        return "•" * len(value)
    return ("•" * (len(value) - 4)) + value[-4:]


def _normalize_key_value(value):
    if value is None:
        return None
    text = str(value)
    lines = text.splitlines()
    if not lines:
        return None
    first = lines[0].strip()
    if not first:
        return None
    if len(first) >= 2 and first[0] == first[-1] and first[0] in ("'", '"'):
        first = first[1:-1].strip()
    return first or None


def app_data_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "URV Cards")
    return os.path.join(os.path.expanduser("~"), ".local", "share", "urv-cards")


SETTINGS_PATH = os.path.join(app_data_dir(), "settings.json")


def _read_settings_raw():
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def _write_settings_raw(data):
    os.makedirs(app_data_dir(), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _dpapi_available():
    return sys.platform.startswith("win")


def _dpapi_protect(data):
    if not _dpapi_available():
        return None
    import ctypes
    import ctypes.wintypes as wt

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    buf = ctypes.create_string_buffer(data)
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    CRYPTPROTECT_UI_FORBIDDEN = 0x01
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    return out


def _dpapi_unprotect(data):
    if not _dpapi_available():
        return None
    import ctypes
    import ctypes.wintypes as wt

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    buf = ctypes.create_string_buffer(data)
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    blob_out = DATA_BLOB()
    CRYPTPROTECT_UI_FORBIDDEN = 0x01
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    ctypes.windll.kernel32.LocalFree(blob_out.pbData)
    return out


def resolve_keys_folder():
    saved = str(_read_settings_raw().get("keys_folder") or "").strip()
    if saved and os.path.isdir(saved):
        return os.path.abspath(saved)
    cur = os.path.abspath(HERE)
    seen = set()
    for _ in range(12):
        if cur in seen:
            break
        seen.add(cur)
        cand = os.path.join(cur, "keys")
        if os.path.isdir(cand):
            return os.path.abspath(cand)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.abspath(os.path.join(project_dir(), "keys"))


def read_key_file(folder, provider):
    if not folder or not os.path.isdir(folder):
        return None
    wanted = provider.lower() + ".txt"
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    for name in names:
        if name.lower() != wanted:
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                first = f.readline()
        except OSError:
            return None
        return _normalize_key_value(first)
    return None


def _save_saved_key(provider, key):
    settings = _read_settings_raw()
    saved = settings.setdefault("saved_keys", {})
    if not isinstance(saved, dict):
        saved = {}
        settings["saved_keys"] = saved
    if _dpapi_available():
        protected = _dpapi_protect(key.encode("utf-8"))
        saved[provider] = {"value": base64.b64encode(protected).decode("ascii"), "encrypted": True}
    else:
        saved[provider] = {"value": key, "encrypted": False}
        settings["encryption_note"] = "На этой системе ключи хранятся без шифрования."
    _write_settings_raw(settings)


def _get_saved_key(provider):
    entry = _read_settings_raw().get("saved_keys", {})
    if not isinstance(entry, dict):
        return None
    item = entry.get(provider)
    if not isinstance(item, dict):
        return None
    value = item.get("value")
    if not value:
        return None
    if item.get("encrypted"):
        try:
            raw = _dpapi_unprotect(base64.b64decode(value))
            return _normalize_key_value(raw.decode("utf-8"))
        except Exception:
            return None
    return _normalize_key_value(value)


def effective_key(provider):
    folder = resolve_keys_folder()
    file_key = read_key_file(folder, provider)
    if file_key:
        return file_key, "file"
    saved_key = _get_saved_key(provider)
    if saved_key:
        return saved_key, "saved"
    return None, "none"


def provider_state(provider):
    folder = resolve_keys_folder()
    file_key = read_key_file(folder, provider)
    saved_key = _get_saved_key(provider)
    if file_key:
        state = "ключ найден"
        if saved_key:
            state += " (файл имеет приоритет)"
    elif saved_key:
        state = "сохранён в программе"
    else:
        state = "не задан"
    return {
        "state": state,
        "masked": mask_key(file_key or saved_key or ""),
        "source": "file" if file_key else ("saved" if saved_key else "none"),
        "file_wins": bool(file_key and saved_key),
    }


def settings_payload():
    settings = _read_settings_raw()
    folder = resolve_keys_folder()
    if sys.platform.startswith("win"):
        encryption = "Windows DPAPI (CryptProtectData)"
        note = ""
    else:
        encryption = "без шифрования"
        note = "На этой системе ключи хранятся без шифрования."
    payload = {
        "keys_folder": folder,
        "target_language": str(settings.get("target_language") or "Русский").strip() or "Русский",
        "translation_method": str(settings.get("translation_method") or "auto").strip().lower() or "auto",
        "openai_base_url": str(settings.get("openai_base_url") or "").strip(),
        "inferway_model": str(settings.get("inferway_model") or "").strip(),
        "inferway_model_effective": resolve_inferway_model()[0],
        "inferway_model_source": resolve_inferway_model()[1],
        "encryption": encryption,
        "encryption_note": note,
        "providers": {},
    }
    for pid, _label in PROVIDERS:
        payload["providers"][pid] = provider_state(pid)
    return payload


def save_settings_request(req):
    settings = _read_settings_raw()
    if isinstance(req.get("keys_folder"), str):
        settings["keys_folder"] = req.get("keys_folder").strip()
    if isinstance(req.get("target_language"), str):
        value = req.get("target_language").strip()
        settings["target_language"] = value or "Русский"
    if isinstance(req.get("translation_method"), str):
        value = req.get("translation_method").strip().lower()
        if value in ("auto", "deepl", "inferway"):
            settings["translation_method"] = value
    if isinstance(req.get("openai_base_url"), str):
        settings["openai_base_url"] = req.get("openai_base_url").strip()
    if isinstance(req.get("inferway_model"), str):
        settings["inferway_model"] = req.get("inferway_model").strip()
    _write_settings_raw(settings)
    keys = req.get("keys")
    if isinstance(keys, dict):
        for pid, _label in PROVIDERS:
            raw = keys.get(pid)
            if isinstance(raw, str):
                normalized = _normalize_key_value(raw)
                if normalized:
                    _save_saved_key(pid, normalized)
    return settings_payload()


def _sanitize_error(text):
    result = str(text)
    folder = resolve_keys_folder()
    for pid, _label in PROVIDERS:
        for key in (read_key_file(folder, pid), _get_saved_key(pid)):
            if key and key in result:
                result = result.replace(key, mask_key(key))
    return result


def check_provider(provider):
    if provider not in [p[0] for p in PROVIDERS]:
        return {"ok": False, "message": "неизвестный провайдер"}
    key, source = effective_key(provider)
    if not key:
        return {"ok": False, "message": "не задан"}
    try:
        if provider == "deepl":
            base = "https://api-free.deepl.com" if str(key).endswith(":fx") else "https://api.deepl.com"
            url = base + "/v2/usage"
            request = urllib.request.Request(url, headers={"Authorization": "DeepL-Auth-Key " + key})
            with urllib.request.urlopen(request, timeout=15) as response:
                response.read()
            return {"ok": True, "message": "работает"}
        if provider == "inferway":
            settings = _read_settings_raw()
            base = str(settings.get("openai_base_url") or "").strip().rstrip("/")
            if not base:
                base = str(load_config().get("inferway_base") or "").strip().rstrip("/")
            if not base:
                return {"ok": False, "message": "укажите OpenAI-совместимый адрес"}
            url = base + "/models"
            request = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
            with urllib.request.urlopen(request, timeout=15) as response:
                response.read()
            return {"ok": True, "message": "работает"}
        if provider == "cloudflare":
            url = "https://api.cloudflare.com/client/v4/user/tokens/verify"
            request = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
            with urllib.request.urlopen(request, timeout=15) as response:
                response.read()
            return {"ok": True, "message": "работает"}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        if key in body:
            body = body.replace(key, mask_key(key))
        message = "HTTP %d" % e.code
        if body.strip():
            message += ": " + body.strip()[:240]
        return {"ok": False, "message": _sanitize_error(message)}
    except Exception as e:
        return {"ok": False, "message": _sanitize_error(str(e))}

def make_handler():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8"):
            b = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def _json(self, code, value):
            self._send(code, json.dumps(value, ensure_ascii=False, indent=2), "application/json; charset=utf-8")

        def do_GET(self):
            u = urlparse(self.path)
            p, q = u.path, parse_qs(u.query)
            if p in ("/", "/index.html"):
                return self._send(200, PAGE)
            if p == "/api/ping":
                return self._json(200, {"app": "urv-cards"})
            if p == "/api/catalog":
                try:
                    return self._json(200, {
                        "input": build_catalog_for(INPUT_DIR, "input"),
                        "output": build_catalog_for(OUT_DIR, "output"),
                    })
                except Exception as e:
                    return self._json(500, {"error": str(e)})
            if p == "/api/forks":
                try:
                    return self._json(200, build_forks_catalog())
                except Exception as e:
                    return self._json(500, {"error": str(e)})
            if p == "/api/fork/sources":
                try:
                    return self._json(200, list_fork_sources())
                except Exception as e:
                    return self._json(500, {"error": str(e)})
            if p == "/api/forks/file":
                try:
                    abs_path = resolve_fork_path(q.get("file", [""])[0])
                    with open(abs_path, encoding="utf-8") as f:
                        body = f.read()
                    return self._send(200, body, "application/json; charset=utf-8")
                except Exception as e:
                    return self._json(404, {"error": str(e)})
            if p == "/api/card":
                try:
                    abs_path = resolve_card_path(q.get("file", [""])[0])
                    return self._json(200, {"file": rel_lib(abs_path), "card": read_card(abs_path)})
                except Exception as e:
                    return self._json(400, {"error": str(e)})
            if p == "/api/avatar":
                try:
                    abs_path = resolve_avatar_path(q.get("path", [""])[0])
                    with open(abs_path, "rb") as f:
                        data = f.read()
                    return self._send(200, data, image_mime(abs_path))
                except Exception as e:
                    return self._json(404, {"error": str(e)})
            if p == "/api/settings":
                try:
                    return self._json(200, settings_payload())
                except Exception as e:
                    return self._json(500, {"error": _sanitize_error(str(e))})
            if p == "/api/open":
                dir_key = (q.get("dir", [""])[0] or "").strip().lower()
                if dir_key == "input":
                    path = INPUT_DIR
                elif dir_key == "output":
                    path = OUT_DIR
                elif dir_key == "forks":
                    path = FORKS_DIR
                else:
                    return self._json(400, {"ok": False, "message": "неизвестная папка"})
                if not os.path.isdir(path):
                    return self._json(404, {"ok": False, "message": "папка ещё не создана: " + path})
                if os.environ.get("TERMUX_VERSION") or os.path.isdir("/data/data/com.termux"):
                    return self._json(200, {"ok": False, "message": "на Termux/Android папку открыть нельзя"})
                try:
                    if sys.platform.startswith("win"):
                        os.startfile(path)
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", path])
                    else:
                        subprocess.Popen(["xdg-open", path])
                    return self._json(200, {"ok": True, "message": "открыто"})
                except Exception as e:
                    return self._json(500, {"ok": False, "message": str(e)})
            self._send(404, "нет страницы")

        def do_POST(self):
            p = urlparse(self.path).path
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n)
            if p == "/api/settings":
                try:
                    req = json.loads(raw.decode("utf-8")) if raw else {}
                    return self._json(200, save_settings_request(req if isinstance(req, dict) else {}))
                except Exception as e:
                    return self._json(500, {"error": _sanitize_error(str(e))})
            if p == "/api/settings/check":
                try:
                    req = json.loads(raw.decode("utf-8")) if raw else {}
                    provider = str((req or {}).get("provider") or "").strip()
                    return self._json(200, check_provider(provider))
                except Exception as e:
                    return self._json(500, {"error": _sanitize_error(str(e))})
            if p == "/api/fork":
                try:
                    req = json.loads(raw.decode("utf-8")) if raw else {}
                    if not isinstance(req, dict):
                        req = {}
                    return self._json(200, make_fork(req.get("file"), req.get("source")))
                except Exception as e:
                    return self._json(400, {"error": _sanitize_error(str(e))})
            if p == "/api/run":
                try:
                    req = json.loads(raw.decode("utf-8"))
                    if "actions" in req:
                        actions = req.get("actions")
                    else:
                        actions = [req.get("action", "")]
                    dir_key = req.get("dir")
                    return self._json(200, run_batch(req.get("file", ""), actions, preview=bool(req.get("preview")), dir_key=dir_key))
                except Exception as e:
                    return self._json(500, {"error": str(e)})
            return self._json(404, {"error": "нет такого адреса"})

    return H

def port_busy(port):
    s = socket.socket()
    s.settimeout(0.3)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()

def is_our_server(port):
    """Наш ли это каталог: только он отвечает служебным ping."""
    try:
        from urllib.request import urlopen
        with urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8")).get("app") == "urv-cards"
    except Exception:
        return False

def pid_on_port(port):
    """PID процесса, который слушает порт. Только стандартная библиотека."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                             timeout=15, creationflags=flags).stdout
    except Exception:
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper() == "TCP" and parts[3].upper() == "LISTENING":
            if parts[1].rsplit(":", 1)[-1] == str(port):
                try:
                    return int(parts[4])
                except ValueError:
                    continue
    return None

def stop_old_instance(port):
    """Старый экземпляр этой же программы освобождает порт. Чужие процессы не трогаем."""
    if not is_our_server(port):
        return False
    pid = pid_on_port(port)
    if not pid or pid == os.getpid():
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True,
                       timeout=15, creationflags=flags)
    except Exception:
        return False
    for _ in range(20):
        if not port_busy(port):
            return True
        time.sleep(0.2)
    return not port_busy(port)

class QuietHTTPServer(HTTPServer):
    allow_reuse_address = (os.name != "nt")

def prepare_dirs():
    for folder in (INPUT_DIR, OUT_DIR, FORKS_DIR):
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            pass

def listen():
    """Одно окно: фиксированный порт, старый экземпляр убираем сами."""
    prepare_dirs()
    port = PORT
    if port_busy(port):
        if stop_old_instance(port):
            log_line("Старый экземпляр остановлен, беру порт %d." % port)
        else:
            while port < PORT + 9 and port_busy(port):
                port += 1
            if port_busy(port):
                log_line("Не смог открыть окно: порты %d–%d заняты." % (PORT, PORT + 9))
                return
            log_line("Порт %d занят, взял %d." % (PORT, port))
    try:
        server = QuietHTTPServer(("127.0.0.1", port), make_handler())
    except OSError as e:
        log_line("Не смог занять порт %d: %s" % (port, e))
        return
    url = "http://127.0.0.1:%d/" % port
    log_line("URV Cards: %s" % url)
    log_line("Результат: %s (исходники не меняются)" % OUT_DIR)
    threading.Timer(0.6, lambda: open_browser(url)).start()
    server.serve_forever()

def main():
    a = sys.argv[1:] or ["serve"]
    cmd = a[0]
    if cmd in ("serve", "ui"):
        listen()
        return
    if cmd in ("convert", "translate", "remind", "check", "run"):
        target = a[1] if len(a) > 1 and not a[1].startswith("-") else catalog_root()
        out = a[a.index("--out") + 1] if "--out" in a else None
        return run_cli(cmd, target, out)
    print(__doc__)

if __name__ == "__main__":
    main()
