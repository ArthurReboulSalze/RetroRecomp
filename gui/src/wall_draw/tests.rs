//! What the front-end does in both styles: what « Moderne » places otherwise answers as before, and the line of what goes on.

use super::*;
use crate::json::Json;
use crate::theme::WindowStyle;
use crate::view::Target;
use crate::wall_input::tests::{click, front_end, lay, STYLES};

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
        assert!(pieces.len() == 2 && pieces[0].rect.right() < pieces[1].rect.x && pieces[1].rect.right() <= row.right(), "{pieces:?}");
        let cross = pieces[1].stop.unwrap().centre();
        assert_eq!(hit(&app.ui, l, pieces[1].rect.x + 4, row.centre().1), Some(WHit::Tool(Tool::WorkPhone)));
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
        assert!(app.ui.wall.worked && below(&app) <= 0, "{style:?}: {}", below(&app));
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
