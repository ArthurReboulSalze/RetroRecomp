//! The Multiplayer window's room (multiplayer_lobby.py, Arthur's proposal A): the title row with the room's notice, the game
//! and its controls, the big round button (the host's Launch, a guest's Ready) with the link line, the players, the chat;
//! on the right the invitation (or the guest's room), the online list's « Publish » card and Leave; and the « Address and
//! code » dialog over it. Every column scrolls rather than cutting anything off; the chat keeps its room.

use crate::gfx::Rect;
use crate::i18n::Arg;
use crate::mp::{shared_only, Area, Field, Hit, Mp, Player, Room, Tone, Words, BACKS, BLOCKING, FIREWALL_CAUSES, GUN_MODES, LIST_WATCHING, SEAT_COLOURS, installer_opens};
use crate::mp_draw::{begin, colours, end, head, sharing_choice, Glyph, Kind, Kit};
use crate::text::Style;
use crate::theme::Rgb;

/// The round button's states (rounded_ui.RoundButton): its look, picture, word and the caption under it.
#[derive(Clone, Debug, PartialEq)]
pub struct Round {
    pub look: Look,
    pub icon: Glyph,
    pub word: String,
    pub caption: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Look {
    Gold,
    Green,
    Grey,
    Refused,
}

impl Look {
    pub fn pressable(self) -> bool {
        matches!(self, Look::Gold | Look::Green)
    }
}

/// The video standard a « Reconvert » gives this PC's game, as the host's runs (None: no such fix); only the standard has a
/// one-click fix.
pub fn fix_choice(mp: &Mp, words: &Words, player: &Player) -> Option<String> {
    if mp.room.as_ref().is_some_and(|room| room.reconverting) || !mp.room.as_ref().is_some_and(|room| room.own_entry) {
        return None;
    }
    let differ = player.differs.iter().find(|d| d.name == "standard")?;
    let machine = mp.room.as_ref()?.game.as_ref()?.machine.clone();
    let modes = &words.systems.get(&machine)?.video_modes;
    match &differ.there {
        crate::json::Json::Null => Some("auto".into()),
        crate::json::Json::Str(value) if modes.contains(value) => Some(value.clone()),
        _ => None,
    }
}

/// « Convert it again »: this guest's copy is another version, and a conversion here makes it the host's.
pub fn mend_offered(mp: &Mp, words: &Words) -> bool {
    !mp.host() && mp.room.as_ref().is_some_and(|room| room.mend == "me" && !room.reconverting)
        && mp.mine().is_some_and(|mine| fix_choice(mp, words, mine).is_none())
}

/// What the picked game does in this PC's conversion line.
fn converting(mp: &Mp, room: &Room, words: &Words) -> String {
    if room.converting == "waiting" {
        return words.t("mp_converting_wait");
    }
    let text = words.t("mp_reconverting");
    if mp.line_time.is_empty() { text } else { format!("{text} {}", mp.line_time) }
}

/// What the round button says now.
pub fn round_state(mp: &Mp, words: &Words) -> Round {
    let round = |look, icon, word: &str, caption: String| Round { look, icon, word: words.t(word), caption };
    let Some(room) = &mp.room else { return round(Look::Grey, Glyph::Wait, "mp_launch", String::new()) };
    let phase = room.phase.as_str();
    if mp.host() {
        // the launch takes the guests who have the game, in seat order, up to the game's seats: those must be ready
        let mut having: Vec<&Player> = room.players.iter().filter(|p| p.seat != 0 && p.check == "same").collect();
        having.sort_by_key(|p| p.seat);
        having.truncate((room.seats_max - 1).max(1) as usize);
        let game = room.game.is_some();
        let ready = game && !having.is_empty() && having.iter().all(|p| p.ready) && phase == "lobby";
        let alone = game && having.is_empty() && phase == "lobby" && keep_open_offered(mp) && mp.keep_open;
        if matches!(phase, "launching" | "playing") {
            return round(Look::Grey, Glyph::Play, "mp_state_playing", words.t("mp_match_running"));
        }
        if room.starting {
            return round(Look::Grey, Glyph::Wait, "mp_launch", words.t("mp_launch_starting"));
        }
        if room.converting == "running" {
            return round(Look::Grey, Glyph::Wait, "mp_launch", converting(mp, room, words));
        }
        if alone {
            return round(Look::Gold, Glyph::Play, "mp_launch", words.t("mp_go_alone_note"));
        }
        if ready {
            return round(Look::Gold, Glyph::Play, "mp_launch", words.t("mp_go_note"));
        }
        let waiting: Vec<String> = having.iter().filter(|p| !p.ready).map(|p| p.name.clone()).collect();
        let caption = if !game { words.t("mp_launch_wait_game") } else if having.is_empty() { words.t("mp_launch_wait_guest") }
                      else if !waiting.is_empty() { words.f("mp_wait_for", &[("names", waiting.join(", ").into())]) }
                      else { words.t("mp_launch_wait_ready") };
        return round(Look::Grey, Glyph::Wait, "mp_launch", caption);
    }
    let mine = mp.mine().cloned().unwrap_or_default();
    if phase == "lobby" && mine.role == "watching" {
        return round(Look::Grey, Glyph::Wait, "mp_ready_go", words.t("mp_watch_only_note"));
    }
    if matches!(phase, "launching" | "playing") {
        return round(Look::Grey, Glyph::Play, "mp_state_playing", words.t("mp_match_running"));
    }
    if BLOCKING.contains(&mine.check.as_str()) {
        if room.reconverting {
            return round(Look::Grey, Glyph::Wait, "mp_ready_go", converting(mp, room, words));
        }
        let caption = match room.mend.as_str() {
            "host" | "update" => words.t(&format!("mp_mend_{}", room.mend)),
            _ if !mine.differs.is_empty() => words.differences(&mine.differs, None),
            "me" => words.t("mp_mend_me"),
            _ => words.t("mp_ready_blocked"),
        };
        return round(Look::Refused, Glyph::Stop, "mp_blocked", caption);
    }
    if !(phase == "lobby" && mine.check == "same") {
        return round(Look::Grey, Glyph::Wait, "mp_ready_go", words.check(&mine, None));
    }
    if mp.ready {
        round(Look::Green, Glyph::Tick, "mp_ready_on", words.t("mp_ready_cancel_note"))
    } else {
        round(Look::Gold, Glyph::Tick, "mp_ready_go", words.t("mp_ready_note"))
    }
}

/// The host may keep seats open for a member who arrives during the match: a proven machine, never a link cable.
pub fn keep_open_offered(mp: &Mp) -> bool {
    mp.host() && mp.room.as_ref().is_some_and(|room| room.phase == "lobby" && room.late.offered)
}

/// The title row's notice: the match in progress, a refused setting, how the last match ended.
pub fn banner(mp: &Mp, words: &Words, room: &Room) -> Option<String> {
    let role = if room.phase != "lobby" { mp.mine().map_or("none", |p| p.role.as_str()) } else { "none" };
    match role {
        "waiting" => return Some(words.t("mp_late_wait_host")),
        "joining" => return Some(words.t("mp_late_joining_you")),
        "watching" if !mp.host() => return Some(words.t("mp_late_watching_you")),
        _ => {}
    }
    if matches!(room.phase.as_str(), "launching" | "playing") {
        return Some(words.t("mp_match_running"));
    }
    if let Some(key) = &room.refused {
        return Some(words.refusal(key));
    }
    room.back.as_ref().map(|(_, reason)| {
        if BACKS.contains(&reason.as_str()) { words.t(&format!("mp_back_{reason}")) } else { words.t("mp_back_error") }
    })
}

/// « 1 seat open · 2 watching », beside the title during a match.
pub fn late_count(words: &Words, room: &Room) -> String {
    let mut parts = Vec::new();
    if room.phase == "playing" && !room.late.offered {
        if room.players.iter().any(|p| p.role == "waiting") {
            parts.push(words.t("mp_late_next_start"));
        }
    } else if room.phase == "playing" {
        let vacant = room.late.vacant;
        if vacant == 1 {
            parts.push(words.t("mp_late_open_one"));
        } else if vacant > 1 {
            parts.push(words.f("mp_late_open", &[("n", Arg::N(vacant as f64))]));
        }
        let watchers = room.late.watchers;
        if watchers >= room.late.most_watchers.max(1) {
            parts.push(words.t("mp_late_full"));
        } else if watchers == 1 {
            parts.push(words.t("mp_late_watchers_one"));
        } else if watchers > 1 {
            parts.push(words.f("mp_late_watchers", &[("n", Arg::N(watchers as f64))]));
        }
    }
    parts.join(" · ")
}

/// Under this width the room's two columns stand one over the other.
const UPRIGHT: f32 = 620.0;

pub fn lobby(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let Some(room) = mp.room.clone() else { return };
    let pal = k.p.pal;
    let host = mp.host();
    let title = if host { words.t("mp_your_room") } else {
        let name = room.players.iter().find(|p| p.seat == 0).map_or(String::new(), |p| p.name.clone());
        words.f("mp_room_joined", &[("host", name.into())])
    };
    let (head_h, chip_x) = head(k, mp, words, Rect::new(area.x, area.y, area.w, area.h), "", true);
    // the title, then what the room says: the late joins' count, a forced standard, the notice
    let title_style = k.bold(16.0);
    let title_w = k.label(area.x, area.y, (chip_x - area.x) / 3, &title, title_style, pal.text);
    let mut x = area.x + title_w + k.px(12.0);
    let body = k.ui(10.0);
    let small = k.ui(9.0);
    let late = late_count(words, &room);
    if !late.is_empty() {
        x += k.label(x, area.y + (head_h - k.line(body)) / 2 + k.px(2.0), chip_x - x, &late, body, pal.muted) + k.px(12.0);
    }
    if let Some((_, value)) = mp.forced.clone() {
        let note = words.f("mp_forced_note", &[("value", crate::mp::option_value(words.strings, &value).into())]);
        x += k.label(x, area.y + (head_h - k.line(small)) / 2, (chip_x - x) / 2, &note, small, pal.muted) + k.px(8.0);
        let fix = words.f("mp_reconvert_as", &[("value", words.t("mp_value_auto").into())]);
        let w = k.button_w(&fix, Kind::Ghost, false);
        let bh = k.button_h(Kind::RowSoft);
        k.button(Rect::new(x, area.y + (head_h - bh) / 2, w, bh), &fix, Kind::Ghost, Hit::ForcedFix, true, None);
        x += w + k.px(12.0);
    }
    let mut top = area.y + head_h;
    if let Some(text) = banner(mp, words, &room) {
        let room_w = chip_x - x - k.px(12.0);
        let bold = k.bold(10.0);
        let pad = k.px(12.0);
        let (rect, wrap_w) = if room_w > k.px(160.0) {
            let lines = k.para_h(&text, room_w - 2 * pad, bold);
            let h = (lines + k.px(10.0)).max(head_h.min(k.px(30.0)));
            (Rect::new(x, area.y + (head_h - h).min(0) / 2, room_w, h), room_w - 2 * pad)
        } else {
            let lines = k.para_h(&text, area.w - 2 * pad, bold);
            let rect = Rect::new(area.x, area.y + head_h + k.px(8.0), area.w, lines + k.px(10.0));
            top = rect.bottom();
            (rect, area.w - 2 * pad)
        };
        k.card(rect, pal.selected, 12.0);
        k.para(rect.x + pad, rect.y + k.px(5.0), wrap_w, &text, bold, pal.text);
        top = top.max(rect.bottom());
    }
    let columns = Rect::new(area.x, top + k.px(12.0), area.w, area.bottom() - top - k.px(12.0));
    if columns.w < k.px(UPRIGHT) {
        // an upright window: the invitation under the game, the players and the chat
        let low = (columns.h * 2 / 5).min(k.px(380.0));
        left_column(k, mp, words, &room, Rect::new(columns.x, columns.y, columns.w, columns.h - low - k.px(14.0)));
        return right_column(k, mp, words, &room, Rect::new(columns.x, columns.bottom() - low, columns.w, low));
    }
    let right_w = k.px(300.0).min(columns.w / 3);
    let right = Rect::new(columns.right() - right_w, columns.y, right_w, columns.h);
    let left = Rect::new(columns.x, columns.y, columns.w - right_w - k.px(14.0), columns.h);
    right_column(k, mp, words, &room, right);
    left_column(k, mp, words, &room, left);
}

// --- the left column: the game and the button, the players, the chat -------------------------------------------------------

fn left_column(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, left: Rect) {
    // the chat keeps at least its room: the game and the players scroll above it
    let chat_least = k.px(190.0);
    let natural = {
        let saved = k.p.c.clip;
        k.p.c.clip = Rect::new(0, 0, 0, 0);
        let (hits, fields) = (k.hits.len(), k.fields.len());
        let h = upper(k, mp, words, room, Rect::new(left.x, 0, left.w, 10_000), 0);
        k.hits.truncate(hits);
        k.fields.truncate(fields);
        k.p.c.clip = saved;
        h
    };
    let upper_h = natural.min((left.h - chat_least - k.px(10.0)).max(k.px(120.0)));
    let room_rect = Rect::new(left.x, left.y, left.w, upper_h);
    let (saved, top) = begin(k, mp, Area::LobbyLeft, room_rect);
    let used = upper(k, mp, words, room, Rect::new(left.x, top, left.w - k.px(8.0), natural), top);
    end(k, mp, Area::LobbyLeft, room_rect, saved, top, top + used);
    chat(k, mp, words, Rect::new(left.x, left.y + upper_h + k.px(10.0), left.w, left.h - upper_h - k.px(10.0)));
}

/// The game and the action cards side by side, the players under them; their height.
fn upper(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, area: Rect, top: i32) -> i32 {
    let action_w = k.px(212.0);
    let game_w = area.w - action_w - k.px(10.0);
    let game_h = game_card(k, mp, words, room, Rect::new(area.x, top, game_w, 0), false);
    let action_h = action_card(k, mp, words, room, Rect::new(area.x + game_w + k.px(10.0), top, action_w, 0), false);
    let h = game_h.max(action_h);
    game_card(k, mp, words, room, Rect::new(area.x, top, game_w, h), true);
    action_card(k, mp, words, room, Rect::new(area.x + game_w + k.px(10.0), top, action_w, h), true);
    let players_top = top + h + k.px(10.0);
    let players_h = players_card(k, mp, words, room, Rect::new(area.x, players_top, area.w, 0));
    players_top + players_h - top
}

/// The room's game and its controls in the pane: no card, the game is in the title row; their height.
pub fn room_game(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect) -> i32 {
    game_card(k, mp, words, room, rect, true)
}

/// Draw (or only measure, with `draw` false: nothing shows) the game card in `rect`; its height.
fn game_card(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect, draw: bool) -> i32 {
    let saved = k.p.c.clip;
    let hits = (k.hits.len(), k.fields.len());
    if !draw {
        k.p.c.clip = Rect::new(0, 0, 0, 0);
    }
    let pal = k.p.pal;
    let c = colours(k.p);
    let pad = card_pad(k);
    if draw && !k.pane {
        k.card(rect, c.card, 16.0);
    }
    let x = rect.x + pad;
    let w = rect.w - 2 * pad;
    let mut y = rect.y + pad;
    let host = mp.host();
    if !(k.pane && host && room.phase != "lobby") {
        y += k.heading(x, y, w, &words.t(if k.pane && host { "mp_sharing" } else { "mp_game" }), None) + k.px(6.0);
    }
    let lobby = room.phase == "lobby";
    let game = room.game.clone();
    let machine = game.as_ref().map_or(String::new(), |g| g.machine.clone());
    let body = k.ui(10.0);
    let small = k.ui(9.0);
    let fh = k.field_h();
    if host && k.pane {
        if lobby {
            let chosen = if room.sharing == "per_player" && shared_only(words.systems, &machine) { "everyone" } else { &room.sharing };
            let gun = game.as_ref().is_some_and(|g| g.gun_mode != "none");
            y += crate::mp_pane::sharing_list(k, words, x, y, w, chosen, !gun);
        }
    } else if host {
        // the console, then one of its games, one above the other: the cell is narrow
        let console = if mp.lobby_console.is_empty() { String::new() } else { words.console(&mp.lobby_console) };
        k.dropdown(Rect::new(x, y, w.min(k.px(240.0)), fh), &console, Hit::LobbyConsole, lobby);
        y += fh + k.px(4.0);
        let shown = match &game {
            Some(g) if words.console(&g.machine) == console || mp.lobby_console == g.machine => g.title.clone(),
            _ => words.t("mp_pick_game"),
        };
        k.dropdown(Rect::new(x, y, w, fh), &shown, Hit::LobbyGame, lobby);
        y += fh;
        if lobby {
            y += k.px(8.0);
            y += k.para(x, y, w, &words.t("mp_sharing"), body, pal.muted) + k.px(2.0);
            let chosen = if crate::mp::SHARINGS.contains(&room.sharing.as_str()) { room.sharing.clone() } else { "per_player".into() };
            let console = if mp.lobby_console.is_empty() { machine.clone() } else { mp.lobby_console.clone() };
            let gun = game.as_ref().is_some_and(|g| g.gun_mode != "none");
            y += sharing_choice(k, words, x, y, w, &chosen, &console, !gun, Hit::LobbySharing);
        }
    } else {
        let title = game.as_ref().map_or_else(|| words.t("mp_no_game"), |g| g.title.clone());
        let bold = k.bold(13.0);
        y += k.para(x, y, w, &title, bold, pal.text);
        if !machine.is_empty() && room.seats_max > 0 {
            y += k.px(3.0);
            y += k.para(x, y, w, &words.f("mp_machine_seats", &[("machine", words.console(&machine).into()),
                                                                  ("seats", Arg::N(room.seats_max as f64))]), small, pal.muted);
        }
        let mut shown = if room.sharing == "link" { "per_player".to_string() } else { room.sharing.clone() };
        if shown == "per_player" && shared_only(words.systems, &machine) {
            shown = "everyone".into();
        }
        if crate::mp::SHARINGS.contains(&shown.as_str()) {
            let mut text = words.colon(&words.t("mp_sharing")) + &words.t(&format!("mp_sharing_{shown}"));
            if shown == "per_player" && crate::mp::handheld(words.systems, &machine).1 {
                text = format!("{text} · {}", words.t("mp_sharing_link"));
            }
            y += k.px(6.0) + k.para(x, y + k.px(6.0), w, &text, small, pal.muted);
        }
    }
    // a light-gun game: who aims, and the host's choice of mode
    if let Some(g) = game.as_ref().filter(|g| GUN_MODES.contains(&g.gun_mode.as_str())) {
        y += k.px(8.0);
        let name = |seat: i64| room.players.iter().find(|p| p.seat == seat).map(|p| p.name.clone()).filter(|n| !n.is_empty())
            .unwrap_or_else(|| format!("P{}", seat + 1));
        let text = match g.gun_mode.as_str() {
            "turns" => words.f("mp_gun_turns", &[("name", name(0).into())]),
            "gun_and_pad" => words.f("mp_gun_and_pad", &[("gun", name(0).into()), ("pad", name(1).into())]),
            _ => words.t("mp_gun_two"),
        };
        let bold = k.bold(10.0);
        y += k.para(x, y, w, &text, bold, pal.gold_hover);
        if host && lobby {
            let offered: Vec<&str> = if g.gun_choices.is_empty() { vec![g.gun_mode.as_str()] }
                                     else { g.gun_choices.iter().map(String::as_str).filter(|m| GUN_MODES.contains(m)).collect() };
            y += k.px(4.0);
            let mut gx = x;
            let mut row_h = 0;
            for (index, mode) in GUN_MODES.iter().enumerate() {
                if !offered.contains(mode) {
                    continue;
                }
                let label = words.t(&format!("mp_gun_mode_{mode}"));
                let need = k.px(22.0) + k.width(&label, body) + k.px(10.0);
                if gx > x && gx + need > x + w {
                    gx = x;
                    y += row_h + k.px(2.0);
                }
                row_h = k.radio(gx, y, need, &label, g.gun_mode == *mode, true, Hit::Gun(index));
                gx += need;
            }
            y += row_h;
            if g.gun_note.starts_with("mp_gun_note_") && words.strings.has(&g.gun_note) {
                y += k.px(2.0) + k.para(x, y + k.px(2.0), w, &words.t(&g.gun_note), small, pal.muted);
            }
        } else if g.gun_note == "mp_gun_note_third" {
            y += k.px(2.0) + k.para(x, y + k.px(2.0), w, &words.t("mp_gun_note_third"), small, pal.muted);
        }
    }
    // during a match with shared controls: who holds them, the host's « Give to » and its switch
    y += turns(k, mp, words, x, y, w);
    y += pad;
    if !draw {
        k.p.c.clip = saved;
        k.hits.truncate(hits.0);
        k.fields.truncate(hits.1);
    }
    y - rect.y
}

/// The room inside a card: none in the pane, whose columns have no background.
fn card_pad(k: &Kit) -> i32 {
    if k.pane { 0 } else { k.px(14.0) }
}

fn turns(k: &mut Kit, mp: &Mp, words: &Words, x: i32, y: i32, w: i32) -> i32 {
    let pal = k.p.pal;
    let Some(turn) = mp.turn.clone().filter(|turn| matches!(turn.sharing.as_str(), "everyone" | "turns" | "1" | "2")) else { return 0 };
    let sharing = match turn.sharing.as_str() { "1" => "everyone", "2" => "turns", other => other }.to_string();
    let mut cy = y + k.px(8.0);
    let mine = mp.my_seat();
    let text = match turn.holder {
        Some(holder) if sharing == "turns" && (holder as usize) < turn.names.len() => {
            if Some(holder) == mine { words.t("mp_turn_you") } else { words.f("mp_turn_holder", &[("name", turn.names[holder as usize].clone().into())]) }
        }
        _ => words.t("mp_sharing_everyone"),
    };
    let bold = k.bold(10.0);
    cy += k.para(x, cy, w, &text, bold, pal.gold_hover);
    if mp.host() {
        cy += k.px(4.0);
        let small = k.ui(9.0);
        let bh = k.button_h(Kind::RowSoft);
        let mut bx = x;
        if sharing == "turns" {
            bx += k.label(bx, cy + (bh - k.line(small)) / 2, w / 3, &words.t("mp_turn_give"), small, pal.muted) + k.px(6.0);
            for (seat, name) in turn.names.iter().enumerate() {
                if Some(seat as i64) == turn.holder {
                    continue;
                }
                let label = format!("P{} {name}", seat + 1);
                let bw = k.button_w(&label, Kind::RowSoft, false);
                if bx + bw > x + w {
                    bx = x;
                    cy += bh + k.px(4.0);
                }
                k.button(Rect::new(bx, cy, bw, bh), &label, Kind::RowSoft, Hit::Give(seat as i64), true, None);
                bx += bw + k.px(4.0);
            }
        }
        let switch = words.t(if sharing == "turns" { "mp_turn_to_everyone" } else { "mp_turn_to_turns" });
        let sw = k.button_w(&switch, Kind::RowSoft, false);
        if bx + sw > x + w && bx > x {
            cy += bh + k.px(4.0);
        }
        k.button(Rect::new(x + w - sw, cy, sw, bh), &switch, Kind::RowSoft, Hit::ShareSwitch, true, None);
        cy += bh;
    }
    cy - y
}

/// The action card: the round button, what stands under it, the link line at its foot; its height.
fn action_card(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect, draw: bool) -> i32 {
    let saved = k.p.c.clip;
    let hits = (k.hits.len(), k.fields.len());
    if !draw {
        k.p.c.clip = Rect::new(0, 0, 0, 0);
    }
    let pal = k.p.pal;
    let c = colours(k.p);
    let pad = k.px(10.0);
    if draw {
        k.card(rect, c.card, 16.0);
    }
    let x = rect.x + pad;
    let w = rect.w - 2 * pad;
    let mut y = rect.y + pad;
    let state = round_state(mp, words);
    let fix = if mp.host() { None } else { mp.mine().cloned().and_then(|mine| fix_choice(mp, words, &mine)) };
    let mend = mend_offered(mp, words);
    y += round_button(k, &state, x, y, w, if fix.is_some() || mend { 2 } else { 3 });
    let host = mp.host();
    let lobby = room.phase == "lobby";
    if fix.is_some() || mend {
        let label = match fix.as_deref() {
            None => words.t("mp_mend_button"),
            Some("auto") => words.f("mp_reconvert_as", &[("value", words.t("mp_value_auto").into())]),
            Some(value) => words.f("mp_reconvert_as", &[("value", crate::mp::option_value(words.strings, &crate::json::Json::Str(value.to_string())).into())]),
        };
        let bw = k.button_w(&label, Kind::Soft, false).min(w);
        y += k.px(2.0);
        k.button(Rect::new(x + (w - bw) / 2, y, bw, k.button_h(Kind::Soft)), &label, Kind::Soft, Hit::Fix, true, None);
        y += k.button_h(Kind::Soft);
    } else if !host {
        y += k.px(4.0) + k.check(x, y + k.px(4.0), w, &words.t("mp_auto_ready"), mp.auto_ready, true, Hit::AutoReady);
    }
    if keep_open_offered(mp) {
        y += k.px(4.0) + k.check(x, y + k.px(4.0), w, &words.t("mp_keep_open"), mp.keep_open, true, Hit::KeepOpen);
    }
    // a guest during a match it does not play: ask to play, or to watch
    let mine = mp.mine().cloned();
    if let Some(mine) = mine.filter(|p| !host && !lobby && room.late.offered && matches!(p.role.as_str(), "waiting" | "watching")) {
        for (want, hit) in [("play", Hit::AskPlay), ("watch", Hit::AskWatch)] {
            if want == "watch" && mine.role != "waiting" {
                continue;
            }
            let label = words.t(&format!("mp_ask_{want}"));
            let bh = k.button_h(Kind::Soft);
            y += k.px(4.0);
            let rect = Rect::new(x + k.px(10.0), y, w - k.px(20.0), bh);
            if mine.asked == want {
                let radius = if k.p.modern() { k.px(10.0) + 2 } else { bh / 2 + 2 };
                k.p.c.round_rect(rect.inset(-2, -2), radius, pal.gold);
            }
            k.button(rect, &label, Kind::Soft, hit, true, None);
            y += bh;
        }
    }
    // the link line at the card's foot
    y += k.px(6.0);
    let link_h = {
        let (hits, clip) = (k.hits.len(), k.p.c.clip);
        k.p.c.clip = Rect::new(0, 0, 0, 0);
        let h = link_line(k, mp, words, x, 0, w);
        k.p.c.clip = clip;
        k.hits.truncate(hits);
        h
    };
    let link_y = if draw { (rect.bottom() - pad - link_h).max(y) } else { y };
    link_line(k, mp, words, x, link_y, w);
    y += link_h + pad;
    if !draw {
        k.p.c.clip = saved;
        k.hits.truncate(hits.0);
        k.fields.truncate(hits.1);
    }
    y - rect.y
}

/// The link: its strength in four bars, and what it is; its height.
pub fn link_line(k: &mut Kit, mp: &Mp, words: &Words, x: i32, y: i32, w: i32) -> i32 {
    let small = k.ui(9.0);
    let muted = k.p.pal.muted;
    let (link, level) = words.link(&mp.link, mp.room.is_some(), !mp.room_internet);
    let bars = k.px(14.0);
    let text_w = w - bars - k.px(6.0);
    k.bars(x, y + k.px(2.0), bars, level);
    k.para(x + bars + k.px(6.0), y, text_w, &link, small, muted).max(bars)
}

fn shade(colour: Rgb, factor: f32) -> Rgb {
    let channel = |shift: u32| {
        let value = ((colour >> shift) & 0xff) as f32;
        let out = if factor >= 1.0 { value + (255.0 - value) * (factor - 1.0) } else { value * factor };
        (out.clamp(0.0, 255.0) as u32) << shift
    };
    channel(16) | channel(8) | channel(0)
}

/// The pictogram of each state on the button's 9 x 9 grid (rounded_ui.PIXEL_ICONS).
fn pixel_icon(icon: Glyph) -> [&'static str; 9] {
    match icon {
        Glyph::Play => ["110000000", "111100000", "111111000", "111111110", "111111111", "111111110", "111111000", "111100000", "110000000"],
        Glyph::Tick => ["000000000", "000000011", "000000111", "000001110", "110011100", "111111000", "011110000", "001100000", "000000000"],
        Glyph::Stop => ["000000000", "011111110", "011111110", "011111110", "011111110", "011111110", "011111110", "011111110", "000000000"],
        _ => ["111111111", "010000010", "001000100", "000101000", "000010000", "000101000", "001010100", "010101010", "111111111"],
    }
}

/// The big round button in pixel art (Arthur's pick A): a bezel, the face in its state's colour, its pictogram; its word
/// under it in the pixel font, then the caption. `caption_lines`: the room kept for the caption. Its height.
pub fn round_button(k: &mut Kit, state: &Round, x: i32, y: i32, w: i32, caption_lines: i32) -> i32 {
    const GRID: i32 = 44;
    let pal = k.p.pal;
    let unit = (k.px(132.0) / GRID).max(2);
    let d = GRID * unit;
    let face = match state.look {
        Look::Gold => pal.gold,
        Look::Green => pal.green,
        Look::Grey => pal.disabled,
        Look::Refused => pal.error,
    };
    let ink = if state.look == Look::Gold { pal.gold_text } else if crate::theme::Palette::contrast(face, 0x141414) >= crate::theme::Palette::contrast(face, 0xffffff) { 0x141414 } else { 0xffffff };
    let word_colour = match state.look {
        Look::Grey => pal.muted,
        _ => {
            let mut colour = face;
            let mut step = 0;
            while crate::theme::Palette::contrast(colour, pal.card) < 4.5 && step < 10 {
                step += 1;
                colour = crate::theme::mix(face, pal.text, step as f32 / 10.0);
            }
            colour
        }
    };
    let left = x + (w - d) / 2;
    let c = GRID / 2;
    let inside = |gx: i32, gy: i32, x0: i32, y0: i32, x1: i32, y1: i32| {
        let (cx, cy) = ((x0 + x1) as f32 / 2.0 + 0.5, (y0 + y1) as f32 / 2.0 + 0.5);
        let (rx, ry) = ((x1 - x0 + 1) as f32 / 2.0, (y1 - y0 + 1) as f32 / 2.0);
        let (dx, dy) = ((gx as f32 + 0.5 - cx) / rx, (gy as f32 + 0.5 - cy) / ry);
        dx * dx + dy * dy <= 1.0
    };
    let hover = state.look.pressable() && k.hovered(Hit::Round);
    let face_now = if hover { shade(face, 1.12) } else { face };
    let icon = pixel_icon(state.icon);
    for gy in 0..GRID {
        for gx in 0..GRID {
            let mut colour = None;
            if inside(gx, gy, c - 20, c - 20, c + 20, c + 20) {
                colour = Some(shade(face_now, 0.3));
            }
            if inside(gx, gy, c - 17, c - 15, c + 17, c + 19) {
                colour = Some(shade(face_now, 0.55));
            }
            if inside(gx, gy, c - 17, c - 17, c + 17, c + 16) {
                colour = Some(face_now);
                // the light crescent at its top left
                let (dx, dy) = (gx as f32 + 0.5 - c as f32, gy as f32 + 0.5 - c as f32);
                let radius = (dx * dx + dy * dy).sqrt();
                let angle = dy.atan2(dx).to_degrees().rem_euclid(360.0);
                if (12.0..14.5).contains(&radius) && (190.0..260.0).contains(&angle) {
                    colour = Some(shade(face_now, 1.45));
                }
            }
            let (ix, iy) = (gx - (c - 4), gy - (c - 5));
            if (0..9).contains(&ix) && (0..9).contains(&iy) && icon[iy as usize].as_bytes()[ix as usize] == b'1' {
                colour = Some(ink);
            }
            if let Some(colour) = colour {
                k.p.c.fill(Rect::new(left + gx * unit, y + gy * unit, unit, unit), colour);
            }
        }
    }
    if state.look.pressable() {
        k.hit(Rect::new(left, y, d, d), Hit::Round);
    }
    let mut cy = y + d + unit;
    // the word: the pixel font in a Latin script (capitals), the window's otherwise; one size smaller until it holds
    let latin = state.word.chars().all(|ch| (ch as u32) < 0x250);
    let word = if latin { state.word.to_uppercase().replace(" !", "!").replace(" ?", "?") } else { state.word.clone() };
    let sizes: &[f32] = if latin { &[9.0, 8.0, 7.0] } else { &[7.0, 6.0] };
    let mut style = Style::mono(unit as f32 * sizes[0]);
    for size in sizes {
        style = if latin { Style::mono(unit as f32 * size) } else { Style::bold(unit as f32 * size) };
        if k.width(&word, style) <= w - k.px(8.0) {
            break;
        }
    }
    let word_room = k.line(Style::mono(unit as f32 * 9.0)).max(2 * k.line(Style::mono(unit as f32 * 7.0)));
    let lines = k.p.text.wrap(&word, w - k.px(8.0), style);
    let line = k.line(style);
    let mut wy = cy + (word_room - line * lines.len() as i32).max(0) / 2;
    for piece in lines.iter().take(2) {
        let pw = k.width(piece, style);
        k.p.text.draw(k.p.c, piece, x + (w - pw) / 2, wy, style, word_colour);
        wy += line;
    }
    cy += word_room + k.px(6.0);
    let caption = k.ui(9.0);
    let caption_line = k.line(caption);
    let mut ly = cy;
    for piece in k.p.text.wrap(&state.caption, w, caption).into_iter().take(caption_lines.max(1) as usize + 1) {
        let pw = k.width(&piece, caption);
        k.p.text.draw(k.p.c, &piece, x + (w - pw) / 2, ly, caption, pal.muted);
        ly += caption_line;
    }
    let used = k.para_h(&state.caption, w, caption).max(caption_lines * caption_line);
    cy + used + k.px(4.0) - y
}

/// The players: one rounded row each (a coloured disc, P1, the name, the check, the state), the host's buttons; its height.
pub fn players_card(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect) -> i32 {
    let c = colours(k.p);
    let pad = card_pad(k);
    let phase = room.phase.as_str();
    let mut players = room.players.clone();
    players.sort_by_key(|p| p.seat);
    let guests: Vec<i64> = players.iter().map(|p| p.seat).filter(|seat| *seat != 0).collect();
    let count = players.iter().filter(|p| phase == "lobby" || p.in_match).count();
    let heading = if room.seats_max > 0 { format!("{}  {count} / {}", words.t("mp_players"), room.seats_max) } else { words.t("mp_players") };
    // the rows first, measured: the card is as tall as they are, up to about four, then they scroll
    let x = rect.x + pad;
    let w = rect.w - 2 * pad;
    let heights: Vec<i32> = players.iter().map(|p| seat_row(k, mp, words, room, p, &guests, Rect::new(x, 0, w, 0), false)).collect();
    let total: i32 = heights.iter().sum::<i32>() + k.px(4.0) * players.len() as i32;
    let list_h = if k.pane { total } else { total.min(k.px(214.0)).max(k.px(36.0)) };     // the pane's column scrolls whole
    let head_line = k.line(k.bold(9.0));
    let h = 2 * pad + head_line + k.px(6.0) + list_h;
    if !k.pane {
        k.card(Rect::new(rect.x, rect.y, rect.w, h), c.card, 16.0);
    }
    k.heading(x, rect.y + pad, w, &heading, None);
    let list = Rect::new(x, rect.y + pad + head_line + k.px(6.0), w, list_h);
    let (saved, top) = begin(k, mp, Area::Seats, list);
    let mut y = top;
    for (player, height) in players.iter().zip(&heights) {
        let row_w = if k.pane { w } else { w - k.px(8.0) };
        seat_row(k, mp, words, room, player, &guests, Rect::new(x, y, row_w, *height), true);
        y += height + k.px(4.0);
    }
    end(k, mp, Area::Seats, list, saved, top, y);
    h
}

/// One player's row; its height (`draw` false: measured only).
fn seat_row(k: &mut Kit, mp: &Mp, words: &Words, room: &Room, player: &Player, guests: &[i64], rect: Rect, draw: bool) -> i32 {
    let pal = k.p.pal;
    let c = colours(k.p);
    let host = mp.host();
    let phase = room.phase.as_str();
    let (seat, guest) = (player.seat, player.guest);
    let role = if phase != "lobby" { player.role.as_str() } else { "none" };
    let (state, kind) = if player.in_match {
        (words.t("mp_state_playing"), "playing")
    } else if matches!(role, "waiting" | "joining" | "watching") {
        let mut text = words.t(match role { "waiting" => "mp_late_waiting", "joining" => "mp_late_joining", _ => "mp_late_watching" });
        if role == "waiting" && matches!(player.asked.as_str(), "play" | "watch") {
            text = format!("{text} {}", words.t(&format!("mp_late_asks_{}", player.asked)));
        }
        (text, "waiting")
    } else if seat == 0 {
        (words.t("mp_state_host"), "host")
    } else if phase == "lobby" && player.role == "watching" {
        (words.t("mp_late_watching"), "waiting")
    } else if BLOCKING.contains(&player.check.as_str()) {
        (words.t("mp_state_waiting"), "other")
    } else if player.ready {
        (words.t("mp_state_ready"), "ready")
    } else {
        (words.t("mp_state_waiting"), "waiting")
    };
    let mine = !host && Some(guest) == room.me;
    let check = if seat == 0 { String::new() } else if mine && room.reconverting && player.check != "same" { converting(mp, room, words) } else { words.check(player, host.then_some(player.name.as_str())) };
    let you = Some(guest) == room.me || (host && seat == 0);
    let name = if you { format!("{}  {}", player.name, words.t("mp_you")) } else { player.name.clone() };
    let seat_text = if matches!(role, "waiting" | "joining" | "watching") { String::new() }
                    else if room.seats_max == 0 || seat < room.seats_max { format!("P{}", seat + 1) } else { words.t("mp_seat_spare") };
    // the buttons at the right: let in / watch, invite / block, the host's moves
    let mut buttons: Vec<(String, Kind, Hit)> = Vec::new();
    if host && phase == "playing" && matches!(role, "waiting" | "watching") && room.late.offered && player.check == "same" {
        if room.late.free > 0 {
            buttons.push((words.t(if role == "waiting" { "mp_let_in" } else { "mp_invite_play" }), Kind::RowGold, Hit::LetIn(guest)));
        }
        if role == "waiting" && room.late.watchers < room.late.most_watchers.max(1) {
            buttons.push((words.t("mp_let_watch"), Kind::RowSoft, Hit::LetWatch(guest)));
        }
    }
    let listed = room.listed.contains(&guest);
    if host && guest != 0 && (phase == "lobby" && player.role == "watching" || listed) {
        if phase == "lobby" && player.role == "watching" {
            buttons.push((words.t("mp_invite_play"), Kind::RowGold, Hit::InvitePlay(guest)));
        }
        if listed {
            buttons.push((words.t("mp_online_block"), Kind::RowSoft, Hit::Block(guest)));
        }
    }
    if host && guest != 0 {
        buttons.push((words.t("mp_kick"), Kind::RowSoft, Hit::Kick(guest)));
    }
    let moves = host && seat != 0 && phase == "lobby" && guests.len() > 1;
    let small = k.ui(9.0);
    let bold = k.bold(9.0);
    let name_style = k.bold(10.0);
    let chip_w = k.px(12.0) + k.px(5.0) + k.width(&state, bold);
    let buttons_w: i32 = buttons.iter().map(|(label, kind, _)| k.button_w(label, *kind, false) + k.px(8.0)).sum::<i32>()
        + if moves { 2 * k.px(24.0) + k.px(10.0) } else { 0 };
    let pad_x = k.px(10.0);
    let disc = k.px(30.0);
    let text_x = rect.x + pad_x + disc + k.px(10.0);
    // a narrow column of the pane has the host's buttons on a line of their own
    let under = k.pane && buttons_w > 0 && rect.right() - pad_x - chip_w - buttons_w - k.px(10.0) - text_x < k.px(110.0);
    let text_w = (rect.right() - pad_x - chip_w - if under { 0 } else { buttons_w } - k.px(10.0) - text_x).max(k.px(80.0));
    let dropped = matches!(role, "waiting" | "watching") && room.late.notes.contains(&guest);
    let line = k.line(name_style);
    let check_h = k.para_h(&check, text_w, small);
    let mut h = k.px(6.0) * 2 + line + check_h + if dropped { k.line(small) } else { 0 };
    h = h.max(disc + k.px(if k.pane { 8.0 } else { 12.0 }));
    let names_h = h;
    if under {
        h += k.button_h(Kind::RowSoft) + k.px(6.0);
    }
    if !draw {
        return h;
    }
    let row = Rect::new(rect.x, rect.y, rect.w, h);
    k.card(row, c.card2, 14.0);
    let (cx, cy) = (rect.x + pad_x + disc / 2, rect.y + names_h / 2);
    k.p.c.disc(cx as f32, cy as f32, disc as f32 / 2.0, SEAT_COLOURS[(seat.max(0) as usize) % SEAT_COLOURS.len()]);
    let initial: String = player.name.chars().next().map_or("?".into(), |ch| ch.to_uppercase().collect());
    let letter = k.bold(11.0);
    let lw = k.width(&initial, letter);
    let ll = k.line(letter);
    k.p.text.draw(k.p.c, &initial, cx - lw / 2, cy - ll / 2, letter, 0x191919);
    let mut ty = rect.y + k.px(6.0);
    let sw = k.label(text_x, ty + line - k.line(bold), text_w / 3, &seat_text, bold, pal.muted);
    let nx = text_x + if sw > 0 { sw + k.px(6.0) } else { 0 };
    k.label(nx, ty, text_x + text_w - nx, &name, name_style, pal.text);
    ty += line;
    ty += k.para(text_x, ty, text_w, &check, small, if kind == "other" { pal.error } else { pal.muted });
    if dropped {
        k.label(text_x, ty, text_w, &words.t("mp_late_dropped"), small, pal.muted);
    }
    // the state at the right: a dot and its word
    let dot = match kind {
        "host" => pal.gold,
        "ready" => pal.green,
        "other" => pal.error,
        "playing" => pal.gold_hover,
        _ => pal.disabled,
    };
    let chip_x = rect.right() - pad_x - chip_w;
    let dot_size = k.px(12.0);
    k.dot(chip_x + dot_size / 2, cy, dot_size, dot);
    k.label(chip_x + dot_size + k.px(5.0), cy - k.line(bold) / 2, chip_w, &state, bold, if kind == "waiting" { pal.muted } else { pal.text });
    let bh = k.button_h(Kind::RowSoft);
    let (mut bx, cy) = if under { (rect.right() - pad_x, rect.y + names_h + bh / 2) } else { (chip_x - k.px(10.0), cy) };
    for (label, kind, hit) in buttons.iter().rev() {
        let bw = k.button_w(label, *kind, false);
        bx -= bw;
        k.button(Rect::new(bx, cy - bh / 2, bw, bh), label, *kind, *hit, true, None);
        bx -= k.px(8.0);
    }
    if moves {
        let size = k.px(24.0);
        let last = guests.iter().copied().max().unwrap_or(0);
        for (glyph, hit, enabled) in [(Glyph::Down, Hit::SeatDown(guest), seat < last), (Glyph::Up, Hit::SeatUp(guest), seat > 1)] {
            bx -= size;
            let rect = Rect::new(bx, cy - size / 2, size, size);
            let hover = enabled && k.hovered(hit);
            k.p.c.round_rect(rect, k.px(if k.pane { 5.0 } else { 9.0 }), if hover { pal.hover } else { c.card });
            k.picture(glyph, k.px(12.0), if enabled { pal.text } else { pal.disabled }, rect.centre());
            if enabled {
                k.hit(rect, hit);
            }
            bx -= k.px(2.0);
        }
    }
    h
}

/// The chat: its lines in a dark box (names in gold, the room's notes muted), the entry and Send.
pub fn chat(k: &mut Kit, mp: &mut Mp, words: &Words, rect: Rect) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let pad = card_pad(k);
    if !k.pane {
        k.card(rect, c.card, 16.0);
    }
    let x = rect.x + pad;
    let w = rect.w - 2 * pad;
    let mut y = rect.y + pad;
    y += k.heading(x, y, w, &words.t("mp_chat"), None) + k.px(6.0);
    let fh = k.field_h();
    let say_y = rect.bottom() - pad - fh;
    let send = words.t("mp_send");
    let send_w = k.button_w(&send, Kind::Soft, false);
    k.field(Rect::new(x, say_y, w - send_w - k.px(8.0), fh), Field::Chat, &mp.chat_entry, "", false, false, true);
    k.button(Rect::new(x + w - send_w, say_y, send_w, fh), &send, Kind::Soft, Hit::Send, true, None);
    let boxed = Rect::new(x, y, w, (say_y - k.px(8.0) - y).max(k.px(30.0)));
    k.card(boxed, c.deep, if k.pane { 6.0 } else { 12.0 });
    let inner = boxed.inset(k.px(10.0), k.px(8.0));
    let wants_end = mp.scroll.get(&Area::Chat).copied() == Some(i32::MAX);
    if wants_end {
        // the newest line in view: the content's height is measured first
        let body = k.ui(10.0);
        let small = k.ui(9.0);
        let mut total = 0;
        for line in &mp.chat {
            total += match &line.name {
                Some(name) => k.para_h(&format!("{name} : {}", line.text), inner.w - k.px(8.0), body),
                None => k.para_h(&line.text, inner.w - k.px(8.0), small),
            };
        }
        mp.extent.insert(Area::Chat, (inner, total));
        mp.scroll.insert(Area::Chat, (total - inner.h).max(0));
    }
    let (saved, top) = begin(k, mp, Area::Chat, inner);
    let mut ly = top;
    let body = k.ui(10.0);
    let small = k.ui(9.0);
    let name_style = k.bold(10.0);
    let room_w = inner.w - k.px(8.0);
    for line in &mp.chat {
        match &line.name {
            Some(name) => {
                // the name in gold, the words after it, wrapped at the box's width
                let head = words.colon(name);
                let head_w = k.width(&head, name_style);
                let pieces = k.p.text.wrap(&format!("{head}{}", line.text), room_w, body);
                let step = k.line(body);
                for (index, piece) in pieces.iter().enumerate() {
                    if index == 0 && piece.starts_with(&head.trim_end().to_string()) {
                        k.p.text.draw(k.p.c, &head, inner.x, ly, name_style, pal.gold_hover);
                        let rest = piece[head.trim_end().len()..].trim_start();
                        k.p.text.draw(k.p.c, rest, inner.x + head_w, ly, body, pal.text);
                    } else {
                        k.p.text.draw(k.p.c, piece, inner.x, ly, body, pal.text);
                    }
                    ly += step;
                }
            }
            None => ly += k.para(inner.x, ly, room_w, &line.text, small, pal.muted),
        }
    }
    end(k, mp, Area::Chat, inner, saved, top, ly);
}

// --- the right column: the invitation, Publish, Leave -------------------------------------------------------------------------

fn right_column(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, right: Rect) {
    let leave = words.t("mp_leave");
    let bh = k.button_h(Kind::Ghost);
    k.button(Rect::new(right.x, right.bottom() - bh, right.w, bh), &leave, Kind::Ghost, Hit::Leave, true, None);
    let area = Rect::new(right.x, right.y, right.w, right.h - bh - k.px(8.0));
    let (saved, top) = begin(k, mp, Area::LobbyRight, area);
    let w = right.w - k.px(8.0);
    let mut y = top;
    y += invite_card(k, mp, words, room, Rect::new(right.x, y, w, 0));
    if mp.host() && room.internet {
        y += k.px(10.0);
        y += publish_card(k, mp, words, Rect::new(right.x, y, w, 0));
    }
    end(k, mp, Area::LobbyRight, area, saved, top, y);
}

/// The reach line of an Internet room: its words and their tone.
fn reach(room: &Room) -> (&'static str, Tone) {
    if room.reach.as_deref() == Some("waiting") && room.public.is_none() {
        return ("mp_reach_none", Tone::Gold);
    }
    match room.reach.as_deref() {
        Some("upnp") => ("mp_reach_upnp", Tone::Green),
        Some("proven") => ("mp_reach_proven", Tone::Green),
        Some("site") => ("mp_reach_site", Tone::Gold),
        Some("typed") => ("mp_reach_typed", Tone::Green),
        Some("forward_needed") => ("mp_reach_forward", Tone::Gold),
        Some("cgnat") => ("mp_reach_cgnat", Tone::Error),
        Some("waiting") => ("mp_reach_waiting", Tone::Green),
        _ => ("mp_reach_probing", Tone::Muted),
    }
}

/// The same over IPv6.
fn reach6(room: &Room) -> (&'static str, Tone) {
    match room.reach6.as_deref() {
        Some("opened") => ("mp_reach6_opened", Tone::Green),
        Some("off") => ("mp_reach6_off", Tone::Green),
        Some("proven") => ("mp_reach_proven", Tone::Green),
        Some("needed") => ("mp_reach6_needed", Tone::Gold),
        _ => ("mp_reach_probing", Tone::Muted),
    }
}

/// Whether the IPv4 side has nothing to say beside an IPv6 one: no address, or one that leads nowhere.
fn ipv6_alone(room: &Room) -> bool {
    room.public6.is_some() && (room.reach.as_deref() == Some("cgnat") || room.public.is_none() && room.reach.as_deref() == Some("waiting"))
}

/// An Internet room's public addresses as the details say them: found, still searched, or not found.
pub fn public_where(words: &Words, room: &Room) -> String {
    let ipv4 = room.public.clone().unwrap_or_else(|| {
        words.t(if matches!(room.reach.as_deref(), None | Some("probing")) { "mp_public_searching" } else { "mp_public_not_found" })
    });
    match &room.public6 {
        Some(ipv6) if ipv6_alone(room) => ipv6.clone(),
        Some(ipv6) => format!("{ipv4}   ·   {ipv6}"),
        None => ipv4,
    }
}

pub fn invite_card(k: &mut Kit, mp: &mut Mp, words: &Words, room: &Room, rect: Rect) -> i32 {
    let pal = k.p.pal;
    let c = colours(k.p);
    let pad = card_pad(k);
    let x = rect.x + pad;
    let w = rect.w - 2 * pad;
    let small = k.ui(9.0);
    // measured first: the card's height
    let draw_into = |k: &mut Kit, mp: &mut Mp, top: i32| -> i32 {
        let mut y = top + pad;
        if mp.host() {
            let internet = mp.room_internet;
            y += k.heading(x, y, w, &words.t(if internet { "mp_key" } else { "mp_invitation" }), (!k.pane).then_some(Glyph::Shield)) + k.px(if k.pane { 5.0 } else { 8.0 });
            let mono = Style { bold: !k.pane, ..Style::mono(k.p.s.pt(if k.pane { 8.5 } else { 10.0 })) };
            let (side, over) = if k.pane { (k.px(7.0), k.px(5.0)) } else { (k.px(10.0), k.px(8.0)) };
            let text_h = k.para_h(&room.invitation, w - 2 * side, mono);
            let boxed = Rect::new(x, y, w, text_h + 2 * over);
            k.card(boxed, c.deep, if k.pane { 6.0 } else { 12.0 });
            k.para(x + side, y + over, w - 2 * side, &room.invitation, mono, pal.gold_hover);
            y += boxed.h + k.px(6.0);
            let copy = words.t("mp_copy");
            let copy_w = k.button_w(&copy, Kind::Gold, !k.pane);
            k.button(Rect::new(x, y, copy_w, k.button_h(Kind::Gold)), &copy, Kind::Gold, Hit::Copy, true, (!k.pane).then_some(Glyph::Copy));
            let label = words.t("mp_by_address");
            let line = k.line(small);
            let link_w = k.width(&label, small) + k.px(15.0);
            k.fold(x + w - link_w, y + (k.button_h(Kind::Gold) - line) / 2, link_w, &label, mp.details_open, Hit::Details);
            y += k.button_h(Kind::Gold);
            if internet {
                y += k.px(8.0);
                let port = room.address.as_ref().map_or(String::new(), |(_, port)| port.to_string());
                let ipv4 = Room { public6: None, ..room.clone() };
                let mut sides = Vec::new();
                if !ipv6_alone(room) {
                    sides.push((reach(room), words.t("mp_public_address"), public_where(words, &ipv4)));
                }
                if let Some(ipv6) = &room.public6 {
                    sides.push((reach6(room), "IPv6".into(), ipv6.clone()));
                }
                let size = k.px(10.0);
                let tx = x + size + k.px(6.0);
                let bold = k.bold(9.0);
                for (number, ((key, tone), label, place)) in sides.into_iter().enumerate() {
                    y += if number > 0 { k.px(6.0) } else { 0 };
                    let dot = k.tone(tone);
                    k.dot(x + size / 2, y + k.px(3.0) + size / 2, size, if tone == Tone::Muted { pal.muted } else { dot });
                    y += k.para(tx, y, w - size - k.px(6.0), &(words.colon(&label) + &place), bold, pal.text);
                    y += k.para(tx, y, w - size - k.px(6.0), &words.f(key, &[("port", port.clone().into())]), small, dot);
                }
            }
            if matches!(room.firewall.as_deref(), Some("blocked" | "doubt")) {
                y += k.px(8.0);
                let cause = room.firewall_cause.as_str();
                let key = if FIREWALL_CAUSES.contains(&cause) { format!("mp_fw_{cause}") } else { "mp_notice_firewall_blocked".into() };
                let network = if room.firewall_network.is_empty() { String::new() } else { words.t(&format!("mp_network_{}", room.firewall_network)) };
                let port = room.address.as_ref().map_or(0, |(_, port)| *port);
                let text = words.f(&key, &[("network", network.into()), ("port", port.to_string().into())]);
                let colour = if room.firewall.as_deref() == Some("blocked") { pal.error } else { pal.gold_hover };
                y += k.para(x, y, w, &text, small, colour);
                if k.windows && installer_opens(cause, &room.firewall_network, port) {
                    y += k.para(x, y, w, &words.t("mp_fw_installer"), small, pal.muted);
                }
                if k.windows {
                    let open = words.t("mp_firewall_open");
                    let ow = k.button_w(&open, Kind::Soft, false).min(w);
                    y += k.px(6.0);
                    k.button(Rect::new(x, y, ow, k.button_h(Kind::Soft)), &open, Kind::Soft, Hit::FirewallOpen, true, None);
                    y += k.button_h(Kind::Soft);
                }
            }
        } else {
            y += k.heading(x, y, w, &words.t("mp_kind"), Some(Glyph::Home)) + k.px(6.0);
            let mode = words.t(if mp.room_internet { "mp_mode_internet" } else { "mp_mode_local" });
            let text = match &room.address {
                Some((address, port)) => format!("{mode} · {address}:{port}"),
                None => mode,
            };
            y += k.para(x, y, w, &text, small, pal.muted);
            if room.phase == "lobby" {
                y += k.px(6.0) + k.para(x, y + k.px(6.0), w, &words.t("mp_wait_host"), small, pal.muted);
            }
        }
        y + pad - top
    };
    let saved = k.p.c.clip;
    k.p.c.clip = Rect::new(0, 0, 0, 0);
    let (hits, fields) = (k.hits.len(), k.fields.len());
    let h = draw_into(k, mp, rect.y);
    k.hits.truncate(hits);
    k.fields.truncate(fields);
    k.p.c.clip = saved;
    if !k.pane {
        k.card(Rect::new(rect.x, rect.y, rect.w, h), c.card, 16.0);
    }
    draw_into(k, mp, rect.y);
    h
}

pub fn publish_card(k: &mut Kit, mp: &mut Mp, words: &Words, rect: Rect) -> i32 {
    let c = colours(k.p);
    let pad = card_pad(k);
    let x = rect.x + pad;
    let w = rect.w - 2 * pad;
    let draw_into = |k: &mut Kit, mp: &mut Mp, top: i32| -> i32 {
        let pal = k.p.pal;
        let publish = mp.publish.clone();
        let mut y = top + pad;
        let reason = publish.reason.clone();
        y += k.check(x, y, w, &words.t("mp_publish"), publish.on, reason.is_empty(), Hit::Publish) + k.px(4.0);
        let request = words.t("mp_publish_request");
        let request_w = k.px(22.0) + k.width(&request, k.ui(10.0)) + k.px(10.0);
        let h1 = k.radio(x, y, request_w, &request, !publish.public, true, Hit::PublishKind(false));
        let public = words.t("mp_publish_public");
        if request_w + k.px(22.0) + k.width(&public, k.ui(10.0)) <= w {
            k.radio(x + request_w, y, w - request_w, &public, publish.public, true, Hit::PublishKind(true));
            y += h1;
        } else {
            y += h1 + k.px(2.0);
            y += k.radio(x, y, w, &public, publish.public, true, Hit::PublishKind(true));
        }
        y += k.px(4.0);
        let small = k.ui(9.0);
        let fh = k.field_h();
        // « Max ping » and its field on one line when they fit, else the field under its words
        let label = words.t("mp_publish_max_ping");
        let field_w = k.px(70.0);
        let words_w = k.width(&label, small);
        if words_w + k.px(6.0) + field_w <= w {
            k.label(x, y + (fh - k.line(small)) / 2, words_w + 2, &label, small, pal.muted);
            k.field(Rect::new(x + words_w + k.px(6.0), y, field_w, fh), Field::Ping, &publish.ping, "", false, true, true);
        } else {
            y += k.para(x, y, w, &label, small, pal.muted) + k.px(2.0);
            k.field(Rect::new(x, y, field_w, fh), Field::Ping, &publish.ping, "", false, true, true);
        }
        y += fh + k.px(4.0);
        if LIST_WATCHING {
            y += k.check(x, y, w, &words.t("mp_publish_spectators"), publish.watch, publish.public, Hit::PublishWatch) + k.px(4.0);
        }
        let (text, tone) = if !reason.is_empty() {
            (words.t(&reason), Tone::Muted)
        } else if let Some(key) = match publish.state.as_str() {
            "sign_in" => Some("mp_publish_need_account"), "outdated" => Some("mp_online_newer"), "lost" => Some("mp_publish_lost"),
            "refused" => Some("mp_publish_refused"), "paused" => Some("mp_publish_paused"), _ => None,
        } {
            (words.f(key, &[("code", publish.code.clone().into())]), Tone::Error)
        } else if publish.on && publish.listed {
            (words.t("mp_publish_listed"), Tone::Green)
        } else {
            (words.t(if publish.public { "mp_publish_note_public" } else { "mp_publish_note_request" }), Tone::Muted)
        };
        let colour = k.tone(tone);
        y += k.para(x, y, w, &text, small, colour);
        y + pad - top
    };
    let saved = k.p.c.clip;
    k.p.c.clip = Rect::new(0, 0, 0, 0);
    let (hits, fields) = (k.hits.len(), k.fields.len());
    let h = draw_into(k, mp, rect.y);
    k.hits.truncate(hits);
    k.fields.truncate(fields);
    k.p.c.clip = saved;
    if !k.pane {
        k.card(Rect::new(rect.x, rect.y, rect.w, h), c.card, 16.0);
    }
    draw_into(k, mp, rect.y);
    h
}

// --- « Address and code » -------------------------------------------------------------------------------------------------------

pub fn details(k: &mut Kit, mp: &mut Mp, words: &Words, size: (i32, i32)) {
    let Some(room) = mp.room.clone() else { return };
    let pal = k.p.pal;
    let c = colours(k.p);
    k.p.veil(size, 90);
    let width = k.px(520.0).min(size.0 - k.px(24.0));
    let pad = k.px(18.0);
    let x0 = 0;
    let inner = width - 2 * pad;
    let internet = mp.room_internet;
    let draw_into = |k: &mut Kit, mp: &mut Mp, left: i32, top: i32| -> i32 {
        let x = left + pad;
        let mut y = top + pad;
        let body = k.ui(10.0);
        let small = k.ui(9.0);
        y += k.heading(x, y, inner, &words.t("mp_by_address"), Some(Glyph::Shield)) + k.px(10.0);
        let port = room.address.as_ref().map_or(String::new(), |(_, port)| port.to_string());
        let place = if internet { public_where(words, &room) } else { room.address.as_ref().map_or("-".into(), |(a, _)| a.clone()) };
        let label = words.t(if internet { "mp_public_address" } else { "mp_address" });
        y += k.para(x, y, inner, &format!("{}{place}   ·   {}{port}", words.colon(&label), words.colon(&words.t("mp_port"))), body, pal.text);
        if internet {
            // typing the address is a fallback: open at once when none was found, else behind a fold
            let missing = room.public.is_none() && room.public6.is_none() && !matches!(room.reach.as_deref(), None | Some("probing"));
            let typed = room.reach.as_deref() == Some("typed");
            let opened = missing || typed || mp.manual_open;
            if !(missing || typed) {
                y += k.px(10.0) + k.fold(x, y + k.px(10.0), inner, &words.t("mp_public_other"), mp.manual_open, Hit::ManualFold);
            }
            if opened {
                y += k.px(10.0) + k.para(x, y + k.px(10.0), inner, &words.t("mp_public_fallback"), small, pal.muted) + k.px(4.0);
                let fh = k.field_h();
                let use_word = words.t("mp_use");
                let use_w = k.button_w(&use_word, Kind::Soft, false);
                k.field(Rect::new(x, y, inner - use_w - k.px(8.0), fh), Field::TypedLive, &mp.typed_live, "203.0.113.7", false, true, true);
                k.button(Rect::new(x + inner - use_w, y, use_w, fh), &use_word, Kind::Soft, Hit::UseTyped, true, None);
                y += fh;
            }
        }
        y += k.px(12.0);
        let code = room.code.clone();
        let shown = if mp.code_shown { code.clone() } else { "•".repeat(code.chars().count().min(27)) };
        // the dots in the window's font: the fixed-width one has none
        let style = if mp.code_shown { Style::mono(k.p.s.pt(11.0)) } else { k.ui(11.0) };
        y += k.para(x, y, inner, &(words.colon(&words.t("mp_code")) + &shown), style, pal.text) + k.px(6.0);
        let toggle = words.t(if mp.code_shown { "mp_hide" } else { "mp_show" });
        let tw = k.button_w(&toggle, Kind::Soft, false);
        k.button(Rect::new(x, y, tw, k.button_h(Kind::Soft)), &toggle, Kind::Soft, Hit::CodeShow, true, None);
        let copy = words.t("mp_copy");
        let cw = k.button_w(&copy, Kind::Soft, false);
        k.button(Rect::new(x + tw + k.px(6.0), y, cw, k.button_h(Kind::Soft)), &copy, Kind::Soft, Hit::CodeCopy, true, None);
        y += k.button_h(Kind::Soft) + k.px(6.0);
        y += k.para(x, y, inner, &words.t("mp_code_note"), small, pal.muted);
        if internet {
            y += k.px(8.0) + k.fold(x, y + k.px(8.0), inner, &words.t("mp_port_help"), mp.help_open, Hit::HelpFold);
            if mp.help_open {
                let lan = room.address.as_ref().map_or(String::new(), |(a, _)| a.clone());
                y += k.px(4.0) + k.para(x, y + k.px(4.0), inner, &words.f("mp_port_help_text", &[("address", lan.into()), ("port", port.clone().into())]),
                                        small, pal.muted);
            }
        }
        y += k.px(14.0);
        let close = words.t("mp_close");
        let close_w = k.button_w(&close, Kind::Ghost, false);
        k.button(Rect::new(left + width - pad - close_w, y, close_w, k.button_h(Kind::Ghost)), &close, Kind::Ghost, Hit::DetailsClose, true, None);
        y += k.button_h(Kind::Ghost) + pad;
        y - top
    };
    let saved = k.p.c.clip;
    k.p.c.clip = Rect::new(0, 0, 0, 0);
    let height = draw_into(k, mp, x0, 0);
    k.hits.clear();
    k.fields.clear();
    k.p.c.clip = saved;
    let height = height.min(size.1 - k.px(16.0));
    let frame = Rect::new((size.0 - width) / 2, (size.1 - height) / 2, width, height);
    k.card_outlined(frame, c.card, pal.gold, 12.0);
    draw_into(k, mp, frame.x, frame.y);
}
