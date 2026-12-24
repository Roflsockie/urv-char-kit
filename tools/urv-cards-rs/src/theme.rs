//! Visual tokens from Aeri (ytm-rs): colours, fonts, icons, motion.
use eframe::egui::{self, Color32, FontData, FontDefinitions, FontFamily, FontId};
use std::sync::Arc;

const BG: Color32 = Color32::from_rgb(12, 10, 14);
pub const TEXT: Color32 = Color32::from_rgb(242, 240, 245);
const TEXT_DIM: Color32 = Color32::from_rgb(178, 172, 186);
const TEXT_FAINT: Color32 = Color32::from_rgb(130, 124, 140);
pub const RED: Color32 = Color32::from_rgb(255, 48, 72);
pub const ERROR: Color32 = Color32::from_rgb(255, 107, 122);
pub const OK_GREEN: Color32 = Color32::from_rgb(95, 205, 130);
pub const MENU: Color32 = Color32::from_rgb(38, 34, 42);
pub const SURFACE: Color32 = Color32::from_rgb(28, 24, 32);

/// Базовый множитель длительности анимаций (Aeri SPEED = 0.65).
pub const SPEED: f32 = 0.65;

pub fn bg() -> Color32 {
    BG
}
pub fn text() -> Color32 {
    TEXT
}
pub fn text_dim() -> Color32 {
    TEXT_DIM
}
pub fn text_faint() -> Color32 {
    TEXT_FAINT
}
pub fn accent() -> Color32 {
    RED
}
pub fn on_text() -> Color32 {
    Color32::from_gray(15)
}
pub fn glass(a: f32) -> Color32 {
    // Glow blends in linear space: scale so the visual result matches Aeri's sRGB alphas.
    Color32::from_white_alpha(((a.clamp(0.0, 1.0) * 0.42).min(1.0) * 255.0).round() as u8)
}
pub fn shade(a: f32) -> Color32 {
    // Linear-space equivalent of a black overlay with sRGB alpha `a`.
    let a = a.clamp(0.0, 1.0);
    let lin = 1.0 - (1.0 - a).powf(2.2);
    Color32::from_black_alpha((lin * 255.0).round() as u8)
}
pub fn with_alpha(c: Color32, a: f32) -> Color32 {
    c.gamma_multiply(a.clamp(0.0, 1.0))
}
pub fn lerp_color(a: Color32, b: Color32, t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    let l = |x: u8, y: u8| (x as f32 + (y as f32 - x as f32) * t).round() as u8;
    Color32::from_rgba_premultiplied(l(a.r(), b.r()), l(a.g(), b.g()), l(a.b(), b.b()), l(a.a(), b.a()))
}
pub fn on_fill(fill: Color32) -> Color32 {
    let l = 0.299 * fill.r() as f32 + 0.587 * fill.g() as f32 + 0.114 * fill.b() as f32;
    if l > 150.0 {
        Color32::from_gray(20)
    } else {
        Color32::WHITE
    }
}

// Corner radius tokens from Aeri.
pub fn card_radius() -> f32 {
    8.0
}
pub fn thumb_radius() -> f32 {
    5.0
}
pub fn panel_radius() -> f32 {
    14.0
}
pub fn menu_row_radius() -> f32 {
    8.0
}
pub fn corner(px: f32) -> f32 {
    px
}

// Motion.
pub fn secs(written: f64) -> f64 {
    written * SPEED as f64
}
pub fn ease_out(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    1.0 - (1.0 - t).powi(3)
}
pub fn ease_in_out(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    if t < 0.5 {
        4.0 * t * t * t
    } else {
        1.0 - (-2.0 * t + 2.0).powi(3) / 2.0
    }
}
pub fn anim(ctx: &egui::Context, id: impl std::hash::Hash + std::fmt::Debug, target: f32, secs_written: f32) -> f32 {
    ctx.animate_value_with_time(egui::Id::new(id), target, (secs_written as f64 * SPEED as f64) as f32)
}
pub fn anim_bool(ctx: &egui::Context, id: impl std::hash::Hash + std::fmt::Debug, on: bool, secs_written: f32) -> f32 {
    anim(ctx, id, if on { 1.0 } else { 0.0 }, secs_written)
}
pub fn anim_bool_linear(ctx: &egui::Context, id: impl std::hash::Hash + std::fmt::Debug, on: bool, secs_written: f32) -> f32 {
    let id = egui::Id::new(id);
    let target = if on { 1.0 } else { 0.0 };
    let dt = (secs_written as f64 * SPEED as f64) as f32;
    let cur = ctx.memory(|m| m.data.get_temp::<f32>(id)).unwrap_or(target);
    if (cur - target).abs() < 0.001 {
        return target;
    }
    let now = ctx.input(|i| i.time);
    let (from, since) = ctx
        .memory(|m| m.data.get_temp::<(f32, f64)>(id.with("lin")))
        .unwrap_or((cur, now));
    let t = ((now - since) as f32 / dt.max(0.001)).clamp(0.0, 1.0);
    let value = from + (target - from) * t;
    ctx.memory_mut(|m| m.data.insert_temp(id.with("lin"), (from, since)));
    ctx.memory_mut(|m| m.data.insert_temp(id, value));
    ctx.request_repaint();
    value
}

// Fonts.
static SEMIBOLD: std::sync::LazyLock<FontFamily> = std::sync::LazyLock::new(|| FontFamily::Name("semibold".into()));
static BOLD: std::sync::LazyLock<FontFamily> = std::sync::LazyLock::new(|| FontFamily::Name("bold".into()));
static MEDIUM: std::sync::LazyLock<FontFamily> = std::sync::LazyLock::new(|| FontFamily::Name("medium".into()));
static LIGHT_FACE: std::sync::LazyLock<FontFamily> = std::sync::LazyLock::new(|| FontFamily::Name("light".into()));
static EXTRA_BOLD: std::sync::LazyLock<FontFamily> = std::sync::LazyLock::new(|| FontFamily::Name("extrabold".into()));
static ICONS: std::sync::LazyLock<FontFamily> = std::sync::LazyLock::new(|| FontFamily::Name("icons".into()));

pub fn regular(size: f32) -> FontId {
    FontId::new(size, FontFamily::Proportional)
}
pub fn medium(size: f32) -> FontId {
    FontId::new(size, MEDIUM.clone())
}
pub fn semibold(size: f32) -> FontId {
    FontId::new(size, SEMIBOLD.clone())
}
pub fn bold(size: f32) -> FontId {
    FontId::new(size, BOLD.clone())
}
pub fn extrabold(size: f32) -> FontId {
    FontId::new(size, EXTRA_BOLD.clone())
}
pub fn icon_font(size: f32) -> FontId {
    FontId::new(size, ICONS.clone())
}

const INTER_REGULAR: &[u8] = include_bytes!("../assets/fonts/Inter-Regular.ttf");
const INTER_MEDIUM: &[u8] = include_bytes!("../assets/fonts/Inter-Medium.ttf");
const INTER_SEMIBOLD: &[u8] = include_bytes!("../assets/fonts/Inter-SemiBold.ttf");
const INTER_EXTRABOLD: &[u8] = include_bytes!("../assets/fonts/Inter-ExtraBold.ttf");
const INTER_LIGHT: &[u8] = include_bytes!("../assets/fonts/Inter-Light.ttf");
const LUCIDE: &[u8] = include_bytes!("../assets/fonts/lucide.ttf");

pub fn install(ctx: &egui::Context) {
    install_fonts(ctx);
    ctx.set_theme(egui::Theme::Dark);
    ctx.style_mut(|s| {
        s.spacing.item_spacing = egui::vec2(8.0, 6.0);
        s.spacing.button_padding = egui::vec2(14.0, 7.0);
        s.spacing.scroll = egui::style::ScrollStyle::floating();
        s.text_styles.insert(egui::TextStyle::Body, regular(14.0));
        s.text_styles.insert(egui::TextStyle::Button, semibold(14.0));
        s.text_styles.insert(egui::TextStyle::Heading, bold(22.0));
        s.text_styles.insert(egui::TextStyle::Small, regular(12.0));
        s.interaction.selectable_labels = false;
        let mut v = egui::Visuals::dark();
        v.panel_fill = BG;
        v.window_fill = SURFACE;
        v.extreme_bg_color = glass(0.08);
        v.override_text_color = Some(TEXT);
        v.selection.bg_fill = with_alpha(RED, 0.35);
        v.selection.stroke = egui::Stroke::new(1.0, TEXT);
        v.widgets.noninteractive.bg_stroke = egui::Stroke::new(1.0, glass(0.07));
        v.widgets.inactive.bg_fill = glass(0.08);
        v.widgets.hovered.bg_fill = glass(0.14);
        v.widgets.active.bg_fill = glass(0.18);
        v.widgets.inactive.fg_stroke = egui::Stroke::new(1.0, TEXT);
        v.widgets.hovered.fg_stroke = egui::Stroke::new(1.0, TEXT);
        v.widgets.active.fg_stroke = egui::Stroke::new(1.0, TEXT);
        v.window_stroke = egui::Stroke::new(1.0, glass(0.08));
        v.window_corner_radius = egui::CornerRadius::same(14);
        v.menu_corner_radius = egui::CornerRadius::same(14);
        v.window_shadow = egui::epaint::Shadow::NONE;
        s.visuals = v;
    });
}

fn install_fonts(ctx: &egui::Context) {
    let mut defs = FontDefinitions::default();
    defs.font_data.clear();
    defs.families.clear();

    let mut add = |name: &str, bytes: &'static [u8]| {
        defs.font_data.insert(name.to_string(), Arc::new(FontData::from_static(bytes)));
    };
    add("inter-regular", INTER_REGULAR);
    add("inter-medium", INTER_MEDIUM);
    add("inter-semibold", INTER_SEMIBOLD);
    add("inter-bold", INTER_EXTRABOLD);
    add("inter-extrabold", INTER_EXTRABOLD);
    add("inter-light", INTER_LIGHT);
    add("lucide", LUCIDE);

    let chain = |primary: &str| vec![primary.to_string(), "inter-regular".to_string()];
    defs.families.insert(FontFamily::Proportional, chain("inter-regular"));
    defs.families.insert(FontFamily::Monospace, chain("inter-regular"));
    defs.families.insert(FontFamily::Name("medium".into()), chain("inter-medium"));
    defs.families.insert(FontFamily::Name("semibold".into()), chain("inter-semibold"));
    defs.families.insert(FontFamily::Name("bold".into()), chain("inter-bold"));
    defs.families.insert(FontFamily::Name("extrabold".into()), chain("inter-extrabold"));
    defs.families.insert(FontFamily::Name("light".into()), chain("inter-light"));
    defs.families.insert(FontFamily::Name("icons".into()), vec!["lucide".to_string()]);
    ctx.set_fonts(defs);
}

/// Lucide icon glyphs used here (subset shipped with ytm-rs).
pub mod icon {
    pub const HOUSE: char = '\u{e0f5}';
    pub const LIBRARY: char = '\u{e100}';
    pub const SEARCH: char = '\u{e151}';
    pub const CHEVRON_LEFT: char = '\u{e06e}';
    pub const CHEVRON_RIGHT: char = '\u{e06f}';
    pub const CHEVRON_UP: char = '\u{e070}';
    pub const CHEVRON_DOWN: char = '\u{e06d}';
    pub const PLAY: char = '\u{e13c}';
    pub const X: char = '\u{e1b2}';
    pub const TRASH_2: char = '\u{e18e}';
    pub const ELLIPSIS_VERTICAL: char = '\u{e0b7}';
    pub const SETTINGS: char = '\u{e154}';
    pub const CHECK: char = '\u{e06c}';
    pub const COPY: char = '\u{e09e}';
    pub const LINK: char = '\u{e102}';
    pub const DOWNLOAD: char = '\u{e0b2}';
    pub const FOLDER_OPEN: char = '\u{e247}';
    pub const SPARKLES: char = '\u{e412}';
    pub const USER: char = '\u{e19f}';
    pub const MAXIMIZE_2: char = '\u{e113}';
    pub const HISTORY: char = '\u{e1f5}';
    pub const CHECK_CIRCLE: char = '\u{e06c}';
}

/// Product mark: "URV Card" + accent "s" (last letter in accent, like Aeri's logo).
pub fn paint_logo(ui: &egui::Ui, pos: egui::Pos2, size: f32, accent: Color32) -> egui::Rect {
    let p = ui.painter();
    let g1 = p.layout_no_wrap("URV Card".to_string(), extrabold(size), text());
    let g2 = p.layout_no_wrap("s".to_string(), extrabold(size), accent);
    let mut x = pos.x;
    let y = pos.y;
    p.galley(egui::pos2(x, y), g1.clone(), text());
    x += g1.size().x;
    p.galley(egui::pos2(x, y), g2.clone(), accent);
    x += g2.size().x;
    egui::Rect::from_min_size(egui::pos2(pos.x, pos.y), egui::vec2(x - pos.x, g1.size().y.max(g2.size().y)))
}

/// Static blurred accent glow over the dark base #0c0a0e.
pub fn paint_background(painter: &egui::Painter, rect: egui::Rect, accent: Color32) {
    painter.rect_filled(rect, 0.0, bg());
    // Soft radial accent spot (top-left) and a faint one bottom-right, static.
    for (center, radius, alpha) in [
        (
            egui::pos2(rect.left() + rect.width() * 0.22, rect.top() + rect.height() * 0.12),
            rect.width().max(rect.height()) * 0.8,
            0.075f32,
        ),
        (
            egui::pos2(rect.right() - rect.width() * 0.08, rect.bottom() - rect.height() * 0.05),
            rect.width().max(rect.height()) * 0.5,
            0.035f32,
        ),
    ] {
        let mut mesh = egui::Mesh::default();
        let center_color = Color32::from_rgba_premultiplied(
            (accent.r() as f32 * alpha) as u8,
            (accent.g() as f32 * alpha) as u8,
            (accent.b() as f32 * alpha) as u8,
            (255.0 * alpha) as u8,
        );
        let edge = Color32::TRANSPARENT;
        let segs = 56usize;
        mesh.colored_vertex(center, center_color);
        for i in 0..=segs {
            let a = std::f32::consts::TAU * i as f32 / segs as f32;
            mesh.colored_vertex(center + egui::vec2(a.cos(), a.sin()) * radius, edge);
        }
        for i in 0..segs {
            mesh.add_triangle(0, 1 + i as u32, 2 + i as u32);
        }
        painter.add(mesh);
    }
}
