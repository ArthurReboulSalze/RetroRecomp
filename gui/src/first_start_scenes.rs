//! The pictures of the first start's panels (first_start.rs), from the window's own code and what the converter answers, over a window as a
//! player has it: empty the first time, with a queue after an update. RETRO_RECOMP_PREVIEW=<folder> cargo test first_start_pictures --
//! --ignored (RETRO_RECOMP_PREVIEW_ONLY=<start of a name>, RETRO_RECOMP_PREVIEW_LANGUAGE). And, for every language, that no word is cut.

use crate::app::App;
use crate::extras_app::{Panel, XPending};
use crate::first_start::{SAct, Setup, BIOS, COLOURS, ROMS};
use crate::gfx::Canvas;
use crate::i18n::Strings;
use crate::json::Json;
use crate::model::{Row, System};
use crate::paint::{Paint, Scale};
use crate::theme::{hex, Palette, CUSTOM};
use std::io::Write;
use std::path::{Path, PathBuf};

/// The converter's own words on an authored folder: Batocera's names for some machines, empty folders.
const ANSWERS: &str = r#"
import json, os, sys, tempfile
from pathlib import Path
from retrorecomp import first_start
from retrorecomp.rom_folder_map import table
language, answers = sys.argv[1], {}
some = ('md', 'snes', 'nes', 'sms', 'gg', 'gb', 'gba', 'psx', 'ng', 'pce', 'pcecd', 'cps1', 'amiga', 'msx', 'coleco', 'megacd', 'n64')
with tempfile.TemporaryDirectory() as place:
    roms, other = Path(place, 'roms'), Path(place, 'other')
    for name in {table()['machines'][system]['batocera'][0] for system in some}:
        (roms / name).mkdir(parents=True)
    Path(place, 'bios').mkdir(); (other / 'My games').mkdir(parents=True)
    names = first_start.subfolders(roms)
    saved = {'rom_root': str(roms), 'rom_model': first_start.recognise(names, roms)}
    answers['roms'] = {**first_start.rom_folder(saved, language), 'root': 'D:\\Batocera\\roms', 'bios': 'D:\\Batocera\\bios'}
    answers['other'] = {**first_start.rom_folder({'rom_root': str(other)}, language), 'root': '\\\\nas\\Games\\Old consoles'}
answers['silent'] = {'root': '\\\\nas\\Games\\Old consoles', 'answered': False, 'model': '', 'machines': [], 'bios': ''}
answers['own'] = {**answers['roms'], 'root': 'D:\\Retro-Recomp\\ROMS', 'listed_at_start': True}
held = {'coleco_bios', 'pcecd_system_card', 'megacd_bios', 'gba_bios', 'qsound_rom', 'c64_kernal', 'c64_basic', 'c64_chars', 'c64_drive', 'amiga_kickstart', 'a1200_kickstart', 'msx_bios'}
answers['bios'], answers['found'] = ({'machines': first_start.bios_machines(language, held)} for held in (set(), held))
sys.stdout.reconfigure(encoding='utf-8'); print(json.dumps(answers))
"#;

fn answers(root: &Path, language: &str) -> Json {
    let output = crate::process::command(if cfg!(windows) { "python" } else { "python3" }).args(["-B", "-c", ANSWERS, language]).current_dir(root)
        .env("RETRO_RECOMP_DATA_DIR", std::env::temp_dir().join("retro-recomp-preview-data")).output().unwrap();
    Json::parse(String::from_utf8_lossy(&output.stdout).trim()).unwrap_or_else(|| panic!("{}", String::from_utf8_lossy(&output.stderr)))
}

const LANGUAGES: [(&str, &str); 8] = [("en", "English"), ("fr", "Français"), ("it", "Italiano"), ("es", "Español"), ("de", "Deutsch"), ("zh", "中文（简体）"), ("ja", "日本語"), ("ru", "Русский")];

fn window(root: &Path, language: &str, theme: &str, custom: (u32, u32), updated: bool) -> Option<App> {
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
    canvas.corners = app.ui.corners;
    let (mut icons, pal) = (crate::icons::Icons::default(), app.ui.pal);
    crate::view::paint(&mut app.ui, &app.layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) });
    app.text = Some(text);
    pixels
}

/// A panel in one of its states, reached by the answers the converter gives.
fn scene(app: &mut App, said: &Json, name: &str) {
    let answer = |app: &mut App, pending: XPending, answer: &Json| app.extra_answer(pending, answer, None);
    answer(app, XPending::SetupBios, said.get("bios"));
    let step = match name.as_bytes()[0] { b'1' => 0, b'2' => COLOURS, b'3' => ROMS, b'4' => BIOS, _ => 0 };
    setup(app).go(step);
    let roms = match name { "3-roms" => None, "3-roms-chosen-other" => Some("other"), "3-roms-silent" => Some("silent"), "3-roms-own" => Some("own"), _ => Some("roms") };
    if let Some(roms) = roms {
        answer(app, XPending::SetupRoms, said.get(roms));
    }
    let done = |found: usize, already: usize| Json::parse(&format!(r#"{{"found":{found},"already":{already},"machines":{}}}"#, said.get(if found > 0 { "found" } else { "bios" }).get("machines"))).unwrap();
    let search = |app: &mut App, result: Json| {
        app.setup_act(SAct::BiosSearch);
        app.setup_progress(1284);
        if !result.is_null() {
            let asked = app.ui.extras.setup_search;
            app.extra_answer(XPending::SetupSearch(asked), &result, None);
        }
    };
    let copied = |failed: usize| Json::parse(&format!(r#"{{"copied":16,"failed":{failed},"machines":{}}}"#, said.get("found").get("machines"))).unwrap();
    match name {
        "3-roms-looking" => setup(app).looking = Some(r"\\nas\Games\Old consoles".into()),
        "4-bios-no-folder" => setup(app).bios.folder = None,
        "4-bios-searching" => search(app, Json::Null),
        "4-bios-found" => search(app, done(16, 0)),
        "4-bios-none" => search(app, done(0, 0)),
        "4-bios-nothing-new" => search(app, done(0, 5)),
        "4-bios-copying" => {
            search(app, done(16, 0));
            app.setup_act(SAct::BiosCopy);
        }
        "4-bios-copied" | "4-bios-failed" => {
            search(app, done(16, 0));
            app.extra_answer(XPending::SetupCopy, &copied(usize::from(name == "4-bios-failed")), None);
        }
        _ => {}
    }
}

const OWN: (u32, u32) = (0x1b2430, 0x5ad1c4);

#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn first_start_pictures() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let only = std::env::var("RETRO_RECOMP_PREVIEW_ONLY").unwrap_or_default();
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let said = answers(&root, &language);
    let (first, least, twice) = ((1120, 940, 1.0f32), (1060, 530, 1.0), (2120, 1060, 2.0));
    let start = crate::theme::CUSTOM_START;
    // the picture's name, the panel's state, the window, the theme, its two colours, after an update
    let scenes: [(&str, &str, (i32, i32, f32), &str, (u32, u32), bool); 22] = [
        ("1-language", "1-language", first, "retro", start, false), ("2-colours", "2-colours", first, "retro", start, false),
        ("2-colours-my-own", "2-colours", first, CUSTOM, OWN, false), ("2-colours-light", "2-colours", first, "daylight", start, false),
        ("3-roms", "3-roms", first, "retro", start, false), ("3-roms-chosen", "3-roms-chosen", first, "retro", start, false),
        ("3-roms-chosen-other", "3-roms-chosen-other", first, "retro", start, false), ("3-roms-silent", "3-roms-silent", first, "retro", start, false),
        ("3-roms-own", "3-roms-own", first, "retro", start, false), ("4-bios", "4-bios", first, "retro", start, false),
        ("4-bios-no-folder", "4-bios-no-folder", first, "retro", start, false), ("4-bios-searching", "4-bios-searching", first, "retro", start, false),
        ("4-bios-found", "4-bios-found", first, "retro", start, false), ("4-bios-none", "4-bios-none", first, "retro", start, false),
        ("4-bios-copied", "4-bios-copied", first, "retro", start, false), ("5-after-an-update", "1-language", first, "retro", start, true),
        ("5-after-an-update-colours", "2-colours", first, "ocean", start, true), ("6-small-window", "3-roms-chosen", least, "retro", start, false),
        ("6-small-window-my-own", "2-colours", least, CUSTOM, OWN, false), ("6-small-window-200", "4-bios", twice, "retro", start, false),
        ("6-keyboard", "1-language", least, "retro", start, false), ("6-upright", "4-bios-found", (554, 980, 1.0), "retro", start, false),
    ];
    for (name, state, (width, height, scale), theme, custom, updated) in scenes {
        if !name.starts_with(&only) {
            continue;
        }
        let Some(mut app) = window(&root, &language, theme, custom, updated) else { return };
        scene(&mut app, &said, state);
        paint(&mut app, (width, height), scale);        // the places a key goes to are those of the last drawing
        if name == "6-keyboard" {
            for key in [winit::keyboard::NamedKey::Tab, winit::keyboard::NamedKey::ArrowRight] {
                app.setup_key(&winit::keyboard::Key::Named(key), None);
            }
        }
        let pixels = paint(&mut app, (width, height), scale);
        let mut file = std::fs::File::create(folder.join(format!("{name}.ppm"))).unwrap();
        write!(file, "P6\n{width} {height}\n255\n").unwrap();
        file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
    }
}

/// Every panel in every state, the eight languages, the least window at 100, 125 and 200 %: no word is cut, nothing leaves the card, no two
/// places to press share a pixel. The machines' names among them: a tick has its own room.
#[test]
#[ignore = "asks the converter for its words (Python)"]
fn first_start_fits_in_every_language() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let mut wrong = Vec::new();
    for (language, _) in LANGUAGES {
        let said = answers(&root, language);
        for state in ["1-language", "2-colours", "3-roms", "3-roms-chosen", "3-roms-chosen-other", "3-roms-silent", "3-roms-own", "3-roms-looking", "4-bios", "4-bios-no-folder",
                      "4-bios-searching", "4-bios-found", "4-bios-none", "4-bios-nothing-new", "4-bios-copying", "4-bios-copied", "4-bios-failed"] {
            for (updated, theme) in [(false, "retro"), (true, CUSTOM)] {
                let Some(mut app) = window(&root, language, theme, OWN, updated) else { return };
                scene(&mut app, &said, state);
                for (width, height, scale) in [(1060, 530, 1.0f32), (1325, 663, 1.25), (2120, 1060, 2.0)] {
                    // the panel alone: the window under it says nothing here
                    let Some(Panel::Setup(mut panel)) = app.ui.extras.panels.pop() else { panic!("the panels") };
                    panel.cut.clear();
                    let (mut pixels, mut text, mut icons, pal) = (vec![0u32; (width * height) as usize], app.text.take().unwrap(), crate::icons::Icons::default(), app.ui.pal);
                    let mut canvas = Canvas::new(&mut pixels, width, height);
                    panel.paint(&mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) }, (width, height), &app.ui);
                    app.text = Some(text);
                    let whose = format!("{language} {state} {width}x{height}{}", if updated { ", updated" } else { "" });
                    wrong.extend(panel.cut.iter().map(|words| format!("{whose}: « {words} »")));
                    let places = panel.places();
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
