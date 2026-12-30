//! What the front-end does in both styles: what « Moderne » places otherwise answers as before, and the line of what goes on.

use super::*;
use crate::json::Json;
use crate::theme::WindowStyle;
use crate::view::Target;
use crate::wall_input::tests::{click, front_end, lay, STYLES};

/// The front-end on a machine of `count` games, without an event loop: for what is laid out and drawn.
fn front_ui(count: usize, style: WindowStyle, language: &str) -> (Ui, Text) {
    let mut ui = Ui::default_for_tests();
    (ui.style, ui.strings, ui.language) = (style, crate::i18n::Strings::of_repository(language), language.into());
    ui.systems.insert("sms".into(), crate::model::System { name: "Master System".into(), label: "Master System".into(), ..Default::default() });
    ui.games.list = (0..count).map(|number| crate::games::Game { key: format!("/sms/{number}"), title: format!("Game {number:02}"), system: "sms".into(), status: "covered".into(), ..Default::default() }).collect();
    (ui.ready, ui.games.loaded, ui.wall.loaded, ui.wall.open) = (true, true, true, true);
    ui.wall.build_shelves(&ui.games.list, &["sms".into()], &[("sms".to_string(), "Master System".to_string())].into(), ["Favourites", "Search", "All machines", "Shoot"], &[]);
    ui.wall.shelf = ui.wall.index_of("sms");
    ui.wall.games = ui.wall.shelves[ui.wall.shelf].games.clone();
    let text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
    (ui, text)
}

/// The window drawn at `size`: its layout, and its pixels by place.
fn drawn(ui: &mut Ui, text: &mut Text, size: (i32, i32)) -> (WallLayout, impl Fn(i32, i32) -> Rgb + use<>) {
    let layout = crate::view::layout(ui, text, Scale(1.0), size);
    let mut pixels = vec![0u32; (size.0 * size.1) as usize];
    let mut canvas = Canvas::new(&mut pixels, size.0, size.1);
    ui.dress(&mut canvas);
    let pal = ui.pal;
    crate::view::paint(ui, &layout, &mut Paint { c: &mut canvas, text, icons: &mut Default::default(), pal, s: Scale(1.0) });
    (layout.wall.unwrap(), move |x, y| pixels[(y * size.0 + x) as usize])
}

/// The place of a cover on the wall.
fn slot(l: &WallLayout, index: usize) -> Rect {
    let (x, y) = l.grid.origin(index);
    Rect::new(l.wall.x + x + l.grid.gap / 2, l.wall.y + y, l.grid.cover_w, l.grid.cover_h)
}

const JOB: &str = r#"{"on":true,"title":"Kirby's Dream Land","system":"gb","step":"converting","pass":2,"passes":4,"done":48,"total":100,"number":2,"count":5,"stop":true}"#;

fn walled(app: &crate::app::App) -> &WallLayout {
    app.layout.wall.as_ref().unwrap()
}

#[test]
fn the_switch_of_moderne_leaves_as_the_cross_does_and_its_other_half_does_nothing() {
    for size in [(1500, 950), (1113, 932), (1060, 530), (1920, 1080), (554, 940)] {
        for (x, y) in [(0, 0), (30, 28), (30, 47)] {
            let Some(mut app) = front_end(size) else { return };
            (app.ui.style, app.ui.wall.from_games) = (WindowStyle::Modern, true);
            lay(&mut app, size);
            assert_eq!(hit(&app.ui, walled(&app), x, y), Some(WHit::Tool(Tool::Close)), "({x}, {y}) at {size:?}");
            click(&mut app, (x, y), size);
            assert!(!app.ui.wall.open && app.ui.wall.menu.is_none() && app.ui.games.open, "at once, without a question");
        }
        let Some(mut app) = front_end(size) else { return };
        app.ui.style = WindowStyle::Modern;
        lay(&mut app, size);
        let l = walled(&app);
        let (list, here) = (l.tools.iter().find(|(tool, _)| *tool == Tool::Close).unwrap().1, (l.cross.right() - 12, l.cross.centre().1));
        assert!(list.right() < here.0 && hit(&app.ui, l, here.0, here.1).is_none(), "{size:?}: the front-end is here already");
        assert_eq!(l.cross.w > 100, size.0 > 1000 && size.1 > 620, "{size:?}: its words where the window has room");
        assert!(l.tabs.iter().all(|(_, rect, _)| rect.x > l.cross.right()), "{size:?}");
        click(&mut app, here, size);
        assert!(app.ui.wall.open && app.ui.wall.menu.is_none());
        let tip = tool_tip(&app.ui, Tool::Close, 6);
        assert_eq!(tip, format!("{}\n{}", app.ui.tr("front_end_close"), app.ui.strings.f("pad_tip", &[("buttons", "B".into())])));
        app.ui.style = WindowStyle::Classic;
        assert_eq!(tool_tip(&app.ui, Tool::Close, 6), app.ui.tr("front_end_close"), "the other style's cross says what it said");
    }
}

#[test]
fn what_goes_on_has_its_line_over_the_details_and_leaves_no_trace() {
    for (style, size) in STYLES.into_iter().flat_map(|style| [(1113, 932), (1060, 530), (1920, 1080), (554, 940)].map(|size| (style, size))) {
        let Some(mut app) = front_end(size) else { return };
        (app.ui.style, app.ui.wall.fullscreen) = (style, size.0 == 1920);
        // a queue that waits is nothing that goes on
        app.ui.queue.rows = (0..9).map(|at| {
            let status = if at < 2 { "created" } else { "waiting" };
            crate::model::Row::from_json(&Json::parse(&format!(r#"{{"key":"{at}","title":"t","system":"sms","status":"{status}"}}"#)).unwrap())
        }).collect();
        lay(&mut app, size);
        let (rest, grid) = (walled(&app).wall, walled(&app).grid);
        assert!(walled(&app).work.is_none() && rest.bottom() == walled(&app).details.y, "{style:?} {size:?}");
        // a line of conversions
        (app.ui.converting, app.ui.counts) = (true, (1, 2, 9));
        lay(&mut app, size);
        let l = walled(&app);
        let (row, pieces) = l.work.clone().unwrap();
        assert_eq!((pieces.len(), row.bottom(), l.wall.bottom(), l.grid), (1, l.details.y, row.y, grid), "{style:?} {size:?}: under the covers, which stay where they are");
        assert_eq!(hit(&app.ui, l, row.x + 40, row.centre().1), None);
        // a reconversion, and a game made for the phone beside it, with its ×
        app.ui.games.reconverting = true;
        app.ui.phone_work_told(&Json::parse(r#"{"on":true,"title":"Kirby","system":"gb","step":"converting","pass":2,"passes":4,"done":48,"total":100,"number":2,"count":5,"stop":true}"#).unwrap());
        lay(&mut app, size);
        let l = walled(&app);
        let (_, pieces) = l.work.clone().unwrap();
        let apart = if size.0 == 554 { pieces[0].rect.bottom() == pieces[1].rect.y } else { pieces[0].rect.right() < pieces[1].rect.x };
        assert!(pieces.len() == 2 && apart && pieces[1].rect.right() <= row.right(), "{pieces:?}");
        let cross = pieces[1].stop.unwrap().centre();
        assert_eq!(hit(&app.ui, l, pieces[1].rect.x + 4, cross.1), Some(WHit::Tool(Tool::WorkPhone)));
        assert_eq!(crate::view::hit(&app.ui, &app.layout, cross.0, cross.1), Some(Target::Wall(WHit::Tool(Tool::WorkStop))));
        assert!(app.ui.tooltip_for(Target::Wall(WHit::Tool(Tool::WorkStop))).is_some());
        // its × stops it, from here too; the conversion goes on
        app.sent.clear();
        app.wall_press(WHit::Tool(Tool::WorkStop), true, false, false);
        assert!(app.sent.is_empty(), "the left button alone");
        click(&mut app, cross, size);
        assert!(!app.sent.is_empty() && app.ui.wall.open, "{:?}", app.sent);
        assert_eq!(walled(&app).work.as_ref().map(|(_, pieces)| pieces.len()), Some(1));
        (app.ui.converting, app.ui.games.reconverting) = (false, false);
        lay(&mut app, size);
        assert_eq!((walled(&app).work.is_none(), walled(&app).wall), (true, rest), "nothing runs: nothing is left of it");
    }
}

#[test]
fn a_chosen_cover_seen_whole_still_is_when_the_line_comes() {
    let size = (1120, 940);
    for style in STYLES {
        let Some(mut app) = front_end(size) else { return };
        app.ui.style = style;
        for number in 0..60 {
            let game = crate::games::Game { key: format!("/sms/{number}"), title: format!("Game {number:02}"), system: "sms".into(), status: "covered".into(), ..Default::default() };
            app.ui.games.list.push(game);
        }
        app.wall_rebuild(false);
        let step = |app: &mut crate::app::App| {
            lay(app, size);
            app.wall_tick();
        };
        step(&mut app);
        app.wall_go(40);
        // its title's last line, the gap under it apart
        let below = |app: &crate::app::App| app.ui.wall.grid.origin(40).1 + app.ui.wall.grid.tile_h - app.ui.wall.grid.gap - app.ui.wall.scroll - app.ui.wall.view_h;
        assert!(below(&app) <= 0, "{style:?}: whole at the foot of the wall");
        (app.ui.converting, app.ui.games.reconverting, app.ui.counts) = (true, true, (1, 2, 9));
        step(&mut app);
        assert!(app.ui.wall.worked == 1 && below(&app) <= 0, "{style:?}: {}", below(&app));
        // the wheel left its title whole and the empty gap under it out of the wall: seen whole all the same
        for left in [0, 6, app.ui.wall.grid.gap - 1] {
            (app.ui.converting, app.ui.wall.scroll) = (false, app.ui.wall.scroll - 60);
            step(&mut app);
            app.ui.wall.scroll += below(&app) + left;
            step(&mut app);
            assert_eq!((app.ui.wall.worked, below(&app)), (0, -left), "{style:?}: where the wheel left it");
            app.ui.converting = true;
            step(&mut app);
            assert!(app.ui.wall.worked == 1 && below(&app) <= 0, "{style:?}, {left} left: {}", below(&app));
        }
        // the wheel took it away: the line of another job does not bring it back
        app.wall_scroll_to(0);
        app.ui.converting = false;
        step(&mut app);
        app.ui.converting = true;
        step(&mut app);
        assert_eq!(app.ui.wall.scroll, 0, "{style:?}");
    }
}

#[test]
fn the_corners_of_a_cover_are_the_grounds_and_its_middle_its_own() {
    let mut pixels = vec![0x123456u32; 60 * 60];
    let mut canvas = Canvas::new(&mut pixels, 60, 60);
    let cover = Rect::new(5, 5, 40, 50);
    canvas.fill(cover, 0xffffff);
    modern::Cut::new(10).round(&mut canvas, cover, 0x123456);
    for (x, y) in [(5, 5), (44, 5), (5, 54), (44, 54)] {
        assert_eq!(canvas.pixels[y * 60 + x], 0x123456, "({x}, {y})");
    }
    for (x, y) in [(15, 5), (5, 15), (25, 30), (44, 40), (30, 54)] {
        assert_eq!(canvas.pixels[y * 60 + x], 0xffffff, "({x}, {y})");
    }
}

#[test]
fn the_wall_the_strip_and_the_foot_are_on_the_ground_the_corners_are_cut_with() {
    // reviews of 30 December 2026: the pages went to one ground, the wall did not, and every cover had four dark notches
    let size = (1120, 940);
    for (theme, style) in ["retro", "daylight"].into_iter().flat_map(|theme| STYLES.map(|style| (theme, style))) {
        let (mut ui, mut text) = front_ui(12, style, "en");
        ui.pal = Palette::named(theme);
        ui.games.list[2].status = "missing".into();
        ui.wall.build_shelves(&ui.games.list, &["sms".into()], &Default::default(), ["", "", "", ""], &[]);
        let grid = crate::view::layout(&ui, &mut text, Scale(1.0), size).wall.unwrap().grid;
        let bound = (grid.cover_w, grid.cover_h);
        let white = crate::gfx::Image { width: bound.0 as usize, height: bound.1 as usize, pixels: vec![0xffffffff; (bound.0 * bound.1) as usize] };
        for number in [1, 2] {
            ui.wall.covers.keep(format!("/sms/{number}"), crate::wall::Cover { normal: white.clone(), grown: white.clone(), bound });
        }
        let wanted = ground(&ui.pal, style == WindowStyle::Modern);
        let (l, at) = drawn(&mut ui, &mut text, size);
        let case = format!("{theme}, {style:?}");
        let cover = slot(&l, 1);
        assert_eq!((at(cover.x - 2, cover.y + 40), at(cover.x + 60, cover.y - 4)), (wanted, wanted), "{case}: the wall round a cover");
        assert_eq!(at(cover.x + 40, cover.y + 40), 0xffffff, "{case}: the cover");
        for (x, y) in [(cover.x, cover.y), (cover.right() - 1, cover.y), (cover.x, cover.bottom() - 1), (cover.right() - 1, cover.bottom() - 1)] {
            assert_eq!(at(x, y), if style == WindowStyle::Modern { wanted } else { 0xffffff }, "{case}: its corner ({x}, {y})");
        }
        // one whose drive is away is greyed with the wall's colour too
        let away = slot(&l, 2);
        let mut veil = [0xffffff];
        Canvas::new(&mut veil, 1, 1).fill_alpha(Rect::new(0, 0, 1, 1), wanted, 170);
        assert_eq!(at(away.x + 40, away.y + 40), veil[0], "{case}");
        assert_eq!(at(1, l.strip.bottom() - 4), wanted, "{case}: the strip");
        if style == WindowStyle::Modern {
            let t = crate::modern::kit::Tones::of(&ui.pal);
            assert_eq!((wanted, at(2, l.details.bottom() - 2)), (t.window, wanted), "{case}: the bar's and the pages' ground, the details line's too");
            for y in [l.strip.bottom() - 1, l.details.y] {
                // (plain: Arthur had asked for a coloured, fading line and took it off the same evening)
                assert_eq!((at(0, y), at(size.0 - 1, y)), (t.line, t.line), "{case}: the line at {y} is the pages' thin plain one, from side to side");
            }
        }
    }
}

#[test]
fn moderne_has_no_edge_inside_an_edge_in_the_front_end() {
    let size = (1120, 940);
    let (mut ui, mut text) = front_ui(12, WindowStyle::Modern, "en");
    for number in 0..12 {
        ui.wall.covers.paths.insert(format!("/sms/{number}"), None);
    }
    ui.hover = Some(Target::Wall(WHit::Tile(2)));
    let t = crate::modern::kit::Tones::of(&ui.pal);
    let (l, at) = drawn(&mut ui, &mut text, size);
    for (index, edge) in [(0, t.inset), (1, t.line), (2, t.inset)] {
        let place = slot(&l, index);
        assert_eq!(at(place.x, place.y + place.h / 3), edge, "tile {index}: the chosen one and the one under the pointer have the edge round them alone");
    }
    ui.wall.shelf = ui.wall.index_of(SEARCH);
    (ui.wall.editing, ui.wall.query, ui.hover) = (true, "alex".into(), None);
    let (l, at) = drawn(&mut ui, &mut text, size);
    let (rect, _, _, pad) = l.keyboard.unwrap();
    assert_eq!(at(rect.x, rect.y + rect.h / 2), t.line_strong, "the box's edge");
    let across: Vec<Rgb> = (rect.x + 2..rect.x + pad).map(|x| at(x, rect.y + pad + 8)).collect();
    assert!(across.contains(&t.inset) && across.iter().all(|colour| [t.over, t.inset].contains(colour)), "the field has none: {across:x?}");
}

#[test]
fn every_picture_of_the_strip_takes_the_accent_under_the_pointer() {
    let size = (1120, 940);
    let (mut ui, mut text) = front_ui(12, WindowStyle::Modern, "en");
    ui.wall.memory.columns.insert("sms".into(), 6);         // both « − » and « + » have something to do
    for full in [false, true] {
        ui.wall.fullscreen = full;
        for tool in [Tool::Search, Tool::Favorites, Tool::Scan, Tool::Screen, Tool::Fewer, Tool::More] {
            // the accent is yellow, the text and the ground are grey: how yellow the picture is, whatever its lines leave of its colour
            let yellow = |ui: &mut Ui, text: &mut Text| {
                let (l, at) = drawn(ui, text, size);
                let (cx, cy) = l.tools.iter().find(|(found, _)| *found == tool).unwrap().1.centre();
                (cy - 8..=cy + 8).flat_map(|y| (cx - 8..=cx + 8).map(move |x| (x, y))).map(|(x, y)| at(x, y)).map(|colour| (colour >> 16) as i32 - (colour & 255) as i32).max().unwrap()
            };
            ui.hover = None;
            assert!(yellow(&mut ui, &mut text) < 10, "{tool:?} at rest");
            ui.hover = Some(Target::Wall(WHit::Tool(tool)));
            assert!(yellow(&mut ui, &mut text) > 40, "{tool:?} under the pointer, full screen {full}");
        }
    }
}

#[test]
fn two_things_at_once_stand_one_over_the_other_where_one_line_would_not_say_what_they_are() {
    // review of 30 December 2026: upright, a game for the phone was « K… » beside a bar of eleven pixels
    for (size, style) in [(554, 940), (520, 940), (1920, 940)].into_iter().flat_map(|size| STYLES.map(|style| (size, style))) {
        for language in ["en", "fr", "de", "es", "it", "ja", "ru", "zh"] {
            let (mut ui, _) = front_ui(12, style, language);
            let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), language == "zh").unwrap();
            let rest = drawn(&mut ui, &mut text, size).0;
            (ui.converting, ui.games.reconverting, ui.counts) = (true, true, (1, 12, 19));
            let alone = drawn(&mut ui, &mut text, size).0;
            assert_eq!((work_lines(&rest), work_lines(&alone)), (0, 1));
            ui.phone_work_told(&Json::parse(JOB).unwrap());
            ui.strip.settled();
            let (l, at) = drawn(&mut ui, &mut text, size);
            let case = format!("{language} at {size:?}, {style:?}");
            let (row, pieces) = l.work.clone().unwrap();
            let lines = if size.0 == 1920 { 1 } else { 2 };
            assert_eq!((pieces.len(), work_lines(&l), row.bottom(), row.h), (2, lines, l.details.y, lines as i32 * alone.work.as_ref().unwrap().0.h), "{case}");
            assert_eq!((l.wall.bottom(), l.grid), (row.y, rest.grid), "{case}: the wall that much less high");
            let z = Sizes::over(&ui, Scale(1.0), l.area);
            for piece in &pieces {
                let shares = work::shares(&mut text, piece, &z);
                let words = piece.said();
                assert!(shares.words == words.0 && shares.bar >= 40, "{case}: « {} » of « {} », a bar of {}", shares.words, words.0, shares.bar);
                assert!(!words.1.is_empty() && shares.figures + text.width(words.1, z.details().0) <= shares.right, "{case}: « {} »", words.1);
                assert!(piece.rect.y >= row.y && piece.rect.bottom() <= row.bottom() && piece.rect.right() <= row.right(), "{case}");
                // and they are drawn
                let ground = crate::modern::kit::Tones::of(&ui.pal).page;
                assert!((piece.rect.y + 2..piece.rect.bottom() - 2).any(|y| (shares.figures..shares.right).any(|x| at(x, y) != ground)), "{case}: the figures");
            }
            let cross = pieces[1].stop.unwrap().centre();
            assert_eq!(hit(&ui, &l, cross.0, cross.1), Some(WHit::Tool(Tool::WorkStop)), "{case}");
            assert_eq!(hit(&ui, &l, pieces[1].rect.x + 4, cross.1), Some(WHit::Tool(Tool::WorkPhone)), "{case}");
            assert_eq!(hit(&ui, &l, pieces[0].rect.x + 4, pieces[0].rect.centre().1), None, "{case}");
        }
    }
}

#[test]
fn the_figures_stay_when_the_bar_has_no_room() {
    let (mut ui, mut text) = front_ui(3, WindowStyle::Modern, "de");
    ui.phone_work_told(&Json::parse(JOB).unwrap());
    let l = drawn(&mut ui, &mut text, (554, 940)).0;
    let z = Sizes::over(&ui, Scale(1.0), l.area);
    let mut piece = l.work.unwrap().1.remove(0);
    for width in [200, 160, 120] {
        piece.rect.w = width;
        let shares = work::shares(&mut text, &piece, &z);
        assert!(shares.figures >= piece.rect.x + shares.said && shares.said + shares.bar <= width, "{width}");
    }
}

#[test]
fn a_silent_job_is_said_on_the_wall_and_asks_its_frames_only_while_its_line_is_there() {
    let size = (1120, 940);
    for style in STYLES {
        let Some(mut app) = front_end(size) else { return };
        app.ui.style = style;
        assert_eq!(app.wall_period(), None, "{style:?}: at rest");
        app.ui.scanning = Some((40, 12, 40));
        lay(&mut app, size);
        assert!(walled(&app).work.is_none() && app.wall_period().is_none(), "{style:?}: too young to be said");
        app.ui.doing_settled();
        lay(&mut app, size);
        let (_, pieces) = walled(&app).work.clone().unwrap();
        assert_eq!((pieces.len(), pieces[0].said().0), (1, app.ui.doing().unwrap().words.as_str()), "{style:?}");
        assert!(pieces[0].stop.is_none() && !pieces[0].phone);
        assert_eq!(app.wall_period(), Some(50), "{style:?}");
        // a game for the phone beside it
        app.ui.phone_work_told(&Json::parse(JOB).unwrap());
        lay(&mut app, size);
        assert_eq!(walled(&app).work.as_ref().unwrap().1.len(), 2, "{style:?}");
        app.ui.strip = Default::default();
        // a conversion has the place: « Stopping… » is not drawn there, and asks nothing of the wall
        (app.ui.scanning, app.ui.converting, app.ui.stopping, app.ui.games.reconverting, app.ui.counts) = (None, true, true, true, (1, 2, 9));
        lay(&mut app, size);
        assert!(app.ui.doing().is_some_and(|doing| doing.turns));
        assert_eq!((walled(&app).work.as_ref().unwrap().1.len(), app.wall_period()), (1, None), "{style:?}");
        // the wall closed: other parts of the window ask for it
        (app.ui.scanning, app.ui.converting, app.ui.wall.open) = (Some((40, 12, 40)), false, false);
        assert_eq!(app.wall_period(), None);
    }
}
