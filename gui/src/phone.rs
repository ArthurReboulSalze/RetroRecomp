//! « My phone » (approved by Arthur on 28 December 2026): what the converter says of the Android versions and the phones, and what the
//! window shows of it beside the card (phone_card.rs): the lines of the two right-click menus, the « For » list of the left panel, the
//! signs of the rows of both lists. The requests are phone_app.rs's. The rule: the phone fetches its games from this PC's list, the PC
//! sends nothing by itself and keeps each Android version it has made. Nothing of it shows where no game can be made for Android.

use crate::app::{Action, Ui};
use crate::band::sign;
use crate::games::Game;
use crate::gfx::Rect;
use crate::icons::Icon;
use crate::json::Json;
use crate::model::Row;
use crate::overlay::Item;
use crate::paint::Paint;
use crate::phone_app::PAct;
use crate::theme::Rgb;

/// The preference « PC + Android » of the « For » list.
pub const BOTH_KEY: &str = "convert_android";

/// A phone this PC knows; `here`: its page « My PC » is open.
#[derive(Clone, Default, Debug, PartialEq)]
pub struct Known {
    pub id: String,
    pub name: String,
    pub here: bool,
}

/// Where a game stands now on its way to the phones.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Step {
    Waiting,
    Making,
    /// The share that arrived.
    Sending(f32),
    There,
    Failed,
}

/// What happens to a game now; `key` is its machine and its dump.
#[derive(Clone, Debug, PartialEq)]
pub struct Now {
    pub key: String,
    pub title: String,
    pub system: String,
    pub step: Step,
    pub why: String,
}

/// An Android version kept on this PC; `older`: its PC game was made again since.
#[derive(Clone, Default, Debug, PartialEq)]
pub struct Copy {
    pub key: String,
    pub title: String,
    pub system: String,
    pub size: f64,
    pub older: bool,
}

/// How far the Android app's own file is.
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub enum Fetch {
    #[default]
    Before,
    /// The share that arrived.
    Running(f32),
    There,
    Failed,
}

/// The Android app's file on this PC, for the player to put on the phone (retrorecomp/android_app.py).
#[derive(Clone, Default, Debug, PartialEq)]
pub struct AppFile {
    /// Where it is, or will be.
    pub file: String,
    /// Where a phone gets it by itself: this converter's own release (the code the player scans says it).
    pub address: String,
    pub bytes: f64,
    pub fetch: Fetch,
}

impl AppFile {
    /// For the pictures and the tests: the app as a converter that has it says it, with the address its code holds.
    #[cfg(test)]
    pub fn published() -> AppFile {
        AppFile { address: "https://github.com/ArthurReboulSalze/RetroRecomp/releases/download/v1.20.0/Retro-Recomp-Android-beta.apk".into(), ..AppFile::default() }
    }

    /// Its folder and its name, whichever system's converter said them.
    fn parts(&self) -> (&str, &str) {
        self.file.rfind(['/', '\\']).map_or(("", self.file.as_str()), |at| (&self.file[..at], &self.file[at + 1..]))
    }

    /// The code a phone scans to get the app by itself: its address (none where the converter gave none, or one too long for a code).
    pub fn code(&self) -> Option<crate::qr::Code> {
        if self.address.is_empty() { None } else { crate::qr::encode(&self.address) }
    }

    pub fn folder(&self) -> String {
        self.parts().0.to_string()
    }

    pub fn name(&self) -> String {
        self.parts().1.to_string()
    }
}

#[derive(Default)]
pub struct Phone {
    /// This converter can make a phone's game: its kit is here, or can be fetched.
    pub offered: bool,
    /// The app's own file; None where it cannot be had: nothing of it shows.
    pub app: Option<AppFile>,
    /// The number of the last download of it asked for.
    pub app_asked: u32,
    /// The machines whose games run on Android.
    pub systems: Vec<String>,
    /// « For: PC + Android ».
    pub both: bool,
    /// The switch: this PC serves its games to the phones it knows.
    pub serving: bool,
    /// The last one used first.
    pub known: Vec<Known>,
    pub ready: usize,
    pub size: f64,
    /// Which side is to be updated, as a string's key; '' none.
    pub notice: String,
    pub now: Vec<Now>,
    pub copies: Vec<Copy>,
    /// `phone_work`, as the converter last said it: what is made for the phone now. None: nothing.
    pub work: Option<Json>,
    /// The theme's name and colours the converter was last told, for the phone's app to wear the same.
    pub colours_told: Option<(String, [Rgb; 12])>,
    /// `copies` are older than what the converter last said of them.
    pub stale: bool,
    /// The number was asked for by itself once in this run: a player without a phone near is not asked at every game.
    pub asked: bool,
}

impl Phone {
    /// The converter's state, whole (the answer of `phone` and of what changes it; its event).
    pub fn take(&mut self, state: &Json) {
        if state.get("known").is_null() {
            return;
        }
        let text = |value: &Json, key: &str| value.get(key).str().to_string();
        let kept = (self.ready, self.size);
        (self.serving, self.ready, self.size) = (state.get("serving").bool(), state.get("ready").num().max(0.0) as usize, state.get("size").num());
        self.notice = text(state, "notice");
        self.known = state.get("known").arr().iter().map(|one| Known { id: text(one, "id"), name: text(one, "name"), here: one.get("connected").bool() }).collect();
        self.now = state.get("games").arr().iter().filter_map(|game| {
            let step = match game.get("state").str() {
                "waiting" => Step::Waiting,
                "making" => Step::Making,
                "sending" => Step::Sending(game.get("share").num().clamp(0.0, 1.0) as f32),
                "there" => Step::There,
                "failed" => Step::Failed,
                _ => return None,
            };
            Some(Now { key: text(game, "key"), title: text(game, "title"), system: text(game, "system"), step, why: text(game, "why") })
        }).collect();
        self.stale |= kept != (self.ready, self.size);
    }

    pub fn take_copies(&mut self, answer: &Json) {
        self.copies = answer.get("copies").arr().iter().map(|copy| Copy {
            key: copy.get("key").str().into(), title: copy.get("title").str().into(), system: copy.get("system").str().into(), size: copy.get("size").num(),
            older: copy.get("older").bool(),
        }).collect();
        self.stale = false;
    }

    /// The phone the card names: the one that is here, else the last one used.
    pub fn first(&self) -> Option<&Known> {
        self.known.iter().find(|one| one.here).or(self.known.first())
    }

    pub fn here(&self) -> bool {
        self.known.iter().any(|one| one.here)
    }

    pub fn plays(&self, system: &str) -> bool {
        self.systems.iter().any(|known| known == system)
    }
}

/// The colours the phone's app draws with, by the names of the window's themes (arm64/android/app/src/Calls.java, COLOURS).
pub const COLOURS: [&str; 12] = ["background", "header", "panel", "button", "border", "subtle_border", "text", "muted", "disabled", "gold", "gold_text", "selected"];

pub fn colours(pal: &crate::theme::Palette) -> [Rgb; 12] {
    [pal.background, pal.header, pal.panel, pal.button, pal.border, pal.subtle_border, pal.text, pal.muted, pal.disabled, pal.gold, pal.gold_text, pal.selected]
}

/// « Convert for Android » for `count` games of `total`: greyed when the machine is not there yet; how many it takes when it cannot take them all.
fn convert_item(ui: &Ui, count: usize, total: usize, enabled: bool, act: PAct) -> Item {
    let label = match count {
        0 => ui.tr("phone_convert_not_yet"),
        count if count < total => ui.strings.f("phone_convert_some", &[("count", count.into()), ("total", total.into())]),
        _ => ui.tr("phone_convert"),
    };
    Item::Command { label, enabled: enabled && count > 0, action: Action::Phone(act) }
}

/// The line of the queue's menu.
pub fn queue_items(ui: &Ui, rows: &[&Row]) -> Vec<Item> {
    if !ui.phone.offered {
        return Vec::new();
    }
    let keys: Vec<String> = rows.iter().filter(|row| row.error.is_none() && ui.phone.plays(&row.system)).map(|row| row.key.clone()).collect();
    vec![convert_item(ui, keys.len(), rows.len(), ui.enabled(crate::view::Btn::Convert), PAct::ConvertRows(keys))]
}

/// Those of Compiled Games' menu: the same, greyed when every version is already there; and the way to remove them.
pub fn games_items(ui: &Ui, games: &[&Game]) -> Vec<Item> {
    if !ui.phone.offered {
        return Vec::new();
    }
    // a game made for another system than this one is made again there, not here
    let good: Vec<&&Game> = games.iter().filter(|game| ui.phone.plays(&game.system) && (game.target.is_empty() || ui.target.is_empty() || game.target == ui.target)).collect();
    let left: Vec<String> = good.iter().filter(|game| game.android != "ready").map(|game| game.key.clone()).collect();
    let mut items = vec![if !good.is_empty() && left.is_empty() {
        Item::Command { label: ui.tr("phone_convert_done"), enabled: false, action: Action::None }
    } else {
        convert_item(ui, good.len(), games.len(), !ui.stopping, PAct::Convert(left))
    }];
    let made: Vec<String> = games.iter().filter(|game| !game.android.is_empty()).map(|game| game.key.clone()).collect();
    if !made.is_empty() {
        let label = if games.len() > 1 { ui.strings.f("android_remove_some", &[("count", made.len().into())]) } else { ui.tr("android_remove") };
        items.push(Item::Command { label, enabled: true, action: Action::Phone(PAct::Remove(made)) });
    }
    items
}

// --- « For » ----------------------------------------------------------------------------------------------------------------

/// The entries of the list, and the one chosen.
pub fn formats(ui: &Ui) -> (Vec<String>, usize) {
    (vec![ui.tr("format_pc"), ui.tr("format_both")], usize::from(ui.phone.both))
}

/// Its field: the longest words first.
pub fn format_display(ui: &Ui) -> Vec<String> {
    let (entries, chosen) = formats(ui);
    let value = entries[chosen].clone();
    vec![ui.strings.f("format_shown", &[("value", value.as_str().into())]), value]
}

// --- the signs ----------------------------------------------------------------------------------------------------------------

/// Where a game stands on one device, for its sign's colour.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Stage {
    Waits,
    Runs,
    Done,
    Failed,
    /// Its machine is not on Android.
    Never,
}

/// What the Conversion column shows of a row that is not for the PC alone: a sign for each device in the colour of where it stands there,
/// then words of its own ('' the row's usual ones).
#[derive(Clone, PartialEq, Debug)]
pub struct RowWay {
    pub pc: Stage,
    pub phone: Stage,
    pub words: &'static str,
    /// The whole sentence, under the pointer, as a string's key.
    pub tip: &'static str,
}

/// None: a row for the PC alone, shown as ever.
pub fn row_way(ui: &Ui, row: &Row) -> Option<RowWay> {
    if !ui.phone.offered || row.error.is_some() {
        return None;
    }
    let pc = match row.status.as_str() {
        "created" | "created_look" | "created_experimental" | "pending_install" | "existing" | "current" => Stage::Done,
        "converting" => Stage::Runs,
        "waiting" => Stage::Waits,
        // stopped, in error, a duplicate: its own words say more, but a row marked for Android always shows it
        status if row.android => if status == "error" { Stage::Failed } else { Stage::Waits },
        _ => return None,
    };
    let fresh = pc != Stage::Done;
    if !ui.phone.plays(&row.system) {
        return (ui.phone.both && fresh).then_some(RowWay { pc, phone: Stage::Never, words: if pc == Stage::Waits { "phone_row_pc_only" } else { "" }, tip: "phone_row_pc_tip" });
    }
    let (phone, words, tip) = match row.android_state.as_str() {
        "ready" => (Stage::Done, "", "phone_row_ready_tip"),
        // « PC + Android »: its PC game is there already, the phone's is made after it
        "making" if pc == Stage::Runs => return Some(RowWay { pc: Stage::Done, phone: Stage::Runs, words: "phone_row_making", tip: "phone_row_making_tip" }),
        "making" => (Stage::Runs, "phone_state_making", ""),
        "waiting" => (Stage::Waits, if fresh { "" } else { "phone_state_waiting" }, ""),
        "failed" => (Stage::Failed, if fresh { "" } else { "phone_row_failed" }, ""),
        _ if row.android || ui.phone.both && fresh => (Stage::Waits, "", ""),
        _ => return None,
    };
    Some(RowWay { pc, phone, words, tip })
}

/// The signs and the words; `usual`: the row's own, in its own ink.
pub fn paint_way(p: &mut Paint, way: &RowWay, cell: Rect, usual: &str, words: &str, ink: Rgb) {
    let pal = p.pal;
    let colour = |stage: Stage| match stage {
        Stage::Waits => pal.muted,
        Stage::Runs => pal.gold,
        Stage::Done => pal.success,
        Stage::Failed => pal.error,
        Stage::Never => pal.disabled,
    };
    let mut x = cell.x;
    for (icon, stage) in [(Icon::SmallScreen, way.pc), (Icon::SmallPhone, way.phone)] {
        let picture = sign(icon, p.s, colour(stage));
        p.c.image(&picture, x, cell.y + (cell.h - picture.height as i32) / 2);
        x += picture.width as i32 + p.px(6.0);
    }
    x += p.px(1.0);
    let ink = match way.phone {
        _ if way.words.is_empty() || way.phone == Stage::Never => ink,
        Stage::Waits => pal.text,
        stage => colour(stage),
    };
    let style = p.ui(9.0);
    p.text_left(Rect::new(x, cell.y, cell.right() - x, cell.h), if way.words.is_empty() { usual } else { words }, style, ink);
}

/// The small phone at the end of a game's name (Compiled Games): grey, its Android version is here; gold with a « ! », it is older than the
/// game. Its width with the room before it; 0 without one.
pub fn paint_kept(p: &mut Paint, android: &str, right: i32, cell: Rect) -> i32 {
    let pal = p.pal;
    let (icon, ink) = match android {
        "" => return 0,
        "older" => (Icon::OldPhone, pal.gold),
        _ => (Icon::SmallPhone, pal.muted),
    };
    let picture = sign(icon, p.s, ink);
    p.c.image(&picture, right - picture.width as i32, cell.y + (cell.h - picture.height as i32) / 2);
    picture.width as i32 + p.px(6.0)
}
