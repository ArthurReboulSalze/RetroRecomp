use super::*;
use crate::gfx::Canvas;
use crate::other_card::Place;
use crate::overlay::Outcome;
use crate::paint::{Paint, Scale};
use crate::wall::{is_other, ALL, FAVORITES, SEARCH};
use winit::keyboard::{Key, NamedKey};

const LISTED: &str = r#"{"programs":[
    {"key":"other:1","executable":"D:\\Games\\OutRun\\OutRun.exe","system":"other","identity":"1","title":"OutRun","file":"OutRun.exe","favorite":true,"modified":5,"status":"covered"},
    {"key":"other:2","executable":"E:\\Old\\chess.exe","system":"other","identity":"2","title":"Chess","file":"chess.exe","favorite":false,"modified":6,"status":"missing"}]}"#;
const DRAFT: &str = r#"{"draft":7,"key":null,"program":"D:\\Games\\OutRun\\OutRun.exe","name":"OutRun","picture":null,"icon":null}"#;

fn json(text: &str) -> Json {
    Json::parse(text).unwrap()
}

/// The front-end with a Master System game, a favourite of the Mega Drive, and two programs, one of them gone.
fn front_end() -> Option<App> {
    let mut app = App::for_tests()?;
    app.ui.failure = None;
    app.ui.ready = true;
    app.ui.strings = crate::i18n::Strings::of_repository("en");
    app.ui.system_order = vec!["sms".into(), "md".into()];
    for id in ["sms", "md"] {
        app.ui.systems.insert(id.into(), crate::model::System { id: id.into(), label: id.to_uppercase(), name: id.to_uppercase(), ..Default::default() });
    }
    app.ui.games.list = [("/a", "sms", "Alex Kidd", false), ("/b", "md", "Sonic", true)].map(|(key, system, title, favorite)| Game {
        key: key.into(), system: system.into(), title: title.into(), identity: key.into(), status: "covered".into(), favorite, ..Game::default() }).into();
    (app.ui.games.loaded, app.ui.wall.loaded, app.ui.wall.open, app.ui.wall.focused_window) = (true, true, true, true);
    app.ui.wall.memory.order = "title".into();
    app.wall_rebuild(false);
    app.other_answer(OPending::List, &json(LISTED), None);
    app.sent.clear();
    Some(app)
}

fn show(app: &mut App, shelf: &str) {
    let index = app.ui.wall.index_of(shelf);
    app.select_shelf(index, false, false);
}

fn titles(app: &App) -> Vec<String> {
    app.ui.wall.games.iter().map(|&at| app.ui.wall.list[at].title.clone()).collect()
}

fn sent(app: &App, op: &str) -> Vec<Json> {
    app.sent.iter().filter(|(name, _)| name == op).map(|(_, fields)| fields.clone()).collect()
}

fn paint(app: &mut App, size: (i32, i32), scale: f32) {
    let mut text = crate::text::Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
    app.layout = crate::view::layout(&app.ui, &mut text, Scale(scale), size);
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let (mut canvas, pal) = (Canvas::new(&mut pixels, size.0, size.1), app.ui.pal);
    let mut icons = crate::icons::Icons::default();
    crate::view::paint(&mut app.ui, &app.layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) });
}

fn card(app: &mut App) -> &mut Card {
    app.other_card().expect("no card")
}

/// A key of the player's, or of the pad (`pad_event`), on what is open.
fn give(app: &mut App, key: NamedKey) {
    let later = Instant::now() + Duration::from_secs(2);
    match app.overlay_key(&Key::Named(key), None, false, later) {
        Some(Outcome::Stay(crate::app::Action::Wall(act))) => app.wall_act(act),
        Some(Outcome::Close) => {
            app.ui.overlay = None;
            app.picker_closed();
        }
        Some(Outcome::Picked(paths)) => {
            app.ui.overlay = None;
            app.picker_picked(paths);
        }
        _ => {}
    }
}

#[test]
fn it_stands_beside_the_favourites_and_none_is_a_compiled_game() {
    let Some(mut app) = front_end() else { return };
    let ids: Vec<&str> = app.ui.wall.shelves.iter().map(|shelf| shelf.id.as_str()).collect();
    assert_eq!(ids[..4], [SEARCH, FAVORITES, OTHER, ALL]);
    assert_eq!((app.ui.games.list.len(), app.ui.games.list.iter().any(is_other)), (2, false), "never in Compiled Games' list");
    show(&mut app, OTHER);
    assert_eq!(titles(&app), ["Chess", "OutRun", "Add a program…"]);
    assert_eq!(app.ui.wall.shelves[app.ui.wall.shelf].count(), 2, "the tile that adds is not counted");
    show(&mut app, FAVORITES);
    assert_eq!(titles(&app), ["OutRun", "Sonic"], "a favourite program among the favourite games");
    show(&mut app, ALL);
    assert_eq!(titles(&app), ["Alex Kidd", "Sonic"], "not a machine's");
    app.ui.wall.query = "out".into();
    app.wall_rebuild(true);
    show(&mut app, SEARCH);
    assert_eq!(titles(&app), ["OutRun"], "the search finds it");
    // whatever the order, the tile that adds one is the last
    show(&mut app, OTHER);
    for _ in 0..3 {
        app.wall_act(WAct::NextOrder);
        assert_eq!(titles(&app).last().map(String::as_str), Some("Add a program…"));
    }
    // empty, the category is there with that tile alone
    app.other_answer(OPending::List, &json(r#"{"programs":[]}"#), None);
    assert_eq!((titles(&app), app.ui.wall.shelf_id()), (vec!["Add a program…".to_string()], OTHER));
}

/// A game that ended, a scan, a conversion: the games are read again while the front-end shows a program among them (review, F1: the window closed).
#[test]
fn the_games_read_again_leave_the_chosen_tile_where_it_was() {
    let read = |app: &mut App, titles: &[(&str, &str)]| {
        let rows: Vec<String> = titles.iter().map(|(key, title)| format!(
            r#"{{"key":"{key}","system":"md","title":"{title}","identity":"{key}","status":"covered","favorite":true}}"#)).collect();
        app.games_answer(crate::games_app::GPending::Games, &json(&format!(r#"{{"games":[{}]}}"#, rows.join(","))), None);
    };
    let chosen = |app: &App| app.ui.wall.focused().map(|game| game.title.clone());
    for shelf in [FAVORITES, SEARCH] {
        let Some(mut app) = front_end() else { return };
        read(&mut app, &[("/b", "Sonic")]);
        app.ui.wall.query = "o".into();
        app.wall_rebuild(true);
        show(&mut app, shelf);
        app.ui.wall.on_tab = false;
        app.ui.wall.focus = titles(&app).iter().position(|title| title == "Sonic").unwrap();
        assert!(app.ui.wall.focus > 0, "a program stands before it");
        read(&mut app, &[("/b", "Sonic")]);
        assert_eq!(chosen(&app).as_deref(), Some("Sonic"), "{shelf}");
        read(&mut app, &[("/a", "Golden Axe"), ("/b", "Sonic")]);
        assert_eq!(chosen(&app).as_deref(), Some("Sonic"), "{shelf}: one more before it");
        // the chosen game is gone: the one that took its place
        read(&mut app, &[]);
        assert_eq!(chosen(&app).as_deref(), Some("OutRun"), "{shelf}");
        // a program stays chosen too
        read(&mut app, &[("/a", "Golden Axe")]);
        assert_eq!(chosen(&app).as_deref(), Some("OutRun"), "{shelf}");
    }
}

#[test]
fn nothing_of_a_machine_is_asked_for_a_program() {
    let Some(mut app) = front_end() else { return };
    for shelf in [OTHER, FAVORITES] {
        show(&mut app, shelf);
        for request in ["games_refresh", "wall_facts"] {
            for fields in sent(&app, request) {
                let text = fields.to_string();
                assert!(!text.contains("other"), "{shelf} {request} {text}");
            }
        }
    }
    assert_eq!(app.ui.wall.shown_machines(), Some(vec!["md".into()]));
    show(&mut app, FAVORITES);
    app.ui.wall.selected = ["other:1", "/b"].map(str::to_string).into();
    app.open_menu();
    let acts = |app: &App| app.ui.wall.menu.as_ref().unwrap().rows.iter().map(|row| row.act.clone()).collect::<Vec<_>>();
    assert!(!acts(&app).iter().any(|act| matches!(act, WAct::Delete(_) | WAct::Reconvert(_) | WAct::Find(_) | WAct::Apply(_) | WAct::RemoveCover(_))));
    app.ui.wall.menu = None;
    app.wall_act(WAct::Favorite(vec!["other:1".into(), "/b".into()], false));
    assert_eq!(sent(&app, "program_favorite").len(), 1);
    assert_eq!(sent(&app, "favorite").iter().map(Json::to_string).collect::<String>().matches("other").count(), 0);
    assert!(titles(&app).is_empty());
}

#[test]
fn a_tile_starts_its_program_and_the_pad_waits_until_it_ends() {
    let Some(mut app) = front_end() else { return };
    show(&mut app, OTHER);
    app.ui.wall.focus = 1;
    app.pad_event("a", 0, 0);
    assert_eq!(sent(&app, "program_start").len(), 1);
    assert!(sent(&app, "play").is_empty(), "never as a game of ours");
    app.other_answer(OPending::Start("other:1".into()), &json(r#"{"started":true}"#), None);
    assert!(!crate::wall_input::pad_acts(&app.ui));
    app.pad_event("a", 0, 0);
    assert_eq!(sent(&app, "program_start").len(), 1, "one at a time");
    app.other_tick();
    app.on_event("played", &json(r#"{"key":"other:1"}"#));
    app.other_tick();
    assert!(crate::wall_input::pad_acts(&app.ui) && app.ui.wall.other.running.is_none());
    // refused: said, and nothing runs
    app.other_answer(OPending::Start("other:1".into()), &Json::Null, Some("it could not".into()));
    assert!(matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.message == "it could not"));
    assert!(app.ui.games.playing.is_none());
}

/// Windows asks for administrator rights before it answers (review, F4): from the press on, the pad waits and nothing else starts.
#[test]
fn nothing_else_starts_while_a_start_waits_for_its_answer() {
    let Some(mut app) = front_end() else { return };
    show(&mut app, OTHER);
    app.ui.wall.focus = 1;
    for refused in [None, Some("it could not".to_string())] {
        app.sent.clear();
        app.ui.overlay = None;
        app.wall_act(WAct::Play);
        assert_eq!(sent(&app, "program_start").len(), 1);
        assert!(matches!(sent(&app, "program_start")[0].get("owner"), Json::Num(_)), "the window Windows asks over");
        assert!(!crate::wall_input::pad_acts(&app.ui), "the pad waits");
        show(&mut app, "sms");
        app.wall_act(WAct::Play);
        assert!(sent(&app, "play").is_empty());
        show(&mut app, OTHER);
        app.ui.wall.focus = 1;
        app.wall_act(WAct::Play);
        assert_eq!(sent(&app, "program_start").len(), 1);
        // the player said no, or it failed: everything is free again
        app.other_answer(OPending::Start("other:1".into()), &json(r#"{"started":false}"#), refused);
        assert!(app.ui.games.playing.is_none());
    }
}

/// In the window's own picker, right goes into a folder and never takes a file.
#[test]
fn right_never_chooses_a_file() {
    let Some(mut app) = front_end() else { return };
    app.ui.wall.other.by_pad = true;
    app.other_act(OAct::Add);
    for (index, (dir, key)) in [(true, Some(NamedKey::Enter)), (false, None)].into_iter().enumerate() {
        let Some(Overlay::Picker(picker)) = &mut app.ui.overlay else { panic!("no picker") };
        picker.only_roms = false;
        picker.show("/home".into(), "/".into(), vec![crate::overlay::Entry { name: format!("e{index}"), dir, size: 1 }], Vec::new());
        app.pad_event("move", 1, 0);
        assert_eq!(app.ui.wall.pad_keys.pop(), None, "nothing is chosen yet");
        give(&mut app, NamedKey::ArrowDown);
        app.pad_event("move", 1, 0);
        assert_eq!(app.ui.wall.pad_keys.pop(), key);
    }
}

/// A message of the converter's takes the place of the card, or of the picker opened from it: once it is read, the card is back with what was typed.
#[test]
fn a_message_never_loses_the_card() {
    for picking in [false, true] {
        let Some(mut app) = front_end() else { return };
        app.other_answer(OPending::Card, &json(DRAFT), None);
        card(&mut app).name = "Typed".into();
        if picking {
            app.ui.wall.other.by_pad = true;
            app.other_act(OAct::Program);
        }
        app.message("a conversion ended".into());
        app.other_go_on();
        assert!(matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog)) if dialog.message == "a conversion ended"), "{picking}");
        app.ui.overlay = None;
        app.other_go_on();
        assert!(matches!(&app.ui.overlay, Some(Overlay::Program(card)) if card.name == "Typed"), "{picking}");
        // closed by the player, it does not come back
        app.other_act(OAct::Close);
        app.other_go_on();
        assert!(app.ui.overlay.is_none());
    }
}

#[test]
fn the_front_end_is_the_players_again_once_he_stays_in_front_of_it() {
    let start = Instant::now();
    let at = |seconds: f32| start + Duration::from_secs_f32(seconds);
    let mut running = Running { key: "other:1".into(), since: start, left: false, front: None, told: false };
    // its window has not come yet: this one is still in front, for a long time if need be
    assert!(back_at(&mut running, true, at(0.0)).is_some() && back_at(&mut running, true, at(20.0)).is_some());
    // it comes, then a launcher closes and this window flashes in front before the game's own
    assert!(back_at(&mut running, false, at(21.0)).is_some());
    assert_eq!(back_at(&mut running, true, at(25.0)), Some(at(28.0)));
    assert!(back_at(&mut running, false, at(26.0)).is_some());
    // the player is back and stays, while the launcher still runs
    assert_eq!(back_at(&mut running, true, at(100.0)), Some(at(103.0)));
    assert_eq!(back_at(&mut running, true, at(103.0)), None);
    // one that never shows a window
    let mut hidden = Running { key: "other:1".into(), since: start, left: false, front: None, told: false };
    assert_eq!((back_at(&mut hidden, true, at(29.0)), back_at(&mut hidden, true, at(30.0))), (Some(at(30.0)), None));
}

#[test]
fn one_click_on_the_last_tile_adds_a_program_and_two_start_one() {
    let Some(mut app) = front_end() else { return };
    show(&mut app, OTHER);
    let click = |app: &mut App, index: usize| app.wall_press(crate::wall_draw::WHit::Tile(index), false, false, false);
    click(&mut app, 1);
    assert!(sent(&app, "program_start").is_empty() && app.ui.overlay.is_none(), "chosen only");
    click(&mut app, 1);
    assert_eq!(sent(&app, "program_start").len(), 1);
    click(&mut app, 2);
    assert_eq!(app.ui.picker_for.as_deref(), Some("program"));
}

#[test]
fn a_program_that_is_gone_offers_to_be_found_or_taken_out() {
    let Some(mut app) = front_end() else { return };
    show(&mut app, OTHER);
    app.wall_accept();
    assert!(sent(&app, "program_start").is_empty());
    let menu = app.ui.wall.menu.clone().unwrap();
    assert_eq!(menu.heading, "Chess is no longer there");
    assert_eq!(menu.rows.iter().map(|row| row.act.clone()).collect::<Vec<_>>(),
               [WAct::Other(OAct::Find("other:2".into())), WAct::Other(OAct::Remove("other:2".into())), WAct::Nothing]);
    app.wall_act(WAct::Other(OAct::Remove("other:2".into())));
    let menu = app.ui.wall.menu.clone().unwrap();
    assert_eq!((menu.index, menu.rows[1].act.clone()), (1, WAct::Nothing), "Cancel is chosen first");
    assert!(menu.rows.iter().all(|row| row.note.as_deref() == Some("The program itself is not deleted.")));
    assert!(sent(&app, "program_remove").is_empty());
    app.wall_act(menu.rows[0].act.clone());
    assert_eq!(sent(&app, "program_remove").len(), 1);
    assert!(sent(&app, "delete").is_empty() && sent(&app, "delete_plan").is_empty());
}

#[test]
fn the_card_is_filled_changed_and_saved_with_the_keys_or_the_pad() {
    let Some(mut app) = front_end() else { return };
    app.other_answer(OPending::Card, &json(DRAFT), None);
    assert_eq!((card(&mut app).focus, card(&mut app).name.as_str()), (Place::Go, "OutRun"), "one press adds it as it is");
    assert!(matches!(app.overlay_key(&Key::Named(NamedKey::Enter), None, false, Instant::now()), Some(Outcome::Nothing)), "not before it was read");
    paint(&mut app, (1120, 940), 1.0);
    for (key, place) in [(NamedKey::ArrowDown, Place::Program), (NamedKey::ArrowDown, Place::Name), (NamedKey::ArrowDown, Place::Picture), (NamedKey::ArrowRight, Place::Picture),
                         (NamedKey::ArrowDown, Place::Go), (NamedKey::ArrowLeft, Place::Cancel), (NamedKey::ArrowRight, Place::Go), (NamedKey::Tab, Place::Program)] {
        give(&mut app, key);
        assert_eq!(card(&mut app).focus, place);
    }
    // letters go to the name wherever the frame is
    let _ = app.overlay_key(&Key::Character("2".into()), Some("2"), false, Instant::now() + Duration::from_secs(2));
    assert_eq!((card(&mut app).focus, card(&mut app).name.clone()), (Place::Name, "2".to_string()), "typed over it, as in a field just entered");
    card(&mut app).focus = Place::Go;
    give(&mut app, NamedKey::Enter);
    let saved = sent(&app, "program_save");
    assert_eq!((saved.len(), saved[0].get("draft").num(), saved[0].get("name").str()), (1, 7.0, "2"));
    assert!(saved[0].get("path").is_null() && saved[0].get("program").is_null(), "the window never sends a path to keep");
    app.other_answer(OPending::Saved(7.0), &json(r#"{"key":"other:1"}"#), None);
    assert!(app.ui.overlay.is_none());
    show(&mut app, OTHER);
    app.other_answer(OPending::List, &json(LISTED), None);
    assert_eq!(app.ui.wall.focused().map(|game| game.title.as_str()), Some("OutRun"), "its tile is chosen");
    // with no name there is nothing to save; Escape, and B, close it
    app.other_answer(OPending::Card, &json(DRAFT), None);
    paint(&mut app, (1120, 940), 1.0);
    card(&mut app).name = "  ".into();
    give(&mut app, NamedKey::Enter);
    assert_eq!(sent(&app, "program_save").len(), 1);
    app.pad_event("b", 0, 0);
    let key = app.ui.wall.pad_keys.pop().unwrap();
    give(&mut app, key);
    assert!(app.ui.overlay.is_none());
}

#[test]
fn with_the_pad_a_file_is_chosen_in_the_windows_own_picker_and_the_card_comes_back() {
    let Some(mut app) = front_end() else { return };
    show(&mut app, OTHER);
    app.ui.wall.focus = 2;
    app.pad_event("a", 0, 0);
    assert!(sent(&app, "native_pick").is_empty(), "the system's dialog does not hear the pad");
    let entries = || ["Games", "game.exe"].map(|name| crate::overlay::Entry { name: name.into(), dir: name == "Games", size: 1 }).into();
    let shown = |app: &mut App| {
        let Some(Overlay::Picker(picker)) = &mut app.ui.overlay else { panic!("no picker") };
        picker.only_roms = false;
        picker.show("/home".into(), "/".into(), entries(), vec!["/home".into(), "/media".into()]);
    };
    shown(&mut app);
    for (button, dx, dy, key) in [("move", 0, 1, NamedKey::ArrowDown), ("move", -1, 0, NamedKey::Backspace), ("rb", 0, 0, NamedKey::Tab),
                                  ("a", 0, 0, NamedKey::Enter), ("b", 0, 0, NamedKey::Escape)] {
        app.pad_event(button, dx, dy);
        assert_eq!(app.ui.wall.pad_keys.pop(), Some(key));
    }
    let next = app.overlay_key(&Key::Named(NamedKey::Tab), None, false, Instant::now());
    assert!(matches!(next, Some(Outcome::Navigate(path)) if path == "/media"), "another place");
    give(&mut app, NamedKey::ArrowDown);
    give(&mut app, NamedKey::ArrowDown);
    give(&mut app, NamedKey::Enter);
    assert_eq!(sent(&app, "program_read")[0].get("path").str(), "/home/game.exe");
    // from the card: it gives its place to the picker, and has it back whether a file was chosen or not
    app.other_answer(OPending::Card, &json(DRAFT), None);
    for chosen in [false, true] {
        app.other_act(OAct::Program);
        assert!(app.ui.wall.other.kept.is_some());
        shown(&mut app);
        if chosen {
            give(&mut app, NamedKey::ArrowDown);
            give(&mut app, NamedKey::ArrowDown);
            give(&mut app, NamedKey::Enter);
        } else {
            give(&mut app, NamedKey::Escape);
        }
        assert!(matches!(app.ui.overlay, Some(Overlay::Program(_))), "{chosen}");
    }
    assert_eq!(sent(&app, "program_read").len(), 2);
    assert_eq!(sent(&app, "program_read")[1].get("draft").num(), 7.0);
    assert_eq!(card(&mut app).doing, Doing::Reading);
}

/// A file dropped while the card is open is its picture, wherever it falls; never a ROM of the queue.
#[test]
fn an_image_dropped_on_the_card_is_its_picture_and_never_joins_the_queue() {
    let Some(mut app) = front_end() else { return };
    let dropped = [r"C:\Users\me\Desktop\box.png".to_string(), r"C:\Users\me\Desktop\other.png".to_string()];
    assert!(!app.other_drop(&dropped), "no card: the queue's, as ever");
    app.other_answer(OPending::Card, &json(DRAFT), None);
    assert!(app.other_drop(&dropped));
    let asked = sent(&app, "program_picture");
    assert_eq!((asked.len(), asked[0].get("draft").num(), asked[0].get("path").str()), (1, 7.0, dropped[0].as_str()));
    assert_eq!(card(&mut app).doing, Doing::Reading);
    assert!(app.other_drop(&dropped) && sent(&app, "program_picture").len() == 1, "one at a time");
    // a file that is no image: the converter's words, on the card, and the picture there was stays
    app.other_answer(OPending::Draft(7.0), &Json::Null, Some("This image cannot be used".into()));
    assert_eq!((card(&mut app).doing, card(&mut app).error.clone()), (Doing::Nothing, "This image cannot be used".to_string()));
    assert!(app.other_drop(&dropped) && card(&mut app).error.is_empty() && sent(&app, "program_picture").len() == 2, "another try");
    // a message over the card: nothing is taken, and nothing goes to the queue
    app.other_go_on();
    app.message("x".into());
    assert!(app.other_drop(&dropped) && sent(&app, "program_picture").len() == 2);
}

/// The card and what it can say, in the eight languages, in the smallest window and at the usual scales: nothing is out of it, no button's word is cut.
#[test]
fn the_card_fits_in_the_smallest_window() {
    let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
    for language in ["en", "fr", "de", "es", "it", "ja", "zh", "ru"] {
        let Ok(mut text) = crate::text::Text::load(&assets, language == "zh") else { return };
        let strings = crate::i18n::Strings::of_repository(language);
        for scale in [1.0, 1.5, 2.0] {
            let window = ((1060.0 * scale) as i32, (530.0 * scale) as i32);
            let mut pixels = vec![0u32; (window.0 * window.1) as usize];
            let mut canvas = Canvas::new(&mut pixels, window.0, window.1);
            let mut icons = crate::icons::Icons::default();
            let mut p = Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal: crate::app::Ui::new().pal, s: Scale(scale) };
            for error in ["", "other_no_file", "other_not_launcher", "other_no_right", "cover_ask_refused_image"] {
                let mut card = Card::new(&json(DRAFT));
                card.error = if error.is_empty() { String::new() } else { strings.t(error) };
                card.paint(&mut p, &strings, window);
                let inside = Rect::new(0, 0, window.0, window.1);
                assert!(inside.contains(card.frame.x, card.frame.y) && card.frame.right() <= window.0 && card.frame.bottom() <= window.1, "{language} {scale}");
                for (place, label) in [(Place::Go, "other_add_go"), (Place::Go, "other_save"), (Place::Cancel, "knowledge_cancel"), (Place::Picture, "other_picture")] {
                    let rect = card.rects.iter().find(|(at, _)| *at == place).unwrap().1;
                    assert!(p.text.width(&strings.t(label), p.ui(9.0)) + 8 <= rect.w && rect.bottom() < card.frame.bottom(), "{language}: {label}");
                }
                let lines = p.text.wrap(&card.error, card.frame.w - 2 * p.px(22.0), p.ui(8.0)).len();
                assert!(lines <= 4, "{language}: {error} takes {lines} lines");
            }
        }
    }
}

/// Every word the category uses is in the window's strings.
#[test]
fn its_words_are_all_there() {
    for language in ["en", "fr", "ru", "zh"] {
        let strings = crate::i18n::Strings::of_repository(language);
        for source in [include_str!("other.rs"), include_str!("other_card.rs"), include_str!("wall_draw.rs")] {
            for word in source.split('"').filter(|word| word.starts_with("other_") && word.chars().all(|c| c.is_ascii_lowercase() || c == '_')) {
                assert!(strings.has(word), "{language}: {word}");
            }
        }
    }
}

use crate::gfx::Rect;
