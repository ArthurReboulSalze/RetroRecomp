//! Retro-Recomp's window, in Rust (the interface; the converter's services run beside it: retrorecomp/ui_bridge.py).
#![cfg_attr(windows, windows_subsystem = "windows")]
#![forbid(unsafe_code)]

mod account;
mod account_app;
mod app;
mod band;
mod board;
mod bridge;
mod covers;
mod credits;
mod extras;
mod extras_app;
mod form;
mod games;
mod games_app;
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
mod native_pick;
mod mp;
mod mp_app;
mod mp_draw;
mod mp_lobby;
mod options;
mod options_app;
mod overlay;
mod paint;
mod png;
mod prompt;
mod raster;
mod roms;
mod runtime;
mod sheet;
mod text;
mod theme;
mod view;
mod wheel_pick;
mod wall;
mod wall_app;
mod wall_draw;
mod logview;
mod welcome;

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
            eprintln!("Retro-Recomp: the converter could not be unpacked: {error}");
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
        eprintln!("{help}");
        // started from a desktop, nobody reads the terminal: the first of these the system has shows it
        for (program, arguments) in [("zenity", &["--error", "--text"][..]), ("kdialog", &["--error"][..]), ("notify-send", &["Retro-Recomp"][..])] {
            if std::process::Command::new(program).args(arguments).arg(&help).status().is_ok_and(|status| status.success()) {
                break;
            }
        }
        std::process::exit(1);
    }));
    let event_loop = match winit::event_loop::EventLoop::<app::UserEvent>::with_user_event().build() {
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
