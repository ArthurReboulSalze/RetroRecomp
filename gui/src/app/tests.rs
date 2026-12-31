//! The app's own tests: the queue, the log, the questions, the closing.

use super::*;

#[test]
fn the_queue_says_where_a_rom_is_cut_in_its_column_and_whole_under_the_pointer() {
    let Some(mut app) = App::for_tests() else { return };
    let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
    let mut text = Text::load(&assets, false).unwrap();
    let row = |json: &str| crate::model::Row::from_json(&Json::parse(json).unwrap());
    app.ui.queue.rows = vec![
        row(r#"{"key":"a","path":"/roms/snes/Zelda.sfc","title":"A title much too long for the column it is written in, whatever is done"}"#),
        row(r#"{"key":"b","path":"/datas/psx/0123/FF7.m3u","files":["/iso/FF7/FF7 (Disc 1).cue","/iso/FF7/FF7 (Disc 2).cue"],"title":"FF7"}"#),
        row(r#"{"key":"c","path":"/arcade/Bloodwych.lha","files":[],"variant":"Bloodwych/Extended.slave","title":"Bloodwych"}"#)];
    app.layout = view::layout(&app.ui, &mut text, Scale(1.0), (1120, 940));
    app.text = Some(text);
    let over = |app: &mut App, column: crate::model::Column| {
        let &(_, at, w) = app.layout.columns.iter().find(|(placed, _, _)| *placed == column).unwrap();
        app.mouse = (app.layout.heading.x + at + w / 2, app.layout.body.y + 5);
    };
    over(&mut app, crate::model::Column::File);
    assert_eq!(app.row_hint(0).as_deref(), Some("/roms/snes/Zelda.sfc"), "once, whole");
    assert_eq!(app.row_hint(1).as_deref(), Some("/iso/FF7/FF7 (Disc 1).cue\n/iso/FF7/FF7 (Disc 2).cue"), "the discs, not the playlist made here");
    over(&mut app, crate::model::Column::Title);
    assert!(app.row_hint(0).unwrap().ends_with("whatever is done\n/roms/snes/Zelda.sfc"));
    assert_eq!(app.row_hint(2).as_deref(), Some("/arcade/Bloodwych.lha\n› Bloodwych/Extended.slave"), "which game of the archive");
    // by file name, whatever the folder, both ways
    let at = app.layout.columns.iter().position(|(column, _, _)| *column == crate::model::Column::File).unwrap();
    let keys = |app: &App| app.ui.queue.rows.iter().map(|row| row.key.clone()).collect::<String>();
    app.sort_by(at);
    assert_eq!(keys(&app), "cba");
    app.sort_by(at);
    assert_eq!(keys(&app), "abc");
    // the list of the English window at its first size is 934 wide: every column has its designed width there
    assert_eq!(crate::model::COLUMNS.iter().map(|column| column.caption().1).sum::<i32>(), 934);
}

#[test]
fn a_line_that_converted_a_game_with_disc_exes_asks_once_to_remove_them() {
    // the row's display status is « created », never « success »: the question must come from the result (review, 21 Dec 2026)
    let Some(mut app) = App::for_tests() else { return };
    app.ui.strings.set([("earlier_notice", "Old exes:\n{names}\n\nRemove them?"), ("delete_game_final", "Deleted for good.")].iter()
        .map(|(key, text)| (key.to_string(), text.to_string())).collect());
    app.ui.queue.rows = vec![crate::model::Row::from_json(&Json::parse(
        r#"{"key":"p0","path":"/roms/G.m3u","title":"G","system":"psx","size":1,"video_hint":"ntsc","status":"waiting"}"#).unwrap())];
    let result = Json::parse(r#"{"key":"p0","result":{"status":"success","executable":"/g/G (3).exe",
        "earlier":[{"disc":1,"executable":"/g/G.exe","trash":true},{"disc":2,"executable":"/g/G (2).exe","trash":false}]}}"#).unwrap();
    app.on_event("job_result", &result);
    assert_eq!(app.ui.queue.rows[0].status, "created");
    app.on_event("line_done", &Json::parse("{}").unwrap());
    let Some(Overlay::Dialog(dialog)) = &app.ui.overlay else { panic!("the Remove / Keep question is shown") };
    assert!(dialog.message.contains("G.exe") && dialog.message.contains("G (2).exe"), "{}", dialog.message);
    assert_eq!(dialog.message, "Old exes:\n• G.exe\n• G (2).exe\n\nRemove them?\n\nDeleted for good.", "one exe without a Recycle Bin");
    assert!(matches!(&dialog.choices[0].action, Action::Extra(crate::extras::XAct::EarlierRemove(keys)) if keys == &["p0".to_string()]));
    assert!(dialog.choices[1].primary, "Keep is the default");
    app.ui.overlay = None;
    app.on_event("line_done", &Json::parse("{}").unwrap());
    assert!(app.ui.overlay.is_none(), "asked once per row");
}

#[test]
fn a_lookup_question_another_card_replaced_is_asked_again_until_it_is_answered() {
    let Some(mut app) = App::for_tests() else { return };
    let asked = |app: &App| matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog))
        if dialog.choices.iter().any(|choice| matches!(choice.action, Action::Games(crate::games_app::GAct::LookupCancel))));
    app.on_event("lookup_ask", &Json::parse(r#"{"console":"NES","count":1,"titles":["G"],"again":true}"#).unwrap());
    assert!(asked(&app));
    app.offer_compiled(vec!["a".to_string()]);
    assert!(!asked(&app) && !app.lookup_again(), "the other card is read first");
    app.ui.overlay = None;
    assert!(app.lookup_again() && asked(&app));
    app.ui.overlay = None;
    app.games_act(crate::games_app::GAct::LookupCancel);
    assert!(!app.lookup_again() && app.ui.overlay.is_none(), "answered: never asked again");
}

#[test]
fn the_converted_games_prompt_removes_or_keeps_and_escape_keeps() {
    let mut strings = Strings::default();
    strings.set([("compiled_prompt", "{count} games are already converted. Remove them from the list?"),
                 ("compiled_remove", "Remove them"), ("compiled_keep", "Keep them")].iter()
        .map(|(key, text)| (key.to_string(), text.to_string())).collect());
    let keys = vec!["a".to_string(), "b".to_string()];
    let (message, choices, escape) = compiled_prompt(&strings, keys.clone());
    assert_eq!(message, "2 games are already converted. Remove them from the list?");
    assert_eq!(choices.iter().map(|choice| choice.label.as_str()).collect::<Vec<_>>(), ["Remove them", "Keep them"]);
    assert!(matches!(&choices[0].action, Action::LeaveCompiled(removed) if *removed == keys), "the first button takes the rows out");
    assert!(matches!(&choices[1].action, Action::KeepCompiled(kept) if *kept == keys), "the second keeps them");
    assert!(choices[1].primary && !choices[0].primary, "keeping is the default");
    assert!(matches!(escape, Action::KeepCompiled(_)), "Escape changes nothing");
}

#[test]
fn a_change_of_size_scale_or_view_makes_the_layout_stale() {
    // the hit test rebuilds the layout when this key differs from the one it was built for (the full-screen switch, a resize, a DPI change)
    let mut ui = Ui::new();
    let base = layout_key(&ui, (1120, 800), 1.0);
    assert_eq!(base, layout_key(&ui, (1120, 800), 1.0));
    assert_ne!(base, layout_key(&ui, (1920, 1080), 1.0), "resized");
    assert_ne!(base, layout_key(&ui, (1120, 800), 1.5), "scale changed");
    ui.wall.open = true;
    let front_end = layout_key(&ui, (1120, 800), 1.0);
    assert_ne!(base, front_end, "the front-end opened");
    ui.wall.fullscreen = true;
    assert_ne!(front_end, layout_key(&ui, (1120, 800), 1.0), "full screen switched on at the same size");
    let mut ui = Ui::new();
    ui.style = crate::theme::WindowStyle::Modern;
    let modern = layout_key(&ui, (1120, 800), 1.0);
    assert_ne!(base, modern, "the other style, as soon as it is picked");
    ui.bar_closed = Some(true);
    assert_ne!(modern, layout_key(&ui, (1120, 800), 1.0), "its bar folded");
}

#[test]
fn the_style_comes_with_each_hello_and_a_bar_folded_meanwhile_stays_so() {
    let Some(mut app) = App::for_tests() else { return };
    let hello = |style: &str, closed: &str| Json::parse(&format!(r#"{{"protocol":1,"window_style":{style},"bar_closed":{closed}}}"#)).unwrap();
    app.ui.ready = false;
    app.hello(&hello(r#""modern""#, "false"));
    assert_eq!((app.ui.style.name(), app.ui.bar_closed), ("modern", Some(false)), "the start's own");
    app.ui.bar_closed = Some(true);         // folded before the converter answered
    app.hello(&hello(r#""modern""#, "false"));
    assert_eq!((app.ui.style.name(), app.ui.bar_closed), ("modern", Some(true)));
    for (style, closed) in [("null", "null"), (r#""x""#, r#""x""#)] {
        app.ui.ready = false;
        app.hello(&hello(style, closed));
        assert_eq!((app.ui.style.name(), app.ui.bar_closed), ("classic", None), "{style}");
    }
}

#[test]
fn a_preparation_gives_the_status_line_back_and_a_base_update_says_it_ended() {
    let mut ui = Ui::new();
    ui.strings.set([("prep_base_ask".to_string(), "asking".to_string())].into_iter().collect());
    let figures = Json::parse("{}").unwrap();
    ui.set_status("ready", Vec::new());
    ui.preparation(&Json::Str("base_ask".into()), &figures);
    ui.preparation(&Json::Null, &figures);
    assert_eq!(ui.status.0, "ready", "a base update outside a batch never leaves « batch running »");
    ui.strings.set([("base_updated".to_string(), "updated to {version}".to_string())].into_iter().collect());
    let before = ui.log.lines.len();
    ui.preparation(&Json::Str("base_done".into()), &Json::parse(r#"{"version":2,"size":"1 KiB"}"#).unwrap());
    assert_eq!(ui.status.0, "base_updated");
    assert_eq!(ui.log.lines.len(), before, "the services write that line: the window never writes it a second time");
}

#[test]
fn only_an_error_text_is_a_failure_and_a_games_error_is_not() {
    // « Report a problem » showed an empty box and no form (9 Dec 2026): the preview's answer carried the game's error,
    // empty for a manual report, under the key that means a failed request. It is `game_error` now.
    let preview = Json::parse(r#"{"re":4,"signed_in":true,"game_error":"","preview":"","required":true}"#).unwrap();
    assert_eq!(failure_of(&preview), None);
    let failed_game = Json::parse(r#"{"re":5,"game_error":"the build failed","preview":"error:\nthe build failed"}"#).unwrap();
    assert_eq!(failure_of(&failed_game), None, "a game that failed is still a report to write");
    assert_eq!(failure_of(&Json::parse(r#"{"re":6,"error":"the service is unreachable"}"#).unwrap()).as_deref(), Some("the service is unreachable"));
    assert_eq!(failure_of(&Json::parse(r#"{"re":7,"error":null}"#).unwrap()), None);
}

#[test]
fn an_import_writes_its_found_files_its_reading_now_and_then_and_always_its_end() {
    // Vicious, 16 December 2026: « Looking for games… 0 files found » while 121 were, then « Reading… 1 / 121 » and nothing more
    let mut ui = Ui::new();
    ui.strings.set([("import_scanning", "Found {count}"), ("import_reading", "Read {done} / {total}"), ("drop_added", "{count} added")]
        .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
    let start = Instant::now();
    let at = |ms: u64| start + Duration::from_millis(ms);
    ui.import_progress("import_scanning", vec![("count", 0usize.into())], at(0));
    ui.import_progress("import_scanning", vec![("count", 40usize.into())], at(300));
    for done in 1..=121usize {
        ui.import_progress("import_reading", vec![("done", done.into()), ("total", 121usize.into())], at(400 + done as u64 * 40));
    }
    ui.import_end();
    ui.set_status("drop_added", vec![("count", 12usize.into())]);
    let lines: Vec<&str> = ui.log.lines.iter().map(String::as_str).collect();
    assert_eq!(lines.first(), Some(&"Found 121"), "the files found, as many as are read; never « 0 »: {lines:?}");
    assert_eq!(lines.last(), Some(&"12 added"));
    assert_eq!(lines[lines.len() - 2], "Read 121 / 121", "the reading ends on its last figures");
    assert!(lines.len() <= 6, "now and then, not a line a file: {lines:?}");
    assert!(lines.windows(2).all(|pair| pair[0] != pair[1]), "never the same line twice");
    // a short import: its ends only
    ui.log.clear();
    ui.import_progress("import_reading", vec![("done", 1usize.into()), ("total", 2usize.into())], at(9000));
    ui.import_progress("import_reading", vec![("done", 2usize.into()), ("total", 2usize.into())], at(9100));
    ui.import_end();
    assert_eq!(ui.log.lines.iter().map(String::as_str).collect::<Vec<_>>(), ["Read 2 / 2"]);
}

/// F2 (1.20.0): a start that reads files again said nothing for minutes; it speaks once it lasts, and gives the status back.
#[test]
fn a_silent_scan_speaks_once_it_lasts_and_gives_the_status_back() {
    let said = |ui: &Ui| ui.strings.f(&ui.status.0, &ui.status.1.iter().map(|(name, value)| (name.as_str(), value.clone())).collect::<Vec<_>>());
    let mut ui = Ui::new();
    ui.strings.set([("import_scanning", "Found {count}"), ("import_reading", "Read {done} / {total}"), ("queue_restored", "{count} restored")]
        .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
    let start = Instant::now();
    let at = |ms: u64| start + Duration::from_millis(ms);
    ui.set_status("queue_restored", vec![("count", 7usize.into())]);
    let (before, lines) = (said(&ui), ui.log.lines.len());
    ui.scan_started(true, at(0));
    for done in 0..=5000 {
        ui.scan_figures((5000, done, 5000), at(900));
    }
    ui.scan_over();
    assert_eq!((said(&ui), ui.log.lines.len()), (before.clone(), lines), "a restore without reading says nothing");
    ui.scan_started(true, at(0));
    ui.scan_figures((300, 12, 300), at(400));
    assert_eq!(ui.scan_tick(at(500)), (false, Some(at(1000))), "the window wakes for it, whatever the file takes");
    assert_eq!(said(&ui), before);
    assert_eq!(ui.scan_tick(at(1000)), (true, None));
    assert_eq!(said(&ui), "Read 12 / 300");
    ui.scan_figures((300, 13, 300), at(1010));
    assert_eq!(said(&ui), "Read 13 / 300");
    ui.scan_figures((300, 300, 300), at(90_000));
    ui.scan_over();
    assert_eq!(said(&ui), before, "« Use Convert to resume » again");
    assert_eq!(ui.log.lines.back().map(String::as_str), Some("Read 300 / 300"));
    ui.scan_started(false, at(0));
    ui.scan_figures((3, 0, 3), at(1));
    assert_eq!(said(&ui), "Read 0 / 3", "a drop speaks at once");
}

/// F1 (1.20.0): rows on their way when « Clear list » is pressed came back in the emptied list.
#[test]
fn what_a_cleared_queue_still_sends_is_dropped() {
    let said = |ui: &Ui| ui.strings.f(&ui.status.0, &ui.status.1.iter().map(|(name, value)| (name.as_str(), value.clone())).collect::<Vec<_>>());
    let mut ui = Ui::new();
    ui.strings.set([("import_reading", "Read {done} / {total}"), ("ready", "Ready")].map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
    let of = |text: &str| Json::parse(text).unwrap();
    let (first, second) = (of(r#"{"ev":"rows","rows":[],"epoch":0}"#), of(r#"{"ev":"rows","rows":[],"epoch":1}"#));
    ui.queue.rows = vec![Row::from_json(&of(r#"{"key":"r0","path":"/a.sms","status":"waiting"}"#))];
    ui.queue.selected.insert("r0".into());
    ui.scan_started(false, Instant::now());
    ui.scan_figures((300, 12, 300), Instant::now());
    assert!(ui.of_this_queue(&first));
    assert_eq!(ui.queue_cleared(), 1);
    assert!(ui.queue.rows.is_empty() && ui.queue.selected.is_empty());
    assert_eq!(said(&ui), "Ready", "not « Read 12 / 300 » over an empty list");
    assert!(!ui.of_this_queue(&first), "read before the clear");
    assert!(ui.of_this_queue(&second) && ui.of_this_queue(&of(r#"{"rows":[]}"#)));
    assert!(ui.scanning.is_some(), "the next scan waits for the end of the one stopped");
    assert_eq!(ui.queue_cleared(), 2);
    assert!(!ui.of_this_queue(&second));
}

#[test]
fn the_log_says_a_drop_the_shared_settings_once_and_each_result_once() {
    // Arthur, 16 December 2026: the window talks through the log only; the left panel's sentences are written there as they happen
    let mut ui = Ui::new();
    ui.strings.set([("shared", "One system, one set of settings."), ("drop_added", "{count} ROMs added."),
                    ("fallback_cycles", "Fallback: {cycles} cycles")].map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
    let row = |key: &str, status: &str, result: &str| {
        let mut row = crate::model::Row::from_json(&Json::parse(&format!(r#"{{"key":"{key}","title":"Game {key}","system":"sms","status":"{status}"}}"#)).unwrap());
        row.result = Json::parse(if result.is_empty() { "{}" } else { result }).unwrap();
        row
    };
    ui.queue.rows = vec![row("a", "created", r#"{"status":"success","interpreter_cycles":12}"#), row("b", "error", r#"{"status":"error","message":"the build failed"}"#),
                         row("c", "waiting", "")];
    ui.set_status("drop_added", vec![("count", 3usize.into())]);
    ui.shared_to_log();
    ui.shared_to_log();
    ui.result_to_log("a");
    ui.result_to_log("c");
    ui.log.push("the build failed");
    ui.result_to_log("b");
    ui.result_to_log("gone");
    let lines: Vec<&str> = ui.log.lines.iter().map(String::as_str).collect();
    assert_eq!(lines.len(), 4, "the drop, the shared settings once, one result; a ROM still waiting says nothing, and a failure the \
                                services wrote already is not written twice: {lines:?}");
    assert_eq!(&lines[..2], ["3 ROMs added.", "One system, one set of settings."]);
    assert!(lines[2].starts_with("Game a — Fallback: 12 cycles"), "its name and what ran on the interpreter: {}", lines[2]);
}

/// The row says why in the player's language, the log in English (`message_log`), and a failure of several lines the services
/// already wrote is not written again.
#[test]
fn a_failure_is_in_english_in_the_log_and_in_the_player_s_language_in_the_row() {
    let mut ui = Ui::default_for_tests();
    ui.queue.rows = vec![crate::model::Row::from_json(&Json::parse(r#"{"key":"a","path":"C:/a.sms","title":"Jeu","system":"sms","status":"error",
        "result":{"status":"error","message":"Le téléchargement s'est arrêté (réseau).\nfatal: early EOF","message_log":"The download stopped (network).\nfatal: early EOF"}}"#).unwrap())];
    ui.result_to_log("a");
    let log = ui.log.lines.iter().cloned().collect::<Vec<_>>().join("\n");
    assert!(log.contains("Jeu — The download stopped (network).") && !log.contains("téléchargement"), "{log}");
    let row = &ui.queue.rows[0];
    assert!(RowTexts { strings: &ui.strings, systems: &ui.systems }.status(row, &ui.queue.rows).ends_with("Le téléchargement s'est arrêté (réseau)."));
    let written = ui.log.lines.len();
    ui.log.push("Jeu : The download stopped (network).\nfatal: early EOF");
    ui.result_to_log("a");
    assert_eq!(ui.log.lines.len(), written + 2, "said already");
}

#[test]
fn the_log_is_english_while_the_status_line_keeps_the_interface_language() {
    let words = |pairs: &[(&str, &str)]| pairs.iter().map(|(key, words)| (key.to_string(), words.to_string())).collect::<std::collections::HashMap<_, _>>();
    let mut ui = Ui::new();
    ui.strings.set(words(&[("drop_added", "{count} 本の ROM を追加しました。"), ("shared", "システムごとに設定を共有します。"),
                           ("fatal", "致命的: {error}"), ("label_colon", "：")]));
    ui.log_strings.set(words(&[("drop_added", "{count} ROMs added."), ("shared", "One system, one set of settings."),
                               ("fatal", "Fatal: {error}"), ("label_colon", ": ")]));
    ui.set_status("drop_added", vec![("count", 3usize.into())]);
    ui.shared_to_log();
    ui.set_status_en("fatal", vec![("error", "壊れた".into())], vec![("error", "broken".into())]);
    assert_eq!(ui.strings.f(&ui.status.0, &[("count", 3usize.into())]).chars().next(), Some('致'), "the status line is the player's");
    let lines: Vec<&str> = ui.log.lines.iter().map(String::as_str).collect();
    assert_eq!(lines, ["3 ROMs added.", "One system, one set of settings.", "Fatal: broken"]);
    assert!(lines.iter().all(|line| line.is_ascii()), "no word of the interface language in the log: {lines:?}");
}

#[test]
fn closing_asks_about_a_room_then_a_running_line_then_an_update() {
    let mut ui = Ui::new();
    assert_eq!(ui.closing(false), Closing::Now);
    (ui.failure, ui.extras.updating, ui.mp.role) = (Some("gone".into()), true, Some("host".into()));
    assert_eq!(ui.closing(false), Closing::Now, "the converter is gone: a question would not even be drawn");
    (ui.failure, ui.mp.role) = (None, None);
    ui.extras.updating = true;
    assert_eq!(ui.closing(false), Closing::Update);
    ui.converting = true;
    assert_eq!(ui.closing(false), Closing::Line, "a conversion is never lost without a question");
    ui.mp.role = Some("host".into());
    assert_eq!(ui.closing(false), Closing::Room);
    (ui.mp.role, ui.extras.updating) = (None, false);
    assert_eq!(ui.closing(true), Closing::Now, "« when the games in hand end » was chosen: a second close does not wait");
}

#[test]
fn what_a_running_line_allows_and_what_waits_for_its_end() {
    let mut ui = Ui::new();
    ui.ready = true;
    let row = |key: &str, status: &str| {
        let mut row = Row::from_json(&Json::parse(&format!(r#"{{"key":"{key}","path":"/roms/{key}.sms","title":"{key}","system":"sms","status":"{status}"}}"#)).unwrap());
        row.status = status.into();
        row
    };
    ui.queue.rows = vec![row("a", "converting"), row("b", "error")];
    ui.queue.selected.insert("b".into());
    for btn in [Btn::ConvertAll, Btn::Convert, Btn::Retry, Btn::Clear, Btn::Options, Btn::Update, Btn::Sign] {
        let expected = btn != Btn::Sign; // no service known in this test
        assert_eq!(ui.enabled(btn), expected, "idle");
    }
    assert!(!ui.enabled(Btn::Stop) && !ui.enabled(Btn::Pause));
    ui.converting = true;
    assert!(ui.enabled(Btn::AddRoms) && ui.enabled(Btn::ConvertAll) && ui.enabled(Btn::Convert) && ui.enabled(Btn::Retry), "games join the line");
    assert!(ui.enabled(Btn::Stop) && ui.enabled(Btn::Pause));
    assert!(!ui.enabled(Btn::Clear) && !ui.enabled(Btn::Options) && !ui.enabled(Btn::Update), "what would pull the line's rows or tools away");
    ui.stopping = true;
    assert!(!ui.enabled(Btn::ConvertAll) && !ui.enabled(Btn::Convert) && !ui.enabled(Btn::Retry), "a stopped line takes nothing");
    assert!(!ui.enabled(Btn::Stop) && !ui.enabled(Btn::Pause));
    (ui.converting, ui.stopping, ui.scanning) = (false, false, Some((0, 0, 0)));
    assert!(!ui.enabled(Btn::ConvertAll) && !ui.enabled(Btn::Convert), "the queue is being read");
    assert!(ui.enabled(Btn::Clear), "the list can be dropped while it is being read");
}

#[test]
fn a_message_with_no_words_is_no_dialog() {
    assert!(Dialog::notice("Retro-Recomp".into(), String::new(), "OK".into()).is_none());
    assert!(Dialog::notice("Retro-Recomp".into(), "  \n ".into(), "OK".into()).is_none());
    assert!(Dialog::notice("Retro-Recomp".into(), "A line to read".into(), "OK".into()).is_some());
}

/// The one word that makes the Android app's panel and button exist (first_start.rs, phone_app.rs): `phone_app` of the hello.
#[test]
fn the_hello_says_whether_the_android_app_can_be_had_and_a_download_goes_on_through_a_second_one() {
    use crate::phone::Fetch;
    let Some(mut app) = App::for_tests() else { return };
    let hello = |app: &str| Json::parse(&format!(r#"{{"protocol":1,"phone":true,"phone_app":{app},"phone_app_address":"https://example.org/app.apk"}}"#)).unwrap();
    for none in ["false", "null"] {
        app.hello(&hello(none));
        assert!(app.ui.phone.app.is_none(), "{none}");
    }
    app.hello(&hello("true"));
    assert_eq!(app.ui.phone.app.as_ref().map(|app| app.fetch), Some(Fetch::Before));
    assert_eq!(app.ui.phone.app.as_ref().map(|app| app.address.as_str()), Some("https://example.org/app.apk"), "what its code will say");
    app.ui.phone.app.as_mut().unwrap().fetch = Fetch::Running(0.4);
    app.hello(&hello("true"));
    assert_eq!(app.ui.phone.app.as_ref().map(|app| app.fetch), Some(Fetch::Running(0.4)));
    app.hello(&hello("false"));
    assert!(app.ui.phone.app.is_none());
}

/// « Moderne »: the layout is placed again when a silent job comes or goes, or a line starts (the bar's Stop, the front-end's line of what goes on).
#[test]
fn the_layout_is_placed_again_when_a_job_comes_or_a_line_starts() {
    let mut ui = Ui::new();
    ui.style = crate::theme::WindowStyle::Modern;
    ui.ready = true;
    let rest = layout_key(&ui, (1120, 800), 1.0);
    ui.scanning = Some((40, 12, 40));
    ui.doing_settled();
    assert_ne!(rest, layout_key(&ui, (1120, 800), 1.0), "a job");
    ui.scanning = None;
    ui.converting = true;
    assert_ne!(rest, layout_key(&ui, (1120, 800), 1.0), "a line");
    // today's style: its page does not move for either, its front-end does for a line
    let mut ui = Ui::new();
    ui.ready = true;
    let rest = layout_key(&ui, (1120, 800), 1.0);
    ui.converting = true;
    assert_eq!(rest, layout_key(&ui, (1120, 800), 1.0));
    ui.wall.open = true;
    let wall = layout_key(&ui, (1120, 800), 1.0);
    ui.converting = false;
    assert_ne!(wall, layout_key(&ui, (1120, 800), 1.0));
}

/// « Moderne »: frames are asked for the line that grows under the pointer only where one grows.
#[test]
fn only_what_grows_a_line_asks_for_its_frames() {
    use crate::view::{Btn, Target};
    let Some(mut app) = App::for_tests() else { return };
    app.ui.ready = true;
    assert!(app.grows(Some(Target::Button(Btn::RomFolders))) && app.grows(Some(Target::FormatField)) && app.grows(Some(Target::GFavorites)));
    for none in [None, Some(Target::Row(2)), Some(Target::GRow(1)), Some(Target::GMachine(1)), Some(Target::Log), Some(Target::Button(Btn::Fold)), Some(Target::Doing)] {
        assert!(!app.grows(none), "{none:?}");
    }
    // a button that is off grows nothing
    app.ui.queue.rows.clear();
    assert!(!app.ui.enabled(Btn::Convert) && !app.grows(Some(Target::Button(Btn::Convert))));
    app.ui.converting = true;
    assert!(!app.grows(Some(Target::SystemField)), "the machine cannot be changed while a line runs");
}

#[test]
fn the_converter_gone_stops_what_turned_for_it_and_its_reason_shows_even_over_a_full_screen() {
    // review of 30 December 2026: the services killed during a refresh left the window asking a frame every 33 ms for ever, the failure behind the covers
    use crate::theme::WindowStyle;
    let size = (1120, 940);
    let jobs: [(&str, fn(&mut App)); 6] = [
        ("a quiet refresh", |app| app.ui.wall.refresh_told(true, Instant::now() - Duration::from_secs(2))),
        ("a refresh asked", |app| app.ui.games.working = true),
        ("a download without a size", |app| app.ui.strip.set(crate::strip::Item { tag: crate::strip::TOOLS, text: "Tools".into(), ..Default::default() })),
        ("a game for the phone", |app| app.ui.strip.set(crate::strip::Item { tag: crate::strip::PHONE, text: "Kirby".into(), share: Some(0.5), lively: true, ..Default::default() })),
        ("a scan", |app| { app.ui.scanning = Some((40, 12, 40)); app.ui.doing_settled(); }),
        ("a lookup from Compiled Games", |app| (app.ui.games.looking_up, app.ui.games.card.pending, app.ui.wall.from_games) = (true, true, true)),
    ];
    for style in WindowStyle::ALL {
        for (name, begin) in jobs {
            for full in [false, true] {
                let Some(mut app) = crate::wall_input::tests::front_end(size) else { return };
                (app.ui.style, app.ui.wall.fullscreen, app.ui.log.welcome) = (style, full, None);
                begin(&mut app);
                if name.starts_with("a download") || name.starts_with("a game") {
                    app.next_wake();
                    assert!(app.anim_next.is_some(), "{style:?}, {name}: it moves while the converter is there");
                }
                app.bridge_closed("The converter stopped.".into());
                app.next_wake();
                assert_eq!((app.wall_period(), app.anim_next), (None, None), "{style:?}, {name}, full screen {full}: nothing moves any more");
                assert_eq!((app.ui.wall.open, app.ui.wall.fullscreen, app.ui.ready, app.ui.failure.as_deref()), (false, false, false, Some("The converter stopped.")), "{name}");
                assert!(app.ui.strip_line().is_none() && app.ui.doing().is_none(), "{name}");
                let mut text = app.text.take().unwrap();
                assert!(view::layout(&app.ui, &mut text, Scale(1.0), size).wall.is_none(), "the page with the reason, not the covers");
            }
        }
    }
}

#[test]
fn a_line_that_goes_while_the_wall_is_at_its_foot_asks_the_frame_that_shows_where_a_click_goes() {
    use crate::wall_input::tests::{front_end, lay, STYLES};
    let size = (1120, 940);
    for style in STYLES {
        let Some(mut app) = front_end(size) else { return };
        app.ui.style = style;
        app.ui.games.list.extend((0..60).map(|number| crate::games::Game { key: format!("/sms/{number}"), title: format!("Game {number:02}"), system: "sms".into(), status: "covered".into(), ..Default::default() }));
        app.wall_rebuild(false);
        let step = |app: &mut App| {
            lay(app, size);
            app.stale.set(false);
            app.wall_tick();
            app.stale.get()
        };
        (app.ui.converting, app.ui.games.reconverting, app.ui.counts) = (true, true, (1, 9, 9));
        step(&mut app);
        app.wall_scroll_to(i32::MAX / 2);
        step(&mut app);
        let foot = app.ui.wall.scroll;
        assert!(foot > 0 && !step(&mut app), "{style:?}: at rest, no frame is asked");
        app.ui.converting = false;
        assert!(step(&mut app) && app.ui.wall.scroll < foot, "{style:?}: the covers moved under the frame on the screen");
        assert!(!step(&mut app), "{style:?}: once");
    }
}

#[test]
fn a_job_the_front_end_does_not_say_draws_no_frame_of_it() {
    use crate::theme::WindowStyle;
    let Some(mut app) = crate::wall_input::tests::front_end((1120, 940)) else { return };
    (app.ui.style, app.ui.log.welcome) = (WindowStyle::Modern, None);
    // held, so that the conversion's own frames are not asked; every game counted, so that no ring turns
    (app.ui.converting, app.ui.held, app.ui.stopping, app.ui.games.reconverting, app.ui.counts) = (true, true, true, true, (0, 9, 9));
    assert!(app.ui.doing_turns());
    app.next_wake();
    assert_eq!(app.anim_next, None);
    (app.ui.converting, app.ui.stopping, app.ui.scanning) = (false, false, Some((40, 12, 40)));
    app.ui.doing_settled();
    app.next_wake();
    assert!(app.anim_next.is_some(), "its line is there");
}

/// « Moderne »: an animated portrait under the pointer asks for its frames only while the window is in front and nothing is open over it (the lead's read of
/// 30 December 2026, A2: behind another window, or behind its own menu, the whole window was drawn 30 times a second).
#[test]
fn an_animated_portrait_asks_no_frames_behind_another_window_nor_behind_its_own_menu() {
    use crate::overlay::Overlay;
    use crate::view::{Btn, Target};
    for (focused, menu) in [(true, false), (false, false), (true, true)] {
        let Some(mut app) = App::for_tests() else { return };
        app.ui.style = crate::theme::WindowStyle::Modern;
        (app.ui.ready, app.ui.log.welcome) = (true, None);
        app.ui.player.take(&Json::parse(r#"{"available":true,"signed":true,"name":"A","chosen":true,"title":{},"rank":3,"total":1,"coins":1,"pending":0}"#).unwrap());
        app.ui.player.looks.effect = Some(crate::looks::Effect::Shine);
        app.ui.wall.focused_window = focused;
        app.ui.hover = Some(Target::Button(Btn::Account));
        if menu {
            app.ui.overlay = Some(Overlay::Menu(crate::overlay::Menu::new((10, 10), crate::modern::acts::player_items(&app.ui))));
        }
        app.next_wake();
        assert_eq!(app.anim_next.is_some(), focused && !menu, "in front: {focused}, its menu open: {menu}");
    }
}

/// « Ready automatically », for a guest: a match that ended, however it ended, makes him ready again by itself. Arthur's evening of 30 December 2026: a
/// game closed by itself at the start of a match and he came back « not ready », to be clicked again. The room's first snapshot after the match can still
/// say his seat is ready (the seats are cleared a moment later): the old rule took that moment as used, and nothing readied him when the next one said
/// « not ready ». Only his own « not ready » holds it back, until he says ready or the host picks again.
#[test]
fn a_guest_ready_automatically_is_ready_again_after_a_match_however_it_ended() {
    let room = |phase: &str, selection: i64, back: &str, ready: bool| Json::parse(&format!(
        r#"{{"room":"joined","phase":"{phase}","me":1,"seats_max":2,"sharing":"per_player","selection":{selection},"back":{back},
            "game":{{"title":"Line of Fire","machine":"sys16"}},
            "players":[{{"seat":0,"guest":0,"name":"Host","ready":true,"check":"same","role":"host"}},
                       {{"seat":1,"guest":1,"name":"Guest","ready":{ready},"check":"same","role":"guest"}}]}}"#)).unwrap();
    let readied = |app: &App| app.sent.iter().filter(|(name, fields)| name == "mp_ready" && fields.get("on").bool()).count();
    let Some(mut app) = App::for_tests() else { return };
    (app.ui.mp.open, app.ui.mp.role) = (true, Some("guest".into()));
    app.ui.mp.auto_ready = true;
    // the host picks: ready by itself, asked once however many snapshots still say « not ready »
    app.mp_event("mp_room", &room("lobby", 1, "null", false));
    app.mp_event("mp_room", &room("lobby", 1, "null", false));
    assert_eq!(readied(&app), 1);
    app.mp_event("mp_room", &room("lobby", 1, "null", true));
    // the match starts, and the game closes by itself: the first word of its end still says « ready », the next one « not ready »
    app.mp_event("mp_room", &room("playing", 1, "null", true));
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":15,"reason":"seat_left"}"#, true));
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":15,"reason":"seat_left"}"#, false));
    assert_eq!(readied(&app), 2, "ready again after a match that ended by itself, with nothing to click");
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":15,"reason":"seat_left"}"#, false));
    assert_eq!(readied(&app), 2, "asked once: the room has not answered yet");
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":15,"reason":"seat_left"}"#, true));
    // and again after the next one, whose end comes in one word
    app.mp_event("mp_room", &room("playing", 1, r#"{"match_id":15,"reason":"seat_left"}"#, true));
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":16,"reason":"seat_left"}"#, false));
    assert_eq!(readied(&app), 3);
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":16,"reason":"seat_left"}"#, true));
    // his own « not ready » holds: no snapshot of this pick readies him, not even the end of a match he did not play
    (app.ui.mp.ready, app.ui.mp.ready_held) = (false, Some(1));
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":16,"reason":"seat_left"}"#, false));
    app.mp_event("mp_room", &room("lobby", 1, r#"{"match_id":17,"reason":"ended"}"#, false));
    assert_eq!(readied(&app), 3, "he said « not ready » himself");
    // until the host picks again
    app.mp_event("mp_room", &room("lobby", 2, r#"{"match_id":17,"reason":"ended"}"#, false));
    assert_eq!(readied(&app), 4, "a new pick");
    // a word of the room older than his click still says « ready »: his « not ready » holds all the same
    app.ui.mp.ready_held = Some(2);
    app.mp_event("mp_room", &room("lobby", 2, r#"{"match_id":17,"reason":"ended"}"#, true));
    app.mp_event("mp_room", &room("lobby", 2, r#"{"match_id":17,"reason":"ended"}"#, false));
    assert_eq!(readied(&app), 4, "he is not readied against his own click");
    // the box off: nothing by itself
    app.ui.mp.auto_ready = false;
    app.mp_event("mp_room", &room("lobby", 3, r#"{"match_id":17,"reason":"ended"}"#, false));
    assert_eq!(readied(&app), 4);
}
