use crate::card::{check_card, has_cyrillic, map_chub_to_urv, set_reminder, REF};
use crate::chub::{fork_output_name, source_url_of};
use crate::deepl;
use crate::util::{forks_dir, forks_list_path, sources_dir};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ForkEntry {
    pub file: String,
    #[serde(default)]
    pub title: String,
    #[serde(default)]
    pub source: String,
    #[serde(default)]
    pub source_language: String,
}

pub fn read_forks_list(cards: &Path) -> Vec<ForkEntry> {
    let path = forks_list_path(cards);
    let text = match fs::read_to_string(&path) {
        Ok(t) => t,
        Err(_) => return Vec::new(),
    };
    let value: Value = match serde_json::from_str(&text) {
        Ok(v) => v,
        Err(_) => return Vec::new(),
    };
    if let Some(arr) = value.get("forks").and_then(|v| v.as_array()) {
        return arr
            .iter()
            .filter_map(|v| serde_json::from_value::<ForkEntry>(v.clone()).ok())
            .collect();
    }
    if let Some(arr) = value.as_array() {
        return arr
            .iter()
            .filter_map(|v| serde_json::from_value::<ForkEntry>(v.clone()).ok())
            .collect();
    }
    Vec::new()
}

pub fn write_forks_list(cards: &Path, entries: &[ForkEntry]) -> Result<(), String> {
    let dir = forks_dir(cards);
    fs::create_dir_all(&dir).map_err(|e| format!("не удалось создать папку forks: {e}"))?;
    let value = serde_json::json!({ "forks": entries });
    crate::util::write_json_pretty(&forks_list_path(cards), &value)
}

pub struct ForkResult {
    pub written: String,
    pub title: String,
    pub source: String,
    pub check: Vec<String>,
    pub chars: usize,
}

pub fn resolve_source_path(cards: &Path, arg: &str) -> Result<PathBuf, String> {
    let direct = PathBuf::from(arg);
    if direct.is_file() {
        return Ok(direct);
    }
    let dir = sources_dir(cards);
    for cand in [
        dir.join(arg),
        dir.join(format!("{}.json", arg)),
        dir.join(format!("{}_Source.json", arg)),
    ] {
        if cand.is_file() {
            return Ok(cand);
        }
    }
    Err(format!("Исходная карточка не найдена: {}", arg))
}

/// Форк: конвертация -> DeepL (только) -> напоминание -> проверка -> запись.
/// При любой ошибке ничего не пишет.
pub fn run_fork(
    cards: &Path,
    source_path: &Path,
    settings: &crate::util::Settings,
) -> Result<ForkResult, String> {
    let text = fs::read_to_string(source_path)
        .map_err(|e| format!("не удалось прочитать источник {}: {}", source_path.display(), e))?;
    let source: Value = serde_json::from_str(&text)
        .map_err(|e| format!("источник не JSON: {}", e))?;
    if !source.get("data").map(|d| d.is_object()).unwrap_or(false) {
        return Err("источник должен быть карточкой Chub chara_card_v2 (нет объекта data)".to_string());
    }

    let key = crate::util::effective_key(settings, cards);
    if key.is_empty() {
        return Err("DeepL: ключ не задан. Укажите ключ в «Настройках». Форк остановлен, файлы не записаны.".to_string());
    }
    if let Err(e) = deepl::check_key(&key) {
        return Err(format!("DeepL: проверка ключа не прошла ({}). Форк остановлен, файлы не записаны.", e));
    }

    let converted = map_chub_to_urv(&source).map_err(|e| format!("Ошибка конвертации: {}. Форк остановлен, файлы не записаны.", e))?;
    let (mut card, rep) = deepl::translate_card(&converted, &key)
        .map_err(|e| format!("Перевод DeepL не удался: {}. Форк остановлен, файлы не записаны.", e))?;
    set_reminder(&mut card);

    let errs = check_card(&card);
    if !errs.is_empty() {
        return Err(format!(
            "Проверка карточки не пройдена: {}. Форк остановлен, файлы не записаны.",
            errs.join("; ")
        ));
    }

    let source_url = source_url_of(source_path, &source);
    if source_url.is_empty() {
        return Err("В источнике нет ссылки на Chub. Форк остановлен, файлы не записаны.".to_string());
    }

    let source_file = source_path
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_default();
    let out_name = fork_output_name(&source_file);
    let dir = forks_dir(cards);
    let out_path = dir.join(&out_name);

    let mut entries = read_forks_list(cards);
    if out_path.exists() || entries.iter().any(|e| e.file == out_name) {
        return Err(format!("Форк {} уже есть в каталоге. Файл не перезаписан.", out_name));
    }

    let title = card
        .get("data")
        .and_then(|d| d.get("name"))
        .and_then(|v| v.as_str())
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| crate::util::source_stem(&source_file));

    fs::create_dir_all(&dir).map_err(|e| format!("не удалось создать папку forks: {e}"))?;
    crate::util::write_json_pretty(&out_path, &card)?;

    entries.push(ForkEntry {
        file: out_name.clone(),
        title: title.clone(),
        source: source_url.clone(),
        source_language: "EN".to_string(),
    });
    if let Err(e) = write_forks_list(cards, &entries) {
        let _ = fs::remove_file(&out_path);
        return Err(format!("Не удалось обновить forks.json: {}. Файл форка удалён.", e));
    }

    let final_errs = match fs::read_to_string(&out_path)
        .ok()
        .and_then(|t| serde_json::from_str::<Value>(&t).ok())
    {
        Some(card2) => check_card(&card2),
        None => vec!["не удалось перечитать записанный файл".to_string()],
    };
    Ok(ForkResult {
        written: format!("forks/{}", out_name),
        title,
        source: source_url,
        check: final_errs,
        chars: rep.chars,
    })
}

/// Удалить форк: файл и запись в forks.json. Возвращает имя файла.
pub fn delete_fork(cards: &Path, file: &str) -> Result<(), String> {
    let raw = Path::new(file)
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_default();
    if raw.is_empty() || !raw.to_lowercase().ends_with(".json") || raw.eq_ignore_ascii_case("forks.json") {
        return Err("неверный файл форка".to_string());
    }
    let path = forks_dir(cards).join(&raw);
    if path.is_file() {
        fs::remove_file(&path).map_err(|e| format!("не удалось удалить {}: {}", raw, e))?;
    }
    let mut entries = read_forks_list(cards);
    let before = entries.len();
    entries.retain(|e| e.file != raw);
    if entries.len() != before {
        write_forks_list(cards, &entries)?;
    }
    Ok(())
}

/// Удалить импортированный исходник из Cards/sources.
pub fn delete_source(cards: &Path, file: &str) -> Result<(), String> {
    let raw = Path::new(file)
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_default();
    if raw.is_empty() || !raw.to_lowercase().ends_with(".json") {
        return Err("неверный файл исходника".to_string());
    }
    let path = sources_dir(cards).join(&raw);
    if path.is_file() {
        fs::remove_file(&path).map_err(|e| format!("не удалось удалить {}: {}", raw, e))?;
    }
    Ok(())
}

pub fn check_dir(dir: &Path) -> Vec<(String, Vec<String>)> {
    let mut results = Vec::new();
    let entries = match fs::read_dir(dir) {
        Ok(e) => e,
        Err(_) => return results,
    };
    let mut files: Vec<PathBuf> = entries
        .filter_map(|e| e.ok().map(|x| x.path()))
        .filter(|p| {
            p.extension().map(|e| e.eq_ignore_ascii_case("json")).unwrap_or(false)
                && p.file_name().map(|n| !n.to_string_lossy().eq_ignore_ascii_case("forks.json")).unwrap_or(true)
        })
        .collect();
    files.sort();
    for p in files {
        let name = p.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
        let errs = match fs::read_to_string(&p)
            .ok()
            .and_then(|t| serde_json::from_str::<Value>(&t).ok())
        {
            Some(card) => check_card(&card),
            None => vec!["файл не читается как JSON".to_string()],
        };
        results.push((name, errs));
    }
    results
}

#[derive(Clone)]
pub struct CatalogItem {
    pub file: String,
    pub title: String,
    pub name: String,
    pub source: String,
    pub tags: Vec<String>,
    pub labels: Vec<String>,
    pub avatar_url: String,
    pub path: PathBuf,
}

pub fn load_catalog(cards: &Path) -> Vec<CatalogItem> {
    let dir = forks_dir(cards);
    let mut out = Vec::new();
    for entry in read_forks_list(cards) {
        let path = dir.join(&entry.file);
        let fname = entry.file.clone();
        let title = if entry.title.trim().is_empty() { fname.clone() } else { entry.title.clone() };
        let source = entry.source.clone();
        let mut item = CatalogItem {
            file: fname,
            title: title.clone(),
            name: title.clone(),
            source,
            tags: Vec::new(),
            labels: Vec::new(),
            avatar_url: String::new(),
            path: path.clone(),
        };
        let card = fs::read_to_string(&path)
            .ok()
            .and_then(|t| serde_json::from_str::<Value>(&t).ok());
        if let Some(card) = card {
            let d = card.get("data").cloned().unwrap_or_else(|| serde_json::json!({}));
            let name = d.get("name").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
            if !name.is_empty() {
                item.title = name.clone();
                item.name = name;
            }
            item.avatar_url = d.get("avatar").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
            if let Some(arr) = d.get("tags").and_then(|v| v.as_array()) {
                item.tags = arr.iter().filter_map(|x| x.as_str()).map(|s| s.to_string()).collect();
            }
            let desc = d.get("description").and_then(|v| v.as_str()).unwrap_or("");
            let translated = has_cyrillic(&item.name) || has_cyrillic(desc);
            let rem_ok = d.get("reminderMessage").and_then(|v| v.as_str()) == Some(REF);
            let is_urv = card.get("type").and_then(|v| v.as_str()) == Some("urv-char");

            let mut labels = Vec::new();
            if entry.source_language.eq_ignore_ascii_case("EN") {
                labels.push("источник EN".to_string());
            }
            if translated {
                labels.push("перевод RU".to_string());
            } else {
                labels.push("не переведено".to_string());
            }
            labels.push(if rem_ok { "напоминание есть".to_string() } else { "без напоминания".to_string() });
            if is_urv {
                labels.push("URV v2".to_string());
            } else {
                labels.push("формат: не URV".to_string());
            }
            item.labels = labels;
        } else {
            item.labels = vec!["файл не найден или битый JSON".to_string()];
        }
        out.push(item);
    }
    out
}

#[derive(Clone)]
pub struct SourceItem {
    pub file: String,
    pub name: String,
    pub tags: Vec<String>,
    pub source: String,
    pub avatar_url: String,
    pub path: PathBuf,
}

pub fn load_sources(cards: &Path) -> Vec<SourceItem> {
    let dir = sources_dir(cards);
    let mut out = Vec::new();
    let entries = match fs::read_dir(&dir) {
        Ok(e) => e,
        Err(_) => return out,
    };
    let mut files: Vec<PathBuf> = entries
        .filter_map(|e| e.ok().map(|x| x.path()))
        .filter(|p| {
            p.extension().map(|e| e.eq_ignore_ascii_case("json")).unwrap_or(false)
                && p.file_name()
                    .map(|n| {
                        let s = n.to_string_lossy();
                        !s.starts_with('_') && !s.eq_ignore_ascii_case("forks.json")
                    })
                    .unwrap_or(false)
        })
        .collect();
    files.sort();
    for p in files {
        let fname = p.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
        let card = fs::read_to_string(&p)
            .ok()
            .and_then(|t| serde_json::from_str::<Value>(&t).ok());
        let mut item = SourceItem {
            file: fname.clone(),
            name: crate::util::source_stem(&fname),
            tags: Vec::new(),
            source: String::new(),
            avatar_url: String::new(),
            path: p.clone(),
        };
        if let Some(card) = card {
            let d = card.get("data").cloned().unwrap_or_else(|| serde_json::json!({}));
            let name = d.get("name").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
            if !name.is_empty() {
                item.name = name;
            }
            if let Some(arr) = d.get("tags").or_else(|| d.get("topics")).and_then(|v| v.as_array()) {
                item.tags = arr.iter().filter_map(|x| x.as_str()).map(|s| s.to_string()).collect();
            }
            item.source = source_url_of(&p, &card);
            item.avatar_url = d.get("avatar").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
        }
        out.push(item);
    }
    out
}
