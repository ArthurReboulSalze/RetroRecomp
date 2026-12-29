//! The pictures of the first start's panels (first_start.rs), over a window as a player has it: empty the first time, with a queue after an
//! update. RETRO_RECOMP_PREVIEW=<folder> cargo test first_start_pictures -- --ignored (RETRO_RECOMP_PREVIEW_ONLY=<start of a name>).

use crate::app::Ui;
use crate::first_start::{Bios, Focus, Held, RomFolder, Search, Setup};
use crate::gfx::Canvas;
use crate::i18n::Strings;
use crate::model::{Row, System};
use crate::json::Json;
use crate::paint::{Paint, Scale};
use crate::theme::Palette;
use std::io::Write;
use std::path::{Path, PathBuf};

fn setup(step: usize) -> Setup {
    let strings = Strings::of_repository("en");
    let named = |names: &[&str]| names.iter().map(|name| (name.to_string(), Held::Unknown)).collect::<Vec<_>>();
    Setup {
        step, updated: None,
        languages: [("en", "English"), ("fr", "Français"), ("it", "Italiano"), ("es", "Español"), ("de", "Deutsch"), ("zh", "中文（简体）"), ("ja", "日本語"), ("ru", "Русский")]
            .map(|(code, name)| (code.to_string(), name.to_string())).to_vec(),
        language: "en".into(), detected: "en".into(), theme: "retro".into(), custom: crate::theme::CUSTOM_START,
        themes: crate::theme::names().map(|name| (name.to_string(), strings.t(&format!("theme_{name}")))).collect(),
        roms: None,
        // the machines as the registry says on 30 December 2026 (bios_tree: a firmware neither optional nor replaced by a free one)
        bios: Bios { folder: Some((r"D:\Batocera\bios".into(), "Found beside your ROM folder".into())), search: Search::Before,
                     needs: named(&["ColecoVision", "PC Engine CD", "CD-i", "Mega-CD", "Saturn", "Game Boy Advance", "CPS-2", "Amiga CD32", "CDTV", "CPC", "C64", "X68000"]),
                     some: named(&["CPS-1", "Amiga 500", "Amiga 1200", "MSX2+"]) },
        focus: Focus::Nothing,
    }
}

/// The names Batocera gives (assets/rom-folders.json).
fn library() -> Option<RomFolder> {
    let machines = [("Mega Drive", "megadrive"), ("Super Nintendo", "snes"), ("NES", "nes"), ("Master System", "mastersystem"), ("Game Boy", "gb"), ("Game Boy Advance", "gba"), ("PlayStation", "psx"), ("Neo Geo", "neogeo"), ("PC Engine", "pcengine"), ("PC Engine CD", "pcenginecd"), ("CPS-1", "fbneo"), ("Amiga 500", "amiga500"), ("MSX", "msx1"), ("Game Gear", "gamegear"), ("ColecoVision", "colecovision"), ("Mega-CD", "megacd"), ("Saturn", "saturn")];
    Some(RomFolder { path: r"D:\Batocera\roms".into(), model: Some("Batocera".into()), machines: machines.map(|(name, folder)| (name.to_string(), folder.to_string())).to_vec() })
}

fn searched(setup: &mut Setup, search: Search) {
    setup.bios.search = search;
    for (name, held) in setup.bios.needs.iter_mut().chain(&mut setup.bios.some) {
        *held = if matches!(name.as_str(), "CD-i" | "CDTV" | "Amiga CD32" | "X68000" | "CPC" | "MSX2+") { Held::Missing } else { Held::Found };
    }
}

fn window(setup: &Setup, root: &Path) -> Ui {
    let mut ui = Ui::new();
    ui.strings = Strings::of_repository("en");
    (ui.language, ui.ready, ui.version, ui.platform) = ("en".into(), true, "1.20.0".into(), "Windows version".into());
    ui.system_mode = "auto".into();
    ui.pal = Palette::of(&setup.theme, Some(setup.custom));
    let picture = |name: &str| std::fs::read(root.join("assets").join(name)).ok().and_then(|file| crate::png::decode(&file));
    (ui.logo, ui.discord, ui.trophy) = (picture("Retro-Recomp-mark.png"), picture("discord-symbol-white.png"), picture("board-trophy.png"));
    for (id, label) in [("md", "Mega Drive"), ("snes", "Super Nintendo"), ("nes", "NES"), ("sms", "Master System"), ("pce", "PC Engine")] {
        ui.system_order.push(id.into());
        ui.systems.insert(id.into(), System { id: id.into(), label: label.into(), name: label.into(), session: true, ..Default::default() });
    }
    if setup.updated.is_some() {
        let games = [("Sonic the Hedgehog 2", "md", "created"), ("Streets of Rage 2", "md", "created"), ("Chrono Trigger", "snes", "waiting"), ("Super Metroid", "snes", "waiting"),
                     ("Mega Man 2", "nes", "waiting"), ("Wonder Boy", "sms", "waiting"), ("R-Type", "pce", "waiting")];
        ui.queue.rows = games.iter().map(|(title, system, status)| Row::from_json(&Json::parse(&format!(
            r#"{{"key":"{title}","title":"{title}","system":"{system}","status":"{status}","size":1048576}}"#)).unwrap())).collect();
        for line in ["Retro-Recomp 1.20.0", "Data folder tidied: 39 files moved into settings and online.", "7 games of the last session are back in the list."] {
            ui.log.push(line);
        }
    }
    ui.set_status("ready", Vec::new());
    ui
}

#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn first_start_pictures() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let only = std::env::var("RETRO_RECOMP_PREVIEW_ONLY").unwrap_or_default();
    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
    let (first, least, twice) = ((1120, 940, 1.0f32), (1060, 530, 1.0), (2120, 1060, 2.0));
    let made = |step: usize, change: &dyn Fn(&mut Setup)| { let mut one = setup(step); change(&mut one); one };
    let mut scenes: Vec<(&str, (i32, i32, f32), Setup)> = vec![
        ("1-language", first, made(0, &|_| {})),
        ("2-colours", first, made(1, &|_| {})),
        ("2-colours-my-own", first, made(1, &|one| (one.theme, one.custom) = (crate::theme::CUSTOM.into(), (0x1b2430, 0x5ad1c4)))),
        ("2-colours-light", first, made(1, &|one| one.theme = "daylight".into())),
        ("3-roms", first, made(2, &|_| {})),
        ("3-roms-chosen", first, made(2, &|one| one.roms = library())),
        ("3-roms-chosen-other", first, made(2, &|one| one.roms = Some(RomFolder { path: r"\\nas\Games\Old consoles".into(), model: None, machines: Vec::new() }))),
        ("4-bios", first, made(3, &|_| {})),
        ("4-bios-searching", first, made(3, &|one| one.bios.search = Search::Running(1284, 0.1))),
        ("4-bios-found", first, made(3, &|one| searched(one, Search::Done(19)))),
        ("4-bios-copied", first, made(3, &|one| searched(one, Search::Copied(19)))),
        ("5-after-an-update", first, made(0, &|one| (one.updated, one.language, one.detected) = (Some("1.20.0".into()), "en".into(), "en".into()))),
        ("5-after-an-update-colours", first, made(1, &|one| (one.updated, one.theme) = (Some("1.20.0".into()), "ocean".into()))),
        ("6-small-window", least, made(2, &|one| one.roms = library())),
        ("6-small-window-my-own", least, made(1, &|one| (one.theme, one.custom) = (crate::theme::CUSTOM.into(), (0x1b2430, 0x5ad1c4)))),
        ("6-small-window-200", twice, made(3, &|_| {})),
        ("6-keyboard", least, made(0, &|one| (one.focus, one.language) = (Focus::Tile(4), "fr".into()))),
    ];
    scenes.retain(|(name, ..)| only.is_empty() || name.starts_with(&only));
    let mut text = crate::text::Text::load(&root.join("assets"), false).unwrap();
    let mut icons = crate::icons::Icons::default();
    for (name, (width, height, scale), one) in scenes {
        let mut ui = window(&one, &root);
        let layout = crate::view::layout(&ui, &mut text, Scale(scale), (width, height));
        let mut pixels = vec![0u32; (width * height) as usize];
        let mut canvas = Canvas::new(&mut pixels, width, height);
        canvas.corners = ui.corners;
        let pal = ui.pal;
        let mut p = Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) };
        crate::view::paint(&mut ui, &layout, &mut p);
        crate::first_start::paint(&one, ui.logo.as_ref(), &mut p, (width, height));
        let mut file = std::fs::File::create(folder.join(format!("{name}.ppm"))).unwrap();
        write!(file, "P6\n{width} {height}\n255\n").unwrap();
        file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
    }
}
