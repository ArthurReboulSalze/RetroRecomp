//! The Multiplayer window's state (multiplayer_view.py and its parts): its pages (where to play, host, join, the PCs nearby,
//! the online games, the room), their fields, the room as the converter last said it (ui_bridge_multiplayer.mp_snapshot), the
//! chat, « Visible », and every sentence the window says about them. The room itself (its worker, the network, the online
//! list) is the converter's; drawing is mp_draw.rs and mp_lobby.rs, actions mp_app.rs.

use crate::form::Editing;
use crate::gfx::Rect;
use crate::i18n::{Arg, Strings};
use crate::json::Json;
use crate::model::System;
use crate::theme::Rgb;
use std::collections::HashMap;

pub const SHARINGS: [&str; 3] = ["per_player", "everyone", "turns"];
pub const GUN_MODES: [&str; 3] = ["turns", "gun_and_pad", "two_guns"];
pub const CHECKS: [&str; 8] = ["none", "asking", "same", "other", "missing", "failed", "no_report", "rebuilt"];
/// A guest with one of these cannot be ready.
pub const BLOCKING: [&str; 5] = ["other", "missing", "failed", "no_report", "rebuilt"];
pub const BACKS: [&str; 12] = ["ended", "game_closed", "pipe_lost", "left", "seat_left", "seat_silent", "host_closed", "desync",
                               "boot_mismatch", "error", "launch_failed", "relaunch"];
pub const NOTICES: [&str; 14] = ["chat_too_fast", "bad_text", "busy", "bad_pick", "wrong_key_attempts", "firewall_blocked",
                                "firewall_ok", "ping_refused", "udp_closed", "ipv4_only", "ipv6_changed", "ipv6_lost", "ipv6_refused",
                                "typed_refused"];
pub const ERRORS: [&str; 7] = ["launch_error", "launch_slow", "launch_failed", "launch_refused", "lobby_error", "late_listed", "late_machine"];
/// Watching from the online list is off (retrorecomp/multiplayer_services.py, LIST_WATCHING: change both together): the publish
/// card does not show its box.
pub const LIST_WATCHING: bool = false;
pub const REASONS: [(&str, &str); 7] = [("converter version", "mp_reason_converter"), ("engine", "mp_reason_engine"),
                                        ("options", "mp_reason_options"), ("learned paths", "mp_reason_paths"),
                                        ("firmware", "mp_reason_firmware"), ("identity rules", "mp_reason_rules"),
                                        ("no simulation identity", "mp_reason_old")];
pub const FIREWALL_CAUSES: [&str; 7] = ["block_all", "block_rule", "profile", "remote", "no_rule", "no_profile", "firewalld"];
/// The rooms' usual port, the one the installer's rule opens (netplay/invitation.py DEFAULT_PORT).
pub const USUAL_PORT: i64 = 24611;

/// Whether the installer's rule would let the guests of a closed room in: it opens the usual port on private networks only.
pub fn installer_opens(cause: &str, network: &str, port: i64) -> bool {
    cause == "no_rule" && network == "private" && port == USUAL_PORT
}
pub const PATHS: [&str; 3] = ["lan", "ipv4", "ipv6"];
pub const CHAT_MAX: usize = 80;
pub const NAME_MAX: usize = 16;
pub const SEAT_COLOURS: [Rgb; 4] = [0xd4a737, 0x5aa9e6, 0x45c565, 0xd77fd0];
/// Nearby: what the answering PC is doing, and a call's states (netplay/nearby.py).
pub const NEAR_FREE: i64 = 0;
pub const NEAR_MATCH: i64 = 2;

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub enum Page {
    #[default]
    Entry,
    Host,
    Join,
    Nearby,
    Online,
    Lobby,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Field {
    Name,
    Port,
    Public,
    Invite,
    JoinAddress,
    JoinPort,
    JoinCode,
    Chat,
    Friend,
    Ping,
    TypedLive,
}

impl Field {
    pub fn key(self) -> String {
        format!("{self:?}")
    }
    pub fn from_key(key: &str) -> Option<Field> {
        use Field::*;
        [Name, Port, Public, Invite, JoinAddress, JoinPort, JoinCode, Chat, Friend, Ping, TypedLive].into_iter().find(|f| f.key() == key)
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub enum Tone {
    #[default]
    Muted,
    Error,
    Gold,
    Green,
}

/// The areas of the window that scroll on their own.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Area {
    Page,
    LobbyLeft,
    LobbyRight,
    Chat,
    Seats,
    List,
}

#[derive(Clone, Debug, Default)]
pub struct MpGame {
    pub key: String,
    pub title: String,
    pub system: String,
    pub stale: bool,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Address {
    pub address: String,
    pub adapter: String,
    pub kind: String,
}

#[derive(Clone, Debug, Default)]
pub struct Differ {
    pub label: String,
    pub label_is_key: bool,
    pub name: String,
    pub here: Json,
    pub there: Json,
}

#[derive(Clone, Debug, Default)]
pub struct Player {
    pub seat: i64,
    pub guest: i64,
    pub name: String,
    pub ready: bool,
    pub check: String,
    pub role: String,
    pub asked: String,
    pub in_match: bool,
    pub reasons: Vec<String>,
    pub differs: Vec<Differ>,
}

#[derive(Clone, Debug, Default)]
pub struct GameInfo {
    pub title: String,
    pub machine: String,
    pub gun_mode: String,
    pub gun_choices: Vec<String>,
    pub gun_note: String,
}

#[derive(Clone, Debug, Default)]
pub struct Late {
    pub vacant: i64,
    pub watchers: i64,
    pub notes: Vec<i64>,
    pub free: i64,
    pub offered: bool,
    pub most_watchers: i64,
}

/// The room as the converter's last snapshot said it.
#[derive(Clone, Debug, Default)]
pub struct Room {
    pub room: String,
    pub phase: String,
    pub me: Option<i64>,
    pub seats_max: i64,
    pub starting: bool,             // the host: its own game was started for a launch and has not answered yet
    pub sharing: String,
    pub selection: i64,
    pub players: Vec<Player>,
    pub game: Option<GameInfo>,
    pub address: Option<(String, i64)>,
    pub back: Option<(String, String)>,
    pub internet: bool,
    pub invitation: String,
    pub code: String,
    pub public: Option<String>,
    pub reach: Option<String>,
    /// The same over IPv6: this PC's own address, when the room listens on it too.
    pub public6: Option<String>,
    pub reach6: Option<String>,
    pub firewall: Option<String>,
    pub firewall_cause: String,
    pub firewall_network: String,
    pub listed: Vec<i64>,
    pub refused: Option<String>,
    pub late: Late,
    pub own_entry: bool,
    pub reconverting: bool,
    /// The picked game in this PC's conversion line: « waiting », « running » or nothing.
    pub converting: String,
    /// Who makes this guest's copy the host's version again: « me », « host », « update » or nobody (ui_bridge_room_games.mend).
    pub mend: String,
}

#[derive(Clone, Debug, Default)]
pub struct Link {
    pub tier: Option<String>,
    pub prediction: Option<f64>,
    pub delay: Option<f64>,
    pub slow: Option<f64>,
    pub path: Option<String>,
}

#[derive(Clone, Debug, Default)]
pub struct Turn {
    pub sharing: String,
    pub holder: Option<i64>,
    pub names: Vec<String>,
}

/// A line of the chat: a player's (its name in gold), or a note of the room (muted).
#[derive(Clone, Debug)]
pub struct ChatLine {
    pub name: Option<String>,
    pub text: String,
}

#[derive(Clone, Debug, Default)]
pub struct Publish {
    pub on: bool,
    pub public: bool,
    pub watch: bool,
    pub ping: String,
    pub reason: String,
    pub state: String,
    pub code: String,
    pub listed: bool,
    /// Opened from « Create »: the box is ticked once the room can be listed.
    pub wanted: bool,
}

#[derive(Clone, Debug, Default)]
pub struct Near {
    pub address: String,
    pub name: String,
    pub state: i64,
    pub machine: String,
    pub taken: i64,
    pub seats: i64,
}

#[derive(Clone, Debug, Default)]
pub struct OnlineRoom {
    pub room: String,
    pub system: String,
    pub game: String,
    pub seats: i64,
    pub taken: i64,
    pub mode: String,
    pub host: String,
    pub state: String,
    pub public: bool,
    pub ping: Option<i64>,
    pub watching: i64,
    pub spectators: i64,
    pub age: f64,
    pub play: bool,
    pub watch: bool,
    pub mine: bool,
}

#[derive(Clone, Debug, Default)]
pub struct OnlineList {
    pub rooms: Vec<OnlineRoom>,
    pub loaded: bool,
    pub closed: bool,
    pub stopped: bool,
    pub last: String,
    pub newer: bool,
    pub paused: bool,
    pub stale: bool,
}

#[derive(Clone, Debug, Default)]
pub struct Flow {
    pub state: String,
    pub reason: String,
    pub last: String,
    pub host: String,
}

/// The call dialog of the Nearby page: host one of this PC's games, or join the called PC.
#[derive(Clone, Debug, Default)]
pub struct CallDialog {
    pub address: String,
    pub name: String,
    pub hosting: bool,
    pub console: String,
    pub game: Option<String>,
}

#[derive(Default)]
pub struct Mp {
    /// How long the conversion line has run, as its clock says it (« 0:24 »).
    pub line_time: String,
    /// The converter's side is open: the games, the addresses, a room.
    pub open: bool,
    /// Shown over the front-end as a window of its own, rather than in the Play view's pane (mp_pane.rs).
    pub popup: bool,
    /// The converter was told the online list is on screen.
    pub online_shown: bool,
    pub page: Page,
    /// Local or Internet, as chosen on the first page (Local at every opening).
    pub internet: bool,
    pub internet_ready: bool,
    pub internet_warning: bool,
    pub confirmed: bool,
    pub loaded: bool,
    pub games: Vec<MpGame>,
    /// The consoles that have a game, by name (their ids).
    pub consoles: Vec<String>,
    pub addresses: Vec<Address>,
    pub address: usize,
    pub address_auto: bool,
    pub addresses_at: Option<std::time::Instant>,
    pub examples: (String, String),
    pub default_port: String,
    // the host's page
    pub host_console: String,
    pub host_game: Option<String>,
    /// The game the converter was told to offer a PC nearby.
    pub told: Option<String>,
    pub sharing: String,
    pub name: String,
    pub port: String,
    pub public_open: bool,
    pub typed_public: String,
    pub host_status: (String, Tone),
    /// An inventory key chosen before the window opened (Compiled Games, the front-end).
    pub first_pick: Option<String>,
    // the join page
    pub join_by_key: bool,
    pub invite: String,
    pub join_address: String,
    pub join_port: String,
    pub join_code: String,
    pub join_code_shown: bool,
    pub join_status: (String, Tone),
    pub firewall_note: bool,
    // the room
    pub role: Option<String>,
    pub room_internet: bool,
    pub room: Option<Room>,
    pub chat: Vec<ChatLine>,
    pub chat_entry: String,
    pub ready: bool,
    pub auto_ready: bool,
    pub auto_readied: Option<(i64, String)>,
    /// The pick for which the guest himself said « not ready »: nothing readies him again for that one, until he says ready or the host picks again.
    pub ready_held: Option<i64>,
    pub keep_open: bool,
    pub lobby_console: String,
    /// The game the host last picked in the lobby (its inventory key).
    pub lobby_key: Option<String>,
    pub drawn_game: Option<(String, String)>,
    pub sharing_moved: Option<String>,
    pub forced: Option<(String, Json)>,
    pub link: Link,
    pub turn: Option<Turn>,
    pub publish: Publish,
    pub details_open: bool,
    pub code_shown: bool,
    pub help_open: bool,
    pub manual_open: bool,
    pub typed_live: String,
    // nearby
    pub near: Vec<Near>,
    pub near_searching: bool,
    pub near_status: (String, Tone),
    pub friend: String,
    pub friends: Vec<String>,
    pub call_number: i64,
    pub call_name: String,
    pub call_dialog: Option<CallDialog>,
    // online
    pub online: OnlineList,
    pub flow: Flow,
    pub online_mine: bool,
    pub online_console: String,
    // the window's own widgets
    /// The list open over the window, and the key of each of its entries.
    pub picking: Option<(crate::mp_app::List, Vec<String>)>,
    pub editing: Option<Editing>,
    pub hits: Vec<(Rect, Hit)>,
    pub hover: Option<Hit>,
    pub pressed: Option<Hit>,
    /// The button of the room the pad is on (mp_app.rs, mp_pad); the mouse moving takes it away.
    pub pad: Option<Hit>,
    /// The buttons it goes to, where they are whether or not their area shows them, and the areas they scroll in, the innermost first.
    pub buttons: Vec<(Rect, Hit, Vec<Area>)>,
    pub scroll: HashMap<Area, i32>,
    /// What each scrolling area showed last: its room and its content's height.
    pub extent: HashMap<Area, (Rect, i32)>,
    pub frame: Rect,
    pub fields: Vec<(Field, Rect)>,
}

/// What can be pointed at in the window.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Hit {
    Field(Field),
    Chip,
    Close,
    /// The pane's cross: it folds, the room stays.
    Fold,
    Back,
    ModeLocal,
    ModeInternet,
    WarnOk,
    WarnStay,
    Choice(usize),
    OnlineCreate,
    HostConsole,
    HostGame,
    HostSharing,
    Sharing(usize),
    Address,
    PublicFold,
    OpenRoom,
    JoinBy(bool),
    Paste,
    ShowCode,
    Join,
    FirewallOpen,
    NearCall(usize),
    NearAdd,
    NearSearch,
    OnlineMine,
    OnlineConsole,
    OnlineAsk(usize),
    OnlineWatch(usize),
    OnlineTry,
    OnlineCancel,
    LobbyConsole,
    LobbyGame,
    LobbySharing(usize),
    LobbySharingList,
    /// The host's room goes to the game selected in the list.
    LobbySwitch,
    Gun(usize),
    Round,
    Fix,
    AutoReady,
    KeepOpen,
    AskPlay,
    AskWatch,
    Leave,
    Copy,
    Details,
    SeatUp(i64),
    SeatDown(i64),
    LetIn(i64),
    LetWatch(i64),
    InvitePlay(i64),
    Block(i64),
    Kick(i64),
    Give(i64),
    ShareSwitch,
    ForcedFix,
    Send,
    Publish,
    PublishKind(bool),
    PublishWatch,
    DetailsClose,
    CodeShow,
    CodeCopy,
    ManualFold,
    UseTyped,
    HelpFold,
    CallRole(bool),
    CallConsole,
    CallGame,
    CallGo,
    CallBack,
    Bar(Area),
    Scroll(Area),
}

// --- reading the converter's events ---------------------------------------------------------------------------------------

fn opt_text(value: &Json) -> Option<String> {
    value.opt_str().map(str::to_string).filter(|text| !text.is_empty())
}

fn int(value: &Json) -> i64 {
    value.num() as i64
}

pub fn read_room(event: &Json) -> Room {
    let players = event.get("players").arr().iter().map(|p| Player {
        seat: int(p.get("seat")), guest: int(p.get("guest")), name: p.get("name").str().to_string(), ready: p.get("ready").bool(),
        check: p.get("check").str().to_string(), role: p.get("role").opt_str().unwrap_or("none").to_string(),
        asked: p.get("asked").opt_str().unwrap_or("none").to_string(), in_match: p.get("in_match").bool(),
        reasons: p.get("reasons").arr().iter().map(|r| r.str().to_string()).collect(),
        differs: p.get("differs").arr().iter().map(|d| Differ {
            label: d.get("label").str().to_string(), label_is_key: d.get("label_is_key").bool(), name: d.get("name").str().to_string(),
            here: d.get("here").clone(), there: d.get("there").clone(),
        }).collect(),
    }).collect();
    let game = event.get("game");
    let game = (!game.is_null()).then(|| GameInfo {
        title: game.get("title").str().to_string(), machine: game.get("machine").str().to_string(),
        gun_mode: game.get("gun_mode").opt_str().unwrap_or("none").to_string(),
        gun_choices: game.get("gun_choices").arr().iter().map(|c| c.str().to_string()).collect(),
        gun_note: game.get("gun_note").str().to_string(),
    });
    let address = event.get("address").arr();
    let back = event.get("back");
    let late = event.get("late");
    Room {
        room: event.get("room").str().to_string(), phase: event.get("phase").opt_str().unwrap_or("lobby").to_string(),
        me: event.get("me").opt_num().map(|n| n as i64), seats_max: int(event.get("seats_max")), starting: event.get("starting").bool(),
        sharing: event.get("sharing").str().to_string(), selection: int(event.get("selection")), players, game,
        address: (address.len() == 2).then(|| (address[0].str().to_string(), int(&address[1]))),
        back: (!back.is_null()).then(|| (back.get("match_id").display(), back.get("reason").str().to_string())),
        internet: event.get("internet").bool(), invitation: event.get("invitation").str().to_string(),
        code: event.get("code").str().to_string(), public: opt_text(event.get("public")), reach: opt_text(event.get("reach")),
        public6: opt_text(event.get("public6")), reach6: opt_text(event.get("reach6")),
        firewall: opt_text(event.get("firewall")), firewall_cause: event.get("firewall_cause").str().to_string(),
        firewall_network: event.get("firewall_network").str().to_string(),
        listed: event.get("listed").arr().iter().map(int).collect(), refused: opt_text(event.get("refused")),
        late: Late {
            vacant: int(late.get("vacant")), watchers: int(late.get("watchers")), notes: late.get("notes").arr().iter().map(int).collect(),
            free: int(late.get("free")), offered: late.get("offered").bool(), most_watchers: int(late.get("most_watchers")),
        },
        own_entry: event.get("own_entry").bool(), reconverting: event.get("reconverting").bool(),
        converting: event.get("converting").str().to_string(), mend: event.get("mend").str().to_string(),
    }
}

pub fn read_link(event: &Json) -> (Link, Option<Turn>) {
    let link = event.get("link");
    let turn = event.get("turn");
    (Link {
        tier: opt_text(link.get("tier")), prediction: link.get("prediction").opt_num(), delay: link.get("delay").opt_num(),
        slow: link.get("slow").opt_num().filter(|frames| *frames != 0.0), path: opt_text(link.get("path")),
    }, (!turn.is_null()).then(|| Turn {
        sharing: turn.get("sharing").display().trim_matches('"').to_string(), holder: turn.get("holder").opt_num().map(|n| n as i64),
        names: turn.get("names").arr().iter().map(|n| n.str().to_string()).collect(),
    }))
}

pub fn read_online(event: &Json) -> OnlineList {
    OnlineList {
        rooms: event.get("rooms").arr().iter().map(|r| OnlineRoom {
            room: r.get("room").display().trim_matches('"').to_string(), system: r.get("system").str().to_string(),
            game: r.get("game").str().to_string(), seats: int(r.get("seats")), taken: int(r.get("taken")),
            mode: r.get("mode").str().to_string(), host: r.get("host").str().to_string(), state: r.get("state").str().to_string(),
            public: r.get("public").bool(), ping: r.get("ping").opt_num().map(|n| n as i64), watching: int(r.get("watching")),
            spectators: int(r.get("spectators")), age: r.get("age").num(), play: r.get("play").bool(), watch: r.get("watch").bool(),
            mine: r.get("mine").bool(),
        }).collect(),
        loaded: event.get("loaded").bool(), closed: event.get("closed").bool(), stopped: event.get("stopped").bool(),
        last: event.get("last").str().to_string(), newer: event.get("newer").bool(), paused: event.get("paused").bool(),
        stale: event.get("stale").bool(),
    }
}

// --- the state's own rules ------------------------------------------------------------------------------------------------

/// A setting's value as the player reads it: Auto, yes / no in words, a short word in capitals.
pub fn option_value(strings: &Strings, value: &Json) -> String {
    match value {
        Json::Null => strings.t("mp_value_auto"),
        Json::Str(text) if text == "auto" => strings.t("mp_value_auto"),
        Json::Bool(on) => strings.t(if *on { "front_end_yes" } else { "front_end_no" }),
        Json::Str(text) if text.chars().count() <= 5 => text.to_uppercase(),
        Json::Str(text) => text.clone(),
        other => other.display(),
    }
}

/// (shared, link proven) of a machine: a handheld plays « one console per player » through its link cable only.
pub fn handheld(systems: &HashMap<String, System>, machine: &str) -> (bool, bool) {
    systems.get(machine).map_or((false, false), |system| system.handheld)
}

pub fn shared_only(systems: &HashMap<String, System>, machine: &str) -> bool {
    let (shared, link) = handheld(systems, machine);
    shared && !link
}

impl Mp {
    pub fn game(&self, key: &str) -> Option<&MpGame> {
        self.games.iter().find(|game| game.key == key)
    }

    pub fn games_of<'a>(&'a self, system: &'a str) -> impl Iterator<Item = &'a MpGame> + 'a {
        self.games.iter().filter(move |game| game.system == system)
    }

    /// The game the front-end's window offers to host: the one asked for, else the one already chosen, else the first.
    pub fn game_to_host(&self) -> Option<String> {
        [&self.first_pick, &self.host_game].into_iter().flatten().find(|key| self.game(key).is_some()).cloned()
            .or_else(|| self.consoles.first().and_then(|system| self.games_of(system).next()).map(|game| game.key.clone()))
    }

    /// Over the front-end (`popup`) or in the pane: what each scrolling area showed was the other's.
    pub fn move_to(&mut self, popup: bool) {
        self.popup = popup;
        self.scroll.clear();
        self.extent.clear();
        self.hits.clear();
        (self.hover, self.pressed) = (None, None);
        self.chat_to_end();
    }

    /// It takes every click and key: the front-end's window, or a dialog over the pane.
    pub fn modal(&self) -> bool {
        self.open && (self.popup || self.call_dialog.is_some() || self.page == Page::Lobby && self.details_open)
    }

    pub fn host(&self) -> bool {
        self.role.as_deref() == Some("host")
    }

    /// The mode shown in the title rows' chip: the room's while one is open, else the first page's.
    pub fn shown_internet(&self) -> bool {
        if self.role.is_some() { self.room_internet } else { self.internet }
    }

    pub fn internet_ok(&self) -> bool {
        self.confirmed || !self.internet_warning
    }

    /// The first page asks the warnings first: Internet chosen and not confirmed.
    pub fn asking_warnings(&self) -> bool {
        self.internet && !self.internet_ok()
    }

    pub fn mine(&self) -> Option<&Player> {
        let room = self.room.as_ref()?;
        room.players.iter().find(|p| Some(p.guest) == room.me)
    }

    pub fn my_seat(&self) -> Option<i64> {
        if self.host() { Some(0) } else { self.mine().map(|p| p.seat) }
    }

    /// The host's game for its page and the Nearby calls: the chosen one, else the console's first.
    pub fn host_choice(&self) -> Option<&MpGame> {
        self.host_game.as_deref().and_then(|key| self.game(key)).filter(|game| game.system == self.host_console)
    }

    pub fn open_ready(&self) -> bool {
        !self.games.is_empty() && !self.addresses.is_empty() && self.role.is_none() && self.host_choice().is_some()
    }

    pub fn text(&self, field: Field) -> &str {
        match field {
            Field::Name => &self.name,
            Field::Port => &self.port,
            Field::Public => &self.typed_public,
            Field::Invite => &self.invite,
            Field::JoinAddress => &self.join_address,
            Field::JoinPort => &self.join_port,
            Field::JoinCode => &self.join_code,
            Field::Chat => &self.chat_entry,
            Field::Friend => &self.friend,
            Field::Ping => &self.publish.ping,
            Field::TypedLive => &self.typed_live,
        }
    }

    pub fn text_mut(&mut self, field: Field) -> &mut String {
        match field {
            Field::Name => &mut self.name,
            Field::Port => &mut self.port,
            Field::Public => &mut self.typed_public,
            Field::Invite => &mut self.invite,
            Field::JoinAddress => &mut self.join_address,
            Field::JoinPort => &mut self.join_port,
            Field::JoinCode => &mut self.join_code,
            Field::Chat => &mut self.chat_entry,
            Field::Friend => &mut self.friend,
            Field::Ping => &mut self.publish.ping,
            Field::TypedLive => &mut self.typed_live,
        }
    }

    /// The longest a field may be (the chat's limit is the lobby's; a name is shown in 16 characters).
    pub fn limit(field: Field) -> usize {
        match field {
            Field::Chat => CHAT_MAX,
            Field::Name => 24,
            Field::Port | Field::JoinPort | Field::Ping => 5,
            _ => 400,
        }
    }

    /// The name this PC's player goes by: the one typed, else « Host » or « Guest » in the interface's language.
    pub fn player_name(&self, strings: &Strings, hosting: bool) -> String {
        let name: String = self.name.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(NAME_MAX).collect();
        if name.is_empty() { strings.t(if hosting { "mp_default_host" } else { "mp_default_guest" }) } else { name }
    }

    /// Back to the room's start: a new room, nothing of the last one.
    pub fn reset_room(&mut self) {
        self.room = None;
        self.chat.clear();
        self.ready = false;
        self.auto_readied = None;
        self.ready_held = None;
        self.drawn_game = None;
        self.sharing_moved = None;
        self.forced = None;
        self.link = Link::default();
        self.turn = None;
        self.details_open = false;
        self.code_shown = false;
        self.help_open = false;
        self.manual_open = false;
        self.typed_live.clear();
        self.keep_open = true;
        self.publish = Publish { watch: true, wanted: self.publish.wanted, ..Publish::default() };
        self.scroll.remove(&Area::Chat);
        self.scroll.remove(&Area::LobbyLeft);
        self.scroll.remove(&Area::LobbyRight);
    }

    pub fn note(&mut self, text: String) {
        self.chat.push(ChatLine { name: None, text });
        self.chat_to_end();
    }

    pub fn chat_to_end(&mut self) {
        self.scroll.insert(Area::Chat, i32::MAX);
    }

    pub fn scroll_by(&mut self, area: Area, by: i32) {
        let most = self.extent.get(&area).map_or(0, |(view, content)| (content - view.h).max(0));
        let now = self.scroll.get(&area).copied().unwrap_or(0).min(most);
        self.scroll.insert(area, (now + by).clamp(0, most));
    }

    /// The pad's button comes in view, with half its height around it.
    pub fn pad_in_view(&mut self) {
        let Some((mut rect, _, areas)) = self.buttons.iter().find(|(_, hit, _)| Some(*hit) == self.pad).cloned() else { return };
        for area in areas {
            let Some((room, _)) = self.extent.get(&area).copied() else { continue };
            let margin = rect.h / 2;
            let by = if rect.bottom() + margin > room.bottom() { rect.bottom() + margin - room.bottom() }
                     else if rect.y - margin < room.y { rect.y - margin - room.y } else { 0 };
            let before = self.scroll.get(&area).copied().unwrap_or(0);
            self.scroll_by(area, by);
            let moved = self.scroll.get(&area).copied().unwrap_or(0) - before;
            rect.y -= moved;
            // until the next picture says it again: a second press may come first
            for (other, _, inside) in &mut self.buttons {
                if inside.contains(&area) {
                    other.y -= moved;
                }
            }
        }
    }

    /// The area under the pointer that scrolls, the innermost first.
    pub fn area_at(&self, x: i32, y: i32) -> Option<Area> {
        [Area::Seats, Area::Chat, Area::List, Area::LobbyLeft, Area::LobbyRight, Area::Page].into_iter()
            .find(|area| self.extent.get(area).is_some_and(|(view, content)| view.contains(x, y) && *content > view.h))
    }
}

// --- what the window says -------------------------------------------------------------------------------------------------

pub struct Words<'a> {
    pub strings: &'a Strings,
    pub systems: &'a HashMap<String, System>,
}

impl Words<'_> {
    /// « label: », with the colon of the player's language.
    pub fn colon(&self, label: &str) -> String {
        format!("{label}{}", self.t("label_colon"))
    }

    pub fn t(&self, key: &str) -> String {
        self.strings.t(key)
    }

    pub fn f(&self, key: &str, args: &[(&str, Arg)]) -> String {
        self.strings.f(key, args)
    }

    pub fn console(&self, system: &str) -> String {
        self.systems.get(system).map_or_else(|| system.to_string(), |system| system.name.clone())
    }

    /// A console's short name (« NES »), for the rows of a list.
    pub fn console_short(&self, system: &str) -> String {
        self.systems.get(system).map_or_else(|| system.to_string(), |system| system.label.clone())
    }

    fn label(&self, differ: &Differ) -> String {
        if differ.label_is_key && self.strings.has(&differ.label) { self.t(&differ.label) } else { differ.label.clone() }
    }

    /// « Standard vidéo : PAL ici, NTSC chez l'hôte » (a guest's own row), « … chez Lucas » (the host's row of a guest).
    pub fn differences(&self, differs: &[Differ], guest_name: Option<&str>) -> String {
        let key = if guest_name.is_some() { "mp_option_differs_guest" } else { "mp_option_differs_host" };
        differs.iter().map(|d| self.f(key, &[("option", self.label(d).into()), ("here", option_value(self.strings, &d.here).into()),
                                                ("there", option_value(self.strings, &d.there).into()),
                                                ("name", guest_name.unwrap_or("").into())]))
            .collect::<Vec<_>>().join("\n")
    }

    fn reasons(&self, reasons: &[String], skip_options: bool) -> Vec<String> {
        reasons.iter().filter(|name| !(skip_options && *name == "options"))
            .filter_map(|name| REASONS.iter().find(|(known, _)| known == name)).map(|(_, key)| self.t(key)).collect()
    }

    /// One player's check, worded from its fields; the run options that differ named instead of a bare « (options) ».
    pub fn check(&self, player: &Player, guest_name: Option<&str>) -> String {
        let differs = |name: &str| player.reasons.iter().any(|reason| reason == name);
        // converting again is of no use before the two players have the same BIOS; between two versions of the converter it is the update that
        // is missing: a game of an earlier one may not name its BIOS at all
        if player.check == "other" && differs("firmware") && !differs("converter version") {
            return self.t("mp_check_bios");
        }
        if player.check == "other" && !player.differs.is_empty() {
            let others = self.reasons(&player.reasons, true);
            let named = self.differences(&player.differs, guest_name);
            return if others.is_empty() { named } else {
                format!("{}\n{named}", self.f("mp_check_other", &[("parts", others.join(", ").into())]))
            };
        }
        if player.check == "other" {
            let names = self.reasons(&player.reasons, false);
            return if names.is_empty() { self.t("mp_check_other_plain") } else {
                self.f("mp_check_other", &[("parts", names.join(", ").into())])
            };
        }
        if CHECKS.contains(&player.check.as_str()) { self.t(&format!("mp_check_{}", player.check)) } else { String::new() }
    }

    pub fn refusal(&self, key: &str) -> String {
        if key == "system" { self.t("mp_refused_system") } else { self.f("mp_refused_setting", &[("setting", key.into())]) }
    }

    /// « 192.168.1.20   ·   Ethernet (hotspot) ».
    pub fn address(&self, address: &Address) -> String {
        let kind = match address.kind.as_str() {
            "hotspot" => Some("mp_adapter_hotspot"),
            "vpn" => Some("mp_adapter_vpn"),
            "virtual" => Some("mp_adapter_virtual"),
            _ => None,
        };
        let mut name = address.adapter.clone();
        if let Some(kind) = kind {
            name = format!("{name} ({})", self.t(kind)).trim().to_string();
        }
        if name.is_empty() { address.address.clone() } else { format!("{}   ·   {name}", address.address) }
    }

    pub fn game_label(&self, game: &MpGame) -> String {
        if game.stale { format!("{} {}", game.title, self.t("mp_game_stale_tag")) } else { game.title.clone() }
    }

    /// The link line: the delay the match applies, rollback, a slow link, and the path; with its bars' level.
    pub fn link(&self, link: &Link, has_room: bool, local: bool) -> (String, usize) {
        let frames = |value: f64| Arg::N(value);
        let (mut text, level) = if let Some(slow) = link.slow {
            (self.f("mp_link_slow", &[("frames", frames(slow))]), 1)
        } else if link.tier.as_deref() == Some("rollback") {
            (self.f("mp_link_rollback", &[("frames", frames(link.prediction.unwrap_or(0.0)))]), 3)
        } else if let (Some(_), Some(delay)) = (&link.tier, link.delay) {
            (self.f("mp_link_delay", &[("frames", frames(delay))]), if delay <= 2.0 { 4 } else if delay <= 4.0 { 3 } else { 2 })
        } else {
            (self.t("mp_link_unknown"), 0)
        };
        let path = link.path.clone().or_else(|| (has_room && local).then(|| "lan".to_string()));
        if let Some(path) = path.filter(|path| PATHS.contains(&path.as_str())) {
            text = format!("{text} · {}", self.t(&format!("mp_path_{path}")));
        }
        (text, level)
    }

    /// A Nearby row: free, its room's console and seats, or a match.
    pub fn near_row(&self, near: &Near) -> String {
        if near.state == NEAR_FREE {
            return self.t("mp_nearby_free");
        }
        let key = if near.state == NEAR_MATCH { "mp_nearby_match" } else { "mp_nearby_room" };
        let machine = if near.machine.is_empty() { "?".to_string() } else { self.console(&near.machine) };
        self.f(key, &[("machine", machine.into()), ("taken", Arg::N(near.taken as f64)), ("seats", Arg::N(near.seats as f64))])
    }

    pub fn online_name(&self, name: &str) -> String {
        if name.is_empty() { self.t("mp_online_unnamed") } else { name.to_string() }
    }

    /// The online page's status: the ask under way, the list's state.
    pub fn online_status(&self, list: &OnlineList, flow: &Flow, shown: usize, mine: bool) -> (String, Tone) {
        let host = || self.online_name(&flow.host);
        match flow.state.as_str() {
            "asking" | "waiting" => return (self.f("mp_online_waiting", &[("host", host().into())]), Tone::Gold),
            "refused" => {
                let key = match flow.reason.as_str() { "full" => "mp_online_refused_full", _ => "mp_online_refused" };
                return (self.f(key, &[("host", host().into())]), Tone::Error);
            }
            "failed" => {
                let key = match flow.last.as_str() {
                    "sign_in" => "mp_online_sign_in", "blocked" => "mp_online_blocked", "room_full" => "mp_online_room_full",
                    "watch_closed" => "mp_online_watch_closed", "room_gone" => "mp_online_gone", "unreadable" => "mp_online_unreadable",
                    "busy" => "mp_online_busy", "outdated" => "mp_online_newer", "paused" => "mp_online_paused",
                    "closed" => "mp_online_closed", _ => "mp_online_failed",
                };
                return (self.f(key, &[("host", host().into())]), Tone::Error);
            }
            "expired" => return (self.f("mp_online_expired", &[("host", host().into())]), Tone::Muted),
            "cancelled" => return (self.f("mp_online_cancelled", &[("host", host().into())]), Tone::Muted),
            _ => {}
        }
        let key = if list.closed { "mp_online_closed" } else if list.stopped {
            return (self.t("mp_online_unreachable"), Tone::Error);
        } else if !list.loaded {
            if list.last == "busy" { "mp_online_busy" } else { "mp_online_loading" }
        } else if list.newer { "mp_online_newer" } else if list.paused { "mp_online_paused" } else if list.stale { "mp_online_stale" }
        else if shown == 0 {
            if mine && !list.rooms.is_empty() { "mp_online_empty_mine" } else { "mp_online_empty" }
        } else {
            return (String::new(), Tone::Muted);
        };
        (self.t(key), Tone::Muted)
    }
}

/// A key a field's text field shows while empty: an example of what goes there.
pub fn hint(mp: &Mp, strings: &Strings, field: Field) -> String {
    let internet = mp.internet;
    match field {
        Field::Name => strings.t(if mp.page == Page::Host { "mp_default_host" } else { "mp_default_guest" }),
        Field::Port | Field::JoinPort => mp.default_port.clone(),
        Field::Public | Field::TypedLive => "203.0.113.7".into(),
        Field::Invite if internet => "RR2-7H3QK-M9XPA-2ZD4R-…".into(),
        Field::Invite => format!("{}…", mp.examples.0.chars().take(24).collect::<String>()),
        Field::JoinAddress => if internet { "203.0.113.7".into() } else { "192.168.1.20".into() },
        Field::JoinCode if internet => "7H3QK-M9XPA-2ZD4R-…".into(),
        Field::JoinCode => format!("{}…", mp.examples.1.chars().take(16).collect::<String>()),
        Field::Friend => "100.64.0.7".into(),
        Field::Ping => "150".into(),
        Field::Chat => String::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn strings() -> Strings {
        let mut strings = Strings::default();
        strings.set(HashMap::from([
            ("mp_value_auto".to_string(), "Auto".to_string()),
            ("front_end_yes".to_string(), "Yes".to_string()),
            ("mp_option_standard".to_string(), "Video standard".to_string()),
            ("mp_option_differs_host".to_string(), "{option}: {here} here, {there} at the host's".to_string()),
            ("mp_option_differs_guest".to_string(), "{option}: {here} here, {there} at {name}'s".to_string()),
            ("mp_check_other".to_string(), "Another build ({parts})".to_string()),
            ("mp_check_other_plain".to_string(), "Another build".to_string()),
            ("mp_check_bios".to_string(), "Not the same BIOS".to_string()),
            ("mp_reason_engine".to_string(), "engine".to_string()),
            ("mp_reason_converter".to_string(), "converter".to_string()),
            ("mp_reason_firmware".to_string(), "firmware".to_string()),
            ("mp_reason_options".to_string(), "options".to_string()),
            ("mp_check_same".to_string(), "Same game".to_string()),
        ]));
        strings
    }

    #[test]
    fn the_installer_is_named_only_where_its_rule_opens_the_room() {
        assert!(installer_opens("no_rule", "private", USUAL_PORT));
        assert!(!installer_opens("no_rule", "public", USUAL_PORT), "its rule is for private networks");
        assert!(!installer_opens("no_rule", "domain", USUAL_PORT));
        assert!(!installer_opens("no_rule", "", USUAL_PORT), "a hotspot without a profile");
        assert!(!installer_opens("no_rule", "private", USUAL_PORT + 1), "its rule names one port");
        assert!(!installer_opens("block_rule", "private", USUAL_PORT), "a rule that blocks wins");
    }

    #[test]
    fn a_check_names_the_options_that_differ() {
        let strings = strings();
        let systems = HashMap::new();
        let words = Words { strings: &strings, systems: &systems };
        let differ = Differ { label: "mp_option_standard".into(), label_is_key: true, name: "standard".into(),
                              here: Json::Str("pal".into()), there: Json::Str("ntsc".into()) };
        let player = Player { check: "other".into(), reasons: vec!["engine".into(), "options".into()], differs: vec![differ], ..Player::default() };
        assert_eq!(words.check(&player, None), "Another build (engine)\nVideo standard: PAL here, NTSC at the host's");
        assert_eq!(words.check(&player, Some("Lucas")), "Another build (engine)\nVideo standard: PAL here, NTSC at Lucas's");
        let bios = Player { check: "other".into(), reasons: vec!["learned paths".into(), "firmware".into()], ..Player::default() };
        assert_eq!(words.check(&bios, None), "Not the same BIOS", "converting again changes nothing before that");
        let older = Player { check: "other".into(), reasons: ["converter version", "engine", "firmware"].map(String::from).into(), ..Player::default() };
        assert_eq!(words.check(&older, None), "Another build (converter, engine, firmware)", "both may have the original: the update is what is missing");
        let plain = Player { check: "other".into(), reasons: vec!["options".into()], ..Player::default() };
        assert_eq!(words.check(&plain, None), "Another build (options)");
        assert_eq!(words.check(&Player { check: "same".into(), ..Player::default() }, None), "Same game");
        assert_eq!(option_value(&strings, &Json::Null), "Auto");
        assert_eq!(option_value(&strings, &Json::Bool(true)), "Yes");
    }

    #[test]
    fn the_host_s_button_waits_while_its_game_starts() {
        let mut strings = strings();
        strings.set(HashMap::from([("mp_launch_starting".to_string(), "Your game is starting…".to_string()),
                                   ("mp_go_note".to_string(), "Everyone is ready: your turn!".to_string())]));
        let systems = HashMap::new();
        let words = Words { strings: &strings, systems: &systems };
        let snapshot = |starting: bool| read_room(&Json::parse(&format!(r#"{{"room":"open","phase":"lobby","seats_max":2,"sharing":"per_player","starting":{starting},
            "players":[{{"seat":0,"guest":0,"name":"Arthur","check":"none"}},{{"seat":1,"guest":3,"name":"Lucas","ready":true,"check":"same"}}],
            "game":{{"title":"Alien3","machine":"sys32"}}}}"#)).unwrap());
        let mut mp = Mp { role: Some("host".into()), room: Some(snapshot(false)), ..Mp::default() };
        assert!(crate::mp_lobby::round_state(&mp, &words).look.pressable());
        mp.room = Some(snapshot(true));
        let state = crate::mp_lobby::round_state(&mp, &words);
        assert_eq!(state.caption, "Your game is starting…");
        assert!(!state.look.pressable(), "a second launch while the first one waits");
    }

    #[test]
    fn a_guest_s_other_version_is_said_plainly_with_its_button_then_its_conversion() {
        let strings = Strings::of_repository("en");
        let systems = HashMap::new();
        let words = Words { strings: &strings, systems: &systems };
        let snapshot = |check: &str, mend: &str, converting: &str| read_room(&Json::parse(&format!(r#"{{"room":"open","phase":"lobby","me":1,"seats_max":2,"own_entry":true,
            "players":[{{"seat":0,"guest":0,"name":"Arthur","check":"same"}},{{"seat":1,"guest":1,"name":"Lucas","check":"{check}","reasons":["engine"]}}],
            "mend":"{mend}","converting":"{converting}","reconverting":{},"game":{{"title":"Columns","machine":"sms"}}}}"#, !converting.is_empty())).unwrap());
        let mut mp = Mp { role: Some("guest".into()), line_time: "0:12".into(), ..Mp::default() };
        for (check, mend, converting, caption, offered) in [("other", "me", "", "Your copy is not the host's version: reconvert it.", true),
                                                            ("other", "host", "", "The host's copy is from an earlier version: the host must reconvert it.", false),
                                                            ("other", "update", "", "The host's copy is from a newer Retro-Recomp: update yours, then reconvert the game.", false),
                                                            ("other", "me", "waiting", "Your game is waiting in the conversion line.", false),
                                                            ("other", "me", "running", "Converting your game… 0:12", false)] {
            mp.room = Some(snapshot(check, mend, converting));
            let state = crate::mp_lobby::round_state(&mp, &words);
            assert_eq!((state.caption.as_str(), crate::mp_lobby::mend_offered(&mp, &words)), (caption, offered));
            assert!(!state.look.pressable());
        }
        mp.room = Some(snapshot("same", "", ""));
        assert!(crate::mp_lobby::round_state(&mp, &words).look.pressable(), "the same game: « I'm ready »");
    }

    #[test]
    fn the_room_reads_from_its_snapshot() {
        let event = Json::parse(r#"{"room":"open","phase":"lobby","me":null,"seats_max":2,"sharing":"per_player",
            "players":[{"seat":0,"guest":0,"name":"Arthur","ready":false,"check":"none","role":"none","reasons":[],"differs":[]},
                       {"seat":1,"guest":3,"name":"Lucas","ready":true,"check":"same","reasons":[],"differs":[]}],
            "game":{"title":"Contra","machine":"nes","gun_mode":"none"},"address":["192.168.1.20",9123],"internet":false,
            "invitation":"RR1-abc","code":"ABCD","late":{"vacant":0,"offered":true},"listed":[3]}"#).unwrap();
        let room = read_room(&event);
        assert_eq!(room.players.len(), 2);
        assert_eq!(room.players[1].name, "Lucas");
        assert!(room.players[1].ready);
        assert_eq!(room.address, Some(("192.168.1.20".into(), 9123)));
        assert_eq!(room.game.as_ref().unwrap().title, "Contra");
        assert!(room.late.offered);
        assert_eq!(room.listed, vec![3]);
        assert_eq!(room.me, None);
    }
}
