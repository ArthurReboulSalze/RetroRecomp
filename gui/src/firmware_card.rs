//! The look of a dialog with a picture: the question about the Neo Geo's BIOS (firmware_app.rs; Arthur, 26 December 2026). It is a
//! `Dialog` in everything else (its keys, the mouse, the gamepad). The picture stands on its own dark ground at the left, whatever the
//! theme: its letters are white.

use crate::gfx::{Image, Rect};
use crate::overlay::Dialog;
use crate::paint::{Look, Paint, State};

/// The logo's own ground (NeoFree BIOS, the original blue and white one).
const GROUND: u32 = 0x070c18;
const WIDTH: f32 = 620.0;
const PLATE: f32 = 196.0;
const LOGO: f32 = 148.0;

#[derive(Default)]
pub struct Plate {
    /// The logo cut to its letters, larger than it is ever drawn (assets/neofree-bios-logo.png).
    pub logo: Image,
    /// What is said under the message, in small: a paragraph each.
    pub notes: Vec<String>,
    /// The logo at the size last drawn.
    fitted: Image,
    /// The height the words ask for: more than the card's, and some would be cut (the tests).
    pub wanted: i32,
}

impl Plate {
    pub fn new(logo: Image, notes: Vec<String>) -> Plate {
        Plate { logo, notes, ..Plate::default() }
    }

    pub fn paint(&mut self, dialog: &mut Dialog, p: &mut Paint, window: (i32, i32)) {
        let pal = p.pal;
        p.c.fill_alpha(Rect::new(0, 0, window.0, window.1), 0x000000, 110);
        let width = p.px(WIDTH).min(window.0 - p.px(24.0));
        let plate = p.px(PLATE).min(width / 3);
        let (pad_x, pad_y) = (p.px(20.0), p.px(18.0));
        let inner = width - plate - 2 * pad_x;
        let (title_style, body, small) = (p.bold(9.0), p.ui(10.0), p.ui(9.0));
        // the words: each paragraph's lines, its style, its colour and the room above it
        let mut words = vec![(p.text.wrap(&dialog.title.to_uppercase(), inner, title_style), title_style, pal.gold, 0),
                             (p.text.wrap(&dialog.message, inner, body), body, pal.text, p.px(10.0))];
        for (index, note) in self.notes.iter().enumerate() {
            words.push((p.text.wrap(note, inner, small), small, pal.muted, p.px(if index == 0 { 10.0 } else { 6.0 })));
        }
        let button_h = p.px(30.0);
        let told: i32 = words.iter().map(|(lines, style, _, above)| above + lines.len() as i32 * p.text.line_height(*style)).sum();
        self.wanted = (2 * pad_y + told + p.px(20.0) + button_h).max(p.px(176.0));
        let height = self.wanted.min(window.1 - p.px(8.0));
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        dialog.frame = frame;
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
        let x = frame.x + plate + pad_x;
        let mut y = frame.y + pad_y;
        for (lines, style, ink, above) in &words {
            y += above;
            for text in lines {
                p.text.draw(p.c, text, x, y, *style, *ink);
                y += p.text.line_height(*style);
            }
        }
        // the buttons, against the right edge, as wide as each other
        let (count, gap) = (dialog.choices.len().max(1) as i32, p.px(8.0));
        let widest = dialog.choices.iter().map(|choice| p.text.width(&choice.label, small) + p.px(28.0)).max().unwrap_or(0).max(p.px(90.0));
        let w = widest.min((inner - (count - 1) * gap) / count);
        let left = frame.right() - pad_x - count * w - (count - 1) * gap;
        dialog.rects = (0..count).map(|index| Rect::new(left + index * (w + gap), frame.bottom() - pad_y - button_h, w, button_h)).collect();
        for (index, (choice, rect)) in dialog.choices.iter().zip(&dialog.rects).enumerate() {
            let state = State { hover: dialog.hover == Some(index) || dialog.focus == index, ..State::default() };
            p.button_face(*rect, if choice.primary { Look::Primary } else { Look::Plain }, state);
            p.text_centred(*rect, &choice.label, small, if choice.primary { pal.gold_text } else { pal.text });
        }
        p.close_card(frame, pal.gold, &under);
    }
}
