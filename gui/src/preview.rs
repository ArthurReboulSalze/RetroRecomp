//! The window drawn offscreen at several sizes and scales, into PPM pictures, to look at without opening a window:
//! `RETRO_RECOMP_PREVIEW=<folder> cargo test preview -- --ignored` (the strings come from the converter, so Python runs).

use super::*;
use crate::model::Row;
use std::io::Write as _;

#[path = "pictures.rs"]
mod pictures;
#[path = "modern_scenes.rs"]
pub(crate) mod modern_scenes;

/// The Python of the converter's services for the previews: `python` on Windows (where `python3` is the Store's stub).
fn python() -> &'static str {
    if cfg!(windows) { "python" } else { "python3" }
}

fn strings(root: &std::path::Path, language: &str) -> Strings {
    let script = "import json,sys; from retrorecomp.ui_bridge import interface_strings; print(json.dumps(interface_strings(sys.argv[1])))";
    let output = crate::process::command(python()).args(["-B", "-c", script, language]).current_dir(root).output().unwrap();
    let json = Json::parse(String::from_utf8_lossy(&output.stdout).trim()).expect("strings");
    let mut strings = Strings::default();
    strings.set(json.obj().iter().map(|(key, value)| (key.clone(), value.str().to_string())).collect());
    strings
}

/// The `options` answer of the services, read with a scratch data folder (never the player's preferences).
fn options_answer(root: &std::path::Path, language: &str) -> Json {
    let script = "import json,sys; from retrorecomp.ui_bridge import Bridge\n\
class C:\n    def event(self,*a,**k): pass\n\
b = Bridge(C()); b.language = sys.argv[1]; print(json.dumps(b.op_options()))";
    let data = std::env::temp_dir().join("retro-recomp-preview-data");
    let output = crate::process::command(python()).args(["-B", "-c", script, language]).current_dir(root)
        .env("RETRO_RECOMP_DATA_DIR", &data).output().unwrap();
    Json::parse(String::from_utf8_lossy(&output.stdout).trim()).expect("options")
}

/// The machines as the bridge's hello lists them (console_menu's order, labels, families and makers), for the pictures of the
/// lists of machines.
fn machines(root: &std::path::Path, language: &str) -> Json {
    let script = "import json, sys; from retrorecomp.gui_common import PROFILES\n\
from retrorecomp.console_menu import alphabetical, family, machine_tip, maker, menu_label\n\
from retrorecomp.machine_cores import names\n\
print(json.dumps([{'id': p.id, 'label': menu_label(p, sys.argv[1]), 'name': p.name, 'family': family(p), 'maker': maker(p), 'tip': machine_tip(p, sys.argv[1]), 'cores': names(p.id)}\n\
for p in alphabetical(PROFILES, lambda p: menu_label(p, sys.argv[1]))]))";
    let data = std::env::temp_dir().join("retro-recomp-preview-data");
    let output = crate::process::command(python()).args(["-B", "-c", script, language]).current_dir(root)
        .env("RETRO_RECOMP_DATA_DIR", &data).output().unwrap();
    Json::parse(String::from_utf8_lossy(&output.stdout).trim()).expect("machines")
}

fn row(key: &str, title: &str, system: &str, status: &str, result: &str) -> Row {
    let mut row = Row::from_json(&Json::parse(&format!(
        r#"{{"key":"{key}","path":"/roms/{title}.bin","title":"{title}","system":"{system}","size":524288,"video_hint":"ntsc","status":"{status}"}}"#)).unwrap());
    row.result = Json::parse(result).unwrap_or(Json::Null);
    row
}

/// « queue-path »: a queue as a player's folders give it, for the File column: drives, a network folder, Linux, archives, a set of discs.
fn path_queue(ui: &mut Ui, machines: &Json) {
    for entry in machines.arr() {
        let text = |key: &str| entry.get(key).str().to_string();
        ui.systems.insert(text("id"), System { id: text("id"), label: text("label"), name: text("name"), ..Default::default() });
    }
    let discs: &[&str] = &[r"E:\ISO\PlayStation\Final Fantasy VII (Europe)\Final Fantasy VII (Europe) (Disc 1).cue",
                           r"E:\ISO\PlayStation\Final Fantasy VII (Europe)\Final Fantasy VII (Europe) (Disc 2).cue",
                           r"E:\ISO\PlayStation\Final Fantasy VII (Europe)\Final Fantasy VII (Europe) (Disc 3).cue"];
    let rows: [(&str, &str, u64, &str, &str, &[&str]); 18] = [
        ("Chrono Trigger", "snes", 4096, "created", r"D:\ROMs\Nintendo\SNES\USA\Chrono Trigger (U).sfc", &[]),
        ("F-Zero", "snes", 512, "created", r"D:\ROMs\Nintendo\SNES\Europe\F-Zero (E).sfc", &[]),
        ("The Legend of Zelda: A Link to the Past", "snes", 1024, "created", r"D:\ROMs\Nintendo\SNES\Europe\Legend of Zelda, The - A Link to the Past (Europe).sfc", &[]),
        ("Super Metroid", "snes", 3072, "converting", r"D:\ROMs\Nintendo\SNES\Europe\Super Metroid (Europe) (En,Fr,De).zip", &[]),
        ("Sonic the Hedgehog 2", "md", 1024, "waiting", r"\\nas\roms\Mega Drive\Sonic 2.md", &[]),
        ("Streets of Rage 2", "md", 2048, "waiting", r"\\nas\roms\Mega Drive\Streets of Rage 2 (Europe).zip", &[]),
        ("Alex Kidd in Miracle World", "sms", 128, "waiting", r"\\nas\roms\Master System\Alex Kidd in Miracle World (USA, Europe).sms", &[]),
        ("Final Fantasy VII", "psx", 1_466_000, "waiting", r"C:\Retro-Recomp\datas\psx-disks\0123456789abcdef\Final Fantasy VII (Europe).m3u", discs),
        ("Another World", "amiga", 880, "waiting", "/home/player/roms/amiga/whdload/Another World.hdf", &[]),
        ("Turrican II", "amiga", 1760, "waiting", "/home/player/roms/amiga/whdload/TurricanII_v1.4_0042.lha", &[]),
        ("Mega Man 2", "nes", 256, "waiting", r"D:\ROMs\Nintendo\NES\Mega Man 2 (U).nes", &[]),
        ("Super Mario Bros. 3", "nes", 384, "waiting", r"D:\ROMs\Nintendo\NES\Super Mario Bros. 3 (Europe) (Rev A).nes", &[]),
        ("Tetris", "gb", 32, "waiting", r"D:\ROMs\Nintendo\Game Boy\Tetris (W).gb", &[]),
        ("Metroid Fusion", "gba", 8192, "waiting", r"D:\ROMs\Nintendo\Game Boy Advance\Metroid Fusion (Europe).gba", &[]),
        ("Street Fighter II: The World Warrior", "cps1", 6144, "waiting", r"F:\MAME\roms\sf2.zip", &[]),
        ("Metal Slug", "ng", 24576, "waiting", r"F:\MAME\roms\mslug.zip", &[]),
        ("Castlevania: Rondo of Blood", "pce", 512_000, "waiting", r"E:\ISO\PC Engine CD\Akumajou Dracula X - Chi no Rondo (Japan).cue", &[]),
        ("R-Type", "sms", 512, "error", r"D:\ROMs\Sega\Master System\R-Type (World).sms", &[]),
    ];
    ui.queue.rows = rows.iter().enumerate().map(|(at, &(title, system, size, status, path, files))| {
        let mut row = row(&format!("p{at}"), title, system, status, match status {
            "created" => r#"{"status":"success","executable":"/x"}"#,
            "error" => r#"{"status":"error","message":"the picture never changed"}"#,
            _ => "",
        });
        (row.path, row.files, row.size) = (path.into(), files.iter().map(|file| file.to_string()).collect(), size * 1024);
        row
    }).collect();
    ui.queue.selected = std::iter::once("p1".to_string()).collect();
    (ui.converting, ui.counts) = (true, (3, 1, 18));
}

/// The band as it moves: RETRO_RECOMP_MOTION=<folder> writes its frames, 10 ms apart, the tiles lit one after the other and
/// then the marks at their foot, as « 0000.ppm »... RETRO_RECOMP_PREVIEW_THEME and _SCALE as for the previews.
#[test]
#[ignore]
fn motion() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_MOTION") else { return };
    let folder = PathBuf::from(folder);
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let scale = std::env::var("RETRO_RECOMP_PREVIEW_SCALE").ok().and_then(|scale| scale.parse::<f32>().ok()).unwrap_or(1.0);
    let mut ui = Ui::new();
    ui.strings = strings(&root, "fr");
    ui.ready = true;
    if let Ok(theme) = std::env::var("RETRO_RECOMP_PREVIEW_THEME") {
        ui.pal = crate::theme::Palette::named(&theme);
    }
    let (mut text, mut icons, s) = (Text::load(&root.join("assets"), false).unwrap(), Icons::default(), Scale(scale));
    let (width, height) = ((1120.0 * scale) as i32, (83.0 * scale) as i32);
    let start = Instant::now();
    let tiles = [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer];
    ui.visible = false;
    for frame in 0..680u64 {
        let at = start + Duration::from_millis(frame * 10);
        // each tile lit 0.9 s, 0.2 s between two; then the radio turned on; then the Play page shown (the bar slides there), the
        // multiplayer pane opened (its strokes come out of the bar) and folded again
        let (turn, since) = ((frame / 110) as usize, frame % 110);
        ui.hover = tiles.get(turn).filter(|_| (10..100).contains(&since)).map(|btn| Target::Button(*btn));
        ui.visible = frame >= 440;
        ui.games.open = frame >= 490;
        ui.multi.open = (550..620).contains(&frame);
        let lit = crate::band::lit(&ui);
        ui.band_motion.frozen = Some(at);
        ui.band_motion.follow(lit, at);
        ui.band_motion.aim(crate::band::shown(&ui), crate::band::mark(&ui, Btn::Multiplayer) == crate::band::Mark::Strokes, at);
        let layout = view::layout(&ui, &mut text, s, (width, (940.0 * scale) as i32));
        let mut pixels = vec![0u32; (width * height) as usize];
        let (mut canvas, pal) = (Canvas::new(&mut pixels, width, height), ui.pal);
        ui.dress(&mut canvas); // as the window draws it (app/frame.rs)
        view::paint(&mut ui, &layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s });
        // the left part, where the band's group is
        let shown = (700.0 * scale) as usize;
        let mut file = std::io::BufWriter::new(std::fs::File::create(folder.join(format!("{frame:04}.ppm"))).unwrap());
        write!(file, "P6\n{shown} {height}\n255\n").unwrap();
        for row in pixels.chunks_exact(width as usize) {
            file.write_all(&row[..shown].iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
        }
    }
}

/// The band's tiles in their states (Arthur, 21 December 2026): RETRO_RECOMP_BAND_STATES=<folder> writes the band's group at
/// rest, with the pointer on Play, just after a click on it (the pointer still there) and once the pointer has left, as
/// « <state>.ppm »; then its moves, 20 ms apart (« move-0000.ppm »...): the pointer comes onto Play, clicks, stays, leaves.
/// RETRO_RECOMP_PREVIEW_THEME and _SCALE as for the previews.
#[test]
#[ignore]
fn band_states() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_BAND_STATES") else { return };
    let folder = PathBuf::from(folder);
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let scale = std::env::var("RETRO_RECOMP_PREVIEW_SCALE").ok().and_then(|scale| scale.parse::<f32>().ok()).unwrap_or(1.0);
    let (mut text, mut icons, s) = (Text::load(&root.join("assets"), false).unwrap(), Icons::default(), Scale(scale));
    let (width, height) = ((1120.0 * scale) as i32, (83.0 * scale) as i32);
    let play = Some(Target::Button(Btn::Library));
    let fresh = || {
        let mut ui = Ui::new();
        ui.strings = strings(&root, "en");
        ui.ready = true;
        ui.visible = false;
        if let Ok(theme) = std::env::var("RETRO_RECOMP_PREVIEW_THEME") {
            ui.pal = crate::theme::Palette::named(&theme);
        }
        ui
    };
    let mut shoot = |ui: &mut Ui, at: Instant, file: String| {
        let lit = crate::band::lit(ui);
        ui.band_motion.frozen = Some(at);
        ui.band_motion.follow(lit, at);
        ui.band_motion.aim(crate::band::shown(ui), crate::band::mark(ui, Btn::Multiplayer) == crate::band::Mark::Strokes, at);
        let layout = view::layout(ui, &mut text, s, (width, (940.0 * scale) as i32));
        let mut pixels = vec![0u32; (width * height) as usize];
        let (mut canvas, pal) = (Canvas::new(&mut pixels, width, height), ui.pal);
        ui.dress(&mut canvas);
        view::paint(ui, &layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s });
        // the band's group, a little room on each side
        let band = &layout.band;
        let left = (band.tiles[0].1.x - s.px(8.0)).max(0) as usize;
        let right = ((band.visible.right() + s.px(8.0)).min(width)) as usize;
        let mut out = std::io::BufWriter::new(std::fs::File::create(folder.join(file)).unwrap());
        write!(out, "P6\n{} {height}\n255\n", right - left).unwrap();
        for row in pixels.chunks_exact(width as usize) {
            out.write_all(&row[left..right].iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
        }
    };
    // the states, each from a window just opened, its moves over
    let start = Instant::now();
    let settled = start + Duration::from_secs(2);
    for (state, hover, clicked) in [("rest", None, false), ("hover", play, false), ("selected", play, true), ("left", None, true)] {
        let mut ui = fresh();
        ui.band_motion.follow(crate::band::lit(&ui), start);
        ui.band_motion.aim(crate::band::shown(&ui), false, start);
        ui.hover = hover;
        ui.games.open = clicked;
        ui.band_motion.follow(crate::band::lit(&ui), start);
        ui.band_motion.aim(crate::band::shown(&ui), false, start);
        shoot(&mut ui, settled, format!("{state}.ppm"));
    }
    // the moves: the pointer comes at 100 ms, clicks at 900, leaves at 1500
    let mut ui = fresh();
    for frame in 0..100u64 {
        let ms = frame * 20;
        ui.hover = if (100..1500).contains(&ms) { play } else { None };
        ui.games.open = ms >= 900;
        shoot(&mut ui, start + Duration::from_millis(ms), format!("move-{frame:04}.ppm"));
    }
}

#[test]
#[ignore]
fn preview() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW") else { return };
    let folder = PathBuf::from(folder);
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "en".into());
    let mut ui = Ui::new();
    ui.strings = strings(&root, &language);
    ui.language = language.clone();
    ui.ready = true;
    // the log's times as the window starts with them (on), at a time zone an hour east of UTC
    ui.log.timed = true;
    ui.log.utc_offset = 3600;
    ui.version = "1.15.0".into();
    ui.platform = "Linux version".into();
    ui.languages = vec![("en".into(), "English".into()), ("fr".into(), "Français".into()), ("de".into(), "Deutsch".into())];
    for (id, label, name) in [("sms", "Master System", "Sega Master System"), ("nes", "NES", "Nintendo Entertainment System")] {
        ui.system_order.push(id.into());
        ui.systems.insert(id.into(), System { id: id.into(), label: label.into(), name: name.into(),
                                              video_modes: vec!["pal".into(), "ntsc".into()], fallback_display: "cycles".into(), bundles: false, session: true, memory: Some(crate::memory::Layout { folder: "/library".into(), glob: "*/compilation.json".into(), grandfolder: false, companion: None }),
                                              handheld: (false, false), family: "home".into(), maker: if id == "sms" { "Sega" } else { "Nintendo" }.into(), tip: String::new(), cores: Vec::new() });
    }
    ui.queue.rows = vec![
        row("r0", "Alex Kidd in Miracle World", "sms", "created", r#"{"status":"success","interpreter_cycles":12,"executable":"/x"}"#),
        row("r1", "A very long title that never fits in its column whatever the width of the window", "nes", "error",
            r#"{"status":"error","message":"the build failed: a long message from the compiler that goes on and on"}"#),
        row("r2", "Sonic the Hedgehog", "sms", "converting", ""),
        row("r3", "Wonder Boy", "sms", "waiting", ""),
    ];
    ui.queue.selected.insert("r0".into());
    ui.player.available = true;
    ui.converting = true;
    ui.counts = (1, 2, 4);
    // RETRO_RECOMP_PREVIEW_MACHINE=auto, or sms: no conversion running, this choice in the machine list
    if let Ok(machine) = std::env::var("RETRO_RECOMP_PREVIEW_MACHINE") {
        (ui.converting, ui.system_mode) = (false, machine);
        ui.systems.insert("md".into(), crate::model::System { id: "md".into(), label: "Mega Drive".into(), ..Default::default() });
    }
    for index in 0..40 {
        ui.log.push(&format!("[{index:02}] Converting a game: a line of the log long enough to wrap at the width of the panel, as long ones do."));
    }
    // RETRO_RECOMP_PREVIEW_THEME: one of the themes of Options
    if let Ok(theme) = std::env::var("RETRO_RECOMP_PREVIEW_THEME") {
        ui.pal = crate::theme::Palette::named(&theme);
    }
    // RETRO_RECOMP_PREVIEW_CUSTOM=#101820,#F2AA4C: the custom theme of these two colours (background, accent), Options showing it
    let custom = std::env::var("RETRO_RECOMP_PREVIEW_CUSTOM").ok().and_then(|pair| {
        let (background, accent) = pair.split_once(',')?;
        Some((background.to_string(), accent.to_string()))
    });
    if let Some((background, accent)) = &custom {
        if let (Some(background), Some(accent)) = (crate::theme::parse_colour(background), crate::theme::parse_colour(accent)) {
            ui.pal = crate::theme::Palette::custom(background, accent);
        }
    }
    let mut text = Text::load(&root.join("assets"), language == "zh").unwrap();
    let mut icons = Icons::default();
    // RETRO_RECOMP_PREVIEW_SECONDS: the moment the moving names are stopped at
    ui.names.frozen = Some(std::env::var("RETRO_RECOMP_PREVIEW_SECONDS").ok().and_then(|seconds| seconds.parse().ok()).unwrap_or(0.9));
    ui.discord = std::fs::read(root.join("assets/discord-symbol-white.png")).ok().and_then(|file| crate::png::decode(&file));
    // RETRO_RECOMP_PREVIEW_LOGO: a logo (PNG) to show instead of the one in assets/
    let logo = std::env::var("RETRO_RECOMP_PREVIEW_LOGO").map_or_else(|_| root.join("assets/Retro-Recomp-mark.png"), PathBuf::from);
    ui.logo = std::fs::read(logo).ok().and_then(|file| crate::png::decode(&file));
    ui.trophy = std::fs::read(root.join("assets/board-trophy.png")).ok().and_then(|file| crate::png::decode(&file));
    let mut shots: Vec<(&str, i32, i32, f32, bool)> =
        vec![("design", 1120, 940, 1.0, false), ("least", 1060, 530, 1.0, false), ("hidpi", 2240, 1880, 2.0, false),
             ("empty", 1120, 940, 1.0, true), ("menu", 1120, 940, 1.0, false), ("picker", 1120, 940, 1.0, false), ("options", 1120, 940, 1.0, false),
             ("options-least", 1060, 530, 1.0, false), ("options-disk", 1120, 940, 1.0, false), 
             ("options-firmware", 1120, 940, 1.0, false), ("options-msx2plus", 1120, 940, 1.0, false), ("options-conversion", 1120, 940, 1.0, false), ("options-appearance", 1120, 940, 1.0, false), ("options-boxart", 1120, 940, 1.0, false), ("options-account", 1120, 940, 1.0, false), ("options-signed", 1120, 940, 1.0, false), ("options-least-machines", 1060, 530, 1.0, false), ("options-focus", 1120, 940, 1.0, false), ("options-large", 1920, 1080, 1.0, false), ("options-large-machines", 1920, 1080, 1.0, false), ("options-hidpi", 2240, 1880, 2.0, false), ("options-neogeo", 1120, 940, 1.0, false), ("options-sms", 1120, 940, 1.0, false), ("options-gg", 1120, 940, 1.0, false), ("options-megacd", 1120, 940, 1.0, false),
             ("options-themes", 1120, 940, 1.0, false), ("machines-menu", 1120, 940, 1.0, false), ("options-machines", 1120, 940, 1.0, false), ("options-machines-ng", 1120, 940, 1.0, false), ("options-themes-list", 1120, 940, 1.0, false), ("options-themes-card", 1120, 940, 1.0, false),
             ("games", 1120, 940, 1.0, false),
             ("games-least", 1060, 530, 1.0, false), ("games-hidpi", 2240, 1880, 2.0, false), ("games-covers", 1120, 940, 1.0, false),
             ("games-narrow", 1120, 940, 1.0, false), ("games-converting", 1120, 940, 1.0, false), ("games-closed", 1120, 940, 1.0, false), ("games-closed-least", 1060, 530, 1.0, false),
             ("pane-entry", 1120, 940, 1.0, false), ("pane-other", 1120, 940, 1.0, false), ("pane-warn", 1120, 940, 1.0, false), ("pane-host", 1120, 940, 1.0, false),
             ("pane-join", 1120, 940, 1.0, false), ("pane-nearby", 1120, 940, 1.0, false), ("pane-online", 1120, 940, 1.0, false),
             ("pane-lobby", 1120, 940, 1.0, false), ("pane-lobby-four", 1120, 940, 1.0, false), ("pane-lobby-guest", 1120, 940, 1.0, false), ("pane-lobby-narrow", 760, 940, 1.0, false),
             ("pane-entry-least", 1060, 530, 1.0, false), ("pane-lobby-least", 1060, 530, 1.0, false), ("pane-lobby-hidpi", 2240, 1880, 2.0, false),
             ("pane-folded", 1120, 940, 1.0, false), ("pane-closed", 1120, 940, 1.0, false),
             ("phone", 1120, 940, 1.0, false), ("phone-address", 1120, 940, 1.0, false),
             ("games-delete", 1120, 940, 1.0, false), ("compiled-prompt", 1120, 940, 1.0, false), ("signed", 1120, 940, 1.0, false), ("signed-least", 1060, 530, 1.0, false),
             ("board", 1120, 940, 1.0, false), ("board-least", 1060, 530, 1.0, false), ("board-hidpi", 2240, 1880, 2.0, false),
             ("memory", 1120, 940, 1.0, false), ("welcome", 1120, 940, 1.0, true), ("welcome-least", 1060, 530, 1.0, true),
             ("welcome-typing", 1120, 940, 1.0, true), ("wall", 1120, 940, 1.0, false), ("wall-scanning", 1120, 940, 1.0, false), ("wall-least", 1060, 530, 1.0, false),
             ("wall-tv", 1920, 1080, 1.0, false), ("wall-resizing", 1060, 530, 1.0, false), ("wall-menu", 1120, 940, 1.0, false), ("wall-menu-list", 1120, 940, 1.0, false), ("wall-search", 1120, 940, 1.0, false), ("wall-found", 1120, 940, 1.0, false), ("wall-magnifier", 1120, 940, 1.0, false),
             ("wall-magnifier-found", 1120, 940, 1.0, false), ("wall-away", 1120, 940, 1.0, false),
             ("wall-hidpi", 2240, 1880, 2.0, false), ("wall-question", 1060, 530, 1.0, false), ("wall-quit", 1280, 800, 1.0, false), ("wall-deck", 1280, 800, 1.0, false), ("wall-delete", 1120, 940, 1.0, false), ("mp-entry", 1120, 940, 1.0, false),
             ("mp-warn", 1120, 940, 1.0, false), ("mp-host", 1120, 940, 1.0, false), ("mp-host-least", 1060, 530, 1.0, false),
             ("mp-join", 1120, 940, 1.0, false), ("mp-nearby", 1120, 940, 1.0, false), ("mp-online", 1120, 940, 1.0, false),
             ("mp-lobby", 1120, 940, 1.0, false), ("mp-lobby-guest", 1120, 940, 1.0, false), ("mp-lobby-mend", 1120, 940, 1.0, false), ("mp-lobby-converting", 1120, 940, 1.0, false), ("pane-lobby-mend", 1120, 940, 1.0, false), ("pane-lobby-converting", 1120, 940, 1.0, false), ("mp-lobby-least", 1060, 530, 1.0, false),
             ("mp-lobby-hidpi", 2240, 1880, 2.0, false), ("mp-lobby-pad", 1120, 940, 1.0, false), ("mp-lobby-kick", 1120, 940, 1.0, false), ("mp-lobby-ipv6", 1120, 940, 1.0, false), ("pane-lobby-four-ipv6", 1120, 940, 1.0, false), ("pane-lobby-kick", 1120, 940, 1.0, false), ("mp-details", 1120, 940, 1.0, false), ("help", 1120, 940, 1.0, false),
             ("help-least", 1060, 530, 1.0, false), ("help-hidpi", 2240, 1880, 2.0, false), ("help-end", 1120, 940, 1.0, false), ("credits", 1120, 940, 1.0, false),
             ("credits-least", 1060, 530, 1.0, false), ("credits-end", 1120, 940, 1.0, false), ("notices", 1120, 940, 1.0, false), ("notes", 1120, 940, 1.0, false),
             ("report", 1120, 940, 1.0, false), ("report-least", 1060, 530, 1.0, false), ("progress", 1120, 940, 1.0, false), ("strip-base", 1120, 940, 1.0, false), ("strip-anvil", 1120, 940, 1.0, false), ("strip-update", 1120, 940, 1.0, false), ("strip-two", 1120, 940, 1.0, false), ("strip-covers", 1120, 940, 1.0, false), ("strip-find", 1120, 940, 1.0, false), ("strip-sources", 1120, 940, 1.0, false), ("strip-file", 1120, 940, 1.0, false), ("strip-sending", 1120, 940, 1.0, false), ("strip-report", 1120, 940, 1.0, false), ("strip-total", 1120, 940, 1.0, false),
             ("strip-base-least", 1060, 530, 1.0, false), ("strip-anvil-least", 1060, 530, 1.0, false), ("strip-update-least", 1060, 530, 1.0, false), ("strip-two-least", 1060, 530, 1.0, false), ("log-selected", 1120, 940, 1.0, false),
             ("log-folded", 1120, 940, 1.0, false), ("roms", 1120, 940, 1.0, false), ("roms-least", 1060, 530, 1.0, false),
             ("roms-model", 1120, 940, 1.0, false), ("roms-menu", 1120, 940, 1.0, false), ("wall-icons", 1120, 940, 1.0, false), ("signed-bare", 1120, 940, 1.0, false),
             ("signed-long", 1060, 530, 1.0, false), ("signed-wide", 1920, 1080, 1.0, false), ("signed-play", 1120, 940, 1.0, false),
             ("signed-gold", 2240, 1060, 2.0, false), ("signed-gradient", 2240, 1060, 2.0, false), ("signed-sparkle", 2240, 1060, 2.0, false),
             ("signed-scanline", 1120, 940, 1.0, false), ("signed-scanline-hidpi", 2240, 1060, 2.0, false), ("board-looks", 1120, 940, 1.0, false),
             ("board-looks-hidpi", 2240, 1880, 2.0, false), ("queue-big", 1120, 940, 1.0, false), ("queue-big-least", 1060, 530, 1.0, false), ("queue-path", 1120, 940, 1.0, false), ("queue-path-least", 1060, 530, 1.0, false),
             ("queue-path-menu", 1120, 940, 1.0, false), ("queue-path-fewer", 1120, 940, 1.0, false), ("games-columns", 1120, 940, 1.0, false), ("games-columns-fewer", 1120, 940, 1.0, false),
             ("queue-stopped", 1120, 940, 1.0, false), ("drop-empty", 1113, 932, 1.0, false), ("drop", 1113, 932, 1.0, false), ("drop-done", 1113, 932, 1.0, false), ("games-renamed", 1120, 940, 1.0, false), ("games-versions", 1120, 940, 1.0, false),
             ("tile-tip", 1120, 940, 1.0, false), ("games-tip", 1120, 940, 1.0, false), ("welcome-arthur", 1113, 932, 1.0, true),
             ("firmware", 1120, 940, 1.0, false), ("firmware-least", 1060, 530, 1.0, false), ("firmware-end", 1120, 940, 1.0, false), ("tips-off", 1120, 940, 1.0, false), ("corners-square", 1120, 940, 1.0, false), ("options-pill", 1120, 940, 1.0, false), ("corners-pill", 1120, 940, 1.0, false), ("update-choice", 1060, 530, 1.0, false), ("update-base", 1060, 530, 1.0, false), ("update-notes", 1060, 530, 1.0, false),
             ("earlier-menu", 1120, 940, 1.0, false), ("earlier-notice", 1120, 940, 1.0, false), ("earlier-final", 1120, 940, 1.0, false),
             ("earlier-least", 1060, 530, 1.0, false), ("copies-1", 1120, 940, 1.0, false), ("copies-3", 1120, 940, 1.0, false),
             ("copies-40", 1120, 940, 1.0, false), ("copies-least", 1060, 530, 1.0, false),
             ("ngbios-options", 1120, 940, 1.0, false), ("ngbios-options-own", 1120, 940, 1.0, false), ("ngbios-options-list", 1120, 940, 1.0, false), ("ngbios-options-tip", 1120, 940, 1.0, false), ("ngbios-options-least", 1060, 530, 1.0, false), ("ngbios-options-own-least", 1060, 530, 1.0, false),
             ("ngbios-card", 1120, 940, 1.0, false), ("ngbios-card-new", 1120, 940, 1.0, false), ("ngbios-card-least", 1060, 530, 1.0, false), ("ngbios-card-hidpi", 2240, 1880, 2.0, false), ("gbabios-card", 1120, 940, 1.0, false), ("gbabios-card-least", 1060, 530, 1.0, false),
             ("wall-other", 1120, 940, 1.0, false), ("wall-other-tv", 1920, 1080, 1.0, false), ("wall-other-add", 1120, 940, 1.0, false), ("wall-other-menu", 1120, 940, 1.0, false), ("wall-other-missing", 1120, 940, 1.0, false), ("wall-other-find", 1120, 940, 1.0, false), ("wall-other-remove", 1120, 940, 1.0, false), ("wall-other-empty", 1120, 940, 1.0, false), ("wall-other-favorites", 1120, 940, 1.0, false), ("wall-other-card", 1120, 940, 1.0, false), ("wall-other-card-tip", 1120, 940, 1.0, false), ("wall-other-card-error", 1120, 940, 1.0, false), ("wall-other-edit", 1120, 940, 1.0, false), ("wall-other-edit-least", 1060, 530, 1.0, false),
             // the last: the chosen game becomes a Neo Geo one
             ("games-ngbios", 1120, 940, 1.0, false)];
    if language != "en" && std::env::var("RETRO_RECOMP_PREVIEW_ONLY").is_err() {
        shots.retain(|shot| matches!(shot.0, "design" | "least" | "options" | "options-least" | "games" | "games-least" | "compiled-prompt" | "signed" | "signed-least" | "signed-bare" | "signed-long" | "signed-wide" | "signed-play" | "board"
                                          | "wall" | "wall-least" | "wall-icons" | "tile-tip" | "games-tip" | "welcome-arthur" | "wall-quit" | "wall-deck"
                                          | "roms" | "roms-least" | "roms-model" | "roms-menu"
                                          | "mp-entry" | "mp-host" | "mp-lobby" | "mp-lobby-guest" | "help" | "credits" | "report" | "update-choice" | "update-base" | "update-notes"));
    }
    // RETRO_RECOMP_PREVIEW_SCALE=1.5: the display's scaling, the windows as large on the screen (the 2x pictures are left out)
    if let Some(scale) = std::env::var("RETRO_RECOMP_PREVIEW_SCALE").ok().and_then(|scale| scale.parse::<f32>().ok()) {
        shots.retain(|shot| shot.3 == 1.0);
        for shot in &mut shots {
            (shot.1, shot.2, shot.3) = ((shot.1 as f32 * scale).round() as i32, (shot.2 as f32 * scale).round() as i32, scale);
        }
    }
    // RETRO_RECOMP_PREVIEW_SIZE=554x1230: every picture at this window size (design pixels, before RETRO_RECOMP_PREVIEW_SCALE): a phone held upright
    if let Some((width, height)) = std::env::var("RETRO_RECOMP_PREVIEW_SIZE").ok().and_then(|size| {
        let (width, height) = size.split_once('x')?;
        Some((width.parse::<f32>().ok()?, height.parse::<f32>().ok()?))
    }) {
        shots.retain(|shot| shot.3 == 1.0 || std::env::var_os("RETRO_RECOMP_PREVIEW_SCALE").is_some());
        for shot in &mut shots {
            (shot.1, shot.2) = ((width * shot.3).round() as i32, (height * shot.3).round() as i32);
        }
    }
    // RETRO_RECOMP_PREVIEW_ONLY=help,credits: only the pictures whose names start so
    if let Ok(only) = std::env::var("RETRO_RECOMP_PREVIEW_ONLY") {
        shots.retain(|shot| only.split(',').any(|start| shot.0.starts_with(start)));
    }
    games(&mut ui, &root);
    let answer = options_answer(&root, &language);
    for (name, width, height, scale, empty) in shots {
        let mut tip = None;
        if empty {
            ui.queue.rows.clear();
            ui.converting = false;
        }
        ui.log.selection = (name == "log-selected").then_some(((ui.log.dropped + 33, 12), (ui.log.dropped + 36, 30)));
        ui.log_hidden = name == "log-folded";
        // the toolbar's downloads strip (strip.rs): the paths database at 30 %, the build tools unpacking (no size), two at once
        ui.strip = crate::strip::Strip::default();
        if let Some(kind) = name.strip_prefix("strip-") {
            use crate::strip::Item;
            let base = Item { tag: "base", text: ui.tr("base_progress_download"), share: Some(0.3075),
                              detail: crate::strip::figures(&ui.strings, &language, 12.3 * 1_048_576.0, 40.0 * 1_048_576.0), cancel: true,
                              bytes: (12.3 * 1_048_576.0, 40.0 * 1_048_576.0), ..Item::default() };
            let tools = Item { tag: "tools", text: if ui.strings.has("tools_step_unpack") { ui.strings.f("tools_step_unpack", &[("name", "Retro-Anvil".into())]) } else { "Décompression de Retro-Anvil…".into() },
                               share: None, ..Item::default() };
            let update = Item { tag: "update", text: ui.strings.f("downloading_update", &[("version", "1.15.2".into())]), share: Some(0.64),
                                detail: crate::strip::figures(&ui.strings, &language, 98.0 * 1_048_576.0, 153.4 * 1_048_576.0), cancel: true,
                                bytes: (98.0 * 1_048_576.0, 153.4 * 1_048_576.0), ..Item::default() };
            // the others, as the converter's `transfer` events write them
            let told = |ui: &mut Ui, kind: &str, file: &str, done: f64, total: f64| {
                let event = format!(r#"{{"kind":"{kind}","name":"{file}","done":{done},"total":{total},"on":true}}"#);
                ui.transfer_told(&Json::parse(&event).unwrap());
            };
            let kind = kind.trim_end_matches("-least");
            match kind {
                "covers" => told(&mut ui, "covers", "", 0.0, 0.0),
                "find" => told(&mut ui, "covers", "", 14.0, 40.0),
                "sources" => told(&mut ui, "sources", "", 0.0, 0.0),
                "file" => told(&mut ui, "file", "emutos-512k-1.4.zip", 1.1e6, 2.3e6),
                "sending" => told(&mut ui, "sending", "", 0.0, 0.0),
                "report" => told(&mut ui, "report", "", 0.0, 0.0),
                "total" => {
                    told(&mut ui, "file", "emutos-512k-1.4.zip", 1.1e6, 2.3e6);
                    told(&mut ui, "covers", "", 0.0, 0.0);
                    ui.strip.items.push(base);
                }
                _ => ui.strip.items = match kind { "anvil" => vec![tools], "update" => vec![update], "two" => vec![base, tools], _ => vec![base] },
            }
            ui.strip.settled();
        }
        ui.overlay = None;
        ui.covers = None;
        ui.board = None;
        ui.memory = None;
        (ui.queue_columns, ui.games.columns) = Default::default();
        if name == "queue-path-fewer" {
            ui.queue_columns.hidden.extend(["size", "cover"].map(String::from));
        }
        if name == "games-columns-fewer" {
            ui.games.columns.hidden.extend(["version", "hints"].map(String::from));
        }
        if name.starts_with("queue-path") {
            path_queue(&mut ui, &machines(&root, &language));
        } else if name.starts_with("queue-") {
            // a whole collection, part of it done (Arthur's batch of 15 December 2026)
            ui.queue.selected.clear();
            ui.queue.rows = [("created", 407), ("duplicate", 7), ("error", 17), ("converting", 2), ("waiting", 4388)].iter().flat_map(|(status, count)| {
                let result = if *status == "error" { r#"{"status":"error","message":"the picture never changed"}"# } else { "" };
                (0..*count).map(move |index| row(&format!("{status}{index}"), &format!("Game {index}"), "nes", status, result))
            }).collect();
            ui.queue.rows.rotate_left(405);
            for (index, row) in ui.queue.rows.iter_mut().enumerate().filter(|(_, row)| row.status == "error") {
                row.reported = ["sent", "", "old"][index % 3].into();
            }
            ui.converting = name != "queue-stopped";
            ui.counts = (2, 431, 4821);
            ui.extras.times = crate::progress::Times { low: 120.5 * 3600.0, high: 154.5 * 3600.0, elapsed: "11:42:08".into() };
            ui.set_status("summary", Vec::new());
        }
        if name.starts_with("drop") {
            // before a drop, 116 ROMs just dropped, then three of them converted and the first chosen (Arthur, 16 December 2026: the
            // window says what happens in the log only)
            let titles = ["Alex Kidd in Miracle World", "Castle of Illusion", "Fantasy Zone", "Golden Axe Warrior", "Phantasy Star", "Wonder Boy"];
            let done = r#"{"status":"success","interpreter_cycles":12,"executable":"/x"}"#;
            let count = if name == "drop-empty" { 0 } else { 116 };
            ui.queue.rows = (0..count).map(|index| {
                let converted = name == "drop-done" && index < 3;
                row(&format!("d{index}"), &format!("{} {}", titles[index % titles.len()], index / titles.len() + 1), "sms",
                    if converted { "created" } else { "waiting" }, if converted { done } else { "" })
            }).collect();
            ui.queue.selected.clear();
            (ui.converting, ui.counts) = (false, (0, 0, 0));
            // the welcome as a start leaves it: the logo, the version line and the developer's message, played to its end
            ui.log = Default::default();
            let mut welcome = crate::welcome::Welcome::new(format!("v{} · {} — Add ROMs, then convert your batch.", ui.version, ui.platform));
            let now = Instant::now();
            welcome.shown(true, now);
            welcome.set_news(Some(crate::welcome::News::Message("Heads-up: if you plan a big batch, wait for 1.15.2. Thanks for your patience!".into())), now);
            welcome.shown(false, now);
            ui.log.welcome_at_start(welcome);
            ui.set_status("ready", Vec::new());
            if count > 0 {
                ui.set_status("drop_added", vec![("count", count.into())]);
                ui.shared_said = false;
                ui.shared_to_log();
            }
            if name == "drop-done" {
                for key in ["d0", "d1", "d2"] {
                    ui.result_to_log(key);
                }
                ui.queue.selected.insert("d0".into());
            }
        }
        if name.starts_with("signed") || name.starts_with("board") {
            signed_in(&mut ui);
            // the shop's three name styles with its two portrait animations, half played
            if let Some((style, effect)) = [("signed-gold", "shine"), ("signed-gradient", "spin"), ("signed-sparkle", "shine")].iter()
                .find(|(shown, _)| *shown == name).map(|(shown, effect)| (&shown["signed-".len()..], effect)) {
                ui.player.looks = crate::looks::Looks::from_json(&Json::parse(&format!(
                    r##"{{"name_style":{{"style":"{style}"}},"hover":{{"effect":"{effect}"}},"badges":[{{"id":"x68","label":"X68K","color":"#5b7aa8"}}]}}"##)).unwrap());
            }
        }
        if name.starts_with("signed-scanline") {
            ui.player.looks.name_style = crate::name_looks::NameStyle::from_json(&Json::parse(&name_style("scanline")).unwrap());
        }
        if name.starts_with("board") {
            ui.board = Some(board(&ui, &root, &["Mega Collector", "A player whose pseudonym goes on and on", "Retro Fan"]));
        }
        if let Some(board) = ui.board.as_mut().filter(|_| name.starts_with("board-looks")) {
            // the shop's name styles, the dearest first; the last two, below the rows on view, are « board »'s
            for (entry, look) in board.entries.iter_mut().zip(crate::name_looks::SHOP.into_iter().rev()) {
                entry.name = format!("{look} Player");
                entry.looks.name_style = crate::name_looks::NameStyle::from_json(&Json::parse(&name_style(look)).unwrap());
            }
        }
        if name == "memory" {
            let mut memory = crate::memory::Memory::default();
            memory.system = "sms".into();
            memory.status = "3 games".into();
            memory.rows = (0..3).map(|index| crate::memory::MemoryRow {
                title: ["Alex Kidd in Miracle World", "A very long title that never fits in its column whatever the width of the window",
                        "Wonder Boy"][index].into(), identity: format!("{index:012}"), entries: (index != 1).then_some(1200 + index as i64),
                kib: 42.5 }).collect();
            ui.memory = Some(memory);
        }
        if name.starts_with("welcome") {
            ui.log.clear();
            let mut welcome = crate::welcome::Welcome::new(format!("v{} · {} — Ready", ui.version, ui.platform));
            let now = Instant::now();
            let typing = name == "welcome-typing";
            welcome.shown(true, if typing { now.checked_sub(Duration::from_millis(400)).unwrap_or(now) } else { now });
            if !typing {
                welcome.set_news(Some(crate::welcome::News::Message("Retro-Recomp 1.15 is coming: the multiplayer gets an online \
                    list of rooms, and the front-end a new wheel menu. Thank you for every report sent this month!".split_whitespace().collect::<Vec<_>>().join(" "))), now);
                welcome.shown(false, now);
            }
            ui.log.welcome = Some(welcome);
        }
        // RETRO_RECOMP_PREVIEW_BAND: a tile under the pointer and one with the keyboard's focus, beside the present page
        if std::env::var("RETRO_RECOMP_PREVIEW_BAND").is_ok() {
            ui.hover = Some(Target::Button(Btn::Library));
            ui.band_focus = Some(Btn::FrontEnd);
            let (lit, now) = (crate::band::lit(&ui), Instant::now());
            ui.band_motion.follow(lit, now);
            ui.band_motion.frozen = Some(now + Duration::from_secs(1));     // their plays are over, the lighter tint stays
        }
        extras(&mut ui, &root, name);
        ui.tips = name != "tips-off";          // Options › « Tips » unchecked (Arthur, 18 December 2026)
        ui.mp = Default::default();
        ui.visible = matches!(name, "signed" | "signed-wide");
        ui.multi = Default::default();
        if name.starts_with("mp-") {
            multiplayer(&mut ui, name);
            ui.mp.popup = true;
        }
        if let Some(scene) = name.strip_prefix("pane-") {
            pane(&mut ui, scene);
        }
        if name.ends_with("-kick") {
            // the question before a member is removed; in the pane, one who plays
            let mut player = ui.mp.room.as_ref().unwrap().players[1].clone();
            player.in_match = name.starts_with("pane-");
            ui.overlay = Some(Overlay::Dialog(crate::mp_app::kick_question(&ui, &player)));
        }
        if name.ends_with("-ipv6") {
            // the two families; in the pane, a host behind an operator's shared IPv4
            let room = ui.mp.room.as_mut().unwrap();
            room.public6 = Some("2001:db8:1:2:9c3a:41ff:b27e:6d05".into());
            room.reach6 = Some("needed".into());
            room.invitation = "RR2-041ND-NH125-G2600-1081G-81860-W40J2-GB1G6-GW3SA-0470M-00100-10000-00000-0005P-F3G".into();
            if name.starts_with("pane-") {
                (room.reach, room.reach6) = (Some("cgnat".into()), Some("opened".into()));
            }
        }
        if name == "mp-lobby-pad" {
            ui.mp.pad = Some(crate::mp::Hit::Kick(3));      // the pad on Lucas's « Remove », come in view
            drawn(&mut ui, &mut text, &mut icons, (width, height), scale);
            ui.mp.pad_in_view();
        }
        if name == "signed-bare" {
            ui.player.frame = None;
        } else if name == "signed-long" {
            ui.player.name = "Commandant Pixel de la Mer Noire".into(); // 32 characters, the site's limit
        }
        ui.wall.open = name.starts_with("wall");
        ui.games.working = name == "wall-scanning";          // a Refresh under way: « Searching… » beside its button
        if ui.wall.open {
            if name.starts_with("wall-other") {
                ui.games.list.truncate(6);
                ui.wall.covers.clear();
            }
            front_end(&mut ui, &root, name);
            if let Some(mut app) = name.starts_with("wall-other").then(crate::app::App::for_tests).flatten() {
                std::mem::swap(&mut app.ui, &mut ui);
                crate::other_scenes::scene(&mut app, &root, name);
                std::mem::swap(&mut app.ui, &mut ui);
            }
        }
        ui.options_open = name.starts_with("options") || name.starts_with("ngbios-options");
        ui.games.open = name.starts_with("games") || name.starts_with("pane") || name == "signed-play";
        ui.games.card_width = if name == "games-narrow" { 190.0 } else { 0.0 };
        ui.games.card_closed = name.starts_with("games-closed") || name == "pane-closed";
        if name == "games-converting" {
            // a reconversion started from Compiled Games: the foot's two lines, progress then the converter's last line
            (ui.converting, ui.games.reconverting, ui.counts) = (true, true, (1, 3, 12));
            ui.extras.clock_line = "Time left: ~4–6 min".into();
        }
        if name == "games-renamed" || name == "games-versions" {
            // « Rename » (game_names.py): Wonder Boy shown under the player's name, its card open; then the two Turtles in Time sets
            // told apart by their catalogue (the last shots: the list stays so)
            let key = if name == "games-renamed" { "/export/3" } else { "/export/7" };
            if name == "games-renamed" {
                let game = ui.games.list.iter_mut().find(|game| game.key == key).unwrap();
                (game.title, game.renamed) = ("Wonder Boy (my first game)".into(), true);
            } else {
                let base = ui.games.list[0].clone();
                for (index, players) in [(6, 4), (7, 2)] {
                    let title = "Teenage Mutant Ninja Turtles - Turtles in Time";
                    ui.games.list.push(crate::games::Game { key: format!("/export/{index}"), system: "konami".into(), identity: format!("{index:064}"),
                        title: format!("{title} ({players}P)"), real_title: title.into(), tag: format!(" ({players}P)"), favorite: false, ..base.clone() });
                }
            }
            ui.games.selected = std::iter::once(key.to_string()).collect();
            ui.games.card.key = Some(key.into());
            let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
            ui.games.refilter(strings, systems, order);
            if name == "games-renamed" {
                ui.overlay = crate::games_app::rename_prompt(&ui, key.into()).map(crate::overlay::Overlay::Prompt);
            }
        }
        if name == "games-ngbios" {
            // a Neo Geo game's card names the BIOS it was made with
            ui.systems.insert("ng".into(), System { id: "ng".into(), label: "Neo Geo".into(), name: "SNK Neo Geo".into(), ..Default::default() });
            (ui.games.list[0].title, ui.games.list[0].system) = ("Magician Lord".into(), "ng".into());
            ui.games.card.firmware = "NeoFree BIOS".into();
            ui.games.card.scores_wait = true;
            ui.games.card.metadata = Json::parse(r#"{"release":"1990","developer":"ADK","publisher":"SNK","genre":"Platform","players":"1"}"#).unwrap();
            let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
            ui.games.refilter(strings, systems, order);
        }
        if name == "games-covers" {
            let rows = r#"{"busy":false,"rows":[
                {"key":"sms/1","title":"Alex Kidd in Miracle World","console":"Sega Master System","kind":"missing","state":"waiting","message":"","current":false,"thumb":null,"can_title":true},
                {"key":"nes/2","title":"A very long title that never fits in its column whatever the width","console":"NES","kind":"missing","state":"failed","message":"no image found","current":false,"thumb":null,"can_title":true},
                {"key":"sms/3","title":"Wonder Boy","console":"Sega Master System","kind":"missing","state":"applied","message":"","current":false,"thumb":null,"can_title":true}]}"#;
            let mut window = crate::covers::CoverWindow::default();
            window.update(&Json::parse(rows).unwrap());
            window.titled = Some("nes/2".into());
            window.typed = "Very long title".into();
            ui.covers = Some(window);
        }
        if ui.options_open {
            let machine = match name { "options-neogeo" | "options-machines-ng" => "ng", "options-megacd" => "megacd", "options-msx2plus" => "msx2plus", "options-least-machines" => "snes", "options-sms" => "sms", "options-gg" => "gg", _ if name.starts_with("ngbios") => "ng", _ => "scummvm" };
            ui.options.load(&answer, &ui.strings, machine);
            ui.options.set_text(crate::options::STYLE, ui.style.name().into());
            if name.starts_with("ngbios-options-own") {
                ui.options.set_text("ng_firmware", "own".into());
                ui.options.set_text("ng_bios", r"D:\Retro-Recomp\datas\bios\Arcade\SNK\Neo Geo\neogeo.zip".into());
                ui.options.statuses.insert("ng_bios".into(), ui.tr("ng_bios_dual"));
            }
            if let Some((background, accent)) = &custom {
                ui.options.set_text("theme", crate::theme::CUSTOM.into());
                ui.options.set_text("theme_background", background.clone());
                ui.options.set_text("theme_accent", accent.clone());
            }
            ui.options.statuses.insert("discoveries".into(), ui.strings.t("discoveries_cache_done"));
            let zone = |zone: &str, held: &str| ui.strings.f("firmware_zone", &[("zone", Arg::S(ui.strings.t(zone))), ("held", Arg::S(held.into()))]);
            let held = [zone("firmware_zone_jp", &ui.strings.f("firmware_zone_too_old", &[("version", Arg::S("1.00p".into()))])),
                        zone("firmware_zone_us", "2.00w"), zone("firmware_zone_eu", &ui.strings.t("firmware_zone_missing"))].join("\n");
            ui.options.statuses.insert("megacd_bios".into(), held);
            ui.options.space.insert("disk".into(), Json::parse(r#"{"phase":"measured","removable":12,"removable_size":3221225472,"kept":1,"kept_size":1048576,"cleaned":"53.3 GB freed: work folders of finished conversions (179), engines of former versions (4), check traces (620)."}"#).unwrap());
            ui.options.space.insert("store".into(), Json::parse(r#"{"phase":"measured","used":524288000,"free":1073741824,"available":true}"#).unwrap());
            ui.options.space.insert("boxart".into(), Json::parse(r#"{"phase":"measured","used":356515840,"thumbnail_each":262144,"cover_each":174080,"share":0.6}"#).unwrap());
            ui.options.set_text("output", r"C:\Retro-Recomp\Export\Games".into());
            use crate::options::Part;
            ui.options.show(Part::General);
            ui.options.show(match name {
                "options-firmware" => Part::Firmware,
                "options-conversion" => Part::Conversion,
                "options-appearance" | "options-hidpi" | "options-themes" | "options-themes-list" | "options-themes-card" => Part::Appearance,
                "options-boxart" => Part::BoxArt,
                "options-disk" | "options-focus" => Part::DiskSpace,
                "options-account" | "options-signed" => Part::Account,
                "options-machines" | "options-machines-ng" | "options-neogeo" | "options-sms" | "options-gg" | "options-megacd" | "options-msx2plus"
                    | "options-least-machines" | "options-large-machines" => Part::Machines,
                _ if name.starts_with("ngbios") => Part::Machines,
                _ => Part::General,
            });
            ui.options.list_focus = name == "options-focus";
            ui.hover = (name == "options-focus").then_some(Target::Opt(crate::options::STAYS, 1));
            if name == "options-signed" {
                ui.options.account = (true, Some("player@example.org".into()));
                ui.options.coins = Some(1250);
            }
            // « options-themes »: two themes the player saved (the floppy disk), the second one shown; its list open, its card
            if name.starts_with("options-themes") {
                ui.options.saved_themes = vec![("Midnight".into(), (0x101820, 0xf2aa4c)), ("Paper".into(), (0xf5f0e1, 0x9a6700))];
                ui.options.pick_saved_theme("saved/Midnight");
                ui.pal = crate::theme::Palette::custom(0x101820, 0xf2aa4c);
            }
        }
        let s = Scale(scale);
        let mut layout = view::layout(&ui, &mut text, s, (width, height));
        crate::options::clamp_scrolls(&mut ui.options, &layout);
        if let Some(wall) = &layout.wall {
            let grid = wall.grid;
            // « wall-resizing »: the pictures made for slots a third smaller, drawn scaled while those of the new size come
            let made = if name == "wall-resizing" { crate::wall::Grid { cover_w: grid.cover_w * 2 / 3, cover_h: grid.cover_h * 2 / 3, ..grid } } else { grid };
            fit_covers(&mut ui, &made);
            ui.wall.grid = grid;
            ui.wall.view_h = wall.wall.h;
            layout = view::layout(&ui, &mut text, s, (width, height));
        }
        if name == "compiled-prompt" {
            // after an addition that brought converted games (never at start): « Remove them » / « Keep them »
            let (message, choices, escape) = crate::app::compiled_prompt(&ui.strings, vec!["a".into(); 12]);
            ui.overlay = Some(crate::overlay::Overlay::Dialog(crate::overlay::Dialog::new("Retro-Recomp".into(), message, choices, escape)));
        }
        if name == "games-delete" {
            let rows = vec![
                crate::sheet::SheetRow { cells: vec!["Alex Kidd in Miracle World".into()], tick: None, indent: false },
                crate::sheet::SheetRow { cells: vec!["/home/player/Retro-Recomp/Export/sms/Alex Kidd/Alex Kidd.exe".into()], tick: None, indent: true },
                crate::sheet::SheetRow { cells: vec!["/home/player/Retro-Recomp/Export/sms/Alex Kidd/report.json".into()], tick: None, indent: true },
            ];
            let buttons = vec![
                Choice { label: ui.tr("delete_game_confirm"), note: String::new(), primary: false, action: Action::None },
                Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: true, action: Action::None },
            ];
            let mut sheet = crate::sheet::Sheet::new(ui.tr("delete_game_title"), ui.strings.f("delete_game_question", &[("count", 1usize.into())]),
                                                     rows, buttons, Action::None);
            sheet.notes = vec![(ui.tr("delete_game_trash"), crate::sheet::Tone::Muted)];
            sheet.check = Some((ui.strings.f("delete_game_saves", &[("count", 2usize.into())]), false, true));
            sheet.after = vec![(ui.tr("delete_game_kept"), crate::sheet::Tone::Muted)];
            ui.overlay = Some(Overlay::Sheet(sheet));
        }
        if name.starts_with("firmware") {
            // the firmware dialog: found, already set, missing and optional lines under family, maker and machine
            let item = |option: &str, kind: &str, state: &str, what: &str, file: &str, ticked: bool, grouped: bool| format!(
                r#"{{"kind":"{kind}","option":"{option}","state":"{state}","what":"{what}","name":"{file}","ticked":{ticked},"grouped":{grouped},"status":"{}"}}"#,
                ui.strings.t(&format!("firmware_state_{state}")));
            let head = |kind: &str, text: &str| format!(r#"{{"kind":"{kind}","text":"{text}"}}"#);
            let lines = [
                head("family", &ui.strings.t("family_home")), head("maker", "Sega"),
                item("megacd_bios", "item", "found", "Mega-CD", "bios_CD_U.bin", true, false),
                head("maker", "Sony"), item("psx_bios", "item", "optional", "PlayStation", "", false, false),
                head("family", &ui.strings.t("family_handheld")), head("maker", "Nintendo"),
                item("gba_bios", "item", "set", "Game Boy Advance", "gba_bios.bin", false, false),
                head("family", &ui.strings.t("family_arcade")), head("maker", "SNK"),
                item("ng_bios", "item", "missing", "Neo Geo", "", false, false),
                head("family", &ui.strings.t("family_computer")), head("maker", "Commodore"),
                item("amiga_kickstart", "item", "found", "Amiga 500", "kick34005.A500", true, false),
                head("maker", "MSX"), head("machine", "MSX2+"),
                item("msx2plus_bios", "item", "found", "its main ROM", "MSX2P.rom", true, true),
                item("msx2plus_subrom", "item", "found", "its sub-ROM", "MSX2PEXT.rom", true, true),
                item("msx2plus_diskrom", "item", "set", "its disk ROM", "disk.rom", false, true),
                item("msx2plus_kanji", "item", "optional", "its kanji font", "", false, true),
            ].join(",");
            let lines = Json::parse(&format!("[{lines}]")).unwrap();
            let summary = format!("{}\n{}", ui.strings.f("firmware_search_summary", &[("files", Arg::N(238.0)), ("links", Arg::N(0.0)), ("large", Arg::N(2.0))]),
                                  ui.strings.f("firmware_search_first", &[("names", Arg::S("/mnt/share/bios".into()))]));
            let (mut sheet, _) = crate::extras_app::firmware_sheet(&ui, lines.arr(), &summary);
            if name == "firmware-end" {
                sheet.wheel(-100); // the list scrolled to its end
            }
            ui.overlay = Some(Overlay::Sheet(sheet));
        }
        if name.starts_with("earlier") {
            // a PlayStation game converted one exe per disc before 1.20.0, queued again with its discs as one game (earlier.rs)
            let done = r#"{"status":"success","interpreter_cycles":0,"executable":"/g/Command & Conquer (3).exe","earlier":[{"disc":1,"executable":"/g/Command & Conquer.exe"},{"disc":2,"executable":"/g/Command & Conquer (2).exe"}]}"#;
            let converted = name != "earlier-menu";
            ui.queue.rows = vec![row("p0", "Command & Conquer", "psx", if converted { "created" } else { "waiting" }, if converted { done } else { "" }),
                                 row("p1", "Command & Conquer - Alerte Rouge", "psx", "waiting", "")];
            ui.queue.selected = HashSet::from(["p0".to_string()]);
            ui.converting = false;
            ui.systems.insert("psx".into(), System { id: "psx".into(), label: "PlayStation".into(), name: "Sony PlayStation".into(),
                                                     video_modes: vec!["ntsc".into(), "pal".into()], ..Default::default() });
            if name == "earlier-menu" {
                let info = Json::parse(r#"{"earlier":[{"name":"Command & Conquer.exe","disc":1},{"name":"Command & Conquer (2).exe","disc":2}],"replace_earlier":false}"#).unwrap();
                let mut items = vec![Item::Command { label: ui.tr("start_selected"), enabled: true, action: Action::None },
                                     Item::Command { label: ui.tr("report_problem"), enabled: false, action: Action::None }, Item::Separator,
                                     Item::Command { label: ui.tr("cover_into_exe"), enabled: true, action: Action::None },
                                     Item::Command { label: ui.tr("auto_cover"), enabled: true, action: Action::None },
                                     Item::Cascade { label: ui.tr("video_timing"), enabled: true, items: vec![
                                         Item::Radio { label: ui.tr("auto"), checked: true, enabled: true, action: Action::None }] },
                                     Item::Command { label: ui.tr("apply_patch"), enabled: false, action: Action::None }];
                items.extend(crate::earlier::earlier_items(&ui, &info, true));
                items.extend([Item::Separator, Item::Command { label: ui.tr("open_rom_folder"), enabled: true, action: Action::None }]);
                ui.overlay = Some(Overlay::Menu(Menu::new((420, 230), items)));
            } else {
                // earlier-final: the exes on a network or removable drive, where « Remove » deletes them for good
                let names = ["• Command & Conquer.exe".to_string(), "• Command & Conquer (2).exe".to_string()];
                let trash = name != "earlier-final";
                ui.overlay = Some(Overlay::Dialog(crate::earlier::earlier_dialog(&ui, vec!["p0".into()], &names, trash)));
            }
        }
        if let Some(which) = name.strip_prefix("copies-") {
            // the player's own copies of games about to be converted again (copies.rs)
            let named = [("Sonic the Hedgehog for Tom.exe", "Mega Drive · PAL"), ("Sonic the Hedgehog - Copy.exe", "Mega Drive"), ("Wonder Boy test.exe", "Master System · Functions · PAL")];
            let games = ["Alex Kidd in Miracle World", "Columns", "Fantasy Zone", "Golden Axe", "Out Run", "Phantasy Star", "Shinobi", "Streets of Rage"];
            let file = |name: &str, machine: &str| crate::copies::Copy { path: format!("D:\\Retro-Recomp\\Games\\{machine}\\{name}"), machine: machine.into() };
            let count = which.parse().unwrap_or(40);
            let copies: Vec<_> = (0..count).map(|index: usize| match named.get(if count == 1 { 1 } else { index }) {
                Some((name, machine)) => file(name, machine),
                None => file(&format!("{} - Copy{}.exe", games[index % 8], if index < 11 { String::new() } else { format!(" ({})", index / 8 + 1) }),
                             if index % 2 == 0 { "Master System" } else { "Mega Drive" }),
            }).collect();
            ui.converting = false;
            let mut sheet = crate::copies::sheet(&ui, &copies);
            // the pointer on the second row (three copies): its whole path. The card is drawn once to know where its rows are
            if name == "copies-3" {
                let mut pixels = vec![0u32; (width * height) as usize];
                let (mut canvas, pal) = (Canvas::new(&mut pixels, width, height), ui.pal);
                sheet.paint(&mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(scale) }, (width, height));
                let at = (width / 2 - 120, (0..height).find(|&y| { sheet.hover(width / 2 - 120, y); sheet.tip() == Some(&copies[1].path) }).unwrap() + 12);
                sheet.hover(at.0, at.1);
                tip = sheet.tip().map(|path| (path.to_string(), at));
            }
            ui.overlay = Some(Overlay::Sheet(sheet));
        }
        if name.starts_with("ngbios-card") {
            // asked before a line starts: Neo Geo games waiting, nothing running
            ui.converting = false;
            ui.systems.insert("ng".into(), System { id: "ng".into(), label: "Neo Geo".into(), name: "SNK Neo Geo".into(), ..Default::default() });
            ui.queue.rows = ["Metal Slug", "Garou - Mark of the Wolves", "Blazing Star", "Windjammers"].iter().enumerate()
                .map(|(index, title)| row(&format!("n{index}"), title, "ng", "waiting", "")).collect();
            // what the converter says of the player: a BIOS with the console mode and games made with it, or neither (« -new »)
            let known = if name.ends_with("-new") { r#"{"machine":"ng","option":"ng_firmware","saves":"","console":false}"# }
                        else { r#"{"machine":"ng","option":"ng_firmware","saves":"carried","console":true}"# };
            ui.overlay = Some(Overlay::Dialog(crate::firmware_app::card(&ui, &Json::parse(known).unwrap(), &root.join("assets"))));
        }
        if name.starts_with("gbabios-card") {
            ui.converting = false;
            ui.systems.insert("gba".into(), System { id: "gba".into(), label: "Game Boy Advance".into(), name: "Game Boy Advance".into(), ..Default::default() });
            ui.queue.rows = ["Metroid Fusion", "Advance Wars", "Golden Sun", "Wario Land 4"].iter().enumerate()
                .map(|(index, title)| row(&format!("g{index}"), title, "gba", "waiting", "")).collect();
            let known = r#"{"machine":"gba","option":"gba_firmware","saves":"kept","console":false}"#;
            ui.overlay = Some(Overlay::Dialog(crate::firmware_app::card(&ui, &Json::parse(known).unwrap(), &root.join("assets"))));
        }
        if name == "menu" {
            let items = vec![Item::Command { label: ui.tr("start_selected"), enabled: true, action: Action::None }, Item::Separator,
                             Item::Cascade { label: ui.tr("video_timing"), enabled: true, items: vec![
                                 Item::Radio { label: ui.tr("auto"), checked: true, enabled: true, action: Action::None }] },
                             Item::Command { label: ui.tr("open_conversion_log"), enabled: false, action: Action::None }];
            ui.overlay = Some(Overlay::Menu(Menu::new((600, 300), items)));
        }
        ui.tooltip = tip;
        // the band's tiles say their pad button (wall_app.pad_event): Recomp. in the queue, the front-end's tile over the list
        if let Some(btn) = match name { "tile-tip" => Some(Btn::Queue), "games-tip" => Some(Btn::FrontEnd), _ => None } {
            let rect = layout.band.tiles.iter().find(|(tile, _)| *tile == btn).map(|(_, rect)| *rect).unwrap();
            let at = (rect.x + rect.w / 2, rect.bottom() - 4);
            ui.tooltip = ui.tooltip_for(Target::Button(btn)).map(|text| (text, at));
        }
        if name == "options-themes-list" {
            let column = &layout.options.as_ref().unwrap().columns[crate::options::PANEL];
            let (rect, entries, chosen) = column.widgets.iter().find_map(|widget| match &widget.kind {
                crate::options::Kind::Choice { pick: crate::options::Pick::Value(key, _), entries, chosen } if key == "theme" => Some((widget.rect, entries.clone(), *chosen)),
                _ => None,
            }).unwrap();
            let rect = crate::gfx::Rect::new(rect.x, rect.y - ui.options.scroll, rect.w, rect.h);
            let mut list = crate::overlay::Dropdown::new(rect, entries, chosen, Action::OptionPicked);
            list.groups = ui.options.theme_groups(&ui.strings);
            ui.overlay = Some(Overlay::Dropdown(list));
        } else if name.starts_with("phone") {
            // « My phone »: the number to type, the address asked when the phone was not found (phone_tests.rs has the card itself)
            let mut card = crate::phone_app::number_card(&ui, (name == "phone").then(|| "Sonic the Hedgehog".to_string()));
            if name == "phone-address" {
                card.fields[0].text = "482915".into();
                card.fields[1].shown = true;
                card.message = ui.tr("phone_not_found");
                card.focus(1);
            }
            ui.overlay = Some(Overlay::Prompt(card));
        } else if name == "options-themes-card" {
            let mut card = crate::options_app::theme_card(&ui);
            card.fields[0].text = "Midnight blue".into();
            ui.overlay = Some(Overlay::Prompt(card));
        }
        // « ngbios-options-tip », « ngbios-options-list »: the words of the Neo Geo's BIOS row, and its list open
        if name.starts_with("ngbios-options-") {
            let column = &layout.options.as_ref().unwrap().columns[crate::options::PANEL];
            let (rect, entries, chosen) = column.widgets.iter().find_map(|widget| match &widget.kind {
                crate::options::Kind::Choice { pick: crate::options::Pick::Value(key, _), entries, chosen } if key == "ng_firmware" => Some((widget.rect, entries.clone(), *chosen)),
                _ => None,
            }).unwrap();
            if name.ends_with("tip") {
                ui.tooltip = Some((ui.tr("ng_firmware_hint"), (rect.x + rect.w / 2, rect.bottom() - 6)));
            } else if name.ends_with("list") {
                ui.overlay = Some(Overlay::Dropdown(crate::overlay::Dropdown::new(rect, entries, chosen, Action::OptionPicked)));
            }
        }
        // the columns' menu open on a list's captions (columns.rs)
        if name == "queue-path-menu" || name.starts_with("games-columns") {
            let games = name.starts_with("games");
            let heading = layout.games.as_ref().filter(|_| games).map_or(layout.heading, |l| l.heading);
            ui.overlay = Some(Overlay::Menu(Menu::new((heading.x + 330, heading.y + 14), crate::columns::menu_items(&ui, games))));
        }
        // « machines-menu », « options-machines »: the lists of machines open, every registered machine by family and maker
        if name == "machines-menu" || name.starts_with("options-machines") {
            if name == "machines-menu" {
                ui.system_order.clear();
                ui.systems.clear();
                for entry in machines(&root, &language).arr() {
                    let text = |key: &str| entry.get(key).str().to_string();
                    ui.system_order.push(text("id"));
                    ui.systems.insert(text("id"), crate::model::System { id: text("id"), label: text("label"), name: text("name"), family: text("family"),
                                                                         maker: text("maker"), tip: text("tip"), ..Default::default() });
                }
                let entries = view::system_entries(&ui);
                let mut list = crate::overlay::Dropdown::new(layout.system_field, entries, 0, Action::SystemPicked);
                list.groups = crate::model::family_groups(&ui.systems, &ui.system_order, 1, &ui.strings);
                list.makers = crate::model::maker_groups(&ui.systems, &ui.system_order, 1);
                ui.overlay = Some(Overlay::Dropdown(list));
            } else {
                let column = &layout.options.as_ref().unwrap().columns[crate::options::STAYS];
                let (rect, entries) = column.widgets.iter().find_map(|widget| match &widget.kind {
                    crate::options::Kind::Choice { pick: crate::options::Pick::Machine, entries, .. } => Some((widget.rect, entries.clone())),
                    _ => None,
                }).unwrap();
                let chosen = ui.options.machines.iter().position(|machine| machine.id == ui.options.machine).unwrap_or(0);
                let mut list = crate::overlay::Dropdown::new(rect, entries, chosen, Action::OptionPicked);
                list.groups = ui.options.machine_groups(&ui.strings);
                list.makers = ui.options.machine_makers();
                list.tips = ui.options.machine_tips();
                // the Neo Geo's word, where the pointer on its row shows it (its row: the 8th shown, the list centred on it)
                ui.tooltip = list.tip().map(|words| (words.to_string(), (rect.x + rect.w / 2, rect.bottom() + 2 + 7 * 24 + 12)));
                ui.overlay = Some(Overlay::Dropdown(list));
            }
        }
        if name == "roms-menu" {
            for (id, label, family) in [("gb", "Game Boy", "handheld"), ("cps1", "Capcom CPS-1", "arcade"), ("amiga", "Amiga 500", "computer")] {
                ui.system_order.push(id.into());
                ui.systems.insert(id.into(), crate::model::System { id: id.into(), label: label.into(), family: family.into(), ..Default::default() });
            }
            let entries = view::system_entries(&ui);
            let mut list = crate::overlay::Dropdown::new(layout.system_field, entries, 0, Action::SystemPicked);
            list.groups = crate::model::family_groups(&ui.systems, &ui.system_order, 1, &ui.strings);
            list.makers = crate::model::maker_groups(&ui.systems, &ui.system_order, 1);
            list.footer = Some((crate::icons::Icon::Folder, ui.tr("roms_open")));
            ui.overlay = Some(Overlay::Dropdown(list));
        } else if name.starts_with("roms") {
            let mut sheet = crate::roms::Roms::default();
            sheet.take(&rom_folders(name == "roms-model"));
            if name == "roms-least" {
                sheet.typing_for_preview("gb", "GameBoy");
            }
            ui.extras.panels.push(crate::extras_app::Panel::Roms(Box::new(sheet)));
            if name == "roms" {
                ui.tooltip = Some((ui.tr("roms_model_tip"), (330, 300)));
            }
        }
        if name == "update-base" {
            ui.extras.software = None;
            ui.extras.base = Some("39".into());
            ui.overlay = Some(Overlay::Dialog(crate::extras_app::update_choices(&ui)));
        }
        // Options' « Corners »: the window at its two ends, square and pills (Arthur, 17 December 2026)
        ui.corners = match name { "corners-square" => crate::gfx::CORNERS_SQUARE, "corners-pill" | "options-pill" => crate::gfx::CORNERS_PILL, _ => std::env::var("RETRO_RECOMP_PREVIEW_CORNERS").ok().and_then(|value| value.parse().ok()).unwrap_or(ui.corners) };
        if name == "update-choice" {
            // the update's choices with a new version and a new base (Arthur, 17 December 2026: the buttons left the card)
            ui.extras.software = Some(crate::extras_app::Software { version: "1.15.3".into(), size: 60.0 * 1_048_576.0,
                                                                   notes: "1.15.3\n- Fixes.".into(), page: String::new() });
            ui.extras.base = Some("39".into());
            ui.overlay = Some(Overlay::Dialog(crate::extras_app::update_choices(&ui)));
        }
        if name == "picker" {
            // the window's own picker, where the system's dialog is not there: many places (drives, a NAS) in a column that scrolls
            let words = PickerWords { title: ui.tr("pick_folder"), choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"),
                                      all_files: ui.tr("picker_all_files"), rom_files: ui.tr("picker_rom_files") };
            let mut picker = Picker::new(true, words, "D:/ROMS".into(), Vec::new());
            let places = ["C:/Users/Arthur/ROMS", "C:/Users/Arthur", "A:/", "B:/", "C:/", "D:/", "E:/", "F:/", "G:/", "H:/", "K:/", "N:/",
                          "S:/", "T:/", "X:/", "Y:/", "Z:/"].iter().map(|place| place.to_string()).collect();
            let entries = ["Atari 2600", "Game Boy", "Master System", "Mega Drive", "NES", "Neo Geo", "SNES"].iter()
                .map(|name| Entry { name: name.to_string(), dir: true, size: 0 }).collect();
            picker.show("D:/ROMS".into(), "D:/".into(), entries, places);
            ui.overlay = Some(Overlay::Picker(picker));
        }
        let mut pixels = vec![0u32; (width * height) as usize];
        let mut canvas = Canvas::new(&mut pixels, width, height);
        ui.dress(&mut canvas); // as the window draws it (app/frame.rs)
        let pal = ui.pal;
        let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s };
        view::paint(&mut ui, &layout, &mut paint);
        if let ("earlier-menu", Some(Overlay::Menu(menu))) = (name, ui.overlay.as_mut()) {
            let cascade = menu.items.iter().position(|item| matches!(item, Item::Cascade { label, .. } if *label == ui.strings.t("earlier_exes")));
            if let Some(index) = cascade {
                menu.open(index);           // its two choices shown, as the pointer over it shows them
            }
        }
        // RETRO_RECOMP_PREVIEW_ROLL: where « credits-end » stands in the roll, 1 its end
        if let ("credits-end", Some(crate::extras_app::Panel::Credits(credits))) = (name, ui.extras.panels.last_mut()) {
            credits.go_to(std::env::var("RETRO_RECOMP_PREVIEW_ROLL").ok().and_then(|share| share.parse().ok()).unwrap_or(1.0));
        }
        let started = Instant::now();
        for _ in 0..10 {
            if matches!(name, "signed-gold" | "signed-gradient" | "signed-sparkle") {
                ui.clock = Instant::now() - std::time::Duration::from_millis(400);        // the portrait's animation, under way
            }
            view::paint(&mut ui, &layout, &mut paint);
        }
        eprintln!("{name}: {:.1} ms a frame", started.elapsed().as_secs_f64() * 100.0);
        // the moving names' own frames
        let started = Instant::now();
        let moving = (0..100).map(|_| crate::names_app::frame(&mut ui, paint.c).len()).max().unwrap_or(0);
        if moving > 0 {
            eprintln!("{name}: {:.3} ms a frame for {moving} moving names", started.elapsed().as_secs_f64() * 10.0);
        }
        // the credits' own frames: their card over the kept window
        if let Some(crate::extras_app::Panel::Credits(credits)) = ui.extras.panels.last_mut() {
            let started = Instant::now();
            for _ in 0..10 {
                credits.paint(&mut paint, (width, height), &ui.strings, &ui.version, ui.logo.as_ref());
            }
            eprintln!("{name}: {:.1} ms a frame of the card alone", started.elapsed().as_secs_f64() * 100.0);
        }
        let mut file = std::fs::File::create(folder.join(format!("{name}-{language}.ppm"))).unwrap();
        write!(file, "P6\n{width} {height}\n255\n").unwrap();
        let bytes: Vec<u8> = pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect();
        file.write_all(&bytes).unwrap();
    }
}

/// As the decoder does: each cover and icon fitted to its slot, and to the chosen game's size.
fn fit_covers(ui: &mut Ui, grid: &crate::wall::Grid) {
    let bound = (grid.cover_w, grid.cover_h);
    let grown = ((bound.0 as f32 * crate::wall::FOCUS_GROWTH).round() as i32, (bound.1 as f32 * crate::wall::FOCUS_GROWTH).round() as i32);
    for (key, cover) in ui.wall.covers.images.iter_mut() {
        let source = cover.grown.clone();
        let share = if key.starts_with(&crate::wall::icon_key("")) { crate::wall_decode::ICON_SHARE } else { 1.0 };
        let scaled = |bound: (i32, i32)| {
            let bound = ((bound.0 as f32 * share) as i32, (bound.1 as f32 * share) as i32);
            let (w, h) = crate::wall::fit((source.width as i32, source.height as i32), bound);
            crate::png::resize(&source, w as usize, h as usize)
        };
        if cover.bound != bound {
            cover.normal = scaled(bound);
            cover.grown = scaled(grown);
            cover.bound = bound;
        }
    }
}

/// A collection to show: every status, a favourite, levels, a selected game with its card.
fn games(ui: &mut Ui, root: &std::path::Path) {
    let records = [
        ("Alex Kidd in Miracle World", "sms", "covered", "thorough", 0, true),
        ("A very long title that never fits in its column whatever the width of the window", "nes", "fallback", "standard", 2, false),
        ("Sonic the Hedgehog", "sms", "new_hints", "extended", 5, false),
        ("Wonder Boy", "sms", "no_hints", "standard", 0, false),
        ("Metroid", "nes", "missing", "", 0, false),
        ("Zelda", "nes", "changed", "standard", 1, true),
    ];
    ui.games.list = records.iter().enumerate().map(|(index, &(title, system, status, level, hints, favorite))| crate::games::Game {
        key: format!("/export/{index}"), executable: format!("/home/player/Export/{system}/{title}/{title}"), system: system.into(),
        identity: format!("{index:064}"), title: title.into(), real_title: title.into(), renamed: false, tag: String::new(), level: level.into(), version: "1.14.2".into(),
        compatible: if index == 2 { "1.15.0".into() } else { String::new() }, hints, status: status.into(), favorite,
        gun: false, reportless: index == 3, rebuilt: false, missing_hardware: Vec::new(), core: String::new(), no_session: false, target: "Linux".into(), modified: index as i64, base_key: Some(format!("{system}:{index}")), bundle: Vec::new(), android: String::new(),
    }).collect();
    ui.games.loaded = true;
    ui.games.selected.insert("/export/0".into());
    ui.games.card.key = Some("/export/0".into());
    ui.games.card.metadata = Json::parse(r#"{"release":"1986","developer":"Sega","publisher":"Sega","genre":"Platform","players":"1",
        "description":"Alex sets off to rescue the kingdom of Radaxian, punching rocks and playing rock-paper-scissors with its bosses.",
        "provider":"Wikipedia","language":"en","license":"CC BY-SA 4.0"}"#).unwrap();
    // RETRO_RECOMP_PREVIEW_COVER: a cover (PNG) in place of the logo
    let cover = std::env::var("RETRO_RECOMP_PREVIEW_COVER").map_or_else(|_| root.join("assets/Retro-Recomp-icon-128.png"), PathBuf::from);
    ui.games.card.cover = std::fs::read(cover).ok().and_then(|file| crate::png::decode(&file));
    ui.games.log_line("[sms] Wonder Boy : Converted (98 % native)");
    ui.games.log_line("[nes] Metroid : ROM not found");
    let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
    ui.games.refilter(strings, systems, order);
}

/// The front-end on the collection: a few covers, the others without, the chosen game, a pad.
fn front_end(ui: &mut Ui, root: &std::path::Path, name: &str) {
    use crate::wall::{Cover, MenuRow, WAct, WallMenu};
    // more games on the Master System, so the wall scrolls
    let base = ui.games.list.len();
    for index in 0..14 {
        let mut game = ui.games.list[0].clone();
        game.key = format!("/export/extra{index}");
        game.title = format!("Extra game number {index} with a title long enough to be cut");
        game.favorite = index % 5 == 0;
        ui.games.list.push(game);
    }
    if name == "wall-away" {
        for game in ui.games.list.iter_mut().filter(|game| game.system == "sms").take(3) {
            game.status = "missing".into();
        }
    }
    let machines = [("gb", "Game Boy"), ("snes", "Super Nintendo"), ("md", "Mega Drive"), ("ng", "Neo Geo"), ("psx", "PlayStation"), ("sys18", "System 18"),
                    ("cdi", "Philips CD-i"), ("amiga", "Commodore Amiga"), ("gba", "Game Boy Advance"), ("unknown", "No icon yet")];
    if name == "wall-icons" {
        // one game of several machines, none with a cover; the last one's machine has no icon
        ui.games.list.truncate(1);
        ui.wall.covers.clear();
        for (id, label) in machines {
            let mut game = ui.games.list[0].clone();
            (game.key, game.system) = (format!("/export/{id}"), id.to_string());
            game.title = format!("{label} game");
            ui.games.list.push(game);
            if let Some(mut system) = ui.systems.get("sms").cloned() {
                (system.name, system.label) = (label.into(), label.into());
                ui.systems.insert(id.into(), system);
                ui.system_order.push(id.into());
            }
        }
    }
    let names = ui.systems.iter().map(|(id, system)| (id.clone(), system.name.clone())).collect();
    let order = ui.system_order.clone();
    let words = ["front_end_favorites", "front_end_search", "front_end_all_machines", "front_end_shoot"].map(|key| ui.strings.t(key));
    let wall = &mut ui.wall;
    wall.fullscreen = name == "wall-tv";
    wall.memory.order = "title".into();
    // the search: its box, what it found once closed, its tab chosen over that, and its shelf before anything was typed
    let search = matches!(name, "wall-search" | "wall-found" | "wall-magnifier" | "wall-magnifier-found");
    wall.editing = name == "wall-search";
    wall.on_tab = name.starts_with("wall-magnifier");
    wall.query = if search && name != "wall-magnifier" { "alex".into() } else { String::new() };
    wall.build_shelves(&ui.games.list, &order, &names, words.each_ref().map(String::as_str), &[]);
    wall.shelf = wall.index_of(if search { crate::wall::SEARCH } else if name == "wall-icons" { crate::wall::ALL } else { "sms" });
    wall.games = wall.sorted(&wall.shelves[wall.shelf].games.clone());
    wall.focus = if name == "wall-away" { 0 } else { 1.min(wall.games.len().saturating_sub(1)) };
    wall.pad = name != "wall";
    if let Some(&at) = wall.games.get(wall.focus) {
        wall.facts.insert(ui.games.list[at].key.clone(), vec!["1986".into(), "Sega".into()]);
    }
    // sample art for the covers: a plain sunset, 0.7 wide for 1 high, as a box is
    let picture = Some(crate::gfx::Image { width: 280, height: 400, pixels: (0..280 * 400).map(|at: u32| {
        let (x, y) = ((at % 280) as i32, (at / 280) as i32);
        if (x - 140).pow(2) + (y - 190).pow(2) < 70 * 70 { 0xffff_d060 } else if y > 250 { 0xff1c_2a4a } else { 0xff40_2060 + ((y as u32 / 2) << 16) }
    }).collect() });
    // RETRO_RECOMP_PREVIEW_ICONS: a folder of machine icons, « <id>.png »; the cartridge for the others
    let icons = std::env::var("RETRO_RECOMP_PREVIEW_ICONS").unwrap_or_default();
    for system in machines.iter().map(|(id, _)| *id).chain(["sms", "nes"]) {
        let file = std::fs::read(std::path::Path::new(&icons).join(format!("{system}.png")))
            .or_else(|_| std::fs::read(root.join("assets").join(crate::wall_app::CARTRIDGE)));
        if let Some(image) = file.ok().and_then(|file| crate::png::decode(&file)) {
            let key = crate::wall::icon_key(system);
            wall.covers.paths.insert(key.clone(), Some(String::new()));
            wall.covers.keep(key, Cover { normal: image.clone(), grown: image, bound: (-1, -1) });
        }
    }
    for (position, &at) in wall.games.iter().enumerate() {
        let key = ui.games.list[at].key.clone();
        if position % 3 == 2 || name == "wall-icons" {
            wall.covers.paths.insert(key, None);
        } else if let Some(picture) = &picture {
            wall.covers.paths.insert(key.clone(), Some(String::new()));
            let _ = base;
            wall.covers.keep(key, Cover { normal: picture.clone(), grown: picture.clone(), bound: (-1, -1) });
        }
    }
    wall.selected.clear();
    if name == "wall-menu" || name == "wall-menu-list" {
        let count = [("count", 4usize.into())];
        let words = |key: &str| ui.strings.t(key);
        let line = |label: String| MenuRow { label, enabled: true, act: WAct::Nothing, note: None };
        let remove = MenuRow { note: Some(words("cover_remove_note")), ..line(words("cover_remove")) };
        let next = ui.strings.f("front_end_next_order", &[("order", words("front_end_order_last_played").into())]);
        let groups = vec![vec![line(words("play")), line(words("mp_host_this")), line(words("favorite_add"))],
                          vec![line(words("front_end_search_open")), line(words("mp_title")), line(next), line(words("front_end_tv"))],
                          vec![line(format!("[ ] {}", words("custom_settings"))), line(words("reconvert")), line(words("open_folder"))],
                          vec![line(words("card_choose_cover")), line(words("front_end_find_cover")), line(words("front_end_find_by_title")),
                               line(words("front_end_apply_cover")), line(words("front_end_apply_shelf")), line(ui.strings.f("front_end_find_missing", &count)),
                               line(words("front_end_refresh_cover")), remove],
                          vec![line(words("delete_game"))], vec![line(words("front_end_leave")), line(words("front_end_quit"))]];
        let mut menu = WallMenu::grouped("Alex Kidd in Miracle World".into(), groups, if name == "wall-menu-list" { 0 } else { 7 }, name == "wall-menu-list");
        menu.visible = 18;
        wall.menu = Some(menu);
    } else if name == "wall-delete" {
        let row = |label: &str| MenuRow { label: ui.strings.t(label), enabled: true, act: WAct::Nothing, note: Some(ui.strings.t("front_end_delete_note")) };
        let heading = ui.strings.f("front_end_delete_question", &[("title", "Alex Kidd in Miracle World".into())]);
        wall.menu = Some(WallMenu::new(heading, vec![row("delete_game_confirm"), row("knowledge_cancel")], 1, true));
    } else if name == "wall-quit" {
        // L3 + R3 in the front-end: the window's own quit card over the wall, a line running
        wall.menu = None;
        ui.converting = true;
        ui.overlay = Some(crate::overlay::Overlay::Dialog(crate::app::closing_card(ui, false)));
    } else if name == "wall-question" {
        let rows = vec![MenuRow { label: "Yes".into(), enabled: true, act: WAct::Nothing, note: None },
                        MenuRow { label: "No".into(), enabled: true, act: WAct::Nothing, note: None }];
        wall.menu = Some(WallMenu::new("Leave the front-end?".into(), rows, 0, true));
    } else {
        wall.menu = None;
    }
}

/// The ROM folders sheet's state, without a folder model or with one. RETRO_RECOMP_PREVIEW_ROMS: two answers of the converter's
/// `rom_library` to show instead, in a JSON list.
fn rom_folders(modelled: bool) -> Json {
    if let Some(answers) = std::env::var("RETRO_RECOMP_PREVIEW_ROMS").ok().and_then(|path| std::fs::read_to_string(path).ok()) {
        return Json::parse(&answers).unwrap().at(modelled as usize).clone();
    }
    let machines: Vec<String> = [("gb", "Game Boy"), ("gba", "Game Boy Advance"), ("md", "Mega Drive"), ("sms", "Master System"), ("nes", "NES")]
        .iter().enumerate().map(|(index, (id, name))| {
            let folder = if modelled || index == 1 { *id } else { "" };
            format!(r#"{{"id":"{id}","name":"{name}","folder":"{folder}","custom":{},"exists":{}}}"#, index == 1, !folder.is_empty() && index != 4)
        }).collect();
    Json::parse(&format!(r#"{{"root":"D:/RetroGames","root_ok":true,"model":"{}","models":[{{"id":"batocera","label":"Batocera / Recalbox"}},
        {{"id":"retropie","label":"RetroPie / ES-DE / EmuDeck"}},{{"id":"retrobat","label":"RetroBat"}}],"machines":[{}]}}"#,
        if modelled { "batocera" } else { "" }, machines.join(","))).unwrap()
}

/// A signed-in player with a band, a sparkling name, a badge and a pin.
fn signed_in(ui: &mut Ui) {
    let view = Json::parse(r##"{"available":true,"signed":true,"email":"player@example.org","name":"ΔƦԵɧƯԄ","chosen":true,
        "title":{"en":"Cartridge archaeologist","fr":"Archéologue de la cartouche","de":"Archäologe der Spielmodule","ru":"Археолог картриджей"},"rank":7,"total":204100,"pending":1000000,"coins":2148,
        "looks":{"name_style":{"style":"sparkle","colors":["#f2c94c","#fff6d5"]},"header_theme":{"theme":"night"},
                 "badges":[{"id":"sms","label":"SMS","color":"#e04040"}],"top":["sms"],
                 "pin":{"pixels":[".aa.","abba","abba",".aa."],"palette":{"a":"#f2c94c","b":"#ffffff"}}}}"##).unwrap();
    ui.player.take(&view);
    // RETRO_RECOMP_PREVIEW_PORTRAIT and _FRAME: pictures (PNG) to show in the corner, with a hole of 0.65
    let picture = |name: &str| std::env::var(name).ok().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file));
    ui.player.picture = picture("RETRO_RECOMP_PREVIEW_PORTRAIT");
    ui.player.frame = picture("RETRO_RECOMP_PREVIEW_FRAME").map(|image| (image, crate::looks::Hold { hole: 0.65, fit: Some([0.66, 0.0, 0.0]) }));
}

/// The shop's data of a name style, as its catalog gives it without its colours.
fn name_style(look: &str) -> String {
    format!(r#"{{"style":"{}","look":"{look}"}}"#, if matches!(look, "gradient" | "sparkle") { look } else { "gold" })
}

/// A leaderboard of 30 players, the one signed in among them, out of view: `names` the first ones, « Player 5 » after them.
fn board(ui: &Ui, root: &std::path::Path, names: &[&str]) -> crate::board::Board {
    let mut board = crate::board::Board::new(&root.join("assets"));
    board.ticket = 1;
    board.signed = true;
    board.mine = Some("Pixelwitch".into());
    let entries: Vec<String> = (0..30).map(|index| {
        let name = if index == 24 { "Pixelwitch".to_string() } else { names.get(index).map_or_else(|| format!("Player {index}"), |name| name.to_string()) };
        let looks = match index {
            0 => r##"{"name_style":{"style":"gold"},"badges":[{"id":"nes","label":"NES","color":"#c03030"}],"top":["nes"],"hover":{"effect":"spin"}}"##,
            1 => r##"{"name_style":{"style":"gradient","colors":["#ff6ec7","#7aa2ff"]},"pin":{"pixels":["aa","aa"],"palette":{"a":"#7aa2ff"}}}"##,
            _ => "{}",
        };
        format!(r#"{{"rank":{},"name":"{name}","total":{},"games":{},"shared":{},"counts":{{"gold":{},"platinum":{},"diamond":{}}},
            "title":{{"en":"{}"}},"looks":{looks}}}"#, index + 1, 900_000 / (index + 1), 40 - index, index % 5 != 3, 30 - index, index % 7, index % 3,
            if index < 3 { "Cartridge archaeologist" } else { "" })
    }).collect();
    let event = Json::parse(&format!(r#"{{"ticket":1,"kind":"board","entries":[{}],"you":{{"rank":25,"total":36000}}}}"#, entries.join(","))).unwrap();
    board.take(&event, &ui.strings, &ui.language);
    board.settle();
    board
}

/// The Multiplayer window as each shot shows it: its pages, a host's and a guest's room, the details, the call dialog.
/// The Play view's pane at one of its pages: the game hosted is the list's (its keys are the list's).
fn pane(ui: &mut Ui, scene: &str) {
    let page = scene.trim_end_matches("-least").trim_end_matches("-hidpi").trim_end_matches("-ipv6");
    multiplayer(ui, match page {
        "entry" | "other" => "mp-entry", "warn" => "mp-warn", "host" => "mp-host", "join" => "mp-join", "nearby" => "mp-nearby", "online" => "mp-online",
        "lobby-guest" => "mp-lobby-guest", "lobby-mend" => "mp-lobby-mend", "lobby-converting" => "mp-lobby-converting", _ => "mp-lobby",
    });
    ui.multi.open = scene != "folded";
    if page == "lobby-four" {
        // the two taller pages give the pane the height a player would
        ui.multi.height = 420.0;
    }
    let mp = &mut ui.mp;
    mp.name = "Arthur".into();
    mp.call_dialog = None;
    for (game, key) in mp.games.iter_mut().zip(["/export/0", "/export/5"]) {
        game.key = key.into();
    }
    mp.host_game = Some("/export/0".into());
    mp.lobby_key = Some("/export/5".into());
    if page == "other" {
        ui.games.card.key = Some("/export/4".into());
        ui.games.selected = ["/export/4".to_string()].into();
        mp.host_game = None;
    } else {
        ui.games.card.key = Some("/export/0".into());
        ui.games.selected = ["/export/0".to_string()].into();
    }
    if let Some(room) = mp.room.as_mut() {
        if page == "lobby-four" {
            room.seats_max = 4;
            room.back = None;
        } else {
            room.players.truncate(2);
            room.internet = false;
            room.public = None;
            room.players[1].ready = true;
            mp.room_internet = false;
        }
        if page == "lobby" || page == "lobby-least" {
            room.back = None;
            mp.lobby_key = Some("/export/0".into());
            if let Some(game) = &mut room.game {
                (game.title, game.machine) = ("Alex Kidd in Miracle World".into(), "sms".into());
            }
        }
    }
}

fn multiplayer(ui: &mut Ui, name: &str) {
    use crate::mp::{Address, MpGame, Page, Tone};
    ui.visible = true;
    ui.nearby_count = 3;
    let mp = &mut ui.mp;
    mp.open = true;
    mp.loaded = true;
    mp.internet_ready = true;
    mp.internet_warning = true;
    mp.default_port = "47620".into();
    mp.examples = ("RR1-192.168.1.20-47620-AAECAwQFBgcICQoLDA0ODw".into(), "AAECA-wQFBg-cICQo".into());
    mp.sharing = "per_player".into();
    mp.keep_open = true;
    mp.games = vec![MpGame { key: "sms/1".into(), title: "Alex Kidd in Miracle World".into(), system: "sms".into(), stale: false },
                    MpGame { key: "nes/2".into(), title: "Contra".into(), system: "nes".into(), stale: true }];
    mp.consoles = vec!["nes".into(), "sms".into()];
    mp.host_console = "sms".into();
    mp.host_game = Some("sms/1".into());
    mp.addresses = vec![Address { address: "192.168.1.20".into(), adapter: "Ethernet".into(), kind: String::new() },
                        Address { address: "10.42.0.1".into(), adapter: "Wi-Fi".into(), kind: "hotspot".into() }];
    mp.page = match name {
        "mp-entry" | "mp-warn" => Page::Entry,
        "mp-host" | "mp-host-least" => Page::Host,
        "mp-join" => Page::Join,
        "mp-nearby" => Page::Nearby,
        "mp-online" => Page::Online,
        _ => Page::Lobby,
    };
    if name == "mp-warn" || name == "mp-online" || name == "mp-host-least" {
        mp.internet = true;
        mp.confirmed = name != "mp-warn";
    }
    if name == "mp-host-least" {
        mp.public_open = true;
        mp.host_status = ("The room could not open: this port cannot be used: choose another".into(), Tone::Error);
    }
    if name == "mp-join" {
        mp.join_by_key = false;
        mp.join_address = "192.168.1.20".into();
        mp.join_port = "47620".into();
        mp.join_code = "AAECA-wQFBg-cICQo".into();
        mp.join_status = ("Could not join the room: no answer from the host".into(), Tone::Error);
        mp.firewall_note = true;
    }
    if name == "mp-nearby" {
        mp.near = vec![crate::mp::Near { address: "192.168.1.31".into(), name: "Lucas".into(), state: 0, ..Default::default() },
                       crate::mp::Near { address: "192.168.1.44".into(), name: "Camille".into(), state: 1, machine: "nes".into(), taken: 1, seats: 2 }];
        mp.near_status = ("Calling Lucas…".into(), Tone::Muted);
        mp.call_dialog = Some(crate::mp::CallDialog { address: "192.168.1.31".into(), name: "Lucas".into(), hosting: true,
                                                      console: "sms".into(), game: Some("sms/1".into()) });
    }
    if name == "mp-online" {
        let room = |game: &str, host: &str, ping: Option<i64>, mine: bool| crate::mp::OnlineRoom {
            room: format!("{game}-{host}"), system: "nes".into(), game: game.into(), seats: 2, taken: 1, mode: "rollback".into(),
            host: host.into(), state: "lobby".into(), public: ping.is_some(), ping, watching: 0, spectators: 2, age: 30.0,
            play: true, watch: ping.is_some(), mine,
        };
        mp.online = crate::mp::OnlineList { rooms: vec![room("Contra", "Lucas", Some(38), true), room("Double Dragon II", "", None, false)],
                                            loaded: true, ..Default::default() };
    }
    if mp.page == Page::Lobby {
        let guest = matches!(name, "mp-lobby-guest" | "mp-lobby-mend" | "mp-lobby-converting");
        mp.role = Some(if guest { "guest" } else { "host" }.into());
        mp.lobby_console = "nes".into();
        mp.lobby_key = Some("nes/2".into());
        mp.room_internet = !guest;
        let player = |seat: i64, guest: i64, name: &str, ready: bool, check: &str| crate::mp::Player {
            seat, guest, name: name.into(), ready, check: check.into(), role: "none".into(), asked: "none".into(), ..Default::default()
        };
        let mut camille = player(2, 5, "Camille", false, "other");
        camille.reasons = vec!["engine".into(), "options".into()];
        camille.differs = vec![crate::mp::Differ { label: "mp_option_standard".into(), label_is_key: true, name: "standard".into(),
                                                   here: Json::Str("ntsc".into()), there: Json::Str("pal".into()) }];
        mp.room = Some(crate::mp::Room {
            room: if guest { "joined" } else { "open" }.into(), phase: "lobby".into(), me: Some(if guest { 3 } else { 0 }), seats_max: 2,
            sharing: "per_player".into(), selection: 1,
            players: vec![player(0, 0, "Arthur", false, "none"), player(1, 3, "Lucas", guest, "same"), camille],
            game: Some(crate::mp::GameInfo { title: "Contra".into(), machine: "nes".into(), gun_mode: "none".into(), ..Default::default() }),
            address: Some(("192.168.1.20".into(), 47620)), internet: !guest,
            invitation: "RR2-7H3QK-M9XPA-2ZD4R-K8W3N-QTV6E-5JH2A-YB7CD".into(), code: "7H3QK-M9XPA-2ZD4R".into(),
            public: (!guest).then(|| "203.0.113.7".into()), reach: (!guest).then(|| "upnp".into()), firewall: None,
            back: Some(("1".into(), "ended".into())), late: crate::mp::Late { offered: true, most_watchers: 2, ..Default::default() },
            ..Default::default()
        });
        if let (Some(room), true) = (&mut mp.room, matches!(name, "mp-lobby-mend" | "mp-lobby-converting")) {
            // this guest's game is of an earlier version: said with its button, then converted again
            let mine = room.players.iter_mut().find(|p| p.guest == 3).unwrap();
            (mine.check, mine.ready, mine.reasons) = ("other".into(), false, vec!["converter version".into(), "engine".into()]);
            (room.own_entry, room.mend) = (true, "me".into());
            if name == "mp-lobby-converting" {
                (room.reconverting, room.converting) = (true, "running".into());
            }
            mp.line_time = "0:24".into();
        }
        mp.link = crate::mp::Link { tier: Some("rollback".into()), prediction: Some(2.0), path: Some("lan".into()), ..Default::default() };
        mp.publish.reason = "mp_publish_need_account".into();
        mp.publish.watch = true;
        mp.chat = vec![crate::mp::ChatLine { name: Some("Lucas".into()), text: "Ready when you are! This line is long enough to wrap in the chat box at its width.".into() },
                       crate::mp::ChatLine { name: None, text: "The match ended.".into() },
                       crate::mp::ChatLine { name: Some("Arthur".into()), text: "Go".into() }];
        mp.chat_to_end();
        mp.details_open = name == "mp-details";
    }
}

/// Help, the credits and the other panels, as the window shows them.
fn extras(ui: &mut Ui, root: &std::path::Path, name: &str) {
    use crate::extras::*;
    use crate::extras_app::Panel;
    ui.extras.panels.clear();
    let panel = match name {
        "help" | "help-least" | "help-hidpi" => Panel::Help(crate::help::Help::default()),
        "help-end" => Panel::Help(crate::help::Help::at_the_end()),
        "credits" | "credits-least" | "credits-end" => {
            let mut credits = crate::credits::Credits::new("full");
            credits.title = "Night Vector".into();
            credits.status = "playing".into();
            credits.values = vec![0.0, 3.0, 17.0, 0.0, 40.0, 22.0, 60.0, 8.0, 12000.0, 9000.0];
            Panel::Credits(Box::new(credits))
        }
        "notices" => {
            let mut notices = Notices::open(root);
            notices.choose(1);
            Panel::Notices(notices)
        }
        "notes" | "update-notes" => Panel::Notes(Notes {
            // from the update's choices: their two lines, as the window writes them (extras_app UpdateNotes)
            question: if name == "update-notes" {
                format!("• {}\n• {}", ui.strings.f("update_news_software", &[("version", "1.15.3".into())]),
                        ui.strings.f("update_news_base", &[("version", "39".into())]))
            } else { "Retro-Recomp 1.16.0 is available (42.5 MB). Download it and restart?".into() },
            view: TextView::new("1.16.0\n\n- The Rust window replaces the Tk one.\n- Faster scans.\n".repeat(12), false), hits: Default::default(),
            back: name == "update-notes",
        }),
        "report" | "report-least" => {
            let mut memo = Memo::focused();
            memo.insert("The game starts, then the screen stays black after the title. It happens every time I press Start on the second level.");
            Panel::Report(Report {
                kind: "conversion".into(), key: Some("r1".into()), game: None, log: String::new(),
                facts: ReportFacts { title: "Alex Kidd in Miracle World".into(), console: "Sega Master System".into(),
                                     error: "the build failed:\nundefined reference to `sms_bank'\nld returned 1\nmake: *** [all] Error 1\nmore".into(),
                                     log_kib: 12.4, has_log: true, details: 14, required: false },
                preview: Some(TextView::new("game: {\"system\": \"sms\"}\n\nerror:\nthe build failed".into(), true)),
                showing: name == "report", memo, sending: false, hits: Default::default(),
            })
        }
        "progress" => {
            let mut progress = Progress::new(ui.tr("tools_title"), ui.strings.f("tools_step_download", &[("name", "LLVM MinGW".into())]));
            progress.share = Some(0.42);
            progress.detail = "42.0 / 100.0 MB".into();
            progress.note = "The first conversion takes longer: the shared pieces are built once.".into();
            Panel::Progress(progress)
        }
        _ => return,
    };
    ui.extras.panels.push(panel);
}

/// The multiplayer of a window of this size, drawn once alone for what it leaves to point at.
fn drawn(ui: &mut Ui, text: &mut Text, icons: &mut Icons, size: (i32, i32), scale: f32) -> view::Layout {
    let layout = view::layout(ui, text, Scale(scale), size);
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let (mut canvas, pal) = (Canvas::new(&mut pixels, size.0, size.1), ui.pal);
    ui.dress(&mut canvas); // as the window draws it (app/frame.rs)
    let mut p = Paint { c: &mut canvas, text, icons, pal, s: Scale(scale) };
    match layout.games.as_ref().map(|games| games.multi).filter(|pane| !ui.mp.popup && !pane.is_empty()) {
        Some(pane) => crate::mp_pane::paint(ui, pane, &mut p),
        None if ui.mp.popup => crate::mp_draw::paint(ui, &mut p, size),
        None => {}
    }
    layout
}

/// Everything that can be pointed at on a page, its scrolling areas scrolled through.
fn reached(ui: &mut Ui, text: &mut Text, icons: &mut Icons, size: (i32, i32), scale: f32) -> std::collections::HashSet<String> {
    let mut found = std::collections::HashSet::new();
    ui.mp.move_to(ui.mp.popup);
    let layout = drawn(ui, text, icons, size, scale);
    let pane = layout.games.as_ref().map_or(crate::gfx::Rect::default(), |games| games.multi);
    for step in 1.. {
        for (rect, hit) in &ui.mp.hits {
            assert!(!rect.is_empty(), "{hit:?} has no room at {size:?}: {rect:?}");
            if !ui.mp.popup {
                assert_eq!(rect.intersect(pane), *rect, "{hit:?} ends in the pane");
            }
            found.insert(format!("{hit:?}"));
        }
        // half a room further in each area, until all are at their end
        let areas: Vec<(crate::mp::Area, i32, i32)> = ui.mp.extent.iter().map(|(area, (room, content))| (*area, room.h.max(8), *content)).collect();
        if areas.iter().all(|(_, room, content)| (step - 1) * room / 2 >= content - room) {
            break;
        }
        for (area, room, content) in areas {
            ui.mp.scroll.insert(area, (step * room / 2).min((content - room).max(0)));
        }
        drawn(ui, text, icons, size, scale);
    }
    found
}

fn window_ui(language: &str) -> Ui {
    let mut ui = Ui::new();
    ui.strings = Strings::of_repository(language);
    ui.language = language.into();
    ui.ready = true;
    for (id, label) in [("sms", "Master System"), ("nes", "NES")] {
        ui.system_order.push(id.into());
        ui.systems.insert(id.into(), System { id: id.into(), label: label.into(), name: label.into(), video_modes: vec!["pal".into(), "ntsc".into()],
                                              fallback_display: String::new(), bundles: false, session: true, memory: None, handheld: (false, false),
                                              family: "home".into(), maker: String::new(), tip: String::new(), cores: Vec::new() });
    }
    games(&mut ui, &PathBuf::from(env!("CARGO_MANIFEST_DIR")).join(".."));
    ui.games.open = true;
    ui
}

/// The states a page may be in, beyond the previews': each adds what only it shows.
const STATES: [&str; 14] = ["entry", "other", "warn", "host", "host-internet", "join", "join-key", "nearby", "online", "lobby", "lobby-four", "lobby-guest",
                            "lobby-match", "lobby-guest-match"];

fn state(ui: &mut Ui, name: &str) {
    let page = match name { "host-internet" => "host", "join-key" => "join", "lobby-match" => "lobby-four", "lobby-guest-match" => "lobby-guest", other => other };
    pane(ui, page);
    let mp = &mut ui.mp;
    match name {
        "host-internet" => (mp.internet, mp.confirmed, mp.public_open) = (true, true, true),
        "join-key" => mp.join_by_key = true,
        "lobby-four" => {
            mp.forced = Some(("/export/5".into(), Json::Str("ntsc".into())));
            if let Some(room) = &mut mp.room {
                room.listed = vec![3];
                room.firewall = Some("blocked".into());
                room.firewall_cause = "no_rule".into();          // an installer's rule of before 1.20.0, or none
                if let Some(game) = &mut room.game {
                    (game.gun_mode, game.gun_choices) = ("turns".into(), vec!["turns".into(), "gun_and_pad".into(), "two_guns".into()]);
                }
            }
        }
        "lobby-match" => {
            mp.turn = Some(crate::mp::Turn { sharing: "turns".into(), holder: Some(0), names: vec!["Arthur".into(), "Lucas".into()] });
            if let Some(room) = &mut mp.room {
                room.phase = "playing".into();
                room.late.free = 1;
                (room.players[1].role, room.players[1].check) = ("waiting".into(), "same".into());
                room.listed = vec![3];
            }
        }
        "lobby-guest" | "lobby-guest-match" => {
            if let Some(room) = &mut mp.room {
                room.own_entry = true;
                let mine = room.players.iter_mut().find(|p| p.guest == 3).unwrap();
                if name == "lobby-guest-match" {
                    mine.role = "waiting".into();
                    room.phase = "playing".into();
                }
            }
        }
        _ => {}
    }
    ui.target = "windows".into();
}

/// Arthur's condition for the pane (14 December 2026): every function of the pop-up stays reachable.
#[test]
fn the_pane_reaches_everything_the_window_over_the_front_end_does() {
    let mut text = Text::load(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
    let mut icons = Icons::default();
    for name in STATES {
        let mut ui = window_ui("fr");
        state(&mut ui, name);
        if name == "other" {
            ui.games.card.key = Some("/export/0".into());
            ui.games.selected = ["/export/0".to_string()].into();
            ui.mp.host_game = Some("/export/0".into());
        }
        ui.mp.popup = true;
        let window = reached(&mut ui, &mut text, &mut icons, (1120, 940), 1.0);
        ui.mp.popup = false;
        // the game is chosen in the list, the controls in one list, and the title row has its own way out
        let replaced = |hit: &str| match hit {
            "Chip" | "Close" => Some("Fold"),
            "HostConsole" | "HostGame" | "LobbyConsole" | "LobbyGame" | "Choice(0)" => Some(""),
            hit if hit.starts_with("LobbySharing(") => Some("LobbySharingList"),
            hit if hit.starts_with("Bar(") || hit.starts_with("Scroll(") => Some(""),
            _ => None,
        };
        for (size, scale) in [((1120, 940), 1.0), ((1060, 530), 1.0), ((1325, 663), 1.25), ((1590, 795), 1.5), ((2120, 1060), 2.0)] {
            for card in [0.0, 560.0] {
                ui.games.card_width = card;
                let shown = reached(&mut ui, &mut text, &mut icons, size, scale);
                for hit in &window {
                    let wanted = replaced(hit).unwrap_or(hit);
                    assert!(wanted.is_empty() || shown.contains(wanted), "{name} at {size:?} x{scale}, the cover {card} wide: no {wanted} ({shown:?})");
                }
            }
        }
    }
}

/// In every language, at the narrowest, the pane's words keep inside it and its main buttons show without scrolling.
#[test]
fn the_panes_main_button_shows_at_once_in_every_language_at_the_least_window() {
    use crate::mp::Hit;
    let mut text = Text::load(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
    let mut icons = Icons::default();
    for language in ["en", "fr", "it", "es", "de", "ja", "ru", "zh"] {
        for (name, main) in [("entry", Hit::OpenRoom), ("host", Hit::OpenRoom), ("join", Hit::Join), ("nearby", Hit::NearSearch), ("online", Hit::OnlineMine), ("lobby", Hit::Round), ("lobby", Hit::Send)] {
            let mut ui = window_ui(language);
            state(&mut ui, name);
            let layout = drawn(&mut ui, &mut text, &mut icons, (1060, 530), 1.0);
            let button = ui.mp.hits.iter().find(|(_, hit)| *hit == main).map(|(rect, _)| *rect);
            let pane = layout.games.unwrap().multi;
            assert!(button.is_some_and(|rect| rect.h >= 20 && rect.intersect(pane) == rect), "{language} {name}: {main:?} is {button:?} in {pane:?}");
            assert!(ui.mp.hits.iter().any(|(_, hit)| *hit == Hit::Fold), "{language} {name}: the cross");
        }
    }
}

/// The pane folded, a room stays what it was; its tile says it is there, and the list goes back to its height.
#[test]
fn a_room_goes_on_while_the_pane_is_folded() {
    let mut text = Text::load(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
    let mut icons = Icons::default();
    let mut ui = window_ui("fr");
    state(&mut ui, "lobby");
    let open = drawn(&mut ui, &mut text, &mut icons, (1120, 940), 1.0).games.unwrap();
    assert!(ui.mp_shown() && !ui.mp.modal() && crate::band::present(&ui, Btn::Multiplayer) && crate::band::present(&ui, Btn::Library));
    assert!(crate::band::mark(&ui, Btn::Multiplayer) == crate::band::Mark::Strokes && crate::band::mark(&ui, Btn::Library) == crate::band::Mark::Bar,
            "its three strokes beside the bar of the Play page");
    ui.multi.open = false;
    let folded = drawn(&mut ui, &mut text, &mut icons, (1120, 940), 1.0).games.unwrap();
    assert!(folded.multi.is_empty() && folded.table.h > open.table.h + 200 && !folded.multi_handle.is_empty());
    assert!(ui.mp.open && ui.mp.role.is_some() && !ui.mp_shown() && !crate::band::present(&ui, Btn::Multiplayer));
    // another row selected changes nothing of the room: it only offers the switch
    ui.multi.open = true;
    let game = ui.mp.room.as_ref().unwrap().game.clone().unwrap().title;
    ui.games.card.key = Some("/export/5".into());
    ui.games.selected = ["/export/5".to_string()].into();
    drawn(&mut ui, &mut text, &mut icons, (1120, 940), 1.0);
    assert_eq!(ui.mp.room.as_ref().unwrap().game.clone().unwrap().title, game);
    assert!(ui.mp.hits.iter().any(|(_, hit)| *hit == crate::mp::Hit::LobbySwitch));
    ui.games.card.key = Some("/export/4".into());
    ui.games.selected = ["/export/4".to_string()].into();
    drawn(&mut ui, &mut text, &mut icons, (1120, 940), 1.0);
    assert!(!ui.mp.hits.iter().any(|(_, hit)| *hit == crate::mp::Hit::LobbySwitch), "a game the multiplayer does not play offers nothing");
}

#[test]
fn what_is_said_while_the_pane_is_folded_goes_to_the_log() {
    let mut ui = window_ui("fr");
    let lines = ui.log.lines.len();
    ui.say("L'hôte a fermé le salon.");
    assert_eq!((ui.log.lines.len(), ui.games.log.back().map(String::as_str)), (lines + 1, Some("L'hôte a fermé le salon.")));
}

#[test]
fn the_keys_of_the_last_click_in_the_pane_stay_there() {
    use winit::keyboard::{Key, NamedKey};
    let mut text = Text::load(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
    let mut ui = window_ui("fr");
    state(&mut ui, "lobby");
    drawn(&mut ui, &mut text, &mut Icons::default(), (1120, 940), 1.0);
    ui.mp.editing = None;
    let (enter, delete, letter) = (Key::Named(NamedKey::Enter), Key::Named(NamedKey::Delete), Key::Character("a".into()));
    assert!(!ui.pane_takes(&enter), "the list's while the player is in the list");
    ui.multi_held = true;
    // « Send » pressed, then Enter: the selected game does not start
    assert!(ui.pane_takes(&enter) && ui.pane_takes(&delete) && !ui.pane_takes(&letter) && !ui.pane_takes(&Key::Named(NamedKey::Escape)));
    assert!(!ui.pane_takes(&Key::Named(NamedKey::ArrowDown)) && !ui.pane_takes(&enter), "an arrow goes back to the list, and Enter with it");
    ui.mp.editing = Some(crate::form::Editing::new(crate::mp::Field::Chat.key(), ""));
    assert!(ui.pane_takes(&letter));
    ui.multi.open = false;
    assert!(!ui.pane_takes(&letter), "folded, it takes nothing");
}

#[test]
fn the_front_ends_window_keeps_the_game_chosen_when_the_games_are_read_again() {
    let game = |key: &str, system: &str| crate::mp::MpGame { key: key.into(), title: key.into(), system: system.into(), stale: false };
    let mut mp = crate::mp::Mp { games: vec![game("a", "nes"), game("b", "nes"), game("c", "sms")], consoles: vec!["nes".into(), "sms".into()], ..Default::default() };
    assert_eq!(mp.game_to_host().as_deref(), Some("a"), "the first, when nothing was chosen");
    mp.host_game = Some("c".into());
    assert_eq!(mp.game_to_host().as_deref(), Some("c"));
    mp.first_pick = Some("b".into());
    assert_eq!(mp.game_to_host().as_deref(), Some("b"), "« Host this game… » first");
    (mp.first_pick, mp.host_game) = (None, Some("gone".into()));
    assert_eq!(mp.game_to_host().as_deref(), Some("a"));
}
