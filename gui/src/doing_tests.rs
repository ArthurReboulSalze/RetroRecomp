//! Each long job says itself from the press to its end, a failure included, and nothing else does (doing.rs).

use super::*;
use crate::app::{Action, App};
use crate::copies::Rows;
use crate::games_app::GAct;
use crate::i18n::Strings;
use crate::view::Btn;

fn json(text: &str) -> Json {
    Json::parse(text).unwrap()
}

/// A window with a Neo Geo row and a Mega Drive one, the build tools there.
fn window() -> Option<App> {
    let mut app = App::for_tests()?;
    app.ui.failure = None;
    app.ui.ready = true;
    app.ui.strings = Strings::of_repository("en");
    app.ui.extras.tools_ready = true;
    app.ui.queue.rows = [("n", "ng"), ("m", "md")].map(|(key, system)| crate::model::Row::from_json(&json(&format!(
        r#"{{"key":"{key}","path":"/roms/{key}","title":"{key}","system":"{system}","size":1,"video_hint":"ntsc","status":""}}"#)))).into();
    Some(app)
}

/// What shows once it has lasted, whatever its beginning.
fn said(app: &mut App) -> Option<(String, Option<f32>)> {
    app.ui.doing_tick(Instant::now());
    if app.ui.jobs.since.is_some() {
        app.ui.doing_settled();
    }
    app.ui.doing().map(|doing| {
        assert!(doing.turns, "{}", doing.words);
        (doing.words, doing.share)
    })
}

fn words(app: &mut App) -> String {
    said(app).map(|(words, _)| words).unwrap_or_default()
}

#[test]
fn a_job_shorter_than_a_third_of_a_second_never_shows_and_a_longer_one_wakes_the_window() {
    let Some(mut app) = window() else { return };
    let at = Instant::now();
    assert_eq!(app.ui.doing_tick(at), (false, None));
    app.scan(vec!["/roms".into()], false);
    assert_eq!(app.ui.doing_tick(at), (false, Some(at + SHORT)), "the window wakes to show it, whatever else moves");
    assert_eq!(app.ui.doing_at(at + SHORT / 2), None);
    app.on_event("scan_done", &json(r#"{"again":[]}"#));
    assert_eq!(app.ui.doing_tick(at + SHORT / 2), (false, None), "it came and went unseen");
    // a longer one comes once, stays without a break from one step to the next, and goes with its end
    app.scan(vec!["/roms".into()], false);
    app.ui.doing_tick(at);
    assert_eq!(app.ui.doing_tick(at + SHORT), (true, None));
    app.scan(vec!["/more".into()], false);
    app.on_event("scan_done", &json(r#"{"again":[]}"#));
    assert_eq!(app.ui.doing_tick(at + SHORT), (false, None), "the scan that waited follows it at once");
    assert!(app.ui.doing_at(at + SHORT).is_some());
    app.on_event("scan_done", &json(r#"{"again":[]}"#));
    assert_eq!(app.ui.doing_at(at + SHORT), None);
    assert_eq!(app.ui.doing_tick(at + SHORT), (true, None));
    // only « Moderne » draws again for it
    app.scan(vec!["/roms".into()], false);
    said(&mut app);
    assert!(!app.ui.doing_turns(), "today's style is as it was");
    app.ui.style = crate::theme::WindowStyle::Modern;
    assert!(app.ui.doing_turns());
}

#[test]
fn games_being_added_say_so_from_the_drop_to_the_end() {
    let Some(mut app) = window() else { return };
    app.scan(vec!["/roms/big.iso".into()], false);
    assert_eq!(words(&mut app), "Looking for games… 0 files found");
    app.on_event("scan_progress", &json(r#"{"found":31,"done":0,"total":0}"#));
    assert_eq!(said(&mut app), Some(("Looking for games… 31 files found".into(), None)));
    app.on_event("scan_progress", &json(r#"{"found":1,"done":0,"total":1}"#));
    assert_eq!(said(&mut app), Some(("Reading the games… 0 / 1".into(), Some(0.0))), "one long file");
    app.on_event("scan_progress", &json(r#"{"found":4,"done":3,"total":4}"#));
    assert_eq!(said(&mut app), Some(("Reading the games… 3 / 4".into(), Some(0.75))));
    app.on_event("scan_done", &json(r#"{"again":[]}"#));
    assert_eq!(said(&mut app), None);
    // refused
    app.scan(vec!["/roms".into()], false);
    assert!(said(&mut app).is_some());
    app.on_answer(Pending::Scan, Json::Null, Some("no".into()));
    assert_eq!(said(&mut app), None);
    // nobody asked for it: silent until it lasts, as the log
    app.scan(vec!["/roms".into()], true);
    assert_eq!(said(&mut app), None);
    app.ui.scan_tick(Instant::now() + Duration::from_secs(2));
    assert!(said(&mut app).is_some());
    // the list cleared: what is still read is for nothing, and its figures are another list's
    app.on_event("scan_progress", &json(r#"{"found":4,"done":3,"total":4}"#));
    app.ui.queue_cleared();
    assert_eq!(said(&mut app), Some(("Stopping…".into(), None)));
    app.on_event("scan_done", &json(r#"{"again":[]}"#));
    assert_eq!(said(&mut app), None);
    // a machine's folder, from the ROM folders: walked before its scan, which the window did not ask for
    app.extra_act(crate::extras::XAct::RomsAdd("md".into()));
    assert_eq!(words(&mut app), "Looking for games… 0 files found");
    app.on_answer(Pending::Extra(XPending::RomsAdd("md".into())), json(r#"{"count":2}"#), None);
    app.on_event("scan_progress", &json(r#"{"found":2,"done":1,"total":2}"#));
    assert_eq!(words(&mut app), "Reading the games… 1 / 2");
    app.on_event("scan_done", &json(r#"{"again":[]}"#));
    app.extra_act(crate::extras::XAct::RomsAdd("md".into()));
    app.on_answer(Pending::Extra(XPending::RomsAdd("md".into())), Json::Null, Some("no".into()));
    assert_eq!(said(&mut app), None);
}

#[test]
fn a_press_of_convert_says_it_is_prepared_until_the_first_game_and_not_while_a_card_waits() {
    let Some(mut app) = window() else { return };
    app.ui.extras.tools_ready = false;
    app.convert_rows(vec!["n".into(), "m".into()], true, Rows::All);
    assert_eq!(words(&mut app), "Preparing…", "the build tools");
    app.extra_answer(XPending::ToolsCheck(vec!["n".into(), "m".into()], Rows::All), &json(r#"{"ready":true}"#), None);
    assert_eq!(words(&mut app), "Preparing…", "the BIOS");
    app.bios_found(&json(r#"{"ask":true}"#), None);
    assert!(app.ui.overlay.is_some() && said(&mut app).is_none(), "the card waits for the player");
    app.ui.overlay = None;
    app.firmware_answered(Some("own"));
    assert_eq!(words(&mut app), "Preparing…");
    app.bios_saved(&json(r#"{"option":"ng_firmware","value":"own"}"#), None);
    assert_eq!(words(&mut app), "Preparing…", "the BIOS of another machine");
    app.bios_found(&json(r#"{"ask":false}"#), None);
    assert!(app.copies_looking());
    assert_eq!(words(&mut app), "Preparing…", "the copies");
    app.copies_found(&json(r#"{"id":1,"copies":[{"path":"/g/S - Copy","machine":"Mega Drive"}]}"#), None);
    assert!(said(&mut app).is_none(), "its card");
    app.ui.overlay = None;
    app.copies_answered(false);
    assert!(app.ui.converting);
    assert_eq!(words(&mut app), "Preparing…", "the line");
    app.on_event("counts", &json(r#"{"running":1,"done":0,"total":2,"converting":true,"line":1}"#));
    assert_eq!(said(&mut app), None, "the queue's figures say the rest");
    app.on_event("line_done", &json(r#"{"line":1}"#));
    assert_eq!(said(&mut app), None);
    // refused by the converter, Stop pressed meanwhile: nothing stays, and Convert can be pressed again
    app.convert(vec!["m".into()], true);
    app.copies_found(&json(r#"{"id":2,"copies":[]}"#), None);
    assert!(said(&mut app).is_some());
    app.ui.stopping = true;
    app.on_answer(Pending::Convert { before: Vec::new(), new_line: true, keys: vec!["m".into()] }, Json::Null, Some("no games folder".into()));
    assert!(said(&mut app).is_none() && !app.ui.converting && app.ui.may_add());
    // each look that fails goes on, or says why; the card of the BIOS closed starts nothing
    app.ui.overlay = None;
    app.convert(vec!["n".into()], true);
    app.bios_found(&json(r#"{"ask":true}"#), None);
    app.firmware_answered(None);
    assert_eq!(said(&mut app), None);
    app.convert(vec!["n".into()], true);
    app.bios_found(&json(r#"{"ask":true}"#), None);
    app.firmware_answered(Some("own"));
    app.bios_saved(&Json::Null, Some("a full disk".into()));
    assert_eq!(said(&mut app), None);
}

#[test]
fn a_reconversion_says_its_search_but_not_while_a_folder_is_asked_for() {
    let Some(mut app) = window() else { return };
    app.reconvert(vec!["/g/s".into()], None, false);
    assert_eq!(words(&mut app), "Finding original ROMs…");
    app.copies_found(&json(r#"{"id":1,"copies":[]}"#), None);
    assert!(app.ui.games.looking_up);
    assert_eq!(words(&mut app), "Finding original ROMs…");
    app.on_event("lookup_ask", &json(r#"{"console":"NES","count":1,"titles":["G"],"again":true}"#));
    assert_eq!(said(&mut app), None);
    app.ui.overlay = None;
    app.games_act(GAct::LookupSkip);
    assert_eq!(words(&mut app), "Finding original ROMs…");
    app.on_event("lookup_end", &json(r#"{"started":false}"#));
    assert_eq!(said(&mut app), None);
    app.reconvert_now(vec!["/g/s".into()], None, false, None, None);
    app.on_answer(Pending::Games(GPending::Reconvert), Json::Null, Some("no".into()));
    assert_eq!(said(&mut app), None);
}

#[test]
fn a_reconversion_put_off_shows_its_line_and_gives_pause_and_stop() {
    let Some(mut app) = window() else { return };
    app.on_event("line_done", &json(r#"{"line":3}"#));
    app.on_event("lookup_end", &json(r#"{"started":false}"#));
    assert!(!app.ui.enabled(Btn::Stop));
    // the numbers of the line that ended, late: nothing runs
    app.on_event("counts", &json(r#"{"running":1,"done":4,"total":5,"paused":true,"converting":true,"reconverting":true,"line":3}"#));
    assert!(!app.ui.converting && !app.ui.paused && app.ui.counts == (0, 0, 0));
    // a line for a phone alone is the strip's (phone_work)
    app.on_event("counts", &json(r#"{"running":1,"done":0,"total":1,"converting":true,"reconverting":false,"line":4}"#));
    assert!(!app.ui.converting);
    app.on_event("line_done", &json(r#"{"line":4}"#));
    for style in [crate::theme::WindowStyle::default(), crate::theme::WindowStyle::Modern] {
        app.ui.style = style;
        let line = app.ui.jobs.line_over + 1.0;
        app.on_event("counts", &json(&format!(r#"{{"running":0,"done":0,"total":2,"converting":true,"reconverting":true,"line":{line}}}"#)));
        assert!(app.ui.converting && app.ui.games.reconverting && app.ui.enabled(Btn::Pause) && app.ui.enabled(Btn::Stop) && app.ui.enabled(Btn::GamesStop));
        assert_eq!((app.ui.counts, app.ui.games.note.clone()), ((0, 0, 2), Some("Recompiling selected games…".into())));
        app.on_event("line_done", &json(&format!(r#"{{"line":{line},"counts":{{"success":2}}}}"#)));
        assert!(!app.ui.converting && !app.ui.games.reconverting && !app.ui.enabled(Btn::Stop) && said(&mut app).is_none());
    }
}

#[test]
fn a_step_of_the_first_minute_is_said_when_the_strip_does_not() {
    let Some(mut app) = window() else { return };
    app.ui.converting = true;
    let step = |app: &mut App, text: &str| app.on_event("prep", &json(text));
    assert_eq!(words(&mut app), "Preparing…");
    step(&mut app, r#"{"stage":"base_ask","figures":{}}"#);
    assert_eq!(words(&mut app), "Checking the paths database…");
    step(&mut app, r#"{"stage":"base_full","figures":{"done":"1 MB","total":"4 MB"},"done":1000000,"total":4000000}"#);
    assert!(app.ui.strip.has(strip::BASE) && said(&mut app).is_none(), "the strip's own line");
    step(&mut app, r#"{"stage":"base_import","figures":{"done":30,"total":120}}"#);
    assert_eq!(said(&mut app), Some(("Shared base: adding its paths 30 / 120".into(), Some(0.25))));
    app.on_event("counts", &json(r#"{"running":1,"done":0,"total":2}"#));
    assert!(said(&mut app).is_some(), "a game runs, and this is what it does");
    // held by Pause: said, still
    (app.ui.paused, app.ui.held) = (true, true);
    assert_eq!(app.ui.doing().map(|doing| doing.turns), Some(false));
    (app.ui.paused, app.ui.held) = (false, false);
    step(&mut app, r#"{"stage":null,"figures":{}}"#);
    assert_eq!(said(&mut app), None);
    // a line that fails in the middle of one
    step(&mut app, r#"{"stage":"merge","figures":{"done":1,"total":2}}"#);
    assert!(said(&mut app).is_some());
    app.on_event("line_done", &json(r#"{"fatal":"the build tools vanished"}"#));
    assert_eq!(said(&mut app), None);
}

#[test]
fn stop_is_heard_at_once_and_said_until_the_line_ends() {
    for (now, wanted) in [(true, "Stopping…"), (false, "Stopping after the running games…")] {
        let Some(mut app) = window() else { return };
        app.ui.converting = true;
        app.on_event("counts", &json(r#"{"running":1,"done":0,"total":2}"#));
        app.stop_line(now);
        assert_eq!(app.ui.doing().map(|doing| doing.words).as_deref(), Some(wanted), "without waiting for the next turn");
        app.on_event("counts", &json(r#"{"running":1,"done":0,"total":2,"stopping":true}"#));
        assert_eq!(words(&mut app), wanted);
        app.on_event("line_done", &json("{}"));
        assert_eq!(said(&mut app), None);
        // the next line's is its own
        (app.ui.converting, app.ui.stopping) = (true, true);
        assert_eq!(words(&mut app), "Stopping…");
    }
}

#[test]
fn games_and_bundles_being_deleted_say_how_far_until_the_answer() {
    let Some(mut app) = window() else { return };
    for error in [None, Some("no".to_string())] {
        app.sheet_answer(Action::Games(GAct::DeleteGo), Default::default());
        assert_eq!(said(&mut app), Some(("Deleting…".into(), None)));
        app.on_event("deleting", &json(r#"{"done":1,"total":4}"#));
        assert_eq!(said(&mut app), Some(("Deleting…".into(), Some(0.25))));
        app.on_answer(Pending::Games(GPending::Delete), json(r#"{"done":4,"errors":[]}"#), error);
        assert_eq!(said(&mut app), None);
        app.on_event("deleting", &json(r#"{"done":1,"total":4}"#));
        assert_eq!(said(&mut app), None, "never after its end");
    }
    app.sheet_answer(Action::Bundle(crate::bundle_app::BAct::DeleteGo), Default::default());
    assert_eq!(words(&mut app), "Deleting…");
    app.on_answer(Pending::Games(GPending::Bundle(BPending::Delete)), Json::Null, Some("no".into()));
    assert_eq!(said(&mut app), None);
}

#[test]
fn box_art_written_into_games_says_so_wherever_it_was_asked() {
    let Some(mut app) = window() else { return };
    for front_end in [false, true] {
        let ask = |app: &mut App| match front_end {
            true => app.wall_act(crate::wall::WAct::ApplyGo(vec!["/g/s".into()])),
            false => app.games_act(GAct::ApplyCoversGo(vec!["/g/s".into()])),
        };
        ask(&mut app);
        assert_eq!(said(&mut app), Some(("Applying the box art…".into(), None)));
        app.on_event("covers_writing", &json(r#"{"done":0,"total":2}"#));
        app.on_answer(Pending::Games(GPending::CoversWritten), json(r#"{"ready":2}"#), None);
        app.on_event("covers_writing", &json(r#"{"done":1,"total":2}"#));
        assert_eq!(said(&mut app), Some(("Applying the box art…".into(), Some(0.5))));
        app.on_event("covers_writing", &json(r#"{"done":2,"total":2}"#));
        assert_eq!(said(&mut app), None);
        ask(&mut app);
        app.on_answer(Pending::Games(GPending::CoversWritten), Json::Null, Some("no".into()));
        assert_eq!(said(&mut app), None);
        app.ui.overlay = None;
    }
    // the question alone writes nothing
    app.games_act(GAct::ApplyCovers);
    assert_eq!(said(&mut app), None);
}

#[test]
fn a_converter_that_is_gone_does_nothing_any_more() {
    let Some(mut app) = window() else { return };
    app.scan(vec!["/roms".into()], false);
    app.sheet_answer(Action::Games(GAct::DeleteGo), Default::default());
    assert!(said(&mut app).is_some());
    app.ui.failure = Some("gone".into());
    assert_eq!(said(&mut app), None);
}
