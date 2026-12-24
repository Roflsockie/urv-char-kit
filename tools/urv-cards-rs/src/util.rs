use serde::{Deserialize, Serialize};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36";

pub fn now_ms() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as i64)
        .unwrap_or(0)
}

/// Cards directory: env URV_CARDS_DIR, else sibling of the exe folder's parent
/// (exe in ...\URV Cards\, cards in ...\Cards), else next to the exe.
pub fn cards_dir() -> PathBuf {
    if let Ok(v) = std::env::var("URV_CARDS_DIR") {
        let p = PathBuf::from(v);
        if !p.as_os_str().is_empty() {
            return p;
        }
    }
    let exe = std::env::current_exe().unwrap_or_else(|_| PathBuf::from("urv-cards.exe"));
    let exe_dir = exe.parent().map(|p| p.to_path_buf()).unwrap_or_else(|| PathBuf::from("."));
    let name = exe_dir
        .file_name()
        .map(|s| s.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    if let Some(parent) = exe_dir.parent() {
        if name == "urv cards"
            || parent.join("Cards").is_dir()
            || parent.join("keys").is_dir()
            || parent.join("input").is_dir()
        {
            return parent.join("Cards");
        }
    }
    exe_dir.join("Cards")
}

pub fn sources_dir(cards: &Path) -> PathBuf {
    cards.join("sources")
}

pub fn forks_dir(cards: &Path) -> PathBuf {
    cards.join("forks")
}

pub fn forks_list_path(cards: &Path) -> PathBuf {
    forks_dir(cards).join("forks.json")
}

pub fn cache_dir(cards: &Path) -> PathBuf {
    cards.join("cache").join("covers")
}

pub fn settings_path() -> PathBuf {
    let base = std::env::var("LOCALAPPDATA")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(PathBuf::from)
        .or_else(|| std::env::var("HOME").ok().map(|h| PathBuf::from(h).join(".config")))
        .unwrap_or_else(|| PathBuf::from("."));
    base.join("URV Cards").join("settings.json")
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Settings {
    #[serde(default)]
    pub deepl_key: String,
    #[serde(default = "default_lang")]
    pub target_language: String,
    #[serde(default = "default_method")]
    pub translation_method: String,
    #[serde(default)]
    pub window_size: Option<[f32; 2]>,
    #[serde(default)]
    pub window_maximized: bool,
}

fn default_lang() -> String {
    "Русский".to_string()
}
fn default_method() -> String {
    "deepl".to_string()
}

impl Default for Settings {
    fn default() -> Self {
        Settings {
            deepl_key: String::new(),
            target_language: default_lang(),
            translation_method: default_method(),
            window_size: None,
            window_maximized: false,
        }
    }
}

fn read_key_file(cards: &Path) -> String {
    let candidates = [
        cards.parent().map(|p| p.join("keys").join("deepL.txt")),
        cards.parent().map(|p| p.join("keys").join("deepl.txt")),
    ];
    for c in candidates.into_iter().flatten() {
        if let Ok(text) = fs::read_to_string(&c) {
            let t = text.trim().to_string();
            if !t.is_empty() {
                return t;
            }
        }
    }
    String::new()
}

pub fn load_settings(cards: &Path) -> Settings {
    let path = settings_path();
    let mut settings: Settings = match fs::read_to_string(&path) {
        Ok(s) => serde_json::from_str(&s).unwrap_or_default(),
        Err(_) => Settings::default(),
    };
    if settings.target_language.trim().is_empty() {
        settings.target_language = default_lang();
    }
    if settings.translation_method.trim().is_empty() {
        settings.translation_method = default_method();
    }
    let mut changed = false;
    if settings.deepl_key.trim().is_empty() {
        let key = read_key_file(cards);
        if !key.is_empty() {
            settings.deepl_key = key;
            changed = true;
        }
    }
    if changed || !path.is_file() {
        let _ = save_settings(&settings);
    }
    settings
}

pub fn save_settings(settings: &Settings) -> Result<(), String> {
    let path = settings_path();
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir).map_err(|e| format!("не удалось создать папку настроек: {e}"))?;
    }
    let text = serde_json::to_string_pretty(settings)
        .map_err(|e| format!("ошибка настроек: {e}"))?;
    let tmp = path.with_extension("json.tmp");
    fs::write(&tmp, text).map_err(|e| format!("не удалось записать настройки: {e}"))?;
    fs::rename(&tmp, &path).map_err(|e| format!("не удалось сохранить настройки: {e}"))
}

pub fn effective_key(settings: &Settings, cards: &Path) -> String {
    let k = settings.deepl_key.trim();
    if !k.is_empty() {
        return k.to_string();
    }
    read_key_file(cards)
}

pub fn sanitize_filename(name: &str) -> String {
    let mut out = String::new();
    let mut last_us = false;
    for c in name.chars() {
        if c.is_alphanumeric() || matches!(c, '.' | '-') {
            out.push(c);
            last_us = false;
        } else if c.is_whitespace() || c == '_' {
            if !last_us && !out.is_empty() {
                out.push('_');
                last_us = true;
            }
        } else if !last_us && !out.is_empty() {
            out.push('_');
            last_us = true;
        }
        if out.chars().count() >= 80 {
            break;
        }
    }
    let trimmed = out.trim_matches(|c: char| c == '_' || c == '.' || c == '-').to_string();
    if trimmed.is_empty() {
        "card".to_string()
    } else {
        trimmed
    }
}

pub fn source_stem(source_file: &str) -> String {
    let base = Path::new(source_file)
        .file_stem()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_else(|| source_file.to_string());
    if base.to_lowercase().ends_with("_source") {
        base[..base.len() - 7].to_string()
    } else {
        base
    }
}

pub fn write_json_pretty(path: &Path, value: &serde_json::Value) -> Result<(), String> {
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir).map_err(|e| format!("не удалось создать папку {}: {e}", dir.display()))?;
    }
    let mut text = serde_json::to_string_pretty(value).map_err(|e| format!("ошибка JSON: {e}"))?;
    text.push('\n');
    let tmp = path.with_extension("json.tmp");
    fs::write(&tmp, text).map_err(|e| format!("не удалось записать {}: {e}", path.display()))?;
    fs::rename(&tmp, path).map_err(|e| format!("не удалось сохранить {}: {e}", path.display()))
}

pub fn open_external(target: &str) -> Result<(), String> {
    open::that(target).map_err(|e| format!("не удалось открыть: {e}"))
}

pub fn fnv1a_hex(text: &str) -> String {
    let mut hash: u64 = 0xcbf29ce484222325;
    for b in text.as_bytes() {
        hash ^= *b as u64;
        hash = hash.wrapping_mul(0x100000001b3);
    }
    format!("{:016x}", hash)
}

pub fn ensure_cards_dirs(cards: &Path) {
    let _ = fs::create_dir_all(sources_dir(cards));
    let _ = fs::create_dir_all(forks_dir(cards));
    let _ = fs::create_dir_all(cache_dir(cards));
}
