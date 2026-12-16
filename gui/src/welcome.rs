//! The log panel's welcome (gui_welcome): Retro-Recomp's ASCII logo typed in column by column in gold while the log is still
//! empty, a blink, the version line fading in under it, then the developer's message typed in like on a typewriter (or one
//! calm line when the site cannot be reached). English only, in every interface language (the owner's decision).
//!
//! Every picture is a function of the time since the panel first showed: no timer of its own, the window only asks to be
//! drawn again while `animated`. Hidden (Compiled Games or Options in its place) it jumps to its last picture. The first
//! real log line, or a batch's start, takes it away for good (`Log::push`, `Log::clear`). Nothing overflows: the logo's
//! face shrinks to the panel's width (down to a floor, then it is cut), the message wraps, and when the whole is taller than
//! the panel its end stays in view.

use crate::gfx::Rect;
use crate::paint::Paint;
use crate::text::Style;
use crate::theme::mix;
use std::time::Instant;

pub const LOGO: [&str; 6] = [
    r" ____      _                       ____                                ",
    r"|  _ \ ___| |_ _ __ ___           |  _ \ ___  ___ ___  _ __ ___  _ __  ",
    r"| |_) / _ \ __| '__/ _ \   _____  | |_) / _ \/ __/ _ \| '_ ` _ \| '_ \ ",
    r"|  _ <  __/ |_| | | (_) | |_____| |  _ <  __/ (_| (_) | | | | | | |_) |",
    r"|_| \_\___|\__|_|  \___/          |_| \_\___|\___\___/|_| |_| |_| .__/ ",
    r"                                                                |_|    ",
];
pub const PREFIX: &str = "Message from the developer: ";
const OFFLINE: &str = "Not connected to the Internet.";

// The steps of gui_welcome, in seconds: the logo typed in TYPE, a pause, four blinks, the subtitle's five fading steps.
const TYPE: f32 = 0.7;
const PAUSE: f32 = 0.12;
const BLINKS: [f32; 4] = [0.09, 0.09, 0.09, 0.11];
const FADE_STEPS: f32 = 5.0;
const FADE: f32 = 0.045;
const RATE: f32 = 140.0;        // the message's characters a second
const JUMP: f32 = 1.0e6;        // added to the clock to show the last picture at once

fn intro() -> f32 {
    TYPE + PAUSE + BLINKS.iter().sum::<f32>() + FADE_STEPS * FADE
}

#[derive(Clone, Debug, PartialEq)]
pub enum News {
    Message(String),
    Offline,
}

impl News {
    /// Its line in the log once the welcome rests there (model::Log::freeze): the prefix and the message, or the offline line.
    pub fn line(&self) -> String {
        match self {
            News::Message(text) => format!("{PREFIX}{text}"),
            News::Offline => OFFLINE.to_string(),
        }
    }
}

#[derive(Debug)]
pub struct Welcome {
    pub subtitle: String,
    started: Option<Instant>,   // None: waiting for the panel to show
    skip: f32,
    news: Option<News>,
    news_at: Option<f32>,       // when the message starts typing, on the welcome's clock
}

/// What one moment of the welcome shows.
#[derive(Debug, PartialEq)]
pub struct Frame {
    pub columns: usize,         // the logo's columns typed in
    pub logo_lit: bool,         // false: blinked off (drawn in the field's colour)
    pub subtitle: f32,          // 0 hidden, 1 fully faded in
    pub typed: usize,           // the message's characters out
    pub cursor: bool,
    pub moving: bool,
}

impl Welcome {
    pub fn new(subtitle: String) -> Welcome {
        Welcome { subtitle, started: None, skip: 0.0, news: None, news_at: None }
    }

    fn clock(&self, now: Instant) -> Option<f32> {
        self.started.map(|started| now.saturating_duration_since(started).as_secs_f32() + self.skip)
    }

    /// The panel is on screen: start the first time, or (hidden) jump to the last picture.
    pub fn shown(&mut self, visible: bool, now: Instant) {
        if visible {
            if self.started.is_none() {
                self.started = Some(now);
                if self.news.is_some() {
                    self.news_at = Some(intro());
                }
            }
        } else if self.started.is_some() && self.frame(now).moving {
            self.skip += JUMP;
            self.news_at = self.news_at.map(|_| 0.0);
        }
    }

    pub fn news(&self) -> Option<&News> {
        self.news.as_ref()
    }

    /// The site's answer (announcement op): kept once; typed when the intro is over, at once if it already rests.
    pub fn set_news(&mut self, news: Option<News>, now: Instant) {
        if self.news.is_some() {
            return;
        }
        let Some(news) = news else { return };
        self.news = Some(news);
        self.news_at = self.clock(now).map(|clock| clock.max(intro()));
    }

    fn news_chars(&self) -> Vec<(char, bool)> {
        match &self.news {
            Some(News::Message(text)) => PREFIX.chars().map(|c| (c, true)).chain(text.chars().map(|c| (c, false))).collect(),
            Some(News::Offline) => OFFLINE.chars().map(|c| (c, false)).collect(),
            None => Vec::new(),
        }
    }

    pub fn frame(&self, now: Instant) -> Frame {
        let width = LOGO[0].len();
        let Some(t) = self.clock(now) else {
            return Frame { columns: 0, logo_lit: true, subtitle: 0.0, typed: 0, cursor: false, moving: false };
        };
        let columns = ((width as f32 * t / TYPE).ceil() as usize).clamp(1, width);
        let mut logo_lit = true;
        let mut after = t - TYPE - PAUSE;
        if after >= 0.0 {
            for (step, length) in BLINKS.iter().enumerate() {
                if after < *length {
                    logo_lit = step % 2 == 1;
                    break;
                }
                after -= length;
            }
        }
        let fade_from = TYPE + PAUSE + BLINKS.iter().sum::<f32>();
        let subtitle = if t < fade_from { 0.0 } else { (((t - fade_from) / FADE).floor() + 1.0).min(FADE_STEPS) / FADE_STEPS };
        let total = self.news_chars().len();
        let typed = match self.news_at {
            Some(at) if t > at => (((t - at) * RATE).floor() as usize).clamp(1, total.max(1)).min(total),
            _ => 0,
        };
        let typing = self.news_at.is_some() && typed < total;
        Frame { columns, logo_lit, subtitle, typed, cursor: typing, moving: t < intro() || typing }
    }

    pub fn animated(&self, now: Instant) -> bool {
        self.started.is_some() && self.frame(now).moving
    }

    /// Draw the welcome in the log's text area.
    pub fn paint(&self, p: &mut Paint, area: Rect, base: Style, now: Instant) {
        let pal = p.pal;
        let frame = self.frame(now);
        if self.started.is_none() {
            return;
        }
        // the logo's face: the log's, smaller when the panel is narrow (never under 60 %; then it is cut)
        let width = LOGO[0].len() as i32;
        let natural = p.text.width(LOGO[2], base).max(1);
        let style = if natural > area.w { Style::mono((base.px * area.w as f32 / natural as f32).max(base.px * 0.6)) } else { base };
        let line = p.text.line_height(style);
        let base_line = p.text.line_height(base);
        let cell = p.text.width("M", style).max(1);
        let chars = self.news_chars();
        let shown: String = chars.iter().take(frame.typed).map(|(c, _)| *c).collect();
        let room = area.w - p.text.width("M", base);
        let wrapped = if frame.typed > 0 { p.text.wrap(&shown, room, base) } else { Vec::new() };
        let gap = p.px(6.0);
        let news_gap = p.px(8.0);
        // a panel too low for the logo over the whole message goes without the logo: never the lower half of it
        let whole: String = chars.iter().map(|(c, _)| *c).collect();
        let message = |lines: usize| if lines == 0 { 0 } else { news_gap + lines as i32 * base_line };
        let logo_h = LOGO.len() as i32 * line + gap;
        let logo = logo_h + base_line + message(if whole.is_empty() { 0 } else { p.text.wrap(&whole, room, base).len() }) <= area.h;
        let height = if logo { logo_h } else { 0 } + base_line + message(wrapped.len());
        let mut y = area.y - (height - area.h).max(0);
        let logo_colour = if frame.logo_lit { pal.gold } else { pal.field };
        for row in LOGO.iter().filter(|_| logo) {
            let visible: String = row.chars().take(frame.columns).collect();
            p.text.draw(p.c, &visible, area.x, y, style, logo_colour);
            if (frame.columns as i32) < width {
                p.c.fill(Rect::new(area.x + frame.columns as i32 * cell, y, cell, line), pal.selected);
            }
            y += line;
        }
        y += if logo { gap } else { 0 };
        if frame.subtitle > 0.0 {
            p.text.draw(p.c, &self.subtitle, area.x, y, base, mix(pal.field, pal.muted, frame.subtitle));
        }
        y += base_line;
        if wrapped.is_empty() {
            return;
        }
        y += news_gap;
        // the prefix in gold, the rest in the text's colour (the offline line muted), piece by piece across the wrapped lines
        let prefix_len = chars.iter().take(frame.typed).filter(|(_, gold)| *gold).count();
        let mut done = 0usize;
        let mut end = (area.x, y);
        for piece in &wrapped {
            let count = piece.chars().count();
            let gold = prefix_len.saturating_sub(done).min(count);
            let (head, tail): (String, String) = (piece.chars().take(gold).collect(), piece.chars().skip(gold).collect());
            let mut x = area.x + p.text.draw(p.c, &head, area.x, y, base, pal.gold);
            let rest = if matches!(self.news, Some(News::Offline)) { pal.muted } else { pal.text };
            x += p.text.draw(p.c, &tail, x, y, base, rest);
            end = (x, y);
            done += count;
            // the wrap ate the space between two lines
            if done < chars.len() && chars.get(done).is_some_and(|(c, _)| *c == ' ') {
                done += 1;
            }
            y += base_line;
        }
        if frame.cursor {
            p.c.fill(Rect::new(end.0, end.1, p.text.width("M", base), base_line), pal.gold);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::text::Text;
    use std::time::Duration;

    #[test]
    fn every_row_of_the_logo_has_the_same_width_and_every_character_the_same_advance() {
        // the bottom of the « p » was shifted to the left (9 Dec 2026): one row was four characters short
        let lengths: Vec<usize> = LOGO.iter().map(|row| row.chars().count()).collect();
        assert!(lengths.iter().all(|&length| length == lengths[0]), "rows of unequal length: {lengths:?}");
        assert!(LOGO.iter().all(|row| row.is_ascii()), "a character of the logo comes from another face");
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        for size in [10.0, 13.0, 17.5] {
            let style = Style::mono(size);
            let cell = text.width("M", style);
            let mut seen: Vec<char> = LOGO.iter().flat_map(|row| row.chars()).collect();
            seen.sort_unstable();
            seen.dedup();
            for character in seen {
                assert_eq!(text.width(&character.to_string(), style), cell, "{character:?} at {size}");
            }
            let widths: Vec<i32> = LOGO.iter().map(|row| text.width(row, style)).collect();
            assert!(widths.iter().all(|&width| width == widths[0]), "rows of unequal width at {size}: {widths:?}");
        }
    }

    #[test]
    fn the_logo_types_blinks_and_the_subtitle_fades_in() {
        let start = Instant::now();
        let mut welcome = Welcome::new("v1 · Linux — Ready".into());
        assert!(!welcome.animated(start));
        welcome.shown(true, start);
        let at = |seconds: f32| welcome.frame(start + Duration::from_secs_f32(seconds));
        assert!(at(0.1).columns < at(0.5).columns);
        assert_eq!(at(0.75).columns, LOGO[0].len());
        assert!(at(0.75).logo_lit);
        assert!(!at(TYPE + PAUSE + 0.01).logo_lit);
        assert!(at(TYPE + PAUSE + 0.1).logo_lit);
        assert_eq!(at(1.0).subtitle, 0.0);
        assert_eq!(at(intro() + 0.01).subtitle, 1.0);
        assert!(!at(intro() + 0.01).moving);
    }

    #[test]
    fn the_message_types_after_the_intro_then_the_cursor_goes() {
        let start = Instant::now();
        let mut welcome = Welcome::new(String::new());
        welcome.shown(true, start);
        welcome.set_news(Some(News::Message("Hello".into())), start);
        let at = |seconds: f32| welcome.frame(start + Duration::from_secs_f32(seconds));
        assert_eq!(at(1.0).typed, 0);
        let midway = at(intro() + 0.1);
        assert!(midway.typed > 0 && midway.cursor && midway.moving);
        let end = at(intro() + 2.0);
        assert_eq!(end.typed, PREFIX.len() + 5);
        assert!(!end.cursor && !end.moving);
    }

    #[test]
    fn hidden_it_jumps_to_its_last_picture() {
        let start = Instant::now();
        let mut welcome = Welcome::new(String::new());
        welcome.shown(false, start);
        assert!(!welcome.animated(start));        // waits for the panel
        welcome.shown(true, start);
        welcome.set_news(Some(News::Offline), start);
        welcome.shown(false, start + Duration::from_millis(100));
        let frame = welcome.frame(start + Duration::from_millis(100));
        assert_eq!(frame.typed, OFFLINE.len());
        assert!(!frame.moving && frame.subtitle == 1.0);
    }

    #[test]
    fn news_arriving_at_rest_types_at_once() {
        let start = Instant::now();
        let mut welcome = Welcome::new(String::new());
        welcome.shown(true, start);
        let later = start + Duration::from_secs(5);
        welcome.set_news(Some(News::Offline), later);
        assert_eq!(welcome.frame(later).typed, 0);
        assert!(welcome.frame(later + Duration::from_millis(50)).typed > 0);
        assert!(welcome.animated(later + Duration::from_millis(50)));
    }
}
