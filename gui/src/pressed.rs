//! What a press says (Arthur, 2 January 2027: « Les gens appuient sur un bouton, il se passe plus rien. Le bouton est grisé. »): a line of the log as soon as
//! a request that starts a job leaves, and why a button is grey, for its tooltip. Nothing is decided here: `Ui::enabled` is the rule, `Ui::why_grey` its
//! words.

use crate::app::Ui;
use crate::json::Json;
use crate::view::Btn;

/// The log's line of a request that starts a job, in English as all the log; None for any other. What the job says next is the converter's.
pub fn line(op: &str, fields: &Json) -> Option<String> {
    let keys = fields.get("keys").arr().len();
    let count = |many: usize, word: &str| format!("{many} {word}{}", if many == 1 { "" } else { "s" });
    let (games, yes) = (count(keys, "game"), |name: &str| fields.get(name).bool());
    Some(match op {
        "convert" if yes("android") => format!("Convert for the phone: {games} asked. Checking the tools and the ROMs…"),
        "convert" => format!("Convert: {games} asked. Checking the tools, the BIOS and the ROMs…"),
        "reconvert" => format!("Reconvert: {games} asked. Looking for the original ROMs…"),
        "games_rescan" => format!("Rescan: {games} to check again, each executable is read whole…"),
        "scan" => format!("Conversion list: looking through {}…", count(fields.get("paths").arr().len(), "file or folder").replace("file or folders", "files or folders")),
        "delete" => "Deleting the games chosen…".into(),
        "bundle_delete" => "Deleting the bundles chosen…".into(),
        "bundle_make" => format!("Making the bundle « {} » from {games}…", fields.get("name").str()),
        "covers_apply" if yes("go") => format!("Writing box art into {games}…"),
        "covers_open" => format!("Looking for the box art of {games}…"),
        "meta_search" => "Looking for the details of a game…".into(),
        "gamelists_write" => "Writing gamelist.xml for the front-ends…".into(),
        _ => return None,
    })
}

impl Ui {
    /// Why this button is grey, in the player's language; None when it is not, or when it is no matter of a moment (a player who has no account).
    pub fn why_grey(&self, btn: Btn) -> Option<String> {
        if !self.ready || self.enabled(btn) {
            return None;
        }
        let games = &self.games;
        let working = || if games.scan.as_ref().is_some_and(|scan| scan.on) { "grey_scan" } else { "grey_check" };
        // what keeps a line from being added to, or the program from another job, the first that is true
        let busy = || {
            if self.scanning.is_some() { Some("grey_reading") }
            else if self.stopping { Some("grey_stopping") }
            else if self.options.cleaning { Some("grey_cleaning") }
            else if self.extras.tools_checking { Some("grey_tools") }
            else if games.looking_up { Some("rom_searching") }
            else if self.knowledge.busy { Some("grey_base") }
            else { None }
        };
        let key = match btn {
            Btn::ScanGames | Btn::ScanAll | Btn::ScanFolder => working(),
            Btn::ScanStop => "stopping_word",
            Btn::Play if games.playing.is_some() => "grey_playing",
            Btn::Play => "grey_choose_one",
            Btn::Reconvert if games.working => working(),
            Btn::Reconvert => busy().filter(|_| !self.may_reconvert()).unwrap_or("grey_choose"),
            Btn::NewPaths if self.converting => "grey_converting",
            Btn::NewPaths if self.options_open => "grey_options",
            Btn::NewPaths => "grey_no_paths",
            Btn::AddRoms | Btn::AddFolder => "grey_options",
            Btn::GamesStop | Btn::Pause | Btn::Stop => if self.converting { "grey_stopping" } else { "grey_idle" },
            Btn::Convert | Btn::ConvertAll | Btn::Retry | Btn::Clear | Btn::Options | Btn::Knowledge | Btn::Update | Btn::Sign => {
                if self.options_open && !matches!(btn, Btn::Options | Btn::Update | Btn::Sign) {
                    "grey_options"
                } else if self.converting && !self.stopping && !matches!(btn, Btn::Convert | Btn::ConvertAll | Btn::Retry) {
                    "grey_converting"
                } else if let Some(key) = busy() {
                    key
                } else {
                    match btn {
                        Btn::Convert => "grey_choose",
                        Btn::Retry => "grey_no_failed",
                        Btn::Update => "grey_update",
                        _ => return None,
                    }
                }
            }
            _ => return None,
        };
        Some(self.tr(key))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::app::App;
    use crate::json::obj;

    const ALL: [Btn; 19] = [Btn::ScanGames, Btn::ScanAll, Btn::ScanFolder, Btn::ScanStop, Btn::Play, Btn::Reconvert, Btn::NewPaths, Btn::AddRoms, Btn::AddFolder, Btn::GamesStop, Btn::Pause,
                            Btn::Stop, Btn::Convert, Btn::ConvertAll, Btn::Retry, Btn::Clear, Btn::Options, Btn::Knowledge, Btn::Update];

    #[test]
    fn a_grey_button_always_says_why_and_a_live_one_never() {
        let Some(mut app) = App::for_tests() else { return };
        app.ui.ready = true;
        app.ui.strings = crate::i18n::Strings::of_repository("en");
        let states: [(&str, fn(&mut Ui)); 12] = [
            ("nothing", |_| {}), ("a scan", |ui| (ui.games.working, ui.games.scan) = (true, Some(crate::scan::Scan::begun(crate::scan::What::All)))), ("a rescan", |ui| ui.games.working = true),
            ("converting", |ui| ui.converting = true), ("stopping", |ui| (ui.converting, ui.stopping) = (true, true)), ("reading ROMs", |ui| ui.scanning = Some((1, 0, 3))),
            ("a clean-up", |ui| ui.options.cleaning = true), ("the base", |ui| ui.knowledge.busy = true), ("the tools", |ui| ui.extras.tools_checking = true), ("the ROMs looked for", |ui| ui.games.looking_up = true),
            ("Options", |ui| ui.options_open = true), ("an update", |ui| ui.extras.updating = true)];
        for (name, set) in states {
            let keep = app.ui.games.playing.take();
            set(&mut app.ui);
            for btn in ALL {
                let why = app.ui.why_grey(btn);
                assert_eq!(why.is_some(), !app.ui.enabled(btn), "{btn:?} in « {name} »: {why:?}");
                if let Some(why) = why {
                    assert!(!why.starts_with("grey_") && app.ui.tooltip_for(crate::view::Target::Button(btn)).unwrap().ends_with(&why), "{btn:?} in « {name} »");
                }
            }
            let ui = &mut app.ui;
            (ui.games.working, ui.games.scan, ui.converting, ui.stopping, ui.scanning, ui.options.cleaning) = (false, None, false, false, None, false);
            (ui.knowledge.busy, ui.extras.tools_checking, ui.games.looking_up, ui.options_open, ui.extras.updating, ui.games.playing) = (false, false, false, false, false, keep);
        }
    }

    #[test]
    fn a_press_that_starts_a_job_is_in_the_log_at_once() {
        let Some(mut app) = App::for_tests() else { return };
        let before = app.ui.log.lines.len();
        app.request("convert", obj([("keys", vec!["a".to_string(), "b".to_string()].into())]), crate::app::Pending::Ignore);
        assert_eq!(app.ui.log.lines.iter().skip(before).cloned().collect::<Vec<_>>(), ["Convert: 2 games asked. Checking the tools, the BIOS and the ROMs…"]);
        for op in ["games", "preferences", "games_present", "covers_apply", "games_refresh"] {
            assert!(line(op, &obj([])).is_none(), "{op}: nothing starts that the player asked");
        }
        assert_eq!(line("scan", &obj([("paths", vec!["x".to_string()].into())])).unwrap(), "Conversion list: looking through 1 file or folder…");
    }
}
