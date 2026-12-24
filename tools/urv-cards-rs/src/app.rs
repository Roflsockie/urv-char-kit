//! URV Cards window: Aeri (ytm-rs) look built on the existing logic.
#[path = "overlays.rs"]
mod overlays;
#[path = "screens.rs"]
mod screens;

use crate::chub;
use crate::fork::{self, CatalogItem, SourceItem};
use crate::theme::{self, icon};
use crate::util::{
    cache_dir, effective_key, fnv1a_hex, load_settings, save_settings, Settings, UA,
};
use crate::widgets;
use eframe::egui::{
    self, Align, Align2, Color32, CursorIcon, Layout, Pos2, Rect, Sense, Stroke, StrokeKind, Ui, Vec2, pos2, vec2,
};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::thread;
use std::time::Duration;

const TITLEBAR_H: f32 = 56.0;
const SIDEBAR_W: f32 = 236.0;
const RAIL_W: f32 = 76.0;
const CARD: f32 = 180.0;
const CARD_GAP: f32 = 18.0;
const CARD_H: f32 = 180.0 + 8.0 + 44.0 + 22.0;
const ZOOM_STEPS: [f32; 9] = [0.75, 0.80, 0.90, 1.00, 1.10, 1.25, 1.50, 1.75, 2.00];

enum BgMsg {
    Catalog(Vec<CatalogItem>),
    Sources(Vec<SourceItem>),
    Cover { url: String, result: Result<CoverData, String> },
    Import(Result<chub::Imported, String>),
    Fork { source_file: String, result: Result<fork::ForkResult, String> },
    Usage(Result<(u64, u64), String>),
}

struct CoverData {
    w: usize,
    h: usize,
    rgba: Vec<u8>,
}

#[derive(Clone)]
struct CoverState {
    tex: Option<egui::TextureHandle>,
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Page {
    Catalog,
    Import,
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Filter {
    All,
    Forks,
    Sources,
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum SettingsTab {
    General,
    DeepL,
}

impl SettingsTab {
    pub(crate) fn label(self) -> &'static str {
        match self {
            SettingsTab::General => "Общие",
            SettingsTab::DeepL => "DeepL",
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum ToastKind {
    Info,
    Ok,
    Error,
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) enum ToastAction {
    OpenSettings(SettingsTab),
}

#[derive(Clone)]
pub(crate) struct Toast {
    pub id: u64,
    pub text: String,
    pub kind: ToastKind,
    pub action: Option<ToastAction>,
    pub created: f64,
}

#[derive(Clone)]
pub(crate) enum MenuTarget {
    Fork { file: String, title: String, path: PathBuf },
    Source { file: String, name: String, path: PathBuf },
}

#[derive(Clone)]
pub(crate) struct CardMenu {
    pub target: MenuTarget,
    pub pos: Pos2,
    pub opened_at: f64,
}

#[derive(Clone)]
pub(crate) struct DeleteDialog {
    pub target: MenuTarget,
}

#[derive(Clone)]
pub(crate) struct Preview {
    pub path: PathBuf,
    pub title: String,
}

pub(crate) struct ForkBusy {
    pub source_file: String,
    pub title: String,
    pub started: f64,
}

pub(crate) struct UsageState {
    pub loading: bool,
    pub checked_key: String,
    pub result: Option<Result<(u64, u64), String>>,
}

#[derive(Clone)]
struct CardView {
    kind: CardKind,
    title: String,
    avatar: String,
    path: PathBuf,
}

#[derive(Clone)]
enum CardKind {
    Fork { file: String },
    Source { file: String },
}

pub struct App {
    pub(crate) cards: PathBuf,
    pub(crate) page: Page,
    pub(crate) filter: Filter,
    pub(crate) settings: Settings,
    catalog: Vec<CatalogItem>,
    catalog_loading: bool,
    sources: Vec<SourceItem>,
    sources_loading: bool,
    covers: HashMap<String, CoverState>,
    pub(crate) search: String,
    pub(crate) selected_fork: Option<String>,
    pub(crate) sidebar_collapsed: bool,
    pub(crate) import_link: String,
    pub(crate) import_busy: bool,
    pub(crate) import_error: Option<String>,
    pub(crate) preview: Option<Preview>,
    pub(crate) fork_busy: Option<ForkBusy>,
    pub(crate) menu: Option<CardMenu>,
    pub(crate) dialog: Option<DeleteDialog>,
    pub(crate) settings_open: bool,
    pub(crate) settings_tab: SettingsTab,
    pub(crate) settings_page: bool,
    pub(crate) settings_query: String,
    pub(crate) show_key: bool,
    pub(crate) usage: UsageState,
    pub(crate) toasts: Vec<Toast>,
    pub(crate) now: f64,
    next_toast_id: u64,
    tx: Sender<BgMsg>,
    rx: Receiver<BgMsg>,
    last_state_save: f64,
    saved_size: Option<Vec2>,
    saved_max: bool,
}

impl App {
    fn new(cc: &eframe::CreationContext<'_>, cards: PathBuf) -> Self {
        theme::install(&cc.egui_ctx);
        let settings = load_settings(&cards);
        let (tx, rx) = channel();
        let mut app = App {
            cards,
            page: Page::Catalog,
            filter: Filter::All,
            settings,
            catalog: Vec::new(),
            catalog_loading: false,
            sources: Vec::new(),
            sources_loading: false,
            covers: HashMap::new(),
            search: String::new(),
            selected_fork: None,
            sidebar_collapsed: false,
            import_link: String::new(),
            import_busy: false,
            import_error: None,
            preview: None,
            fork_busy: None,
            menu: None,
            dialog: None,
            settings_open: false,
            settings_tab: SettingsTab::General,
            settings_page: false,
            settings_query: String::new(),
            show_key: false,
            usage: UsageState { loading: false, checked_key: String::new(), result: None },
            toasts: Vec::new(),
            now: 0.0,
            next_toast_id: 1,
            tx,
            rx,
            last_state_save: 0.0,
            saved_size: None,
            saved_max: false,
        };
        app.start_catalog(&cc.egui_ctx);
        app.start_sources(&cc.egui_ctx);
        app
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
        self.covers.insert(url.to_string(), CoverState { tex: None });
        let tx = self.tx.clone();
        let cards = self.cards.clone();
        let ctx = ctx.clone();
        let url_owned = url.to_string();
        thread::spawn(move || {
            let result = load_cover(&cards, &url_owned);
            let _ = tx.send(BgMsg::Cover { url: url_owned, result });
            ctx.request_repaint();
        });
    }

    pub(crate) fn toast(&mut self, text: impl Into<String>, kind: ToastKind, action: Option<ToastAction>) {
        let now = self.now;
        self.toasts.push(Toast { id: self.next_toast_id, text: text.into(), kind, action, created: now });
        self.next_toast_id += 1;
        if self.toasts.len() > 5 {
            self.toasts.remove(0);
        }
    }

    pub(crate) fn save_settings_now(&mut self) -> Result<(), String> {
        if let Some(size) = self.saved_size {
            if !self.saved_max {
                self.settings.window_size = Some([size.x, size.y]);
            }
        }
        self.settings.window_maximized = self.saved_max;
        save_settings(&self.settings)
    }

    fn poll_messages(&mut self, ctx: &egui::Context) {
        while let Ok(msg) = self.rx.try_recv() {
            match msg {
                BgMsg::Catalog(items) => {
                    self.catalog = items;
                    self.catalog_loading = false;
                    if let Some(sel) = &self.selected_fork {
                        if !self.catalog.iter().any(|c| &c.file == sel) {
                            self.selected_fork = None;
                        }
                    }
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
                    let urls: Vec<String> = self
                        .sources
                        .iter()
                        .map(|i| i.avatar_url.clone())
                        .filter(|u| !u.is_empty())
                        .collect();
                    for u in urls {
                        self.request_cover(&u, ctx);
                    }
                    if let Some(p) = &self.preview {
                        if !self.sources.iter().any(|s| s.path == p.path) {
                            self.preview = None;
                        }
                    }
                }
                BgMsg::Cover { url, result } => match result {
                    Ok(data) => {
                        let image = egui::ColorImage::from_rgba_unmultiplied([data.w, data.h], &data.rgba);
                        let tex = ctx.load_texture(&url, image, egui::TextureOptions::LINEAR);
                        self.covers.insert(url, CoverState { tex: Some(tex) });
                    }
                    Err(_) => {
                        self.covers.insert(url, CoverState { tex: None });
                    }
                },
                BgMsg::Import(res) => {
                    self.import_busy = false;
                    match res {
                        Ok(imported) => {
                            self.import_error = None;
                            self.import_link.clear();
                            self.preview = Some(Preview { path: imported.path, title: imported.title });
                            self.toast("Карточка импортирована", ToastKind::Ok, None);
                            self.start_sources(ctx);
                        }
                        Err(e) => {
                            self.import_error = Some(e.clone());
                            self.toast(e, ToastKind::Error, None);
                        }
                    }
                }
                BgMsg::Fork { source_file, result } => {
                    let _ = source_file;
                    self.fork_busy = None;
                    match result {
                        Ok(r) => {
                            if r.check.is_empty() {
                                self.toast(format!("Форк готов: {}. Проверка пройдена.", r.title), ToastKind::Ok, None);
                            } else {
                                self.toast(
                                    format!("Форк записан, но проверка нашла ошибки: {}", r.check.join("; ")),
                                    ToastKind::Error,
                                    None,
                                );
                            }
                            self.start_catalog(ctx);
                            self.start_sources(ctx);
                        }
                        Err(e) => {
                            let need_key = e.contains("DeepL") || e.contains("ключ");
                            let action = if need_key { Some(ToastAction::OpenSettings(SettingsTab::DeepL)) } else { None };
                            self.toast(e, ToastKind::Error, action);
                        }
                    }
                }
                BgMsg::Usage(res) => {
                    self.usage.loading = false;
                    self.usage.result = Some(res);
                }
            }
        }
    }

    pub(crate) fn start_fork(&mut self, path: PathBuf, file: String, title: String, ctx: &egui::Context) {
        if self.fork_busy.is_some() {
            return;
        }
        self.fork_busy = Some(ForkBusy { source_file: file.clone(), title, started: self.now });
        let tx = self.tx.clone();
        let cards = self.cards.clone();
        let settings = self.settings.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let res = fork::run_fork(&cards, &path, &settings);
            let _ = tx.send(BgMsg::Fork { source_file: file, result: res });
            ctx.request_repaint();
        });
    }

    pub(crate) fn start_import(&mut self, ctx: &egui::Context) {
        if self.import_busy {
            return;
        }
        let link = self.import_link.trim().to_string();
        if link.is_empty() {
            self.import_error = Some("Вставьте ссылку на карточку Chub.".to_string());
            return;
        }
        self.import_busy = true;
        self.import_error = None;
        let tx = self.tx.clone();
        let cards = self.cards.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let res = chub::import_chub(&cards, &link);
            let _ = tx.send(BgMsg::Import(res));
            ctx.request_repaint();
        });
    }

    pub(crate) fn request_usage(&mut self, ctx: &egui::Context, force: bool) {
        let key = effective_key(&self.settings, &self.cards);
        if !force && self.usage.checked_key == key && (self.usage.result.is_some() || self.usage.loading) {
            return;
        }
        self.usage.checked_key = key.clone();
        if key.trim().is_empty() {
            self.usage.loading = false;
            self.usage.result = None;
            return;
        }
        self.usage.loading = true;
        self.usage.result = None;
        let tx = self.tx.clone();
        let ctx = ctx.clone();
        thread::spawn(move || {
            let res = crate::deepl::usage(&key);
            let _ = tx.send(BgMsg::Usage(res));
            ctx.request_repaint();
        });
    }

    pub(crate) fn confirm_delete(&mut self, ctx: &egui::Context) {
        let Some(d) = self.dialog.take() else { return };
        let res = match &d.target {
            MenuTarget::Fork { file, .. } => fork::delete_fork(&self.cards, file),
            MenuTarget::Source { file, .. } => fork::delete_source(&self.cards, file),
        };
        match res {
            Ok(()) => {
                if let MenuTarget::Source { path, .. } = &d.target {
                    if self.preview.as_ref().map(|p| &p.path == path).unwrap_or(false) {
                        self.preview = None;
                    }
                }
                self.toast("Карточка удалена", ToastKind::Ok, None);
                self.start_catalog(ctx);
                self.start_sources(ctx);
            }
            Err(e) => self.toast(e, ToastKind::Error, None),
        }
    }

    fn handle_hotkeys(&mut self, ctx: &egui::Context) {
        let (esc, ctrl, plus, minus, zero) = ctx.input(|i| {
            let ctrl = i.modifiers.command;
            (
                i.key_pressed(egui::Key::Escape),
                ctrl,
                ctrl && (i.key_pressed(egui::Key::Plus) || i.key_pressed(egui::Key::Equals)),
                ctrl && i.key_pressed(egui::Key::Minus),
                ctrl && i.key_pressed(egui::Key::Num0),
            )
        });
        if esc {
            if self.dialog.is_some() {
                self.dialog = None;
            } else if self.menu.is_some() {
                self.menu = None;
            } else if self.settings_open {
                self.settings_open = false;
            }
        }
        if plus || minus || zero {
            let cur = ctx.zoom_factor();
            let idx = ZOOM_STEPS.iter().position(|z| (z - cur).abs() < 0.01).unwrap_or(3);
            let next = if plus {
                (idx + 1).min(ZOOM_STEPS.len() - 1)
            } else if minus {
                idx.saturating_sub(1)
            } else {
                3
            };
            ctx.set_zoom_factor(ZOOM_STEPS[next]);
        }
    }

    fn track_window(&mut self, ctx: &egui::Context) {
        let (inner, maxed) = ctx.input(|i| {
            let vp = i.viewport();
            (vp.inner_rect.map(|r| r.size()), vp.maximized.unwrap_or(false))
        });
        if let Some(size) = inner {
            if size.x > 100.0 && size.y > 100.0 {
                self.saved_size = Some(size);
            }
        }
        self.saved_max = maxed;
        let changed = match (self.settings.window_size, self.saved_size) {
            (Some(a), Some(b)) => (a[0] - b.x).abs() > 0.5 || (a[1] - b.y).abs() > 0.5,
            (None, Some(_)) => true,
            _ => false,
        };
        if (changed || self.settings.window_maximized != self.saved_max) && self.now - self.last_state_save > 0.8 {
            self.last_state_save = self.now;
            let _ = self.save_settings_now();
        }
    }

    fn cover_tex(&self, url: &str) -> Option<egui::TextureHandle> {
        self.covers.get(url).and_then(|c| c.tex.clone())
    }
}

impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if ctx.input(|i| i.viewport().close_requested()) {
            let _ = self.save_settings_now();
            std::process::exit(0);
        }
        self.now = ctx.input(|i| i.time);
        self.poll_messages(ctx);
        self.handle_hotkeys(ctx);
        self.track_window(ctx);
        ctx.request_repaint_after(Duration::from_millis(80));

        egui::CentralPanel::default().frame(egui::Frame::NONE).show(ctx, |ui| {
            let screen = ui.max_rect();
            theme::paint_background(ui.painter(), screen, theme::accent());
            let collapse_t = theme::anim_bool(ctx, "sidebar-collapse", self.sidebar_collapsed, 0.2);
            let sidebar_w = egui::lerp(SIDEBAR_W..=RAIL_W, collapse_t);
            let title_rect = Rect::from_min_size(screen.min, vec2(screen.width(), TITLEBAR_H));
            let side_rect = Rect::from_min_max(
                pos2(screen.left(), screen.top() + TITLEBAR_H),
                pos2(screen.left() + sidebar_w, screen.bottom()),
            );
            let content_rect = Rect::from_min_max(
                pos2(screen.left() + sidebar_w, screen.top() + TITLEBAR_H),
                screen.max,
            );
            ui.painter().rect_filled(side_rect, 0.0, theme::glass(0.03));
            ui.painter().vline(side_rect.right(), side_rect.y_range(), Stroke::new(1.0, theme::glass(0.07)));

            self.titlebar_ui(ui, ctx, title_rect, screen, sidebar_w);

            ui.scope_builder(
                egui::UiBuilder::new().max_rect(side_rect).layout(Layout::top_down(Align::Min)),
                |ui| {
                    self.sidebar_ui(ui, ctx, side_rect, collapse_t);
                },
            );
            ui.scope_builder(
                egui::UiBuilder::new().max_rect(content_rect).layout(Layout::top_down(Align::Min)),
                |ui| match self.page {
                    Page::Catalog => self.catalog_ui(ui, ctx),
                    Page::Import => self.import_ui(ui, ctx),
                },
            );
            self.window_buttons_ui(ui, ctx, title_rect, screen);
        });

        self.overlays(ctx);
    }
}

fn open_folder(path: &Path) -> Result<(), String> {
    let dir = if path.is_dir() { path.to_path_buf() } else { path.parent().map(|p| p.to_path_buf()).unwrap_or_default() };
    std::process::Command::new("explorer.exe")
        .arg(&dir)
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("не удалось открыть папку: {e}"))
}

fn plural_ru(n: usize, one: &str, few: &str, many: &str) -> String {
    let n10 = n % 10;
    let n100 = n % 100;
    let word = if n10 == 1 && n100 != 11 {
        one
    } else if (2..=4).contains(&n10) && !(12..=14).contains(&n100) {
        few
    } else {
        many
    };
    format!("{} {}", n, word)
}

fn load_cover(cards: &Path, url: &str) -> Result<CoverData, String> {
    let dir = cache_dir(cards);
    let _ = std::fs::create_dir_all(&dir);
    let cache_path = dir.join(format!("{}.img", fnv1a_hex(url)));
    let bytes = match std::fs::read(&cache_path) {
        Ok(b) if !b.is_empty() => b,
        _ => {
            if !url.starts_with("http://") && !url.starts_with("https://") {
                return Err("неверная ссылка на обложку".to_string());
            }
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
    let (iw, ih) = (img.width(), img.height());
    let side = iw.min(ih);
    let x0 = (iw - side) / 2;
    let y0 = (ih - side) / 2;
    let crop = img.crop_imm(x0, y0, side, side);
    let thumb = crop.thumbnail(360, 360);
    let rgba = thumb.to_rgba8();
    let (w, h) = rgba.dimensions();
    Ok(CoverData { w: w as usize, h: h as usize, rgba: rgba.into_raw() })
}

fn app_icon() -> egui::IconData {
    let bytes = include_bytes!("../assets/app.png");
    match image::load_from_memory(bytes) {
        Ok(img) => {
            let rgba = img.to_rgba8();
            let (w, h) = rgba.dimensions();
            egui::IconData { rgba: rgba.into_raw(), width: w, height: h }
        }
        Err(_) => egui::IconData { rgba: vec![0; 4], width: 1, height: 1 },
    }
}

pub fn run(cards: PathBuf) -> eframe::Result<()> {
    crate::util::ensure_cards_dirs(&cards);
    let settings = load_settings(&cards);
    let size = settings.window_size.unwrap_or([1200.0, 780.0]);
    let size = vec2(size[0].clamp(760.0, 6000.0), size[1].clamp(480.0, 4000.0));
    let mut viewport = egui::ViewportBuilder::default()
        .with_app_id("urv-cards")
        .with_title("URV Cards")
        .with_decorations(false)
        .with_transparent(false)
        .with_resizable(true)
        .with_inner_size(size)
        .with_min_inner_size([760.0, 480.0])
        .with_maximized(settings.window_maximized)
        .with_taskbar(true)
        .with_icon(app_icon());
    let options = eframe::NativeOptions {
        viewport,
        renderer: eframe::Renderer::Glow,
        multisampling: 0,
        depth_buffer: 0,
        stencil_buffer: 0,
        centered: true,
        persist_window: false,
        ..Default::default()
    };
    eframe::run_native(
        "URV Cards",
        options,
        Box::new(move |cc| Ok(Box::new(App::new(cc, cards)))),
    )
}
