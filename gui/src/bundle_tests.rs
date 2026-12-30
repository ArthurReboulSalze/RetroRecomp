//! The bundles in the window, played through a real `App` with the converter's answers written here: the menu's entry and why it
//! is greyed, the card, its result, the row, its menu, the deletions, and that a bundle stays out of what is for games. The same
//! scenes drawn into pictures: RETRO_RECOMP_PREVIEW=<folder> cargo test bundle_pictures -- --ignored.

use crate::app::{Action, App};
use crate::bundle_app::{BAct, BPending};
use crate::games_app::{GAct, GPending};
use crate::gfx::{Canvas, Rect};
use crate::json::Json;
use crate::overlay::{Item, Outcome, Overlay};
use crate::paint::{Paint, Scale};
use std::path::{Path, PathBuf};
use winit::keyboard::{Key, NamedKey, SmolStr};

const GAMES: [(&str, &str, &str, &str); 10] = [
    // title, machine, level, status
    ("Bomb Jack", "sg1000", "standard", "no_hints"), ("Congo Bongo", "sg1000", "standard", "covered"), ("Donkey Kong", "coleco", "standard", "covered"),
    ("Flicky", "sg1000", "extended", "covered"), ("Metal Slug", "ng", "standard", "no_hints"), ("Pitfall II", "coleco", "standard", "covered"),
    ("Sega-Galaga", "sg1000", "standard", "covered"), ("Sonic the Hedgehog", "sms", "thorough", "covered"),
    ("Star Force", "sg1000", "standard", "no_hints"), ("Zaxxon", "coleco", "standard", "no_hints"),
];
const BUNDLE: &str = "SG-1000 Bundle";

fn json(text: &str) -> Json {
    Json::parse(text).unwrap()
}

/// The list as the converter gives it, with the bundle of Flicky, Congo Bongo and Sega-Galaga when `made`.
fn answer(made: bool) -> Json {
    let folder = |system: &str| match system { "sg1000" => "SG-1000", "coleco" => "ColecoVision", "ng" => "Neo Geo", _ => "Master System" };
    let mut rows: Vec<String> = GAMES.iter().map(|(title, system, level, status)| format!(
        r#"{{"key":"{title}","title":"{title}","system":"{system}","level":"{level}","status":"{status}","version":"1.15.7","identity":"{title}-dump","target":"Windows","hints":{},
            "favorite":{},"executable":"D:\\Retro-Recomp\\Games\\{}\\{title}.exe"}}"#,
        if *status == "covered" { 12 } else { 0 }, *title == "Flicky", folder(system))).collect();
    if made {
        rows.push(format!(r#"{{"key":"{BUNDLE}","title":"{BUNDLE}","system":"sg1000","level":"","status":"bundle","version":"1.15.7","identity":"","target":"Windows","hints":0,
            "favorite":false,"executable":"D:\\Retro-Recomp\\Games\\SG-1000\\{BUNDLE}.exe","bundle":["Flicky","Congo Bongo","Sega-Galaga"],"size":3900000}}"#));
    }
    json(&format!(r#"{{"games":[{}],"unidentified":[],"rebuilt":0}}"#, rows.join(",")))
}

/// Play's page of a player who has these games.
fn window(language: &str, made: bool, chosen: &[&str]) -> Option<App> {
    let mut app = App::for_tests()?;
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    app.text = Some(crate::text::Text::load(&root.join("assets"), language == "zh").unwrap());
    app.ui.strings = crate::i18n::Strings::of_repository(language);
    (app.ui.language, app.ui.ready, app.ui.games.open, app.ui.games.loaded) = (language.into(), true, true, true);
    for (id, name, bundles) in [("coleco", "ColecoVision", true), ("sms", "Master System", false), ("ng", "Neo Geo", false), ("sg1000", "SG-1000", true)] {
        app.ui.systems.insert(id.into(), crate::model::System { id: id.into(), label: name.into(), name: name.into(), bundles, ..Default::default() });
        app.ui.system_order.push(id.into());
    }
    app.games_answer(GPending::Games, &answer(made), None);
    choose(&mut app, chosen);
    app.sent.clear();
    Some(app)
}

fn choose(app: &mut App, chosen: &[&str]) {
    app.ui.games.selected = chosen.iter().map(|key| key.to_string()).collect();
    app.card_follow();
}

fn asked(app: &App) -> Vec<&str> {
    app.sent.iter().map(|(op, _)| op.as_str()).collect()
}

fn menu(app: &App) -> Vec<(String, bool)> {
    let Some(Overlay::Menu(menu)) = &app.ui.overlay else { panic!("no menu") };
    menu.items.iter().filter_map(|item| match item {
        Item::Command { label, enabled, .. } | Item::Radio { label, enabled, .. } => Some((label.clone(), *enabled)),
        _ => None,
    }).collect()
}

/// The converter's card for these games, the last `out` of them left out.
fn plan(titles: &[&str], out: usize) -> Json {
    let rows: Vec<String> = titles.iter().enumerate().map(|(index, title)| format!(
        r#"{{"key":"{title}","title":"{title}","size":1180000,"cover":null,"refused":"{}"}}"#, if index + out >= titles.len() { "bundle_refused_old" } else { "" })).collect();
    json(&format!(r#"{{"machine":"SG-1000","name":"{BUNDLE}","extra":380000,"icon":null,"games":[{}]}}"#, rows.join(",")))
}

const MADE: &str = r#"{"key":"SG-1000 Bundle","name":"SG-1000 Bundle","machine":"SG-1000","size":3900000,"folder":"D:\\Games\\SG-1000","picture":null,
    "titles":["Flicky","Congo Bongo","Sega-Galaga"],"refused":[{"title":"Bomb Jack","reason":"bundle_refused_old"}]}"#;

fn paint(app: &mut App, size: (i32, i32)) -> Vec<u32> {
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let mut text = app.text.take().unwrap();
    app.layout = crate::view::layout(&app.ui, &mut text, Scale(1.0), size);
    let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
    canvas.corners = app.ui.drawn_corners();
    let pal = app.ui.pal;
    let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut app.icons, pal, s: Scale(1.0) };
    crate::view::paint(&mut app.ui, &app.layout, &mut paint);
    app.text = Some(text);
    pixels
}

fn card(app: &mut App) -> &mut crate::bundle::Card {
    match &mut app.ui.overlay {
        Some(Overlay::Bundle(card)) => card,
        _ => panic!("no card"),
    }
}

/// What the overlay's key asks, done as `App::act` does it.
fn key(app: &mut App, key: Key, typed: Option<&str>) {
    let outcome = card(app).key(&key, typed, false, false);
    follow(app, outcome);
}

fn follow(app: &mut App, outcome: Outcome) {
    match outcome {
        Outcome::Stay(Action::Bundle(act)) => app.bundle_act(act),
        Outcome::Nothing | Outcome::Redraw => {}
        _ => panic!("not of this card"),
    }
}

#[test]
fn the_menu_offers_a_bundle_or_says_why_not() {
    let words = |text: &str| format!("Make a bundle… ({text})");
    for (chosen, label) in [(&["Congo Bongo", "Flicky", "Sega-Galaga"][..], "Make a bundle…".to_string()), (&["Donkey Kong", "Pitfall II"], "Make a bundle…".into()),
                            (&["Flicky"], words("choose two games or more")), (&["Flicky", "Donkey Kong"], words("one machine per bundle")),
                            (&["Metal Slug"], words("not on this machine yet")), (&["Flicky", BUNDLE], words("choose two games or more"))] {
        let Some(mut app) = window("en", true, chosen) else { return };
        app.open_games_menu((300, 330), None);
        let entries = menu(&app);
        let (_, enabled) = entries.iter().find(|(entry, _)| *entry == label).unwrap_or_else(|| panic!("{label}: {entries:?}"));
        assert_eq!(*enabled, label == "Make a bundle…", "{chosen:?}");
        // Play is for one row alone, a bundle beside a game included
        assert_eq!(entries[0].1, chosen.len() == 1, "{chosen:?}");
    }
}

#[test]
fn a_bundle_has_its_own_menu() {
    let Some(mut app) = window("en", true, &[BUNDLE]) else { return };
    app.open_games_menu((300, 330), None);
    let all = ["Play", "Rename…", "Open folder", "Delete bundle…"].map(|label| (label.to_string(), true));
    assert_eq!(menu(&app), all);
    // its drive is away: neither played nor renamed
    app.ui.games.list.iter_mut().find(|game| game.is_bundle()).unwrap().status = "missing".into();
    app.open_games_menu((300, 330), None);
    assert_eq!(menu(&app).iter().map(|(_, enabled)| *enabled).collect::<Vec<_>>(), [false, false, true, true]);
}

#[test]
fn the_card_orders_names_and_makes() {
    let Some(mut app) = window("en", false, &["Congo Bongo", "Flicky", "Sega-Galaga", "Bomb Jack"]) else { return };
    app.bundle_act(BAct::Make);
    assert_eq!(asked(&app), ["bundle_plan"]);
    app.bundle_answer(BPending::Plan, &plan(&["Congo Bongo", "Flicky", "Sega-Galaga", "Bomb Jack"], 1), None);
    paint(&mut app, (1120, 940));
    assert_eq!(card(&mut app).kept(), ["Congo Bongo", "Flicky", "Sega-Galaga"]);
    // Flicky's arrow up: found where it is drawn, by the pointer
    let up = (400..900).flat_map(|x| (200..900).step_by(4).map(move |y| (x, y))).find_map(|(x, y)| {
        match card(&mut app).click(x, y) {
            Outcome::Stay(Action::Bundle(BAct::Moved)) => Some((x, y)),
            _ => None,
        }
    });
    assert!(up.is_some());
    assert_ne!(card(&mut app).kept(), ["Congo Bongo", "Flicky", "Sega-Galaga"]);
    app.bundle_act(BAct::Moved);
    assert_eq!(asked(&app).last(), Some(&"bundle_icon"));
    // an answer about an order that is no longer the card's changes nothing; nor one about another name
    app.bundle_answer(BPending::Name("other".into()), &json(r#"{"state":"bundle_name_bad"}"#), None);
    assert_eq!(card(&mut app).state, "");
    key(&mut app, Key::Character(SmolStr::new("!")), Some("!"));
    assert_eq!(asked(&app).last(), Some(&"bundle_name"));
    let name = card(&mut app).name.clone();
    app.bundle_answer(BPending::Name(name.clone()), &json(r#"{"state":"bundle_name_bad"}"#), None);
    let before = app.sent.len();
    key(&mut app, Key::Named(NamedKey::Enter), None);
    assert_eq!(app.sent.len(), before, "a name that cannot be: nothing is made");
    app.bundle_answer(BPending::Name(name), &json(r#"{"state":"bundle_replaces"}"#), None);
    key(&mut app, Key::Named(NamedKey::Enter), None);
    let (op, fields) = app.sent.last().unwrap().clone();
    assert_eq!((op.as_str(), fields.get("replace").bool(), fields.get("keys").arr().len()), ("bundle_make", true, 4));
    // while it is made, nothing closes it and nothing is asked twice
    let before = app.sent.len();
    for pressed in [NamedKey::Escape, NamedKey::Enter] {
        key(&mut app, Key::Named(pressed), None);
    }
    assert!(matches!(card(&mut app).click(2, 2), Outcome::Nothing));
    assert_eq!(app.sent.len(), before);
    app.bundle_answer(BPending::Make, &Json::Null, Some("The bundle is open: close it first.".into()));
    assert!(!card(&mut app).busy && card(&mut app).made.is_none());
    key(&mut app, Key::Named(NamedKey::Enter), None);
    app.bundle_answer(BPending::Make, &json(MADE), None);
    paint(&mut app, (1120, 940));
    // the list then holds it: it is the one chosen
    app.games_answer(GPending::Games, &answer(true), None);
    assert_eq!(app.ui.games.chosen_keys(), [BUNDLE]);
    key(&mut app, Key::Named(NamedKey::Enter), None);
    assert!(app.ui.overlay.is_none());
    assert_eq!(app.sent.last().map(|(op, fields)| (op.as_str(), fields.get("key").str().to_string())), Some(("play", BUNDLE.to_string())));
}

#[test]
fn a_bundle_made_meanwhile_is_said_before_it_is_replaced() {
    let Some(mut app) = window("en", false, &["Congo Bongo", "Flicky"]) else { return };
    app.bundle_answer(BPending::Plan, &plan(&["Congo Bongo", "Flicky"], 0), None);
    key(&mut app, Key::Named(NamedKey::Enter), None);
    assert!(!app.sent.last().unwrap().1.get("replace").bool());
    app.bundle_answer(BPending::Make, &json(r#"{"exists":true}"#), None);
    let card = card(&mut app);
    assert_eq!((card.state.as_str(), card.busy, card.made.is_none()), ("bundle_replaces", false, true));
}

#[test]
fn fewer_than_two_games_left_make_nothing() {
    let Some(mut app) = window("en", false, &["Congo Bongo", "Flicky"]) else { return };
    app.bundle_answer(BPending::Plan, &plan(&["Congo Bongo", "Flicky"], 1), None);
    paint(&mut app, (1060, 530));
    let before = app.sent.len();
    key(&mut app, Key::Named(NamedKey::Enter), None);
    assert_eq!(app.sent.len(), before);
    key(&mut app, Key::Named(NamedKey::Escape), None);
    assert!(app.ui.overlay.is_none());
}

#[test]
fn a_rename_waits_for_the_converter_and_says_its_refusal() {
    let Some(mut app) = window("en", true, &[BUNDLE]) else { return };
    app.bundle_act(BAct::Rename(BUNDLE.into()));
    app.bundle_act(BAct::RenameGo(BUNDLE.into()));
    assert_eq!(asked(&app), ["bundle_rename"]);
    app.bundle_answer(BPending::Rename, &Json::Null, Some("A file already has that name.".into()));
    let Some(Overlay::Prompt(prompt)) = &app.ui.overlay else { panic!("the card stays") };
    assert_eq!((prompt.message.as_str(), prompt.busy), ("A file already has that name.", false));
    app.bundle_act(BAct::RenameGo(BUNDLE.into()));
    app.bundle_answer(BPending::Rename, &json(r#"{"key":"new"}"#), None);
    assert!(app.ui.overlay.is_none());
    assert_eq!(app.ui.games.choose.as_deref(), Some("new"));
}

#[test]
fn deleting_a_bundle_and_deleting_a_game_are_two_things() {
    let Some(mut app) = window("en", true, &[BUNDLE]) else { return };
    app.games_act(GAct::Delete);
    assert_eq!(asked(&app), ["bundle_delete_plan"], "the Delete key on a bundle");
    app.bundle_answer(BPending::DeletePlan, &json(DELETE), None);
    let Some(Overlay::Sheet(sheet)) = &app.ui.overlay else { panic!("no card") };
    assert_eq!((sheet.rows.len(), sheet.check.is_none(), sheet.buttons[1].primary), (3, true, true), "Cancel is the safe answer");
    app.sheet_answer(Action::Bundle(BAct::DeleteGo), Default::default());
    assert_eq!(asked(&app).last(), Some(&"bundle_delete"));
    // games and a bundle chosen together: only the games
    app.sent.clear();
    choose(&mut app, &["Flicky", BUNDLE]);
    app.sent.clear();
    app.games_act(GAct::Delete);
    let (op, fields) = app.sent.last().unwrap();
    assert_eq!((op.as_str(), fields.get("keys").arr().len(), fields.get("keys").arr()[0].str()), ("delete_plan", 1, "Flicky"));
}

#[test]
fn a_bundle_is_no_game_in_the_counts_the_filters_the_front_end_and_the_room() {
    let Some(mut app) = window("en", true, &[BUNDLE]) else { return };
    let ui = &app.ui;
    assert_eq!(ui.games.count_text(&ui.strings), "10 games");
    assert!(ui.games.summary(&ui.strings).starts_with("10 "), "{}", ui.games.summary(&ui.strings));
    assert!(crate::mp_pane::selected(ui).is_none());
    app.wall_rebuild(false);
    let shelf: usize = app.ui.wall.shelves.iter().filter(|shelf| shelf.id == "sg1000").map(|shelf| shelf.games.len()).sum();
    assert_eq!(shelf, 5, "its machine's games only");
    let shown = |app: &mut App, state: usize, favorites: bool, search: &str| {
        (app.ui.games.state, app.ui.games.favorites, app.ui.games.search) = (state, favorites, search.into());
        app.refilter_games();
        app.ui.games.shown.iter().any(|&at| app.ui.games.list[at].is_bundle())
    };
    assert!(shown(&mut app, 0, false, "") && shown(&mut app, 0, false, "galaga"), "found by its games' names too");
    assert!(!shown(&mut app, 0, true, "") && !shown(&mut app, 1, false, "") && !shown(&mut app, 2, false, "") && !shown(&mut app, 0, false, "zaxxon"));
    choose(&mut app, &[BUNDLE, "Flicky"]);
    app.sent.clear();
    app.refilter_games();
    (app.ui.games.state, app.ui.games.search) = (0, String::new());
    app.refilter_games();
    choose(&mut app, &[BUNDLE, "Flicky"]);
    app.sent.clear();
    for act in [GAct::Reconvert, GAct::Covers, GAct::Favorite] {
        app.games_act(act);
    }
    assert!(!app.sent.iter().any(|(_, fields)| fields.get("keys").arr().iter().any(|key| key.str() == BUNDLE)), "{:?}", app.sent);
}

#[test]
fn every_language_and_size_holds_the_cards() {
    for language in ["en", "fr", "it", "es", "de", "ja", "ru", "zh"] {
        for size in [(1060, 530), (1120, 940), (554, 1230)] {
            let Some(mut app) = window(language, true, &[BUNDLE]) else { return };
            for left in [0, 1, 11] {
                let titles: Vec<String> = (0..12).map(|index| format!("Game number {index} with a title long enough to be cut in the card")).collect();
                let titles: Vec<&str> = titles.iter().map(String::as_str).collect();
                app.bundle_answer(BPending::Plan, &plan(&titles, left), None);
                card(&mut app).state = "bundle_name_taken".into();
                paint(&mut app, size);
                let frame = card(&mut app).frame();
                let outside = frame != frame.intersect(Rect::new(0, 0, size.0, size.1));
                assert!(!outside, "{language} {size:?} {left}: {frame:?}");
                card(&mut app).wheel(-20);
                paint(&mut app, size);
                app.ui.overlay = None;
            }
        }
    }
}

const DELETE: &str = r#"{"plans":[{"title":"SG-1000 Bundle","files":["D:\\Retro-Recomp\\Games\\SG-1000\\SG-1000 Bundle.exe",
    "D:\\Retro-Recomp\\Games\\SG-1000\\datas\\bundles\\SG-1000_Bundle-ceab4877"]}],"trash":true,"refused":[]}"#;

/// The scenes of the approved preview, from the converter's own answers when RETRO_RECOMP_PREVIEW_BUNDLE names a folder with them
/// (plan.json, made.json, card.txt: a picture's path), else without covers.
#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn bundle_pictures() {
    use std::io::Write;
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let given = |name: &str| std::env::var_os("RETRO_RECOMP_PREVIEW_BUNDLE").and_then(|folder| std::fs::read_to_string(PathBuf::from(folder).join(name)).ok());
    let trio = &["Congo Bongo", "Flicky", "Sega-Galaga"][..];
    let four = &["Bomb Jack", "Congo Bongo", "Flicky", "Sega-Galaga"][..];
    let many = ["Flicky", "Congo Bongo", "Sega-Galaga", "Bomb Jack", "Champion Baseball", "Girl's Garden", "Gulkave", "H.E.R.O.", "Lode Runner", "Star Force", "Star Jacker", "Zaxxon"];
    let sizes: &[(&str, (i32, i32))] = &[("", (1120, 940)), ("-least", (1060, 530)), ("-upright", (554, 1230))];
    for &(suffix, size) in sizes {
        for (scene, made, chosen) in [("menu", false, trio), ("menu-machines", false, &["Flicky", "Donkey Kong"]), ("menu-one", false, &["Flicky"]), ("menu-never", false, &["Metal Slug"]),
                                      ("make", false, four), ("make-replace", true, &["Flicky", "Congo Bongo"]), ("make-many", false, four), ("result", true, &[BUNDLE]), ("row", true, &[BUNDLE]),
                                      ("row-menu", true, &[BUNDLE]), ("rename", true, &[BUNDLE]), ("delete", true, &[BUNDLE]), ("delete-game", true, &["Flicky"])] {
            let Some(mut app) = window(&language, made, chosen) else { return };
            app.ui.version = "1.15.7".into();
            let at = if size.0 < 700 { (60, 300) } else { (300, 330) };
            if let (true, Some(path)) = (chosen == [BUNDLE], given("card.txt")) {
                app.games_event("card", &crate::json::obj([("key", BUNDLE.into()), ("cover", path.trim().into()), ("metadata", Json::Null)]));
            }
            app.ui.games.card.message.clear();
            let real = given("plan.json").map(|text| json(&text));
            match scene {
                "menu" | "menu-machines" | "menu-one" | "menu-never" | "row-menu" => {
                    app.open_games_menu(at, None);
                    paint(&mut app, size);
                }
                "make" => app.bundle_answer(BPending::Plan, &real.unwrap_or_else(|| plan(&["Flicky", "Congo Bongo", "Sega-Galaga", "Bomb Jack"], 1)), None),
                "make-replace" => {
                    app.bundle_answer(BPending::Plan, &plan(&["Flicky", "Congo Bongo"], 0), None);
                    card(&mut app).state = "bundle_replaces".into();
                }
                "make-many" => app.bundle_answer(BPending::Plan, &plan(&many, 0), None),
                "result" => {
                    app.bundle_answer(BPending::Plan, &plan(trio, 0), None);
                    app.bundle_answer(BPending::Make, &given("made.json").map_or_else(|| json(MADE), |text| json(&text)), None);
                }
                "rename" => app.bundle_act(BAct::Rename(BUNDLE.into())),
                "delete" => app.bundle_answer(BPending::DeletePlan, &json(DELETE), None),
                "delete-game" => app.games_answer(GPending::DeletePlan, &json(r#"{"plans":[{"title":"Flicky","files":["D:\\Retro-Recomp\\Games\\SG-1000\\Flicky.exe",
                    "D:\\Retro-Recomp\\Games\\SG-1000\\datas\\reports\\Flicky"]}],"trash":true,"saves":2,"kept":false,"refused":[],"bundles":["SG-1000 Bundle"]}"#), None),
                _ => {}
            }
            let pixels = paint(&mut app, size);
            let mut file = std::fs::File::create(folder.join(format!("{scene}{suffix}-{language}.ppm"))).unwrap();
            write!(file, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
            let bytes: Vec<u8> = pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect();
            file.write_all(&bytes).unwrap();
        }
    }
}
