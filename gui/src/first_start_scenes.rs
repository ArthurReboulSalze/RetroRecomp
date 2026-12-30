//! The pictures of the first start's panels (first_start.rs), from the window's own code and what the converter answers, over a window as a
//! player has it: empty the first time, with a queue after an update. RETRO_RECOMP_PREVIEW=<folder> cargo test first_start_pictures --
//! --ignored (RETRO_RECOMP_PREVIEW_ONLY=<start of a name>, RETRO_RECOMP_PREVIEW_LANGUAGE). And, for every language, that no word is cut.

use crate::app::App;
use crate::extras_app::{Panel, XPending};
use crate::first_start::{SAct, Setup, BIOS, COLOURS, PHONE, ROMS, STYLE};
use crate::gfx::Canvas;
use crate::i18n::Strings;
use crate::json::Json;
use crate::model::{Row, System};
use crate::paint::{Paint, Scale};
use crate::phone::AppFile;
use crate::phone_app::PPending;
use crate::theme::{hex, Palette, WindowStyle, CUSTOM};
use std::io::Write;
use std::path::{Path, PathBuf};

/// What the converter answers in each language, on an authored folder with Batocera's names: written by `python -B -m tests.test_first_start
/// --write`, and compared with the converter by that same test.
const WORDS: &str = include_str!("first_start_words.json");

fn answers(language: &str) -> Json {
    let Json::Obj(mut said) = Json::parse(WORDS).unwrap().get(language).clone() else { panic!("{language}: no words") };
    let folder = |path: &str, answered: bool| Json::Obj(vec![("root".into(), path.into()), ("answered".into(), answered.into())]);
    let mut own = said[0].1.clone();
    if let Json::Obj(fields) = &mut own {
        fields.retain(|(name, _)| name != "root" && name != "listed_at_start");
        fields.extend([("root".into(), r"D:\Retro-Recomp\ROMS".into()), ("listed_at_start".into(), true.into())]);
    }
    said.extend([("own".into(), own), ("other".into(), folder(r"\\nas\Games\Old consoles", true)), ("silent".into(), folder(r"\\nas\Games\Old consoles", false))]);
    Json::Obj(said)
}

/// Where the converter says the Android app is, or will be.
const APP: &str = r#"{"available":true,"here":false,"file":"C:\\Program Files\\Retro-Recomp\\datas\\android-app\\Retro-Recomp-Android-beta.apk","bytes":1787036}"#;

const LANGUAGES: [(&str, &str); 8] = [("en", "English"), ("fr", "Français"), ("it", "Italiano"), ("es", "Español"), ("de", "Deutsch"), ("zh", "中文（简体）"), ("ja", "日本語"), ("ru", "Русский")];

fn window(root: &Path, language: &str, theme: &str, custom: (u32, u32), updated: bool, phone: bool) -> Option<App> {
    let mut app = App::for_tests()?;
    let ui = &mut app.ui;
    ui.failure = None;
    ui.strings = Strings::of_repository(language);
    ui.log_strings = Strings::of_repository("en");
    (ui.language, ui.ready, ui.version, ui.platform) = (language.into(), true, "1.20.0".into(), "Windows version".into());
    ui.languages = LANGUAGES.map(|(code, name)| (code.to_string(), name.to_string())).to_vec();
    ui.system_mode = "auto".into();
    (ui.theme, ui.pal) = (theme.into(), Palette::of(theme, Some(custom)));
    let picture = |name: &str| std::fs::read(root.join("assets").join(name)).ok().and_then(|file| crate::png::decode(&file));
    (ui.logo, ui.discord, ui.trophy) = (picture("Retro-Recomp-mark.png"), picture("discord-symbol-white.png"), picture("board-trophy.png"));
    for (id, label) in [("md", "Mega Drive"), ("snes", "Super Nintendo"), ("nes", "NES"), ("sms", "Master System"), ("pce", "PC Engine")] {
        ui.system_order.push(id.into());
        ui.systems.insert(id.into(), System { id: id.into(), label: label.into(), name: label.into(), session: true, ..Default::default() });
    }
    if updated {
        let games = [("Sonic the Hedgehog 2", "md", "created"), ("Streets of Rage 2", "md", "created"), ("Chrono Trigger", "snes", "waiting"), ("Super Metroid", "snes", "waiting"),
                     ("Mega Man 2", "nes", "waiting"), ("Wonder Boy", "sms", "waiting"), ("R-Type", "pce", "waiting")];
        ui.queue.rows = games.iter().map(|(title, system, status)| Row::from_json(&Json::parse(&format!(
            r#"{{"key":"{title}","title":"{title}","system":"{system}","status":"{status}","size":1048576}}"#)).unwrap())).collect();
        for line in ["Retro-Recomp 1.20.0", "Data folder tidied: 39 files moved into settings and online.", "7 games of the last session are back in the list."] {
            ui.log.push(line);
        }
    }
    ui.set_status("ready", Vec::new());
    ui.phone.app = phone.then(AppFile::published);
    app.text = Some(crate::text::Text::load(&root.join("assets"), language == "zh").unwrap());
    app.setup_open(updated.then(|| "1.20.0".to_string()), false);
    setup(&mut app).pc = language.into();
    setup(&mut app).colours = [hex(custom.0), hex(custom.1)];
    Some(app)
}

fn setup(app: &mut App) -> &mut Setup {
    match app.ui.extras.panels.last_mut() {
        Some(Panel::Setup(setup)) => setup,
        _ => panic!("the panels"),
    }
}

fn paint(app: &mut App, size: (i32, i32), scale: f32) -> Vec<u32> {
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let mut text = app.text.take().unwrap();
    app.layout = crate::view::layout(&app.ui, &mut text, Scale(scale), size);
    let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
    app.ui.dress(&mut canvas);
    let (mut icons, pal) = (crate::icons::Icons::default(), app.ui.pal);
    crate::view::paint(&mut app.ui, &app.layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) });
    app.text = Some(text);
    pixels
}

/// An answer about the BIOS: `more` fields, then the machines.
fn machines(said: &Json, held: &str, more: &str) -> Json {
    Json::parse(&format!(r#"{{{more}"machines":{}}}"#, said.get(held))).unwrap()
}

/// A panel in one of its states, reached by the answers the converter gives.
fn scene(app: &mut App, said: &Json, name: &str) {
    app.extra_answer(XPending::SetupBios, &machines(said, "bios", ""), None);
    let step = match name.as_bytes()[0] { b'2' => COLOURS, b's' => STYLE, b'3' => ROMS, b'4' => BIOS, b'p' => PHONE, b'1' => 0, _ => panic!("{name}") };
    setup(app).go(step);
    let roms = match name { "3-roms" | "3-roms-note-later" | "3-roms-note-one" => None, "3-roms-chosen-other" => Some("other"), "3-roms-silent" => Some("silent"), "3-roms-own" => Some("own"), _ => Some("roms") };
    if let Some(roms) = roms {
        let number = app.ui.extras.setup_roms;
        app.extra_answer(XPending::SetupRoms(number), said.get(roms), None);
    }
    let done = |found: usize, already: usize, choose: usize, limited: usize| machines(said, if found > 0 { "found" } else { "bios" },
        &format!(r#""found":{found},"already":{already},"choose":{choose},"limited":{limited},"#));
    let search = |app: &mut App, result: Json| {
        app.setup_act(SAct::BiosSearch);
        app.setup_progress(1284);
        if !result.is_null() {
            let asked = app.ui.extras.setup_search;
            app.extra_answer(XPending::SetupSearch(asked), &result, None);
        }
    };
    let copied = |failed: usize| machines(said, "found", &format!(r#""copied":16,"failed":{failed},"#));
    match name {
        "phone" => app.phone_answer(PPending::App, &Json::parse(APP).unwrap(), None),
        "phone-getting" | "phone-there" | "phone-failed" => {
            app.phone_answer(PPending::App, &Json::parse(APP).unwrap(), None);
            app.setup_act(SAct::PhoneGet);
            let number = app.ui.phone.app_asked;
            app.phone_event("phone_app", &Json::parse(&format!(r#"{{"number":{number},"done":1140000,"total":1787036}}"#)).unwrap());
            let said = match name { "phone-there" => APP, "phone-failed" => r#"{"said":"setup_phone_failed"}"#, _ => return };
            app.phone_answer(PPending::AppGet(number), &Json::parse(said).unwrap(), None);
        }
        "3-roms-looking" => setup(app).looking = Some(r"\\nas\Games\Old consoles".into()),
        "4-bios-no-folder" => setup(app).bios.folder = None,
        "4-bios-searching" => search(app, Json::Null),
        "4-bios-found" => search(app, done(16, 0, 0, 0)),
        "4-bios-found-some" => search(app, done(16, 0, 2, 0)),
        "4-bios-none" => search(app, done(0, 0, 0, 0)),
        "4-bios-nothing-new" => search(app, done(0, 5, 0, 0)),
        "4-bios-choose" => search(app, done(0, 5, 2, 0)),
        "4-bios-limited" => search(app, done(0, 0, 0, 100_000)),
        "4-bios-search-failed" => {
            search(app, Json::Null);
            let asked = app.ui.extras.setup_search;
            app.extra_answer(XPending::SetupSearch(asked), &Json::Null, Some("gone".into()));
        }
        "4-bios-copy-failed" => {
            search(app, done(16, 0, 0, 0));
            app.extra_answer(XPending::SetupCopy, &Json::Null, Some("disk full".into()));
        }
        "4-bios-copying" => {
            search(app, done(16, 0, 0, 0));
            app.setup_act(SAct::BiosCopy);
        }
        "4-bios-copied" | "4-bios-failed" => {
            search(app, done(16, 0, 0, 0));
            app.extra_answer(XPending::SetupCopy, &copied(usize::from(name == "4-bios-failed")), None);
        }
        _ => {}
    }
    setup(app).note = [("note-later", "setup_drop_later"), ("note-one", "setup_drop_one"), ("note-step", "setup_drop_step"), ("note-busy", "setup_drop_busy")].iter()
        .find(|(end, _)| name.ends_with(end)).map(|(_, words)| *words);
}

const OWN: (u32, u32) = (0x1b2430, 0x5ad1c4);

#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn first_start_pictures() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let only = std::env::var("RETRO_RECOMP_PREVIEW_ONLY").unwrap_or_default();
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let said = answers(&language);
    let (first, least, twice) = ((1120, 940, 1.0f32), (1060, 530, 1.0), (2120, 1060, 2.0));
    let start = crate::theme::CUSTOM_START;
    // the picture's name, the panel's state, the window, the theme, its two colours, after an update
    let scenes: [(&str, &str, (i32, i32, f32), &str, (u32, u32), bool); 42] = [
        ("1-language", "1-language", first, "retro", start, false), ("2-colours", "2-colours", first, "retro", start, false),
        ("2-colours-my-own", "2-colours", first, CUSTOM, OWN, false), ("2-colours-light", "2-colours", first, "daylight", start, false),
        ("2-style", "style", first, "retro", start, false), ("2-style-my-own", "style", first, CUSTOM, OWN, false), ("2-style-light", "style", first, "daylight", start, false),
        ("3-roms", "3-roms", first, "retro", start, false), ("3-roms-chosen", "3-roms-chosen", first, "retro", start, false),
        ("3-roms-chosen-other", "3-roms-chosen-other", first, "retro", start, false), ("3-roms-silent", "3-roms-silent", first, "retro", start, false),
        ("3-roms-own", "3-roms-own", first, "retro", start, false), ("3-roms-two-folders", "3-roms-note-one", first, "retro", start, false), ("4-bios", "4-bios", first, "retro", start, false),
        ("4-bios-no-folder", "4-bios-no-folder", first, "retro", start, false), ("4-bios-searching", "4-bios-searching", first, "retro", start, false),
        ("4-bios-found", "4-bios-found", first, "retro", start, false), ("4-bios-none", "4-bios-none", first, "retro", start, false),
        ("4-bios-nothing-new", "4-bios-nothing-new", first, "retro", start, false), ("4-bios-choose", "4-bios-choose", first, "retro", start, false),
        ("4-bios-failed", "4-bios-search-failed", first, "retro", start, false),
        ("4-bios-copied", "4-bios-copied", first, "retro", start, false), ("5-after-an-update", "1-language", first, "retro", start, true),
        ("5-after-an-update-colours", "2-colours", first, "ocean", start, true), ("6-small-window", "3-roms-chosen", least, "retro", start, false),
        ("6-small-window-my-own", "2-colours", least, CUSTOM, OWN, false), ("6-small-window-style", "style", least, "retro", start, true),
        ("6-small-window-style-200", "style", twice, "retro", start, false), ("6-small-window-200", "4-bios", twice, "retro", start, false),
        ("6-keyboard", "1-language", least, "retro", start, false), ("6-upright", "4-bios-found", (554, 980, 1.0), "retro", start, false),
        // where the Android app can be had
        ("7-first", "1-language", first, "retro", start, false), ("7-phone-before", "phone", first, "retro", start, false), ("7-phone-getting", "phone-getting", first, "retro", start, false),
        ("7-phone-there", "phone-there", first, "retro", start, false), ("7-phone-failed", "phone-failed", first, "retro", start, false),
        ("7-small-window-after-an-update", "phone-there", least, "retro", start, true), ("7-bios", "4-bios", first, "retro", start, false),
        ("7-phone-before-light", "phone", first, "daylight", start, false), ("7-phone-there-light", "phone-there", first, "daylight", start, false),
        ("7-phone-before-least", "phone", least, "retro", start, false), ("7-phone-before-200", "phone", twice, "retro", start, false),
    ];
    for (name, state, (width, height, scale), theme, custom, updated) in scenes {
        if !name.starts_with(&only) {
            continue;
        }
        let Some(mut app) = window(&root, &language, theme, custom, updated, name.starts_with('7')) else { return };
        scene(&mut app, &said, state);
        paint(&mut app, (width, height), scale);        // the places a key goes to are those of the last drawing
        if name == "6-keyboard" {
            for key in [winit::keyboard::NamedKey::Tab, winit::keyboard::NamedKey::ArrowRight] {
                app.setup_key(&winit::keyboard::Key::Named(key), None, false);
            }
        }
        let pixels = paint(&mut app, (width, height), scale);
        let mut file = std::fs::File::create(folder.join(format!("{name}.ppm"))).unwrap();
        write!(file, "P6\n{width} {height}\n255\n").unwrap();
        file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
    }
}

/// Every panel in every state, the eight languages, the least window at 100, 125 and 200 %: no word is cut, nothing leaves the card, no two
/// places to press share a pixel. The machines' names among them: a tick has its own room. Laid out as it is drawn, without the pixels.
#[test]
fn first_start_fits_in_every_language() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let mut wrong = Vec::new();
    for (language, _) in LANGUAGES {
        let mut said = answers(language);
        // a list half as long again as today's: it is set closer
        let long: Vec<Json> = (0..16).map(|at| vec![Json::from("Game Boy Advance"), (at % 2 == 0).into()].into()).collect();
        if let Json::Obj(fields) = &mut said {
            fields.push(("long".into(), Json::Obj(vec![("own".into(), long.clone().into()), ("some".into(), long[..12].to_vec().into())])));
        }
        let Some(mut app) = window(&root, language, "retro", OWN, false, false) else { return };
        app.ui.logo = None;             // no word in it, and its size is made again at each scale
        // a new player and one after an update, with and without the Android app: six panels, or five
        // each in both of the window's styles: the card is the same, its words are not written alike
        for (updated, phone, style) in [(false, false, 0), (true, false, 1), (false, true, 1), (true, true, 0), (false, true, 0), (false, false, 1)] {
            app.ui.phone.app = phone.then(AppFile::published);
            app.ui.style = WindowStyle::ALL[style];
            app.ui.theme = if updated { CUSTOM } else { "retro" }.into();
            for state in ["1-language", "2-colours", "style", "style-note-step", "3-roms", "3-roms-chosen", "3-roms-chosen-other", "3-roms-silent", "3-roms-own", "3-roms-looking", "4-bios", "4-bios-no-folder",
                          "4-bios-searching", "4-bios-found", "4-bios-found-some", "4-bios-none", "4-bios-nothing-new", "4-bios-choose", "4-bios-limited", "4-bios-search-failed",
                          "4-bios-copy-failed", "4-bios-copying", "4-bios-copied", "4-bios-failed", "4-bios-long",
                          "1-note-step", "2-note-step", "3-roms-note-later", "3-roms-note-one", "4-bios-note-one", "4-bios-note-later", "4-bios-note-busy",
                          "phone", "phone-getting", "phone-there", "phone-failed", "phone-note-step", "phone-note-later"] {
                if !phone && state.starts_with("phone") {
                    continue;
                }
                app.ui.extras.panels.clear();
                app.setup_open(updated.then(|| "1.20.0".to_string()), false);
                setup(&mut app).pc = language.into();
                scene(&mut app, &said, state);
                if state == "4-bios-long" {
                    app.extra_answer(XPending::SetupBios, &machines(&said, "long", ""), None);
                }
                for (width, height, scale) in [(1060, 530, 1.0f32), (1325, 663, 1.25), (1590, 795, 1.5), (2120, 1060, 2.0)] {
                    // the panel alone: the window under it says nothing here
                    let Some(Panel::Setup(mut panel)) = app.ui.extras.panels.pop() else { panic!("the panels") };
                    panel.cut.clear();
                    let (mut text, mut icons, pal) = (app.text.take().unwrap(), crate::icons::Icons::default(), app.ui.pal);
                    let mut canvas = Canvas { pixels: &mut [], width, clip: crate::gfx::Rect::default(), corners: app.ui.drawn_corners(), lit: 1.0, modern: app.ui.modern() };
                    panel.paint(&mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) }, (width, height), &app.ui);
                    app.text = Some(text);
                    let whose = format!("{language} {state} {width}x{height}{}", if updated { ", updated" } else { "" });
                    let whose = if phone { format!("{whose}, six panels") } else { whose };
                    wrong.extend(panel.cut.iter().map(|words| format!("{whose}: « {words} »")));
                    let places = panel.places();
                    assert!(!places.is_empty() || state == "4-bios-copying", "{whose}: nothing to press");
                    for (at, (act, rect)) in places.iter().enumerate() {
                        if rect.intersect(panel.hits.card) != *rect {
                            wrong.push(format!("{whose}: {act:?} leaves the card"));
                        }
                        wrong.extend(places[at + 1..].iter().filter(|(_, other)| !rect.intersect(*other).is_empty()).map(|(other, _)| format!("{whose}: {act:?} over {other:?}")));
                    }
                    app.ui.extras.panels.push(Panel::Setup(panel));
                }
            }
        }
    }
    wrong.sort();
    wrong.dedup();
    assert!(wrong.is_empty(), "{} places:\n{}", wrong.len(), wrong.join("\n"));
}
