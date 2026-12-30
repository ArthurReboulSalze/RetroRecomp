//! « My phone » in the window, played through a real `App` with the converter's answers written here: the band's two buttons, the card and
//! its crosses, both right-click menus, the « For » list, the signs of the rows. The same scenes drawn into pictures:
//! RETRO_RECOMP_PREVIEW=<folder> cargo test phone_pictures -- --ignored.

use crate::app::{Action, App};
use crate::games_app::GPending;
use crate::gfx::Canvas;
use crate::json::Json;
use crate::overlay::{Item, Outcome, Overlay};
use crate::paint::{Paint, Scale};
use crate::phone::{row_way, Stage};
use crate::phone_app::{card, PAct, PPending};
use crate::view::{Btn, Target};
use std::path::Path;
use winit::keyboard::{Key, NamedKey};

const SIZE: (i32, i32) = (1120, 940);
const MACHINES: [(&str, &str); 6] = [("sms", "Master System"), ("gg", "Game Gear"), ("gb", "Game Boy"), ("nes", "NES"), ("cpc", "Amstrad CPC"), ("amiga", "Amiga")];
/// title, machine, its Android version, its row of the queue
const GAMES: [(&str, &str, &str, &str); 9] = [
    ("Alex Kidd in Miracle World", "sms", "ready", "created"), ("Bomb Jack", "cpc", "", "converting"), ("Castle of Illusion", "sms", "", "waiting"),
    ("Kirby's Dream Land", "gb", "ready", "waiting"), ("Lotus Turbo Challenge 2", "amiga", "", "created"), ("Sonic the Hedgehog", "sms", "ready", "waiting"),
    ("Super Mario Bros. 3", "nes", "older", "waiting"), ("Wonder Boy", "gg", "", "waiting"), ("Zool 2", "amiga", "", "waiting"),
];
const ON: &str = r#"{"available":true,"serving":true,"known":[{"id":"a","name":"Galaxy A70","connected":false}],"ready":3,"size":13600000,"notice":"","games":[]}"#;
const HERE: &str = r#"{"serving":true,"known":[{"id":"b","name":"Old phone","connected":false},{"id":"a","name":"Galaxy A70","connected":true}],"ready":3,"size":13600000,"notice":"",
    "games":[{"key":"cpc:4","title":"Bomb Jack","system":"cpc","state":"making","share":0,"why":""},{"key":"gb:1","title":"Kirby's Dream Land","system":"gb","state":"there","share":1,"why":""},
             {"key":"sms:2","title":"Sonic the Hedgehog","system":"sms","state":"sending","share":0.629,"why":""},{"key":"gg:5","title":"Wonder Boy","system":"gg","state":"failed","share":0,"why":"its original file was not found"}]}"#;
const COPIES: &str = r#"{"count":3,"size":13600000,"alone":0,"copies":[{"key":"gb:1","title":"Kirby's Dream Land","system":"gb","size":4100000,"older":false,"alone":false},
    {"key":"sms:2","title":"Sonic the Hedgehog","system":"sms","size":4600000,"older":false,"alone":false},{"key":"nes:3","title":"Super Mario Bros. 3","system":"nes","size":4900000,"older":true,"alone":false}]}"#;

fn json(text: &str) -> Json {
    Json::parse(text).unwrap()
}

/// A window whose converter makes games for Android (`offered`), with these games compiled and in the queue.
fn window(language: &str, offered: bool) -> Option<App> {
    let mut app = App::for_tests()?;
    app.ui.failure = None;
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    app.text = Some(crate::text::Text::load(&root.join("assets"), false).unwrap());
    app.ui.strings = crate::i18n::Strings::of_repository(language);
    (app.ui.language, app.ui.ready, app.ui.games.loaded, app.ui.extras.tools_ready) = (language.into(), true, true, true);
    for (id, name) in MACHINES {
        app.ui.systems.insert(id.into(), crate::model::System { id: id.into(), label: name.into(), name: name.into(), session: true, ..Default::default() });
        app.ui.system_order.push(id.into());
    }
    app.ui.phone.offered = offered;
    app.ui.phone.systems = ["sms", "gg", "gb", "nes", "cpc"].map(String::from).to_vec();
    let games: Vec<String> = GAMES.iter().map(|(title, system, android, _)| format!(
        r#"{{"key":"{title}","title":"{title}","system":"{system}","level":"standard","status":"no_hints","version":"1.20.0","identity":"{title}","android":"{android}","executable":"D:\\Games\\{title}.exe"}}"#)).collect();
    app.games_answer(GPending::Games, &json(&format!(r#"{{"games":[{}],"unidentified":[],"rebuilt":0}}"#, games.join(","))), None);
    app.ui.queue.rows = GAMES.iter().map(|(title, system, android, status)| crate::model::Row::from_json(&json(&format!(
        r#"{{"key":"{title}","path":"D:/ROMS/{title}.zip","title":"{title}","system":"{system}","size":262144,"video_hint":"ntsc","status":"{status}"{}}}"#,
        if *android == "ready" { r#","android_state":"ready""# } else { "" })))).collect();
    app.sent.clear();
    Some(app)
}

fn say(app: &mut App, state: &str) {
    app.on_event("phone", &json(state));
}

/// The card open, on what the converter says.
fn open(app: &mut App, state: &str) {
    app.phone_answer(PPending::Open, &json(state), None);
    app.phone_answer(PPending::Copies, &json(COPIES), None);
    paint(app, SIZE, 1.0);
}

fn sent<'a>(app: &'a App, op: &str) -> Vec<&'a Json> {
    app.sent.iter().filter(|(name, _)| name == op).map(|(_, fields)| fields).collect()
}

fn menu(app: &App) -> Vec<(String, bool)> {
    let Some(Overlay::Menu(menu)) = &app.ui.overlay else { panic!("no menu") };
    menu.items.iter().filter_map(|item| match item {
        Item::Command { label, enabled, .. } if label.contains("Android") => Some((label.clone(), *enabled)),
        _ => None,
    }).collect()
}

/// What choosing a line of the menu does.
fn choose(app: &mut App, words: &str) {
    let Some(Overlay::Menu(menu)) = app.ui.overlay.take() else { panic!("no menu") };
    let act = menu.items.into_iter().find_map(|item| match item {
        Item::Command { label, enabled: true, action: Action::Phone(act) } if label.starts_with(words) => Some(act),
        _ => None,
    }).expect("the line");
    app.phone_act(act);
}

fn games_menu(app: &mut App, chosen: &[&str]) -> Vec<(String, bool)> {
    app.ui.games.selected = chosen.iter().map(|key| key.to_string()).collect();
    app.open_games_menu((300, 200), None);
    menu(app)
}

fn queue_menu(app: &mut App, chosen: &[&str]) -> Vec<(String, bool)> {
    app.ui.queue.selected = chosen.iter().map(|key| key.to_string()).collect();
    app.open_row_menu((300, 200), &Json::Null);
    menu(app)
}

fn paint(app: &mut App, size: (i32, i32), scale: f32) -> Vec<u32> {
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let mut text = app.text.take().unwrap();
    app.layout = crate::view::layout(&app.ui, &mut text, Scale(scale), size);
    let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
    app.ui.dress(&mut canvas);
    let pal = app.ui.pal;
    let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut app.icons, pal, s: Scale(scale) };
    crate::view::paint(&mut app.ui, &app.layout, &mut paint);
    app.text = Some(text);
    pixels
}

/// Every place of the card that answers a click, by what it asks: found as the pointer finds it.
fn asks(app: &mut App) -> Vec<(PAct, (i32, i32))> {
    let mut found: Vec<(PAct, (i32, i32))> = Vec::new();
    for y in (0..SIZE.1).step_by(5) {
        for x in (330..790).step_by(5) {
            if let Outcome::Stay(Action::Phone(act)) = card(app).click(x, y) {
                if !found.iter().any(|(known, _)| *known == act) {
                    found.push((act, (x, y)));
                }
            }
        }
    }
    found
}

#[test]
fn nothing_of_it_shows_where_no_game_can_be_made_for_android() {
    let Some(mut app) = window("en", false) else { return };
    let before = paint(&mut app, SIZE, 1.0);
    let l = &app.layout;
    assert!(l.band.phone.is_none() && l.format_field.is_empty());
    assert!(app.ui.queue.rows.iter().all(|row| row_way(&app.ui, row).is_none()), "no sign in the queue");
    assert_eq!((games_menu(&mut app, &["Castle of Illusion"]), queue_menu(&mut app, &["Castle of Illusion"])), (vec![], vec![]));
    app.ui.overlay = None;
    app.phone_start();
    assert!(app.sent.iter().all(|(op, _)| !op.starts_with("phone")), "the converter is asked nothing");
    app.ui.queue.selected.clear();
    app.ui.phone.both = true;           // a choice kept from an installation that had the kit
    assert!(paint(&mut app, SIZE, 1.0) == before, "the window is the one of before");
}

#[test]
fn the_phone_opens_its_card_and_the_switch_switches() {
    let Some(mut app) = window("en", true) else { return };
    paint(&mut app, SIZE, 1.0);
    let (drawn, switch) = app.layout.band.phone.unwrap();
    let hit = |app: &App, (x, y): (i32, i32)| crate::view::hit(&app.ui, &app.layout, x, y);
    assert_eq!((hit(&app, drawn.centre()), hit(&app, switch.centre())), (Some(Target::Button(Btn::Phone)), Some(Target::Button(Btn::PhoneServe))));
    // no phone known yet: both lead to its number, and nothing is turned on before
    app.phone_act(PAct::Switch);
    assert!(sent(&app, "phone_serve").is_empty() && sent(&app, "phone").len() == 1 && !app.ui.phone.serving);
    app.phone_answer(PPending::Open, &json(r#"{"serving":false,"known":[],"ready":0,"size":0,"notice":"","games":[]}"#), None);
    let Some(Overlay::Prompt(prompt)) = &mut app.ui.overlay else { panic!("the number") };
    prompt.fields[0].text = "123456017".into();
    app.phone_act(PAct::Go);
    assert_eq!(sent(&app, "phone_pair")[0].get("code").str(), "123456017");
    app.phone_answer(PPending::Pair, &json(r#"{"said":"phone_not_found"}"#), None);
    let Some(Overlay::Prompt(prompt)) = &app.ui.overlay else { panic!("still there") };
    assert!(prompt.fields[1].shown && !prompt.busy && prompt.message.contains("address"));
    app.phone_act(PAct::Go);
    app.phone_answer(PPending::Pair, &json(r#"{"paired":"Galaxy A70"}"#), None);
    let Some(Overlay::Prompt(prompt)) = &app.ui.overlay else { panic!("its good news") };
    assert!(prompt.fields.is_empty() && prompt.intro.starts_with("Galaxy A70 is connected"));
    app.phone_act(PAct::Close);
    // known: the switch asks the converter, and shows it at once
    say(&mut app, ON);
    assert!(app.ui.phone.serving);
    app.phone_act(PAct::Switch);
    assert!(!app.ui.phone.serving && !sent(&app, "phone_serve")[0].get("on").bool());
    assert!(app.ui.overlay.is_none(), "without a card");
    app.phone_act(PAct::Open);
    app.phone_answer(PPending::Open, &json(ON), None);
    assert!(matches!(app.ui.overlay, Some(Overlay::Phone(_))) && sent(&app, "phone_copies").len() == 1);
}

#[test]
fn the_card_lists_what_is_ready_and_a_cross_removes_it() {
    let Some(mut app) = window("en", true) else { return };
    open(&mut app, ON);
    let found = asks(&mut app);
    let has = |act: &PAct| found.iter().any(|(known, _)| known == act);
    for key in ["gb:1", "sms:2", "nes:3"] {
        assert!(has(&PAct::RemoveCopy(key.into())), "{key}");
    }
    assert!(has(&PAct::Switch) && has(&PAct::Forget("a".into())) && has(&PAct::Another) && has(&PAct::Close) && found.len() == 7, "{found:?}");
    // the cross says what it does before it is pressed
    let (x, y) = found.iter().find(|(act, _)| *act == PAct::RemoveCopy("sms:2".into())).unwrap().1;
    card(&mut app).hover(x, y);
    assert_eq!(card(&mut app).tip(), Some("Remove this Android version from the PC"));
    app.phone_act(PAct::RemoveCopy("sms:2".into()));
    assert_eq!(sent(&app, "phone_copies_remove")[0].get("copies").at(0).str(), "sms:2");
    // the list is asked again when what is kept changed, and only then
    app.sent.clear();
    say(&mut app, ON);
    assert!(sent(&app, "phone_copies").is_empty());
    say(&mut app, &ON.replace("\"ready\":3", "\"ready\":2"));
    assert_eq!(sent(&app, "phone_copies").len(), 1);
    // the last one forgotten here: the number is offered again. (`id` is the request's own number: the phone's goes by `phone`.)
    app.phone_act(PAct::Forget("a".into()));
    assert!(sent(&app, "phone_forget")[0].get("phone").str() == "a" && sent(&app, "phone_forget")[0].get("id").is_null());
    // Escape closes; a click beside it too
    assert!(matches!(card(&mut app).key(&Key::Named(NamedKey::Escape)), Outcome::Close));
    assert!(matches!(card(&mut app).click(5, 5), Outcome::Close));
    // the last phone forgotten elsewhere: nothing left to show
    say(&mut app, r#"{"serving":false,"known":[],"ready":3,"size":1,"notice":"","games":[]}"#);
    assert!(app.ui.overlay.is_none());
}

#[test]
fn a_game_that_is_made_or_sent_has_no_cross() {
    let Some(mut app) = window("en", true) else { return };
    open(&mut app, HERE);
    assert_eq!(app.ui.phone.first().unwrap().name, "Galaxy A70", "the one that is here, before the last one used");
    let found: Vec<PAct> = asks(&mut app).into_iter().map(|(act, _)| act).collect();
    assert!(found.contains(&PAct::Drop("gg:5".into())), "one that failed leaves by its cross");
    assert!(found.contains(&PAct::RemoveCopy("gb:1".into())), "one the phone has is still on this PC");
    assert!(!found.iter().any(|act| matches!(act, PAct::Drop(key) | PAct::RemoveCopy(key) if key == "cpc:4" || key == "sms:2")), "Stop is the line's, or the phone's: {found:?}");
}

#[test]
fn a_long_list_scrolls_and_the_card_stays_in_every_window() {
    for language in ["en", "fr"] {
        let Some(mut app) = window(language, true) else { return };
        open(&mut app, HERE);
        app.ui.phone.copies = (0..42).map(|index| crate::phone::Copy { key: format!("sms:{index}"), title: format!("A game whose name is long, number {index}"), system: "sms".into(), size: 4.2e6, older: index % 9 == 0 }).collect();
        for size in [(1060, 530), (1120, 940), (520, 900), (554, 1230)] {
            paint(&mut app, size, 1.0);
            let bar = card(&mut app).bar().expect("a bar");
            assert!(bar.total == 45 && bar.shown >= 2 && bar.track.bottom() < size.1 - 40, "{language} {size:?}: {} {:?}", bar.total, bar.track);
        }
        card(&mut app).wheel(-100);
        paint(&mut app, SIZE, 1.0);
        assert_eq!(card(&mut app).first, 45 - 7);
        app.ui.phone.copies.clear();
        paint(&mut app, SIZE, 1.0);
        assert_eq!(card(&mut app).first, 0, "a list that shrank");
    }
}

#[test]
fn compiled_games_offers_it_says_why_not_and_removes() {
    let Some(mut app) = window("en", true) else { return };
    let line = |words: &str, enabled: bool| (words.to_string(), enabled);
    assert_eq!(games_menu(&mut app, &["Castle of Illusion"]), [line("Convert for Android", true)]);
    assert_eq!(games_menu(&mut app, &["Zool 2"]), [line("Convert for Android (not on this machine yet)", false)]);
    assert_eq!(games_menu(&mut app, &["Sonic the Hedgehog"]), [line("Convert for Android (already made)", false), line("Remove the Android version", true)]);
    assert_eq!(games_menu(&mut app, &["Super Mario Bros. 3"]), [line("Convert for Android", true), line("Remove the Android version", true)]);
    assert_eq!(games_menu(&mut app, &["Castle of Illusion", "Sonic the Hedgehog", "Zool 2"]), [line("Convert for Android (2 of 3)", true), line("Remove the Android versions (1)", true)]);
    choose(&mut app, "Convert");
    assert_eq!(sent(&app, "phone_convert")[0].get("keys").arr().iter().map(Json::str).collect::<Vec<_>>(), ["Castle of Illusion"], "what is up to date is left alone");
    // a game made for another system is made again there
    app.ui.target = "windows-x86_64".into();
    for game in &mut app.ui.games.list {
        game.target = "linux-x86_64".into();
    }
    assert!(!games_menu(&mut app, &["Castle of Illusion"])[0].1);
    games_menu(&mut app, &["Sonic the Hedgehog", "Super Mario Bros. 3"]);
    choose(&mut app, "Remove");
    assert_eq!(sent(&app, "phone_copies_remove")[0].get("keys").arr().len(), 2);
    // the rows follow the converter's word
    app.on_event("games_android", &json(r#"{"rows":{"Sonic the Hedgehog":"","Castle of Illusion":"ready"}}"#));
    assert_eq!(games_menu(&mut app, &["Sonic the Hedgehog", "Castle of Illusion"])[1].0, "Remove the Android versions (1)");
}

#[test]
fn the_number_is_asked_once_by_itself_when_a_game_waits_for_a_first_phone() {
    let Some(mut app) = window("en", true) else { return };
    app.phone_answer(PPending::Convert("Sonic the Hedgehog".into()), &json(r#"{"asked":1,"ready":0,"skipped":0}"#), None);
    let Some(Overlay::Prompt(prompt)) = &app.ui.overlay else { panic!("the number") };
    assert_eq!(prompt.lead, "Sonic the Hedgehog is being converted for your phone.");
    app.phone_act(PAct::Close);
    app.phone_answer(PPending::Convert("Wonder Boy".into()), &json(r#"{"asked":1,"ready":0,"skipped":0}"#), None);
    assert!(app.ui.overlay.is_none(), "not at every game");
    // nor with a phone known, nor when nothing was to be made
    for (known, asked) in [(true, 1), (false, 0)] {
        let Some(mut app) = window("en", true) else { return };
        if known {
            say(&mut app, ON);
        }
        app.phone_answer(PPending::Convert("Wonder Boy".into()), &json(&format!(r#"{{"asked":{asked},"ready":0,"skipped":0}}"#)), None);
        assert!(app.ui.overlay.is_none());
    }
}

#[test]
fn a_row_of_the_queue_makes_both_games_when_asked_or_when_the_list_says_so() {
    let Some(mut app) = window("en", true) else { return };
    for row in &mut app.ui.queue.rows {
        row.status = "waiting".into();
    }
    let line = |words: &str, enabled: bool| (words.to_string(), enabled);
    assert_eq!(queue_menu(&mut app, &["Zool 2"]), [line("Convert for Android (not on this machine yet)", false)]);
    assert_eq!(queue_menu(&mut app, &["Zool 2", "Wonder Boy"]), [line("Convert for Android (1 of 2)", true)]);
    choose(&mut app, "Convert");
    // the player's copies are looked for first, as for any conversion; then it is sent with what was asked
    let go = |app: &mut App| {
        app.copies_found(&json(r#"{"id":1,"copies":[]}"#), None);
        app.sent.pop().filter(|(op, _)| op == "convert").expect("a conversion").1
    };
    // the choice is told first, and kept with its row; the conversion says nothing more of it
    let fields = go(&mut app);
    assert!(!fields.get("android").bool() && fields.get("keys").arr().len() == 1);
    let marked = |app: &App| sent(app, "row_android").iter().map(|asked| (asked.get("on").bool(), asked.get("keys").arr()[0].str().to_string())).collect::<Vec<_>>();
    assert_eq!(marked(&app), [(true, "Wonder Boy".to_string())]);
    assert!(row_way(&app.ui, app.ui.queue.get("Wonder Boy").unwrap()).is_some(), "shown at once");
    app.ui.converting = false;
    app.convert(vec!["Castle of Illusion".into()], true);
    assert!(!go(&mut app).get("android").bool() && marked(&app).len() == 1, "PC alone, by the list");
    app.ui.converting = false;
    app.phone_act(PAct::Format(1));
    let kept = sent(&app, "preferences").last().unwrap().get("values").get("convert_android").bool();
    assert!(kept && app.ui.phone.both, "the choice is kept");
    app.convert(vec!["Wonder Boy".into()], true);
    assert!(go(&mut app).get("android").bool());
    // and joining a line that runs
    app.convert(vec!["Castle of Illusion".into()], true);
    assert!(app.sent.pop().unwrap().1.get("android").bool());
}

/// The build tools are installed first, once for every press made meanwhile: « Convert for Android » is not lost on the way, and the number
/// is asked once the conversion began.
#[test]
fn the_choice_survives_the_install_of_the_build_tools() {
    use crate::copies::Rows;
    use crate::extras_app::XPending;
    let Some(mut app) = window("en", true) else { return };
    app.ui.extras.tools_ready = false;
    app.phone_act(PAct::ConvertRows(vec!["Wonder Boy".into()]));
    app.convert(vec!["Castle of Illusion".into()], true);
    app.extra_answer(XPending::ToolsCheck(vec!["Wonder Boy".into()], Rows::Picked), &json(r#"{"ready":false,"missing":{"git":true},"windows":true,"note":""}"#), None);
    app.ui.overlay = None;
    app.tools_install(vec!["Wonder Boy".into(), "Castle of Illusion".into()], Rows::Picked, Json::Null);
    app.extra_answer(XPending::ToolsInstall(vec!["Wonder Boy".into(), "Castle of Illusion".into()], Rows::Picked), &json(r#"{"ok":true}"#), None);
    app.copies_found(&json(r#"{"id":1,"copies":[]}"#), None);
    let order: Vec<&str> = app.sent.iter().map(|(op, _)| op.as_str()).filter(|op| matches!(*op, "row_android" | "convert")).collect();
    assert_eq!(order, ["row_android", "convert"], "one conversion of both rows, the choice told before it");
    assert_eq!(sent(&app, "convert")[0].get("keys").arr().len(), 2);
    app.phone_asked_with(&["Castle of Illusion".into()]);
    assert!(app.ui.overlay.is_none(), "for the PC alone");
    app.phone_asked_with(&["Castle of Illusion".into(), "Wonder Boy".into()]);
    let Some(Overlay::Prompt(prompt)) = &app.ui.overlay else { panic!("the number") };
    assert_eq!(prompt.lead, "Wonder Boy is being converted for your phone.");
}

/// The first start's panels are read alone: the number waits behind them.
#[test]
fn the_number_waits_behind_the_first_start() {
    let Some(mut app) = window("en", true) else { return };
    app.setup_at_start(&json(r#"{"setup":{"updated":""}}"#));
    app.phone_answer(PPending::Convert("Sonic the Hedgehog".into()), &json(r#"{"asked":1,"ready":0,"skipped":0}"#), None);
    app.setup_first();
    assert!(app.ui.overlay.is_none() && !app.setup_due(), "behind the panels");
    app.ui.extras.panels.clear();
    assert!(app.setup_due() && matches!(app.ui.overlay, Some(Overlay::Prompt(_))), "then it comes");
}

#[test]
fn the_signs_say_where_each_game_stands() {
    let Some(mut app) = window("en", true) else { return };
    let way = |app: &App, title: &str| row_way(&app.ui, app.ui.queue.rows.iter().find(|row| row.title == title).unwrap()).map(|way| (way.pc, way.phone, way.words));
    assert_eq!(way(&app, "Wonder Boy"), None, "for the PC alone: the row of ever");
    assert_eq!(way(&app, "Alex Kidd in Miracle World"), Some((Stage::Done, Stage::Done, "")));
    app.ui.phone.both = true;
    assert_eq!(way(&app, "Wonder Boy"), Some((Stage::Waits, Stage::Waits, "")));
    assert_eq!(way(&app, "Bomb Jack"), Some((Stage::Runs, Stage::Waits, "")));
    assert_eq!(way(&app, "Zool 2"), Some((Stage::Waits, Stage::Never, "phone_row_pc_only")));
    assert_eq!(way(&app, "Lotus Turbo Challenge 2"), None, "converted before: nothing is said of what was not asked");
    app.ui.phone.both = false;
    app.on_event("rows_android", &json(r#"{"rows":{"Wonder Boy":{"android":true},"Alex Kidd in Miracle World":{"android_state":"making"},"Castle of Illusion":{"android_state":"failed","android_why":"no room"},"Sonic the Hedgehog":{}}}"#));
    assert_eq!(way(&app, "Wonder Boy"), Some((Stage::Waits, Stage::Waits, "")), "chosen for it alone");
    assert_eq!(way(&app, "Alex Kidd in Miracle World"), Some((Stage::Done, Stage::Runs, "phone_state_making")));
    // a marked row shows it whatever became of it on the PC; « For: PC » again takes the sign off the ones the list had marked
    for (status, pc) in [("stopped", Stage::Waits), ("error", Stage::Failed), ("duplicate", Stage::Waits), ("created_look", Stage::Done)] {
        app.ui.queue.get_mut("Wonder Boy").unwrap().status = status.into();
        assert_eq!(way(&app, "Wonder Boy"), Some((pc, Stage::Waits, "")), "{status}");
    }
    app.on_event("rows_android", &json(r#"{"rows":{"Wonder Boy":{}}}"#));
    assert_eq!(way(&app, "Wonder Boy"), None);
    assert_eq!(way(&app, "Sonic the Hedgehog"), None, "what is absent is so");
    // the reason, under the pointer
    app.ui.queue.rows.iter_mut().find(|row| row.title == "Castle of Illusion").unwrap().status = "created".into();
    paint(&mut app, SIZE, 1.0);
    let &(_, at, _) = app.layout.columns.iter().find(|(column, _, _)| *column == crate::model::Column::Status).unwrap();
    app.mouse = (app.layout.body.x + at + 20, 0);
    let index = app.ui.queue.rows.iter().position(|row| row.title == "Castle of Illusion").unwrap();
    assert_eq!(app.phone_hint(false, index).as_deref(), Some("Its Android version was not made: no room"));
    app.mouse.0 = app.layout.body.x + 5;
    assert_eq!(app.phone_hint(false, index), None, "on its sign's column only");
}

#[test]
fn everything_fits_in_the_narrowest_windows() {
    for language in ["en", "fr"] {
        let Some(mut app) = window(language, true) else { return };
        for (w, h) in [(1060, 530), (520, 900), (554, 1230)] {
            paint(&mut app, (w, h), 1.0);
            let l = &app.layout;
            let (drawn, switch) = l.band.phone.unwrap();
            let last = l.band.tiles.last().unwrap().1;
            assert!(l.band.visible.x >= last.right() - l.band.slant * 2 / 3, "the sign beside the last tile: {language} {w}: {:?} {last:?}", l.band.visible);
            assert!(l.band.visible.right() < switch.x && drawn.x > switch.x && switch.right() <= l.corner.left_beside(drawn.y, switch.bottom()), "{language} {w}");
            let fields = [l.system_field, l.video_field, l.format_field, l.language_field];
            assert!(fields.iter().all(|field| !field.is_empty() && field.bottom() <= l.footer.y), "{language} {w}: {fields:?}");
            assert!(fields.windows(2).all(|pair| pair[0].bottom() < pair[1].y), "one under the other: {language} {w}: {fields:?}");
        }
    }
}

/// Arthur, 30 December 2026: a game was being made for his phone, and only the log moved.
#[test]
fn the_strip_says_what_is_made_for_the_phone_from_the_first_second_to_the_last() {
    use std::time::{Duration, Instant};
    let Some(mut app) = window("en", true) else { return };
    let line = |app: &App| app.ui.strip.shown().map(|item| (item.text.clone(), item.detail.clone(), item.share, item.cancel)).unwrap();
    let words = "Kirby's Dream Land 2 for the phone".to_string();
    for (work, detail, share) in [
        (r#""step":"waiting","number":1,"count":1"#, "waiting", None), (r#""step":"tools","number":1,"count":1,"done":2000000,"total":8000000"#, "Android files 25 %", Some(0.25)),
        (r#""step":"converting","number":2,"count":5"#, "2 of 5 · converting", None), (r#""step":"converting","number":2,"count":5,"pass":2,"passes":4"#, "2 of 5 · pass 2/4", None),
        (r#""step":"converting","number":2,"count":5,"pass":3"#, "2 of 5 · pass 3", None), (r#""step":"checking","number":2,"count":5"#, "2 of 5 · checking", None),
        (r#""step":"building","number":2,"count":5,"done":31,"total":62"#, "2 of 5 · building 50 %", Some(0.5)), (r#""step":"sending","number":2,"count":5,"done":1,"total":4"#, "2 of 5 · sending 25 %", Some(0.25)),
    ] {
        app.on_event("phone_work", &json(&format!(r#"{{"on":true,"title":"Kirby's Dream Land 2",{work},"stop":true}}"#)));
        assert_eq!(line(&app), (words.clone(), detail.to_string(), share, true));
        app.ui.strip.settled();
        assert!(app.ui.strip.moving(), "it always moves: {detail}");
        assert_eq!(app.ui.strip.whole().count, 1, "one line for them all");
    }
    // a click on it opens the card; its × stops the game
    paint(&mut app, SIZE, 1.0);
    let strip = app.layout.strip.unwrap();
    assert_eq!(crate::view::hit(&app.ui, &app.layout, strip.x + 20, strip.y + 8), Some(Target::StripPhone));
    let cross = crate::strip::cancel_box(Scale(1.0), strip).centre();
    assert_eq!(crate::view::hit(&app.ui, &app.layout, cross.0, cross.1), Some(Target::StripCancel));
    app.phone_act(PAct::Open);
    assert_eq!(app.sent.last().unwrap().0, "phone");
    app.strip_cancel();
    assert_eq!(app.sent.last().unwrap().0, "phone_stop");
    // the same line for every style of the window, with nothing drawn
    use crate::strip::{Fill, Line, Opens};
    assert_eq!(app.ui.strip_line(), None, "stopped: gone at once");
    app.on_event("phone_work", &json(r#"{"on":true,"title":"Kirby's Dream Land 2","step":"building","number":2,"count":5,"done":31,"total":62,"stop":true}"#));
    let said = Line { tag: crate::strip::PHONE, text: words.clone(), figures: "2 of 5 · building 50 %".into(), fill: Fill::ShareMoving(0.5), stoppable: true, opens: Some(Opens::Phone), more: 0 };
    assert_eq!(app.ui.strip_line(), Some(said.clone()));
    app.on_event("transfer", &json(r#"{"kind":"covers","name":"","done":0,"total":0,"on":true}"#));
    assert_eq!(app.ui.strip_line().unwrap().more, 1);
    app.on_event("transfer", &json(r#"{"kind":"covers","name":"","done":0,"total":0,"on":false}"#));
    app.ui.strip.tick(Instant::now() + Duration::from_secs(3));
    // one that fails says so before everything else, for the time to read it; the next one is behind
    app.on_event("phone_work", &json(r#"{"on":true,"title":"Kirby's Dream Land 2","step":"converting","number":3,"count":5}"#));
    app.on_event("phone_failed", &json(r#"{"title":"Zelda","why":"no room"}"#));
    assert_eq!(line(&app).0, "Zelda for the phone: failed (no room)");
    assert_eq!(app.ui.strip_line().map(|line| (line.fill, line.stoppable, line.opens, line.figures)), Some((Fill::Failed, false, Some(Opens::Phone), String::new())));
    assert_eq!(app.ui.strip.whole(), crate::strip::Whole { share: None, bytes: None, count: 1 }, "no part of the total");
    assert!(!app.ui.strip.tick(Instant::now() + Duration::from_secs(4)) && app.ui.strip.tick(Instant::now() + Duration::from_secs(7)));
    assert_eq!(line(&app).0, words);
    // the last one: gone, once read
    app.on_event("phone_work", &json(r#"{"on":false}"#));
    app.ui.strip.tick(Instant::now() + Duration::from_secs(3));
    assert!(app.ui.strip.shown().is_none() && app.ui.phone.work.is_none());
    // a window that starts in the middle of it
    app.phone_answer(PPending::State, &json(&ON.replace("\"games\":[]", r#""games":[],"work":{"title":"Sonic","step":"checking","number":1,"count":1}"#)), None);
    assert_eq!(line(&app).1, "checking");
}

/// The phone's app can wear the window's colours: they are said whole, « My colours » as they are derived here.
#[test]
fn the_window_says_its_colours_at_the_start_and_at_each_change() {
    use crate::theme::Palette;
    let Some(mut app) = window("en", true) else { return };
    let told = |app: &App| sent(app, "phone_colours").iter().map(|asked| {
        let colours = asked.get("colours");
        assert_eq!(colours.obj().len(), 12);
        (asked.get("name").str().to_string(), colours.get("background").num() as u32, colours.get("gold").num() as u32)
    }).collect::<Vec<_>>();
    (app.ui.theme, app.ui.pal) = ("lava".into(), Palette::named("lava"));
    app.phone_colours();
    app.phone_colours();
    assert_eq!(told(&app), [("lava".to_string(), 0x1d1513, 0xff6a1a)], "once");
    // looked at in Options, not chosen yet
    app.ui.options_open = true;
    (app.ui.theme, app.ui.pal) = ("custom".into(), Palette::custom(0x6f6f6f, 0x2bffc5));
    app.phone_colours();
    assert_eq!(told(&app).len(), 1);
    app.ui.options_open = false;
    app.phone_colours();
    assert_eq!(told(&app)[1], ("custom".to_string(), 0x6f6f6f, app.ui.pal.gold));
    // a converter that starts again knows none
    app.ui.phone.colours_told = None;
    app.phone_colours();
    assert_eq!(told(&app).len(), 3);
    if let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW") {        // for the pictures of the app (arm64/android/app/check_screens.py)
        let said = |colours: [crate::theme::Rgb; 12]| crate::phone::COLOURS.iter().zip(colours).map(|(name, colour)| format!("\"{name}\":{colour}")).collect::<Vec<_>>().join(",");
        let lines: Vec<String> = crate::theme::custom_samples().into_iter().chain([("mint".to_string(), Palette::custom(0x6f6f6f, 0x2bffc5)), ("mine".to_string(), Palette::custom(0x101820, 0xf2aa4c))])
            .map(|(name, pal)| format!("\"{name}\":{{{}}}", said(crate::phone::colours(&pal)))).collect();
        std::fs::write(Path::new(&folder).join("colours.json"), format!("{{{}}}", lines.join(","))).unwrap();
    }
    // nothing is said where no phone can be served
    let Some(mut app) = window("en", false) else { return };
    app.phone_colours();
    assert!(sent(&app, "phone_colours").is_empty());
}

#[test]
fn a_row_whose_pc_game_is_there_says_that_android_s_turn_came() {
    let Some(mut app) = window("en", true) else { return };
    let row = |app: &App| row_way(&app.ui, app.ui.queue.rows.iter().find(|row| row.title == "Bomb Jack").unwrap()).map(|way| (way.pc, way.phone, way.words));
    assert_eq!(row(&app), None);
    app.on_event("rows_android", &json(r#"{"rows":{"Bomb Jack":{"android":true}}}"#));
    assert_eq!(row(&app), Some((Stage::Runs, Stage::Waits, "")));
    app.on_event("rows_android", &json(r#"{"rows":{"Bomb Jack":{"android":true,"android_state":"making"}}}"#));
    assert_eq!(row(&app), Some((Stage::Done, Stage::Runs, "phone_row_making")));
    // the queue's card has a line for it, while it lasts
    app.ui.games.open = false;
    app.ui.converting = true;
    paint(&mut app, SIZE, 1.0);
    let before = app.layout.progress.as_ref().unwrap().rect.h;
    app.on_event("phone_work", &json(r#"{"on":true,"title":"Bomb Jack","step":"building","done":3,"total":9,"number":1,"count":1,"beside":true,"stop":false}"#));
    paint(&mut app, SIZE, 1.0);
    assert!(app.layout.progress.as_ref().unwrap().rect.h > before);
    assert!(!app.ui.strip.shown().unwrap().cancel, "the queue's own Stop is there");
}

/// The app's button on the number's card, in each of its states: whole, inside the card, clear of the two others. Beside the code where the app has an
/// address to scan (over the two others' line), at the left of their line where it has none.
#[test]
fn the_apps_button_fits_on_the_number_card_in_every_language() {
    use crate::phone::Fetch;
    for language in ["en", "fr", "it", "es", "de", "zh", "ja", "ru"] {
        let Some(mut app) = window(language, true) else { return };
        for fetch in [Fetch::Before, Fetch::Running(1.0), Fetch::There, Fetch::Failed] {
            app.ui.phone.app = Some(crate::phone::AppFile { fetch, ..crate::phone::AppFile::published() });
            app.phone_act(PAct::Another);
            for (size, scale) in [((1060, 530), 1.0), ((1325, 663), 1.25), ((2120, 1060), 2.0), ((520, 900), 1.0)] {
                paint(&mut app, size, scale);
                let Some(Overlay::Prompt(card)) = &app.ui.overlay else { panic!("the number") };
                let (frame, buttons) = card.drawn();
                assert_eq!((buttons.len(), buttons[0].intersect(frame)), (3, buttons[0]), "{language} {fetch:?}");
                assert!(buttons[0].bottom() <= buttons[1].y && buttons[1].right() < buttons[2].x, "{language} {fetch:?} {size:?}: {buttons:?}");
                // without an address: no code, and the button at the left of the two others
                let address = std::mem::take(&mut app.ui.phone.app.as_mut().unwrap().address);
                app.phone_act(PAct::Another);
                paint(&mut app, size, scale);
                let Some(Overlay::Prompt(card)) = &app.ui.overlay else { panic!("the number") };
                let (frame, buttons) = card.drawn();
                assert!(card.code.is_none() && buttons[0].intersect(frame) == buttons[0] && buttons[0].right() < buttons[1].x && buttons[1].right() < buttons[2].x, "{language} {fetch:?} {size:?}: {buttons:?}");
                app.ui.phone.app.as_mut().unwrap().address = address;
                app.phone_act(PAct::Another);
            }
        }
    }
}

/// The scenes of the approved pictures, drawn by the window itself: RETRO_RECOMP_PREVIEW=<folder>, RETRO_RECOMP_PREVIEW_LANGUAGE.
#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn phone_pictures() {
    use std::io::Write;
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(std::path::PathBuf::from) else { return };
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let sizes: &[(&str, (i32, i32), f32)] = &[("", SIZE, 1.0), ("-least", (1060, 530), 1.0), ("-upright", (554, 1230), 1.0), ("-2x", (2240, 1880), 2.0)];
    for &(suffix, size, scale) in sizes {
        for scene in ["strip-pass", "strip-building", "strip-sending", "strip-failed", "strip-beside", "strip-games", "off", "on", "here", "number", "number-app", "number-app-getting", "number-app-failed", "none", "games", "games-menu", "games-menu-several", "queue-pc", "queue-both", "queue-menu", "for-list", "tip"] {
            let Some(mut app) = window(&language, true) else { return };
            (app.ui.version, app.ui.platform) = ("1.20.0".into(), "Windows version".into());
            if let Ok(theme) = std::env::var("RETRO_RECOMP_PREVIEW_THEME") {
                (app.ui.pal, app.ui.theme) = (crate::theme::Palette::named(&theme), theme);
            }
            app.ui.languages = vec![("en".into(), "English".into()), ("fr".into(), "Français".into())];
            app.ui.player.available = true;
            app.ui.discord = std::fs::read(Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets/discord-symbol-white.png")).ok().and_then(|file| crate::png::decode(&file));
            app.ui.games.open = !scene.starts_with("queue") && !scene.starts_with("for") && (!scene.starts_with("strip") || scene == "strip-games");
            let at = if size.0 < 700 { (60, 300) } else { ((300.0 * scale) as i32, (220.0 * scale) as i32) };
            say(&mut app, if scene == "here" { HERE } else { ON });
            app.ui.converting = scene.starts_with("queue-b");
            app.ui.phone.both = scene == "queue-both";
            if !app.ui.converting {
                app.ui.queue.rows[1].status = "waiting".into();
            }
            let made = |work: &str| format!(r#"{{"on":true,"title":"Kirby's Dream Land 2","number":2,"count":5,"beside":false,"stop":true,{work}}}"#);
            match scene {
                "strip-pass" | "strip-games" => app.on_event("phone_work", &json(&made(r#""step":"converting","pass":2,"passes":4"#))),
                "strip-building" => app.on_event("phone_work", &json(&made(r#""step":"building","done":31,"total":49"#))),
                "strip-sending" => app.on_event("phone_work", &json(&made(r#""step":"sending","done":31,"total":42"#).replace("\"stop\":true", "\"stop\":false"))),
                "strip-failed" => {
                    app.on_event("phone_work", &json(&made(r#""step":"converting","pass":1,"passes":4"#)));
                    app.on_event("phone_failed", &json(&format!(r#"{{"title":"Zelda","why":"{}"}}"#, app.ui.tr("phone_no_original"))));
                }
                "strip-beside" => {
                    app.ui.converting = true;
                    app.ui.counts = (1, 2, 9);
                    app.ui.phone.both = true;
                    app.ui.queue.rows[1].status = "converting".into();
                    app.on_event("rows_android", &json(r#"{"rows":{"Bomb Jack":{"android":true,"android_state":"making"}}}"#));
                    app.on_event("phone_work", &json(r#"{"on":true,"title":"Bomb Jack","number":1,"count":1,"beside":true,"stop":false,"step":"building","done":31,"total":49}"#));
                }
                "off" => open(&mut app, &ON.replace("\"serving\":true", "\"serving\":false")),
                "on" => open(&mut app, ON),
                "here" => open(&mut app, HERE),
                "none" => {
                    open(&mut app, &ON.replace("\"ready\":3", "\"ready\":0"));
                    app.ui.phone.copies.clear();
                }
                "number" => app.ui.overlay = Some(Overlay::Prompt(crate::phone_app::number_card(&app.ui, Some("Sonic the Hedgehog".into())))),
                "number-app" | "number-app-getting" | "number-app-failed" => {
                    app.ui.phone.app = Some(crate::phone::AppFile::published());
                    app.phone_act(PAct::Another);
                    if scene != "number-app" {
                        app.phone_act(PAct::AppGet);
                        app.on_event("phone_app", &json(r#"{"number":1,"done":63,"total":100}"#));
                    }
                    if scene == "number-app-failed" {
                        app.phone_answer(PPending::AppGet(1), &json(r#"{"said":"setup_phone_failed"}"#), None);
                    }
                }
                "games-menu" | "games-menu-several" => {
                    let chosen: &[&str] = if scene == "games-menu" { &["Super Mario Bros. 3"] } else { &["Castle of Illusion", "Sonic the Hedgehog", "Zool 2"] };
                    app.ui.games.selected = chosen.iter().map(|key| key.to_string()).collect();
                    app.open_games_menu(at, None);
                }
                "games" => {
                    app.ui.games.selected = ["Super Mario Bros. 3".to_string()].into();
                    app.ui.games.card.key = Some("Super Mario Bros. 3".into());
                }
                "queue-menu" => {
                    app.ui.queue.selected = ["Wonder Boy".to_string()].into();
                    app.open_row_menu(at, &Json::Null);
                }
                "for-list" => {
                    paint(&mut app, size, scale);
                    app.press(Target::FormatField);
                }
                "tip" => {
                    open(&mut app, ON);
                    app.scale = scale;
                    paint(&mut app, size, scale);
                    let (x, y) = asks(&mut app).into_iter().find(|(act, _)| matches!(act, PAct::RemoveCopy(_))).map_or((0, 0), |(_, at)| at);
                    card(&mut app).hover(x, y);
                    app.ui.tooltip = card(&mut app).tip().map(|tip| (tip.to_string(), (x, y)));
                }
                _ => {}
            }
            app.ui.strip.settled();
            let pixels = paint(&mut app, size, scale);
            let mut file = std::fs::File::create(folder.join(format!("{scene}{suffix}-{language}.ppm"))).unwrap();
            write!(file, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
            file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
        }
    }
}

/// The code a phone scans: black on white with its quiet margin of four modules, each module a whole square, whatever the theme and the scale; and it says
/// the app's own address, nothing else.
#[test]
fn the_code_is_black_on_white_with_its_quiet_margin_whatever_the_theme() {
    let app_file = crate::phone::AppFile::published();
    let code = app_file.code().expect("an address of a hundred letters has its code");
    assert!(crate::phone::AppFile::default().code().is_none(), "no address, no code");
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let mut text = crate::text::Text::load(&root.join("assets"), false).unwrap();
    let mut icons = crate::icons::Icons::default();
    for (theme, scale) in [("retro", 1.0), ("daylight", 1.0), ("phosphor", 1.25), ("polar", 1.5), ("lava", 2.0)] {
        let pal = crate::theme::Palette::named(theme);
        let (width, height) = (600, 600);
        let mut pixels = vec![0x123456u32; (width * height) as usize];
        let mut canvas = Canvas::new(&mut pixels, width, height);
        let mut p = Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) };
        let module = p.code_module();
        assert!(module >= 3 && (module as f32 - 3.0 * scale).abs() <= 0.5, "{theme} x{scale}: whole pixels, about three a module at 100 %");
        let side = Paint::code_side(&code, module);
        assert_eq!(side, (code.side() as i32 + 8) * module);
        let (x, y) = (20, 30);
        p.code(&code, x, y, module);
        let at = |px: i32, py: i32| pixels[(py * width + px) as usize];
        for row in -4..code.side() as i32 + 4 {
            for column in -4..code.side() as i32 + 4 {
                let inside = row >= 0 && column >= 0 && (row as usize) < code.side() && (column as usize) < code.side();
                let dark = inside && code.dark(column as usize, row as usize);
                // the middle of the module and its four corners' neighbours (the plate's own corners are round: a pixel in from them)
                let (left, top) = (x + (column + 4) * module, y + (row + 4) * module);
                // (the plate's four corners are round, by a module: those four of the margin are not all white)
                if (row == -4 || row == code.side() as i32 + 3) && (column == -4 || column == code.side() as i32 + 3) {
                    continue;
                }
                for (dx, dy) in [(module / 2, module / 2), (1, 1), (module - 2, 1), (1, module - 2), (module - 2, module - 2)] {
                    assert_eq!(at(left + dx, top + dy), if dark { 0x000000 } else { 0xffffff }, "{theme} x{scale}: module ({column}, {row})");
                }
            }
        }
        assert_eq!(at(x - 1, y + side / 2), 0x123456, "nothing outside its plate");
    }
}

/// The number's card shows the code only where the app has an address: beside it, what it is, what to do with it, « or », and the PC's way.
#[test]
fn the_number_card_has_the_code_where_the_app_has_an_address() {
    let Some(mut app) = window("en", true) else { return };
    app.ui.phone.app = Some(crate::phone::AppFile::published());
    app.phone_act(PAct::Another);
    let Some(Overlay::Prompt(card)) = &app.ui.overlay else { panic!("the number") };
    let (_, words) = card.code.as_ref().expect("its code");
    assert_eq!(words, &["Get the app".to_string(), "Scan it with your phone".to_string(), "or".to_string()]);
    assert_eq!(card.buttons[0].label, "Download to this PC");
    app.ui.phone.app = Some(crate::phone::AppFile::default());
    app.phone_act(PAct::Another);
    let Some(Overlay::Prompt(card)) = &app.ui.overlay else { panic!("the number") };
    assert!(card.code.is_none() && card.first_apart, "no address: the button alone, as before");
    app.ui.phone.app = None;
    app.phone_act(PAct::Another);
    let Some(Overlay::Prompt(card)) = &app.ui.overlay else { panic!("the number") };
    assert!(card.code.is_none() && !card.first_apart && card.buttons.len() == 2, "no app to be had: nothing of it");
}

/// The code leaves the card when it has no more to say: the phone is linked, or its number was read on it (the app is there, and the address it shows is
/// asked for). And a window too low for the card with its code has the card without it, whole, the other way's button at the left of the two others.
#[test]
fn the_code_leaves_the_card_once_the_phone_is_there_or_the_window_is_too_low() {
    let fresh = |app: &mut App| {
        app.ui.phone.app = Some(crate::phone::AppFile::published());
        app.phone_act(PAct::Another);
    };
    let card = |app: &App| match &app.ui.overlay {
        Some(Overlay::Prompt(card)) => (card.code.is_some(), card.code_drawn(), card.drawn().0, card.drawn().1.to_vec()),
        _ => panic!("the number"),
    };
    let Some(mut app) = window("fr", true) else { return };
    // linked
    fresh(&mut app);
    let Some(Overlay::Prompt(prompt)) = &mut app.ui.overlay else { panic!() };
    prompt.busy = true;
    app.phone_answer(PPending::Pair, &json(r#"{"paired":"Pixel 7"}"#), None);
    paint(&mut app, (1060, 530), 1.0);
    assert!(!card(&app).0 && card(&app).1.is_empty() && card(&app).3.len() == 1, "linked: Close alone, no code and no « or »");
    // not found by itself: the address the phone shows is asked for
    fresh(&mut app);
    let Some(Overlay::Prompt(prompt)) = &mut app.ui.overlay else { panic!() };
    prompt.busy = true;
    app.phone_answer(PPending::Pair, &json(r#"{"said":"phone_not_found"}"#), None);
    assert!(!card(&app).0, "its number was read on the phone: the app is there");
    // every window: the card whole inside it, with the code where the height allows
    // (`coded`: what is sure; between the two, the style's text decides, and the card is whole either way)
    let mut without = 0;
    for (size, scale, coded) in [((1060, 530), 1.0, Some(true)), ((1113, 932), 1.0, Some(true)), ((870, 422), 1.0, None), ((853, 390), 1.0, None), ((1305, 633), 1.5, None), ((1280, 585), 1.5, None),
                                 ((1325, 663), 1.25, Some(true)), ((2120, 1060), 2.0, Some(true)), ((554, 940), 1.0, Some(true)), ((800, 342), 1.0, Some(false))] {
        for style in crate::theme::WindowStyle::ALL {
            app.ui.style = style;
            fresh(&mut app);
            paint(&mut app, size, scale);
            let (has, drawn, frame, buttons) = card(&app);
            let at = format!("{size:?} x{scale} {style:?}");
            assert!(has && frame.y >= 0 && frame.bottom() <= size.1 && frame.x >= 0 && frame.right() <= size.0, "{at}: the card {frame:?} is whole in the window");
            assert!(buttons.iter().all(|button| button.intersect(frame) == *button), "{at}: {buttons:?}");
            let shown = !drawn.is_empty();
            assert!(coded.is_none_or(|coded| coded == shown), "{at}: {drawn:?}");
            without += usize::from(!shown);
            if shown {
                assert!(drawn.intersect(frame) == drawn && buttons[0].x >= drawn.right() && buttons[0].bottom() <= buttons[1].y, "{at}: the other way beside the code");
            } else {
                assert!(buttons[0].right() < buttons[1].x && buttons[0].y == buttons[1].y, "{at}: the other way at the left of the two others");
            }
        }
    }
    assert!(without >= 3, "the low windows of a small screen are among them: {without}");
}

