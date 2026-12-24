use regex::Regex;
use serde_json::Value;
use std::time::Duration;

fn base_for(key: &str) -> &'static str {
    if key.ends_with(":fx") {
        "https://api-free.deepl.com"
    } else {
        "https://api.deepl.com"
    }
}

fn agent() -> ureq::Agent {
    ureq::AgentBuilder::new()
        .timeout_connect(Duration::from_secs(15))
        .timeout_read(Duration::from_secs(40))
        .timeout_write(Duration::from_secs(20))
        .build()
}

fn percent_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len() * 3);
    for b in s.as_bytes() {
        let c = *b as char;
        if c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.' | '~') {
            out.push(c);
        } else {
            out.push_str(&format!("%{:02X}", b));
        }
    }
    out
}

fn http_error_text(err: ureq::Error) -> String {
    match err {
        ureq::Error::Status(code, resp) => {
            let body = resp.into_string().unwrap_or_default();
            let msg = serde_json::from_str::<Value>(&body)
                .ok()
                .and_then(|v| v.get("message").and_then(|m| m.as_str()).map(|s| s.to_string()))
                .unwrap_or_else(|| body.chars().take(160).collect());
            if msg.trim().is_empty() {
                format!("DeepL HTTP {}", code)
            } else {
                format!("DeepL HTTP {}: {}", code, msg.trim())
            }
        }
        ureq::Error::Transport(t) => format!("сеть DeepL: {}", t),
    }
}

/// Расход знаков DeepL: только GET /v2/usage, без перевода.
pub fn usage(key: &str) -> Result<(u64, u64), String> {
    let k = key.trim();
    if k.is_empty() {
        return Err("ключ DeepL не задан".to_string());
    }
    let url = format!("{}/v2/usage", base_for(k));
    let resp = agent()
        .get(&url)
        .set("Authorization", &format!("DeepL-Auth-Key {}", k))
        .call()
        .map_err(http_error_text)?;
    let body: Value = resp.into_json().map_err(|e| format!("ответ DeepL: {}", e))?;
    let used = body.get("character_count").and_then(|v| v.as_u64()).unwrap_or(0);
    let limit = body.get("character_limit").and_then(|v| v.as_u64()).unwrap_or(0);
    Ok((used, limit))
}

#[allow(dead_code)]
pub fn check_key(key: &str) -> Result<String, String> {
    let (used, limit) = usage(key)?;
    Ok(format!("Ключ DeepL работает. Использовано {} из {} знаков.", used, limit))
}

fn _deepl_translate(text: &str, target_lang: &str, key: &str) -> Result<String, String> {
    let url = format!("{}/v2/translate", base_for(key));
    let body = format!(
        "text={}&target_lang={}&preserve_formatting=1",
        percent_encode(text),
        percent_encode(target_lang)
    );
    let resp = agent()
        .post(&url)
        .set("Authorization", &format!("DeepL-Auth-Key {}", key))
        .set("Content-Type", "application/x-www-form-urlencoded")
        .send_string(&body)
        .map_err(http_error_text)?;
    let json: Value = resp.into_json().map_err(|e| format!("ответ DeepL: {}", e))?;
    json.get("translations")
        .and_then(|v| v.as_array())
        .and_then(|a| a.first())
        .and_then(|t| t.get("text"))
        .and_then(|t| t.as_str())
        .map(|s| s.to_string())
        .ok_or_else(|| "DeepL вернул ответ без перевода".to_string())
}

fn protect_with(re: &Regex, text: &str, tokens: &mut Vec<String>, out: &mut String) {
    let mut cursor = 0usize;
    for m in re.find_iter(text) {
        if m.start() < cursor {
            continue;
        }
        out.push_str(&text[cursor..m.start()]);
        let idx = tokens.len();
        tokens.push(m.as_str().to_string());
        out.push_str(&format!("\u{27e6}{}\u{27e7}", idx));
        cursor = m.end();
    }
    if cursor < text.len() {
        out.push_str(&text[cursor..]);
    }
}

/// Защита фиксированной разметки от DeepL: {{user}}, блоки кода, звёздочки, переносы строк.
pub fn protect(text: &str) -> (String, Vec<String>) {
    let fenced = Regex::new(r"(?s)```.*?```").unwrap();
    let rest = Regex::new(
        r"\{\{[^}]*\}\}|\{[^}\n]*\}|<[^>\n]+>|\[[^\]\n]{1,100}\]|`[^`\n]*`|(?:https?://|mailto:)\S+|\([^\w()\n]{1,40}\)|\*|«|»|_|\n+|^[ \t]+|[ \t]+$",
    )
    .unwrap();
    // Даём rest-паттерну multi-line поведение для ^ и $.
    let rest = regex::RegexBuilder::new(rest.as_str())
        .multi_line(true)
        .build()
        .unwrap();
    let mut tokens: Vec<String> = Vec::new();
    let mut after_fenced = String::new();
    protect_with(&fenced, text, &mut tokens, &mut after_fenced);
    let mut out = String::new();
    protect_with(&rest, &after_fenced, &mut tokens, &mut out);
    (out, tokens)
}

pub fn expected_of(text: &str) -> Vec<usize> {
    let token_re = Regex::new(r"\u{27e6}(\d+)\u{27e7}").unwrap();
    token_re
        .captures_iter(text)
        .filter_map(|c| c.get(1).and_then(|m| m.as_str().parse::<usize>().ok()))
        .collect()
}

pub fn restore(text: &str, expected: &[usize], tokens: &[String]) -> Option<String> {
    let found = expected_of(text);
    if found != expected {
        return None;
    }
    let mut result = text.to_string();
    for n in expected {
        let pat = format!("\u{27e6}{}\u{27e7}", n);
        let val = tokens.get(*n)?;
        result = result.replacen(&pat, val, 1);
    }
    Some(result)
}

fn split_chunks(text: &str, sep: &str, limit: usize) -> Vec<String> {
    let parts: Vec<&str> = text.split(sep).collect();
    let mut chunks: Vec<String> = Vec::new();
    let mut cur = String::new();
    for part in parts {
        if !cur.is_empty() && cur.chars().count() + sep.chars().count() + part.chars().count() > limit {
            chunks.push(cur);
            cur = part.to_string();
        } else if cur.is_empty() {
            cur = part.to_string();
        } else {
            cur.push_str(sep);
            cur.push_str(part);
        }
    }
    if !cur.is_empty() {
        chunks.push(cur);
    }
    chunks
}

fn try_translate(
    text: &str,
    target_lang: &str,
    key: &str,
    sep: &str,
    limit: usize,
) -> Result<String, String> {
    let chunks = split_chunks(text, sep, limit);
    let mut out_parts: Vec<String> = Vec::new();
    for chunk in chunks {
        let (protected, tokens) = protect(&chunk);
        let expected = expected_of(&protected);
        let translated = _deepl_translate(&protected, target_lang, key)?;
        let restored = restore(&translated, &expected, &tokens)
            .ok_or_else(|| "DeepL нарушил разметку (токены не совпали)".to_string())?;
        out_parts.push(restored);
    }
    Ok(out_parts.join(sep))
}

pub fn translate_text(text: &str, target_lang: &str, key: &str) -> Result<String, String> {
    if text.trim().is_empty() {
        return Ok(text.to_string());
    }
    let mut last_err = String::from("перевод не удался");
    for (sep, limit) in [("\n\n", 3000usize), ("\n", 1000usize)] {
        match try_translate(text, target_lang, key, sep, limit) {
            Ok(t) => return Ok(t),
            Err(e) => last_err = e,
        }
    }
    Err(last_err)
}

pub struct Report {
    pub fields_sent: usize,
    pub fields_translated: usize,
    pub chars: usize,
}

fn translate_opt(value: &mut Value, path: &str, lang: &str, key: &str, rep: &mut Report) -> Result<(), String> {
    if let Some(s) = value.as_str() {
        if s.trim().is_empty() {
            return Ok(());
        }
        let original = s.to_string();
        rep.fields_sent += 1;
        rep.chars += original.chars().count();
        let translated = translate_text(&original, lang, key)
            .map_err(|e| format!("поле {}: {}", path, e))?;
        *value = Value::String(translated);
        rep.fields_translated += 1;
    }
    Ok(())
}

/// Перевод URV-карточки через DeepL: текст, имя, теги. id и avatar не трогаем.
pub fn translate_card(card: &Value, key: &str) -> Result<(Value, Report), String> {
    let lang = "RU";
    let mut out = card.clone();
    let mut rep = Report {
        fields_sent: 0,
        fields_translated: 0,
        chars: 0,
    };
    let data = out
        .get_mut("data")
        .and_then(|d| d.as_object_mut())
        .ok_or_else(|| "в карточке нет объекта data".to_string())?;

    if let Some(v) = data.get_mut("name") {
        translate_opt(v, "name", lang, key, &mut rep)?;
    }
    let new_name = data.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();

    if let Some(v) = data.get_mut("description") {
        translate_opt(v, "description", lang, key, &mut rep)?;
    }
    if let Some(v) = data.get_mut("systemPrompt") {
        translate_opt(v, "systemPrompt", lang, key, &mut rep)?;
    }
    if let Some(v) = data.get_mut("systemNoteDesc") {
        translate_opt(v, "systemNoteDesc", lang, key, &mut rep)?;
    }

    if let Some(profile) = data.get_mut("profile").and_then(|p| p.as_object_mut()) {
        if !new_name.is_empty() {
            profile.insert("name".into(), Value::String(new_name));
        }
        for k in ["appearance", "personality", "background", "scenario", "systemNote"] {
            if let Some(v) = profile.get_mut(k) {
                translate_opt(v, &format!("profile.{}", k), lang, key, &mut rep)?;
            }
        }
    }

    if let Some(Value::Array(items)) = data.get_mut("firstMessage") {
        for (i, item) in items.iter_mut().enumerate() {
            translate_opt(item, &format!("firstMessage[{}]", i), lang, key, &mut rep)?;
        }
    }
    if let Some(Value::Array(items)) = data.get_mut("exampleDialogue") {
        for (i, item) in items.iter_mut().enumerate() {
            translate_opt(item, &format!("exampleDialogue[{}]", i), lang, key, &mut rep)?;
        }
    }
    if let Some(lb) = data.get_mut("lorebook").and_then(|v| v.as_object_mut()) {
        for (ek, entry) in lb.iter_mut() {
            if let Some(content) = entry.get_mut("content") {
                translate_opt(content, &format!("lorebook.{}.content", ek), lang, key, &mut rep)?;
            }
        }
    }
    if let Some(Value::Array(tags)) = data.get_mut("tags") {
        for (i, tag) in tags.iter_mut().enumerate() {
            translate_opt(tag, &format!("tags[{}]", i), lang, key, &mut rep)?;
        }
    }

    Ok((out, rep))
}
