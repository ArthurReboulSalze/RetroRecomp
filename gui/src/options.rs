//! Options, in place of the queue and its panel: the list of its parts on the left, the panel of the one chosen on the right
//! (Arthur, 23 December 2026). `Options` holds what the page shows (its values, the machines' pages, the statuses of its
//! tasks); options_page.rs turns it into two lists of placed widgets, the panel's and the ones that stay; `paint` and `hit`
//! use them. The values are saved by the converter (ui_bridge_options.py) when the page closes.

use crate::app::Ui;
use crate::form::Editing;
use crate::gfx::Rect;
use crate::icons::Icon;
use crate::i18n::{Arg, Strings};
use crate::json::Json;
use crate::modern::kit;
use crate::paint::{Look, Paint, State};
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
    /// Its tooltip in whole words, where a key alone cannot say it (a core's, with the names in it); else `hint`.
    pub tip: Option<String>,
    pub folder: bool,
    pub check: bool,
    pub title_is_label: bool,
    pub patterns: Vec<String>,
    /// A choice's values and, for each, the key of its words when it has some, else its own words (a core's name) when it has some.
    pub choices: Vec<(String, Option<String>, Option<String>)>,
    /// Shown first on its machine's page, in a section of its own (the machine's core).
    pub top: bool,
    /// Shown only while another option of the page has this value: (its name, the value). The Neo Geo's BIOS file, for a player's own.
    pub when: Option<(String, String)>,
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
    /// The first start's panels again (first_start.rs), once Options is saved and closed.
    Setup,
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

/// A part of the page: a line of its list, and the panel it opens.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Part {
    #[default]
    General,
    Firmware,
    Conversion,
    Appearance,
    BoxArt,
    Machines,
    DiskSpace,
    Account,
}

impl Part {
    pub const ALL: [Part; 8] = [Part::General, Part::Firmware, Part::Conversion, Part::Appearance, Part::BoxArt, Part::Machines, Part::DiskSpace, Part::Account];

    /// The key of its name in the list.
    pub fn name(self) -> &'static str {
        if self == Part::Account { "options_account_short" } else { self.title() }
    }

    /// The key of its panel's title.
    pub fn title(self) -> &'static str {
        match self {
            Part::General => "options_general",
            Part::Firmware => "options_firmware",
            Part::Conversion => "options_conversion",
            Part::Appearance => "options_appearance",
            Part::BoxArt => "options_boxart",
            Part::Machines => "options_machines",
            Part::DiskSpace => "options_disk_space",
            Part::Account => "options_account",
        }
    }

    fn icon(self) -> Icon {
        match self {
            Part::General => Icon::Sliders,
            Part::Firmware => Icon::Chip,
            Part::Conversion => Icon::Swap,
            Part::Appearance => Icon::Palette,
            Part::BoxArt => Icon::Picture,
            Part::Machines => Icon::Machine,
            Part::DiskSpace => Icon::Drive,
            Part::Account => Icon::Person,
        }
    }
}

/// The two lists of widgets of `Placed::columns`: the panel's, which scroll, and the ones that stay (the parts, the panel's
/// heading, Close).
pub const PANEL: usize = 0;
pub const STAYS: usize = 1;

/// The Options value of the corners' strength (0 square to 100 pills; gfx::corner_radius).
pub const CORNERS: &str = "corner_strength";
/// The one of the window's style (theme::WindowStyle).
pub const STYLE: &str = "window_style";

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
    /// A line of the parts' list.
    Part { part: Part, name: String },
    /// The panel's title.
    Title(String),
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

/// The page placed: the parts' list, the panel and the height of its heading, then their widgets (`PANEL`, `STAYS`).
#[derive(Clone, Debug, Default)]
pub struct Placed {
    pub list: Rect,
    pub panel: Rect,
    pub heading_h: i32,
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
    /// The part shown, the last one again when the page is opened again, and how far its panel is scrolled.
    pub part: Part,
    pub scroll: i32,
    /// The parts' list has the keyboard (Tab, then Up and Down).
    pub list_focus: bool,
    /// The queue's machine when the page was last opened (`land`).
    queue_machine: String,
    pub editing: Option<Editing>,
    pub picking: Option<Pick>,
    /// The slider that has the keyboard (its key): arrows, Home, End, Page Up and Down move it.
    pub sliding: Option<String>,
}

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
                    tip: entry.get("tip").opt_str().map(str::to_string),
                    folder: entry.get("folder").bool(), check: entry.get("check").bool(),
                    title_is_label: entry.get("title").str() == "label", patterns: texts(entry.get("patterns")), top: entry.get("top").bool(),
                    when: match entry.get("when").arr() { [name, value] => Some((name.str().to_string(), value.str().to_string())), _ => None },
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
        self.scroll = 0;
        self.editing = None;
        self.picking = None;
    }

    /// Another part shown, from its top; what was being typed or slid is left.
    pub fn show(&mut self, part: Part) {
        if self.part != part {
            (self.part, self.scroll) = (part, 0);
            (self.editing, self.sliding) = (None, None);
        }
    }

    /// Where the page opens: the machine chosen in the queue since the last time, else the part shown last.
    pub fn land(&mut self, system_mode: &str) {
        self.list_focus = false;
        let before = std::mem::replace(&mut self.queue_machine, system_mode.to_string());
        if before != system_mode && self.machine == system_mode {
            self.show(Part::Machines);
        }
    }

    /// The part, and the machine when it is one's, of the first number out of its range or the empty games folder: what a save
    /// refuses with one sentence for all (ui_bridge_options.op_save_options) may stand in a part that is not shown.
    pub fn refused(&self) -> Option<(Part, Option<String>)> {
        let out = |key: &str, least: i64, most: i64, may_be_empty: bool| {
            let text = self.text(key).trim();
            !(may_be_empty && text.is_empty()) && !text.parse::<i64>().is_ok_and(|value| (least..=most).contains(&value))
        };
        if self.flag("custom_output") && self.text("output").trim().is_empty() {
            return Some((Part::General, None));
        }
        if out("frames", 1, 10000, false) {
            return Some((Part::Conversion, None));
        }
        let machine = self.machines.iter().filter(|machine| machine.scan).find(|machine| {
            [("scan_passes", 10), ("scan_frames", 10000), ("console_jobs", self.max_jobs as i64)].iter()
                .any(|(key, most)| out(&format!("{key}/{}", machine.id), 1, *most, true))
        });
        machine.map(|machine| (Part::Machines, Some(machine.id.clone())))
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

// --- painting and hitting ----------------------------------------------------------------------------------------------

pub fn paint(ui: &mut Ui, placed: &Placed, p: &mut Paint) {
    let pal = p.pal;
    let style = crate::paint::body_style(p.s, p.modern());
    let modern = p.modern();
    let rule = Rect::new(placed.panel.x + p.px(18.0), placed.panel.y + placed.heading_h - 1, placed.panel.w - p.px(36.0), 1);
    if modern {
        // the parts and the panel stand on the page itself, a thin line between them: its groups are the only frames (no frame inside a frame)
        let t = p.tones();
        let beside = Rect::new(placed.panel.x - p.px(5.0), placed.panel.y + p.px(8.0), kit::hair(p.s), placed.panel.h - p.px(16.0));
        p.shaded(beside, true, &[(0.0, t.line, 0), (0.15, t.line, 255), (0.85, t.line, 255), (1.0, t.line, 0)]);
        p.shaded(Rect { h: kit::hair(p.s), ..rule }, false, &[(0.0, t.accent, 255), (0.3, t.line, 255), (1.0, t.line, 0)]);
    } else {
        p.card(placed.list, pal.subtle_border, pal.panel);
        p.card(placed.panel, pal.subtle_border, pal.background);
        p.c.fill(rule, pal.subtle_border);
    }
    for (number, column) in placed.columns.iter().enumerate() {
        let scrolling = number == PANEL;
        let scroll = if scrolling { ui.options.scroll } else { 0 };
        let clip = if scrolling { column.view } else { Rect::new(0, 0, i32::MAX / 2, i32::MAX / 2) };
        let saved = p.c.clip;
        p.c.clip = saved.intersect(clip);
        // sections first: the controls are drawn over their frames
        for widget in column.widgets.iter().filter(|widget| matches!(widget.kind, Kind::Section(_))) {
            let rect = Rect::new(widget.rect.x, widget.rect.y - scroll, widget.rect.w, widget.rect.h);
            let Kind::Section(title) = &widget.kind else { continue };
            let title_style = crate::text::Style { bold: true, ..style };
            let half = p.text.line_height(title_style) / 2;
            let frame = Rect::new(rect.x, rect.y + half, rect.w, rect.h - half);
            let words = p.text.elide(title, rect.w - p.px(24.0), title_style);
            let w = p.text.width(&words, title_style);
            if modern {
                // no frame round a group (its fields have theirs: never a frame inside a frame): its title, and a thin line that fades after it
                let t = p.tones();
                let from = rect.x + p.px(12.0) + w + p.px(10.0);
                p.shaded(Rect::new(from, frame.y, (rect.right() - from).max(0), kit::hair(p.s)), false, &[(0.0, t.line_strong, 255), (1.0, t.line, 0)]);
                p.text.draw(p.c, &words, rect.x + p.px(12.0), rect.y, title_style, t.accent);
                continue;
            }
            p.c.round_frame(frame, p.px(4.0), 1, pal.subtle_border);
            p.c.fill(Rect::new(rect.x + p.px(8.0), rect.y, w + p.px(8.0), half * 2), pal.background);
            let ink = p.title_ink();
            p.text.draw(p.c, &words, rect.x + p.px(12.0), rect.y, title_style, ink);
        }
        for (index, widget) in column.widgets.iter().enumerate() {
            let rect = Rect::new(widget.rect.x, widget.rect.y - scroll, widget.rect.w, widget.rect.h);
            if rect.bottom() < p.c.clip.y || rect.y > p.c.clip.bottom() {
                continue;
            }
            let target = Target::Opt(number, index);
            let state = State { hover: ui.hover == Some(target), pressed: ui.pressed == Some(target) && ui.hover == Some(target),
                                disabled: !widget.enabled, keyed: false };
            match &widget.kind {
                Kind::Section(_) => {}
                Kind::Part { part, name } => {
                    let shown = ui.options.part == *part;
                    let radius = p.px(if modern { kit::FIELD } else { 4.0 });
                    if modern && (shown || state.hover) {
                        // as a line of the side bar: its ground, and the accent's mark at its edge
                        p.c.round_rect(rect, radius, if shown { pal.button } else { p.tones().bar_lit });
                    } else if shown || state.hover {
                        p.c.round_rect(rect, radius, if shown { pal.selected } else { pal.hover });
                    }
                    if shown {
                        // the mark of the part shown, clear of the corners however round they are
                        let mark = Rect::new(rect.x + p.px(4.0), rect.y + rect.h / 4, p.px(3.0), rect.h - rect.h / 4 * 2);
                        p.c.round_rect(mark, if modern { p.px(1.5) } else { 0 }, pal.gold);
                    }
                    if shown && ui.options.list_focus {
                        p.c.round_frame(rect, radius, p.px(1.0).max(1), pal.gold);
                    }
                    let start = rect.x + p.px(crate::options_page::PART_TEXT);
                    let ink = if shown || state.hover && !modern { pal.gold } else { pal.muted };
                    p.icon(part.icon(), ink, p.px(if modern { 20.0 } else { 24.0 }), false, (rect.x + p.px(26.0), rect.y + rect.h / 2));
                    let words = if shown { crate::text::Style { bold: true, ..style } } else { style };
                    p.text_left(Rect::new(start, rect.y, rect.right() - start - p.px(6.0), rect.h), name, words, pal.text);
                }
                Kind::Title(title) => {
                    let style = p.bold(crate::options_page::TITLE);
                    let ink = p.title_ink();
                    p.text_left(rect, title, style, ink);
                }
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
                // the one bright button of the page: what ends it
                Kind::Button { act: Act::Close, label } if modern => {
                    let bold = crate::text::Style { bold: true, ..style };
                    p.button(rect, label, Look::Primary, state, bold);
                }
                Kind::Button { label, .. } => {
                    p.button_face(rect, Look::Plain, state);
                    p.text_centred(rect.inset(p.px(6.0), 0), label, style, if widget.enabled { pal.text } else { pal.disabled });
                }
                Kind::Icon { icon, .. } => {
                    p.button_face(rect, Look::Plain, state);
                    let ink = if !widget.enabled { pal.disabled } else if modern { pal.muted } else { pal.gold };
                    p.icon(*icon, ink, p.px(18.0), false, rect.centre());
                }
                Kind::Swatch { key } => {
                    let colour = crate::theme::parse_colour(ui.options.text(key));
                    let radius = p.px(if modern { 6.0 } else { 4.0 });
                    p.c.round_rect(rect, radius, colour.unwrap_or(pal.field));
                    p.c.round_frame(rect, radius, 1, pal.border);
                }
                Kind::Spinner => {
                    let radius = (rect.h as f32 / 2.0 - p.px(5.0) as f32).max(3.0);
                    p.spinner(rect.centre(), radius, ui.spin, pal.gold);
                }
            }
        }
        if modern && scrolling && column.scrolls {
            // no frame ends the view: what goes on above or under it dissolves
            let ground = p.tones().page;
            if scroll > 0 {
                p.dissolved(column.view, true, ground);
            }
            if scroll + column.view.h < column.content {
                p.dissolved(column.view, false, ground);
            }
        }
        p.c.clip = saved;
        if scrolling && column.scrolls {
            p.scrollbar(column.bar, scroll as f32, column.view.h as f32, column.content as f32, ui.hover == Some(Target::OptBar));
        }
    }
}

pub fn hit(ui: &Ui, placed: &Placed, x: i32, y: i32) -> Option<Target> {
    for (number, column) in placed.columns.iter().enumerate().rev() {
        let scrolling = number == PANEL;
        if scrolling && !column.view.contains(x, y) {
            continue;
        }
        if scrolling && column.scrolls && column.bar.contains(x, y) {
            return Some(Target::OptBar);
        }
        let scroll = if scrolling { ui.options.scroll } else { 0 };
        for (index, widget) in column.widgets.iter().enumerate() {
            if matches!(widget.kind, Kind::Section(_) | Kind::Title(_)) {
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
            return Some(Target::OptPanel);
        }
    }
    None
}

/// The panel not scrolled past its end (it can have grown shorter).
pub fn clamp_scrolls(options: &mut Options, layout: &crate::view::Layout) {
    if let Some(placed) = &layout.options {
        options.scroll = options.scroll.clamp(0, most_scroll(&placed.columns[PANEL]));
    }
}

/// The most a column can be scrolled.
pub fn most_scroll(column: &Column) -> i32 {
    (column.content - column.view.h).max(0)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::options_page::build;
    use crate::text::Text;
    use crate::paint::Scale;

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
            {"kind":"action","name":"pack","label":"pack","label_key":false,"hint":"","choices":[]}]},
            {"id":"snes","tab":"options_snes","note":"","scan":true,"options":[]},
            {"id":"scummvm","tab":"options_scummvm","note":"","scan":false,"options":[
            {"kind":"flag","name":"own","label":"own","label_key":false,"hint":"","choices":[]}]}]}"#;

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
        ui.options.show(Part::Appearance);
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
    fn nothing_leaves_the_panel_and_its_heading_stays() {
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
            for part in Part::ALL {
                ui.options.show(part);
                let machines = if part == Part::Machines { ui.options.machines.iter().map(|machine| machine.id.clone()).collect() } else { vec!["ng".to_string()] };
                for machine in machines {
                    ui.options.machine = machine;
                    let placed = build(&ui, &mut text, s, area);
                    let panel = &placed.columns[PANEL];
                    assert!(!panel.widgets.is_empty(), "{part:?}");
                    for widget in &panel.widgets {
                        assert!(widget.rect.x >= panel.view.x && widget.rect.right() <= panel.view.right(), "{widget:?} leaves {:?}", panel.view);
                    }
                    for widget in placed.columns[STAYS].widgets.iter().filter(|widget| matches!(widget.kind, Kind::Part { .. })) {
                        assert!(widget.rect.y >= placed.list.y && widget.rect.bottom() <= placed.list.bottom() && widget.rect.right() <= placed.list.right());
                    }
                    assert!(panel.view.y >= placed.panel.y + placed.heading_h && panel.view.bottom() <= placed.panel.bottom());
                }
            }
            ui.options.machine = "ng".into();
            ui.options.show(Part::Machines);
            let placed = build(&ui, &mut text, s, area);
            // the core is the first thing of the machine's page, above the scan settings, and shown once
            let page = &placed.columns[PANEL].widgets;
            assert!(matches!(&page[0].kind, Kind::Section(title) if title == "option_core"), "{:?}", page[0]);
            assert_eq!(page.iter().filter(|widget| format!("{widget:?}").contains("ng_core")).count(), 1);
            let close = placed.columns[STAYS].widgets.iter().position(|widget| matches!(widget.kind, Kind::Button { act: Act::Close, .. })).unwrap();
            let rect = placed.columns[STAYS].widgets[close].rect;
            assert!(rect.right() <= area.right() && rect.bottom() <= area.bottom());
            assert_eq!(hit(&ui, &placed, rect.x + 2, rect.y + 2), Some(Target::Opt(STAYS, close)));
        }
        let saved = ui.options.to_json();
        assert_eq!(saved.get("ng_bios").str(), "");
        assert!(saved.get("rounded_corners").bool());
    }

    /// Every control of the page of 1.15.6 (three columns), by the part it is in now: each is in exactly one, and there is no other.
    /// The whole list, for each of the 39 machines, was compared control by control with the former page's (23 December 2026).
    #[test]
    fn every_option_is_in_exactly_one_part() {
        const PLACES: [(Part, &str); 8] = [
            (Part::General, "custom_output output BrowseOutput RomFolders write_gamelist WriteGamelist folder_icons Language internet_warning show_tips
                load_roms_at_start restore_queue_at_start use_shared_base startup_update_check beta_channel Setup start_front_end start_front_end_fullscreen
                front_end_menu pad_light"),
            (Part::Firmware, "FirmwareSearch"),
            (Part::Conversion, "overwrite force low_priority_conversions compress_games passes frames jobs"),
            (Part::Appearance, "window_style theme SaveTheme theme_background PickColour(theme_background) theme_accent PickColour(theme_accent) theme_random
                corner_strength log_timestamps"),
            (Part::BoxArt, "use_cover icon_tags machine_icon_always online_cover cover_box_3d ask_missing_cover Provider cover/igdb/client_id
                cover/igdb/client_secret CoverLink(igdb)"),
            (Part::Machines, "Machine ng_core scan_level/ng scan_passes/ng scan_frames/ng console_jobs/ng ng_bios Browse(ng_bios,file) Browse(ng_bios,folder)
                CheckFirmware(ng_bios) ram Action(ng,pack) rom_paths/ng Browse(rom_paths/ng,folder) Default(rom_paths/ng) feedback_paths/ng
                Browse(feedback_paths/ng,folder) Default(feedback_paths/ng) FeedbackImport(ng)"),
            (Part::DiskSpace, "FreeDisk RemoveTools ClearDiscoveries object_store object_store_gb ClearStore box_art_cache_mb ClearBoxArt"),
            (Part::Account, "AccountSign AccountSite AccountShop AccountItems send_after_batch"),
        ];
        let root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
        let Ok(mut text) = Text::load(&root.join("assets"), false) else { return };
        let mut ui = Ui::default_for_tests();
        ui.options.load(&Json::parse(ANSWER).unwrap(), &ui.strings, "auto");
        ui.options.account = (true, Some("player@example.org".into()));
        ui.options.coins = Some(1);
        ui.options.set_text("theme", crate::theme::CUSTOM.into());
        for (part, wanted) in PLACES {
            ui.options.show(part);
            let placed = build(&ui, &mut text, Scale(1.0), Rect::new(12, 140, 1096, 770));
            let mut found: Vec<String> = placed.columns.iter().flat_map(|column| &column.widgets).filter_map(|widget| Some(match &widget.kind {
                Kind::Check { key, .. } | Kind::Field { key, .. } | Kind::Number { key, .. } | Kind::Slider { key, .. } => key.clone(),
                Kind::Choice { pick: Pick::Value(key, _), .. } => key.clone(),
                Kind::Choice { pick, .. } => format!("{pick:?}"),
                Kind::Button { act: Act::Close, .. } => return None,        // it stays, whatever the part
                Kind::Button { act: Act::Browse { key, folder }, .. } => format!("Browse({key},{})", if *folder { "folder" } else { "file" }),
                Kind::Button { act, .. } | Kind::Icon { act, .. } => format!("{act:?}").replace(['"', ' '], ""),
                _ => return None,
            })).collect();
            let mut wanted: Vec<&str> = wanted.split_whitespace().collect();
            found.sort();
            wanted.sort();
            assert_eq!(found, wanted, "{part:?}");
        }
        // « Moderne » has its own corners: the slider is not there, and what it said is saved all the same
        ui.options.show(Part::Appearance);
        ui.options.set_text(CORNERS, "70".into());
        for (style, shown) in [("modern", false), ("classic", true)] {
            ui.options.set_text(STYLE, style.into());
            let placed = build(&ui, &mut text, Scale(1.0), Rect::new(12, 140, 1096, 770));
            let has = |wanted: &str| placed.columns[PANEL].widgets.iter().any(|widget| matches!(&widget.kind, Kind::Slider { key, .. } | Kind::Check { key, .. } if key == wanted));
            assert_eq!((has(CORNERS), has("log_timestamps")), (shown, true), "{style}");
            let saved = ui.options.to_json();
            assert_eq!((saved.get(CORNERS).str(), saved.get(STYLE).str()), ("70", style));
        }
        let mut all: Vec<&str> = PLACES.iter().flat_map(|(_, keys)| keys.split_whitespace()).collect();
        let count = all.len();
        all.sort();
        all.dedup();
        assert_eq!(all.len(), count, "an option in two parts");
    }

    #[test]
    fn the_page_opens_where_it_was_left_or_on_the_machine_just_chosen() {
        let mut ui = Ui::default_for_tests();
        let answer = Json::parse(ANSWER).unwrap();
        let open = |ui: &mut Ui, mode: &str| {
            ui.options.load(&answer, &ui.strings, mode);
            ui.options.land(mode);
            ui.options.part
        };
        assert_eq!(open(&mut ui, "auto"), Part::General);
        ui.options.show(Part::BoxArt);
        assert_eq!(open(&mut ui, "auto"), Part::BoxArt, "the part shown last");
        assert_eq!(open(&mut ui, "ng"), Part::Machines, "a machine chosen in the queue since: its page");
        ui.options.show(Part::Account);
        assert_eq!(open(&mut ui, "ng"), Part::Account, "the same machine still chosen: the part shown last");
        assert_eq!(open(&mut ui, "nowhere"), Part::Account, "a machine without a page");
        // what a save refuses is shown, wherever it stands
        assert_eq!(ui.options.refused(), None);
        ui.options.set_text("scan_frames/ng", "0".into());
        assert_eq!(ui.options.refused(), Some((Part::Machines, Some("ng".into()))));
        ui.options.set_text("frames", String::new());
        assert_eq!(ui.options.refused(), Some((Part::Conversion, None)));
        ui.options.set_flag("custom_output", true);
        ui.options.set_text("output", " ".into());
        assert_eq!(ui.options.refused(), Some((Part::General, None)));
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
