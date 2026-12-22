//! « Other copies of these games »: before a line starts, the exes the player made of games it converts again (`Sonic - Copy.exe`),
//! asked about once (Arthur, 22 December 2026). Keep them or remove them, for this line only: what joins it is not asked about, and
//! no answer keeps them. The exes the converter named itself are replaced without a question. The converter finds the copies and does
//! what is answered (ui_bridge_copies.py, player_copies.py); this file asks, then lets the conversion go on.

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

/// What waits for the answer: the queue's rows of Convert or Convert all, or the games of Reconvert.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Waiting {
    Queue { keys: Vec<String>, all: bool },
    Games { keys: Vec<String>, level: Option<String>, skip_missing: bool },
}

/// The question as it stands (extras_app::Extras): what waits, the question's number, and whether the converter still looks.
#[derive(Default)]
pub(crate) struct Asked {
    waiting: Option<Waiting>,
    number: f64,
    looking: bool,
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
        if self.copies_looking() {
            return;                         // pressed twice: the first one is on its way
        }
        let (keys, kind) = match &waiting {
            Waiting::Queue { keys, .. } => (keys.clone(), "queue"),
            Waiting::Games { keys, .. } => (keys.clone(), "games"),
        };
        // said at once: the look can take a moment (a network folder, many copies)
        match kind {
            "queue" => self.ui.set_status("starting", vec![("count", keys.len().into())]),
            _ => self.ui.games.note = Some(self.ui.tr("rom_searching")),
        }
        self.ui.extras.copies = Asked { waiting: Some(waiting), number: 0.0, looking: true };
        self.request("copies", obj([("keys", keys.into()), ("kind", kind.into())]), Pending::Extra(XPending::Copies));
    }

    /// Whether the converter still looks for them: Convert and Reconvert wait for its answer.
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
        let busy = matches!(self.ui.overlay, Some(Overlay::Dialog(_) | Overlay::Sheet(_) | Overlay::Picker(_) | Overlay::Prompt(_)));
        if error.is_some() || copies.is_empty() || busy {
            self.copies_answered(false);
            return;
        }
        self.ui.overlay = Some(Overlay::Sheet(sheet(&self.ui, &copies)));
    }

    /// The conversion that waited goes on, with the question's number when the answer is « Remove them ».
    pub(crate) fn copies_answered(&mut self, remove: bool) {
        let asked = std::mem::take(&mut self.ui.extras.copies);
        let answer = remove.then_some(asked.number);
        match asked.waiting {
            Some(Waiting::Queue { keys, all }) => self.convert_now(keys, all, answer),
            Some(Waiting::Games { keys, level, skip_missing }) => self.reconvert_now(keys, level, skip_missing, answer),
            None => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::i18n::Strings;
    use crate::overlay::Outcome;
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
    fn the_conversion_waits_for_the_answer_once_and_goes_on_whatever_it_is() {
        let Some(mut app) = App::for_tests() else { return };
        app.ui.extras.tools_ready = true;
        let row = r#"{"key":"p0","path":"/roms/S.md","title":"S","system":"md","size":1,"video_hint":"ntsc","status":""}"#;
        app.ui.queue.rows = vec![crate::model::Row::from_json(&Json::parse(row).unwrap())];
        let found = Json::parse(r#"{"id":7,"copies":[{"path":"/g/S - Copy","machine":"Mega Drive"}]}"#).unwrap();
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
