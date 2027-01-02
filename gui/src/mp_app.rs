//! What the Multiplayer window and the Play view's pane do (multiplayer_view.py, multiplayer_setup.py, multiplayer_lobby.py, multiplayer_nearby.py,
//! multiplayer_online.py): its clicks, keys and lists, its questions, the converter's answers and the room's events
//! (ui_bridge_multiplayer.py, ui_bridge_nearby.py), « Visible » and its badge, and the Host entries of Compiled Games and the
//! front-end. The room, the network and the online list are the converter's; what the window shows and says is decided here.

use crate::app::{Action, App, Pending, Ui};
use crate::form::{Edit, Editing};
use crate::gfx::Rect;
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::mp::{read_link, read_online, read_room, shared_only, Area, CallDialog, ChatLine, Field, Hit, Mp, MpGame, Page, Player, Tone, Words,
                ERRORS, NOTICES, SHARINGS};
use crate::mp_lobby::{fix_choice, keep_open_offered, mend_offered, round_state, Look};
use crate::overlay::{Choice, Dialog, Dropdown, Overlay};
use crate::text::Style;
use std::time::{Duration, Instant};
use winit::keyboard::{Key, NamedKey};

/// How often the host's page reads this PC's addresses again while it waits (a hotspot started meanwhile).
const ADDRESSES_EVERY: Duration = Duration::from_secs(5);

/// The lists the window opens.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum List {
    HostConsole,
    HostGame,
    Address,
    LobbyConsole,
    LobbyGame,
    OnlineConsole,
    CallConsole,
    CallGame,
    /// The controls as a list: the pane's first page and its room.
    HostSharing,
    LobbySharing,
}

#[derive(Clone, Debug)]
pub enum MAct {
    /// An entry of the list `Mp::picking` names.
    Picked(usize),
    /// The room left (the player said yes), then this page.
    Leave(Page),
    Close,
    /// Closing Retro-Recomp with a room open, said yes to.
    CloseApp,
    /// The converter's update, which closes it, said yes to with a room open.
    Update,
    /// Reconvert the host's pick of an earlier version, then pick it again.
    Stale(String),
    CallAnswer(i64, bool),
    OnlineAnswer(i64, &'static str),
    Block(i64),
    /// The member the question named, removed from the room.
    Kick(i64, String),
}

pub enum MPending {
    Open,
    Addresses,
    Host,
    Parse,
    Join,
    Pick(String),
    Launch,
    Search,
    Add,
    Call,
    Visible,
    CallAnswer(i64),
    Reconvert(Option<String>),
    Paste,
    PasteField(Field),
}

impl App {
    fn mp_request(&mut self, op: &str, fields: Json, pending: MPending) {
        self.request(op, fields, Pending::Mp(pending));
    }

    fn mp_send(&mut self, op: &str, fields: Json) {
        self.request(op, fields, Pending::Ignore);
    }

    // --- opening and closing ------------------------------------------------------------------------------------------------

    /// Multiplayer opens, or comes forward, where the player is (mp_pane_app.rs, mp_front): `pick`, a game chosen in the list or the
    /// front-end; `nearby`, the badge.
    pub(crate) fn mp_open(&mut self, pick: Option<String>, nearby: bool) {
        self.ui.tooltip = None;
        self.mp_front();
        let popup = self.ui.mp.popup;
        if self.ui.mp.open {
            if self.ui.mp.role.is_none() {
                if popup && self.ui.mp.host_game.is_none() {
                    // the front-end's window has lists of its own: one game is always chosen there
                    if let Some(key) = self.ui.mp.game_to_host() {
                        self.mp_choose_game(&key);
                    }
                }
                if let Some(key) = pick {
                    self.mp_choose_game(&key);
                    self.mp_show(if popup { Page::Host } else { Page::Entry });
                } else if nearby {
                    self.ui.mp.internet = false;
                    self.mp_show(Page::Nearby);
                    self.mp_search();
                }
            }
            return;
        }
        // the pane's first page hosts the game selected in the list
        let page = if pick.is_some() && popup { Page::Host } else if nearby { Page::Nearby } else { Page::Entry };
        self.mp_start(pick, page);
    }

    /// The converter's side opens on `page`.
    pub(crate) fn mp_start(&mut self, pick: Option<String>, page: Page) {
        let mp = &mut self.ui.mp;
        let (friends, name, popup) = (std::mem::take(&mut mp.friends), std::mem::take(&mut mp.name), mp.popup);
        *mp = Mp { open: true, popup, page, friends, name, sharing: "per_player".into(), keep_open: true, first_pick: pick, ..Mp::default() };
        mp.publish.watch = true;
        self.mp_request("mp_open", Json::Obj(Vec::new()), MPending::Open);
    }

    /// The first page (host, join, online games, nearby), from the front-end: `key`, the game chosen there, waits on the host's
    /// page for who hosts.
    pub(crate) fn mp_open_with(&mut self, key: Option<String>) {
        self.mp_open(None, false);
        if self.ui.mp.role.is_some() {
            return;                                 // a room is open: its page stays
        }
        self.mp_show(Page::Entry);
        if let Some(key) = key {
            self.mp_choose_game(&key);
        }
    }

    pub(crate) fn mp_ask_close(&mut self) {
        if let Some(role) = self.ui.mp.role.clone() {
            let key = if role == "host" { "mp_ask_leave_host" } else { "mp_ask_leave" };
            self.mp_question(self.ui.tr(key), MAct::Close);
        } else {
            self.mp_close();
        }
    }

    pub(crate) fn mp_close(&mut self) {
        if self.ui.mp.call_number != 0 {
            self.mp_send("nearby_cancel", Json::Obj(Vec::new()));
        }
        self.mp_send("mp_close", Json::Obj(Vec::new()));
        let mp = &mut self.ui.mp;
        let (friends, name) = (std::mem::take(&mut mp.friends), std::mem::take(&mut mp.name));
        self.ui.mp = Mp { friends, name, ..Mp::default() };
    }

    /// The converter closes with a room open: asked first, the question names the converter. True: asked.
    pub(crate) fn mp_may_close(&mut self, yes: MAct) -> bool {
        let Some(role) = self.ui.mp.role.clone() else { return false };
        let key = if role == "host" { "mp_ask_close_app_host" } else { "mp_ask_close_app" };
        self.mp_question(self.ui.tr(key), yes);
        true
    }

    fn mp_question(&mut self, text: String, yes: MAct) {
        self.ui.overlay = Some(Overlay::Dialog(question(&self.ui, text, yes)));
    }

    /// « Moderne »'s side bar: the pane's own two buttons, the room for the chosen game and the page of an invitation.
    pub(crate) fn mp_choice(&mut self, host: bool) {
        self.mp_press(if host { Hit::OpenRoom } else { Hit::Choice(1) });
    }

    fn mp_show(&mut self, page: Page) {
        let mp = &mut self.ui.mp;
        if mp.page == page {
            return;
        }
        if page == Page::Entry {
            mp.publish.wanted = false;      // « Create » is for the room opened from it, not for a later one
        }
        mp.page = page;
        mp.editing = None;
        mp.hover = None;
        mp.pad = None;
        mp.scroll.remove(&Area::Page);
        mp.scroll.remove(&Area::List);
        mp.extent.clear();                  // the page left scrolled areas of its own
    }

    /// The Multiplayer button's « Visible » beside it.
    pub(crate) fn mp_visible(&mut self) {
        let on = !self.ui.visible;
        if !on {
            self.ui.visible = false;
            self.ui.nearby_count = 0;
            self.mp_send("visible", obj([("on", false.into())]));
        } else {
            self.mp_request("visible", obj([("on", true.into())]), MPending::Visible);
        }
    }

    // --- the games and the host's form --------------------------------------------------------------------------------------

    fn mp_games(&mut self, event: &Json) {
        let mp = &mut self.ui.mp;
        mp.games = event.get("games").arr().iter().map(|game| MpGame {
            key: game.get("key").str().to_string(), title: game.get("title").str().to_string(),
            system: game.get("system").str().to_string(), stale: game.get("stale").bool(),
        }).collect();
        let words = Words { strings: &self.ui.strings, systems: &self.ui.systems };
        let mut consoles: Vec<String> = mp.games.iter().map(|game| game.system.clone()).collect();
        consoles.sort_by_key(|system| words.console(system).to_lowercase());
        consoles.dedup();
        mp.consoles = consoles;
        mp.loaded = true;
        match mp.game_to_host().filter(|_| mp.popup) {
            Some(key) => self.mp_choose_game(&key),
            None => {
                // the pane's follows the list's selection (multi_tick)
                mp.host_console.clear();
                mp.host_game = None;
            }
        }
        self.mp_addresses(event.get("addresses"));
    }

    /// `key` chosen on the host's page: its console, and the game the Nearby calls host.
    fn mp_choose_game(&mut self, key: &str) {
        let mp = &mut self.ui.mp;
        let Some(game) = mp.game(key) else {
            mp.first_pick = Some(key.to_string());
            return;
        };
        mp.host_console = game.system.clone();
        mp.host_game = Some(key.to_string());
        mp.told = Some(key.to_string());
        mp.first_pick = None;
        if shared_only(&self.ui.systems, &self.ui.mp.host_console) && self.ui.mp.sharing == "per_player" {
            self.ui.mp.sharing = "everyone".into();
        }
        self.mp_send("mp_host_choice", obj([("key", key.into())]));
    }

    fn mp_addresses(&mut self, list: &Json) {
        let mp = &mut self.ui.mp;
        let found: Vec<crate::mp::Address> = list.arr().iter().map(|a| crate::mp::Address {
            address: a.get("address").str().to_string(), adapter: a.get("adapter").str().to_string(), kind: a.get("kind").str().to_string(),
        }).collect();
        let current = mp.addresses.get(mp.address).map(|a| a.address.clone());
        mp.addresses = found;
        mp.address = current.and_then(|address| mp.addresses.iter().position(|a| a.address == address)).unwrap_or(0);
        mp.addresses_at = Some(Instant::now());
    }

    fn mp_choose_address(&mut self, address: &str) {
        let mp = &mut self.ui.mp;
        if let Some(at) = mp.addresses.iter().position(|a| a.address == address) {
            mp.address = at;
        }
    }

    fn mp_open_room(&mut self) -> bool {
        let mp = &self.ui.mp;
        if !mp.open_ready() {
            return false;
        }
        let port = mp.port.trim();
        let port = if port.is_empty() { mp.default_port.clone() } else { port.to_string() };
        if !port.parse::<u32>().is_ok_and(|n| (1024..=65535).contains(&n)) {
            self.ui.mp.host_status = (self.ui.tr("mp_bad_port"), Tone::Error);
            return false;
        }
        let words = Words { strings: &self.ui.strings, systems: &self.ui.systems };
        let Some(game) = mp.host_choice() else { return false };
        let internet = mp.internet && mp.internet_ok();
        let public = if mp.public_open { mp.typed_public.trim().to_string() } else { String::new() };
        let fields = obj([
            ("key", game.key.clone().into()), ("address", mp.addresses[mp.address].address.clone().into()), ("port", port.into()),
            ("name", mp.player_name(&self.ui.strings, true).into()), ("sharing", crate::mp_pane::opening_sharing(mp, &words).into()), ("internet", internet.into()),
            ("public", public.into()),
        ]);
        let key = game.key.clone();
        let mp = &mut self.ui.mp;
        mp.reset_room();
        mp.role = Some("host".into());
        mp.room_internet = internet;
        mp.lobby_console = mp.host_console.clone();
        mp.lobby_key = Some(key);
        mp.host_status = (self.ui.strings.t("mp_opening"), Tone::Muted);
        self.mp_request("mp_host", fields, MPending::Host);
        true
    }

    // --- joining ----------------------------------------------------------------------------------------------------------

    fn mp_join(&mut self) {
        let mp = &self.ui.mp;
        if mp.role.is_some() {
            return;
        }
        let internet = mp.internet && mp.internet_ok();
        let fields = obj([
            ("by", (if mp.join_by_key { "key" } else { "address" }).into()), ("key", mp.invite.trim().to_string().into()),
            ("address", mp.join_address.trim().to_string().into()), ("port", mp.join_port.trim().to_string().into()),
            ("code", mp.join_code.trim().to_string().into()), ("name", mp.player_name(&self.ui.strings, false).into()),
            ("internet", internet.into()),
        ]);
        let mp = &mut self.ui.mp;
        mp.reset_room();
        mp.role = Some("guest".into());
        mp.room_internet = internet;
        mp.join_status = (self.ui.strings.t("mp_joining"), Tone::Muted);
        mp.firewall_note = false;
        self.mp_request("mp_join", fields, MPending::Join);
    }

    /// The text of the key field changed: a Local invitation fills the three fields; an Internet key stays as it is.
    fn mp_invite_changed(&mut self) {
        let text = self.ui.mp.invite.trim().to_string();
        self.mp_request("mp_parse", obj([("text", text.into())]), MPending::Parse);
    }

    /// The room ended on its own: back to the page it came from, with why (multiplayer_view.room_failed).
    fn mp_failed(&mut self, detail: &str, detail_log: &str, code: &str, gone: bool, role: &str) {
        let was_in = self.ui.mp.page == Page::Lobby;
        let host = role == "host" || self.ui.mp.host();
        let text = mp_failure_text(&self.ui.strings, detail, code, gone, was_in, host);
        let logged = mp_failure_text(self.ui.log_words(), detail_log, code, gone, was_in, host);
        self.mp_said(&logged);
        let mp = &mut self.ui.mp;
        mp.role = None;
        mp.room = None;
        mp.details_open = false;
        if host {
            mp.host_status = (text, Tone::Error);
        } else {
            mp.join_status = (text, Tone::Error);
            // the note speaks of one network and its firewall: a Local room only (an Internet room's words say what is shut)
            if !was_in && !mp.room_internet && matches!(code, "unreachable" | "timeout") {
                mp.firewall_note = true;
            }
        }
        self.mp_show(if host { Page::Host } else { Page::Join });
    }

    fn mp_leave(&mut self) {
        self.mp_send("mp_leave", Json::Obj(Vec::new()));
        let mp = &mut self.ui.mp;
        mp.role = None;
        mp.reset_room();
        mp.host_status = (String::new(), Tone::Muted);
        mp.join_status = (String::new(), Tone::Muted);
    }

    // --- the room ---------------------------------------------------------------------------------------------------------

    fn mp_room(&mut self, event: &Json) {
        let room = read_room(event);
        let words = Words { strings: &self.ui.strings, systems: &self.ui.systems };
        // the new chat lines and the room's notes
        let mut lines = Vec::new();
        for line in event.get("chat").arr() {
            lines.push(ChatLine { name: Some(line.get("name").str().to_string()), text: line.get("text").str().to_string() });
        }
        for note in event.get("notes").arr() {
            let text = if let Some(code) = note.get("notice").opt_str() {
                if !NOTICES.contains(&code) {
                    continue;
                }
                let values: Vec<(String, Arg)> = crate::app::json_args(note.get("words"));
                let values: Vec<(&str, Arg)> = values.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
                words.f(&format!("mp_notice_{code}"), &values)
            } else if let Some(key) = note.get("refused").opt_str() {
                words.refusal(key)
            } else {
                let detail = note.get("detail").str();
                let setting = note.get("setting").opt_str().filter(|key| !key.is_empty());
                let code = note.get("error").str();
                if detail.starts_with("mp_gun_refused_") && words.strings.has(detail) {
                    words.t(detail)
                } else if let Some(key) = setting {
                    words.refusal(key)
                } else if ERRORS.contains(&code) {
                    words.t(&format!("mp_errnote_{code}"))
                } else {
                    words.t("mp_launch_refused")
                }
            };
            lines.push(ChatLine { name: None, text });
        }
        let publish = event.get("publish");
        let mp = &mut self.ui.mp;
        if mp.role.is_none() {
            return;                         // a snapshot sent before the room was left
        }
        mp.room_internet = event.get("mode").str() == "internet";
        if !lines.is_empty() {
            mp.chat.extend(lines);
            mp.chat_to_end();
        }
        if !publish.is_null() {
            mp.publish.reason = publish.get("reason").str().to_string();
            mp.publish.state = publish.get("state").str().to_string();
            mp.publish.code = publish.get("code").str().to_string();
            mp.publish.listed = publish.get("listed").bool();
        }
        let opened = matches!(room.room.as_str(), "open" | "joined");
        let host = mp.host();
        // the host's two boxes follow the room's game when it changes, not at every snapshot
        if host {
            let shown = room.game.as_ref().map(|game| (game.title.clone(), game.machine.clone()));
            if shown.is_some() && shown != mp.drawn_game {
                if let Some((title, machine)) = &shown {
                    if let Some(found) = mp.games.iter().find(|g| g.title == *title && g.system == *machine) {
                        mp.lobby_console = found.system.clone();
                        mp.lobby_key = Some(found.key.clone());
                    }
                }
            }
            mp.drawn_game = shown;
        }
        mp.room = Some(room);
        if opened && mp.page != Page::Lobby {
            self.mp_show(Page::Lobby);
            let mp = &mut self.ui.mp;
            mp.host_status = (String::new(), Tone::Muted);
            mp.join_status = (String::new(), Tone::Muted);
        }
        let mp = &mut self.ui.mp;
        let Some(room) = mp.room.clone() else { return };
        if host {
            // a handheld without a link cable plays « one controller per player » shared: moved once per game
            let chosen = if room.phase == "lobby" && !mp.lobby_console.is_empty() { mp.lobby_console.clone() }
                         else { room.game.as_ref().map_or(String::new(), |g| g.machine.clone()) };
            let title = room.game.as_ref().map(|g| g.title.clone());
            if room.phase == "lobby" && matches!(room.sharing.as_str(), "per_player" | "link") && shared_only(&self.ui.systems, &chosen)
                && self.ui.mp.sharing_moved != title {
                self.ui.mp.sharing_moved = title;
                self.mp_send("mp_sharing", obj([("mode", "everyone".into())]));
            }
            // opened from « Create »: the box ticked once, as soon as the room can be listed
            let mp = &mut self.ui.mp;
            if mp.publish.wanted && room.internet && room.room == "open" {
                mp.publish.wanted = false;
                mp.publish.on = true;
                self.mp_publish();
            }
        } else if let Some(mine) = self.ui.mp.mine().cloned() {
            // ready by itself: whenever the room's game can be played and he is not, a match that just ended included, however it ended (Arthur, 30
            // December 2026: a game that closed by itself at its start left him « not ready », to be clicked again). Only his own « not ready » holds it
            // back, until he says ready or the host picks again. `auto_readied`: asked for this moment, the room has not answered yet.
            // A snapshot can still say « ready » after the match is over (the seats are cleared a moment later): it must not use the moment up.
            let mp = &mut self.ui.mp;
            mp.ready = mine.ready;
            let moment = (room.selection, room.back.as_ref().map_or(String::new(), |(id, _)| id.clone()));
            if mine.ready {
                mp.auto_readied = None;         // (his own « not ready » stays: this word may be older than his click)
            } else if mp.auto_ready && room.game.is_some() && room.phase == "lobby" && mine.check == "same" && mp.ready_held != Some(room.selection)
                && mp.auto_readied.as_ref() != Some(&moment) {
                mp.auto_readied = Some(moment);
                mp.ready = true;
                self.mp_send("mp_ready", obj([("on", true.into())]));
            }
        }
    }

    /// The host picks a game in the lobby's list.
    pub(crate) fn mp_pick(&mut self, key: String) {
        self.ui.mp.lobby_key = Some(key.clone());
        self.mp_request("mp_pick", obj([("key", key.clone().into())]), MPending::Pick(key));
    }

    fn mp_picked(&mut self, key: &str, answer: &Json) {
        let mp = &mut self.ui.mp;
        if answer.get("refused").bool() {
            mp.drawn_game = None;           // the next snapshot shows the room's game again
            if !mp.popup {
                mp.lobby_key = None;        // the pane offers it again
            }
            if answer.get("stale").bool() {
                let title = mp.game(key).map_or(String::new(), |game| game.title.clone());
                let text = self.ui.strings.f("mp_pick_stale_ask", &[("title", title.into())]);
                self.mp_question(text, MAct::Stale(key.to_string()));
            } else {
                let text = self.ui.tr(if answer.get("gone").bool() { "mp_pick_gone" } else { "mp_pick_refused" });
                self.ui.mp.note(text);
            }
            return;
        }
        let forced = answer.get("forced");
        mp.forced = (!forced.is_null() && forced.opt_str() != Some("")).then(|| (key.to_string(), forced.clone()));
    }

    fn mp_publish(&mut self) {
        let publish = &self.ui.mp.publish;
        let fields = obj([("on", publish.on.into()), ("public", publish.public.into()), ("watch", publish.watch.into()),
                          ("ping", publish.ping.clone().into())]);
        self.mp_send("publish", fields);
    }

    fn mp_reconvert(&mut self, standard: Option<String>, key: Option<String>, repick: bool) {
        if self.ui.converting {
            self.mp_reconvert_now(standard, key, repick);           // joins the line: not asked about
        } else if self.can_reconvert() {
            self.ask_firmware(crate::firmware_app::Start::Room { standard, key, repick });
        }
    }

    pub(crate) fn mp_reconvert_now(&mut self, standard: Option<String>, key: Option<String>, repick: bool) {
        let mut fields = vec![("repick".to_string(), Json::Bool(repick))];
        if let Some(standard) = standard {
            fields.push(("standard".into(), standard.into()));
        }
        if let Some(key) = &key {
            fields.push(("key".into(), key.clone().into()));
        }
        self.mp_request("mp_reconvert", Json::Obj(fields), MPending::Reconvert(key));
    }

    // --- nearby -----------------------------------------------------------------------------------------------------------

    fn mp_search(&mut self) {
        if self.ui.mp.near_searching {
            return;
        }
        self.ui.mp.near_searching = true;
        if self.ui.mp.call_number == 0 {
            self.ui.mp.near_status = (self.ui.tr("mp_nearby_searching"), Tone::Muted);
        }
        self.mp_request("nearby_search", Json::Obj(Vec::new()), MPending::Search);
    }

    fn mp_call(&mut self) {
        let Some(dialog) = self.ui.mp.call_dialog.take() else { return };
        let key = if dialog.hosting { dialog.game.clone() } else { None };
        if dialog.hosting && key.is_none() {
            self.ui.mp.call_dialog = Some(dialog);
            return;
        }
        let name = self.ui.mp.player_name(&self.ui.strings, dialog.hosting);
        self.ui.mp.call_name = dialog.name.clone();
        self.ui.mp.near_status = (self.ui.strings.f("mp_call_ringing", &[("name", dialog.name.clone().into())]), Tone::Muted);
        let mut fields = vec![("address".to_string(), Json::from(dialog.address.clone())), ("name".into(), name.into())];
        if let Some(key) = key {
            fields.push(("key".into(), key.into()));
        }
        self.mp_request("nearby_call", Json::Obj(fields), MPending::Call);
    }

    fn mp_call_state(&mut self, event: &Json) {
        let mp = &self.ui.mp;
        if event.get("number").num() as i64 != mp.call_number {
            return;                          // an older call's news
        }
        let state = event.get("state").opt_num().map(|n| n as i64);
        let last = event.get("final").bool();
        let key = match state {
            Some(0) => "mp_call_ringing",
            Some(1) => "mp_call_opening",
            Some(2) => "mp_call_refused",
            Some(3) => "mp_call_busy",
            Some(4) => "mp_call_preparing",
            Some(5) => "mp_call_no_game",
            _ => "mp_call_none",
        };
        if last {
            self.ui.mp.call_number = 0;
            if state == Some(1) {
                if let Some(text) = event.get("invitation").opt_str() {
                    self.mp_join_invitation(text.to_string());
                    return;
                }
                if self.ui.mp.role.is_some() {
                    return;                  // a HOST call: the guest came in, the room has done its work
                }
            }
        }
        let name = self.ui.mp.call_name.clone();
        self.ui.mp.near_status = (self.ui.strings.f(key, &[("name", name.into())]), Tone::Muted);
    }

    /// An accepted call (or a HOST call this PC said yes to): join its room as a pasted invitation would.
    fn mp_join_invitation(&mut self, text: String) {
        if self.ui.mp.role.is_some() {
            return;
        }
        self.mp_front();
        let mp = &mut self.ui.mp;
        mp.internet = false;
        mp.join_by_key = true;
        mp.invite = text;
        self.mp_show(Page::Join);
        self.mp_join();
    }

    fn mp_call_question(&mut self, event: &Json) {
        let id = event.get("call").num() as i64;
        let strings = &self.ui.strings;
        let values = [("name", event.get("name").str().into()), ("pc", event.get("pc").str().into()),
                      ("address", event.get("address").str().into()), ("game", event.get("game").str().into())];
        let key = if event.get("kind").str() == "host" { "mp_call_ask_host" } else { "mp_call_ask" };
        let text = strings.f(key, &values);
        // no is the default: the question comes when another PC chooses, and a key pressed then must not let it in
        let choices = vec![
            Choice { label: strings.t("dialog_no"), note: String::new(), primary: true, action: Action::Mp(MAct::CallAnswer(id, false)) },
            Choice { label: strings.t("dialog_yes"), note: String::new(), primary: false, action: Action::Mp(MAct::CallAnswer(id, true)) },
        ];
        let dialog = Dialog::new(strings.t("mp_call_title"), text, choices, Action::Mp(MAct::CallAnswer(id, false)));
        self.ui.overlay = Some(Overlay::Dialog(dialog));
    }

    fn mp_call_answered(&mut self, id: i64, answer: &Json) {
        if answer.get("gone").bool() {
            return;
        }
        if let Some(key) = answer.get("notice").opt_str() {
            let text = self.ui.tr(key);
            self.ui.overlay = Some(Overlay::Dialog(Dialog::message(self.ui.tr("mp_call_title"), text, self.ui.tr("dialog_ok"))));
            return;
        }
        if let Some(name) = answer.get("wait").opt_str() {
            // a PC invites this one: its room is joined as soon as it comes
            let name = name.to_string();
            self.mp_open(None, false);
            let mp = &mut self.ui.mp;
            mp.internet = false;
            mp.join_by_key = true;
            mp.join_status = (self.ui.strings.f("mp_call_waiting_room", &[("name", name.into())]), Tone::Gold);
            self.mp_show(Page::Join);
            return;
        }
        if let Some(key) = answer.get("open").opt_str() {
            // a PC asks to join the game chosen here: the room opens by itself, handed over once open
            let (key, address, name) = (key.to_string(), answer.get("address").str().to_string(), answer.get("name").str().to_string());
            self.mp_front();
            self.ui.mp.internet = false;
            self.mp_choose_game(&key);
            self.mp_choose_address(&address);
            self.mp_show(Page::Host);
            let ok = self.mp_open_room();
            self.mp_send("mp_call_opening", obj([("call", Json::Num(id as f64)), ("ok", ok.into())]));
            if ok {
                self.ui.mp.host_status = (self.ui.strings.f("mp_call_open_room", &[("name", name.into())]), Tone::Gold);
            }
        }
    }

    /// The PC called to host said yes: this PC's Local room opens, on the network of the call.
    fn mp_nearby_host(&mut self, event: &Json) {
        if self.ui.mp.role.is_some() {
            return;                          // a room is open or opening here already: it is the one handed over
        }
        let key = event.get("key").str().to_string();
        let address = event.get("address").str().to_string();
        self.mp_front();
        self.ui.mp.internet = false;
        self.mp_choose_game(&key);
        self.mp_choose_address(&address);
        self.mp_show(Page::Host);
        if !self.mp_open_room() {
            self.mp_send("nearby_cancel", Json::Obj(Vec::new()));   // it could not open (its page says why): the call ends
        }
    }

    // --- online -----------------------------------------------------------------------------------------------------------

    fn mp_online_question(&mut self, event: &Json) {
        let id = event.get("call").num() as i64;
        let strings = &self.ui.strings;
        let name = Words { strings, systems: &self.ui.systems }.online_name(event.get("name").str());
        let text = strings.f("mp_online_ask_play", &[("name", name.into())]);
        let answer = |choice| Action::Mp(MAct::OnlineAnswer(id, choice));
        let choices = vec![
            Choice { label: strings.t("mp_online_refuse_block"), note: String::new(), primary: false, action: answer("block") },
            Choice { label: strings.t("mp_online_refuse"), note: String::new(), primary: false, action: answer("refuse") },
            Choice { label: strings.t("mp_online_accept"), note: String::new(), primary: true, action: answer("accept") },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new(strings.t("mp_title"), text, choices, answer("refuse"))));
    }

    // --- the converter's answers and events -------------------------------------------------------------------------------

    pub(crate) fn mp_answer(&mut self, pending: MPending, answer: &Json, error: Option<String>) {
        if let Some(error) = error {
            match pending {
                // the services name a sentence of the window (a bad invitation, an address off the network), or say what failed
                MPending::Host | MPending::Join => self.mp_failed(&self.ui.tr(&error), &self.ui.log_tr(&error), "", false, if matches!(pending, MPending::Host) { "host" } else { "guest" }),
                MPending::Visible => {
                    self.ui.visible = false;
                }
                MPending::Search => self.ui.mp.near_searching = false,
                _ => {}
            }
            return;
        }
        match pending {
            MPending::Open => {
                let mp = &mut self.ui.mp;
                mp.internet_ready = answer.get("internet").bool();
                mp.internet_warning = answer.get("internet_warning").bool();
                if mp.name.is_empty() {
                    mp.name = answer.get("name").str().to_string();
                }
                mp.auto_ready = answer.get("auto_ready").bool();
                mp.default_port = answer.get("port").display().trim_matches('"').to_string();
                mp.examples = (answer.get("example").str().to_string(), answer.get("example_code").str().to_string());
                mp.friends = answer.get("friends").arr().iter().map(|f| f.str().to_string()).collect();
                if mp.page == Page::Nearby {
                    self.mp_search();
                }
            }
            MPending::Addresses => self.mp_addresses(answer.get("addresses")),
            MPending::Host => {
                if let Some(key) = answer.get("error").opt_str() {
                    let text = self.ui.strings.f("mp_room_failed", &[("detail", self.ui.tr(key).into())]);
                    self.mp_said(&self.ui.log_f("mp_room_failed", &[("detail", self.ui.log_tr(key).into())]));
                    let mp = &mut self.ui.mp;
                    mp.role = None;
                    mp.host_status = (text, Tone::Error);
                    self.mp_send("nearby_cancel", Json::Obj(Vec::new()));
                }
            }
            MPending::Join => {
                if let Some(key) = answer.get("error").opt_str() {
                    let text = self.ui.tr(key);
                    self.mp_said(&self.ui.log_tr(key));
                    let mp = &mut self.ui.mp;
                    mp.role = None;
                    mp.join_status = (text, Tone::Error);
                    if mp.invite.trim().to_uppercase().starts_with("RR2") && mp.page == Page::Join && mp.flow.state == "accepted" {
                        mp.invite.clear();   // the join did not start: an accepted room's key does not stay in the field
                    }
                }
            }
            MPending::Parse => {
                let mp = &mut self.ui.mp;
                if answer.get("bad").bool() {
                    mp.join_status = (self.ui.strings.t("mp_bad_invitation"), Tone::Error);
                } else if !answer.get("address").is_null() {
                    mp.join_address = answer.get("address").str().to_string();
                    mp.join_port = answer.get("port").display();
                    mp.join_code = answer.get("code").str().to_string();
                    mp.join_status = (String::new(), Tone::Muted);
                } else if mp.join_status.1 == Tone::Error {
                    mp.join_status = (String::new(), Tone::Muted);
                }
            }
            MPending::Pick(key) => self.mp_picked(&key, answer),
            MPending::Launch => {
                if answer.get("refused").bool() {
                    let text = self.ui.tr("mp_launch_refused");
                    self.ui.mp.note(text);
                }
            }
            MPending::Search => {
                let mp = &mut self.ui.mp;
                mp.near_searching = false;
                mp.near = answer.get("found").arr().iter().map(|n| crate::mp::Near {
                    address: n.get("address").str().to_string(), name: n.get("name").str().to_string(), state: n.get("state").num() as i64,
                    machine: n.get("machine").str().to_string(), taken: n.get("taken").num() as i64, seats: n.get("seats").num() as i64,
                }).collect();
                if mp.call_number == 0 {
                    let text = if mp.near.is_empty() { self.ui.strings.t("mp_nearby_none") } else { String::new() };
                    mp.near_status = (text, Tone::Muted);
                }
            }
            MPending::Add => {
                let mp = &mut self.ui.mp;
                if let Some(key) = answer.get("error").opt_str() {
                    mp.near_status = (self.ui.strings.t(key), Tone::Error);
                } else {
                    mp.friends = answer.get("friends").arr().iter().map(|f| f.str().to_string()).collect();
                    mp.friend.clear();
                    self.mp_search();
                }
            }
            MPending::Call => self.ui.mp.call_number = answer.get("number").num() as i64,
            MPending::Visible => {
                self.ui.visible = answer.get("on").bool();
                if !self.ui.visible {
                    let ok = self.ui.tr("dialog_ok");
                    self.ui.overlay = Some(Overlay::Dialog(Dialog::message(self.ui.tr("mp_visible"), self.ui.tr("mp_visible_failed"), ok)));
                }
            }
            MPending::CallAnswer(id) => self.mp_call_answered(id, answer),
            MPending::Reconvert(key) => {
                if answer.get("started").bool() {
                    if let Some(title) = key.as_deref().and_then(|key| self.ui.mp.game(key)).filter(|g| g.stale).map(|g| g.title.clone()) {
                        let text = self.ui.strings.f("mp_stale_reconverting", &[("title", title.into())]);
                        self.ui.mp.note(text);
                    }
                    if let Some(room) = &mut self.ui.mp.room {
                        room.reconverting = true;
                    }
                    self.ui.mp.forced = None;
                }
            }
            MPending::Paste => {
                let text: String = answer.get("text").str().split_whitespace().collect::<Vec<_>>().join(" ");
                let mp = &mut self.ui.mp;
                if text.is_empty() {
                    mp.join_status = (self.ui.strings.t("mp_clipboard_empty"), Tone::Error);
                    return;
                }
                mp.invite = text;
                mp.editing = Some(Editing::new(Field::Invite.key(), &mp.invite));
                self.mp_invite_changed();
            }
            MPending::PasteField(field) => {
                let pasted: String = answer.get("text").str().trim().chars().filter(|c| !c.is_control()).collect();
                let mp = &mut self.ui.mp;
                if let Some(mut edit) = mp.editing.take().filter(|edit| edit.key == field.key()) {
                    let mut text = mp.text(field).to_string();
                    edit.insert(&mut text, &pasted);
                    let limit = Mp::limit(field);
                    if text.chars().count() <= limit {
                        *mp.text_mut(field) = text;
                    }
                    mp.editing = Some(edit);
                    self.mp_field_changed(field);
                }
            }
        }
    }

    /// An event of the room, « Visible » or the online list; false when it is not one of the window's.
    pub(crate) fn mp_event(&mut self, name: &str, event: &Json) -> bool {
        match name {
            "nearby_count" => self.ui.nearby_count = event.get("count").num().max(0.0) as usize,
            "mp_call" => self.mp_call_question(event),
            "mp_call_notice" => {
                let text = self.ui.strings.f(event.get("key").str(), &[("name", event.get("name").str().into())]);
                self.ui.overlay = Some(Overlay::Dialog(Dialog::message(self.ui.tr("mp_call_title"), text, self.ui.tr("dialog_ok"))));
            }
            _ if !self.ui.mp.open => return name.starts_with("mp_") || name.starts_with("online_") || name.starts_with("nearby_"),
            "mp_games" => self.mp_games(event),
            "mp_room" => self.mp_room(event),
            "mp_link" => {
                let (link, turn) = read_link(event);
                self.ui.mp.link = link;
                self.ui.mp.turn = turn;
            }
            "mp_failed" => {
                if self.ui.mp.role.is_some() {
                    self.mp_failed(event.get("detail").str(), event.get("detail").str(), event.get("code").str(), event.get("gone").bool(), event.get("role").str());
                }
            }
            "mp_picked" => {
                let key = event.get("key").str().to_string();
                if event.get("again").bool() && !event.get("refused").bool() {
                    self.ui.mp.lobby_key = Some(key.clone());       // the host's copy changed on this PC (under another name, maybe)
                }
                self.mp_picked(&key, event);
            }
            "mp_reconverted" => {
                if let Some(room) = &mut self.ui.mp.room {
                    room.reconverting = false;
                }
                if event.get("stale").bool() {
                    let key = event.get("key").str();
                    if let Some(game) = self.ui.mp.games.iter_mut().find(|g| g.key == key) {
                        game.stale = false;
                    }
                }
            }
            "mp_publish" => {
                let publish = &mut self.ui.mp.publish;
                publish.reason = event.get("reason").str().to_string();
                publish.state = event.get("state").str().to_string();
                publish.code = event.get("code").str().to_string();
                publish.listed = event.get("listed").bool();
            }
            "mp_nearby_join" => self.mp_join_invitation(event.get("invitation").str().to_string()),
            "mp_call_status" => self.ui.mp.join_status = (self.ui.tr(event.get("key").str()), Tone::Muted),
            "nearby_call" => self.mp_call_state(event),
            "mp_nearby_host" => self.mp_nearby_host(event),
            "mp_nearby_closed" => {
                let mp = &mut self.ui.mp;
                mp.role = None;
                mp.reset_room();
                self.mp_show(Page::Nearby);
            }
            "online_list" => self.ui.mp.online = read_online(event),
            "online_flow" => {
                let flow = &mut self.ui.mp.flow;
                flow.state = event.get("state").str().to_string();
                flow.reason = event.get("reason").str().to_string();
                flow.last = event.get("last").str().to_string();
                flow.host = event.get("host").str().to_string();
            }
            "online_accepted" => {
                // an accepted ask: the room is joined as a pasted key would be
                if self.ui.mp.role.is_none() {
                    self.mp_front();
                    let mp = &mut self.ui.mp;
                    mp.internet = true;
                    mp.confirmed = true;
                    mp.join_by_key = true;
                    mp.invite = event.get("key").str().to_string();
                    self.mp_show(Page::Join);
                    self.mp_join();
                }
            }
            "online_question" => self.mp_online_question(event),
            _ => return false,
        }
        true
    }

    pub(crate) fn mp_act(&mut self, act: MAct) {
        match act {
            MAct::Picked(index) => self.mp_list_picked(index),
            MAct::Leave(page) => {
                self.mp_leave();
                self.mp_show(page);
            }
            MAct::Close => self.mp_close(),
            MAct::Update => {
                self.mp_close();
                self.download_update();
            }
            MAct::CloseApp => {
                self.mp_close();
                self.ui.wall.quit = true;   // the window's close goes on at the next idle moment, asked no more
            }
            MAct::Stale(key) => self.mp_reconvert(None, Some(key), false),
            MAct::CallAnswer(id, yes) => self.mp_request("mp_call_answer", obj([("call", Json::Num(id as f64)), ("yes", yes.into())]),
                                                          MPending::CallAnswer(id)),
            MAct::OnlineAnswer(id, choice) => self.mp_send("online_answer", obj([("call", Json::Num(id as f64)), ("choice", choice.into())])),
            MAct::Kick(guest, name) => self.mp_send("mp_kick", obj([("guest", Json::Num(guest as f64)), ("name", name.into())])),
            MAct::Block(guest) => self.mp_send("online_block", obj([("guest", Json::Num(guest as f64))])),
        }
    }

    // --- lists ------------------------------------------------------------------------------------------------------------

    /// Open, as a click would, the list under the pointer (the wheel changes its value: wheel_pick.rs). False when none is there.
    pub(crate) fn mp_open_list_at(&mut self, x: i32, y: i32) -> bool {
        let Some((rect, hit)) = self.mp_hit_at(x, y) else { return false };
        match list_of(&hit) {
            Some(list) => {
                self.mp_list(list, rect);
                matches!(self.ui.overlay, Some(Overlay::Dropdown(_)))
            }
            None => false,
        }
    }

    fn mp_list(&mut self, list: List, anchor: Rect) {
        let mp = &self.ui.mp;
        let words = Words { strings: &self.ui.strings, systems: &self.ui.systems };
        let (entries, keys, chosen): (Vec<String>, Vec<String>, Option<String>) = match list {
            List::HostConsole | List::LobbyConsole | List::CallConsole => {
                let current = match list {
                    List::HostConsole => mp.host_console.clone(),
                    List::LobbyConsole => mp.lobby_console.clone(),
                    _ => mp.call_dialog.as_ref().map_or(String::new(), |d| d.console.clone()),
                };
                (mp.consoles.iter().map(|s| words.console(s)).collect(), mp.consoles.clone(), Some(current))
            }
            List::HostGame | List::LobbyGame | List::CallGame => {
                let (system, current) = match list {
                    List::HostGame => (mp.host_console.clone(), mp.host_game.clone()),
                    List::LobbyGame => (mp.lobby_console.clone(), mp.lobby_key.clone()),
                    _ => mp.call_dialog.as_ref().map_or((String::new(), None), |d| (d.console.clone(), d.game.clone())),
                };
                let games: Vec<&MpGame> = mp.games_of(&system).collect();
                (games.iter().map(|g| words.game_label(g)).collect(), games.iter().map(|g| g.key.clone()).collect(), current)
            }
            List::Address => (mp.addresses.iter().map(|a| words.address(a)).collect(), mp.addresses.iter().map(|a| a.address.clone()).collect(),
                              mp.addresses.get(mp.address).map(|a| a.address.clone())),
            List::HostSharing | List::LobbySharing => {
                let machine = if list == List::HostSharing { mp.host_choice().map(|game| game.system.clone()) }
                              else { mp.room.as_ref().and_then(|room| room.game.as_ref()).map(|game| game.machine.clone()) };
                let shared = machine.is_some_and(|machine| shared_only(&self.ui.systems, &machine));
                let keys: Vec<String> = SHARINGS.iter().filter(|mode| !(shared && **mode == "per_player")).map(|mode| mode.to_string()).collect();
                let current = if list == List::HostSharing { crate::mp_pane::opening_sharing(mp, &words) }
                              else { mp.room.as_ref().map_or(String::new(), |room| room.sharing.clone()) };
                (keys.iter().map(|mode| words.t(&format!("mp_sharing_{mode}"))).collect(), keys, Some(current))
            }
            List::OnlineConsole => {
                let mut names = vec![words.t("mp_online_console_all")];
                let consoles = crate::mp_draw::online_consoles(mp, &words);
                names.extend(consoles.iter().cloned());
                let mut keys = vec![String::new()];
                keys.extend(consoles);
                (names, keys, Some(mp.online_console.clone()))
            }
        };
        if entries.is_empty() {
            return;
        }
        let selected = chosen.and_then(|chosen| keys.iter().position(|key| *key == chosen)).unwrap_or(usize::MAX);
        self.ui.mp.picking = Some((list, keys));
        self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(anchor, entries, selected.min(usize::MAX), |index| Action::Mp(MAct::Picked(index)))));
    }

    fn mp_list_picked(&mut self, index: usize) {
        let Some((list, keys)) = self.ui.mp.picking.take() else { return };
        let Some(key) = keys.get(index).cloned() else { return };
        let mp = &mut self.ui.mp;
        match list {
            List::HostConsole => {
                let first = mp.games_of(&key).next().map(|g| g.key.clone());
                if let Some(first) = first {
                    self.mp_choose_game(&first);
                }
            }
            List::HostGame => self.mp_choose_game(&key),
            List::Address => {
                mp.address = index;
                mp.address_auto = false;
            }
            List::LobbyConsole => {
                // the console stays while the host looks for one of its games: nothing is picked yet
                mp.lobby_console = key;
            }
            List::LobbyGame => self.mp_pick(key),
            List::OnlineConsole => mp.online_console = key,
            List::HostSharing => mp.sharing = key,
            List::LobbySharing => {
                if let Some(index) = SHARINGS.iter().position(|mode| *mode == key) {
                    self.mp_press(Hit::LobbySharing(index));
                }
            }
            List::CallConsole => {
                let first = mp.games_of(&key).next().map(|g| g.key.clone());
                if let Some(dialog) = &mut mp.call_dialog {
                    dialog.console = key;
                    dialog.game = first;
                }
            }
            List::CallGame => {
                if let Some(dialog) = &mut mp.call_dialog {
                    dialog.game = Some(key);
                }
            }
        }
    }

    // --- the pointer and the keys -----------------------------------------------------------------------------------------

    fn mp_hit_at(&self, x: i32, y: i32) -> Option<(Rect, Hit)> {
        let hits = &self.ui.mp.hits;
        // the last drawn is on top; a scrolling area's catch-all is first in the list
        hits.iter().rev().find(|(rect, hit)| rect.contains(x, y) && !matches!(hit, Hit::Scroll(_))).copied()
    }

    pub(crate) fn mp_hover(&mut self, x: i32, y: i32) -> bool {
        let hit = self.mp_hit_at(x, y).map(|(_, hit)| hit);
        let field = matches!(hit, Some(Hit::Field(_)));
        if let Some(window) = &self.window {
            window.set_cursor(if field { winit::window::CursorIcon::Text }
                              else if hit.is_some() { winit::window::CursorIcon::Pointer } else { winit::window::CursorIcon::Default });
        }
        if hit != self.ui.mp.hover || self.ui.mp.pad.is_some() {
            self.ui.mp.hover = hit;
            self.ui.mp.pad = None;
            return true;
        }
        false
    }

    /// The pad in a room: the directions go from one button to the nearest that way (the members', Ready or Launch, the invitation,
    /// Leave), A presses it, B goes back to the list. Every other control of the room stays the mouse's and the keyboard's.
    pub(crate) fn mp_pad(&mut self, button: &str, dx: i32, dy: i32) {
        let mp = &mut self.ui.mp;
        let now = mp.pad.and_then(|pad| mp.buttons.iter().find(|(_, hit, _)| *hit == pad).map(|(rect, hit, _)| (*rect, *hit)));
        match button {
            "a" => {
                if let Some((_, hit)) = now {
                    self.mp_press(hit);
                }
            }
            "b" => mp.pad = None,
            "move" => match now {
                None => mp.pad = mp.buttons.iter().min_by_key(|(rect, _, _)| (rect.y, rect.x)).map(|(_, hit, _)| *hit),
                Some((from, _)) => mp.pad = nearest(from, &mp.buttons, dx, dy).or(mp.pad),
            },
            _ => {}
        }
        if button == "move" {
            self.ui.mp.pad_in_view();
        }
        self.redraw();
    }

    pub(crate) fn mp_wheel(&mut self, lines: i32) {
        let (x, y) = self.mouse;
        let step = (24.0 * self.scale) as i32;
        if let Some(area) = self.ui.mp.area_at(x, y) {
            self.ui.mp.scroll_by(area, -lines * step);
        }
    }

    pub(crate) fn mp_release(&mut self) {
        let pressed = self.ui.mp.pressed.take();
        if pressed.is_some() && pressed == self.ui.mp.hover {
            if let Some(hit) = pressed {
                self.mp_press(hit);
            }
        }
    }

    pub(crate) fn mp_pressed(&mut self, x: i32, y: i32) {
        let Some((rect, hit)) = self.mp_hit_at(x, y) else {
            self.ui.mp.editing = None;
            // a click outside the window's frame (and no dialog over it) is nothing: the window stays modal
            return;
        };
        match hit {
            Hit::Field(field) => {
                let text = self.ui.mp.text(field).to_string();
                let mut edit = self.ui.mp.editing.take().filter(|edit| edit.key == field.key()).unwrap_or_else(|| Editing::new(field.key(), &text));
                let secret = field == Field::JoinCode && !self.ui.mp.join_code_shown;
                let mono = !matches!(field, Field::Name | Field::Chat);
                let s = crate::paint::Scale(self.scale);
                let style = if mono { Style::mono(s.pt(10.0)) } else { Style::ui(s.pt(10.0)) };
                let shown = crate::form::shown_text(&text, secret);
                if let Some(measure) = self.text.as_mut() {
                    edit.place(&text, &shown, x - rect.x - crate::form::field_pad(s, self.ui.modern()), measure, style, self.mods.shift_key());
                }
                self.ui.mp.editing = Some(edit);
            }
            Hit::Bar(area) => {
                self.mouse = (x, y);
                self.bar_pressed(crate::bars::Whose::Multi(area));
            }
            _ => {
                self.ui.mp.editing = None;
                // a list opens at once; a button acts when released over it
                match list_of(&hit) {
                    Some(list) => self.mp_list(list, rect),
                    None => self.ui.mp.pressed = Some(hit),
                }
            }
        }
    }

    fn mp_press(&mut self, hit: Hit) {
        if self.multi_press(hit) {
            return;
        }
        let mp = &mut self.ui.mp;
        match hit {
            Hit::Chip => {
                if let Some(role) = mp.role.clone() {
                    let key = if role == "host" { "mp_ask_leave_host" } else { "mp_ask_leave" };
                    self.mp_question(self.ui.tr(key), MAct::Leave(Page::Entry));
                } else {
                    self.mp_send("nearby_cancel", Json::Obj(Vec::new()));
                    self.mp_show(Page::Entry);
                }
            }
            Hit::Close => self.mp_ask_close(),
            Hit::Back => {
                match mp.page {
                    Page::Nearby => {
                        mp.call_number = 0;
                        self.mp_send("nearby_cancel", Json::Obj(Vec::new()));
                    }
                    Page::Join | Page::Host if mp.role.is_some() => self.mp_leave(),
                    _ => {}
                }
                self.mp_show(Page::Entry);
            }
            Hit::ModeLocal => {
                mp.internet = false;
                mp.publish.wanted = false;
            }
            Hit::ModeInternet if mp.internet_ready => mp.internet = true,
            Hit::WarnOk => mp.confirmed = true,
            Hit::WarnStay => mp.internet = false,
            Hit::Choice(0) => self.mp_show(Page::Host),
            Hit::Choice(1) => self.mp_show(Page::Join),
            Hit::Choice(2) => {
                self.mp_show(Page::Nearby);
                self.mp_search();
            }
            Hit::Choice(3) => self.mp_show(Page::Online),
            Hit::OnlineCreate if mp.internet => {
                mp.publish.wanted = true;
                self.mp_show(Page::Host);
            }
            Hit::Sharing(index) => mp.sharing = SHARINGS[index].into(),
            Hit::PublicFold => mp.public_open = !mp.public_open,
            Hit::OpenRoom => {
                self.mp_open_room();
            }
            Hit::JoinBy(by_key) => mp.join_by_key = by_key,
            Hit::Paste => self.mp_request("clipboard_get", Json::Obj(Vec::new()), MPending::Paste),
            Hit::ShowCode => mp.join_code_shown = !mp.join_code_shown,
            Hit::Join => self.mp_join(),
            Hit::FirewallOpen => self.mp_send("mp_firewall", Json::Obj(Vec::new())),
            Hit::NearCall(index) => {
                let Some(near) = mp.near.get(index).cloned() else { return };
                let hostable = mp.role.is_none() && !mp.games.is_empty();
                let console = if mp.host_console.is_empty() { mp.consoles.first().cloned().unwrap_or_default() } else { mp.host_console.clone() };
                let game = mp.host_choice().map(|g| g.key.clone()).or_else(|| mp.games_of(&console).next().map(|g| g.key.clone()));
                mp.call_dialog = Some(CallDialog { address: near.address, name: near.name, hosting: hostable, console, game });
            }
            Hit::NearAdd => {
                let text = mp.friend.trim().to_string();
                if !text.is_empty() {
                    self.mp_request("nearby_add", obj([("address", text.into())]), MPending::Add);
                }
            }
            Hit::NearSearch => self.mp_search(),
            Hit::OnlineMine => mp.online_mine = !mp.online_mine,
            Hit::OnlineAsk(index) | Hit::OnlineWatch(index) => {
                let Some(room) = mp.online.rooms.get(index) else { return };
                let role = if matches!(hit, Hit::OnlineAsk(_)) { "play" } else { "watch" };
                let fields = obj([("room", room.room.clone().into()), ("role", role.into())]);
                self.mp_send("online_ask", fields);
            }
            Hit::OnlineTry => self.mp_send("online_retry", Json::Obj(Vec::new())),
            Hit::OnlineCancel => self.mp_send("online_cancel", Json::Obj(Vec::new())),
            Hit::LobbySharing(index) => {
                let mode = SHARINGS[index];
                if let Some(room) = &mut mp.room {
                    room.sharing = mode.into();
                }
                self.mp_send("mp_sharing", obj([("mode", mode.into())]));
            }
            Hit::Gun(index) => self.mp_send("mp_gun", obj([("mode", crate::mp::GUN_MODES[index].into())])),
            Hit::Round => {
                let words = Words { strings: &self.ui.strings, systems: &self.ui.systems };
                let state = round_state(&self.ui.mp, &words);
                if !state.look.pressable() {
                    return;
                }
                if self.ui.mp.host() {
                    let keep = keep_open_offered(&self.ui.mp) && self.ui.mp.keep_open;
                    self.mp_request("mp_launch", obj([("keep_open", keep.into())]), MPending::Launch);
                } else {
                    let on = !(state.look == Look::Green);
                    self.ui.mp.ready = on;
                    // his own « not ready » holds for this pick; his own « ready » lets go of it
                    self.ui.mp.ready_held = if on { None } else { self.ui.mp.room.as_ref().map(|room| room.selection) };
                    self.mp_send("mp_ready", obj([("on", on.into())]));
                }
            }
            Hit::Fix => {
                let words = Words { strings: &self.ui.strings, systems: &self.ui.systems };
                let standard = self.ui.mp.mine().cloned().and_then(|mine| fix_choice(&self.ui.mp, &words, &mine));
                if standard.is_some() || mend_offered(&self.ui.mp, &words) {
                    self.mp_reconvert(standard, None, false);           // without one, the converter takes what the host's has
                }
            }
            Hit::ForcedFix => {
                if let Some((key, _)) = mp.forced.clone() {
                    self.mp_reconvert(None, Some(key), true);
                }
            }
            Hit::AutoReady => {
                mp.auto_ready = !mp.auto_ready;
                let on = mp.auto_ready;
                if on {
                    (mp.auto_readied, mp.ready_held) = (None, None);
                }
                self.mp_send("mp_auto_ready", obj([("on", on.into())]));
                // ticked in a lobby with a pick this PC has: ready now
                if on {
                    if let (Some(mine), Some(room)) = (self.ui.mp.mine().cloned(), self.ui.mp.room.clone()) {
                        if room.phase == "lobby" && room.game.is_some() && mine.check == "same" && !mine.ready {
                            let moment = (room.selection, room.back.as_ref().map_or(String::new(), |(id, _)| id.clone()));
                            self.ui.mp.auto_readied = Some(moment);
                            self.ui.mp.ready = true;
                            self.mp_send("mp_ready", obj([("on", true.into())]));
                        }
                    }
                }
            }
            Hit::KeepOpen => mp.keep_open = !mp.keep_open,
            Hit::AskPlay => self.mp_send("mp_ask", obj([("want", "play".into())])),
            Hit::AskWatch => self.mp_send("mp_ask", obj([("want", "watch".into())])),
            Hit::Leave => {
                let key = if mp.host() { "mp_ask_leave_host" } else { "mp_ask_leave" };
                self.mp_question(self.ui.tr(key), MAct::Leave(Page::Entry));
            }
            Hit::Copy => {
                let text = mp.room.as_ref().map_or(String::new(), |room| room.invitation.clone());
                self.mp_send("clipboard_set", obj([("text", text.into())]));
            }
            Hit::Details => mp.details_open = !mp.details_open,
            Hit::SeatUp(guest) | Hit::SeatDown(guest) => {
                let seat = mp.room.as_ref().and_then(|room| room.players.iter().find(|p| p.guest == guest)).map_or(0, |p| p.seat);
                let target = if matches!(hit, Hit::SeatUp(_)) { seat - 1 } else { seat + 1 };
                self.mp_send("mp_move", obj([("guest", Json::Num(guest as f64)), ("seat", Json::Num(target as f64))]));
            }
            Hit::LetIn(guest) => self.mp_send("mp_let_in", obj([("guest", Json::Num(guest as f64))])),
            Hit::LetWatch(guest) => self.mp_send("mp_let_watch", obj([("guest", Json::Num(guest as f64))])),
            Hit::InvitePlay(guest) => self.mp_send("mp_invite_play", obj([("guest", Json::Num(guest as f64))])),
            Hit::Kick(guest) => {
                let Some(player) = self.ui.mp.room.as_ref().and_then(|room| room.players.iter().find(|p| p.guest == guest)) else { return };
                self.ui.overlay = Some(Overlay::Dialog(kick_question(&self.ui, player)));
            }
            Hit::Block(guest) => {
                let name = mp.room.as_ref().and_then(|room| room.players.iter().find(|p| p.guest == guest)).map_or(String::new(), |p| p.name.clone());
                let text = self.ui.strings.f("mp_online_block_confirm", &[("name", name.into())]);
                self.mp_question(text, MAct::Block(guest));
            }
            Hit::Give(seat) => self.mp_send("mp_give", obj([("seat", Json::Num(seat as f64))])),
            Hit::ShareSwitch => {
                let turns = mp.turn.as_ref().is_some_and(|turn| matches!(turn.sharing.as_str(), "turns" | "2"));
                self.mp_send("mp_share", obj([("mode", (if turns { "everyone" } else { "turns" }).into())]));
            }
            Hit::Send => self.mp_say(),
            Hit::Publish => {
                mp.publish.on = !mp.publish.on;
                self.mp_publish();
            }
            Hit::PublishKind(public) => {
                mp.publish.public = public;
                self.mp_publish();
            }
            Hit::PublishWatch => {
                mp.publish.watch = !mp.publish.watch;
                self.mp_publish();
            }
            Hit::DetailsClose => mp.details_open = false,
            Hit::CodeShow => mp.code_shown = !mp.code_shown,
            Hit::CodeCopy => {
                let code = mp.room.as_ref().map_or(String::new(), |room| room.code.clone());
                self.mp_send("clipboard_set", obj([("text", code.into())]));
            }
            Hit::ManualFold => mp.manual_open = !mp.manual_open,
            Hit::UseTyped => {
                let text = mp.typed_live.trim().to_string();
                if !text.is_empty() {
                    self.mp_send("mp_public", obj([("text", text.into())]));
                }
            }
            Hit::HelpFold => mp.help_open = !mp.help_open,
            Hit::CallRole(hosting) => {
                let hostable = mp.role.is_none() && !mp.games.is_empty();
                if let Some(dialog) = &mut mp.call_dialog {
                    dialog.hosting = hosting && hostable;
                }
            }
            Hit::CallGo => self.mp_call(),
            Hit::CallBack => mp.call_dialog = None,
            _ => {}
        }
    }

    fn mp_say(&mut self) {
        let text: String = self.ui.mp.chat_entry.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(crate::mp::CHAT_MAX).collect();
        if !text.is_empty() && self.ui.mp.role.is_some() {
            self.mp_send("mp_say", obj([("text", text.into())]));
            self.ui.mp.chat_entry.clear();
            if let Some(edit) = &mut self.ui.mp.editing {
                edit.cursor = 0;
                edit.anchor = 0;
            }
        }
    }

    /// A field's text changed: what follows from it at once.
    fn mp_field_changed(&mut self, field: Field) {
        match field {
            Field::Invite => self.mp_invite_changed(),
            Field::Ping => self.mp_publish(),
            _ => {}
        }
    }

    /// Enter in a field: its page's button.
    fn mp_field_done(&mut self, field: Field) {
        match field {
            Field::Chat => self.mp_say(),
            Field::Friend => self.mp_press(Hit::NearAdd),
            Field::Invite | Field::JoinAddress | Field::JoinPort | Field::JoinCode => self.mp_join(),
            Field::TypedLive => self.mp_press(Hit::UseTyped),
            Field::Name | Field::Port | Field::Public if self.ui.mp.page == Page::Host => {
                self.mp_open_room();
            }
            Field::Name if self.ui.mp.page == Page::Join => self.mp_join(),
            Field::Name if self.ui.mp.page == Page::Entry => self.ui.mp.editing = None,
            _ => {}
        }
    }

    pub(crate) fn mp_key(&mut self, key: &Key, typed: Option<&str>) {
        let control = self.mods.control_key() || self.mods.super_key();
        let shift = self.mods.shift_key();
        if let Some(mut edit) = self.ui.mp.editing.take() {
            if let Some(field) = Field::from_key(&edit.key) {
                let secret = field == Field::JoinCode && !self.ui.mp.join_code_shown;
                let mut text = self.ui.mp.text(field).to_string();
                let result = edit.key(&mut text, key, typed, control, shift, secret);
                match result {
                    Edit::Done => {
                        if matches!(key, Key::Named(NamedKey::Escape)) {
                            return;     // Escape leaves the field
                        }
                        self.ui.mp.editing = Some(edit);
                        self.mp_field_done(field);
                        return;
                    }
                    Edit::Next(forward) => {
                        self.mp_next_field(field, forward);
                        return;
                    }
                    Edit::Changed => {
                        let fits = text.chars().count() <= Mp::limit(field);
                        let digits = !matches!(field, Field::Port | Field::JoinPort | Field::Ping) || text.chars().all(|c| c.is_ascii_digit());
                        if fits && digits {
                            *self.ui.mp.text_mut(field) = text;
                            self.ui.mp.editing = Some(edit);
                            self.mp_field_changed(field);
                            return;
                        }
                        let before = self.ui.mp.text(field).to_string();
                        edit = Editing::new(field.key(), &before);
                    }
                    Edit::Paste => self.mp_request("clipboard_get", Json::Obj(Vec::new()), MPending::PasteField(field)),
                    Edit::Copy(chosen) => {
                        *self.ui.mp.text_mut(field) = text;
                        self.mp_send("clipboard_set", obj([("text", chosen.into())]));
                    }
                    Edit::Moved | Edit::Nothing => {}
                }
                self.ui.mp.editing = Some(edit);
                return;
            }
        }
        match key {
            Key::Named(NamedKey::Escape) => {
                let mp = &mut self.ui.mp;
                if mp.call_dialog.is_some() {
                    mp.call_dialog = None;
                } else if mp.details_open {
                    mp.details_open = false;
                } else {
                    self.mp_ask_close();
                }
            }
            Key::Named(NamedKey::Tab) => {
                if let Some(&(field, _)) = self.ui.mp.fields.first() {
                    let text = self.ui.mp.text(field).to_string();
                    self.ui.mp.editing = Some(Editing::new(field.key(), &text));
                }
            }
            Key::Named(NamedKey::Enter) if self.ui.mp.call_dialog.is_some() => self.mp_call(),
            Key::Named(NamedKey::PageDown) | Key::Named(NamedKey::PageUp) => {
                let area = if self.ui.mp.page == Page::Lobby { Area::Chat } else { Area::Page };
                let page = self.ui.mp.extent.get(&area).map_or(0, |(room, _)| room.h * 9 / 10);
                let by = if matches!(key, Key::Named(NamedKey::PageDown)) { page } else { -page };
                self.ui.mp.scroll_by(area, by);
            }
            _ => {}
        }
    }

    /// Tab: the next field the page drew (Shift+Tab the one before).
    fn mp_next_field(&mut self, field: Field, forward: bool) {
        let fields: Vec<Field> = self.ui.mp.fields.iter().map(|(field, _)| *field).collect();
        let Some(at) = fields.iter().position(|known| *known == field) else { return };
        let next = if forward { (at + 1) % fields.len() } else { (at + fields.len() - 1) % fields.len() };
        let text = self.ui.mp.text(fields[next]).to_string();
        let mut edit = Editing::new(fields[next].key(), &text);
        edit.anchor = 0;
        self.ui.mp.editing = Some(edit);
    }

    /// The next moment the window must do something on its own: the host's page reads the addresses again.
    pub(crate) fn mp_tick(&mut self) -> Option<Instant> {
        self.multi_tick();
        let mp = &self.ui.mp;
        let hosting = mp.page == Page::Host || mp.page == Page::Entry && !mp.popup;
        if !self.ui.mp_shown() || !hosting || mp.role.is_some() || !mp.loaded {
            return None;
        }
        let due = mp.addresses_at.map_or(Instant::now(), |at| at + ADDRESSES_EVERY);
        if due <= Instant::now() {
            self.ui.mp.addresses_at = Some(Instant::now());
            self.mp_request("mp_addresses", Json::Obj(Vec::new()), MPending::Addresses);
            return Some(Instant::now() + ADDRESSES_EVERY);
        }
        Some(due)
    }

    /// The window came back to the front: a firewall read as blocking is read again.
    pub(crate) fn mp_focus(&mut self) {
        if self.ui.mp.open && self.ui.mp.host() {
            self.mp_send("mp_focus", Json::Obj(Vec::new()));
        }
    }
}

/// Why a room ended, in the words of `strings` (the window's own, or the log's English).
fn mp_failure_text(strings: &crate::i18n::Strings, detail: &str, code: &str, gone: bool, was_in: bool, host: bool) -> String {
    let reason = if code == "too_far" {
        strings.f("mp_error_too_far", &[("ping", (if detail.chars().all(|c| c.is_ascii_digit()) && !detail.is_empty() { detail } else { "?" }).into())])
    } else if !code.is_empty() && strings.has(&format!("mp_error_{code}")) {
        strings.t(&format!("mp_error_{code}"))
    } else if !detail.is_empty() {
        detail.to_string()
    } else {
        strings.t("mp_error_other")
    };
    if gone && code == "closed" {
        strings.t("mp_host_closed_room")
    } else if gone || was_in {
        strings.f("mp_room_lost", &[("detail", reason.into())])
    } else {
        strings.f(if host { "mp_room_failed" } else { "mp_join_failed" }, &[("detail", reason.into())])
    }
}

/// A question of a room: No, chosen, or Yes.
fn question(ui: &Ui, text: String, yes: MAct) -> Dialog {
    let choices = vec![
        Choice { label: ui.tr("dialog_no"), note: String::new(), primary: true, action: Action::None },
        Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: false, action: Action::Mp(yes) },
    ];
    Dialog::new(ui.tr("mp_title"), text, choices, Action::None)
}

/// Before a member is removed: who, and that the match ends with them when they play.
pub(crate) fn kick_question(ui: &Ui, player: &Player) -> Dialog {
    let plays = player.in_match && player.role != "watching";
    let text = ui.strings.f(if plays { "mp_kick_confirm_match" } else { "mp_kick_confirm" }, &[("name", player.name.clone().into())]);
    question(ui, text, MAct::Kick(player.guest, player.name.clone()))
}

/// The buttons of a room the pad goes to.
pub(crate) fn pad_takes(hit: &Hit) -> bool {
    matches!(hit, Hit::Round | Hit::Leave | Hit::Copy | Hit::SeatUp(_) | Hit::SeatDown(_) | Hit::LetIn(_) | Hit::LetWatch(_)
                  | Hit::InvitePlay(_) | Hit::Block(_) | Hit::Kick(_) | Hit::Give(_))
}

/// The button nearest to `from` towards (dx, dy): how far that way, and twice how far aside.
fn nearest(from: Rect, buttons: &[(Rect, Hit, Vec<Area>)], dx: i32, dy: i32) -> Option<Hit> {
    let (x, y) = from.centre();
    buttons.iter().filter_map(|(rect, hit, _)| {
        let (cx, cy) = rect.centre();
        let (ahead, aside) = if dx != 0 { ((cx - x) * dx.signum(), (cy - y).abs()) } else { ((cy - y) * dy.signum(), (cx - x).abs()) };
        // sideways means the same line: a button above or below it is not « to the right »
        (ahead > 0 && (dx == 0 || ahead >= aside)).then_some((ahead + 2 * aside, *hit))
    }).min_by_key(|(far, _)| *far).map(|(_, hit)| hit)
}

/// The list a click on `hit` opens, if it is one of the window's dropdowns.
fn list_of(hit: &Hit) -> Option<List> {
    Some(match hit {
        Hit::HostConsole => List::HostConsole,
        Hit::HostGame => List::HostGame,
        Hit::Address => List::Address,
        Hit::LobbyConsole => List::LobbyConsole,
        Hit::LobbyGame => List::LobbyGame,
        Hit::OnlineConsole => List::OnlineConsole,
        Hit::HostSharing => List::HostSharing,
        Hit::LobbySharingList => List::LobbySharing,
        Hit::CallConsole => List::CallConsole,
        Hit::CallGame => List::CallGame,
        _ => return None,
    })
}
