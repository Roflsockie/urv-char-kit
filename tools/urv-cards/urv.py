#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""URV Cards - карточки персонажей (urv-char v2). Windows + Termux, без зависимостей."""
import json, os, re, sys, html, threading, subprocess, webbrowser, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
REF = ("Формат: *действия* курсивом, речь — через тире «...». Мысль — всегда одной строкой: "
       "```он смотрит, пусть смотрит``` — бэктики вплотную к тексту, переносов внутри нет. "
       "Каомодзи — на новой строке.")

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

def map_to_urv(card):
    """Конвертация: чужой формат (chub v2, v1, flache) -> urv-char v2.
    Существующие поля не перезаписываются. Заполняются только пустые."""
    src = card.get("data") if isinstance(card.get("data"), dict) else dict(card)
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

    fill("name", src.get("name") or src.get("char_name"), "name")
    fill("description", src.get("description") or src.get("char_persona"), "description")
    fill("avatar", src.get("avatar") or src.get("char_avatar"), "avatar")
    fill("systemPrompt", src.get("system_prompt") or src.get("systemPrompt"), "system_prompt")
    fill("systemNoteDesc", src.get("post_history_instructions"), "post_history_instructions")
    fill("tags", src.get("tags") or src.get("topics"), "tags")

    if not out.get("firstMessage"):
        msgs = []
        f = src.get("first_mes") or src.get("first_message") or src.get("char_greeting")
        if f:
            msgs.append(f)
        for g in (src.get("alternate_greetings") or []):
            if g and g not in msgs:
                msgs.append(g)
        if msgs:
            out["firstMessage"] = msgs
            filled.append("firstMessage <- first_mes + alternate_greetings (%d)" % len(msgs))
    else:
        kept.append("firstMessage")

    if not out.get("exampleDialogue"):
        ex = src.get("mes_example") or src.get("example_dialogue")
        if ex:
            out["exampleDialogue"] = [ex] if isinstance(ex, str) else list(ex)
            filled.append("exampleDialogue <- mes_example")
    else:
        kept.append("exampleDialogue")

    if not out.get("lorebook"):
        book = src.get("character_book") or {}
        entries = book.get("entries") if isinstance(book, dict) else None
        if entries:
            lore = {}
            for i, e in enumerate(entries, 1):
                lore["lore_%d" % i] = {
                    "id": "lore_%d" % i,
                    "name": e.get("name") or e.get("comment") or "lore_%d" % i,
                    "keys": e.get("keys") or [],
                    "content": e.get("content") or "",
                    "priority": 10,
                    "constant": bool(e.get("constant")),
                    "vectorized": False,
                    "enabled": True,
                }
            out["lorebook"] = lore
            filled.append("lorebook <- character_book (%d записей)" % len(lore))
    else:
        kept.append("lorebook")

    # чужие ключи, которые уже разложены по полям urv — убираем дубли
    for dup in ("spec", "spec_version", "first_mes", "alternate_greetings", "mes_example",
                "system_prompt", "post_history_instructions", "character_book",
                "creator_notes", "creator", "character_version", "extensions"):
        out.pop(dup, None)

    # обязательные поля рабочей карточки
    out.setdefault("id", src.get("id") or "char_%d" % int(time.time() * 1000))
    out.setdefault("lastModified", src.get("lastModified") or int(time.time() * 1000))
    out.setdefault("systemPrompt", out.get("systemPrompt") or "")
    out.setdefault("firstMessage", out.get("firstMessage") or [])
    out.setdefault("exampleDialogue", out.get("exampleDialogue") or [])
    out.setdefault("lorebook", out.get("lorebook") or {})
    out.setdefault("preInstruction", "roleplay")
    out.setdefault("npcs", {})
    out.setdefault("customSections", [])
    out.setdefault("chatBackground", "")
    out.setdefault("bgBlur", "0")
    out.setdefault("bgOpacity", "1")
    out.setdefault("imagePrefix", "")
    out.setdefault("visualMap", "")
    out.setdefault("systemNoteDesc", out.get("systemNoteDesc") or "")
    out.setdefault("reminderMessage", out.get("reminderMessage") or "")
    out.setdefault("userOverride", out.get("userOverride") or {"name": "", "description": ""})
    out.setdefault("profile", out.get("profile") or {"name": out.get("name", "")})

    result = {"type": "urv-char", "version": 2, "data": out}
    rep = {"filled": filled, "kept_untouched": sorted(set(kept))}
    return result, rep

def set_reminder(card):
    """Напоминание: как ИИ должен отвечать. Другие поля не трогаем.
    Если карточка в чужом формате — сначала приводим структуру к urv,
    иначе приложение не увидит ни стикер, ни пресет."""
    rep = {}
    if card.get("type") != "urv-char" or not isinstance(card.get("data"), dict):
        card, c = map_to_urv(card)
        rep["структура"] = "карточка была в чужом формате, приведена к urv-char v2"
        if c.get("filled"):
            rep["заполнено"] = c["filled"]
    data = card.setdefault("data", {})
    data["reminderMessage"] = REF
    rep["reminderMessage"] = "эталонная строка поставлена"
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

PAGE = """<!doctype html><html lang="ru"><meta charset="utf-8"><title>URV Cards</title><style>
body{background:#12101a;color:#eee;font:15px/1.5 system-ui,sans-serif;margin:0;padding:28px}
h1{font-size:22px;margin:0 0 4px}p.sub{color:#9a92b5;margin:0 0 22px}
.card{background:#1b1826;border:1px solid #2c2840;border-radius:14px;padding:18px;margin:0 0 12px}
label{display:flex;gap:10px;align-items:center;margin:8px 0}
button{background:#7c5cff;color:#fff;border:0;border-radius:10px;padding:11px 20px;font-size:15px;cursor:pointer;margin-right:8px}
pre{background:#0d0b14;border-radius:10px;padding:12px;overflow:auto;max-height:320px;color:#bfe;white-space:pre-wrap}
.drop{border:2px dashed #3a3350;border-radius:12px;padding:26px;text-align:center;color:#9a92b5;cursor:pointer}
.drop.on{border-color:#7c5cff;color:#cfc}
h2{font-size:15px;color:#9a92b5;margin:0 0 10px}
</style><h1>URV Cards</h1><p class="sub">напоминание о формате и конвертация в urv</p>

<div class="card"><h2>Карточки в папке</h2>
<select id="f" style="background:#241f33;color:#eee;border:1px solid #3a3350;border-radius:8px;padding:9px">
__FILES__</select></div>

<div class="card"><h2>Или перетащи файл карточки сюда</h2>
<div class="drop" id="d">нажми и выбери .json, или перетащи мышкой
<input type="file" id="u" accept=".json" multiple hidden></div></div>

<div class="card">
<label><input type="checkbox" id="r" checked> Напоминание: как ИИ должен отвечать</label>
<label><input type="checkbox" id="c"> Конвертация в urv-формат (из чуб и других)</label>
<button onclick="goSel()">Выполнить с выбранной карточкой</button>
<button onclick="goFile()" style="background:#2a2440">Выполнить с файлом из дропа</button></div>

<pre id="o">готов</pre>
<script>
const f=document.getElementById('f'),d=document.getElementById('d'),u=document.getElementById('u'),o=document.getElementById('o');
d.onclick=()=>u.click();
u.onchange=()=>{ if(u.files[0]) d.querySelector('input').blur(),d.textContent='выбран: '+u.files[0].name; };
d.ondragover=e=>{e.preventDefault();d.classList.add('on')};
d.ondragleave=()=>d.classList.remove('on');
d.ondrop=e=>{e.preventDefault();d.classList.remove('on');u.files=e.dataTransfer.files;d.textContent='выбран: '+u.files[0].name};
function opts(){return {convert:c.checked,remind:r.checked}}
async function goFile(){
 if(!u.files[0]){o.textContent='сначала выбери файл карточки';return}
 o.textContent='работаю...';
 const fd=new FormData();fd.append('file',u.files[0]);
 fd.append('opts',JSON.stringify(opts()));
 const r=await fetch('/api/upload',{method:'POST',body:fd});
 o.textContent=await r.text();
}
async function goSel(){
 if(!f.value||f.value.startsWith('—')){o.textContent='выбери карточку в списке';return}
 o.textContent='работаю...';
 const r=await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify(Object.assign({file:f.value},opts()))});
 o.textContent=await r.text();
}
</script></html>"""

def process(card, opts):
    log = []
    if opts.get("convert"):
        card, rep = map_to_urv(card)
        log.append({"конвертация": rep})
    if opts.get("remind"):
        card, rep = set_reminder(card)
        log.append({"напоминание": rep})
    log.append({"проверка": check_card(card) or "OK"})
    return card, log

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
                names = [n for n in sorted(os.listdir(d)) if n.lower().endswith(".json")] if os.path.isdir(d) else []
                files = "".join("<option>%s</option>" % html.escape(n) for n in names) or "<option>— пусто —</option>"
                return self._send(200, PAGE.replace("__FILES__", files))
            self._send(404, "нет страницы")

        def do_POST(self):
            path_only = urlparse(self.path).path
            if path_only == "/api/run":
                n = int(self.headers.get("Content-Length", 0))
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                d = CONFIG.get("cards_dir") or HERE
                path = os.path.join(d, os.path.basename(req.get("file", "")))
                try:
                    card = read_card(path)
                    card, log = process(card, req)
                    out = os.path.join(HERE, "output")
                    write_card(card, os.path.join(out, os.path.basename(path)))
                    log.append({"файл": os.path.join(out, os.path.basename(path))})
                    self._send(200, json.dumps(log, ensure_ascii=False, indent=2))
                except Exception as e:
                    self._send(500, "ОШИБКА: %s" % e)
                return

            if path_only == "/api/upload":
                try:
                    ctype = self.headers.get("Content-Type", "")
                    n = int(self.headers.get("Content-Length", 0))
                    raw = self.rfile.read(n)
                    name, text, opts = parse_multipart(ctype, raw)
                    if not text:
                        return self._send(400, "нет файла")
                    card = json.loads(text)
                    card, log = process(card, opts)
                    out = os.path.join(HERE, "output")
                    safe = re.sub(r"[^A-Za-z0-9_.\-А-Яа-яЁё ]", "_", name or "card.json")
                    if not safe.lower().endswith(".json"):
                        safe += ".json"
                    write_card(card, os.path.join(out, safe))
                    log.append({"файл": os.path.join(out, safe)})
                    self._send(200, json.dumps(log, ensure_ascii=False, indent=2))
                except Exception as e:
                    self._send(500, "ОШИБКА: %s" % e)
                return

            self._send(404, "нет")

    return H

def parse_multipart(ctype, raw):
    """Разбор простого multipart/form-data: файл + поле opts (JSON)."""
    text = raw.decode("utf-8", "replace")
    if not text.strip().startswith("{"):
        boundary = ctype.split("boundary=")[-1].strip('"')
        name, content, opts = "", "", {}
        for part in text.split("--" + boundary):
            if 'name="opts"' in part:
                body = part.split("\r\n\r\n", 1)[-1].rsplit("\r\n--", 1)[0].strip()
                try:
                    opts = json.loads(body)
                except Exception:
                    opts = {}
            elif 'name="file"' in part:
                head, _, body = part.partition("\r\n\r\n")
                body = body.rsplit("\r\n", 1)[0]
                m = re.search(r'filename="([^"]*)"', head)
                name = m.group(1) if m else "card.json"
                content = body
        return name, content, opts
    return "", text, {}

def main():
    a = sys.argv[1:] or ["serve"]
    cmd = a[0]
    if cmd in ("serve", "ui"):
        threading.Timer(1.0, open_browser).start()
        print("URV Cards: http://127.0.0.1:%d" % PORT)
        print("Закрой это окно, чтобы остановить программу.")
        HTTPServer(("127.0.0.1", PORT), make_handler()).serve_forever()
        return
    if cmd in ("convert", "remind", "check"):
        target = a[1] if len(a) > 1 else (CONFIG.get("cards_dir") or HERE)
        out = a[a.index("--out") + 1] if "--out" in a else None
        return run_cli(cmd, target, out)
    print(__doc__)

if __name__ == "__main__":
    main()
