//! The pictures of a scan of Compiled Games (scan.rs) in both styles, list and front-end: RETRO_RECOMP_PREVIEW=<folder> cargo test scan_pictures -- --ignored
//! (RETRO_RECOMP_PREVIEW_LANGUAGE; Python runs).

use crate::app::preview::modern_scenes::{draw, front, front_laid, modern};
use crate::app::Ui;
use crate::json::Json;
use crate::scan::{Scan, What};
use crate::view::{Btn, Target};
use std::path::{Path, PathBuf};

const GAMES: [&str; 20] = ["Ape Escape", "Castlevania - Symphony of the Night", "Chrono Cross", "Colin McRae Rally 2.0", "Crash Bandicoot", "Dino Crisis", "Final Fantasy VII", "G-Police", "Gran Turismo 2", "Klonoa",
                           "MediEvil", "Metal Gear Solid", "Oddworld - Abe's Oddysee", "PaRappa the Rapper", "Parasite Eve", "R-Type Delta", "Ridge Racer", "Soul Blade", "Tekken 3", "WipEout 2097"];

fn list(ui: &mut Ui, picked: bool) {
    let game = |index: usize, title: &str, system: &str| crate::games::Game {
        key: format!("/{system}/{index}"), executable: format!(r"D:\Games\{}\{title}.exe", ui.systems[system].label), system: system.into(), identity: format!("{index:064}"), title: title.into(), real_title: title.into(), level: "standard".into(),
        version: "1.20.0".into(), status: "no_hints".into(), core: ui.systems[system].cores.last().map(|core| core.name.clone()).unwrap_or_default(), target: "Windows".into(), ..Default::default()
    };
    let mut games: Vec<_> = GAMES.iter().enumerate().map(|(index, title)| game(index, title, "psx")).collect();
    for (system, count) in [("sms", 34), ("md", 61), ("snes", 48), ("nes", 27), ("gb", 40), ("amiga", 15), ("n64", 9)] {
        games.extend((0..count).map(|index| game(index, &format!("Game {}", index + 1), system)));
    }
    ui.games.list = games;
    (ui.games.open, ui.games.loaded) = (true, true);
    ui.games.console = if picked { ui.system_order.iter().position(|id| id == "psx").unwrap() + 1 } else { 0 };
    ui.games.selected = ["/psx/16".to_string()].into();
    ui.games.card.key = Some("/psx/16".into());
    ui.games.card.metadata = Json::parse(r#"{"release":"1994","developer":"Namco","publisher":"Sony","genre":"Racing","players":"1"}"#).unwrap();
    let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
    ui.games.refilter(strings, systems, order);
}

fn told(what: What, events: &[&str]) -> Option<Scan> {
    let mut scan = Scan { since: None, ..Scan::begun(what) };
    for event in events {
        let event = Json::parse(event).unwrap();
        if event.get("summary").is_null() { scan.told(&event) } else { scan.ended(&event) }
    }
    Some(scan)
}

const RUNS: &str = r#"{"folder":1,"folders":2,"done":14,"total":22,"count":13,"new":1,"machine":"psx","place":"D:\\Games\\PlayStation\\Ridge Racer.exe"}"#;
const RUNS_ALL: &str = r#"{"folder":9,"folders":31,"done":148,"total":412,"count":141,"new":1,"machine":"psx","place":"D:\\Games\\PlayStation\\Ridge Racer.exe"}"#;
const ENDS: &str = r#"{"summary":{"added":1,"same":19,"removed":0,"unknown":[]}}"#;
const ENDS_UNKNOWN: &str = r#"{"summary":{"added":1,"same":19,"removed":0,"unknown":[{"name":"ePSXe.exe","why":"not_ours"},{"name":"Tekken 3 old.exe","why":"no_identity"}]}}"#;

#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn scan_pictures() {
    use std::io::Write;
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let mut text = crate::text::Text::load(&root.join("assets"), language == "zh").unwrap();
    let mut icons = crate::icons::Icons::default();
    let only = std::env::var("RETRO_RECOMP_PREVIEW_ONLY").unwrap_or_default();
    let psx = || What::Machines(vec!["psx".into()]);
    for (style, retro) in [("modern", false), ("retro", true)] {
        let large = if retro { (1120, 940) } else { (1500, 950) };
        for (name, size) in [("1-button", large), ("2-running", large), ("3-end", large), ("3-end-unknown", large), ("2-running-all", large), ("2-counting", large), ("1-button-all-systems", large), ("2-running-1120", (1120, 940)),
                             ("3-end-unknown-1120", (1120, 940)), ("2-running-560", (560, 940)), ("5-stop-and-state", large), ("3-end-unknown-560", (560, 940)), ("6-away", large), ("6-away-1120", (1120, 940)), ("6-away-560", (560, 940)), ("5-stop-1120", (1120, 940)), ("5-stop-560", (560, 940)), ("2-running-least", (1060, 530)),
                             ("4-front-end-running", large), ("4-front-end-end", large), ("4-front-end-button", large)] {
            if !only.is_empty() && !only.split(',').any(|start| name.starts_with(start)) {
                continue;
            }
            let mut ui = modern(&root, &language);
            let wall = name.starts_with('4');
            if wall {
                front(&mut ui, &root, "wall");
                let shelf = ui.wall.shelves.iter().position(|shelf| shelf.id == "sms").unwrap();
                ui.wall.shelf = shelf;
            } else {
                list(&mut ui, !name.contains("all"));
                ui.converting = false;
            }
            if retro {
                ui.style = crate::theme::WindowStyle::default();
                ui.pal = Ui::new().pal;
            }
            let sms = || What::Machines(vec!["sms".into()]);
            ui.games.scan = match name {
                "1-button" | "1-button-all-systems" | "4-front-end-button" => None,
                "2-counting" => told(psx(), &[r#"{"counting":true,"folders":12}"#]),
                "2-running-all" => told(What::All, &[RUNS_ALL]),
                "4-front-end-running" => told(sms(), &[&RUNS.replace("psx", "sms")]),
                "4-front-end-end" => told(sms(), &[ENDS]),
                _ if name.starts_with(['2', '5']) => told(psx(), &[RUNS]),
                _ if name.starts_with('6') => told(psx(), &[r#"{"summary":{"added":0,"same":0,"missing":20,"away":["K:\\Retro-Recomp\\Games"],"unknown":[]}}"#]),
                _ if name.contains("unknown") => told(psx(), &[ENDS_UNKNOWN]),
                _ => told(psx(), &[ENDS]),
            };
            if name == "5-stop-and-state" {
                ui.games.working = true;
                let l = crate::view::layout(&ui, &mut text, crate::paint::Scale(1.0), size);
                let rect = l.buttons.iter().find(|(btn, _)| *btn == Btn::ScanGames).unwrap().1;
                ui.tooltip = ui.tooltip_for(Target::Button(Btn::ScanGames)).map(|tip| (tip, (rect.x + rect.w / 2, rect.bottom() - 6)));
            }
            ui.games.working = ui.games.scan.as_ref().is_some_and(|scan| scan.on);
            if wall {
                front_laid(&mut ui, &mut text, size, 1.0);
            }
            if name == "1-button" {
                let l = crate::view::layout(&ui, &mut text, crate::paint::Scale(1.0), size);
                let rect = l.buttons.iter().find(|(btn, _)| *btn == Btn::ScanGames).unwrap().1;
                ui.hover = Some(Target::Button(Btn::ScanGames));
                ui.tooltip = ui.tooltip_for(Target::Button(Btn::ScanGames)).map(|tip| (tip, (rect.x + rect.w / 2, rect.bottom() - 6)));
            }
            if name == "4-front-end-button" {
                let target = Target::Wall(crate::wall_draw::WHit::Tool(crate::wall_draw::Tool::Scan));
                let l = crate::view::layout(&ui, &mut text, crate::paint::Scale(1.0), size).wall.unwrap();
                let rect = l.tools.iter().find(|(tool, _)| *tool == crate::wall_draw::Tool::Scan).unwrap().1;
                ui.hover = Some(target);
                ui.tooltip = ui.tooltip_for(target).map(|tip| (tip, (rect.x, rect.bottom() - 6)));
            }
            let pixels = draw(&mut ui, &mut text, &mut icons, size, 1.0);
            let mut file = std::io::BufWriter::new(std::fs::File::create(folder.join(format!("{name}-{style}-{language}.ppm"))).unwrap());
            write!(file, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
            file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
        }
    }
}
