//! Main window screens: title bar, sidebar, catalog, import, card.
use super::*;
use crate::widgets::named;
use eframe::egui::Response;

fn round_icon_btn(ui: &mut Ui, rect: Rect, id: egui::Id, draw_icon: impl FnOnce(&Ui, Rect, Color32)) -> Response {
    let resp = ui.interact(rect, id, Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
    let h = theme::anim_bool(ui.ctx(), id.with("h"), resp.hovered(), 0.12);
    let down = resp.is_pointer_button_down_on();
    if h > 0.0 {
        ui.painter().circle_filled(rect.center(), 17.0, theme::glass(if down { 0.16 } else { 0.10 } * h));
    }
    widgets::focus_ring(ui, &resp, rect, 17.0);
    let color = theme::lerp_color(theme::text_dim(), theme::text(), h);
    draw_icon(ui, rect, color);
    resp
}

impl App {
    pub(super) fn titlebar_ui(&mut self, ui: &mut Ui, ctx: &egui::Context, title_rect: Rect, screen: Rect, _sidebar_w: f32) {
        let drag = ui.interact(title_rect, ui.id().with("titlebar-drag"), Sense::click_and_drag());
        if drag.drag_started() {
            ctx.send_viewport_cmd(egui::ViewportCommand::StartDrag);
        }
        if drag.double_clicked() {
            let maxed = ctx.input(|i| i.viewport().maximized.unwrap_or(false));
            ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(!maxed));
        }

        // Hamburger (sidebar collapse).
        let hr = Rect::from_min_size(pos2(screen.left() + 12.0, title_rect.center().y - 17.0), Vec2::splat(34.0));
        let hresp = round_icon_btn(ui, hr, ui.id().with("hamburger"), |ui, rect, color| {
            let p = ui.painter();
            let st = Stroke::new(1.8, color);
            let x0 = rect.center().x - 7.5;
            let x1 = rect.center().x + 7.5;
            for dy in [-5.0, 0.0, 5.0] {
                p.line_segment([pos2(x0, rect.center().y + dy), pos2(x1, rect.center().y + dy)], st);
            }
        });
        if hresp.clicked() {
            self.sidebar_collapsed = !self.sidebar_collapsed;
            ctx.request_repaint();
        }

        // Logo "URV Cards" with accent last letter.
        let logo_font = theme::extrabold(21.0);
        let probe = widgets::galley_nowrap(ui, "URV Cards", logo_font.clone(), theme::text());
        let logo_h = probe.size().y;
        let logo_pos = pos2(hr.right() + 8.0, title_rect.center().y - logo_h / 2.0);
        let logo_rect = theme::paint_logo(ui, logo_pos, 21.0, theme::accent());
        let lresp = ui
            .interact(logo_rect.expand2(vec2(4.0, 6.0)), ui.id().with("logo"), Sense::click())
            .on_hover_cursor(CursorIcon::PointingHand);
        if lresp.clicked() {
            self.page = Page::Catalog;
            self.search.clear();
            self.selected_fork = None;
        }

        // Search pill (Catalog only).
        if self.page == Page::Catalog {
            let left_bound = logo_rect.right() + 24.0;
            let right_bound = screen.right() - 104.0 - 18.0;
            let avail = right_bound - left_bound;
            if avail > 180.0 {
                let w = avail.min(560.0);
                let x = left_bound + (avail - w) / 2.0;
                let rect = Rect::from_min_size(pos2(x, title_rect.center().y - 21.0), vec2(w, 42.0));
                ui.scope_builder(
                    egui::UiBuilder::new().max_rect(rect).layout(Layout::left_to_right(Align::Center)),
                    |ui| {
                        widgets::text_input(
                            ui,
                            "catalog-search",
                            &mut self.search,
                            "Поиск по каталогу",
                            w,
                            42.0,
                            21.0,
                            14.5,
                            false,
                            Some(icon::SEARCH),
                            None,
                            true,
                            true,
                        );
                    },
                );
            }
        }
    }

    pub(super) fn window_buttons_ui(&mut self, ui: &mut Ui, ctx: &egui::Context, _title_rect: Rect, screen: Rect) {
        let notch = Rect::from_min_size(pos2(screen.right() - 106.0, screen.top() + 4.0), vec2(102.0, 32.0));
        ui.painter().rect_filled(notch, widgets::cr(11.0), theme::shade(0.42));
        ui.painter().rect_stroke(notch, widgets::cr(11.0), Stroke::new(1.0, theme::glass(0.06)), StrokeKind::Inside);
        let btn_w = 28.0;
        let btn_h = 24.0;
        let gap = 2.0;
        let start_x = notch.left() + (notch.width() - (btn_w * 3.0 + gap * 2.0)) / 2.0;
        let y = notch.center().y - btn_h / 2.0;
        let maxed = ctx.input(|i| i.viewport().maximized.unwrap_or(false));
        let items: [(&str, &str, bool); 3] = [
            ("min", "Свернуть", false),
            ("max", if maxed { "Восстановить" } else { "Развернуть" }, false),
            ("close", "Закрыть", true),
        ];
        for (i, (kind, name, is_close)) in items.iter().enumerate() {
            let rect = Rect::from_min_size(pos2(start_x + i as f32 * (btn_w + gap), y), vec2(btn_w, btn_h));
            let id = ui.id().with(("winbtn", *kind));
            let resp = ui.interact(rect, id, Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
            let h = theme::anim_bool(ctx, id.with("h"), resp.hovered(), 0.12);
            let down = resp.is_pointer_button_down_on();
            if h > 0.0 {
                let fill = if *is_close {
                    theme::with_alpha(Color32::from_rgb(232, 48, 60), if down { 0.95 } else { 0.85 } * h)
                } else {
                    theme::glass(if down { 0.20 } else { 0.12 } * h)
                };
                ui.painter().rect_filled(rect, widgets::cr(7.0), fill);
            }
            let c = rect.center();
            let col = theme::lerp_color(theme::text_dim(), theme::text(), h);
            let ir = Rect::from_center_size(c, Vec2::splat(12.0));
            match *kind {
                "min" => widgets::vector_icon(ui, ir, "minus", col, 1.5),
                "max" => widgets::vector_icon(ui, ir, if maxed { "restore" } else { "square" }, col, 1.5),
                _ => widgets::vector_icon(ui, ir, "close", col, 1.6),
            }
            named(resp.clone(), name);
            if resp.clicked() {
                match *kind {
                    "min" => ctx.send_viewport_cmd(egui::ViewportCommand::Minimized(true)),
                    "max" => ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(!maxed)),
                    _ => {
                        let _ = self.save_settings_now();
                        ctx.send_viewport_cmd(egui::ViewportCommand::Close);
                    }
                }
            }
        }
    }

    pub(super) fn sidebar_ui(&mut self, ui: &mut Ui, ctx: &egui::Context, side_rect: Rect, collapse_t: f32) {
        let collapsed = collapse_t > 0.5;
        let w = side_rect.width();
        let alpha = (1.0 - collapse_t).clamp(0.0, 1.0);
        let top_rect = Rect::from_min_size(side_rect.min, vec2(w, (side_rect.height() - 56.0).max(0.0)));
        let bottom_rect = Rect::from_min_size(pos2(side_rect.left(), side_rect.bottom() - 56.0), vec2(w, 56.0));
        let pad = if collapsed { ((w - 44.0) / 2.0).max(6.0) } else { 10.0 };

        // Brand row.
        let brand = Rect::from_min_size(pos2(side_rect.left() + pad, top_rect.top() + 16.0), vec2(w - pad * 2.0, 28.0));
        let mark = if collapsed { Rect::from_center_size(pos2(brand.center().x, brand.center().y), Vec2::splat(26.0)) } else { Rect::from_min_size(pos2(brand.left(), brand.center().y - 12.0), Vec2::splat(24.0)) };
        ui.painter().rect_filled(mark, widgets::cr(7.0), theme::accent());
        ui.painter().text(mark.center(), Align2::CENTER_CENTER, "U", theme::extrabold(14.0), Color32::WHITE);
        if alpha > 0.01 {
            let col = theme::with_alpha(theme::text(), alpha);
            let g = widgets::galley_nowrap(ui, "URV Cards", theme::semibold(16.0), col);
            ui.painter().galley(pos2(mark.right() + 10.0, brand.center().y - g.size().y / 2.0), g, col);
        }

        // Nav items.
        let nav_top = brand.bottom() + 14.0;
        let nav_items: [(Page, &str, char); 2] = [(Page::Catalog, "Каталог", icon::LIBRARY), (Page::Import, "Импорт с Chub", icon::LINK)];
        let item_w = w - pad * 2.0;
        for (i, (page, label, glyph)) in nav_items.iter().enumerate() {
            let rect = Rect::from_min_size(pos2(side_rect.left() + pad, nav_top + i as f32 * 46.0), vec2(item_w, 42.0));
            let id = ui.id().with(("nav", label));
            let resp = ui.interact(rect, id, Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
            let selected = self.page == *page && !self.settings_open;
            let h = theme::anim_bool(ctx, id.with("h"), resp.hovered(), 0.14);
            let s = theme::anim_bool(ctx, id.with("s"), selected, 0.18);
            let down = resp.is_pointer_button_down_on();
            let fill_a = 0.05 * h * (1.0 - s) + 0.10 * s + if down { 0.05 } else { 0.0 };
            if fill_a > 0.002 {
                ui.painter().rect_filled(rect, widgets::cr(12.0), theme::glass(fill_a));
            }
            let fg = theme::lerp_color(theme::text_dim(), theme::text(), s.max(h * 0.7));
            widgets::icon_at(ui, pos2(rect.left() + 20.0, rect.center().y), *glyph, 19.0, fg);
            if alpha > 0.01 {
                let g = widgets::galley(
                    ui,
                    label,
                    if selected { theme::semibold(14.5) } else { theme::medium(14.5) },
                    fg,
                    rect.width() - 48.0,
                );
                ui.painter().galley(pos2(rect.left() + 40.0, rect.center().y - g.size().y / 2.0), g, theme::with_alpha(fg, alpha));
            }
            named(resp.clone(), label);
            if resp.clicked() {
                self.page = *page;
                ctx.request_repaint();
            }
        }

        // Divider.
        let div_y = nav_top + 2.0 * 46.0 + 8.0;
        ui.painter().hline(
            (side_rect.left() + 14.0)..=(side_rect.right() - 14.0),
            div_y,
            Stroke::new(1.0, theme::glass(0.07)),
        );

        // "ФОРКИ" heading.
        if alpha > 0.01 {
            let col = theme::with_alpha(theme::text_faint(), alpha);
            let g = widgets::galley_nowrap(ui, "ФОРКИ", theme::semibold(11.5), col);
            ui.painter().galley(pos2(side_rect.left() + 22.0, div_y + 16.0), g, col);
            let count = plural_ru(self.catalog.len(), "карточка", "карточки", "карточек");
            let cg = widgets::galley_nowrap(ui, &count, theme::regular(12.0), col);
            ui.painter().galley(
                pos2(side_rect.right() - 18.0 - cg.size().x, div_y + 16.0),
                cg,
                col,
            );
        }

        // Fork list.
        let list_top = div_y + 40.0;
        let list_rect = Rect::from_min_max(pos2(side_rect.left(), list_top), pos2(side_rect.right(), top_rect.bottom() - 6.0));
        if list_rect.height() > 20.0 {
            let forks: Vec<(String, String, String)> = self
                .catalog
                .iter()
                .map(|c| (c.file.clone(), c.name.clone(), c.avatar_url.clone()))
                .collect();
            let mut goto: Option<(String, String)> = None;
            ui.scope_builder(
                egui::UiBuilder::new().max_rect(list_rect).layout(Layout::top_down(Align::Min)),
                |ui| {
                    egui::ScrollArea::vertical()
                        .id_salt("side-forks")
                        .auto_shrink([false, false])
                        .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::AlwaysHidden)
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing.y = 2.0;
                            for (file, name, avatar) in &forks {
                                let row = Rect::from_min_size(
                                    pos2(side_rect.left() + pad, ui.cursor().top()),
                                    vec2(w - pad * 2.0, 48.0),
                                );
                                let (_, resp) = ui.allocate_exact_size(vec2(w - pad * 2.0, 48.0), Sense::click());
                                let resp = resp.on_hover_cursor(CursorIcon::PointingHand);
                                let selected = self.selected_fork.as_deref() == Some(file.as_str());
                                let h = theme::anim_bool(ctx, resp.id.with("h"), resp.hovered(), 0.12);
                                let fill_a = 0.07 * h * if selected { 0.0 } else { 1.0 } + if selected { 0.10 } else { 0.0 } + if resp.is_pointer_button_down_on() { 0.05 } else { 0.0 };
                                if fill_a > 0.002 {
                                    ui.painter().rect_filled(row, widgets::cr(10.0), theme::glass(fill_a));
                                }
                                let thumb_size = if collapsed { 36.0 } else { 32.0 };
                                let thumb = Rect::from_min_size(
                                    pos2(if collapsed { row.center().x - thumb_size / 2.0 } else { row.left() + 5.0 }, row.center().y - thumb_size / 2.0),
                                    Vec2::splat(thumb_size),
                                );
                                if let Some(tex) = self.cover_tex(avatar) {
                                    ui.put(
                                        thumb,
                                        egui::Image::new(egui::load::SizedTexture::new(tex.id(), thumb.size()))
                                            .corner_radius(widgets::cr(5.0))
                                            .fit_to_exact_size(thumb.size()),
                                    );
                                } else {
                                    ui.painter().rect_filled(thumb, widgets::cr(5.0), theme::glass(0.08));
                                    let ch = name.chars().next().unwrap_or('?').to_uppercase().next().unwrap_or('?');
                                    ui.painter().text(thumb.center(), Align2::CENTER_CENTER, ch.to_string(), theme::semibold(13.0), theme::with_alpha(theme::accent(), 0.9));
                                }
                                if alpha > 0.01 {
                                    let text_x = row.left() + 45.0;
                                    let text_w = row.right() - text_x - 6.0;
                                    let name_col = theme::with_alpha(if selected { theme::text() } else { theme::text() }, alpha);
                                    let g = widgets::galley(ui, name, theme::medium(14.0), name_col, text_w);
                                    let mut clipped = g.clone();
                                    let max_w = text_w;
                                    if g.rows.len() > 1 || g.size().x > max_w + 1.0 {
                                        // elide to one line
                                        let mut chars: Vec<char> = name.chars().collect();
                                        loop {
                                            let s: String = chars.iter().collect::<String>() + "…";
                                            let gg = widgets::galley_nowrap(ui, &s, theme::medium(14.0), name_col);
                                            if gg.size().x <= max_w || chars.len() <= 1 {
                                                clipped = gg;
                                                break;
                                            }
                                            chars.pop();
                                        }
                                    }
                                    ui.painter().galley(pos2(text_x, row.center().y - 17.0), clipped, name_col);
                                    let sub_col = theme::with_alpha(theme::text_faint(), alpha);
                                    let sg = widgets::galley_nowrap(ui, "Форк · RU", theme::regular(12.0), sub_col);
                                    ui.painter().galley(pos2(text_x, row.center().y + 3.0), sg, sub_col);
                                }
                                if resp.clicked() {
                                    goto = Some((file.clone(), name.clone()));
                                }
                            }
                        });
                },
            );
            if let Some((file, name)) = goto {
                self.page = Page::Catalog;
                self.filter = Filter::All;
                self.search = name;
                self.selected_fork = Some(file);
                self.settings_open = false;
                ctx.request_repaint();
            }
        }

        // Bottom "Настройки".
        ui.painter().hline(
            (side_rect.left() + 14.0)..=(side_rect.right() - 14.0),
            bottom_rect.top(),
            Stroke::new(1.0, theme::glass(0.07)),
        );
        let row = Rect::from_min_size(pos2(bottom_rect.left() + pad, bottom_rect.top() + 8.0), vec2(w - pad * 2.0, 42.0));
        let id = ui.id().with("nav-settings");
        let resp = ui.interact(row, id, Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
        let h = theme::anim_bool(ctx, id.with("h"), resp.hovered(), 0.14);
        let s = theme::anim_bool(ctx, id.with("s"), self.settings_open, 0.18);
        let fill_a = 0.06 * h * (1.0 - s) + 0.10 * s + if resp.is_pointer_button_down_on() { 0.05 } else { 0.0 };
        if fill_a > 0.002 {
            ui.painter().rect_filled(row, widgets::cr(12.0), theme::glass(fill_a));
        }
        let fg = theme::lerp_color(theme::text_dim(), theme::text(), s.max(h * 0.7));
        let icon_cx = if collapsed { row.center().x } else { row.left() + 20.0 };
        widgets::icon_at(ui, pos2(icon_cx, row.center().y), icon::SETTINGS, 19.0, fg);
        if alpha > 0.01 {
            let g = widgets::galley(ui, "Настройки", theme::medium(14.5), fg, row.width() - 48.0);
            ui.painter().galley(pos2(row.left() + 40.0, row.center().y - g.size().y / 2.0), g, theme::with_alpha(fg, alpha));
        }
        named(resp.clone(), "Настройки");
        if resp.clicked() {
            self.open_settings(ctx, SettingsTab::General);
        }
    }

    pub(super) fn catalog_ui(&mut self, ui: &mut Ui, ctx: &egui::Context) {
        let q = self.search.trim().to_lowercase();
        let filters: [(Filter, &str); 3] = [(Filter::All, "Все"), (Filter::Forks, "Форки"), (Filter::Sources, "Исходники")];
        egui::ScrollArea::vertical()
            .id_salt("catalog-scroll")
            .auto_shrink([false, false])
            .show(ui, |ui| {
                egui::Frame::new()
                    .inner_margin(egui::Margin { left: 28, right: 28, top: 6, bottom: 28 })
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            ui.spacing_mut().item_spacing.x = 8.0;
                            for (f, label) in filters {
                                if widgets::chip(ui, label, self.filter == f).clicked() {
                                    self.filter = f;
                                }
                            }
                        });
                        ui.add_space(14.0);

                        let empty_all = self.catalog.is_empty() && self.sources.is_empty() && !self.catalog_loading && !self.sources_loading;
                        if empty_all && q.is_empty() {
                            ui.add_space(70.0);
                            let mut import_clicked = false;
                            ui.vertical_centered(|ui| {
                                let (ir, _) = ui.allocate_exact_size(Vec2::splat(64.0), Sense::hover());
                                ui.painter().circle_filled(ir.center(), 32.0, theme::glass(0.05));
                                widgets::vector_icon(ui, Rect::from_center_size(ir.center(), Vec2::splat(28.0)), "book", theme::text_dim(), 1.6);
                                ui.add_space(10.0);
                                ui.label(egui::RichText::new("В каталоге пока пусто").font(theme::bold(20.0)).color(theme::text()));
                                ui.add_space(4.0);
                                ui.label(
                                    egui::RichText::new("Импортируйте карточку с Chub: она сохранится в исходники, а форк появится здесь.")
                                        .font(theme::regular(13.5))
                                        .color(theme::text_dim()),
                                );
                                ui.add_space(16.0);
                                if widgets::pill(ui, "Импорт с Chub", Some(icon::DOWNLOAD), true, true).clicked() {
                                    import_clicked = true;
                                }
                            });
                            if import_clicked {
                                self.page = Page::Import;
                            }
                            return;
                        }

                        let forks: Vec<CardView> = if self.filter != Filter::Sources {
                            self.catalog
                                .iter()
                                .filter(|c| q.is_empty() || c.name.to_lowercase().contains(&q) || c.file.to_lowercase().contains(&q))
                                .map(|c| CardView {
                                    kind: CardKind::Fork { file: c.file.clone() },
                                    title: c.name.clone(),
                                    avatar: c.avatar_url.clone(),
                                    path: c.path.clone(),
                                })
                                .collect()
                        } else {
                            Vec::new()
                        };
                        let sources: Vec<CardView> = if self.filter != Filter::Forks && !self.sources.is_empty() {
                            self.sources
                                .iter()
                                .filter(|s| q.is_empty() || s.name.to_lowercase().contains(&q) || s.file.to_lowercase().contains(&q))
                                .map(|s| CardView {
                                    kind: CardKind::Source { file: s.file.clone() },
                                    title: s.name.clone(),
                                    avatar: s.avatar_url.clone(),
                                    path: s.path.clone(),
                                })
                                .collect()
                        } else {
                            Vec::new()
                        };

                        if forks.is_empty() && sources.is_empty() {
                            ui.add_space(70.0);
                            ui.vertical_centered(|ui| {
                                let (ir, _) = ui.allocate_exact_size(Vec2::splat(56.0), Sense::hover());
                                ui.painter().circle_filled(ir.center(), 28.0, theme::glass(0.05));
                                widgets::icon_at(ui, ir.center(), icon::SEARCH, 22.0, theme::text_dim());
                                ui.add_space(10.0);
                                ui.label(egui::RichText::new("Ничего не найдено").font(theme::bold(18.0)).color(theme::text()));
                                ui.add_space(3.0);
                                ui.label(
                                    egui::RichText::new(format!("По запросу «{}» карточек нет.", self.search.trim()))
                                        .font(theme::regular(13.0))
                                        .color(theme::text_dim()),
                                );
                            });
                            return;
                        }

                        if !forks.is_empty() {
                            let sub = format!("{} · переведены DeepL", plural_ru(forks.len(), "карточка", "карточки", "карточек"));
                            self.shelf(ui, ctx, "Форки", &sub, &forks);
                        }
                        if !sources.is_empty() {
                            let sub = format!("{} · Chub", plural_ru(sources.len(), "исходник", "исходника", "исходников"));
                            self.shelf(ui, ctx, "Исходники", &sub, &sources);
                        }
                    });
            });
    }

    fn shelf(&mut self, ui: &mut Ui, ctx: &egui::Context, title: &str, subtitle: &str, cards: &[CardView]) {
        ui.add_space(10.0);
        let (hr, _) = ui.allocate_exact_size(vec2(ui.available_width(), 30.0), Sense::hover());
        let tg = widgets::galley_nowrap(ui, title, theme::bold(24.0), theme::text());
        let th = tg.size().y;
        ui.painter().galley(pos2(hr.left(), hr.center().y - th / 2.0), tg, theme::text());
        let sg = widgets::galley_nowrap(ui, subtitle, theme::regular(13.0), theme::text_dim());
        let sg_h = sg.size().y;
        ui.painter().galley(
            pos2(hr.left() + 0.0, hr.bottom() + 2.0),
            sg,
            theme::text_dim(),
        );
        ui.add_space(sg_h + 14.0);

        let avail = ui.available_width();
        let cols = (((avail + CARD_GAP) / (CARD + CARD_GAP)).floor() as usize).max(1);
        for row in cards.chunks(cols) {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = CARD_GAP;
                for c in row {
                    self.draw_card(ui, ctx, c);
                }
            });
            ui.add_space(14.0);
        }
    }

    fn draw_card(&mut self, ui: &mut Ui, ctx: &egui::Context, card: &CardView) {
        let is_fork = matches!(card.kind, CardKind::Fork { .. });
        let busy = self
            .fork_busy
            .as_ref()
            .map(|b| matches!(&card.kind, CardKind::Source { file } if *file == b.source_file))
            .unwrap_or(false);

        {
            let (full, _) = ui.allocate_exact_size(vec2(CARD, CARD_H), Sense::hover());
            let rect = Rect::from_min_size(full.min, Vec2::splat(CARD));
            let resp = ui.interact(rect, ui.id().with(("card", &card.path)), if busy { Sense::hover() } else { Sense::click() });
            let resp = resp.on_hover_cursor(if busy { CursorIcon::Default } else { CursorIcon::PointingHand });
            let hovered = resp.hovered() && !busy;
            let h = theme::anim_bool(ctx, resp.id.with("h"), hovered, 0.16);
            let down = resp.is_pointer_button_down_on();
            let scale = 1.0 - 0.04 * if down { 1.0 } else { 0.0 };
            let zoom = (1.0 + 0.06 * h) * scale;

            if h > 0.01 {
                widgets::soft_shadow(ui, rect, 10.0, 30.0, 0.5 * h);
            }
            if let Some(tex) = self.cover_tex(&card.avatar) {
                let half = 0.5 / zoom;
                let uv = Rect::from_min_max(pos2(0.5 - half, 0.5 - half), pos2(0.5 + half, 0.5 + half));
                ui.put(
                    rect,
                    egui::Image::new(egui::load::SizedTexture::new(tex.id(), rect.size()))
                        .uv(uv)
                        .corner_radius(widgets::cr(theme::card_radius()))
                        .fit_to_exact_size(rect.size()),
                );
            } else {
                ui.painter().rect_filled(rect, widgets::cr(theme::card_radius()), theme::glass(0.07));
                widgets::vector_icon(ui, Rect::from_center_size(rect.center(), Vec2::splat(44.0)), "image", theme::text_faint(), 1.5);
            }
            if busy {
                ui.painter().rect_filled(rect, widgets::cr(theme::card_radius()), theme::shade(0.40));
            } else if h > 0.01 {
                ui.painter().rect_filled(rect, widgets::cr(theme::card_radius()), theme::shade(0.28 * h));
            }

            // Status badge: RU accent for forks, EN white 0.14 for sources.
            let (badge_text, badge_fill, badge_fg) = if is_fork {
                ("RU", theme::accent(), Color32::WHITE)
            } else {
                ("EN", theme::glass(0.14), theme::text())
            };
            let bg = widgets::galley_nowrap(ui, badge_text, theme::semibold(11.0), badge_fg);
            let br = Rect::from_min_size(pos2(rect.left() + 8.0, rect.top() + 8.0), vec2(bg.size().x + 14.0, 20.0));
            ui.painter().rect_filled(br, widgets::cr(6.0), if busy { theme::glass(0.10) } else { badge_fill });
            let bfg = if busy { theme::with_alpha(badge_fg, 0.55) } else { badge_fg };
            ui.painter().galley(pos2(br.center().x - bg.size().x / 2.0, br.center().y - bg.size().y / 2.0), bg, bfg);

            // Hover action button.
            let btn_hovered = hovered && ctx.pointer_hover_pos().map(|p| p.distance(rect.center()) <= 26.0).unwrap_or(false);
            let bh = theme::anim_bool(ctx, resp.id.with("btn"), btn_hovered, 0.12);
            let pressed = down && btn_hovered;
            let mut menu_clicked = false;
            if h > 0.02 && !busy {
                let r = 22.0 * (1.0 + 0.06 * bh) * if pressed { 0.94 } else { 1.0 };
                let fill = theme::lerp_color(Color32::from_black_alpha(158), theme::accent(), bh * 0.85);
                ui.painter().circle_filled(rect.center() + vec2(0.0, 2.0), r, theme::shade(0.25 * h));
                ui.painter().circle_filled(rect.center(), r, theme::with_alpha(fill, h));
                let icol = theme::with_alpha(Color32::WHITE, h);
                if is_fork {
                    widgets::vector_icon(ui, Rect::from_center_size(rect.center(), Vec2::splat(20.0)), "zap", icol, 1.8);
                } else {
                    widgets::icon_at(ui, rect.center(), icon::FOLDER_OPEN, 19.0, icol);
                }
            }

            // "⋮" card menu button on hover (same hit area as the card, so no hover fight).
            let mrect = Rect::from_min_size(pos2(rect.right() - 36.0, rect.top() + 8.0), Vec2::splat(28.0));
            let pointer = ctx.pointer_interact_pos();
            let in_menu = pointer.map(|p| mrect.contains(p)).unwrap_or(false);
            let mh = theme::anim_bool(ctx, resp.id.with("mh"), in_menu && hovered, 0.12);
            if h > 0.05 && !busy {
                ui.painter().circle_filled(mrect.center(), 14.0, theme::shade((0.45 + 0.10 * mh) * h));
                widgets::icon_at(ui, mrect.center(), icon::ELLIPSIS_VERTICAL, 17.0, theme::with_alpha(theme::text(), h.max(0.0)));
            }
            if resp.clicked() && !busy {
                if in_menu {
                    menu_clicked = true;
                    let target = match &card.kind {
                        CardKind::Fork { file } => MenuTarget::Fork { file: file.clone(), title: card.title.clone(), path: card.path.clone() },
                        CardKind::Source { file } => MenuTarget::Source { file: file.clone(), name: card.title.clone(), path: card.path.clone() },
                    };
                    self.menu = Some(CardMenu { target, pos: pos2(mrect.left() - 4.0, mrect.bottom() + 4.0), opened_at: self.now });
                } else {
                    match &card.kind {
                        CardKind::Fork { .. } => {
                            if let Err(e) = open_folder(&card.path) {
                                self.toast(e, ToastKind::Error, None);
                            }
                        }
                        CardKind::Source { file } => {
                            self.start_fork(card.path.clone(), file.clone(), card.title.clone(), ctx);
                        }
                    }
                }
            }
            let _ = menu_clicked;

            // Caption under the cover.
            let cap_y = rect.bottom() + 8.0;
            if busy {
                let elapsed = self.now - self.fork_busy.as_ref().map(|b| b.started).unwrap_or(self.now);
                let prog = (0.04 + 0.91 * (1.0 - (-elapsed / 10.0).exp())) as f32;
                let prog = prog.clamp(0.04, 0.95);
                let bar = Rect::from_min_size(pos2(rect.left(), cap_y + 4.0), vec2(CARD, 3.0));
                ui.painter().rect_filled(bar, widgets::cr(2.0), theme::glass(0.12));
                let fill = Rect::from_min_size(bar.min, vec2(CARD * prog, 3.0));
                ui.painter().rect_filled(fill, widgets::cr(2.0), theme::accent());
                let text = format!("Перевод через DeepL… {}%", (prog * 100.0).round() as i64);
                let g = widgets::galley(ui, &text, theme::regular(12.5), theme::text_dim(), CARD);
                ui.painter().galley(pos2(rect.left(), cap_y + 12.0), g, theme::text_dim());
            }

            // Two-line title.
            let title_font = theme::semibold(14.5);
            let g = fit_lines(ui, &card.title, title_font.clone(), CARD, 2);
            ui.painter().galley(pos2(rect.left(), cap_y), g, theme::text());
            if !busy {
                let cap = if is_fork { "Форк · RU" } else { "Исходник · EN" };
                let cg = widgets::galley(ui, cap, theme::regular(13.0), theme::text_dim(), CARD);
                ui.painter().galley(pos2(rect.left(), cap_y + 44.0), cg, theme::text_dim());
            }
        }
    }

    pub(super) fn import_ui(&mut self, ui: &mut Ui, ctx: &egui::Context) {
        let self_page = self.page;
        let _ = self_page;
        egui::ScrollArea::vertical()
            .id_salt("import-scroll")
            .auto_shrink([false, false])
            .show(ui, |ui| {
                let full_w = ui.available_width();
                let col_w = (full_w - 48.0).clamp(260.0, 760.0);
                let pad = ((full_w - col_w) / 2.0).max(24.0);
                egui::Frame::new()
                    .inner_margin(egui::Margin { left: pad as i8, right: pad as i8, top: 30, bottom: 32 })
                    .show(ui, |ui| {
                        ui.set_width(col_w);
                        ui.label(egui::RichText::new("Импорт с Chub").font(theme::bold(36.0)).color(theme::text()));
                        ui.add_space(8.0);
                        ui.label(
                            egui::RichText::new("Вставьте ссылку на карточку с chub.ai. Карточка сохранится в папку исходников, а форк можно сделать сразу.")
                                .font(theme::regular(13.5))
                                .color(theme::text_dim()),
                        );
                        ui.add_space(20.0);
                        let ir = widgets::text_input(
                            ui,
                            "import-link",
                            &mut self.import_link,
                            "https://chub.ai/characters/…",
                            col_w,
                            42.0,
                            21.0,
                            14.5,
                            false,
                            Some(icon::LINK),
                            None,
                            true,
                            !self.import_busy,
                        );
                        let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
                        if enter && !self.import_busy && !self.import_link.trim().is_empty() {
                            self.start_import(ctx);
                        }
                        let _ = ir;
                        if let Some(err) = self.import_error.clone() {
                            ui.add_space(8.0);
                            let msg = if err.to_lowercase().starts_with("ошибка") { err } else { format!("Ошибка: {}", err) };
                            ui.label(egui::RichText::new(msg).font(theme::regular(13.0)).color(theme::ERROR));
                        }
                        ui.add_space(14.0);
                        ui.horizontal(|ui| {
                            ui.spacing_mut().item_spacing.x = 10.0;
                            let can_import = !self.import_busy && !self.import_link.trim().is_empty();
                            if widgets::pill(ui, "Импортировать", Some(icon::DOWNLOAD), true, can_import).clicked() {
                                self.start_import(ctx);
                            }
                            let can_clear = !self.import_busy && (!self.import_link.is_empty() || self.import_error.is_some() || self.preview.is_some());
                            if widgets::pill(ui, "Очистить", None, false, can_clear).clicked() {
                                self.import_link.clear();
                                self.import_error = None;
                                self.preview = None;
                            }
                        });
                        if self.import_busy {
                            ui.add_space(14.0);
                            ui.horizontal(|ui| {
                                let (dr, _) = ui.allocate_exact_size(vec2(26.0, 16.0), Sense::hover());
                                for i in 0..3 {
                                    let a = ((self.now * 5.0 + i as f64 * 0.7).sin() as f32) * 0.5 + 0.5;
                                    let c = theme::with_alpha(theme::text_dim(), 0.25 + 0.75 * a);
                                    ui.painter().circle_filled(pos2(dr.left() + 4.0 + i as f32 * 7.0, dr.center().y), 2.5, c);
                                }
                                ui.label(egui::RichText::new("Скачиваю карточку с Chub…").font(theme::regular(13.5)).color(theme::text_dim()));
                            });
                        }
                        if let Some(p) = self.preview.clone() {
                            let src = self.sources.iter().find(|s| s.path == p.path).cloned();
                            let name = src.as_ref().map(|s| s.name.clone()).unwrap_or_else(|| p.title.clone());
                            let avatar = src.as_ref().map(|s| s.avatar_url.clone()).unwrap_or_default();
                            let file = src.as_ref().map(|s| s.file.clone()).unwrap_or_default();
                            ui.add_space(22.0);
                            let mut fork_clicked = false;
                            let mut open_clicked = false;
                            egui::Frame::new()
                                .fill(theme::glass(0.05))
                                .stroke(Stroke::new(1.0, theme::glass(0.07)))
                                .corner_radius(widgets::cr(theme::panel_radius()))
                                .inner_margin(egui::Margin::same(14))
                                .show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    let inner_w = ui.available_width();
                                    ui.horizontal(|ui| {
                                        ui.spacing_mut().item_spacing.x = 14.0;
                                        let (crect, _) = ui.allocate_exact_size(Vec2::splat(96.0), Sense::hover());
                                        if let Some(tex) = self.cover_tex(&avatar) {
                                            ui.put(
                                                crect,
                                                egui::Image::new(egui::load::SizedTexture::new(tex.id(), crect.size()))
                                                    .corner_radius(widgets::cr(8.0))
                                                    .fit_to_exact_size(crect.size()),
                                            );
                                        } else {
                                            ui.painter().rect_filled(crect, widgets::cr(8.0), theme::glass(0.08));
                                            widgets::vector_icon(ui, Rect::from_center_size(crect.center(), Vec2::splat(32.0)), "image", theme::text_faint(), 1.5);
                                        }
                                        let mid_w = (inner_w - 96.0 - 14.0 - 14.0 - 240.0).max(100.0);
                                        ui.allocate_ui_with_layout(vec2(mid_w, 96.0), Layout::top_down(Align::Min), |ui| {
                                            ui.set_width(mid_w);
                                            ui.add_space(6.0);
                                            let g = fit_lines(ui, &name, theme::semibold(17.0), mid_w, 2);
                                            let h = g.size().y;
                                            ui.painter().galley(ui.cursor().min, g, theme::text());
                                            ui.add_space(h + 2.0);
                                            ui.label(egui::RichText::new("Сохранено в источники").font(theme::regular(13.0)).color(theme::text_dim()));
                                        });
                                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                            ui.spacing_mut().item_spacing.x = 8.0;
                                            if widgets::pill(ui, "Форк", None, true, !self.fork_busy.is_some() && !file.is_empty()).clicked() {
                                                fork_clicked = true;
                                            }
                                            if widgets::pill(ui, "Открыть папку", Some(icon::FOLDER_OPEN), false, true).clicked() {
                                                open_clicked = true;
                                            }
                                        });
                                    });
                                });
                            if fork_clicked {
                                self.start_fork(p.path.clone(), file.clone(), name.clone(), ctx);
                            }
                            if open_clicked {
                                if let Err(e) = open_folder(&p.path) {
                                    self.toast(e, ToastKind::Error, None);
                                }
                            }
                            ui.add_space(12.0);
                            let link_text = "Показать в каталоге";
                            let lg = widgets::galley_nowrap(ui, link_text, theme::semibold(13.5), theme::text());
                            let lw = lg.size().x + 22.0;
                            let (lrect, lresp) = ui.allocate_exact_size(vec2(lw, 24.0), Sense::click());
                            let lresp = lresp.on_hover_cursor(CursorIcon::PointingHand);
                            let lh = theme::anim_bool(ctx, lresp.id.with("h"), lresp.hovered(), 0.12);
                            let col = theme::lerp_color(theme::with_alpha(theme::text(), 0.86), Color32::WHITE, lh);
                            ui.painter().galley(pos2(lrect.left(), lrect.center().y - lg.size().y / 2.0), lg, col);
                            widgets::icon_at(ui, pos2(lrect.left() + lw - 10.0, lrect.center().y), icon::CHEVRON_RIGHT, 15.0, col);
                            if lh > 0.01 {
                                ui.painter().hline(
                                    lrect.x_range(),
                                    lrect.bottom() - 2.0,
                                    Stroke::new(1.0, theme::with_alpha(col, 0.7 * lh)),
                                );
                            }
                            if lresp.clicked() {
                                self.page = Page::Catalog;
                                self.filter = Filter::Sources;
                                self.search.clear();
                                self.selected_fork = None;
                            }
                        }
                    });
            });
    }
}

/// Text laid out in at most `max_lines` lines; the tail is cut with "…".
fn fit_lines(ui: &Ui, text: &str, font: egui::FontId, width: f32, max_lines: usize) -> std::sync::Arc<egui::Galley> {
    let full = widgets::galley(ui, text, font.clone(), theme::text(), width);
    if full.rows.len() <= max_lines {
        return full;
    }
    let chars: Vec<char> = text.chars().collect();
    let mut lo = 0usize;
    let mut hi = chars.len();
    let mut best: Option<std::sync::Arc<egui::Galley>> = None;
    while lo < hi {
        let mid = (lo + hi + 1) / 2;
        let cut: String = chars[..mid].iter().collect::<String>();
        let s = format!("{}…", cut.trim_end());
        let g = widgets::galley(ui, &s, font.clone(), theme::text(), width);
        if g.rows.len() <= max_lines {
            best = Some(g);
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    match best {
        Some(g) => g,
        None => {
            let s = format!("{}…", chars.first().map(|c| c.to_string()).unwrap_or_default());
            widgets::galley(ui, &s, font, theme::text(), width)
        }
    }
}
