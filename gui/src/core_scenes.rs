//! The pictures of a machine's « Core » (« Automatic », its list and its tooltip) and of « Reconvert with… » (the menu and the card), drawn by the
//! window itself from what the converter answers, the PlayStation's core in development included, as a developer sees it:
//! RETRO_RECOMP_PREVIEW=<folder> cargo test core_pictures -- --ignored (RETRO_RECOMP_PREVIEW_LANGUAGE; Python runs). The « Core » column of Compiled
//! Games is core_column_pictures.

use crate::app::{Action, App, Pending};
use crate::games_app::{GAct, GPending};
use crate::gfx::Canvas;
use crate::json::Json;
use crate::options::{Kind, Part, Pick, PANEL};
use crate::overlay::{Dropdown, Item, Overlay};
use crate::paint::{Paint, Scale};
use std::path::{Path, PathBuf};

/// The converter's own answers: `options`, and the menu of a game of each core.
const ANSWERS: &str = r#"
import dataclasses, json, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
from retrorecomp import machine_cores, psxr_engine
from retrorecomp.compiled_games import Game
from retrorecomp.i18n import tr
from retrorecomp.ui_bridge import Bridge, interface_strings
from retrorecomp.ui_bridge_games import GamesServices
class Channel:
    def event(self, *a, **k): pass
psxr_engine.offered = lambda: True
bridge = Bridge(Channel()); bridge.language = sys.argv[1]
menus = {}
with tempfile.TemporaryDirectory() as folder:
    for system in (*machine_cores.CORES, 'psx'):
        name = f"{system}-open" if f"{system}/beetle" in menus else system      # the day its flag falls
        if name != system:
            cores = machine_cores.CORES[system]
            machine_cores.CORES[system] = tuple(dataclasses.replace(core, developer_only=False, carry_saves='x:y' if core.own_saves else '') for core in cores)
        for core in machine_cores.offered(system):
            report = Path(folder) / 'conversion-report.json'; report.write_text(json.dumps({'core': core.id}))
            game = Game(str(Path(folder) / 'Game.exe'), system, 'a' * 64, 'Game', str(report))
            menus[f'{name}/{core.id}'] = {'custom_hint': None, 'cores': GamesServices.other_cores(bridge, game)}
print(json.dumps({'strings': interface_strings(sys.argv[1]), 'options': bridge.op_options(), 'menus': menus}))
"#;
/// (the pictures' name, the machine, its name, the game, the core it was made with, its row's words, a word of its card)
const SCENES: [(&str, &str, &str, &str, &str, &str, &str); 7] = [
    ("amiga", "amiga", "Amiga 500", "Lotus 2", "chips", "RR-Chips", r#"{"release":"1991","developer":"Magnetic Fields","publisher":"Gremlin","genre":"Racing","players":"1-2"}"#),
    ("amiga-back", "amiga", "Amiga 500", "Lotus 2", "vamiga", "", r#"{"release":"1991","developer":"Magnetic Fields","publisher":"Gremlin","genre":"Racing","players":"1-2"}"#),
    ("playstation", "psx", "PlayStation", "Ape Escape", "beetle", "", r#"{"release":"1999","developer":"SCE Japan Studio","publisher":"Sony","genre":"Platform","players":"1-2"}"#),
    ("playstation-open", "psx", "PlayStation", "Ape Escape", "beetle", "", r#"{"release":"1999","developer":"SCE Japan Studio","publisher":"Sony","genre":"Platform","players":"1-2"}"#),
    ("playstation-back", "psx", "PlayStation", "Ape Escape", "psxrecomp", "PSXRecomp", r#"{"release":"1999","developer":"SCE Japan Studio","publisher":"Sony","genre":"Platform","players":"1-2"}"#),
    ("sms", "sms", "Master System", "Wonder Boy", "banked", "", r#"{"release":"1987","developer":"Escape","publisher":"Sega","genre":"Platform","players":"1"}"#),
    ("sms-back", "sms", "Master System", "Wonder Boy", "functions", "Functions", r#"{"release":"1987","developer":"Escape","publisher":"Sega","genre":"Platform","players":"1"}"#),
];

fn answers(root: &Path, language: &str) -> Json {
    let output = crate::process::command(if cfg!(windows) { "python" } else { "python3" }).args(["-B", "-c", ANSWERS, language]).current_dir(root)
        .env("RETRO_RECOMP_DATA_DIR", std::env::temp_dir().join("retro-recomp-preview-data")).output().unwrap();
    Json::parse(String::from_utf8_lossy(&output.stdout).trim()).unwrap_or_else(|| panic!("{}", String::from_utf8_lossy(&output.stderr)))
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

#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn core_pictures() {
    use std::io::Write;
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let said = answers(&root, &language);
    for &(suffix, size, scale) in &[("", (1120, 940), 1.0f32), ("-least", (1060, 530), 1.0), ("-2x", (2240, 1880), 2.0)] {
        for (name, system, machine, title, made, row, details) in SCENES {
            for part in ["list", "tip", "menu", "card"] {
                let options = matches!(part, "list" | "tip");
                if options && name.contains('-') {
                    continue;
                }
                let Some(mut app) = App::for_tests() else { return };
                app.ui.failure = None;
                app.text = Some(crate::text::Text::load(&root.join("assets"), false).unwrap());
                app.ui.strings.set(said.get("strings").obj().iter().map(|(key, value)| (key.clone(), value.str().to_string())).collect());
                (app.ui.language, app.ui.ready, app.ui.games.loaded, app.ui.extras.tools_ready) = (language.clone(), true, true, true);
                (app.ui.version, app.ui.platform) = ("1.20.0".into(), "Windows version".into());
                for (id, name) in [(system, machine), ("nes", "NES")] {
                    app.ui.systems.insert(id.into(), crate::model::System { id: id.into(), label: name.into(), name: name.into(), session: true, ..Default::default() });
                    app.ui.system_order.push(id.into());
                }
                app.ui.games.open = !options;
                let list = [(title, system, row), ("Zelda", "nes", ""), ("Metroid", "nes", "")].map(|(title, system, core)| format!(
                    r#"{{"key":"{title}","title":"{title}","system":"{system}","level":"thorough","status":"no_hints","version":"1.20.0","identity":"{title}","core":"{core}","executable":"D:\\Games\\{title}.exe"}}"#));
                app.games_answer(GPending::Games, &Json::parse(&format!(r#"{{"games":[{}],"unidentified":[],"rebuilt":0}}"#, list.join(","))).unwrap(), None);
                if options {
                    app.ui.system_mode = system.into();
                    app.options_answer(Pending::Options, said.get("options"), None);
                    app.ui.options.show(Part::Machines);
                    paint(&mut app, size, scale);
                    let key = format!("{system}_core");
                    let widget = app.layout.options.as_ref().unwrap().columns[PANEL].widgets.iter().find(|widget| {
                        matches!(&widget.kind, Kind::Choice { pick: Pick::Value(name, _), .. } if *name == key)
                    }).unwrap().clone();
                    let Kind::Choice { entries, chosen, .. } = widget.kind else { unreachable!() };
                    if part == "list" {
                        app.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(widget.rect, entries, chosen, Action::OptionPicked)));
                    } else {
                        app.ui.tooltip = widget.tip.map(|tip| (tip, (widget.rect.x + widget.rect.w / 2, widget.rect.bottom() - 6)));
                        assert!(app.ui.tooltip.is_some());
                    }
                } else {
                    app.ui.games.selected = std::collections::HashSet::from([title.to_string()]);
                    app.ui.games.card.key = Some(title.into());
                    app.ui.games.card.metadata = Json::parse(details).unwrap();
                    let info = said.get("menus").get(&format!("{system}{}/{made}", if name.ends_with("-open") { "-open" } else { "" })).clone();
                    app.open_games_menu(((330.0 * scale) as i32, (if size.1 < 600 { 40.0 } else { 250.0 } * scale) as i32), Some((title.into(), info)));
                    if part == "card" {
                        let Some(Overlay::Menu(menu)) = app.ui.overlay.take() else { panic!("the menu") };
                        let act = menu.items.into_iter().find_map(|item| match item {
                            Item::Command { action: Action::Games(act @ GAct::ReconvertWith(..)), .. } => Some(act),
                            _ => None,
                        }).expect("its row");
                        app.games_act(act);
                    }
                }
                let pixels = paint(&mut app, size, scale);
                let mut file = std::fs::File::create(folder.join(format!("{name}-{part}{suffix}-{language}.ppm"))).unwrap();
                write!(file, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
                file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
            }
        }
    }
}

/// What the card says of the four games shown on it.
const CARDS: [&str; 4] = [r#"{"release":"1991","developer":"Capcom","publisher":"Capcom","genre":"Fighting","players":"1-2"}"#,
                          r#"{"release":"1991","developer":"Magnetic Fields","publisher":"Gremlin","genre":"Racing","players":"1-2"}"#,
                          r#"{"release":"1994","developer":"Sculptured Software","publisher":"Acclaim","genre":"Fighting","players":"1-2"}"#,
                          r#"{"release":"1989","developer":"Sega","publisher":"Sega","genre":"Beat 'em up","players":"1-2"}"#];

/// The « Core » column of Compiled Games in both styles: games of machines with a choice of core and of others, and the card with the tooltip of its line.
#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn core_column_pictures() {
    use std::io::Write;
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let mut text = crate::text::Text::load(&root.join("assets"), language == "zh").unwrap();
    let mut icons = crate::icons::Icons::default();
    // (title, machine, the core of its row by its place among the machine's, level, state, hints, favourite)
    let games = [("Alex Kidd in Miracle World", "sms", 0, "thorough", "covered", 3, true), ("Ape Escape", "psx", 0, "standard", "no_hints", 0, false),
                 ("Bomb Jack", "cpc", 0, "standard", "no_hints", 0, false), ("Chase H.Q.", "sms", 1, "standard", "no_hints", 0, false),
                 ("Defender of the Crown II", "cdtv", 1, "standard", "no_hints", 0, false), ("Doom", "s32x", 0, "standard", "no_hints", 0, false),
                 ("Golden Axe", "sys16", 0, "extended", "no_hints", 0, false), ("Lotus Turbo Challenge 2", "amiga", 1, "thorough", "no_hints", 0, true),
                 ("Metal Slug", "ng", 0, "thorough", "covered", 2, true), ("Mortal Kombat II", "snes", 0, "extended", "no_hints", 0, false),
                 ("Simon the Sorcerer", "cd32", 0, "standard", "no_hints", 0, false), ("Sonic Chaos", "gg", 0, "extended", "new_hints", 5, false),
                 ("Sonic the Hedgehog", "md", 0, "thorough", "covered", 2, true), ("Street Fighter II", "cps1", 0, "thorough", "no_hints", 0, true),
                 ("Super Mario 64", "n64", 0, "standard", "no_hints", 0, false), ("Super Mario Bros. 3", "nes", 0, "extended", "no_hints", 0, false),
                 ("Tetris", "gb", 0, "thorough", "no_hints", 0, false), ("The Legend of Zelda: A Link to the Past", "snes", 0, "standard", "no_hints", 0, false),
                 ("WipEout 2097", "psx", 1, "standard", "no_hints", 0, false), ("Xevious", "atarist", 0, "standard", "no_hints", 0, false)];
    for (style, retro) in [("modern", false), ("retro", true)] {
        let mut ui = crate::app::preview::modern_scenes::modern(&root, &language);
        if retro {
            ui.style = crate::theme::WindowStyle::default();
            ui.pal = crate::app::Ui::new().pal;
        }
        ui.games.list = games.iter().enumerate().map(|(index, &(title, system, core, level, status, hints, favorite))| crate::games::Game {
            key: format!("/games/{index}"), executable: format!(r"D:\Games\{title}.exe"), system: system.into(), identity: format!("{index:064}"), title: title.into(), real_title: title.into(),
            level: level.into(), version: "1.20.0".into(), status: status.into(), hints, favorite, core: ui.systems[system].cores[core].name.clone(), target: "Windows".into(), modified: index as i64, ..Default::default()
        }).collect();
        (ui.games.open, ui.games.loaded) = (true, true);
        let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
        ui.games.refilter(strings, systems, order);
        for (name, size, chosen) in [("usual", if retro { (1120, 940) } else { (1500, 950) }, 13), ("1120", (1120, 940), 13), ("760", (760, 940), 13), ("560", (560, 940), 13), ("least", (1060, 530), 13),
                                     ("wide", (1920, 1030), 13), ("tip-arcade", (1120, 940), 13), ("tip-amiga", (1120, 940), 7), ("tip-560", (560, 940), 6), ("card-other", (1120, 940), 9), ("menu", (1120, 940), 13)] {
            (ui.overlay, ui.tooltip, ui.hover) = (None, None, None);
            ui.games.selected = [format!("/games/{chosen}")].into();
            ui.games.card.key = Some(format!("/games/{chosen}"));
            ui.games.card.metadata = Json::parse(CARDS[usize::from(chosen == 7) + 2 * usize::from(chosen == 9) + 3 * usize::from(chosen == 6)]).unwrap();
            if name == "menu" {
                let heading = crate::view::layout(&ui, &mut text, Scale(1.0), size).games.unwrap().heading;
                ui.overlay = Some(Overlay::Menu(crate::overlay::Menu::new((heading.x + 330, heading.y + 14), crate::columns::menu_items(&ui, true))));
            }
            if name.starts_with("tip") {
                // drawn once for the place of the line, then with the pointer on it
                crate::app::preview::modern_scenes::draw(&mut ui, &mut text, &mut icons, size, 1.0);
                let at = ui.games.card.core_at;
                assert!(!at.is_empty(), "{style} {name}");
                ui.hover = Some(crate::view::Target::CardCore);
                ui.tooltip = ui.tooltip_for(crate::view::Target::CardCore).map(|tip| (tip, (at.x + at.w / 2, at.y + at.h / 2)));
            }
            let pixels = crate::app::preview::modern_scenes::draw(&mut ui, &mut text, &mut icons, size, 1.0);
            let mut file = std::io::BufWriter::new(std::fs::File::create(folder.join(format!("{style}-{name}-{language}.ppm"))).unwrap());
            write!(file, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
            file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
        }
    }
}
