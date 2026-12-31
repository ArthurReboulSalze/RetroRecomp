//! The frames and the clock: when to draw what, the band alone or the whole, the window's own size and place.

use super::*;

impl App {
    pub(super) fn paint(&mut self) {
        let spinning = self.option_spinning();
        let alone = self.credits_alone();
        let stale = self.stale.replace(false);
        let (band, names) = (self.band_frame.replace(false), self.names_frame.replace(false));
        if (band || names) && !stale && (!band || self.paint_band_frame()) && (!names || self.paint_names()) {
            return;
        }
        let (Some(window), Some(surface), Some(text)) = (&self.window, &mut self.surface, &mut self.text) else { return };
        let size = window.inner_size();
        let (Some(width), Some(height)) = (NonZeroU32::new(size.width), NonZeroU32::new(size.height)) else { return };
        if surface.resize(width, height).is_err() {
            return;
        }
        let Ok(mut buffer) = surface.buffer_mut() else { return };
        let s = Scale(self.scale);
        let dimensions = (size.width as i32, size.height as i32);
        self.layout = view::layout(&self.ui, text, s, dimensions);
        self.layout_key = layout_key(&self.ui, dimensions, self.scale);
        crate::options::clamp_scrolls(&mut self.ui.options, &self.layout);
        let last = self.ui.queue.rows.len().saturating_sub(self.layout.rows_shown);
        self.ui.table_first = self.ui.table_first.min(last);
        if self.ui.converting && !self.ui.held || spinning || self.ui.games.open && self.ui.games.spinning() || self.ui.doing_turns() {
            self.ui.spin = (self.started.elapsed().as_secs_f32() * 1.1).fract();
        }
        let pal = self.ui.pal;
        let layout = self.layout.clone();
        // the window under the credits is drawn and veiled once, then copied: their frames cost their own card only
        let top = if alone { self.ui.extras.panels.pop() } else { None };
        if top.is_none() || stale || self.backdrop.len() != buffer.len() {
            let mut canvas = Canvas::new(&mut buffer, dimensions.0, dimensions.1);
            self.ui.dress(&mut canvas);
            let mut paint = Paint { c: &mut canvas, text, icons: &mut self.icons, pal, s };
            view::paint(&mut self.ui, &layout, &mut paint);
            if top.is_some() {
                crate::extras_app::dim(&mut paint, dimensions);
            }
        }
        match top {
            None => self.backdrop = Vec::new(),
            Some(crate::extras_app::Panel::Credits(mut credits)) => {
                if stale || self.backdrop.len() != buffer.len() {
                    self.backdrop = buffer.to_vec();
                } else {
                    buffer.copy_from_slice(&self.backdrop);
                }
                let mut canvas = Canvas::new(&mut buffer, dimensions.0, dimensions.1);
                self.ui.dress(&mut canvas);
                let mut paint = Paint { c: &mut canvas, text, icons: &mut self.icons, pal, s };
                let stage = credits.paint(&mut paint, dimensions, &self.ui.strings, &self.ui.version, self.ui.logo.as_ref());
                self.ui.extras_stage = stage.or(self.ui.extras_stage);
                self.ui.extras.panels.push(crate::extras_app::Panel::Credits(credits));
            }
            Some(other) => self.ui.extras.panels.push(other),
        }
        let _ = buffer.present();
        self.refresh_hover();
    }

    /// The band alone is on view: nothing over it, so a tile that plays can be drawn again by itself.
    fn band_bare(&self) -> bool {
        let ui = &self.ui;
        ui.ready && !ui.wall.open && !ui.mp.modal() && ui.overlay.is_none() && ui.tooltip.is_none() && ui.covers.is_none() && ui.board.is_none()
            && ui.memory.is_none() && ui.extras.panels.is_empty() && !self.layout.band.tiles.is_empty()
    }

    /// One frame of the band's plays: the moving tiles drawn again over the last picture, and nothing else. False when that
    /// picture is not there any more (the whole window is then drawn).
    fn paint_band_frame(&mut self) -> bool {
        if !self.band_bare() {
            return false;
        }
        let (Some(window), Some(surface), Some(text)) = (&self.window, &mut self.surface, &mut self.text) else { return false };
        let size = window.inner_size();
        let dimensions = (size.width as i32, size.height as i32);
        if dimensions != self.layout.size {
            return false;
        }
        let Ok(mut buffer) = surface.buffer_mut() else { return false };
        if buffer.age() != 1 || buffer.len() != (dimensions.0 * dimensions.1) as usize {
            return false;
        }
        let s = Scale(self.scale);
        let mut canvas = Canvas::new(&mut buffer, dimensions.0, dimensions.1);
        self.ui.dress(&mut canvas);
        let whole = canvas.clip;
        let mut damage = Vec::new();
        for part in self.ui.band_motion.moving() {
            let place = self.layout.band.place(part, s).intersect(self.layout.header);
            let mut paint = Paint { c: &mut canvas, text: &mut *text, icons: &mut self.icons, pal: self.ui.pal, s };
            paint.c.clip = whole.intersect(place);
            view::paint_band(&self.ui, &self.layout, &mut paint);
            if let (Some(width), Some(height)) = (NonZeroU32::new(place.w.max(0) as u32), NonZeroU32::new(place.h.max(0) as u32)) {
                damage.push(softbuffer::Rect { x: place.x.max(0) as u32, y: place.y.max(0) as u32, width, height });
            }
        }
        if self.ui.portrait_play().is_some() {
            let place = self.layout.corner.effect_place(&self.ui, s).intersect(self.layout.header);
            let mut paint = Paint { c: &mut canvas, text: &mut *text, icons: &mut self.icons, pal: self.ui.pal, s };
            paint.c.clip = whole.intersect(place);
            view::paint_corner(&mut self.ui, &self.layout, &mut paint);
            if let (Some(width), Some(height)) = (NonZeroU32::new(place.w.max(0) as u32), NonZeroU32::new(place.h.max(0) as u32)) {
                damage.push(softbuffer::Rect { x: place.x.max(0) as u32, y: place.y.max(0) as u32, width, height });
            }
        }
        damage.is_empty() || buffer.present_with_damage(&damage).is_ok()
    }

    /// The band's plays: what the pointer or the keyboard has just lit starts, and each frame comes at the screen's own rate.
    /// The last one draws the whole window, at rest.
    fn band_tick(&mut self) -> Option<Instant> {
        let now = Instant::now();
        let lit = crate::band::lit(&self.ui);
        self.ui.band_motion.follow(lit, now);
        // the bar was led to the front-end's tile: there, the front-end opens
        if self.ui.band_motion.led().is_some_and(|(_, due)| now >= due) {
            self.ui.band_motion.lead(None, now);
            self.enter_front_end(false);
        }
        let led = self.ui.band_motion.led();
        let strokes = crate::band::mark(&self.ui, crate::view::Btn::Multiplayer) == crate::band::Mark::Strokes;
        self.ui.band_motion.aim(led.map(|(tile, _)| tile).or(crate::band::shown(&self.ui)), strokes, now);
        let sooner = |at: Option<Instant>| match (at, led) {
            (Some(at), Some((_, due))) => Some(at.min(due)),
            (at, led) => at.or(led.map(|(_, due)| due)),
        };
        // the portrait's animation is a part of the band like a tile's play: under the pointer only, from its start
        match (self.ui.over_portrait(), self.ui.portrait_since) {
            (true, None) => self.ui.portrait_since = Some(now),
            (false, Some(_)) => self.ui.portrait_since = None,
            _ => {}
        }
        let portrait = self.ui.portrait_play().is_some() && self.ui.wall.focused_window;
        // « Moderne » has no band to draw alone: nothing plays there but the portrait, at its own pace (next_wake)
        if self.ui.wall.open || self.ui.modern() || self.ui.band_motion.moving().next().is_none() && !portrait {
            if self.band_next.take().is_some() {
                self.redraw();
            }
            return sooner(None);
        }
        let window = self.window.as_ref()?;
        let due = self.band_next.unwrap_or(now);
        if due > now {
            return sooner(Some(due));
        }
        let rate = window.current_monitor().and_then(|monitor| monitor.refresh_rate_millihertz()).unwrap_or(60_000).clamp(30_000, 240_000);
        let step = Duration::from_nanos(1_000_000_000_000 / rate as u64);
        self.band_frame.set(true);
        window.request_redraw();
        // on the beat of the last frame, unless it is long gone
        let next = if now - due < step { due + step } else { now + step };
        self.band_next = Some(next);
        sooner(Some(next))
    }

    /// The next moment something must move on its own: the spinner's next frame, a hint to show.
    pub(super) fn next_wake(&mut self) -> Option<Instant> {
        if self.lookup_again() || self.setup_due() || self.tools_question_due() || self.restart_due() {
            self.redraw();
        }
        if self.geometry_due.is_some_and(|due| Instant::now() >= due) {
            self.keep_geometry();
        }
        let mut wake: Option<Instant> = self.games_tick().into_iter().chain(self.geometry_due).chain(self.presence_tick()).chain(self.other_tick()).min();
        // what moves by itself asks for its frame when it is due, at the fastest period asked: a redraw asked on every turn
        // of the loop drew as fast as the processor could (Arthur, 13 Dec 2026)
        let mut every: Option<u64> = None;
        let mut moving = |period: u64| every = Some(every.map_or(period, |other: u64| other.min(period)));
        let (said, scan_speaks) = self.ui.scan_tick(Instant::now());
        if said {
            self.redraw();
        }
        wake = wake.into_iter().chain(scan_speaks).min();
        if let Some(at) = self.band_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        if let Some(at) = self.names_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        if let Some(at) = self.mp_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        // (as today's corner: only while the window is in front; and nothing plays behind its own menu)
        if self.ui.modern() && !self.ui.wall.open && self.ui.wall.focused_window && self.ui.overlay.is_none() && self.ui.portrait_play().is_some() {
            moving(33);
        }
        self.pad_gate();
        if let Some(at) = self.wall_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        // the log's welcome plays while its panel shows, and jumps to its end when hidden
        let log_shown = !self.ui.games.open && !self.ui.options_open;
        if let Some(welcome) = &mut self.ui.log.welcome {
            let now = Instant::now();
            welcome.shown(log_shown, now);
            if welcome.animated(now) {
                moving(20);
            }
        }
        if let Some(since) = self.convert_tick() {
            moving(if since < crate::band_motion::PLAY { 16 } else { 50 });
        }
        if self.ui.converting && !self.ui.held || self.option_spinning() || self.ui.games.open && self.ui.games.spinning() {
            moving(50);
        }
        // what else goes on (doing.rs): « Moderne » shows it, and the front-end's line in both styles (wall_period asks its frames)
        let (changed, due) = self.ui.doing_tick(Instant::now());
        if self.ui.modern() || self.ui.wall.open {
            wake = wake.into_iter().chain(due).min();
            if changed {
                self.redraw();
            }
        }
        if self.ui.doing_turns() && !self.ui.wall.open {
            moving(50);
        }
        if let Some(period) = self.wall_period() {
            moving(period);
        }
        // the account's animations: a card's rolling count, the podium rising, the footer's spinner
        let prompt = matches!(&self.ui.overlay, Some(Overlay::Prompt(card)) if card.animated());
        let board = self.ui.board.as_ref().and_then(|board| board.tick_ms());
        let account = if prompt || self.ui.player.counting() { Some(40) } else { board };
        if let Some(period) = account {
            moving(period);
        }
        if let Some(period) = self.panels_animated() {
            moving(period);
        }
        self.phone_colours();
        // the toolbar's strip: its stripes, its bar that fills, its line that stays the time to be read
        let gone = self.ui.strip.tick(Instant::now());
        if self.ui.strip.moving() && self.layout.strip.is_some() || gone {
            moving(33);
        }
        // « Moderne »: the line under the pointer grows, then one last frame shows it whole
        if let Some(since) = self.ui.lit_since {
            if since.elapsed().as_secs_f32() < crate::app::state::LIT_SECONDS + 0.03 {
                moving(16);
            } else {
                self.ui.lit_since = None;
                self.redraw();
            }
        }
        if let Some(period) = every {
            let now = Instant::now();
            let step = Duration::from_millis(period);
            let mut due = self.anim_next.map_or(now, |at| at.min(now + step));
            if due <= now {
                // the credits' own frames keep the veiled window; anything else is a whole frame
                if period == crate::credits::FRAME_MS && self.credits_alone() {
                    if let Some(window) = &self.window {
                        window.request_redraw();
                    }
                } else {
                    self.redraw();
                }
                due = now + step;
            }
            self.anim_next = Some(due);
            wake = Some(wake.map_or(due, |other| other.min(due)));
        } else {
            self.anim_next = None;
        }
        if let Some(stage) = self.ui.extras_stage.take() {
            self.credits_stage(stage);
        }
        if let Some(deadline) = self.close_deadline {
            wake = Some(wake.map_or(deadline, |other| other.min(deadline)));
        }
        if let (Some(since), None, None) = (self.hover_since, &self.ui.tooltip, &self.ui.overlay) {
            let at = since + Duration::from_millis(450);
            if at <= Instant::now() {
                if let Some(target) = self.ui.hover {
                    let text = match target {
                        Target::Row(index) => self.phone_hint(false, index).or_else(|| self.row_hint(index)),
                        Target::GRow(index) => self.phone_hint(true, index).or_else(|| self.core_hint(index)),
                        Target::Heading(index) => self.column_tip(false, index),
                        Target::GHeading(index) => self.column_tip(true, index),
                        Target::Opt(column, index) => self.layout.options.as_ref().and_then(|placed| placed.widget(column, index))
                            .and_then(|widget| widget.tip.clone()).filter(|tip| !tip.trim().is_empty()),
                        _ => self.ui.tooltip_for(target),
                    };
                    self.ui.tooltip = text.map(|text| (text, self.mouse));
                }
                self.hover_since = None;
                self.redraw();
            } else {
                wake = Some(wake.map_or(at, |other| other.min(at)));
            }
        }
        wake
    }

    /// The play of Convert all's or Convert's picture: how long it has run, None once its last frame was drawn.
    fn convert_tick(&mut self) -> Option<Duration> {
        let lit = match self.ui.hover {
            Some(Target::Button(btn @ (Btn::ConvertAll | Btn::Convert))) if self.ui.enabled(btn) && !self.ui.modern() => Some(btn),
            _ => None,
        };
        match (lit, self.ui.convert_play) {
            (Some(btn), played) if played.is_none_or(|(before, _)| before != btn) => self.ui.convert_play = Some((btn, Instant::now())),
            // left early, the play ends by itself; entered again later, it plays again
            (None, Some((_, since))) if since.elapsed() >= crate::band_motion::PLAY => self.ui.convert_play = None,
            _ => {}
        }
        self.ui.convert_play.map(|(_, since)| since.elapsed()).filter(|since| *since < crate::band_motion::PLAY + Duration::from_millis(60))
    }

    /// A row's hint: where its file is, whole (its column cuts it; Arthur, 22 December 2026), every disc of a set grouped here, under
    /// the whole text of the cell under the pointer when the list shows it cut.
    pub(super) fn row_hint(&mut self, index: usize) -> Option<String> {
        let cut = self.cut_cell(index);
        let path = self.ui.queue.rows.get(index).map(|row| if row.files.is_empty() { row.place().to_string() } else { row.files.join("\n") })
            .filter(|path| !path.is_empty());
        // one game of an archive of several: which one
        let inner = self.ui.queue.rows.get(index).map(|row| row.variant.trim().to_string()).filter(|inner| !inner.is_empty());
        let path = match (path, inner) {
            (Some(path), Some(inner)) => Some(format!("{path}\n› {inner}")),
            (path, _) => path,
        };
        match (cut, path) {
            (Some(cut), Some(path)) => Some(format!("{cut}\n{path}")),
            (cut, path) => cut.or(path),
        }
    }

    /// The whole text of the cell under the pointer when the list shows it cut (« … »).
    fn cut_cell(&mut self, index: usize) -> Option<String> {
        let text = self.text.as_mut()?;
        let l = &self.layout;
        let x = self.mouse.0 - l.heading.x;
        let &(column, _, width) = l.columns.iter().find(|&&(_, at, w)| x >= at && x < at + w)?;
        let rows = &self.ui.queue.rows;
        if column == crate::model::Column::File {
            return None;            // the hint says it whole
        }
        if column == crate::model::Column::Report {
            return (!rows.get(index)?.reported.is_empty()).then(|| self.ui.tr("report_mark"));
        }
        let value = RowTexts { strings: &self.ui.strings, systems: &self.ui.systems }.column(rows.get(index)?, column, rows);
        // (as the row draws it: its margins, its text, and in « Moderne » the signs before the conversion's words)
        let s = Scale(self.scale);
        let (room, style) = if self.ui.modern() { crate::modern::cell_room(&self.ui, rows.get(index)?, column, width, s) } else { (width - 2 * s.px(8.0), crate::text::Style::ui(s.pt(9.0))) };
        (text.width(&value, style) > room).then_some(value)
    }

    /// The program's icon drawn for `side` pixels: the small ones have their own drawing (the large one shrunk by the system into
    /// the title bar was a smudge, Arthur, 14 Dec 2026).
    pub(super) fn window_icon(&self, side: f64) -> Option<winit::window::Icon> {
        let file = std::fs::read(self.assets.join(format!("Retro-Recomp-icon-{}.png", icon_size(side)))).ok()?;
        let (width, height, rgba) = crate::png::decode_rgba(&file)?;
        winit::window::Icon::from_rgba(rgba, width as u32, height as u32).ok()
    }

    pub(super) fn create_window(&mut self, event_loop: &ActiveEventLoop) {
        // the design size (1120 x 940 at 96 dpi), never beyond the screen; the least size likewise (gui_window.LEAST_HEIGHT)
        let (mut room_w, mut room_h) = (1120.0, 940.0);
        if let Some(monitor) = event_loop.primary_monitor() {
            let logical = monitor.size().to_logical::<f64>(monitor.scale_factor());
            room_w = logical.width - 40.0;
            room_h = logical.height - 90.0;
        }
        let mut attributes = Window::default_attributes()
            .with_title("Retro-Recomp")
            .with_inner_size(LogicalSize::new(1120f64.min(room_w), 940f64.min(room_h)))
            .with_min_inner_size(least_size(room_w, room_h, std::env::var_os("RETRO_RECOMP_TURNING_SCREEN").is_some()));
        // where it was last time, as it was (Arthur, 16 December 2026): set before it is created, so the first frame is already
        // there; a place no screen holds any more is centred on the first one (local::placed)
        let screens: Vec<crate::local::Screen> = event_loop.primary_monitor().into_iter().chain(event_loop.available_monitors())
            .map(|monitor| crate::local::Screen { x: monitor.position().x, y: monitor.position().y, width: monitor.size().width,
                                                  height: monitor.size().height, scale: monitor.scale_factor() })
            .collect();
        let kept = self.root.as_ref().and_then(|root| crate::local::saved_geometry(&crate::local::data_folder(root)));
        if let Some(place) = kept.map(|kept| crate::local::placed(kept, &screens)) {
            attributes = attributes.with_position(PhysicalPosition::new(place.x, place.y))
                .with_inner_size(LogicalSize::new(place.width, place.height))
                .with_maximized(place.maximized);
            self.window_normal = Some(crate::local::Geometry { maximized: false, ..place });
        }
        let scale = event_loop.primary_monitor().map_or(1.0, |monitor| monitor.scale_factor());
        attributes = attributes.with_window_icon(self.window_icon(if cfg!(windows) { 16.0 * scale } else { 64.0 }));
        #[cfg(windows)]
        {
            use winit::platform::windows::WindowAttributesExtWindows;
            attributes = attributes.with_taskbar_icon(self.window_icon(32.0 * scale));
        }
        #[cfg(all(unix, not(target_os = "macos")))]
        {
            // what Linux desktops match the launcher's StartupWMClass and the Wayland app id against
            use winit::platform::wayland::WindowAttributesExtWayland;
            use winit::platform::x11::WindowAttributesExtX11;
            attributes = WindowAttributesExtX11::with_name(attributes, "Retro-Recomp", "Retro-Recomp");
            attributes = WindowAttributesExtWayland::with_name(attributes, "Retro-Recomp", "Retro-Recomp");
        }
        let window = match event_loop.create_window(attributes) {
            Ok(window) => Rc::new(window),
            Err(error) => {
                eprintln!("Retro-Recomp: no window: {error}");
                event_loop.exit();
                return;
            }
        };
        self.scale = window.scale_factor() as f32;
        let context = softbuffer::Context::new(window.clone());
        let surface = context.as_ref().ok().and_then(|context| softbuffer::Surface::new(context, window.clone()).ok());
        if surface.is_none() {
            eprintln!("Retro-Recomp: no drawing surface");
            event_loop.exit();
            return;
        }
        self.context = context.ok();
        self.surface = surface;
        self.window = Some(window);
        self.geometry_kept = self.geometry_now().or(kept);
    }

    /// The window's place and size now (local::Geometry), None in full screen or minimised (nothing of those is kept).
    pub(crate) fn geometry_now(&mut self) -> Option<crate::local::Geometry> {
        let window = self.window.as_ref()?;
        if window.fullscreen().is_some() || window.is_minimized() == Some(true) {
            return None;
        }
        let maximized = window.is_maximized();
        if !maximized {
            let position = window.outer_position().ok()?;
            let size = window.inner_size();
            self.window_normal = Some(crate::local::Geometry::of_window((position.x, position.y), (size.width, size.height),
                                                                        window.scale_factor(), false));
        }
        self.window_normal.map(|normal| crate::local::Geometry { maximized, ..normal })
    }

    /// Moved or sized: kept a second after the last change.
    pub(super) fn geometry_moved(&mut self) {
        if self.window.is_some() {
            self.geometry_due = Some(Instant::now() + Duration::from_secs(1));
        }
    }

    /// The place and size go to the preferences when they changed (the bridge merges them into the file).
    pub(crate) fn keep_geometry(&mut self) {
        self.geometry_due = None;
        if let Some(place) = self.geometry_now().filter(|place| Some(*place) != self.geometry_kept) {
            self.geometry_kept = Some(place);
            self.request("preferences", obj([("values", obj([(crate::local::WINDOW_KEY, place.to_json())]))]), Pending::Ignore);
        }
    }
}
