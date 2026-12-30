//! The thin-line pictures of « Moderne », as the approved mock-up drew them (30 December 2026): the shapes of a 20 x 20 box, in the few words of SVG
//! they use, stroked with round ends. Our own drawings. `mask` draws one at any size, `Icons::thin` (icons.rs) keeps it.

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Thin {
    ConvertAll,
    Convert,
    Games,
    FrontEnd,
    Multi,
    Pause,
    Resume,
    Stop,
    Retry,
    AddRom,
    AddFolder,
    Folder,
    RomFolder,
    Clear,
    Paths,
    More,
    Antenna,
    Phone,
    Options,
    Download,
    Help,
    Info,
    Report,
    Community,
    Knowledge,
    Globe,
    Trophy,
    SignOut,
    SignIn,
    Sidebar,
    Down,
    Right,
    Left,
    Search,
    Star,
    List,
    Grid,
    Copy,
    Columns,
    Pc,
    Check,
    Cross,
    Image,
    Minus,
    Plus,
    Expand,
    Scan,
    External,
    Bulb,
    Tray,
    Play,
    User,
    // Options' parts and its themes' disk, which the mock-up did not draw
    Sliders,
    Swap,
    Palette,
    Drive,
    Disk,
}

/// The box the shapes are written in, and the usual width of a stroke in it.
const BOX: f32 = 20.0;
const STROKE: f32 = 1.6;

impl Thin {
    #[cfg(test)]
    pub const ALL: [Thin; 57] = [Thin::ConvertAll, Thin::Convert, Thin::Games, Thin::FrontEnd, Thin::Multi, Thin::Pause, Thin::Resume, Thin::Stop, Thin::Retry, Thin::AddRom, Thin::AddFolder, Thin::Folder, Thin::RomFolder, Thin::Clear, Thin::Paths, Thin::More, Thin::Antenna, Thin::Phone, Thin::Options, Thin::Download, Thin::Help, Thin::Info, Thin::Report, Thin::Community, Thin::Knowledge, Thin::Globe, Thin::Trophy, Thin::SignOut, Thin::SignIn, Thin::Sidebar, Thin::Down, Thin::Right, Thin::Left, Thin::Search, Thin::Star, Thin::List, Thin::Grid, Thin::Copy, Thin::Columns, Thin::Pc, Thin::Check, Thin::Cross, Thin::Image, Thin::Minus, Thin::Plus, Thin::Expand, Thin::Scan, Thin::External, Thin::Bulb, Thin::Tray, Thin::Play, Thin::User, Thin::Sliders, Thin::Swap, Thin::Palette, Thin::Drive, Thin::Disk];

    /// `class="f"`: filled, not stroked.
    fn shapes(self) -> &'static str {
        match self {
            Thin::ConvertAll => r#"<path d="M8 4.5h6A2.5 2.5 0 0 1 16.5 7v6"/><rect x="3.5" y="7.5" width="9.5" height="9.5" rx="2.5"/><path d="M7 10.6v3.3l2.8-1.65z" class="f"/>"#,
            Thin::Convert => r#"<rect x="5.5" y="5.5" width="9" height="9" rx="2"/><path d="M8 5.5V3M12 5.5V3M8 17v-2.5M12 17v-2.5M5.5 8H3M5.5 12H3M17 8h-2.5M17 12h-2.5"/>"#,
            Thin::Games => r#"<path d="M6 6.5h8a4 4 0 0 1 4 4v1.6a2.4 2.4 0 0 1-4.5 1.2l-.7-1.3H7.2l-.7 1.3A2.4 2.4 0 0 1 2 12.1v-1.6a4 4 0 0 1 4-4z"/><path d="M6.6 8.6v2.4M5.4 9.8h2.4"/><circle cx="13.6" cy="9.8" r=".8" class="f"/>"#,
            Thin::FrontEnd => r#"<rect x="3" y="3" width="6" height="8" rx="1.5"/><rect x="11" y="3" width="6" height="5" rx="1.5"/><rect x="3" y="13" width="6" height="4" rx="1.5"/><rect x="11" y="10" width="6" height="7" rx="1.5"/>"#,
            Thin::Multi => r#"<circle cx="7" cy="6.8" r="2.6"/><path d="M2.5 16.5c0-2.6 2-4.6 4.5-4.6s4.5 2 4.5 4.6"/><circle cx="14.2" cy="7.8" r="2"/><path d="M13.3 12c2.4-.3 4.2 1.6 4.2 4.5"/>"#,
            Thin::Pause => r#"<path d="M7 4.5v11M13 4.5v11" stroke-width="2"/>"#,
            Thin::Resume => r#"<path d="M7 4.5v11l9-5.5z"/>"#,
            Thin::Stop => r#"<rect x="5" y="5" width="10" height="10" rx="2"/>"#,
            Thin::Retry => r#"<path d="M16.5 10a6.5 6.5 0 1 1-2-4.7"/><path d="M16.5 3.2v3.6h-3.6"/>"#,
            Thin::AddRom => r#"<path d="M11 3H6.5A1.5 1.5 0 0 0 5 4.5v11A1.5 1.5 0 0 0 6.5 17h7a1.5 1.5 0 0 0 1.5-1.5V7z"/><path d="M11 3v4h4M10 9.8v4M8 11.8h4"/>"#,
            Thin::AddFolder => r#"<path d="M2.5 6A1.5 1.5 0 0 1 4 4.5h3.6l1.8 2H16A1.5 1.5 0 0 1 17.5 8v6.5A1.5 1.5 0 0 1 16 16H4a1.5 1.5 0 0 1-1.5-1.5z"/><path d="M10 9.2v4M8 11.2h4"/>"#,
            Thin::Folder => r#"<path d="M2.5 6A1.5 1.5 0 0 1 4 4.5h3.6l1.8 2H16A1.5 1.5 0 0 1 17.5 8v6.5A1.5 1.5 0 0 1 16 16H4a1.5 1.5 0 0 1-1.5-1.5z"/>"#,
            Thin::RomFolder => r#"<path d="M2.5 6A1.5 1.5 0 0 1 4 4.5h3.6l1.8 2H16A1.5 1.5 0 0 1 17.5 8v6.5A1.5 1.5 0 0 1 16 16H4a1.5 1.5 0 0 1-1.5-1.5z"/><rect x="7.6" y="9.2" width="4.8" height="3.8" rx="1"/>"#,
            Thin::Clear => r#"<path d="M3 5.5h11M3 10h7M3 14.5h5M12.5 12l4 4M16.5 12l-4 4"/>"#,
            Thin::Paths => r#"<circle cx="5" cy="4.8" r="1.7"/><circle cx="5" cy="15.2" r="1.7"/><circle cx="15" cy="7.5" r="1.7"/><path d="M5 6.5v7M5 12.5c0-3.4 3-4.6 8.3-4.9"/>"#,
            Thin::More => r#"<circle cx="4.5" cy="10" r="1.2" class="f"/><circle cx="10" cy="10" r="1.2" class="f"/><circle cx="15.5" cy="10" r="1.2" class="f"/>"#,
            Thin::Antenna => r#"<circle cx="10" cy="8" r="1.4"/><path d="M10 9.5V17M6.6 11.3a4.8 4.8 0 0 1 0-6.6M13.4 4.7a4.8 4.8 0 0 1 0 6.6M4.2 13.6a8 8 0 0 1 0-11.2M15.8 2.4a8 8 0 0 1 0 11.2"/>"#,
            Thin::Phone => r#"<rect x="6" y="2.5" width="8" height="15" rx="2"/><path d="M9 14.6h2"/>"#,
            Thin::Options => r#"<path d="M15.18 8.90L17.25 9.13L17.25 10.87L15.18 11.10L14.45 12.88L15.74 14.51L14.51 15.74L12.88 14.45L11.10 15.18L10.87 17.25L9.13 17.25L8.90 15.18L7.12 14.45L5.49 15.74L4.26 14.51L5.55 12.88L4.82 11.10L2.75 10.87L2.75 9.13L4.82 8.90L5.55 7.12L4.26 5.49L5.49 4.26L7.12 5.55L8.90 4.82L9.13 2.75L10.87 2.75L11.10 4.82L12.88 5.55L14.51 4.26L15.74 5.49L14.45 7.12Z"/><circle cx="10" cy="10" r="2.4"/>"#,
            Thin::Download => r#"<path d="M10 3.5v9M6.5 9l3.5 3.5L13.5 9M4 16h12"/>"#,
            Thin::Help => r#"<circle cx="10" cy="10" r="7"/><path d="M7.9 8a2.2 2.2 0 1 1 3.3 1.9c-.8.5-1.2 1-1.2 1.8"/><circle cx="10" cy="14.1" r=".8" class="f"/>"#,
            Thin::Info => r#"<circle cx="10" cy="10" r="7"/><path d="M10 9.2v4.6"/><circle cx="10" cy="6.4" r=".8" class="f"/>"#,
            Thin::Report => r#"<path d="M4 4h12a1.5 1.5 0 0 1 1.5 1.5v7A1.5 1.5 0 0 1 16 14H9.5l-4 3v-3H4a1.5 1.5 0 0 1-1.5-1.5v-7A1.5 1.5 0 0 1 4 4z"/><path d="M10 6.6v3"/><circle cx="10" cy="11.7" r=".7" class="f"/>"#,
            Thin::Community => r#"<path d="M4 4h12a1.5 1.5 0 0 1 1.5 1.5v7A1.5 1.5 0 0 1 16 14H9.5l-4 3v-3H4a1.5 1.5 0 0 1-1.5-1.5v-7A1.5 1.5 0 0 1 4 4z"/><circle cx="7.6" cy="9" r="1" class="f"/><circle cx="12.4" cy="9" r="1" class="f"/>"#,
            Thin::Knowledge => r#"<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H15.5v11.5H5.5A1.5 1.5 0 0 0 4 16z"/><path d="M4 16a1.5 1.5 0 0 0 1.5 1.5h10M8 7h4"/>"#,
            Thin::Globe => r#"<circle cx="10" cy="10" r="7"/><path d="M3 10h14M10 3c2.4 2 2.4 12 0 14M10 3c-2.4 2-2.4 12 0 14"/>"#,
            Thin::Trophy => r#"<path d="M6.5 3.5h7v4a3.5 3.5 0 0 1-7 0z"/><path d="M6.5 5H4a2.6 2.6 0 0 0 2.8 3M13.5 5H16a2.6 2.6 0 0 1-2.8 3M10 11v3M7 16.5h6"/>"#,
            Thin::SignOut => r#"<path d="M8 3.5H5A1.5 1.5 0 0 0 3.5 5v10A1.5 1.5 0 0 0 5 16.5h3M12.5 6.5L16 10l-3.5 3.5M16 10H8"/>"#,
            Thin::SignIn => r#"<path d="M12 3.5h3A1.5 1.5 0 0 1 16.5 5v10a1.5 1.5 0 0 1-1.5 1.5h-3M8 6.5l3.5 3.5L8 13.5M11.5 10H3.5"/>"#,
            Thin::Sidebar => r#"<rect x="3" y="4" width="14" height="12" rx="2.5"/><path d="M8 4v12"/>"#,
            Thin::Down => r#"<path d="M5.5 8l4.5 4.5L14.5 8"/>"#,
            Thin::Right => r#"<path d="M8 5.5l4.5 4.5L8 14.5"/>"#,
            Thin::Left => r#"<path d="M12 5.5L7.5 10l4.5 4.5"/>"#,
            Thin::Search => r#"<circle cx="9" cy="9" r="5"/><path d="M13 13l3.5 3.5"/>"#,
            Thin::Star => r#"<path d="M10 3l2.1 4.4 4.9.7-3.5 3.4.8 4.8L10 14l-4.3 2.3.8-4.8L3 8.1l4.9-.7z"/>"#,
            Thin::List => r#"<path d="M7.5 5.5H16M7.5 10H16M7.5 14.5H16"/><circle cx="4" cy="5.5" r=".9" class="f"/><circle cx="4" cy="10" r=".9" class="f"/><circle cx="4" cy="14.5" r=".9" class="f"/>"#,
            Thin::Grid => r#"<rect x="3.5" y="3.5" width="5.5" height="5.5" rx="1.5"/><rect x="11" y="3.5" width="5.5" height="5.5" rx="1.5"/><rect x="3.5" y="11" width="5.5" height="5.5" rx="1.5"/><rect x="11" y="11" width="5.5" height="5.5" rx="1.5"/>"#,
            Thin::Copy => r#"<rect x="7" y="7" width="9.5" height="9.5" rx="2"/><path d="M4 12.5V5A1.5 1.5 0 0 1 5.5 3.5H13"/>"#,
            Thin::Columns => r#"<rect x="3" y="4" width="14" height="12" rx="2.5"/><path d="M7.7 4v12M12.3 4v12"/>"#,
            Thin::Pc => r#"<rect x="3" y="4" width="14" height="9.5" rx="1.5"/><path d="M7.5 16.5h5M10 13.5v3"/>"#,
            Thin::Check => r#"<path d="M4.5 10.5l3.5 3.5 7.5-8"/>"#,
            Thin::Cross => r#"<path d="M5.5 5.5l9 9M14.5 5.5l-9 9"/>"#,
            Thin::Image => r#"<rect x="3" y="4" width="14" height="12" rx="2.5"/><circle cx="7.5" cy="8.5" r="1.3"/><path d="M3.5 14l4-3.5 3.5 3 2.5-2 3 2.6"/>"#,
            Thin::Minus => r#"<path d="M5 10h10"/>"#,
            Thin::Plus => r#"<path d="M5 10h10M10 5v10"/>"#,
            Thin::Expand => r#"<path d="M3.5 7.5v-4h4M16.5 7.5v-4h-4M3.5 12.5v4h4M16.5 12.5v4h-4"/>"#,
            Thin::Scan => r#"<path d="M4 9.5A6 6 0 0 1 14.6 6l1.4 1.5M16 4v3.5h-3.5M16 10.5A6 6 0 0 1 5.4 14L4 12.5M4 16v-3.5h3.5"/>"#,
            Thin::External => r#"<path d="M8 5H5.5A1.5 1.5 0 0 0 4 6.5v8A1.5 1.5 0 0 0 5.5 16h8a1.5 1.5 0 0 0 1.5-1.5V12M11.5 4H16v4.5M16 4l-6.5 6.5"/>"#,
            Thin::Bulb => r#"<path d="M7.5 13.3a5 5 0 1 1 5 0V15h-5zM8.5 17.5h3"/>"#,
            Thin::Tray => r#"<path d="M10 3v8M6.8 8L10 11.2 13.2 8M3.5 12.5V15A1.5 1.5 0 0 0 5 16.5h10a1.5 1.5 0 0 0 1.5-1.5v-2.5"/>"#,
            Thin::Play => r#"<path d="M6.5 4v12l10-6z"/>"#,
            Thin::User => r#"<circle cx="10" cy="7" r="3"/><path d="M4 17c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/>"#,
            Thin::Sliders => r#"<path d="M3 5.5h5.6M12.4 5.5H17M3 10h8.6M15.4 10H17M3 14.5h2.6M9.4 14.5H17"/><circle cx="10.5" cy="5.5" r="1.9"/><circle cx="13.5" cy="10" r="1.9"/><circle cx="7.5" cy="14.5" r="1.9"/>"#,
            Thin::Swap => r#"<path d="M4.5 7h11M12.7 4.2L15.5 7l-2.8 2.8M15.5 13h-11M7.3 10.2L4.5 13l2.8 2.8"/>"#,
            Thin::Palette => r#"<path d="M10 3a7 7 0 1 0 0 14c1.3 0 1.8-.9 1.4-1.9-.5-1.3.3-2.4 1.6-2.4h1.7c1.4 0 2.3-1 2.3-2.5C17 6.2 13.9 3 10 3z"/><circle cx="6.6" cy="10" r=".9" class="f"/><circle cx="8.4" cy="6.7" r=".9" class="f"/><circle cx="12.2" cy="6.8" r=".9" class="f"/>"#,
            Thin::Drive => r#"<path d="M5.6 4.5h8.8L17 11.5V14A1.5 1.5 0 0 1 15.5 15.5h-11A1.5 1.5 0 0 1 3 14v-2.5zM3 11.5h14"/><circle cx="14" cy="13.5" r=".8" class="f"/>"#,
            Thin::Disk => r#"<path d="M5 3.5h8.5l3 3V15A1.5 1.5 0 0 1 15 16.5H5A1.5 1.5 0 0 1 3.5 15V5A1.5 1.5 0 0 1 5 3.5zM7 3.5v3.6h5V3.5M6.5 16.5v-5h7v5"/>"#,
        }
    }
}

type Point = (f32, f32);

/// One shape in the box: its lines, how wide they are stroked, or filled.
struct Shape {
    lines: Vec<Vec<Point>>,
    stroke: f32,
    filled: bool,
}

/// The coverage (0 to 255) of `icon` drawn `size` pixels wide and high; `whole`: its outlines filled too (the favourite's star).
pub fn mask(icon: Thin, size: usize, whole: bool) -> Vec<u8> {
    let scale = size as f32 / BOX;
    let shapes = shapes(icon.shapes());
    let mut mask = vec![0u8; size * size];
    for shape in &shapes {
        let lines: Vec<Vec<Point>> = shape.lines.iter().map(|line| line.iter().map(|&(x, y)| (x * scale, y * scale)).collect()).collect();
        let half = shape.stroke * scale / 2.0;
        for y in 0..size {
            for x in 0..size {
                let mut cover = if shape.filled || whole { inside(&lines, x as f32, y as f32) } else { 0.0 };
                if !shape.filled {
                    let far = lines.iter().map(|line| distance(line, (x as f32 + 0.5, y as f32 + 0.5))).fold(f32::MAX, f32::min);
                    cover = cover.max((half - far + 0.5).clamp(0.0, 1.0));
                }
                let kept = &mut mask[y * size + x];
                *kept = (*kept).max((cover * 255.0).round() as u8);
            }
        }
    }
    mask
}

/// How far `at` is from a line of points.
fn distance(line: &[Point], at: Point) -> f32 {
    let one = |a: Point, b: Point| {
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let length = dx * dx + dy * dy;
        let along = if length > 0.0 { (((at.0 - a.0) * dx + (at.1 - a.1) * dy) / length).clamp(0.0, 1.0) } else { 0.0 };
        (at.0 - a.0 - along * dx).hypot(at.1 - a.1 - along * dy)
    };
    match line {
        [] => f32::MAX,
        [only] => one(*only, *only),
        _ => line.windows(2).map(|pair| one(pair[0], pair[1])).fold(f32::MAX, f32::min),
    }
}

/// The share of the pixel (x, y) inside the lines (even and odd crossings, sixteen points).
fn inside(lines: &[Vec<Point>], x: f32, y: f32) -> f32 {
    let mut hits = 0;
    for row in 0..4 {
        for column in 0..4 {
            let (px, py) = (x + (column as f32 + 0.5) / 4.0, y + (row as f32 + 0.5) / 4.0);
            let mut odd = false;
            for line in lines {
                for (index, a) in line.iter().enumerate() {
                    let b = line[(index + 1) % line.len()];
                    if (a.1 > py) != (b.1 > py) && px < (b.0 - a.0) * (py - a.1) / (b.1 - a.1) + a.0 {
                        odd = !odd;
                    }
                }
            }
            hits += odd as i32;
        }
    }
    hits as f32 / 16.0
}

/// The shapes written in `text`: `path`, `rect` with its round corners, `circle`.
fn shapes(text: &str) -> Vec<Shape> {
    text.split('<').skip(1).map(|tag| {
        let value = |name: &str| {
            let at = tag.find(&format!(" {name}=\""))? + name.len() + 3;
            tag[at..].split('"').next()
        };
        let number = |name: &str| value(name).and_then(|value| value.parse::<f32>().ok()).unwrap_or(0.0);
        let lines = if tag.starts_with("path") {
            path(value("d").unwrap_or(""))
        } else if tag.starts_with("rect") {
            let (x, y, w, h, r) = (number("x"), number("y"), number("width"), number("height"), number("rx"));
            path(&format!("M{} {}H{}A{r} {r} 0 0 1 {} {}V{}A{r} {r} 0 0 1 {} {}H{}A{r} {r} 0 0 1 {} {}V{}A{r} {r} 0 0 1 {} {}Z",
                          x + r, y, x + w - r, x + w, y + r, y + h - r, x + w - r, y + h, x + r, x, y + h - r, y + r, x + r, y))
        } else {
            let (x, y, r) = (number("cx"), number("cy"), number("r"));
            vec![(0..=32).map(|step| (step as f32 / 32.0 * std::f32::consts::TAU).sin_cos()).map(|(sin, cos)| (x + r * cos, y + r * sin)).collect()]
        };
        Shape { lines, stroke: value("stroke-width").and_then(|value| value.parse().ok()).unwrap_or(STROKE), filled: value("class") == Some("f") }
    }).collect()
}

/// The numbers of a path's command: « -.8.5 » is two of them.
struct Numbers<'a> {
    text: &'a [u8],
    at: usize,
}

impl Numbers<'_> {
    fn blank(&mut self) {
        while self.text.get(self.at).is_some_and(|c| c.is_ascii_whitespace() || *c == b',') {
            self.at += 1;
        }
    }

    /// The next command's letter, when one stands here.
    fn letter(&mut self) -> Option<u8> {
        self.blank();
        let letter = *self.text.get(self.at)?;
        letter.is_ascii_alphabetic().then(|| {
            self.at += 1;
            letter
        })
    }

    fn done(&mut self) -> bool {
        self.blank();
        self.at >= self.text.len()
    }

    fn next(&mut self) -> f32 {
        self.blank();
        let from = self.at;
        let mut dot = false;
        while let Some(&c) = self.text.get(self.at) {
            let goes_on = c.is_ascii_digit() || c == b'-' && self.at == from || c == b'.' && !dot;
            if !goes_on {
                break;
            }
            dot |= c == b'.';
            self.at += 1;
        }
        self.at = self.at.max(from + 1);        // never the same place twice, whatever is written
        std::str::from_utf8(&self.text[from..self.at.min(self.text.len())]).ok().and_then(|word| word.parse().ok()).unwrap_or(0.0)
    }

    /// An arc's flag: one digit, which may touch what follows.
    fn flag(&mut self) -> bool {
        self.blank();
        self.at += 1;
        self.text.get(self.at - 1) == Some(&b'1')
    }
}

/// A path's lines, its curves and arcs cut into short ones.
fn path(text: &str) -> Vec<Vec<Point>> {
    let mut read = Numbers { text: text.as_bytes(), at: 0 };
    let mut lines: Vec<Vec<Point>> = Vec::new();
    let (mut at, mut start, mut control, mut command) = ((0.0f32, 0.0f32), (0.0, 0.0), None, b'M');
    while !read.done() {
        let named = read.letter();
        command = match (named, command) {
            (Some(letter), _) => letter,
            (None, b'M') => b'L',                   // more points after a « move » are lines
            (None, b'm') => b'l',
            (None, same) => same,
        };
        let near = if command.is_ascii_lowercase() { at } else { (0.0, 0.0) };
        let point = |read: &mut Numbers| (near.0 + read.next(), near.1 + read.next());
        let mut bend = None;
        match command.to_ascii_uppercase() {
            b'M' => {
                at = point(&mut read);
                start = at;
                lines.push(vec![at]);
                control = None;
                continue;
            }
            b'Z' => at = start,
            b'H' => at.0 = near.0 + read.next(),
            b'V' => at.1 = near.1 + read.next(),
            b'L' => at = point(&mut read),
            b'C' | b'S' => {
                let first = if command.eq_ignore_ascii_case(&b'C') { point(&mut read) } else {
                    control.map_or(at, |(x, y): Point| (2.0 * at.0 - x, 2.0 * at.1 - y))
                };
                let (second, end) = (point(&mut read), point(&mut read));
                if let Some(line) = lines.last_mut() {
                    line.extend((1..16).map(|step| {
                        let t = step as f32 / 16.0;
                        let u = 1.0 - t;
                        let mix = |a: f32, b: f32, c: f32, d: f32| u * u * u * a + 3.0 * u * u * t * b + 3.0 * u * t * t * c + t * t * t * d;
                        (mix(at.0, first.0, second.0, end.0), mix(at.1, first.1, second.1, end.1))
                    }));
                }
                (at, bend) = (end, Some(second));
            }
            b'A' => {
                let radius = read.next();
                let _ = (read.next(), read.next());     // the second radius is the same in our drawings, and a circle has no turn
                let (large, sweep) = (read.flag(), read.flag());
                let end = point(&mut read);
                if let Some(line) = lines.last_mut() {
                    arc(line, at, end, radius, large, sweep);
                }
                at = end;
            }
            _ => break,
        }
        control = bend;
        if let Some(line) = lines.last_mut() {
            line.push(at);
        }
    }
    lines
}

/// The points of a circle's arc from `a` to `b`, its two ends left out.
fn arc(line: &mut Vec<Point>, a: Point, b: Point, radius: f32, large: bool, sweep: bool) {
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let chord = dx.hypot(dy);
    if chord == 0.0 || radius == 0.0 {
        return;
    }
    let radius = radius.max(chord / 2.0);
    let away = (radius * radius - chord * chord / 4.0).max(0.0).sqrt() * if large == sweep { -1.0 } else { 1.0 };
    let centre = ((a.0 + b.0) / 2.0 - dy / chord * away, (a.1 + b.1) / 2.0 + dx / chord * away);
    let from = (a.1 - centre.1).atan2(a.0 - centre.0);
    let turn = std::f32::consts::TAU;
    let mut round = (b.1 - centre.1).atan2(b.0 - centre.0) - from;
    if sweep && round < 0.0 {
        round += turn;
    } else if !sweep && round > 0.0 {
        round -= turn;
    }
    let steps = (round.abs() / turn * 40.0).ceil().max(2.0) as i32;
    line.extend((1..steps).map(|step| from + round * step as f32 / steps as f32).map(|angle| (centre.0 + radius * angle.cos(), centre.1 + radius * angle.sin())));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_picture_is_drawn_whole_inside_its_box_at_each_scale() {
        for icon in Thin::ALL {
            for size in [14, 18, 23, 36] {
                let mask = mask(icon, size, false);
                let inked: Vec<usize> = mask.iter().enumerate().filter(|(_, cover)| **cover > 40).map(|(at, _)| at).collect();
                assert!(inked.len() > size / 2, "{icon:?} at {size}: something is drawn");
            }
            for shape in shapes(icon.shapes()) {
                let wide = if shape.filled { 0.0 } else { shape.stroke / 2.0 };
                let inside = |at: f32| at >= wide - 0.01 && at <= BOX - wide + 0.01;
                assert!(shape.lines.iter().flatten().all(|&(x, y)| inside(x) && inside(y)), "{icon:?}: nothing is cut at the box's edge");
            }
        }
    }

    #[test]
    fn a_path_reads_joined_numbers_and_flags_and_an_arc_ends_where_it_says() {
        let lines = path("M7.9 8a2.2 2.2 0 1 1 3.3 1.9c-.8.5-1.2 1-1.2 1.8");
        assert_eq!(lines.len(), 1);
        let last = *lines[0].last().unwrap();
        assert!((last.0 - 10.0).abs() < 0.001 && (last.1 - 11.7).abs() < 0.001, "{last:?}");
        assert!(lines[0].iter().any(|(x, y)| (x - 11.2).abs() < 0.001 && (y - 9.9).abs() < 0.001), "the arc's end");
        let round = path("M16.5 10a6.5 6.5 0 1 1-2-4.7");
        assert!(round[0].iter().all(|(x, y)| ((x - 10.0).hypot(y - 10.0) - 6.5).abs() < 0.25), "a circle around the middle: {round:?}");
    }
}
