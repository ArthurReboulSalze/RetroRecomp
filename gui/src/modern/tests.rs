//! « Moderne » in every window it can have, without a picture: what `modern::layout` places and what `view::hit` answers there. Nothing lies on
//! anything else, no word of the bar is cut, and all that today's window can do is still there (Arthur, 30 December 2026: nothing lost).

use super::kit::{plain, strong, Kind, BODY, SMALL};
use super::{folded, side};
use crate::account_app::AAct;
use crate::app::{Action, App, Ui};
use crate::band::next_in;
use crate::gfx::Rect;
use crate::i18n::Strings;
use crate::json::Json;
use crate::model::{Row, System};
use crate::overlay::{Item, Overlay};
use crate::paint::Scale;
use crate::text::Text;
use crate::theme::WindowStyle;
use crate::view::{hit, layout, Btn, Layout, Target};
use std::collections::HashSet;

const LANGUAGES: [&str; 8] = ["en", "fr", "it", "es", "de", "ja", "ru", "zh"];
// (the three last: the least window of a small screen, 1080p at 200 %, 1366 x 768 at 150 %, 1280 x 720 at 150 %)
const WINDOWS: [(i32, i32); 9] = [(1500, 950), (1113, 932), (1060, 720), (1060, 530), (554, 940), (520, 530), (920, 450), (870, 422), (853, 390)];
const SCALES: [f32; 4] = [1.0, 1.25, 1.5, 2.0];
const STATES: [&str; 13] = ["empty", "ready", "running", "paused", "failed", "again", "again-games", "options", "options-strip", "games", "games-running", "multi", "multi-room"];

fn text(language: &str) -> Text {
    Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), language == "zh").unwrap()
}

fn row(index: usize, status: &str) -> Row {
    let mut row = Row::from_json(&Json::parse(&format!(
        r#"{{"key":"m{index}","path":"D:/ROMS/Game {index}.zip","title":"Game {index}","system":"sms","size":262144,"video_hint":"ntsc","status":"{status}"}}"#)).unwrap());
    row.result = Json::parse(match status { "created" => r#"{"status":"success","executable":"/x"}"#, "error" => r#"{"status":"error","message":"no"}"#, _ => "null" }).unwrap();
    row
}

/// The window in `language`, all that can be offered offered: what takes the most room.
fn window(language: &str) -> Ui {
    let mut ui = Ui::new();
    ui.style = WindowStyle::Modern;
    ui.strings = Strings::of_repository(language);
    ui.language = language.into();
    ui.ready = true;
    ui.languages = LANGUAGES.iter().map(|code| (code.to_string(), code.to_string())).collect();
    ui.system_order.push("sms".into());
    ui.systems.insert("sms".into(), System { id: "sms".into(), label: "Master System".into(), name: "Master System".into(), video_modes: vec!["pal".into(), "ntsc".into()], ..Default::default() });
    (ui.phone.offered, ui.phone.both, ui.sending_available) = (true, true, true);
    for line in ["Retro-Recomp", "Converting 9 ROMs"] {
        ui.log.push(line);
    }
    ui
}

fn sign(ui: &mut Ui, signed: bool) {
    let view = if signed {
        r##"{"available":true,"signed":true,"name":"Commandant Pixel de la Mer Noire","chosen":false,"title":{"en":"Interpreter engineer of the very long title"},"rank":1208,"total":259800,
            "coins":6897,"pending":1500000,"looks":{"badges":[{"id":"x68","label":"X68K","color":"#3355aa"}],"top":[],"pin":{"pixels":["ab","ba"],"palette":{"a":"#ff0000","b":"#00ff00"}}}}"##
    } else {
        r#"{"available":true,"signed":false}"#
    };
    ui.player.take(&Json::parse(view).unwrap());
}

fn state(ui: &mut Ui, name: &str) {
    (ui.converting, ui.paused, ui.held, ui.stopping, ui.games.reconverting) = (false, false, false, false, false);
    (ui.options_open, ui.games.open, ui.multi.open) = (false, false, false);
    ui.extras.times = Default::default();
    ui.strip = Default::default();
    ui.mp = Default::default();
    (ui.visible, ui.nearby_count) = (true, 0);
    ui.queue.selected.clear();
    let queue = |ui: &mut Ui, made: usize, failed: usize, running: bool| {
        ui.queue.rows = (0..9).map(|index| row(index, if index < made { "created" } else if index < made + failed { "error" } else if running && index == made + failed { "converting" } else { "waiting" })).collect();
    };
    let running = |ui: &mut Ui| {
        queue(ui, 2, 1, true);
        ui.queue.selected.insert("m5".into());
        (ui.converting, ui.counts) = (true, (1, 3, 9));
        ui.extras.times = crate::progress::Times { low: 700.0, high: 90_000.0, elapsed: "1:03:12".into() };
        ui.phone.work = Some(Json::parse(r#"{"beside":true,"done":2,"total":5}"#).unwrap());
        ui.strip.set(crate::strip::Item { tag: crate::strip::PHONE, text: "Kirby's Dream Land".into(), detail: "2 / 5".into(), share: Some(0.48), cancel: true, ..Default::default() });
    };
    ui.phone.work = None;
    match name {
        "empty" => ui.queue.rows.clear(),
        "running" => running(ui),
        "paused" => {
            running(ui);
            (ui.paused, ui.held) = (true, true);
        }
        "failed" => queue(ui, 7, 2, false),
        "again" | "again-games" => {
            ui.queue.rows.clear();
            (ui.converting, ui.games.reconverting, ui.counts) = (true, true, (1, 41, 128));
            ui.extras.times.elapsed = "3:12".into();
            ui.games.open = name == "again-games";
        }
        "games-running" | "multi-room" => {
            running(ui);
            (ui.games.open, ui.multi.open) = (true, name == "multi-room");
            ui.nearby_count = 12;
            ui.mp.role = Some("host".into());
        }
        _ => {
            queue(ui, 0, 0, false);
            ui.queue.selected.insert("m2".into());
            ui.options_open = name.starts_with("options");
            (ui.games.open, ui.multi.open) = (name == "games" || name == "multi", name == "multi");
            if name == "options-strip" {
                ui.strip.set(crate::strip::Item { tag: crate::strip::BASE, text: "base".into(), share: Some(0.5), cancel: true, ..Default::default() });
            }
        }
    }
}

/// Every window of the approved sizes at every scale, the bar as it starts, open and folded.
fn windows() -> Vec<((i32, i32), f32, Option<bool>)> {
    let scaled = |(w, h): (i32, i32), scale: f32| ((w as f32 * scale).round() as i32, (h as f32 * scale).round() as i32);
    WINDOWS.iter().flat_map(|&size| SCALES.iter().flat_map(move |&scale| [None, Some(false), Some(true)].map(|closed| (scaled(size, scale), scale, closed)))).collect()
}

/// Each language on its own thread; what each finds is told together.
fn in_every_language(check: impl Fn(&str, &mut Vec<String>) + Sync) {
    let faults: Vec<String> = std::thread::scope(|scope| {
        let threads: Vec<_> = LANGUAGES.iter().map(|language| scope.spawn(|| {
            let mut faults = Vec::new();
            check(language, &mut faults);
            faults
        })).collect();
        threads.into_iter().flat_map(|thread| thread.join().unwrap()).collect()
    });
    assert!(faults.is_empty(), "{} faults:\n{}", faults.len(), faults[..faults.len().min(40)].join("\n"));
}

/// Every piece placed that has a place of its own, by name.
fn pieces(l: &Layout) -> Vec<(String, Rect)> {
    let m = l.modern.as_ref().unwrap();
    let mut pieces: Vec<(String, Rect)> = l.buttons.iter().map(|(btn, rect)| (format!("{btn:?}"), *rect)).collect();
    let mut add = |name: &str, rect: Rect| if !rect.is_empty() { pieces.push((name.into(), rect)) };
    let (x, y, _) = l.wordmark;
    add("name", Rect::new(x, y, l.wordmark_right - x, l.tagline.1 - y));
    add("motto", m.motto.unwrap_or_default());
    add("glance", m.glance.as_ref().map_or(Rect::default(), |glance| glance.rect));
    add("ring", m.ring.unwrap_or_default());
    add("tip", l.tip.unwrap_or_default());
    if !m.short {
        add("account", m.account);
        for (index, (_, _, value, word)) in l.corner.numbers.iter().enumerate() {
            add(&format!("number {index}"), Rect::new(value.x, value.y, value.w.max(word.w), word.bottom() - value.y));
        }
        for (index, (_, rect)) in l.corner.notes.iter().enumerate() {
            add(&format!("note {index}"), *rect);
        }
    }
    add("title", m.title);
    for (name, rect) in [("machine", l.system_field), ("machine i", l.system_info), ("screen", l.video_field), ("screen i", l.video_info), ("for", l.format_field), ("table", l.table),
                         ("handle", l.handle), ("strip", l.strip.unwrap_or_default()), ("footer", l.footer)] {
        add(name, rect);
    }
    if l.log.h > 1 {
        let copied = l.buttons.iter().any(|(btn, _)| *btn == Btn::LogCopy);
        add("log", if copied { Rect::new(l.log.x, m.log_head.bottom(), l.log.w, l.log.bottom() - m.log_head.bottom()) } else { l.log });
    }
    if let Some(placed) = &l.options {
        add("options", placed.columns[crate::options::PANEL].view);
    }
    if let Some(games) = &l.games {
        for (name, rect) in [("console", games.console), ("state", games.state), ("search", games.search), ("games", games.table), ("pane", games.multi)] {
            add(name, rect);
        }
    }
    pieces
}

/// The room a button of the bar leaves its word, and what the word takes: as its painter counts them (kit.rs, side.rs).
fn word_of(ui: &Ui, text: &mut Text, s: Scale, l: &Layout, btn: Btn, rect: Rect) -> Option<(String, i32, i32)> {
    let m = l.modern.as_ref()?;
    if side::wordless(m, s, btn, rect) {
        return None;
    }
    if let Some((_, _, key)) = side::PARTS.iter().find(|(part, _, _)| *part == btn) {
        let (count, room_open) = side::doing(ui, btn);
        let word = ui.strings.t(key);
        let (wide, room) = (text.width(&word, plain(s, BODY)), rect.w - s.px(40.0) - s.px(11.0) - if room_open { s.px(14.0) } else { 0 });
        // without the room for its figures, a dot
        let counted = count.map_or(0, |count| text.width(&count, plain(s, 11.0)) + 2 * s.px(7.0) + s.px(6.0));
        return Some((word, wide, room - if wide > room - counted { counted.min(s.px(14.0)) } else { counted }));
    }
    if let Some((kind, _, key, count)) = side::face(ui, btn, 0) {
        let style = if matches!(kind, Kind::Primary | Kind::Tinted) { strong(s, side::word_size(kind)) } else { plain(s, side::word_size(kind)) };
        let counted = count.map_or(0, |count| s.px(8.0) + text.width(&count, plain(s, 11.5)) + 2 * s.px(6.0));
        let word = ui.strings.t(key);
        return Some((word.clone(), text.width(&word, style), rect.w - 2 * s.px(8.0) - s.px(18.0) - s.px(8.0) - counted));
    }
    let (key, size, room) = match btn {
        Btn::More => ("more_word", BODY, rect.w - s.px(40.0) - s.px(20.0)),
        Btn::Board => ("leaderboard", SMALL, rect.w - s.px(32.0)),
        Btn::Sign => (if ui.player.signed { "account_sign_out" } else { "account_sign_in" }, SMALL, rect.w - s.px(32.0)),
        _ => return None,
    };
    let word = ui.strings.t(key);
    Some((word.clone(), text.width(&word, plain(s, size)), room))
}

#[test]
fn nothing_lies_on_anything_else_and_every_button_answers_where_it_is() {
    in_every_language(|language, faults| {
        let (mut ui, mut text) = (window(language), text(language));
        for (size, scale, closed) in windows() {
            ui.bar_closed = closed;
            for name in STATES {
                state(&mut ui, name);
                for signed in [true, false] {
                    sign(&mut ui, signed);
                    let l = layout(&ui, &mut text, Scale(scale), size);
                    let m = l.modern.as_ref().unwrap();
                    let at = format!("{language} {size:?} x{scale} {} {name}{}", if m.folded { "folded" } else { "open" }, if signed { "" } else { " signed out" });
                    let pieces = pieces(&l);
                    let whole = Rect::new(0, 0, size.0, size.1);
                    for (index, (piece, rect)) in pieces.iter().enumerate() {
                        if rect.intersect(whole) != *rect || rect.is_empty() {
                            faults.push(format!("{at}: {piece} leaves the window: {rect:?}"));
                        }
                        for (other, over) in &pieces[index + 1..] {
                            // an empty list holds the two buttons that fill it, whole
                            let offered = other == "table" && ui.queue.rows.is_empty() && matches!(piece.as_str(), "RomFolders" | "AddRoms" | "AddFolder") && rect.intersect(*over) == *rect;
                            if !rect.intersect(*over).is_empty() && !offered {
                                faults.push(format!("{at}: {piece} {rect:?} and {other} {over:?} overlap"));
                            }
                        }
                    }
                    let mut answers = |piece: String, rect: Rect, target: Target| {
                        let (x, y) = rect.centre();
                        let found = hit(&ui, &l, x, y);
                        if found != Some(target) {
                            faults.push(format!("{at}: {piece} {rect:?} answers {found:?}"));
                        }
                    };
                    for (btn, rect) in &l.buttons {
                        answers(format!("{btn:?}"), *rect, Target::Button(*btn));
                    }
                    let (x, y, _) = l.wordmark;
                    answers("name".into(), Rect::new(x, y, l.wordmark_right - x, l.tagline.1 - y), Target::Wordmark);
                    if !m.short {
                        answers("portrait".into(), l.corner.portrait, Target::Portrait);
                        answers("player".into(), l.corner.name, Target::PlayerName);
                    }
                    if let Some(told) = m.glance.as_ref().map(|glance| if glance.info.is_empty() { glance.rect } else { glance.info }).or(m.ring) {
                        answers("time".into(), told, Target::TimeInfo);
                    }
                    if l.tip.is_some() {
                        answers("tip".into(), l.tip_arrow, Target::TipArrow);
                    }
                    if let Some(strip) = l.strip {
                        answers("strip".into(), crate::strip::cancel_box(Scale(scale), strip), Target::StripCancel);
                    }
                    for (rect, target) in [(l.system_field, Target::SystemField), (l.system_info, Target::SystemInfo), (l.video_field, Target::VideoField), (l.video_info, Target::VideoInfo),
                                           (l.format_field, Target::FormatField)] {
                        if !rect.is_empty() {
                            answers(format!("{target:?}"), rect, target);
                        }
                    }
                }
            }
        }
    });
}

#[test]
fn no_word_of_the_bar_is_cut_nor_the_pages_name() {
    in_every_language(|language, faults| {
        let (mut ui, mut text) = (window(language), text(language));
        let mut told = HashSet::new();
        for (size, scale, closed) in windows() {
            ui.bar_closed = closed;
            for name in STATES {
                state(&mut ui, name);
                for signed in [true, false] {
                    sign(&mut ui, signed);
                    let s = Scale(scale);
                    let l = layout(&ui, &mut text, s, size);
                    for (btn, rect) in &l.buttons {
                        if let Some((word, wide, room)) = word_of(&ui, &mut text, s, &l, *btn, *rect).filter(|(_, wide, room)| wide > room) {
                            if told.insert((word.clone(), size)) {
                                faults.push(format!("{language} {size:?} x{scale} {name}: {btn:?} « {word} » takes {wide} of {room}"));
                            }
                        }
                    }
                    let page = ui.strings.t(super::page::title(&ui));
                    let (wide, room) = { let m = l.modern.as_ref().unwrap(); (text.width(&page, strong(s, m.name_px)), m.title.w) };
                    // upright, a long name is cut a little rather than a button lost
                    let least = if l.narrow { wide * 3 / 4 } else { wide };
                    if room < least && told.insert((page.clone(), size)) {
                        faults.push(format!("{language} {size:?} x{scale} {name}: the page's name « {page} » takes {wide} of {room}"));
                    }
                }
            }
        }
    });
}

/// What can be done in a layout: its buttons that are not greyed, and what else answers.
fn offered(ui: &Ui, l: &Layout) -> HashSet<String> {
    let mut found: HashSet<String> = l.buttons.iter().filter(|(btn, _)| ui.enabled(*btn)).map(|(btn, _)| format!("{btn:?}")).collect();
    found.extend(l.band.tiles.iter().map(|(btn, _)| format!("{btn:?}")));
    if !l.band.tiles.is_empty() {
        found.insert("Visible".into());
        found.extend(l.band.phone.iter().flat_map(|_| ["Phone".to_string(), "PhoneServe".to_string()]));
    }
    for (name, rect) in [("Board", if ui.enabled(Btn::Board) { l.corner.board } else { Rect::default() }), ("Sign", if ui.enabled(Btn::Sign) { l.corner.sign } else { Rect::default() }), ("machine", l.system_field), ("machine i", l.system_info), ("screen", l.video_field), ("screen i", l.video_info),
                         ("for", l.format_field), ("language", l.language_field), ("log", if l.log.h > 1 { l.handle } else { Rect::default() })] {
        if !rect.is_empty() {
            found.insert(name.into());
        }
    }
    if l.wordmark_right > l.wordmark.0 {
        found.insert("home".into());
    }
    if l.strip.is_some() && ui.strip.shown().is_some() {
        found.insert("strip".into());
    }
    if !l.corner.bare && !l.corner.portrait.is_empty() && !l.modern.as_ref().is_some_and(|m| m.short) {
        found.extend(["portrait".to_string(), "pseudonym".to_string(), "player's menu".to_string()]);
    }
    found
}

/// What the lines of a menu lead to, under the names `offered` gives; `ui`: a greyed line is greyed as its button is.
fn led_to(ui: &Ui, items: &[Item]) -> HashSet<String> {
    let mut found = HashSet::new();
    for item in items {
        match item {
            Item::With { item, .. } => found.extend(led_to(ui, std::slice::from_ref(item))),
            Item::Command { action: Action::Btn(btn), enabled, label } => {
                assert_eq!(*enabled, ui.enabled(*btn), "« {label} »");
                found.insert(format!("{btn:?}"));
            }
            Item::Command { action: Action::Account(act), .. } => {
                found.insert(match act {
                    AAct::Name | AAct::Pseudonym => "pseudonym".into(),
                    AAct::Site("/account") => "portrait".into(),
                    AAct::Site(_) => "player's menu".into(),
                    act => format!("{act:?}"),
                });
            }
            Item::Radio { action: Action::LanguagePicked(_), .. } => { found.insert("language".into()); }
            Item::Cascade { items, .. } => found.extend(led_to(ui, items)),
            _ => {}
        }
    }
    if ["Sync", "Import", "Export", "Memory"].iter().all(|step| found.contains(*step)) {
        found.insert("Knowledge".into());
    }
    if !ui.player.signed && found.contains("Sign") {
        found.extend(["portrait".to_string(), "pseudonym".to_string(), "player's menu".to_string()]);       // signed out, all of them ask to sign in
    }
    found
}

/// « More » and the player's small menu, opened as a click opens them. None: no event loop here (Linux without a screen).
fn menus(name: &str, signed: bool) -> Option<[HashSet<String>; 2]> {
    let mut app = App::for_tests()?;
    app.ui = window("en");
    state(&mut app.ui, name);
    sign(&mut app.ui, signed);
    app.ui.bar_closed = Some(true);
    let mut text = text("en");
    app.layout = layout(&app.ui, &mut text, Scale(1.0), (1060, 530));
    Some([Btn::More, Btn::Account].map(|btn| {
        app.modern_button(btn);
        let Some(Overlay::Menu(menu)) = app.ui.overlay.take() else { panic!("{btn:?} opens its menu") };
        led_to(&app.ui, &menu.items)
    }))
}

/// Arthur, 30 December 2026: nothing is lost. All that today's window offers in a state is on the page, in the bar or in one of its two menus, in every window;
/// the front-end is the other view of Compiled Games.
#[test]
fn all_that_todays_window_does_is_reached_in_every_window() {
    let mut led = std::collections::HashMap::new();
    for name in STATES {
        for signed in [true, false] {
            let Some(menus) = menus(name, signed) else { return };
            led.insert((name, signed), menus);
        }
    }
    in_every_language(|language, faults| {
        let (mut ui, mut text) = (window(language), text(language));
        for name in STATES {
            for signed in [true, false] {
                state(&mut ui, name);
                sign(&mut ui, signed);
                ui.style = WindowStyle::Classic;
                let today = offered(&ui, &layout(&ui, &mut text, Scale(1.0), (1500, 950)));
                ui.style = WindowStyle::Modern;
                assert!(today.len() > 20, "{today:?}");
                for (size, scale, closed) in windows() {
                    ui.bar_closed = closed;
                    let mut reached = offered(&ui, &layout(&ui, &mut text, Scale(scale), size));
                    let [more, account] = &led[&(name, signed)];
                    if reached.contains("More") {
                        reached.extend(more.iter().cloned());
                        // (a low window: « More » lists first what the bar had no room for)
                        reached.extend(ui.bar_left_out.borrow().iter().map(|btn| format!("{btn:?}")));
                    }
                    if reached.contains("Account") {
                        reached.extend(account.iter().cloned());
                    }
                    if reached.contains("Library") {
                        let (games, options) = (std::mem::replace(&mut ui.games.open, true), std::mem::take(&mut ui.options_open));
                        reached.extend(offered(&ui, &layout(&ui, &mut text, Scale(scale), size)).into_iter().filter(|one| one == "FrontEnd"));
                        (ui.games.open, ui.options_open) = (games, options);
                    }
                    let mut lost: Vec<&String> = today.iter().filter(|one| !reached.contains(*one)).collect();
                    lost.sort();
                    if !lost.is_empty() {
                        faults.push(format!("{language} {size:?} x{scale} {} {name}{}: {lost:?}", if folded(&ui, size, Scale(scale)) { "folded" } else { "open" }, if signed { "" } else { " signed out" }));
                    }
                }
            }
        }
    });
}

/// Tab: the parts, the front-end where it shows, the signs or « More » in their place, and round again; every stop is on screen and draws its edge.
#[test]
fn the_tab_key_goes_over_what_is_on_screen() {
    let (mut ui, mut text) = (window("fr"), text("fr"));
    sign(&mut ui, true);
    for phone in [true, false] {
        ui.phone.offered = phone;
        for (size, scale, closed) in windows() {
            ui.bar_closed = closed;
            for name in STATES {
                state(&mut ui, name);
                let l = layout(&ui, &mut text, Scale(scale), size);
                let signs = l.buttons.iter().any(|(btn, _)| *btn == Btn::Visible);
                assert!(signs || l.modern.as_ref().unwrap().folded && (size.1 as f32) < 691.0 * scale, "{size:?} x{scale} {name}");
                let mut wanted = vec![Btn::Queue, Btn::Library, Btn::Multiplayer];
                wanted.extend((ui.games.open && !ui.options_open).then_some(Btn::FrontEnd));
                wanted.extend(if signs { [Some(Btn::Visible), phone.then_some(Btn::Phone)] } else { [Some(Btn::More), None] }.into_iter().flatten());
                let (mut at, mut back) = (None, None);
                let round: Vec<Btn> = (0..wanted.len()).map(|_| { at = next_in(&ui, &l, at, false); at.unwrap() }).collect();
                let mut other: Vec<Btn> = (0..wanted.len()).map(|_| { back = next_in(&ui, &l, back, true); back.unwrap() }).collect();
                other.reverse();
                assert_eq!((&round, &other), (&wanted, &wanted), "{size:?} x{scale} {name}");
                assert_eq!((next_in(&ui, &l, at, false), next_in(&ui, &l, Some(Btn::PhoneServe), false)), (Some(Btn::Queue), Some(Btn::Queue)), "round, and from what is no longer there");
                assert!(wanted.iter().all(|btn| ui.enabled(*btn) && l.buttons.iter().any(|(one, _)| one == btn)));
            }
        }
    }
}

/// The front-end opens from the games' page at once (no tile for a bar to go to), and its « List » comes back there.
#[test]
fn the_front_end_opens_from_the_games_page_and_goes_back_to_it() {
    let Some(mut app) = App::for_tests() else { return };
    let mut text = text("en");
    app.ui = window("en");
    state(&mut app.ui, "games");
    app.layout = layout(&app.ui, &mut text, Scale(1.0), (1060, 530));
    assert!(app.layout.buttons.iter().any(|(btn, _)| *btn == Btn::FrontEnd));
    app.toggle_front_end();
    assert!(app.ui.wall.open);
    app.layout = layout(&app.ui, &mut text, Scale(1.0), (1060, 530));
    assert!(app.layout.wall.is_some() && app.layout.modern.is_none(), "the whole window is its own");
    app.leave_front_end();
    assert!(!app.ui.wall.open && app.ui.games.open);
}

/// On Options the Tab key goes from the page's own fields to the bar and back, past the last of its buttons.
#[test]
fn the_tab_key_goes_round_options_and_the_bar() {
    use winit::keyboard::{Key, NamedKey};
    let Some(mut app) = App::for_tests() else { return };
    let mut text = text("en");
    app.ui = window("en");
    state(&mut app.ui, "options");
    for (size, last) in [((1500, 950), Btn::Phone), ((1060, 530), Btn::More)] {
        app.layout = layout(&app.ui, &mut text, Scale(1.0), size);
        app.ui.band_focus = Some(Btn::Queue);
        assert!(!app.option_tab(&Key::Named(NamedKey::Tab)), "from part to part");
        app.ui.band_focus = Some(last);
        app.ui.options.list_focus = false;
        assert!(app.option_tab(&Key::Named(NamedKey::Tab)) && app.ui.options.list_focus && app.ui.band_focus.is_none(), "{size:?}: past {last:?}, the page");
    }
}

/// A line that runs says its figures on every page: on its part, bar open; by a ring or a dot, bar folded, whose hint says them.
#[test]
fn the_figures_of_a_running_line_are_seen_from_every_page() {
    in_every_language(|language, faults| {
        let (mut ui, mut text) = (window(language), text(language));
        sign(&mut ui, true);
        for (size, scale, closed) in windows() {
            ui.bar_closed = closed;
            for (name, part, figures) in [("running", Btn::Queue, "3/9"), ("paused", Btn::Queue, "3/9"), ("games-running", Btn::Queue, "3/9"), ("multi-room", Btn::Queue, "3/9"),
                                          ("again", Btn::Library, "41/128"), ("again-games", Btn::Library, "41/128")] {
                for options in [false, true] {
                    state(&mut ui, name);
                    ui.options_open = options;
                    let l = layout(&ui, &mut text, Scale(scale), size);
                    let m = l.modern.as_ref().unwrap();
                    let at = format!("{language} {size:?} x{scale} {name}, options {options}, folded {}", m.folded);
                    let on_part = side::doing(&ui, part).0;
                    if on_part.as_deref() != Some(figures) || !l.buttons.iter().any(|(btn, _)| *btn == part) {
                        faults.push(format!("{at}: {part:?} says {on_part:?}"));
                    }
                    let hint = ui.tooltip_for(Target::Button(part)).unwrap_or_default();
                    if !figures.split('/').all(|figure| hint.contains(figure)) || !hint.contains(&ui.extras.times.elapsed) {
                        faults.push(format!("{at}: the hint says « {hint} »"));
                    }
                    if m.folded && size.1 as f32 / scale > 700.0 && m.ring.is_none() {
                        faults.push(format!("{at}: no ring"));
                    }
                    if !m.folded && size.1 as f32 / scale > 700.0 && m.glance.is_none() {
                        faults.push(format!("{at}: no queue at a glance"));
                    }
                }
            }
        }
    });
}

/// How long a frame of Convert takes while a line runs, in both styles: CARGO_PROFILE_TEST_OPT_LEVEL=3 cargo test modern::tests::a_frame -- --ignored --nocapture
/// (on a quiet PC: a second program at work doubles the figures).
#[test]
#[ignore = "measures: prints milliseconds"]
fn a_frame_of_convert_costs_no_more_than_todays() {
    use crate::gfx::Canvas;
    use crate::paint::Paint;
    use std::time::Instant;
    let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
    let (mut ui, mut text, mut icons) = (window("fr"), text("fr"), crate::icons::Icons::default());
    sign(&mut ui, true);
    state(&mut ui, "running");
    ui.queue.rows = (0..60).map(|index| row(index, if index < 3 { "created" } else if index == 3 { "converting" } else { "waiting" })).collect();
    ui.logo = std::fs::read(assets.join("Retro-Recomp-mark.png")).ok().and_then(|file| crate::png::decode(&file));
    ui.log.timed = true;
    for index in 0..60 {
        ui.log.push(&format!("Game {index} · Master System · NTSC"));
    }
    let size = (1500, 950);
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let styles = [("today's", WindowStyle::Classic, None), ("Moderne", WindowStyle::Modern, Some(false)), ("Moderne, folded", WindowStyle::Modern, Some(true))];
    let mut times = [const { (Vec::new(), Vec::new()) }; 3];
    let mut drawn = [const { None }; 3];
    // turn by turn, so that what else the PC does weighs on them all
    for round in 0..220 {
        for (at, (_, style, closed)) in styles.iter().enumerate() {
            (ui.style, ui.bar_closed) = (*style, *closed);
            ui.player.drawn = drawn[at].take();             // kept from frame to frame, as in the window: each style has its size
            let start = Instant::now();
            let l = layout(&ui, &mut text, Scale(1.0), size);
            let placed = Instant::now();
            let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
            canvas.corners = ui.drawn_corners();
            let pal = ui.pal;
            crate::view::paint(&mut ui, &l, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(1.0) });
            let end = placed.elapsed();
            drawn[at] = ui.player.drawn.take();
            if round >= 20 {
                times[at].0.push((placed - start).as_secs_f64() * 1000.0);
                times[at].1.push(end.as_secs_f64() * 1000.0);
            }
        }
    }
    for ((name, _, _), (mut placed, mut painted)) in styles.iter().zip(times) {
        placed.sort_by(f64::total_cmp);
        painted.sort_by(f64::total_cmp);
        println!("{name}: layout {:.3} ms, paint {:.3} ms (medians; least {:.3} and {:.3})", placed[100], painted[100], placed[0], painted[0]);
    }
}

/// A silent job said in the bar takes nothing away: the queue's figures, its ring and the machines' list stay where they were, and its line lies on nothing. Where
/// the bar has no room for it, the window's last line says it.
#[test]
fn a_silent_job_is_said_without_taking_anything_away() {
    in_every_language(|language, faults| {
        let (mut ui, mut text) = (window(language), text(language));
        for (size, scale, closed) in windows() {
            ui.bar_closed = closed;
            for name in STATES {
                state(&mut ui, name);
                sign(&mut ui, true);
                ui.scanning = None;
                let before = layout(&ui, &mut text, Scale(scale), size);
                ui.scanning = Some((40, 12, 40));
                ui.doing_settled();
                assert!(ui.doing().is_some(), "a scan is a job");
                let l = layout(&ui, &mut text, Scale(scale), size);
                let (was, m) = (before.modern.as_ref().unwrap(), l.modern.as_ref().unwrap());
                let at = format!("{language} {size:?} x{scale} {} {name}", if m.folded { "folded" } else { "open" });
                // said in the bar, or by the window's last line: never nowhere
                if m.voice.is_none() && super::page::foot_says(&ui, m).is_none() {
                    faults.push(format!("{at}: the job is said nowhere"));
                }
                ui.scanning = None;
                // the queue's figures with every word they had, its ring, the machines, the tip
                if side::kept(&before, was) != side::kept(&l, m) {
                    faults.push(format!("{at}: the job took something away: {:?} then {:?}", side::kept(&before, was), side::kept(&l, m)));
                }
                if let Some(voice) = m.voice {
                    if m.folded && m.ring.is_some() {
                        faults.push(format!("{at}: two rings in the folded bar"));
                    }
                    for (piece, rect) in pieces(&l) {
                        if !rect.intersect(voice).is_empty() {
                            faults.push(format!("{at}: the job's line {voice:?} lies on {piece} {rect:?}"));
                        }
                    }
                    if hit(&ui, &l, voice.centre().0, voice.centre().1) != Some(Target::Doing) {
                        faults.push(format!("{at}: the job's line gives no hint"));
                    }
                }
            }
        }
    });
}

/// « List | Front-end » in the head of Compiled Games: its front-end half is the button, its List half (where the player is) answers nothing; a window held
/// upright keeps the picture alone.
#[test]
fn the_switch_of_compiled_games_opens_the_front_end_by_its_second_half_only() {
    let (mut ui, mut text) = (window("fr"), text("fr"));
    state(&mut ui, "games");
    for (size, switched) in [((1500, 950), true), ((1113, 932), true), ((1060, 530), true), ((554, 940), false)] {
        let l = layout(&ui, &mut text, Scale(1.0), size);
        let m = l.modern.as_ref().unwrap();
        let (_, button) = *l.buttons.iter().find(|(btn, _)| *btn == Btn::FrontEnd).expect("the way to the front-end");
        assert_eq!(hit(&ui, &l, button.centre().0, button.centre().1), Some(Target::Button(Btn::FrontEnd)), "{size:?}");
        assert_eq!(m.switch.is_some(), switched, "{size:?}");
        if let Some(whole) = m.switch {
            assert!(whole.intersect(button) == button && button.x > whole.x + whole.w / 4, "{size:?}: the second half, inside the switch");
            let list = (whole.x + (button.x - whole.x) / 2, whole.y + whole.h / 2);
            assert_ne!(hit(&ui, &l, list.0, list.1), Some(Target::Button(Btn::FrontEnd)), "{size:?}: the List half does not leave the list");
        }
    }
    // the other pages have no switch
    state(&mut ui, "ready");
    assert!(layout(&ui, &mut text, Scale(1.0), (1500, 950)).modern.unwrap().switch.is_none());
}

/// A window lower than the bar's buttons (the least one of a small screen at 150 or 200 %): what does not fit over « More » is in its menu, first, live as its
/// button is; while a line runs, Pause and Stop are the last to go. Nothing is under « More » (the overlap test) and nothing is lost (the reach test).
#[test]
fn a_low_window_leaves_to_more_what_its_bar_has_no_room_for() {
    let Some(mut app) = App::for_tests() else { return };
    app.ui = window("en");
    let mut text = text("en");
    for (size, scale) in [((920, 450), 1.0), ((870, 422), 1.0), ((1305, 633), 1.5), ((1840, 900), 2.0), ((853, 390), 1.0)] {
        for name in ["running", "paused", "ready", "games-running"] {
            state(&mut app.ui, name);
            app.ui.bar_closed = None;
            app.layout = layout(&app.ui, &mut text, Scale(scale), size);
            let at = format!("{size:?} x{scale} {name}");
            let placed: Vec<Btn> = app.layout.buttons.iter().map(|(btn, _)| *btn).collect();
            let left_out = app.ui.bar_left_out.borrow().clone();
            assert!(left_out.iter().all(|btn| !placed.contains(btn)), "{at}: {left_out:?} are not placed too");
            if name == "running" && size.1 as f32 / scale >= 420.0 {
                assert!(placed.contains(&Btn::Pause) && placed.contains(&Btn::Stop), "{at}: what holds the line stays in the bar: {placed:?}");
            }
            app.modern_button(Btn::More);
            let Some(Overlay::Menu(menu)) = app.ui.overlay.take() else { panic!("{at}: « More » opens its menu") };
            let first: Vec<(Btn, bool)> = menu.items.iter().take(left_out.len()).map(|item| match item {
                Item::With { item, .. } => match &**item {
                    Item::Command { action: Action::Btn(btn), enabled, .. } => (*btn, *enabled),
                    _ => panic!("{at}: a line of « More » is not a button's"),
                },
                _ => panic!("{at}: a line of « More » is not a button's"),
            }).collect();
            assert_eq!(first, left_out.iter().map(|btn| (*btn, app.ui.enabled(*btn))).collect::<Vec<_>>(), "{at}");
        }
    }
    // a window of the usual sizes leaves nothing out
    state(&mut app.ui, "running");
    for size in [(1500, 950), (1060, 530), (554, 940)] {
        layout(&app.ui, &mut text, Scale(1.0), size);
        assert!(app.ui.bar_left_out.borrow().is_empty(), "{size:?}");
    }
}

/// The keyboard's place does not stay on a button of the bar that the page shown no longer has.
#[test]
fn the_keyboards_place_is_forgotten_with_the_button_it_was_on() {
    let Some(mut app) = App::for_tests() else { return };
    let mut text = text("en");
    app.ui = window("en");
    state(&mut app.ui, "games");
    app.layout = layout(&app.ui, &mut text, Scale(1.0), (1113, 932));
    app.ui.band_focus = Some(Btn::FrontEnd);
    app.band_place_seen();
    assert_eq!(app.ui.band_focus, Some(Btn::FrontEnd), "it is on the page");
    state(&mut app.ui, "ready");
    app.layout = layout(&app.ui, &mut text, Scale(1.0), (1113, 932));
    app.band_place_seen();
    assert_eq!(app.ui.band_focus, None, "Convert has no way to the front-end: nothing is left to press unseen");
    app.ui.band_focus = Some(Btn::Library);
    app.band_place_seen();
    assert_eq!(app.ui.band_focus, Some(Btn::Library), "a part is always there");
}
