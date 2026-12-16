//! Which display server the window uses on Linux (16 December 2026, a player's report on 1.15.1: a ROM dragged onto the list
//! showed « forbidden »). winit 0.30 gives dropped files from its X11 backend, never from its Wayland one, so the window prefers
//! X11 whenever an X display is there (XWayland on a Wayland desktop: its drag bridge hands Wayland drags over). Without one
//! (a Wayland desktop without XWayland) it runs on Wayland and the empty list names the « Add ROMs… » button instead of a drop.
//! `RETRO_RECOMP_WAYLAND=1` keeps the native Wayland window (sharp fractional scaling, no drag and drop): docs/LINUX.md.
//! winit's X11 backend loads libxkbcommon-x11, which its Wayland one does not need: where it is not installed, a Wayland session
//! stays on Wayland (it opened there before) rather than refuse to start; without Wayland, winit's X11 says what to install.

use std::sync::atomic::{AtomicBool, Ordering};

#[cfg(any(target_os = "linux", test))]
/// The backend chosen; `Default` lets winit decide (no display at all: it says so itself).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Backend {
    X11,
    Wayland,
    Default,
}

#[cfg(any(target_os = "linux", test))]
/// The choice from the session's variables: `display` (DISPLAY set), `wayland` (WAYLAND_DISPLAY set), the player's
/// `RETRO_RECOMP_WAYLAND=1`, and whether X11's keyboard library is installed (`x11_keys`).
pub fn choose(display: bool, wayland: bool, prefer_wayland: bool, x11_keys: bool) -> Backend {
    if wayland && (prefer_wayland || !display || !x11_keys) {
        Backend::Wayland
    } else if display {
        Backend::X11
    } else {
        Backend::Default
    }
}

#[cfg(target_os = "linux")]
/// The variable is set and not empty nor « 0 ».
fn set(name: &str) -> bool {
    std::env::var_os(name).is_some_and(|value| !value.is_empty() && value != "0")
}

#[cfg(target_os = "linux")]
/// This session's choice.
pub fn chosen() -> Backend {
    choose(set("DISPLAY"), set("WAYLAND_DISPLAY"), set("RETRO_RECOMP_WAYLAND"), x11_keys())
}

#[cfg(target_os = "linux")]
/// libxkbcommon-x11 in the loader's usual folders (the multiarch ones, lib64, LD_LIBRARY_PATH): winit opens it by that name.
fn x11_keys() -> bool {
    let mut folders: Vec<std::path::PathBuf> = std::env::var_os("LD_LIBRARY_PATH").map(|paths| std::env::split_paths(&paths).collect()).unwrap_or_default();
    for root in ["/usr/lib", "/lib", "/usr/lib64", "/lib64", "/usr/local/lib"] {
        folders.push(root.into());
        folders.push(std::path::Path::new(root).join(format!("{}-linux-gnu", std::env::consts::ARCH)));
    }
    folders.iter().any(|folder| folder.join("libxkbcommon-x11.so.0").exists() || folder.join("libxkbcommon-x11.so").exists())
}

static NO_DROPS: AtomicBool = AtomicBool::new(false);

/// Files dropped on the window never arrive (a Wayland window): the hints name the buttons instead.
pub fn drops_off() -> bool {
    NO_DROPS.load(Ordering::Relaxed)
}

#[cfg(target_os = "linux")]
pub fn set_drops_off(off: bool) {
    NO_DROPS.store(off, Ordering::Relaxed);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn x11_whenever_an_x_display_is_there_unless_the_player_asks_for_wayland() {
        assert_eq!(choose(true, false, false, true), Backend::X11);           // DISPLAY only: X11
        assert_eq!(choose(false, true, false, true), Backend::Wayland);       // WAYLAND_DISPLAY only: Wayland (no drops)
        assert_eq!(choose(true, true, false, true), Backend::X11);            // both (XWayland): X11, drops work
        assert_eq!(choose(true, true, true, true), Backend::Wayland);         // both, and RETRO_RECOMP_WAYLAND=1: Wayland
        assert_eq!(choose(false, true, true, true), Backend::Wayland);
        assert_eq!(choose(true, false, true, true), Backend::X11);            // the variable without Wayland changes nothing
        assert_eq!(choose(false, false, false, true), Backend::Default);      // neither: winit says it has no display
        assert_eq!(choose(false, false, true, true), Backend::Default);
        // X11's keyboard library missing: a Wayland session stays on Wayland and opens; X11 alone still tries (and says what to install)
        assert_eq!(choose(true, true, false, false), Backend::Wayland);
        assert_eq!(choose(true, false, false, false), Backend::X11);
    }
}
