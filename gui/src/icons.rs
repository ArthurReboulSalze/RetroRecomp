//! The window's pictograms, our own drawings (the designs of retrorecomp/gui_icons.py): each drawn at the size it is shown,
//! in the colour asked, by the rasteriser (raster.rs), and kept in a cache.

use crate::gfx::Image;
use crate::raster::{Fill, Pic};
use crate::theme::Rgb;
use std::collections::HashMap;

const CORNER: f64 = 2.5;
const BADGE: Rgb = 0xe5484d;

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Icon {
    // the main pictures of a row, each with its own design size
    AddRoms,
    // the toolbars' pictograms, 24 px designs
    Folder,
    /// The ROM folders sheet: the folder of « Open folder » with ROM written on it.
    RomFolder,
    AddRomFolder,
    Clear,
    NewPaths,
    Options,
    Info,
    Help,
    Download,
    Report,
    BookIn,
    Stop,
    Pause,
    Resume,
    RetryFailed,
    // Compiled Games' toolbar: Play (the hollow play triangle of its hero button), Scan games, Add a games folder
    Play,
    Refresh,
    AddExeFolder,
    // a favourite (16 px designs: the star of the list, lit or outlined)
    Star,
    StarOutline,
    // the front-end's search (16 px design)
    Loupe,
    // pictures at their own size
    Gamepad,
    // the header band's four tiles and its radio sign (band.rs)
    TileRecomp,
    /// Its cartridge alone: the panel's Convert.
    RecompOne,
    TilePlay,
    TileFrontEnd,
    TileMulti,
    Antenna,
    /// « My phone » over its switch, the radio sign's twin, and the card's own.
    Phone,
    BigPhone,
    // a game's signs in both lists: made for the PC, for Android, and an Android version older than its game
    SmallScreen,
    SmallPhone,
    OldPhone,
    // Options › Appearance: save the custom theme's colours under a name, and delete a theme saved so (24 px designs)
    Floppy,
    Cross,
    /// The language and the window's style, in the first start's panels.
    Globe,
    Window,
    // the parts of Options (24 px designs)
    Sliders,
    Chip,
    Swap,
    Palette,
    Picture,
    Machine,
    Drive,
    Person,
}

impl Icon {
    /// The design's width and height in design pixels.
    pub fn design(self) -> (f64, f64) {
        match self {
            Icon::Gamepad => (50.0, 32.0),
            Icon::Star | Icon::StarOutline | Icon::Loupe => (16.0, 16.0),
            Icon::TileRecomp | Icon::RecompOne | Icon::TilePlay | Icon::TileFrontEnd | Icon::TileMulti | Icon::Antenna | Icon::Phone | Icon::BigPhone | Icon::SmallScreen | Icon::SmallPhone | Icon::OldPhone => crate::band::design(self),
            _ => (24.0, 24.0),
        }
    }
}

#[derive(Default)]
pub struct Icons {
    cache: HashMap<(Icon, Rgb, u32, bool), Image>,
    /// « Moderne »'s thin-line pictures (modern/pictures.rs), by size and whether their outline is filled.
    thin: HashMap<(crate::modern::pictures::Thin, usize, bool), Vec<u8>>,
}

impl Icons {
    pub fn thin(&mut self, icon: crate::modern::pictures::Thin, side: usize, whole: bool) -> &[u8] {
        self.thin.entry((icon, side, whole)).or_insert_with(|| crate::modern::pictures::mask(icon, side, whole))
    }

    /// `icon` in `colour`, `size` real pixels wide (its height follows its design), with the red notification dot when
    /// `badge`.
    pub fn get(&mut self, icon: Icon, colour: Rgb, size: u32, badge: bool) -> &Image {
        self.cache.entry((icon, colour, size, badge)).or_insert_with(|| draw(icon, colour, size, badge))
    }
}

fn draw(icon: Icon, colour: Rgb, size: u32, badge: bool) -> Image {
    let (width, height) = icon.design();
    let scale = size as f64 / width;
    let real_height = (height * scale).round().max(1.0) as usize;
    let mut p = Pic::new(size.max(1) as usize, real_height, colour, scale);
    match icon {
        Icon::AddRoms => add_roms(&mut p),
        Icon::Folder => folder(&mut p),
        Icon::RomFolder => {
            folder(&mut p);
            for (row, line) in ["111.111.1...1", "1.1.1.1.11.11", "11..1.1.1.1.1", "1.1.1.1.1...1", "1.1.111.1...1"].iter().enumerate() {
                for (column, _) in line.bytes().enumerate().filter(|(_, cell)| *cell == b'1') {
                    let (x, y) = (5.5 + column as f64, 11.5 + row as f64);
                    p.rect(x, y, x + 1.0, y + 1.0, 0.0, Fill::Ink);
                }
            }
        }
        Icon::AddRomFolder => {
            folder_with_plus(&mut p);
            p.polygon(&[(7.0, 10.0), (13.0, 10.0), (15.0, 12.0), (15.0, 17.0), (7.0, 17.0)], &[0.5], Fill::Ink);
            p.rect(9.0, 13.0, 13.0, 15.0, 0.0, Fill::Erase);
        }
        Icon::Clear => {
            p.rect(2.0, 3.0, 22.0, 5.0, 0.0, Fill::Ink);
            p.rect(2.0, 8.0, 17.0, 10.0, 0.0, Fill::Ink);
            p.rect(2.0, 13.0, 12.0, 15.0, 0.0, Fill::Ink);
            p.rect(2.0, 18.0, 12.0, 20.0, 0.0, Fill::Ink);
            p.line(14.75, 13.25, 21.25, 19.75, 2.0, 1);
            p.line(21.25, 13.25, 14.75, 19.75, 2.0, 1);
        }
        Icon::NewPaths => {
            p.polygon(&[(5.0, 1.5), (8.5, 5.0), (1.5, 5.0)], &[], Fill::Ink);
            p.path(&[(5.0, 5.0), (5.0, 12.0), (9.0, 16.0), (9.0, 22.0)], 2.0, 0, true);
            p.path(&[(9.0, 16.0), (13.0, 12.0), (18.0, 12.0)], 2.0, 0, true);
            p.polygon(&[(18.0, 8.5), (21.5, 12.0), (18.0, 15.5)], &[], Fill::Ink);
            p.rect(18.0, 16.0, 20.0, 22.0, 0.0, Fill::Ink);
            p.rect(16.0, 18.0, 22.0, 20.0, 0.0, Fill::Ink);
        }
        Icon::Floppy => {
            // a 3.5" disk: its cut corner, the metal shutter with its window, the label
            p.polygon(&[(3.0, 3.0), (18.0, 3.0), (21.0, 6.0), (21.0, 21.0), (3.0, 21.0)], &[1.0, 0.0, 0.0, 1.0, 1.0], Fill::Ink);
            p.rect(7.0, 3.0, 17.0, 9.0, 0.0, Fill::Erase);
            p.rect(8.0, 4.0, 16.0, 8.0, 0.0, Fill::Ink);
            p.rect(12.0, 4.5, 14.5, 7.5, 0.0, Fill::Erase);
            p.rect(6.0, 12.0, 18.0, 19.0, 0.0, Fill::Erase);
            p.rect(8.0, 14.0, 16.0, 15.0, 0.0, Fill::Ink);
            p.rect(8.0, 16.5, 14.0, 17.5, 0.0, Fill::Ink);
        }
        Icon::Globe => {
            p.ring(12.0, 12.0, 10.0, 2.0, None, Fill::Ink);
            p.ring(12.0, 12.0, 4.5, 1.8, Some(10.0), Fill::Ink);
            p.rect(3.0, 7.2, 21.0, 8.8, 0.0, Fill::Ink);
            p.rect(3.0, 15.2, 21.0, 16.8, 0.0, Fill::Ink);
        }
        Icon::Cross => {
            p.line(6.0, 6.0, 18.0, 18.0, 2.5, 1);
            p.line(18.0, 6.0, 6.0, 18.0, 2.5, 1);
        }
        // the parts of Options, after the sheet of designs of 23 December 2026, kept to what still reads at 20 pixels: strokes of
        // 2 units on whole units, so that they fall on whole pixels at 100, 150 and 200 %
        Icon::Sliders => {
            for (y, x) in [(5.0, 8.0), (12.0, 16.0), (19.0, 10.0)] {
                p.rect(2.0, y - 1.0, 22.0, y + 1.0, 0.0, Fill::Ink);
                p.rect(x - 3.0, y - 3.0, x + 3.0, y + 3.0, 0.0, Fill::Erase);
                p.frame(x - 3.0, y - 3.0, x + 3.0, y + 3.0, 2.0, 0.5, Fill::Ink);
            }
        }
        Icon::Chip => {
            p.frame(5.0, 5.0, 19.0, 19.0, 2.0, 1.5, Fill::Ink);
            p.rect(10.0, 10.0, 14.0, 14.0, 0.0, Fill::Ink);
            for at in [8.0, 14.0] {
                for (a, b) in [(2.0, 5.0), (19.0, 22.0)] {
                    p.rect(at, a, at + 2.0, b, 0.0, Fill::Ink);
                    p.rect(a, at, b, at + 2.0, 0.0, Fill::Ink);
                }
            }
        }
        Icon::Swap => {
            // a cartridge between two turning arrows
            p.frame(7.0, 6.0, 17.0, 16.0, 2.0, 1.0, Fill::Ink);
            p.rect(9.0, 16.0, 15.0, 18.0, 0.0, Fill::Ink);
            p.arc_in(12.0, 12.0, 11.0, 2.0, (-65.0, 8.0), Fill::Ink);
            p.polygon(&[(18.4, 13.0), (24.0, 13.0), (21.6, 17.4)], &[0.0; 3], Fill::Ink);
            p.arc_in(12.0, 12.0, 11.0, 2.0, (115.0, 188.0), Fill::Ink);
            p.polygon(&[(5.6, 11.0), (0.0, 11.0), (2.4, 6.6)], &[0.0; 3], Fill::Ink);
        }
        Icon::Palette => {
            p.ring(12.0, 12.0, 10.0, 2.0, None, Fill::Ink);
            // the thumb's notch, then three dabs of paint
            p.disc(17.5, 17.5, 5.5, Fill::Erase);
            p.arc_in(17.0, 17.0, 5.0, 2.0, (165.0, 285.0), Fill::Ink);
            for (x, y) in [(7.5, 12.0), (10.0, 7.5), (15.0, 7.5)] {
                p.disc(x, y, 1.6, Fill::Ink);
            }
        }
        Icon::Window => {
            // a bar at its side, a list beside it
            p.frame(2.0, 3.0, 22.0, 21.0, 2.0, 2.0, Fill::Ink);
            p.rect(8.0, 3.0, 10.0, 21.0, 0.0, Fill::Ink);
            p.rect(12.0, 7.0, 19.0, 9.0, 0.0, Fill::Ink);
            p.rect(12.0, 11.0, 19.0, 13.0, 0.0, Fill::Ink);
            p.rect(12.0, 15.0, 16.0, 17.0, 0.0, Fill::Ink);
        }
        Icon::Picture => {
            // the front of a game's box: its title's strip, then its picture
            p.frame(4.0, 2.0, 20.0, 22.0, 2.0, 1.0, Fill::Ink);
            p.rect(6.0, 6.0, 18.0, 8.0, 0.0, Fill::Ink);
            p.path(&[(6.0, 18.0), (10.0, 13.0), (13.0, 16.5), (15.0, 14.5), (18.0, 17.5)], 2.0, 0, true);
        }
        Icon::Machine => {
            // its pad alone: a console with one in front is a smudge at this size
            p.frame(1.0, 5.0, 23.0, 19.0, 2.0, 5.0, Fill::Ink);
            p.rect(5.0, 11.0, 11.0, 13.0, 0.0, Fill::Ink);
            p.rect(7.0, 9.0, 9.0, 15.0, 0.0, Fill::Ink);
            p.disc(15.0, 13.5, 1.5, Fill::Ink);
            p.disc(18.5, 10.5, 1.5, Fill::Ink);
        }
        Icon::Drive => {
            p.frame(4.0, 2.0, 20.0, 22.0, 2.0, 2.0, Fill::Ink);
            p.rect(6.0, 14.0, 18.0, 16.0, 0.0, Fill::Ink);
            p.rect(14.0, 17.0, 16.0, 19.0, 0.0, Fill::Ink);
        }
        Icon::Person => {
            p.ring(12.0, 6.5, 5.0, 2.0, None, Fill::Ink);
            p.arc_in(12.0, 22.0, 9.0, 2.0, (180.0, 360.0), Fill::Ink);
            p.rect(3.0, 20.0, 21.0, 22.0, 0.0, Fill::Ink);
        }
        Icon::Options => {
            p.ring(12.0, 12.0, 8.0, 2.0, None, Fill::Ink);
            teeth(&mut p, 12.0, 12.0, 7.0, 10.0, 2.0, 8);
            p.ring(12.0, 12.0, 3.0, 2.0, None, Fill::Ink);
        }
        Icon::Info => {
            p.ring(12.0, 12.0, 9.5, 2.0, None, Fill::Ink);
            p.disc(12.0, 7.7, 1.8, Fill::Ink);
            p.rect(10.7, 10.9, 13.3, 17.6, 0.0, Fill::Ink);
        }
        Icon::Help => {
            p.ring(12.0, 12.0, 10.0, 2.0, None, Fill::Ink);
            p.arc(12.0, 10.0, 3.0, 2.0, 180.0, 390.0);
            let a = 30f64.to_radians();
            p.path(&[(12.0 + 2.0 * a.cos(), 10.0 + 2.0 * a.sin()), (12.0, 12.25), (12.0, 14.0)], 2.0, 0, true);
            p.rect(11.0, 15.0, 13.0, 17.0, 0.5, Fill::Ink);
        }
        Icon::Download => {
            p.rect(11.0, 3.0, 13.0, 15.0, 0.0, Fill::Ink);
            p.path(&[(6.0, 9.0), (12.0, 15.0), (18.0, 9.0)], 2.0, 1, true);
            p.path(&[(4.0, 16.0), (4.0, 20.0), (20.0, 20.0), (20.0, 16.0)], 2.0, 0, true);
        }
        Icon::Report => {
            p.frame(2.0, 3.0, 22.0, 17.0, 2.0, CORNER, Fill::Ink);
            p.polygon(&[(5.0, 16.0), (9.0, 16.0), (5.0, 21.0)], &[0.0, 0.0, 0.5], Fill::Ink);
            p.rect(11.0, 6.0, 13.0, 11.0, 0.0, Fill::Ink);
            p.rect(11.0, 12.0, 13.0, 14.0, 0.5, Fill::Ink);
        }
        Icon::BookIn => {
            p.frame(9.0, 2.0, 22.0, 22.0, 2.0, CORNER, Fill::Ink);
            p.rect(9.0, 16.0, 22.0, 18.0, 0.0, Fill::Ink);
            p.rect(8.0, 7.0, 11.0, 13.0, 0.0, Fill::Erase);
            p.rect(2.0, 9.0, 13.0, 11.0, 0.0, Fill::Ink);
            p.path(&[(9.0, 5.0), (13.0, 10.0), (9.0, 15.0)], 2.0, 1, true);
        }
        Icon::Stop => p.rect(5.0, 5.0, 19.0, 19.0, 2.0, Fill::Ink),
        Icon::Pause => {
            p.rect(5.0, 4.0, 10.0, 20.0, 1.0, Fill::Ink);
            p.rect(14.0, 4.0, 19.0, 20.0, 1.0, Fill::Ink);
        }
        Icon::Resume => p.polygon(&[(6.0, 3.0), (20.0, 12.0), (6.0, 21.0)], &[0.5], Fill::Ink),
        Icon::RetryFailed => {
            round_arrows(&mut p, 12.0, 9.0, 3.0, -2.0, 3.0);
            p.rect(11.0, 7.0, 13.0, 13.0, 0.0, Fill::Ink);
            p.rect(11.0, 15.0, 13.0, 17.0, 0.5, Fill::Ink);
        }
        Icon::Play => {
            p.outline(&[(3.0, 2.0), (23.0, 12.0), (3.0, 22.0)], 2.0, &[1.0], Fill::Ink);
            // the thin inner line: one pixel on its upright side, a little more across its slopes so they still read
            let outer = vec![p.point(8.0, 8.0), p.point(16.0, 12.0), p.point(8.0, 16.0)];
            let inner = vec![p.point(9.0, 9.9), p.point(13.2, 12.0), p.point(9.0, 14.1)];
            p.fill(&[outer, inner], &Fill::Ink);
        }
        Icon::Refresh => round_arrows(&mut p, 12.0, 9.0, 3.0, -2.0, 3.0),
        Icon::AddExeFolder => {
            folder_with_plus(&mut p);
            p.polygon(&[(9.0, 10.0), (15.0, 13.0), (9.0, 16.0)], &[0.5], Fill::Ink);
        }
        Icon::Star => {
            let points = star_points(&p);
            p.polygon(&points, &[], Fill::Ink);
        }
        Icon::StarOutline => {
            let points = star_points(&p);
            // 1.25 or 1.5 real pixels, whatever the size (gui_icons._star_outline): given in real pixels, never as a design
            // width, which could come out whole (1.5 / 1.5) and be rounded to 2 px
            let keep = std::mem::replace(&mut p.stroke_scale, 1.0);
            p.outline(&points, if p.width < 16 { 1.25 } else { 1.5 }, &[], Fill::Ink);
            p.stroke_scale = keep;
        }
        Icon::Loupe => {
            // gui_icons._loupe: a ring and its handle to the corner
            p.ring(6.0, 6.0, 5.0, 2.0, None, Fill::Ink);
            let reach = 5.0 * 0.5f64.sqrt() - 0.3;
            p.line(6.0 + reach, 6.0 + reach, 14.0, 14.0, 2.0, 1);
        }
        Icon::TileRecomp | Icon::RecompOne | Icon::TilePlay | Icon::TileFrontEnd | Icon::TileMulti | Icon::Antenna | Icon::Phone | Icon::BigPhone | Icon::SmallScreen | Icon::SmallPhone | Icon::OldPhone => crate::band::draw(icon, &mut p, None),
        Icon::Gamepad => {
            p.outline(&[(0.0, 0.0), (50.0, 0.0), (50.0, 32.0), (34.0, 32.0), (34.0, 20.0), (16.0, 20.0), (16.0, 32.0), (0.0, 32.0)],
                      3.0, &[7.0, 7.0, 6.0, 6.0, 3.0, 3.0, 6.0, 6.0], Fill::Ink);
            p.rect(11.0, 5.0, 14.0, 15.0, 0.0, Fill::Ink);
            p.rect(8.0, 9.0, 17.0, 12.0, 0.0, Fill::Ink);
            p.disc(35.0, 8.0, 3.0, Fill::Ink);
            p.disc(42.0, 13.0, 3.0, Fill::Ink);
        }
    }
    if badge {
        p.disc(19.0, 5.0, 4.0, Fill::Erase);
        p.disc(19.0, 5.0, 3.0, Fill::Colour(BADGE));
    }
    p.image()
}

const FOLDER: [(f64, f64); 6] = [(2.0, 4.0), (9.0, 4.0), (11.0, 6.0), (22.0, 6.0), (22.0, 22.0), (2.0, 22.0)];

fn folder(p: &mut Pic) {
    p.outline(&FOLDER, 2.0, &[CORNER, 1.0, 1.0, CORNER, CORNER, CORNER], Fill::Ink);
}

fn folder_with_plus(p: &mut Pic) {
    folder(p);
    p.rect(14.0, 0.0, 24.0, 10.0, 0.0, Fill::Erase);
    p.rect(18.0, 1.0, 20.0, 9.0, 0.0, Fill::Ink);
    p.rect(15.0, 4.0, 23.0, 6.0, 0.0, Fill::Ink);
}

fn add_roms(p: &mut Pic) {
    p.frame(2.0, 4.0, 16.0, 23.0, 2.0, 2.0, Fill::Ink);
    p.frame(5.0, 8.0, 13.0, 14.0, 1.0, 0.0, Fill::Ink);
    for x in [5.0, 8.0, 11.0] {
        p.rect(x, 17.0, x + 2.0, 20.0, 0.0, Fill::Ink);
    }
    p.disc(18.0, 6.0, 6.0, Fill::Erase);
    p.rect(17.0, 2.0, 19.0, 10.0, 0.0, Fill::Ink);
    p.rect(14.0, 5.0, 22.0, 7.0, 0.0, Fill::Ink);
}

/// Square teeth around a centre, `half` wide each side of their axis, from `inner` to `outer`.
fn teeth(p: &mut Pic, cx: f64, cy: f64, inner: f64, outer: f64, half: f64, count: usize) {
    for index in 0..count {
        let angle = index as f64 * 2.0 * std::f64::consts::PI / count as f64;
        let (along, across) = ((angle.cos(), angle.sin()), (-angle.sin(), angle.cos()));
        let corner = |reach: f64, side: f64| {
            let r = |v: f64| (v * 1e6).round() / 1e6;
            (r(cx + along.0 * reach + across.0 * side), r(cy + along.1 * reach + across.1 * side))
        };
        p.polygon(&[corner(inner, -half), corner(outer, -half), corner(outer, half), corner(inner, half)], &[], Fill::Ink);
    }
}

/// A five-pointed star filling the picture, its shoulders on the pixel grid (gui_icons._star_points), in design units.
fn star_points(p: &Pic) -> Vec<(f64, f64)> {
    let degree = std::f64::consts::PI / 180.0;
    let (width, height) = (16.0, 16.0);
    let outer = (height / (1.0 + (36.0 * degree).cos())).min(width / (2.0 * (72.0 * degree).sin()));
    let inner = outer * (18.0 * degree).sin() / (54.0 * degree).sin();
    let top = (height - outer * (1.0 + (36.0 * degree).cos())) / 2.0;
    let mut centre = top + outer;
    // the shoulders on a real pixel row
    let shoulder = (centre - outer * (18.0 * degree).sin()) * p.scale;
    centre += (shoulder.round() - shoulder) / p.scale;
    (0..10).map(|index| {
        let reach = if index % 2 == 0 { outer } else { inner };
        let angle = (-90.0 + 36.0 * index as f64) * degree;
        (width / 2.0 + reach * angle.cos(), centre + reach * angle.sin())
    }).collect()
}

fn round_arrows(p: &mut Pic, centre: f64, radius: f64, head: f64, base: f64, depth: f64) {
    let middle = radius - 1.0;
    let turn = (base / middle).asin().to_degrees();
    p.arc(centre, centre, radius, 2.0, 213.0, 362.0 + turn);
    p.arc(centre, centre, radius, 2.0, 33.0, 182.0 + turn);
    p.polygon(&[(centre + middle - head, centre + base), (centre + middle + head, centre + base),
                (centre + middle, centre + base + depth)], &[], Fill::Ink);
    p.polygon(&[(centre - middle + head, centre - base), (centre - middle - head, centre - base),
                (centre - middle, centre - base - depth)], &[], Fill::Ink);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn straight_edges_stay_sharp_and_every_picture_has_ink() {
        let mut icons = Icons::default();
        // the stop square: 5..19 of 24 at 100 %, its straight sides cover whole pixels
        let stop = icons.get(Icon::Stop, 0xffffff, 24, false).clone();
        assert_eq!(stop.pixels[12 * 24 + 4] >> 24, 0);
        assert_eq!(stop.pixels[12 * 24 + 5] >> 24, 255);
        assert_eq!(stop.pixels[12 * 24 + 18] >> 24, 255);
        assert_eq!(stop.pixels[12 * 24 + 19] >> 24, 0);
        for icon in [Icon::AddRoms, Icon::Folder, Icon::RomFolder, Icon::AddRomFolder, Icon::Clear,
                     Icon::NewPaths, Icon::Options, Icon::Info, Icon::Help, Icon::Download, Icon::Report,
                     Icon::BookIn, Icon::Pause, Icon::Resume, Icon::RetryFailed,
                     Icon::TileRecomp, Icon::RecompOne, Icon::TilePlay, Icon::TileFrontEnd, Icon::TileMulti, Icon::Antenna, Icon::Gamepad, Icon::Play, Icon::Refresh,
                     Icon::AddExeFolder, Icon::Star, Icon::StarOutline, Icon::Loupe, Icon::Floppy, Icon::Cross, Icon::Sliders, Icon::Chip,
                     Icon::Swap, Icon::Palette, Icon::Picture, Icon::Machine, Icon::Drive, Icon::Person] {
            for size in [18, 24, 37] {
                let image = icons.get(icon, 0xd4a737, size, true);
                assert!(image.pixels.iter().any(|pixel| pixel >> 24 == 255), "{icon:?} {size}");
            }
        }
    }

    fn coverage(image: &Image) -> u32 {
        image.pixels.iter().map(|pixel| pixel >> 24).sum()
    }

    #[test]
    fn the_star_outline_keeps_its_thin_stroke_at_every_size() {
        // 1.5 real pixels at 24 (1.5 x) and at 32 (2 x): the outline grows with the perimeter alone (4 / 3); a 2 px stroke
        // at 24 would leave the two nearly the same
        let (small, large) = (draw(Icon::StarOutline, 0xffffff, 24, false), draw(Icon::StarOutline, 0xffffff, 32, false));
        let ratio = coverage(&large) as f64 / coverage(&small) as f64;
        assert!(ratio > 1.2, "{ratio}");
    }
}
