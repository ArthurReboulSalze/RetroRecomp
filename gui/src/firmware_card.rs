//! « A free BIOS for your Neo Geo games »: asked once, before a line that converts Neo Geo games again, of a player who has a BIOS of
//! their own (Arthur, 26 December 2026). NeoFree BIOS is the gold button. Closing the card is no answer: this conversion keeps the
//! player's BIOS and the question comes back another time.
//!
//! The picture stands on its own dark ground at the left, whatever the theme: its letters are white.

use crate::app::Action;
use crate::gfx::{Image, Rect};
use crate::overlay::Choice;
use crate::paint::{Look, Paint, State};

/// The logo's own ground (NeoFree BIOS, the original blue and white one).
const GROUND: u32 = 0x070c18;
const WIDTH: f32 = 620.0;
const PLATE: f32 = 196.0;
const LOGO: f32 = 148.0;

pub struct FirmwareCard {
    pub title: String,
    pub message: String,
    /// What becomes of the scores and the memory cards; empty: nothing to say.
    pub saves: String,
    pub buttons: Vec<Choice>,
    pub escape: Action,
    pub focus: usize,
    pub hover: Option<usize>,
    /// The logo cut to its letters, larger than it is ever drawn.
    pub logo: Image,
    /// The logo at the size last drawn.
    fitted: Image,
    button_rects: Vec<Rect>,
    pub frame: Rect,
}

impl FirmwareCard {
    pub fn new(title: String, message: String, saves: String, buttons: Vec<Choice>, escape: Action, logo: Image) -> FirmwareCard {
        let focus = buttons.iter().position(|choice| choice.primary).unwrap_or(0);
        FirmwareCard { title, message, saves, buttons, escape, focus, hover: None, logo, fitted: Image::default(), button_rects: Vec::new(),
                       frame: Rect::default() }
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        let pal = p.pal;
        p.c.fill_alpha(Rect::new(0, 0, window.0, window.1), 0x000000, 110);
        let width = p.px(WIDTH).min(window.0 - p.px(24.0));
        let plate = p.px(PLATE).min(width / 3);
        let (pad_x, pad_y) = (p.px(20.0), p.px(18.0));
        let inner = width - plate - 2 * pad_x;
        let (title_style, body, small) = (p.bold(9.0), p.ui(10.0), p.ui(9.0));
        let (title_line, line, small_line) = (p.text.line_height(title_style), p.text.line_height(body), p.text.line_height(small));
        let title = p.text.wrap(&self.title.to_uppercase(), inner, title_style);
        let message = p.text.wrap(&self.message, inner, body);
        let saves = if self.saves.is_empty() { Vec::new() } else { p.text.wrap(&self.saves, inner, small) };
        let button_h = p.px(30.0);
        let height = pad_y + title.len() as i32 * title_line + p.px(10.0) + message.len() as i32 * line
            + if saves.is_empty() { 0 } else { p.px(10.0) + saves.len() as i32 * small_line } + p.px(20.0) + button_h + pad_y;
        let height = height.max(p.px(176.0)).min(window.1 - p.px(8.0));
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        let under = p.c.corners_under(frame, p.px(crate::paint::CARD_RADIUS));
        p.c.fill(frame, pal.background);
        // the logo, on its ground
        let ground = Rect::new(frame.x, frame.y, plate, frame.h);
        p.c.fill(ground, GROUND);
        let logo_w = p.px(LOGO).min(plate - p.px(24.0));
        let logo_h = (logo_w as f64 * self.logo.height as f64 / self.logo.width.max(1) as f64).round() as i32;
        if logo_w > 0 && logo_h > 0 {
            if (self.fitted.width, self.fitted.height) != (logo_w as usize, logo_h as usize) {
                self.fitted = crate::png::resize(&self.logo, logo_w as usize, logo_h as usize);
            }
            p.c.image(&self.fitted, ground.x + (ground.w - logo_w) / 2, ground.y + (ground.h - logo_h) / 2);
        }
        // the words
        let x = frame.x + plate + pad_x;
        let mut y = frame.y + pad_y;
        for (lines, style, step, ink, gap) in [(&title, title_style, title_line, pal.gold, 10.0), (&message, body, line, pal.text, 10.0),
                                               (&saves, small, small_line, pal.muted, 0.0)] {
            for text in lines {
                p.text.draw(p.c, text, x, y, style, ink);
                y += step;
            }
            y += p.px(gap);
        }
        // the buttons, against the right edge, as wide as each other
        let count = self.buttons.len().max(1) as i32;
        let widest = self.buttons.iter().map(|choice| p.text.width(&choice.label, small) + p.px(28.0)).max().unwrap_or(0).max(p.px(90.0));
        let w = widest.min((inner - (count - 1) * p.px(8.0)) / count);
        let left = frame.right() - pad_x - count * w - (count - 1) * p.px(8.0);
        self.button_rects = (0..count).map(|index| Rect::new(left + index * (w + p.px(8.0)), frame.bottom() - pad_y - button_h, w, button_h)).collect();
        for (index, (choice, rect)) in self.buttons.iter().zip(&self.button_rects).enumerate() {
            let state = State { hover: self.hover == Some(index), ..State::default() };
            p.button_face(*rect, if choice.primary { Look::Primary } else { Look::Plain }, state);
            p.text_centred(*rect, &choice.label, small, if choice.primary { pal.gold_text } else { pal.text });
        }
        p.close_card(frame, pal.gold, &under);
    }
}
