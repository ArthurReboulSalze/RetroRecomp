//! Options, in place of the queue and its panel (gui_options.py): three columns side by side, each scrolling on its own.
//! 1: where games go, what starts with the window, how conversions run and how the window looks. 2: box art, BIOS and
//! firmware, the account, disk space. 3: the machines: a list at the top, the page of the one chosen under it.
//! `Options` holds what the page shows (its values, the machines' pages, the statuses of its tasks); `build` turns it into
//! a list of placed widgets for each column; `paint` and `hit` use that list. The values are saved by the converter
//! (ui_bridge_options.py) when the page closes.

use crate::app::Ui;
use crate::form::Editing;
use crate::gfx::Rect;
use crate::i18n::{Arg, Strings};
use crate::json::Json;
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};
use crate::view::Target;
use std::collections::{HashMap, HashSet};

#[derive(Clone, Debug, PartialEq)]
pub enum Val {
    Bool(bool),
    Text(String),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum OptKind {
    Flag,
    Path,
    Choice,
    Action,
}

/// One option a machine declares (OptionKey).
#[derive(Clone, Debug)]
pub struct Opt {
    pub kind: OptKind,
    pub name: String,
    pub label: String,
    pub label_key: bool,
    pub hint: String,
    pub folder: bool,
    pub check: bool,
    pub title_is_label: bool,
    pub patterns: Vec<String>,
    /// A choice's values and, for each, the key of its words when it has some, else its own words (a core's name) when it has some.
    pub choices: Vec<(String, Option<String>, Option<String>)>,
    /// Shown first on its machine's page, in a section of its own (the machine's core).
    pub top: bool,
}

#[derive(Clone, Debug)]
pub struct Machine {
    pub id: String,
    /// Its family (console_menu.FAMILIES), whose order the list follows, its maker (the sub-heading inside it) and the name the
    /// list shows (console_menu.menu_label, the same in every list of the window).
    pub family: String,
    pub maker: String,
    pub label: String,
    /// A word on it in the list, as a tooltip (console_menu.MACHINE_TIPS); empty for none.
    pub tip: String,
    pub tab: String,
    pub note: String,
    pub scan: bool,
    pub options: Vec<Opt>,
}

impl Machine {
    /// The name the machines' list shows: the brand-free label every list of the window shows, else its page's title.
    pub fn title(&self, strings: &Strings) -> String {
        if self.label.is_empty() { strings.t(&self.tab) } else { self.label.clone() }
    }
}

#[derive(Clone, Debug)]
pub struct Provider {
    pub id: String,
    pub name: String,
    /// Each field and whether it is a secret (shown as dots).
    pub fields: Vec<(String, bool)>,
}

/// What a list of the page changes.
#[derive(Clone, Debug, PartialEq)]
pub enum Pick {
    /// A value: its key, and the value of each entry.
    Value(String, Vec<String>),
    Machine,
    Provider,
    /// The interface's language, changed at once as from the main window.
    Language,
}

/// What a button of the page does.
#[derive(Clone, Debug, PartialEq)]
pub enum Act {
    Close,
    BrowseOutput,
    /// The « ROM folders » sheet (roms.rs), also under the machine list.
    RomFolders,
    Browse { key: String, folder: bool },
    CheckFirmware(String),
    Default(String),
    FeedbackImport(String),
    Action(String, String),
    FreeDisk,
    RemoveTools,
    ClearStore,
    ClearBoxArt,
    ClearDiscoveries,
    /// « Write gamelist.xml now »: the file of every machine folder with games (gamelist_xml.py).
    WriteGamelist,
    CoverLink(String),
    FirmwareSearch,
    AccountSign,
    AccountSite,
    AccountShop,
    AccountItems,
    /// The system's colour dialog for a custom theme's colour (`theme_background`, `theme_accent`).
    PickColour(String),
    /// The floppy disk beside the theme: the card that names the custom theme's colours, its OK, its Cancel.
    SaveTheme,
    SaveThemeGo,
    ThemeCardClose,
    /// A theme saved under that name already: replace it (after the question).
    ReplaceTheme(String),
    /// The cross beside a theme the player saved: removed at once, no question (Arthur, 16 December 2026).
    DeleteTheme(String),
}

/// The Options value of the corners' strength (0 square to 100 pills; gfx::corner_radius).
pub const CORNERS: &str = "corner_strength";

#[derive(Clone, Debug)]
pub enum Kind {
    Text { lines: Vec<String>, muted: bool },
    Section(String),
    Check { key: String, label: Vec<String> },
    Note,
    Field { key: String, secret: bool },
    Number { key: String, least: i64, most: i64, empty: i64 },
    /// A slider between two values (form.rs slider), its value the text of `key`.
    Slider { key: String, least: i64, most: i64 },
    Choice { pick: Pick, entries: Vec<String>, chosen: usize },
    Button { act: Act, label: String },
    Spinner,
    /// The colour of the hex field `key` (the custom theme's rows).
    Swatch { key: String },
    /// A small square button with a picture (the theme's floppy disk and cross).
    Icon { act: Act, icon: crate::icons::Icon },
}

#[derive(Clone, Debug)]
pub struct Widget {
    pub rect: Rect,
    pub kind: Kind,
    pub enabled: bool,
    pub tip: Option<String>,
}

#[derive(Clone, Debug, Default)]
pub struct Column {
    pub view: Rect,
    pub content: i32,
    pub widgets: Vec<Widget>,
    pub bar: Rect,
    pub scrolls: bool,
}

/// The page placed: three scrolling columns, then the widgets that stay (the machines' list, Close) as column 3.
#[derive(Clone, Debug, Default)]
pub struct Placed {
    pub columns: Vec<Column>,
}

impl Placed {
    pub fn widget(&self, column: usize, index: usize) -> Option<&Widget> {
        self.columns.get(column)?.widgets.get(index)
    }
}

/// The page's state between two openings is the converter's (the values are read again each time); what is kept here lasts
/// while the page is open, except the last machine shown and the disk-space figures of this session.
#[derive(Default)]
pub struct Options {
    pub values: HashMap<String, Val>,
    /// The converter said there is no colour dialog here: the custom theme's rows keep their hex fields only.
    pub no_colour_dialog: bool,
    /// The player's named themes (`themes_saved`, gui_common.saved_themes): a name and its two colours, in their order.
    pub saved_themes: Vec<(String, (crate::theme::Rgb, crate::theme::Rgb))>,
    pub machines: Vec<Machine>,
    pub machine: String,
    pub levels: Vec<String>,
    pub pad_lights: Vec<String>,
    pub menus: Vec<String>,
    pub max_jobs: usize,
    pub automatic_jobs: usize,
    pub providers: Vec<Provider>,
    pub provider: usize,
    pub credential_error: bool,
    pub tools_space: bool,
    pub account: (bool, Option<String>),
    /// The RR coins of the signed-in account, once the site said (the corner's reading).
    pub coins: Option<i64>,
    pub default_output: String,
    pub custom_path: Option<String>,
    /// Status lines: a firmware's by its option name, a machine's feedback import by `feedback/<id>`, the discoveries cache's
    /// by `discoveries`.
    pub statuses: HashMap<String, String>,
    /// The value each firmware field was last looked at with (`due_checks`).
    pub looked: HashMap<String, String>,
    /// The disk-space parts' last figures (the `space` events): `disk`, `tools`, `store`.
    pub space: HashMap<String, Json>,
    /// The time one game takes at a level, by `console/level`.
    pub estimates: HashMap<String, String>,
    /// A machine's long task: its phase and the sentence it says now.
    pub actions: HashMap<String, (String, String)>,
    pub importing: HashSet<String>,
    pub cleaning: bool,
    pub scroll: [i32; 3],
    pub editing: Option<Editing>,
    pub picking: Option<Pick>,
    /// The slider that has the keyboard (its key): arrows, Home, End, Page Up and Down move it.
    pub sliding: Option<String>,
}

const GAP: f32 = 8.0;
const COLUMN_GAP: f32 = 8.0;
const PAD: f32 = 10.0;
const NOTE: f32 = 16.0;
const CHECK: f32 = 15.0;

/// The value a theme the player saved has in the theme list: this, then its name.
pub const SAVED_THEME: &str = "saved/";
/// The most characters of a saved theme's name, and the most themes kept (gui_common.SAVED_THEME_NAME_MOST, SAVED_THEMES_MOST).
pub const SAVED_THEME_NAME_MOST: usize = 24;
pub const SAVED_THEMES_MOST: usize = 40;

impl Options {
    /// The saved theme the custom one shows: the one chosen or saved last (`theme_saved_name`), while the fields hold its two
    /// colours. By its name, not by its colours: two saved themes may share them, and Custom stays Custom (Arthur, 16 December
    /// 2026: a saved theme could not be chosen in the list when another had its colours).
    pub fn saved_theme_shown(&self) -> Option<usize> {
        if self.text("theme") != crate::theme::CUSTOM {
            return None;
        }
        let pair = crate::theme::parse_colour(self.text("theme_background")).zip(crate::theme::parse_colour(self.text("theme_accent")))?;
        let name = self.text("theme_saved_name");
        self.saved_themes.iter().position(|(saved, colours)| !name.is_empty() && saved == name && *colours == pair)
    }

    /// The theme list's heading over the player's own themes (`Dropdown::groups`).
    pub fn theme_groups(&self, strings: &Strings) -> Vec<(usize, String)> {
        if self.saved_themes.is_empty() {
            return Vec::new();
        }
        vec![(crate::theme::names().count() + 1, strings.t("theme_saved_group"))]
    }

    /// The saved themes as the preferences keep them (`theme_saved`, versioned: gui_common.saved_themes reads it).
    pub fn saved_themes_json(&self) -> Json {
        let themes = self.saved_themes.iter().map(|(name, (background, accent))| crate::json::obj([
            ("name", Json::Str(name.clone())),
            ("colours", Json::Arr(vec![Json::Str(crate::theme::hex(*background)), Json::Str(crate::theme::hex(*accent))])),
        ])).collect();
        crate::json::obj([("version", Json::Num(1.0)), ("themes", Json::Arr(themes))])
    }

    /// A name typed for a theme as it is kept: spaces folded, at most SAVED_THEME_NAME_MOST characters; None when empty.
    pub fn theme_name(typed: &str) -> Option<String> {
        let name: String = typed.split_whitespace().collect::<Vec<_>>().join(" ").chars().take(SAVED_THEME_NAME_MOST).collect();
        let name = name.trim().to_string();
        (!name.is_empty()).then_some(name)
    }

    /// The saved theme of that name, case aside (to_lowercase, as gui_common.saved_themes compares them with str.lower: « Straße »
    /// and « STRASSE » are two themes on both sides).
    pub fn saved_theme_named(&self, name: &str) -> Option<usize> {
        self.saved_themes.iter().position(|(saved, _)| saved.to_lowercase() == name.to_lowercase())
    }

    /// Two colours kept under `name`: in place of the theme of that name, else after the others.
    pub fn keep_saved_theme(&mut self, name: String, colours: (crate::theme::Rgb, crate::theme::Rgb)) {
        self.set_text("theme_saved_name", name.clone());           // the theme just saved is the one shown
        match self.saved_theme_named(&name) {
            Some(index) => self.saved_themes[index] = (name, colours),
            None => self.saved_themes.push((name, colours)),
        }
    }

    /// The theme list's entry `value` when it is a theme the player saved: the custom theme with its two colours, the random
    /// theme off. False for any other entry.
    pub fn pick_saved_theme(&mut self, value: &str) -> bool {
        let Some(name) = value.strip_prefix(SAVED_THEME) else { return false };
        let Some(&(_, (background, accent))) = self.saved_themes.iter().find(|(saved, _)| saved == name) else { return false };
        self.set_colours(background, accent);
        self.set_text("theme_saved_name", name.to_string());
        self.set_text("theme", crate::theme::CUSTOM.into());
        self.set_flag("theme_random", false);
        true
    }

    /// A saved theme removed. True when it was the one shown: the custom theme then shows Retro-Recomp's own colours.
    pub fn delete_saved_theme(&mut self, name: &str) -> bool {
        let shown = self.saved_theme_shown().is_some_and(|index| self.saved_themes[index].0.to_lowercase() == name.to_lowercase());
        if let Some(index) = self.saved_theme_named(name) {
            self.saved_themes.remove(index);
        }
        if self.text("theme_saved_name").to_lowercase() == name.to_lowercase() {
            self.set_text("theme_saved_name", String::new());
        }
        if shown {
            self.set_colours(crate::theme::CUSTOM_START.0, crate::theme::CUSTOM_START.1);
        }
        shown
    }

    fn set_colours(&mut self, background: crate::theme::Rgb, accent: crate::theme::Rgb) {
        self.set_text("theme_background", crate::theme::hex(background));
        self.set_text("theme_accent", crate::theme::hex(accent));
    }

    /// The answer of `options`: the values and what the page is built from.
    pub fn load(&mut self, answer: &Json, strings: &Strings, system_mode: &str) {
        self.values = answer.get("values").obj().iter().map(|(key, value)| {
            (key.clone(), match value {
                Json::Bool(flag) => Val::Bool(*flag),
                other => Val::Text(other.display()),
            })
        }).collect();
        self.looked.clear();            // the files may have changed since the page was last open
        self.default_output = answer.get("default_output").str().to_string();
        let texts = |value: &Json| value.arr().iter().map(|entry| entry.str().to_string()).collect::<Vec<_>>();
        self.levels = texts(answer.get("scan_levels"));
        self.pad_lights = texts(answer.get("pad_lights"));
        self.menus = texts(answer.get("front_end_menus"));
        self.max_jobs = answer.get("max_jobs").num().max(1.0) as usize;
        self.automatic_jobs = answer.get("automatic_jobs").num() as usize;
        let covers = answer.get("covers");
        self.providers = covers.get("providers").arr().iter().map(|provider| Provider {
            id: provider.get("id").str().to_string(), name: provider.get("name").str().to_string(),
            fields: provider.get("fields").arr().iter().map(|field| (field.get("name").str().to_string(), field.get("secret").bool())).collect(),
        }).collect();
        self.provider = self.provider.min(self.providers.len().saturating_sub(1));
        self.credential_error = covers.get("credential_error").bool();
        self.saved_themes = answer.get("themes_saved").arr().iter()
            .filter_map(|theme| Some((theme.get("name").str().to_string(), crate::theme::custom_pair(theme.get("colours"))?))).collect();
        self.tools_space = answer.get("tools_space").bool();
        let account = answer.get("account");
        self.account = (account.get("available").bool(), account.get("email").opt_str().map(str::to_string));
        self.machines = answer.get("machines").arr().iter().map(|machine| Machine {
            id: machine.get("id").str().to_string(), family: machine.get("family").str().to_string(), tab: machine.get("tab").str().to_string(),
            maker: machine.get("maker").str().to_string(), label: machine.get("label").str().to_string(), tip: machine.get("tip").str().to_string(),
            note: machine.get("note").str().to_string(), scan: machine.get("scan").bool(),
            options: machine.get("options").arr().iter().map(|entry| {
                let kind = match entry.get("kind").str() {
                    "path" => OptKind::Path,
                    "choice" => OptKind::Choice,
                    "action" => OptKind::Action,
                    _ => OptKind::Flag,
                };
                if let Some(status) = entry.get("status").opt_str() {
                    self.statuses.insert(entry.get("name").str().to_string(), status.to_string());
                }
                Opt {
                    kind, name: entry.get("name").str().to_string(), label: entry.get("label").str().to_string(),
                    label_key: entry.get("label_key").bool(), hint: entry.get("hint").str().to_string(),
                    folder: entry.get("folder").bool(), check: entry.get("check").bool(),
                    title_is_label: entry.get("title").str() == "label", patterns: texts(entry.get("patterns")), top: entry.get("top").bool(),
                    choices: entry.get("choices").arr().iter()
                        .map(|choice| (choice.get("value").str().to_string(), choice.get("key").opt_str().map(str::to_string),
                                       choice.get("text").opt_str().map(str::to_string))).collect(),
                }
            }).collect(),
        }).collect();
        self.sort(strings);
        // the machine chosen in the queue's console list, else the last page shown, else the first
        if self.machines.iter().any(|machine| machine.id == system_mode) {
            self.machine = system_mode.to_string();
        } else if !self.machines.iter().any(|machine| machine.id == self.machine) {
            self.machine = self.machines.first().map(|machine| machine.id.clone()).unwrap_or_default();
        }
        if self.flag("custom_output") {
            self.custom_path = Some(self.text("output").to_string());
        }
        self.scroll = [0; 3];
        self.editing = None;
        self.picking = None;
    }

    /// The machines by family, then in the alphabetical order of their translated title (U9; Arthur, 15 December 2026).
    pub fn sort(&mut self, strings: &Strings) {
        const FAMILIES: [&str; 5] = ["home", "handheld", "arcade", "computer", "adventure"];
        let rank = |family: &str| FAMILIES.iter().position(|known| *known == family).unwrap_or(0);
        // the converter's order, every list's (console_menu.alphabetical: family, maker, name, numbers by value); an answer that
        // gives no family (an older converter) by its title
        if self.machines.iter().any(|machine| machine.family.is_empty()) {
            self.machines.sort_by_cached_key(|machine| (rank(&machine.family), machine.title(strings).to_lowercase()));
        }
    }

    /// The headings of the machines' list: where each family starts, in the words of the interface.
    /// The makers' sub-headings of the machines' list (`Dropdown::makers`), as model::maker_groups.
    pub fn machine_makers(&self) -> Vec<(usize, String)> {
        let mut makers = Vec::new();
        for (at, machine) in self.machines.iter().enumerate() {
            let changed = at == 0 || (&self.machines[at - 1].family, &self.machines[at - 1].maker) != (&machine.family, &machine.maker);
            if !machine.maker.is_empty() && changed {
                makers.push((at, machine.maker.clone()));
            }
        }
        makers
    }

    /// The tooltips of the machines' list (`Dropdown::tips`).
    pub fn machine_tips(&self) -> Vec<(usize, String)> {
        self.machines.iter().enumerate().filter(|(_, machine)| !machine.tip.is_empty()).map(|(at, machine)| (at, machine.tip.clone())).collect()
    }

    pub fn machine_groups(&self, strings: &Strings) -> Vec<(usize, String)> {
        let mut groups = Vec::new();
        for (at, machine) in self.machines.iter().enumerate() {
            if !machine.family.is_empty() && (at == 0 || self.machines[at - 1].family != machine.family) {
                groups.push((at, strings.t(&format!("family_{}", machine.family))));
            }
        }
        groups
    }

    pub fn text(&self, key: &str) -> &str {
        match self.values.get(key) {
            Some(Val::Text(text)) => text,
            _ => "",
        }
    }

    pub fn flag(&self, key: &str) -> bool {
        matches!(self.values.get(key), Some(Val::Bool(true)))
    }

    pub fn set_flag(&mut self, key: &str, on: bool) {
        self.values.insert(key.to_string(), Val::Bool(on));
    }

    pub fn set_text(&mut self, key: &str, text: String) {
        self.values.insert(key.to_string(), Val::Text(text));
    }

    /// Every machine's path options as typed now (the firmware search reads what the player already set).
    pub fn path_values(&self) -> Vec<(String, String)> {
        let mut values: Vec<(String, String)> = self.machines.iter().flat_map(|machine| machine.options.iter())
            .filter(|option| option.kind == OptKind::Path).map(|option| (option.name.clone(), self.text(&option.name).to_string())).collect();
        values.sort();
        values.dedup();
        values
    }

    /// The firmware fields of the page whose value was not looked at yet, with that value; the field being typed in waits.
    pub fn due_checks(&mut self) -> Vec<(String, String)> {
        let Some(machine) = self.current() else { return Vec::new() };
        let typed = self.editing.as_ref().map(|edit| edit.key.as_str());
        let due: Vec<(String, String)> = machine.options.iter()
            .filter(|option| option.kind == OptKind::Path && typed != Some(option.name.as_str()))
            .map(|option| (option.name.clone(), self.text(&option.name).to_string()))
            .filter(|(name, value)| self.looked.get(name) != Some(value)).collect();
        self.looked.extend(due.iter().cloned());
        due
    }

    pub fn current(&self) -> Option<&Machine> {
        self.machines.iter().find(|machine| machine.id == self.machine)
    }

    /// The values as the converter saves them.
    pub fn to_json(&self) -> Json {
        let mut fields: Vec<(String, Json)> = self.values.iter().map(|(key, value)| {
            (key.clone(), match value {
                Val::Bool(flag) => Json::Bool(*flag),
                Val::Text(text) => Json::Str(text.clone()),
            })
        }).collect();
        fields.sort_by(|a, b| a.0.cmp(&b.0));
        Json::Obj(fields)
    }

    /// The feedback folders of the page, by machine (an import reads them before they are saved).
    pub fn feedback_paths(&self) -> Json {
        Json::Obj(self.values.iter().filter_map(|(key, value)| {
            let system = key.strip_prefix("feedback_paths/")?;
            let Val::Text(text) = value else { return None };
            Some((system.to_string(), Json::Str(text.clone())))
        }).collect())
    }
}

/// About how many covers `mb` of box-art cache holds: the folder that fills first decides (box_art_cache.py: the thumbnails
/// take `share` of the size, the window's scaled covers the rest); rounded, as the line says « about ».
pub fn covers_held(mb: f64, thumbnail: f64, cover: f64, share: f64) -> u64 {
    let bytes = mb * 1_048_576.0;
    let share = if share > 0.0 && share < 1.0 { share } else { crate::cover_cache::THUMBNAILS_SHARE };
    let count = (bytes * share / thumbnail.max(1.0)).min(bytes * (1.0 - share) / cover.max(1.0));
    let step = if count >= 1000.0 { 100.0 } else { 10.0 };
    ((count / step).round() * step) as u64
}

/// A size in megabytes under a gigabyte, else in gigabytes, as the language writes it (gui_options.size_text).
pub fn size_text(strings: &Strings, language: &str, bytes: f64) -> String {
    let megabytes = bytes / 1_048_576.0;
    if megabytes < 1024.0 {
        let value = if bytes > 0.0 { megabytes.round().max(1.0) } else { 0.0 };
        return strings.f("size_megabytes", &[("value", Arg::S(format!("{value}")))]);
    }
    let mut value = format!("{:.1}", megabytes / 1024.0);
    if matches!(language, "fr" | "it" | "es" | "de" | "ru") {
        value = value.replace('.', ",");
    }
    strings.f("size_gigabytes", &[("value", Arg::S(value))])
}

/// The words of the disk-space lines and buttons (gui_options.render_disk_space, render_tool_space, render_object_store):
/// (status, button label, button ready).
pub fn space_words(ui: &Ui, part: &str) -> (String, String, bool) {
    let o = &ui.options;
    let size = |bytes: f64| size_text(&ui.strings, &ui.language, bytes);
    let empty = Json::Null;
    let state = o.space.get(part).unwrap_or(&empty);
    let phase = state.get("phase").opt_str().unwrap_or("measuring");
    let figure = |name: &str| state.get(name).num();
    let error = || ui.strings.f(if part == "tools" { "tools_space_error" } else { "disk_space_error" },
                                &[("error", Arg::S(state.get("error").display()))]);
    match part {
        "disk" => {
            let (removable, kept) = (figure("removable") as usize, figure("kept") as usize);
            let text = match phase {
                "measured" => {
                    let mut text = if removable > 0 {
                        ui.strings.f("disk_space_found", &[("count", removable.into()), ("size", Arg::S(size(figure("removable_size"))))])
                    } else if kept > 0 { String::new() } else { ui.strings.t("disk_space_none") };
                    if kept > 0 {
                        let words = ui.strings.f("disk_space_in_use", &[("count", kept.into()), ("size", Arg::S(size(figure("kept_size"))))]);
                        text = if text.is_empty() { words } else { format!("{text} {words}") };
                    }
                    text
                }
                "done" => {
                    let mut text = ui.strings.f("disk_space_done", &[("size", Arg::S(size(figure("freed")))), ("count", Arg::N(figure("removed")))]);
                    if figure("not_removed") > 0.0 {
                        text += &format!(" {}", ui.strings.f("disk_space_not_removed", &[("count", Arg::N(figure("not_removed")))]));
                    }
                    text
                }
                "error" => error(),
                "working" => ui.strings.t("disk_space_working"),
                _ => ui.strings.t("disk_space_measuring"),
            };
            let ready = phase == "measured" && removable > 0;
            let label = if ready { ui.strings.f("disk_space_free_size", &[("size", Arg::S(size(figure("removable_size"))))]) }
                        else { ui.strings.t("disk_space_free") };
            (text, label, ready)
        }
        "tools" => {
            let any = state.get("any").bool();
            let text = match phase {
                "measured" if any => ui.strings.f("tools_space_found", &[("size", Arg::S(size(figure("size"))))]),
                "measured" => ui.strings.t("tools_space_none"),
                "done" => {
                    let mut text = ui.strings.f("tools_space_done", &[("size", Arg::S(size(figure("freed"))))]);
                    if figure("not_removed") > 0.0 {
                        text += &format!(" {}", ui.strings.f("disk_space_not_removed", &[("count", Arg::N(figure("not_removed")))]));
                    }
                    text
                }
                "error" => error(),
                "working" => ui.strings.t("tools_space_working"),
                _ => ui.strings.t("tools_space_measuring"),
            };
            let ready = phase == "measured" && any;
            let label = if ready { ui.strings.f("tools_space_remove_size", &[("size", Arg::S(size(figure("size"))))]) }
                        else { ui.strings.t("tools_space_remove") };
            (text, label, ready)
        }
        "boxart" => {
            let text = match phase {
                "clearing" => ui.strings.t("object_store_clearing"),
                "error" => error(),
                "measured" | "cleared" => {
                    let chosen = crate::cover_cache::chosen(o.text("box_art_cache_mb").trim().parse::<f64>().ok()) as f64;
                    let count = covers_held(chosen, figure("thumbnail_each"), figure("cover_each"), figure("share"));
                    let held = ui.strings.f("box_art_cache_held", &[("count", Arg::N(count as f64))]);
                    let used = if phase == "cleared" {
                        ui.strings.f("object_store_cleared", &[("size", Arg::S(size(figure("freed"))))])
                    } else {
                        ui.strings.f("object_store_used", &[("size", Arg::S(size(figure("used"))))])
                    };
                    format!("{used} {held}")
                }
                _ => ui.strings.t("object_store_measuring"),
            };
            let ready = matches!(phase, "measured" | "cleared") && figure("used") > 0.0;
            (text, ui.strings.t("object_store_clear"), ready)
        }
        _ => {
            let text = match phase {
                "measuring" => ui.strings.t("object_store_measuring"),
                "clearing" => ui.strings.t("object_store_clearing"),
                "error" => error(),
                _ if !state.get("available").bool() => ui.strings.t("object_store_unavailable"),
                _ => {
                    let mut text = if phase == "cleared" {
                        ui.strings.f("object_store_cleared", &[("size", Arg::S(size(figure("freed"))))])
                    } else {
                        ui.strings.f("object_store_used", &[("size", Arg::S(size(figure("used"))))])
                    };
                    let chosen = o.text("object_store_gb").trim().parse::<u64>().ok().filter(|gb| *gb >= 1);
                    if let (Some(gb), Some(free)) = (chosen, state.get("free").opt_num()) {
                        if (gb as f64) * 1_073_741_824.0 > free + figure("used") {
                            text += &format!(" {}", ui.strings.f("object_store_too_large", &[("size", Arg::S(size(free)))]));
                        }
                    }
                    text
                }
            };
            let ready = matches!(phase, "measured" | "cleared") && figure("used") > 0.0;
            (text, ui.strings.t("object_store_clear"), ready)
        }
    }
}

// --- building the columns ----------------------------------------------------------------------------------------------

/// A piece of a line of controls.
enum Piece {
    Label(String),
    Note(String),
    Button(Act, String, bool, Option<String>),
    Choice(Pick, Vec<String>, usize, bool, Option<String>),
    Field(String, bool, bool, Option<String>),
    Number(String, i64, i64, i64, bool, Option<String>),
    Spinner,
    /// A square button with a picture: what it does, its picture, enabled, its tip.
    Icon(Act, crate::icons::Icon, bool, Option<String>),
}

struct Flow<'a> {
    text: &'a mut Text,
    s: Scale,
    style: Style,
    line: i32,
    control: i32,
    left: i32,
    right: i32,
    y: i32,
    widgets: Vec<Widget>,
    sections: Vec<(usize, i32, i32, i32)>,
}

impl Flow<'_> {
    fn px(&self, value: f32) -> i32 {
        self.s.px(value)
    }

    fn push(&mut self, rect: Rect, kind: Kind, enabled: bool, tip: Option<String>) {
        self.widgets.push(Widget { rect, kind, enabled, tip });
    }

    fn space(&mut self, value: f32) {
        self.y += self.px(value);
    }

    fn paragraph(&mut self, words: &str, muted: bool) {
        if words.trim().is_empty() {
            return;
        }
        let room = self.right - self.left;
        let lines = self.text.wrap(words, room, self.style);
        let h = lines.len() as i32 * self.line;
        self.push(Rect::new(self.left, self.y, room, h), Kind::Text { lines, muted }, true, None);
        self.y += h + self.px(GAP);
    }

    /// A label, then a slider taking the rest of its line, then an « i » when `note` is given (17 December 2026). The slider starts
    /// where the control of a line labelled `beside` does (the next row's list), so that the two line up.
    fn slider(&mut self, key: &str, label: String, beside: &str, (least, most): (i64, i64), enabled: bool, tip: Option<String>,
              note: Option<String>) {
        let note_w = if note.is_some() { self.px(NOTE + GAP) } else { 0 };
        let room = self.right - self.left;
        let label_w = self.text.width(&label, self.style).max(self.text.width(beside, self.style)).min(room / 2);
        let h = self.control;
        self.push(Rect::new(self.left, self.y, label_w, h), Kind::Text { lines: vec![label], muted: false }, true, None);
        let x = self.left + label_w + self.px(GAP);
        self.push(Rect::new(x, self.y, self.right - x - note_w, h), Kind::Slider { key: key.to_string(), least, most }, enabled, tip);
        if let Some(note) = note {
            let size = self.px(NOTE);
            self.push(Rect::new(self.right - size, self.y + (h - size) / 2, size, size), Kind::Note, true, Some(note));
        }
        self.y += h + self.px(GAP);
    }

    /// A check box (its label wrapped beside it), with an « i » after it when `note` is given.
    fn check(&mut self, key: &str, label: String, enabled: bool, tip: Option<String>, note: Option<String>, indent: f32) {
        let x = self.left + self.px(indent);
        let note_w = if note.is_some() { self.px(NOTE + GAP) } else { 0 };
        let room = self.right - x - self.px(CHECK + 7.0) - note_w;
        let lines = self.text.wrap(&label, room.max(self.px(40.0)), self.style);
        let widest = lines.iter().map(|line| self.text.width(line, self.style)).max().unwrap_or(0);
        let h = (lines.len() as i32 * self.line).max(self.px(CHECK));
        let w = self.px(CHECK + 7.0) + widest;
        self.push(Rect::new(x, self.y, w, h), Kind::Check { key: key.to_string(), label: lines }, enabled, tip);
        if let Some(note) = note {
            let size = self.px(NOTE);
            let top = self.y + (self.line.max(self.px(CHECK)) - size) / 2;
            self.push(Rect::new(x + w + self.px(GAP), top, size, size), Kind::Note, true, Some(note));
        }
        self.y += h + self.px(GAP);
    }

    /// Controls side by side, wrapped to the next line when one does not fit; a field takes what is left of its line.
    fn line(&mut self, pieces: Vec<Piece>) {
        let gap = self.px(GAP);
        let mut x = self.left;
        let mut bottom = self.y;
        let room = self.right - self.left;
        // the square buttons after a list stay on its line: the list gives them its room (the theme's disk and cross)
        let icons = pieces.iter().filter(|piece| matches!(piece, Piece::Icon(..))).count() as i32;
        for piece in pieces {
            let (w, h) = match &piece {
                Piece::Label(words) => (self.text.width(words, self.style).min(room), self.control),
                Piece::Note(_) => (self.px(NOTE), self.control),
                Piece::Button(_, label, _, _) => ((self.text.width(label, self.style) + self.px(24.0)).min(room), self.control),
                Piece::Choice(_, entries, _, _, _) => {
                    let widest = entries.iter().map(|entry| self.text.width(entry, self.style)).max().unwrap_or(0);
                    let w = (widest + self.px(34.0)).max(self.px(70.0)).min(room);
                    let left = self.right - x - icons * (self.control + gap);
                    (if icons > 0 { w.min(left.max(self.px(70.0))) } else { w }, self.control)
                }
                Piece::Field(..) => ((self.right - x).max(self.px(120.0)).min(room), self.control),
                Piece::Number(..) => (self.px(84.0).min(room), self.control),
                Piece::Spinner | Piece::Icon(..) => (self.control, self.control),
            };
            if x > self.left && x + w > self.right {
                x = self.left;
                self.y = bottom + self.px(6.0);
            }
            let w = if matches!(piece, Piece::Field(..)) { (self.right - x).max(self.px(60.0)) } else { w };
            let rect = Rect::new(x, self.y, w, h);
            match piece {
                Piece::Label(words) => {
                    let words = self.text.elide(&words, w, self.style);
                    self.push(rect, Kind::Text { lines: vec![words], muted: false }, true, None);
                }
                Piece::Note(tip) => {
                    let size = self.px(NOTE);
                    self.push(Rect::new(x, self.y + (h - size) / 2, size, size), Kind::Note, true, Some(tip));
                }
                Piece::Button(act, label, enabled, tip) => self.push(rect, Kind::Button { act, label }, enabled, tip),
                Piece::Choice(pick, entries, chosen, enabled, tip) => self.push(rect, Kind::Choice { pick, entries, chosen }, enabled, tip),
                Piece::Field(key, secret, enabled, tip) => self.push(rect, Kind::Field { key, secret }, enabled, tip),
                Piece::Number(key, least, most, empty, enabled, tip) => self.push(rect, Kind::Number { key, least, most, empty }, enabled, tip),
                Piece::Spinner => self.push(rect, Kind::Spinner, true, None),
                Piece::Icon(act, icon, enabled, tip) => self.push(rect, Kind::Icon { act, icon }, enabled, tip),
            }
            x += w + gap;
            bottom = bottom.max(self.y + h);
        }
        self.y = bottom + self.px(GAP);
    }

    /// A framed section with a title; its content is indented until `end`.
    fn section(&mut self, title: String) {
        let index = self.widgets.len();
        self.sections.push((index, self.y, self.left, self.right));
        self.push(Rect::default(), Kind::Section(title), true, None);
        self.y += self.line / 2 + self.px(8.0);
        self.left += self.px(PAD);
        self.right -= self.px(PAD);
    }

    fn end(&mut self) {
        let Some((index, top, left, right)) = self.sections.pop() else { return };
        self.y = self.y - self.px(GAP) + self.px(PAD);
        self.widgets[index].rect = Rect::new(left, top, right - left, self.y - top);
        self.left = left;
        self.right = right;
        self.y += self.px(14.0);
    }
}

fn tip(strings: &Strings, key: &str) -> Option<String> {
    (!key.is_empty() && strings.has(key)).then(|| strings.t(key))
}

/// The entries of a list of values and the chosen one.
fn entries(values: &[String], words: impl Fn(&str) -> String, chosen: &str) -> (Vec<String>, usize) {
    (values.iter().map(|value| words(value)).collect(), values.iter().position(|value| value == chosen).unwrap_or(0))
}

/// Place the page in `area` (the room under the toolbar).
pub fn build(ui: &Ui, text: &mut Text, s: Scale, area: Rect) -> Placed {
    let style = Style::ui(s.pt(9.0));
    let line = text.line_height(style);
    let control = line + s.px(10.0);
    let foot = control + s.px(12.0);
    let top = area.y + s.px(6.0);
    let height = (area.h - foot - s.px(6.0)).max(s.px(60.0));
    let gap = s.px(COLUMN_GAP);
    let weights = [10, 12, 10];
    let total = area.w - 2 * gap;
    let mut x = area.x;
    let mut columns = Vec::new();
    // the machines' list stays at the top of the third column; its page scrolls under it
    let picker_h = control + s.px(PAD + 6.0);
    for (number, weight) in weights.into_iter().enumerate() {
        let w = if number == 2 { area.right() - x } else { total * weight / 32 };
        let (view_top, view_h) = if number == 2 { (top + picker_h, height - picker_h) } else { (top, height) };
        let view = Rect::new(x, view_top, w, view_h.max(s.px(40.0)));
        let bar_w = s.px(10.0);
        let mut flow = Flow { text: &mut *text, s, style, line, control, left: x + s.px(PAD), right: x + w - s.px(PAD) - bar_w,
                              y: view_top + s.px(PAD), widgets: Vec::new(), sections: Vec::new() };
        match number {
            0 => common(ui, &mut flow),
            1 => second(ui, &mut flow),
            _ => machine_page(ui, &mut flow),
        }
        let content = flow.y - view_top;
        let widgets = flow.widgets;
        columns.push(Column { view, content, widgets, bar: Rect::new(view.right() - bar_w - s.px(2.0), view.y + 2, bar_w, view.h - 4),
                              scrolls: content > view.h });
        x += w + gap;
    }
    // what stays: the machines' list and its note, the Close button
    let third = columns[2].view;
    let mut flow = Flow { text, s, style, line, control, left: third.x + s.px(PAD), right: third.right() - s.px(PAD + 4.0),
                          y: top + s.px(PAD), widgets: Vec::new(), sections: Vec::new() };
    let o = &ui.options;
    let titles: Vec<String> = o.machines.iter().map(|machine| machine.title(&ui.strings)).collect();
    let chosen = o.machines.iter().position(|machine| machine.id == o.machine).unwrap_or(0);
    let note = o.current().map(|machine| ui.strings.t(&machine.note)).unwrap_or_default();
    flow.line(vec![Piece::Choice(Pick::Machine, titles, chosen, true, None), Piece::Note(note)]);
    let close_label = ui.strings.t("close_options");
    let close_w = (flow.text.width(&close_label, style) + s.px(40.0)).max(s.px(200.0)).min(area.w);
    flow.push(Rect::new(area.right() - close_w, area.bottom() - foot + s.px(8.0), close_w, control), Kind::Button { act: Act::Close, label: close_label },
              true, None);
    columns.push(Column { view: area, content: 0, widgets: flow.widgets, bar: Rect::default(), scrolls: false });
    Placed { columns }
}

/// Column 1: where games go, what starts with the window, how conversions run, how the window looks.
fn common(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    let custom = o.flag("custom_output");
    f.section(t("options_general"));
    f.paragraph(&t("output"), false);
    f.check("custom_output", t("custom_output"), free, tip(&ui.strings, "tip_custom_output"), None, 0.0);
    f.line(vec![Piece::Field("output".into(), false, custom && free, tip(&ui.strings, "tip_output")),
                Piece::Button(Act::BrowseOutput, t("browse"), custom && free, tip(&ui.strings, "tip_output"))]);
    // the ROM folders beside the games folder: the entry under the machine list alone was not found (Arthur, 14 Dec 2026)
    f.line(vec![Piece::Button(Act::RomFolders, t("roms_title"), free, tip(&ui.strings, "tip_rom_folders"))]);
    f.check("load_roms_at_start", t("load_roms_at_start"), free, tip(&ui.strings, "tip_load_roms_at_start"), None, 0.0);
    f.check("restore_queue_at_start", t("restore_queue_at_start"), free, tip(&ui.strings, "tip_restore_queue_at_start"), None, 0.0);
    f.space(4.0);
    for (key, label, hint) in [("use_shared_base", "use_shared_base", "tip_use_shared_base"),
                               ("startup_update_check", "startup_update_check", "tip_startup_update_check"),
                               ("beta_channel", "beta_channel", "tip_beta_channel"),
                               ("start_front_end", "start_front_end", "tip_start_front_end")] {
        f.check(key, t(label), free, tip(&ui.strings, hint), None, 0.0);
    }
    f.check("start_front_end_fullscreen", t("start_front_end_fullscreen"), free && o.flag("start_front_end"),
            tip(&ui.strings, "tip_start_front_end_fullscreen"), None, 24.0);
    f.check("write_gamelist", t("write_gamelist"), free, tip(&ui.strings, "tip_write_gamelist"), None, 0.0);
    f.line(vec![Piece::Button(Act::WriteGamelist, t("write_gamelist_now"), free, tip(&ui.strings, "tip_write_gamelist"))]);
    f.check("folder_icons", t("folder_icons"), free, tip(&ui.strings, "tip_folder_icons"), None, 0.0);
    f.paragraph(&t("front_end_menu_style"), false);
    f.y -= f.px(4.0);
    let (menus, chosen) = entries(&o.menus, |menu| t(&format!("front_end_menu_{menu}")), o.text("front_end_menu"));
    f.line(vec![Piece::Choice(Pick::Value("front_end_menu".into(), o.menus.clone()), menus, chosen, free, tip(&ui.strings, "tip_front_end_menu_style"))]);
    f.paragraph(&t("pad_light"), false);
    f.y -= f.px(4.0);
    let (lights, chosen) = entries(&o.pad_lights, |light| t(&format!("pad_light_{light}")), o.text("pad_light"));
    f.line(vec![Piece::Choice(Pick::Value("pad_light".into(), o.pad_lights.clone()), lights, chosen, free, tip(&ui.strings, "tip_pad_light"))]);
    // the same list as at the foot of the main window (Arthur, 14 Dec 2026)
    f.paragraph(&t("language"), false);
    f.y -= f.px(4.0);
    let chosen = ui.languages.iter().position(|(code, _)| *code == ui.language).unwrap_or(0);
    f.line(vec![Piece::Choice(Pick::Language, ui.languages.iter().map(|(_, name)| name.clone()).collect(), chosen, free, tip(&ui.strings, "tip_language"))]);
    f.check("internet_warning", t("internet_warning"), free, tip(&ui.strings, "tip_internet_warning"), None, 0.0);
    f.check("show_tips", t("show_tips"), free, tip(&ui.strings, "tip_show_tips"), None, 0.0);
    f.end();
    // right under General, the ROM folders' neighbour (Arthur, 14 Dec 2026)
    f.section(t("options_firmware"));
    f.line(vec![Piece::Button(Act::FirmwareSearch, t("firmware_search"), free, tip(&ui.strings, "tip_firmware_search")),
                Piece::Note(t("firmware_search_explain"))]);
    f.end();
    f.section(t("options_conversion"));
    for (key, label, hint, note) in [("overwrite", "overwrite", "tip_overwrite", None), ("force", "force", "tip_force", None),
                                     ("low_priority_conversions", "low_priority", "tip_low_priority", None),
                                     ("compress_games", "compress_games", "compress_games_note", Some("compress_games_note"))] {
        f.check(key, t(label), free, tip(&ui.strings, hint), note.map(t), 0.0);
    }
    // the shared limits: passes and frames side by side when they fit, then games at once
    let passes: Vec<String> = (1..=10).map(|n| n.to_string()).collect();
    let chosen = passes.iter().position(|value| value == o.text("passes")).unwrap_or(2);
    let mut jobs: Vec<String> = vec!["0".into()];
    jobs.extend((1..=o.max_jobs).map(|n| n.to_string()));
    let mut job_words = vec![ui.strings.f("jobs_automatic", &[("count", o.automatic_jobs.into())])];
    job_words.extend((1..=o.max_jobs).map(|n| n.to_string()));
    let job_chosen = jobs.iter().position(|value| value == o.text("jobs")).unwrap_or(0);
    f.space(2.0);
    for (label, piece) in [(t("passes"), Piece::Choice(Pick::Value("passes".into(), passes.clone()), passes.clone(), chosen, free, tip(&ui.strings, "tip_passes"))),
                           (t("frames"), Piece::Number("frames".into(), 1, 10000, 3600, free, tip(&ui.strings, "tip_frames"))),
                           (t("jobs"), Piece::Choice(Pick::Value("jobs".into(), jobs), job_words, job_chosen, free, tip(&ui.strings, "tip_jobs")))] {
        f.paragraph(&label, false);
        f.y -= f.px(4.0);
        f.line(vec![piece]);
    }
    f.end();
}

/// The custom theme's two colours (1.15.2): a label, a swatch, the hex field and the system's colour dialog, one row each; a line
/// when the accent was moved to read on the background.
fn custom_rows(ui: &Ui, f: &mut Flow, free: bool) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let rows = [("theme_background", t("theme_background")), ("theme_accent", t("theme_accent"))];
    let widest = rows.iter().map(|(_, label)| f.text.width(label, f.style)).max().unwrap_or(0).min((f.right - f.left) / 3);
    let pick = t("theme_pick_colour");
    let gap = f.px(8.0);
    for (key, label) in rows {
        let label = f.text.elide(&label, widest, f.style);
        f.push(Rect::new(f.left, f.y, widest, f.control), Kind::Text { lines: vec![label], muted: false }, true, None);
        let mut x = f.left + widest + f.px(12.0);
        f.push(Rect::new(x, f.y + f.px(3.0), f.control - f.px(6.0), f.control - f.px(6.0)), Kind::Swatch { key: key.into() }, true, None);
        x += f.control + gap;
        let field = f.text.width("#DDDDDD", f.style) + f.px(18.0);
        f.push(Rect::new(x, f.y, field, f.control), Kind::Field { key: key.into(), secret: false }, free, tip(&ui.strings, "tip_theme_hex"));
        x += field + gap;
        let w = f.text.width(&pick, f.style) + f.px(24.0);
        if !o.no_colour_dialog && x + w <= f.right {
            f.push(Rect::new(x, f.y, w, f.control), Kind::Button { act: Act::PickColour(key.into()), label: pick.clone() }, free, None);
        }
        f.y += f.control + f.px(6.0);
    }
    let (background, accent) = (crate::theme::parse_colour(o.text("theme_background")), crate::theme::parse_colour(o.text("theme_accent")));
    if let (Some(background), Some(accent)) = (background, accent) {
        let shown = crate::theme::readable_accent(background, accent);
        if shown != accent {
            let words = ui.strings.f("theme_accent_moved", &[("colour", Arg::S(crate::theme::hex(shown)))]);
            f.paragraph(&words, true);
        }
    } else {
        // the window keeps the last two colours that were colours, and so does the save
        f.paragraph(&t("theme_colour_invalid"), true);
    }
    f.y += f.px(2.0);
}

/// Column 2: the window's appearance, then the account (Arthur, 16 December 2026: both above the box art), box art, disk
/// space.
fn second(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    f.section(t("options_appearance"));
    // Arthur, 17 December 2026: how round, from square to pills (the « Rounded corners » box before)
    f.slider(CORNERS, t("corner_strength"), &t("theme"), (0, i64::from(crate::gfx::CORNERS_PILL)), free, tip(&ui.strings, "tip_corner_strength"),
             Some(t("corner_strength_note")));
    // the presets, the custom theme, then the player's own (their group's heading: Options::theme_groups)
    let mut names: Vec<String> = crate::theme::names().map(str::to_string).collect();
    names.push(crate::theme::CUSTOM.into());
    let (mut themes, mut chosen) = entries(&names, |name| t(&format!("theme_{name}")), o.text("theme"));
    let custom_at = names.len() - 1;
    for (name, _) in &o.saved_themes {
        names.push(format!("{SAVED_THEME}{name}"));
        themes.push(name.clone());
    }
    let shown = o.saved_theme_shown();
    if let Some(index) = shown {
        chosen = custom_at + 1 + index;
    }
    let mut line = vec![Piece::Label(t("theme")), Piece::Choice(Pick::Value("theme".into(), names), themes, chosen, free, tip(&ui.strings, "tip_theme"))];
    if o.text("theme") == crate::theme::CUSTOM {
        line.push(Piece::Icon(Act::SaveTheme, crate::icons::Icon::Floppy, free, tip(&ui.strings, "tip_theme_save")));
    }
    if let Some(index) = shown {
        let name = o.saved_themes[index].0.clone();
        line.push(Piece::Icon(Act::DeleteTheme(name), crate::icons::Icon::Cross, free, tip(&ui.strings, "tip_theme_delete")));
    }
    f.line(line);
    if o.text("theme") == crate::theme::CUSTOM {
        custom_rows(ui, f, free);
    }
    f.check("theme_random", t("theme_random"), free, tip(&ui.strings, "tip_theme_random"), None, 0.0);
    // Zungaru, 17 December 2026: the time of each line of the log, in its margin
    f.check("log_timestamps", t("log_timestamps"), free, tip(&ui.strings, "tip_log_timestamps"), None, 0.0);
    f.end();
    // the account: who is signed in, signing in or out, the account's pages on the site
    f.section(t("options_account"));
    let (available, email) = &o.account;
    let status = if !available { t("account_coming") } else if let Some(email) = email {
        ui.strings.f("account_signed_as", &[("email", Arg::S(email.clone()))])
    } else { t("account_invite") };
    f.paragraph(&status, false);
    let sign = t(if email.is_some() { "account_sign_out" } else { "account_sign_in" });
    f.line(vec![Piece::Button(Act::AccountSign, sign, *available && free, None),
                Piece::Button(Act::AccountSite, t("account_open_site"), *available, None)]);
    if email.is_some() {
        // the RR coins, spent in the site's shop; the converter only draws what the account equips
        let coins = o.coins.map_or("–".to_string(), |coins| crate::looks::compact_number(coins, &ui.language, 100_000));
        f.space(4.0);
        f.line(vec![Piece::Label(ui.strings.f("account_balance", &[("coins", Arg::S(coins))])),
                    Piece::Button(Act::AccountShop, t("account_shop_site"), true, tip(&ui.strings, "tip_account_shop")),
                    Piece::Button(Act::AccountItems, t("account_items_site"), true, tip(&ui.strings, "tip_account_items"))]);
        f.space(4.0);
        f.check("send_after_batch", t("send_after_batch"), free, tip(&ui.strings, "tip_send_after_batch"), None, 0.0);
    }
    f.end();
    f.section(t("options_boxart"));
    for (key, label, hint) in [("use_cover", "icon", "tip_icon"), ("icon_tags", "icon_tags", "tip_icon_tags"),
                               ("machine_icon_always", "machine_icon_always", "tip_machine_icon_always"),
                               ("online_cover", "online", "tip_online"), ("cover_box_3d", "cover_box_3d", "tip_cover_box_3d"),
                               ("ask_missing_cover", "cover_ask_option", "tip_cover_ask_option")] {
        f.check(key, t(label), free, tip(&ui.strings, hint), None, 0.0);
    }
    let names: Vec<String> = o.providers.iter().map(|provider| provider.name.clone()).collect();
    f.line(vec![Piece::Choice(Pick::Provider, names, o.provider, free, None), Piece::Note(t("cover_sources_note"))]);
    if let Some(provider) = o.providers.get(o.provider) {
        // each field beside its label, or under it when a label needs more than half the column (no label is cut)
        let labels: Vec<String> = provider.fields.iter().map(|(field, _)| t(&format!("cover_field_{field}"))).collect();
        let widest = labels.iter().map(|label| f.text.width(label, f.style)).max().unwrap_or(0);
        let note = f.px(NOTE + GAP);
        let beside = widest <= (f.right - f.left - note) / 2;
        let first_y = f.y;
        for ((field, secret), label) in provider.fields.iter().zip(labels) {
            let key = format!("cover/{}/{field}", provider.id);
            if beside {
                f.push(Rect::new(f.left, f.y, widest, f.control), Kind::Text { lines: vec![label], muted: false }, true, None);
                let x = f.left + widest + f.px(14.0);
                f.push(Rect::new(x, f.y, (f.right - x - note).max(f.px(60.0)), f.control), Kind::Field { key, secret: *secret }, free, None);
                f.y += f.control + f.px(6.0);
            } else {
                f.paragraph(&label, false);
                f.y -= f.px(4.0);
                f.push(Rect::new(f.left, f.y, f.right - f.left - note, f.control), Kind::Field { key, secret: *secret }, free, None);
                f.y += f.control + f.px(8.0);
            }
        }
        if !provider.fields.is_empty() {
            // the « i » that says where the keys are kept, at the first field's end
            let size = f.px(NOTE);
            let top = if beside { first_y } else { first_y + f.line };
            f.push(Rect::new(f.right - size, top + (f.control - size) / 2, size, size), Kind::Note, true, Some(t("cover_secrets_note")));
        }
        f.space(4.0);
        f.line(vec![Piece::Button(Act::CoverLink(provider.id.clone()), t("cover_api_link"), free, None),
                    Piece::Note(t(&format!("cover_note_{}", provider.id)))]);
    }
    if o.credential_error {
        f.paragraph(&t("cover_unlock_failed"), false);
    }
    f.end();
    // disk space
    f.section(t("options_disk_space"));
    let (status, label, ready) = space_words(ui, "disk");
    f.line(vec![Piece::Button(Act::FreeDisk, label, ready && free, tip(&ui.strings, "tip_disk_space")), Piece::Note(t("disk_space_note"))]);
    f.y -= f.px(2.0);
    f.paragraph(&status, true);
    if o.tools_space && o.space.get("tools").is_none_or(|state| state.get("phase").str() != "unavailable") {
        f.space(6.0);
        let (status, label, ready) = space_words(ui, "tools");
        f.line(vec![Piece::Button(Act::RemoveTools, label, ready && free, tip(&ui.strings, "tip_tools_space")), Piece::Note(t("tools_space_note"))]);
        f.y -= f.px(2.0);
        f.paragraph(&status, true);
    }
    f.space(6.0);
    f.check("object_store", t("object_store_enabled"), free, tip(&ui.strings, "tip_object_store"), Some(t("object_store_note")), 0.0);
    let (status, label, ready) = space_words(ui, "store");
    f.line(vec![Piece::Label(t("object_store_size")),
                Piece::Number("object_store_gb".into(), 1, 1_000_000, 5, free, tip(&ui.strings, "tip_object_store")),
                Piece::Button(Act::ClearStore, label, ready && free, None)]);
    f.y -= f.px(2.0);
    f.paragraph(&status, true);
    // the covers the window shows: its scaled ones and the services' thumbnails, one size for both (box_art_cache.py)
    f.space(6.0);
    let (status, label, ready) = space_words(ui, "boxart");
    f.line(vec![Piece::Label(t("box_art_cache_size")),
                Piece::Number("box_art_cache_mb".into(), crate::cover_cache::LEAST_MB as i64, crate::cover_cache::MOST_MB as i64,
                              crate::cover_cache::DEFAULT_MB as i64, free, tip(&ui.strings, "tip_box_art_cache")),
                Piece::Button(Act::ClearBoxArt, label, ready && free, None)]);
    f.y -= f.px(2.0);
    f.paragraph(&status, true);
    f.space(6.0);
    f.line(vec![Piece::Button(Act::ClearDiscoveries, t("discoveries_cache_clear"), free, tip(&ui.strings, "tip_discoveries_cache")),
                Piece::Note(t("discoveries_cache_note"))]);
    if let Some(status) = o.statuses.get("discoveries") {
        f.y -= f.px(2.0);
        f.paragraph(status, true);
    }
    f.end();
}

/// Column 3: the page of the machine chosen in the list (gui_options.build_console_tab).
fn machine_page(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let Some(machine) = o.current() else { return };
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    let id = machine.id.clone();
    let label = |option: &Opt| if option.label_key { t(&option.label) } else { option.label.clone() };
    let choice = |f: &mut Flow, option: &Opt| {
        let values: Vec<String> = option.choices.iter().map(|(value, _, _)| value.clone()).collect();
        let words: Vec<String> = option.choices.iter()
            .map(|(value, key, text)| key.as_ref().map_or_else(|| text.clone().unwrap_or_else(|| value.clone()), |key| t(key))).collect();
        let chosen = values.iter().position(|value| value == o.text(&option.name)).unwrap_or(0);
        f.line(vec![Piece::Choice(Pick::Value(option.name.clone(), values), words, chosen, free, tip(&ui.strings, &option.hint))]);
    };
    // the machine's core first, above the scan settings: it must be seen at once (Arthur, 16 December 2026)
    for option in machine.options.iter().filter(|option| option.top) {
        f.section(label(option));
        choice(f, option);
        f.end();
    }
    if machine.scan {
        f.section(t("scan_section"));
        let level = o.text(&format!("scan_level/{id}")).to_string();
        let (levels, chosen) = entries(&o.levels, |level| t(&format!("scan_{level}")), &level);
        let timing = o.estimates.get(&format!("{id}/{level}")).cloned().unwrap_or_default();
        f.line(vec![Piece::Label(t("scan_level")), Piece::Note(t(&format!("scan_note_{id}")))]);
        f.y -= f.px(4.0);
        let mut pieces = vec![Piece::Choice(Pick::Value(format!("scan_level/{id}"), o.levels.clone()), levels, chosen, free, tip(&ui.strings, "tip_scan_level"))];
        if !timing.is_empty() {
            pieces.push(Piece::Note(timing));
        }
        f.line(pieces);
        let shared_jobs = if o.text("jobs") == "0" { o.automatic_jobs.to_string() } else { o.text("jobs").to_string() };
        for (key, value, most, shared) in [("scan_passes", "scan_passes", 10, o.text("passes").to_string()),
                                           ("scan_frames", "scan_frames", 10000, o.text("frames").to_string()),
                                           ("scan_jobs", "console_jobs", o.max_jobs as i64, shared_jobs)] {
            let label = ui.strings.f(key, &[("default", Arg::S(shared.clone()))]);
            let empty = shared.parse().unwrap_or(1);
            f.paragraph(&label, false);
            f.y -= f.px(4.0);
            f.line(vec![Piece::Number(format!("{value}/{id}"), 1, most, empty, free, tip(&ui.strings, &format!("tip_{key}")))]);
        }
        f.end();
    }
    for option in machine.options.iter().filter(|option| option.kind == OptKind::Flag) {
        f.check(&option.name, label(option), free, tip(&ui.strings, &option.hint), None, 0.0);
    }
    for option in machine.options.iter().filter(|option| option.kind == OptKind::Path) {
        f.space(4.0);
        f.paragraph(&label(option), false);
        f.y -= f.px(4.0);
        f.line(vec![Piece::Field(option.name.clone(), false, free, None)]);
        f.y -= f.px(2.0);
        let mut pieces = vec![Piece::Button(Act::Browse { key: option.name.clone(), folder: false }, t("browse"), free, None)];
        if option.folder {
            pieces.push(Piece::Button(Act::Browse { key: option.name.clone(), folder: true }, t("browse_folder"), free, None));
        }
        if option.check {
            pieces.push(Piece::Button(Act::CheckFirmware(option.name.clone()), t(&format!("{}_check", option.name)), free, None));
        }
        f.line(pieces);
        if let Some(status) = o.statuses.get(&option.name).filter(|status| !status.is_empty()) {
            f.space(4.0);
            f.paragraph(status, true);
        }
    }
    for option in machine.options.iter().filter(|option| option.kind == OptKind::Choice && !option.top) {
        f.space(4.0);
        f.paragraph(&label(option), false);
        f.y -= f.px(4.0);
        choice(f, option);
    }
    for option in machine.options.iter().filter(|option| option.kind == OptKind::Action) {
        f.space(4.0);
        f.section(t(&option.label));
        let (phase, said) = o.actions.get(&option.name).cloned().unwrap_or_default();
        let working = phase == "working";
        let mut pieces = vec![Piece::Button(Act::Action(id.clone(), option.name.clone()), t(&format!("{}_button", option.label)),
                                            free && !working, tip(&ui.strings, &option.hint)),
                              Piece::Note(t(&format!("{}_note", option.label)))];
        if working {
            pieces.push(Piece::Spinner);
        }
        f.line(pieces);
        f.paragraph(&said, true);
        f.end();
    }
    f.space(4.0);
    for (folder, title, note, import) in [("rom_paths", "rom_folder", "rom_folder_note", false),
                                          ("feedback_paths", "feedback_folder", "feedback_folder_note", true)] {
        let key = format!("{folder}/{id}");
        f.section(t(title));
        f.line(vec![Piece::Field(key.clone(), false, free, None)]);
        f.y -= f.px(2.0);
        f.line(vec![Piece::Button(Act::Browse { key: key.clone(), folder: true }, t("browse"), free, None),
                    Piece::Button(Act::Default(key.clone()), t("feedback_default"), free, None), Piece::Note(t(note))]);
        if import {
            let busy = o.importing.contains(&id);
            f.space(4.0);
            f.line(vec![Piece::Button(Act::FeedbackImport(id.clone()), t("feedback_import"), free && !busy, None)]);
            if let Some(status) = o.statuses.get(&format!("feedback/{id}")) {
                f.paragraph(status, true);
            }
        }
        f.end();
    }
}

// --- painting and hitting ----------------------------------------------------------------------------------------------

pub fn paint(ui: &mut Ui, placed: &Placed, p: &mut Paint) {
    let pal = p.pal;
    let style = p.ui(9.0);
    for (number, column) in placed.columns.iter().enumerate() {
        let scroll = if number < 3 { ui.options.scroll[number] } else { 0 };
        if number < 3 {
            p.c.fill(column.view, pal.background);
        }
        let clip = if number < 3 { column.view } else { Rect::new(0, 0, i32::MAX / 2, i32::MAX / 2) };
        let saved = p.c.clip;
        p.c.clip = saved.intersect(clip);
        // sections first: the controls are drawn over their frames
        for widget in column.widgets.iter().filter(|widget| matches!(widget.kind, Kind::Section(_))) {
            let rect = Rect::new(widget.rect.x, widget.rect.y - scroll, widget.rect.w, widget.rect.h);
            let Kind::Section(title) = &widget.kind else { continue };
            let title_style = p.bold(9.0);
            let half = p.text.line_height(title_style) / 2;
            let frame = Rect::new(rect.x, rect.y + half, rect.w, rect.h - half);
            p.c.round_frame(frame, p.px(4.0), 1, pal.subtle_border);
            let words = p.text.elide(title, rect.w - p.px(24.0), title_style);
            let w = p.text.width(&words, title_style);
            p.c.fill(Rect::new(rect.x + p.px(8.0), rect.y, w + p.px(8.0), half * 2), pal.background);
            p.text.draw(p.c, &words, rect.x + p.px(12.0), rect.y, title_style, pal.gold);
        }
        for (index, widget) in column.widgets.iter().enumerate() {
            let rect = Rect::new(widget.rect.x, widget.rect.y - scroll, widget.rect.w, widget.rect.h);
            if rect.bottom() < p.c.clip.y || rect.y > p.c.clip.bottom() {
                continue;
            }
            let target = Target::Opt(number, index);
            let state = State { hover: ui.hover == Some(target), pressed: ui.pressed == Some(target) && ui.hover == Some(target),
                                disabled: !widget.enabled };
            match &widget.kind {
                Kind::Section(_) => {}
                Kind::Text { lines, muted } => {
                    let line = p.text.line_height(style);
                    let top = rect.y + ((rect.h - lines.len() as i32 * line) / 2).max(0);   // a label beside a control: centred on it
                    for (row, words) in lines.iter().enumerate() {
                        p.text.draw(p.c, words, rect.x, top + row as i32 * line, style, if *muted { pal.muted } else { pal.text });
                    }
                }
                Kind::Slider { key, least, most } => {
                    let value = ui.options.text(key).trim().parse::<i64>().unwrap_or(*least).clamp(*least, *most);
                    let share = (value - least) as f32 / (most - least).max(1) as f32;
                    p.slider(rect, share, state, ui.options.sliding.as_deref() == Some(key.as_str()));
                }
                Kind::Check { key, label } => {
                    let words = label.join("\n");
                    p.check_box(Rect::new(rect.x, rect.y, rect.w + p.px(4.0), rect.h), &words, ui.options.flag(key), style, state);
                }
                Kind::Note => p.note_mark(rect, state.hover),
                Kind::Field { key, secret } => {
                    let value = ui.options.text(key).to_string();
                    let editing = ui.options.editing.as_mut().filter(|edit| edit.key == *key);
                    p.text_field(rect, &value, *secret, style, state, editing);
                }
                Kind::Number { key, .. } => {
                    let value = ui.options.text(key).to_string();
                    let arrows = p.px(16.0);
                    let editing = ui.options.editing.as_mut().filter(|edit| edit.key == *key);
                    p.text_field(rect, &value, false, style, state, editing);
                    p.c.fill(Rect::new(rect.right() - arrows - 1, rect.y + p.px(4.0), 1, rect.h - p.px(8.0)), pal.subtle_border);
                    p.number_arrows(rect, state.disabled, pal.gold);
                    let _ = arrows;
                }
                Kind::Choice { entries, chosen, .. } => {
                    let shown = entries.get(*chosen).cloned().unwrap_or_default();
                    p.dropdown_field(rect, &shown, style, state, pal.field);
                }
                Kind::Button { label, .. } => {
                    p.button_face(rect, Look::Plain, state);
                    p.text_centred(rect.inset(p.px(6.0), 0), label, style, if widget.enabled { pal.text } else { pal.disabled });
                }
                Kind::Icon { icon, .. } => {
                    p.button_face(rect, Look::Plain, state);
                    let ink = if widget.enabled { pal.gold } else { pal.disabled };
                    p.icon(*icon, ink, p.px(18.0), false, rect.centre());
                }
                Kind::Swatch { key } => {
                    let colour = crate::theme::parse_colour(ui.options.text(key));
                    p.c.round_rect(rect, p.px(4.0), colour.unwrap_or(pal.field));
                    p.c.round_frame(rect, p.px(4.0), 1, pal.border);
                }
                Kind::Spinner => {
                    let radius = (rect.h as f32 / 2.0 - p.px(5.0) as f32).max(3.0);
                    p.spinner(rect.centre(), radius, ui.spin, pal.gold);
                }
            }
        }
        p.c.clip = saved;
        if number < 3 && column.scrolls {
            let first = scroll as f32;
            p.scrollbar(column.bar, first, column.view.h as f32, column.content as f32, ui.hover == Some(Target::OptBar(number)));
        }
    }
}

pub fn hit(ui: &Ui, placed: &Placed, x: i32, y: i32) -> Option<Target> {
    for (number, column) in placed.columns.iter().enumerate().rev() {
        let scrolling = number < 3;
        if scrolling && !column.view.contains(x, y) {
            continue;
        }
        if scrolling && column.scrolls && column.bar.contains(x, y) {
            return Some(Target::OptBar(number));
        }
        let scroll = if scrolling { ui.options.scroll[number] } else { 0 };
        for (index, widget) in column.widgets.iter().enumerate() {
            if matches!(widget.kind, Kind::Section(_)) {
                continue;
            }
            let interactive = !matches!(widget.kind, Kind::Text { .. }) || widget.tip.is_some();
            // an « i » is small: its hit goes a few pixels beyond it
            let slop = if matches!(widget.kind, Kind::Note) { 4 } else { 0 };
            if interactive && Rect::new(widget.rect.x, widget.rect.y - scroll, widget.rect.w, widget.rect.h).inset(-slop, -slop).contains(x, y) {
                return Some(Target::Opt(number, index));
            }
        }
        if scrolling {
            return Some(Target::OptColumn(number));
        }
    }
    None
}

/// No column scrolled past its end (the page can have grown shorter).
pub fn clamp_scrolls(options: &mut Options, layout: &crate::view::Layout) {
    if let Some(placed) = &layout.options {
        for (number, column) in placed.columns.iter().take(3).enumerate() {
            options.scroll[number] = options.scroll[number].clamp(0, most_scroll(column));
        }
    }
}

/// The most a column can be scrolled.
pub fn most_scroll(column: &Column) -> i32 {
    (column.content - column.view.h).max(0)
}

#[cfg(test)]
mod tests {
    use super::*;

    const ANSWER: &str = r#"{"values":{"output":"/games","custom_output":false,"passes":"3","frames":"3600","jobs":"0",
        "theme":"retro","pad_light":"orange","front_end_menu":"wheel","object_store_gb":"5","scan_level/ng":"standard",
        "ng_bios":"","rounded_corners":true},
        "default_output":"/games","scan_levels":["quick","standard"],"pad_lights":["orange","off"],"front_end_menus":["wheel","list"],
        "max_jobs":4,"automatic_jobs":2,"tools_space":true,"account":{"available":false,"email":null},
        "covers":{"providers":[{"id":"igdb","name":"IGDB","fields":[{"name":"client_id","secret":false},{"name":"client_secret","secret":true}]}],
                  "credential_error":false},
        "machines":[{"id":"ng","tab":"options_ng","note":"options_ng_note","scan":true,"options":[
            {"kind":"path","name":"ng_bios","label":"A firmware whose label is long enough to wrap in a narrow column","label_key":false,
             "hint":"","folder":true,"check":true,"title":"label","patterns":["*.zip"],"status":"No BIOS selected."},
            {"kind":"choice","name":"ram","label":"RAM","label_key":false,"hint":"","choices":[{"value":"2","key":null}]},
            {"kind":"choice","name":"ng_core","label":"option_core","label_key":true,"hint":"","top":true,"choices":[{"value":"beta","key":null,"text":"Beta"}]},
            {"kind":"action","name":"pack","label":"pack","label_key":false,"hint":"","choices":[]}]}]}"#;

    #[test]
    fn saved_themes_are_listed_picked_replaced_and_deleted() {
        // the floppy disk of Options › Appearance (Arthur, 16 December 2026)
        let root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
        let Ok(mut text) = Text::load(&root.join("assets"), false) else { return };
        let mut ui = Ui::default_for_tests();
        ui.options.load(&Json::parse(ANSWER).unwrap(), &ui.strings, "auto");
        let answer = Json::parse(r##"{"values":{"theme":"ocean","theme_background":"#232323","theme_accent":"#D4A737"},"themes_saved":[
            {"name":"Night","colours":["#101820","#F2AA4C"]},{"name":"Paper","colours":["#F5F0E1","#9A6700"]},{"name":"Bad","colours":["x"]}]}"##);
        ui.options.load(&answer.unwrap(), &ui.strings, "auto");
        let night = (0x101820, 0xf2aa4c);
        assert_eq!(ui.options.saved_themes, [("Night".to_string(), night), ("Paper".to_string(), (0xf5f0e1, 0x9a6700))]);
        let presets = crate::theme::names().count();
        assert_eq!(ui.options.theme_groups(&ui.strings).iter().map(|(at, _)| *at).collect::<Vec<_>>(), [presets + 1], "under Custom");
        // what the theme's line holds: the list (presets, Custom, the saved ones), the disk on the custom theme, the cross on a saved one
        let mut line = |ui: &Ui| {
            let s = Scale(1.0);
            let placed = build(ui, &mut text, s, Rect::new(12, 140, 1096, 770));
            let widgets: Vec<Kind> = placed.columns.iter().flat_map(|column| column.widgets.iter().map(|widget| widget.kind.clone())).collect();
            let list = widgets.iter().find_map(|kind| match kind {
                Kind::Choice { pick: Pick::Value(key, values), entries, chosen } if key == "theme" => Some((values.clone(), entries.clone(), *chosen)),
                _ => None,
            }).unwrap();
            let icons: Vec<crate::icons::Icon> = widgets.iter().filter_map(|kind| match kind { Kind::Icon { icon, .. } => Some(*icon), _ => None }).collect();
            (list, icons)
        };
        let ((values, entries, chosen), icons) = line(&ui);
        assert_eq!(&values[presets + 1..], ["saved/Night", "saved/Paper"]);
        assert_eq!(&entries[presets + 1..], ["Night", "Paper"]);
        assert_eq!((values[chosen].as_str(), icons.len()), ("ocean", 0), "a preset: no disk, no cross");
        // choosing a saved theme: the custom one in its colours, shown as its name, the disk and the cross beside it
        assert!(!ui.options.pick_saved_theme("ocean") && !ui.options.pick_saved_theme("saved/Gone"));
        ui.options.set_flag("theme_random", true);
        assert!(ui.options.pick_saved_theme("saved/Paper"));
        assert_eq!((ui.options.text("theme"), ui.options.text("theme_background"), ui.options.text("theme_accent")), ("custom", "#F5F0E1", "#9A6700"));
        assert!(!ui.options.flag("theme_random"), "a theme chosen is kept");
        let ((values, _, chosen), icons) = line(&ui);
        assert_eq!((values[chosen].as_str(), icons), ("saved/Paper", vec![crate::icons::Icon::Floppy, crate::icons::Icon::Cross]));
        // colours changed by hand: the custom theme again, the disk without the cross
        ui.options.set_text("theme_accent", "#9A6701".into());
        let ((values, _, chosen), icons) = line(&ui);
        assert_eq!((values[chosen].as_str(), icons), ("custom", vec![crate::icons::Icon::Floppy]));
        // a name typed: spaces folded, at most 24 characters, never empty; the same name (case aside) is replaced in place
        assert_eq!(Options::theme_name("  Deep   sea  "), Some("Deep sea".to_string()));
        assert_eq!(Options::theme_name(&"x".repeat(30)).map(|name| name.len()), Some(SAVED_THEME_NAME_MOST));
        assert_eq!(Options::theme_name("   "), None);
        // names compared as the converter compares them (to_lowercase / str.lower): « Straße » and « STRASSE » are two themes
        let mut names = Options::default();
        names.keep_saved_theme("Straße".into(), (0, 0xffffff));
        names.keep_saved_theme("STRASSE".into(), (0, 0xffffff));
        names.keep_saved_theme("night".into(), (0, 0xffffff));
        names.keep_saved_theme("NIGHT".into(), (0, 0xffffff));
        assert_eq!(names.saved_themes.iter().map(|(name, _)| name.as_str()).collect::<Vec<_>>(), ["Straße", "STRASSE", "NIGHT"]);
        ui.options.keep_saved_theme("night".into(), (0x000000, 0xffd700));
        ui.options.keep_saved_theme("Third".into(), (0x2d0a31, 0xff00aa));
        assert_eq!(ui.options.saved_themes.iter().map(|(name, _)| name.as_str()).collect::<Vec<_>>(), ["night", "Paper", "Third"]);
        assert_eq!(ui.options.saved_themes[0].1, (0x000000, 0xffd700));
        // kept as the converter reads them back (gui_common.saved_themes), version 1
        let kept = ui.options.saved_themes_json();
        assert_eq!(kept.get("version").num(), 1.0);
        assert_eq!(crate::theme::custom_pair(kept.get("themes").arr()[2].get("colours")), Some((0x2d0a31, 0xff00aa)));
        // deleting: a theme not shown leaves the colours; the theme shown goes back to Retro-Recomp's own
        ui.options.pick_saved_theme("saved/Paper");
        assert!(!ui.options.delete_saved_theme("Third"));
        assert!(ui.options.delete_saved_theme("PAPER"));
        assert_eq!((ui.options.text("theme"), ui.options.text("theme_background"), ui.options.text("theme_accent")), ("custom", "#232323", "#D4A737"));
        assert_eq!(ui.options.saved_themes.len(), 1);
        ui.options.delete_saved_theme("night");
        assert!(ui.options.theme_groups(&ui.strings).is_empty(), "no heading over nothing");
    }

    #[test]
    fn nothing_leaves_its_column() {
        let root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
        let Ok(mut text) = Text::load(&root.join("assets"), false) else { return };
        let mut ui = Ui::default_for_tests();
        ui.strings.set(HashMap::from([("close_options".to_string(), "Save and close the options".to_string())]));
        ui.options.load(&Json::parse(ANSWER).unwrap(), &ui.strings, "auto");
        ui.options_open = true;
        assert_eq!(ui.options.machine, "ng");
        assert_eq!(ui.options.statuses["ng_bios"], "No BIOS selected.");
        // a choice without a key shows its own words (a core's name), else its value
        let ng = &ui.options.machines[0];
        assert_eq!(ng.options.iter().find(|option| option.name == "ng_core").unwrap().choices,
                   [("beta".to_string(), None, Some("Beta".to_string()))]);
        // a field is looked at once per value, and not while it is typed in
        assert_eq!(ui.options.due_checks(), [("ng_bios".to_string(), String::new())]);
        assert!(ui.options.due_checks().is_empty());
        ui.options.set_text("ng_bios", "/bios".into());
        ui.options.editing = Some(Editing::new("ng_bios".into(), "/bios"));
        assert!(ui.options.due_checks().is_empty());
        ui.options.editing = None;
        assert_eq!(ui.options.due_checks(), [("ng_bios".to_string(), "/bios".to_string())]);
        ui.options.set_text("ng_bios", String::new());
        for (scale, width, height) in [(1.0, 1060, 530), (1.0, 1120, 940), (2.0, 2120, 1060)] {
            let s = Scale(scale);
            let area = Rect::new(s.px(12.0), s.px(140.0), width - 2 * s.px(12.0), height - s.px(170.0));
            let placed = build(&ui, &mut text, s, area);
            assert_eq!(placed.columns.len(), 4);
            // the core is the first thing of the machine's page, above the scan settings, and shown once
            let page = &placed.columns[2].widgets;
            assert!(matches!(&page[0].kind, Kind::Section(title) if title == "option_core"), "{:?}", page[0]);
            assert_eq!(page.iter().filter(|widget| format!("{widget:?}").contains("ng_core")).count(), 1);
            for column in &placed.columns[..3] {
                for widget in &column.widgets {
                    assert!(widget.rect.x >= column.view.x && widget.rect.right() <= column.view.right(), "{widget:?} leaves {:?}", column.view);
                }
            }
            let close = placed.columns[3].widgets.iter().position(|widget| matches!(widget.kind, Kind::Button { act: Act::Close, .. })).unwrap();
            let rect = placed.columns[3].widgets[close].rect;
            assert!(rect.right() <= area.right() && rect.bottom() <= area.bottom());
            assert_eq!(hit(&ui, &placed, rect.x + 2, rect.y + 2), Some(Target::Opt(3, close)));
        }
        let saved = ui.options.to_json();
        assert_eq!(saved.get("ng_bios").str(), "");
        assert!(saved.get("rounded_corners").bool());
    }

    #[test]
    fn sizes() {
        let mut strings = Strings::default();
        strings.set(HashMap::from([("size_megabytes".to_string(), "{value} MB".to_string()),
                                   ("size_gigabytes".to_string(), "{value} GB".to_string())]));
        assert_eq!(size_text(&strings, "en", 0.0), "0 MB");
        assert_eq!(size_text(&strings, "en", 10.0), "1 MB");
        assert_eq!(size_text(&strings, "en", 3.0 * 1_073_741_824.0), "3.0 GB");
        assert_eq!(size_text(&strings, "fr", 1.5 * 1_073_741_824.0), "1,5 GB");
    }
}
