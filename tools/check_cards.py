#!/usr/bin/env python3
"""Generic checker for urv-char v2 cards. Exit 0 if all pass, non-zero otherwise."""
import glob
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
CONFIG_PATH = os.path.join(SCRIPT_DIR, "check_config.json")

problems = []
per_file_problems = {}


def add_problem(file, field, message):
    problems.append((file, field, message))
    per_file_problems.setdefault(file, []).append((field, message))


def load_config():
    if not os.path.exists(CONFIG_PATH):
        print("Config file not found: tools/check_config.json")
        print("Copy tools/check_config.example.json to tools/check_config.json and fill it in for your repository.")
        sys.exit(2)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print("Cannot read config: " + str(e))
        sys.exit(2)
    if not isinstance(cfg, dict):
        print("Config must be a JSON object.")
        sys.exit(2)
    return cfg


def resolve_path(p):
    if not p:
        return None
    if os.path.isabs(p):
        return p
    return os.path.join(ROOT, p)


def check_examples(obj, rel, path=""):
    if isinstance(obj, str):
        st = obj.strip()
        if st == "[Examples]" or (st.startswith("[Examples]") and len(st) <= len("[Examples]") + 5):
            add_problem(rel, path or "(value)", 'empty "[Examples]" placeholder')
    elif isinstance(obj, dict):
        for k, v in obj.items():
            check_examples(v, rel, (path + "." + k) if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            check_examples(v, rel, path + "[" + str(i) + "]")


def main():
    cfg = load_config()

    cards_dir = cfg.get("cards_dir") or "cards"
    template_card = cfg.get("template_card") or ""
    avatars_file = cfg.get("avatars_file") or ""
    lorebook_min = cfg.get("lorebook_min", 3)
    lorebook_max = cfg.get("lorebook_max", 5)
    greetings = cfg.get("greetings", 5)

    if not template_card:
        print("Config is incomplete: 'template_card' is not set.")
        print("Set 'template_card' to the path of one reference card in tools/check_config.json.")
        sys.exit(2)

    template_path = resolve_path(template_card)
    if not template_path or not os.path.exists(template_path):
        print("Template card not found: " + str(template_card))
        sys.exit(2)

    try:
        with open(template_path, encoding="utf-8") as f:
            template_obj = json.load(f)
    except Exception as e:
        print("Cannot read template card: " + str(e))
        sys.exit(2)

    if not isinstance(template_obj, dict) or not isinstance(template_obj.get("data"), dict):
        print("Template card has no 'data' object.")
        sys.exit(2)
    template_data = template_obj["data"]
    template_keys = list(template_data.keys())
    ref_reminder = template_data.get("reminderMessage")

    avatars = None
    if avatars_file:
        ap = resolve_path(avatars_file)
        if not ap or not os.path.exists(ap):
            print("Avatars file not found: " + str(avatars_file))
            sys.exit(2)
        try:
            with open(ap, encoding="utf-8") as f:
                avatars = json.load(f)
        except Exception as e:
            print("Cannot read avatars file: " + str(e))
            sys.exit(2)

    cards_path = resolve_path(cards_dir)
    if not cards_path or not os.path.isdir(cards_path):
        print("Cards directory not found: " + str(cards_dir))
        sys.exit(2)

    card_paths = sorted(glob.glob(os.path.join(cards_path, "*.json")))

    for path in card_paths:
        rel = os.path.relpath(path, ROOT)
        fname = os.path.basename(path)

        try:
            with open(path, encoding="utf-8") as f:
                raw = f.read()
            obj = json.loads(raw)
        except Exception as e:
            add_problem(rel, "(root)", "invalid JSON: " + str(e))
            continue

        if not isinstance(obj, dict) or not isinstance(obj.get("data"), dict):
            add_problem(rel, "data", "missing or invalid 'data' object")
            continue
        data = obj["data"]

        if list(data.keys()) != template_keys:
            add_problem(rel, "data", "key names or order do not match the template card")

        name = data.get("name")
        avatar = data.get("avatar")

        if avatars is not None:
            if name not in avatars:
                add_problem(rel, "data.name", "no entry in avatars file for " + repr(name))
            else:
                expected = avatars[name]
                if avatar != expected:
                    add_problem(rel, "data.avatar", "does not equal avatars file URL (expected " + repr(expected) + ")")

        rm = data.get("reminderMessage")
        if rm != ref_reminder:
            add_problem(rel, "data.reminderMessage",
                        "does not equal reference reminderMessage (length " + str(len(rm) if isinstance(rm, str) else '?') + ")")

        sp = data.get("systemPrompt", "")
        if isinstance(sp, str) and "Формат:" in sp:
            add_problem(rel, "data.systemPrompt", 'contains "Формат:" (format rule must live only in reminderMessage)')

        fm = data.get("firstMessage")
        if not (isinstance(fm, list) and len(fm) == greetings):
            add_problem(rel, "data.firstMessage",
                        "expected " + str(greetings) + " items, got " + str(len(fm) if isinstance(fm, list) else type(fm).__name__))

        lb = data.get("lorebook")
        if not (isinstance(lb, dict) and lorebook_min <= len(lb) <= lorebook_max):
            add_problem(rel, "data.lorebook",
                        "expected " + str(lorebook_min) + " to " + str(lorebook_max) + " entries, got " + str(len(lb) if isinstance(lb, dict) else type(lb).__name__))

        check_examples(obj, rel)

    for path in card_paths:
        rel = os.path.relpath(path, ROOT)
        n = len(per_file_problems.get(rel, []))
        status = "OK" if n == 0 else "FAIL (" + str(n) + " problem" + ("s" if n != 1 else "") + ")"
        print(rel + ": " + status)

    if problems:
        print("")
        print("Problems found:")
        for file, field, msg in problems:
            print("  " + file + ": " + field + ": " + msg)
        print("")
        print("Total: " + str(len(problems)) + " problem(s)")
        sys.exit(1)
    else:
        print("")
        print("ALL CHECKS PASSED")
        sys.exit(0)


if __name__ == "__main__":
    main()
