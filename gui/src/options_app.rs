//! What Options does (options.rs places and draws it): opening and saving through the converter's services, the clicks,
//! the keys of a field, the wheel, the lists, the file pickers, the confirmations, and the answers and events of its tasks.

use crate::app::{json_args, Action, App, Drag, Pending};
use crate::form::{Edit, Editing};
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::options::{most_scroll, Act, Kind, Part, Pick, PANEL, STAYS};
use crate::overlay::{Choice, Dialog, Dropdown, Overlay, Picker, PickerWords};
use crate::paint::{thumb, Scale};
use crate::theme::{Palette, WindowStyle};
use crate::view::Target;
use winit::keyboard::Key;

/// The fields that hold a whole number: typing anything else is refused.
fn numeric(key: &str) -> bool {
    matches!(key, "frames" | "object_store_gb") || ["scan_passes/", "scan_frames/", "console_jobs/"].iter().any(|prefix| key.starts_with(prefix))
}

impl App {
    pub(crate) fn s(&self) -> Scale {
        Scale(self.scale)
    }

    fn option_scroll(&self, list: usize) -> i32 {
        if list == PANEL { self.ui.options.scroll } else { 0 }
    }

    /// The Options button: open the page (its values read again from the converter), or save it and close it.
    pub(crate) fn toggle_options(&mut self) {
        if self.ui.options_open {
            self.save_options();
        } else if !self.ui.busy() {
            // from the front-end the page takes its place (it was drawn under it: Arthur, 9 Dec 2026)
            self.leave_front_end();
            self.request("options", Json::Obj(Vec::new()), Pending::Options);
        }
    }

    fn save_options(&mut self) {
        self.ui.options.editing = None;
        let values = self.ui.options.to_json();
        self.request("save_options", obj([("values", values)]), Pending::SaveOptions);
    }

    pub(crate) fn options_answer(&mut self, pending: Pending, answer: &Json, error: Option<String>) {
        match pending {
            Pending::Options => {
                if let Some(error) = error {
                    self.message(error);
                    return;
                }
                let mode = self.ui.system_mode.clone();
                self.ui.options.load(answer, &self.ui.strings, &mode);
                self.ui.options.land(&mode);
                self.ui.corners = self.ui.options.text(crate::options::CORNERS).trim().parse::<u8>().unwrap_or(crate::gfx::CORNERS_SQUARE)
                    .min(crate::gfx::CORNERS_PILL);
                // what the page says is what its save writes: the window agrees with it (a file that refused the first start's choice)
                if self.ui.options.values.contains_key(crate::options::STYLE) {
                    self.show_style(WindowStyle::read(self.ui.options.text(crate::options::STYLE)));
                }
                self.ui.options_open = true;
                self.ui.hover = None;
                self.ui.tooltip = None;
                self.request("space_measure", Json::Obj(Vec::new()), Pending::Ignore);
                self.request_estimate();
                self.look_at_firmware();
            }
            Pending::SaveOptions => {
                if let Some(error) = error {
                    // a number out of its range, an empty games folder, a locked keyring: the page stays open
                    (self.ui.then_front_end, self.ui.then_home, self.ui.extras.setup_again) = (false, false, false);
                    // the part that holds what was refused is shown; the keyring's words are about the box art's passwords
                    let keyring = (error == self.ui.tr("cover_unlock_failed")).then_some((Part::BoxArt, None));
                    if let Some((part, machine)) = self.ui.options.refused().or(keyring) {
                        self.ui.options.machine = machine.unwrap_or_else(|| self.ui.options.machine.clone());
                        self.ui.options.show(part);
                        self.ui.options.scroll = 0;
                    }
                    self.message(error);
                    return;
                }
                // « Wheel » or « Whole list » for the front-end's actions menu: the next menu follows it (it was read once, at
                // the front-end's first opening, so both values drew the wheel until the next start: 9 Dec 2026)
                self.ui.follow_options();
                // a smaller box-art cache: the window's scaled covers over it go at once, on the decoder's thread
                if let Some(decoder) = &self.wall_decoder {
                    decoder.limit(crate::cover_cache::chosen(self.ui.options.text("box_art_cache_mb").trim().parse::<f64>().ok()));
                }
                self.ui.options_open = false;
                self.ui.options.editing = None;
                self.ui.options.picking = None;
                self.ui.hover = None;
                self.ui.tooltip = None;
                self.request("space_cancel", Json::Obj(Vec::new()), Pending::Ignore);
                if answer.get("channel_changed").bool() {
                    self.channel_changed();
                }
                if answer.get("output_changed").bool() {
                    self.reload_queue();
                }
                if std::mem::take(&mut self.ui.then_home) {
                    self.go_home();
                } else if std::mem::take(&mut self.ui.then_front_end) {
                    self.enter_front_end(false);
                }
            }
            Pending::NativeColour(key) => {
                if error.is_some() || !answer.get("available").bool() {
                    self.ui.options.no_colour_dialog = true; // the hex field only, from then on
                } else if let Some(colour) = crate::theme::parse_colour(answer.get("colour").str()) {
                    self.ui.options.set_text(&key, crate::theme::hex(colour));
                    self.custom_colour_changed();
                }
            }
            Pending::Estimate(key) => {
                self.ui.options.estimates.insert(key, answer.get("text").str().to_string());
            }
            Pending::Paste => {
                let pasted: String = answer.get("text").str().trim().chars().filter(|c| !c.is_control()).collect();
                if let Some(mut edit) = self.ui.options.editing.take() {
                    if !(numeric(&edit.key) && !pasted.chars().all(|c| c.is_ascii_digit())) {
                        let mut text = self.ui.options.text(&edit.key).to_string();
                        edit.insert(&mut text, &pasted);
                        self.ui.options.set_text(&edit.key, text);
                    }
                    self.ui.options.editing = Some(edit);
                }
            }
            Pending::Discoveries => {
                let text = match error {
                    Some(error) => error,
                    None => self.ui.strings.f(answer.get("key").str(), &[("error", Arg::S(answer.get("error").display()))]),
                };
                self.ui.options.statuses.insert("discoveries".into(), text);
            }
            Pending::SpaceFree(part) => {
                if error.is_some() || !answer.get("started").bool() {
                    self.ui.options.cleaning = false;
                    self.ui.options.space.remove(&part);
                    self.request("space_measure", Json::Obj(Vec::new()), Pending::Ignore);
                    if let Some(error) = error {
                        self.message(error);
                    }
                }
            }
            _ => {}
        }
    }

    pub(crate) fn options_event(&mut self, name: &str, event: &Json) {
        let o = &mut self.ui.options;
        match name {
            "firmware_status" => {
                // a field changed since has its own answer on the way
                let name = event.get("name").str().to_string();
                if event.get("value").str() == o.text(&name) {
                    o.statuses.insert(name, event.get("text").display());
                }
            }
            "space" => {
                o.space.insert(event.get("part").str().to_string(), event.clone());
            }
            "cleaning_done" => o.cleaning = false,
            // signed in while the page was open, or withdrawn on the site: the box as the converter keeps it
            "feedback_done" => {
                let system = event.get("system").str().to_string();
                o.importing.remove(&system);
                let text = if event.get("error").is_null() {
                    let report = event.get("report");
                    let mut values = json_args(report);
                    values.push(("kib".into(), Arg::N(report.get("bytes").num() / 1024.0)));
                    let values: Vec<(&str, Arg)> = values.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
                    self.ui.strings.f("feedback_import_summary", &values)
                } else {
                    self.ui.strings.t("feedback_import_error")
                };
                self.ui.options.statuses.insert(format!("feedback/{system}"), text);
            }
            "option_action" => {
                let text = match event.get("error").opt_str() {
                    Some(error) => error.to_string(),
                    None => {
                        let values = json_args(event.get("values"));
                        let values: Vec<(&str, Arg)> = values.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
                        self.ui.strings.f(event.get("key").str(), &values)
                    }
                };
                o.actions.insert(event.get("name").str().to_string(), (event.get("phase").str().to_string(), text));
            }
            _ => {}
        }
    }

    /// The time one game of the machine shown takes at its level, asked once per machine and level.
    /// What each firmware field of the page holds: asked when the page opens, the machine changes or a field is left with another path.
    pub(crate) fn look_at_firmware(&mut self) {
        if self.ui.options_open {
            for (name, value) in self.ui.options.due_checks() {
                self.request("firmware_status", obj([("name", name.into()), ("value", value.into())]), Pending::Ignore);
            }
        }
    }

    fn request_estimate(&mut self) {
        let Some(machine) = self.ui.options.current().filter(|machine| machine.scan) else { return };
        let id = machine.id.clone();
        let level = self.ui.options.text(&format!("scan_level/{id}")).to_string();
        let key = format!("{id}/{level}");
        if !self.ui.options.estimates.contains_key(&key) {
            self.request("level_estimate", obj([("console", id.into()), ("level", level.into())]), Pending::Estimate(key));
        }
    }

    /// Something the converter is doing for the page: its spinner turns.
    pub(crate) fn option_spinning(&self) -> bool {
        self.ui.options_open && (self.ui.options.cleaning || self.ui.options.actions.values().any(|(phase, _)| phase == "working"))
    }

    /// Whether `target` is a field the keys can go to.
    pub(crate) fn option_field_at(&self, target: Option<Target>) -> bool {
        let Some(Target::Opt(column, index)) = target else { return false };
        let Some(widget) = self.layout.options.as_ref().and_then(|placed| placed.widget(column, index)) else { return false };
        if !widget.enabled {
            return false;
        }
        match widget.kind {
            Kind::Field { .. } => true,
            Kind::Number { .. } => self.mouse.0 < widget.rect.right() - self.s().px(16.0),
            _ => false,
        }
    }

    /// Whether `target` is a slider a finger can pull.
    pub(crate) fn on_slider(&self, target: Option<Target>) -> bool {
        let Some(Target::Opt(column, index)) = target else { return false };
        self.layout.options.as_ref().and_then(|placed| placed.widget(column, index))
            .is_some_and(|widget| widget.enabled && matches!(widget.kind, Kind::Slider { .. }))
    }

    pub(crate) fn option_press(&mut self, target: Target) {
        let Some(placed) = self.layout.options.clone() else { return };
        let (x, y) = self.mouse;
        match target {
            Target::OptBar => {
                let column = &placed.columns[PANEL];
                let scroll = self.ui.options.scroll;
                let (top, h) = thumb(column.bar, scroll as f32, column.view.h as f32, column.content as f32);
                if y >= top && y < top + h {
                    self.drag = Some(Drag::OptionThumb(y - top));
                } else {
                    let page = column.view.h * 9 / 10;
                    let step = if y < top { -page } else { page };
                    self.ui.options.scroll = (scroll + step).clamp(0, most_scroll(column));
                }
            }
            Target::Opt(number, index) => {
                let Some(widget) = placed.widget(number, index).cloned() else { return };
                if !widget.enabled {
                    return;
                }
                (self.ui.options.sliding, self.ui.options.list_focus) = (None, false);
                let scroll = self.option_scroll(number);
                let rect = crate::gfx::Rect::new(widget.rect.x, widget.rect.y - scroll, widget.rect.w, widget.rect.h);
                match widget.kind {
                    Kind::Check { key, .. } => {
                        let on = !self.ui.options.flag(&key);
                        self.ui.options.set_flag(&key, on);
                        self.option_toggled(&key);
                    }
                    Kind::Number { key, least, most, empty } if x >= rect.right() - self.s().px(16.0) => {
                        let step = if y < rect.y + rect.h / 2 { 1 } else { -1 };
                        let value = self.ui.options.text(&key).trim().parse::<i64>().unwrap_or(empty - step);
                        self.ui.options.set_text(&key, (value + step).clamp(least, most).to_string());
                    }
                    Kind::Slider { key, .. } => {
                        // a press puts the knob there, then it follows the pointer; the slider has the keyboard until another press
                        self.ui.options.editing = None;
                        self.ui.options.sliding = Some(key);
                        self.drag = Some(crate::app::Drag::OptionSlider(number, index));
                        self.option_slide(number, index, x);
                    }
                    Kind::Field { key, secret } => self.focus_field(key, secret, rect, x),
                    Kind::Number { key, .. } => self.focus_field(key, false, rect, x),
                    Kind::Choice { pick, entries, chosen } => {
                        let mut list = Dropdown::new(rect, entries, chosen, Action::OptionPicked);
                        if matches!(pick, Pick::Machine) {
                            list.groups = self.ui.options.machine_groups(&self.ui.strings);
                            list.makers = self.ui.options.machine_makers();
                            list.tips = self.ui.options.machine_tips();
                        } else if matches!(&pick, Pick::Value(key, _) if key == "theme") {
                            list.groups = self.ui.options.theme_groups(&self.ui.strings);
                        }
                        self.ui.options.picking = Some(pick);
                        self.ui.overlay = Some(Overlay::Dropdown(list));
                    }
                    Kind::Part { part, .. } => self.ui.options.show(part),
                    Kind::Button { .. } | Kind::Icon { .. } => self.ui.pressed = Some(target),
                    // an « i »: its explanation stays up until the pointer moves on (a hover shows it after a moment)
                    Kind::Note => {
                        if let Some(tip) = widget.tip.clone().filter(|tip| !tip.trim().is_empty()) {
                            self.ui.tooltip = Some((tip, self.mouse));
                        }
                    }
                    _ => {}
                }
            }
            _ => {}
        }
    }

    fn focus_field(&mut self, key: String, secret: bool, rect: crate::gfx::Rect, x: i32) {
        let text = self.ui.options.text(&key).to_string();
        let shift = self.mods.shift_key();
        let mut edit = match self.ui.options.editing.take() {
            Some(edit) if edit.key == key => edit,
            _ => Editing::new(key, &text),
        };
        let s = self.s();
        if let Some(measure) = self.text.as_mut() {
            let style = crate::text::Style::ui(s.pt(9.0));
            let shown = crate::form::shown_text(&text, secret);
            edit.place(&text, &shown, x - rect.x - crate::form::field_pad(s, self.ui.modern()), measure, style, shift);
        }
        self.ui.options.editing = Some(edit);
    }

    pub(crate) fn option_release(&mut self, target: Target) {
        let Target::Opt(number, index) = target else { return };
        let Some(widget) = self.layout.options.as_ref().and_then(|placed| placed.widget(number, index)).cloned() else { return };
        if let (Kind::Button { act, .. } | Kind::Icon { act, .. }, true) = (widget.kind, widget.enabled) {
            self.option_act(act);
        }
    }

    /// Other colours: the portrait, made once with its ring and its ground in the ones before, is made again.
    pub(crate) fn take_colours(&mut self, pal: Palette) {
        self.ui.pal = pal;
        self.ui.player.drawn = None;
    }

    /// The window's colours, kept as the last shown so that a random start takes another.
    pub(crate) fn show_theme(&mut self, name: &str) {
        self.take_colours(Palette::of(name, self.custom_colours()));
        self.ui.theme = name.to_string();
        self.request("preferences", obj([("values", obj([("theme_last", name.into())]))]), Pending::Ignore);
    }

    /// The custom theme's two colours as the Options page holds them, when both are colours.
    fn custom_colours(&self) -> Option<(crate::theme::Rgb, crate::theme::Rgb)> {
        let colour = |key| crate::theme::parse_colour(self.ui.options.text(key));
        colour("theme_background").zip(colour("theme_accent"))
    }

    /// A custom colour typed or picked: the window takes it at once, once both fields are colours.
    fn custom_colour_changed(&mut self) {
        if self.ui.options.text("theme") == crate::theme::CUSTOM {
            if let Some((background, accent)) = self.custom_colours() {
                self.take_colours(Palette::custom(background, accent));
                self.ui.theme = crate::theme::CUSTOM.into();
            }
        }
    }

    /// Another theme than the one shown, by chance.
    fn random_theme(&mut self) {
        let name = crate::theme::random(&self.ui.theme, crate::theme::seed());
        self.show_theme(name);
    }

    /// The theme of a hello: the one chosen, or in random mode another than the last start's, once for the whole run (the bridge's
    /// hello comes after an early start's, and again after an update).
    pub(crate) fn start_theme(&mut self, answer: &Json, early: bool) {
        if !answer.get("theme_random").bool() {
            // no theme named: the custom one; without its two colours, Retro-Recomp's own (gui_common.DEFAULT_THEME)
            let custom = crate::theme::custom_pair(answer.get("theme_custom"));
            let name = match answer.get("theme").str() {
                "" => crate::theme::CUSTOM.to_string(),
                name => name.to_string(),
            };
            self.take_colours(Palette::of(&name, custom));
            self.ui.theme = name;
        } else {
            if self.ui.theme.is_empty() {
                let last = answer.get("theme_last").str();
                self.ui.theme = crate::theme::random(if last.is_empty() { crate::theme::DEFAULT } else { last }, crate::theme::seed()).to_string();
                self.take_colours(Palette::named(&self.ui.theme));
            }
            if !early {
                let name = self.ui.theme.clone();
                self.request("preferences", obj([("values", obj([("theme_last", name.into())]))]), Pending::Ignore);
            }
        }
    }

    /// A check box changed: what follows from it at once.
    fn option_toggled(&mut self, key: &str) {
        let o = &mut self.ui.options;
        match key {
            "custom_output" => {
                if o.flag("custom_output") {
                    let path = o.custom_path.clone().unwrap_or_else(|| o.default_output.clone());
                    o.set_text("output", path);
                } else {
                    o.custom_path = Some(o.text("output").to_string());
                    let default = o.default_output.clone();
                    o.set_text("output", default);
                }
            }
            "log_timestamps" => self.ui.log.timed = o.flag("log_timestamps"),
            "show_tips" => self.ui.tips = o.flag("show_tips"),
            crate::options::CORNERS => self.ui.corners = o.text(crate::options::CORNERS).trim().parse::<u8>().unwrap_or(0).min(crate::gfx::CORNERS_PILL),
            "theme_random" if o.flag("theme_random") => self.random_theme(),
            "theme_random" => {
                let chosen = o.text("theme").to_string();
                self.show_theme(&chosen);
            }
            _ => {}
        }
    }

    pub(crate) fn option_picked(&mut self, index: usize) {
        let Some(pick) = self.ui.options.picking.take() else { return };
        match pick {
            Pick::Value(key, values) => {
                let Some(value) = values.get(index).cloned() else { return };
                // a theme the player saved: the custom one with its two colours
                if key == "theme" && self.ui.options.pick_saved_theme(&value) {
                    self.show_theme(crate::theme::CUSTOM);
                    return;
                }
                if key == "theme" {
                    self.ui.options.set_text("theme_saved_name", String::new());     // a preset, or Custom itself
                }
                self.ui.options.set_text(&key, value.clone());
                if key == "theme" {
                    self.ui.options.set_flag("theme_random", false);        // a theme chosen is a theme kept
                    self.show_theme(&value);                                // the window takes it at once: no restart
                } else if key == crate::options::STYLE {
                    self.show_style(WindowStyle::read(&value));             // at once too, kept when the page closes
                } else if key == "pad_light" {
                    let output = self.ui.options.text("output").to_string();
                    self.request("pad_light", obj([("choice", value.into()), ("output", output.into())]), Pending::Ignore);
                } else if key.starts_with("scan_level/") {
                    self.request_estimate();
                }
            }
            Pick::Machine => {
                if let Some(machine) = self.ui.options.machines.get(index) {
                    self.ui.options.machine = machine.id.clone();
                    self.ui.options.scroll = 0;
                    self.request_estimate();
                    self.look_at_firmware();
                }
            }
            Pick::Language => self.pick_language(index),
            Pick::Provider => self.ui.options.provider = index.min(self.ui.options.providers.len().saturating_sub(1)),
        }
    }

    pub(crate) fn option_act(&mut self, act: Act) {
        let t = |app: &App, key: &str| app.ui.strings.t(key);
        match act {
            Act::Close => self.save_options(),
            Act::BrowseOutput => {
                let title = t(self, "pick_output");
                self.path_picker("output".into(), true, Vec::new(), title);
            }
            Act::RomFolders => self.roms_open(),
            Act::Setup => {
                self.ui.extras.setup_again = true;
                self.save_options();
            }
            Act::WriteGamelist => self.request("gamelists_write", obj([]), Pending::Ignore),
            Act::Browse { key, folder } => {
                let option = self.ui.options.current().and_then(|machine| machine.options.iter().find(|option| option.name == key)).cloned();
                let (patterns, title) = match &option {
                    Some(option) => {
                        let label = if option.label_key { t(self, &option.label) } else { option.label.clone() };
                        (option.patterns.clone(), if option.title_is_label { label } else { t(self, "browse") })
                    }
                    None => (Vec::new(), t(self, if key.starts_with("rom_paths/") { "rom_folder" } else { "feedback_folder" })),
                };
                self.path_picker(key, folder, patterns, title);
            }
            Act::CheckFirmware(name) => {
                let value = self.ui.options.text(&name).to_string();
                self.request("firmware_status", obj([("name", name.into()), ("value", value.into())]), Pending::Ignore);
            }
            Act::Default(key) => self.ui.options.set_text(&key, String::new()),
            Act::FeedbackImport(system) => {
                let o = &mut self.ui.options;
                if !o.importing.insert(system.clone()) {
                    return;
                }
                o.statuses.insert(format!("feedback/{system}"), self.ui.strings.t("feedback_import_busy"));
                let fields = obj([("system", system.into()), ("output", o.text("output").to_string().into()),
                                  ("custom_output", o.flag("custom_output").into()), ("feedback_paths", o.feedback_paths())]);
                self.request("feedback_import", fields, Pending::Ignore);
            }
            Act::Action(system, name) => {
                self.request("option_action", obj([("system", system.into()), ("name", name.into())]), Pending::Ignore);
            }
            Act::FreeDisk | Act::RemoveTools | Act::ClearStore | Act::ClearBoxArt | Act::ClearDiscoveries => self.confirm(act),
            Act::CoverLink(provider) => self.request("open_url", obj([("which", format!("cover:{provider}").into())]), Pending::Ignore),
            Act::AccountSign => self.account_act(crate::account_app::AAct::Sign),
            Act::AccountSite => self.account_act(crate::account_app::AAct::Site("/account")),
            Act::AccountShop => self.account_act(crate::account_app::AAct::Site("/account#shop")),
            Act::AccountItems => self.account_act(crate::account_app::AAct::Site("/account#items")),
            Act::PickColour(key) => {
                let fields = obj([("colour", self.ui.options.text(&key).to_string().into()), ("title", t(self, &key).into()),
                                  ("owner", Json::Num(self.owner_handle()))]);
                self.request("native_colour", fields, Pending::NativeColour(key));
            }
            // the search of a folder comes with a later step of the Rust window
            Act::FirmwareSearch => self.firmware_pick(),
            Act::SaveTheme | Act::SaveThemeGo | Act::ThemeCardClose | Act::ReplaceTheme(_) | Act::DeleteTheme(_) => {
                self.theme_act(act)
            }
        }
    }

    /// The custom theme's saved names (Arthur, 16 December 2026): the floppy disk names the two colours shown, OK or Enter keeps
    /// them under that name in the theme list, a name already there is replaced after a question; the cross removes a theme the
    /// player saved (never a preset), and the theme shown then goes back to Retro-Recomp's colours. The list is written to the
    /// preferences at once (`theme_saved`); the theme chosen, with the page's other values, when the page is saved.
    pub(crate) fn theme_act(&mut self, act: Act) {
        let t = |app: &App, key: &str| app.ui.strings.t(key);
        match act {
            Act::SaveTheme => self.ui.overlay = Some(Overlay::Prompt(theme_card(&self.ui))),
            Act::ThemeCardClose => self.ui.overlay = None,
            Act::SaveThemeGo => {
                let typed = match &self.ui.overlay {
                    Some(Overlay::Prompt(card)) => card.field(0).to_string(),
                    _ => return,
                };
                let refused = match (crate::options::Options::theme_name(&typed), self.custom_colours()) {
                    (None, _) => Some("theme_save_empty"),
                    (_, None) => Some("theme_colour_invalid"),
                    (Some(name), Some(_)) if self.ui.options.saved_theme_named(&name).is_some() => {
                        let message = self.ui.strings.f("theme_replace_confirm", &[("name", Arg::S(name.clone()))]);
                        let choices = vec![
                            Choice { label: t(self, "dialog_no"), note: String::new(), primary: true, action: Action::OptionTheme(Act::SaveTheme) },
                            Choice { label: t(self, "dialog_yes"), note: String::new(), primary: false, action: Action::OptionTheme(Act::ReplaceTheme(name)) },
                        ];
                        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), message, choices, Action::None)));
                        None
                    }
                    (Some(_), Some(_)) if self.ui.options.saved_themes.len() >= crate::options::SAVED_THEMES_MOST => Some("theme_save_full"),
                    (Some(name), Some(_)) => {
                        self.keep_theme(name);
                        None
                    }
                };
                if let (Some(key), Some(Overlay::Prompt(card))) = (refused, self.ui.overlay.as_mut()) {
                    card.message = self.ui.strings.t(key);
                }
            }
            Act::ReplaceTheme(name) => self.keep_theme(name),
            Act::DeleteTheme(name) => {
                if self.ui.options.delete_saved_theme(&name) {
                    self.show_theme(crate::theme::CUSTOM);          // the theme shown is gone: Retro-Recomp's own colours
                }
                self.write_saved_themes();
            }
            _ => {}
        }
    }

}

/// The floppy disk's card: the theme's name (the saved theme shown's, else empty), OK (Enter) and Cancel (Escape).
pub(crate) fn theme_card(ui: &crate::app::Ui) -> crate::prompt::Prompt {
    use crate::prompt::{Button, Field, Prompt};
    let name = ui.options.saved_theme_shown().map(|index| ui.options.saved_themes[index].0.clone()).unwrap_or_default();
    let buttons = vec![
        Button { label: ui.strings.t("dialog_ok"), primary: true, action: Action::OptionTheme(Act::SaveThemeGo) },
        Button { label: ui.strings.t("knowledge_cancel"), primary: false, action: Action::OptionTheme(Act::ThemeCardClose) },
    ];
    let mut card = Prompt::new(ui.strings.t("theme_save_title"), ui.strings.t("theme_save_intro"), buttons, Action::OptionTheme(Act::ThemeCardClose));
    card.fields = vec![Field { label: String::new(), text: name, shown: true, width: 260.0 }];
    card.focus(0);
    card
}

impl App {
    /// The two colours shown kept under `name` (in place of a theme of that name), the card closed.
    fn keep_theme(&mut self, name: String) {
        let Some(colours) = self.custom_colours() else { return };
        self.ui.options.keep_saved_theme(name, colours);
        self.ui.overlay = None;
        self.write_saved_themes();
    }

    fn write_saved_themes(&mut self) {
        let themes = self.ui.options.saved_themes_json();
        self.request("preferences", obj([("values", obj([("theme_saved", themes)]))]), Pending::Ignore);
    }

    /// Ask before removing anything (gui_options' confirmations); removing folders defaults to « No ».
    fn confirm(&mut self, act: Act) {
        let ui = &self.ui;
        let size = |bytes: f64| Arg::S(crate::options::size_text(&ui.strings, &ui.language, bytes));
        let figure = |part: &str, name: &str| ui.options.space.get(part).map_or(0.0, |state| state.get(name).num());
        let (message, careful) = match act {
            Act::FreeDisk => (ui.strings.f("disk_space_confirm", &[("count", Arg::N(figure("disk", "removable"))),
                                                                   ("size", size(figure("disk", "removable_size")))]), true),
            Act::RemoveTools => (ui.strings.f("tools_space_confirm", &[("size", size(figure("tools", "size")))]), true),
            Act::ClearStore => (ui.strings.f("object_store_clear_confirm", &[("size", size(figure("store", "used")))]), false),
            Act::ClearBoxArt => (ui.strings.f("box_art_cache_clear_confirm", &[("size", size(figure("boxart", "used")))]), false),
            _ => (ui.strings.t("discoveries_cache_confirm"), false),
        };
        let choices = vec![
            Choice { label: ui.strings.t("dialog_no"), note: String::new(), primary: careful, action: Action::None },
            Choice { label: ui.strings.t("dialog_yes"), note: String::new(), primary: !careful, action: Action::OptionConfirmed(act) },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), message, choices, Action::None)));
    }

    pub(crate) fn option_confirmed(&mut self, act: Act) {
        if self.ui.busy() {
            return;
        }
        let part = match act {
            Act::FreeDisk => "disk",
            Act::RemoveTools => "tools",
            Act::ClearStore => "store",
            Act::ClearBoxArt => {
                // the window's own scaled covers go on its decoder's thread; the pictures on screen stay until they are made again
                if let Some(decoder) = &self.wall_decoder {
                    decoder.clear();
                }
                "boxart"
            }
            Act::ClearDiscoveries => {
                self.request("discoveries_clear", Json::Obj(Vec::new()), Pending::Discoveries);
                return;
            }
            _ => return,
        };
        // the line says what is happening until the converter's figures come
        let phase = if matches!(part, "store" | "boxart") { "clearing" } else { "working" };
        self.ui.options.space.insert(part.into(), obj([("part", part.into()), ("phase", phase.into())]));
        self.ui.options.cleaning = true;
        self.request("space_free", obj([("part", part.into())]), Pending::SpaceFree(part.into()));
    }

    /// The in-app file picker for a value of the page: a folder, or a file of `patterns`.
    fn path_picker(&mut self, key: String, folders: bool, patterns: Vec<String>, title: String) {
        let ui = &self.ui;
        let filter = if patterns.is_empty() { ui.strings.t("picker_all_files") } else { patterns.join(" ") };
        let words = PickerWords { title, choose: ui.strings.t("picker_choose"), cancel: ui.strings.t("picker_cancel"),
                                  all_files: ui.strings.t("picker_all_files"), rom_files: filter };
        let current = std::path::PathBuf::from(ui.options.text(&key));
        let start = if current.is_dir() {
            current
        } else if let Some(parent) = current.parent().filter(|parent| parent.is_dir() && !parent.as_os_str().is_empty()) {
            parent.to_path_buf()
        } else {
            std::path::PathBuf::from(&self.home_dir)
        };
        let start = start.to_string_lossy().into_owned();
        let mut picker = Picker::new(folders, words, start.clone(), patterns.clone());
        picker.only_roms = !patterns.is_empty();
        self.ui.picker_for = Some(key);
        self.show_picker(picker, start);
    }

    /// Files dropped while Options are open: the field under the pointer takes the first one. False when no field is there.
    pub(crate) fn option_drop(&mut self, paths: &[String]) -> bool {
        if !self.ui.options_open {
            return false;
        }
        let target = self.layout.options.as_ref().and_then(|placed| crate::options::hit(&self.ui, placed, self.mouse.0, self.mouse.1));
        let Some(Target::Opt(number, index)) = target else { return true };
        let Some(widget) = self.layout.options.as_ref().and_then(|placed| placed.widget(number, index)).cloned() else { return true };
        if let (Kind::Field { key, .. }, true, Some(path)) = (widget.kind, widget.enabled, paths.first()) {
            if key == "output" || self.ui.options.current().is_some_and(|machine| machine.options.iter().any(|option| option.name == key))
                || key.starts_with("rom_paths/") || key.starts_with("feedback_paths/") {
                self.ui.options.editing = None;
                self.option_path_picked(key, vec![path.clone()]);
            }
        }
        true
    }

    pub(crate) fn option_path_picked(&mut self, key: String, paths: Vec<String>) {
        let Some(path) = paths.into_iter().next() else { return };
        self.ui.options.set_text(&key, path.clone());
        if key == "output" {
            self.ui.options.custom_path = Some(path);
        }
        self.look_at_firmware();
    }

    pub(crate) fn option_key(&mut self, key: &Key, typed: Option<&str>) {
        if self.ui.options.editing.is_none() {
            let _ = self.slider_key(key) || self.part_key(key);
            return;
        }
        let Some(mut edit) = self.ui.options.editing.take() else { return };
        let control = self.mods.control_key() || self.mods.super_key();
        let secret = self.secret(&edit.key);
        let typed = typed.filter(|typed| !numeric(&edit.key) || typed.chars().all(|c| c.is_ascii_digit()));
        let mut text = self.ui.options.text(&edit.key).to_string();
        let result = edit.key(&mut text, key, typed, control, self.mods.shift_key(), secret);
        self.ui.options.set_text(&edit.key, text);
        if edit.key.starts_with("theme_") {
            self.custom_colour_changed();
        }
        match result {
            Edit::Done => {
                self.look_at_firmware();
                return;
            }
            Edit::Next(_) => {}         // Tab goes by option_tab, before the field
            Edit::Paste => self.request("clipboard_get", Json::Obj(Vec::new()), Pending::Paste),
            Edit::Copy(chosen) => self.request("clipboard_set", obj([("text", chosen.into())]), Pending::Ignore),
            Edit::Nothing | Edit::Changed | Edit::Moved => {}
        }
        self.ui.options.editing = Some(edit);
    }

    /// Whether the field `key` hides its text (a cover service's password or key).
    fn secret(&self, key: &str) -> bool {
        let Some(rest) = key.strip_prefix("cover/") else { return false };
        let (provider, field) = rest.split_once('/').unwrap_or((rest, ""));
        self.ui.options.providers.iter().find(|known| known.id == provider)
            .and_then(|known| known.fields.iter().find(|(name, _)| name == field)).is_some_and(|(_, secret)| *secret)
    }

    /// Up and Down go through the parts, the part reached shown at once; Escape takes the keyboard off the list.
    fn part_key(&mut self, key: &Key) -> bool {
        use winit::keyboard::NamedKey;
        let o = &mut self.ui.options;
        let at = Part::ALL.iter().position(|part| *part == o.part).unwrap_or(0);
        let next = match key {
            Key::Named(NamedKey::ArrowUp) => at.saturating_sub(1),
            Key::Named(NamedKey::ArrowDown) => (at + 1).min(Part::ALL.len() - 1),
            Key::Named(NamedKey::Escape) if o.list_focus => {
                o.list_focus = false;
                return true;
            }
            _ => return false,
        };
        o.show(Part::ALL[next]);
        o.list_focus = true;
        self.ui.band_focus = None;
        true
    }

    /// Tab (Shift+Tab back) goes round the parts' list, the fields and sliders of the panel, then the band's tiles (band_key,
    /// which goes on while this one says false). The panel scrolls to show the field reached.
    pub(crate) fn option_tab(&mut self, key: &Key) -> bool {
        if !matches!(key, Key::Named(winit::keyboard::NamedKey::Tab)) {
            return false;
        }
        let Some(placed) = &self.layout.options else { return false };
        let view = placed.columns[PANEL].view;
        // the stops of the page: the list (no key), then each field or slider (true)
        let mut stops: Vec<(Option<(String, bool)>, crate::gfx::Rect)> = vec![(None, crate::gfx::Rect::default())];
        stops.extend(placed.columns[PANEL].widgets.iter().filter(|widget| widget.enabled).filter_map(|widget| match &widget.kind {
            Kind::Field { key, .. } | Kind::Number { key, .. } => Some((Some((key.clone(), false)), widget.rect)),
            Kind::Slider { key, .. } => Some((Some((key.clone(), true)), widget.rect)),
            _ => None,
        }));
        let back = self.mods.shift_key();
        let o = &self.ui.options;
        let held = o.editing.as_ref().map(|edit| edit.key.clone()).or_else(|| o.sliding.clone());
        let at = match held {
            Some(held) => stops.iter().position(|(stop, _)| stop.as_ref().is_some_and(|(key, _)| *key == held)),
            None => o.list_focus.then_some(0),
        };
        let tile_after = |tile: Option<crate::view::Btn>, back: bool| crate::band::next_in(&self.ui, &self.layout, tile, back);
        let next = match (at, self.ui.band_focus) {
            (Some(at), _) if back => at.checked_sub(1),
            (Some(at), _) => Some(at + 1).filter(|next| *next < stops.len()),
            // from the band's tiles: past its last, the list; before its first, the page's last field
            (None, Some(tile)) if !back && tile_after(Some(tile), false) == tile_after(None, false) => Some(0),
            (None, Some(tile)) if back && tile_after(Some(tile), true) == tile_after(None, true) => Some(stops.len() - 1),
            (None, Some(_)) => return false,
            (None, None) if back => None,
            (None, None) => Some(0),
        };
        let o = &mut self.ui.options;
        (o.editing, o.sliding, o.list_focus) = (None, None, next == Some(0));
        let Some(next) = next else {
            self.ui.band_focus = None;
            self.look_at_firmware();
            return false;               // on to the tiles
        };
        self.ui.band_focus = None;
        if let (Some((key, slider)), rect) = stops.swap_remove(next) {
            let margin = self.s().px(8.0);
            let o = &mut self.ui.options;
            if rect.y - o.scroll < view.y {
                o.scroll = rect.y - view.y - margin;
            } else if rect.bottom() - o.scroll > view.bottom() {
                o.scroll = rect.bottom() - view.bottom() + margin;
            }
            if slider {
                o.sliding = Some(key);
            } else {
                let mut edit = Editing::new(key.clone(), o.text(&key));
                edit.anchor = 0;            // the whole text chosen, as a tab into a field does
                o.editing = Some(edit);
            }
        }
        self.look_at_firmware();
        true
    }

    /// The wheel scrolls the panel under the pointer; over the machines' list it steps to the machine before or after.
    pub(crate) fn option_wheel(&mut self, lines: i32) {
        let Some(placed) = self.layout.options.clone() else { return };
        let (x, y) = self.mouse;
        let over_machines = placed.columns.get(STAYS).is_some_and(|column| column.widgets.iter()
            .any(|widget| matches!(widget.kind, Kind::Choice { pick: Pick::Machine, .. }) && widget.rect.contains(x, y)));
        if over_machines {
            let o = &self.ui.options;
            let at = o.machines.iter().position(|machine| machine.id == o.machine).unwrap_or(0) as i32;
            let next = (at - lines.signum()).clamp(0, o.machines.len() as i32 - 1) as usize;
            self.ui.options.picking = Some(Pick::Machine);
            self.option_picked(next);
            return;
        }
        let column = &placed.columns[PANEL];
        if column.view.contains(x, y) {
            let step = lines * self.s().px(16.0);
            self.ui.options.scroll = (self.ui.options.scroll - step).clamp(0, most_scroll(column));
        }
    }

    /// The slider at widget `index` of column `number` set from the pointer's `x`, applied at once.
    pub(crate) fn option_slide(&mut self, number: usize, index: usize, x: i32) {
        let Some(widget) = self.layout.options.as_ref().and_then(|placed| placed.widget(number, index)).cloned() else { return };
        let Kind::Slider { key, least, most } = widget.kind else { return };
        let value = crate::form::slider_value(self.s(), widget.rect, x, least, most);
        self.slider_set(&key, value, least, most);
    }

    fn slider_set(&mut self, key: &str, value: i64, least: i64, most: i64) {
        self.ui.options.set_text(key, value.clamp(least, most).to_string());
        self.option_toggled(key);
    }

    /// The keyboard on the slider that has it: Left and Right a step, Page Up and Down four, Home and End its ends; Escape lets
    /// it go. True when the key was the slider's.
    fn slider_key(&mut self, key: &Key) -> bool {
        use winit::keyboard::NamedKey;
        let Some(sliding) = self.ui.options.sliding.clone() else { return false };
        let found = self.layout.options.as_ref().and_then(|placed| placed.columns.iter().flat_map(|column| &column.widgets)
            .find_map(|widget| match &widget.kind {
                Kind::Slider { key, least, most } if *key == sliding => Some((*least, *most)),
                _ => None,
            }));
        let Some((least, most)) = found else { return false };
        let value = self.ui.options.text(&sliding).trim().parse::<i64>().unwrap_or(least);
        let step = ((most - least) / 20).max(1);
        let target = match key {
            Key::Named(NamedKey::ArrowLeft | NamedKey::ArrowDown) => value - step,
            Key::Named(NamedKey::ArrowRight | NamedKey::ArrowUp) => value + step,
            Key::Named(NamedKey::PageDown) => value - 4 * step,
            Key::Named(NamedKey::PageUp) => value + 4 * step,
            Key::Named(NamedKey::Home) => least,
            Key::Named(NamedKey::End) => most,
            Key::Named(NamedKey::Escape) => {
                self.ui.options.sliding = None;
                return true;
            }
            _ => return false,
        };
        self.slider_set(&sliding, target, least, most);
        true
    }

    pub(crate) fn option_thumb(&mut self, grab: i32, y: i32) {
        let Some(column) = self.layout.options.as_ref().and_then(|placed| placed.columns.get(PANEL)) else { return };
        let (_, h) = thumb(column.bar, 0.0, column.view.h as f32, column.content as f32);
        let room = (column.bar.h - h).max(1) as f32;
        let share = ((y - grab - column.bar.y) as f32 / room).clamp(0.0, 1.0);
        self.ui.options.scroll = (share * most_scroll(column) as f32).round() as i32;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gfx::Canvas;
    use crate::icons::Icons;
    use crate::options::Kind;
    use crate::overlay::Outcome;
    use crate::paint::Paint;

    const SIZE: (i32, i32) = (1060, 530);

    /// What leaves the page from one of its parts (a folder chosen, a card, a question, signing in) comes back to that part, also
    /// when the values are read again meanwhile; the machine of the queue and a refused save open the part that holds them.
    #[test]
    fn every_way_to_a_place_of_the_options_lands_on_its_part() {
        let Some(mut app) = App::for_tests() else {
            assert!(!cfg!(windows), "an event loop builds on Windows");
            return;
        };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        app.text = Some(crate::text::Text::load(&assets, false).unwrap());
        let answer = Json::parse(r##"{"values":{"frames":"3600","passes":"3","jobs":"0","theme":"custom","theme_background":"#232323",
            "theme_accent":"#D4A737","object_store_gb":"5"},"account":{"available":true,"email":null},"max_jobs":4,
            "machines":[{"id":"nes","tab":"nes","scan":true,"options":[]},{"id":"ng","tab":"ng","scan":true,"options":[]}]}"##).unwrap();
        app.options_answer(Pending::Options, &answer, None);
        app.ui.options.space.insert("disk".into(), Json::parse(r#"{"phase":"measured","removable":1,"removable_size":5242880}"#).unwrap());
        for (part, act) in [(Part::Firmware, Act::FirmwareSearch), (Part::Appearance, Act::SaveTheme), (Part::DiskSpace, Act::FreeDisk),
                            (Part::Account, Act::AccountSign)] {
            app.ui.options.show(part);
            let text = app.text.as_mut().unwrap();
            app.layout = crate::view::layout(&app.ui, text, Scale(1.0), SIZE);
            let button = at(&app, |kind| matches!(kind, Kind::Button { act: found, .. } | Kind::Icon { act: found, .. } if *found == act));
            click(&mut app, button.unwrap_or_else(|| panic!("{act:?} is in {part:?}")));
            assert!(app.ui.options_open, "{act:?} leaves the page open");
            (app.ui.overlay, app.ui.picker_for) = (None, None);
            app.ui.extras.panels.clear();
            assert_eq!(app.ui.options.part, part, "{act:?}");
            app.options_answer(Pending::Options, &answer, None);
            assert_eq!(app.ui.options.part, part, "{act:?}, the values read again");
        }
        // a machine chosen in the queue since the last opening
        app.ui.system_mode = "ng".into();
        app.options_answer(Pending::Options, &answer, None);
        assert_eq!((app.ui.options.part, app.ui.options.machine.as_str()), (Part::Machines, "ng"));
        // a save refused: the bad value's part, its machine, from the top
        let refused = |app: &mut App, words: &str| {
            app.ui.options.scroll = 30;
            app.options_answer(Pending::SaveOptions, &Json::Null, Some(words.into()));
            app.ui.overlay = None;
            (app.ui.options.part, app.ui.options.machine.clone(), app.ui.options.scroll)
        };
        app.ui.options.show(Part::Account);
        app.ui.options.set_text("scan_passes/nes", "99".into());
        assert_eq!(refused(&mut app, "limits"), (Part::Machines, "nes".to_string(), 0));
        app.ui.options.set_text("scan_passes/nes", String::new());
        app.ui.options.set_text("frames", "0".into());
        assert_eq!(refused(&mut app, "limits"), (Part::Conversion, "nes".to_string(), 0));
        app.ui.options.set_text("frames", "3600".into());
        let keyring = app.ui.tr("cover_unlock_failed");
        assert_eq!(refused(&mut app, &keyring).0, Part::BoxArt);
        assert_eq!(refused(&mut app, "another error"), (Part::BoxArt, "nes".to_string(), 30), "words that name no place move nothing");
    }

    #[test]
    fn the_keys_go_round_the_list_the_fields_and_the_tiles() {
        use winit::keyboard::NamedKey;
        let Some(mut app) = App::for_tests() else {
            assert!(!cfg!(windows), "an event loop builds on Windows");
            return;
        };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        app.text = Some(crate::text::Text::load(&assets, false).unwrap());
        let answer = Json::parse(r#"{"values":{"frames":"3600","passes":"3","jobs":"0","corner_strength":"0"}}"#).unwrap();
        app.options_answer(Pending::Options, &answer, None);
        let again = |app: &mut App| {
            let text = app.text.as_mut().unwrap();
            app.layout = crate::view::layout(&app.ui, text, Scale(1.0), SIZE);
        };
        let (tab, down) = (Key::Named(NamedKey::Tab), Key::Named(NamedKey::ArrowDown));
        again(&mut app);
        assert!(app.option_tab(&tab) && app.ui.options.list_focus, "Tab: the list first");
        app.option_key(&down, None);
        app.option_key(&down, None);
        assert_eq!(app.ui.options.part, Part::Conversion);
        again(&mut app);
        assert!(app.option_tab(&tab));
        assert_eq!(app.ui.options.editing.as_ref().map(|edit| edit.key.as_str()), Some("frames"), "then the panel's field");
        assert!(!app.ui.options.list_focus);
        assert!(!app.option_tab(&tab), "past the last field: the band's tiles take it");
        assert!(app.ui.options.editing.is_none());
        app.ui.band_focus = Some(crate::view::Btn::Queue);
        assert!(!app.option_tab(&tab), "from tile to tile");
        app.ui.band_focus = Some(crate::view::Btn::Visible);
        assert!(app.option_tab(&tab) && app.ui.options.list_focus && app.ui.band_focus.is_none(), "after the last tile: the list");
        // a slider is a stop too, and Up and Down are its own
        app.option_key(&down, None);
        assert_eq!(app.ui.options.part, Part::Appearance);
        again(&mut app);
        assert!(app.option_tab(&tab));
        assert_eq!(app.ui.options.sliding.as_deref(), Some(crate::options::CORNERS));
        app.option_key(&down, None);
        assert_eq!(app.ui.options.part, Part::Appearance, "the slider's key, not the list's");
        // a press on a part shows it
        let index = app.layout.options.as_ref().unwrap().columns[STAYS].widgets.iter()
            .position(|widget| matches!(widget.kind, Kind::Part { part: Part::Account, .. })).unwrap();
        click(&mut app, Target::Opt(STAYS, index));
        assert_eq!((app.ui.options.part, app.ui.options.sliding.is_none()), (Part::Account, true));
    }

    /// The page as the window places it, on Appearance.
    fn place(app: &mut App) {
        app.ui.options.show(Part::Appearance);
        let text = app.text.as_mut().unwrap();
        app.layout = crate::view::layout(&app.ui, text, Scale(1.0), SIZE);
        crate::options::clamp_scrolls(&mut app.ui.options, &app.layout);
        let text = app.text.as_mut().unwrap();
        app.layout = crate::view::layout(&app.ui, text, Scale(1.0), SIZE);
    }

    fn widgets(app: &App) -> Vec<Kind> {
        app.layout.options.as_ref().unwrap().columns[PANEL].widgets.iter().map(|widget| widget.kind.clone()).collect()
    }

    fn at(app: &App, found: impl Fn(&Kind) -> bool) -> Option<Target> {
        widgets(app).iter().position(found).map(|index| Target::Opt(PANEL, index))
    }

    /// The theme list as it stands: the value chosen, and the square buttons beside it.
    fn theme_line(app: &App) -> (String, Vec<crate::icons::Icon>) {
        let kinds = widgets(app);
        let value = kinds.iter().find_map(|kind| match kind {
            Kind::Choice { pick: Pick::Value(key, values), chosen, .. } if key == "theme" => Some(values[*chosen].clone()),
            _ => None,
        }).unwrap();
        (value, kinds.iter().filter_map(|kind| match kind { Kind::Icon { icon, .. } => Some(*icon), _ => None }).collect())
    }

    fn click(app: &mut App, target: Target) {
        app.option_press(target);
        app.option_release(target);
    }

    fn pick_in_list(app: &mut App, value: &str) {
        pick_from(app, "theme", value);
    }

    /// The list of `option` painted once (where its rows are), then a press on the row of `value`, as the window's pointer does.
    fn pick_from(app: &mut App, option: &str, value: &str) {
        let target = at(app, |kind| matches!(kind, Kind::Choice { pick: Pick::Value(key, _), .. } if key == option)).unwrap();
        app.option_press(target);
        let Some(Overlay::Dropdown(list)) = &mut app.ui.overlay else { panic!("the list opens") };
        let (mut text, mut icons) = (app.text.take().unwrap(), Icons::default());
        let mut pixels = vec![0u32; (SIZE.0 * SIZE.1) as usize];
        let mut canvas = Canvas::new(&mut pixels, SIZE.0, SIZE.1);
        list.paint(&mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal: app.ui.pal, s: Scale(1.0) }, SIZE);
        app.text = Some(text);
        let values = match app.ui.options.picking.clone() {
            Some(Pick::Value(_, values)) => values,
            other => panic!("the list of {option} is being picked: {other:?}"),
        };
        let wanted = values.iter().position(|entry| entry == value).unwrap();
        let x = list.anchor.x + 20;
        // a row out of view (a small window shows 12 of the rows) is reached with the wheel, as a player does
        let row = |list: &mut Dropdown| (0..SIZE.1).find(|&y| matches!(list.click(x, y), Outcome::Act(Action::OptionPicked(index)) if index == wanted));
        let mut y = row(list);
        for _ in 0..values.len() {
            if y.is_some() {
                break;
            }
            list.wheel(-1);
            y = row(list);
        }
        let y = y.unwrap_or_else(|| panic!("no row of the list picks {value}"));
        match list.click(x, y) {
            Outcome::Act(Action::OptionPicked(index)) => {
                app.ui.overlay = None;
                app.option_picked(index);
            }
            _ => unreachable!(),
        }
    }

    /// The floppy disk, a name, Enter.
    fn save_as(app: &mut App, name: &str) {
        place(app);
        let floppy = at(app, |kind| matches!(kind, Kind::Icon { icon: crate::icons::Icon::Floppy, .. })).unwrap();
        click(app, floppy);
        let Some(Overlay::Prompt(card)) = &mut app.ui.overlay else { panic!("the name's card") };
        card.fields[0].text = name.into();
        let Outcome::Stay(action) = card.key(&Key::Named(winit::keyboard::NamedKey::Enter), None, false, false) else { panic!("Enter is OK") };
        let Action::OptionTheme(act) = action else { panic!("{action:?}") };
        app.theme_act(act);
        assert!(app.ui.overlay.is_none(), "the card closes");
        place(app);
    }

    #[test]
    fn the_style_applies_at_once_and_the_corners_of_the_other_one_are_saved() {
        let Some(mut app) = App::for_tests() else { return };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        app.text = Some(crate::text::Text::load(&assets, false).unwrap());
        // an answer without the style (an older one of a test) changes nothing; one with it does
        app.show_style(WindowStyle::Modern);
        app.options_answer(Pending::Options, &Json::parse(r#"{"values":{"theme":"ocean"}}"#).unwrap(), None);
        assert!(app.ui.modern());
        app.options_answer(Pending::Options, &Json::parse(r#"{"values":{"theme":"ocean","window_style":"classic","corner_strength":"70"}}"#).unwrap(), None);
        assert_eq!((app.ui.modern(), app.ui.drawn_corners()), (false, 70));
        for (value, corners) in [("modern", crate::gfx::CORNERS_USUAL), ("classic", 70), ("modern", crate::gfx::CORNERS_USUAL)] {
            place(&mut app);
            pick_from(&mut app, crate::options::STYLE, value);
            assert_eq!((app.ui.style.name(), app.ui.drawn_corners(), app.ui.corners), (value, corners, 70));
        }
        app.sent.clear();
        app.option_act(Act::Close);
        let values = app.sent[0].1.get("values").clone();
        assert_eq!((values.get("window_style").str(), values.get("corner_strength").str()), ("modern", "70"));
    }

    #[test]
    fn the_portrait_is_made_again_in_other_colours() {
        let Some(mut app) = App::for_tests() else { return };
        let drawn = |app: &mut App| app.ui.player.drawn = Some((42, crate::gfx::Image { width: 1, height: 1, pixels: vec![0] }));
        app.options_answer(Pending::Options, &Json::parse(r##"{"values":{"theme":"custom","theme_background":"#101820","theme_accent":"#F2AA4C"}}"##).unwrap(), None);
        let changes: [fn(&mut App); 4] = [|app| app.show_theme("ocean"), App::custom_colour_changed, |app| app.start_theme(&Json::parse(r#"{"theme":"lava"}"#).unwrap(), true), |app| {
            app.setup_open(None, false);
            app.setup_act(crate::first_start::SAct::Theme(0));
        }];
        for change in changes {
            drawn(&mut app);
            change(&mut app);
            assert!(app.ui.player.drawn.is_none(), "{}", app.ui.theme);
        }
    }

    #[test]
    fn a_saved_theme_is_kept_picked_from_the_list_and_deleted_through_the_page() {
        // Arthur, 16 December 2026: saving worked, but the saved theme could not be chosen in the list (nor deleted)
        // one shared event loop per test process (App::for_tests); it always builds on Windows, elsewhere a machine without a
        // display (CI) has none, and the test says it skips
        let Some(mut app) = App::for_tests() else {
            assert!(!cfg!(windows), "an event loop builds on Windows");
            eprintln!("SKIPPED: no event loop here, the Options page was not driven");
            return;
        };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        app.text = Some(crate::text::Text::load(&assets, false).unwrap());
        let answer = Json::parse(r##"{"values":{"theme":"custom","theme_background":"#232323","theme_accent":"#D4A737","theme_random":false,
            "rounded_corners":false},"themes_saved":[]}"##).unwrap();
        app.options_answer(Pending::Options, &answer, None);
        // colours typed, then the floppy disk, a name, Enter
        app.ui.options.set_text("theme_background", "#101820".into());
        app.ui.options.set_text("theme_accent", "#F2AA4C".into());
        app.custom_colour_changed();
        place(&mut app);
        assert_eq!(theme_line(&app), ("custom".to_string(), vec![crate::icons::Icon::Floppy]));
        save_as(&mut app, "Night");
        assert_eq!(theme_line(&app), ("saved/Night".to_string(), vec![crate::icons::Icon::Floppy, crate::icons::Icon::Cross]));
        // a second theme of the same colours: each is chosen by its own row, and Custom stays Custom (the shown theme went by its
        // colours before: the second could not be chosen, and the cross took the first)
        save_as(&mut app, "Twin");
        assert_eq!(theme_line(&app).0, "saved/Twin");
        pick_in_list(&mut app, "saved/Night");
        place(&mut app);
        assert_eq!(theme_line(&app).0, "saved/Night");
        pick_in_list(&mut app, "custom");
        place(&mut app);
        assert_eq!(theme_line(&app), ("custom".to_string(), vec![crate::icons::Icon::Floppy]));
        pick_in_list(&mut app, "saved/Twin");
        place(&mut app);
        let cross = at(&app, |kind| matches!(kind, Kind::Icon { icon: crate::icons::Icon::Cross, .. })).unwrap();
        click(&mut app, cross);
        assert!(app.ui.overlay.is_none(), "no question: the cross deletes at once (Arthur, 16 December 2026)");
        assert_eq!(app.ui.options.saved_themes.iter().map(|(name, _)| name.as_str()).collect::<Vec<_>>(), ["Night"], "the one shown");
        pick_in_list(&mut app, "saved/Night");
        place(&mut app);
        // other colours: Custom; then the saved theme chosen in the list, by its row
        app.ui.options.set_text("theme_background", "#000000".into());
        app.ui.options.set_text("theme_accent", "#FFD700".into());
        place(&mut app);
        assert_eq!(theme_line(&app).0, "custom");
        pick_in_list(&mut app, "saved/Night");
        place(&mut app);
        assert_eq!(theme_line(&app), ("saved/Night".to_string(), vec![crate::icons::Icon::Floppy, crate::icons::Icon::Cross]));
        assert_eq!((app.ui.options.text("theme_background"), app.ui.options.text("theme_accent")), ("#101820", "#F2AA4C"));
        assert_eq!(app.ui.pal.background, 0x101820, "the window shows it at once");
        // a preset, then the saved theme again
        pick_in_list(&mut app, "ocean");
        place(&mut app);
        assert_eq!(theme_line(&app), ("ocean".to_string(), vec![]));
        pick_in_list(&mut app, "saved/Night");
        place(&mut app);
        assert_eq!(theme_line(&app).0, "saved/Night");
        // the cross: gone at once, and the window back to Retro-Recomp's colours
        let cross = at(&app, |kind| matches!(kind, Kind::Icon { icon: crate::icons::Icon::Cross, .. })).unwrap();
        click(&mut app, cross);
        assert!(app.ui.overlay.is_none(), "no question");
        place(&mut app);
        assert!(app.ui.options.saved_themes.is_empty());
        assert_eq!(theme_line(&app), ("custom".to_string(), vec![crate::icons::Icon::Floppy]));
        assert_eq!(app.ui.pal.background, 0x232323);
    }
}
