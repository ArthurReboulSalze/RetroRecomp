//! Multiplayer in the Play view (Arthur, 14 December 2026): a pane under the list of games, left of the cover, with a handle over
//! it as the log's. The pages, the room and its rules are the Multiplayer window's own (mp.rs, mp_draw.rs, mp_lobby.rs): here are
//! the pane's place, its title row and the pages it lays out its own way: the first one, the host's, and the room in three columns.
//! The game hosted is the one selected in the list. The front-end keeps the pop-up (mp_draw::paint).

use crate::app::Ui;
use crate::games::Game;
use crate::gfx::Rect;
use crate::mp::{hint, shared_only, Area, Field, Hit, Mp, Page, Player, Room, Words, SHARINGS};
use crate::mp_draw::{begin, colours, end, label_column, near_rows, online_rows, row_label, sharing_choice, warnings, with_kit, Kind, Kit};
use crate::mp_lobby::{banner, chat, fix_choice, invite_card, keep_open_offered, late_count, link_line, players_card,
                      publish_card, room_game, round_state, Look};
use crate::paint::{Paint, Scale};
use crate::view::Target;

/// The pane's usual and least height, and the height under which the handle let go folds it away.
const HEIGHT: f32 = 302.0;
const LEAST: f32 = 150.0;
const FOLD: f32 = 80.0;
/// The handle's row, and what the list keeps over it: its heading and three games.
pub const HANDLE: f32 = 12.0;
const LIST: f32 = 100.0;
/// Three columns from this width on; under it the room is one column that scrolls.
const WIDE: f32 = 620.0;
/// Under this height for a page (the least window) its buttons come first: one line of words a card, Launch without its note.
const LOW: f32 = 170.0;

/// Where the player left the pane: open or folded, and its height in units of 1x (0: the usual one).
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Pane {
    pub open: bool,
    pub height: f32,
}

impl Pane {
    /// The handle pulled so that the pane is `height` units high: under a least height it folds, past it it opens.
    pub fn pull(&mut self, height: f32, most: f32) {
        self.open = height >= FOLD;
        if self.open {
            self.height = height.clamp(LEAST, most.max(LEAST)).round();
        }
    }
}

/// The list, the handle and the pane in `area`: (the list's height, the handle, the pane, the highest it gets).
pub fn place(pane: Pane, s: Scale, area: Rect) -> (i32, Rect, Rect, i32) {
    let handle = s.px(HANDLE);
    let most = (area.h - handle - s.px(LIST)).max(s.px(LEAST).min(area.h - handle - s.px(50.0)));
    let wanted = s.px(if pane.height > 0.0 { pane.height } else { HEIGHT });
    let height = if pane.open { wanted.max(s.px(LEAST)).min(most) } else { 0 };
    let list = area.h - handle - height;
    (list, Rect::new(area.x, area.y + list, area.w, handle), Rect::new(area.x, area.bottom() - height, area.w, height), most)
}

/// The game the pane hosts: the one selected in the list.
pub fn selected(ui: &Ui) -> Option<&Game> {
    let games = &ui.games;
    let key = games.card.key.as_ref().filter(|key| games.selected.contains(*key))?;
    games.game(key)
}

/// The same, when the multiplayer plays it on this PC.
pub fn hostable(ui: &Ui) -> Option<String> {
    selected(ui).map(|game| game.key.clone()).filter(|key| ui.mp.game(key).is_some())
}

/// The controls a room opens with: « one controller per player » is shared on a handheld without a link cable.
pub fn opening_sharing(mp: &Mp, words: &Words) -> String {
    let shared = mp.host_choice().is_some_and(|game| shared_only(words.systems, &game.system));
    if shared && mp.sharing == "per_player" { "everyone".into() } else { mp.sharing.clone() }
}

/// The handle between the list and the pane, as the log's.
pub fn paint_handle(ui: &Ui, rect: Rect, p: &mut Paint) {
    let pal = p.pal;
    let lit = ui.hover == Some(Target::MultiHandle) || ui.dragging_multi();
    let half = p.px(18.0);
    let (cx, cy) = rect.centre();
    p.c.line(((cx - half) as f32, cy as f32), ((cx + half) as f32, cy as f32), p.px(3.0).max(2) as f32, if lit { pal.text } else { pal.muted });
}

/// What the pane says of the list's selection: the game's title, and whether it can be hosted.
struct Pick {
    title: Option<String>,
    key: Option<String>,
}

pub fn paint(ui: &mut Ui, rect: Rect, p: &mut Paint) {
    let pal = p.pal;
    p.c.fill(rect, pal.border);
    p.c.fill(rect.inset(1, 1), pal.background);
    let pick = Pick { title: selected(ui).map(|game| game.title.clone()), key: hostable(ui) };
    with_kit(ui, p, true, |k, mp, words| {
        mp.frame = rect;
        let saved = k.p.c.clip;
        k.p.c.clip = saved.intersect(rect.inset(1, 1));
        let area = Rect::new(rect.x + k.px(14.0), rect.y + k.px(8.0), rect.w - k.px(28.0), rect.h - k.px(18.0));
        match mp.page {
            Page::Entry => entry(k, mp, words, area, &pick),
            Page::Host => host(k, mp, words, area, &pick),
            Page::Join => crate::mp_draw::join(k, mp, words, area),
            Page::Nearby => nearby(k, mp, words, area),
            Page::Online => online(k, mp, words, area),
            Page::Lobby => lobby(k, mp, words, area, &pick),
        }
        k.p.c.clip = saved;
    });
}

// --- the title row ----------------------------------------------------------------------------------------------------------

/// The row's height: its buttons'.
fn head_h(k: &Kit) -> i32 {
    k.px(26.0)
}

/// The cross that folds the pane, at the row's right; what is left of the row.
fn cross(k: &mut Kit, area: Rect) -> i32 {
    let size = k.px(22.0);
    let rect = Rect::new(area.right() - size, area.y + (head_h(k) - size) / 2, size, size);
    close_mark(k, rect, Hit::Fold);
    rect.x - k.px(8.0)
}

/// A cross in `rect` that acts as `hit`.
pub fn close_mark(k: &mut Kit, rect: Rect, hit: Hit) {
    let pal = k.p.pal;
    let hover = k.hovered(hit);
    if hover {
        k.p.c.round_rect(rect, k.px(5.0), pal.hover);
    }
    let (cx, cy) = (rect.x as f32 + rect.w as f32 / 2.0, rect.y as f32 + rect.h as f32 / 2.0);
    let (arm, thick) = (k.p.s.0 * 4.5, k.p.s.0 * 1.6);
    let ink = if hover { pal.text } else { pal.muted };
    k.p.c.line((cx - arm, cy - arm), (cx + arm, cy + arm), thick, ink);
    k.p.c.line((cx - arm, cy + arm), (cx + arm, cy - arm), thick, ink);
    k.hit(rect, hit);
}

/// The title row of a page inside: Back, the title, the mode; the cross at the right. Its height and where its words end.
pub fn head(k: &mut Kit, mp: &Mp, words: &Words, area: Rect, title: &str) -> (i32, i32) {
    head_with(k, mp, words, area, title, None)
}

/// The same with the page's main button in it: a page of rows scrolls whole, its button always in sight.
fn head_with(k: &mut Kit, mp: &Mp, words: &Words, area: Rect, title: &str, action: Option<(String, Kind, Hit, bool)>) -> (i32, i32) {
    let pal = k.p.pal;
    let h = head_h(k);
    let mut right = cross(k, area);
    if let Some((label, kind, hit, enabled)) = action {
        let (w, bh) = (k.button_w(&label, kind, false), k.button_h(kind));
        right -= w;
        k.button(Rect::new(right, area.y + (h - bh) / 2, w, bh), &label, kind, hit, enabled, None);
        right -= k.px(12.0);
    }
    let back = words.t("mp_back");
    let w = k.button_w(&back, Kind::RowSoft, false);
    let bh = k.button_h(Kind::RowSoft);
    k.button(Rect::new(area.x, area.y + (h - bh) / 2, w, bh), &back, Kind::RowSoft, Hit::Back, true, None);
    let style = k.bold(12.5);
    let x = area.x + w + k.px(12.0);
    let y = area.y + (h - k.line(style)) / 2;
    let x = x + k.label(x, y, right - x, title, style, pal.text) + k.px(12.0);
    let small = k.ui(9.0);
    let mode = words.t(if mp.shown_internet() { "mp_mode_internet" } else { "mp_mode_local" });
    let y = area.y + (h - k.line(small)) / 2;
    k.label(x, y, right - x, &mode, small, pal.muted);
    (h, right)
}

// --- the first page: host, join, nearby, online ---------------------------------------------------------------------------------

fn entry(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect, pick: &Pick) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let h = head_h(k);
    let right = cross(k, area);
    let title = k.bold(12.5);
    let title_w = k.label(area.x, area.y + (h - k.line(title)) / 2, area.w / 2, &words.t("mp_title"), title, pal.text);
    let parts = [(words.t("mp_mode_local"), None, !mp.internet, true, Hit::ModeLocal),
                 (words.t("mp_mode_internet"), None, mp.internet, mp.internet_ready, Hit::ModeInternet)];
    let track = k.segment(area.x + title_w + k.px(16.0), area.y, &parts, pal.background);
    let small = k.ui(9.0);
    if !mp.internet_ready {
        let x = track.right() + k.px(10.0);
        let y = area.y + (h - k.line(small)) / 2;
        k.label(x, y, right - x, &words.t("mp_internet_soon"), small, pal.muted);
    }
    let top = area.y + h + k.px(10.0);
    let room = Rect::new(area.x, top, area.w, area.bottom() - top);
    let (saved, start) = begin(k, mp, Area::Page, room);
    let mut y = start;
    let inner_w = area.w - k.px(8.0);
    if mp.asking_warnings() {
        y += warnings(k, words, Rect::new(area.x, y, inner_w, 0));
        end(k, mp, Area::Page, room, saved, start, y);
        return;
    }
    // the host's card speaks of the game selected in the list
    let host_note = if !mp.loaded { words.t("mp_games_loading") } else if mp.games.is_empty() { words.t("mp_games_none") } else {
        match (&pick.title, &pick.key) {
            (Some(title), Some(_)) => words.f("mp_pane_host_game", &[("title", title.clone().into())]),
            (Some(title), None) => words.f("mp_pane_not_this", &[("title", title.clone().into())]),
            _ => words.t("mp_pane_pick"),
        }
    };
    let ready = mp.open_ready() && pick.key.is_some();
    let cards = [
        (words.t("mp_host"), host_note, vec![(words.t("mp_open_room"), Kind::Gold, Hit::OpenRoom, ready)]),
        (words.t("mp_join"), words.t("mp_join_card_note"), vec![(words.t("mp_join"), Kind::Soft, Hit::Choice(1), true)]),
        (words.t("mp_nearby_card"), words.t("mp_nearby_card_short"), vec![(words.t("mp_nearby_open"), Kind::Soft, Hit::Choice(2), !mp.internet)]),
        (words.t("mp_online_card"), words.t("mp_online_card_short"), vec![(words.t("mp_online_open"), Kind::Soft, Hit::Choice(3), mp.internet),
                                                                          (words.t("mp_online_create"), Kind::Soft, Hit::OnlineCreate, mp.internet)]),
    ];
    let gap = k.px(8.0);
    let across = if inner_w >= k.px(WIDE) { 4 } else if inner_w >= k.px(320.0) { 2 } else { 1 };
    let cell_w = (inner_w - (across - 1) * gap) / across;
    let low = room.h < k.px(LOW);
    let pad = k.px(if low { 5.0 } else { 12.0 });
    let inner = cell_w - 2 * pad;
    let name = k.bold(11.0);
    let cards = cards.map(|(title, note, buttons)| {
        let buttons: Vec<_> = buttons.into_iter().map(|(label, kind, hit, on)| {
            (label, if !low { kind } else if kind == Kind::Gold { Kind::RowGold } else { Kind::RowSoft }, hit, on)
        }).collect();
        (title, note, buttons)
    });
    let bh = k.button_h(if low { Kind::RowGold } else { Kind::Gold });
    // two buttons side by side where their words hold, else one above the other
    let beside = |k: &mut Kit, buttons: &[(String, Kind, Hit, bool)]| {
        let widest = buttons.iter().map(|(label, kind, ..)| k.button_w(label, *kind, false)).max().unwrap_or(0);
        buttons.len() as i32 * widest + (buttons.len() as i32 - 1) * k.px(6.0) <= inner
    };
    let mut heights = Vec::new();
    for (title, note, buttons) in &cards {
        let lines = if beside(k, buttons) { 1 } else { buttons.len() as i32 };
        let words_h = if low { k.line(small) } else { k.para_h(note, inner, small) };
        heights.push(2 * pad + k.para_h(title, inner, name) + k.px(3.0) + words_h + k.px(if low { 3.0 } else { 10.0 }) + lines * bh + (lines - 1) * k.px(5.0));
    }
    for (row, line) in cards.chunks(across as usize).enumerate() {
        let first = row * across as usize;
        let cell_h = heights[first..first + line.len()].iter().max().copied().unwrap_or(0);
        for (column, (title, note, buttons)) in line.iter().enumerate() {
            let cell = Rect::new(area.x + column as i32 * (cell_w + gap), y, cell_w, cell_h);
            k.card(cell, c.card, 8.0);
            let mut cy = cell.y + pad;
            cy += k.para(cell.x + pad, cy, inner, title, name, pal.text) + k.px(3.0);
            if low { k.label(cell.x + pad, cy, inner, note, small, pal.muted); } else { k.para(cell.x + pad, cy, inner, note, small, pal.muted); }
            let side = beside(k, buttons);
            let (n, between) = (buttons.len() as i32, k.px(if side { 6.0 } else { 5.0 }));
            let w = if side { (inner - (n - 1) * between) / n } else { inner };
            let by = cell.bottom() - pad - if side { bh } else { n * bh + (n - 1) * between };
            for (at, (label, kind, hit, enabled)) in buttons.iter().enumerate() {
                let at = at as i32;
                let place = if side { Rect::new(cell.x + pad + at * (w + between), by, w, bh) } else { Rect::new(cell.x + pad, by + at * (bh + between), w, bh) };
                k.button(place, label, *kind, *hit, *enabled, None);
            }
        }
        y += cell_h + gap;
    }
    // the controls, the name, and the host's other settings, on one line or more
    y += k.px(2.0);
    let fh = k.field_h();
    let (mut x, left) = (area.x, area.x);
    let right = area.x + inner_w;
    let body = k.ui(9.0);
    let label = words.colon(&words.t("mp_sharing"));
    let label_w = k.width(&label, body) + k.px(8.0);
    let w = k.px(230.0).min(right - x - label_w);
    k.label(x, y + (fh - k.line(body)) / 2, label_w, &label, body, pal.muted);
    let sharing = opening_sharing(mp, words);
    k.dropdown(Rect::new(x + label_w, y, w, fh), &words.t(&format!("mp_sharing_{sharing}")), Hit::HostSharing, mp.role.is_none());
    x += label_w + w + k.px(16.0);
    let label = words.colon(&words.t("mp_name"));
    let label_w = k.width(&label, body) + k.px(8.0);
    let w = k.px(150.0);
    if x + label_w + w > right {
        (x, y) = (left, y + fh + k.px(6.0));
    }
    k.label(x, y + (fh - k.line(body)) / 2, label_w, &label, body, pal.muted);
    k.field(Rect::new(x + label_w, y, w, fh), Field::Name, &mp.name, "", false, false, mp.role.is_none());
    x += label_w + w + k.px(16.0);
    let label = words.t("mp_pane_more");
    let w = k.width(&label, small) + k.px(16.0);
    if x + w > right && x > left {
        (x, y) = (left, y + fh + k.px(2.0));
    }
    k.fold(x, y + (fh - k.line(small)) / 2, w, &label, false, Hit::Choice(0));
    y += fh;
    let (status, tone) = mp.host_status.clone();
    if !status.is_empty() {
        let colour = k.tone(tone);
        y += k.px(6.0) + k.para(area.x, y + k.px(6.0), inner_w, &status, body, colour);
    }
    end(k, mp, Area::Page, room, saved, start, y);
}

// --- the host's settings ----------------------------------------------------------------------------------------------------------

fn host(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect, pick: &Pick) {
    let pal = k.p.pal;
    let (h, _) = head(k, mp, words, area, &words.t("mp_host_title"));
    let open = words.t("mp_open_room");
    let bh = k.button_h(Kind::Gold);
    let bw = k.button_w(&open, Kind::Gold, false);
    let foot = area.bottom() - bh;
    k.button(Rect::new(area.right() - bw, foot, bw, bh), &open, Kind::Gold, Hit::OpenRoom, mp.open_ready() && pick.key.is_some(), None);
    let top = area.y + h + k.px(10.0);
    let room = Rect::new(area.x, top, area.w, foot - k.px(8.0) - top);
    let (saved, start) = begin(k, mp, Area::Page, room);
    let body = k.ui(10.0);
    let (fh, gap) = (k.field_h(), k.px(7.0));
    let free = mp.role.is_none();
    let inner_w = area.w - k.px(8.0);
    let wide = inner_w >= k.px(WIDE);
    let column = if wide { (inner_w - k.px(24.0)) / 2 } else { inner_w };
    // the game, chosen in the list, and the controls
    let mut y = start;
    let keys = ["mp_game", "mp_sharing"];
    let label_w = label_column(k, words, &keys);
    row_label(k, area.x, y, label_w, &words.t("mp_game"));
    let (game, colour) = match (&pick.title, &pick.key) {
        (Some(title), Some(_)) => (title.clone(), pal.text),
        (Some(title), None) => (words.f("mp_pane_not_this", &[("title", title.clone().into())]), pal.muted),
        _ => (words.t("mp_pane_pick"), pal.muted),
    };
    let x = area.x + label_w;
    let style = k.bold(10.0);
    y += k.px(5.0) + k.para(x, y + k.px(5.0), column - label_w, &game, style, colour) + k.px(8.0);
    row_label(k, area.x, y, label_w, &words.t("mp_sharing"));
    let machine = mp.host_choice().map(|game| game.system.clone()).unwrap_or_default();
    let sharing = opening_sharing(mp, words);
    y += k.px(5.0) + sharing_choice(k, words, x, y + k.px(5.0), column - label_w, &sharing, &machine, free, Hit::Sharing);
    // who hosts, and where
    let (left, mut ry) = if wide { (area.x + column + k.px(24.0), start) } else { (area.x, y + gap) };
    let keys = ["mp_name", "mp_address", "mp_port", "mp_public_address"];
    let label_w = label_column(k, words, &keys[..if mp.internet { 4 } else { 3 }]);
    let (x, w) = (left + label_w, column - label_w);
    row_label(k, left, ry, label_w, &words.t("mp_name"));
    let example = hint(mp, words.strings, Field::Name);
    k.field(Rect::new(x, ry, k.px(200.0).min(w), fh), Field::Name, &mp.name, &example, false, false, free);
    ry += fh + gap;
    row_label(k, left, ry, label_w, &words.t("mp_address"));
    let address = mp.addresses.get(mp.address).map(|address| words.address(address)).unwrap_or_default();
    k.dropdown(Rect::new(x, ry, w, fh), &address, Hit::Address, !mp.addresses.is_empty() && free);
    ry += fh + gap;
    row_label(k, left, ry, label_w, &words.t("mp_port"));
    let example = hint(mp, words.strings, Field::Port);
    k.field(Rect::new(x, ry, k.px(100.0), fh), Field::Port, &mp.port, &example, false, true, free);
    ry += fh;
    if mp.internet {
        ry += gap;
        row_label(k, left, ry, label_w, &words.t("mp_public_address"));
        ry += k.px(5.0) + k.para(x, ry + k.px(5.0), w, &words.t("mp_public_auto"), body, pal.text) + k.px(4.0);
        ry += k.fold(x, ry, w, &words.t("mp_public_type"), mp.public_open, Hit::PublicFold);
        if mp.public_open {
            ry += k.px(6.0);
            k.field(Rect::new(x, ry, k.px(200.0).min(w), fh), Field::Public, &mp.typed_public, "203.0.113.7", false, true, free);
            ry += fh;
        }
    }
    end(k, mp, Area::Page, room, saved, start, y.max(ry));
    let (status, tone) = mp.host_status.clone();
    let colour = k.tone(tone);
    let status_w = area.w - bw - k.px(12.0);
    let lines = k.para_h(&status, status_w, body).min(bh + k.px(8.0));
    k.para(area.x, area.bottom() - lines, status_w, &status, body, colour);
}

// --- the PCs nearby, the online games ---------------------------------------------------------------------------------------------

/// A page of rows: what stands over them, and the rows, scrolling together.
fn rows_page(k: &mut Kit, mp: &mut Mp, area: Rect, top: i32, draw: impl FnOnce(&mut Kit, &mut Mp, Rect) -> i32) {
    let room = Rect::new(area.x, top, area.w, area.bottom() - top);
    let (saved, start) = begin(k, mp, Area::Page, room);
    let end_y = draw(k, mp, Rect::new(area.x, start, area.w - k.px(8.0), 0));
    end(k, mp, Area::Page, room, saved, start, end_y);
}

fn nearby(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let search = (words.t("mp_nearby_search"), Kind::RowGold, Hit::NearSearch, !mp.near_searching);
    let (h, _) = head_with(k, mp, words, area, &words.t("mp_nearby_card"), Some(search));
    rows_page(k, mp, area, area.y + h + k.px(8.0), |k, mp, at| {
        let (body, small) = (k.ui(10.0), k.ui(9.0));
        let mut y = at.y;
        y += k.para(at.x, y, at.w, &words.t("mp_nearby_card_note"), small, pal.muted) + k.px(8.0);
        y = near_rows(k, mp, words, at, y);
        let (status, tone) = mp.near_status.clone();
        if !status.is_empty() {
            let colour = k.tone(tone);
            y += k.para(at.x, y, at.w, &status, body, colour) + k.px(8.0);
        }
        // the addresses added by hand
        let fh = k.field_h();
        let label_w = k.label(at.x, y + (fh - k.line(small)) / 2, at.w / 2, &words.t("mp_nearby_friend"), small, pal.muted) + k.px(8.0);
        k.field(Rect::new(at.x + label_w, y, k.px(150.0), fh), Field::Friend, &mp.friend, "100.64.0.7", false, true, true);
        let add = words.t("mp_nearby_add");
        let w = k.button_w(&add, Kind::Soft, false);
        k.button(Rect::new(at.x + label_w + k.px(156.0), y, w, fh), &add, Kind::Soft, Hit::NearAdd, true, None);
        y + fh
    });
}

fn online(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let asking = matches!(mp.flow.state.as_str(), "asking" | "waiting");
    let cancel = asking.then(|| (words.t("mp_online_cancel"), Kind::RowSoft, Hit::OnlineCancel, true));
    let (h, _) = head_with(k, mp, words, area, &words.t("mp_online_card"), cancel);
    rows_page(k, mp, area, area.y + h + k.px(8.0), |k, mp, at| {
        let (body, small) = (k.ui(10.0), k.ui(9.0));
        let fh = k.field_h();
        let mut y = at.y;
        y += k.para(at.x, y, at.w, &words.t("mp_online_note"), small, pal.muted) + k.px(6.0);
        k.check(at.x, y + (fh - k.line(body)) / 2, at.w / 2, &words.t("mp_online_mine"), mp.online_mine, true, Hit::OnlineMine);
        let mine_w = k.px(34.0) + k.width(&words.t("mp_online_mine"), body);
        let console = if mp.online_console.is_empty() { words.t("mp_online_console_all") } else { mp.online_console.clone() };
        k.dropdown(Rect::new(at.x + mine_w, y, k.px(200.0).min(at.w - mine_w), fh), &console, Hit::OnlineConsole, true);
        y += fh + k.px(8.0);
        y = online_rows(k, mp, words, at, y);
        let count = crate::mp_draw::online_rooms(mp, words).len();
        let (status, tone) = words.online_status(&mp.online, &mp.flow, count, mp.online_mine);
        let colour = k.tone(tone);
        y += k.para(at.x, y, at.w, &status, body, colour);
        if mp.online.stopped {
            let again = words.t("mp_online_try");
            let w = k.button_w(&again, Kind::Soft, false);
            k.button(Rect::new(at.x, y + k.px(6.0), w, k.button_h(Kind::Soft)), &again, Kind::Soft, Hit::OnlineTry, true, None);
            y += k.px(6.0) + k.button_h(Kind::Soft);
        }
        y
    });
}

// --- the room -----------------------------------------------------------------------------------------------------------------------

fn lobby(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect, pick: &Pick) {
    let Some(room) = mp.room.clone() else { return };
    let pal = k.p.pal;
    let h = head_h(k);
    let mut right = cross(k, area);
    let leave = words.t("mp_leave");
    let bh = k.button_h(Kind::RowSoft);
    let w = k.button_w(&leave, Kind::RowSoft, false);
    right -= w;
    k.button(Rect::new(right, area.y + (h - bh) / 2, w, bh), &leave, Kind::RowSoft, Hit::Leave, true, None);
    right -= k.px(12.0);
    let title = if mp.host() { words.t("mp_your_room") } else {
        let name = room.players.iter().find(|p| p.seat == 0).map_or(String::new(), |p| p.name.clone());
        words.f("mp_room_joined", &[("host", name.into())])
    };
    let (style, small, bold) = (k.bold(12.5), k.ui(9.0), k.bold(9.0));
    let mut x = area.x;
    x += k.label(x, area.y + (h - k.line(style)) / 2, (right - x) / 2, &title, style, pal.text) + k.px(12.0);
    // the room's game, where it is, and what the room says: the late joins' count, then its notice
    let game = room.game.as_ref().map_or_else(|| words.t("mp_no_game"), |game| game.title.clone());
    let mode = words.t(if mp.room_internet { "mp_mode_internet" } else { "mp_mode_local" });
    let late = late_count(words, &room);
    let parts: Vec<String> = [game, mode, late].into_iter().filter(|part| !part.is_empty()).collect();
    let notice = banner(mp, words, &room);
    let middle = area.y + (h - k.line(small)) / 2;
    let share = if notice.is_some() { (right - x) / 2 } else { right - x };
    x += k.label(x, middle, share, &parts.join(" · "), small, pal.muted) + k.px(12.0);
    let mut top = area.y + h + k.px(8.0);
    if let Some(text) = notice {
        let pad = k.px(8.0);
        let wide = k.width(&text, bold) + 2 * pad;
        if wide <= right - x {
            let rect = Rect::new(x, area.y + k.px(3.0), wide, h - k.px(6.0));
            k.card(rect, pal.selected, 6.0);
            k.label(x + pad, rect.y + (rect.h - k.line(bold)) / 2, wide, &text, bold, pal.text);
        } else {
            let lines = k.para_h(&text, area.w - 2 * pad, bold);
            let rect = Rect::new(area.x, top, area.w, lines + k.px(6.0));
            k.card(rect, pal.selected, 6.0);
            k.para(rect.x + pad, rect.y + k.px(3.0), rect.w - 2 * pad, &text, bold, pal.text);
            top = rect.bottom() + k.px(8.0);
        }
    }
    let body = Rect::new(area.x, top, area.w, area.bottom() - top);
    let gap = k.px(16.0);
    if body.w < k.px(WIDE) || body.h < k.px(90.0) {
        // too narrow for three columns: one below the other, the chat last, at a height of its own
        let (saved, start) = begin(k, mp, Area::LobbyLeft, body);
        let w = body.w - k.px(10.0);
        let mut y = start;
        y += launch(k, mp, words, Rect::new(body.x, y, w, 0)) + k.px(10.0);
        y += settings(k, mp, words, &room, Rect::new(body.x, y, w, 0), pick) + k.px(12.0);
        y += people(k, mp, words, &room, Rect::new(body.x, y, w, 0)) + k.px(12.0);
        let chat_h = k.px(150.0);
        chat(k, mp, words, Rect::new(body.x, y, w, chat_h));
        y += chat_h;
        end(k, mp, Area::LobbyLeft, body, saved, start, y);
        return;
    }
    // the invitation, the controls and Launch at the left; the players in the middle; the chat at the right
    let left_w = ((body.w - 2 * gap) * 28 / 100).max(k.px(190.0));
    let chat_w = ((body.w - 2 * gap) * 34 / 100).max(k.px(190.0));
    let left = Rect::new(body.x, body.y, left_w, body.h);
    let chat_rect = Rect::new(body.right() - chat_w, body.y, chat_w, body.h);
    let middle = Rect::new(left.right() + gap, body.y, chat_rect.x - 2 * gap - left.right(), body.h);
    let launch_h = measured(k, |k| launch(k, mp, words, Rect::new(left.x, 0, left.w, 0)));
    launch(k, mp, words, Rect::new(left.x, left.bottom() - launch_h, left.w, launch_h));
    let room_rect = Rect::new(left.x, left.y, left.w, left.h - launch_h - k.px(8.0));
    let (saved, start) = begin(k, mp, Area::LobbyLeft, room_rect);
    let used = settings(k, mp, words, &room, Rect::new(left.x, start, left.w - k.px(8.0), 0), pick);
    end(k, mp, Area::LobbyLeft, room_rect, saved, start, start + used);
    let (saved, start) = begin(k, mp, Area::LobbyRight, middle);
    let used = people(k, mp, words, &room, Rect::new(middle.x, start, middle.w - k.px(8.0), 0));
    end(k, mp, Area::LobbyRight, middle, saved, start, start + used);
    chat(k, mp, words, chat_rect);
}

/// What `draw` would take, nothing shown.
fn measured(k: &mut Kit, draw: impl FnOnce(&mut Kit) -> i32) -> i32 {
    let saved = k.p.c.clip;
    let (hits, fields) = (k.hits.len(), k.fields.len());
    k.p.c.clip = Rect::new(0, 0, 0, 0);
    let height = draw(k);
    k.hits.truncate(hits);
    k.fields.truncate(fields);
    k.p.c.clip = saved;
    height
}

/// Launch (a guest's « I'm ready »), and under it why it waits; its height.
fn launch(k: &mut Kit, mp: &Mp, words: &Words, rect: Rect) -> i32 {
    let pal = k.p.pal;
    let state = round_state(mp, words);
    let low = mp.frame.h < k.px(LOW + 60.0);
    let h = k.px(if low { 30.0 } else { 40.0 });
    let face = Rect::new(rect.x, rect.y, rect.w, h);
    let hover = state.look.pressable() && k.hovered(Hit::Round);
    let held = hover && k.pressed == Some(Hit::Round);
    let (fill, ink) = match state.look {
        Look::Gold => (if hover { pal.gold_hover } else { pal.gold }, pal.gold_text),
        Look::Green => (if hover { crate::theme::mix(pal.green, 0xffffff, 0.12) } else { pal.green }, 0x141414),
        Look::Grey => (pal.button, pal.disabled),
        Look::Refused => (pal.button, pal.error),
    };
    k.p.c.round_rect(face, k.px(6.0), if held { crate::theme::mix(fill, 0x000000, 0.12) } else { fill });
    let word = if mp.host() && state.look == Look::Gold { words.t("mp_pane_launch") } else { state.word.clone() };
    let style = k.bold(12.0);
    let w = k.width(&word, style).min(rect.w - k.px(16.0));
    k.label(rect.x + (rect.w - w) / 2, rect.y + (h - k.line(style)) / 2, w + 1, &word, style, ink);
    if state.look.pressable() {
        k.hit(face, Hit::Round);
    }
    if low {
        return h;
    }
    let small = k.ui(8.5);
    let note = k.px(4.0);
    h + note + k.para(rect.x, rect.y + h + note, rect.w, &state.caption, small, pal.muted).max(k.line(small))
}

/// The left column over Launch: the invitation (a guest's room), then the game's controls and its switch; their height.
fn settings(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect, pick: &Pick) -> i32 {
    let mut y = rect.y;
    if mp.host() {
        y += invite_card(k, mp, words, room, Rect::new(rect.x, y, rect.w, 0)) + k.px(10.0);
    }
    if mp.host() && room.phase == "lobby" {
        // another row selected changes nothing by itself: this button does
        let other = pick.key.clone().filter(|key| mp.lobby_key.as_ref() != Some(key)).and(pick.title.clone());
        if let Some(title) = other {
            let label = words.f("mp_pane_switch", &[("title", title.into())]);
            let bh = k.button_h(Kind::Soft);
            k.button(Rect::new(rect.x, y, rect.w, bh), &label, Kind::Ghost, Hit::LobbySwitch, true, None);
            y += bh + k.px(10.0);
        }
    }
    y += room_game(k, mp, words, room, Rect::new(rect.x, y, rect.w, 0));
    if !mp.host() {
        y += k.px(8.0) + invite_card(k, mp, words, room, Rect::new(rect.x, y + k.px(8.0), rect.w, 0));
    }
    y - rect.y
}

/// The middle column: the players, what the host or a guest may choose beside them, the link; its height.
fn people(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect) -> i32 {
    let pal = k.p.pal;
    let small = k.ui(9.0);
    let mut y = rect.y;
    y += players_card(k, mp, words, room, Rect::new(rect.x, y, rect.w, 0)) + k.px(8.0);
    if let Some((_, value)) = mp.forced.clone() {
        let note = words.f("mp_forced_note", &[("value", crate::mp::option_value(words.strings, &value).into())]);
        y += k.para(rect.x, y, rect.w, &note, small, pal.muted) + k.px(4.0);
        let fix = words.f("mp_reconvert_as", &[("value", words.t("mp_value_auto").into())]);
        y += wide_button(k, rect.x, y, rect.w, &fix, Hit::ForcedFix) + k.px(6.0);
    }
    if keep_open_offered(mp) {
        y += k.check(rect.x, y, rect.w, &words.t("mp_keep_open"), mp.keep_open, true, Hit::KeepOpen) + k.px(4.0);
    }
    let mine: Option<Player> = if mp.host() { None } else { mp.mine().cloned() };
    if let Some(mine) = &mine {
        if let Some(value) = fix_choice(mp, words, mine) {
            let shown = if value == "auto" { words.t("mp_value_auto") } else { crate::mp::option_value(words.strings, &crate::json::Json::Str(value)) };
            y += wide_button(k, rect.x, y, rect.w, &words.f("mp_reconvert_as", &[("value", shown.into())]), Hit::Fix) + k.px(6.0);
        } else {
            y += k.check(rect.x, y, rect.w, &words.t("mp_auto_ready"), mp.auto_ready, true, Hit::AutoReady) + k.px(4.0);
        }
        // during a match this PC does not play: ask to play, or to watch
        if room.phase != "lobby" && room.late.offered && matches!(mine.role.as_str(), "waiting" | "watching") {
            for (want, hit) in [("play", Hit::AskPlay), ("watch", Hit::AskWatch)] {
                if want == "watch" && mine.role != "waiting" {
                    continue;
                }
                let label = words.t(&format!("mp_ask_{want}"));
                let label = if mine.asked == want { format!("{label} ·") } else { label };
                y += wide_button(k, rect.x, y, rect.w, &label, hit) + k.px(4.0);
            }
        }
    }
    y += link_line(k, mp, words, rect.x, y, rect.w);
    if mp.host() && room.internet {
        y += k.px(10.0) + publish_card(k, mp, words, Rect::new(rect.x, y + k.px(10.0), rect.w, 0));
    }
    y - rect.y
}

fn wide_button(k: &mut Kit, x: i32, y: i32, w: i32, label: &str, hit: Hit) -> i32 {
    let bh = k.button_h(Kind::RowSoft);
    let bw = k.button_w(label, Kind::RowSoft, false).min(w);
    k.button(Rect::new(x, y, bw, bh), label, Kind::RowSoft, hit, true, None);
    bh
}

/// The room's controls as a list (the pop-up's are three choices with their notes), and the note of the one chosen; its height.
pub fn sharing_list(k: &mut Kit, words: &Words, x: i32, y: i32, w: i32, chosen: &str, usable: bool) -> i32 {
    let pal = k.p.pal;
    let fh = k.field_h();
    let chosen = if SHARINGS.contains(&chosen) { chosen } else { "per_player" };
    k.dropdown(Rect::new(x, y, w, fh), &words.t(&format!("mp_sharing_{chosen}")), Hit::LobbySharingList, usable);
    if chosen == "per_player" {
        return fh;
    }
    let small = k.ui(8.0);
    fh + k.px(3.0) + k.para(x, y + fh + k.px(3.0), w, &words.t(&format!("mp_sharing_{chosen}_help")), small, pal.muted)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_list_keeps_its_first_games_and_the_pane_its_place_at_every_scale() {
        for scale in [1.0, 1.25, 1.5, 2.0] {
            let s = Scale(scale);
            for height in [300, 420, 700, 1400] {
                let area = Rect::new(12, 100, s.px(700.0), s.px(height as f32));
                for wanted in [0.0, 60.0, 250.0, 5000.0] {
                    let (list, handle, pane, most) = place(Pane { open: true, height: wanted }, s, area);
                    assert!(list >= s.px(LIST) - 1, "{scale} {height} {wanted}: the list has {list}");
                    assert!(pane.h >= s.px(LEAST).min(most) && pane.h <= most && pane.bottom() == area.bottom());
                    assert!(handle.y == area.y + list && handle.bottom() == pane.y && pane.w == area.w);
                }
                let (list, handle, pane, _) = place(Pane::default(), s, area);
                assert!(pane.is_empty() && handle.bottom() == area.bottom() && list == area.h - handle.h, "folded: its handle alone, at the list's foot");
            }
        }
    }

    #[test]
    fn the_handle_folds_the_pane_at_the_edge_and_opens_it_again() {
        let mut pane = Pane::default();
        assert!(!pane.open, "folded at first");
        pane.pull(260.4, 500.0);
        assert_eq!(pane, Pane { open: true, height: 260.0 });
        pane.pull(100.0, 500.0);
        assert_eq!(pane, Pane { open: true, height: LEAST });
        pane.pull(900.0, 500.0);
        assert_eq!(pane.height, 500.0);
        pane.pull(20.0, 500.0);
        assert_eq!(pane, Pane { open: false, height: 500.0 }, "folded, it keeps the height it opens at");
    }
}
