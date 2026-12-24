//! Custom Aeri-style widgets. No egui default buttons or panels are used.
use crate::theme::{self, icon};
use eframe::egui::{
    self, Align2, Color32, CursorIcon, FontId, Pos2, Rect, Response, Sense, Stroke, StrokeKind, Ui, Vec2, pos2, vec2,
};

pub fn cr(r: f32) -> egui::CornerRadius {
    egui::CornerRadius::same(r.round().clamp(0.0, 255.0) as u8)
}

pub fn soft_shadow(ui: &Ui, rect: Rect, y: f32, blur: f32, alpha: f32) {
    let sh = egui::epaint::Shadow {
        offset: [0, y.round().clamp(-127.0, 127.0) as i8],
        blur: blur.round().clamp(0.0, 255.0) as u8,
        spread: 0,
        color: Color32::from_black_alpha((alpha.clamp(0.0, 1.0) * 255.0).round() as u8),
    };
    ui.painter().add(sh.as_shape(rect, cr(16.0)));
}

pub fn galley(ui: &Ui, text: &str, font: FontId, color: Color32, width: f32) -> std::sync::Arc<egui::Galley> {
    ui.painter().layout(text.to_string(), font, color, width)
}

pub fn galley_nowrap(ui: &Ui, text: &str, font: FontId, color: Color32) -> std::sync::Arc<egui::Galley> {
    ui.painter().layout_no_wrap(text.to_string(), font, color)
}

pub fn text_at_elided(ui: &Ui, pos: Pos2, text: &str, font: FontId, color: Color32, width: f32) -> (Rect, bool) {
    let g = galley(ui, text, font, color, width);
    let trimmed = text.trim_end();
    let cut = g.rows.len() > 1 || (g.size().x >= width - 1.0 && !trimmed.is_empty());
    let r = Rect::from_min_size(pos, g.size());
    ui.painter().galley(pos, g, color);
    (r, cut)
}

pub fn text_at(ui: &Ui, pos: Pos2, text: &str, font: FontId, color: Color32, width: f32) -> Rect {
    let g = galley(ui, text, font, color, width);
    let r = Rect::from_min_size(pos, g.size());
    ui.painter().galley(pos, g, color);
    r
}

pub fn icon_at(ui: &Ui, center: Pos2, glyph: char, size: f32, color: Color32) {
    ui.painter().text(center, Align2::CENTER_CENTER, glyph.to_string(), theme::icon_font(size), color);
}

pub fn focus_ring(ui: &Ui, resp: &Response, rect: Rect, radius: f32) {
    if resp.has_focus() {
        ui.painter().rect_stroke(rect, cr(radius), Stroke::new(2.0, theme::with_alpha(theme::text(), 0.9)), StrokeKind::Inside);
    }
}

pub fn fill_rounded(ui: &Ui, rect: Rect, radius: f32, fill: Color32) {
    ui.painter().rect_filled(rect, cr(radius), fill);
}

pub fn icon_button(ui: &mut Ui, glyph: char, size: f32, name: &str) -> Response {
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(34.0), Sense::click());
    let resp = resp.on_hover_cursor(CursorIcon::PointingHand);
    let h = theme::anim_bool(ui.ctx(), resp.id.with("h"), resp.hovered(), 0.12);
    let d = resp.is_pointer_button_down_on();
    if h > 0.0 {
        ui.painter().circle_filled(rect.center(), 17.0, theme::glass(if d { 0.16 } else { 0.10 } * h));
    }
    focus_ring(ui, &resp, rect, 17.0);
    icon_at(ui, rect.center(), glyph, size, theme::lerp_color(theme::text_dim(), theme::text(), h));
    crate::widgets::named(resp, name)
}

pub fn named(resp: Response, name: &str) -> Response {
    resp.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, name));
    resp
}

/// White primary or glass secondary pill button (Aeri pill_button).
pub fn pill(ui: &mut Ui, label: &str, glyph: Option<char>, primary: bool, enabled: bool) -> Response {
    let text = galley_nowrap(ui, label, theme::semibold(14.0), Color32::PLACEHOLDER);
    let icon_w = if glyph.is_some() { 24.0 } else { 0.0 };
    let width = text.size().x + icon_w + 36.0;
    let (rect, resp) = ui.allocate_exact_size(vec2(width, 38.0), if enabled { Sense::click() } else { Sense::hover() });
    let resp = resp.on_hover_cursor(if enabled { CursorIcon::PointingHand } else { CursorIcon::Default });
    let h = theme::anim_bool(ui.ctx(), resp.id.with("h"), resp.hovered() && enabled, 0.15);
    let down = enabled && resp.is_pointer_button_down_on();
    let (fill, fg) = if primary {
        (theme::lerp_color(Color32::from_gray(240), Color32::WHITE, h), Color32::from_gray(12))
    } else {
        (theme::glass(0.10 + 0.08 * h), theme::text())
    };
    let r = if down { rect.shrink((1.0 - 0.96) * rect.height() * 0.5) } else { rect };
    if enabled && primary {
        soft_shadow(ui, rect.translate(vec2(0.0, 4.0)), 0.0, 14.0, 0.25);
    }
    ui.painter().rect_filled(r, cr(19.0), if enabled { fill } else { theme::with_alpha(fill, 0.4) });
    let fg = if enabled { fg } else { theme::with_alpha(fg, 0.4) };
    focus_ring(ui, &resp, r, 19.0);
    let mut x = r.left() + 18.0;
    if let Some(g) = glyph {
        icon_at(ui, pos2(x + 8.0, r.center().y), g, 17.0, fg);
        x += icon_w;
    }
    ui.painter().galley(pos2(x, r.center().y - text.size().y / 2.0), text, fg);
    named(resp, label)
}

/// Filter chip, 34 px pill.
pub fn chip(ui: &mut Ui, label: &str, selected: bool) -> Response {
    let text = galley_nowrap(ui, label, theme::semibold(13.5), Color32::PLACEHOLDER);
    let (rect, resp) = ui.allocate_exact_size(vec2(text.size().x + 28.0, 34.0), Sense::click());
    let resp = resp.on_hover_cursor(CursorIcon::PointingHand);
    let h = theme::anim_bool(ui.ctx(), resp.id.with("h"), resp.hovered(), 0.15);
    let s = theme::anim_bool(ui.ctx(), resp.id.with("s"), selected, 0.2);
    let down = resp.is_pointer_button_down_on();
    let r = if down { rect.shrink(1.0) } else { rect };
    let fill = theme::lerp_color(theme::glass(0.08 + 0.06 * h), theme::glass(0.16), s);
    ui.painter().rect_filled(r, cr(17.0), fill);
    focus_ring(ui, &resp, r, 17.0);
    let fg = theme::lerp_color(theme::text_dim(), theme::text(), s.max(h * 0.6));
    ui.painter().galley(r.center() - text.size() / 2.0, text, if selected { theme::text() } else { fg });
    named(resp, label)
}

/// Toggle 44x26 from Aeri pages.rs.
pub fn toggle(ui: &mut Ui, on: &mut bool, name: &str) -> Response {
    let (rect, resp) = ui.allocate_exact_size(vec2(44.0, 26.0), Sense::click());
    let resp = resp.on_hover_cursor(CursorIcon::PointingHand);
    if resp.clicked() {
        *on = !*on;
    }
    let h = theme::anim_bool(ui.ctx(), resp.id.with("h"), resp.hovered(), 0.12);
    let t = theme::anim(ui.ctx(), resp.id.with("t"), if *on { 1.0 } else { 0.0 }, 0.16);
    let accent = theme::accent();
    let fill = theme::lerp_color(theme::glass(0.16 + 0.06 * h), accent, t);
    ui.painter().rect_filled(rect, cr(13.0), fill);
    let cx = egui::lerp((rect.left() + 13.0)..=(rect.right() - 13.0), t);
    let knob = pos2(cx, rect.center().y);
    ui.painter().circle_filled(knob + vec2(0.0, 1.0), 10.0, Color32::from_black_alpha(64));
    let knob_color = theme::lerp_color(Color32::WHITE, theme::on_fill(accent), t);
    ui.painter().circle_filled(knob, 10.0, knob_color);
    focus_ring(ui, &resp, rect, 13.0);
    named(resp, name)
}

pub struct InputResponse {
    pub response: Response,
    pub clear_clicked: bool,
    pub right_clicked: bool,
}

/// Frameless text field drawn as our own pill / rounded box. No default egui frame.
pub fn text_input(
    ui: &mut Ui,
    id_salt: &str,
    value: &mut String,
    placeholder: &str,
    width: f32,
    height: f32,
    radius: f32,
    font_size: f32,
    password: bool,
    icon_left: Option<char>,
    icon_right: Option<char>,
    clearable: bool,
    enabled: bool,
) -> InputResponse {
    let (rect, _) = ui.allocate_exact_size(vec2(width, height), Sense::hover());
    let focus_id = ui.id().with((id_salt, "focus"));
    let focused = ui.ctx().memory(|m| m.data.get_temp::<bool>(focus_id)).unwrap_or(false);
    let fh = theme::anim_bool(ui.ctx(), ui.id().with((id_salt, "fh")), focused, 0.15);
    let fill = theme::glass(0.09 + 0.02 * fh);
    ui.painter().rect_filled(rect, cr(radius), fill);
    if fh > 0.0 {
        ui.painter().rect_stroke(
            rect,
            cr(radius),
            Stroke::new(2.0, theme::with_alpha(theme::accent(), fh)),
            StrokeKind::Inside,
        );
    }
    let left_pad = if icon_left.is_some() { 42.0 } else { 16.0 };
    let mut right_pad = if icon_right.is_some() { 42.0 } else { 14.0 };
    let show_clear = clearable && !value.is_empty();
    if show_clear {
        right_pad = 42.0;
    }
    if let Some(g) = icon_left {
        icon_at(ui, pos2(rect.left() + 22.0, rect.center().y), g, 17.0, theme::text_dim());
    }
    let inner = Rect::from_min_max(
        pos2(rect.left() + left_pad, rect.top() + 4.0),
        pos2(rect.right() - right_pad, rect.bottom() - 4.0),
    );

    let text_resp = ui
        .scope_builder(
            egui::UiBuilder::new()
                .id_salt((id_salt, "edit"))
                .max_rect(inner)
                .layout(egui::Layout::left_to_right(egui::Align::Center)),
            |ui| {
                let mut te = egui::TextEdit::singleline(value)
                    .id(ui.id().with((id_salt, "text")))
                    .frame(false)
                    .margin(egui::Margin::same(0))
                    .font(theme::medium(font_size))
                    .text_color(if enabled { theme::text() } else { theme::with_alpha(theme::text(), 0.4) })
                    .hint_text(egui::RichText::new(placeholder).color(theme::text_faint()))
                    .desired_width(inner.width().max(10.0));
                if password {
                    te = te.password(true);
                }
                ui.add(te)
            },
        )
        .inner;

    let has_focus = text_resp.has_focus();
    ui.ctx().memory_mut(|m| m.data.insert_temp(focus_id, has_focus));
    if has_focus {
        ui.ctx().request_repaint();
    }

    let mut clear_clicked = false;
    if show_clear && enabled {
        let hit = Rect::from_min_size(pos2(rect.right() - 36.0, rect.top()), vec2(30.0, rect.height()));
        let cresp = ui.interact(hit, ui.id().with((id_salt, "clear")), Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
        let ch = theme::anim_bool(ui.ctx(), cresp.id.with("h"), cresp.hovered(), 0.12);
        if ch > 0.0 {
            ui.painter().circle_filled(hit.center(), 11.0, theme::glass(0.12 * ch));
        }
        icon_at(ui, hit.center(), icon::X, 14.0, theme::lerp_color(theme::text_dim(), theme::text(), ch));
        if cresp.clicked() {
            value.clear();
            clear_clicked = true;
        }
    }

    let mut right_clicked = false;
    if let Some(g) = icon_right {
        let hit = Rect::from_min_size(pos2(rect.right() - 36.0, rect.top()), vec2(30.0, rect.height()));
        let rresp = if enabled {
            ui.interact(hit, ui.id().with((id_salt, "right")), Sense::click()).on_hover_cursor(CursorIcon::PointingHand)
        } else {
            ui.interact(hit, ui.id().with((id_salt, "right")), Sense::hover())
        };
        let ch = theme::anim_bool(ui.ctx(), rresp.id.with("h"), rresp.hovered(), 0.12);
        if ch > 0.0 {
            ui.painter().circle_filled(hit.center(), 12.0, theme::glass(0.12 * ch));
        }
        icon_at(ui, hit.center(), g, 17.0, theme::lerp_color(theme::text_dim(), theme::text(), ch));
        right_clicked = rresp.clicked();
    }

    // The text cursor area gets the whole field's pointer cursor.
    let outer = ui.interact(rect, ui.id().with((id_salt, "outer")), Sense::hover()).on_hover_cursor(CursorIcon::Text);
    let response = if text_resp.has_focus() || text_resp.clicked() || text_resp.changed() {
        text_resp
    } else {
        outer
    };
    if !enabled {
        ui.painter().rect_filled(rect, cr(radius), theme::shade(0.25));
    }
    InputResponse { response, clear_clicked, right_clicked }
}

pub fn divider(ui: &mut Ui) {
    let (rect, _) = ui.allocate_exact_size(vec2(ui.available_width(), 1.0), Sense::hover());
    ui.painter().hline(rect.x_range(), rect.center().y, Stroke::new(1.0, theme::glass(0.07)));
}

pub fn section_label(ui: &mut Ui, title: &str) {
    ui.add_space(22.0);
    let (rect, _) = ui.allocate_exact_size(vec2(ui.available_width(), 18.0), Sense::hover());
    ui.painter().text(
        pos2(rect.left() + 2.0, rect.center().y),
        Align2::LEFT_CENTER,
        title.to_uppercase(),
        theme::semibold(12.0),
        theme::text_faint(),
    );
    ui.add_space(8.0);
}

/// Settings card frame from Aeri pages.rs.
pub fn settings_card(ui: &mut Ui, body: impl FnOnce(&mut Ui)) {
    egui::Frame::new()
        .fill(theme::glass(0.06))
        .stroke(Stroke::new(1.0, theme::glass(0.05)))
        .corner_radius(cr(theme::panel_radius()))
        .inner_margin(egui::Margin::symmetric(20, 6))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            body(ui);
        });
}

/// One settings row: title + description on the left, control on the right, with divider.
pub fn setting_row(ui: &mut Ui, title: &str, desc: &str, control_w: f32, body: impl FnOnce(&mut Ui)) {
    let row_w = ui.available_width();
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 16.0;
        let left_w = (row_w - control_w - 16.0).max(120.0);
        ui.allocate_ui_with_layout(vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_width(left_w);
            ui.add_space(14.0);
            ui.label(egui::RichText::new(title).font(theme::semibold(14.5)).color(theme::text()));
            if !desc.is_empty() {
                ui.add_space(3.0);
                ui.label(
                    egui::RichText::new(desc)
                        .font(theme::regular(13.0))
                        .color(theme::text_dim()),
                );
            }
            ui.add_space(14.0);
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            body(ui);
        });
    });
    // subtle divider under the row
    let r = ui.max_rect();
    let y = ui.min_rect().bottom();
    ui.painter().hline(r.x_range(), y, Stroke::new(1.0, theme::glass(0.07)));
}

/// Small vector icons that are not in the bundled Lucide subset.
pub fn vector_icon(ui: &Ui, rect: Rect, kind: &str, color: Color32, stroke_w: f32) {
    let p = ui.painter();
    let c = rect.center();
    let s = rect.width().min(rect.height());
    let st = Stroke::new(stroke_w, color);
    match kind {
        "zap" => {
            let pts: Vec<Pos2> = vec![
                pos2(c.x + s * 0.10, c.y - s * 0.42),
                pos2(c.x - s * 0.26, c.y + s * 0.04),
                pos2(c.x - s * 0.02, c.y + s * 0.04),
                pos2(c.x - s * 0.10, c.y + s * 0.42),
                pos2(c.x + s * 0.28, c.y - s * 0.06),
                pos2(c.x + s * 0.04, c.y - s * 0.06),
            ];
            let mut closed = pts.clone();
            closed.push(pts[0]);
            p.add(egui::Shape::line(closed, st));
        }
        "eye" | "eye_off" => {
            let w = s * 0.42;
            let h = s * 0.24;
            let left = pos2(c.x - w, c.y);
            let right = pos2(c.x + w, c.y);
            let top = pos2(c.x, c.y - h);
            let bottom = pos2(c.x, c.y + h);
            let upper: Vec<Pos2> = (0..=12)
                .map(|i| {
                    let t = i as f32 / 12.0;
                    let x = egui::lerp(left.x..=right.x, t);
                    let y = top.y + (bottom.y - top.y) * (1.0 - (1.0 - 2.0 * (t - 0.5)).abs().powi(2)) * 0.0;
                    let _ = y;
                    pos2(x, c.y - h * (1.0 - (2.0 * t - 1.0).powi(2)))
                })
                .collect();
            let lower: Vec<Pos2> = (0..=12)
                .map(|i| {
                    let t = i as f32 / 12.0;
                    let x = egui::lerp(left.x..=right.x, t);
                    pos2(x, c.y + h * (1.0 - (2.0 * t - 1.0).powi(2)))
                })
                .collect();
            p.add(egui::Shape::line(upper, st));
            p.add(egui::Shape::line(lower, st));
            p.circle_stroke(c, s * 0.13, st);
            if kind == "eye_off" {
                p.line_segment([pos2(c.x - s * 0.38, c.y + s * 0.34), pos2(c.x + s * 0.38, c.y - s * 0.34)], st);
            }
        }
        "book" => {
            let l = pos2(c.x - s * 0.36, c.y - s * 0.28);
            let r = pos2(c.x + s * 0.36, c.y - s * 0.28);
            p.line_segment([l, pos2(l.x, c.y + s * 0.30)], st);
            p.line_segment([r, pos2(r.x, c.y + s * 0.30)], st);
            p.line_segment([pos2(l.x, c.y + s * 0.30), pos2(c.x, c.y + s * 0.38)], st);
            p.line_segment([pos2(r.x, c.y + s * 0.30), pos2(c.x, c.y + s * 0.38)], st);
            p.line_segment([pos2(c.x, c.y - s * 0.28), pos2(c.x, c.y + s * 0.38)], st);
        }
        "minus" => {
            p.line_segment([pos2(c.x - s * 0.24, c.y), pos2(c.x + s * 0.24, c.y)], st);
        }
        "square" => {
            let r = Rect::from_center_size(c, vec2(s * 0.46, s * 0.46));
            p.rect_stroke(r, cr(1.5), st, StrokeKind::Inside);
        }
        "restore" => {
            let r1 = Rect::from_center_size(c + vec2(-s * 0.07, s * 0.07), vec2(s * 0.38, s * 0.38));
            let r2 = Rect::from_center_size(c + vec2(s * 0.07, -s * 0.07), vec2(s * 0.38, s * 0.38));
            p.rect_stroke(r1, cr(1.5), st, StrokeKind::Inside);
            p.line_segment([r2.left_top() + vec2(0.0, s * 0.12), r2.left_top()], st);
            p.line_segment([r2.left_top(), r2.right_top()], st);
            p.line_segment([r2.right_top(), r2.right_top() + vec2(0.0, s * 0.12)], st);
        }
        "close" => {
            p.line_segment([c + vec2(-s * 0.24, -s * 0.24), c + vec2(s * 0.24, s * 0.24)], st);
            p.line_segment([c + vec2(s * 0.24, -s * 0.24), c + vec2(-s * 0.24, s * 0.24)], st);
        }
        "image" => {
            let r = Rect::from_center_size(c, vec2(s * 0.78, s * 0.66));
            p.rect_stroke(r, cr(3.0), st, StrokeKind::Inside);
            p.circle_stroke(pos2(r.left() + r.width() * 0.28, r.top() + r.height() * 0.32), s * 0.07, st);
            p.add(egui::Shape::line(
                vec![
                    pos2(r.left() + r.width() * 0.12, r.bottom() - r.height() * 0.12),
                    pos2(r.left() + r.width() * 0.42, r.top() + r.height() * 0.5),
                    pos2(r.left() + r.width() * 0.62, r.bottom() - r.height() * 0.28),
                    pos2(r.left() + r.width() * 0.76, r.top() + r.height() * 0.56),
                    pos2(r.right() - r.width() * 0.1, r.bottom() - r.height() * 0.12),
                ],
                st,
            ));
        }
        "dot" => {
            p.circle_filled(c, s * 0.16, color);
        }
        _ => {}
    }
}

pub fn menu_row(ui: &mut Ui, label: &str, glyph: Option<char>, danger: bool) -> Response {
    let (rect, resp) = ui.allocate_exact_size(vec2(ui.available_width(), 36.0), Sense::click());
    let resp = resp.on_hover_cursor(CursorIcon::PointingHand);
    let h = theme::anim_bool(ui.ctx(), resp.id.with("h"), resp.hovered(), 0.12);
    if h > 0.0 {
        ui.painter().rect_filled(rect.shrink2(vec2(4.0, 0.0)), cr(theme::menu_row_radius()), theme::glass(0.12 * h));
    }
    let color = if danger {
        theme::with_alpha(theme::ERROR, 0.85 + 0.15 * h)
    } else {
        theme::lerp_color(theme::text_dim(), theme::text(), h)
    };
    let mut x = rect.left() + 14.0;
    if let Some(g) = glyph {
        icon_at(ui, pos2(rect.left() + 26.0, rect.center().y), g, 16.0, color);
        x = rect.left() + 44.0;
    }
    ui.painter().galley(
        pos2(x, rect.center().y - 9.0),
        galley(ui, label, theme::regular(14.0), color, rect.right() - x - 10.0),
        color,
    );
    named(resp, label)
}

/// "12 345" with spaces, as in the settings docs example.
pub fn thousands(n: u64) -> String {
    let s = n.to_string();
    let mut out = String::new();
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i) % 3 == 0 {
            out.push(' ');
        }
        out.push(c);
    }
    out
}

pub fn open_external_path(path: &std::path::Path) -> Result<(), String> {
    let mut cmd = std::process::Command::new("explorer.exe");
    cmd.arg(path);
    cmd.spawn().map(|_| ()).map_err(|e| format!("не удалось открыть: {e}"))
}
