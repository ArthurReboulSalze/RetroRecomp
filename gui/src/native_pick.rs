//! The system's own dialog for the pickers (Arthur, 9 Dec 2026: the window's picker listed the drives and no network place, his
//! BIOS and ROMs sit on a NAS). Every picker of the window comes through `show_picker`: the converter is asked for the system's
//! dialog first (`native_pick`: Explorer on Windows, with the network places; zenity or kdialog on Linux), and the window's own
//! picker, which this crate draws itself (no extra crate, no `unsafe`), opens when there is none. On Linux the dialog is a
//! separate program with no owner: it may open behind the window or never come, so a later click closes it and opens our own.

use crate::app::{App, Pending};
use crate::json::{obj, Json};
use crate::overlay::{Overlay, Picker};
use std::time::{Duration, Instant};

/// A click this long after the first is a player who sees no dialog, not a double click.
const UNSEEN: Duration = Duration::from_millis(1500);

/// What the window remembers of the system's dialog.
pub struct State {
    /// False once the converter said it has none here (or does not know the request): the window's own picker, from then on.
    pub system: bool,
    /// The picker the window would draw, kept while the system's dialog is open, with the folder it would start in.
    pub waiting: Option<(Picker, String)>,
    /// When the system's dialog was asked for.
    pub asked: Option<Instant>,
    /// Requests whose answer no longer counts: their dialog was closed for the window's own picker.
    pub dropped: usize,
}

impl State {
    /// Whether a click now means that the dialog asked for is out of sight (never on Windows, where it has an owner).
    fn unseen(&self, now: Instant) -> bool {
        !cfg!(windows) && self.asked.is_some_and(|asked| now.duration_since(asked) >= UNSEEN)
    }
}

impl Default for State {
    fn default() -> State {
        State { system: true, waiting: None, asked: None, dropped: 0 }
    }
}

impl App {
    /// Ask for a folder or files with `picker`'s words (`ui.picker_for` already says what it is for): the system's dialog if
    /// there is one, else the window's own picker, starting in `start`.
    pub(crate) fn show_picker(&mut self, picker: Picker, start: String) {
        if self.native.waiting.is_some() {
            if !self.native.unseen(Instant::now()) {
                return; // a dialog is open already
            }
            self.native.waiting = None;
            self.native.dropped += 1;
            self.native.system = false;
            self.request("native_pick_close", obj([]), Pending::Ignore);
        }
        if !self.native.system || self.bridge.is_none() {
            self.builtin_picker(picker, start);
            return;
        }
        let fields = obj([
            ("kind", if picker.folders_only { "folder" } else { "files" }.into()),
            ("title", picker.words.title.clone().into()),
            ("start", start.clone().into()),
            ("patterns", picker.patterns.clone().into()),
            // adding games takes several files; the others (a patch, a cover, a firmware) take one
            ("multiple", self.ui.picker_for.is_none().into()),
            ("owner", Json::Num(self.owner_handle())),
            ("all_files", picker.words.all_files.clone().into()),
            ("shortcuts", picker.shortcuts.into()),
        ]);
        self.native.waiting = Some((picker, start));
        self.native.asked = Some(Instant::now());
        self.request("native_pick", fields, Pending::NativePick);
    }

    /// The window's own picker, in `start`.
    pub(crate) fn builtin_picker(&mut self, picker: Picker, start: String) {
        let folders = picker.folders_only;
        if let Some(Overlay::Program(card)) = self.ui.overlay.take() {
            self.ui.wall.other.aside = Some(card);          // back once the picker closes (other.rs)
        }
        self.ui.overlay = Some(Overlay::Picker(picker));
        self.list_dir(start, folders);
    }

    /// The system's dialog answered: what was chosen, nothing when cancelled, or "there is none" and the window's picker.
    pub(crate) fn native_picked(&mut self, answer: &Json, error: Option<String>) {
        if self.native.dropped > 0 {
            self.native.dropped -= 1;
            return;
        }
        let Some((picker, start)) = self.native.waiting.take() else { return };
        if error.is_some() || !answer.get("available").bool() {
            self.native.system = false;
            self.builtin_picker(picker, start);
            return;
        }
        let paths: Vec<String> = answer.get("paths").arr().iter().map(|path| path.str().to_string()).filter(|path| !path.is_empty()).collect();
        if paths.is_empty() {
            self.picker_closed();
        } else {
            self.picker_picked(paths);
        }
    }

    /// The window's handle, for the system's dialog to open over it (Windows; 0 elsewhere: the dialog has no owner).
    pub(crate) fn owner_handle(&self) -> f64 {
        #[cfg(windows)]
        {
            use winit::raw_window_handle::{HasWindowHandle, RawWindowHandle};
            if let Some(window) = &self.window {
                if let Ok(handle) = window.window_handle() {
                    if let RawWindowHandle::Win32(handle) = handle.as_raw() {
                        return handle.hwnd.get() as f64;
                    }
                }
            }
        }
        0.0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_system_dialog_is_tried_until_the_converter_says_it_has_none() {
        let state = State::default();
        assert!(state.system && state.waiting.is_none());
    }

    #[test]
    fn a_later_click_means_the_dialog_is_out_of_sight_except_on_windows() {
        let now = Instant::now();
        let mut state = State::default();
        assert!(!state.unseen(now), "nothing was asked");
        state.asked = Some(now);
        assert!(!state.unseen(now + Duration::from_millis(300)), "a double click");
        assert_eq!(state.unseen(now + UNSEEN), !cfg!(windows));
    }
}
