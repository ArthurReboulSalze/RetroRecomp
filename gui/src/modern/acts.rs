//! What « Moderne »'s own buttons do: fold the bar, open « More » and the player's small menu, choose the columns, copy the log. Everything else is
//! the window's own (app/acts.rs); the menus' lines ask for the same actions as today's buttons.

use crate::account_app::{knowledge_items, site_items, AAct};
use crate::app::{Action, App, Pending, Ui};
use crate::json::obj;
use crate::extras::XAct;
use crate::games_app::GAct;
use crate::modern::pictures::Thin;
use crate::overlay::{Item, Menu, Overlay};
use crate::theme::WindowStyle;
use crate::view::{Btn, Target};

/// The picture of a menu's line, by what the line does, in every menu of this style; and whether it takes away something that is not there
/// any more afterwards (its words are red).
pub fn picture(action: &Action) -> (Option<Thin>, bool) {
    let picture = match action {
        Action::Btn(btn) => match btn {
            Btn::ConvertAll => Thin::ConvertAll,
            Btn::Convert => Thin::Convert,
            Btn::Options => Thin::Options,
            Btn::Update => Thin::Download,
            Btn::Visible => Thin::Antenna,
            Btn::Phone | Btn::PhoneServe => Thin::Phone,
            Btn::Help => Thin::Help,
            Btn::Report => Thin::Report,
            Btn::Discord => Thin::Community,
            Btn::Credits => Thin::Info,
            Btn::Board => Thin::Trophy,
            Btn::Pause => Thin::Pause,
            Btn::Stop | Btn::GamesStop => Thin::Stop,
            Btn::Retry | Btn::Reconvert => Thin::Retry,
            Btn::Play => Thin::Play,
            Btn::MpHost => Thin::Multi,
            Btn::MpJoin => Thin::SignIn,
            _ => return (None, false),
        },
        Action::Retry => Thin::Retry,
        Action::AutoCover => Thin::Scan,
        Action::LogCopy => Thin::Copy,
        Action::LogSelectAll | Action::SelectAll => Thin::List,
        Action::OpenRomFolder => Thin::RomFolder,
        Action::OpenGameFolder => Thin::Folder,
        Action::OpenConversionLog => Thin::List,
        Action::RemoveSelected => Thin::Minus,
        Action::Clear => Thin::Clear,
        Action::ColumnsReset(_) => Thin::Retry,
        Action::Extra(XAct::ReportRow(_) | XAct::ReportRows(_) | XAct::ReportGame(_)) => Thin::Report,
        Action::Extra(XAct::Patch(..)) => Thin::Plus,
        Action::Phone(crate::phone_app::PAct::Remove(_)) => Thin::Minus,
        Action::Phone(_) => Thin::Phone,
        Action::Bundle(crate::bundle_app::BAct::Delete) => return (Some(Thin::Cross), true),
        Action::Bundle(crate::bundle_app::BAct::Folder(_)) => Thin::Folder,
        Action::Bundle(crate::bundle_app::BAct::Make) => Thin::ConvertAll,
        Action::Games(act) => match act {
            GAct::Play => Thin::Play,
            GAct::Host => Thin::Multi,
            GAct::Favorite => Thin::Star,
            GAct::FetchInfo => Thin::Info,
            GAct::Covers | GAct::QueueCovers | GAct::ApplyCovers => Thin::Image,
            GAct::UndoCover => Thin::Left,
            GAct::RemoveCover => Thin::Minus,
            GAct::Reconvert | GAct::ReconvertWith(..) => Thin::Retry,
            GAct::Rescan => Thin::Search,
            GAct::Further(_) => Thin::Paths,
            GAct::OpenFolder => Thin::Folder,
            GAct::CustomReset => Thin::Retry,
            GAct::Delete => return (Some(Thin::Cross), true),
            _ => return (None, false),
        },
        Action::Account(act) => match act {
            AAct::Sync => Thin::Scan,
            AAct::Import => Thin::Download,
            AAct::Export | AAct::Site(_) => Thin::External,
            AAct::Memory => Thin::Knowledge,
            AAct::Name | AAct::Pseudonym => Thin::User,
            AAct::SignOut => Thin::SignOut,
            _ => return (None, false),
        },
        _ => return (None, false),
    };
    (Some(picture), false)
}

/// A line with something at its right, under its own picture (`picture`).
fn ended(item: Item, right: String, news: bool) -> Item {
    Item::With { icon: None, right, news, hint: None, item: Box::new(item) }
}

/// « More »: what today's toolbar has at its right, the network's sign, the phone's and its switch, the language. What stands at the right of a
/// line is a state read as the menu opens: every line that changes one closes the menu.
pub(crate) fn more_items(ui: &Ui) -> Vec<Item> {
    let line = |btn: Btn, label: String, enabled: bool, right: String, news: bool| Item::With {
        // « Options… » in a toolbar's hint is « Options » in a list
        icon: None, right, news, hint: ui.tooltip_for(Target::Button(btn)).filter(|_| ui.tips),
        item: Box::new(Item::Command { label: label.trim_end_matches(['…', '.']).to_string(), enabled, action: Action::Btn(btn) }),
    };
    let button = |btn: Btn, key: &str, right: String| line(btn, ui.tr(key), ui.enabled(btn), right, false);
    let switch = |on: bool| ui.tr(if on { "switch_on" } else { "switch_off" }).to_lowercase();
    let news = ui.extras.news() && ui.enabled(Btn::Update);
    let cascade = |icon: Thin, key: &str, enabled: bool, right: String, items: Vec<Item>| Item::With {
        icon: Some(icon), right, news: false, hint: None, item: Box::new(Item::Cascade { label: ui.tr(key), enabled, items }),
    };
    // what the bar had no room for in this window, first
    let mut items: Vec<Item> = ui.bar_left_out.borrow().iter().filter_map(|btn| Some(button(*btn, btn.words(ui.paused).0?, String::new()))).collect();
    if !items.is_empty() {
        items.push(Item::Separator);
    }
    items.extend([
        if ui.options_open { line(Btn::Options, ui.tr("options_close"), true, String::new(), false) } else { button(Btn::Options, "options", String::new()) },
        line(Btn::Update, ui.tr("updates_word"), ui.enabled(Btn::Update), if news { ui.tr("new_word") } else { String::new() }, news),
    ]);
    if ui.phone.offered {
        items.push(button(Btn::Phone, "phone_title", ui.phone.first().map_or(String::new(), |known| known.name.clone())));
        items.push(line(Btn::PhoneServe, ui.tr("phone_serve"), true, switch(ui.phone.serving), false));
    }
    items.push(line(Btn::Visible, ui.tr("mp_visible"), true, switch(ui.visible), false));
    items.push(cascade(Thin::Knowledge, "knowledge", ui.enabled(Btn::Knowledge), String::new(), knowledge_items(ui)));
    items.extend([Item::Separator, button(Btn::Help, "help_key_help", String::new())]);
    if ui.sending_available {
        items.push(button(Btn::Report, "report_title", String::new()));
    }
    let languages = ui.languages.iter().enumerate().map(|(index, (code, name))| {
        Item::Radio { label: name.clone(), checked: *code == ui.language, enabled: true, action: Action::LanguagePicked(index) }
    }).collect();
    let spoken = ui.languages.iter().find(|(code, _)| *code == ui.language).map_or(String::new(), |(_, name)| name.clone());
    let version = if ui.version.is_empty() { String::new() } else { format!("v{}", ui.version) };
    items.extend([button(Btn::Discord, "discord", String::new()), Item::Separator, cascade(Thin::Globe, "language", true, spoken, languages),
                  button(Btn::Credits, "credits", version)]);
    items
}

/// The player in short form: all that a click on his corner gives in a high window.
pub(crate) fn player_items(ui: &Ui) -> Vec<Item> {
    let act = |label: String, enabled: bool, act: AAct| Item::Command { label, enabled, action: Action::Account(act) };
    let player = &ui.player;
    let mut items: Vec<Item> = player.numbers(ui).into_iter().map(|(value, word)| ended(act(word, false, AAct::Close), value, false)).collect();
    items.extend(player.notes(ui).into_iter().map(|note| act(note, false, AAct::Close)));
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
    let (word, icon) = if player.signed { ("account_sign_out", Thin::SignOut) } else { ("account_sign_in", Thin::SignIn) };
    items.push(Item::With { icon: Some(icon), right: String::new(), news: false, hint: None,
                            item: Box::new(Item::Command { label: ui.tr(word), enabled: ui.enabled(Btn::Sign), action: Action::Btn(Btn::Sign) }) });
    items
}

impl App {
    pub(crate) fn modern_button(&mut self, btn: Btn) {
        let Some(placed) = self.layout.modern.clone() else { return };
        let place = self.layout.buttons.iter().find(|(one, _)| *one == btn).map(|(_, rect)| *rect).unwrap_or_default();
        // a menu of the bar stands beside it, its foot at the button's
        let beside = |items: Vec<Item>| Some(Overlay::Menu(Menu::new((placed.bar.right() - 2, place.bottom()), items).rising()));
        match btn {
            Btn::Fold => {
                self.ui.bar_closed = Some(!placed.folded);
                self.request("preferences", obj([("values", obj([("bar_closed", (!placed.folded).into())]))]), Pending::Ignore);
            }
            Btn::More => self.ui.overlay = beside(more_items(&self.ui)),
            Btn::Account => self.ui.overlay = beside(player_items(&self.ui)),
            Btn::Reconvert => self.games_act(GAct::Reconvert),
            Btn::MpHost | Btn::MpJoin => self.mp_choice(btn == Btn::MpHost),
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
