//! The card that adds a program to the front-end's « Other » or changes one (other.rs): its place on the wall as it will be, whose picture is chosen or
//! dropped on the card, the program chosen, its name. It draws itself and says what is asked (`OAct`); it works on a draft the converter keeps, and never holds a
//! path to save. Keys, mouse and gamepad (its directions are the arrows, A is Enter, B is Escape) move one frame from field to field.

use crate::app::Action;
use crate::bundle::Picture;
use crate::form::{Edit, Editing};
use crate::gfx::Rect;
use crate::i18n::Strings;
use crate::icons::Icon;
use crate::json::Json;
use crate::other::OAct;
use crate::overlay::Outcome;
use crate::paint::{Look, Paint, State};
use crate::wall::WAct;
use winit::keyboard::{Key, NamedKey};

/// What the converter does for the card meanwhile.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Doing {
    Nothing,
    Reading,
    Saving,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Place {
    Program,
    Name,
    Picture,
    Cancel,
    Go,
}

/// The rows the frame goes through, up and down; left and right inside one.
const ROWS: [&[Place]; 4] = [&[Place::Program], &[Place::Name], &[Place::Picture], &[Place::Cancel, Place::Go]];

/// What a card holds that is not in the converter's draft: enough to show it again when something else took its place on the screen.
#[derive(Clone)]
pub struct Kept {
    pub draft: f64,
    pub answer: Json,
    pub name: String,
    pub error: String,
    pub doing: Doing,
    focus: Place,
}

impl Kept {
    pub fn card(&self) -> Card {
        let mut card = Card::new(&self.answer);
        (card.name, card.error, card.doing, card.focus) = (self.name.clone(), self.error.clone(), self.doing, self.focus);
        card.editing = Editing::new("other".into(), &card.name);
        card
    }
}

pub struct Card {
    /// The converter's last words on it (`read`).
    answer: Json,
    pub draft: f64,
    /// A program of the list is changed, not one added.
    pub edit: bool,
    pub program: String,
    pub name: String,
    pub error: String,
    pub doing: Doing,
    pub focus: Place,
    /// The picture the player gave, else the program's own icon.
    picture: Picture,
    own_icon: bool,
    editing: Editing,
    hover: Option<Place>,
    /// When it was first drawn (overlay.rs, `Overlay::takes`).
    pub(crate) since: Option<std::time::Instant>,
    pub(crate) frame: Rect,
    pub(crate) rects: Vec<(Place, Rect)>,
}

fn act(what: OAct) -> Outcome {
    Outcome::Stay(Action::Wall(WAct::Other(what)))
}

impl Card {
    /// The card of what the converter answered (ui_bridge_programs.draft_shown).
    pub fn new(answer: &Json) -> Card {
        let name = answer.get("name").str().to_string();
        let edit = !answer.get("key").is_null();
        let mut card = Card { answer: Json::Null, draft: answer.get("draft").num(), edit, program: String::new(), editing: Editing::new("other".into(), &name), name, error: String::new(),
                              doing: Doing::Nothing, focus: Place::Go, picture: Picture::default(), own_icon: true, hover: None, since: None, frame: Rect::default(), rects: Vec::new() };
        card.read(answer);
        card
    }

    /// Another program or another picture; the name typed stays, and follows the program only while it was still its.
    pub fn read(&mut self, answer: &Json) {
        self.answer = answer.clone();
        self.program = answer.get("program").str().into();
        self.own_icon = answer.get("picture").is_null();
        self.picture = Picture::read(answer.get(if self.own_icon { "icon" } else { "picture" }));
        self.error.clear();
    }

    #[cfg(test)]
    pub(crate) fn show(&mut self, image: crate::gfx::Image) {
        self.picture = Picture::of(image);
    }

    pub fn kept(&self) -> Kept {
        Kept { draft: self.draft, answer: self.answer.clone(), name: self.name.clone(), error: self.error.clone(), doing: self.doing, focus: self.focus }
    }

    fn ready(&self) -> bool {
        self.doing == Doing::Nothing && !self.name.trim().is_empty()
    }

    fn usable(&self, place: Place) -> bool {
        match place {
            Place::Cancel => self.doing != Doing::Saving,
            Place::Go => self.ready(),
            _ => self.doing == Doing::Nothing,
        }
    }

    fn press(&self, place: Place) -> Outcome {
        if !self.usable(place) {
            return Outcome::Nothing;
        }
        act(match place {
            Place::Program => OAct::Program,
            Place::Picture => OAct::Picture,
            Place::Cancel => OAct::Close,
            Place::Go | Place::Name => OAct::Save,
        })
    }

    pub fn paste(&mut self, text: &str) {
        if self.doing == Doing::Nothing && self.focus == Place::Name {
            self.editing.insert(&mut self.name, text.lines().next().unwrap_or(""));
            self.error.clear();
        }
    }

    pub fn over_field(&self) -> bool {
        self.hover == Some(Place::Name)
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.rects.iter().find(|(_, rect)| rect.contains(x, y)).map(|(place, _)| *place);
        std::mem::replace(&mut self.hover, found) != found
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.rects.iter().find(|(_, rect)| rect.contains(x, y)).map(|(place, _)| *place) {
            Some(Place::Name) => {
                self.focus = Place::Name;
                act(OAct::PlaceCursor)
            }
            Some(place) => {
                if self.usable(place) {
                    self.focus = place;
                }
                self.press(place)
            }
            // around the card: as Escape
            None if !self.frame.is_empty() && !self.frame.contains(x, y) => self.press(Place::Cancel),
            None => Outcome::Nothing,
        }
    }

    /// The cursor put where the name's field was pressed.
    pub fn place(&mut self, x: i32, text: &mut crate::text::Text, s: crate::paint::Scale, shift: bool, modern: bool) {
        if let Some((_, field)) = self.rects.iter().find(|(place, _)| *place == Place::Name) {
            self.editing.place(&self.name, &self.name, x - field.x - crate::form::field_pad(s, modern), text, crate::paint::body_style(s, modern), shift);
        }
    }

    fn go(&mut self, dx: i32, dy: i32) {
        let row = ROWS.iter().position(|row| row.contains(&self.focus)).unwrap_or(0);
        let column = ROWS[row].iter().position(|place| *place == self.focus).unwrap_or(0);
        let row = (row as i32 + dy).rem_euclid(ROWS.len() as i32) as usize;
        let last = ROWS[row].len() - 1;
        // the last row is entered on its main button
        let column = if dy != 0 { if row == ROWS.len() - 1 { last } else { column.min(last) } } else { (column as i32 + dx).clamp(0, last as i32) as usize };
        self.focus = ROWS[row][column];
    }

    pub fn key(&mut self, key: &Key, typed: Option<&str>, control: bool, shift: bool) -> Outcome {
        match key {
            Key::Named(NamedKey::Escape) => return self.press(Place::Cancel),
            Key::Named(NamedKey::Enter) => return self.press(self.focus),
            Key::Named(NamedKey::ArrowUp) => self.go(0, -1),
            Key::Named(NamedKey::ArrowDown) => self.go(0, 1),
            Key::Named(NamedKey::Tab) => {
                let order = ROWS.concat();
                let at = order.iter().position(|place| *place == self.focus).unwrap_or(0) + if shift { order.len() - 1 } else { 1 };
                self.focus = order[at % order.len()];
            }
            Key::Named(NamedKey::ArrowLeft) if self.focus != Place::Name => self.go(-1, 0),
            Key::Named(NamedKey::ArrowRight) if self.focus != Place::Name => self.go(1, 0),
            Key::Named(NamedKey::Space) if self.focus != Place::Name => return self.press(self.focus),
            _ if self.doing != Doing::Nothing => return Outcome::Nothing,
            _ => {
                // what is typed goes to the name, wherever the frame is
                if self.focus != Place::Name && typed.is_some_and(|typed| !typed.chars().any(char::is_control)) && !control {
                    self.focus = Place::Name;
                }
                if self.focus != Place::Name {
                    return Outcome::Nothing;
                }
                return match self.editing.key(&mut self.name, key, typed, control, shift, false) {
                    Edit::Paste => Outcome::Paste,
                    Edit::Copy(chosen) => act(OAct::Copy(chosen)),
                    Edit::Nothing => Outcome::Nothing,
                    _ => {
                        self.error.clear();
                        Outcome::Redraw
                    }
                };
            }
        }
        Outcome::Redraw
    }

    pub fn paint(&mut self, p: &mut Paint, strings: &Strings, window: (i32, i32)) {
        let pal = p.pal;
        p.veil(window, 110);
        let modern = p.modern();
        self.rects.clear();
        let width = p.px(600.0).min(window.0 - p.px(24.0));
        let pad = p.px(22.0);
        let inner = width - 2 * pad;
        let title = strings.t(if self.edit { "other_edit_title" } else { "other_add_title" });
        let (heading, body, small) = (p.title_style(&title, inner), p.body(), p.small());
        let (line, small_line) = (p.text.line_height(body), p.text.line_height(small));
        let control = line + p.px(12.0);
        let slot = (p.px(150.0), p.px(208.0));
        let tools = p.px(34.0);
        // under the card: what went wrong, else what it is
        let (foot, foot_ink) = if self.error.is_empty() { (strings.t("other_card_note"), pal.muted) } else { (self.error.clone(), pal.error) };
        let mut foot = p.text.wrap(&foot, inner, small);
        let least = foot.len().max(2);
        foot.truncate(4);
        let height = p.px(22.0) + p.text.line_height(heading) + p.px(12.0) + slot.1 + p.px(8.0) + tools + p.px(14.0) + least as i32 * small_line + p.px(12.0)
            + p.px(32.0) + p.px(20.0);
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let x = frame.x + pad;
        let mut y = frame.y + p.px(22.0);
        p.title(&title, x, y, heading);
        y += p.text.line_height(heading) + p.px(12.0);

        // its place on the wall, as it will be
        let place = Rect::new(x, y, slot.0, slot.1);
        let mut free = place.h;                 // the icon keeps clear of the words under it
        if self.own_icon {
            if modern {
                p.boxed(place, 10.0, pal.subtle_border, pal.field);
            } else {
                p.c.fill(place, pal.subtle_border);
                p.c.fill(place.inset(1, 1), pal.background);
            }
            // an image dropped anywhere on the card becomes the picture: said where it goes, and only where files can be dropped
            if !crate::display::drops_off() {
                if modern {
                    p.dashes(place.inset(p.px(6.0), p.px(6.0)), 6.0, pal.border);
                } else {
                    p.c.dashed_frame(place.inset(p.px(5.0), p.px(5.0)), pal.gold, p.px(4.0).max(2));
                }
                let words = p.text.wrap(&strings.t("cover_ask_drop_here"), place.w - p.px(24.0), small);
                let mut wy = place.bottom() - p.px(12.0) - words.len() as i32 * small_line;
                free = wy - place.y + p.px(5.0);
                for words in &words {
                    p.text_centred(Rect::new(place.x, wy, place.w, small_line), words, small, pal.muted);
                    wy += small_line;
                }
            }
        }
        let share = if self.own_icon { crate::wall_decode::ICON_SHARE } else { 1.0 };
        let bound = ((slot.0 as f32 * share) as i32, (slot.1 as f32 * share) as i32);
        if let Some(image) = self.picture.within(bound) {
            p.c.image(image, place.x + (place.w - image.width as i32) / 2, place.y + (free - image.height as i32) / 2);
        } else {
            p.icon(Icon::Picture, pal.disabled, p.px(40.0), false, (place.centre().0, place.y + free / 2));
        }
        let gap = p.px(6.0);
        let rect = Rect::new(place.x, place.bottom() + p.px(8.0), place.w, tools);
        let off = !self.usable(Place::Picture);
        let lit = !off && (self.hover == Some(Place::Picture) || self.focus == Place::Picture);
        p.button_face(rect, Look::Plain, State { hover: lit, disabled: off, keyed: self.hover != Some(Place::Picture), ..State::default() });
        p.text_centred(rect, &strings.t("other_picture"), body, if off { pal.disabled } else if lit { pal.gold } else { pal.text });
        self.rects.push((Place::Picture, rect));

        let tx = place.right() + p.px(22.0);
        let tw = x + inner - tx;
        let mut ty = y;
        p.text.draw(p.c, &strings.t("other_program"), tx, ty, body, pal.muted);
        ty += line + p.px(4.0);
        let button = Rect::new(tx + tw - p.px(36.0), ty, p.px(36.0), control);
        let field = Rect::new(tx, ty, tw - button.w - gap, control);
        let lit = self.usable(Place::Program) && (self.hover == Some(Place::Program) || self.focus == Place::Program);
        let shown = shorten(p, &self.program, field.w - p.px(14.0));
        p.text_field(field, &shown, false, body, State { hover: lit, ..State::default() }, None);
        p.button_face(button, Look::Plain, State { hover: lit, keyed: self.hover != Some(Place::Program), ..State::default() });
        p.icon(Icon::Folder, if lit { pal.gold } else { pal.text }, p.px(20.0), false, button.centre());
        self.rects.push((Place::Program, Rect::new(tx, ty, tw, control)));
        ty += control + p.px(14.0);
        p.text.draw(p.c, &strings.t("bundle_name"), tx, ty, body, pal.muted);
        ty += line + p.px(4.0);
        let field = Rect::new(tx, ty, tw, control);
        let typing = self.focus == Place::Name && self.doing == Doing::Nothing;
        p.text_field(field, &self.name, false, body, State { hover: self.hover == Some(Place::Name), ..State::default() }, typing.then_some(&mut self.editing));
        self.rects.push((Place::Name, field));

        y += slot.1 + p.px(8.0) + tools + p.px(14.0);
        for (index, text) in foot.iter().enumerate() {
            p.text.draw(p.c, text, x, y + index as i32 * small_line, small, foot_ink);
        }
        y += least as i32 * small_line + p.px(12.0);
        let labels = [(Place::Go, strings.t(if self.edit { "other_save" } else { "other_add_go" })), (Place::Cancel, strings.t("knowledge_cancel"))];
        let bw = labels.iter().map(|(_, label)| p.text.width(label, body) + p.px(28.0)).max().unwrap_or(0).max(p.px(110.0));
        let mut right = x + inner;
        for (which, label) in labels {
            let rect = Rect::new(right - bw, y, bw, p.px(32.0));
            let (main, off) = (which == Place::Go, !self.usable(which));
            let lit = self.hover == Some(which) || self.focus == which;
            p.button(rect, &label, if main { Look::Primary } else { Look::Plain }, State { hover: lit, disabled: off, keyed: self.hover != Some(which), ..State::default() }, body);
            if main && self.focus == which && !off {
                p.c.round_frame(rect.inset(-p.px(3.0), -p.px(3.0)), p.px(if modern { 13.0 } else { 6.0 }), p.px(1.0).max(1), pal.gold);
            }
            self.rects.push((which, rect));
            right -= bw + p.px(8.0);
        }
    }
}

/// A path too long loses its middle: its drive and its file stay read.
fn shorten(p: &mut Paint, path: &str, room: i32) -> String {
    let style = p.body();
    if p.text.width(path, style) <= room {
        return path.into();
    }
    let letters: Vec<char> = path.chars().collect();
    let head: String = letters.iter().take(3).collect();
    (4..letters.len()).map(|from| format!("{head}…{}", letters[from..].iter().collect::<String>()))
        .find(|words| p.text.width(words, style) <= room).unwrap_or_else(|| "…".into())
}
