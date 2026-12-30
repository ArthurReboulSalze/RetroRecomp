//! The box-art window (gui_covers.py): one window where the player drops an image, chooses a file or types a game's title to
//! give it its cover, one row per game. It lists the games of a batch that ended without box art (« Box art not found »), the
//! queue's rows given « Choose box art… », and Compiled Games' games. The requests and what an image does are the
//! converter's (ui_bridge_games.py, cover_requests.py): it sends the rows (`covers`), this window shows them and says what the
//! player did. It stays over the main window until closed; a picker or a message may open over it.

use crate::form::Editing;
use crate::bars::Bar;
use crate::gfx::{Image, Rect};
use crate::i18n::Strings;
use crate::json::Json;
use crate::paint::{Look, Paint, State};
use std::collections::HashMap;

pub struct CoverRow {
    pub key: String,
    pub title: String,
    pub console: String,
    pub kind: String,
    pub state: String,
    pub message: String,
    pub current: bool,
    pub thumb: Option<String>,
    pub can_title: bool,
}

impl CoverRow {
    fn from_json(value: &Json) -> CoverRow {
        let text = |key: &str| value.get(key).str().to_string();
        CoverRow {
            key: text("key"), title: text("title"), console: text("console"), kind: text("kind"), state: text("state"),
            message: text("message"), current: value.get("current").bool(), thumb: value.get("thumb").opt_str().map(str::to_string),
            can_title: value.get("can_title").bool(),
        }
    }

    /// Where the row stands, and its tone: 0 quiet, 1 an error, 2 done (gui_covers.cover_refresh).
    pub fn status(&self, strings: &Strings, busy: bool) -> (String, u8) {
        let key = match self.state.as_str() {
            "waiting" if self.kind == "missing" => "cover_ask_waiting",
            "waiting" if self.current => "cover_pick_current",
            "waiting" => "cover_pick_waiting",
            "chosen" => "cover_pick_chosen",
            "ready" if busy => "cover_ask_ready_later",
            "ready" => "cover_ask_ready",
            "applying" => "cover_ask_applying",
            "applied" => "cover_ask_applied",
            "skipped" => "cover_ask_skipped",
            _ => "cover_ask_failed",
        };
        let failed = key == "cover_ask_failed";
        if !self.message.is_empty() && !failed {
            let text = if strings.has(&self.message) { strings.t(&self.message) } else { self.message.clone() };
            return (text, 1);
        }
        let text = if failed { strings.f(key, &[("error", self.message.as_str().into())]) } else { strings.t(key) };
        (text, if failed { 1 } else if matches!(self.state.as_str(), "applied" | "chosen") { 2 } else { 0 })
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Hit {
    Zone(usize),
    Choose(usize),
    Search(usize),
    Skip(usize),
    Field,
    Go,
    Close,
    Never,
    Bar,
}

/// What a click or a key asks of the window's owner.
pub enum Ask {
    Nothing,
    Redraw,
    Choose(String),
    Title(String, String),
    Skip(String),
    Close,
    Never,
}

#[derive(Default)]
pub struct CoverWindow {
    pub rows: Vec<CoverRow>,
    pub busy: bool,
    pub status: String,
    /// The row whose typed-title field is open, and what is typed there.
    pub titled: Option<String>,
    pub typed: String,
    pub editing: Option<Editing>,
    pub first: usize,
    pub hover: Option<Hit>,
    thumbs: HashMap<(String, i32), Image>,
    frame: Rect,
    zones: Vec<(usize, Rect)>,
    buttons: Vec<(Hit, Rect)>,
    field: Rect,
    bar: Rect,
    shown: usize,
}

const THUMBNAIL: f32 = 88.0;
const ROW_GAP: f32 = 18.0;
const MOST_ROWS: usize = 4;

impl CoverWindow {
    /// The rows the converter sent; the typed title stays with its row.
    pub fn update(&mut self, event: &Json) {
        self.rows = event.get("rows").arr().iter().map(CoverRow::from_json).collect();
        self.busy = event.get("busy").bool();
        if self.titled.as_ref().is_some_and(|key| !self.rows.iter().any(|row| &row.key == key)) {
            self.titled = None;
            self.editing = None;
        }
        self.first = self.first.min(self.rows.len().saturating_sub(1));
    }

    /// The row a drop is for: the one under the pointer, else the only game still waiting (gui_covers.target_request).
    pub fn drop_target(&self, at: (i32, i32)) -> Option<String> {
        if let Some((index, _)) = self.zones.iter().find(|(_, rect)| rect.contains(at.0, at.1)) {
            return Some(self.rows[*index].key.clone());
        }
        let waiting: Vec<&CoverRow> = self.rows.iter().filter(|row| row.state == "waiting").collect();
        match waiting[..] {
            [row] => Some(row.key.clone()),
            _ => None,
        }
    }

    fn missing(&self) -> bool {
        self.rows.iter().any(|row| row.kind == "missing")
    }

    fn picture(&mut self, path: &str, size: i32) -> Option<&Image> {
        let key = (path.to_string(), size);
        if !self.thumbs.contains_key(&key) {
            let image = std::fs::read(path).ok().and_then(|file| crate::png::decode(&file))?;
            let fit = (size as f64 / image.width as f64).min(size as f64 / image.height as f64).min(1.0);
            let (w, h) = (((image.width as f64 * fit).round() as usize).max(1), ((image.height as f64 * fit).round() as usize).max(1));
            if self.thumbs.len() > 64 {
                self.thumbs.clear();
            }
            self.thumbs.insert(key.clone(), crate::png::resize(&image, w, h));
        }
        self.thumbs.get(&key)
    }

    pub fn paint(&mut self, p: &mut Paint, strings: &Strings, window: (i32, i32)) {
        let pal = p.pal;
        p.veil(window, 110);
        let width = p.px(680.0).min(window.0 - p.px(24.0));
        let (pad_x, pad_y) = (p.px(22.0), p.px(18.0));
        let inner = width - 2 * pad_x;
        let (body, bold) = (p.body(), p.bold(10.0));
        let line = p.text.line_height(body);
        let missing = self.missing();
        let title = strings.t(if missing { "cover_ask_title" } else { "cover_pick_title" });
        let heading = p.title_style(&title, inner);
        let note = p.text.wrap(&strings.t(if missing { "cover_ask_note" } else { "cover_pick_note" }), inner, body);
        let status = if self.status.is_empty() { Vec::new() } else { p.text.wrap(&self.status, inner, body) };
        let zone = p.px(THUMBNAIL);
        let row_h = zone + p.px(ROW_GAP);
        let field_h = line + p.px(8.0);
        let title_band = if self.titled.is_some() { line + p.px(4.0) + field_h + p.px(10.0) } else { 0 };
        let button_h = p.px(30.0);
        let fixed = pad_y + p.text.line_height(heading) + p.px(10.0) + note.len() as i32 * line + p.px(10.0) + title_band
            + p.px(10.0) + status.len() as i32 * line + if status.is_empty() { 0 } else { p.px(8.0) } + button_h + pad_y;
        let room = ((window.1 - p.px(16.0) - fixed) / row_h.max(1)).max(1) as usize;
        self.shown = self.rows.len().min(MOST_ROWS).min(room).max(1);
        self.first = self.first.min(self.rows.len().saturating_sub(self.shown));
        let height = (fixed + self.shown as i32 * row_h).min(window.1 - p.px(8.0));
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let x = frame.x + pad_x;
        let mut y = frame.y + pad_y;
        p.title(&title, x, y, heading);
        y += p.text.line_height(heading) + p.px(10.0);
        for text in &note {
            p.text.draw(p.c, text, x, y, body, pal.muted);
            y += line;
        }
        y += p.px(10.0);
        self.zones.clear();
        self.buttons.clear();
        self.field = Rect::default();
        let scrolls = self.rows.len() > self.shown;
        let bar_w = if scrolls { p.px(10.0) } else { 0 };
        let list = Rect::new(x, y, inner, self.shown as i32 * row_h + title_band);
        self.bar = Rect::new(list.right() - bar_w, list.y, bar_w, list.h);
        let buttons_w = p.px(150.0).min(inner / 3);
        let mut top = list.y;
        for index in self.first..(self.first + self.shown).min(self.rows.len()) {
            let (row_title, console, key, state, can_title, kind) = {
                let row = &self.rows[index];
                (row.title.clone(), row.console.clone(), row.key.clone(), row.state.clone(), row.can_title, row.kind.clone())
            };
            let zone_rect = Rect::new(x, top + p.px(4.0), zone, zone);
            self.zones.push((index, zone_rect));
            if p.modern() {
                p.boxed(zone_rect, 10.0, pal.subtle_border, pal.field);
            } else {
                p.c.fill(zone_rect, pal.field);
            }
            let thumb_path = self.rows[index].thumb.clone();
            let picture = thumb_path.and_then(|path| self.picture(&path, zone - p.px(6.0)).cloned());
            match picture {
                Some(image) => {
                    let (cx, cy) = zone_rect.centre();
                    p.c.image(&image, cx - image.width as i32 / 2, cy - image.height as i32 / 2);
                }
                None => {
                    let lit = self.hover == Some(Hit::Zone(index));
                    let ink = if lit { pal.gold_hover } else { pal.gold };
                    if p.modern() {
                        p.dashes(zone_rect.inset(p.px(4.0), p.px(4.0)), 7.0, if lit { ink } else { pal.border });
                    } else {
                        p.c.dashed_frame(zone_rect.inset(p.px(3.0), p.px(3.0)), ink, p.px(4.0).max(2));
                    }
                    let small = p.ui(8.0);
                    let small_line = p.text.line_height(small);
                    let words = p.text.wrap(&strings.t("cover_ask_drop_here"), zone - p.px(12.0), small);
                    let mut wy = zone_rect.y + (zone - words.len() as i32 * small_line) / 2;
                    for text in &words {
                        p.text_centred(Rect::new(zone_rect.x, wy, zone, small_line), text, small, pal.muted);
                        wy += small_line;
                    }
                }
            }
            // the title, its console and where it stands
            let text_x = zone_rect.right() + p.px(14.0);
            let text_w = (x + inner - bar_w - buttons_w - p.px(8.0)) - text_x;
            let mut ty = zone_rect.y;
            let bold_line = p.text.line_height(bold);
            for piece in p.text.wrap(&row_title, text_w, bold).into_iter().take(2) {
                p.text.draw(p.c, &piece, text_x, ty, bold, pal.text);
                ty += bold_line;
            }
            p.text_left(Rect::new(text_x, ty, text_w, line), &console, body, pal.muted);
            ty += line + p.px(4.0);
            let (status_text, tone) = self.rows[index].status(strings, self.busy);
            let ink = match tone { 1 => pal.error, 2 => pal.success, _ => pal.muted };
            for piece in p.text.wrap(&status_text, text_w, body).into_iter().take(((zone_rect.bottom() - ty) / line.max(1)).max(1) as usize) {
                p.text.draw(p.c, &piece, text_x, ty, body, ink);
                ty += line;
            }
            // Choose…, Search by title…, Skip (a game without box art only)
            let bx = x + inner - bar_w - buttons_w;
            let bh = p.px(26.0);
            let mut by = zone_rect.y;
            let applying = state == "applying";
            let mut place = |hit: Hit, label: String, enabled: bool, p: &mut Paint, buttons: &mut Vec<(Hit, Rect)>| {
                let rect = Rect::new(bx, by, buttons_w, bh);
                let st = State { hover: self.hover == Some(hit), disabled: !enabled, ..State::default() };
                p.button_face(rect, Look::Plain, st);
                let small = if p.text.width(&label, body) > rect.w - 2 * p.px(4.0) { p.ui(9.0) } else { body };
                p.text_centred(rect.inset(p.px(4.0), 0), &label, small, if enabled { pal.text } else { pal.disabled });
                if enabled {
                    buttons.push((hit, rect));
                }
                by += bh + p.px(6.0);
            };
            place(Hit::Choose(index), strings.t("cover_ask_choose"), !applying, p, &mut self.buttons);
            place(Hit::Search(index), format!("{}…", strings.t("cover_title_search")), can_title && !applying, p, &mut self.buttons);
            if kind == "missing" {
                place(Hit::Skip(index), strings.t("cover_ask_skip"), matches!(state.as_str(), "waiting" | "failed"), p, &mut self.buttons);
            }
            top += row_h;
            // the typed-title field under its row
            if self.titled.as_deref() == Some(key.as_str()) {
                p.text.draw(p.c, &strings.f("cover_title_ask", &[("title", "".into())]), x, top, body, pal.text);
                let go_w = p.text.width(&strings.t("cover_title_search"), body) + p.px(28.0);
                self.field = Rect::new(x, top + line + p.px(4.0), inner - bar_w - go_w - p.px(10.0), field_h);
                let go = Rect::new(self.field.right() + p.px(10.0), self.field.y, go_w, field_h);
                let st = State { hover: self.hover == Some(Hit::Field), ..State::default() };
                let typed = self.typed.clone();
                p.text_field(self.field, &typed, false, body, st, self.editing.as_mut());
                let st = State { hover: self.hover == Some(Hit::Go), ..State::default() };
                p.button(go, &strings.t("cover_title_search"), Look::Primary, st, body);
                self.buttons.push((Hit::Go, go));
                top += title_band;
            }
        }
        if scrolls {
            p.scrollbar(self.bar, self.first as f32, self.shown as f32, self.rows.len() as f32, self.hover == Some(Hit::Bar));
        }
        // the foot: the status, then Close (and « Don't ask again » while a game without box art is listed)
        let mut y = frame.bottom() - pad_y - button_h - if status.is_empty() { 0 } else { p.px(8.0) + status.len() as i32 * line };
        for text in &status {
            p.text.draw(p.c, text, x, y, body, pal.muted);
            y += line;
        }
        let top = frame.bottom() - pad_y - button_h;
        let mut right = frame.right() - pad_x;
        let mut foot = vec![(Hit::Close, strings.t("close"))];
        if missing {
            foot.push((Hit::Never, strings.t("cover_ask_never")));
        }
        for (hit, label) in foot {
            let w = (p.text.width(&label, body) + p.px(28.0)).max(p.px(90.0));
            let rect = Rect::new(right - w, top, w, button_h);
            let st = State { hover: self.hover == Some(hit), ..State::default() };
            p.button(rect, &label, Look::Plain, st, body);
            self.buttons.push((hit, rect));
            right -= w + p.px(8.0);
        }
    }

    /// Its scrollbar (bars.rs), None when every row shows.
    pub fn bar(&self) -> Option<Bar> {
        Bar::new(self.bar, self.first, self.shown, self.rows.len())
    }

    pub fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        if let Some((hit, _)) = self.buttons.iter().find(|(_, rect)| rect.contains(x, y)) {
            return Some(*hit);
        }
        if self.field.contains(x, y) {
            return Some(Hit::Field);
        }
        if self.bar.w > 0 && self.bar.contains(x, y) {
            return Some(Hit::Bar);
        }
        self.zones.iter().find(|(_, rect)| rect.contains(x, y)).map(|(index, _)| Hit::Zone(*index))
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    pub fn wheel(&mut self, lines: i32) {
        let most = self.rows.len().saturating_sub(self.shown) as i32;
        let step = if lines > 0 { -1 } else { 1 };
        self.first = (self.first as i32 + step).clamp(0, most.max(0)) as usize;
    }

    fn toggle_title(&mut self, index: usize) {
        let key = self.rows[index].key.clone();
        if self.titled.as_ref() == Some(&key) {
            self.titled = None;
            self.editing = None;
        } else {
            self.typed = self.rows[index].title.clone();
            self.editing = Some(Editing { key: "cover_title".into(), cursor: self.typed.len(), anchor: 0, scroll: 0 });
            self.titled = Some(key);
        }
    }

    pub fn go(&mut self) -> Ask {
        let typed: String = self.typed.split_whitespace().collect::<Vec<_>>().join(" ");
        match self.titled.clone() {
            Some(key) if !typed.is_empty() => {
                self.titled = None;
                self.editing = None;
                Ask::Title(key, typed)
            }
            _ => Ask::Nothing,
        }
    }

    pub fn click(&mut self, x: i32, y: i32) -> Ask {
        let hit = self.hit(x, y);
        if hit != Some(Hit::Field) && hit != Some(Hit::Go) {
            self.editing = None;
        }
        match hit {
            Some(Hit::Zone(index)) | Some(Hit::Choose(index)) if self.rows[index].state != "applying" => Ask::Choose(self.rows[index].key.clone()),
            Some(Hit::Search(index)) => {
                self.toggle_title(index);
                Ask::Redraw
            }
            Some(Hit::Skip(index)) => Ask::Skip(self.rows[index].key.clone()),
            Some(Hit::Field) => {
                if self.editing.is_none() {
                    self.editing = Some(Editing { key: "cover_title".into(), cursor: self.typed.len(), anchor: self.typed.len(), scroll: 0 });
                }
                Ask::Redraw
            }
            Some(Hit::Go) => self.go(),
            Some(Hit::Close) => Ask::Close,
            Some(Hit::Never) => Ask::Never,
            _ => Ask::Nothing,
        }
    }
}
