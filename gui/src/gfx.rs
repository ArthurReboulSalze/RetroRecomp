//! Drawing into the window's pixel buffer (0x00RRGGBB per pixel): rectangles, rounded rectangles and discs with
//! antialiased edges, pictures (premultiplied ARGB) and glyph coverage masks, all inside a clip rectangle.

use crate::theme::Rgb;

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

impl Rect {
    pub const fn new(x: i32, y: i32, w: i32, h: i32) -> Rect {
        Rect { x, y, w, h }
    }
    pub fn right(&self) -> i32 {
        self.x + self.w
    }
    pub fn bottom(&self) -> i32 {
        self.y + self.h
    }
    pub fn contains(&self, x: i32, y: i32) -> bool {
        x >= self.x && y >= self.y && x < self.right() && y < self.bottom()
    }
    pub fn intersect(&self, other: Rect) -> Rect {
        let (x, y) = (self.x.max(other.x), self.y.max(other.y));
        let (r, b) = (self.right().min(other.right()), self.bottom().min(other.bottom()));
        Rect::new(x, y, (r - x).max(0), (b - y).max(0))
    }
    pub fn inset(&self, dx: i32, dy: i32) -> Rect {
        Rect::new(self.x + dx, self.y + dy, (self.w - 2 * dx).max(0), (self.h - 2 * dy).max(0))
    }
    pub fn is_empty(&self) -> bool {
        self.w <= 0 || self.h <= 0
    }
    pub fn centre(&self) -> (i32, i32) {
        (self.x + self.w / 2, self.y + self.h / 2)
    }
}

/// A picture, premultiplied ARGB (0xAARRGGBB).
#[derive(Clone, Debug, Default)]
pub struct Image {
    pub width: usize,
    pub height: usize,
    pub pixels: Vec<u32>,
}

#[inline]
fn blend(dst: u32, colour: Rgb, alpha: u32) -> u32 {
    if alpha >= 255 {
        return colour;
    }
    if alpha == 0 {
        return dst;
    }
    let inverse = 255 - alpha;
    let channel = |shift: u32| {
        let value = ((colour >> shift) & 0xff) * alpha + ((dst >> shift) & 0xff) * inverse;
        ((value + 128 + ((value + 128) >> 8)) >> 8) << shift
    };
    channel(16) | channel(8) | channel(0)
}

#[inline]
fn blend_premultiplied(dst: u32, source: u32) -> u32 {
    let alpha = source >> 24;
    if alpha == 255 {
        return source & 0xffffff;
    }
    if alpha == 0 {
        return dst;
    }
    let inverse = 255 - alpha;
    let channel = |shift: u32| {
        let below = ((dst >> shift) & 0xff) * inverse;
        let value = ((source >> shift) & 0xff) + ((below + 128 + ((below + 128) >> 8)) >> 8);
        value.min(255) << shift
    };
    channel(16) | channel(8) | channel(0)
}

pub struct Canvas<'a> {
    pub pixels: &'a mut [u32],
    pub width: i32,
    pub clip: Rect,
    /// Options › « Corners » (Arthur, 17 December 2026): how round every rounded shape is, CORNERS_SQUARE (square) to
    /// CORNERS_PILL (each radius as large as the shape allows: pills), CORNERS_USUAL the radius each drawer asks.
    pub corners: u8,
    /// The window is in « Moderne » (modern.rs): the pieces every page shares (paint.rs, form.rs, overlay.rs) wear that style.
    pub modern: bool,
    /// « Moderne »: how far the line under the pointer has grown, 0 to 1 (kit.rs, `lit_line`); 1 when nothing moves.
    pub lit: f32,
}

/// What `Canvas::corners_under` kept: each pixel's place, its colour and the share of it that shows again.
pub struct Under(Vec<(usize, Rgb, u32)>);

pub const CORNERS_SQUARE: u8 = 0;
pub const CORNERS_USUAL: u8 = 25;
pub const CORNERS_PILL: u8 = 100;

/// The radius a drawer asks for `rect`, at the player's strength: scaled down to square under CORNERS_USUAL; over it, grown by
/// a part of what is left to half the shape's shorter side (d = half − r): all of it for a long shape (a button: a pill), at most
/// CORNERS_SQUARISH of it for a square one (very round corners, never a disc), and never more than CORNERS_GROWTH pixels (a large
/// panel stays a rounded rectangle, not an arc). The growth depends on d alone, which a frame's fill drawn one pixel in with a
/// radius one less shares with its edge: the edge stays one pixel wide at every strength (Arthur, 17 December 2026: at the most
/// the tool buttons' fill covered their round edge). A shape drawn square on purpose (0) stays square.
pub fn corner_radius(radius: i32, rect: Rect, corners: u8) -> i32 {
    let half = (rect.w.min(rect.h) / 2).max(0);
    let asked = radius.min(half).max(0);
    if asked == 0 {
        return 0;
    }
    let corners = i32::from(corners.min(CORNERS_PILL));
    let usual = i32::from(CORNERS_USUAL);
    if corners <= usual {
        return (asked * corners + usual / 2) / usual;
    }
    let strength = (corners - usual) as f32 / (i32::from(CORNERS_PILL) - usual) as f32;
    // how long the shape is: 0 for a square, 1 from twice as long as wide
    let long = (rect.w.max(rect.h) as f32 / rect.w.min(rect.h).max(1) as f32 - 1.0).clamp(0.0, 1.0);
    let left = (half - asked) as f32;
    let growth = (left * (CORNERS_SQUARISH + (1.0 - CORNERS_SQUARISH) * long)).min(CORNERS_GROWTH);
    asked + (strength * growth).round() as i32
}

/// The share of what is left to a disc a square shape takes at CORNERS_PILL.
const CORNERS_SQUARISH: f32 = 0.4;
/// The most a radius grows, in pixels.
const CORNERS_GROWTH: f32 = 24.0;

impl<'a> Canvas<'a> {
    pub fn new(pixels: &'a mut [u32], width: i32, height: i32) -> Canvas<'a> {
        debug_assert!(pixels.len() >= (width * height) as usize);
        Canvas { pixels, width, clip: Rect::new(0, 0, width, height), corners: CORNERS_USUAL, modern: false, lit: 1.0 }
    }

    /// Run `draw` with the clip narrowed to `rect`, then put the clip back.
    pub fn clipped(&mut self, rect: Rect, draw: impl FnOnce(&mut Canvas)) {
        let saved = self.clip;
        self.clip = saved.intersect(rect);
        if !self.clip.is_empty() {
            draw(self);
        }
        self.clip = saved;
    }

    #[inline]
    pub fn blend_pixel(&mut self, x: i32, y: i32, colour: Rgb, alpha: u32) {
        if self.clip.contains(x, y) {
            let index = (y * self.width + x) as usize;
            self.pixels[index] = blend(self.pixels[index], colour, alpha);
        }
    }

    pub fn fill(&mut self, rect: Rect, colour: Rgb) {
        let area = rect.intersect(self.clip);
        if area.is_empty() {
            return;
        }
        for y in area.y..area.bottom() {
            let start = (y * self.width + area.x) as usize;
            self.pixels[start..start + area.w as usize].fill(colour);
        }
    }

    pub fn fill_alpha(&mut self, rect: Rect, colour: Rgb, alpha: u32) {
        let area = rect.intersect(self.clip);
        for y in area.y..area.bottom() {
            for x in area.x..area.right() {
                let index = (y * self.width + x) as usize;
                self.pixels[index] = blend(self.pixels[index], colour, alpha);
            }
        }
    }

    /// A one-pixel-wide frame of `width` px inside `rect`.
    pub fn frame(&mut self, rect: Rect, colour: Rgb, width: i32) {
        self.fill(Rect::new(rect.x, rect.y, rect.w, width), colour);
        self.fill(Rect::new(rect.x, rect.bottom() - width, rect.w, width), colour);
        self.fill(Rect::new(rect.x, rect.y + width, width, rect.h - 2 * width), colour);
        self.fill(Rect::new(rect.right() - width, rect.y + width, width, rect.h - 2 * width), colour);
    }

    /// A dashed one-pixel frame (dashes and gaps of `dash` px).
    pub fn dashed_frame(&mut self, rect: Rect, colour: Rgb, dash: i32) {
        let on = |i: i32| (i / dash) % 2 == 0;
        for x in 0..rect.w {
            if on(x) {
                self.blend_pixel(rect.x + x, rect.y, colour, 255);
                self.blend_pixel(rect.x + x, rect.bottom() - 1, colour, 255);
            }
        }
        for y in 0..rect.h {
            if on(y) {
                self.blend_pixel(rect.x, rect.y + y, colour, 255);
                self.blend_pixel(rect.right() - 1, rect.y + y, colour, 255);
            }
        }
    }

    /// The coverage (0..=1) of the pixel (x, y) by a rounded rectangle with outer corner `radius`.
    fn rounded_coverage(rect: Rect, radius: f32, x: i32, y: i32) -> f32 {
        let (px, py) = (x as f32 + 0.5, y as f32 + 0.5);
        let (left, top) = (rect.x as f32 + radius, rect.y as f32 + radius);
        let (right, bottom) = (rect.right() as f32 - radius, rect.bottom() as f32 - radius);
        let dx = if px < left { left - px } else if px > right { px - right } else { 0.0 };
        let dy = if py < top { top - py } else if py > bottom { py - bottom } else { 0.0 };
        if dx == 0.0 || dy == 0.0 {
            return 1.0;
        }
        (radius - (dx * dx + dy * dy).sqrt() + 0.5).clamp(0.0, 1.0)
    }

    pub fn round_rect(&mut self, rect: Rect, radius: i32, colour: Rgb) {
        let radius = corner_radius(radius, rect, self.corners);
        if radius == 0 {
            self.fill(rect, colour);
            return;
        }
        // the middle band, then the corner rows with their coverage
        self.fill(Rect::new(rect.x, rect.y + radius, rect.w, rect.h - 2 * radius), colour);
        for row in (0..radius).chain(rect.h - radius..rect.h) {
            let y = rect.y + row;
            self.fill(Rect::new(rect.x + radius, y, rect.w - 2 * radius, 1), colour);
            for column in (0..radius).chain(rect.w - radius..rect.w) {
                let x = rect.x + column;
                self.blend_pixel(x, y, colour, (Self::rounded_coverage(rect, radius as f32, x, y) * 255.0) as u32);
            }
        }
    }

    /// The pixels of `rect`'s four corners as they are now, for `round_off`: none when its corners are square.
    pub fn corners_under(&self, rect: Rect, radius: i32) -> Under {
        let radius = corner_radius(radius, rect, self.corners);
        let mut kept = Vec::new();
        let area = rect.intersect(Rect::new(0, 0, self.width, self.pixels.len() as i32 / self.width.max(1)));
        for y in (area.y..area.bottom()).filter(|y| radius > 0 && (*y < rect.y + radius || *y >= rect.bottom() - radius)) {
            for x in (area.x..area.right()).filter(|x| *x < rect.x + radius || *x >= rect.right() - radius) {
                let cover = Self::rounded_coverage(rect, radius as f32, x, y);
                if cover < 1.0 {
                    let index = (y * self.width + x) as usize;
                    kept.push((index, self.pixels[index], ((1.0 - cover) * 255.0) as u32));
                }
            }
        }
        Under(kept)
    }

    /// Put back what was under the corners of a shape drawn square since (a card its contents fill to the edges).
    pub fn round_off(&mut self, under: &Under) {
        for (index, pixel, share) in &under.0 {
            self.pixels[*index] = blend(self.pixels[*index], *pixel, *share);
        }
    }

    /// A rounded frame `width` px thick inside `rect`.
    pub fn round_frame(&mut self, rect: Rect, radius: i32, width: i32, colour: Rgb) {
        let radius = corner_radius(radius, rect, self.corners);
        if radius == 0 {
            self.frame(rect, colour, width);
            return;
        }
        let inner = rect.inset(width, width);
        let inner_radius = (radius - width).max(0) as f32;
        let area = rect.intersect(self.clip);
        let band = radius.max(width);
        for y in area.y..area.bottom() {
            let near_edge = y < rect.y + band || y >= rect.bottom() - band;
            for x in area.x..area.right() {
                if !near_edge && x >= rect.x + band && x < rect.right() - band {
                    continue;
                }
                let outer = Self::rounded_coverage(rect, radius as f32, x, y);
                let hole = if !inner.contains(x, y) {
                    0.0
                } else if inner_radius > 0.0 {
                    Self::rounded_coverage(inner, inner_radius, x, y)
                } else {
                    1.0
                };
                let cover = (outer - hole).clamp(0.0, 1.0);
                if cover > 0.0 {
                    let index = (y * self.width + x) as usize;
                    self.pixels[index] = blend(self.pixels[index], colour, (cover * 255.0) as u32);
                }
            }
        }
    }

    pub fn disc(&mut self, cx: f32, cy: f32, radius: f32, colour: Rgb) {
        let area = Rect::new((cx - radius - 1.0) as i32, (cy - radius - 1.0) as i32, (radius * 2.0 + 3.0) as i32,
                             (radius * 2.0 + 3.0) as i32);
        for y in area.y..area.bottom() {
            for x in area.x..area.right() {
                let distance = ((x as f32 + 0.5 - cx).powi(2) + (y as f32 + 0.5 - cy).powi(2)).sqrt();
                let cover = (radius - distance + 0.5).clamp(0.0, 1.0);
                if cover > 0.0 {
                    self.blend_pixel(x, y, colour, (cover * 255.0) as u32);
                }
            }
        }
    }

    pub fn ring(&mut self, cx: f32, cy: f32, radius: f32, width: f32, colour: Rgb) {
        let area = Rect::new((cx - radius - 1.0) as i32, (cy - radius - 1.0) as i32, (radius * 2.0 + 3.0) as i32,
                             (radius * 2.0 + 3.0) as i32);
        for y in area.y..area.bottom() {
            for x in area.x..area.right() {
                let distance = ((x as f32 + 0.5 - cx).powi(2) + (y as f32 + 0.5 - cy).powi(2)).sqrt();
                let cover = (radius - distance + 0.5).clamp(0.0, 1.0) - (radius - width - distance + 0.5).clamp(0.0, 1.0);
                if cover > 0.0 {
                    self.blend_pixel(x, y, colour, (cover * 255.0) as u32);
                }
            }
        }
    }

    /// An antialiased line `width` px thick (for small marks: chevrons, the spinner, ticks).
    pub fn line(&mut self, from: (f32, f32), to: (f32, f32), width: f32, colour: Rgb) {
        let (min_x, max_x) = (from.0.min(to.0) - width, from.0.max(to.0) + width);
        let (min_y, max_y) = (from.1.min(to.1) - width, from.1.max(to.1) + width);
        let (dx, dy) = (to.0 - from.0, to.1 - from.1);
        let length2 = (dx * dx + dy * dy).max(1e-6);
        for y in min_y.floor() as i32..=max_y.ceil() as i32 {
            for x in min_x.floor() as i32..=max_x.ceil() as i32 {
                let (px, py) = (x as f32 + 0.5, y as f32 + 0.5);
                let t = (((px - from.0) * dx + (py - from.1) * dy) / length2).clamp(0.0, 1.0);
                let distance = ((px - from.0 - t * dx).powi(2) + (py - from.1 - t * dy).powi(2)).sqrt();
                let cover = (width / 2.0 - distance + 0.5).clamp(0.0, 1.0);
                if cover > 0.0 {
                    self.blend_pixel(x, y, colour, (cover * 255.0) as u32);
                }
            }
        }
    }

    pub fn image(&mut self, image: &Image, x: i32, y: i32) {
        let target = Rect::new(x, y, image.width as i32, image.height as i32).intersect(self.clip);
        for row in target.y..target.bottom() {
            let source_row = ((row - y) as usize) * image.width;
            let dst_row = (row * self.width) as usize;
            for column in target.x..target.right() {
                let source = image.pixels[source_row + (column - x) as usize];
                let index = dst_row + column as usize;
                self.pixels[index] = blend_premultiplied(self.pixels[index], source);
            }
        }
    }

    /// `image` drawn at `width` x `height` from (x, y), each pixel the nearest of the picture's (a stand-in while the picture of
    /// that size is made: the front-end's covers after a change of size).
    pub fn image_scaled(&mut self, image: &Image, x: i32, y: i32, width: i32, height: i32) {
        if image.width == 0 || image.height == 0 || width <= 0 || height <= 0 {
            return;
        }
        let target = Rect::new(x, y, width, height).intersect(self.clip);
        for row in target.y..target.bottom() {
            let source_row = (((row - y) as usize * image.height) / height as usize).min(image.height - 1) * image.width;
            let dst_row = (row * self.width) as usize;
            for column in target.x..target.right() {
                let source = image.pixels[source_row + (((column - x) as usize * image.width) / width as usize).min(image.width - 1)];
                let index = dst_row + column as usize;
                self.pixels[index] = blend_premultiplied(self.pixels[index], source);
            }
        }
    }

    /// A coverage mask (one byte per pixel) in `colour`.
    pub fn mask(&mut self, mask: &[u8], width: usize, height: usize, x: i32, y: i32, colour: Rgb) {
        let target = Rect::new(x, y, width as i32, height as i32).intersect(self.clip);
        for row in target.y..target.bottom() {
            let source_row = ((row - y) as usize) * width;
            let dst_row = (row * self.width) as usize;
            for column in target.x..target.right() {
                let alpha = mask[source_row + (column - x) as usize] as u32;
                if alpha > 0 {
                    let index = dst_row + column as usize;
                    self.pixels[index] = blend(self.pixels[index], colour, alpha);
                }
            }
        }
    }
}

/// A picture of `colour` everywhere, its alpha taken from `image` (a pictogram drawn once, shown in another colour).
pub fn tinted(image: &Image, colour: Rgb) -> Image {
    let pixels = image.pixels.iter().map(|&pixel| {
        let alpha = pixel >> 24;
        let channel = |shift: u32| ((((colour >> shift) & 0xff) * alpha + 127) / 255) << shift;
        (alpha << 24) | channel(16) | channel(8) | channel(0)
    }).collect();
    Image { width: image.width, height: image.height, pixels }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Options › « Corners » (Arthur, 17 December 2026): square at 0, each drawer's own radius at the usual strength, at the most a
    /// pill for a long shape and very round corners, never a disc, for a square one; a shape drawn square on purpose stays square.
    #[test]
    fn the_corners_go_from_square_to_pills() {
        let button = Rect::new(0, 0, 120, 30);
        let tile = Rect::new(0, 0, 96, 96);
        assert_eq!(corner_radius(6, button, CORNERS_SQUARE), 0);
        assert_eq!(corner_radius(6, button, CORNERS_USUAL), 6);
        assert_eq!(corner_radius(6, button, CORNERS_PILL), 15, "a pill: half its height");
        assert_eq!(corner_radius(6, tile, CORNERS_PILL), 23, "very round, far from a disc (48)");
        assert_eq!(corner_radius(4, Rect::new(0, 0, 320, 700), CORNERS_PILL), 28, "a large panel: a rounded rectangle, not an arc");
        assert!(corner_radius(6, button, 60) > 6 && corner_radius(6, button, 60) < 15);
        assert_eq!(corner_radius(6, button, 12), 3);
        assert_eq!(corner_radius(0, button, CORNERS_PILL), 0, "square on purpose");
        assert_eq!(corner_radius(40, button, CORNERS_USUAL), 15, "never past half the shorter side");
        // a frame drawn as its edge, then its fill one pixel in with a radius one less: its edge stays one pixel wide at every
        // strength (Arthur, 17 December 2026: the tool buttons' round fill covered their edge at the most)
        for shape in [Rect::new(0, 0, 30, 30), Rect::new(0, 0, 120, 30), Rect::new(0, 0, 44, 30), Rect::new(0, 0, 96, 96), Rect::new(0, 0, 320, 700)] {
            for strength in (0..=CORNERS_PILL).step_by(5) {
                let outer = corner_radius(4, shape, strength);
                let inner = corner_radius(3, shape.inset(1, 1), strength);
                assert!((outer - 1 - inner).abs() <= 1, "{shape:?} at {strength}: {outer} then {inner}");
            }
        }
        let mut pixels = vec![0u32; 120 * 30];
        let mut canvas = Canvas::new(&mut pixels, 120, 30);
        canvas.corners = CORNERS_PILL;
        canvas.round_rect(button, 6, 0xffffff);
        assert_eq!(canvas.pixels[0], 0, "a pill's corner stays empty");
        assert_eq!(canvas.pixels[15 * 120 + 60], 0xffffff);
    }

    #[test]
    fn blending_and_clipping() {
        let mut pixels = vec![0u32; 16 * 16];
        let mut canvas = Canvas::new(&mut pixels, 16, 16);
        canvas.clipped(Rect::new(0, 0, 8, 16), |c| c.fill(Rect::new(4, 4, 8, 8), 0xffffff));
        assert_eq!(pixels[4 * 16 + 7], 0xffffff);
        assert_eq!(pixels[4 * 16 + 8], 0);
        assert_eq!(blend(0, 0xffffff, 128), 0x808080);
        let mut pixels = vec![0u32; 20 * 20];
        let mut canvas = Canvas::new(&mut pixels, 20, 20);
        canvas.round_rect(Rect::new(0, 0, 20, 20), 6, 0xffffff);
        assert_eq!(pixels[0], 0, "the corner is cut");
        assert_eq!(pixels[10 * 20], 0xffffff);
    }

    /// A card filled to its edges, cut as a rounded one: the window shows again past its corners, and square corners change nothing.
    #[test]
    fn a_card_filled_to_its_edges_is_rounded_off() {
        for (corners, outside) in [(CORNERS_SQUARE, 0xffffff), (CORNERS_USUAL, 0x123456), (CORNERS_PILL, 0x123456)] {
            let mut pixels = vec![0x123456u32; 60 * 40];
            let mut canvas = Canvas::new(&mut pixels, 60, 40);
            canvas.corners = corners;
            let card = Rect::new(5, 5, 50, 30);
            let under = canvas.corners_under(card, 8);
            canvas.fill(card, 0xffffff);
            canvas.round_off(&under);
            assert_eq!(canvas.pixels[5 * 60 + 5], outside, "the corner at {corners}");
            assert_eq!(canvas.pixels[34 * 60 + 54], outside, "the opposite corner at {corners}");
            assert_eq!(canvas.pixels[20 * 60 + 30], 0xffffff, "the middle");
            assert_eq!(canvas.pixels[5 * 60 + 30], 0xffffff, "the middle of an edge");
        }
    }

    /// `round_rect` fills whole rows where it can (30 December 2026: a wall of covers is hundreds of rounded shapes a frame). What it draws is what the
    /// plain way below drew, one pixel after the other: every size, radius, strength of the corners and clip, on a ground that shows a pixel drawn twice.
    #[test]
    fn a_rounded_shape_is_the_one_drawn_pixel_by_pixel() {
        const SIDE: i32 = 48;
        fn plain(pixels: &mut [u32], clip: Rect, rect: Rect, radius: i32, colour: Rgb) {
            for y in rect.y..rect.bottom() {
                for x in rect.x..rect.right() {
                    if !clip.contains(x, y) || !Rect::new(0, 0, SIDE, SIDE).contains(x, y) {
                        continue;
                    }
                    let (column, row) = (x - rect.x, y - rect.y);
                    let corner = (column < radius || column >= rect.w - radius) && (row < radius || row >= rect.h - radius);
                    let cover = if corner { Canvas::rounded_coverage(rect, radius as f32, x, y) } else { 1.0 };
                    let at = (y * SIDE + x) as usize;
                    pixels[at] = blend(pixels[at], colour, (cover * 255.0) as u32);
                }
            }
        }
        let ground: Vec<u32> = (0..(SIDE * SIDE) as u32).map(|at| at.wrapping_mul(0x9e3779b1) & 0xffffff).collect();
        let sizes = [(0, 0), (0, 20), (20, 0), (-6, 12), (12, -6), (-3, -3), (1, 1), (2, 9), (9, 2), (7, 7), (24, 24), (25, 13), (13, 38), (40, 31), (60, 20)];
        let clips = [Rect::new(0, 0, SIDE, SIDE), Rect::new(0, 0, 9, 9), Rect::new(6, 7, 11, 30), Rect::new(20, 20, 9, 9), Rect::new(0, 12, SIDE, 1), Rect::new(10, 10, 0, 0)];
        let mut count = 0;
        for (w, h) in sizes {
            for (x, y) in [(4, 5), (-7, -4), (30, 33), (60, 10)] {
                for radius in [-2, 0, 1, 2, 3, 6, 10, 19, 100] {
                    for (clip, corners) in clips.into_iter().flat_map(|clip| [CORNERS_SQUARE, CORNERS_USUAL, 60, CORNERS_PILL].map(|corners| (clip, corners))) {
                        let rect = Rect::new(x, y, w, h);
                        let (mut wanted, mut found) = (ground.clone(), ground.clone());
                        plain(&mut wanted, clip, rect, corner_radius(radius, rect, corners), 0xe0a030);
                        let mut canvas = Canvas::new(&mut found, SIDE, SIDE);
                        canvas.corners = corners;
                        canvas.clipped(clip, |c| c.round_rect(rect, radius, 0xe0a030));
                        assert!(wanted == found, "{rect:?}, radius {radius}, corners {corners}, in {clip:?}");
                        count += 1;
                    }
                }
            }
        }
        assert_eq!(count, 15 * 4 * 9 * 24);
    }
}
