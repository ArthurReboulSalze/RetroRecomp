//! The pictures of the front-end's « Other » category (preview.rs, scenes `wall-other…`), with drawings of ours for its covers and icons.

use crate::app::App;
use crate::gfx::{Canvas, Image, Rect};
use crate::games::Game;
use crate::json::Json;
use crate::other_card::{Card, Place};
use crate::overlay::Overlay;
use crate::text::{Style, Text};
use crate::wall::{Cover, FAVORITES, OTHER};

/// What a player could add: (name, its file, a picture of theirs or its own icon, still there).
const PROGRAMS: [(&str, &str, bool, bool); 4] = [("OutRun", r"D:\Games\OutRun\OutRun.exe", true, true), ("SuperTuxKart", r"C:\Program Files\SuperTuxKart\supertuxkart.exe", true, true),
                                                 ("Media player", r"C:\Program Files\Media player\player.exe", false, true), ("Chess", r"E:\Old PC\Chess\chess.exe", false, false)];

fn drawn(size: (i32, i32), paint: impl FnOnce(&mut Canvas)) -> Image {
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    paint(&mut Canvas::new(&mut pixels, size.0, size.1));
    Image { width: size.0 as usize as _, height: size.1 as usize as _, pixels: pixels.into_iter().map(|pixel| pixel | 0xff00_0000).collect() }
}

/// Authored pictures: two « covers » and two programs' icons.
pub fn picture(text: &mut Text, name: &str) -> Image {
    let mut title = |c: &mut Canvas, words: &str, y: i32, points: f32, ink: u32| {
        let style = Style::bold(points);
        let width = text.width(words, style);
        text.draw(c, words, (420 - width) / 2, y, style, ink);
    };
    match name {
        "OutRun" => drawn((420, 583), |c| {
            for y in 0..330 {
                c.fill(Rect::new(0, y, 420, 1), 0x2a1a5e + (((y / 2) as u32) << 16) + ((y / 5) as u32));
            }
            c.disc(210.0, 250.0, 96.0, 0xffd060);
            c.fill(Rect::new(0, 330, 420, 253), 0x174a3a);
            for y in 330..583 {
                let half = 6 + (y - 330) * 3 / 4;
                c.fill(Rect::new(210 - half, y, 2 * half, 1), 0x4a4a55);
                if (y / 22) % 2 == 0 {
                    c.fill(Rect::new(210 - half / 24 - 1, y, half / 12 + 2, 1), 0xffffff);
                }
            }
            title(c, "OUTRUN", 34, 70.0, 0xffffff);
        }),
        "SuperTuxKart" => drawn((420, 583), |c| {
            c.fill(Rect::new(0, 0, 420, 583), 0x2c7fc4);
            c.fill(Rect::new(0, 420, 420, 163), 0x5aa844);
            for row in 0..5 {
                for column in 0..7 {
                    c.fill(Rect::new(70 + column * 40, 190 + row * 40 + (column * column) / 2, 40, 40), if (row + column) % 2 == 0 { 0xffffff } else { 0x181818 });
                }
            }
            c.fill(Rect::new(58, 170, 12, 340), 0xd8d8d8);
            title(c, "SuperTuxKart", 52, 54.0, 0xffffff);
        }),
        "Media player" => drawn((256, 256), |c| {
            c.fill(Rect::new(0, 0, 256, 256), 0x000000);
            c.round_rect(Rect::new(8, 8, 240, 240), 46, 0xe8742a);
            for y in 0..140 {
                c.fill(Rect::new(92, 58 + y, (70 - (y - 70).abs()) * 3 / 2, 1), 0xffffff);
            }
        }),
        _ => drawn((256, 256), |c| {
            for row in 0..8 {
                for column in 0..8 {
                    c.fill(Rect::new(column * 32, row * 32, 32, 32), if (row + column) % 2 == 0 { 0xeed9b5 } else { 0x8a5a3a });
                }
            }
        }),
    }
}

/// An icon's black outside made clear: `drawn` has no alpha of its own.
fn clear(mut image: Image) -> Image {
    image.pixels.iter_mut().filter(|pixel| **pixel & 0xff_ffff == 0).for_each(|pixel| *pixel = 0);
    image
}

/// « Other » in the window's own state, with its own actions: `app` has the front-end's sample games already.
pub fn scene(app: &mut App, root: &std::path::Path, name: &str) {
    let mut text = Text::load(&root.join("assets"), false).unwrap();
    let programs = if name == "wall-other-empty" { &PROGRAMS[..0] } else { &PROGRAMS[..] };
    app.ui.wall.other.games = programs.iter().enumerate().map(|(index, (title, path, _, there))| Game {
        key: format!("other:{index}"), system: OTHER.into(), title: title.to_string(), executable: path.to_string(), identity: format!("{:064}", 900 + index),
        favorite: index == 0, status: if *there { "covered".into() } else { "missing".into() }, ..Game::default() }).collect();
    app.ui.wall.other.files = programs.iter().enumerate().map(|(index, (_, path, ..))| (format!("other:{index}"), path.rsplit('\\').next().unwrap_or(path).to_string())).collect();
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_secs_f64();
    for (index, (title, _, own, _)) in programs.iter().enumerate() {
        let key = format!("other:{index}");
        let image = clear(picture(&mut text, title));
        let cover = Cover { normal: image.clone(), grown: image, bound: (-1, -1) };
        app.ui.wall.covers.paths.insert(key.clone(), own.then(String::new));
        app.ui.wall.covers.keep(if *own { key } else { crate::wall::icon_key(&key) }, cover);
        if index < 3 {
            app.ui.wall.memory.played.insert(crate::wall::played_key(&app.ui.wall.other.games[index]), now - [1.0, 6.0, 0.2][index] * 86400.0);
        }
    }
    app.ui.wall.open = true;
    app.wall_rebuild(false);
    let shelf = app.ui.wall.index_of(if name == "wall-other-favorites" { FAVORITES } else { OTHER });
    app.select_shelf(shelf, false, false);
    let wall = &mut app.ui.wall;
    let at = |wanted: &str| wall.games.iter().position(|&at| wall.list[at].key == wanted).unwrap_or(0);
    wall.focus = match name { "wall-other-missing" | "wall-other-find" => at("other:3"), "wall-other-add" | "wall-other-empty" => at(crate::wall::ADD), _ => at("other:0") };
    wall.pad = name != "wall-other";
    wall.list_menu = true;
    (wall.menu, wall.fullscreen) = (None, name == "wall-other-tv");
    for &at in &wall.games {
        wall.covers.paths.entry(wall.list[at].key.clone()).or_insert(None);
    }
    match name {
        "wall-other-menu" => {
            app.open_menu();
            if let Some(menu) = &mut app.ui.wall.menu {
                menu.index = menu.rows.len() - 3;
            }
        }
        "wall-other-find" => app.other_play("other:3"),
        "wall-other-remove" => app.other_act(crate::other::OAct::Remove("other:0".into())),
        _ => {}
    }
    // the card: a program just chosen, and one of the list with its picture
    let (edit, shown) = (name.starts_with("wall-other-edit"), if name.starts_with("wall-other-edit") { 0 } else { 2 });
    if edit || name.starts_with("wall-other-card") {
        let (title, path, ..) = PROGRAMS[shown];
        let quoted = |words: &str| Json::from(words).to_string();
        let answer = Json::parse(&format!(r#"{{"draft":1,"key":{},"program":{},"name":{},"picture":{},"icon":null}}"#, if edit { r#""other:0""# } else { "null" },
                                          quoted(path), quoted(title), if edit { r#""x""# } else { "null" })).unwrap();
        let mut card = Card::new(&answer);
        card.show(clear(picture(&mut text, title)));
        match name {
            "wall-other-card" => card.focus = Place::Name,
            "wall-other-card-tip" => card.focus = Place::Picture,
            "wall-other-card-error" => card.error = app.ui.tr("other_no_file"),
            _ => {}
        }
        app.ui.overlay = Some(Overlay::Program(Box::new(card)));
    }
}
