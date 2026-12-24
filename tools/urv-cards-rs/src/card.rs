use crate::util::now_ms;
use serde_json::{json, Map, Value};
use std::collections::{HashMap, HashSet};

/// Эталонная строка из tools/urv-cards/RULES.md. Не менять.
pub const REF: &str = "Формат: *действия* курсивом, речь — через тире «...». Мысль — всегда одной строкой: ```он смотрит, пусть смотрит``` — бэктики вплотную к тексту, переносов внутри нет. Каомодзи — на новой строке.";

pub const REQUIRED_KEYS: [&str; 22] = [
    "id",
    "name",
    "avatar",
    "description",
    "systemPrompt",
    "systemNoteDesc",
    "profile",
    "firstMessage",
    "reminderMessage",
    "imagePrefix",
    "visualMap",
    "userOverride",
    "preInstruction",
    "chatBackground",
    "bgBlur",
    "bgOpacity",
    "lorebook",
    "tags",
    "npcs",
    "lastModified",
    "customSections",
    "exampleDialogue",
];

pub const PROFILE_KEYS: [&str; 8] = [
    "name",
    "age",
    "gender",
    "appearance",
    "personality",
    "background",
    "scenario",
    "systemNote",
];

const SCAFFOLDING: [&str; 5] = [
    "[Character(",
    "[Roleplay Rules]",
    "[Formatting]",
    "[Examples]",
    "[Source Notes]",
];

fn str_field(src: &Map<String, Value>, keys: &[&str]) -> String {
    for k in keys {
        if let Some(v) = src.get(*k) {
            if let Some(s) = v.as_str() {
                let t = s.replace("\r\n", "\n").replace('\r', "\n");
                let t = t.trim();
                if !t.is_empty() {
                    return t.to_string();
                }
            }
        }
    }
    String::new()
}

fn str_list_field(src: &Map<String, Value>, keys: &[&str]) -> Vec<String> {
    for k in keys {
        if let Some(v) = src.get(*k) {
            match v {
                Value::Array(items) => {
                    let mut out = Vec::new();
                    for it in items {
                        if let Some(s) = it.as_str() {
                            let t = s.trim();
                            if !t.is_empty() {
                                out.push(t.to_string());
                            }
                        }
                    }
                    if !out.is_empty() {
                        return out;
                    }
                }
                Value::String(s) => {
                    let t = s.trim();
                    if !t.is_empty() {
                        return t
                            .split(',')
                            .map(|x| x.trim().to_string())
                            .filter(|x| !x.is_empty())
                            .collect();
                    }
                }
                _ => {}
            }
        }
    }
    Vec::new()
}

fn has_scaffolding(text: &str) -> Option<&'static str> {
    for m in SCAFFOLDING {
        if text.contains(m) {
            return Some(m);
        }
    }
    if text.contains("[Character") {
        return Some("[Character");
    }
    let low = text.to_lowercase();
    for m in [
        "создал этого бота на rochat",
        "made this bot on rochat",
        "created this bot on rochat",
        "i made this bot on rochat",
    ] {
        if low.contains(m) {
            return Some("заметка автора о Rochat");
        }
    }
    None
}

/// Настоящая инструкция персонажа для systemPrompt. Шаблоны Chub и заметки автора не берём.
fn real_system_prompt(src: &Map<String, Value>) -> String {
    let raw = str_field(
        src,
        &["system_prompt", "systemPrompt", "post_history_instructions_unused"],
    );
    if raw.is_empty() {
        return String::new();
    }
    if has_scaffolding(&raw).is_some() {
        return String::new();
    }
    raw
}

fn clean_description(text: &str) -> String {
    let normalized = text.replace("\r\n", "\n").replace('\r', "\n");
    let mut kept: Vec<&str> = Vec::new();
    for line in normalized.lines() {
        let trimmed = line.trim();
        let low = trimmed.to_lowercase();
        let starts_digit = low.chars().next().map(|c| c.is_ascii_digit()).unwrap_or(false);
        let is_greetings = low.starts_with("greetings")
            || low.starts_with("\u{043f}\u{0440}\u{0438}\u{0432}\u{0435}\u{0442}\u{0441}\u{0442}\u{0432}\u{0438}\u{044f}")
            || low.starts_with("alternate greetings")
            || (starts_digit && (low.contains(" greetings:") || low.contains(" \u{043f}\u{0440}\u{0438}\u{0432}\u{0435}\u{0442}\u{0441}\u{0442}\u{0432}\u{0438}\u{044f}:")));
        let is_notes = low.starts_with("notes:")
            || low.starts_with("\u{043f}\u{0440}\u{0438}\u{043c}\u{0435}\u{0447}\u{0430}\u{043d}")
            || low.starts_with("(released")
            || low.starts_with("(everything written")
            || low.starts_with("credit")
            || low.starts_with("\u{0430}\u{0432}\u{0442}\u{043e}\u{0440}:");
        if is_greetings || is_notes {
            break;
        }
        kept.push(line);
    }
    kept.join("\n").trim().to_string()
}

fn build_lorebook(src: &Map<String, Value>, ts: i64) -> Value {
    let cb = src.get("character_book").or_else(|| src.get("embedded_lorebook"));
    let entries: Option<&Vec<Value>> = match cb {
        Some(Value::Object(o)) => o.get("entries").and_then(|e| e.as_array()),
        Some(Value::Array(a)) => Some(a),
        _ => None,
    };
    let mut lore = Map::new();
    if let Some(list) = entries {
        for (i, e) in list.iter().enumerate() {
            let eo = match e.as_object() {
                Some(o) => o,
                None => continue,
            };
            let mut keys: Vec<String> = Vec::new();
            let mut seen: HashSet<String> = HashSet::new();
            for field in ["keys", "key", "secondary_keys", "keysecondary"] {
                if let Some(v) = eo.get(field) {
                    let mut add = |s: &str| {
                        let t = s.trim().to_string();
                        if !t.is_empty() && seen.insert(t.to_lowercase()) {
                            keys.push(t);
                        }
                    };
                    match v {
                        Value::String(s) => add(s),
                        Value::Array(a) => {
                            for it in a {
                                if let Some(s) = it.as_str() {
                                    add(s);
                                }
                            }
                        }
                        _ => {}
                    }
                }
            }
            let priority_raw = eo
                .get("priority")
                .or_else(|| eo.get("insertion_order"))
                .or_else(|| eo.get("order"));
            let priority = priority_raw
                .and_then(|v| v.as_i64().or_else(|| v.as_str().and_then(|s| s.parse().ok())))
                .map(|n| n.clamp(1, 100))
                .unwrap_or(10);
            let scan_raw = eo
                .get("scanDepth")
                .or_else(|| eo.get("scan_depth"))
                .or_else(|| eo.get("depth"));
            let scan_depth = match scan_raw {
                Some(v) => v
                    .as_i64()
                    .or_else(|| v.as_str().and_then(|s| s.parse().ok()))
                    .map(|n| json!(n.clamp(0, 20)))
                    .unwrap_or(Value::Null),
                None => Value::Null,
            };
            let name = eo
                .get("comment")
                .and_then(|v| v.as_str())
                .filter(|s| !s.trim().is_empty())
                .or_else(|| eo.get("name").and_then(|v| v.as_str()).filter(|s| !s.trim().is_empty()))
                .map(|s| s.trim().to_string())
                .unwrap_or_else(|| format!("Entry {}", i + 1));
            let enabled = if let Some(d) = eo.get("disable") {
                !d.as_bool().unwrap_or(false)
            } else {
                eo.get("enabled").and_then(|v| v.as_bool()).unwrap_or(true)
            };
            let content = eo
                .get("content")
                .and_then(|v| v.as_str())
                .or_else(|| eo.get("description").and_then(|v| v.as_str()))
                .or_else(|| eo.get("text").and_then(|v| v.as_str()))
                .unwrap_or("")
                .to_string();
            let constant = eo.get("constant").and_then(|v| v.as_bool()).unwrap_or(false);
            let vectorized = eo.get("vectorized").and_then(|v| v.as_bool()).unwrap_or(false);
            let exclude_recursion = eo
                .get("excludeRecursion")
                .and_then(|v| v.as_bool())
                .unwrap_or(false);
            let entry_id = format!("lore_{}_{}", ts, i);
            lore.insert(
                entry_id.clone(),
                json!({
                    "id": entry_id,
                    "name": name,
                    "keys": keys,
                    "content": content,
                    "priority": priority,
                    "constant": constant,
                    "vectorized": vectorized,
                    "enabled": enabled,
                    "excludeRecursion": exclude_recursion,
                    "scanDepth": scan_depth,
                    "keyEmbedding": Value::Null,
                }),
            );
        }
    }
    Value::Object(lore)
}

/// Конвертация Chub chara_card_v2 -> urv-char v2. Каждый кусок источника попадает
/// ровно в одно поле URV. Пустые поля остаются пустыми.
pub fn map_chub_to_urv(card: &Value) -> Result<Value, String> {
    let src = card
        .get("data")
        .and_then(|d| d.as_object())
        .ok_or_else(|| "в источнике нет объекта data".to_string())?;
    let ts = now_ms();

    let name = str_field(src, &["name", "char_name"]);
    if name.is_empty() {
        return Err("в источнике нет имени персонажа".to_string());
    }
    let avatar = str_field(src, &["avatar"]);
    let raw_description = str_field(src, &["description"]);
    let description = clean_description(&raw_description);
    let system_note = str_field(
        src,
        &["post_history_instructions", "postHistoryInstructions"],
    );
    let personality_raw = str_field(src, &["personality", "tavern_personality"]);
    let personality = if has_scaffolding(&personality_raw).is_some() {
        String::new()
    } else {
        personality_raw.trim().to_string()
    };
    let mut system_parts: Vec<String> = Vec::new();
    let real_system = real_system_prompt(src);
    if !real_system.is_empty() {
        system_parts.push(real_system);
    }
    if !personality.is_empty() {
        system_parts.push(personality.clone());
    }
    let system_prompt = system_parts.join("\n\n");
    let scenario = str_field(src, &["scenario"]);

    let mut first_messages: Vec<String> = Vec::new();
    match src.get("first_mes").or_else(|| src.get("first_message")).or_else(|| src.get("char_greeting")) {
        Some(Value::String(s)) => {
            let t = s.replace("\r\n", "\n").replace('\r', "\n");
            let t = t.trim();
            if !t.is_empty() {
                first_messages.push(t.to_string());
            }
        }
        Some(Value::Array(items)) => {
            for it in items {
                if let Some(s) = it.as_str() {
                    let t = s.trim();
                    if !t.is_empty() {
                        first_messages.push(t.to_string());
                    }
                }
            }
        }
        _ => {}
    }
    if let Some(Value::Array(items)) = src.get("alternate_greetings") {
        for it in items {
            if let Some(s) = it.as_str() {
                let t = s.trim();
                if !t.is_empty() {
                    first_messages.push(t.to_string());
                }
            }
        }
    }

    let mut example_dialogue: Vec<String> = Vec::new();
    match src.get("mes_example").or_else(|| src.get("example_dialogs")) {
        Some(Value::String(s)) => {
            let t = s.replace("\r\n", "\n").replace('\r', "\n");
            let t = t.trim();
            if !t.is_empty() {
                example_dialogue.push(t.to_string());
            }
        }
        Some(Value::Array(items)) => {
            for it in items {
                if let Some(s) = it.as_str() {
                    let t = s.trim();
                    if !t.is_empty() {
                        example_dialogue.push(t.to_string());
                    }
                }
            }
        }
        _ => {}
    }

    let tags = str_list_field(src, &["tags", "topics"]);
    let lorebook = build_lorebook(src, ts);

    let mut profile = Map::new();
    profile.insert("name".into(), json!(name));
    profile.insert("age".into(), json!(""));
    profile.insert("gender".into(), json!(""));
    profile.insert("appearance".into(), json!(""));
    profile.insert("personality".into(), json!(""));
    profile.insert("background".into(), json!(""));
    profile.insert("scenario".into(), json!(scenario));
    profile.insert("systemNote".into(), json!(""));

    let mut data = Map::new();
    data.insert("id".into(), json!(format!("char_{}", ts)));
    data.insert("name".into(), json!(name));
    data.insert("avatar".into(), json!(avatar));
    data.insert("description".into(), json!(description));
    data.insert("systemPrompt".into(), json!(system_prompt));
    data.insert("systemNoteDesc".into(), json!(system_note));
    data.insert("profile".into(), Value::Object(profile));
    data.insert("firstMessage".into(), json!(first_messages));
    data.insert("reminderMessage".into(), json!(REF));
    data.insert("imagePrefix".into(), json!(""));
    data.insert("visualMap".into(), json!(""));
    data.insert(
        "userOverride".into(),
        json!({"name": "", "description": ""}),
    );
    data.insert("preInstruction".into(), json!("roleplay"));
    data.insert("chatBackground".into(), json!(""));
    data.insert("bgBlur".into(), json!("0"));
    data.insert("bgOpacity".into(), json!("1"));
    data.insert("lorebook".into(), lorebook);
    data.insert("tags".into(), json!(tags));
    data.insert("npcs".into(), json!({}));
    data.insert("lastModified".into(), json!(ts));
    data.insert("customSections".into(), json!([]));
    data.insert("exampleDialogue".into(), json!(example_dialogue));

    Ok(json!({"type": "urv-char", "version": 2, "data": Value::Object(data)}))
}

pub fn set_reminder(card: &mut Value) -> bool {
    if let Some(data) = card.get_mut("data").and_then(|d| d.as_object_mut()) {
        data.insert("reminderMessage".into(), json!(REF));
        true
    } else {
        false
    }
}

pub fn has_cyrillic(text: &str) -> bool {
    text.chars().any(|c| ('\u{0400}'..='\u{04FF}').contains(&c))
}

fn normalize_block(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn collect_long_blocks(text: &str, min_len: usize) -> Vec<String> {
    let norm = text.replace("\r\n", "\n").replace('\r', "\n");
    let mut out = Vec::new();
    for part in norm.split("\n\n") {
        let n = normalize_block(part);
        if n.chars().count() >= min_len {
            out.push(n);
        }
    }
    out
}

/// Проверка карточки URV. Возвращает список ошибок на русском. Пустой список = OK.
pub fn check_card(card: &Value) -> Vec<String> {
    let mut errs: Vec<String> = Vec::new();
    if card.get("type").and_then(|v| v.as_str()) != Some("urv-char") {
        errs.push("type не urv-char".to_string());
    }
    let data = match card.get("data").and_then(|d| d.as_object()) {
        Some(d) => d,
        None => {
            errs.push("нет объекта data".to_string());
            return errs;
        }
    };

    for k in REQUIRED_KEYS {
        if !data.contains_key(k) {
            errs.push(format!("нет обязательного поля data.{}", k));
        }
    }
    for k in data.keys() {
        if !REQUIRED_KEYS.contains(&k.as_str()) {
            errs.push(format!("лишнее поле data.{} (не формат URV)", k));
        }
    }

    match data.get("profile").and_then(|v| v.as_object()) {
        Some(p) => {
            for k in PROFILE_KEYS {
                if !p.contains_key(k) {
                    errs.push(format!("нет обязательного поля data.profile.{}", k));
                }
            }
        }
        None => errs.push("data.profile должен быть объектом".to_string()),
    }

    match data.get("userOverride").and_then(|v| v.as_object()) {
        Some(u) => {
            for k in ["name", "description"] {
                if !u.contains_key(k) {
                    errs.push(format!("нет обязательного поля data.userOverride.{}", k));
                }
            }
            for k in ["name", "description"] {
                if let Some(v) = u.get(k).and_then(|v| v.as_str()) {
                    if !v.trim().is_empty() {
                        errs.push(format!(
                            "data.userOverride.{} должен быть пустым (в NSFW используется {{{{user}}}})",
                            k
                        ));
                    }
                }
            }
        }
        None => errs.push("data.userOverride должен быть объектом".to_string()),
    }

    if data.get("reminderMessage").and_then(|v| v.as_str()) != Some(REF) {
        errs.push("reminderMessage не совпадает с эталонной строкой из RULES.md".to_string());
    }

    match data.get("name").and_then(|v| v.as_str()) {
        Some(n) if !n.trim().is_empty() => {
            if !has_cyrillic(n) {
                errs.push(format!("имя не переведено на русский: «{}»", n));
            }
        }
        _ => errs.push("нет имени персонажа".to_string()),
    }

    if let Some(sp) = data.get("systemPrompt").and_then(|v| v.as_str()) {
        if let Some(marker) = has_scaffolding(sp) {
            errs.push(format!(
                "в systemPrompt осталась разметка Chub или заметка автора: {}",
                marker
            ));
        }
        if sp.to_lowercase().contains("формат:") {
            errs.push("в systemPrompt есть правило формата (ему место только в reminderMessage)".to_string());
        }
    } else {
        errs.push("data.systemPrompt должен быть строкой".to_string());
    }

    if !data.get("firstMessage").map(|v| v.is_array()).unwrap_or(false) {
        errs.push("data.firstMessage должен быть массивом".to_string());
    }
    if !data.get("exampleDialogue").map(|v| v.is_array()).unwrap_or(false) {
        errs.push("data.exampleDialogue должен быть массивом".to_string());
    }
    match data.get("tags").and_then(|v| v.as_array()) {
        Some(arr) if arr.iter().all(|x| x.is_string()) => {}
        _ => errs.push("data.tags должен быть массивом строк".to_string()),
    }
    if !data.get("lorebook").map(|v| v.is_object()).unwrap_or(false) {
        errs.push("data.lorebook должен быть объектом".to_string());
    }

    // Один и тот же длинный абзац не должен повторяться в двух разных полях.
    let mut fields: Vec<(String, String)> = Vec::new();
    if let Some(v) = data.get("description").and_then(|v| v.as_str()) {
        fields.push(("description".into(), v.to_string()));
    }
    if let Some(v) = data.get("systemPrompt").and_then(|v| v.as_str()) {
        fields.push(("systemPrompt".into(), v.to_string()));
    }
    if let Some(v) = data.get("systemNoteDesc").and_then(|v| v.as_str()) {
        fields.push(("systemNoteDesc".into(), v.to_string()));
    }
    if let Some(p) = data.get("profile").and_then(|v| v.as_object()) {
        for k in ["appearance", "personality", "background", "scenario", "systemNote"] {
            if let Some(v) = p.get(k).and_then(|v| v.as_str()) {
                fields.push((format!("profile.{}", k), v.to_string()));
            }
        }
    }
    if let Some(arr) = data.get("firstMessage").and_then(|v| v.as_array()) {
        for item in arr {
            if let Some(v) = item.as_str() {
                fields.push(("firstMessage".into(), v.to_string()));
            }
        }
    }
    if let Some(arr) = data.get("exampleDialogue").and_then(|v| v.as_array()) {
        for item in arr {
            if let Some(v) = item.as_str() {
                fields.push(("exampleDialogue".into(), v.to_string()));
            }
        }
    }
    if let Some(lb) = data.get("lorebook").and_then(|v| v.as_object()) {
        for (_, entry) in lb {
            if let Some(v) = entry.get("content").and_then(|v| v.as_str()) {
                fields.push(("lorebook".into(), v.to_string()));
            }
        }
    }
    let mut seen: HashMap<String, String> = HashMap::new();
    let mut reported: HashSet<String> = HashSet::new();
    for (label, text) in fields {
        for block in collect_long_blocks(&text, 120) {
            if let Some(prev) = seen.get(&block) {
                if prev != &label {
                    let msg = format!(
                        "один и тот же длинный абзац повторяется в полях {} и {}",
                        prev, label
                    );
                    if reported.insert(msg.clone()) {
                        errs.push(msg);
                        break;
                    }
                }
            } else {
                seen.insert(block, label.clone());
            }
        }
    }

    errs
}
