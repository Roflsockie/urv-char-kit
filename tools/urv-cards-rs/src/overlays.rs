//! Overlays: settings sheet, card context menu, delete dialog, toasts.
use super::*;
use crate::widgets::{self, named};

const SETTING_GENERAL: [(&str, &str); 4] = [
    ("Папка карточек", "Папка, где лежат форки и импортированные исходники"),
    ("Язык перевода", "Язык, на который переводится карточка"),
    ("Проверять карточку после форка", "После перевода карточка проверяется по правилам URV"),
    ("Напоминание", "В карточку записывается точный REF из RULES.md"),
];
const SETTING_DEEPL: [(&str, &str); 2] = [
    ("Ключ DeepL", "Ключ хранится в settings.json на этом компьютере"),
    ("Проверка ключа", "Расход знаков DeepL за текущий период"),
];

fn hit(q: &str, title: &str, desc: &str, tab: &str) -> bool {
    q.is_empty()
        || title.to_lowercase().contains(q)
        || desc.to_lowercase().contains(q)
        || tab.to_lowercase().contains(q)
}

impl App {
    pub(super) fn open_settings(&mut self, ctx: &egui::Context, tab: SettingsTab) {
        self.settings_open = true;
        self.settings_tab = tab;
        self.settings_page = false;
        self.menu = None;
        self.request_usage(ctx, false);
        ctx.request_repaint();
    }

    pub(super) fn overlays(&mut self, ctx: &egui::Context) {
        self.settings_sheet(ctx);
        self.card_menu(ctx);
        self.delete_dialog(ctx);
        self.toasts_ui(ctx);
        if self.settings_open {
            let screen = ctx.screen_rect();
            if screen.width() < 860.0 {
                egui::Area::new(egui::Id::new("win-buttons-over-sheet"))
                    .order(egui::Order::Foreground)
                    .fixed_pos(screen.min)
                    .show(ctx, |ui| {
                        ui.set_clip_rect(screen);
                        self.window_buttons_ui(ui, ctx, Rect::from_min_size(screen.min, vec2(screen.width(), TITLEBAR_H)), screen);
                    });
            }
        }
    }

    fn card_menu(&mut self, ctx: &egui::Context) {
        let Some(menu) = self.menu.clone() else { return };
        let screen = ctx.screen_rect();
        let w = 252.0;
        let row_h = 36.0;
        let h = row_h * 3.0 + 12.0;
        let x = menu.pos.x.min(screen.right() - w - 8.0).max(screen.left() + 8.0);
        let y = menu.pos.y.min(screen.bottom() - h - 8.0).max(screen.top() + 8.0);
        let rect = Rect::from_min_size(pos2(x, y), vec2(w, h));
        let mut action: Option<(&str, MenuTarget)> = None;
        let mut close = false;
        egui::Area::new(egui::Id::new("card-menu"))
            .order(egui::Order::Foreground)
            .fixed_pos(rect.min)
            .show(ctx, |ui| {
                ui.set_clip_rect(screen);
                let (r, _) = ui.allocate_exact_size(rect.size(), Sense::hover());
                widgets::soft_shadow(ui, r, 12.0, 34.0, 0.6);
                ui.painter().rect_filled(r, widgets::cr(theme::panel_radius()), theme::MENU);
                ui.painter().rect_stroke(r, widgets::cr(theme::panel_radius()), Stroke::new(1.0, theme::glass(0.08)), StrokeKind::Inside);
                ui.scope_builder(
                    egui::UiBuilder::new().max_rect(r.shrink(6.0)).layout(Layout::top_down(Align::Min)),
                    |ui| {
                        ui.spacing_mut().item_spacing.y = 0.0;
                        if widgets::menu_row(ui, "Открыть папку карточки", Some(icon::FOLDER_OPEN), false).clicked() {
                            action = Some(("open", menu.target.clone()));
                        }
                        if widgets::menu_row(ui, "Скопировать путь", Some(icon::COPY), false).clicked() {
                            action = Some(("copy", menu.target.clone()));
                        }
                        if widgets::menu_row(ui, "Удалить…", Some(icon::TRASH_2), true).clicked() {
                            action = Some(("delete", menu.target.clone()));
                        }
                    },
                );
            });
        let pointer = ctx.pointer_interact_pos();
        let outside_click = ctx.input(|i| i.pointer.any_click()) && pointer.map(|p| !rect.contains(p)).unwrap_or(true) && self.now - menu.opened_at > 0.08;
        if outside_click {
            close = true;
        }
        if let Some((kind, target)) = action {
            close = true;
            match kind {
                "open" => {
                    let path = match &target {
                        MenuTarget::Fork { path, .. } => path.clone(),
                        MenuTarget::Source { path, .. } => path.clone(),
                    };
                    if let Err(e) = open_folder(&path) {
                        self.toast(e, ToastKind::Error, None);
                    }
                }
                "copy" => {
                    let path = match &target {
                        MenuTarget::Fork { path, .. } => path.clone(),
                        MenuTarget::Source { path, .. } => path.clone(),
                    };
                    ctx.copy_text(path.to_string_lossy().to_string());
                    self.toast("Путь скопирован", ToastKind::Ok, None);
                }
                _ => self.dialog = Some(DeleteDialog { target }),
            }
        }
        if close {
            self.menu = None;
        }
        ctx.request_repaint();
    }

    fn delete_dialog(&mut self, ctx: &egui::Context) {
        let Some(d) = self.dialog.clone() else { return };
        let screen = ctx.screen_rect();
        let card = Rect::from_center_size(screen.center(), vec2(420.0, 208.0));
        let (name, subtitle) = match &d.target {
            MenuTarget::Fork { title, .. } => (title.clone(), "Форк будет удалён с диска. Это действие нельзя отменить."),
            MenuTarget::Source { name, .. } => (name.clone(), "Исходник будет удалён с диска. Это действие нельзя отменить."),
        };
        let mut cancel = false;
        let mut confirm = false;
        egui::Area::new(egui::Id::new("delete-dialog"))
            .order(egui::Order::Foreground)
            .fixed_pos(screen.min)
            .show(ctx, |ui| {
                ui.set_clip_rect(screen);
                let (full, scrim) = ui.allocate_exact_size(screen.size(), Sense::click());
                ui.painter().rect_filled(full, 0.0, theme::shade(0.45));
                let ptr = ctx.pointer_interact_pos();
                if scrim.clicked() && ptr.map(|p| !card.contains(p)).unwrap_or(false) {
                    cancel = true;
                }
                widgets::soft_shadow(ui, card, 16.0, 46.0, 0.6);
                ui.painter().rect_filled(card, widgets::cr(theme::panel_radius()), theme::SURFACE);
                ui.painter().rect_stroke(card, widgets::cr(theme::panel_radius()), Stroke::new(1.0, theme::glass(0.08)), StrokeKind::Inside);
                ui.scope_builder(
                    egui::UiBuilder::new()
                        .max_rect(Rect::from_min_size(pos2(card.left() + 22.0, card.top() + 20.0), vec2(card.width() - 44.0, 24.0)))
                        .layout(Layout::left_to_right(Align::Center)),
                    |ui| {
                        ui.label(egui::RichText::new("Удалить карточку?").font(theme::bold(17.0)).color(theme::text()));
                    },
                );
                ui.scope_builder(
                    egui::UiBuilder::new()
                        .max_rect(Rect::from_min_size(pos2(card.left() + 22.0, card.top() + 56.0), vec2(card.width() - 44.0, 74.0)))
                        .layout(Layout::top_down(Align::Min)),
                    |ui| {
                        ui.set_width(card.width() - 44.0);
                        ui.label(egui::RichText::new(&name).font(theme::semibold(14.5)).color(theme::text()));
                        ui.add_space(5.0);
                        ui.label(egui::RichText::new(subtitle).font(theme::regular(13.0)).color(theme::text_dim()));
                    },
                );
                ui.scope_builder(
                    egui::UiBuilder::new()
                        .max_rect(Rect::from_min_size(pos2(card.left() + 22.0, card.bottom() - 22.0 - 38.0), vec2(card.width() - 44.0, 38.0)))
                        .layout(Layout::right_to_left(Align::Center)),
                    |ui| {
                        ui.spacing_mut().item_spacing.x = 8.0;
                        if widgets::pill(ui, "Удалить", None, true, true).clicked() {
                            confirm = true;
                        }
                        if widgets::pill(ui, "Отмена", None, false, true).clicked() {
                            cancel = true;
                        }
                    },
                );
            });
        if confirm {
            self.confirm_delete(ctx);
        } else if cancel {
            self.dialog = None;
        }
        ctx.request_repaint();
    }

    fn toasts_ui(&mut self, ctx: &egui::Context) {
        self.toasts.retain(|t| self.now - t.created < 4.4);
        if self.toasts.is_empty() {
            return;
        }
        let screen = ctx.screen_rect();
        let toasts = self.toasts.clone();
        let mut remove: Vec<u64> = Vec::new();
        let mut open: Option<(SettingsTab, u64)> = None;
        let mut y = screen.bottom() - 16.0;
        for t in toasts.iter().rev() {
            let age = (self.now - t.created) as f32;
            let appear = theme::ease_out((age / 0.18).clamp(0.0, 1.0));
            let out = if age > 4.1 { 1.0 - ((age - 4.1) / 0.22).clamp(0.0, 1.0) } else { 1.0 };
            let alpha = appear * out;
            let slide = (1.0 - appear) * 10.0;
            egui::Area::new(egui::Id::new(("toast", t.id)))
                .order(egui::Order::Foreground)
                .pivot(Align2::RIGHT_BOTTOM)
                .fixed_pos(pos2(screen.right() - 16.0, y + slide))
                .show(ctx, |ui| {
                    ui.multiply_opacity(alpha);
                    egui::Frame::new()
                        .fill(Color32::from_rgba_unmultiplied(38, 34, 42, 235))
                        .stroke(Stroke::new(1.0, theme::glass(0.08)))
                        .corner_radius(widgets::cr(12.0))
                        .inner_margin(egui::Margin::symmetric(14, 11))
                        .shadow(egui::epaint::Shadow { offset: [0, 8], blur: 26, spread: 0, color: Color32::from_black_alpha(110) })
                        .show(ui, |ui| {
                            ui.set_max_width(430.0);
                            ui.horizontal(|ui| {
                                ui.spacing_mut().item_spacing.x = 8.0;
                                let (ir, _) = ui.allocate_exact_size(vec2(18.0, 20.0), Sense::hover());
                                match t.kind {
                                    ToastKind::Ok => widgets::icon_at(ui, ir.center(), icon::CHECK, 16.0, theme::OK_GREEN),
                                    ToastKind::Error => widgets::vector_icon(ui, Rect::from_center_size(ir.center(), Vec2::splat(14.0)), "dot", theme::ERROR, 1.0),
                                    ToastKind::Info => widgets::icon_at(ui, ir.center(), icon::SPARKLES, 15.0, theme::text_dim()),
                                }
                                ui.add(
                                    egui::Label::new(egui::RichText::new(&t.text).font(theme::regular(13.5)).color(theme::text()))
                                        .wrap(),
                                );
                                if let Some(a) = t.action {
                                    if let ToastAction::OpenSettings(tab) = a {
                                        let g = widgets::galley_nowrap(ui, "Открыть настройки", theme::semibold(13.0), theme::text());
                                        let tw = g.size().x + 4.0;
                                        let (lr, lresp) = ui.allocate_exact_size(vec2(tw, 22.0), Sense::click());
                                        let lresp = lresp.on_hover_cursor(CursorIcon::PointingHand);
                                        let lh = theme::anim_bool(ctx, lresp.id.with("h"), lresp.hovered(), 0.12);
                                        let col = theme::lerp_color(Color32::from_gray(225), Color32::WHITE, lh);
                                        ui.painter().galley(pos2(lr.left(), lr.center().y - g.size().y / 2.0), g, col);
                                        if lh > 0.01 {
                                            ui.painter().hline(lr.x_range(), lr.bottom() - 3.0, Stroke::new(1.0, theme::with_alpha(col, 0.8 * lh)));
                                        }
                                        if lresp.clicked() {
                                            open = Some((tab, t.id));
                                        }
                                    }
                                }
                                let (xr, xresp) = ui.allocate_exact_size(Vec2::splat(22.0), Sense::click());
                                let xresp = xresp.on_hover_cursor(CursorIcon::PointingHand);
                                let xh = theme::anim_bool(ctx, xresp.id.with("h"), xresp.hovered(), 0.12);
                                if xh > 0.0 {
                                    ui.painter().circle_filled(xr.center(), 11.0, theme::glass(0.10 * xh));
                                }
                                widgets::vector_icon(ui, Rect::from_center_size(xr.center(), Vec2::splat(11.0)), "close", theme::lerp_color(theme::text_faint(), theme::text(), xh), 1.5);
                                if xresp.clicked() {
                                    remove.push(t.id);
                                }
                            });
                        });
                });
            y -= 62.0;
        }
        self.toasts.retain(|t| !remove.contains(&t.id));
        if let Some((tab, id)) = open {
            self.toasts.retain(|t| t.id != id);
            self.open_settings(ctx, tab);
            self.settings_page = true;
        }
        ctx.request_repaint();
    }

    fn settings_sheet(&mut self, ctx: &egui::Context) {
        let e = theme::anim_bool_linear(ctx, "settings-sheet", self.settings_open, 0.16);
        if e <= 0.003 {
            return;
        }
        let screen = ctx.screen_rect();
        let narrow = screen.width() < 860.0;
        let avail = screen.shrink2(vec2(24.0, 16.0));
        let base = if narrow {
            screen
        } else {
            Rect::from_center_size(screen.center(), vec2(avail.width().min(1080.0), avail.height().min(760.0)))
        };
        let rise = (1.0 - theme::ease_out(e)) * 14.0;
        let rect = base.translate(vec2(0.0, rise));

        let mut close = false;
        let mut goto_tab: Option<SettingsTab> = None;
        let mut back = false;
        let mut changed_key = false;
        let mut check_clicked = false;
        let mut save_clicked = false;
        let mut open_folder_clicked = false;
        let mut toggle_clicked = false;
        let mut lang_clicked = false;

        let mut ui_state = SheetUi {
            close: &mut close,
            goto_tab: &mut goto_tab,
            back: &mut back,
            changed_key: &mut changed_key,
            check_clicked: &mut check_clicked,
            save_clicked: &mut save_clicked,
            open_folder_clicked: &mut open_folder_clicked,
            toggle_clicked: &mut toggle_clicked,
            lang_clicked: &mut lang_clicked,
        };

        egui::Area::new(egui::Id::new("settings-sheet"))
            .order(egui::Order::Foreground)
            .fixed_pos(screen.min)
            .show(ctx, |ui| {
                ui.set_clip_rect(screen);
                let (full, scrim) = ui.allocate_exact_size(screen.size(), Sense::click());
                ui.painter().rect_filled(full, 0.0, theme::shade(0.45 * e));
                let ptr = ctx.pointer_interact_pos();
                if scrim.clicked() && ptr.map(|p| !rect.contains(p)).unwrap_or(false) {
                    *ui_state.close = true;
                }
                ui.multiply_opacity(e);
                widgets::soft_shadow(ui, rect, 18.0, 52.0, 0.65);
                ui.painter().rect_filled(rect, widgets::cr(theme::panel_radius()), theme::SURFACE);
                ui.painter().rect_stroke(rect, widgets::cr(theme::panel_radius()), Stroke::new(1.0, theme::glass(0.08)), StrokeKind::Inside);

                if narrow {
                    self.sheet_narrow(ui, ctx, rect, &mut ui_state);
                } else {
                    self.sheet_wide(ui, ctx, rect, &mut ui_state);
                }
            });

        if *ui_state.close {
            self.settings_open = false;
            ctx.request_repaint();
        }
        if let Some(t) = *ui_state.goto_tab {
            self.settings_tab = t;
            ctx.request_repaint();
        }
        if *ui_state.back {
            self.settings_page = false;
            ctx.request_repaint();
        }
        if *ui_state.changed_key {
            if self.usage.checked_key != effective_key(&self.settings, &self.cards) {
                self.usage.result = None;
                self.usage.loading = false;
            }
        }
        if *ui_state.check_clicked {
            self.request_usage(ctx, true);
        }
        if *ui_state.save_clicked {
            match self.save_settings_now() {
                Ok(()) => self.toast("Сохранено", ToastKind::Ok, None),
                Err(e) => self.toast(e, ToastKind::Error, None),
            }
            self.request_usage(ctx, true);
        }
        if *ui_state.open_folder_clicked {
            if let Err(e) = std::process::Command::new("explorer.exe")
                .arg(&self.cards)
                .spawn()
                .map(|_| ())
                .map_err(|e| format!("не удалось открыть папку: {e}"))
            {
                self.toast(e, ToastKind::Error, None);
            }
        }
        if *ui_state.toggle_clicked {
            self.toast("Проверка карточки после форка всегда включена", ToastKind::Info, None);
        }
        if *ui_state.lang_clicked {
            self.toast("Доступен только русский язык", ToastKind::Info, None);
        }
        ctx.request_repaint();
    }

    fn sheet_wide(&mut self, ui: &mut Ui, ctx: &egui::Context, rect: Rect, st: &mut SheetUi) {
        let nav_w = 232.0;
        let nav_rect = Rect::from_min_size(rect.min, vec2(nav_w, rect.height()));
        let main_rect = Rect::from_min_max(pos2(rect.left() + nav_w, rect.top()), rect.max);
        let left_corners = egui::CornerRadius { nw: 14, ne: 0, sw: 14, se: 0 };
        ui.painter().rect_filled(nav_rect, left_corners, theme::glass(0.025));
        ui.painter().vline(nav_rect.right() - 0.5, nav_rect.y_range(), Stroke::new(1.0, theme::glass(0.07)));

        // Left nav.
        ui.scope_builder(egui::UiBuilder::new().max_rect(nav_rect).layout(Layout::top_down(Align::Min)), |ui| {
            let inner = Rect::from_min_size(pos2(nav_rect.left() + 12.0, nav_rect.top() + 14.0), vec2(nav_w - 24.0, nav_rect.height() - 28.0));
            ui.scope_builder(egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)), |ui| {
                ui.set_width(inner.width());
                widgets::text_input(ui, "settings-search", &mut self.settings_query, "Поиск настроек", inner.width(), 34.0, 8.0, 13.5, false, Some(icon::SEARCH), None, true, true);
                ui.add_space(14.0);
                let q = self.settings_query.trim().to_lowercase();
                egui::ScrollArea::vertical().id_salt("settings-nav").auto_shrink([false, false]).show(ui, |ui| {
                    ui.set_width(inner.width());
                    let groups: [(&str, [SettingsTab; 1]); 2] = [("ПРИЛОЖЕНИЕ", [SettingsTab::General]), ("ПЕРЕВОД", [SettingsTab::DeepL])];
                    for (group, tabs) in groups {
                        let visible: Vec<SettingsTab> = tabs.iter().copied().filter(|t| q.is_empty() || t.label().to_lowercase().contains(&q)).collect();
                        if visible.is_empty() {
                            continue;
                        }
                        nav_heading(ui, group, inner.width());
                        for t in visible {
                            if nav_item(ui, t.label(), inner.width(), self.settings_tab == t) {
                                *st.goto_tab = Some(t);
                            }
                        }
                        ui.add_space(10.0);
                    }
                });
            });
        });

        // Right header.
        let header = Rect::from_min_size(main_rect.min, vec2(main_rect.width(), 56.0));
        ui.painter().hline(header.x_range(), header.bottom() - 0.5, Stroke::new(1.0, theme::glass(0.07)));
        ui.scope_builder(egui::UiBuilder::new().max_rect(header).layout(Layout::left_to_right(Align::Center)), |ui| {
            ui.add_space(22.0);
            ui.label(egui::RichText::new("Настройки").font(theme::regular(14.5)).color(theme::text_dim()));
            ui.add_space(4.0);
            let (cr, _) = ui.allocate_exact_size(vec2(14.0, 20.0), Sense::hover());
            widgets::icon_at(ui, cr.center(), icon::CHEVRON_RIGHT, 14.0, theme::text_faint());
            ui.add_space(8.0);
            ui.label(egui::RichText::new(self.settings_tab.label()).font(theme::semibold(14.5)).color(theme::text()));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.add_space(14.0);
                if widgets::icon_button(ui, icon::X, 17.0, "Закрыть настройки").clicked() {
                    *st.close = true;
                }
            });
        });

        // Body.
        let body = Rect::from_min_max(pos2(main_rect.left(), header.bottom()), main_rect.max);
        let q = self.settings_query.trim().to_lowercase();
        ui.scope_builder(egui::UiBuilder::new().max_rect(body).layout(Layout::top_down(Align::Min)), |ui| {
            self.sheet_body(ui, ctx, body, q, Some(self.settings_tab), st);
        });
    }

    fn sheet_narrow(&mut self, ui: &mut Ui, ctx: &egui::Context, rect: Rect, st: &mut SheetUi) {
        let q = self.settings_query.trim().to_lowercase();
        let show_list = !self.settings_page && q.is_empty();
        let header = Rect::from_min_size(rect.min, vec2(rect.width(), 56.0));
        ui.painter().hline(header.x_range(), header.bottom() - 0.5, Stroke::new(1.0, theme::glass(0.07)));
        ui.scope_builder(egui::UiBuilder::new().max_rect(header).layout(Layout::left_to_right(Align::Center)), |ui| {
            ui.add_space(12.0);
            if !show_list {
                let back_btn = Rect::from_min_size(pos2(rect.left() + 10.0, rect.top() + 11.0), Vec2::splat(34.0));
                let resp = ui.interact(back_btn, ui.id().with("settings-back"), Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
                let h = theme::anim_bool(ctx, resp.id.with("h"), resp.hovered(), 0.12);
                if h > 0.0 {
                    ui.painter().circle_filled(back_btn.center(), 17.0, theme::glass(0.10 * h));
                }
                widgets::icon_at(ui, back_btn.center(), icon::CHEVRON_LEFT, 19.0, theme::lerp_color(theme::text_dim(), theme::text(), h));
                if resp.clicked() {
                    *st.back = true;
                    self.settings_page = false;
                }
            }
            let title = if show_list {
                "Настройки".to_string()
            } else {
                format!("Настройки › {}", self.settings_tab.label())
            };
            let tx = if show_list { rect.left() + 20.0 } else { rect.left() + 52.0 };
            let g = widgets::galley_nowrap(ui, &title, theme::semibold(16.5), theme::text());
            ui.painter().galley(pos2(tx, header.center().y - g.size().y / 2.0), g, theme::text());
            let xrect = Rect::from_min_size(pos2(rect.right() - 106.0 - 40.0, rect.top() + 11.0), Vec2::splat(34.0));
            let xresp = ui.interact(xrect, ui.id().with("settings-x"), Sense::click()).on_hover_cursor(CursorIcon::PointingHand);
            let xh = theme::anim_bool(ctx, xresp.id.with("h"), xresp.hovered(), 0.12);
            if xh > 0.0 {
                ui.painter().circle_filled(xrect.center(), 17.0, theme::glass(0.10 * xh));
            }
            widgets::icon_at(ui, xrect.center(), icon::X, 17.0, theme::lerp_color(theme::text_dim(), theme::text(), xh));
            if xresp.clicked() {
                *st.close = true;
            }
        });
        let body = Rect::from_min_max(pos2(rect.left(), header.bottom()), rect.max);
        if show_list {
            ui.scope_builder(egui::UiBuilder::new().max_rect(body).layout(Layout::top_down(Align::Min)), |ui| {
                let inner = Rect::from_min_size(pos2(body.left() + 16.0, body.top() + 14.0), vec2(body.width() - 32.0, body.height() - 28.0));
                ui.scope_builder(egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)), |ui| {
                    ui.set_width(inner.width());
                    widgets::text_input(ui, "settings-search-m", &mut self.settings_query, "Поиск настроек", inner.width(), 34.0, 8.0, 13.5, false, Some(icon::SEARCH), None, true, true);
                    ui.add_space(14.0);
                    egui::ScrollArea::vertical().id_salt("settings-nav-m").auto_shrink([false, false]).show(ui, |ui| {
                        ui.set_width(inner.width());
                        nav_heading(ui, "ПРИЛОЖЕНИЕ", inner.width());
                        if nav_item(ui, "Общие", inner.width(), false) {
                            *st.goto_tab = Some(SettingsTab::General);
                            self.settings_page = true;
                        }
                        ui.add_space(10.0);
                        nav_heading(ui, "ПЕРЕВОД", inner.width());
                        if nav_item(ui, "DeepL", inner.width(), false) {
                            *st.goto_tab = Some(SettingsTab::DeepL);
                            self.settings_page = true;
                        }
                    });
                });
            });
        } else {
            ui.scope_builder(egui::UiBuilder::new().max_rect(body).layout(Layout::top_down(Align::Min)), |ui| {
                self.sheet_body(ui, ctx, body, q, if self.settings_query.trim().is_empty() { Some(self.settings_tab) } else { None }, st);
            });
        }
    }

    fn sheet_body(&mut self, ui: &mut Ui, ctx: &egui::Context, body: Rect, q: String, tab: Option<SettingsTab>, st: &mut SheetUi) {
        let avail_w = body.width();
        let col_w = (avail_w - 48.0).min(760.0).max(240.0);
        let pad = ((avail_w - col_w) / 2.0).max(20.0);
        egui::ScrollArea::vertical()
            .id_salt(("settings-body", tab.map(|t| t.label()).unwrap_or("all")))
            .auto_shrink([false, false])
            .show(ui, |ui| {
                egui::Frame::new()
                    .inner_margin(egui::Margin { left: pad as i8, right: pad as i8, top: 6, bottom: 28 })
                    .show(ui, |ui| {
                        ui.set_width(col_w);
                        match tab {
                            Some(t) => self.settings_tab_body(ui, ctx, t, &q, col_w, st),
                            None => self.settings_search_body(ui, ctx, &q, col_w, st),
                        }
                    });
            });
    }

    fn settings_search_body(&mut self, ui: &mut Ui, ctx: &egui::Context, q: &str, col_w: f32, st: &mut SheetUi) {
        let mut any = false;
        for t in [SettingsTab::General, SettingsTab::DeepL] {
            let rows: &[(&str, &str)] = match t {
                SettingsTab::General => &SETTING_GENERAL,
                SettingsTab::DeepL => &SETTING_DEEPL,
            };
            let matched: Vec<usize> = rows.iter().enumerate().filter(|(_, (title, desc))| hit(q, title, desc, t.label())).map(|(i, _)| i).collect();
            if matched.is_empty() {
                continue;
            }
            any = true;
            widgets::section_label(ui, t.label());
            widgets::settings_card(ui, |ui| {
                match t {
                    SettingsTab::General => {
                        for (n, i) in matched.iter().enumerate() {
                            if n > 0 {
                                widgets::divider(ui);
                            }
                            self.general_row(ui, *i, col_w, st);
                        }
                    }
                    SettingsTab::DeepL => {
                        let has_key = matched.contains(&0);
                        let has_check = matched.contains(&1);
                        self.deepl_key_block(ui, ctx, col_w, st);
                        if has_key && has_check {
                            widgets::divider(ui);
                        }
                        if has_check {
                            self.deepl_check_block(ui, ctx, col_w, st);
                        }
                    }
                }
            });
        }
        if !any {
            ui.add_space(60.0);
            ui.vertical_centered(|ui| {
                let (ir, _) = ui.allocate_exact_size(Vec2::splat(52.0), Sense::hover());
                ui.painter().circle_filled(ir.center(), 26.0, theme::glass(0.05));
                widgets::icon_at(ui, ir.center(), icon::SEARCH, 21.0, theme::text_dim());
                ui.add_space(10.0);
                ui.label(egui::RichText::new("Ничего не найдено").font(theme::bold(17.0)).color(theme::text()));
                ui.add_space(3.0);
                ui.label(
                    egui::RichText::new(format!("По запросу «{}» настроек нет.", self.settings_query.trim()))
                        .font(theme::regular(13.0))
                        .color(theme::text_dim()),
                );
            });
        }
    }

    fn settings_tab_body(&mut self, ui: &mut Ui, ctx: &egui::Context, t: SettingsTab, q: &str, col_w: f32, st: &mut SheetUi) {
        match t {
            SettingsTab::General => {
                let rows: Vec<usize> = SETTING_GENERAL
                    .iter()
                    .enumerate()
                    .filter(|(_, (title, desc))| hit(q, title, desc, t.label()))
                    .map(|(i, _)| i)
                    .collect();
                if rows.is_empty() {
                    self.settings_empty(ui);
                    return;
                }
                widgets::section_label(ui, "Общие");
                widgets::settings_card(ui, |ui| {
                    for (n, i) in rows.iter().enumerate() {
                        if n > 0 {
                            widgets::divider(ui);
                        }
                        self.general_row(ui, *i, col_w, st);
                    }
                });
            }
            SettingsTab::DeepL => {
                let has_key = hit(q, SETTING_DEEPL[0].0, SETTING_DEEPL[0].1, t.label());
                let has_check = hit(q, SETTING_DEEPL[1].0, SETTING_DEEPL[1].1, t.label());
                if !has_key && !has_check {
                    self.settings_empty(ui);
                    return;
                }
                widgets::section_label(ui, "DeepL");
                widgets::settings_card(ui, |ui| {
                    if has_key {
                        self.deepl_key_block(ui, ctx, col_w, st);
                    }
                    if has_key && has_check {
                        widgets::divider(ui);
                    }
                    if has_check {
                        self.deepl_check_block(ui, ctx, col_w, st);
                    }
                });
            }
        }
    }

    fn settings_empty(&self, ui: &mut Ui) {
        ui.add_space(60.0);
        ui.vertical_centered(|ui| {
            ui.label(egui::RichText::new("Ничего не найдено").font(theme::bold(17.0)).color(theme::text()));
        });
    }

    fn general_row(&mut self, ui: &mut Ui, idx: usize, col_w: f32, st: &mut SheetUi) {
        let (title, desc) = SETTING_GENERAL[idx];
        match idx {
            0 => {
                let path = self.cards.to_string_lossy().to_string();
                widgets::setting_row(ui, title, &path, 104.0, |ui| {
                    if widgets::pill(ui, "Открыть", None, false, true).clicked() {
                        *st.open_folder_clicked = true;
                    }
                });
            }
            1 => {
                widgets::setting_row(ui, title, "Доступен только русский язык", 160.0, |ui| {
                    let (r, resp) = ui.allocate_exact_size(vec2(160.0, 36.0), Sense::click());
                    let resp = resp.on_hover_cursor(CursorIcon::Default);
                    let _ = col_w;
                    ui.painter().rect_filled(r, widgets::cr(10.0), theme::glass(0.07));
                    let g = widgets::galley(ui, "Русский", theme::regular(14.0), theme::with_alpha(theme::text_dim(), 0.9), 110.0);
                    ui.painter().galley(pos2(r.left() + 12.0, r.center().y - g.size().y / 2.0), g, theme::with_alpha(theme::text_dim(), 0.9));
                    widgets::icon_at(ui, pos2(r.right() - 16.0, r.center().y), icon::CHEVRON_DOWN, 15.0, theme::with_alpha(theme::text_faint(), 0.9));
                    if resp.clicked() {
                        *st.lang_clicked = true;
                    }
                });
            }
            2 => {
                widgets::setting_row(ui, title, desc, 44.0, |ui| {
                    let mut on = true;
                    let resp = widgets::toggle(ui, &mut on, "Проверять карточку после форка");
                    if resp.clicked() {
                        *st.toggle_clicked = true;
                    }
                });
            }
            _ => {
                widgets::setting_row(ui, title, "Точный REF из RULES.md, вставляется без изменений", 140.0, |ui| {
                    let g = widgets::galley_nowrap(ui, "Точно из RULES.md", theme::regular(12.5), theme::text_dim());
                    let (r, _) = ui.allocate_exact_size(g.size(), Sense::hover());
                    ui.painter().galley(r.min, g, theme::text_dim());
                });
            }
        }
    }

    fn deepl_key_block(&mut self, ui: &mut Ui, ctx: &egui::Context, col_w: f32, st: &mut SheetUi) {
        ui.add_space(14.0);
        ui.label(egui::RichText::new("Ключ DeepL").font(theme::semibold(14.5)).color(theme::text()));
        ui.add_space(8.0);
        let inner_w = ui.available_width().min(col_w);
        let field_w = (inner_w - 44.0).clamp(160.0, 560.0);
        let before = self.settings.deepl_key.clone();
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 6.0;
            widgets::text_input(
                ui,
                "deepl-key",
                &mut self.settings.deepl_key,
                "Вставьте ключ DeepL",
                field_w,
                34.0,
                8.0,
                14.0,
                !self.show_key,
                None,
                None,
                false,
                true,
            );
            let (er, eresp) = ui.allocate_exact_size(Vec2::splat(34.0), Sense::click());
            let eresp = eresp.on_hover_cursor(CursorIcon::PointingHand);
            let eh = theme::anim_bool(ctx, eresp.id.with("h"), eresp.hovered(), 0.12);
            if eh > 0.0 {
                ui.painter().circle_filled(er.center(), 17.0, theme::glass(0.10 * eh));
            }
            widgets::vector_icon(
                ui,
                Rect::from_center_size(er.center(), Vec2::splat(18.0)),
                if self.show_key { "eye" } else { "eye_off" },
                theme::lerp_color(theme::text_dim(), theme::text(), eh),
                1.6,
            );
            if eresp.clicked() {
                self.show_key = !self.show_key;
            }
        });
        if before != self.settings.deepl_key {
            *st.changed_key = true;
        }
        ui.add_space(6.0);
        ui.label(
            egui::RichText::new("Ключ хранится в settings.json на этом компьютере")
                .font(theme::regular(13.0))
                .color(theme::text_dim()),
        );
        ui.add_space(12.0);
    }

    fn deepl_check_block(&mut self, ui: &mut Ui, ctx: &egui::Context, col_w: f32, st: &mut SheetUi) {
        let _ = col_w;
        ui.add_space(12.0);
        let key = effective_key(&self.settings, &self.cards);
        let (used_txt, is_err, is_ok) = if self.usage.loading {
            ("Проверяю ключ…".to_string(), false, false)
        } else {
            match &self.usage.result {
                Some(Ok((used, limit))) => (
                    format!(
                        "Проверен · использовано {} из {} знаков",
                        widgets::thousands(*used),
                        widgets::thousands(*limit)
                    ),
                    false,
                    true,
                ),
                Some(Err(e)) => (format!("Ошибка DeepL: {}", e), true, false),
                None => {
                    if key.trim().is_empty() {
                        ("Ключ не задан".to_string(), false, false)
                    } else {
                        ("Ключ ещё не проверен".to_string(), false, false)
                    }
                }
            }
        };
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 7.0;
            if is_ok {
                ui.label(egui::RichText::new("•").font(theme::bold(15.0)).color(theme::OK_GREEN));
            } else if is_err {
                ui.label(egui::RichText::new("•").font(theme::bold(15.0)).color(theme::ERROR));
            }
            let color = if is_err { theme::ERROR } else if is_ok { theme::text_dim() } else { theme::text_faint() };
            ui.add(egui::Label::new(egui::RichText::new(used_txt).font(theme::regular(13.0)).color(color)).wrap());
        });
        ui.add_space(14.0);
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = 10.0;
            if widgets::pill(ui, "Проверить ключ", None, false, !key.trim().is_empty() && !self.usage.loading).clicked() {
                *st.check_clicked = true;
            }
            if widgets::pill(ui, "Сохранить", None, true, true).clicked() {
                *st.save_clicked = true;
            }
        });
        ui.add_space(16.0);
    }
}

struct SheetUi<'a> {
    close: &'a mut bool,
    goto_tab: &'a mut Option<SettingsTab>,
    back: &'a mut bool,
    changed_key: &'a mut bool,
    check_clicked: &'a mut bool,
    save_clicked: &'a mut bool,
    open_folder_clicked: &'a mut bool,
    toggle_clicked: &'a mut bool,
    lang_clicked: &'a mut bool,
}

fn nav_heading(ui: &mut Ui, text: &str, width: f32) {
    let (r, _) = ui.allocate_exact_size(vec2(width, 24.0), Sense::hover());
    let col = theme::text_faint();
    ui.painter().text(pos2(r.left() + 12.0, r.center().y), Align2::LEFT_CENTER, text, theme::semibold(11.0), col);
}

fn nav_item(ui: &mut Ui, label: &str, width: f32, selected: bool) -> bool {
    let (r, resp) = ui.allocate_exact_size(vec2(width, 38.0), Sense::click());
    let resp = resp.on_hover_cursor(CursorIcon::PointingHand);
    let h = theme::anim_bool(ui.ctx(), resp.id.with("h"), resp.hovered(), 0.12);
    let s = theme::anim_bool(ui.ctx(), resp.id.with("s"), selected, 0.16);
    let a = 0.06 * h * (1.0 - s) + 0.10 * s + if resp.is_pointer_button_down_on() { 0.05 } else { 0.0 };
    if a > 0.002 {
        ui.painter().rect_filled(r, widgets::cr(10.0), theme::glass(a));
    }
    let col = if selected { theme::text() } else { theme::lerp_color(theme::text_dim(), theme::text(), h) };
    let g = widgets::galley(ui, label, if selected { theme::semibold(14.0) } else { theme::regular(14.0) }, col, width - 24.0);
    ui.painter().galley(pos2(r.left() + 12.0, r.center().y - g.size().y / 2.0), g, col);
    named(resp.clone(), label);
    resp.clicked()
}
