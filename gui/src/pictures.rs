//! The pictures of the README and of docs/SCREENSHOTS.md, drawn offscreen: `RETRO_RECOMP_PICTURES=<folder> cargo test --release
//! pictures -- --ignored`. The folder holds `data.json`, made outside the repository from a player's own collection with the
//! converter's services: `systems`, `games` (the Compiled Games records), `covers` and `icons` (PNG paths), `metadata`, and the
//! `queue` and `log` of the first picture. Each scene is written there as a PPM. Players and addresses are samples.

use super::*;
use crate::wall::{Cover, MenuRow, WAct, WallMenu};

const MEGADRIVE: &str = "md";

struct Scene {
    name: &'static str,
    language: &'static str,
    size: (i32, i32),
    scale: f32,
}

const fn scene(name: &'static str, language: &'static str, size: (i32, i32), scale: f32) -> Scene {
    Scene { name, language, size, scale }
}

const SCENES: [Scene; 13] = [
    scene("Converter", "en", (1280, 800), 1.25), scene("Collection", "en", (1280, 800), 1.25), scene("FrontEnd", "fr", (1280, 800), 1.0),
    scene("FrontEnd_TV", "ru", (1280, 720), 0.8), scene("FrontEnd_Wheel", "de", (1280, 720), 1.0), scene("Multiplayer", "en", (1280, 940), 1.0),
    scene("Multiplayer", "ja", (1280, 800), 1.0), scene("Options", "ja", (1280, 900), 1.0), scene("Options", "ru", (1280, 900), 1.0),
    scene("Help", "it", (1120, 2000), 1.0), scene("Credits", "zh", (1120, 920), 1.0), scene("Leaderboard", "fr", (1120, 940), 1.0),
    scene("RomFolders", "en", (1280, 900), 1.0),
];

fn file(path: &Json) -> Option<Image> {
    path.opt_str().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file))
}

/// The front-end on `shelf`, its covers and icons read, `title` chosen.
fn shelf(ui: &mut Ui, data: &Json, shelf: &str, title: &str, columns: usize) {
    let names = ui.systems.iter().map(|(id, system)| (id.clone(), system.name.clone())).collect();
    let words = ["front_end_favorites", "front_end_search", "front_end_all_machines", "front_end_shoot"].map(|key| ui.strings.t(key));
    let order = ui.system_order.clone();
    let wall = &mut ui.wall;
    *wall = Default::default();
    wall.open = true;
    wall.loaded = true;
    wall.pad = true;
    wall.memory.order = "title".into();
    wall.memory.columns.insert(shelf.into(), columns);
    wall.build_shelves(&ui.games.list, &order, &names, words.each_ref().map(String::as_str), &[]);
    wall.shelf = wall.index_of(shelf);
    wall.games = wall.sorted(&wall.shelves[wall.shelf].games.clone());
    wall.focus = wall.games.iter().position(|&at| wall.list[at].title == title).expect("the chosen game is on the shelf");
    for &at in &wall.games {
        let key = wall.list[at].key.clone();
        let cover = file(data.get("covers").get(&key));
        wall.covers.paths.insert(key.clone(), cover.as_ref().map(|_| String::new()));
        if let Some(cover) = cover {
            wall.covers.ratios.insert(key.clone(), cover.width as f32 / cover.height as f32);
            wall.covers.keep(key, Cover { normal: cover.clone(), grown: cover, bound: (-1, -1) });
        }
    }
    if let Some(icon) = file(data.get("icons").get(shelf)) {
        let key = crate::wall::icon_key(shelf);
        wall.covers.paths.insert(key.clone(), Some(String::new()));
        wall.covers.keep(key, Cover { normal: icon.clone(), grown: icon, bound: (-1, -1) });
    }
    wall.settle_aspect();
}

/// The Actions menu of the chosen game, as the window builds it for a game with nothing particular.
fn actions(ui: &mut Ui) {
    let t = |key: &str| ui.strings.t(key);
    let next = ui.strings.f("front_end_next_order", &[("order", t("front_end_order_last_played").into())]);
    let groups = [vec![t("play"), t("mp_host_this"), t("favorite_add")],
                  vec![t("front_end_search_open"), t("mp_title"), next, t("front_end_tv_leave")],
                  vec![format!("[ ] {}", t("custom_settings")), t("reconvert"), t("open_folder")],
                  vec![t("card_choose_cover"), t("front_end_find_cover"), t("front_end_find_by_title"), t("front_end_apply_cover"), t("front_end_apply_shelf"),
                       ui.strings.f("front_end_find_missing", &[("count", 4usize.into())]), t("front_end_refresh_cover"), t("cover_remove")],
                  vec![t("delete_game")], vec![t("front_end_leave"), t("front_end_quit")]];
    let groups = groups.into_iter().map(|group| group.into_iter().map(|label| MenuRow { label, enabled: true, act: WAct::Nothing, note: None }).collect()).collect();
    let title = ui.wall.focused().map_or(String::new(), |game| game.title.clone());
    ui.wall.menu = Some(WallMenu::grouped(title, groups, 0, false));
}

/// The Play view on one console, one of its games chosen with its cover and card.
fn play(ui: &mut Ui, data: &Json, language: &str, system: &str, title: &str) -> String {
    ui.converting = false;
    ui.set_status("ready", Vec::new());
    ui.games.open = true;
    let chosen = ui.games.list.iter().find(|game| game.system == system && game.title == title).expect("the chosen game").key.clone();
    ui.games.console = ui.system_order.iter().position(|id| id == system).map_or(0, |at| at + 1);
    let (strings, systems, order) = (&ui.strings, &ui.systems, &ui.system_order);
    ui.games.refilter(strings, systems, order);
    ui.games.selected = [chosen.clone()].into();
    ui.games.first = ui.games.shown.iter().position(|&at| ui.games.list[at].key == chosen).map_or(0, |row| row.saturating_sub(3));
    ui.games.card.cover = file(data.get("covers").get(&chosen));
    ui.games.card.metadata = data.get("metadata").get(&chosen).get(language).clone();
    ui.games.card.key = Some(chosen.clone());
    chosen
}

/// The pane under the list: an Internet room for four players, all ready but the last, or the list of online games.
fn together(ui: &mut Ui, data: &Json, language: &str, list: bool) {
    let chosen = play(ui, data, language, "snes", "NBA Jam");
    super::multiplayer(ui, if list { "mp-online" } else { "mp-lobby" });
    (ui.multi.open, ui.multi.height) = (true, if list { 320.0 } else { 478.0 });
    ui.nearby_count = 2;
    let mp = &mut ui.mp;
    if list {
        // the 32X plays in the standard mode (its profile has no rollback)
        let room = |system: &str, game: &str, host: &str, taken: i64, seats: i64, ping: i64, watching: i64| crate::mp::OnlineRoom {
            room: format!("{game}-{host}"), system: system.into(), game: game.into(), seats, taken,
            mode: if system == "s32x" { "delay" } else { "rollback" }.into(), host: host.into(),
            state: "lobby".into(), public: true, ping: Some(ping), watching, spectators: 4, age: 60.0, play: true, watch: true, mine: true,
        };
        mp.online = crate::mp::OnlineList { rooms: vec![
            room("konami", "Teenage Mutant Ninja Turtles", "Mika", 2, 4, 24, 1), room("nes", "Contra", "Lucas", 1, 2, 31, 0),
            room(MEGADRIVE, "Streets of Rage 2", "Noa", 1, 2, 38, 2), room("ng", "Metal Slug 3", "Camille", 1, 2, 42, 0),
            room("s32x", "Virtua Racing Deluxe", "Hugo", 1, 2, 55, 0)], loaded: true, ..Default::default() };
        return;
    }
    (mp.lobby_console, mp.consoles) = ("snes".into(), vec!["snes".into()]);
    mp.games = vec![crate::mp::MpGame { key: chosen.clone(), title: "NBA Jam".into(), system: "snes".into(), stale: false }];
    (mp.host_game, mp.lobby_key) = (Some(chosen.clone()), Some(chosen));
    let player = |seat: i64, name: &str, ready: bool| crate::mp::Player {
        seat, guest: seat, name: name.into(), ready, check: if seat == 0 { "none" } else { "same" }.into(), role: "none".into(), asked: "none".into(),
        ..Default::default()
    };
    if let Some(room) = &mut mp.room {
        room.seats_max = 4;
        room.players = vec![player(0, "Pixelwitch", true), player(1, "Lucas", true), player(2, "Camille", true), player(3, "Noa", false)];
        room.game = Some(crate::mp::GameInfo { title: "NBA Jam".into(), machine: "snes".into(), gun_mode: "none".into(), ..Default::default() });
        room.back = None;
    }
    mp.publish.reason = String::new();
    mp.link.path = Some("ipv4".into());
    let line = |name: &str, text: &str| crate::mp::ChatLine { name: Some(name.into()), text: text.into() };
    mp.chat = vec![line("Lucas", "Ready!"), line("Camille", "I take the second pad"), line("Noa", "One minute"), line("Pixelwitch", "No hurry")];
    mp.chat_to_end();
}

#[test]
#[ignore]
fn pictures() {
    let Some(folder) = std::env::var_os("RETRO_RECOMP_PICTURES") else { return };
    let folder = PathBuf::from(folder);
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let data = Json::parse(&std::fs::read_to_string(folder.join("data.json")).unwrap()).unwrap();
    let only = std::env::var("RETRO_RECOMP_PREVIEW_ONLY").unwrap_or_default();
    for Scene { name, language, size, scale } in SCENES {
        if !only.is_empty() && !only.split(',').any(|start| format!("{name}_{language}").starts_with(start)) {
            continue;
        }
        let mut ui = Ui::new();
        ui.names.frozen = Some(0.9);
        ui.strings = strings(&root, language);
        ui.language = language.into();
        ui.ready = true;
        ui.version = "1.15.0".into();
        ui.platform = "Windows version".into();
        ui.target = "windows-x86_64".into();
        ui.system_mode = "auto".into();
        ui.languages = [("en", "English"), ("fr", "Français"), ("de", "Deutsch"), ("it", "Italiano"), ("ja", "日本語"), ("ru", "Русский"), ("zh", "中文")]
            .map(|(code, name)| (code.to_string(), name.to_string())).to_vec();
        for entry in data.get("systems").arr() {
            let text = |key: &str| entry.get(key).str().to_string();
            let held = entry.get("handheld").arr();
            let system = System { id: text("id"), label: text("label"), name: text("name"), video_modes: entry.get("video_modes").arr().iter().map(|mode| mode.str().to_string()).collect(),
                                  fallback_display: text("fallback_display"), bundles: false, session: entry.get("session").bool(), memory: None,
                                  handheld: (held.first().is_some_and(Json::bool), held.get(1).is_some_and(Json::bool)), family: text("family"), maker: text("maker"), tip: text("tip"), cores: Vec::new() };
            ui.system_order.push(system.id.clone());
            ui.systems.insert(system.id.clone(), system);
        }
        let asset = |name: &str| std::fs::read(root.join("assets").join(name)).ok().and_then(|file| crate::png::decode(&file));
        (ui.discord, ui.logo, ui.trophy) = (asset("discord-symbol-white.png"), asset("Retro-Recomp-mark.png"), asset("board-trophy.png"));
        signed_in(&mut ui);
        ui.player.name = "Pixelwitch".into();
        (ui.player.total, ui.player.rank, ui.player.pending, ui.player.coins) = (48_210, Some(25), 320, Some(1_250));
        ui.games.list = data.get("games").arr().iter().map(crate::games::Game::from_json).collect();
        ui.games.loaded = true;
        ui.queue.rows = data.get("queue").arr().iter().map(Row::from_json).collect();
        ui.converting = true;
        ui.counts = (3, 7, 11);
        ui.set_status("batch_running", Vec::new());
        for line in data.get("log").arr() {
            ui.log.push(line.str());
        }
        ui.log_share = 0.42;
        let mut text = Text::load(&root.join("assets"), language == "zh").unwrap();
        let mut icons = Icons::default();
        match name {
            "Converter" => {
                ui.log_share = 0.55;
            }
            "Collection" => {
                play(&mut ui, &data, language, "sms", "Alex Kidd in Miracle World");
            }
            "FrontEnd" => shelf(&mut ui, &data, "sms", "Addams Family, The", 7),
            "FrontEnd_TV" => {
                shelf(&mut ui, &data, "ng", "King of the Monsters 2 - The Next Thing", 6);
                ui.wall.fullscreen = true;
            }
            "FrontEnd_Wheel" => {
                shelf(&mut ui, &data, "snes", "Chrono Trigger", 7);
                actions(&mut ui);
            }
            "Multiplayer" => together(&mut ui, &data, language, language == "ja"),
            "Options" => {
                ui.converting = false;
                ui.options.load(&options_answer(&root, language), &ui.strings, MEGADRIVE);
                ui.options.set_text("output", "C:\\Games\\Retro-Recomp".into());
                ui.options.space.insert("disk".into(), Json::parse(r#"{"phase":"measured","removable":12,"removable_size":3221225472,"kept":1,"kept_size":1048576}"#).unwrap());
                ui.options.space.insert("store".into(), Json::parse(r#"{"phase":"measured","used":524288000,"free":1073741824,"available":true}"#).unwrap());
                ui.options.account = (true, Some("player@example.org".into()));
                ui.options.show(crate::options::Part::Machines);
                ui.options_open = true;
            }
            "Leaderboard" => {
                let mut board = board(&ui, &root, &["Mega Collector", "Camille", "Retro Fan", "Lucas", "Noa", "Hugo", "Mika", "Léa", "Tom"]);
                // a few of the shop's name styles, as players wear them
                for (place, look) in [(0, "foil"), (2, "starfield"), (3, "lcd"), (5, "crt"), (6, "molten")] {
                    board.entries[place].looks.name_style = crate::name_looks::NameStyle::from_json(&Json::parse(&name_style(look)).unwrap());
                }
                ui.board = Some(board);
            }
            "RomFolders" => {
                let mut sheet = crate::roms::Roms::default();
                sheet.take(data.get("roms"));
                ui.extras.panels.push(crate::extras_app::Panel::Roms(Box::new(sheet)));
            }
            _ => extras(&mut ui, &root, if name == "Help" { "help" } else { "credits" }),
        }
        let s = Scale(scale);
        let size = ((size.0 as f32 * if scale > 1.0 { scale } else { 1.0 }) as i32, (size.1 as f32 * if scale > 1.0 { scale } else { 1.0 }) as i32);
        let mut layout = view::layout(&ui, &mut text, s, size);
        if let Some(wall) = &layout.wall {
            let (grid, view_h) = (wall.grid, wall.wall.h);
            fit_covers(&mut ui, &grid);
            ui.wall.grid = grid;
            ui.wall.view_h = view_h;
            layout = view::layout(&ui, &mut text, s, size);
        }
        if (name, language) == ("Options", "ja") {
            ui.options.show(crate::options::Part::Appearance);
            layout = view::layout(&ui, &mut text, s, size);
            let foot = layout.options.as_ref().map_or(0, |placed| crate::options::most_scroll(&placed.columns[crate::options::PANEL]));
            ui.options.scroll = foot;
            layout = view::layout(&ui, &mut text, s, size);
            // the theme's list open, under its field
            let found = layout.options.iter().flat_map(|placed| &placed.columns).flat_map(|column| &column.widgets).find_map(|widget| match &widget.kind {
                crate::options::Kind::Choice { pick: crate::options::Pick::Value(key, _), entries, chosen } if key == "theme" => Some((widget.rect, entries.clone(), *chosen)),
                _ => None,
            });
            if let Some((rect, entries, chosen)) = found {
                let rect = crate::gfx::Rect::new(rect.x, rect.y - foot, rect.w, rect.h);     // where the scrolled column shows it
                ui.overlay = Some(Overlay::Dropdown(crate::overlay::Dropdown::new(rect, entries, chosen, Action::OptionPicked)));
            }
        }
        let mut pixels = vec![0u32; (size.0 * size.1) as usize];
        let pal = ui.pal;
        for _ in 0..2 {     // twice: a card takes its height from its first drawing
            let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
            view::paint(&mut ui, &layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s });
        }
        let mut out = std::fs::File::create(folder.join(format!("RetroRecomp_{name}_{language}.ppm"))).unwrap();
        write!(out, "P6\n{} {}\n255\n", size.0, size.1).unwrap();
        out.write_all(&pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]).collect::<Vec<_>>()).unwrap();
    }
}

/// Every part of Options, every machine the converter lists, the eight languages, the smallest window, the first one, 125 and 200 %:
/// nothing leaves the panel or covers another control, no word of the parts' list, of a button, a list or a group's title is cut.
#[test]
#[ignore]
fn options_fit_in_every_language_for_every_machine() {
    use crate::options::{Kind, Part, PANEL, STAYS};
    use crate::text::Style;
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
    let mut wrong = Vec::new();
    for language in ["en", "fr", "de", "es", "it", "ja", "ru", "zh"] {
        let mut ui = Ui::new();
        ui.strings = strings(&root, language);
        ui.options.load(&options_answer(&root, language), &ui.strings, "auto");
        ui.options.account = (true, Some("player@example.org".into()));
        ui.options.coins = Some(1_250);
        ui.options.set_text("theme", crate::theme::CUSTOM.into());
        (ui.ready, ui.options_open) = (true, true);
        let mut text = Text::load(&root.join("assets"), language == "zh").unwrap();
        let machines: Vec<String> = ui.options.machines.iter().map(|machine| machine.id.clone()).collect();
        assert!(machines.len() > 30, "the machines of the converter");
        for (scale, width, height) in [(1.0, 1060, 530), (1.0, 1120, 940), (1.25, 1325, 663), (2.0, 2120, 1060)] {
            let s = Scale(scale);
            let area = crate::gfx::Rect::new(s.px(12.0), s.px(140.0), width - 2 * s.px(12.0), height - s.px(170.0));
            for part in Part::ALL {
                ui.options.show(part);
                for machine in machines.iter().take(if part == Part::Machines { machines.len() } else { 1 }) {
                    ui.options.machine = machine.clone();
                    // (« Moderne », RETRO_RECOMP_PREVIEW_STYLE=modern: in its page, beside its bar)
                    let placed = if ui.modern() { view::layout(&ui, &mut text, s, (width, height)).options.unwrap() } else { crate::options_page::build(&ui, &mut text, s, area) };
                    let panel = &placed.columns[PANEL];
                    let mut said = |what: String| wrong.push(format!("{language} {width}x{height} {part:?} {machine}: {what}"));
                    if panel.scrolls && height == 940 && !ui.modern() {
                        said("scrolls in the first window".into());
                    }
                    let style = crate::paint::body_style(s, ui.modern());
                    let bold = Style { bold: true, ..style };
                    for (index, widget) in panel.widgets.iter().enumerate() {
                        let rect = widget.rect;
                        if rect.x < panel.view.x || rect.right() > panel.view.right() {
                            said(format!("{:?} leaves the panel", widget.kind));
                        }
                        let (words, room) = match &widget.kind {
                            Kind::Button { label, .. } => (label.clone(), rect.w - s.px(8.0)),
                            Kind::Choice { entries, .. } => (entries.iter().max_by_key(|entry| text.width(entry, style)).cloned().unwrap_or_default(), rect.w - s.px(26.0)),
                            Kind::Section(title) => (title.clone(), rect.w - s.px(24.0)),
                            _ => (String::new(), 0),
                        };
                        if text.width(&words, style) > room {
                            said(format!("« {words} » is cut"));
                        }
                        let over = |other: crate::gfx::Rect| rect.x < other.right() && other.x < rect.right() && rect.y < other.bottom() && other.y < rect.bottom();
                        if !matches!(widget.kind, Kind::Section(_)) {
                            for other in panel.widgets[index + 1..].iter().filter(|other| !matches!(other.kind, Kind::Section(_)) && over(other.rect)) {
                                said(format!("{:?} covers {:?}", widget.kind, other.kind));
                            }
                        }
                    }
                    for widget in &placed.columns[STAYS].widgets {
                        if let Kind::Part { name, .. } = &widget.kind {
                            if text.width(name, bold) > widget.rect.w - s.px(crate::options_page::PART_TEXT + 6.0) {
                                said(format!("« {name} » is cut in the list"));
                            }
                        }
                    }
                }
            }
        }
    }
    wrong.sort();
    wrong.dedup();
    assert!(wrong.is_empty(), "{} places:\n{}", wrong.len(), wrong.join("\n"));
}
