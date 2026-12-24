use crate::util::{now_ms, sanitize_filename, sources_dir, write_json_pretty, UA};
use serde_json::{json, Map, Value};
use std::path::{Path, PathBuf};
use std::time::Duration;

fn agent() -> ureq::Agent {
    ureq::AgentBuilder::new()
        .timeout_connect(Duration::from_secs(15))
        .timeout_read(Duration::from_secs(40))
        .build()
}

/// Принимает https://chub.ai/characters/<path>, URL с query или просто <creator>/<slug>.
pub fn parse_link(raw: &str) -> Result<String, String> {
    let mut s = raw.trim().to_string();
    if s.is_empty() {
        return Err("Вставьте ссылку на персонажа Chub: https://chub.ai/characters/<creator>/<slug> или <creator>/<slug>.".to_string());
    }
    if s.contains("://") {
        let lower = s.to_lowercase();
        let after_scheme = lower.split("://").nth(1).unwrap_or("");
        let host = after_scheme.split('/').next().unwrap_or("");
        if host != "chub.ai" && host != "www.chub.ai" && host != "gateway.chub.ai" {
            return Err("Неверная ссылка: нужен сайт chub.ai (https://chub.ai/characters/...).".to_string());
        }
        let marker = "/characters/";
        let pos = s.to_lowercase().find(marker);
        let path = match pos {
            Some(p) => s[p + marker.len()..].to_string(),
            None => return Err("Неверная ссылка Chub: нет части /characters/<creator>/<slug>.".to_string()),
        };
        s = path;
    }
    if let Some(idx) = s.find(['?', '#']) {
        s.truncate(idx);
    }
    let path = s.trim_matches('/').to_string();
    let parts: Vec<&str> = path.split('/').collect();
    if parts.len() < 2 || parts.iter().any(|p| p.is_empty()) {
        return Err("Неверная ссылка Chub. Нужна ссылка вида https://chub.ai/characters/<creator>/<slug> или <creator>/<slug>.".to_string());
    }
    let ok = parts
        .iter()
        .all(|p| p.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.')));
    if !ok {
        return Err("Неверная ссылка Chub: в пути есть недопустимые символы.".to_string());
    }
    Ok(path)
}

fn nonempty_str(v: Option<&Value>) -> String {
    v.and_then(|x| x.as_str())
        .map(|s| s.replace("\r\n", "\n").replace('\r', "\n"))
        .map(|s| s.trim().to_string())
        .unwrap_or_default()
}

pub struct Imported {
    pub path: PathBuf,
    pub title: String,
}

pub fn import_chub(cards: &Path, raw_link: &str) -> Result<Imported, String> {
    let path = parse_link(raw_link)?;
    let url = format!("https://gateway.chub.ai/api/characters/{}?full=true", path);
    let resp = agent()
        .get(&url)
        .set("User-Agent", UA)
        .set("Referer", "https://chub.ai/")
        .set("Accept", "application/json")
        .call()
        .map_err(|e| match e {
            ureq::Error::Status(code, _) => {
                if code == 404 {
                    "Карточка не найдена на Chub (404). Проверьте ссылку.".to_string()
                } else {
                    format!("Chub вернул ошибку HTTP {}. Проверьте ссылку или сеть.", code)
                }
            }
            ureq::Error::Transport(t) => format!("Не удалось скачать карточку с Chub: {}", t),
        })?;
    let text = resp
        .into_string()
        .map_err(|e| format!("Не удалось прочитать ответ Chub: {}", e))?;
    let root: Value = serde_json::from_str(&text)
        .map_err(|_| "Chub вернул не карточку (не JSON). Проверьте ссылку.".to_string())?;
    if let Some(err) = root.get("errors") {
        if !err.is_null() && err.as_str().map(|s| !s.trim().is_empty()).unwrap_or(true) {
            return Err("Chub сообщил об ошибке: карточка не найдена или закрыта.".to_string());
        }
    }
    let node = root
        .get("node")
        .and_then(|v| v.as_object())
        .ok_or_else(|| "Карточка не найдена на Chub. Проверьте ссылку.".to_string())?;
    let def = node
        .get("definition")
        .and_then(|v| v.as_object())
        .ok_or_else(|| "Chub не вернул данные карточки (definition).".to_string())?;

    let title = {
        let a = nonempty_str(node.get("name"));
        if a.is_empty() {
            let b = nonempty_str(def.get("name"));
            if b.is_empty() {
                path.split('/').last().unwrap_or("card").to_string()
            } else {
                b
            }
        } else {
            a
        }
    };
    let creator = path.split('/').next().unwrap_or("").to_string();

    let name = {
        let a = nonempty_str(def.get("name"));
        if a.is_empty() { title.clone() } else { a }
    };
    let description = {
        let a = nonempty_str(def.get("description"));
        if a.is_empty() { nonempty_str(node.get("description")) } else { a }
    };
    let personality = {
        let a = nonempty_str(def.get("personality"));
        if a.is_empty() { nonempty_str(def.get("tavern_personality")) } else { a }
    };
    let scenario = nonempty_str(def.get("scenario"));
    let first_mes = {
        let a = nonempty_str(def.get("first_message"));
        if a.is_empty() { nonempty_str(def.get("first_mes")) } else { a }
    };
    let mes_example = {
        let a = nonempty_str(def.get("example_dialogs"));
        if a.is_empty() { nonempty_str(def.get("mes_example")) } else { a }
    };
    let system_prompt = nonempty_str(def.get("system_prompt"));
    let post_history = nonempty_str(def.get("post_history_instructions"));

    let alternate_greetings: Vec<Value> = def
        .get("alternate_greetings")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_str())
                .map(|s| s.trim())
                .filter(|s| !s.is_empty())
                .map(|s| json!(s))
                .collect()
        })
        .unwrap_or_default();

    let tags: Vec<Value> = node
        .get("topics")
        .or_else(|| node.get("tags"))
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| {
                    x.as_str().map(|s| s.trim().to_string()).or_else(|| {
                        x.get("name").and_then(|n| n.as_str()).map(|s| s.trim().to_string())
                    })
                })
                .filter(|s| !s.is_empty())
                .map(|s| json!(s))
                .collect()
        })
        .unwrap_or_default();

    let character_book = def
        .get("character_book")
        .filter(|v| v.is_object())
        .or_else(|| def.get("embedded_lorebook").filter(|v| v.is_object()))
        .cloned()
        .unwrap_or(Value::Null);

    let avatar = {
        let a = nonempty_str(def.get("avatar"));
        if a.starts_with("http") {
            if a.ends_with('/') { format!("{}avatar.webp", a) } else { a }
        } else {
            let b = nonempty_str(node.get("avatar_url"));
            if b.starts_with("http") {
                if b.ends_with('/') { format!("{}avatar.webp", b) } else { b }
            } else {
                format!("https://avatars.charhub.io/avatars/{}/avatar.webp", path)
            }
        }
    };

    let canonical_url = format!("https://chub.ai/characters/{}", path);

    let mut data = Map::new();
    data.insert("name".into(), json!(name));
    data.insert("description".into(), json!(description));
    data.insert("personality".into(), json!(personality));
    data.insert("scenario".into(), json!(scenario));
    data.insert("first_mes".into(), json!(first_mes));
    data.insert("mes_example".into(), json!(mes_example));
    data.insert("system_prompt".into(), json!(system_prompt));
    data.insert("post_history_instructions".into(), json!(post_history));
    data.insert("alternate_greetings".into(), Value::Array(alternate_greetings));
    data.insert("character_book".into(), character_book);
    data.insert("tags".into(), Value::Array(tags));
    data.insert("creator".into(), json!(creator));
    data.insert("avatar".into(), json!(avatar));
    data.insert("character_version".into(), json!(""));
    data.insert(
        "extensions".into(),
        json!({"urv": {"source_url": canonical_url, "imported_at": now_ms()}}),
    );

    let card = json!({
        "spec": "chara_card_v2",
        "spec_version": "2.0",
        "data": Value::Object(data),
    });

    let dir = sources_dir(cards);
    let stem = sanitize_filename(&title);
    let file_name = format!("{}_Source.json", stem);
    let out_path = dir.join(&file_name);
    write_json_pretty(&out_path, &card)?;
    Ok(Imported { path: out_path, title })
}

pub fn source_url_fallback(file_name: &str) -> &'static str {
    let lower = file_name.to_lowercase();
    if lower == "cassie_source.json" {
        "https://chub.ai/characters/Anonymous/cassie-dog-girl-classmate-in-heat-fad091ac29df"
    } else if lower == "yoshiko_momioka_source.json" {
        "https://chub.ai/characters/robertogomes921/mrs-momioka-807a0088f054"
    } else if lower == "veronica_train_source.json" {
        "https://chub.ai/characters/nicholascs/veronica-wants-to-get-molested-on-the-train-d1140389"
    } else if lower == "evelyn_subway_source.json" {
        "https://chub.ai/characters/Anonymous/evelyn-the-girl-on-the-subway-372e554c9e58"
    } else if lower == "the_groper_source.json" {
        "https://chub.ai/characters/jensationallift/the-groper-345a0c77a4e1"
    } else {
        ""
    }
}

pub fn source_url_of(source_path: &Path, card: &Value) -> String {
    let from_ext = card
        .get("data")
        .and_then(|d| d.get("extensions"))
        .and_then(|e| e.get("urv"))
        .and_then(|u| u.get("source_url"))
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty());
    if let Some(u) = from_ext {
        return u;
    }
    let from_data = card
        .get("data")
        .and_then(|d| d.get("source_url"))
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty());
    if let Some(u) = from_data {
        return u;
    }
    let fname = source_path
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_default();
    source_url_fallback(&fname).to_string()
}

pub fn fork_output_name(source_file: &str) -> String {
    let stem = crate::util::source_stem(source_file);
    format!("{}.json", sanitize_filename(&format!("{}_RU", stem)))
}
