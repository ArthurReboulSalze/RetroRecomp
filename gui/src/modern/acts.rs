//! What « Moderne »'s own buttons do: fold the bar, open « More » and the player's small menu, choose the columns, copy the log. Everything else is
//! the window's own (app/acts.rs); the menus' lines ask for the same actions as today's buttons.

use crate::account_app::{knowledge_items, site_items, AAct};
use crate::app::{Action, App, Pending, Ui};
use crate::json::obj;
use crate::overlay::{Item, Menu, Overlay};
use crate::theme::WindowStyle;
use crate::view::Btn;

/// « More »: what today's toolbar has at its right, the network's sign, the phone's and its switch, the language.
fn more_items(ui: &Ui) -> Vec<Item> {
    let button = |btn: Btn, key: &str| Item::Command { label: ui.tr(key), enabled: ui.enabled(btn), action: Action::Btn(btn) };
    let on = |key: &str, on: bool| format!("{} · {}", ui.tr(key), ui.tr(if on { "switch_on" } else { "switch_off" }));
    let news = if ui.extras.news() && ui.enabled(Btn::Update) { format!("{} · {}", ui.tr("updates_word"), ui.tr("new_word")) } else { ui.tr("updates_word") };
    let mut items = vec![
        if ui.options_open { Item::Command { label: ui.tr("options_close"), enabled: true, action: Action::Btn(Btn::Options) } } else { button(Btn::Options, "options") },
        Item::Command { label: news, enabled: ui.enabled(Btn::Update), action: Action::Btn(Btn::Update) },
        Item::Cascade { label: ui.tr("knowledge"), enabled: ui.enabled(Btn::Knowledge), items: knowledge_items(ui) },
        Item::Separator,
        Item::Command { label: on("mp_visible", ui.visible), enabled: true, action: Action::Btn(Btn::Visible) },
    ];
    if ui.phone.offered {
        items.push(button(Btn::Phone, "phone_title"));
        items.push(Item::Command { label: on("phone_serve", ui.phone.serving), enabled: true, action: Action::Btn(Btn::PhoneServe) });
    }
    items.extend([Item::Separator, button(Btn::Help, "help")]);
    if ui.sending_available {
        items.push(button(Btn::Report, "report_title"));
    }
    let languages = ui.languages.iter().enumerate().map(|(index, (code, name))| {
        Item::Radio { label: name.clone(), checked: *code == ui.language, enabled: true, action: Action::LanguagePicked(index) }
    }).collect();
    items.extend([button(Btn::Discord, "discord"), button(Btn::Credits, "credits"), Item::Separator, Item::Cascade { label: ui.tr("language"), enabled: true, items: languages }]);
    for item in &mut items {
        // « Options… » in a toolbar's hint is « Options » in a list
        if let Item::Command { label, .. } = item {
            *label = label.trim_end_matches(['…', '.']).to_string();
        }
    }
    items
}

/// The player in short form: all that a click on his corner gives in a high window.
fn player_items(ui: &Ui) -> Vec<Item> {
    let act = |label: String, enabled: bool, act: AAct| Item::Command { label, enabled, action: Action::Account(act) };
    let player = &ui.player;
    let mut items: Vec<Item> = player.numbers(ui).into_iter().map(|(value, word)| act(format!("{value} {word}"), false, AAct::Close)).collect();
    if !items.is_empty() {
        items.push(Item::Separator);
    }
    if player.may_choose() {
        items.push(act(ui.tr("account_pseudonym_change"), !ui.busy(), AAct::Name));
    }
    items.push(Item::Command { label: ui.tr("leaderboard"), enabled: ui.enabled(Btn::Board), action: Action::Btn(Btn::Board) });
    if player.available && player.signed {
        items.push(Item::Separator);
        items.extend(site_items(ui).into_iter().take(if player.may_choose() { 2 } else { 3 }));
        items.push(Item::Separator);
    }
    items.push(Item::Command { label: ui.tr(if player.signed { "account_sign_out" } else { "account_sign_in" }), enabled: ui.enabled(Btn::Sign), action: Action::Btn(Btn::Sign) });
    items
}

impl App {
    pub(crate) fn modern_button(&mut self, btn: Btn) {
        let Some(placed) = self.layout.modern.clone() else { return };
        let place = self.layout.buttons.iter().find(|(one, _)| *one == btn).map(|(_, rect)| *rect).unwrap_or_default();
        // a menu of the bar stands beside it, its foot at the button's
        let beside = (placed.bar.right() - 2, place.bottom());
        match btn {
            Btn::Fold => {
                self.ui.bar_closed = Some(!placed.folded);
                self.request("preferences", obj([("values", obj([("bar_closed", (!placed.folded).into())]))]), Pending::Ignore);
            }
            Btn::More => self.ui.overlay = Some(Overlay::Menu(Menu::new(beside, more_items(&self.ui)))),
            Btn::Account => self.ui.overlay = Some(Overlay::Menu(Menu::new(beside, player_items(&self.ui)))),
            Btn::Columns => self.columns_menu(false),
            Btn::LogCopy => {
                // what is chosen, else the whole log; the choice stays as it was
                let kept = self.ui.log.selection;
                if self.ui.log.selected_range().is_none() {
                    self.ui.log.select_all();
                }
                self.log_copy();
                self.ui.log.selection = kept;
            }
            _ => {}
        }
    }

    /// The window in this style from its next frame: nothing of the other's is held.
    pub(crate) fn show_style(&mut self, style: WindowStyle) {
        if self.ui.style == style {
            return;
        }
        let ui = &mut self.ui;
        ui.style = style;
        (ui.hover, ui.tooltip, ui.pressed, ui.band_focus, ui.gripped, ui.convert_play) = (None, None, None, None, None, None);
        ui.band_motion = Default::default();
        ui.names.corner.clear();
        ui.player.drawn = None;         // the portrait has another size there
        self.drag = None;
        self.redraw();
    }
}
