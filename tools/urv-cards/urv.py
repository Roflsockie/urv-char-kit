#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""URV Cards - карточки персонажей (urv-char v2). Windows + Termux, без зависимостей."""
import json, os, re, sys, html, threading, subprocess, webbrowser, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
REF = ("Формат: *действия* курсивом, речь — через тире «...». Мысль — всегда одной строкой: "
       "```он смотрит, пусть смотрит``` — бэктики вплотную к тексту, переносов внутри нет. "
       "Каомодзи — на новой строке.")
PLACEHOLDERS = ["это пример описания события", "это описание того, как мне следует говорить",
                "это мои мысли", "это пример описания действия персонажа",
                "описание действия персонажа"]
FORMAT_WORDS = ["мысл", "бэктик", "backtick", "```", "одной строк", "блоком кода",
                "формат", "курсив", "каомодзи", "kaomoji"]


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
PORT = int(CONFIG.get("port", 7840))


def open_browser():
    url = "http://127.0.0.1:%d" % PORT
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


def _one_line(s):
    return re.sub(r"\s+", " ", s).strip()


def normalize_thoughts(text):
    if not isinstance(text, str) or not text:
        return text, 0
    changed = 0

    def fence(m):
        nonlocal changed
        changed += 1
        return "```" + _one_line(m.group(1)) + "```"

    text = re.sub(r"```[ \t]*\r?\n(.*?)\r?\n[ \t]*```", fence, text, flags=re.S)

    out = []
    for line in text.split("\n"):
        s = line.strip()
        if len(s) > 2 and s.startswith("`") and s.endswith("`") and not s.startswith("```"):
            changed += 1
            out.append("```" + _one_line(s.strip("`")) + "```")
        else:
            out.append(line)
    text = "\n".join(out)

    res, i = [], 0
    while i < len(text):
        if text.startswith("```", i):
            j = text.find("```", i + 3)
            if j == -1:
                res.append(text[i:])
                break
            res.append(text[i:j + 3])
            i = j + 3
        elif text[i] == "`":
            changed += 1
            i += 1
        else:
            res.append(text[i])
            i += 1
    return "".join(res), changed


def strip_placeholder_examples(prompt):
    if not isinstance(prompt, str):
        return prompt, 0
    idx = prompt.rfind("[Examples]")
    if idx == -1:
        return prompt, 0
    tail = prompt[idx + len("[Examples]"):]
    lines = [l.strip() for l in tail.split("\n") if l.strip()]
    if not lines:
        return prompt, 0
    alive = []
    for l in lines:
        low = _one_line(re.sub(r"[*_`>\-\[\](){}«»\"'.,:;!?]", " ", l.lower()))
        if not low:
            continue
        if any(p in low for p in PLACEHOLDERS):
            continue
        if re.fullmatch(r"(char|user)(\s*:)?", low):
            continue
        alive.append(l)
    if alive:
        return prompt, 0
    return prompt[:idx].rstrip(), len(prompt) - idx


def strip_format_rule(note):
    if not isinstance(note, str) or not note:
        return note, 0
    kept, removed = [], 0
    for line in note.split("\n"):
        low = line.lower()
        if line.strip() and any(w in low for w in FORMAT_WORDS):
            removed += len(line) + 1
            continue
        kept.append(line)
    return "\n".join(kept).strip(), removed


def convert_card(card):
    rep = {"kept": [], "removed": [], "notes": []}
    if not isinstance(card, dict):
        raise ValueError("карточка не объект JSON")
    data = card.setdefault("data", {})

    old_prompt = data.get("systemPrompt", "") or ""
    new_prompt, cut = strip_placeholder_examples(old_prompt)
    if cut:
        data["systemPrompt"] = new_prompt
        rep["removed"].append("systemPrompt: удалён блок [Examples] с заглушками, %d симв." % cut)
    else:
        rep["kept"].append("systemPrompt: без изменений")

    note = data.get("systemNoteDesc", "") or ""
    new_note, rem = strip_format_rule(note)
    if new_note != note:
        data["systemNoteDesc"] = new_note
        rep["removed"].append("systemNoteDesc: убрано только правило формата, %d симв." % rem)
    if note:
        rep["kept"].append("systemNoteDesc: текст сохранён (%d симв.)" % len(new_note))

    prof = data.get("profile")
    if isinstance(prof, dict):
        app = prof.get("appearance", "") or ""
        if app and app.strip() == old_prompt.strip():
            prof["appearance"] = ""
            rep["removed"].append("profile.appearance: очищено (дословная копия systemPrompt)")
        elif app:
            rep["kept"].append("profile.appearance: уникальный текст сохранён")

    for key in ("firstMessage", "exampleDialogue"):
        val = data.get(key)
        if isinstance(val, list):
            data[key] = [normalize_thoughts(v)[0] if isinstance(v, str) else v for v in val]
        elif isinstance(val, str) and val:
            data[key] = normalize_thoughts(val)[0]

    data["reminderMessage"] = REF
    rep["kept"].append("reminderMessage: эталон поставлен")

    raw = json.dumps(card, ensure_ascii=False)
    if "Капитан" in raw:
        card = json.loads(raw.replace("Капитан", "{{user}}"))
        rep["removed"].append("«Капитан» заменён на {{user}}")

    return card, rep


def check_card(card):
    errs, data = [], (card.get("data") or {})
    if data.get("reminderMessage") != REF:
        errs.append("reminderMessage не совпадает с эталоном")
    if any("Капитан" in str(v) for v in data.values()):
        errs.append("в карточке есть «Капитан»")
    txt = json.dumps(data, ensure_ascii=False)
    for m in re.finditer(r"(?<!`)`(?!``)([^`\n]+)`(?!`)", txt):
        errs.append("одиночный бэктик: %s" % m.group(1)[:40])
    for key in ("firstMessage", "exampleDialogue"):
        for v in (data.get(key) or []):
            if re.search(r"```\s*\n", str(v)):
                errs.append("%s: перенос внутри мысли" % key)
    return errs


TRANSLATE_FIELDS = ["name", "description", "systemPrompt", "preInstructionCustom",
                    "imagePrefix", "visualMap"]
PROMPT = ("Переведи текст карточки персонажа на русский язык. Правила: переводи весь текст "
          "целиком, ничего не сокращай, не переписывай и не добавляй от себя. Сохраняй разметку, "
          "плейсхолдеры {{user}} и {{char}}, бэктики, кавычки, переносы строк и каомодзи без "
          "изменений. Верни только перевод, без пояснений.")


def api_translate(text):
    base = CONFIG.get("inferway_base", "https://api.inferway.ai/v1")
    key = CONFIG.get("inferway_key") or os.environ.get("INFERWAY_KEY", "")
    model = CONFIG.get("model", "inferway/qwen3.8-27b-uncensored")
    if not key:
        raise RuntimeError("нет ключа Inferway: положи его в config.json или в INFERWAY_KEY")
    body = json.dumps({"model": model, "messages": [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": text}], "temperature": 0.2}).encode("utf-8")
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=180) as r:
        ans = json.loads(r.read().decode("utf-8"))
    out = ans["choices"][0]["message"]["content"].strip()
    if not re.search("[а-яА-Я]", out):
        raise RuntimeError("модель не вернула перевод")
    return out


def translate_card(card):
    data = card.get("data") or {}
    for f in TRANSLATE_FIELDS:
        if isinstance(data.get(f), str) and data[f].strip():
            data[f] = api_translate(data[f])
    for f in ("firstMessage", "exampleDialogue"):
        if isinstance(data.get(f), list):
            data[f] = [api_translate(v) if isinstance(v, str) and v.strip() else v for v in data[f]]
    prof = data.get("profile")
    if isinstance(prof, dict):
        for k, v in list(prof.items()):
            if isinstance(v, str) and v.strip():
                prof[k] = api_translate(v)
    return card


def read_card(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_card(card, path):
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=2)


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
                card, rep = convert_card(card)
            elif action == "translate":
                card = translate_card(card)
                rep = {"kept": ["переведено"], "removed": [], "notes": []}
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


PAGE = """<!doctype html><html lang="ru"><meta charset="utf-8"><title>URV Cards</title><style>
body{background:#12101a;color:#eee;font:15px/1.5 system-ui,sans-serif;margin:0;padding:28px}
h1{font-size:20px;margin:0 0 4px}p.sub{color:#9a92b5;margin:0 0 22px}
.card{background:#1b1826;border:1px solid #2c2840;border-radius:14px;padding:16px;margin:0 0 12px}
label{display:flex;gap:10px;align-items:center;margin:6px 0}
button{background:#7c5cff;color:#fff;border:0;border-radius:10px;padding:10px 18px;font-size:15px;cursor:pointer}
pre{background:#0d0b14;border-radius:10px;padding:12px;overflow:auto;max-height:340px;color:#bfe}
select{background:#241f33;color:#eee;border:1px solid #3a3350;border-radius:8px;padding:8px}
</style><h1>URV Cards</h1><p class="sub">конвертация, перевод и напоминание о формате</p>
<div class="card"><select id="f">__FILES__</select></div>
<div class="card">
<label><input type="checkbox" id="c" checked> Конвертация формата</label>
<label><input type="checkbox" id="t"> Перевод на русский</label>
<label><input type="checkbox" id="r" checked> Напоминание о формате</label>
<button onclick="go()">Выполнить</button></div>
<pre id="o">готов</pre>
<script>
async function go(){
 const o=document.getElementById('o');o.textContent='работаю...';
 const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({file:f.value,convert:c.checked,translate:t.checked,remind:r.checked})});
 o.textContent=await r.text();}
</script></html>"""


def make_handler():
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="text/html; charset=utf-8"):
            b = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if urlparse(self.path).path in ("/", "/index.html"):
                d = CONFIG.get("cards_dir") or HERE
                names = [n for n in sorted(os.listdir(d)) if n.lower().endswith(".json")]
                files = "".join("<option>%s</option>" % html.escape(n) for n in names) or "<option>— пусто —</option>"
                return self._send(200, PAGE.replace("__FILES__", files))
            self._send(404, "нет страницы")

        def do_POST(self):
            if urlparse(self.path).path != "/api/run":
                return self._send(404, "нет")
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n).decode("utf-8"))
            d = CONFIG.get("cards_dir") or HERE
            path = os.path.join(d, os.path.basename(req.get("file", "")))
            try:
                card = read_card(path)
                log = []
                if req.get("convert"):
                    card, rep = convert_card(card)
                    log.append({"конвертация": rep})
                if req.get("translate"):
                    card = translate_card(card)
                    log.append({"перевод": "готово"})
                if req.get("remind"):
                    card.setdefault("data", {})["reminderMessage"] = REF
                out = os.path.join(d, "output")
                write_card(card, os.path.join(out, os.path.basename(path)))
                log.append({"проверка": check_card(card) or "OK"})
                log.append({"файл": os.path.join(out, os.path.basename(path))})
                self._send(200, json.dumps(log, ensure_ascii=False, indent=2))
            except Exception as e:
                self._send(500, "ОШИБКА: %s" % e)

    return H


def main():
    a = sys.argv[1:] or ["serve"]
    cmd = a[0]
    if cmd in ("serve", "ui"):
        threading.Timer(1.0, open_browser).start()
        print("URV Cards: http://127.0.0.1:%d" % PORT)
        print("Закрой это окно, чтобы остановить программу.")
        HTTPServer(("127.0.0.1", PORT), make_handler()).serve_forever()
        return
    if cmd in ("convert", "translate", "check"):
        target = a[1] if len(a) > 1 else (CONFIG.get("cards_dir") or HERE)
        out = a[a.index("--out") + 1] if "--out" in a else None
        return run_cli(cmd, target, out)
    print(__doc__)


if __name__ == "__main__":
    main()
