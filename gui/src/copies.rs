//! « Other copies of these games »: before a line starts, the exes the player made of games it converts again (`Sonic - Copy.exe`),
//! asked about once (Arthur, 22 December 2026). Keep them or remove them, for this line only: what joins it is not asked about, and
//! no answer keeps them. An exe a conversion's own report names is replaced without a question. The converter finds the copies and does
//! what is answered (ui_bridge_copies.py, player_copies.py); this file asks, then lets the conversion go on.
//!
//! A press of Convert or Reconvert always ends in its conversion: closing the card, or another message that takes its place, is « Keep »,
//! and a press made while another one waits takes its turn after it (`copies_go_on`, at every turn of the event loop).

use std::collections::VecDeque;

use crate::app::{Action, App, Pending, Ui};
use crate::extras_app::XPending;
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::{Choice, Overlay};
use crate::sheet::{Sheet, SheetRow, Tone};

/// One of the player's copies: its file and its machine's name.
pub(crate) struct Copy {
    pub path: String,
    pub machine: String,
}

/// Which rows a conversion of the queue is for, as the press that started it knows: never worked out from the selection afterwards.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Rows {
    /// « Convert all »: a running line is given only what it does not hold yet.
    All,
    /// « Convert »: these very rows, which the player selected (batch.BatchItem.picked).
    Picked,
    /// « Retry »: each row stays what it was asked as the first time.
    Again,
    /// Rows that join by themselves, or a mix of the others.
    Other,
}

impl Rows {
    pub(crate) fn picked(self) -> Json {
        match self {
            Rows::Picked => true.into(),
            Rows::Again => Json::Null,
            Rows::All | Rows::Other => false.into(),
        }
    }
}

/// What waits for the answer: the queue's rows of Convert or Convert all, or the games of Reconvert.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Waiting {
    Queue { keys: Vec<String>, rows: Rows },
    Games { keys: Vec<String>, level: Option<String>, skip_missing: bool, core: Option<String> },
}

/// The answer to the question `number`: « Remove them », or everything else, which keeps them.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Reply {
    pub number: f64,
    pub remove: bool,
}

/// What `convert` and `reconvert` say of the question. The number goes with « Keep » too: the converter's log then has a line for every
/// copy the card showed.
pub(crate) fn reply_fields(reply: Option<Reply>) -> [(&'static str, Json); 2] {
    [("copies", reply.map(|reply| reply.number).into()), ("remove_copies", Json::Bool(reply.is_some_and(|reply| reply.remove)))]
}

/// The question as it stands (extras_app::Extras): what waits, the question's number, and whether the converter still looks; then the
/// presses made meanwhile, in order, each with its answer when it has one.
#[derive(Default)]
pub(crate) struct Asked {
    waiting: Option<Waiting>,
    number: f64,
    looking: bool,
    next: VecDeque<(Waiting, Option<Reply>)>,
}

impl Asked {
    /// What waits while the converter looks; None once its card is on the screen.
    pub(crate) fn looks(&self) -> Option<&Waiting> {
        self.waiting.as_ref().filter(|_| self.looking)
    }
}

/// The card: each copy by its file's name and its machine, its whole path while the pointer is on it. Keep is the gold button, and
/// what Enter, Escape and a click outside the card do: a file goes on a press of « Remove » only.
pub(crate) fn sheet(ui: &Ui, copies: &[Copy]) -> Sheet {
    let words = |key: &str| ui.strings.f(key, &[("count", Arg::N(copies.len() as f64))]);
    let name = |path: &str| path.rsplit(['/', '\\']).next().unwrap_or(path).to_string();
    let rows = copies.iter().map(|copy| SheetRow { cells: vec![name(&copy.path), copy.machine.clone()], tick: None, indent: false }).collect();
    let choices = vec![Choice { label: words("copies_remove"), note: String::new(), primary: false, action: Action::Copies(true) },
                       Choice { label: words("copies_keep"), note: String::new(), primary: true, action: Action::Copies(false) }];
    let mut sheet = Sheet::new(words("copies_title"), words("copies_message"), rows, choices, Action::Copies(false));
    sheet.tips = copies.iter().map(|copy| copy.path.clone()).collect();
    sheet.notes = vec![(words("copies_note"), Tone::Muted)];
    sheet
}

impl App {
    /// Before a line: what waits is sent once the converter has looked for the player's copies and the player has answered.
    pub(crate) fn ask_copies(&mut self, waiting: Waiting) {
        let asked = &mut self.ui.extras.copies;
        if asked.waiting.is_some() || !asked.next.is_empty() {
            // pressed twice, the first one is on its way; another press waits for its turn
            if asked.waiting.as_ref() != Some(&waiting) && !asked.next.iter().any(|(next, _)| *next == waiting) {
                asked.next.push_back((waiting, None));
            }
            return;
        }
        self.look_for_copies(waiting);
    }

    fn look_for_copies(&mut self, waiting: Waiting) {
        // the core of « Reconvert with… »: a copy made with another one is replaced, not asked about
        let (keys, kind, core) = match &waiting {
            Waiting::Queue { keys, .. } => (keys.clone(), "queue", None),
            Waiting::Games { keys, core, .. } => (keys.clone(), "games", core.clone()),
        };
        // said at once: the look can take a moment (a network folder, many copies)
        match kind {
            "queue" => self.ui.set_status("starting", vec![("count", keys.len().into())]),
            _ => self.ui.games.note = Some(self.ui.tr("rom_searching")),
        }
        let asked = &mut self.ui.extras.copies;
        (asked.waiting, asked.number, asked.looking) = (Some(waiting), 0.0, true);
        self.request("copies", obj([("keys", keys.into()), ("kind", kind.into()), ("core", core.into())]), Pending::Extra(XPending::Copies));
    }

    /// Whether the converter still looks for them: Convert and Reconvert wait for its answer.
    #[cfg(test)]
    pub(crate) fn copies_looking(&self) -> bool {
        self.ui.extras.copies.looking
    }

    /// What the converter found: the card, or the conversion at once when there is none, when it could not look, or when another
    /// question is on the screen (never over it: the copies stay).
    pub(crate) fn copies_found(&mut self, answer: &Json, error: Option<String>) {
        self.ui.extras.copies.looking = false;
        self.ui.extras.copies.number = answer.get("id").num();
        let copies: Vec<Copy> = answer.get("copies").arr().iter()
            .map(|copy| Copy { path: copy.get("path").str().into(), machine: copy.get("machine").str().into() }).collect();
        let busy = matches!(self.ui.overlay, Some(Overlay::Dialog(_) | Overlay::Sheet(_) | Overlay::Picker(_) | Overlay::Prompt(_) | Overlay::Bundle(_) | Overlay::Program(_) | Overlay::Phone(_)));
        if error.is_some() || copies.is_empty() || busy {
            self.copies_answered(false);
            return;
        }
        self.ui.overlay = Some(Overlay::Sheet(sheet(&self.ui, &copies)));
    }

    /// The conversion that waited goes on, with the answer.
    pub(crate) fn copies_answered(&mut self, remove: bool) {
        let asked = &mut self.ui.extras.copies;
        let reply = Reply { number: asked.number, remove };
        if let Some(waiting) = asked.waiting.take() {
            self.send_waiting(waiting, Some(reply));
        }
    }

    fn send_waiting(&mut self, waiting: Waiting, reply: Option<Reply>) {
        match waiting {
            Waiting::Queue { keys, rows } => self.convert_now(keys, rows, reply),
            Waiting::Games { keys, level, skip_missing, core } if self.can_reconvert() => self.reconvert_now(keys, level, skip_missing, core, reply),
            // a scan of ROMs, a cleaning or another search began meanwhile: once it ends
            games => self.ui.extras.copies.next.push_front((games, reply)),
        }
    }

    /// At every turn of the event loop: a card that is no longer on the screen was closed, so the copies stay and its conversion starts;
    /// then the next press that waited, when nothing is in its way.
    pub(crate) fn copies_go_on(&mut self) {
        if self.ui.failure.is_some() {
            return;                         // the converter is gone
        }
        let shown = matches!(&self.ui.overlay, Some(Overlay::Sheet(sheet)) if matches!(sheet.escape, Action::Copies(_)));
        let asked = &self.ui.extras.copies;
        if asked.waiting.is_some() {
            if !asked.looking && !shown {
                self.copies_answered(false);
                self.redraw();
            }
            return;
        }
        let ready = match asked.next.front() {
            Some((Waiting::Queue { .. }, _)) => true,
            Some((Waiting::Games { .. }, _)) => self.can_reconvert(),
            None => false,
        };
        if !ready {
            return;
        }
        if let Some((waiting, reply)) = self.ui.extras.copies.next.pop_front() {
            if reply.is_some() || self.ui.converting {
                self.send_waiting(waiting, reply);              // answered already, or it joins the line: not asked about
            } else {
                self.look_for_copies(waiting);
            }
            self.redraw();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gfx::Rect;
    use crate::i18n::Strings;
    use crate::overlay::Outcome;
    use crate::sheet::Answer;
    use winit::keyboard::{Key, NamedKey};

    fn copies(count: usize) -> Vec<Copy> {
        (0..count).map(|index| Copy { path: format!("D:\\Games\\Mega Drive\\Sonic {index}.exe"), machine: "Mega Drive".into() }).collect()
    }

    #[test]
    fn only_a_press_of_remove_removes() {
        let mut ui = Ui::new();
        ui.strings = Strings::of_repository("en");
        let mut card = sheet(&ui, &copies(40));
        assert!(card.rows[3].cells[0] == "Sonic 3.exe" && card.tips[3].starts_with("D:\\"), "the name in the list, the path in its tip");
        assert_eq!(card.message, "You also have these 40 copies of games about to be converted again.");
        assert!(matches!(card.key(&Key::Named(NamedKey::Escape)), Outcome::Act(Action::Copies(false))));
        let pressed = |outcome: Outcome| match outcome {
            Outcome::Act(Action::Sheet(action, _)) => matches!(*action, Action::Copies(true)),
            _ => panic!("a button answers"),
        };
        assert!(!pressed(card.key(&Key::Named(NamedKey::Enter))), "Enter keeps them");
        card.key(&Key::Named(NamedKey::Tab));
        assert!(pressed(card.key(&Key::Named(NamedKey::Enter))));
        let one = sheet(&ui, &copies(1));
        assert_eq!((one.title.as_str(), one.buttons[0].label.as_str(), one.buttons[1].label.as_str()),
                   ("Another copy of this game", "Remove it", "Keep it"));
    }

    #[test]
    fn the_request_says_remove_only_when_it_was_answered() {
        let said = |reply| obj(reply_fields(reply)).display();
        assert_eq!(said(Some(Reply { number: 7.0, remove: true })), r#"{"copies":7,"remove_copies":true}"#);
        assert_eq!(said(Some(Reply { number: 7.0, remove: false })), r#"{"copies":7,"remove_copies":false}"#);
        assert_eq!(said(None), r#"{"copies":null,"remove_copies":false}"#);
    }

    /// A window with one row, its converter's answer about the copies, and the last request it sent.
    fn window() -> Option<(App, Json)> {
        let mut app = App::for_tests()?;
        app.ui.failure = None;
        app.ui.extras.tools_ready = true;
        let row = r#"{"key":"p0","path":"/roms/S.md","title":"S","system":"md","size":1,"video_hint":"ntsc","status":""}"#;
        app.ui.queue.rows = vec![crate::model::Row::from_json(&Json::parse(row).unwrap())];
        Some((app, Json::parse(r#"{"id":7,"copies":[{"path":"/g/S - Copy","machine":"Mega Drive"}]}"#).unwrap()))
    }

    fn sent(app: &App, op: &str) -> Vec<(f64, bool)> {
        app.sent.iter().filter(|(name, _)| name == op).map(|(_, fields)| (fields.get("copies").num(), fields.get("remove_copies").bool())).collect()
    }

    /// What the card's own button (or key) does, through the window's own way of answering a card.
    fn press(app: &mut App, keys: &[NamedKey]) {
        let Some(Overlay::Sheet(mut card)) = app.ui.overlay.take() else { panic!("no card") };
        let mut last = Outcome::Nothing;
        for key in keys {
            last = card.key(&Key::Named(*key));
        }
        match last {
            Outcome::Act(Action::Sheet(action, answer)) => app.sheet_answer(*action, answer),
            Outcome::Act(action) => app.sheet_answer(action, Answer::default()),        // as App::act
            _ => panic!("the card did not answer"),
        }
    }

    #[test]
    fn each_button_sends_its_own_answer() {
        let Some((mut app, found)) = window() else { return };
        for (keys, remove) in [(&[NamedKey::Enter][..], false), (&[NamedKey::Tab, NamedKey::Enter][..], true), (&[NamedKey::Escape][..], false)] {
            for games in [false, true] {
                (app.ui.converting, app.ui.games.looking_up) = (false, false);
                app.sent.clear();
                if games {
                    app.reconvert(vec!["/g/s".into()], None, false);
                } else {
                    app.convert(vec!["p0".into()], true);
                }
                app.copies_found(&found, None);
                let op = if games { "reconvert" } else { "convert" };
                assert!(sent(&app, op).is_empty(), "nothing before the answer");
                press(&mut app, keys);
                assert_eq!(sent(&app, op), [(7.0, remove)], "{op} {keys:?}");
            }
        }
    }

    #[test]
    fn the_question_says_the_core_of_reconvert_with() {
        for core in [None, Some("chips".to_string())] {
            let Some((mut app, _)) = window() else { return };
            app.sent.clear();
            app.reconvert_core(vec!["/g/s".into()], None, false, core.clone());
            let (_, fields) = app.sent.iter().find(|(name, _)| name == "copies").expect("it asks");
            assert_eq!((fields.get("kind").str(), fields.get("core").str()), ("games", core.as_deref().unwrap_or("")));
        }
    }

    #[test]
    fn without_a_card_nothing_is_removed() {
        let none = Json::parse(r#"{"id":7,"copies":[]}"#).unwrap();
        // copies found while another dialog is open: it stays, no card comes over it; none found; the converter could not look
        for case in ["busy", "none", "error"] {
            let Some((mut app, found)) = window() else { return };
            app.convert(vec!["p0".into()], true);
            match case {
                "busy" => {
                    app.message("a word from the converter".into());
                    app.copies_found(&found, None);
                    assert!(matches!(app.ui.overlay, Some(Overlay::Dialog(_))), "the dialog stays");
                }
                "none" => app.copies_found(&none, None),
                _ => app.copies_found(&found, Some("a share that went away".into())),
            }
            assert_eq!(sent(&app, "convert"), [(7.0, false)], "{case}");
        }
    }

    #[test]
    fn a_click_beside_the_card_keeps_them() {
        let Some((mut app, found)) = window() else { return };
        app.convert(vec!["p0".into()], true);
        app.copies_found(&found, None);
        let Some(Overlay::Sheet(card)) = &mut app.ui.overlay else { panic!("no card") };
        card.frame = Rect::new(100, 100, 400, 300);
        let Outcome::Act(action) = card.click(5, 5) else { panic!("it closes the card") };
        app.ui.overlay = None;
        app.sheet_answer(action, Answer::default());
        assert_eq!(sent(&app, "convert"), [(7.0, false)]);
    }

    #[test]
    fn a_window_closed_or_a_converter_gone_with_the_card_open_sends_nothing() {
        let Some((mut app, found)) = window() else { return };
        app.convert(vec!["p0".into()], true);
        app.copies_found(&found, None);
        app.ui.failure = Some("gone".into());
        app.ui.overlay = None;
        app.copies_go_on();
        assert!(sent(&app, "convert").is_empty());
    }

    #[test]
    fn a_card_that_another_message_replaces_keeps_the_copies_and_converts() {
        let Some((mut app, found)) = window() else { return };
        app.convert(vec!["p0".into()], true);
        app.copies_go_on();
        assert!(app.copies_looking() && sent(&app, "convert").is_empty(), "it waits for the converter");
        app.copies_found(&found, None);
        app.copies_go_on();
        assert!(sent(&app, "convert").is_empty(), "and for the player");
        app.message("a word from the converter".into());
        app.copies_go_on();
        assert_eq!(sent(&app, "convert"), [(7.0, false)]);
        assert!(matches!(app.ui.overlay, Some(Overlay::Dialog(_))) && app.ui.converting, "the message stays, the line runs");
        app.copies_go_on();
        assert_eq!(sent(&app, "convert").len(), 1);
    }

    #[test]
    fn a_press_made_while_another_waits_takes_its_turn() {
        let Some((mut app, found)) = window() else { return };
        let none = Json::parse(r#"{"id":8,"copies":[]}"#).unwrap();
        app.convert(vec!["p0".into()], true);
        app.reconvert(vec!["/g/s".into()], None, false);
        app.reconvert(vec!["/g/s".into()], None, false);
        app.copies_found(&none, None);
        assert_eq!((sent(&app, "convert").len(), sent(&app, "reconvert").len()), (1, 0));
        app.copies_go_on();
        app.copies_go_on();
        assert_eq!(sent(&app, "reconvert"), [(0.0, false)], "it joins the line, once, and is not asked about");
        // the other way round, and a search in the way when the answer comes: it waits for its end, with its answer
        let Some((mut app, _)) = window() else { return };
        app.reconvert(vec!["/g/s".into()], None, false);
        app.convert(vec!["p0".into()], true);
        app.copies_found(&found, None);
        app.ui.options.cleaning = true;
        press(&mut app, &[NamedKey::Tab, NamedKey::Enter]);
        app.copies_go_on();
        assert!(sent(&app, "reconvert").is_empty() && sent(&app, "copies").len() == 1);
        app.ui.options.cleaning = false;
        app.copies_go_on();
        assert_eq!(sent(&app, "reconvert"), [(7.0, true)]);
        app.copies_go_on();
        assert!(app.copies_looking() && sent(&app, "copies").len() == 2, "then the queue, asked about in its turn");
    }

    #[test]
    fn the_conversion_waits_for_the_answer_once_and_goes_on_whatever_it_is() {
        let Some((mut app, found)) = window() else { return };
        app.convert(vec!["p0".into()], true);
        assert!(app.copies_looking() && !app.ui.converting, "nothing starts before the converter has looked");
        assert_eq!(app.ui.status.0, "starting", "but the press is seen");
        app.convert(vec!["p0".into()], true);
        app.copies_found(&found, None);
        assert!(matches!(app.ui.overlay, Some(Overlay::Sheet(_))) && !app.ui.converting);
        app.ui.overlay = None;
        app.copies_answered(false);
        assert!(app.ui.converting && app.ui.extras.copies.waiting.is_none(), "Escape or Keep: the line starts all the same");
        app.convert(vec!["p0".into()], true);
        assert!(!app.copies_looking(), "rows that join a running line are not asked about");
        // nothing found, or a converter that could not look: no card
        for (answer, error) in [(Json::parse(r#"{"id":8,"copies":[]}"#).unwrap(), None), (Json::Null, Some("no".to_string()))] {
            app.ui.converting = false;
            app.convert(vec!["p0".into()], true);
            app.copies_found(&answer, error);
            assert!(app.ui.overlay.is_none() && app.ui.converting);
        }
        // Reconvert waits the same way
        app.ui.converting = false;
        app.reconvert(vec!["/g/s".into()], None, false);
        assert!(app.copies_looking() && !app.ui.games.looking_up);
        app.copies_found(&found, None);
        assert!(!app.ui.games.looking_up);
        app.copies_answered(true);
        assert!(app.ui.games.looking_up);
    }
}
