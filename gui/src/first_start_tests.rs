//! The first start's panels driven as a player does: the pointer, the keyboard, the gamepad; what each step asks of the converter, what a skip
//! does not, and what waits behind until they end.

use crate::app::App;
use crate::extras_app::{Panel, XPending};
use crate::first_start::{SAct, Search, Setup, BIOS, COLOURS, LANGUAGE, PHONE, ROMS, STYLE};
use crate::first_start_app::shown;
use crate::gfx::Canvas;
use crate::i18n::Strings;
use crate::json::Json;
use crate::overlay::Overlay;
use crate::paint::{Paint, Scale};
use crate::phone::{AppFile, Fetch};
use crate::phone_app::{PAct, PPending};
use crate::theme::{Palette, WindowStyle, CUSTOM};
use winit::keyboard::{Key, NamedKey};

fn json(text: &str) -> Json {
    Json::parse(text).unwrap()
}

/// A window whose converter said « due » in its hello.
fn started(due: &str) -> Option<App> {
    started_with(due, false)
}

/// The same, where the Android app can be had or not (`phone_app` of the hello).
fn started_with(due: &str, phone: bool) -> Option<App> {
    let mut app = App::for_tests()?;
    let ui = &mut app.ui;
    ui.failure = None;
    ui.strings = Strings::of_repository("en");
    ui.languages = [("en", "English"), ("fr", "Français"), ("it", "Italiano"), ("es", "Español"), ("de", "Deutsch"), ("zh", "中文"), ("ja", "日本語"), ("ru", "Русский")]
        .map(|(code, name)| (code.to_string(), name.to_string())).to_vec();
    (ui.language, ui.ready, ui.theme, ui.pal) = ("en".into(), true, "ocean".into(), Palette::named("ocean"));
    app.text = Some(crate::text::Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap());
    app.ui.phone.app = phone.then(AppFile::published);
    app.setup_at_start(&json(due));
    drawn(&mut app, (1060, 530), 1.0);
    Some(app)
}

fn drawn(app: &mut App, size: (i32, i32), scale: f32) -> Vec<u32> {
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let (mut text, mut icons, pal) = (app.text.take().unwrap(), crate::icons::Icons::default(), app.ui.pal);
    App::paint_panels(&mut app.ui, &mut Paint { c: &mut Canvas::new(&mut pixels, size.0, size.1), text: &mut text, icons: &mut icons, pal, s: Scale(scale) }, size);
    app.text = Some(text);
    pixels
}

fn panel(app: &mut App) -> &mut Setup {
    match app.ui.extras.panels.last_mut() {
        Some(Panel::Setup(setup)) => setup,
        _ => panic!("the panels are open"),
    }
}

fn step(app: &App) -> Option<usize> {
    shown(&app.ui).map(|setup| setup.step)
}

/// A press with the pointer on what `act` is drawn as; false when it is not there, or greyed.
fn press(app: &mut App, act: SAct) -> bool {
    drawn(app, (1060, 530), 1.0);
    let Some((_, rect)) = panel(app).places().into_iter().find(|(place, _)| *place == act) else { return false };
    let (x, y) = rect.centre();
    assert!(app.panel_pressed(x, y));
    true
}

fn key(app: &mut App, named: NamedKey) {
    drawn(app, (1060, 530), 1.0);
    assert!(app.panel_key(&Key::Named(named), None, false));
}

fn sent(app: &App, op: &str) -> Vec<Json> {
    app.sent.iter().filter(|(name, _)| name == op).map(|(_, fields)| fields.clone()).collect()
}

fn values(app: &App) -> Vec<(String, Json)> {
    sent(app, "preferences").iter().flat_map(|fields| fields.get("values").obj().to_vec()).collect()
}

fn answered(app: &mut App, pending: XPending, answer: &str) {
    app.extra_answer(pending, &json(answer), None);
}

/// The last question about the ROM folder, answered.
fn roms(app: &mut App, answer: &str) {
    let number = app.ui.extras.setup_roms;
    answered(app, XPending::SetupRoms(number), answer);
}

fn overlay_of(app: &App) -> String {
    match &app.ui.overlay {
        Some(Overlay::Dialog(dialog)) => dialog.message.clone(),
        _ => String::new(),
    }
}

const NEW: &str = r#"{"setup":{"updated":""}}"#;
const UPDATED: &str = r#"{"setup":{"updated":"1.20.0"}}"#;
const ROM: &str = r#"{"root":"D:\\roms","answered":true,"model":"Batocera","machines":[["NES","nes"],["MSX","msx1"]],"bios":"D:\\bios","listed_at_start":false}"#;

#[test]
fn they_come_when_the_hello_says_so_and_only_then() {
    let Some(app) = started(r#"{"setup":null}"#) else { return };
    assert_eq!((step(&app), app.sent.len()), (None, 0));
    let Some(app) = started("{}") else { return };
    assert_eq!(step(&app), None, "an early start's hello says nothing of them");
    let Some(mut app) = started(NEW) else { return };
    assert_eq!(step(&app), Some(LANGUAGE));
    assert_eq!(panel(&mut app).updated, None);
    app.setup_at_start(&json(NEW));
    assert_eq!(app.ui.extras.panels.len(), 1, "a second hello opens no second one");
    let Some(mut app) = started(UPDATED) else { return };
    assert_eq!(panel(&mut app).updated.as_deref(), Some("1.20.0"));
}

#[test]
fn each_step_chosen_with_the_pointer() {
    let Some(mut app) = started(NEW) else { return };
    assert!(!press(&mut app, SAct::Back) && !press(&mut app, SAct::Skip) && !press(&mut app, SAct::Keep));
    press(&mut app, SAct::Language(1));
    assert_eq!(sent(&app, "strings")[0].get("language").str(), "fr");
    app.setup_language("fr".into(), &json(r#"{"strings":{"setup_next":"Suivant"},"strings_en":{}}"#));
    press(&mut app, SAct::Next);
    assert_eq!((step(&app), values(&app)), (Some(COLOURS), vec![("language".into(), "fr".into())]));
    // a theme applies to the window at once
    let lava = crate::theme::names().position(|name| name == "lava").unwrap();
    press(&mut app, SAct::Theme(lava));
    assert_eq!((app.ui.theme.as_str(), app.ui.pal.gold), ("lava", Palette::named("lava").gold));
    assert_eq!(values(&app)[1..], [("theme".to_string(), "lava".into()), ("theme_random".into(), false.into())]);
    press(&mut app, SAct::Next);
    // so does a style, and the player's corners stay those of the other one
    assert_eq!(step(&app), Some(STYLE));
    app.ui.corners = 60;
    press(&mut app, SAct::Style(1));
    assert_eq!((app.ui.style, app.ui.corners, app.ui.drawn_corners()), (WindowStyle::Modern, 60, crate::gfx::CORNERS_USUAL));
    assert_eq!(values(&app)[3..], [("window_style".to_string(), "modern".into())]);
    press(&mut app, SAct::Next);
    // no folder yet: Next waits, Skip does not
    assert!(step(&app) == Some(ROMS) && !press(&mut app, SAct::Next));
    press(&mut app, SAct::RomFolder);
    assert_eq!(app.ui.picker_for.as_deref(), Some("setup_roms"));
    app.ui.overlay = None;
    app.picker_picked(vec![r"D:\roms".into()]);
    assert_eq!(sent(&app, "setup_roms").last().unwrap().get("root").str(), r"D:\roms");
    assert_eq!(panel(&mut app).looking.as_deref(), Some(r"D:\roms"));
    roms(&mut app, ROM);
    press(&mut app, SAct::Next);
    // the BIOS folder beside it is proposed; nothing is searched before it is asked, nothing copied before it is said
    assert_eq!((step(&app), panel(&mut app).bios.folder.clone()), (Some(BIOS), Some((r"D:\bios".to_string(), true))));
    assert!(sent(&app, "setup_search").is_empty());
    press(&mut app, SAct::BiosSearch);
    assert_eq!(sent(&app, "setup_search")[0].get("folder").str(), r"D:\bios");
    app.extra_event("firmware_progress", &json(r#"{"files":120}"#));
    assert_eq!(panel(&mut app).bios.search, Search::Running(120));
    let asked = app.ui.extras.setup_search;
    answered(&mut app, XPending::SetupSearch(asked), r#"{"found":2,"already":0,"machines":{"own":[["Mega-CD",true]],"some":[]}}"#);
    assert!(sent(&app, "setup_copy").is_empty() && panel(&mut app).bios.own[0].1);
    press(&mut app, SAct::BiosCopy);
    assert_eq!(sent(&app, "setup_copy").len(), 1);
    answered(&mut app, XPending::SetupCopy, r#"{"copied":2,"failed":0,"machines":{"own":[["Mega-CD",true]],"some":[]}}"#);
    press(&mut app, SAct::Next);
    assert_eq!((step(&app), sent(&app, "setup_end").len()), (None, 1));
    assert!(!sent(&app, "setup_end")[0].get("keep").bool());
    // no scan, no conversion, nothing added to the list
    for op in ["scan", "convert", "rom_library_add", "start_roms", "rom_library_create"] {
        assert!(sent(&app, op).is_empty(), "{op}");
    }
}

#[test]
fn each_step_skipped_changes_nothing() {
    let Some(mut app) = started(UPDATED) else { return };
    skipped(&mut app, &[ROMS]);
    // the phone's panel is skipped as the others: the BIOS panel is no longer the last
    let Some(mut app) = started_with(UPDATED, true) else { return };
    skipped(&mut app, &[ROMS, BIOS]);
}

/// Every panel gone through without a choice: `skips`, those with a Skip of their own; the one after them is the last.
fn skipped(app: &mut App, skips: &[usize]) {
    let asked = app.sent.len();
    for _ in [LANGUAGE, COLOURS, STYLE] {
        press(app, SAct::Next);
    }
    for at in skips {
        assert_eq!(step(app), Some(*at));
        assert!(!press(app, SAct::Next) && press(app, SAct::Skip));
    }
    assert_eq!(step(app), Some(skips.last().unwrap() + 1));
    assert!(!press(app, SAct::Skip) && press(app, SAct::Next));                    // « Skip and finish »
    assert_eq!(step(app), None);
    let since: Vec<_> = app.sent[asked..].iter().map(|(op, fields)| (op.clone(), fields.to_string())).collect();
    assert_eq!(since, [("preferences".to_string(), r#"{"values":{"language":"en"}}"#.to_string()), ("setup_end".into(), r#"{"keep":false}"#.into())]);
}

#[test]
fn back_goes_back_and_forgets_nothing() {
    let Some(mut app) = started(NEW) else { return };
    roms(&mut app, ROM);
    for _ in 0..4 {
        press(&mut app, SAct::Next);
    }
    assert_eq!(step(&app), Some(BIOS));
    for left in [ROMS, STYLE, COLOURS, LANGUAGE] {
        press(&mut app, SAct::Back);
        assert_eq!(step(&app), Some(left));
    }
    assert!(!press(&mut app, SAct::Back));
    assert_eq!(panel(&mut app).roms.as_ref().unwrap().machines.len(), 2);
}

#[test]
fn closed_in_the_middle_nothing_says_they_are_done() {
    let Some(mut app) = started(NEW) else { return };
    press(&mut app, SAct::Next);
    let ocean = app.ui.theme.clone();
    key(&mut app, NamedKey::Escape);
    assert_eq!((step(&app), sent(&app, "setup_end").len()), (None, 0), "the next start shows them again");
    assert_eq!(app.ui.theme, ocean);
    // the next start: the first panel, with what was chosen
    let Some(mut app) = started(NEW) else { return };
    roms(&mut app, ROM);
    assert_eq!((step(&app), panel(&mut app).roms.is_some()), (Some(LANGUAGE), true));
    // a press around the card closes nothing
    drawn(&mut app, (1060, 530), 1.0);
    app.panel_pressed(2, 2);
    assert_eq!(step(&app), Some(LANGUAGE));
}

#[test]
fn what_opens_by_itself_waits_until_the_end_one_card_at_a_time() {
    let Some(mut app) = started(UPDATED) else { return };
    let row = json(r#"{"key":"a","title":"A","system":"nes","status":"waiting","size":1}"#);
    app.add_rows(&[row.clone(), json(r#"{"key":"b","title":"B","system":"nes","status":"waiting","size":1}"#)]);
    for text in ["The settings file cannot be read.", "A core is gone."] {
        app.message(text.into());
        app.setup_first();
        assert!(app.ui.overlay.is_none(), "behind the panels");
    }
    app.ui.extras.update_waiting = true;
    assert!(!app.setup_due() && !app.restart_due(), "nor an update that is ready");
    press(&mut app, SAct::Keep);
    assert!(sent(&app, "setup_end")[0].get("keep").bool());
    for text in ["The settings file cannot be read.", "A core is gone."] {
        assert!(app.setup_due());
        assert!(matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.message == text));
        assert!(!app.setup_due(), "one at a time");
        app.ui.overlay = None;
    }
    assert!(!app.setup_due());
    assert_eq!(app.ui.queue.rows.len(), 2, "the list is there, whole");
}

#[test]
fn a_picker_and_a_players_call_are_not_put_behind() {
    let Some(mut app) = started(NEW) else { return };
    for _ in [LANGUAGE, COLOURS, STYLE] {
        press(&mut app, SAct::Next);
    }
    press(&mut app, SAct::RomFolder);
    app.setup_first();
    assert!(matches!(app.ui.overlay, Some(Overlay::Picker(_))), "their own picker");
    app.ui.overlay = Some(Overlay::Dialog(crate::overlay::Dialog::new("T".into(), "a call".into(), vec![crate::overlay::Choice {
        label: "Join".into(), note: String::new(), primary: true, action: crate::app::Action::Mp(crate::mp_app::MAct::CloseApp) }], crate::app::Action::None)));
    app.setup_first();
    assert!(app.ui.overlay.is_some());
}

#[test]
fn keep_my_settings_shows_them_again() {
    let Some(mut app) = started(UPDATED) else { return };
    press(&mut app, SAct::Next);
    press(&mut app, SAct::Theme(0));
    assert_ne!(app.ui.theme, "ocean");
    press(&mut app, SAct::Next);
    press(&mut app, SAct::Style(1));
    press(&mut app, SAct::Keep);
    answered(&mut app, XPending::SetupEnd, r##"{"language":"de","strings":{"setup_next":"Weiter"},"strings_en":{},"theme":"ocean","theme_random":false,"theme_custom":["#101820","#F2AA4C"],"window_style":"classic"}"##);
    assert_eq!(app.ui.style, WindowStyle::Classic);
    assert_eq!((app.ui.theme.as_str(), app.ui.language.as_str(), app.ui.tr("setup_next").as_str()), ("ocean", "de", "Weiter"));
    assert_eq!(app.ui.pal.gold, Palette::named("ocean").gold);
    // the style alone changed: the colours on the screen, a random theme's, stay
    let Some(mut app) = started(UPDATED) else { return };
    app.setup_act(SAct::Style(1));
    press(&mut app, SAct::Keep);
    answered(&mut app, XPending::SetupEnd, r#"{"language":"en","window_style":"classic"}"#);
    assert_eq!((app.ui.style, app.ui.theme.as_str()), (WindowStyle::Classic, "ocean"));
    // and nothing said, nothing changed
    app.show_style(WindowStyle::Modern);
    answered(&mut app, XPending::SetupEnd, r#"{"language":"en"}"#);
    assert_eq!(app.ui.style, WindowStyle::Modern);
}

#[test]
fn the_players_own_colours_are_typed_pasted_or_chosen() {
    let Some(mut app) = started(NEW) else { return };
    answered(&mut app, XPending::Setup, r##"{"language":"fr","theme_custom":["#101820","#F2AA4C"]}"##);
    assert_eq!(panel(&mut app).pc, "fr");
    press(&mut app, SAct::Next);
    assert!(!press(&mut app, SAct::Field(0)), "only once they are the theme");
    press(&mut app, SAct::Own);
    assert_eq!((app.ui.theme.as_str(), app.ui.pal.background), (CUSTOM, 0x101820));
    press(&mut app, SAct::Field(1));
    let saved = values(&app).len();
    for typed in ["#", "1"] {
        app.panel_key(&Key::Character(typed.into()), Some(typed), false);
    }
    assert_eq!(values(&app).len(), saved, "half a colour is no colour");
    app.setup_paste("ff0000");
    assert_eq!(panel(&mut app).colours[1], "#1ff0000");
    for _ in 0..8 {
        app.panel_key(&Key::Named(NamedKey::Backspace), None, true);
    }
    app.setup_paste(" #5AD1C4 ");
    assert_eq!(app.ui.pal.gold, 0x5ad1c4);
    assert_eq!(values(&app).last().unwrap().1.to_string(), r##"["#101820","#5AD1C4"]"##);
    // Enter leaves the field, not the panel
    key(&mut app, NamedKey::Enter);
    assert!(panel(&mut app).editing.is_none() && step(&app) == Some(COLOURS));
    press(&mut app, SAct::Colour(0));
    answered(&mut app, XPending::SetupColour(0), r##"{"available":true,"colour":"#202830"}"##);
    assert_eq!(app.ui.pal.background, 0x202830);
    answered(&mut app, XPending::SetupColour(0), r#"{"available":false}"#);
    assert!(!press(&mut app, SAct::Colour(0)), "no chooser on this system: the value alone");
}

#[test]
fn a_search_that_was_stopped_says_nothing_any_more() {
    let Some(mut app) = started(NEW) else { return };
    roms(&mut app, ROM);
    panel(&mut app).go(BIOS);
    press(&mut app, SAct::BiosSearch);
    let first = app.ui.extras.setup_search;
    press(&mut app, SAct::BiosStop);
    assert_eq!((sent(&app, "firmware_cancel").len(), panel(&mut app).bios.search), (1, Search::Before));
    press(&mut app, SAct::BiosSearch);
    answered(&mut app, XPending::SetupSearch(first), r#"{"cancelled":true}"#);
    assert_eq!(panel(&mut app).bios.search, Search::Running(0), "the second one goes on");
    // finished while it runs: it is stopped
    press(&mut app, SAct::Next);
    assert_eq!((step(&app), sent(&app, "firmware_cancel").len()), (None, 2));
    let last = app.ui.extras.setup_search;
    answered(&mut app, XPending::SetupSearch(last), r#"{"found":1,"already":0,"machines":{"own":[],"some":[]}}"#);
    assert_eq!(step(&app), None);
}

#[test]
fn a_folder_that_does_not_answer_is_kept_and_the_panel_goes_on() {
    let Some(mut app) = started(NEW) else { return };
    panel(&mut app).go(ROMS);
    app.setup_picked("setup_roms", vec![r"\\nas\Games".into()]);
    drawn(&mut app, (1060, 530), 1.0);
    assert!(press(&mut app, SAct::Back) && step(&app) == Some(STYLE), "nothing is held while it is looked at");
    press(&mut app, SAct::Next);
    roms(&mut app, r#"{"root":"\\\\nas\\Games","answered":false,"model":"","machines":[],"bios":""}"#);
    let folder = panel(&mut app).roms.clone().unwrap();
    assert_eq!((folder.path.as_str(), folder.answered), (r"\\nas\Games", false));
    assert!(press(&mut app, SAct::Next) && step(&app) == Some(BIOS));
    assert_eq!(panel(&mut app).bios.folder, None);
}

/// A folder of its own with a file in it, for what is dropped.
fn a_folder(name: &str) -> (String, String) {
    let folder = std::env::temp_dir().join(format!("rr-first-start-{}-{name}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap();
    let file = folder.join("authored.bin");
    std::fs::write(&file, b"authored").unwrap();
    (folder.to_string_lossy().into_owned(), file.to_string_lossy().into_owned())
}

#[test]
fn what_is_dropped_on_them_is_for_them_and_nothing_is_lost_without_a_word() {
    let Some(mut app) = started(NEW) else { return };
    let ((one, file), (two, _)) = (a_folder("one"), a_folder("two"));
    let note = |app: &mut App| panel(app).note;
    let roots = |app: &App| sent(app, "setup_roms").iter().filter(|fields| !fields.get("root").is_null()).count();
    for step in [LANGUAGE, COLOURS, STYLE] {
        panel(&mut app).go(step);
        assert!(app.setup_drop(&[one.clone()]));
        assert_eq!((note(&mut app), roots(&app)), (Some("setup_drop_step"), 0), "said where it goes");
    }
    // the word leaves with the next thing done
    key(&mut app, NamedKey::Tab);
    assert_eq!(note(&mut app), None);
    panel(&mut app).go(ROMS);
    assert!(app.setup_drop(&[one.clone(), two.clone()]));
    assert_eq!((note(&mut app), roots(&app)), (Some("setup_drop_one"), 0));
    assert!(app.setup_drop(&[file.clone()]));
    assert_eq!((note(&mut app), roots(&app)), (Some("setup_drop_later"), 0));
    // games and one folder: the folder is used, the games wait
    assert!(app.setup_drop(&["a game.nes".into(), one.clone()]));
    assert_eq!((note(&mut app), roots(&app)), (Some("setup_drop_later"), 1));
    assert_eq!(sent(&app, "setup_roms").last().unwrap().get("root").str(), one);
    roms(&mut app, ROM);
    press(&mut app, SAct::Next);
    assert_eq!((step(&app), note(&mut app)), (Some(BIOS), None));
    // a BIOS file stands for its folder
    assert!(app.setup_drop(&[file.clone()]));
    assert_eq!((sent(&app, "setup_search")[0].get("folder").str(), note(&mut app)), (one.as_str(), None));
    assert_eq!(panel(&mut app).bios.folder, Some((one.clone(), false)));
    // another folder while it is searched: the first search is stopped
    assert!(app.setup_drop(&[two.clone()]));
    assert_eq!((sent(&app, "setup_search").len(), sent(&app, "firmware_cancel").len()), (2, 1));
    assert!(app.setup_drop(&[one.clone(), two.clone()]));
    assert_eq!((sent(&app, "setup_search").len(), note(&mut app)), (2, Some("setup_drop_one")));
    panel(&mut app).bios.search = Search::Copying;
    assert!(app.setup_drop(&[one.clone()]));
    assert_eq!((sent(&app, "setup_search").len(), panel(&mut app).bios.search, note(&mut app)), (2, Search::Copying, Some("setup_drop_busy")));
    assert!(sent(&app, "scan").is_empty() && !app.setup_due(), "nothing joins the list while they show");
    app.setup_close(Some(false));
    app.setup_due();
    let waited: Vec<String> = sent(&app, "scan").iter().flat_map(|fields| fields.get("paths").arr().iter().map(|path| path.str().to_string()).collect::<Vec<_>>()).collect();
    assert_eq!(waited, [file, "a game.nes".to_string()], "the BIOS file is no game, a folder neither");
    app.setup_due();
    assert_eq!(sent(&app, "scan").len(), 1);
    assert!(!app.setup_drop(&[one.clone()]), "the window's own again");
    for folder in [one, two] {
        std::fs::remove_file(std::path::Path::new(&folder).join("authored.bin")).unwrap();
        std::fs::remove_dir(folder).unwrap();
    }
}

/// A gamepad alone: no dialog of the system's, which it can neither answer nor close.
#[test]
fn a_gamepad_gets_the_windows_own_picker() {
    let Some(mut app) = started(NEW) else { return };
    for (step, purpose) in [(ROMS, "setup_roms"), (BIOS, "setup_bios")] {
        panel(&mut app).go(step);
        drawn(&mut app, (1060, 530), 1.0);
        app.pad_event("a", 0, 0);
        let pressed = app.ui.wall.pad_keys.pop().unwrap();
        key(&mut app, pressed);
        assert!(matches!(&app.ui.overlay, Some(Overlay::Picker(picker)) if picker.folders_only), "step {step}");
        assert_eq!((app.ui.picker_for.as_deref(), sent(&app, "native_pick").len()), (Some(purpose), 0));
        app.setup_first();
        // B closes it, and the panel is still there
        app.pad_event("b", 0, 0);
        let pressed = app.ui.wall.pad_keys.pop().unwrap();
        assert!(matches!(app.overlay_key(&Key::Named(pressed), None, false, std::time::Instant::now()), Some(crate::overlay::Outcome::Close)));
        (app.ui.overlay, app.ui.picker_for) = (None, None);
        assert_eq!(self::step(&app), Some(step));
    }
    // nor the system's chooser of colours
    panel(&mut app).go(COLOURS);
    press(&mut app, SAct::Own);
    assert!(!press(&mut app, SAct::Colour(0)));
    app.setup_act(SAct::Colour(0));
    assert!(sent(&app, "native_colour").is_empty());
    app.ui.wall.other.by_pad = false;
    assert!(press(&mut app, SAct::Colour(0)));
    // the mouse has the system's picker
    panel(&mut app).go(ROMS);
    press(&mut app, SAct::RomFolder);
    assert_eq!(app.ui.picker_for.as_deref(), Some("setup_roms"));
}

#[test]
fn next_right_after_a_language_keeps_that_language() {
    let Some(mut app) = started(NEW) else { return };
    press(&mut app, SAct::Language(1));
    press(&mut app, SAct::Next);
    assert_eq!((app.ui.language.as_str(), values(&app)), ("en", vec![("language".to_string(), "fr".into())]), "its words are not there yet");
    // changed twice before any answer: the last one asked for
    let Some(mut app) = started(NEW) else { return };
    for at in [1, 1, 0] {
        press(&mut app, SAct::Language(at));
    }
    assert_eq!(sent(&app, "strings").iter().map(|fields| fields.get("language").str().to_string()).collect::<Vec<_>>(), ["fr", "en"]);
    press(&mut app, SAct::Next);
    assert_eq!(values(&app), vec![("language".to_string(), "en".into())]);
}

#[test]
fn enter_held_or_pressed_again_stops_no_search_and_ends_nothing() {
    let Some(mut app) = started(UPDATED) else { return };
    roms(&mut app, ROM);
    let enter = Key::Named(NamedKey::Enter);
    drawn(&mut app, (1060, 530), 1.0);
    assert!(app.panel_key(&enter, None, false));
    for _ in 0..20 {
        drawn(&mut app, (1060, 530), 1.0);
        assert!(app.panel_key(&enter, None, true));
    }
    assert_eq!(step(&app), Some(COLOURS), "held: one panel");
    panel(&mut app).go(BIOS);
    for _ in 0..5 {
        key(&mut app, NamedKey::Enter);
    }
    assert_eq!((sent(&app, "setup_search").len(), sent(&app, "firmware_cancel").len(), panel(&mut app).bios.search), (1, 0, Search::Running(0)));
    // its answer comes between two presses: the next one only lights the button
    let asked = app.ui.extras.setup_search;
    answered(&mut app, XPending::SetupSearch(asked), r#"{"found":1,"already":0,"machines":{"own":[],"some":[]}}"#);
    key(&mut app, NamedKey::Enter);
    assert_eq!((panel(&mut app).focus, sent(&app, "setup_copy").len()), (Some(SAct::BiosCopy), 0));
    for _ in 0..3 {
        key(&mut app, NamedKey::Enter);
    }
    assert_eq!((sent(&app, "setup_copy").len(), panel(&mut app).bios.search), (1, Search::Copying));
    answered(&mut app, XPending::SetupCopy, r#"{"copied":1,"failed":0}"#);
    key(&mut app, NamedKey::Enter);
    assert_eq!((step(&app), panel(&mut app).focus), (Some(BIOS), Some(SAct::Next)));
    key(&mut app, NamedKey::Enter);
    assert_eq!((step(&app), sent(&app, "setup_end").len()), (None, 1));
    // nothing found: Enter alone is not « Skip and finish »
    let Some(mut app) = started(NEW) else { return };
    panel(&mut app).go(BIOS);
    for search in [Search::Done { found: 0, already: 0, choose: 0, limited: 0 }, Search::Done { found: 0, already: 1, choose: 2, limited: 0 }, Search::Failed { copy: false }] {
        (panel(&mut app).bios.search, panel(&mut app).focus) = (search, None);
        key(&mut app, NamedKey::Enter);
        assert_eq!(panel(&mut app).focus, Some(SAct::BiosFolder), "{search:?}");
    }
    // a held Escape that closed a card over them does not close them too
    assert!(app.panel_key(&Key::Named(NamedKey::Escape), None, true) && step(&app).is_some());
}

#[test]
fn the_closing_question_stays_until_it_is_answered() {
    let Some(mut app) = started(NEW) else { return };
    for (now, line) in [("update", false), ("line", true)] {
        let mut card = crate::app::closing_card(&app.ui, false);
        card.message = now.into();
        if line {
            card.choices[1].action = crate::app::Action::CloseWait;
        }
        app.ui.overlay = Some(Overlay::Dialog(card));
        for _ in 0..3 {
            app.extra_event("update_progress", &json(r#"{"done":1,"total":2}"#));
            app.setup_first();
        }
        assert_eq!(overlay_of(&app), now);
        app.ui.overlay = None;
    }
}

#[test]
fn a_late_answer_never_shows_an_old_folder() {
    let Some(mut app) = started(NEW) else { return };
    let first = app.ui.extras.setup_roms;
    panel(&mut app).go(ROMS);
    app.setup_picked("setup_roms", vec![r"E:\new".into()]);
    answered(&mut app, XPending::SetupRoms(first), ROM);
    assert_eq!((panel(&mut app).looking.clone(), panel(&mut app).roms.clone()), (Some(r"E:\new".to_string()), None));
    roms(&mut app, r#"{"late":true}"#);
    assert_eq!(panel(&mut app).looking.as_deref(), Some(r"E:\new"));
    // one that could not even be asked about is shown as it was given
    let last = app.ui.extras.setup_roms;
    app.extra_answer(XPending::SetupRoms(last), &Json::Null, Some("gone".into()));
    let folder = panel(&mut app).roms.clone().unwrap();
    assert_eq!((folder.path.as_str(), folder.answered, panel(&mut app).looking.is_none()), (r"E:\new", false, true));
}

#[test]
fn a_search_or_a_copy_that_fails_says_so_on_the_panel() {
    let Some(mut app) = started(NEW) else { return };
    roms(&mut app, ROM);
    panel(&mut app).go(BIOS);
    press(&mut app, SAct::BiosSearch);
    let asked = app.ui.extras.setup_search;
    app.extra_answer(XPending::SetupSearch(asked), &Json::Null, Some("gone".into()));
    assert_eq!(panel(&mut app).bios.search, Search::Failed { copy: false });
    assert!(press(&mut app, SAct::BiosFolder), "another folder can be chosen");
    app.ui.overlay = None;
    panel(&mut app).bios.search = Search::Copying;
    app.extra_answer(XPending::SetupCopy, &Json::Null, Some("disk full".into()));
    assert_eq!(panel(&mut app).bios.search, Search::Failed { copy: true });
}

#[test]
fn the_keyboard_goes_everywhere() {
    let Some(mut app) = started_with(NEW, true) else { return };
    // Enter alone goes on; the first arrow lights what is chosen
    key(&mut app, NamedKey::ArrowDown);
    assert_eq!(panel(&mut app).focus, Some(SAct::Language(0)));
    key(&mut app, NamedKey::ArrowDown);
    key(&mut app, NamedKey::ArrowRight);
    assert_eq!(panel(&mut app).focus, Some(SAct::Language(5)));
    key(&mut app, NamedKey::Enter);
    assert_eq!(sent(&app, "strings")[0].get("language").str(), "zh");
    for _ in 0..4 {
        key(&mut app, NamedKey::ArrowDown);
    }
    assert_eq!(panel(&mut app).focus, Some(SAct::Next));
    key(&mut app, NamedKey::Enter);
    assert_eq!((step(&app), panel(&mut app).focus), (Some(COLOURS), None));
    // on the styles, the first arrow lights the window's own, the next one its neighbour
    panel(&mut app).go(STYLE);
    for (named, at) in [(NamedKey::ArrowRight, 0), (NamedKey::ArrowRight, 1), (NamedKey::ArrowLeft, 0), (NamedKey::ArrowRight, 1)] {
        key(&mut app, named);
        assert_eq!(panel(&mut app).focus, Some(SAct::Style(at)));
    }
    key(&mut app, NamedKey::Enter);
    assert_eq!((app.ui.style, step(&app)), (WindowStyle::Modern, Some(STYLE)));
    app.show_style(WindowStyle::Classic);
    // Tab goes round every place of every panel, and each is drawn lit without a fault
    for at in [LANGUAGE, COLOURS, STYLE, ROMS, BIOS, PHONE] {
        panel(&mut app).go(at);
        drawn(&mut app, (1060, 530), 1.0);
        let places = panel(&mut app).places();
        let mut seen = Vec::new();
        for _ in 0..places.len() {
            key(&mut app, NamedKey::Tab);
            seen.extend(panel(&mut app).focus);
        }
        assert!(places.iter().all(|(act, _)| seen.contains(act)), "step {at}: {seen:?}");
        assert_eq!(places.iter().position(|(act, _)| *act == SAct::SkipAll), (at == LANGUAGE).then_some(places.len() - 1), "the last stop of the first panel");
    }
    // the arrows reach it too
    panel(&mut app).go(LANGUAGE);
    for _ in 0..5 {
        key(&mut app, NamedKey::ArrowDown);
    }
    assert_eq!(panel(&mut app).focus, Some(SAct::SkipAll));
    // Enter with nothing lit is the panel's main button
    panel(&mut app).go(ROMS);
    key(&mut app, NamedKey::Enter);
    assert_eq!(app.ui.picker_for.as_deref(), Some("setup_roms"));
}

#[test]
fn the_gamepad_answers_them_over_the_front_end_too() {
    let Some(mut app) = started(NEW) else { return };
    for wall in [false, true] {
        app.ui.wall.open = wall;
        panel(&mut app).go(COLOURS);
        drawn(&mut app, (1060, 530), 1.0);
        for (button, dx, dy, named) in [("move", 1, 0, NamedKey::ArrowRight), ("move", 0, 1, NamedKey::ArrowDown), ("a", 0, 0, NamedKey::Enter), ("b", 0, 0, NamedKey::BrowserBack)] {
            app.pad_event(button, dx, dy);
            assert_eq!(app.ui.wall.pad_keys.pop(), Some(named), "{button}, front-end {wall}");
        }
        for other in ["start", "lb", "rb", "y", "quit", "l2"] {
            app.pad_event(other, 0, 0);
            assert!(app.ui.wall.pad_keys.is_empty() && app.ui.wall.open == wall && app.ui.overlay.is_none(), "{other} does nothing behind them");
        }
        key(&mut app, NamedKey::BrowserBack);
        assert_eq!(step(&app), Some(LANGUAGE));
        key(&mut app, NamedKey::BrowserBack);
        assert_eq!(step(&app), Some(LANGUAGE), "B never closes them");
    }
}

#[test]
fn asked_for_in_options_they_come_once_it_is_closed() {
    let Some(mut app) = started("{}") else { return };
    app.ui.options_open = true;
    app.option_act(crate::options::Act::Setup);
    assert_eq!(sent(&app, "save_options").len(), 1);
    assert!(!app.setup_due(), "Options is still open");
    app.ui.options_open = false;
    assert!(app.setup_due());
    assert!(panel(&mut app).again && panel(&mut app).updated.is_none());
    assert!(press(&mut app, SAct::Keep));
}

#[test]
fn the_whole_card_is_in_every_window() {
    let Some(mut app) = started_with(UPDATED, true) else { return };
    roms(&mut app, ROM);
    for (size, scale) in [((1060, 530), 1.0f32), ((2120, 1060), 2.0), ((1325, 663), 1.25), ((554, 980), 1.0), ((1280, 720), 2.0), ((3840, 2160), 1.0)] {
        for at in [LANGUAGE, COLOURS, STYLE, ROMS, BIOS, PHONE] {
            panel(&mut app).go(at);
            drawn(&mut app, size, scale);
            let panel = panel(&mut app);
            let card = panel.hits.card;
            assert!(card.x >= 0 && card.y >= 0 && card.right() <= size.0 && card.bottom() <= size.1, "{size:?}: {card:?}");
            assert!(panel.places().iter().all(|(_, rect)| rect.intersect(card) == *rect));
        }
    }
}

#[test]
fn skip_setup_ends_them_and_keeps_the_language() {
    for (chosen, kept) in [(None, "en"), (Some(1), "fr")] {
        let Some(mut app) = started_with(NEW, true) else { return };
        if let Some(at) = chosen {
            press(&mut app, SAct::Language(at));            // its words are not there yet
        }
        let asked = app.sent.len();
        assert!(press(&mut app, SAct::SkipAll));
        assert_eq!(step(&app), None);
        let since: Vec<_> = app.sent[asked..].iter().map(|(op, fields)| (op.clone(), fields.to_string())).collect();
        assert_eq!(since, [("preferences".to_string(), format!(r#"{{"values":{{"language":"{kept}"}}}}"#)), ("setup_end".into(), r#"{"keep":false}"#.into())]);
        assert!(!app.setup_due(), "they do not come back");
    }
}

#[test]
fn skip_setup_is_for_a_new_player_on_the_first_panel_only() {
    let Some(mut app) = started(NEW) else { return };
    assert!(panel(&mut app).places().iter().any(|(act, _)| *act == SAct::SkipAll), "with five panels too");
    // never what Enter does by itself; its word shows under the pointer and leaves with it
    let (_, rect) = panel(&mut app).places().into_iter().find(|(act, _)| *act == SAct::SkipAll).unwrap();
    app.panel_moved(rect.centre().0, rect.centre().1);
    assert_eq!(app.ui.tooltip.as_ref().map(|(words, _)| words.as_str()), Some("Everything can be set later, in Options."));
    app.panel_moved(2, 2);
    assert!(app.ui.tooltip.is_none());
    key(&mut app, NamedKey::Enter);
    assert_eq!(step(&app), Some(COLOURS));
    assert!(!press(&mut app, SAct::SkipAll));
    let Some(mut app) = started(UPDATED) else { return };
    assert!(!press(&mut app, SAct::SkipAll) && step(&app) == Some(LANGUAGE), "after an update");
    let Some(mut app) = started("{}") else { return };
    app.setup_open(None, true);
    assert!(!press(&mut app, SAct::SkipAll) && press(&mut app, SAct::Keep), "from Options");
}

const APP: &str = r#"{"available":true,"here":false,"file":"D:\\RR\\datas\\android-app\\app.apk","bytes":1787036}"#;

fn fetch(app: &mut App) -> Fetch {
    let shown = panel(app).app.as_ref().unwrap().fetch;
    assert_eq!(app.ui.phone.app.as_ref().unwrap().fetch, shown, "one state, wherever it shows");
    shown
}

/// The panels at the phone's, on a converter that answers APP.
fn at_the_phone() -> Option<App> {
    let mut app = started_with(NEW, true)?;
    assert_eq!(sent(&app, "phone_app").len(), 1);
    app.phone_answer(PPending::App, &json(APP), None);
    panel(&mut app).go(PHONE);
    Some(app)
}

#[test]
fn the_phones_panel_is_there_only_when_the_app_can_be_had() {
    let Some(mut app) = started(NEW) else { return };
    assert_eq!((panel(&mut app).steps().len(), sent(&app, "phone_app").len()), (5, 0), "nothing is asked of it either");
    panel(&mut app).go(BIOS);
    assert!(!press(&mut app, SAct::Skip) && press(&mut app, SAct::Next) && step(&app).is_none(), "the BIOS is the last");
    let Some(mut app) = started_with(NEW, true) else { return };
    assert_eq!(panel(&mut app).steps().len(), 6);
    // a second hello without it while they show: the panels stay those they opened with
    panel(&mut app).go(PHONE);
    app.ui.phone.app = None;
    drawn(&mut app, (1060, 530), 1.0);
    app.phone_answer(PPending::App, &json(APP), None);
    assert!(panel(&mut app).steps().len() == 6 && press(&mut app, SAct::Next) && step(&app).is_none());
}

#[test]
fn the_app_is_fetched_stopped_fetched_again_and_shown() {
    let Some(mut app) = at_the_phone() else { return };
    assert_eq!(fetch(&mut app), Fetch::Before);
    assert!(sent(&app, "phone_app_get").is_empty() && !press(&mut app, SAct::PhoneStop) && !press(&mut app, SAct::PhoneShow), "nothing is downloaded before it is asked");
    press(&mut app, SAct::PhoneGet);
    assert_eq!((sent(&app, "phone_app_get")[0].get("number").num(), fetch(&mut app)), (1.0, Fetch::Running(0.0)));
    app.on_event("phone_app", &json(r#"{"number":1,"done":500,"total":1000}"#));
    assert_eq!(fetch(&mut app), Fetch::Running(0.5));
    assert!(!press(&mut app, SAct::PhoneGet), "once at a time");
    press(&mut app, SAct::PhoneStop);
    assert_eq!((sent(&app, "phone_app_stop")[0].get("number").num(), fetch(&mut app)), (1.0, Fetch::Before));
    // the second one goes on, whatever the first still says
    press(&mut app, SAct::PhoneGet);
    app.on_event("phone_app", &json(r#"{"number":1,"done":900,"total":1000}"#));
    app.phone_answer(PPending::AppGet(1), &json(r#"{"cancelled":true}"#), None);
    app.phone_answer(PPending::App, &json(APP), None);
    assert_eq!(fetch(&mut app), Fetch::Running(0.0));
    app.phone_answer(PPending::AppGet(2), &json(APP), None);
    assert_eq!(fetch(&mut app), Fetch::There);
    assert!(press(&mut app, SAct::PhoneShow) && step(&app) == Some(PHONE), "shown, and the panel stays for its three lines");
    // the player took the file away
    app.phone_answer(PPending::App, &json(APP), None);
    assert_eq!(fetch(&mut app), Fetch::Before);
    // here from the start
    app.phone_answer(PPending::App, &json(&APP.replace("\"here\":false", "\"here\":true")), None);
    assert_eq!(fetch(&mut app), Fetch::There);
}

#[test]
fn whatever_the_download_does_the_way_on_and_back_stay_live() {
    let failed = r#"{"said":"setup_phone_failed"}"#;
    for state in [Fetch::Before, Fetch::Running(0.0), Fetch::Failed, Fetch::There] {
        for act in [SAct::Next, SAct::Back] {
            let Some(mut app) = at_the_phone() else { return };
            if state != Fetch::Before {
                press(&mut app, SAct::PhoneGet);
            }
            match state {
                Fetch::Failed => app.phone_answer(PPending::AppGet(1), &json(failed), None),
                Fetch::There => app.phone_answer(PPending::AppGet(1), &json(APP), None),
                _ => {}
            }
            assert_eq!(fetch(&mut app), state);
            assert!(press(&mut app, act), "{state:?} {act:?}");
            assert_eq!(step(&app), (act == SAct::Back).then_some(BIOS));
            assert!(sent(&app, "phone_app_stop").is_empty(), "a download asked for goes on");
            // its answer once they are closed is kept for the number's card
            if (state, act) == (Fetch::Running(0.0), SAct::Next) {
                app.phone_answer(PPending::AppGet(1), &json(APP), None);
                assert_eq!(app.ui.phone.app.as_ref().unwrap().fetch, Fetch::There);
            }
        }
    }
    // it failed: said, and asked again; a call that broke is the same
    let Some(mut app) = at_the_phone() else { return };
    for number in 1..3 {
        press(&mut app, SAct::PhoneGet);
        app.phone_answer(PPending::AppGet(number), &json(failed), (number == 2).then(|| "gone".into()));
        assert_eq!((fetch(&mut app), app.ui.overlay.is_none()), (Fetch::Failed, true));
    }
}

#[test]
fn enter_on_the_phones_panel_gets_the_app_and_never_ends_nor_stops_anything() {
    let Some(mut app) = at_the_phone() else { return };
    for _ in 0..4 {
        key(&mut app, NamedKey::Enter);
    }
    assert_eq!((sent(&app, "phone_app_get").len(), sent(&app, "phone_app_stop").len(), step(&app)), (1, 0, Some(PHONE)));
    app.phone_answer(PPending::AppGet(1), &json(APP), None);
    // the file is there: the first Enter only lights the way on (it may be the press that waited for the download), the next one takes it, and
    // none opens the file manager
    key(&mut app, NamedKey::Enter);
    assert_eq!((panel(&mut app).focus, step(&app)), (Some(SAct::Next), Some(PHONE)));
    key(&mut app, NamedKey::Enter);
    assert_eq!(step(&app), None);
}

#[test]
fn the_number_card_has_the_apps_button_under_the_same_condition() {
    let button = |app: &App| match &app.ui.overlay {
        Some(Overlay::Prompt(card)) => (card.first_apart, card.buttons[0].label.clone(), card.message.clone()),
        _ => panic!("the number"),
    };
    let Some(mut app) = started("{}") else { return };
    app.phone_act(PAct::Another);
    assert_eq!((button(&app).0, button(&app).1.as_str(), sent(&app, "phone_app").len()), (false, "Connect", 0));
    let Some(mut app) = started_with("{}", true) else { return };
    app.phone_act(PAct::Another);
    app.phone_answer(PPending::App, &json(APP), None);
    assert_eq!((button(&app).0, button(&app).1.as_str(), sent(&app, "phone_app").len()), (true, "Download to this PC", 1));
    app.phone_act(PAct::AppGet);
    app.on_event("phone_app", &json(r#"{"number":1,"done":45,"total":100}"#));
    assert_eq!(button(&app).1, "Stop (45 %)");
    app.phone_answer(PPending::AppGet(1), &json(r#"{"said":"setup_phone_failed"}"#), None);
    assert_eq!((button(&app).1.as_str(), button(&app).2.as_str()), ("Download to this PC", "The download failed. Try again, or later from “My phone”."));
    app.phone_act(PAct::AppGet);
    assert_eq!(button(&app).2, "");
    app.phone_answer(PPending::AppGet(2), &json(APP), None);
    assert_eq!(button(&app).1, "Show the file");
    // Enter is still « Connect »
    let Some(Overlay::Prompt(card)) = &mut app.ui.overlay else { panic!() };
    let pressed = card.key(&Key::Named(NamedKey::Enter), None, false, false);
    assert!(matches!(pressed, crate::overlay::Outcome::Stay(crate::app::Action::Phone(PAct::Go))));
}

#[test]
fn the_apps_download_leaves_the_pairings_words_and_an_old_failure_is_not_said_again() {
    let message = |app: &App| match &app.ui.overlay {
        Some(Overlay::Prompt(card)) => card.message.clone(),
        _ => panic!("the number"),
    };
    let Some(mut app) = started_with("{}", true) else { return };
    app.phone_act(PAct::Another);
    app.phone_answer(PPending::App, &json(APP), None);
    app.phone_act(PAct::AppGet);
    // what the pairing says while the app comes down stays on the card
    let Some(Overlay::Prompt(card)) = &mut app.ui.overlay else { panic!() };
    card.message = "This is not the number on the phone.".into();
    app.on_event("phone_app", &json(r#"{"number":1,"done":45,"total":100}"#));
    assert_eq!(message(&app), "This is not the number on the phone.");
    app.phone_answer(PPending::AppGet(1), &json(r#"{"said":"setup_phone_failed"}"#), None);
    assert_eq!(app.ui.phone.app.as_ref().unwrap().fetch, Fetch::Failed);
    // the card closed and opened again: where the app stands is asked, and the failure of before is not written on it
    app.ui.overlay = None;
    app.phone_act(PAct::Another);
    app.phone_answer(PPending::App, &json(APP), None);
    assert_eq!((message(&app).as_str(), app.ui.phone.app.as_ref().unwrap().fetch), ("", Fetch::Before));
}

/// The phone's panel shows the code while the app has still to be had (before, or after a failure): at the left of its three lines, inside the card, black on
/// white. Once the PC's way is taken, or where the app has no address, the panel is the one of the cable's lines, without a code.
#[test]
fn the_phones_panel_shows_the_code_until_the_pcs_way_is_taken() {
    let Some(mut app) = at_the_phone() else { return };
    let size = (1060, 530);
    let pixels = drawn(&mut app, size, 1.0);
    let at = panel(&mut app).code_at;
    let side = (41 + 8) * 3;
    assert_eq!((at.w, at.h), (side, side), "the address of a release: 41 modules, three pixels each, and the margin");
    let pixel = |x: i32, y: i32| pixels[(y * size.0 + x) as usize];
    // the margin is white, the corner of the first finder black, the middle of its ring white
    assert_eq!((pixel(at.x + 6, at.y + 6), pixel(at.x + 13, at.y + 13), pixel(at.x + 16, at.y + 16)), (0xffffff, 0x000000, 0xffffff));
    assert!(!at.is_empty() && at.x > 0 && at.right() < size.0 && at.bottom() < size.1);
    // a failure leaves it there; the PC's way takes it away, and so does its end
    app.phone_act(PAct::AppGet);
    drawn(&mut app, size, 1.0);
    assert!(panel(&mut app).code_at.is_empty(), "the file comes down: the cable's lines");
    app.phone_answer(PPending::AppGet(1), &json(r#"{"said":"setup_phone_failed"}"#), None);
    drawn(&mut app, size, 1.0);
    assert_eq!(panel(&mut app).code_at, at, "a failure: the code again");
    app.phone_act(PAct::AppGet);
    app.phone_answer(PPending::AppGet(2), &json(APP), None);
    drawn(&mut app, size, 1.0);
    assert!(panel(&mut app).code_at.is_empty(), "the file is there");
    // an app without an address has no code: the panel of before
    let Some(mut app) = at_the_phone() else { return };
    app.ui.phone.app.as_mut().unwrap().address.clear();
    panel(&mut app).app.as_mut().unwrap().address.clear();
    drawn(&mut app, size, 1.0);
    assert!(panel(&mut app).code_at.is_empty());
}

