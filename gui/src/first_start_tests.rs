//! The first start's panels driven as a player does: the pointer, the keyboard, the gamepad; what each step asks of the converter, what a skip
//! does not, and what waits behind until they end.

use crate::app::App;
use crate::extras_app::{Panel, XPending};
use crate::first_start::{SAct, Search, Setup, BIOS, COLOURS, LANGUAGE, ROMS};
use crate::first_start_app::shown;
use crate::gfx::Canvas;
use crate::i18n::Strings;
use crate::json::Json;
use crate::overlay::Overlay;
use crate::paint::{Paint, Scale};
use crate::theme::{Palette, CUSTOM};
use winit::keyboard::{Key, NamedKey};

fn json(text: &str) -> Json {
    Json::parse(text).unwrap()
}

/// A window whose converter said « due » in its hello.
fn started(due: &str) -> Option<App> {
    let mut app = App::for_tests()?;
    let ui = &mut app.ui;
    ui.failure = None;
    ui.strings = Strings::of_repository("en");
    ui.languages = [("en", "English"), ("fr", "Français"), ("it", "Italiano"), ("es", "Español"), ("de", "Deutsch"), ("zh", "中文"), ("ja", "日本語"), ("ru", "Русский")]
        .map(|(code, name)| (code.to_string(), name.to_string())).to_vec();
    (ui.language, ui.ready, ui.theme, ui.pal) = ("en".into(), true, "ocean".into(), Palette::named("ocean"));
    app.text = Some(crate::text::Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap());
    app.setup_at_start(&json(due));
    drawn(&mut app, (1060, 530), 1.0);
    Some(app)
}

fn drawn(app: &mut App, size: (i32, i32), scale: f32) {
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let (mut text, mut icons, pal) = (app.text.take().unwrap(), crate::icons::Icons::default(), app.ui.pal);
    App::paint_panels(&mut app.ui, &mut Paint { c: &mut Canvas::new(&mut pixels, size.0, size.1), text: &mut text, icons: &mut icons, pal, s: Scale(scale) }, size);
    app.text = Some(text);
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
    assert!(app.panel_key(&Key::Named(named), None));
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
    // no folder yet: Next waits, Skip does not
    assert!(step(&app) == Some(ROMS) && !press(&mut app, SAct::Next));
    press(&mut app, SAct::RomFolder);
    assert_eq!(app.ui.picker_for.as_deref(), Some("setup_roms"));
    app.ui.overlay = None;
    app.picker_picked(vec![r"D:\roms".into()]);
    assert_eq!(sent(&app, "setup_roms").last().unwrap().get("root").str(), r"D:\roms");
    assert_eq!(panel(&mut app).looking.as_deref(), Some(r"D:\roms"));
    answered(&mut app, XPending::SetupRoms, ROM);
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
    let asked = app.sent.len();
    press(&mut app, SAct::Next);
    press(&mut app, SAct::Next);
    press(&mut app, SAct::Skip);
    assert_eq!(step(&app), Some(BIOS));
    press(&mut app, SAct::Next);                    // « Skip and finish »
    let since: Vec<_> = app.sent[asked..].iter().map(|(op, fields)| (op.clone(), fields.to_string())).collect();
    assert_eq!(since, [("preferences".to_string(), r#"{"values":{"language":"en"}}"#.to_string()), ("setup_end".into(), r#"{"keep":false}"#.into())]);
}

#[test]
fn back_goes_back_and_forgets_nothing() {
    let Some(mut app) = started(NEW) else { return };
    answered(&mut app, XPending::SetupRoms, ROM);
    for _ in 0..3 {
        press(&mut app, SAct::Next);
    }
    assert_eq!(step(&app), Some(BIOS));
    for left in [ROMS, COLOURS, LANGUAGE] {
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
    answered(&mut app, XPending::SetupRoms, ROM);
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
    app.ui.extras.panels.last_mut().map(|_| ()).unwrap();
    press(&mut app, SAct::Next);
    press(&mut app, SAct::Next);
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
    press(&mut app, SAct::Keep);
    answered(&mut app, XPending::SetupEnd, r##"{"language":"de","strings":{"setup_next":"Weiter"},"strings_en":{},"theme":"ocean","theme_random":false,"theme_custom":["#101820","#F2AA4C"]}"##);
    assert_eq!((app.ui.theme.as_str(), app.ui.language.as_str(), app.ui.tr("setup_next").as_str()), ("ocean", "de", "Weiter"));
    assert_eq!(app.ui.pal.gold, Palette::named("ocean").gold);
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
        app.panel_key(&Key::Character(typed.into()), Some(typed));
    }
    assert_eq!(values(&app).len(), saved, "half a colour is no colour");
    app.setup_paste("ff0000");
    assert_eq!(panel(&mut app).colours[1], "#1ff0000");
    for _ in 0..8 {
        app.panel_key(&Key::Named(NamedKey::Backspace), None);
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
    answered(&mut app, XPending::SetupRoms, ROM);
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
    assert!(press(&mut app, SAct::Back) && step(&app) == Some(COLOURS), "nothing is held while it is looked at");
    press(&mut app, SAct::Next);
    answered(&mut app, XPending::SetupRoms, r#"{"root":"\\\\nas\\Games","answered":false,"model":"","machines":[],"bios":""}"#);
    let folder = panel(&mut app).roms.clone().unwrap();
    assert_eq!((folder.path.as_str(), folder.answered), (r"\\nas\Games", false));
    assert!(press(&mut app, SAct::Next) && step(&app) == Some(BIOS));
    assert_eq!(panel(&mut app).bios.folder, None);
}

#[test]
fn a_folder_dropped_on_its_panel_is_kept_and_anything_else_joins_the_list() {
    let Some(mut app) = started(NEW) else { return };
    let folder = std::env::temp_dir().to_string_lossy().into_owned();
    assert!(!app.setup_drop(std::slice::from_ref(&folder)), "the language's panel takes none");
    panel(&mut app).go(ROMS);
    assert!(!app.setup_drop(&["no such folder".into()]) && !app.setup_drop(&[folder.clone(), folder.clone()]));
    assert!(app.setup_drop(std::slice::from_ref(&folder)));
    assert_eq!(sent(&app, "setup_roms").last().unwrap().get("root").str(), folder);
}

#[test]
fn the_keyboard_goes_everywhere() {
    let Some(mut app) = started(NEW) else { return };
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
    // Tab goes round every place of every panel, and each is drawn lit without a fault
    for at in [LANGUAGE, COLOURS, ROMS, BIOS] {
        panel(&mut app).go(at);
        drawn(&mut app, (1060, 530), 1.0);
        let places = panel(&mut app).places();
        let mut seen = Vec::new();
        for _ in 0..places.len() {
            key(&mut app, NamedKey::Tab);
            seen.extend(panel(&mut app).focus);
        }
        assert!(places.iter().all(|(act, _)| seen.contains(act)), "step {at}: {seen:?}");
    }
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
    let Some(mut app) = started(UPDATED) else { return };
    answered(&mut app, XPending::SetupRoms, ROM);
    for (size, scale) in [((1060, 530), 1.0f32), ((2120, 1060), 2.0), ((1325, 663), 1.25), ((554, 980), 1.0), ((1280, 720), 2.0), ((3840, 2160), 1.0)] {
        for at in [LANGUAGE, COLOURS, ROMS, BIOS] {
            panel(&mut app).go(at);
            drawn(&mut app, size, scale);
            let panel = panel(&mut app);
            let card = panel.hits.card;
            assert!(card.x >= 0 && card.y >= 0 && card.right() <= size.0 && card.bottom() <= size.1, "{size:?}: {card:?}");
            assert!(panel.places().iter().all(|(_, rect)| rect.intersect(card) == *rect));
        }
    }
}
