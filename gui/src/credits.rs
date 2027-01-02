//! The credits (credits_demo.py): a gold and charcoal demo scene (a floor running to the horizon, a starfield, waves, two wire
//! cubes) behind the projects Retro-Recomp builds on, machine by machine, what it brings itself, its contributors and the
//! thanks, scrolling by themselves until the player takes over. A tracker song plays meanwhile (the converter's
//! credits_music.py); its four channels light the footer's meter. Slower PCs shed the costlier effects, never back and forth.

use crate::extras::{button, button_width, Hits, Scene, XAct};
use crate::gfx::Rect;
use crate::i18n::{Arg, Strings};
use crate::json::Json;
use crate::paint::{thumb, Paint};
use crate::text::Style;
use crate::theme::{mix, Rgb};
use std::time::Instant;
use winit::keyboard::{Key, NamedKey};

const HEADER: f32 = 84.0;
const BACKGROUND_SPEED: f32 = 4.0;
const STAGES: [&str; 3] = ["full", "light", "minimal"];
/// Frames a second under which a stage sheds to the next (full → light → minimal).
const SHED_FPS: [f32; 2] = [14.0, 11.0];
const RESTORE_FPS: f32 = 18.0;
/// One frame of the credits every so many ms (20 a second: enough for a slow scene, and a third less work).
pub const FRAME_MS: u64 = 50;
/// What Retro-Recomp itself brings, after the projects it builds on.
const OWN: [&str; 10] = ["credits_own_all", "credits_own_multiplayer", "credits_own_every_machine", "credits_own_snes", "credits_own_68k",
                         "credits_own_pce_gba", "credits_own_msx", "credits_own_amiga_scummvm", "credits_own_cores", "credits_own_new_machines"];

/// One project: its name, its address, the key of what it brings.
pub type Project = (&'static str, &'static str, &'static str);

/// The projects Retro-Recomp builds on, machine by machine: (project, address, key of its role). Each address opens on a
/// click. A machine joins when it is supported, or before when its upstreams are chosen and in use on a specialist's branch.
pub const REPOSITORIES: &[(&str, &[Project])] = &[
    ("Master System", &[
        ("mstan/smsggrecomp", "https://github.com/mstan/smsggrecomp", "credits_sms_recompiler"),
        ("mstan/z80-recomp-core", "https://github.com/mstan/z80-recomp-core", "credits_native_core"),
        ("superzazu/z80", "https://github.com/superzazu/z80", "credits_reference_cpu"),
    ]),
    ("Game Gear", &[
        ("mstan/smsggrecomp", "https://github.com/mstan/smsggrecomp", "credits_sms_recompiler"),
        ("mstan/z80-recomp-core", "https://github.com/mstan/z80-recomp-core", "credits_native_core"),
        ("superzazu/z80", "https://github.com/superzazu/z80", "credits_reference_cpu"),
    ]),
    ("MSX · MSX2 · MSX2+", &[
        ("mstan/smsggrecomp", "https://github.com/mstan/smsggrecomp", "credits_sms_recompiler"),
        ("mstan/z80-recomp-core", "https://github.com/mstan/z80-recomp-core", "credits_native_core"),
        ("superzazu/z80", "https://github.com/superzazu/z80", "credits_reference_cpu"),
        ("digital-sound-antiques/emu2413", "https://github.com/digital-sound-antiques/emu2413", "credits_msx_music"),
    ]),
    ("Game Boy", &[
        ("arcanite24/gb-recompiled", "https://github.com/arcanite24/gb-recompiled", "credits_recompiler"),
    ]),
    ("Nintendo NES", &[
        ("mstan/nesrecomp", "https://github.com/mstan/nesrecomp", "credits_recompiler"),
    ]),
    ("Mega Drive", &[
        ("mstan/segagenesisrecomp", "https://github.com/mstan/segagenesisrecomp", "credits_recompiler"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
    ]),
    ("Super Nintendo", &[
        ("RetroPortingToolKit/snesrecomp", "https://github.com/RetroPortingToolKit/snesrecomp", "credits_recompiler"),
    ]),
    ("Neo Geo", &[
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_hardware"),
        ("carmiker/lithogen", "https://github.com/carmiker/lithogen", "credits_cartridge_loader"),
        ("mstan/segagenesisrecomp", "https://github.com/mstan/segagenesisrecomp", "credits_68000"),
    ]),
    ("Capcom CPS-1", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_cps1_board"),
        ("aaronsgiles/ymfm", "https://github.com/aaronsgiles/ymfm", "credits_cps1_sound"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_cps1_cpu"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
    ]),
    ("Sharp X68000", &[
        ("hissorii/px68k", "https://github.com/hissorii/px68k", "credits_x68_hardware"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_x68_cpu"),
        ("mstan/segagenesisrecomp", "https://github.com/mstan/segagenesisrecomp", "credits_68000"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
        ("libretro/px68k-libretro", "https://github.com/libretro/px68k-libretro", "credits_x68_reference"),
    ]),
    ("Capcom CPS-2", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_cps2_board"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_cps1_cpu"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
    ]),
    ("Konami 68000 · GX400", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_konami_board"),
        ("aaronsgiles/ymfm", "https://github.com/aaronsgiles/ymfm", "credits_cps1_sound"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_cps1_cpu"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
    ]),
    ("Mitchell", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_mitchell_board"),
        ("aaronsgiles/ymfm", "https://github.com/aaronsgiles/ymfm", "credits_opll_sound"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_z80"),
    ]),
    ("Sega System 16 · System 18", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_sega_board"),
        ("aaronsgiles/ymfm", "https://github.com/aaronsgiles/ymfm", "credits_fm_sound"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_cps1_cpu"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
    ]),
    ("Sega System 24 · X Board · Y Board", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_sega_board"),
        ("aaronsgiles/ymfm", "https://github.com/aaronsgiles/ymfm", "credits_cps1_sound"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_cps1_cpu"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
    ]),
    ("Sega System 32", &[
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_sys32_board"),
        ("aaronsgiles/ymfm", "https://github.com/aaronsgiles/ymfm", "credits_fm_sound"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_z80"),
    ]),
    ("Mega-CD / Sega CD", &[
        ("mstan/segacdrecomp", "https://github.com/mstan/segacdrecomp", "credits_megacd_machine"),
        ("mstan/segagenesisrecomp", "https://github.com/mstan/segagenesisrecomp", "credits_megacd_genesis"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
        ("libretro/geolith-libretro", "https://github.com/libretro/geolith-libretro", "credits_z80"),
        ("rtissera/libchdr", "https://github.com/rtissera/libchdr", "credits_disc_decoders"),
    ]),
    ("Sega 32X", &[
        ("mstan/segagenesisrecomp", "https://github.com/mstan/segagenesisrecomp", "credits_recompiler"),
        ("mstan/sh2-recomp-core", "https://github.com/mstan/sh2-recomp-core", "credits_sh2"),
        ("ares-emulator/ares", "https://github.com/ares-emulator/ares", "credits_s32x_ares"),
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_s32x_mame"),
        ("YuutaTsubasa/ChaotixRecompiled", "https://github.com/YuutaTsubasa/ChaotixRecompiled", "credits_s32x_boot"),
    ]),
    ("Sega Saturn", &[
        ("mstan/saturnllr", "https://github.com/mstan/saturnllr", "credits_saturn_machine"),
        ("mstan/sh2-recomp-core", "https://github.com/mstan/sh2-recomp-core", "credits_sh2"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_68000"),
        ("rtissera/libchdr", "https://github.com/rtissera/libchdr", "credits_disc_decoders"),
    ]),
    ("Philips CD-i", &[
        ("vs-sr-dev/cdipc", "https://github.com/vs-sr-dev/cdipc", "credits_cdi_machine"),
        ("mstan/m68k-recomp-core", "https://github.com/mstan/m68k-recomp-core", "credits_cdi_rules"),
        ("rtissera/libchdr", "https://github.com/rtissera/libchdr", "credits_disc_decoders"),
    ]),
    ("PC Engine / TurboGrafx-16", &[
        ("rages4calm/pcenginerecomp", "https://github.com/rages4calm/pcenginerecomp", "credits_recompiler"),
    ]),
    ("PC Engine CD / TurboGrafx-CD", &[
        ("rages4calm/pcenginerecomp", "https://github.com/rages4calm/pcenginerecomp", "credits_recompiler"),
        ("rtissera/libchdr", "https://github.com/rtissera/libchdr", "credits_chd"),
    ]),
    ("Game Boy Advance", &[
        ("mstan/gbarecomp", "https://github.com/mstan/gbarecomp", "credits_recompiler"),
        ("mstan/arm-recomp-core", "https://github.com/mstan/arm-recomp-core", "credits_arm_core"),
        ("coolbho3k/emibios", "https://github.com/coolbho3k/emibios", "credits_gba_bios"),
    ]),
    ("Commodore 64", &[
        ("dirkwhoffmann/virtualc64", "https://github.com/dirkwhoffmann/virtualc64", "credits_c64_hardware"),
    ]),
    ("Commodore Amiga", &[
        ("RR-Chips · sanviler", "https://github.com/sanviler", "credits_rr_chips"),
        ("dirkwhoffmann/vAmiga", "https://github.com/dirkwhoffmann/vAmiga", "credits_amiga_hardware"),
        ("temisu/ancient", "https://github.com/temisu/ancient", "credits_amiga_crunchmania"),
    ]),
    ("Amiga CD32 · Commodore CDTV", &[
        ("dirkwhoffmann/vAmiga", "https://github.com/dirkwhoffmann/vAmiga", "credits_amiga_hardware"),
        ("RR-Chips · sanviler", "https://github.com/sanviler", "credits_rr_chips"),
        ("ilehtoranta/CopperScreen", "https://github.com/ilehtoranta/CopperScreen", "credits_cd32_drive"),
        ("mamedev/mame", "https://github.com/mamedev/mame", "credits_cdtv_drive"),
        ("rtissera/libchdr", "https://github.com/rtissera/libchdr", "credits_disc_decoders"),
    ]),
    ("Atari ST", &[
        ("hatari/hatari", "https://github.com/hatari/hatari", "credits_atarist_hardware"),
    ]),
    ("Nintendo 64", &[
        ("libretro/mupen64plus-libretro-nx", "https://github.com/libretro/mupen64plus-libretro-nx", "credits_n64_machine"),
    ]),
    ("Sony PlayStation", &[
        ("libretro/beetle-psx-libretro", "https://github.com/libretro/beetle-psx-libretro", "credits_psx_machine"),
        ("RetroPortingToolKit/psxrecomp", "https://github.com/RetroPortingToolKit/psxrecomp", "credits_sms_recompiler"),
    ]),
    ("Adventure (ScummVM)", &[
        ("scummvm/scummvm", "https://github.com/scummvm/scummvm", "credits_scummvm_engine"),
        ("freetype/freetype", "https://github.com/freetype/freetype", "credits_scummvm_font"),
    ]),
    ("LCD handhelds (Game & Watch)", &[
        ("madrigaldesign.it/sim", "https://www.madrigaldesign.it/sim/", "credits_gamewatch_simulations"),
        ("libretro/gw-libretro", "https://github.com/libretro/gw-libretro", "credits_gamewatch_engine"),
    ]),
];
/// A line under a machine's name: its terms, or where it stands (machine, key).
pub const NOTES: &[(&str, &str)] = &[("Sharp X68000", "credits_x68_status"), ("Adventure (ScummVM)", "credits_emulated"),
                                    ("LCD handhelds (Game & Watch)", "credits_gamewatch_status")];
/// People outside the project whose work is in it, oldest first: the name, the address of the contribution, the key of the
/// line that says what it brought. Shown after « Made by Retro-Recomp » (Arthur, 4 December 2026); a new contributor is one
/// row here and one line in the eight languages (retrorecomp/interface_strings/strings_help.py).
pub const CONTRIBUTORS: &[Project] = &[("popcar2", "https://github.com/popcar2", "credits_contributor_popcar2"),
                                       ("sanviler", "https://github.com/sanviler", "credits_contributor_sanviler")];
/// The credits' own links besides the projects and the contributors: the music's composer, the author and the site (shown
/// without its scheme: the wordmark at the very end opens it too).
pub const CHIPLOOM_URL: &str = "https://github.com/ArthurReboulSalze/ChipLoom";
/// The music line of the footer (Pixel Rush, made with ChipLoom): ChipLoom's page (Arthur, 17 December 2026).
pub const MUSIC_URL: &str = "https://arthurreboulsalze.github.io/ChipLoom/";
pub const SITE_NAME: &str = "retro-recomp.com";
pub const AUTHOR_URL: &str = "https://github.com/ArthurReboulSalze";

/// One piece of the scrolling list, laid out once for the stage's width.
struct Piece {
    y: i32,
    lines: Vec<String>,
    style: Style,
    colour: Rgb,
    link: Option<XAct>,
    /// A box's number in its top left corner (« 01 »), drawn in mono.
    number: bool,
    /// The wordmark, drawn with cells of this size (0: a text); it opens the site.
    wordmark: i32,
}

/// A box around a machine (or a section): its top and bottom.
struct Frame {
    top: i32,
    bottom: i32,
}

/// The automatic scroll (ScrollState): it waits, glides at 20 px a second, waits at each end and turns back; a gesture of
/// the player's sets it and it waits again before gliding on.
struct Glide {
    position: f32,
    maximum: f32,
    wait: f32,
    direction: f32,
}

impl Glide {
    fn manual(&mut self, position: f32) {
        self.position = position.clamp(0.0, self.maximum);
        self.wait = 1.5;
        if self.position >= self.maximum {
            self.direction = -1.0;
        } else if self.position <= 0.0 {
            self.direction = 1.0;
        }
    }

    fn tick(&mut self, seconds: f32, hovering: bool) {
        if hovering || self.maximum <= 0.0 {
            return;
        }
        if self.wait > 0.0 {
            self.wait = (self.wait - seconds).max(0.0);
            return;
        }
        self.position = (self.position + self.direction * seconds * 20.0).clamp(0.0, self.maximum);
        if self.position >= self.maximum || self.position <= 0.0 {
            self.direction = -self.direction;
            self.wait = 2.5;
        }
    }
}

/// The effects stage chosen from the frames drawn (EffectsGovernor): after a warm-up second, two-second windows; one under
/// the stage's floor sheds a stage for good; a remembered lighter stage is tried one richer once, after two strong windows.
struct Governor {
    stage: usize,
    shed: bool,
    tried_richer: bool,
    strong: u32,
    warm_until: f32,
    window_start: Option<f32>,
    frames: u32,
}

impl Governor {
    fn new(stage: usize, now: f32) -> Governor {
        Governor { stage, shed: false, tried_richer: false, strong: 0, warm_until: now + 1.0, window_start: None, frames: 0 }
    }

    fn reset(&mut self, now: f32) {
        self.warm_until = now + 1.0;
        self.window_start = None;
        self.frames = 0;
    }

    /// One frame drawn at `now`: the stage for the next ones.
    fn frame(&mut self, now: f32) -> usize {
        if now < self.warm_until {
            return self.stage;
        }
        let Some(start) = self.window_start else {
            self.window_start = Some(now);
            return self.stage;
        };
        self.frames += 1;
        let elapsed = now - start;
        if elapsed >= 2.0 {
            let fps = self.frames as f32 / elapsed;
            self.window_start = Some(now);
            self.frames = 0;
            if self.stage < 2 && fps < SHED_FPS[self.stage] {
                self.stage += 1;
                self.shed = true;
                self.strong = 0;
                self.reset(now);
            } else if self.stage > 0 && !self.shed && !self.tried_richer {
                self.strong = if fps >= RESTORE_FPS { self.strong + 1 } else { 0 };
                if self.strong >= 2 {
                    self.stage -= 1;
                    self.tried_richer = true;
                    self.reset(now);
                }
            }
        }
        self.stage
    }
}

pub struct Credits {
    pub title: String,
    pub muted: bool,
    pub status: String,
    pub values: Vec<f64>,
    levels: [f32; 4],
    glide: Glide,
    governor: Governor,
    started: Instant,
    last_frame: f32,
    pieces: Vec<Piece>,
    frames: Vec<Frame>,
    laid_for: (i32, u32),
    /// The band's logo at its drawn height.
    logo: Option<(i32, crate::gfx::Image)>,
    total: i32,
    stage_rect: Rect,
    bar: Rect,
    drag: Option<i32>,
    pub hits: Hits,
    stars: Vec<(f32, f32, f32, f32)>,
}

impl Credits {
    /// A place of the roll (0 its start, 1 its end), for a picture of it (the roll laid out once).
    #[cfg(test)]
    pub fn go_to(&mut self, share: f32) {
        self.glide.position = self.glide.maximum * share;
    }

    pub fn new(effects: &str) -> Credits {
        // the starfield: start radius, angle, phase, speed (a fixed seed, as credits_demo's Random(1975))
        let mut seed: u32 = 1975;
        let mut next = move || {
            seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
            (seed >> 8) as f32 / (1u32 << 24) as f32
        };
        let stars = (0..64).map(|_| ((0.015 + next() * 0.465).sqrt(), next() * std::f32::consts::TAU, next(), 0.65 + next() * 0.35)).collect();
        let stage = STAGES.iter().position(|name| *name == effects).unwrap_or(0);
        Credits {
            title: String::new(), muted: false, status: "starting".into(), values: vec![0.0; 10], levels: [0.0; 4],
            glide: Glide { position: 0.0, maximum: 0.0, wait: 2.0, direction: 1.0 }, governor: Governor::new(stage, 0.0),
            started: Instant::now(), last_frame: 0.0, pieces: Vec::new(), frames: Vec::new(), laid_for: (0, 0), logo: None,
            total: 1, stage_rect: Rect::default(), bar: Rect::default(), drag: None, hits: Hits::default(), stars,
        }
    }

    fn lay_out(&mut self, p: &mut Paint, strings: &Strings, width: i32, height: i32) {
        self.pieces.clear();
        self.frames.clear();
        let scale = p.s;
        let s = |points: f32| Style::ui(scale.pt(points));
        let b = |points: f32| Style::bold(scale.pt(points));
        let column = p.px(570.0).min(width - p.px(60.0));
        let room = column - p.px(35.0);
        let mut y = p.px(28.0);
        let text = |p: &mut Paint, pieces: &mut Vec<Piece>, words: &str, y: i32, style: Style, colour: Rgb, link: Option<XAct>, room: i32| -> i32 {
            let lines = p.text.wrap(words, room, style);
            let h = lines.len() as i32 * p.text.line_height(style);
            pieces.push(Piece { y, lines, style, colour, link, number: false, wordmark: 0 });
            h
        };
        let gold = p.pal.gold;
        let scene = Scene::of(&p.pal);
        let (white, muted) = (scene.text, scene.muted);
        y += text(p, &mut self.pieces, &strings.t("credits_intro"), y, s(10.0), muted, None, column) + p.px(26.0);
        let section = |p: &mut Paint, pieces: &mut Vec<Piece>, frames: &mut Vec<Frame>, y: &mut i32, index: Option<usize>, heading: &str, size: f32| {
            frames.push(Frame { top: *y, bottom: 0 });
            if let Some(index) = index {
                pieces.push(Piece { y: *y + p.px(15.0), lines: vec![format!("{:02}", index + 1)], style: Style::mono(p.s.pt(10.0)), colour: gold,
                                    link: None, number: true, wordmark: 0 });
            }
            let style = p.bold(size);
            let lines = p.text.wrap(heading, room, style);
            let h = lines.len() as i32 * p.text.line_height(style);
            pieces.push(Piece { y: *y + p.px(16.0), lines, style, colour: white, link: None, number: false, wordmark: 0 });
            *y += h + p.px(34.0);
        };
        let close = |p: &mut Paint, frames: &mut Vec<Frame>, y: &mut i32| {
            *y += p.px(5.0);
            if let Some(last) = frames.last_mut() {
                last.bottom = *y;
            }
            *y += p.px(25.0);
        };
        for (index, (machine, repositories)) in REPOSITORIES.iter().enumerate() {
            section(p, &mut self.pieces, &mut self.frames, &mut y, Some(index), &machine.to_uppercase(), 15.0);
            if let Some((_, key)) = NOTES.iter().find(|(name, _)| name == machine) {
                y += text(p, &mut self.pieces, &strings.t(key), y, s(9.0), muted, None, room) + p.px(15.0);
            }
            for &(project, url, role) in *repositories {
                y += text(p, &mut self.pieces, project, y, s(11.0), gold, Some(XAct::Open(url)), room) + p.px(3.0);
                y += text(p, &mut self.pieces, &strings.t(role), y, s(9.0), muted, None, room) + p.px(13.0);
            }
            close(p, &mut self.frames, &mut y);
        }
        // what Retro-Recomp itself brings: the consoles (before the colon) in gold, what was done below
        section(p, &mut self.pieces, &mut self.frames, &mut y, None, &strings.t("credits_own_title"), 15.0);
        y -= p.px(4.0);
        for key in OWN {
            let line = strings.t(key).replace('：', ":");
            let (label, rest) = match line.split_once(':') {
                Some((label, rest)) => (Some(label.trim().to_string()), rest.trim().to_string()),
                None => (None, line.trim().to_string()),
            };
            if let Some(label) = label {
                y += text(p, &mut self.pieces, &label, y, s(11.0), gold, None, room) + p.px(3.0);
            }
            let mut body = rest;
            if let Some(first) = body.chars().next() {
                body = first.to_uppercase().collect::<String>() + &body[first.len_utf8()..];
            }
            y += text(p, &mut self.pieces, &body, y, s(10.0), white, None, room) + p.px(14.0);
        }
        // the author in gold (it opens his GitHub), the AI models on the next line
        y += p.px(6.0);
        let line = strings.t("credits_own_ai");
        let (author, rest) = match line.find("Arthur Reboul Salze") {
            Some(name) => {
                let cut = [',', '，', '。'].iter().filter_map(|mark| line[name..].find(*mark).map(|at| at + name)).min();
                match cut {
                    Some(cut) => {
                        let after = &line[cut..];
                        let skip = after.chars().next().map_or(0, char::len_utf8);
                        (line[..cut].to_string(), after[skip..].trim().to_string())
                    }
                    None => (line.clone(), String::new()),
                }
            }
            None => (line.clone(), String::new()),
        };
        let mut used = text(p, &mut self.pieces, &author, y, s(8.0), gold, Some(XAct::Open(AUTHOR_URL)), room);
        if !rest.is_empty() {
            y += used + p.px(2.0);
            let mut rest = rest;
            if let Some(first) = rest.chars().next() {
                rest = first.to_uppercase().collect::<String>() + &rest[first.len_utf8()..];
            }
            used = text(p, &mut self.pieces, &rest, y, s(8.0), muted, None, room);
        }
        y += used + p.px(14.0);
        close(p, &mut self.frames, &mut y);
        if !CONTRIBUTORS.is_empty() {
            section(p, &mut self.pieces, &mut self.frames, &mut y, None, &strings.t("credits_contributors_title"), 13.0);
            y -= p.px(6.0);
            for &(name, url, role) in CONTRIBUTORS {
                y += text(p, &mut self.pieces, name, y, s(11.0), gold, Some(XAct::Open(url)), room) + p.px(3.0);
                y += text(p, &mut self.pieces, &strings.t(role), y, s(9.0), muted, None, room) + p.px(13.0);
            }
            y += text(p, &mut self.pieces, &strings.t("credits_contributors_feedback"), y + p.px(2.0), s(9.0), white, None, room) + p.px(15.0);
            y -= p.px(5.0);
            close(p, &mut self.frames, &mut y);
        }
        // the wordmark (it opens the site), then « Keep your games alive »: no motto between them, the two would say the same
        // (Arthur, 14 Dec 2026); the terms, the links (the notices, the music), and the site's address as the roll's last line
        // (Arthur, 16 Dec 2026)
        let cell = p.px(4.0).max(2);
        y += p.px(20.0);
        self.pieces.push(Piece { y, lines: Vec::new(), style: s(8.0), colour: white, link: Some(XAct::Open(crate::extras::SITE_URL)), number: false, wordmark: cell });
        y += 8 * cell + p.px(22.0);
        y += text(p, &mut self.pieces, &strings.t("credits_thanks"), y, b(17.0), white, None, room) + p.px(18.0);
        y += text(p, &mut self.pieces, &strings.t("credits_license"), y, s(9.0), muted, None, room) + p.px(8.0);
        y += text(p, &mut self.pieces, &strings.t("credits_game_names"), y, s(9.0), muted, None, room) + p.px(20.0);
        y += text(p, &mut self.pieces, "libxmp-lite  /  miniaudio", y, s(9.0), gold, Some(XAct::Notices), room) + p.px(6.0);
        // the site's address once, larger, a little under the music's link (Arthur, 16 Dec 2026: no small copy above it)
        y += text(p, &mut self.pieces, "ChipLoom", y, s(9.0), gold, Some(XAct::Open(CHIPLOOM_URL)), room) + p.px(16.0);
        y += text(p, &mut self.pieces, SITE_NAME, y, b(12.0), gold, Some(XAct::Open(crate::extras::SITE_URL)), room);
        self.total = y + p.px(80.0).max(height * 35 / 100);
        self.glide.maximum = (self.total - height).max(0) as f32;
        self.glide.position = self.glide.position.min(self.glide.maximum);
    }

    /// Draw a frame; `now` the seconds since the panel opened. Returns the stage when it changed (to remember).
    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), strings: &Strings, version: &str, logo: Option<&crate::gfx::Image>) -> Option<&'static str> {
        self.hits.clear();
        let now = self.started.elapsed().as_secs_f32();
        if now - self.last_frame > 0.5 {
            self.governor.reset(now); // it was not drawn (hidden, covered): not slowness
        }
        let delta = (now - self.last_frame).min(0.1);
        self.last_frame = now;
        let scene = Scene::of(&p.pal);
        let default = p.pal.default_look;
        let w = p.px(760.0).min(size.0 - p.px(24.0));
        let h = p.px(620.0).min(size.1 - p.px(24.0));
        let frame = Rect::new((size.0 - w) / 2, (size.1 - h) / 2, w, h);
        let under = p.c.corners_under(frame, p.card_radius());
        p.card(frame, scene.gold, scene.background);
        self.hits.card = frame;
        let inner = frame.inset(1, 1);
        let saved = p.c.clip;
        p.c.clip = saved.intersect(inner);
        // the header band
        let header_h = p.px(HEADER);
        let band = Rect::new(inner.x, inner.y, inner.w, header_h);
        self.header(p, band, &scene, logo);
        // the footer
        let foot_h = p.px(36.0);
        let foot = Rect::new(inner.x, inner.bottom() - foot_h, inner.w, foot_h);
        // the stage between them
        let bar_w = p.px(10.0);
        self.stage_rect = Rect::new(inner.x, band.bottom(), inner.w - bar_w, foot.y - band.bottom());
        self.bar = Rect::new(self.stage_rect.right(), self.stage_rect.y, bar_w, self.stage_rect.h);
        if self.laid_for != (self.stage_rect.w, p.s.0.to_bits()) {
            self.lay_out(p, strings, self.stage_rect.w, self.stage_rect.h);
            self.laid_for = (self.stage_rect.w, p.s.0.to_bits());
            self.governor.reset(now); // a resize's hitch is not slowness
        }
        let hovering = self.hits.hover.is_some() || self.drag.is_some();
        self.glide.tick(delta, hovering);
        let playing = self.status == "playing" && !self.muted;
        let pulse = if playing { self.values.iter().skip(8).cloned().fold(0.0, f64::max) as f32 / 32768.0 } else { 0.0 };
        let stage = self.governor.stage;
        p.c.fill(self.stage_rect, scene.background);
        p.c.clip = saved.intersect(self.stage_rect);
        self.scene(p, &scene, default, now, pulse, stage);
        self.list(p, &scene, default);
        p.c.clip = saved.intersect(inner);
        p.scrollbar(self.bar, self.glide.position, self.stage_rect.h as f32, self.total as f32, self.drag.is_some());
        self.footer(p, foot, &scene, strings, version, delta, playing);
        p.c.clip = saved;
        p.close_card(frame, scene.gold, &under);
        let before = self.governor.stage;
        let after = self.governor.frame(now);
        (after != before).then(|| STAGES[after])
    }

    fn header(&mut self, p: &mut Paint, band: Rect, scene: &Scene, logo: Option<&crate::gfx::Image>) {
        let header_h = band.h;
        let step = p.px(4.0).max(1);
        let mut y = 0;
        while y < header_h {
            let shade = (20.0 + 10.0 * (y as f32 / header_h as f32 * std::f32::consts::PI).sin()) as u32;
            let colour = if p.pal.default_look { shade << 16 | shade << 8 | shade } else { mix(scene.background, p.pal.header, 0.5 + (shade as f32 - 20.0) / 20.0) };
            p.c.fill(Rect::new(band.x, band.y + y, band.w, step), colour);
            y += step;
        }
        // the logo in the middle; the wordmark closes the roll (Arthur, 14 Dec 2026)
        if let Some(logo) = logo {
            let height = p.px(61.2); // 68 until 16 Dec 2026: a tenth smaller (Arthur)
            if self.logo.as_ref().is_none_or(|(drawn, _)| *drawn != height) {
                let width = (logo.width as f32 * height as f32 / logo.height as f32).round().max(1.0);
                self.logo = Some((height, crate::looks::logo(&crate::png::resize(logo, width as usize, height as usize), &p.pal)));
            }
            if let Some((_, picture)) = &self.logo {
                // its letters in the middle: the little squares past them do not count
                let letters = (picture.width as f32 * crate::looks::LOGO_LETTERS).round() as i32;
                p.c.image(picture, band.x + (band.w - letters) / 2, band.y + (header_h - p.px(2.0) - height) / 2);
            }
        }
        // the sound button alone at the right, in the band's middle: the music's credit is at the end of the roll (16 Dec 2026)
        let right = band.right() - p.px(18.0);
        let size = p.px(18.0);
        let mute = Rect::new(right - size, band.y + (header_h - p.px(2.0) - size) / 2, size, size);
        if self.hits.is(&XAct::Mute) {
            p.c.fill(mute, mix(scene.background, scene.gold, 0.2));
        }
        speaker(p, mute, scene.gold, self.muted);
        self.hits.push(mute, XAct::Mute);
        // the lower edge, still (no moving gleam and no bar under it: Arthur, 31 December 2026)
        p.c.fill(Rect::new(band.x, band.bottom() - p.px(2.0), band.w, p.px(1.0).max(1)), scene.gold_share(0x574925, 0.4, p.pal.default_look));
    }

    /// The demo scene behind the list: the floor always, the stars and waves unless minimal, the cubes only in full.
    fn scene(&mut self, p: &mut Paint, scene: &Scene, default: bool, t: f32, pulse: f32, stage: usize) {
        let r = self.stage_rect;
        let (ox, oy, width, height) = (r.x as f32, r.y as f32, r.w as f32, r.h as f32);
        let motion = t * BACKGROUND_SPEED;
        let horizon = height * 0.66;
        let grid = scene.gold_share(0x332c1d, 0.18, default);
        for i in 0..15 {
            let bottom = width * (i as f32 - 7.0) / 5.0 + width / 2.0;
            p.c.line((ox + width / 2.0 + (bottom - width / 2.0) * 0.035, oy + horizon), (ox + bottom, oy + height + 5.0), 1.0, grid);
        }
        for i in 0..14 {
            let z = ((i as f32 / 14.0 + motion * 0.05) % 1.0).powi(2);
            let y = oy + horizon + (height - horizon) * z;
            p.c.line((ox, y), (ox + width, y), 1.0, grid);
        }
        if stage == 2 {
            return;
        }
        let (cx, cy) = (width * 0.5, height * 0.46);
        for &(start, angle, phase, speed) in &self.stars {
            let (dx, dy) = (angle.cos(), angle.sin());
            let edge = (if dx > 0.0 { width - cx } else { cx } / dx.abs().max(0.0001)).min(if dy > 0.0 { height - cy } else { cy } / dy.abs().max(0.0001));
            let progress = (phase + t * speed) % 1.0;
            let depth = 1.0 - (1.0 - start) * progress;
            let head = start / depth;
            let mut tail = start / (depth + (1.0 - start) * speed * 0.045);
            tail = tail.max(head - (28.0f32).min(height * 0.065) / edge.max(1.0)).min(head);
            let fade = (progress / 0.10).min((1.0 - progress) / 0.05).min(1.0);
            let shade = (head * fade * 15.0) as u32;
            let colour = if default { (48 + shade * 8) << 16 | (47 + shade * 8) << 8 | (43 + shade * 7) } else { mix(scene.background, scene.star, (head * fade).min(1.0)) };
            p.c.line((ox + cx + dx * edge * tail, oy + cy + dy * edge * tail), (ox + cx + dx * edge * head, oy + cy + dy * edge * head),
                     1.0 + head * 0.9, colour);
        }
        for (layer, (literal, share)) in [(0x3e351fu32, 0.22f32), (0x6c5628, 0.4), (0x423a28, 0.22)].into_iter().enumerate() {
            let colour = scene.gold_share(literal, share, default);
            let mut last: Option<(f32, f32)> = None;
            let mut x = 0.0;
            while x <= width + 9.0 {
                let mut y = height * 0.36 + (x * 0.012 + motion * 0.65 + layer as f32 * 0.35).sin() * (20.0 + pulse * 10.0);
                y += (x * 0.006 - motion * 0.4).sin() * 22.0;
                if let Some(from) = last {
                    p.c.line(from, (ox + x, oy + y), 1.0, colour);
                }
                last = Some((ox + x, oy + y));
                x += 9.0;
            }
        }
        if stage != 0 {
            return;
        }
        // two cubes travel across the stage and reflect at its edges, nearer and farther
        const VERTICES: [(f32, f32, f32); 8] = [(-1.0, -1.0, -1.0), (-1.0, -1.0, 1.0), (-1.0, 1.0, -1.0), (-1.0, 1.0, 1.0), (1.0, -1.0, -1.0),
                                                 (1.0, -1.0, 1.0), (1.0, 1.0, -1.0), (1.0, 1.0, 1.0)];
        for side in 0..2 {
            let angle = motion * 0.30 + side as f32 * 1.5;
            let near = 0.5 + 0.5 * (t * if side == 0 { 0.76 } else { 0.59 } + side as f32 * 2.1).sin();
            let distance = 5.4 - 3.5 * near;
            let radius = 100.0f32.min(width * 0.12).min(height * 0.22);
            let projected: Vec<(f32, f32)> = VERTICES.iter().map(|&(x, y, z)| {
                let a = x * angle.cos() - z * angle.sin();
                let b = x * angle.sin() + z * angle.cos();
                let yy = y * (angle * 0.7).cos() - b * (angle * 0.7).sin();
                let zz = y * (angle * 0.7).sin() + b * (angle * 0.7).cos();
                let scale = radius / (distance + zz * 0.17);
                (a * scale, yy * scale)
            }).collect();
            let (xmin, xmax) = projected.iter().fold((f32::MAX, f32::MIN), |(lo, hi), point| (lo.min(point.0), hi.max(point.0)));
            let (ymin, ymax) = projected.iter().fold((f32::MAX, f32::MIN), |(lo, hi), point| (lo.min(point.1), hi.max(point.1)));
            let travel_x = 1.0 - ((t * if side == 0 { 0.145 } else { 0.119 } + side as f32 * 1.13) % 2.0 - 1.0).abs();
            let travel_y = 1.0 - ((t * if side == 0 { 0.181 } else { 0.153 } + 0.45 + side as f32 * 0.83) % 2.0 - 1.0).abs();
            let centre_x = 3.0 - xmin + (width - 6.0 - (xmax - xmin)).max(0.0) * travel_x;
            let centre_y = 3.0 - ymin + (height - 6.0 - (ymax - ymin)).max(0.0) * travel_y;
            let shade = (near * 20.0) as u32;
            let colour = if default { (58 + shade * 4) << 16 | (49 + shade * 3) << 8 | (31 + shade) } else { mix(scene.background, scene.gold, 0.3 + near * 0.25) };
            for a in 0..8 {
                for b in a + 1..8 {
                    let (va, vb) = (VERTICES[a], VERTICES[b]);
                    let differ = (va.0 != vb.0) as u8 + (va.1 != vb.1) as u8 + (va.2 != vb.2) as u8;
                    if differ == 1 {
                        let (pa, pb) = (projected[a], projected[b]);
                        p.c.line((ox + centre_x + pa.0, oy + centre_y + pa.1), (ox + centre_x + pb.0, oy + centre_y + pb.1), 1.0, colour);
                    }
                }
            }
        }
    }

    /// The list, moved up by the scroll: the boxes, then the pieces centred in the column.
    fn list(&mut self, p: &mut Paint, scene: &Scene, default: bool) {
        let r = self.stage_rect;
        let offset = r.y - self.glide.position.round() as i32;
        let column = p.px(570.0).min(r.w - p.px(60.0));
        let (left, right) = (r.x + (r.w - column) / 2, r.x + (r.w + column) / 2);
        let middle = r.x + r.w / 2;
        let rule = scene.gold_share(0x584b2a, 0.35, default);
        let edge = scene.gold_share(0x33302a, 0.15, default);
        for frame in &self.frames {
            let (top, bottom) = (frame.top + offset, frame.bottom + offset);
            if bottom < r.y || top > r.bottom() {
                continue;
            }
            p.c.fill(Rect::new(left, top, right - left, 1), rule);
            p.c.fill(Rect::new(left, top, p.px(44.0), p.px(2.0).max(1)), scene.gold);
            p.c.fill(Rect::new(left, top, 1, bottom - top), edge);
            p.c.fill(Rect::new(right - 1, top, 1, bottom - top), edge);
            p.c.fill(Rect::new(left, bottom, right - left, 1), edge);
        }
        for piece in &self.pieces {
            let line_h = p.text.line_height(piece.style);
            let top = piece.y + offset;
            let h = if piece.wordmark > 0 { 8 * piece.wordmark } else { line_h * piece.lines.len() as i32 };
            if top + h < r.y || top > r.bottom() {
                continue;
            }
            if piece.wordmark > 0 {
                let (cells, width) = crate::theme::wordmark();
                let (cell, x) = (piece.wordmark, middle - width * piece.wordmark / 2);
                let hover = piece.link.as_ref().is_some_and(|link| self.hits.is(link));
                let letters = if hover { scene.gold_hover } else { piece.colour };
                for (column, row, hyphen) in cells {
                    p.c.fill(Rect::new(x + column * cell, top + row * cell, cell, cell), if hyphen { scene.gold } else { letters });
                }
                if let Some(link) = &piece.link {
                    let area = Rect::new(x, top, width * cell, h).intersect(r);
                    if !area.is_empty() {
                        self.hits.push(area, link.clone());
                    }
                }
                continue;
            }
            if piece.number {
                p.text.draw(p.c, &piece.lines[0], left + p.px(8.0), top, piece.style, piece.colour);
                continue;
            }
            let hover = piece.link.as_ref().is_some_and(|link| self.hits.is(link));
            let colour = if hover { scene.gold_hover } else { piece.colour };
            let mut widest = 0;
            for (index, line) in piece.lines.iter().enumerate() {
                let w = p.text.width(line, piece.style);
                widest = widest.max(w);
                p.text.draw(p.c, line, middle - w / 2, top + index as i32 * line_h, piece.style, colour);
            }
            if let Some(link) = &piece.link {
                let area = Rect::new(middle - widest / 2, top, widest, h).intersect(r);
                if !area.is_empty() {
                    self.hits.push(area, link.clone());
                }
            }
        }
    }

    fn footer(&mut self, p: &mut Paint, foot: Rect, scene: &Scene, strings: &Strings, version: &str, delta: f32, playing: bool) {
        p.c.fill(foot, scene.card);
        let pad = p.px(14.0);
        // the meter: four channels of eight steps, rising with the song and falling slowly
        let off = scene.gold_share(0x39352b, 0.12, p.pal.default_look);
        let bright = if p.pal.default_look { 0xf2d887 } else { scene.gold_hover };
        let (step_w, step_h) = (p.px(6.0).max(2), p.px(1.0).max(1));
        let meter_x = foot.x + pad;
        let base = foot.y + foot.h / 2 + p.px(8.0);
        for channel in 0..4 {
            let target = if playing { self.values.get(4 + channel).copied().unwrap_or(0.0) as f32 / 64.0 } else { 0.0 };
            self.levels[channel] = target.max(self.levels[channel] - delta * 1.8);
            for step in 0..8 {
                let lit = (step as f32) / 8.0 < self.levels[channel];
                let colour = if lit { if step < 6 { scene.gold } else { bright } } else { off };
                let x = meter_x + channel as i32 * p.px(9.0);
                p.c.fill(Rect::new(x, base - step * p.px(2.0) - step_h, step_w, step_h), colour);
            }
        }
        // the buttons and the version at the right
        let small = p.ui(8.0);
        let version = format!("v{version}");
        let version_w = p.text.width(&version, small);
        let right = foot.right() - pad;
        p.text.draw(p.c, &version, right - version_w, foot.y + (foot.h - p.text.line_height(small)) / 2, small, scene.version);
        let button_h = p.px(24.0);
        let mut x = right - version_w - p.px(10.0);
        for (words, act) in [(strings.t("close"), XAct::Close), (strings.t("credits_notices"), XAct::Notices)] {
            let w = button_width(p, &words) - p.px(12.0);
            x -= w;
            button(p, &mut self.hits, Rect::new(x, foot.y + (foot.h - button_h) / 2, w, button_h), &words, act, false, false);
            x -= p.px(6.0);
        }
        // the track and where it stands, cut first when the footer is narrow
        let body = p.ui(9.0);
        let track_x = meter_x + p.px(36.0) + p.px(9.0);
        let room = (x - track_x - p.px(8.0)).max(0);
        let title_w = p.text.width(&self.title, body).min(room);
        p.text_left(Rect::new(track_x, foot.y, title_w, foot.h), &self.title, body, scene.text);
        let mut info = match self.status.as_str() {
            "playing" => {
                let figure = |index: usize| format!("{:02X}", self.values.get(index).copied().unwrap_or(0.0) as i64);
                strings.f("credits_module_info", &[("pattern", Arg::S(figure(1))), ("row", Arg::S(figure(2)))])
            }
            "unavailable" => strings.t("credits_audio_missing"),
            _ => strings.t("credits_audio_starting"),
        };
        if self.governor.stage != 0 {
            info += &format!(" · {}", strings.t("credits_effects_reduced"));
        }
        let info_x = track_x + title_w + p.px(8.0);
        let info_w = p.text.width(&info, small).min((x - info_x - p.px(8.0)).max(0));
        p.text_left(Rect::new(info_x, foot.y, (x - info_x - p.px(8.0)).max(0), foot.h), &info, small, scene.muted);
        // the whole line opens ChipLoom's page (a pointer and a tooltip over it, extras_app)
        self.hits.push(Rect::new(track_x, foot.y, info_x + info_w - track_x, foot.h), XAct::Open(MUSIC_URL));
    }

    /// The pointer is on the music line.
    pub fn on_music(&self) -> bool {
        self.hits.hover == Some(XAct::Open(MUSIC_URL))
    }

    pub fn moved(&mut self, x: i32, y: i32) -> bool {
        if let Some(grab) = self.drag {
            let (_, h) = thumb(self.bar, 0.0, self.stage_rect.h as f32, self.total as f32);
            let room = (self.bar.h - h).max(1) as f32;
            let share = ((y - grab - self.bar.y) as f32 / room).clamp(0.0, 1.0);
            self.glide.manual(share * self.glide.maximum);
            return true;
        }
        self.hits.moved(x, y)
    }

    pub fn press(&mut self, x: i32, y: i32) -> Option<XAct> {
        if self.bar.contains(x, y) {
            let (top, h) = thumb(self.bar, self.glide.position, self.stage_rect.h as f32, self.total as f32);
            if y < top {
                self.glide.manual(self.glide.position - self.stage_rect.h as f32 * 0.8);
            } else if y >= top + h {
                self.glide.manual(self.glide.position + self.stage_rect.h as f32 * 0.8);
            } else {
                self.drag = Some(y - top);
            }
            return None;
        }
        self.hits.at(x, y)
    }

    pub fn release(&mut self) {
        self.drag = None;
    }

    pub fn wheel(&mut self, lines: i32, step: f32) {
        self.glide.manual(self.glide.position - lines as f32 * step);
    }

    pub fn key(&mut self, key: &Key, step: f32) -> Option<XAct> {
        let position = self.glide.position;
        match key {
            Key::Named(NamedKey::Escape) => return Some(XAct::Close),
            Key::Named(NamedKey::ArrowUp) => self.glide.manual(position - step),
            Key::Named(NamedKey::ArrowDown) => self.glide.manual(position + step),
            Key::Named(NamedKey::PageUp) => self.glide.manual(position - step * 7.5),
            Key::Named(NamedKey::PageDown) => self.glide.manual(position + step * 7.5),
            Key::Named(NamedKey::Home) => self.glide.manual(0.0),
            Key::Named(NamedKey::End) => self.glide.manual(f32::MAX),
            _ => {}
        }
        None
    }

    /// The music's state as the converter tells it (`music` events).
    pub fn music(&mut self, event: &Json) {
        self.status = event.get("status").str().to_string();
        self.values = event.get("values").arr().iter().map(Json::num).collect();
    }
}

/// The sound button's picture: a speaker, with waves while the song plays, crossed out while muted.
fn speaker(p: &mut Paint, rect: Rect, colour: Rgb, muted: bool) {
    let (x, y, s) = (rect.x as f32, rect.y as f32, rect.w as f32 / 16.0);
    let w = (1.4 * s).max(1.0);
    p.c.fill(Rect::new((x + 2.0 * s) as i32, (y + 6.0 * s) as i32, (3.0 * s).ceil() as i32, (4.0 * s).ceil() as i32), colour);
    for (from, to) in [((5.0, 6.0), (9.0, 2.5)), ((9.0, 2.5), (9.0, 13.5)), ((9.0, 13.5), (5.0, 10.0))] {
        p.c.line((x + from.0 * s, y + from.1 * s), (x + to.0 * s, y + to.1 * s), w, colour);
    }
    if muted {
        p.c.line((x + 11.0 * s, y + 5.5 * s), (x + 15.0 * s, y + 10.5 * s), w, colour);
        p.c.line((x + 15.0 * s, y + 5.5 * s), (x + 11.0 * s, y + 10.5 * s), w, colour);
    } else {
        p.c.line((x + 11.5 * s, y + 5.5 * s), (x + 12.5 * s, y + 8.0 * s), w, colour);
        p.c.line((x + 12.5 * s, y + 8.0 * s), (x + 11.5 * s, y + 10.5 * s), w, colour);
        p.c.line((x + 13.5 * s, y + 3.5 * s), (x + 15.0 * s, y + 8.0 * s), w, colour);
        p.c.line((x + 15.0 * s, y + 8.0 * s), (x + 13.5 * s, y + 12.5 * s), w, colour);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_glide_waits_turns_at_the_ends_and_a_gesture_takes_over() {
        let mut glide = Glide { position: 0.0, maximum: 100.0, wait: 2.0, direction: 1.0 };
        glide.tick(1.0, false);
        assert_eq!(glide.position, 0.0);
        glide.tick(1.0, false);
        glide.tick(1.0, false);
        assert_eq!(glide.position, 20.0);
        glide.tick(1.0, true);
        assert_eq!(glide.position, 20.0);
        glide.manual(500.0);
        assert_eq!((glide.position, glide.direction, glide.wait), (100.0, -1.0, 1.5));
    }

    #[test]
    fn a_slow_scene_sheds_a_stage_for_good() {
        let mut governor = Governor::new(0, 0.0);
        let mut now = 1.0;
        while now < 8.0 {
            governor.frame(now);
            now += 0.1; // 10 frames a second
        }
        assert_eq!(governor.stage, 2);
        let mut fast = Governor::new(1, 0.0);
        let mut now = 1.0;
        while now < 10.0 {
            fast.frame(now);
            now += 1.0 / 60.0;
        }
        assert_eq!(fast.stage, 0); // a remembered lighter stage is tried one richer, once
    }

    #[test]
    fn the_wordmark_opens_the_site_and_the_roll_ends_on_its_address() {
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = crate::text::Text::load(&assets, false).unwrap();
        let mut pixels = vec![0u32; 1120 * 940];
        let mut canvas = crate::gfx::Canvas::new(&mut pixels, 1120, 940);
        let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut Default::default(), pal: crate::theme::Palette::named(""),
                                s: crate::paint::Scale(1.0) };
        let mut credits = Credits::new("minimal");
        credits.lay_out(&mut paint, &Strings::default(), 1000, 700);
        let site = Some(XAct::Open(crate::extras::SITE_URL));
        let wordmark = credits.pieces.iter().position(|piece| piece.wordmark > 0).unwrap();
        assert_eq!(credits.pieces[wordmark].link, site, "the wordmark opens the site");
        assert_eq!(credits.pieces[wordmark + 1].lines.join(" "), "credits_thanks", "« Keep the games alive » right under it");
        let tail: Vec<_> = credits.pieces.iter().rev().take(3).map(|piece| (piece.lines.join(" "), piece.link.clone())).collect();
        assert_eq!(tail, [(SITE_NAME.to_string(), site.clone()), ("ChipLoom".to_string(), Some(XAct::Open(CHIPLOOM_URL))),
                          ("libxmp-lite  /  miniaudio".to_string(), Some(XAct::Notices))], "the address is the last line, after the links");
        assert_eq!(credits.pieces.iter().filter(|piece| piece.lines.join(" ") == SITE_NAME).count(), 1, "the address once");
        assert!(credits.pieces.iter().all(|piece| piece.y <= credits.pieces.last().unwrap().y));
        assert_eq!(crate::extras::SITE_URL.trim_end_matches('/'), format!("https://{SITE_NAME}"));
    }

    #[test]
    fn every_credit_has_an_address_and_a_line_in_the_converters_strings() {
        let strings = crate::i18n::converter_strings();
        let projects = REPOSITORIES.iter().flat_map(|(_, projects)| projects.iter()).chain(CONTRIBUTORS);
        for &(name, address, key) in projects {
            assert!(address.starts_with("https://"), "{name}: {address}");
            assert!(strings.contains(&format!("'{key}':")), "{key} is not in retrorecomp/interface_strings");
        }
        for (machine, key) in NOTES {
            assert!(REPOSITORIES.iter().any(|(name, _)| name == machine), "{machine}: a note under no machine");
            assert!(strings.contains(&format!("'{key}':")), "{key} is not in retrorecomp/interface_strings");
        }
    }
}
