//! « Reconvert with <another core>… »: a game made again with another core of its machine (Arthur, 29 December 2026), from the right-click
//! menu of Compiled Games. The converter says which cores can make this game and what its change keeps (ui_bridge_games.other_cores,
//! machine_cores.change_words); this file draws the rows and the card. No core and no machine is named here.

use crate::app::{Action, App, Ui};
use crate::games_app::GAct;
use crate::json::Json;
use crate::overlay::{Choice, Dialog, Item, Overlay};

/// A core this game can be made again with.
#[derive(Clone, Debug, PartialEq)]
pub struct OtherCore {
    pub id: String,
    pub name: String,
    pub experimental: bool,
    /// The card's words, in the window's language.
    pub words: String,
}

/// The ones the converter gave with the menu of one game (`game_menu`).
pub(crate) fn cores(info: &Json) -> Vec<OtherCore> {
    info.get("cores").arr().iter()
        .map(|core| OtherCore { id: core.get("id").str().into(), name: core.get("name").str().into(), experimental: core.get("experimental").bool(),
                                words: core.get("words").str().into() })
        .filter(|core| !core.id.is_empty()).collect()
}

/// One row for each, under « Reconvert ».
pub(crate) fn rows(ui: &Ui, key: &str, info: &Json, enabled: bool) -> Vec<Item> {
    cores(info).into_iter().map(|core| {
        let name = if core.experimental { format!("{} · {}", core.name, ui.tr("option_core_experimental")) } else { core.name.clone() };
        Item::Command { label: ui.strings.f("reconvert_with", &[("core", name.into())]), enabled, action: Action::Games(GAct::ReconvertWith(key.into(), core)) }
    }).collect()
}

/// The question before: what is made again, and what stays.
pub(crate) fn card(ui: &Ui, key: &str, core: &OtherCore) -> Dialog {
    let title = ui.games.game(key).map(|game| game.title.clone()).unwrap_or_default();
    let choices = vec![Choice { label: ui.tr("reconvert"), note: String::new(), primary: true, action: Action::Games(GAct::ReconvertWithGo(key.into(), core.id.clone())) },
                       Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: false, action: Action::None }];
    Dialog::new(ui.strings.f("core_change_title", &[("title", title.into()), ("core", core.name.clone().into())]), core.words.clone(), choices, Action::None)
}

impl App {
    /// The tooltip of a row of Compiled Games with the pointer on its « Core »; None elsewhere on the row.
    pub(crate) fn core_hint(&self, index: usize) -> Option<String> {
        let (game, l) = (self.ui.games.shown_game(index)?, self.layout.games.as_ref()?);
        let &(_, at, w) = l.columns.iter().find(|(column, _, _)| *column == crate::games::GCol::Core)?;
        let x = self.mouse.0 - l.body.x - at;
        if x < 0 || x >= w { None } else { crate::games::core_cell_tip(&self.ui, game) }
    }

    pub(crate) fn ask_core(&mut self, key: &str, core: &OtherCore) {
        self.ui.overlay = Some(Overlay::Dialog(card(&self.ui, key, core)));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::extras_app::Panel;
    use crate::games_app::GPending;
    use crate::i18n::Strings;
    use crate::overlay::Outcome;
    use winit::keyboard::{Key, NamedKey};

    const INFO: &str = r#"{"has_cover":false,"cores":[{"id":"one","name":"One","experimental":false,"words":"Made again with One.\n\nYour saves stay."},
                           {"id":"two","name":"Two","experimental":true,"words":"Made again with Two."}]}"#;

    fn window() -> Option<App> {
        let mut app = App::for_tests()?;
        app.ui.failure = None;
        app.ui.strings = Strings::of_repository("en");
        app.ui.extras.tools_ready = true;
        app.ui.games.list = vec![crate::games::Game { key: "/g/s".into(), system: "sms".into(), title: "Lotus 2".into(), ..Default::default() }];
        app.ui.games.shown = vec![0];
        app.ui.games.selected = std::collections::HashSet::from(["/g/s".to_string()]);
        Some(app)
    }

    fn sent(app: &App, op: &str) -> Vec<Json> {
        app.sent.iter().filter(|(name, _)| name == op).map(|(_, fields)| fields.clone()).collect()
    }

    fn labels(app: &App) -> Vec<String> {
        match &app.ui.overlay {
            Some(Overlay::Menu(menu)) => menu.items.iter().filter_map(|item| match item { Item::Command { label, .. } => Some(label.clone()), _ => None }).collect(),
            _ => Vec::new(),
        }
    }

    #[test]
    fn one_row_for_each_core_under_reconvert_and_none_without() {
        let Some(mut app) = window() else { return };
        app.open_games_menu((0, 0), Some(("/g/s".into(), Json::parse(INFO).unwrap())));
        let said = labels(&app);
        let at = said.iter().position(|label| label == "Reconvert").unwrap();
        assert_eq!(said[at + 1..at + 4], ["Reconvert with One…", "Reconvert with Two · experimental…", "Rescan"]);
        // no answer yet, a game of one core, the answer for a game that is no longer the chosen one: nothing of it
        for info in [None, Some(("/g/other".to_string(), Json::parse(INFO).unwrap())), Some(("/g/s".to_string(), Json::parse(r#"{"cores":[]}"#).unwrap())), Some(("/g/s".to_string(), Json::Null))] {
            app.open_games_menu((0, 0), info);
            assert!(!labels(&app).iter().any(|label| label.starts_with("Reconvert with")));
        }
    }

    #[test]
    fn a_late_answer_opens_no_menu_over_anything_else() {
        let Some(mut app) = window() else { return };
        app.ui.games.open = true;
        let other = crate::games::Game { key: "/g/b".into(), system: "sms".into(), title: "B".into(), ..Default::default() };
        app.ui.games.list.push(other);
        app.ui.games.shown = vec![0, 1];
        let choose = |app: &mut App, key: &str| app.ui.games.selected = std::collections::HashSet::from([key.to_string()]);
        let says = |app: &mut App, key: &str| app.games_answer(GPending::Menu((5, 5), key.into()), &Json::parse(INFO).unwrap(), None);
        // a right click on A, whose drive sleeps, then on B: B's menu, and A's answer leaves it there
        choose(&mut app, "/g/b");
        says(&mut app, "/g/b");
        assert!(!labels(&app).is_empty());
        let Some(Overlay::Menu(menu)) = &mut app.ui.overlay else { panic!("B's menu") };
        menu.items.truncate(1);
        says(&mut app, "/g/s");
        assert_eq!(labels(&app).len(), 1, "B's own menu is still there");
        // the menu closed: A is not the chosen game; then it is, with a dialog open, or the list gone
        app.ui.overlay = None;
        says(&mut app, "/g/s");
        assert!(app.ui.overlay.is_none());
        choose(&mut app, "/g/s");
        app.message("A message".into());
        says(&mut app, "/g/s");
        assert!(matches!(app.ui.overlay, Some(Overlay::Dialog(_))));
        app.ui.overlay = None;
        // every other thing that covers the list (App::quiet): Help, the credits, the game memory, the leaderboard
        for panel in [Panel::Help(Default::default()), Panel::Credits(Box::new(crate::credits::Credits::new("")))] {
            app.ui.extras.panels.push(panel);
            says(&mut app, "/g/s");
            assert!(app.ui.overlay.is_none());
            app.ui.extras.panels.clear();
        }
        app.ui.memory = Some(Default::default());
        says(&mut app, "/g/s");
        assert!(app.ui.overlay.is_none());
        app.ui.memory = None;
        app.ui.board = Some(crate::board::Board::new(std::path::Path::new("nowhere")));
        says(&mut app, "/g/s");
        assert!(app.ui.overlay.is_none());
        app.ui.board = None;
        app.ui.games.open = false;
        says(&mut app, "/g/s");
        assert!(app.ui.overlay.is_none());
        app.ui.games.open = true;
        says(&mut app, "/g/s");
        assert!(!labels(&app).is_empty(), "in time, it opens");
    }

    #[test]
    fn the_card_asks_and_only_its_button_converts() {
        let Some(mut app) = window() else { return };
        let core = cores(&Json::parse(INFO).unwrap()).remove(0);
        app.games_act(GAct::ReconvertWith("/g/s".into(), core.clone()));
        let Some(Overlay::Dialog(mut dialog)) = app.ui.overlay.take() else { panic!("the card") };
        assert_eq!((dialog.title.as_str(), dialog.message.as_str()), ("Lotus 2 with One", core.words.as_str()));
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Escape)), Outcome::Act(Action::None)));
        assert_eq!((sent(&app, "reconvert").len(), sent(&app, "copies").len()), (0, 0), "nothing before the answer");
        let Outcome::Act(Action::Games(go)) = dialog.key(&Key::Named(NamedKey::Enter)) else { panic!("its button") };
        app.games_act(go);
        // the player's copies are asked for as before any conversion, then the core goes with the game
        app.copies_found(&Json::parse(r#"{"id":4,"copies":[]}"#).unwrap(), None);
        let asked = sent(&app, "reconvert");
        assert_eq!(asked.len(), 1);
        assert_eq!((asked[0].get("core").str(), asked[0].get("keys").arr()[0].str()), ("one", "/g/s"));
        // a plain Reconvert names none
        app.ui.games.looking_up = false;
        app.reconvert(vec!["/g/s".into()], None, false);
        app.copies_found(&Json::parse(r#"{"id":5,"copies":[]}"#).unwrap(), None);
        assert!(sent(&app, "reconvert")[1].get("core").opt_str().is_none());
    }
}
