//! Retro-Recomp's window, in Rust (the interface; the converter's services run beside it: retrorecomp/ui_bridge.py).
#![cfg_attr(windows, windows_subsystem = "windows")]
#![forbid(unsafe_code)]

mod account;
mod account_app;
mod app;
mod band;
mod band_motion;
mod bars;
mod board;
mod bridge;
mod bundle;
mod bundle_app;
#[cfg(test)]
mod bundle_tests;
mod columns;
mod copies;
mod core_card;
#[cfg(test)]
mod core_scenes;
mod firmware_app;
mod firmware_card;
mod covers;
mod cover_cache;
mod credits;
mod display;
mod doing;
mod earlier;
mod extras;
mod extras_app;
mod first_start;
mod first_start_app;
#[cfg(test)]
mod first_start_scenes;
#[cfg(test)]
mod first_start_tests;
mod form;
mod games;
mod games_app;
mod grip;
mod gfx;
mod help;
mod i18n;
mod icons;
mod json;
mod kern;
mod local;
mod looks;
mod memory;
mod model;
mod modern;
mod name_looks;
mod names_app;
mod native_pick;
mod mp;
mod mp_app;
mod mp_draw;
mod mp_lobby;
mod mp_pane;
mod mp_pane_app;
mod options;
mod other;
mod other_card;
#[cfg(test)]
mod other_scenes;
mod options_app;
mod options_page;
mod overlay;
mod paint;
mod phone;
mod phone_app;
mod phone_card;
#[cfg(test)]
mod phone_tests;
mod png;
mod process;
mod progress;
mod prompt;
// Until a card shows one: only the tests ask for a code.
#[allow(dead_code)]
mod qr;
mod raster;
mod roms;
mod runtime;
mod sheet;
mod strip;
mod text;
mod theme;
mod touch;
mod view;
mod wheel_pick;
mod wall;
mod wall_app;
mod wall_decode;
mod wall_input;
mod wall_draw;
mod logview;
mod welcome;

/// Say why the program cannot open its window. Started from a desktop, nobody reads a terminal: the first of these the system
/// has shows it too (a text file in the Notepad on Windows, where this program has no console and no window yet).
fn tell(text: &str) {
    eprintln!("{text}");
    if std::env::args_os().len() > 1 {
        return;                                                                 // the command line
    }
    if cfg!(windows) {
        let file = std::env::temp_dir().join("Retro-Recomp.txt");
        if std::fs::write(&file, text.replace('\n', "\r\n")).is_ok() {
            let _ = process::command("notepad.exe").arg(&file).spawn();
        }
        return;
    }
    for (program, arguments) in [("zenity", &["--error", "--text"][..]), ("kdialog", &["--error"][..]), ("notify-send", &["Retro-Recomp"][..])] {
        if process::command(program).args(arguments).arg(text).status().is_ok_and(|status| status.success()) {
            break;
        }
    }
}

fn main() {
    // the packaged converter's one file: the converter is appended to this program (runtime.rs)
    match runtime::prepare() {
        Ok(Some(runtime)) => {
            let arguments: Vec<std::ffi::OsString> = std::env::args_os().skip(1).collect();
            if !(arguments.is_empty() || arguments.len() == 1 && arguments[0] == "gui") {
                std::process::exit(runtime::forward(runtime, &arguments));      // the command line is the converter's
            }
            if runtime::another_running(&runtime.root()) {
                return;                                                         // it came to the front instead
            }
        }
        Ok(None) => {}
        Err(error) => {
            tell(&format!("Retro-Recomp could not unpack its files.\n{error}\n\nIt needs about 200 MB free on the disk of your user folder. \
                           An antivirus may also have blocked it: allow Retro-Recomp there, then start it again."));
            std::process::exit(1);
        }
    }
    #[cfg(target_os = "linux")]
    std::panic::set_hook(Box::new(|info| {
        // the keyboard's library is loaded by name inside winit, which can only panic without it: say what to install
        let text = info.to_string();
        if !text.contains("could not be loaded") {
            eprintln!("{text}");
            return;
        }
        let name = text.split_whitespace().find(|word| word.starts_with("lib") && word.contains(".so")).unwrap_or("A system library");
        let help = format!("Retro-Recomp: {name} is missing.\nDebian, Ubuntu: sudo apt install libxkbcommon-x11-0\nFedora: sudo dnf install libxkbcommon-x11");
        tell(&help);
        std::process::exit(1);
    }));
    let mut builder = winit::event_loop::EventLoop::<app::UserEvent>::with_user_event();
    #[cfg(target_os = "linux")]
    {
        // X11 where there is one (XWayland too): winit's Wayland backend never gives a dropped file (display.rs)
        use winit::platform::wayland::EventLoopBuilderExtWayland;
        use winit::platform::x11::EventLoopBuilderExtX11;
        match display::chosen() {
            display::Backend::X11 => { builder.with_x11(); }
            display::Backend::Wayland => { builder.with_wayland(); display::set_drops_off(true); }
            display::Backend::Default => {}
        }
    }
    let event_loop = match builder.build() {
        Ok(event_loop) => event_loop,
        Err(error) => {
            eprintln!("Retro-Recomp: no display: {error}");
            std::process::exit(1);
        }
    };
    let mut app = app::App::new(event_loop.create_proxy());
    if let Err(error) = event_loop.run_app(&mut app) {
        eprintln!("Retro-Recomp: {error}");
        std::process::exit(1);
    }
}
