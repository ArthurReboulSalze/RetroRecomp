//! The pictures' rasteriser: shapes written in design pixels, snapped to the real pixel grid, filled SUPERSAMPLE times
//! larger (even-odd) and reduced with a box filter. Straight horizontal and vertical edges stay sharp, curves and
//! diagonals are antialiased, circles keep their symmetry (the same rules as the Tk window's pictures, gui_icons._Canvas).

use crate::gfx::Image;
use crate::theme::Rgb;
use std::f64::consts::PI;

pub const SUPERSAMPLE: usize = 8;
type Point = (f64, f64);

fn round6(value: f64) -> f64 {
    (value * 1e6).round() / 1e6
}

fn is_whole(value: f64) -> bool {
    (value - value.round()).abs() < 1e-9
}

/// Points of a circle, an ellipse or an arc (degrees, clockwise from the right as y goes down), in real pixels.
pub fn circle(cx: f64, cy: f64, rx: f64, ry: f64, start: f64, end: f64) -> Vec<Point> {
    let steps = 8.max(((end - start).abs().to_radians() * rx.max(ry) * SUPERSAMPLE as f64 / 2.0).ceil() as usize);
    (0..=steps)
        .map(|index| {
            let angle = (start + (end - start) * index as f64 / steps as f64).to_radians();
            (cx + rx * angle.cos(), cy + ry * angle.sin())
        })
        .collect()
}

fn orientation(points: &[Point]) -> f64 {
    let n = points.len();
    let area: f64 = (0..n).map(|i| {
        let (a, b) = (points[i], points[(i + 1) % n]);
        a.0 * b.1 - b.0 * a.1
    }).sum();
    if area > 0.0 { 1.0 } else { -1.0 }
}

fn directions(points: &[Point]) -> Vec<Point> {
    let n = points.len();
    (0..n).map(|i| {
        let (a, b) = (points[i], points[(i + 1) % n]);
        let length = (b.0 - a.0).hypot(b.1 - a.1);
        let length = if length == 0.0 { 1.0 } else { length };
        ((b.0 - a.0) / length, (b.1 - a.1) / length)
    }).collect()
}

fn convex(points: &[Point]) -> Vec<bool> {
    let (sign, edges) = (orientation(points), directions(points));
    let n = points.len();
    (0..n).map(|i| {
        let (p, c) = (edges[(i + n - 1) % n], edges[i]);
        sign * (p.0 * c.1 - p.1 * c.0) > 0.0
    }).collect()
}

/// The polygon moved `distance` inwards, edge by edge (mitred corners).
fn inset(points: &[Point], distance: f64) -> Vec<Point> {
    let (sign, edges) = (orientation(points), directions(points));
    let lines: Vec<(Point, Point)> = points.iter().zip(&edges)
        .map(|(p, d)| ((p.0 + sign * -d.1 * distance, p.1 + sign * d.0 * distance), *d)).collect();
    let n = points.len();
    (0..n).map(|i| {
        let ((p1, d1), (p2, d2)) = (lines[(i + n - 1) % n], lines[i]);
        let cross = d1.0 * d2.1 - d1.1 * d2.0;
        if cross.abs() < 1e-9 {
            return p2;
        }
        let t = ((p2.0 - p1.0) * d2.1 - (p2.1 - p1.1) * d2.0) / cross;
        (p1.0 + d1.0 * t, p1.1 + d1.1 * t)
    }).collect()
}

/// The polygon with each corner rounded by an arc of its radius (real pixels), tangent to both of its edges.
fn fillet(points: &[Point], radii: &[f64]) -> Vec<Point> {
    let n = points.len();
    let mut result = Vec::with_capacity(n * 4);
    for i in 0..n {
        let mut radius = radii[i];
        let (vx, vy) = points[i];
        if radius <= 0.0 {
            result.push((vx, vy));
            continue;
        }
        let ((px, py), (nx, ny)) = (points[(i + n - 1) % n], points[(i + 1) % n]);
        let (lu, lw) = ((px - vx).hypot(py - vy), (nx - vx).hypot(ny - vy));
        let (ux, uy, wx, wy) = ((px - vx) / lu, (py - vy) / lu, (nx - vx) / lw, (ny - vy) / lw);
        let angle = (ux * wx + uy * wy).clamp(-1.0, 1.0).acos();
        if angle < 1e-6 || PI - angle < 1e-6 {
            result.push((vx, vy));
            continue;
        }
        let mut tangent = radius / (angle / 2.0).tan();
        if tangent > lu.min(lw) / 2.0 + 1e-9 {
            tangent = lu.min(lw) / 2.0;
            radius = tangent * (angle / 2.0).tan();
        }
        let (bx, by) = (ux + wx, uy + wy);
        let length = bx.hypot(by);
        let reach = radius / (angle / 2.0).sin();
        let (cx, cy) = (vx + bx / length * reach, vy + by / length * reach);
        let first = (vy + uy * tangent - cy).atan2(vx + ux * tangent - cx);
        let mut sweep = (vy + wy * tangent - cy).atan2(vx + wx * tangent - cx) - first;
        sweep = (sweep + PI).rem_euclid(2.0 * PI) - PI;
        let steps = 2.max((sweep.abs() * radius * SUPERSAMPLE as f64 / 2.0).ceil() as usize);
        for step in 0..=steps {
            let a = first + sweep * step as f64 / steps as f64;
            result.push((cx + radius * a.cos(), cy + radius * a.sin()));
        }
    }
    result
}

/// One picture being drawn. Shapes are given in design pixels; `scale` is real size over design size.
pub struct Pic {
    pub width: usize,
    pub height: usize,
    pub scale: f64,
    pub stroke_scale: f64,
    pub origin: Point,
    /// In real pixels, added to every shape: a picture with room around it, or a part moved by whole pixels.
    pub shift: Point,
    big: Vec<u8>,            // per subsample: 0 empty, else 1 + index in `colours`
    colours: Vec<Rgb>,
    ink: u8,
}

pub enum Fill {
    Ink,
    Erase,
    Colour(Rgb),
}

impl Pic {
    pub fn new(width: usize, height: usize, colour: Rgb, scale: f64) -> Pic {
        Pic { width, height, scale, stroke_scale: scale, origin: (0.0, 0.0), shift: (0.0, 0.0),
              big: vec![0; width * height * SUPERSAMPLE * SUPERSAMPLE], colours: vec![colour], ink: 1 }
    }

    pub fn u(&self, value: f64) -> f64 {
        (value * self.scale + 0.5).floor()
    }
    pub fn at(&self, value: f64, axis: usize) -> f64 {
        let value = round6(value + if axis == 0 { self.origin.0 } else { self.origin.1 });
        if is_whole(value) { self.u(value) } else { value * self.scale }
    }
    pub fn point(&self, x: f64, y: f64) -> Point {
        (self.at(x, 0), self.at(y, 1))
    }
    pub fn thick(&self, width: f64) -> f64 {
        if is_whole(width) { 1f64.max((width * self.stroke_scale + 0.5).floor()) } else { width * self.stroke_scale }
    }
    fn round_box(&self, cx: f64, cy: f64, rx: f64, ry: f64) -> (f64, f64, f64, f64) {
        let mut result = [(0.0, 0.0); 2];
        for (slot, (centre, radius, origin)) in [(cx, rx, self.origin.0), (cy, ry, self.origin.1)].into_iter().enumerate() {
            // half to even, as Python's round() in the Tk window's pictures: a centre on .25 of a pixel (a 125 % scale) goes to
            // the same side as there
            let middle = ((centre + origin) * self.scale * 2.0).round_ties_even() / 2.0;
            let span = 2.0 * radius * self.scale;
            let mut diameter = 1f64.max((span + 0.5).floor());
            if ((middle * 2.0).round_ties_even() - diameter).rem_euclid(2.0) != 0.0 {
                diameter += if span > diameter || diameter == 1.0 { 1.0 } else { -1.0 };
            }
            result[slot] = (middle, diameter / 2.0);
        }
        (result[0].0, result[1].0, result[0].1, result[1].1)
    }

    /// Fill contours (real pixels, even-odd): a subsample is filled when its centre is inside or on a side.
    pub fn fill(&mut self, contours: &[Vec<Point>], fill: &Fill) {
        let scale = SUPERSAMPLE as f64;
        let (width, height) = (self.width * SUPERSAMPLE, self.height * SUPERSAMPLE);
        let mut rows: Vec<Vec<f64>> = vec![Vec::new(); height];
        for contour in contours {
            let n = contour.len();
            for i in 0..n {
                let (mut a, mut b) = (contour[i], contour[(i + 1) % n]);
                a = ((a.0 + self.shift.0) * scale, (a.1 + self.shift.1) * scale);
                b = ((b.0 + self.shift.0) * scale, (b.1 + self.shift.1) * scale);
                if a.1 == b.1 {
                    continue;
                }
                if a.1 > b.1 {
                    std::mem::swap(&mut a, &mut b);
                }
                let slope = (b.0 - a.0) / (b.1 - a.1);
                let first = ((a.1 - 0.5).ceil().max(0.0)) as usize;
                let last = ((b.1 - 0.5).ceil().min(height as f64)).max(0.0) as usize;
                for row in first..last {
                    rows[row].push(a.0 + (row as f64 + 0.5 - a.1) * slope);
                }
            }
        }
        let value = match fill {
            Fill::Erase => 0,
            Fill::Ink => self.ink,
            Fill::Colour(colour) => {
                let index = self.colours.iter().position(|c| c == colour).unwrap_or_else(|| {
                    self.colours.push(*colour);
                    self.colours.len() - 1
                });
                index as u8 + 1
            }
        };
        for (row, crossings) in rows.iter_mut().enumerate() {
            if crossings.len() < 2 {
                continue;
            }
            crossings.sort_by(|a, b| a.total_cmp(b));
            let base = row * width;
            for pair in crossings.chunks_exact(2) {
                let first = (pair[0] - 0.5).ceil().max(0.0) as usize;
                let last = ((pair[1] - 0.5).floor() + 1.0).min(width as f64);
                if last > first as f64 {
                    self.big[base + first..base + last as usize].fill(value);
                }
            }
        }
    }

    /// The picture at its real size, premultiplied ARGB: each pixel the average of its subsamples.
    pub fn image(&self) -> Image {
        let mut pixels = vec![0u32; self.width * self.height];
        let big_width = self.width * SUPERSAMPLE;
        let area = (SUPERSAMPLE * SUPERSAMPLE) as u32;
        for y in 0..self.height {
            for x in 0..self.width {
                let (mut r, mut g, mut b, mut a) = (0u32, 0u32, 0u32, 0u32);
                for sy in 0..SUPERSAMPLE {
                    let row = (y * SUPERSAMPLE + sy) * big_width + x * SUPERSAMPLE;
                    for &value in &self.big[row..row + SUPERSAMPLE] {
                        if value != 0 {
                            let colour = self.colours[value as usize - 1];
                            r += (colour >> 16) & 0xff;
                            g += (colour >> 8) & 0xff;
                            b += colour & 0xff;
                            a += 255;
                        }
                    }
                }
                let round = |v: u32| (v + area / 2) / area;
                pixels[y * self.width + x] = (round(a) << 24) | (round(r) << 16) | (round(g) << 8) | round(b);
            }
        }
        Image { width: self.width, height: self.height, pixels }
    }

    // --- shapes, in design pixels --------------------------------------------------------------------------------------
    fn radii(&self, r: &[f64], count: usize) -> Vec<f64> {
        (0..count).map(|i| if r.len() == 1 { r[0] } else { r.get(i).copied().unwrap_or(0.0) } * self.scale).collect()
    }
    pub fn polygon(&mut self, points: &[Point], r: &[f64], fill: Fill) {
        let corners: Vec<Point> = points.iter().map(|&(x, y)| self.point(x, y)).collect();
        let radii = self.radii(if r.is_empty() { &[0.0] } else { r }, points.len());
        let shape = fillet(&corners, &radii);
        self.fill(&[shape], &fill);
    }
    pub fn outline(&mut self, points: &[Point], width: f64, r: &[f64], fill: Fill) {
        let corners: Vec<Point> = points.iter().map(|&(x, y)| self.point(x, y)).collect();
        let thick = self.thick(width);
        let radii = self.radii(if r.is_empty() { &[0.0] } else { r }, points.len());
        let inner: Vec<f64> = radii.iter().zip(convex(&corners))
            .map(|(&radius, is_convex)| if is_convex { (radius - thick).max(0.0) } else if radius > 0.0 { radius + thick } else { 0.0 })
            .collect();
        let shapes = [fillet(&corners, &radii), fillet(&inset(&corners, thick), &inner)];
        self.fill(&shapes, &fill);
    }
    pub fn rect(&mut self, x1: f64, y1: f64, x2: f64, y2: f64, r: f64, fill: Fill) {
        self.polygon(&[(x1, y1), (x2, y1), (x2, y2), (x1, y2)], &[r], fill);
    }
    pub fn frame(&mut self, x1: f64, y1: f64, x2: f64, y2: f64, width: f64, r: f64, fill: Fill) {
        self.outline(&[(x1, y1), (x2, y1), (x2, y2), (x1, y2)], width, &[r], fill);
    }
    pub fn disc(&mut self, cx: f64, cy: f64, radius: f64, fill: Fill) {
        let (x, y, rx, ry) = self.round_box(cx, cy, radius, radius);
        self.fill(&[circle(x, y, rx, ry, 0.0, 360.0)], &fill);
    }
    pub fn ring(&mut self, cx: f64, cy: f64, radius: f64, width: f64, ry: Option<f64>, fill: Fill) {
        let (x, y, rx, ry) = self.round_box(cx, cy, radius, ry.unwrap_or(radius));
        let thick = self.thick(width);
        self.fill(&[circle(x, y, rx, ry, 0.0, 360.0), circle(x, y, rx - thick, ry - thick, 0.0, 360.0)], &fill);
    }
    pub fn arc(&mut self, cx: f64, cy: f64, radius: f64, width: f64, start: f64, end: f64) {
        self.arc_in(cx, cy, radius, width, (start, end), Fill::Ink);
    }
    pub fn arc_in(&mut self, cx: f64, cy: f64, radius: f64, width: f64, (start, end): (f64, f64), fill: Fill) {
        let (x, y, outer, _) = self.round_box(cx, cy, radius, radius);
        let inner = outer - self.thick(width);
        let mut shape = circle(x, y, outer, outer, start, end);
        shape.extend(circle(x, y, inner, inner, end, start));
        self.fill(&[shape], &fill);
    }
    /// A stroke along `points`; `round_join` rounds each bend (else mitred), `cap` 0 butt, 1 round, 2 square.
    pub fn path(&mut self, points: &[Point], width: f64, cap: u8, round_join: bool) {
        let half = self.thick(width) / 2.0;
        let centre = |pic: &Pic, value: f64, axis: usize| {
            let value = round6(value + if axis == 0 { pic.origin.0 } else { pic.origin.1 });
            if is_whole(value * 2.0) { (value * pic.scale - half + 0.5).floor() + half } else { value * pic.scale }
        };
        let line: Vec<Point> = points.iter().map(|&(x, y)| (centre(self, x, 0), centre(self, y, 1))).collect();
        let last = line.len() - 1;
        for index in 0..last {
            let ((x0, y0), (x1, y1)) = (line[index], line[index + 1]);
            let length = (x1 - x0).hypot(y1 - y0);
            let length = if length == 0.0 { 1.0 } else { length };
            let (dx, dy) = ((x1 - x0) / length, (y1 - y0) / length);
            let grow0 = if (index > 0 && !round_join) || (index == 0 && cap == 2) { half } else { 0.0 };
            let grow1 = if (index + 1 < last && !round_join) || (index + 1 == last && cap == 2) { half } else { 0.0 };
            let (ax, ay, bx, by) = (x0 - dx * grow0, y0 - dy * grow0, x1 + dx * grow1, y1 + dy * grow1);
            let (nx, ny) = (-dy * half, dx * half);
            self.fill(&[vec![(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)]], &Fill::Ink);
        }
        for (index, &(x, y)) in line.iter().enumerate() {
            if (index > 0 && index < last && round_join) || ((index == 0 || index == last) && cap == 1) {
                self.fill(&[circle(x, y, half, half, 0.0, 360.0)], &Fill::Ink);
            }
        }
    }
    pub fn line(&mut self, x1: f64, y1: f64, x2: f64, y2: f64, width: f64, cap: u8) {
        self.path(&[(x1, y1), (x2, y2)], width, cap, true);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn circle_centres_round_half_to_even_as_the_tk_pictures_did() {
        // gui_icons' players at 125 %: a head at y = 9 design px is 11.25 real px, whose doubled 22.5 goes to 22
        let pic = Pic::new(30, 30, 0xffffff, 1.25);
        assert_eq!(pic.round_box(8.0, 9.0, 4.0, 4.0).1, 11.0);
    }
}
