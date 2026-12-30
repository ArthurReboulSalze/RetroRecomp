//! « A free BIOS for your Neo Geo games », or your Game Boy Advance's: asked once a machine, before a game made with the player's own BIOS is made again (Arthur, 26 and
//! 27 December 2026; a game never made takes the free one unasked), whatever starts it: Convert, Convert all, Reconvert in Compiled Games and in the front-end, and the
//! multiplayer's. The converter says whether to ask and keeps the answer (ui_bridge_bios.py, bios_choice.py); this file asks, then lets
//! the conversion go on to the next question (copies.rs). A press with games of two machines may bring two cards, one after the other.
//!
//! Closing the card is no answer: nothing is converted, and the question comes back the next time. What joins a running line takes that
//! line's BIOS and is not asked about. A card that another message replaces comes back once that message is closed.

use std::collections::VecDeque;

use crate::app::{Action, App, Ui};
use crate::copies::Waiting;
use crate::extras_app::XPending;
use crate::firmware_card::Plate;
use crate::gfx::Image;
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::{Choice, Dialog, Overlay};

/// The machines that have the choice (bios_choice.CHOICES; tests/test_bios_choice.py compares them), each with its free BIOS's logo and
/// the colour that logo stands on.
const MACHINES: [(&str, &str, u32); 2] = [("ng", "neofree-bios-logo.png", 0x070c18), ("gba", "emibios-logo.png", 0xc6cec6)];
const FREE: &str = "free";
const OWN: &str = "own";

fn has_choice(system: &str) -> bool {
    MACHINES.iter().any(|(machine, ..)| *machine == system)
}

/// A conversion that waits for the answer.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Start {
    /// The queue's rows, or Compiled Games': the question about the player's copies comes next.
    Line(Waiting),
    /// The front-end's « Reconvert ».
    FrontEnd(Vec<String>),
    /// A room's « Reconvert »: the host's pick (`key`), or a guest's own export.
    Room { standard: Option<String>, key: Option<String>, repick: bool },
}

#[derive(Default, PartialEq)]
enum Step {
    /// The converter says whether to ask.
    #[default]
    Looking,
    /// The card is on the screen, or comes as soon as nothing else is.
    Asking,
    /// The answer is being saved.
    Saving,
}

/// What the window said before the press, given back when nothing is converted: its status, the note of Compiled Games.
type Said = ((String, Vec<(String, Arg)>), Option<String>);

/// The question as it stands (extras_app::Extras), then the presses made meanwhile, in order.
#[derive(Default)]
pub(crate) struct Asked {
    waiting: Option<Start>,
    step: Step,
    answer: Json,
    before: Option<Said>,
    next: VecDeque<Start>,
}

impl Asked {
    /// What waits while the converter looks, or keeps the answer; None while the card waits for the player.
    pub(crate) fn looks(&self) -> Option<&Start> {
        self.waiting.as_ref().filter(|_| self.step != Step::Asking)
    }
}

/// The card for what the converter found. `option`: the machine's setting, which names its words; `console`, the player's BIOS has the
/// console mode, or it cannot be told; `saves`, that there is a word about what becomes of the saves.
pub(crate) fn card(ui: &Ui, answer: &Json, assets: &std::path::Path) -> Dialog {
    let word = |name: &str| ui.tr(&format!("{}_{name}", answer.get("option").str()));
    let mut notes = Vec::new();
    if answer.get("console").bool() {
        notes.push(word("console"));
    }
    if !answer.get("saves").str().is_empty() {
        notes.push(word("saves"));
    }
    let choices = vec![Choice { label: word("keep"), note: String::new(), primary: false, action: Action::Firmware(Some(OWN)) },
                       Choice { label: word("switch"), note: String::new(), primary: true, action: Action::Firmware(Some(FREE)) }];
    let mut dialog = Dialog::new(word("title"), word("message"), choices, Action::Firmware(None));
    let (_, file, ground) = MACHINES.iter().find(|(machine, ..)| *machine == answer.get("machine").str()).unwrap_or(&MACHINES[0]);
    let logo: Image = std::fs::read(assets.join(file)).ok().and_then(|file| crate::png::decode(&file)).unwrap_or_default();
    dialog.plate = Some(Box::new(Plate::new(logo, *ground, notes)));
    dialog
}

impl App {
    /// Before every conversion that would start a line: `start` goes on once the converter has said there is nothing to ask, or the player
    /// has answered.
    pub(crate) fn ask_firmware(&mut self, start: Start) {
        let asked = &mut self.ui.extras.bios;
        if asked.waiting.is_some() || !asked.next.is_empty() {
            // pressed twice, the first one is on its way; another press waits for its turn
            if asked.waiting.as_ref() != Some(&start) && !asked.next.contains(&start) {
                asked.next.push_back(start);
            }
            return;
        }
        self.look_for_firmware(start, None);
    }

    /// `before`: what the window said before the press, when a machine was answered already.
    fn look_for_firmware(&mut self, start: Start, before: Option<Said>) {
        let queue = |key: &String| self.ui.queue.rows.iter().any(|row| row.key == *key && has_choice(&row.system));
        let games = |key: &String| self.ui.games.game(key).is_some_and(|game| has_choice(&game.system));
        // the converter is asked only for a machine that has the choice; a room's game is known to it alone
        let (keys, kind, concerned) = match &start {
            Start::Line(Waiting::Queue { keys, .. }) => (keys.clone(), "queue", keys.iter().any(queue)),
            Start::Line(Waiting::Games { keys, .. }) | Start::FrontEnd(keys) => (keys.clone(), "games", keys.iter().any(games)),
            Start::Room { key, .. } => (key.iter().cloned().collect(), "room", true),
        };
        if !concerned {
            self.start_now(start);
            return;
        }
        // said at once, and taken back when nothing is converted: the look reads a report for each game
        let before = before.unwrap_or_else(|| (self.ui.status.clone(), self.ui.games.note.clone()));
        match kind {
            "queue" => self.ui.status = ("starting".into(), vec![("count".into(), keys.len().into())]),
            "games" => self.ui.games.note = Some(self.ui.tr("rom_searching")),
            _ => {}
        }
        let asked = &mut self.ui.extras.bios;
        (asked.waiting, asked.step, asked.before) = (Some(start), Step::Looking, Some(before));
        self.x_request("firmware_question", obj([("keys", keys.into()), ("where", kind.into())]), XPending::Firmware);
    }

    /// What the converter said. When it could not, the conversion goes on: the games keep the BIOS they have.
    pub(crate) fn bios_found(&mut self, answer: &Json, error: Option<String>) {
        let asked = &mut self.ui.extras.bios;
        if error.is_none() && answer.get("ask").bool() {
            (asked.step, asked.answer) = (Step::Asking, answer.clone());
            self.firmware_go_on();
        } else if let Some(start) = asked.waiting.take() {
            self.start_now(start);
        }
    }

    /// The card's answer; None: it was closed, so nothing is converted.
    pub(crate) fn firmware_answered(&mut self, choice: Option<&'static str>) {
        let asked = &mut self.ui.extras.bios;
        if asked.waiting.is_none() || asked.step != Step::Asking {
            return;
        }
        match choice {
            Some(choice) => {
                asked.step = Step::Saving;
                let machine = asked.answer.get("machine").str().to_string();
                self.x_request("firmware_answer", obj([("machine", machine.into()), ("choice", choice.into())]), XPending::FirmwareSaved);
            }
            None => self.firmware_given_up(),
        }
    }

    pub(crate) fn bios_saved(&mut self, answer: &Json, error: Option<String>) {
        if let Some(error) = error {
            self.firmware_given_up();           // an answer that is not kept starts nothing
            self.message(error);
            return;
        }
        self.ui.options.set_text(answer.get("option").str(), answer.get("value").str().to_string());      // Options, read before this answer
        let asked = &mut self.ui.extras.bios;
        if let Some(start) = asked.waiting.take() {
            let before = asked.before.take();
            if self.ui.converting {
                self.start_now(start);                      // a line began meanwhile: it joins it, unasked
            } else {
                self.look_for_firmware(start, before);      // another machine of these rows may have its own question
            }
        }
    }

    fn firmware_given_up(&mut self) {
        let asked = &mut self.ui.extras.bios;
        asked.waiting = None;
        if let Some((status, note)) = asked.before.take() {
            if self.ui.status.0 == "starting" {
                self.ui.status = status;
            }
            self.ui.games.note = note;
        }
    }

    /// The conversion that waited: a line may have begun meanwhile, which it joins.
    fn start_now(&mut self, start: Start) {
        match start {
            // one that is being stopped takes nothing more: once it has ended
            start if self.ui.converting && self.ui.stopping => self.ui.extras.bios.next.push_front(start),
            Start::Line(Waiting::Queue { keys, rows }) if self.ui.converting => self.convert_now(keys, rows, None),
            Start::Line(Waiting::Games { keys, level, skip_missing, core }) if self.ui.converting && self.can_reconvert() => {
                self.reconvert_now(keys, level, skip_missing, core, None);
            }
            Start::Line(waiting) => self.ask_copies(waiting),
            Start::FrontEnd(keys) if self.can_reconvert() => self.reconvert_now(keys, None, false, None, None),
            Start::Room { standard, key, repick } if self.can_reconvert() => self.mp_reconvert_now(standard, key, repick),
            // a scan of ROMs, a cleaning or a search began meanwhile: once it ends
            start => self.ui.extras.bios.next.push_front(start),
        }
    }

    /// At every turn of the event loop: the card, once nothing else is on the screen; then the next press that waited.
    pub(crate) fn firmware_go_on(&mut self) {
        if self.ui.failure.is_some() {
            return;                         // the converter is gone
        }
        let asked = &self.ui.extras.bios;
        if asked.waiting.is_some() {
            if asked.step == Step::Asking && self.ui.overlay.is_none() {
                self.ui.overlay = Some(Overlay::Dialog(card(&self.ui, &asked.answer, &self.assets)));
                self.redraw();
            }
            return;
        }
        let stopping = self.ui.converting && self.ui.stopping;
        let ready = !stopping && asked.next.front().is_some_and(|start| matches!(start, Start::Line(Waiting::Queue { .. })) || self.can_reconvert());
        if let Some(start) = ready.then(|| self.ui.extras.bios.next.pop_front()).flatten() {
            if self.ui.converting {
                self.start_now(start);
            } else {
                self.look_for_firmware(start, None);
            }
            self.redraw();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::copies::Rows;
    use crate::overlay::Outcome;
    use winit::keyboard::{Key, NamedKey};

    const ASKED: &str = r#"{"ask":true,"machine":"ng","option":"ng_firmware","games":2,"saves":"carried","console":true}"#;
    const ASKED_GBA: &str = r#"{"ask":true,"machine":"gba","option":"gba_firmware","games":1,"saves":"kept","console":false}"#;

    /// A window with a Neo Geo row and a Mega Drive one in the queue, and a game of each in Compiled Games.
    fn window() -> Option<App> {
        let mut app = App::for_tests()?;
        app.ui.failure = None;
        app.ui.strings = crate::i18n::Strings::of_repository("en");
        app.ui.extras.tools_ready = true;
        app.ui.queue.rows = [("n", "ng"), ("m", "md")].map(|(key, system)| crate::model::Row::from_json(&Json::parse(&format!(
            r#"{{"key":"{key}","path":"/roms/{key}","title":"{key}","system":"{system}","size":1,"video_hint":"ntsc","status":""}}"#)).unwrap())).into();
        app.ui.games.list = [("/g/n", "ng"), ("/g/m", "md")].map(|(key, system)| crate::games::Game {
            key: key.into(), system: system.into(), title: key.into(), ..Default::default() }).into();
        Some(app)
    }

    fn count(app: &App, op: &str) -> usize {
        app.sent.iter().filter(|(name, _)| name == op).count()
    }

    /// Every way a conversion starts, with the request that starts it.
    const WAYS: [(&str, &str); 5] = [("Convert", "convert"), ("Reconvert", "reconvert"), ("the front-end's", "reconvert"), ("a host's", "mp_reconvert"),
                                     ("a guest's", "mp_reconvert")];

    fn begin(app: &mut App, way: &str) {
        match way {
            "Convert" => app.convert(vec!["m".into(), "n".into()], true),
            "Reconvert" => app.reconvert(vec!["/g/n".into()], None, false),
            "the front-end's" => app.wall_act(crate::wall::WAct::Reconvert(vec!["/g/n".into()])),
            "a host's" => app.mp_act(crate::mp_app::MAct::Stale("/g/n".into())),
            _ => app.ask_firmware(Start::Room { standard: Some("pal".into()), key: None, repick: false }),
        }
    }

    /// No copies of the player's: Convert and Reconvert ask for them next.
    fn no_copies(app: &mut App) {
        if app.copies_looking() {
            app.copies_found(&Json::parse(r#"{"id":1,"copies":[]}"#).unwrap(), None);
        }
    }

    fn found(app: &mut App, answer: &str) {
        app.bios_found(&Json::parse(answer).unwrap(), None);
    }

    /// A key on the card, as the window gives it (App::outcome).
    fn press(app: &mut App, key: NamedKey) {
        let Some(Overlay::Dialog(dialog)) = &mut app.ui.overlay else { panic!("no card") };
        if let Outcome::Act(Action::Firmware(choice)) = dialog.key(&Key::Named(key)) {
            app.ui.overlay = None;
            app.firmware_answered(choice);
        }
    }

    #[test]
    fn every_way_asks_first_and_starts_once_answered() {
        for (way, op) in WAYS {
            for (keys, choice) in [(&[NamedKey::Enter][..], FREE), (&[NamedKey::Tab, NamedKey::Enter][..], OWN)] {
                let Some(mut app) = window() else { return };
                begin(&mut app, way);
                begin(&mut app, way);
                assert_eq!((count(&app, "firmware_question"), count(&app, "copies"), count(&app, op)), (1, 0, 0), "{way}: the question first, once");
                found(&mut app, ASKED);
                assert!(matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.plate.is_some()), "{way}");
                keys.iter().for_each(|key| press(&mut app, *key));
                assert_eq!(app.sent.last().map(|(name, fields)| (name.as_str(), fields.get("choice").str())), Some(("firmware_answer", choice)));
                assert_eq!((count(&app, "copies"), count(&app, op)), (0, 0), "{way}: not before the answer is kept");
                app.bios_saved(&Json::parse(&format!(r#"{{"option":"ng_firmware","value":"{choice}"}}"#)).unwrap(), None);
                assert_eq!((count(&app, "firmware_question"), count(&app, op)), (2, 0), "{way}: is there another machine to ask about?");
                found(&mut app, r#"{"ask":false}"#);
                no_copies(&mut app);
                assert_eq!(count(&app, op), 1, "{way} {choice}");
                assert_eq!(app.ui.options.text("ng_firmware"), choice, "Options, open or not, has it too");
            }
        }
    }

    /// Games of two machines in one press: a card each, with its own words, and the conversion starts after the second answer.
    #[test]
    fn each_machine_has_its_own_card() {
        let Some(mut app) = window() else { return };
        let before = app.ui.status.clone().0;
        let shown = |app: &App| match &app.ui.overlay { Some(Overlay::Dialog(dialog)) => dialog.title.clone(), _ => String::new() };
        for close in [false, true] {
            begin(&mut app, "Convert");
            for (asked, machine, option, value, name) in [(ASKED, "ng", "ng_firmware", "neofree", "Neo Geo"), (ASKED_GBA, "gba", "gba_firmware", "emibios", "Game Boy Advance")] {
                found(&mut app, asked);
                assert!(shown(&app).contains(name), "{machine}");
                if close && machine == "gba" {
                    press(&mut app, NamedKey::Escape);
                    assert_eq!((count(&app, "convert"), app.ui.status.0.clone()), (0, before.clone()), "nothing is converted, and the window says what it said");
                    break;
                }
                press(&mut app, NamedKey::Enter);
                assert_eq!(app.sent.last().map(|(_, fields)| (fields.get("machine").str(), fields.get("choice").str())), Some((machine, FREE)));
                app.bios_saved(&Json::parse(&format!(r#"{{"option":"{option}","value":"{value}"}}"#)).unwrap(), None);
                assert_eq!(app.ui.options.text(option), value);
            }
            if !close {
                found(&mut app, r#"{"ask":false}"#);
                no_copies(&mut app);
                assert_eq!(count(&app, "convert"), 1);
                (app.ui.converting, app.sent) = (false, Vec::new());
                app.ui.status.0 = before.clone();
            }
        }
    }

    #[test]
    fn a_card_closed_converts_nothing_and_asks_again_next_time() {
        for (way, op) in WAYS {
            let Some(mut app) = window() else { return };
            let before = app.ui.status.clone().0;
            begin(&mut app, way);
            found(&mut app, ASKED);
            press(&mut app, NamedKey::Escape);
            app.firmware_go_on();
            app.copies_go_on();
            assert!(app.ui.overlay.is_none() && !app.ui.converting && !app.ui.games.looking_up, "{way}");
            assert_eq!((count(&app, op), count(&app, "copies"), count(&app, "firmware_answer")), (0, 0, 0), "{way}");
            assert_eq!((app.ui.status.0.clone(), app.ui.games.note.clone()), (before, None), "{way}: the window says what it said before");
            begin(&mut app, way);
            assert_eq!(count(&app, "firmware_question"), 2, "{way}: asked again");
        }
    }

    #[test]
    fn a_click_beside_the_card_closes_it() {
        let Some(mut app) = window() else { return };
        begin(&mut app, "Convert");
        found(&mut app, ASKED);
        let Some(Overlay::Dialog(dialog)) = &mut app.ui.overlay else { panic!("no card") };
        dialog.frame = crate::gfx::Rect::new(100, 100, 400, 300);
        assert!(matches!(dialog.click(5, 5), Outcome::Act(Action::Firmware(None))));
    }

    #[test]
    fn nothing_to_ask_goes_straight_on() {
        for (way, op) in WAYS {
            for error in [None, Some("no".to_string())] {
                let Some(mut app) = window() else { return };
                begin(&mut app, way);
                app.bios_found(&Json::parse(r#"{"ask":false}"#).unwrap(), error);
                no_copies(&mut app);
                assert_eq!((count(&app, op), app.ui.overlay.is_none()), (1, true), "{way}");
            }
        }
        // another machine alone: the converter is not even asked; a running line: what joins it takes its BIOS
        let Some(mut app) = window() else { return };
        app.convert(vec!["m".into()], true);
        assert_eq!((count(&app, "firmware_question"), count(&app, "copies")), (0, 1));
        for (way, op) in WAYS.into_iter().filter(|(way, _)| *way != "a guest's") {
            let Some(mut app) = window() else { return };
            app.ui.converting = true;
            begin(&mut app, way);
            assert_eq!((count(&app, "firmware_question"), count(&app, op)), (0, 1), "{way}");
        }
    }

    fn picked(app: &App) -> Option<String> {
        app.sent.iter().rev().find(|(name, _)| name == "convert").map(|(_, fields)| fields.get("picked").to_string())
    }

    /// The press says which rows it is for, whatever is selected: « Convert » the player's own pick, « Convert all » not, « Retry » leaves
    /// each row what it was asked as.
    #[test]
    fn the_press_says_whether_the_rows_were_picked() {
        for (rows, said) in [(Rows::Picked, "true"), (Rows::All, "false"), (Rows::Again, "null"), (Rows::Other, "false")] {
            let Some(mut app) = window() else { return };
            app.ui.queue.selected = ["n", "m"].map(String::from).into();
            app.convert_rows(vec!["m".into()], true, rows);
            no_copies(&mut app);
            assert_eq!(picked(&app).as_deref(), Some(said), "{rows:?}");
        }
        for (join, said) in [(true, "false"), (false, "true")] {        // a row dropped during a run; « Convert » then
            let Some(mut app) = window() else { return };
            app.ui.converting = true;
            app.convert(vec!["m".into()], !join);
            assert_eq!(picked(&app).as_deref(), Some(said), "joins by itself: {join}");
        }
    }

    /// The review of 29 December 2026 (E1): the look may take three seconds. One look and one install at a time, whatever is pressed, and the
    /// question never takes the place of a card the player reads.
    #[test]
    fn the_build_tools_are_looked_at_asked_about_and_installed_once() {
        use crate::extras_app::XPending;
        use crate::overlay::{Dialog, Overlay};
        use crate::view::Btn;
        let missing = Json::parse(r#"{"ready":false,"missing":{"git":true},"windows":true,"note":"N"}"#).unwrap();
        let asks = |app: &App| matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.choices.iter().any(|choice| matches!(choice.action, crate::app::Action::ToolsInstall(..))));
        let Some(mut app) = window() else { return };
        app.ui.extras.tools_ready = false;
        app.ui.ready = true;
        app.ui.queue.selected = ["m"].map(String::from).into();
        assert!(app.ui.enabled(Btn::Convert));
        app.convert_rows(vec!["m".into()], true, Rows::Picked);
        assert_eq!(app.ui.status.0, "tools_preparing", "said at once");
        assert!(!app.ui.enabled(Btn::Convert) && !app.ui.enabled(Btn::ConvertAll), "greyed while it looks");
        app.convert_rows(vec!["k".into()], true, Rows::Picked);              // a drop, or the row's menu
        assert_eq!(count(&app, "tools_check"), 1);
        // the player opened a card meanwhile: the question waits until it is closed
        app.ui.overlay = Some(Overlay::Dialog(Dialog::notice("T".into(), "a card".into(), "OK".into()).unwrap()));
        app.extra_answer(XPending::ToolsCheck(vec!["m".into()], Rows::Picked), &missing, None);
        assert!(!asks(&app) && !app.tools_question_due(), "the other card is read first");
        app.convert_rows(vec!["o".into()], true, Rows::Picked);
        assert_eq!(count(&app, "tools_check"), 1, "nor a second look while its question waits");
        app.ui.overlay = None;
        assert!(app.tools_question_due() && asks(&app) && !app.tools_question_due(), "asked once");
        assert!(app.ui.enabled(Btn::Convert) && app.ui.status.0 == "ready");
        // yes: one install, whatever comes late
        app.ui.overlay = None;
        app.tools_install(vec!["m".into(), "k".into()], Rows::Picked, Json::Null);
        app.extra_answer(XPending::ToolsCheck(vec!["p".into()], Rows::Picked), &missing, None);
        assert!(app.ui.overlay.is_none() && !app.tools_question_due(), "no question over the running install");
        app.tools_install(vec!["q".into()], Rows::Picked, Json::Null);
        assert_eq!(count(&app, "tools_install"), 1);
        app.extra_answer(XPending::ToolsInstall(vec!["m".into(), "k".into()], Rows::Picked), &Json::parse(r#"{"ok":true}"#).unwrap(), None);
        no_copies(&mut app);
        let keys = app.sent.iter().rfind(|(op, _)| op == "convert").map(|(_, fields)| fields.get("keys").arr().iter().map(|key| key.str().to_string()).collect::<Vec<_>>());
        assert_eq!(keys.as_deref(), Some(["m", "k", "o", "p", "q"].map(String::from).as_slice()), "every row asked is converted, once");
        // no: what was asked meanwhile does not start by itself after a later install
        let Some(mut app) = window() else { return };
        app.ui.extras.tools_ready = false;
        app.convert_rows(vec!["m".into()], true, Rows::Picked);
        app.convert_rows(vec!["k".into()], true, Rows::Picked);
        app.extra_answer(XPending::ToolsCheck(vec!["m".into()], Rows::Picked), &missing, None);
        assert!(asks(&app));
        app.ui.overlay = None;
        app.extra_act(crate::extras::XAct::ToolsLater);
        assert!(app.ui.extras.tools_waiting.is_empty());
        app.convert_rows(vec!["m".into()], true, Rows::Picked);
        assert_eq!(count(&app, "tools_check"), 2, "the next press looks again");
    }

    /// A Linux whose tools are installed by hand gets a notice, not a question: rows pressed while it waits behind another card do not join
    /// the next press.
    #[test]
    fn a_notice_about_the_build_tools_keeps_no_row_for_later() {
        use crate::extras_app::XPending;
        use crate::overlay::{Dialog, Overlay};
        let by_hand = Json::parse(r#"{"ready":false,"missing":{"commands":["cmake"]},"windows":false,"note":""}"#).unwrap();
        let Some(mut app) = window() else { return };
        app.ui.extras.tools_ready = false;
        app.convert_rows(vec!["m".into()], true, Rows::Picked);
        app.ui.overlay = Some(Overlay::Dialog(Dialog::notice("T".into(), "a card".into(), "OK".into()).unwrap()));
        app.extra_answer(XPending::ToolsCheck(vec!["m".into()], Rows::Picked), &by_hand, None);
        app.convert_rows(vec!["k".into()], true, Rows::Picked);
        assert_eq!(app.ui.extras.tools_waiting.len(), 1);
        app.ui.overlay = None;
        assert!(app.tools_question_due() && app.ui.overlay.is_some());
        assert!(app.ui.extras.tools_waiting.is_empty() && app.ui.status.0 == "ready");
        // the tools are there now: the next press converts its own row, and only that one
        app.ui.overlay = None;
        app.convert_rows(vec!["o".into()], true, Rows::Picked);
        app.extra_answer(XPending::ToolsCheck(vec!["o".into()], Rows::Picked), &Json::parse(r#"{"ready":true}"#).unwrap(), None);
        no_copies(&mut app);
        let keys = app.sent.iter().rfind(|(op, _)| op == "convert").map(|(_, fields)| fields.get("keys").arr().iter().map(|key| key.str().to_string()).collect::<Vec<_>>());
        assert_eq!(keys.as_deref(), Some(["o".to_string()].as_slice()));
    }

    /// The look for the build tools, or their install, comes between the press and the conversion: the first ones of a session.
    #[test]
    fn the_look_for_the_build_tools_forgets_nothing_of_the_press() {
        use crate::extras_app::XPending;
        for (rows, said) in [(Rows::Picked, "true"), (Rows::All, "false"), (Rows::Again, "null")] {
            for install in [false, true] {
                let Some(mut app) = window() else { return };
                app.ui.extras.tools_ready = false;
                app.ui.queue.selected = ["m"].map(String::from).into();
                app.convert_rows(vec!["m".into()], true, rows);
                assert_eq!((count(&app, "tools_check"), count(&app, "convert")), (1, 0));
                let (pending, answer) = if install { (XPending::ToolsInstall(vec!["m".into()], rows), r#"{"ok":true}"#) }
                                        else { (XPending::ToolsCheck(vec!["m".into()], rows), r#"{"ready":true}"#) };
                app.extra_answer(pending, &Json::parse(answer).unwrap(), None);
                no_copies(&mut app);
                assert_eq!(picked(&app).as_deref(), Some(said), "{rows:?}, install: {install}");
            }
        }
        // two presses of different kinds wait for the same install: nothing counts as picked
        let Some(mut app) = window() else { return };
        app.ui.extras.tools_ready = false;
        app.tools_install(vec!["m".into()], Rows::Picked, Json::Null);
        app.convert_rows(vec!["m".into()], true, Rows::All);
        app.extra_answer(XPending::ToolsInstall(vec!["m".into()], Rows::Picked), &Json::parse(r#"{"ok":true}"#).unwrap(), None);
        no_copies(&mut app);
        assert_eq!(picked(&app).as_deref(), Some("false"));
    }

    #[test]
    fn retry_is_no_pick_although_it_selects_the_failed_rows() {
        let Some(mut app) = window() else { return };
        app.ui.queue.get_mut("m").unwrap().status = "error".into();
        app.retry();
        no_copies(&mut app);
        assert_eq!((picked(&app).as_deref(), app.ui.queue.selected.contains("m")), (Some("null"), true));
    }

    #[test]
    fn an_answer_that_is_not_kept_starts_nothing_and_says_so() {
        let Some(mut app) = window() else { return };
        begin(&mut app, "Convert");
        found(&mut app, ASKED);
        press(&mut app, NamedKey::Enter);
        app.bios_saved(&Json::Null, Some("the disk is full".into()));
        app.firmware_go_on();
        assert_eq!((count(&app, "copies"), count(&app, "convert")), (0, 0));
        assert!(matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.message == "the disk is full"));
    }

    #[test]
    fn another_message_only_puts_the_card_off() {
        let Some(mut app) = window() else { return };
        begin(&mut app, "Convert");
        app.message("a word from the converter".into());
        found(&mut app, ASKED);
        let shown = |app: &App| matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.plate.is_some());
        assert!(!shown(&app), "never over it");
        app.ui.overlay = None;
        app.firmware_go_on();
        assert!(shown(&app));
        app.message("another one, in its place".into());
        app.firmware_go_on();
        assert!(!shown(&app) && count(&app, "copies") == 0);
        app.ui.overlay = None;
        app.firmware_go_on();
        assert!(shown(&app), "it was not closed by the player: it comes back");
    }

    #[test]
    fn a_press_made_meanwhile_takes_its_turn() {
        let Some(mut app) = window() else { return };
        begin(&mut app, "Convert");
        begin(&mut app, "Reconvert");
        found(&mut app, ASKED);
        press(&mut app, NamedKey::Enter);
        app.bios_saved(&Json::parse(r#"{"option":"ng_firmware","value":"neofree"}"#).unwrap(), None);
        found(&mut app, r#"{"ask":false}"#);
        no_copies(&mut app);
        assert_eq!((count(&app, "convert"), count(&app, "reconvert")), (1, 0));
        app.firmware_go_on();
        assert_eq!((count(&app, "firmware_question"), count(&app, "reconvert")), (2, 1), "it joins the line, unasked");
    }

    #[test]
    fn an_answer_given_while_a_line_stops_waits_for_its_end() {
        for (way, op) in WAYS {
            let Some(mut app) = window() else { return };
            begin(&mut app, way);
            found(&mut app, ASKED);
            (app.ui.converting, app.ui.stopping) = (true, true);
            press(&mut app, NamedKey::Enter);
            app.bios_saved(&Json::parse(r#"{"option":"ng_firmware","value":"neofree"}"#).unwrap(), None);
            for _ in 0..3 {
                app.firmware_go_on();
                app.copies_go_on();
            }
            assert_eq!((count(&app, op), count(&app, "copies"), count(&app, "firmware_question")), (0, 0, 1), "{way}");
            (app.ui.converting, app.ui.stopping) = (false, false);
            app.firmware_go_on();
            found(&mut app, r#"{"ask":false}"#);
            no_copies(&mut app);
            app.firmware_go_on();
            app.copies_go_on();
            assert_eq!(count(&app, op), 1, "{way}: not lost, and once");
        }
    }

    /// The front-end's Reconvert pressed twice, a double click on Convert, Enter held: the card is still there, nothing is answered.
    #[test]
    fn a_press_that_came_too_early_does_not_answer_it() {
        use std::time::{Duration, Instant};
        use winit::event::MouseButton;
        for early in ["the pad", "a click on it", "a click beside it", "a key", "a key held", "a finger"] {
            let Some(mut app) = window() else { return };
            app.ui.wall.open = early == "the pad";
            begin(&mut app, "the front-end's");
            found(&mut app, ASKED);
            let enter = Key::Named(NamedKey::Enter);
            assert!(matches!(app.overlay_key(&enter, None, false, Instant::now()), Some(Outcome::Nothing)), "{early}: not drawn yet");
            let shown = Instant::now();
            let Some(overlay) = &mut app.ui.overlay else { panic!("no card") };
            overlay.drawn_at(shown);
            overlay.drawn_at(shown + Duration::from_secs(9));               // drawn again: counted from the first time
            if let Overlay::Dialog(dialog) = overlay {
                (dialog.frame, dialog.rects) = (crate::gfx::Rect::new(100, 100, 400, 300), vec![crate::gfx::Rect::new(110, 350, 90, 30); 2]);
            }
            let give = |app: &mut App, after: u64, repeat: bool| {
                let began = shown + Duration::from_millis(after);
                match early {
                    "the pad" => {
                        app.pad_event("a", 0, 0);
                        let key = app.ui.wall.pad_keys.pop().expect("the pad's A is Enter");
                        app.overlay_key(&Key::Named(key), None, false, began)
                    }
                    "a key" | "a key held" => app.overlay_key(&enter, None, repeat, began),
                    _ => {
                        app.mouse = if early == "a click beside it" { (5, 5) } else { (120, 360) };
                        app.overlay_pressed(MouseButton::Left, began)
                    }
                }.expect("a card is open")
            };
            for after in [0, 150, 499] {
                assert!(matches!(give(&mut app, after, false), Outcome::Nothing), "{early}, {after} ms");
            }
            if early == "a key held" {
                assert!(matches!(give(&mut app, 3000, true), Outcome::Nothing), "held from before, however long");
            }
            assert!(app.ui.overlay.is_some());
            assert_eq!(count(&app, "firmware_answer"), 0, "{early}");
            assert!(matches!(give(&mut app, 500, false), Outcome::Act(Action::Firmware(_))), "{early}: a press made after it was seen");
        }
    }

    /// The window's own drawing starts the card's half second, in the front-end too: without it, no press would ever answer.
    #[test]
    fn once_drawn_with_the_window_it_takes_an_answer() {
        use std::time::Instant;
        for front_end in [false, true] {
            let Some(mut app) = window() else { return };
            let Ok(mut text) = crate::text::Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false) else { return };
            (app.ui.ready, app.ui.wall.open) = (true, front_end);
            begin(&mut app, "the front-end's");
            found(&mut app, ASKED);
            let (size, scale, pal) = ((1120, 940), crate::paint::Scale(1.0), app.ui.pal);
            let layout = crate::view::layout(&app.ui, &mut text, scale, size);
            assert_eq!(layout.wall.is_some(), front_end);
            let mut pixels = vec![0u32; (size.0 * size.1) as usize];
            let mut canvas = crate::gfx::Canvas::new(&mut pixels, size.0, size.1);
            let mut icons = crate::icons::Icons::default();
            crate::view::paint(&mut app.ui, &layout, &mut crate::paint::Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: scale });
            let enter = Key::Named(NamedKey::Enter);
            let later = Instant::now() + crate::overlay::UNREAD;
            assert!(matches!(app.overlay_key(&enter, None, false, later), Some(Outcome::Act(Action::Firmware(Some(FREE))))), "{front_end}");
        }
    }

    #[test]
    fn the_gamepad_answers_it_in_the_window_and_in_the_front_end() {
        let Some(mut app) = window() else { return };
        app.ui.overlay = Some(Overlay::Dialog(card(&app.ui, &Json::parse(ASKED).unwrap(), std::path::Path::new(""))));
        for front_end in [false, true] {
            app.ui.wall.open = front_end;
            app.pad_event("b", 0, 0);
            assert_eq!(app.ui.wall.pad_keys.pop(), Some(NamedKey::Escape));
        }
    }

    /// Everything the card can say, in each language, in the smallest window at the usual scales: nothing is cut.
    #[test]
    fn the_card_fits_in_the_smallest_window() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        for (asked, language) in [ASKED, ASKED_GBA].into_iter().flat_map(|asked| ["en", "fr", "de", "es", "it", "ja", "zh", "ru"].map(|language| (asked, language))) {
            let Ok(mut text) = crate::text::Text::load(&root.join("assets"), language == "zh") else { return };
            let mut ui = Ui::new();
            ui.strings = crate::i18n::Strings::of_repository(language);
            // (554 x 1230: a small screen held upright)
            for (width, height, scale) in [(1060.0, 530.0, 1.0), (1060.0, 530.0, 1.5), (1060.0, 530.0, 2.0), (554.0, 1230.0, 1.0)] {
                let window = ((width * scale) as i32, (height * scale) as i32);
                let mut pixels = vec![0u32; (window.0 * window.1) as usize];
                let mut canvas = crate::gfx::Canvas::new(&mut pixels, window.0, window.1);
                let mut icons = crate::icons::Icons::default();
                let mut p = crate::paint::Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal: ui.pal, s: crate::paint::Scale(scale) };
                let mut dialog = card(&ui, &Json::parse(asked).unwrap(), &root.join("assets"));
                dialog.paint(&mut p, window);
                let plate = dialog.plate.as_ref().unwrap();
                assert!(plate.logo.width > 0, "the logo is there");
                assert_eq!((dialog.frame.h, plate.notes.len()), (plate.wanted, if asked == ASKED { 2 } else { 1 }), "{language} {scale}");
                for (choice, rect) in dialog.choices.iter().zip(&dialog.rects) {
                    assert!(p.text.width(&choice.label, p.ui(9.0)) + 8 <= rect.w, "{language}: {}", choice.label);
                }
            }
        }
    }

    #[test]
    fn it_says_only_what_concerns_the_player() {
        let mut ui = Ui::new();
        ui.strings = crate::i18n::Strings::of_repository("en");
        let notes = |answer: &str| card(&ui, &Json::parse(answer).unwrap(), std::path::Path::new("")).plate.unwrap().notes.len();
        assert_eq!(notes(r#"{"ask":true,"option":"ng_firmware","games":0,"saves":"","console":false}"#), 0);
        assert_eq!(notes(r#"{"ask":true,"option":"ng_firmware","games":0,"saves":"","console":true}"#), 1);
        assert_eq!(notes(ASKED), 2);
    }
}
