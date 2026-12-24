use crate::card::REF;
use crate::chub;
use crate::deepl;
use crate::fork::{self, CatalogItem, SourceItem};
use crate::util::{
    cache_dir, effective_key, fnv1a_hex, load_settings, open_external, save_settings, sources_dir, Settings, UA,
};
use eframe::egui;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::thread;
use std::time::Duration;

enum BgMsg {
    Catalog(Vec<CatalogItem>),
    Sources(Vec<SourceItem>),
    Cover { url: String, result: Result<CoverData, String> },
    Import(Result<chub::Imported, String>),
    Fork(Result<fork::ForkResult, String>),
    KeyCheck(Result<String, String>),
    Status(String),
}

struct CoverData {
    w: usize,
    h: usize,
    rgba: Vec<u8>,
}

struct CoverState {
    loading: bool,
    tex: Option<egui::TextureHandle>,
    error: Option<String>,
}

#[derive(Clone, Copy, PartialEq)]
enum Tab {
    Catalog,
    Import,
    Settings,
}

#[derive(Clone)]
enum Action {
    OpenSource(String),
    OpenFile(PathBuf),
    Fork(PathBuf),
}

pub struct App {
    cards: PathBuf,
    tab: Tab,
    settings: Settings,
    show_key: bool,
    catalog: Vec<CatalogItem>,
    catalog_loading: bool,
    covers: HashMap<String, CoverState>,
    sources: Vec<SourceItem>,
    sources_loading: bool,
    search: String,
    import_link: String,
    import_busy: bool,
    fork_busy: Option<String>,
    status: String,
    status_error: bool,
    key_check: Option<(bool, String)>,
    tx: Sender<BgMsg>,
    rx: Receiver<BgMsg>,
}

impl App {
    fn new(cc: &eframe::CreationContext<'_>, cards: PathBuf) -> Self {
        let settings = load_settings(&cards);
        let (tx, rx) = channel();
        let mut app = App {
            cards,
            tab: Tab::Catalog,
            settings,
            show_key: false,
            catalog: Vec::new(),
            catalog_loading: false,
            covers: HashMap::new(),
            sources: Vec::new(),
            sources_loading: false,
            search: String::new(),
            import_link: String::new(),
            import_busy: false,
            fork_busy: None,
            status: String::new(),
            status_error: false,
            key_check: None,
            tx,
            rx,
        };
        app.start_catalog(&cc.egui_ctx);
        app.start_sources(&cc.egui_ctx);
        app
    }

    fn set_status(&mut self, text: impl Into<String>, error: bool) {
        self.status = text.into();
        self.status_error = error;
    }

    fn start_catalog(&mut self, ctx: &egui::Context) {
        self.catalog_loading = true;
        let tx = self.tx.clone();
        let cards = self.cards.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let items = fork::load_catalog(&cards);
            let _ = tx.send(BgMsg::Catalog(items));
            ctx.request_repaint();
        });
    }

    fn start_sources(&mut self, ctx: &egui::Context) {
        self.sources_loading = true;
        let tx = self.tx.clone();
        let cards = self.cards.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let items = fork::load_sources(&cards);
            let _ = tx.send(BgMsg::Sources(items));
            ctx.request_repaint();
        });
    }

    fn request_cover(&mut self, url: &str, ctx: &egui::Context) {
        if url.trim().is_empty() || self.covers.contains_key(url) {
            return;
        }
        self.covers.insert(
            url.to_string(),
            CoverState {
                loading: true,
                tex: None,
                error: None,
            },
        );
        let tx = self.tx.clone();
        let cards = self.cards.clone();
        let ctx = ctx.clone();
        let url_owned = url.to_string();
        thread::spawn(move || {
            let result = load_cover(&cards, &url_owned);
            let _ = tx.send(BgMsg::Cover {
                url: url_owned,
                result,
            });
            ctx.request_repaint();
        });
    }

    fn poll_messages(&mut self, ctx: &egui::Context) {
        while let Ok(msg) = self.rx.try_recv() {
            match msg {
                BgMsg::Catalog(items) => {
                    self.catalog = items;
                    self.catalog_loading = false;
                    let urls: Vec<String> = self
                        .catalog
                        .iter()
                        .map(|i| i.avatar_url.clone())
                        .filter(|u| !u.is_empty())
                        .collect();
                    for u in urls {
                        self.request_cover(&u, ctx);
                    }
                }
                BgMsg::Sources(items) => {
                    self.sources = items;
                    self.sources_loading = false;
                }
                BgMsg::Cover { url, result } => match result {
                    Ok(data) => {
                        let image = egui::ColorImage::from_rgba_unmultiplied(
                            [data.w, data.h],
                            &data.rgba,
                        );
                        let tex = ctx.load_texture(&url, image, egui::TextureOptions::LINEAR);
                        self.covers.insert(
                            url,
                            CoverState {
                                loading: false,
                                tex: Some(tex),
                                error: None,
                            },
                        );
                    }
                    Err(e) => {
                        self.covers.insert(
                            url,
                            CoverState {
                                loading: false,
                                tex: None,
                                error: Some(e),
                            },
                        );
                    }
                },
                BgMsg::Import(res) => {
                    self.import_busy = false;
                    match res {
                        Ok(imported) => {
                            self.set_status(
                                format!(
                                    "Карточка импортирована: {}",
                                    imported.path.display()
                                ),
                                false,
                            );
                            self.import_link.clear();
                            self.start_sources(ctx);
                        }
                        Err(e) => self.set_status(e, true),
                    }
                }
                BgMsg::Fork(res) => {
                    self.fork_busy = None;
                    match res {
                        Ok(r) => {
                            let msg = if r.check.is_empty() {
                                format!(
                                    "Форк готов: {} ({}). Проверка пройдена.",
                                    r.title, r.written
                                )
                            } else {
                                format!(
                                    "Форк записан: {}, но проверка нашла ошибки: {}",
                                    r.written,
                                    r.check.join("; ")
                                )
                            };
                            self.set_status(msg, !r.check.is_empty());
                            self.start_catalog(ctx);
                            self.start_sources(ctx);
                        }
                        Err(e) => self.set_status(e, true),
                    }
                }
                BgMsg::KeyCheck(res) => match res {
                    Ok(msg) => {
                        self.key_check = Some((true, msg.clone()));
                        self.set_status(msg, false);
                    }
                    Err(e) => {
                        self.key_check = Some((false, e.clone()));
                        self.set_status(format!("DeepL: {}", e), true);
                    }
                },
                BgMsg::Status(s) => self.set_status(s, true),
            }
        }
    }

    fn handle_action(&mut self, action: Action, ctx: &egui::Context) {
        match action {
            Action::OpenSource(url) => {
                if let Err(e) = open_external(&url) {
                    self.set_status(e, true);
                }
            }
            Action::OpenFile(path) => {
                if let Err(e) = open_external(&path.to_string_lossy()) {
                    self.set_status(e, true);
                }
            }
            Action::Fork(path) => {
                if self.fork_busy.is_some() {
                    return;
                }
                let file_name = path
                    .file_name()
                    .map(|s| s.to_string_lossy().to_string())
                    .unwrap_or_else(|| "карточка".to_string());
                self.fork_busy = Some(file_name.clone());
                self.set_status(format!("Форк: {} — конвертация, перевод DeepL, проверка…", file_name), false);
                let tx = self.tx.clone();
                let cards = self.cards.clone();
                let settings = self.settings.clone();
                let ctx = ctx.clone();
                thread::spawn(move || {
                    let res = fork::run_fork(&cards, &path, &settings);
                    let _ = tx.send(BgMsg::Fork(res));
                    ctx.request_repaint();
                });
            }
        }
    }

    fn catalog_ui(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let mut actions: Vec<Action> = Vec::new();
        ui.horizontal(|ui| {
            ui.heading("Каталог");
            ui.add_space(8.0);
            ui.label(format!("форков: {}", self.catalog.len()));
            ui.add_space(12.0);
            let resp = ui.add(
                egui::TextEdit::singleline(&mut self.search)
                    .hint_text("Поиск по имени…")
                    .desired_width(260.0),
            );
            if resp.changed() {
                ctx.request_repaint();
            }
            if ui.button("Обновить").clicked() {
                self.start_catalog(ctx);
                self.start_sources(ctx);
            }
            if self.catalog_loading {
                ui.spinner();
            }
        });
        ui.separator();

        let query = self.search.trim().to_lowercase();
        let items: Vec<CatalogItem> = self
            .catalog
            .iter()
            .filter(|it| {
                query.is_empty()
                    || it.name.to_lowercase().contains(&query)
                    || it.title.to_lowercase().contains(&query)
            })
            .cloned()
            .collect();

        if items.is_empty() && !self.catalog_loading {
            ui.add_space(24.0);
            ui.vertical_centered(|ui| {
                ui.label(
                    egui::RichText::new(
                        "Форков пока нет. Импортируйте карточку с Chub во вкладке «Импорт с Chub» и нажмите «Форк».",
                    )
                    .weak(),
                );
            });
            return;
        }

        egui::ScrollArea::vertical()
            .auto_shrink([false, false])
            .show(ui, |ui| {
                egui::Grid::new("catalog_grid")
                    .num_columns(3)
                    .spacing([12.0, 12.0])
                    .show(ui, |ui| {
                        for (idx, item) in items.iter().enumerate() {
                            egui::Frame::group(ui.style())
                                .inner_margin(10.0)
                                .show(ui, |ui| {
                                    ui.set_width(290.0);
                                    ui.vertical_centered(|ui| {
                                        if let Some(state) = self.covers.get(&item.avatar_url) {
                                            if let Some(tex) = &state.tex {
                                                let size = egui::vec2(160.0, 210.0);
                                                ui.add(egui::Image::new((tex.id(), size)));
                                            } else if state.loading {
                                                ui.allocate_ui(egui::vec2(160.0, 210.0), |ui| {
                                                    ui.centered_and_justified(|ui| {
                                                        ui.spinner();
                                                    });
                                                });
                                            } else {
                                                ui.allocate_ui(egui::vec2(160.0, 210.0), |ui| {
                                                    ui.centered_and_justified(|ui| {
                                                        ui.label(egui::RichText::new("нет обложки").weak());
                                                    });
                                                });
                                            }
                                        } else if item.avatar_url.is_empty() {
                                            ui.allocate_ui(egui::vec2(160.0, 210.0), |ui| {
                                                ui.centered_and_justified(|ui| {
                                                    ui.label(egui::RichText::new("нет обложки").weak());
                                                });
                                            });
                                        } else {
                                            self.request_cover(&item.avatar_url, ctx);
                                            ui.allocate_ui(egui::vec2(160.0, 210.0), |ui| {
                                                ui.centered_and_justified(|ui| {
                                                    ui.spinner();
                                                });
                                            });
                                        }
                                    });
                                    ui.add_space(4.0);
                                    ui.strong(&item.name);
                                    ui.horizontal_wrapped(|ui| {
                                        for label in &item.labels {
                                            ui.label(egui::RichText::new(label).small().weak());
                                        }
                                    });
                                    if !item.tags.is_empty() {
                                        ui.label(
                                            egui::RichText::new(item.tags.join(", "))
                                                .small()
                                                .weak(),
                                        );
                                    }
                                    ui.add_space(4.0);
                                    ui.horizontal(|ui| {
                                        if ui
                                            .add_enabled(!item.source.is_empty(), egui::Button::new("Источник"))
                                            .clicked()
                                        {
                                            actions.push(Action::OpenSource(item.source.clone()));
                                        }
                                        if ui.button("Файл").clicked() {
                                            actions.push(Action::OpenFile(item.path.clone()));
                                        }
                                    });
                                });
                            if (idx + 1) % 3 == 0 {
                                ui.end_row();
                            }
                        }
                    });
            });
        for action in actions {
            self.handle_action(action, ctx);
        }
    }

    fn import_ui(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let mut actions: Vec<Action> = Vec::new();
        ui.heading("Импорт с Chub");
        ui.label(
            egui::RichText::new(
                "Вставьте ссылку вида https://chub.ai/characters/<creator>/<slug> или просто <creator>/<slug>.",
            )
            .weak(),
        );
        ui.horizontal(|ui| {
            let resp = ui.add(
                egui::TextEdit::singleline(&mut self.import_link)
                    .hint_text("https://chub.ai/characters/…")
                    .desired_width(560.0),
            );
            let enter = resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
            let clicked = ui
                .add_enabled(!self.import_busy && !self.import_link.trim().is_empty(), egui::Button::new("Импорт"))
                .clicked();
            if (clicked || enter) && !self.import_busy && !self.import_link.trim().is_empty() {
                let link = self.import_link.trim().to_string();
                self.import_busy = true;
                self.set_status("Импорт с Chub: скачивание карточки…", false);
                let tx = self.tx.clone();
                let cards = self.cards.clone();
                let ctx2 = ctx.clone();
                thread::spawn(move || {
                    let res = chub::import_chub(&cards, &link);
                    let _ = tx.send(BgMsg::Import(res));
                    ctx2.request_repaint();
                });
            }
            if self.import_busy {
                ui.spinner();
            }
        });
        ui.separator();
        ui.horizontal(|ui| {
            ui.heading("Импортированные исходники");
            ui.add_space(8.0);
            ui.label(format!("в папке sources: {}", self.sources.len()));
            ui.add_space(8.0);
            if ui.button("Обновить").clicked() {
                self.start_sources(ctx);
            }
            if let Some(busy) = &self.fork_busy {
                ui.spinner();
                ui.label(format!("Форк: {}", busy));
            }
        });
        ui.label(
            egui::RichText::new(
                "Кнопка «Форк» делает конвертацию в URV v2, перевод DeepL, вставляет напоминание, проверяет карточку и кладёт её в Cards\\forks.",
            )
            .small()
            .weak(),
        );
        ui.add_space(4.0);

        if self.sources.is_empty() && !self.sources_loading {
            ui.label(egui::RichText::new("Исходников пока нет. Импортируйте карточку по ссылке выше.").weak());
        }
        egui::ScrollArea::vertical()
            .auto_shrink([false, false])
            .show(ui, |ui| {
                for item in self.sources.clone() {
                    egui::Frame::group(ui.style())
                        .inner_margin(8.0)
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.strong(&item.name);
                                ui.label(egui::RichText::new(&item.file).small().weak());
                            });
                            if !item.tags.is_empty() {
                                ui.label(egui::RichText::new(item.tags.join(", ")).small().weak());
                            }
                            ui.horizontal(|ui| {
                                let busy = self.fork_busy.is_some();
                                if ui
                                    .add_enabled(!busy, egui::Button::new("Форк"))
                                    .clicked()
                                {
                                    actions.push(Action::Fork(item.path.clone()));
                                }
                                if ui
                                    .add_enabled(!item.source.is_empty(), egui::Button::new("Источник"))
                                    .clicked()
                                {
                                    actions.push(Action::OpenSource(item.source.clone()));
                                }
                                if ui.button("Файл").clicked() {
                                    actions.push(Action::OpenFile(item.path.clone()));
                                }
                            });
                        });
                }
            });
        for action in actions {
            self.handle_action(action, ctx);
        }
    }

    fn settings_ui(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        ui.heading("Настройки");
        ui.add_space(6.0);
        ui.label("Ключ DeepL:");
        ui.horizontal(|ui| {
            let resp = ui.add(
                egui::TextEdit::singleline(&mut self.settings.deepl_key)
                    .password(!self.show_key)
                    .hint_text("xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx:fx")
                    .desired_width(520.0),
            );
            if resp.changed() {
                ctx.request_repaint();
            }
            ui.checkbox(&mut self.show_key, "Показать");
        });
        ui.horizontal(|ui| {
            if ui.button("Сохранить").clicked() {
                match save_settings(&self.settings) {
                    Ok(()) => self.set_status("Настройки сохранены.", false),
                    Err(e) => self.set_status(e, true),
                }
            }
            let key = effective_key(&self.settings, &self.cards);
            if ui
                .add_enabled(!key.is_empty(), egui::Button::new("Проверить ключ"))
                .clicked()
            {
                let _ = save_settings(&self.settings);
                self.set_status("DeepL: проверка ключа…", false);
                let tx = self.tx.clone();
                let ctx2 = ctx.clone();
                thread::spawn(move || {
                    let res = deepl::check_key(&key);
                    let _ = tx.send(BgMsg::KeyCheck(res));
                    ctx2.request_repaint();
                });
            }
        });
        if let Some((ok, msg)) = &self.key_check {
            let color = if *ok {
                egui::Color32::from_rgb(60, 170, 90)
            } else {
                egui::Color32::from_rgb(210, 70, 70)
            };
            ui.colored_label(color, msg);
        }
        ui.add_space(10.0);
        ui.separator();
        ui.add_space(6.0);
        ui.label("Язык перевода: Русский");
        ui.label("Способ перевода: DeepL (только)");
        ui.label("Напоминание: эталонная строка из RULES.md (194 знака)");
        ui.add_space(6.0);
        ui.label(
            egui::RichText::new(format!("Настройки: {}", crate::util::settings_path().display()))
                .small()
                .weak(),
        );
        ui.label(
            egui::RichText::new(format!("Папка карточек: {}", self.cards.display()))
                .small()
                .weak(),
        );
        ui.label(
            egui::RichText::new(format!(
                "Исходники: {}    Форки: {}",
                sources_dir(&self.cards).display(),
                crate::util::forks_dir(&self.cards).display()
            ))
            .small()
            .weak(),
        );
    }
}

impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll_messages(ctx);

        egui::TopBottomPanel::top("tabs").show(ctx, |ui| {
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.heading("URV Cards");
                ui.add_space(14.0);
                if ui.selectable_label(self.tab == Tab::Catalog, "Каталог").clicked() {
                    self.tab = Tab::Catalog;
                }
                if ui.selectable_label(self.tab == Tab::Import, "Импорт с Chub").clicked() {
                    self.tab = Tab::Import;
                }
                if ui.selectable_label(self.tab == Tab::Settings, "Настройки").clicked() {
                    self.tab = Tab::Settings;
                }
            });
            ui.add_space(4.0);
        });

        egui::TopBottomPanel::bottom("status").show(ctx, |ui| {
            ui.add_space(2.0);
            ui.horizontal(|ui| {
                if self.fork_busy.is_some() || self.import_busy {
                    ui.spinner();
                }
                let color = if self.status_error {
                    egui::Color32::from_rgb(210, 70, 70)
                } else {
                    ui.visuals().text_color()
                };
                ui.colored_label(color, if self.status.is_empty() { "Готово." } else { &self.status });
            });
            ui.add_space(2.0);
        });

        egui::CentralPanel::default().show(ctx, |ui| match self.tab {
            Tab::Catalog => self.catalog_ui(ui, ctx),
            Tab::Import => self.import_ui(ui, ctx),
            Tab::Settings => self.settings_ui(ui, ctx),
        });
    }
}

fn load_cover(cards: &Path, url: &str) -> Result<CoverData, String> {
    let dir = cache_dir(cards);
    let _ = std::fs::create_dir_all(&dir);
    let cache_path = dir.join(format!("{}.img", fnv1a_hex(url)));
    let bytes = match std::fs::read(&cache_path) {
        Ok(b) if !b.is_empty() => b,
        _ => {
            let agent = ureq::AgentBuilder::new()
                .timeout_connect(Duration::from_secs(10))
                .timeout_read(Duration::from_secs(30))
                .build();
            let resp = agent
                .get(url)
                .set("User-Agent", UA)
                .set("Referer", "https://chub.ai/")
                .call()
                .map_err(|_| "не удалось скачать обложку".to_string())?;
            let mut buf: Vec<u8> = Vec::new();
            use std::io::Read;
            resp.into_reader()
                .take(8 * 1024 * 1024)
                .read_to_end(&mut buf)
                .map_err(|_| "не удалось прочитать обложку".to_string())?;
            if buf.is_empty() {
                return Err("пустая обложка".to_string());
            }
            let _ = std::fs::write(&cache_path, &buf);
            buf
        }
    };
    let img = image::load_from_memory(&bytes).map_err(|_| "не удалось открыть обложку".to_string())?;
    let thumb = img.thumbnail(320, 420);
    let rgba = thumb.to_rgba8();
    let (w, h) = rgba.dimensions();
    Ok(CoverData {
        w: w as usize,
        h: h as usize,
        rgba: rgba.into_raw(),
    })
}

pub fn run(cards: PathBuf) -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([1120.0, 780.0])
            .with_min_inner_size([820.0, 560.0])
            .with_title("URV Cards"),
        ..Default::default()
    };
    eframe::run_native(
        "URV Cards",
        options,
        Box::new(move |cc| Ok(Box::new(App::new(cc, cards)))),
    )
}

#[allow(dead_code)]
fn _ref_check() -> usize {
    REF.chars().count()
}
