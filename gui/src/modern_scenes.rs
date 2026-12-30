//! « Moderne » drawn offscreen, in the states and sizes of its approved mock-up: RETRO_RECOMP_PREVIEW=<folder> cargo test modern_pictures -- --ignored
//! (RETRO_RECOMP_PREVIEW_LANGUAGE, _ONLY, _THEME; Python runs). Every other scene of preview.rs is drawn in this style with RETRO_RECOMP_PREVIEW_STYLE=modern.

use super::*;
use crate::theme::WindowStyle;

/// The mock-up's queue, its first `made` games made; one runs when `running`.
fn queue(ui: &mut Ui, made: usize, running: bool, failed: usize) {
    let games = [("Alex Kidd in Miracle World", "sms", "ntsc"), ("Bomb Jack", "cpc", "pal"), ("Castle of Illusion", "sms", "ntsc"), ("Kirby's Dream Land", "gb", "ntsc"),
                 ("Lotus Turbo Challenge 2", "amiga", "pal"), ("Sonic the Hedgehog", "sms", "ntsc"), ("Super Mario Bros. 3", "nes", "ntsc"), ("Wonder Boy", "gg", "ntsc"), ("Zool 2", "amiga", "pal")];
    ui.queue.rows = games.iter().enumerate().map(|(index, (title, system, video))| {
        let (status, result) = if index < made { ("created", r#"{"status":"success","executable":"/x"}"#) }
            else if index < made + failed { ("error", r#"{"status":"error","message":"the build failed"}"#) }
            else if running && index == made + failed { ("converting", "null") } else { ("waiting", "null") };
        let folder = if index % 3 == 1 { r"D:\\ROMS\\" } else { "" };
        let mut row = Row::from_json(&Json::parse(&format!(
            r#"{{"key":"m{index}","path":"{folder}{title}.zip","title":"{title}","system":"{system}","size":262144,"video_hint":"{video}","status":"{status}"}}"#)).unwrap());
        row.result = Json::parse(result).unwrap();
        row
    }).collect();
    ui.queue.selected.clear();
    ui.table_first = 0;
}

pub(super) fn modern(root: &std::path::Path, language: &str) -> Ui {
    let mut ui = Ui::new();
    ui.style = WindowStyle::Modern;
    ui.strings = strings(root, language);
    ui.log_strings = strings(root, "en");
    ui.language = language.into();
    ui.ready = true;
    (ui.version, ui.platform) = ("1.20.0".into(), "Windows".into());
    ui.languages = vec![("en".into(), "English".into()), ("fr".into(), "Français".into()), ("de".into(), "Deutsch".into())];
    for entry in machines(root, language).arr() {
        let text = |key: &str| entry.get(key).str().to_string();
        ui.system_order.push(text("id"));
        ui.systems.insert(text("id"), System { id: text("id"), label: text("label"), name: text("name"), family: text("family"), maker: text("maker"),
                                               video_modes: vec!["pal".into(), "ntsc".into()], ..Default::default() });
    }
    ui.log.timed = true;
    for line in ["Retro-Recomp 1.20.0", "Converting 9 ROMs", "Alex Kidd in Miracle World · Master System · NTSC", "Alex Kidd in Miracle World: created · fallback counted, shown in the game",
                 "Lotus Turbo Challenge 2 · Amiga · PAL", "Lotus Turbo Challenge 2: created · fallback counted, shown in the game", "Bomb Jack · Amstrad CPC · compiling 212 / 340"] {
        ui.log.push(line);
    }
    ui.phone.offered = true;
    ui.phone.both = true;
    ui.phone.systems = ["sms", "gb", "gg", "nes"].map(String::from).into_iter().collect();
    ui.sending_available = true;
    signed_in(&mut ui);
    ui.player.take(&Json::parse(r##"{"available":true,"signed":true,"name":"Arthur","chosen":true,"title":{"en":"Interpreter tracker","fr":"Traqueur de l'interpréteur","de":"Interpreter-Jäger",
        "ru":"Охотник за интерпретатором"},"rank":8,"total":259800,"coins":6897,"pending":1500000,"looks":{"badges":[{"id":"x68","label":"X68K","color":"#3355aa"}],"top":[]}}"##).unwrap());
    let portrait = std::env::var("RETRO_RECOMP_PREVIEW_PORTRAIT").ok().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file));
    ui.player.picture = portrait;
    ui.logo = std::fs::read(root.join("assets/Retro-Recomp-mark.png")).ok().and_then(|file| crate::png::decode(&file));
    ui.names.frozen = Some(0.9);
    ui.tip = 3;
    // the mock-up's theme, « Ta menthe », or the one asked
    ui.pal = std::env::var("RETRO_RECOMP_PREVIEW_THEME").map_or_else(|_| crate::theme::Palette::custom(0x1B2430, 0x5AD1C4), |name| crate::theme::Palette::named(&name));
    ui
}

/// One state of the page Convert.
fn state(ui: &mut Ui, name: &str) {
    // « -open »: the bar as the player opened it in a small window
    let (name, open) = name.strip_suffix("-open").map_or((name, false), |name| (name, true));
    (ui.converting, ui.paused, ui.held) = (false, false, false);
    ui.extras.times = Default::default();
    ui.bar_closed = None;
    match name {
        "running" | "folded" | "paused" => {
            queue(ui, 2, true, 0);
            (ui.converting, ui.counts) = (true, (1, 2, 9));
            (ui.paused, ui.held) = (name == "paused", name == "paused");
            ui.extras.times = crate::progress::Times { low: 700.0, high: 1500.0, elapsed: "3:12".into() };
            ui.bar_closed = (name == "folded").then_some(true);
ui.phone_work_told(&Json::parse(r#"{"on":true,"title":"Kirby's Dream Land","system":"gb","step":"converting","pass":2,"passes":4,"done":48,"total":100,"number":2,"count":5,"stop":true}"#).unwrap());
            if let Some(row) = ui.queue.rows.iter_mut().find(|row| row.status == "converting") {
                row.clock = "1:12".into();
            }
        }
        "failed" => queue(ui, 7, false, 2),
        "empty" => ui.queue.rows.clear(),
        _ => {
            queue(ui, 0, false, 0);
            ui.queue.selected.insert("m2".into());
        }
    }
    if open {
        ui.bar_closed = Some(false);
    }
    if !matches!(name, "running" | "folded" | "paused") {
        ui.strip = Default::default();
    }
}

/// What is open over the page: « More », its languages, how to stop, the player in short.
fn over(ui: &Ui, name: &str, size: (i32, i32), scale: f32) -> Option<Overlay> {
    let beside = |items| {
        let s = Scale(scale);
        Menu::new((s.px(262.0), size.1 - s.px(if name == "player" { 40.0 } else { 160.0 })), items).rising()
    };
    match name {
        "more" | "more-least" => Some(Overlay::Menu(beside(crate::modern::acts::more_items(ui)))),
        "language" => {
            let items = crate::modern::acts::more_items(ui);
            let at = items.len() - 2;
            let mut menu = beside(items);
            let mut text = Text::load(&PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
            let (mut icons, mut pixels) = (Icons::default(), vec![0u32; (size.0 * size.1) as usize]);
            let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
            ui.dress(&mut canvas);
            menu.paint(&mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal: ui.pal, s: Scale(scale) }, size);
            menu.open(at);
            Some(Overlay::Menu(menu))
        }
        "player" => Some(Overlay::Menu(beside(crate::modern::acts::player_items(ui)))),
        "stop" => Some(Overlay::Dialog(stop_card(ui, ui.tr("stop_title"), Action::StopNow, Action::StopWait))),
        _ => None,
    }
}

/// The games made, the mock-up's nine: Compiled Games, its line running, the multiplayer pane open under them.
fn made(ui: &mut Ui, name: &str) {
    let games = [("Alex Kidd in Miracle World", "sms", "extended", true), ("Bomb Jack", "cpc", "standard", false), ("Castle of Illusion", "sms", "standard", false),
                 ("Kirby's Dream Land", "gb", "standard", false), ("Lotus Turbo Challenge 2", "amiga", "thorough", true), ("Sonic the Hedgehog", "sms", "standard", false),
                 ("Super Mario Bros. 3", "nes", "extended", false), ("Wonder Boy", "gg", "standard", false), ("Zool 2", "amiga", "standard", false)];
    ui.games.list = games.iter().enumerate().map(|(index, &(title, system, level, favorite))| crate::games::Game {
        key: format!("/games/{index}"), executable: format!(r"D:\Games\{title}.exe"), system: system.into(), identity: format!("{index:064}"), title: title.into(), real_title: title.into(),
        level: level.into(), version: "1.20.0".into(), status: "no_hints".into(), favorite, target: "Windows".into(), modified: index as i64, ..Default::default()
    }).collect();
    (ui.games.open, ui.games.loaded) = (true, true);
    ui.games.selected = ["/games/6".to_string()].into();
    ui.games.card.key = Some("/games/6".into());
    ui.multi.open = name == "multi";
    (ui.converting, ui.games.reconverting, ui.counts) = (name == "games-running", name == "games-running", (1, 2, 6));
    let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
    ui.games.refilter(strings, systems, order);
}

pub(super) fn draw(ui: &mut Ui, text: &mut Text, icons: &mut Icons, size: (i32, i32), scale: f32) -> Vec<u32> {
    let s = Scale(scale);
    let layout = view::layout(ui, text, s, size);
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
    ui.dress(&mut canvas);
    let pal = ui.pal;
    view::paint(ui, &layout, &mut Paint { c: &mut canvas, text, icons, pal, s });
    pixels
}

#[test]
#[ignore = "writes pictures: RETRO_RECOMP_PREVIEW=<folder>"]
fn modern_pictures() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PREVIEW").map(PathBuf::from) else { return };
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let language = std::env::var("RETRO_RECOMP_PREVIEW_LANGUAGE").unwrap_or_else(|_| "fr".into());
    let only = std::env::var("RETRO_RECOMP_PREVIEW_ONLY").unwrap_or_default();
    let mut ui = modern(&root, &language);
    let mut text = Text::load(&root.join("assets"), language == "zh").unwrap();
    let mut icons = Icons::default();
    for (name, scene, size, scale) in [
        ("running", "running", (1500, 950), 1.0), ("ready", "ready", (1500, 950), 1.0), ("paused", "paused", (1500, 950), 1.0), ("failed", "failed", (1500, 950), 1.0),
        ("empty", "empty", (1500, 950), 1.0), ("folded", "folded", (1500, 950), 1.0), ("arthur", "running", (1113, 932), 1.0), ("small", "running-open", (1060, 720), 1.0), ("wide", "folded", (1920, 1030), 1.0), ("ready-arthur", "ready", (1113, 932), 1.0), ("failed-least", "failed-open", (1060, 530), 1.0), ("empty-least", "empty-open", (1060, 530), 1.0), ("ready-upright", "ready", (554, 940), 1.0), ("empty-upright", "empty", (554, 940), 1.0), ("failed-520", "failed", (520, 800), 1.0),
        ("small-folded", "folded", (1060, 720), 1.0), ("least", "running-open", (1060, 530), 1.0), ("least-folded", "folded", (1060, 530), 1.0), ("upright", "running", (554, 940), 1.0),
        ("more", "running", (1500, 950), 1.0), ("more-least", "running", (1060, 530), 1.0), ("language", "ready", (1500, 950), 1.0), ("stop", "running", (1500, 950), 1.0),
        ("player", "running", (1060, 720), 1.0), ("games", "games", (1500, 950), 1.0), ("games-arthur", "games", (1113, 932), 1.0), ("games-running", "games-running", (1113, 932), 1.0), ("games-least", "games", (1060, 530), 1.0),
        ("games-upright", "games", (554, 940), 1.0), ("multi", "multi", (1113, 932), 1.0), ("voice-scan", "ready", (1113, 932), 1.0), ("voice-stop", "running", (1113, 932), 1.0), ("voice-folded", "folded", (1060, 720), 1.0), ("voice-games", "games", (1113, 932), 1.0), ("voice-games-least", "games", (1120, 530), 1.0), ("voice-running-folded", "folded", (1060, 720), 1.0),
        ("hover-button", "ready", (1113, 932), 1.0), ("hover-growing", "ready", (1113, 932), 1.0),
        ("hover-part", "ready", (1113, 932), 1.0), ("hover-main", "ready", (1113, 932), 1.0), ("hover-field", "ready", (1113, 932), 1.0), ("125", "running", (1400, 1175), 1.25), ("200", "running", (2240, 1880), 2.0),
    ] {
        if !only.is_empty() && !only.split(',').any(|start| name.starts_with(start)) {
            continue;
        }
        ui.games.open = false;
        ui.multi.open = false;
        ui.games.reconverting = false;
        state(&mut ui, scene);
        if scene.starts_with("games") || scene == "multi" {
            made(&mut ui, scene);
        }
        ui.overlay = over(&ui, name, size, scale);
        // a silent job said in the bar: ROMs being read, a line being stopped
        ui.scanning = name.starts_with("voice").then_some((40, 12, 40)).filter(|_| name != "voice-stop");
        ui.stopping = name == "voice-stop";
        if name.starts_with("voice") {
            ui.doing_settled();
        }
        // the pointer on a button: its line whole, or as it grows
        ui.hover = match name {
            "hover-button" | "hover-growing" => Some(crate::view::Target::Button(crate::view::Btn::RomFolders)),
            "hover-part" => Some(crate::view::Target::Button(crate::view::Btn::Library)),
            "hover-main" => Some(crate::view::Target::Button(crate::view::Btn::ConvertAll)),
            "hover-field" => Some(crate::view::Target::SystemField),
            _ => None,
        };
        ui.lit_since = (name == "hover-growing").then(|| std::time::Instant::now() - std::time::Duration::from_millis(40));
        let pixels = draw(&mut ui, &mut text, &mut icons, size, scale);
        let mut file = std::io::BufWriter::new(std::fs::File::create(folder.join(format!("modern-{name}-{language}.ppm"))).unwrap());
        write!(file, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
        file.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<u8>>()).unwrap();
    }
}
