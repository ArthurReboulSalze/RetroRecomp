//! The mouse and the keyboard: what is under the pointer, a press, a drag, the wheel, a key.

use super::*;

impl App {
    pub(super) fn clamp_table(&mut self) {
        let last = self.ui.queue.rows.len().saturating_sub(self.layout.rows_shown);
        self.ui.table_first = self.ui.table_first.min(last);
    }

    pub(super) fn show_row(&mut self, index: usize) {
        let shown = self.layout.rows_shown.max(1);
        if index < self.ui.table_first {
            self.ui.table_first = index;
        } else if index >= self.ui.table_first + shown {
            self.ui.table_first = index + 1 - shown;
        }
    }

    fn click_row(&mut self, index: usize) {
        let queue = &mut self.ui.queue;
        let key = queue.rows[index].key.clone();
        if self.mods.shift_key() {
            let start = queue.anchor.unwrap_or(index).min(queue.rows.len() - 1);
            queue.selected = queue.rows[start.min(index)..=start.max(index)].iter().map(|row| row.key.clone()).collect();
        } else if self.mods.control_key() || self.mods.super_key() {
            if !queue.selected.remove(&key) {
                queue.selected.insert(key);
            }
            queue.anchor = Some(index);
        } else {
            queue.selected = HashSet::from([key]);
            queue.anchor = Some(index);
        }
    }

    pub(crate) fn move_selection(&mut self, step: i32) {
        let rows = self.ui.queue.rows.len();
        if rows == 0 {
            return;
        }
        let current = self.ui.queue.rows.iter().rposition(|row| self.ui.queue.selected.contains(&row.key));
        let next = match current {
            Some(at) => (at as i32 + step).clamp(0, rows as i32 - 1) as usize,
            None => 0,
        };
        if self.mods.shift_key() {
            let start = self.ui.queue.anchor.unwrap_or(next).min(rows - 1);
            self.ui.queue.selected = self.ui.queue.rows[start.min(next)..=start.max(next)].iter().map(|row| row.key.clone()).collect();
        } else {
            self.ui.queue.selected = HashSet::from([self.ui.queue.rows[next].key.clone()]);
            self.ui.queue.anchor = Some(next);
        }
        self.show_row(next);
    }

    pub(super) fn sort_by(&mut self, index: usize) {
        let column = self.layout.columns[index].0;
        let reverse = matches!(self.ui.queue.sort, Some((sorted, reverse)) if sorted == column && !reverse);
        self.ui.queue.sort = Some((column, reverse));
        self.sort();
    }

    // --- the pointer ------------------------------------------------------------------------------------------------------

    pub(crate) fn pointer_moved(&mut self, x: i32, y: i32) {
        self.mouse = (x, y);
        if let Some(Drag::Grip(held)) = self.drag {
            self.drag = Some(Drag::Grip(self.grip_moved(held, x, y)));
        }
        if let Some(Drag::WallGrab(held)) = self.drag {
            self.drag = Some(Drag::WallGrab(self.wall_grab_moved(held, x, y)));
        }
        if let Some(Drag::Columns(held)) = self.drag.clone() {
            self.columns_moved(&held, x);
        }
        if let Some(drag) = &mut self.drag {
            let l = &self.layout;
            match drag {
                Drag::LogSelect => self.log_drag(x, y),
                Drag::Grip(_) | Drag::WallGrab(_) | Drag::Columns(_) => {}
                Drag::TableThumb(grab) => {
                    let total = self.ui.queue.rows.len() as f32;
                    let shown = l.rows_shown as f32;
                    let (_, thumb_h) = thumb(l.table_bar, 0.0, shown, total);
                    let room = (l.table_bar.h - thumb_h).max(1) as f32;
                    let share = ((y - *grab - l.table_bar.y) as f32 / room).clamp(0.0, 1.0);
                    self.ui.table_first = (share * (total - shown).max(0.0)).round() as usize;
                }
                Drag::LogThumb(grab) => {
                    let total = self.ui.log.lines.len() as f32;
                    let shown = l.log_rows as f32;
                    let (_, thumb_h) = thumb(l.log_bar, 0.0, shown, total);
                    let room = (l.log_bar.h - thumb_h).max(1) as f32;
                    let share = ((y - *grab - l.log_bar.y) as f32 / room).clamp(0.0, 1.0);
                    let first = (share * (total - shown).max(0.0)).round();
                    self.ui.log.scroll = (total - shown - first).max(0.0) as usize;
                }
                Drag::OptionThumb(grab) => {
                    let grab = *grab;
                    self.option_thumb(grab, y);
                }
                Drag::OptionSlider(column, index) => {
                    let (column, index) = (*column, *index);
                    self.option_slide(column, index, x);
                }
                Drag::GamesThumb(grab) => {
                    let grab = *grab;
                    self.games_thumb(grab, y);
                }
                Drag::Bar(whose, grab) => {
                    let (whose, grab) = (*whose, *grab);
                    self.bar_moved(whose, grab);
                }
                Drag::BoardThumb(grab) => {
                    let grab = *grab;
                    if let Some(board) = &mut self.ui.board {
                        board.drag_thumb(grab, y);
                    }
                }
                Drag::WallThumb(grab) => {
                    if let Some(wall) = &l.wall {
                        let total = wall.grid.height(self.ui.wall.games.len()).max(wall.wall.h) as f32;
                        let shown = wall.wall.h as f32;
                        let (_, thumb_h) = thumb(wall.bar, 0.0, shown, total);
                        let room = (wall.bar.h - thumb_h).max(1) as f32;
                        let share = ((y - *grab - wall.bar.y) as f32 / room).clamp(0.0, 1.0);
                        self.ui.wall.scroll = (share * (total - shown).max(0.0)).round() as i32;
                    }
                }
            }
            self.redraw();
            return;
        }
        if self.ui.overlay.is_none() {
            if let Some(changed) = self.panel_moved(x, y) {
                if let Some(window) = &self.window {
                    window.set_cursor(CursorIcon::Default);
                }
                if changed {
                    self.lit_now();
                    self.redraw();
                }
                return;
            }
        }
        if let Some(overlay) = &mut self.ui.overlay {
            let (mut list_tip, mut beside) = (None, None);
            let changed = match overlay {
                Overlay::Menu(menu) => {
                    let changed = menu.hover(x, y);
                    beside = menu.tip().map(|(_, place)| place);
                    list_tip = Some(menu.tip().map(|(words, _)| words.to_string()));
                    changed
                }
                Overlay::Dropdown(list) => {
                    let changed = list.hover(x, y);
                    list_tip = Some(list.tip().map(str::to_string));
                    changed
                }
                Overlay::Dialog(dialog) => dialog.hover(x, y),
                Overlay::Picker(picker) => picker.hover(x, y),
                Overlay::Sheet(sheet) => {
                    let changed = sheet.hover(x, y);
                    list_tip = Some(sheet.tip().map(str::to_string));
                    changed
                }
                Overlay::Prompt(card) => {
                    let changed = card.hover(x, y);
                    if let Some(window) = &self.window {
                        window.set_cursor(if card.over_field() { CursorIcon::Text } else { CursorIcon::Default });
                    }
                    changed
                }
                Overlay::Program(card) => {
                    let changed = card.hover(x, y);
                    if let Some(window) = &self.window {
                        window.set_cursor(if card.over_field() { CursorIcon::Text } else { CursorIcon::Default });
                    }
                    changed
                }
                Overlay::Phone(card) => {
                    let changed = card.hover(x, y);
                    list_tip = Some(card.tip().map(str::to_string));
                    changed
                }
                Overlay::Bundle(card) => {
                    let changed = card.hover(x, y);
                    if let Some(window) = &self.window {
                        window.set_cursor(if card.over_field() { CursorIcon::Text } else { CursorIcon::Default });
                    }
                    changed
                }
            };
            // a list's item with a word of its own (the Neo Geo's): its tooltip while the pointer is on it
            let tip_changed = list_tip.is_some_and(|tip| {
                let tip = tip.map(|words| (words, beside.unwrap_or(self.mouse)));
                let moved = tip.as_ref().map(|(words, _)| words) != self.ui.tooltip.as_ref().map(|(words, _)| words);
                if moved || tip.is_some() {
                    self.ui.tooltip = tip;
                }
                moved
            });
            if changed || tip_changed {
                // (a menu's or a list's rows passed over grow nothing)
                if changed && !matches!(self.ui.overlay, Some(Overlay::Menu(_) | Overlay::Dropdown(_) | Overlay::Sheet(_))) {
                    self.lit_now();
                }
                self.redraw();
            }
            return;
        }
        if self.ui.mp.modal() {
            if self.mp_hover(x, y) {
                self.lit_now();
                self.redraw();
            }
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            if memory.hover(x, y) {
                self.lit_now();
                self.redraw();
            }
            return;
        }
        if let Some(board) = &mut self.ui.board {
            let changed = board.hover(x, y);
            // a row whose games are hidden says why (the player does not share their numbers)
            let hint = board.hint_at(x, y, &self.ui.strings).map(|text| (text, (x, y)));
            if hint.as_ref().map(|(text, _)| text) != self.ui.tooltip.as_ref().map(|(text, _)| text) {
                self.ui.tooltip = hint;
                self.redraw();
            }
            if changed {
                self.lit_now();
                self.redraw();
            }
            return;
        }
        if let Some(window) = &mut self.ui.covers {
            if window.hover(x, y) {
                if let Some(win) = &self.window {
                    win.set_cursor(if window.hover == Some(crate::covers::Hit::Field) { CursorIcon::Text } else { CursorIcon::Default });
                }
                self.lit_now();
                self.redraw();
            }
            return;
        }
        let main = self.main_hover(x, y);
        let pane = self.multi_hover(x, y);
        if pane {
            self.lit_now();
        }
        if pane || main {
            self.redraw();
        }
    }

    /// « Moderne »: the pointer came on something that grows a line (a live button or list, a row of the bar): what asks for its few frames.
    pub(super) fn grows(&self, target: Option<Target>) -> bool {
        use crate::options::Kind;
        match target {
            Some(Target::Button(btn)) => self.ui.enabled(btn) && !matches!(btn, Btn::Fold | Btn::Visible | Btn::Phone | Btn::Account),
            Some(Target::SystemField) => !(self.ui.converting || self.ui.scanning.is_some()),
            Some(Target::VideoField) => self.ui.video_choice().is_some(),
            Some(Target::FormatField | Target::GConsole | Target::GState | Target::GFavorites | Target::Card(_)) => true,
            Some(Target::Opt(column, index)) => self.layout.options.as_ref().and_then(|placed| placed.widget(column, index))
                .is_some_and(|widget| widget.enabled && matches!(widget.kind, Kind::Button { .. } | Kind::Icon { .. } | Kind::Choice { .. })),
            _ => false,
        }
    }

    /// « Moderne »: the pointer came on another piece of what is open over the window; its line grows.
    fn lit_now(&mut self) {
        self.ui.lit_since = self.ui.modern().then(Instant::now);
    }

    /// Hit-tests the main view at (x, y) and updates the hover target and cursor; true when the target changed.
    fn main_hover(&mut self, x: i32, y: i32) -> bool {
        self.fresh_layout();
        let target = view::hit(&self.ui, &self.layout, x, y);
        if target == self.ui.hover {
            return false;
        }
        self.ui.hover = target;
        self.ui.tooltip = None;
        self.hover_since = target.map(|_| Instant::now());
        // « Moderne »: a button's line grows; a list's rows passed over ask no frames of their own
        self.ui.lit_since = self.hover_since.filter(|_| self.ui.modern() && self.grows(target));
        let field = self.option_field_at(target);
        if let Some(window) = &self.window {
            window.set_cursor(match target {
                _ if field => CursorIcon::Text,
                Some(Target::Grip(crate::grip::Grip::Card)) if self.ui.games.card_closed => CursorIcon::Pointer,
                Some(Target::Grip(crate::grip::Grip::Card)) => CursorIcon::EwResize,
                Some(Target::Grip(_)) => CursorIcon::NsResize,
                Some(Target::HeadingEdge(_) | Target::GHeadingEdge(_)) => CursorIcon::EwResize,
                Some(Target::Log) if !self.ui.log.lines.is_empty() => CursorIcon::Text,
                Some(Target::Wordmark) | Some(Target::StripCancel | Target::StripPhone) | Some(Target::EmptyState) | Some(Target::TipArrow) | Some(Target::SystemInfo) => CursorIcon::Pointer,
                Some(Target::Portrait) if self.ui.player.available => CursorIcon::Pointer,
                Some(Target::PlayerName) if self.ui.player.may_choose() => CursorIcon::Pointer,
                _ => CursorIcon::Default,
            });
        }
        true
    }

    /// After a view changes under a still pointer (Options, Compiled Games, the front end), the hover cleared by that
    /// change is found again at the pointer, so the next click on a button lands without first moving the mouse.
    pub(super) fn refresh_hover(&mut self) {
        let (x, y) = self.mouse;
        let quiet = self.drag.is_none() && self.ui.overlay.is_none() && self.ui.extras.panels.is_empty() && !self.ui.mp.modal()
            && self.ui.memory.is_none() && self.ui.board.is_none() && self.ui.covers.is_none();
        if quiet && x >= 0 && y >= 0 && self.main_hover(x, y) {
            self.redraw();
        }
    }

    /// Hit-tests come from the layout of the size, scale and views the pointer is over now: after a resize, a scale change or a switch to
    /// full screen, the paint that rebuilds the layout may not have run yet, and a click would reach the previous window's buttons.
    pub(crate) fn fresh_layout(&mut self) {
        let (Some(window), Some(text)) = (&self.window, &mut self.text) else { return };
        let size = window.inner_size();
        let dimensions = (size.width as i32, size.height as i32);
        if layout_key(&self.ui, dimensions, self.scale) == self.layout_key || dimensions.0 <= 0 || dimensions.1 <= 0 {
            return;
        }
        self.layout = view::layout(&self.ui, text, Scale(self.scale), dimensions);
        self.layout_key = layout_key(&self.ui, dimensions, self.scale);
        crate::options::clamp_scrolls(&mut self.ui.options, &self.layout);
    }

    /// A press over what is open: its outcome, None when nothing is. `began`: when it began, before it is lifted for a finger.
    pub(crate) fn overlay_pressed(&mut self, button: MouseButton, began: Instant) -> Option<Outcome> {
        let (x, y) = self.mouse;
        let overlay = self.ui.overlay.as_mut()?;
        if !overlay.takes(began) {
            return Some(Outcome::Nothing);
        }
        Some(match (overlay, button) {
            (Overlay::Menu(menu), MouseButton::Left) => menu.click(x, y),
            (Overlay::Menu(_), _) => Outcome::Close,
            (Overlay::Dropdown(list), MouseButton::Left) => list.click(x, y),
            (Overlay::Dropdown(_), _) => Outcome::Close,
            (Overlay::Dialog(dialog), MouseButton::Left) => dialog.click(x, y),
            (Overlay::Picker(picker), MouseButton::Left) => picker.click(x, y, self.mods.control_key(), self.mods.shift_key()),
            (Overlay::Sheet(sheet), MouseButton::Left) => sheet.click(x, y),
            (Overlay::Prompt(card), MouseButton::Left) => card.click(x, y),
            (Overlay::Bundle(card), MouseButton::Left) => card.click(x, y),
            (Overlay::Phone(card), MouseButton::Left) => card.click(x, y),
            (Overlay::Program(card), MouseButton::Left) => card.click(x, y),
            _ => Outcome::Nothing,
        })
    }

    pub(crate) fn pointer_pressed(&mut self, button: MouseButton, event_loop: &ActiveEventLoop) {
        self.fresh_layout();
        let (x, y) = self.mouse;
        self.ui.tooltip = None;
        self.hover_since = None;
        if button == MouseButton::Left && self.card_bar_pressed() {
            self.redraw();
            return;
        }
        if let Some(outcome) = self.overlay_pressed(button, self.press_began.unwrap_or_else(Instant::now)) {
            self.outcome(outcome, event_loop);
            self.redraw();
            return;
        }
        if !self.ui.extras.panels.is_empty() {
            if button == MouseButton::Left {
                self.panel_pressed(x, y);
            }
            self.redraw();
            return;
        }
        if self.ui.mp.modal() {
            if button == MouseButton::Left {
                self.mp_pressed(x, y);
            }
            self.redraw();
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            if button == MouseButton::Left {
                let ask = memory.click(x, y);
                self.memory_ask(ask);
            }
            self.redraw();
            return;
        }
        if let Some(board) = &mut self.ui.board {
            if button == MouseButton::Left {
                if let Some(grab) = board.thumb_grab(y) {
                    self.drag = Some(Drag::BoardThumb(grab));
                } else {
                    let ask = board.click(x, y);
                    self.board_ask(ask);
                }
            }
            self.redraw();
            return;
        }
        if self.ui.covers.is_some() {
            if button == MouseButton::Left {
                self.covers_click(x, y);
            }
            self.redraw();
            return;
        }
        let target = view::hit(&self.ui, &self.layout, x, y);
        if !self.option_field_at(target) {
            self.ui.options.editing = None;
            self.look_at_firmware();
        }
        self.ui.multi_held = target == Some(Target::Multi);
        if target == Some(Target::Multi) {
            self.ui.games.editing = None;
            self.ui.band_focus = None;
            if button == MouseButton::Left {
                self.mp_hover(x, y);
                self.mp_pressed(x, y);
            }
            self.redraw();
            return;
        }
        self.ui.mp.editing = None;
        if target == Some(Target::StripCancel) {
            if button == MouseButton::Left {
                self.strip_cancel();
            }
            self.redraw();
            return;
        }
        if target == Some(Target::StripPhone) {
            if button == MouseButton::Left {
                self.phone_act(crate::phone_app::PAct::Open);
            }
            self.redraw();
            return;
        }
        if target == Some(Target::Wordmark) {
            if button == MouseButton::Left {
                self.go_home();
            }
            return;
        }
        // the header's account corner: a click opens the account (or the sign-in), the name asks for a pseudonym, a
        // right-click offers the site's pages
        if let Some(corner @ (Target::Portrait | Target::PlayerName | Target::PlayerLines)) = target {
            use crate::account_app::AAct;
            match (button, corner) {
                (MouseButton::Right, _) => self.account_act(AAct::Menu((x, y))),
                (MouseButton::Left, Target::Portrait) => self.account_act(AAct::Portrait),
                (MouseButton::Left, Target::PlayerName) => self.account_act(AAct::Name),
                _ => {}
            }
            self.redraw();
            return;
        }
        if self.ui.wall.open {
            // a click off the front-end, or on nothing, closes the search box too
            if self.ui.wall.editing && !matches!(target, Some(Target::Wall(_))) {
                self.finish_editing();
            }
            match (button, target) {
                (MouseButton::Left, Some(target @ (Target::Button(_) | Target::SystemField | Target::LanguageField))) => self.press(target),
                (MouseButton::Left, Some(Target::Wall(crate::wall_draw::WHit::Bar))) => {
                    if let Some(wall) = &self.layout.wall {
                        let total = wall.grid.height(self.ui.wall.games.len()).max(wall.wall.h) as f32;
                        let (top, height) = thumb(wall.bar, self.ui.wall.scroll as f32, wall.wall.h as f32, total);
                        if y >= top && y < top + height {
                            self.drag = Some(Drag::WallThumb(y - top));
                        } else {
                            let page = if y < top { -wall.wall.h } else { wall.wall.h };
                            self.wall_scroll_to(self.ui.wall.scroll + page * 9 / 10);
                        }
                    }
                }
                // held on the covers or the strip: a drag scrolls them, a click answers when it is let go
                (MouseButton::Left, _) if self.wall_grabbed(target, (x, y)) => {}
                (MouseButton::Left | MouseButton::Right, Some(Target::Wall(hit))) => {
                    let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
                    self.wall_press(hit, button == MouseButton::Right, control, shift);
                }
                _ => {}
            }
            self.redraw();
            return;
        }
        if self.ui.games.open && !self.ui.options_open {
            match (button, target) {
                (MouseButton::Left, Some(target @ (Target::Button(_) | Target::SystemField | Target::LanguageField | Target::TipArrow))) => self.press(target),
                (MouseButton::Left, Some(target)) => self.games_press(target, false),
                (MouseButton::Right, Some(target)) => self.games_press(target, true),
                (_, None) => self.ui.games.editing = None,
                _ => {}
            }
            self.redraw();
            return;
        }
        match (button, target) {
            (MouseButton::Left, Some(target @ (Target::Opt(..) | Target::OptBar | Target::OptPanel))) => self.option_press(target),
            (MouseButton::Left, Some(target)) => self.press(target),
            (MouseButton::Right, Some(Target::Log)) => self.log_menu((x, y)),
            (MouseButton::Right, Some(Target::Heading(_) | Target::HeadingEdge(_))) => self.columns_menu(false),
            (MouseButton::Right, Some(Target::Row(index))) => {
                let key = self.ui.queue.rows[index].key.clone();
                if !self.ui.queue.selected.contains(&key) {
                    self.ui.queue.selected = HashSet::from([key.clone()]);
                    self.ui.queue.anchor = Some(index);
                }
                let keys = self.ui.queue.selected_keys();
                if keys.len() == 1 {
                    self.request("row_info", obj([("key", keys[0].clone().into())]), Pending::RowMenu((x, y)));
                } else {
                    self.open_row_menu((x, y), &Json::Null);
                }
            }
            _ => {}
        }
        self.redraw();
    }

    pub(crate) fn press(&mut self, target: Target) {
        let l = self.layout.clone();
        if !matches!(target, Target::Log | Target::LogBar) {
            self.ui.log.focused = false;
        }
        match target {
            Target::Button(_) => self.ui.pressed = Some(target),
            Target::SystemField if self.ui.ready && !self.ui.busy() => {
                let entries = view::system_entries(&self.ui);
                let chosen = if self.ui.system_mode == "auto" { 0 } else {
                    self.ui.system_order.iter().position(|id| *id == self.ui.system_mode).map_or(0, |at| at + 1)
                };
                let mut list = Dropdown::new(l.system_field, entries, chosen, Action::SystemPicked);
                list.groups = crate::model::family_groups(&self.ui.systems, &self.ui.system_order, 1, &self.ui.strings);
                list.makers = crate::model::maker_groups(&self.ui.systems, &self.ui.system_order, 1);
                list.tips = crate::model::machine_tips(&self.ui.systems, &self.ui.system_order, 1);
                list.footer = Some((crate::icons::Icon::Folder, self.ui.tr("roms_open")));
                self.ui.overlay = Some(Overlay::Dropdown(list));
            }
            Target::SystemInfo => {
                // a click keeps the explanation up (a hover shows it after a moment): it goes with the next move or click
                self.ui.tooltip = Some((self.ui.system_info_text(), self.mouse));
            }
            Target::VideoInfo => self.ui.tooltip = Some((self.ui.video_info_text(), self.mouse)),
            Target::LanguageField if self.ui.ready => {
                let entries: Vec<String> = self.ui.languages.iter().map(|(_, name)| name.clone()).collect();
                let chosen = self.ui.languages.iter().position(|(code, _)| *code == self.ui.language).unwrap_or(0);
                self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.language_field, entries, chosen, Action::LanguagePicked)));
            }
            Target::VideoField => {
                if let Some((entries, chosen)) = self.ui.video_choice() {
                    self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.video_field, entries, chosen, Action::VideoPicked)));
                }
            }
            Target::FormatField => {
                let (entries, chosen) = crate::phone::formats(&self.ui);
                self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.format_field, entries, chosen, Action::FormatPicked)));
            }
            Target::Heading(index) => self.sort_by(index),
            Target::HeadingEdge(edge) => self.columns_pressed(false, edge, self.mouse.0),
            Target::Row(index) => self.click_row(index),
            Target::TableEmpty => self.ui.queue.selected.clear(),
            Target::EmptyState => self.open_picker(false),
            Target::TipArrow => self.ui.tip = (self.ui.tip + 1) % DAILY_TIPS,
            Target::Log => self.log_press(),
            Target::Grip(grip) => self.grip_press(grip),
            Target::TableBar => {
                let total = self.ui.queue.rows.len() as f32;
                let (top, h) = thumb(l.table_bar, self.ui.table_first as f32, l.rows_shown as f32, total);
                let y = self.mouse.1;
                if y >= top && y < top + h {
                    self.drag = Some(Drag::TableThumb(y - top));
                } else {
                    let page = l.rows_shown.max(1);
                    self.ui.table_first = if y < top { self.ui.table_first.saturating_sub(page) } else { self.ui.table_first + page };
                    self.clamp_table();
                }
            }
            Target::LogBar => {
                let total = self.ui.log.lines.len() as f32;
                let shown = l.log_rows as f32;
                let first = (total - shown - self.ui.log.scroll as f32).max(0.0);
                let (top, h) = thumb(l.log_bar, first, shown, total);
                let y = self.mouse.1;
                if y >= top && y < top + h {
                    self.drag = Some(Drag::LogThumb(y - top));
                } else {
                    self.scroll_log(if y < top { l.log_rows as i32 } else { -(l.log_rows as i32) });
                }
            }
            _ => {}
        }
    }

    pub(crate) fn pointer_released(&mut self, event_loop: &ActiveEventLoop) {
        if let Some(Drag::Grip(held)) = self.drag {
            self.grip_released(held);
        }
        if let Some(Drag::WallGrab(held)) = self.drag {
            self.drag = None;
            self.wall_grab_released(held);
        }
        if let Some(Drag::Columns(held)) = self.drag.take() {
            self.columns_released(&held);
        }
        if matches!(self.drag, Some(Drag::LogSelect)) && self.ui.log.selected_range().is_none() {
            self.ui.log.selection = None;
        }
        self.drag = None;
        self.ui.gripped = None;
        self.panel_released();
        if self.ui.mp.open {
            self.mp_release();
        }
        match self.ui.pressed.take() {
            Some(Target::Button(btn)) if self.ui.hover == Some(Target::Button(btn)) => self.act(Action::Btn(btn), event_loop),
            Some(target @ Target::Opt(..)) if self.ui.hover == Some(target) => self.option_release(target),
            _ => {}
        }
        self.redraw();
    }

    pub(crate) fn scroll_log(&mut self, lines: i32) {
        let most = self.ui.log.lines.len().saturating_sub(self.layout.log_rows) as i32;
        self.ui.log.scroll = (self.ui.log.scroll as i32 + lines).clamp(0, most) as usize;
    }

    pub(crate) fn wheel(&mut self, lines: i32, event_loop: &ActiveEventLoop) {
        if self.wheel_dropdown(lines, event_loop) {
            self.redraw();
            return;
        }
        if let Some(overlay) = &mut self.ui.overlay {
            match overlay {
                Overlay::Dropdown(list) => list.wheel(lines),
                Overlay::Picker(picker) => picker.wheel(lines),
                Overlay::Sheet(sheet) => sheet.wheel(lines),
                Overlay::Bundle(card) => card.wheel(lines),
                Overlay::Phone(card) => card.wheel(lines),
                _ => {}
            }
            self.redraw();
            return;
        }
        if self.panel_wheel(lines) {
            self.redraw();
            return;
        }
        if self.ui.mp.modal() {
            self.mp_wheel(lines);
            self.redraw();
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            memory.scroll(-lines);
            self.redraw();
            return;
        }
        if let Some(board) = &mut self.ui.board {
            board.scroll(-lines);
            self.redraw();
            return;
        }
        if let Some(window) = &mut self.ui.covers {
            window.wheel(lines);
            self.redraw();
            return;
        }
        if self.ui.wall.open {
            let (x, y) = self.mouse;
            let over_strip = self.layout.wall.as_ref().is_some_and(|wall| wall.strip.contains(x, y));
            let control = self.mods.control_key() || self.mods.super_key();
            self.wall_wheel(lines, over_strip, control);
            self.redraw();
            return;
        }
        if self.ui.multi_shown() && self.ui.hover == Some(Target::Multi) {
            self.mp_wheel(lines);
            self.redraw();
            return;
        }
        if self.ui.games.open && !self.ui.options_open {
            self.games_wheel(lines);
            self.redraw();
            return;
        }
        if self.ui.options_open {
            self.option_wheel(lines);
            self.redraw();
            return;
        }
        let (x, y) = self.mouse;
        let l = &self.layout;
        if l.body.contains(x, y) || l.table_bar.contains(x, y) || l.heading.contains(x, y) {
            let first = self.ui.table_first as i32 - lines;
            self.ui.table_first = first.max(0) as usize;
            self.clamp_table();
        } else if l.log.contains(x, y) {
            self.scroll_log(lines);
        }
        self.redraw();
    }

    fn outcome(&mut self, outcome: Outcome, event_loop: &ActiveEventLoop) {
        match outcome {
            Outcome::Nothing => {}
            Outcome::Redraw => self.redraw(),
            Outcome::Close => {
                self.ui.overlay = None;
                self.picker_closed();
            }
            Outcome::Act(action) => {
                self.ui.overlay = None;
                self.act(action, event_loop);
            }
            Outcome::Stay(action) => self.act(action, event_loop),
            Outcome::Paste => self.prompt_paste(),
            Outcome::Navigate(path) => {
                let folders = matches!(&self.ui.overlay, Some(Overlay::Picker(picker)) if picker.folders_only);
                self.list_dir(path, folders);
            }
            Outcome::Picked(paths) => {
                self.ui.overlay = None;
                self.picker_picked(paths);
            }
        }
    }

    /// A picker (the window's or the system's) was closed with nothing chosen.
    pub(crate) fn picker_closed(&mut self) {
        // a reconversion's ROM lookup waits for its folder: a closed picker cancels it
        self.other_card_back();
        if let Some(purpose) = self.ui.picker_for.take() {
            if purpose == "lookup" {
                self.games_act(crate::games_app::GAct::LookupCancel);
            }
        }
        self.ui.options.picking = None;
    }

    /// Folders or files were chosen in a picker, for what `picker_for` says (no purpose: games to add).
    pub(crate) fn picker_picked(&mut self, paths: Vec<String>) {
        match self.ui.picker_for.take() {
            Some(key) if self.other_picked(&key, &paths) => {}
            Some(key) if self.extras_picked(&key, paths.clone()) => {}
            Some(key) if self.games_picked(&key, Some(paths.clone())) => {}
            Some(key) if self.knowledge_picked(&key, paths.clone()) => {}
            Some(key) => self.option_path_picked(key, paths),
            None => self.scan(paths, false),
        }
    }

    /// A key over what is open: its outcome, None when nothing is. `repeat`: the key is held.
    pub(crate) fn overlay_key(&mut self, key: &Key, typed: Option<&str>, repeat: bool, began: Instant) -> Option<Outcome> {
        let overlay = self.ui.overlay.as_mut()?;
        if !overlay.takes(began) || repeat && !overlay.takes_repeat(key) {
            return Some(Outcome::Nothing);
        }
        Some(match overlay {
            Overlay::Menu(_) if matches!(key, Key::Named(NamedKey::Escape)) => Outcome::Close,
            Overlay::Menu(_) => Outcome::Nothing,
            Overlay::Dropdown(_) if matches!(key, Key::Named(NamedKey::Escape)) => Outcome::Close,
            Overlay::Dropdown(list) => list.key(key),
            Overlay::Dialog(dialog) => dialog.key(key),
            Overlay::Picker(picker) => picker.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
            Overlay::Sheet(sheet) => sheet.key(key),
            Overlay::Phone(card) => card.key(key),
            Overlay::Prompt(card) => card.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
            Overlay::Bundle(card) => card.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
            Overlay::Program(card) => card.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
        })
    }

    pub(super) fn key(&mut self, key: &Key, typed: Option<&str>, repeat: bool, event_loop: &ActiveEventLoop) {
        if let Some(outcome) = self.overlay_key(key, typed, repeat, Instant::now()) {
            self.outcome(outcome, event_loop);
            self.redraw();
            return;
        }
        if self.panel_key(key, typed, repeat) {
            self.redraw();
            return;
        }
        if self.ui.mp.modal() {
            self.mp_key(key, typed);
            self.redraw();
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            let ask = memory.key(key);
            self.memory_ask(ask);
            self.redraw();
            return;
        }
        if let Some(board) = &mut self.ui.board {
            let ask = board.key(key);
            self.board_ask(ask);
            self.redraw();
            return;
        }
        if self.ui.covers.is_some() {
            self.covers_key(key, typed);
            self.redraw();
            return;
        }
        if self.ui.wall.open {
            let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
            if self.wall_key(key, typed, control, shift) {
                self.redraw();
            }
            return;
        }
        if self.ui.pane_takes(key) {
            self.mp_key(key, typed);
            self.redraw();
            return;
        }
        let control = self.mods.control_key() || self.mods.super_key();
        // a field being typed in, or an Options slider with the keyboard: its keys are its own
        let typing = self.ui.options_open && (self.ui.options.editing.is_some() || self.ui.options.sliding.is_some())
            || self.ui.games.open && self.ui.games.editing.is_some();
        if !typing && !self.ui.games.open && self.log_key(typed, control, matches!(key, Key::Named(NamedKey::Escape))) {
            self.redraw();
            return;
        }
        if self.ui.options_open && self.option_tab(key) {
            self.redraw();
            return;
        }
        if !typing && self.band_key(key, event_loop) {
            self.redraw();
            return;
        }
        if self.ui.options_open {
            self.option_key(key, typed);
            self.redraw();
            return;
        }
        if self.ui.games.open && self.games_key(key, typed) {
            self.redraw();
            return;
        }
        match key {
            Key::Named(NamedKey::Escape) => self.ui.tooltip = None,
            _ if self.ui.games.open => return,
            Key::Named(NamedKey::Delete) => self.act(Action::RemoveSelected, event_loop),
            Key::Named(NamedKey::ArrowDown) => self.move_selection(1),
            Key::Named(NamedKey::ArrowUp) => self.move_selection(-1),
            Key::Named(NamedKey::PageDown) => self.move_selection(self.layout.rows_shown.max(1) as i32),
            Key::Named(NamedKey::PageUp) => self.move_selection(-(self.layout.rows_shown.max(1) as i32)),
            Key::Character(text) if control && text.eq_ignore_ascii_case("a") => self.act(Action::SelectAll, event_loop),
            Key::Character(text) if control && text.eq_ignore_ascii_case("o") => self.act(Action::Btn(Btn::AddRoms), event_loop),
            _ => return,
        }
        self.redraw();
    }

    /// « Moderne »: its bar's buttons change with the page; the keyboard's place left on one that is no longer there is forgotten, or Enter would press
    /// what nobody sees (in Compiled Games Tab to « Front-end », then a click on « Convert »: review of 30 December 2026).
    pub(crate) fn band_place_seen(&mut self) {
        if self.ui.modern() && self.ui.band_focus.is_some() {
            self.fresh_layout();
            self.ui.band_focus = self.ui.band_focus.filter(|btn| crate::modern::stops(&self.layout).contains(btn));
        }
    }

    /// Tab goes over the band's tiles and the radio's switch (« Moderne »: over its bar), Enter or Space presses the one lit, Escape
    /// leaves them. False when the key is not theirs.
    fn band_key(&mut self, key: &Key, event_loop: &ActiveEventLoop) -> bool {
        let Key::Named(named) = key else { return false };
        self.band_place_seen();
        match (named, self.ui.band_focus) {
            (NamedKey::Tab, at) => self.ui.band_focus = crate::band::next_in(&self.ui, &self.layout, at, self.mods.shift_key()),
            (NamedKey::Enter | NamedKey::Space, Some(btn)) if self.ui.enabled(btn) => self.act(Action::Btn(btn), event_loop),
            (NamedKey::Escape, Some(_)) => self.ui.band_focus = None,
            _ => return false,
        }
        true
    }

    // --- drawing ----------------------------------------------------------------------------------------------------------
}
