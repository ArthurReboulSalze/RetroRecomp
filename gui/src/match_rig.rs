//! One side of a real match, played through the Play view's pane without a window: this program's own event loop, the converter's real
//! services, and clicks where the pane drew its buttons, offscreen. Two of them, a host and a guest, each with a data folder and a copy
//! of the same converted game, show that hosting, joining, the chat and Launch work (tools/window_match_check.py starts both):
//!
//! `RETRO_RECOMP_MATCH=host|guest RETRO_RECOMP_MATCH_DIR=<shared folder> cargo test match_rig -- --ignored`
//!
//! Nothing is shown: no window is ever created, and the tool starts the games with SDL's dummy drivers.

use super::*;
use crate::mp::{Field, Hit, Page};

const SIZE: (i32, i32) = (1120, 940);
const PATIENCE: Duration = Duration::from_secs(150);

struct Rig {
    app: App,
    host: bool,
    folder: PathBuf,
    step: usize,
    since: Instant,
    started: Instant,
    said: Vec<String>,
    failed: Option<String>,
}

impl Rig {
    fn say(&mut self, text: impl Into<String>) {
        let text = format!("{:6.1} s  {}", self.started.elapsed().as_secs_f32(), text.into());
        println!("{text}");
        self.said.push(text);
    }

    fn next(&mut self, text: impl Into<String>) {
        self.say(text);
        self.step += 1;
        self.since = Instant::now();
    }

    /// The window as it would be drawn now, and its picture when `to` names one.
    fn draw(&mut self, to: Option<&str>) {
        let Some(mut text) = self.app.text.take() else { return };
        self.app.layout = view::layout(&self.app.ui, &mut text, Scale(1.0), SIZE);
        self.app.layout_key = layout_key(&self.app.ui, SIZE, 1.0);
        let mut pixels = vec![0u32; (SIZE.0 * SIZE.1) as usize];
        let (mut canvas, pal) = (crate::gfx::Canvas::new(&mut pixels, SIZE.0, SIZE.1), self.app.ui.pal);
        view::paint(&mut self.app.ui, &self.app.layout, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut self.app.icons, pal, s: Scale(1.0) });
        self.app.text = Some(text);
        if let Some(name) = to {
            let mut file = format!("P6\n{} {}\n255\n", SIZE.0, SIZE.1).into_bytes();
            file.extend(pixels.iter().flat_map(|pixel| [(pixel >> 16) as u8, (pixel >> 8) as u8, *pixel as u8]));
            let side = if self.host { "host" } else { "guest" };
            let _ = std::fs::write(self.folder.join(format!("{side}-{name}.ppm")), file);
        }
    }

    fn click(&mut self, x: i32, y: i32, event_loop: &ActiveEventLoop) {
        self.app.pointer_moved(x, y);
        self.app.pointer_pressed(MouseButton::Left, event_loop);
        self.app.pointer_released(event_loop);
        self.draw(None);
    }

    /// Press what the pane drew for `hit`. False: it is not on screen.
    fn press(&mut self, hit: Hit, event_loop: &ActiveEventLoop) -> bool {
        self.draw(None);
        let Some((x, y)) = self.app.ui.mp.hits.iter().rev().find(|(_, found)| *found == hit).map(|(rect, _)| rect.centre()) else { return false };
        self.click(x, y, event_loop);
        true
    }

    fn tile(&mut self, event_loop: &ActiveEventLoop) {
        self.draw(None);
        let rect = self.app.layout.band.tiles.iter().find(|(btn, _)| *btn == Btn::Multiplayer).map(|(_, rect)| *rect).unwrap();
        let (x, y) = rect.centre();
        self.click(x, y, event_loop);
    }

    /// Click a field and type in it, key by key.
    fn type_in(&mut self, field: Field, text: &str, enter: bool, event_loop: &ActiveEventLoop) -> bool {
        if !self.press(Hit::Field(field), event_loop) {
            return false;
        }
        for c in text.chars() {
            let c = c.to_string();
            self.app.key(&Key::Character(c.as_str().into()), Some(&c), false, event_loop);
        }
        if enter {
            self.app.key(&Key::Named(NamedKey::Enter), None, false, event_loop);
        }
        true
    }

    fn heard(&self, words: &str) -> bool {
        self.app.ui.mp.chat.iter().any(|line| line.text.contains(words))
    }

    fn players(&self) -> usize {
        self.app.ui.mp.room.as_ref().map_or(0, |room| room.players.len())
    }

    fn phase(&self) -> String {
        self.app.ui.mp.room.as_ref().map_or(String::new(), |room| room.phase.clone())
    }

    /// The loop ends at its next turn, which it must not wait for.
    fn end(&self, event_loop: &ActiveEventLoop) {
        event_loop.set_control_flow(ControlFlow::Poll);
        event_loop.exit();
    }

    fn play(&mut self, event_loop: &ActiveEventLoop) -> Result<bool, String> {
        let waited = self.since.elapsed();
        if waited > PATIENCE {
            let mp = &self.app.ui.mp;
            return Err(format!("step {}: page {:?}, role {:?}, room {:?}, status {:?} {:?}, failure {:?}", self.step, mp.page, mp.role,
                               mp.room, mp.host_status, mp.join_status, self.app.ui.failure));
        }
        if let Some(Overlay::Dialog(dialog)) = &self.app.ui.overlay {
            return Err(format!("a dialog nobody asked for: {} {}", dialog.title, dialog.message));
        }
        if !self.app.ui.ready || self.app.early {
            return Ok(false);
        }
        if self.host { self.host_step(event_loop) } else { self.guest_step(event_loop) }
    }

    fn host_step(&mut self, event_loop: &ActiveEventLoop) -> Result<bool, String> {
        match self.step {
            0 => {
                if self.app.ui.multi.open || self.app.ui.games.open {
                    return Err("the queue and a folded pane are what a first start shows".into());
                }
                self.tile(event_loop);
                if !(self.app.ui.games.open && self.app.ui.multi_shown() && self.app.ui.mp.open && !self.app.ui.mp.popup) {
                    return Err("the tile opens the Play view and its pane".into());
                }
                self.next("the tile opened the Play view with its pane");
            }
            1 if self.app.ui.games.loaded && self.app.ui.mp.loaded => {
                // an export folder never scanned: the bar's button, as a player's first time
                self.draw(None);
                let scan = self.app.layout.buttons.iter().find(|(btn, _)| *btn == Btn::ScanGames).map(|(_, rect)| rect.centre());
                let Some((x, y)) = scan.filter(|_| self.app.ui.games.list.is_empty()) else { return Err("the list is not empty at first".into()) };
                self.click(x, y, event_loop);
                self.next("the folder is scanned");
            }
            2 if !self.app.ui.games.shown.is_empty() && !self.app.ui.games.working && !self.app.ui.mp.games.is_empty() => {
                self.draw(None);
                let body = self.app.layout.games.as_ref().unwrap().body;
                self.click(body.x + body.w / 3, body.y + 10, event_loop);
                self.app.multi_tick();
                self.next(format!("selected in the list: {:?}; hosted: {:?}", self.app.ui.games.card.key, self.app.ui.mp.host_game));
                if self.app.ui.mp.host_game.is_none() {
                    return Err(format!("the selected game cannot be hosted: {:?}", self.app.ui.mp.games));
                }
            }
            3 if !self.app.ui.mp.addresses.is_empty() => {
                // this PC alone (the tool's converter accepts it): no port is opened on the network, no firewall asks anything
                for address in &mut self.app.ui.mp.addresses {
                    address.address = "127.0.0.1".into();
                }
                self.app.ui.mp.addresses_at = Some(Instant::now() + Duration::from_secs(600));
                self.draw(Some("1-entry"));
                if !self.type_in(Field::Name, "Arthur", false, event_loop) || !self.press(Hit::OpenRoom, event_loop) {
                    return Err("« Open the room » is not on screen".into());
                }
                self.next("« Open the room » pressed");
            }
            4 if self.app.ui.mp.page == Page::Lobby && self.app.ui.mp.room.as_ref().is_some_and(|room| !room.invitation.is_empty() && room.room == "open") => {
                let invitation = self.app.ui.mp.room.as_ref().unwrap().invitation.clone();
                // the pane folds and comes back: the room never noticed
                if !self.press(Hit::Fold, event_loop) || self.app.ui.multi_shown() || !self.app.ui.mp.host() {
                    return Err("the cross folds the pane and leaves the room open".into());
                }
                self.draw(Some("2-folded"));
                self.tile(event_loop);
                if !self.app.ui.multi_shown() || self.app.ui.mp.page != Page::Lobby || !self.app.ui.mp.host() {
                    return Err("the tile brings the room back".into());
                }
                std::fs::write(self.folder.join("invitation.txt"), invitation).map_err(|error| error.to_string())?;
                self.next("the room is open; folded and brought back, it stayed; the invitation is given");
            }
            5 if self.players() == 2 => self.next("the guest is in the room"),
            6 if self.heard("hello from the guest") => {
                if !self.type_in(Field::Chat, "hello from the host", true, event_loop) {
                    return Err("the chat's field is not on screen".into());
                }
                self.next("the guest's words read, an answer sent");
            }
            7 if self.heard("hello from the host") => {
                let words = crate::mp::Words { strings: &self.app.ui.strings, systems: &self.app.ui.systems };
                let state = crate::mp_lobby::round_state(&self.app.ui.mp, &words);
                let ready = self.app.ui.mp.room.as_ref().is_some_and(|room| room.players.iter().any(|p| p.seat == 1 && p.ready));
                if ready && state.look.pressable() {
                    self.draw(Some("3-lobby"));
                    if !self.press(Hit::Round, event_loop) {
                        return Err("Launch is not on screen".into());
                    }
                    self.next("everyone is ready: « Launch » pressed");
                }
            }
            8 if self.phase() == "playing" => self.next("the match runs"),
            9 if self.phase() != "playing" => return Err(format!("the match ended by itself: {:?}", self.app.ui.mp.room.as_ref().and_then(|room| room.back.clone()))),
            9 if self.since.elapsed() > Duration::from_secs(12) => {
                self.draw(Some("4-match"));
                let mp = &self.app.ui.mp;
                let link = (mp.link.tier.clone(), mp.link.delay, mp.link.prediction);
                self.say(format!("after 12 s: link {link:?}"));
                if !self.press(Hit::Leave, event_loop) {
                    return Err("« Leave the room » is not on screen".into());
                }
                // it asks first, No chosen; then Yes
                let Some(Overlay::Dialog(dialog)) = self.app.ui.overlay.take() else { return Err("leaving a room asks first".into()) };
                self.app.act(dialog.choices[1].action.clone(), event_loop);
                if self.app.ui.mp.role.is_some() || self.app.ui.mp.page != Page::Entry || !self.app.ui.multi_shown() {
                    return Err("« Leave the room » leaves it, and the pane shows its first page".into());
                }
                self.next("the room is left; the pane is back on its first page");
            }
            10 if self.since.elapsed() > Duration::from_secs(2) => return Ok(true),
            _ => {}
        }
        Ok(false)
    }

    fn guest_step(&mut self, event_loop: &ActiveEventLoop) -> Result<bool, String> {
        match self.step {
            0 => {
                self.tile(event_loop);
                self.next("the tile opened the pane");
            }
            1 if self.app.ui.games.loaded && self.app.ui.mp.loaded => {
                self.app.act(Action::Btn(Btn::ScanGames), event_loop);       // a folder never scanned: its game is the one the room plays
                if !self.press(Hit::Choice(1), event_loop) || self.app.ui.mp.page != Page::Join {
                    return Err("« Join » opens its page".into());
                }
                self.next("the join page");
            }
            2 => {
                let Ok(invitation) = std::fs::read_to_string(self.folder.join("invitation.txt")) else { return Ok(false) };
                if !self.app.ui.mp.join_by_key && !self.press(Hit::JoinBy(true), event_loop) {
                    return Err("no choice of the invitation".into());
                }
                if !self.type_in(Field::Name, "Lucas", false, event_loop) || !self.type_in(Field::Invite, invitation.trim(), false, event_loop) {
                    return Err("the invitation's field is not on screen".into());
                }
                self.draw(Some("1-join"));
                if !self.press(Hit::Join, event_loop) {
                    return Err("« Join » is not on screen".into());
                }
                self.next("the invitation typed, « Join » pressed");
            }
            3 if self.app.ui.mp.page == Page::Lobby && self.players() == 2 => self.next("in the host's room"),
            4 if self.app.ui.mp.mine().is_some_and(|mine| mine.check == "same") => {
                if !self.type_in(Field::Chat, "hello from the guest", true, event_loop) {
                    return Err("the chat's field is not on screen".into());
                }
                self.next("the same game here; « hello » sent");
            }
            5 if self.heard("hello from the host") => {
                if !self.press(Hit::Round, event_loop) {
                    return Err("« I'm ready » is not on screen".into());
                }
                self.next("the host's words read, « I'm ready » pressed");
            }
            6 if self.phase() == "playing" => {
                self.draw(Some("2-match"));
                self.next("the match runs");
            }
            7 if self.app.ui.mp.role.is_none() => {
                self.draw(Some("3-closed"));
                let said = self.app.ui.mp.join_status.0.clone();
                self.next(format!("the host left: {said:?}"));
                return Ok(true);
            }
            _ => {}
        }
        Ok(false)
    }
}

impl ApplicationHandler<UserEvent> for Rig {
    fn resumed(&mut self, _event_loop: &ActiveEventLoop) {}       // no window, ever

    fn window_event(&mut self, _event_loop: &ActiveEventLoop, _id: WindowId, _event: WindowEvent) {}

    fn user_event(&mut self, event_loop: &ActiveEventLoop, event: UserEvent) {
        self.app.user_event(event_loop, event);
    }

    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        self.app.idle(event_loop);
        match self.play(event_loop) {
            Ok(false) => event_loop.set_control_flow(ControlFlow::WaitUntil(Instant::now() + Duration::from_millis(60))),
            Ok(true) => self.end(event_loop),
            Err(error) => {
                self.draw(Some("failed"));
                self.say(format!("FAILED {error}"));
                self.failed = Some(error);
                self.end(event_loop);
            }
        }
    }

    fn exiting(&mut self, event_loop: &ActiveEventLoop) {
        self.app.exiting(event_loop);
    }
}

#[test]
#[ignore]
fn one_side_of_a_match_through_the_pane() {
    let Ok(side) = std::env::var("RETRO_RECOMP_MATCH") else { return };
    let folder = PathBuf::from(std::env::var_os("RETRO_RECOMP_MATCH_DIR").expect("the folder both sides share"));
    let mut builder = winit::event_loop::EventLoop::<UserEvent>::with_user_event();
    #[cfg(windows)]
    winit::platform::windows::EventLoopBuilderExtWindows::with_any_thread(&mut builder, true);
    let event_loop = builder.build().unwrap();
    let app = App::new(event_loop.create_proxy());
    let now = Instant::now();
    let mut rig = Rig { app, host: side == "host", folder, step: 0, since: now, started: now, said: Vec::new(), failed: None };
    event_loop.run_app(&mut rig).unwrap();
    assert_eq!(rig.failed, None);
}
