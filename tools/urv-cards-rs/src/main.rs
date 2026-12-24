#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod app;
mod card;
mod chub;
mod deepl;
mod fork;
mod theme;
mod util;
mod widgets;

use card::{check_card, has_cyrillic, map_chub_to_urv, set_reminder, REF, REQUIRED_KEYS};
use serde_json::{json, Value};
use std::path::PathBuf;

fn usage() {
    println!(
        "URV Cards (Rust)\n\n\
         Запуск без аргументов: окно приложения.\n\
         --selftest              внутренние проверки без сети\n\
         --check [папка]         проверить карточки в папке (по умолчанию Cards\\forks)\n\
         --import <ссылка>       импорт карточки с Chub в Cards\\sources\n\
         --fork <источник>       сделать форк (конвертация, DeepL, напоминание, проверка)\n\
         --list                  список исходников и форков\n\
         --help                  эта справка\n\
         Папка карточек: переменная URV_CARDS_DIR или E:\\...\\URV AI projects\\Cards"
    );
}

fn selftest() -> i32 {
    let mut failed = 0usize;
    macro_rules! ok {
        ($cond:expr, $name:expr) => {
            if $cond {
                println!("ok   {}", $name);
            } else {
                println!("FAIL {}", $name);
                failed += 1;
            }
        };
    }

    ok!(REF.chars().count() == 194, "REF длина 194");
    ok!(
        REF == "Формат: *действия* курсивом, речь — через тире «...». Мысль — всегда одной строкой: ```он смотрит, пусть смотрит``` — бэктики вплотную к тексту, переносов внутри нет. Каомодзи — на новой строке.",
        "REF совпадает с RULES.md"
    );

    let personality = "Hero is a quiet and careful person who always helps people around. Hero likes tea, old books and long walks in the evening city park near the river.";
    let source = json!({
        "spec": "chara_card_v2",
        "spec_version": "2.0",
        "data": {
            "name": "Test Hero",
            "avatar": "https://example.org/avatar.webp",
            "description": "Hero lives in a small city near the sea.",
            "personality": personality,
            "scenario": "Hero meets {{user}} at the old gate of the park.",
            "first_mes": "Hello, {{user}}!",
            "alternate_greetings": ["Second greeting for {{char}}."],
            "mes_example": "<START>\n{{user}}: Hi\n{{char}}: Hello.",
            "system_prompt": "[Character(\"Test Hero\")\n{\nName(\"Hero\")\n}",
            "post_history_instructions": "",
            "character_book": {"entries": [{"keys": ["city"], "name": "City", "content": "The city is old and quiet, with many stone bridges over the river."}]},
            "tags": ["Hero", "Test"]
        }
    });
    let converted = map_chub_to_urv(&source).expect("convert");
    let d = converted.get("data").unwrap();
    let keys: Vec<String> = d.as_object().unwrap().keys().cloned().collect();
    ok!(
        keys == REQUIRED_KEYS.iter().map(|s| s.to_string()).collect::<Vec<_>>(),
        "ключи data идут в порядке URV"
    );
    ok!(d["systemPrompt"].as_str() == Some(personality), "шаблон system_prompt отброшен");
    ok!(d["description"] == "Hero lives in a small city near the sea.", "description -> description");
    ok!(d["profile"]["personality"] == "", "profile.personality not duplicated");
    ok!(d["profile"]["scenario"] == "Hero meets {{user}} at the old gate of the park.", "scenario -> profile.scenario");
    ok!(d["firstMessage"].as_array().unwrap().len() == 2, "first_mes + alternate_greetings -> firstMessage");
    ok!(d["exampleDialogue"].as_array().unwrap().len() == 1, "mes_example -> exampleDialogue");
    ok!(d["lorebook"].as_object().unwrap().len() == 1, "character_book -> lorebook");
    ok!(d["userOverride"]["name"] == "" && d["userOverride"]["description"] == "", "userOverride пустой");
    ok!(d["reminderMessage"] == REF, "reminderMessage = REF");
    ok!(d["profile"]["appearance"] == "" && d["profile"]["background"] == "", "пустые поля остались пустыми");

    // Проверка обязательных ошибок.
    let mut good = converted.clone();
    good["data"]["name"] = json!("Тестовый Герой");
    good["data"]["profile"]["name"] = json!("Тестовый Герой");
    good["data"]["tags"] = json!(["Герой", "Тест"]);
    ok!(check_card(&good).is_empty(), "хорошая карточка проходит проверку");

    let mut c = good.clone();
    c["data"]["reminderMessage"] = json!("неверно");
    ok!(check_card(&c).iter().any(|e| e.contains("reminderMessage")), "проверка ловит неверное напоминание");

    let mut c = good.clone();
    c["data"]["description"] = json!("Капитан полиции Чжу Юань и {{user}}.");
    ok!(check_card(&c).is_empty(), "проверка не блокирует слово капитан");

    c["data"]["name"] = json!("Test Hero");
    ok!(check_card(&c).iter().any(|e| e.contains("имя не переведено")), "проверка ловит английское имя");

    let mut c = good.clone();
    c["data"]["systemPrompt"] = json!("[Character(\"Hero\")]\n[Roleplay Rules]\n[Examples]");
    ok!(check_card(&c).iter().any(|e| e.contains("разметка Chub")), "проверка ловит шаблон Chub в systemPrompt");

    let mut c = good.clone();
    c["data"]["systemPrompt"] = json!("Я создал этого бота на Rochat и перенёс сюда.");
    ok!(check_card(&c).iter().any(|e| e.contains("заметка автора")), "проверка ловит заметку Rochat");

    let mut c = good.clone();
    c["data"]["description"] = json!(personality);
    ok!(
        check_card(&c).iter().any(|e| e.contains("повторяется")),
        "проверка ловит дубль абзаца в двух полях"
    );

    let mut c = good.clone();
    c["data"].as_object_mut().unwrap().remove("lorebook");
    ok!(check_card(&c).iter().any(|e| e.contains("data.lorebook")), "проверка ловит отсутствие ключа URV");

    let sample = "*{{user}}* says:\n```think```\n\"hi\" <START> _x_ «ok»\n\n[Formatting]";
    let (protected, tokens) = deepl::protect(sample);
    let expected = deepl::expected_of(&protected);
    let restored = deepl::restore(&protected, &expected, &tokens);
    ok!(restored.as_deref() == Some(sample), "защита разметки и восстановление");
    let swapped = protected.replace("\u{27e6}0\u{27e7}", "\u{27e6}X\u{27e7}").replace("\u{27e6}1\u{27e7}", "\u{27e6}0\u{27e7}").replace("\u{27e6}X\u{27e7}", "\u{27e6}1\u{27e7}");
    ok!(deepl::restore(&swapped, &expected, &tokens).is_none(), "сбой токенов ловится");

    // Настоящая инструкция system_prompt сохраняется.
    let mut s2 = source.clone();
    s2["data"]["system_prompt"] = json!("You are {{char}}. Speak in third person present tense. Never describe {{user}} actions.");
    let converted2 = map_chub_to_urv(&s2).expect("convert2");
    ok!(
        converted2["data"]["systemPrompt"].as_str().unwrap().starts_with("You are {{char}}."),
        "настоящая инструкция system_prompt сохраняется"
    );

    let mut s3 = source.clone();
    s3["data"]["description"] = json!("Short bio.\n\n6 Greetings:\n\n1. Hi\n\nNotes: author text");
    let converted3 = map_chub_to_urv(&s3).expect("convert3");
    ok!(converted3["data"]["description"] == "Short bio.", "greetings and notes stripped from description");

    if failed == 0 {
        println!("\nSELFTEST OK");
        0
    } else {
        println!("\nSELFTEST FAILED: {}", failed);
        1
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let cards = util::cards_dir();
    if args.is_empty() {
        if let Err(e) = app::run(cards) {
            eprintln!("Ошибка запуска окна: {}", e);
            std::process::exit(1);
        }
        return;
    }

    match args[0].as_str() {
        "--help" | "-h" => usage(),
        "--selftest" => std::process::exit(selftest()),
        "--list" => {
            let sources = fork::load_sources(&cards);
            println!("Исходники ({}):", sources.len());
            for s in sources {
                println!("  {} — {}", s.file, s.name);
            }
            let cat = fork::load_catalog(&cards);
            println!("Форки ({}):", cat.len());
            for c in cat {
                println!("  {} — {} [{}]", c.file, c.name, c.labels.join(", "));
            }
        }
        "--check" => {
            let dir = args
                .get(1)
                .map(PathBuf::from)
                .unwrap_or_else(|| cards.join("forks"));
            let results = fork::check_dir(&dir);
            let mut bad = 0usize;
            for (name, errs) in &results {
                if errs.is_empty() {
                    println!("{}: OK", name);
                } else {
                    bad += 1;
                    println!("{}: ОШИБКИ", name);
                    for e in errs {
                        println!("  - {}", e);
                    }
                }
            }
            println!("\nПроверено файлов: {}, с ошибками: {}", results.len(), bad);
            std::process::exit(if bad == 0 { 0 } else { 1 });
        }
        "--import" => {
            let link = match args.get(1) {
                Some(l) => l,
                None => {
                    eprintln!("Укажите ссылку: --import <ссылка Chub>");
                    std::process::exit(2);
                }
            };
            match chub::import_chub(&cards, link) {
                Ok(res) => {
                    println!("Импортировано: {}", res.path.display());
                    println!("Название: {}", res.title);
                }
                Err(e) => {
                    eprintln!("Ошибка импорта: {}", e);
                    std::process::exit(1);
                }
            }
        }
        "--fork" => {
            let arg = match args.get(1) {
                Some(a) => a,
                None => {
                    eprintln!("Укажите источник: --fork <файл или имя>");
                    std::process::exit(2);
                }
            };
            let source_path = match fork::resolve_source_path(&cards, arg) {
                Ok(p) => p,
                Err(e) => {
                    eprintln!("{}", e);
                    std::process::exit(1);
                }
            };
            let settings = util::load_settings(&cards);
            match fork::run_fork(&cards, &source_path, &settings) {
                Ok(r) => {
                    if r.check.is_empty() {
                        println!("Форк готов: {}", r.written);
                        println!("Название: {}", r.title);
                        println!("Источник: {}", r.source);
                        println!("Переведено знаков: {}", r.chars);
                        println!("Проверка: OK");
                    } else {
                        eprintln!("Форк записан, но проверка нашла ошибки:");
                        for e in &r.check {
                            eprintln!("  - {}", e);
                        }
                        std::process::exit(1);
                    }
                }
                Err(e) => {
                    eprintln!("{}", e);
                    std::process::exit(1);
                }
            }
        }
        other => {
            eprintln!("Неизвестный аргумент: {}", other);
            usage();
            std::process::exit(2);
        }
    }
}

#[allow(dead_code)]
fn _unused() -> bool {
    has_cyrillic("x") || set_reminder(&mut Value::Null)
}
