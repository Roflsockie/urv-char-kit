#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""URV Cards - карточки персонажей (urv-char v2). Windows + Termux, без зависимостей."""
import json, os, re, sys, html, socket, threading, subprocess, webbrowser, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs, unquote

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
        "personality": _prof("personality", ""),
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
            if n.lower().endswith(".json"):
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

def resolve_card_path(rel):
    raw = unquote(str(rel or "")).replace("\\", "/").lstrip("/")
    for root in (INPUT_DIR, OUT_DIR):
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

def run_action(rel, action, preview=False):
    """Одно действие над карточкой. Исходник не трогаем, пишем в output/<action> рядом.
    preview=True: для remind вернуть предпросмотр без записи файла."""
    abs_path = resolve_card_path(rel)
    card = read_card(abs_path)
    before = json.loads(json.dumps(card, ensure_ascii=False))
    log = []
    rep = {}
    if action == "convert":
        card, rep = map_to_urv(card)
        log.append({"конвертация": rep})
    elif action == "remind":
        card, rep = set_reminder(card)
        log.append({"напоминание": rep})
    elif action != "check":
        raise ValueError("неизвестное действие: " + str(action))
    diff = [] if action == "check" else diff_cards(before, card)
    result = check_card(card) or ["проверка пройдена"]
    written = None
    note = ""
    if action != "check" and not preview:
        out_dir = os.path.join(OUT_DIR, action)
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
        "action": action,
        "file": rel_lib(abs_path),
        "diff": diff,
        "log": log,
        "check": result,
        "written": written,
        "unchanged": not diff,
        "note": note,
        "preview": preview,
    }
    if action == "remind":
        resp["removed_lines"] = rep.get("removed_lines", [])
        resp["removed_chars"] = rep.get("removed_chars", 0)
        resp["system_prompt_empty"] = rep.get("system_prompt_empty", False)
        resp["reminder_len"] = rep.get("reminder_len", 0)
        resp["reminder_text"] = REF
        resp["has_rules"] = rep.get("has_rules", False)
        resp["name"] = rep.get("name", "")
    return resp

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
 overflow:auto;max-height:320px;color:#c8e6ff;font-size:16px;white-space:pre-wrap;word-break:break-word}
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
.resultScroll{max-height:60vh;overflow:auto;padding-right:4px}
#log{max-height:none;overflow:visible;font-family:monospace,monospace}
@media (max-width:560px){.openBtns{margin-left:0;width:100%}}
</style></head><body><div class="wrap">
<div class="kicker">urv-char v2 · каталог и правка</div>
<h1>Каталог <span>карточек</span></h1>
<p class="sub">Выбери карточку, потом действие. Результат пишется в папку <b>output</b> рядом с программой. Исходники не меняются.</p>

<div class="toolbar">
  <input id="q" type="search" placeholder="Поиск по имени, тегам и описанию…" aria-label="Поиск по имени, тегам и описанию">
  <button id="bRefresh" class="ghost" type="button">Обновить</button>
  <button id="bOpenInputCat" class="ghost" type="button">Открыть input</button>
  <button id="bOpenOutputCat" class="ghost" type="button">Открыть output</button>
  <div class="count" id="count"></div>
</div>

<div class="panel">
  <h2>Выбранная карточка</h2>
  <div class="sel">
    <div class="who" id="selName">Ничего не выбрано<small>Нажми на карточку ниже</small></div>
    <div class="actions">
      <button id="bRemind" class="primary" disabled>Напоминание</button>
      <button id="bConvert" disabled>Конвертация</button>
      <button id="bCheck" class="ghost" disabled>Проверка</button>
      <button id="bSave" class="primary" hidden>Сохранить</button>
    </div>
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
</div>
<div class="grid" id="grid"></div>
<div class="empty" id="empty" hidden>Ничего не найдено. Попробуй другое слово.</div>
</div>
<script>
var items = [], selected = null;
var itemsByTab = {input: [], output: []};
var activeTab = (function(){ try { return localStorage.getItem('urv_tab') || 'input'; } catch(e){ return 'input'; } })();
var q = document.getElementById('q'), grid = document.getElementById('grid');
var count = document.getElementById('count'), empty = document.getElementById('empty');
var selName = document.getElementById('selName'), selDesc = document.getElementById('selDesc');
var bRemind = document.getElementById('bRemind'), bConvert = document.getElementById('bConvert');
var bCheck = document.getElementById('bCheck');
var bSave = document.getElementById('bSave');
var bRefresh = document.getElementById('bRefresh');
var bHomeTop = document.getElementById('bHomeTop');
var bHomeBottom = document.getElementById('bHomeBottom');
var bCopyLog = document.getElementById('bCopyLog');
var bOpenInputCat = document.getElementById('bOpenInputCat');
var bOpenOutputCat = document.getElementById('bOpenOutputCat');
var bOpenInputRes = document.getElementById('bOpenInputRes');
var bOpenOutputRes = document.getElementById('bOpenOutputRes');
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
  });
}

function select(file){
  selected = items.filter(function(i){ return i.file === file; })[0] || null;
  result.classList.remove('on');
  if(!selected) return;
  selName.innerHTML = esc(selected.name) + (selected.mark ? ' <small style="color:var(--muted)">· ' + esc(selected.mark) + '</small>' : '') + '<small>' + esc(selected.file) +
    ' · приветствий: ' + selected.greetings + '</small>';
  selDesc.textContent = selected.description || '';
  var isOutput = selected.tab === 'output';
  bRemind.disabled = isOutput;
  bConvert.disabled = isOutput;
  bCheck.disabled = false;
  bRemind.title = isOutput ? 'Карточка уже обработана' : '';
  bConvert.title = isOutput ? 'Карточка уже обработана' : '';
  Array.prototype.forEach.call(grid.querySelectorAll('.card'), function(el){
    el.setAttribute('aria-pressed', el.getAttribute('data-file') === selected.file ? 'true' : 'false');
  });
}

function row(cell, cls){ return '<td class="' + cls + '">' + esc(cell) + '</td>'; }

function show(data){
  lastResult = data;
  result.classList.add('on');
  resTitle.textContent = {remind:'Напоминание', convert:'Конвертация', check:'Проверка'}[data.action] || 'Результат';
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

function act(action){
  if(!selected) return;
  if(action === 'remind'){
    [bRemind, bConvert, bCheck].forEach(function(b){ b.disabled = true; });
    bSave.hidden = true;
    resTitle.textContent = 'Предпросмотр…';
    result.classList.add('on'); changes.innerHTML = ''; log.textContent = '…';
    outPath.textContent = ''; checkLine.textContent = '';
    fetch('/api/run', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({file: selected.file, action: 'remind', preview: true})})
      .then(function(r){ return r.json(); })
      .then(function(d){
        if(d.error) throw new Error(d.error);
        showPreview(d);
      })
      .catch(function(e){
        resTitle.textContent = 'Ошибка';
        changes.innerHTML = ''; checkLine.textContent = '';
        log.textContent = String(e && e.message ? e.message : e);
        outPath.textContent = '';
      })
      .then(function(){
        [bRemind, bConvert, bCheck].forEach(function(b){ b.disabled = false; });
      });
    return;
  }
  [bRemind, bConvert, bCheck].forEach(function(b){ b.disabled = true; });
  resTitle.textContent = 'Работаю…';
  result.classList.add('on'); changes.innerHTML = ''; log.textContent = '…';
  outPath.textContent = ''; checkLine.textContent = '';
  fetch('/api/run', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({file: selected.file, action: action})})
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(d.error) throw new Error(d.error);
      show(d);
    })
    .catch(function(e){
      resTitle.textContent = 'Ошибка';
      changes.innerHTML = ''; checkLine.textContent = '';
      log.textContent = String(e && e.message ? e.message : e);
      outPath.textContent = '';
    })
    .then(function(){
      [bRemind, bConvert, bCheck].forEach(function(b){ b.disabled = false; });
    });
}

function showPreview(d){
  lastResult = d;
  result.classList.add('on');
  resTitle.textContent = 'Предпросмотр: напоминание';
  var removedHtml = '';
  if(d.removed_lines && d.removed_lines.length){
    removedHtml = '<tr><th colspan="3">Удалено из systemPrompt:</th></tr>' +
      d.removed_lines.map(function(l){ return '<tr><td colspan="3" class="before">' + esc(l) + '</td></tr>'; }).join('');
  } else {
    removedHtml = '<tr><td colspan="3" class="note">в systemPrompt правил формата не было</td></tr>';
  }
  changes.innerHTML = removedHtml +
    '<tr><td colspan="3" class="note">Новый reminder (' + d.reminder_len + ' симв.): ' + esc(d.reminder_text || '') + '</td></tr>';
  log.textContent = (d.log || []).map(function(x){ return JSON.stringify(x, null, 2); }).join('\n');
  outPath.textContent = '';
  checkLine.textContent = 'Удалено символов: ' + (d.removed_chars || 0) + '; systemPrompt пуст: ' + (d.system_prompt_empty ? 'да' : 'нет');
  bSave.hidden = false;
  bSave.onclick = function(){ saveRemind(); };
}

function saveRemind(){
  if(!selected) return;
  [bRemind, bConvert, bCheck, bSave].forEach(function(b){ b.disabled = true; });
  resTitle.textContent = 'Сохраняю…';
  fetch('/api/run', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({file: selected.file, action: 'remind'})})
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(d.error) throw new Error(d.error);
      show(d);
      bSave.hidden = true;
    })
    .catch(function(e){
      resTitle.textContent = 'Ошибка';
      changes.innerHTML = ''; checkLine.textContent = '';
      log.textContent = String(e && e.message ? e.message : e);
      outPath.textContent = '';
    })
    .then(function(){
      [bRemind, bConvert, bCheck].forEach(function(b){ b.disabled = false; });
      bSave.disabled = false;
    });
}

bRemind.addEventListener('click', function(){ act('remind'); });
bConvert.addEventListener('click', function(){ act('convert'); });
bCheck.addEventListener('click', function(){ act('check'); });
q.addEventListener('input', render);

function applyTab(){
  items = itemsByTab[activeTab] || [];
  Array.prototype.forEach.call(document.querySelectorAll('.tab'), function(el){
    el.classList.toggle('active', el.getAttribute('data-tab') === activeTab);
  });
  try { localStorage.setItem('urv_tab', activeTab); } catch(e){}
  render();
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
bindOpen(bOpenInputRes, 'input');
bindOpen(bOpenOutputRes, 'output');

function loadCatalog(){
  count.textContent = 'обновляю…';
  fetch('/api/catalog?_=' + Date.now(), {cache: 'no-store'})
    .then(function(r){ return r.json(); })
    .then(function(d){
      itemsByTab.input = (d.input && d.input.items) ? d.input.items.map(function(i){ i.tab = 'input'; return i; }) : [];
      itemsByTab.output = (d.output && d.output.items) ? d.output.items.map(function(i){ i.tab = 'output'; return i; }) : [];
      var ci = document.getElementById('cntInput'); if(ci) ci.textContent = itemsByTab.input.length;
      var co = document.getElementById('cntOutput'); if(co) co.textContent = itemsByTab.output.length;
      applyTab();
      if((itemsByTab[activeTab] || []).length && !selected) select(itemsByTab[activeTab][0].file);
    })
    .catch(function(e){
      count.textContent = 'не смог прочитать каталог: ' + e;
    });
}
Array.prototype.forEach.call(document.querySelectorAll('.tab'), function(el){
  el.addEventListener('click', function(){ activeTab = el.getAttribute('data-tab'); applyTab(); });
});
if(bRefresh) bRefresh.addEventListener('click', loadCatalog);
loadCatalog();
</script></body></html>
"""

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
            if p == "/api/open":
                dir_key = (q.get("dir", [""])[0] or "").strip().lower()
                if dir_key == "input":
                    path = INPUT_DIR
                elif dir_key == "output":
                    path = OUT_DIR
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
            if p == "/api/run":
                try:
                    req = json.loads(raw.decode("utf-8"))
                    return self._json(200, run_action(req.get("file", ""), req.get("action", ""), preview=bool(req.get("preview"))))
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
    for folder in (INPUT_DIR, os.path.join(OUT_DIR, "remind"), os.path.join(OUT_DIR, "convert")):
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
    if cmd in ("convert", "remind", "check"):
        target = a[1] if len(a) > 1 and not a[1].startswith("-") else catalog_root()
        out = a[a.index("--out") + 1] if "--out" in a else None
        return run_cli(cmd, target, out)
    print(__doc__)

if __name__ == "__main__":
    main()
