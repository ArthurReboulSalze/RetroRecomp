//! The window's own events (winit), its idle turns and its closing.

use super::*;

impl ApplicationHandler<UserEvent> for App {
    fn resumed(&mut self, event_loop: &ActiveEventLoop) {
        if self.window.is_none() {
            self.create_window(event_loop);
            if let Some(fullscreen) = self.front_end_at_start.take() {
                self.enter_front_end(fullscreen);
            }
        }
    }

    fn user_event(&mut self, event_loop: &ActiveEventLoop, event: UserEvent) {
        match event {
            UserEvent::Bridge(incoming) => self.on_bridge(incoming, event_loop),
            UserEvent::Cover(done) => self.wall_decoded(*done),
        }
    }

    fn window_event(&mut self, event_loop: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {
        match event {
            WindowEvent::CloseRequested => self.close_window(event_loop),
            WindowEvent::RedrawRequested => self.paint(),
            WindowEvent::Resized(_) => {
                self.geometry_moved();
                self.redraw();
            }
            WindowEvent::Moved(_) => self.geometry_moved(),
            WindowEvent::Focused(focused) if !focused || !self.ui.ready => {
                self.ui.wall.focused_window = focused;
                self.wall_grab_dropped();       // its release may never come here
            }
            WindowEvent::Focused(true) if self.ui.ready => {
                self.ui.wall.focused_window = true;
                self.games_present();
                // games played or converted elsewhere meanwhile: what changed is read again, at most every 20 s
                if self.ui.games.open {
                    self.request("games_refresh", obj([("every", Json::Num(20.0))]), Pending::Ignore);
                }
                // back from a page of the site (a purchase, a new portrait): the corner is read again when it is due
                self.player_focus();
                self.mp_focus();
            }
            WindowEvent::ScaleFactorChanged { scale_factor, .. } => {
                self.scale = scale_factor as f32;
                if let Some(window) = self.window.as_ref().filter(|_| cfg!(windows)) {
                    window.set_window_icon(self.window_icon(16.0 * scale_factor));
                }
                self.redraw();
            }
            WindowEvent::ModifiersChanged(modifiers) => self.mods = modifiers.state(),
            // X11 moves the mouse with the finger, before it gives the finger's own move: the finger alone says what it holds
            WindowEvent::CursorMoved { .. } | WindowEvent::CursorLeft { .. } if self.finger.is_some() => {}
            WindowEvent::CursorMoved { position: PhysicalPosition { x, y }, .. } => self.pointer_moved(x as i32, y as i32),
            WindowEvent::CursorLeft { .. } => {
                self.mouse = (-1, -1);
                if self.drag.is_none() && self.ui.overlay.is_none() {
                    self.ui.hover = None;
                    self.ui.tooltip = None;
                    self.hover_since = None;
                    self.redraw();
                }
            }
            WindowEvent::MouseInput { state: ElementState::Pressed, button, .. } => {
                self.ui.wall.other.by_pad = false;
                self.pointer_pressed(button, event_loop);
            }
            WindowEvent::MouseInput { state: ElementState::Released, button: MouseButton::Left, .. } => self.pointer_released(event_loop),
            WindowEvent::MouseWheel { delta, .. } => {
                let lines = match delta {
                    MouseScrollDelta::LineDelta(_, y) => (y * 3.0).round() as i32,
                    MouseScrollDelta::PixelDelta(position) => (position.y / (24.0 * self.scale as f64)).round() as i32,
                };
                if lines != 0 {
                    self.ui.tooltip = None;
                    self.wheel(lines, event_loop);
                }
            }
            WindowEvent::KeyboardInput { event, .. } if event.state == ElementState::Pressed => {
                self.ui.wall.other.by_pad = false;
                self.key(&event.logical_key, event.text.as_deref(), event.repeat, event_loop);
            }
            WindowEvent::Touch(touch) => {
                self.ui.wall.other.by_pad = false;
                self.touched(touch, event_loop);
            }
            WindowEvent::DroppedFile(path) => self.dropped.push(path.to_string_lossy().into_owned()),
            _ => {}
        }
    }

    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        self.idle(event_loop);
    }

    fn exiting(&mut self, _event_loop: &ActiveEventLoop) {
        if let Some(bridge) = &mut self.bridge {
            bridge.quit();
        }
    }
}

impl App {
    /// The close button, or « Quit » of the front-end: a running conversion asks first.
    fn close_window(&mut self, event_loop: &ActiveEventLoop) {
        match self.ui.closing(self.close_when_idle) {
            Closing::Room => {
                self.mp_may_close(crate::mp_app::MAct::CloseApp);
            }
            Closing::Now => {
                self.act(Action::CloseNow, event_loop);
                return;
            }
            Closing::Line | Closing::Update => self.ui.overlay = Some(Overlay::Dialog(closing_card(&self.ui, self.close_when_idle))),
        }
        self.redraw();
    }

    pub(super) fn idle(&mut self, event_loop: &ActiveEventLoop) {
        if let Some(deadline) = self.close_deadline {
            let sending = self.ui.player.sending.iter().any(|key| key == "sending_discoveries");
            let answered = !self.pending.values().any(|pending| matches!(pending, Pending::Account(crate::account_app::APending::Closing)));
            if answered && (!sending || Instant::now() >= deadline) || self.bridge.is_none() {
                if let Some(bridge) = &mut self.bridge {
                    bridge.quit();
                }
                self.bridge = None;
                event_loop.exit();
                return;
            }
        }
        if self.exit_now {
            if let Some(bridge) = &mut self.bridge {
                bridge.quit();
            }
            self.bridge = None;
            event_loop.exit();
            return;
        }
        // the front-end: « Quit Retro-Recomp? » answered yes, and the pad's moves in a dialog of the window
        if std::mem::take(&mut self.ui.wall.quit) {
            if self.ui.wall.fullscreen {
                self.set_wall_fullscreen(false);
            }
            self.close_window(event_loop);
        }
        for key in std::mem::take(&mut self.ui.wall.pad_keys) {
            self.key(&Key::Named(key), None, false, event_loop);
        }
        if !self.dropped.is_empty() && self.ui.ready {
            let paths = std::mem::take(&mut self.dropped);
            // dropped on the card of « Other », an image is its picture; on a path field of Options, a file or folder fills it; anywhere else,
            // it joins the queue
            if !self.setup_drop(&paths) && !self.other_drop(&paths) && !self.covers_drop(&paths) && !self.option_drop(&paths) {
                if self.ui.games.open && !self.ui.options_open {
                    self.ui.games.open = false; // ROMs dropped on Compiled Games join the queue, shown again
                }
                self.scan(paths, false);
            }
            self.redraw();
        }
        self.firmware_go_on();
        self.copies_go_on();
        self.other_go_on();
        match self.next_wake() {
            Some(at) => event_loop.set_control_flow(ControlFlow::WaitUntil(at)),
            None => event_loop.set_control_flow(ControlFlow::Wait),
        }
    }

}
