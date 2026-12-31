//! What the window does itself, with no converter: the start it draws before the bridge has answered, the requests that
//! only read this PC (the file picker's folders, the clipboard, Game memory: memory.rs), the licences it shows, and the web
//! pages and folders it opens.
//! `App::request` sends the requests here instead of over the bridge, and their answers come back through the same path, so a
//! caller cannot tell the difference.
//!
//! The start is the converter's last `hello`, which the bridge keeps in the data folder (retrorecomp/ui_bridge.py,
//! `START_FILE`), with the preferences read again on top: the strings and machines stay the converter's own, never copied
//! here. The hello that follows replaces all of it.

use crate::json::Json;
use crate::theme::WindowStyle;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// The file the bridge keeps its last hello in, in the data folder (ui_bridge.START_FILE).
pub const START_FILE: &str = "window-start.json";
/// The preferences, in the data folder (paths.load_preferences).
pub const PREFERENCES_FILE: &str = "Retro-Recomp.json";
/// The folder of the data folder both are kept in (retrorecomp/data_places.py, which moves them there; tests/test_data_places.py
/// compares the names).
pub const SETTINGS_FOLDER: &str = "settings";
/// The revision of the window's look reset (gui_common.LOOK_RESET): below it, the bridge puts the look back to its defaults at
/// this start, and the early start shows them already.
const LOOK_RESET: f64 = 1.0;

/// The converter's data folder, as `paths.data_directory` finds it: RETRO_RECOMP_DATA_DIR, else Export/datas beside
/// RetroRecomp.py (from source), else datas beside the packaged converter.
pub fn data_folder(root: &Path) -> PathBuf {
    if let Some(chosen) = std::env::var_os("RETRO_RECOMP_DATA_DIR").filter(|value| !value.is_empty()) {
        return PathBuf::from(chosen);
    }
    if let Some(converter) = std::env::var_os("RETRO_RECOMP_CONVERTER").map(PathBuf::from) {
        if let Some(folder) = converter.parent() {
            return folder.join("datas");
        }
    }
    if root.join("RetroRecomp.py").is_file() {
        root.join("Export").join("datas")
    } else {
        root.join("datas")
    }
}

/// What a settings file of `data` holds: in its folder, else at the root of `data`, where every version before 1.20.0 kept it and where one
/// that could not be moved stays (data_places.file). The converter's services may move it at this very moment, so its folder is looked at
/// once more when neither has it. A file that is there and cannot be read is not looked for elsewhere.
pub fn settings_text(data: &Path, name: &str) -> Option<String> {
    let kept = data.join(SETTINGS_FOLDER).join(name);
    for path in [&kept, &data.join(name), &kept] {
        match std::fs::read_to_string(path) {
            Err(error) if matches!(error.kind(), std::io::ErrorKind::NotFound | std::io::ErrorKind::NotADirectory) => {}
            read => return read.ok(),
        }
    }
    None
}

fn settings(data: &Path, name: &str) -> Option<Json> {
    Json::parse(&settings_text(data, name)?)
}

fn set(object: &mut Json, key: &str, value: Json) {
    if let Json::Obj(fields) = object {
        match fields.iter_mut().find(|(name, _)| name == key) {
            Some(field) => field.1 = value,
            None => fields.push((key.to_string(), value)),
        }
    }
}

/// The hello the window opens with, read from `data`: None when there is none yet (a first start), when it was written for
/// another protocol, or when the language changed since (its strings would be the wrong ones).
pub fn start_answer(data: &Path, protocol: f64) -> Option<Json> {
    let mut answer = settings(data, START_FILE)?;
    if answer.get("protocol").opt_num() != Some(protocol) || answer.get("strings").obj().is_empty() {
        return None;
    }
    // kept by the version before an update: the welcome says this one from its first word (a line of the services could set it in the log before the new hello)
    set(&mut answer, "version", env!("CARGO_PKG_VERSION").into());
    let saved = settings(data, PREFERENCES_FILE).unwrap_or(Json::Null);
    if let Some(language) = saved.get("language").opt_str() {
        if language != answer.get("language").str() {
            return None;
        }
    }
    // what the preferences decide, read again as ui_bridge.op_hello reads them; the look as gui_common.reset_look leaves it when
    // it was not reset yet (the bridge writes it at this start)
    let reset = saved.get("look_reset").opt_num().unwrap_or(0.0) < LOOK_RESET;
    let theme = saved.get("theme").opt_str().filter(|theme| !theme.is_empty() && !reset).unwrap_or(crate::theme::CUSTOM);
    set(&mut answer, "theme", theme.into());
    // gui_common.random_theme: as the player saved it, else off
    let random = !reset && matches!(saved.get("theme_random"), Json::Bool(true));
    set(&mut answer, "theme_random", random.into());
    set(&mut answer, "theme_last", saved.get("theme_last").opt_str().unwrap_or("").into());
    set(&mut answer, "theme_custom", if reset { Json::Null } else { saved.get("theme_custom").clone() });
    set(&mut answer, "rounded_corners", (!reset && matches!(saved.get("rounded_corners"), Json::Bool(true))).into());
    set(&mut answer, "show_tips", (!matches!(saved.get("show_tips"), Json::Bool(false))).into());
    set(&mut answer, "log_timestamps", matches!(saved.get("log_timestamps"), Json::Bool(true)).into());
    // gui_common.corner_strength: the slider's value, else the former box's (on: the usual radius)
    if let Some(strength) = saved.get("corner_strength").opt_num().filter(|_| !reset) {
        set(&mut answer, "corner_strength", Json::Num(strength.clamp(0.0, f64::from(crate::gfx::CORNERS_PILL)).round()));
    }
    // written even when it is absent, unlike the corners: the kept hello is not written again at a save of Options, and may say the other style
    set(&mut answer, "window_style", WindowStyle::read(saved.get("window_style").str()).name().into());
    set(&mut answer, "bar_closed", match saved.get("bar_closed") { Json::Bool(closed) => (*closed).into(), _ => Json::Null });
    let split = saved.get("log_split").opt_num().filter(|split| (0.05..=1.0).contains(split)).unwrap_or(crate::grip::LOG_USUAL_SPLIT);
    set(&mut answer, "log_split", Json::Num(split));
    set(&mut answer, "log_closed", Json::Bool(saved.get("log_closed").bool() || split >= 0.999));
    set(&mut answer, "card_width", Json::Num(saved.get("card_width").opt_num().unwrap_or(0.0)));
    set(&mut answer, "card_closed", matches!(saved.get("card_closed"), Json::Bool(true)).into());
    set(&mut answer, "multi_height", Json::Num(saved.get("multi_height").opt_num().unwrap_or(0.0)));
    for key in ["queue_columns", "games_columns"] {
        set(&mut answer, key, saved.get(key).clone());
    }
    set(&mut answer, crate::phone::BOTH_KEY, matches!(saved.get(crate::phone::BOTH_KEY), Json::Bool(true)).into());
    set(&mut answer, "multi_open", matches!(saved.get("multi_open"), Json::Bool(true)).into());
    let mode = saved.get("system_mode").opt_str().unwrap_or("auto");
    let known = mode == "auto" || answer.get("systems").arr().iter().any(|system| system.get("id").str() == mode);
    set(&mut answer, "system_mode", if known { mode } else { "auto" }.into());
    for key in ["start_front_end", "start_front_end_fullscreen"] {
        set(&mut answer, key, matches!(saved.get(key), Json::Bool(true)).into());
    }
    Some(answer)
}

/// The window's style, by the preferences alone: what a window without a usable hello (a first start, another language) waits in.
pub fn saved_style(data: &Path) -> WindowStyle {
    settings(data, PREFERENCES_FILE).map_or_else(WindowStyle::default, |saved| WindowStyle::read(saved.get("window_style").str()))
}

// --- the window's place and size --------------------------------------------------------------------------------------

/// The key of the preferences that keeps the window's place and size (paths.save_preferences, through `preferences`).
pub const WINDOW_KEY: &str = "window";
/// The window's least size, in logical units (gui_window.LEAST_HEIGHT).
pub const LEAST: (f64, f64) = (1060.0, 530.0);

/// Where the window was when it was last in a window of its own (Arthur, 16 December 2026: it came back bigger and lower):
/// the outer position in the desktop's physical pixels, the inner size in logical units at the scale of the screen it was on
/// (so a 150 % screen gives it back the same pixels, never a little more each time), and whether it was maximised; maximised,
/// the place and size are the last ones it had before, which un-maximising gives back.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Geometry {
    pub x: i32,
    pub y: i32,
    pub width: f64,
    pub height: f64,
    pub maximized: bool,
}

impl Geometry {
    pub fn from_json(value: &Json) -> Option<Geometry> {
        let number = |key: &str| value.get(key).opt_num().filter(|number| number.is_finite());
        let (x, y, width, height) = (number("x")?, number("y")?, number("width")?, number("height")?);
        let sensible = |size: f64| (100.0..=20_000.0).contains(&size);
        (x.abs() < 100_000.0 && y.abs() < 100_000.0 && sensible(width) && sensible(height)).then(|| Geometry {
            x: x.round() as i32, y: y.round() as i32, width, height, maximized: matches!(value.get("maximized"), Json::Bool(true)),
        })
    }

    pub fn to_json(self) -> Json {
        // three decimals: the logical size of a physical one at 125, 150 or 175 % comes back to the same pixel
        let short = |size: f64| Json::Num((size * 1000.0).round() / 1000.0);
        Json::Obj(vec![("x".into(), Json::Num(self.x as f64)), ("y".into(), Json::Num(self.y as f64)), ("width".into(), short(self.width)),
                       ("height".into(), short(self.height)), ("maximized".into(), self.maximized.into())])
    }

    /// From what the window says of itself: its outer position and inner size in physical pixels, and its scale.
    pub fn of_window(position: (i32, i32), size: (u32, u32), scale: f64, maximized: bool) -> Geometry {
        let scale = if scale > 0.0 { scale } else { 1.0 };
        Geometry { x: position.0, y: position.1, width: size.0 as f64 / scale, height: size.1 as f64 / scale, maximized }
    }
}

/// The place and size the preferences in `data` keep, if any (an older file has none: the window opens as it always did).
pub fn saved_geometry(data: &Path) -> Option<Geometry> {
    Geometry::from_json(settings(data, PREFERENCES_FILE)?.get(WINDOW_KEY))
}

/// A screen: its place and size on the desktop in physical pixels, and its scale.
#[derive(Clone, Copy, Debug)]
pub struct Screen {
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
    pub scale: f64,
}

impl Screen {
    fn holds(&self, x: i32, y: i32) -> bool {
        x >= self.x && y >= self.y && x < self.x + self.width as i32 && y < self.y + self.height as i32
    }

    /// The most the window may take there, in logical units: the screen less the taskbar and the frame, as at a first start.
    fn room(&self) -> (f64, f64) {
        (self.width as f64 / self.scale - 40.0, self.height as f64 / self.scale - 90.0)
    }
}

/// Where the window opens from what was kept: there, when its title bar still lies on a screen; else (a screen unplugged, a
/// smaller resolution) centred on the first screen. Never larger than that screen, never smaller than the least size the
/// screen allows. No screen known (some Wayland desktops): as kept.
pub fn placed(kept: Geometry, screens: &[Screen]) -> Geometry {
    let Some(primary) = screens.first() else { return kept };
    // a point of the title bar, a little in from its left end: the part the player grabs to move it back
    let grab = (kept.x + 120, kept.y + 16);
    let on = screens.iter().find(|screen| screen.holds(grab.0, grab.1));
    let screen = on.unwrap_or(primary);
    let (room_w, room_h) = screen.room();
    let width = kept.width.min(room_w).max(LEAST.0.min(room_w));
    let height = kept.height.min(room_h).max(LEAST.1.min(room_h));
    let (x, y) = match on {
        Some(_) => (kept.x, kept.y),
        None => {
            let (w, h) = ((width * screen.scale).round() as i32, (height * screen.scale).round() as i32);
            (screen.x + (screen.width as i32 - w) / 2, (screen.y + (screen.height as i32 - h) / 2).max(screen.y))
        }
    };
    Geometry { x, y, width, height, maximized: kept.maximized }
}

/// The requests answered here rather than by the converter.
pub fn serves(op: &str) -> bool {
    matches!(op, "list_dir" | "clipboard_get" | "clipboard_set" | "memory")
}

/// The answer to a request `serves` accepts, as the bridge would give it ({"error": text} when it failed). It may wait
/// (a clipboard tool): call it off the window's thread.
pub fn answer(op: &str, fields: &Json, root: Option<&Path>) -> Json {
    let result = match op {
        "list_dir" => list_dir(fields.get("path").str(), !matches!(fields.get("files"), Json::Bool(false)), root),
        "clipboard_get" => Ok(Json::Obj(vec![("text".into(), clipboard_get().into())])),
        "clipboard_set" => Ok(Json::Obj(vec![("done".into(), clipboard_set(fields.get("text").str()).into())])),
        "memory" => match root {
            Some(root) => Ok(crate::memory::answer(fields, &data_folder(root))),
            None => Err("memory: no data folder".into()),
        },
        _ => Err(format!("{op}: not a local request")),
    };
    result.unwrap_or_else(|error| Json::Obj(vec![("error".into(), error.into())]))
}

// --- the file picker's folders -----------------------------------------------------------------------------------------

fn home() -> Option<PathBuf> {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).filter(|home| !home.is_empty()).map(PathBuf::from)
}

fn expand(path: &str) -> PathBuf {
    match (path.strip_prefix('~'), home()) {
        (Some(rest), Some(home)) if rest.is_empty() || rest.starts_with(['/', '\\']) => home.join(rest.trim_start_matches(['/', '\\'])),
        _ => PathBuf::from(path),
    }
}

/// A folder's full path, without the `\\?\` Windows puts before one it resolved (`Path.resolve` gives none).
fn resolved(path: &Path) -> std::io::Result<PathBuf> {
    let full = std::fs::canonicalize(path)?;
    let text = full.to_string_lossy();
    Ok(match text.strip_prefix(r"\\?\") {
        Some(rest) if !rest.starts_with("UNC\\") => PathBuf::from(rest),
        _ => full,
    })
}

/// The picker's shortcuts: the ROMS folder, the home folder and, on Windows, each drive, else the root.
fn places(root: Option<&Path>) -> Vec<String> {
    let mut places: Vec<PathBuf> = root.map(|root| root.join("ROMS")).into_iter().chain(home()).collect();
    if cfg!(windows) {
        places.extend((b'A'..=b'Z').map(|letter| PathBuf::from(format!("{}:\\", letter as char))));
    } else {
        places.push(PathBuf::from("/"));
    }
    let mut seen = Vec::new();
    for place in places {
        let text = place.to_string_lossy().into_owned();
        if !seen.contains(&text) && place.is_dir() {
            seen.push(text);
        }
    }
    seen
}

/// A folder's entries: folders first, then files, by name ignoring case; hidden ones left out (ui_bridge's old list_dir).
fn list_dir(path: &str, files: bool, root: Option<&Path>) -> Result<Json, String> {
    let folder = resolved(&expand(path)).map_err(|error| format!("{path}: {error}"))?;
    let mut entries = Vec::new();
    for entry in std::fs::read_dir(&folder).map_err(|error| format!("{}: {error}", folder.display()))?.flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.starts_with('.') {
            continue;
        }
        // like os.DirEntry.is_dir, a link counts as what it points to
        let Ok(meta) = std::fs::metadata(entry.path()) else { continue };
        if !meta.is_dir() && !files {
            continue;
        }
        entries.push((name, meta.is_dir(), if meta.is_dir() { 0 } else { meta.len() }));
    }
    entries.sort_by_cached_key(|(name, dir, _)| (!dir, name.to_lowercase()));
    let parent = folder.parent().unwrap_or(&folder).to_string_lossy().into_owned();
    let entries = entries.into_iter().map(|(name, dir, size)| Json::Obj(vec![
        ("name".into(), name.into()), ("dir".into(), dir.into()), ("size".into(), Json::Num(size as f64)),
    ])).collect::<Vec<_>>();
    Ok(Json::Obj(vec![
        ("path".into(), folder.to_string_lossy().as_ref().into()), ("parent".into(), parent.into()),
        ("entries".into(), Json::Arr(entries)), ("roots".into(), places(root).into()),
    ]))
}

// --- the licences and the browser ---------------------------------------------------------------------------------------

/// The complete licences shipped with the converter, from the folder its files sit in (`bundle`: the source tree, or the
/// packaged converter's contents): the project's licence, the public list of third parties, the music's notice, then
/// licenses/*.md by name ignoring case. Only those present.
pub fn notice_files(bundle: &Path) -> Vec<PathBuf> {
    let mut found: Vec<PathBuf> = ["LICENSE", "THIRD_PARTY_NOTICES.md", "assets/credits/NOTICE.md"].iter().map(|name| bundle.join(name)).collect();
    let mut licences: Vec<PathBuf> = std::fs::read_dir(bundle.join("licenses")).into_iter().flatten().flatten().map(|entry| entry.path())
        .filter(|path| path.extension().is_some_and(|extension| extension == "md")).collect();
    licences.sort_by_cached_key(|path| path.file_name().unwrap_or_default().to_string_lossy().to_lowercase());
    found.extend(licences);
    found.retain(|path| path.is_file());
    found
}

/// A licence's text, without the byte order mark some files start with.
pub fn notice_text(path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
    let text = String::from_utf8_lossy(&bytes);
    Ok(text.strip_prefix('\u{feff}').unwrap_or(&text).to_string())
}

/// Open a web page in the system's browser, without waiting for it: xdg-open, open on macOS, the shell's handler on Windows.
/// Only the window's own addresses come here (extras.rs, credits.rs).
pub fn open_page(address: &'static str) {
    let opener: &[&str] = if cfg!(windows) { &["rundll32", "url.dll,FileProtocolHandler"] } else { &[] };
    open_with_system(opener, address.as_ref());
}

/// Show a folder in the system's file manager, without waiting for it (platforms.open_local): xdg-open, open on macOS,
/// Explorer on Windows. Nothing happens when it is not a folder (the window never runs a file it was given).
pub fn open_folder(folder: &Path) {
    if folder.is_dir() {
        let folder = resolved(folder).unwrap_or_else(|_| folder.to_path_buf());
        open_with_system(if cfg!(windows) { &["explorer"] } else { &[] }, folder.as_os_str());
    }
}

/// Show a file in the system's file manager: on Windows its folder opens with the file selected; elsewhere, and when the file is no
/// longer there, the folder alone (no file manager of Linux takes a file on its command line the same way as the others).
pub fn show_file(file: &Path) {
    #[cfg(windows)]
    if file.is_file() {
        use std::os::windows::process::CommandExt;
        let mut command = tool(&["explorer"]);
        command.raw_arg(select_argument(file));
        start(command);
        return;
    }
    if let Some(folder) = file.parent() {
        open_folder(folder);
    }
}

/// Explorer's own form of it: the quotes around the path alone, never around the whole argument (a comma or a space in a name). The
/// path is made absolute, its links and mapped drives left as they are.
#[cfg(windows)]
fn select_argument(file: &Path) -> std::ffi::OsString {
    let mut argument = std::ffi::OsString::from("/select,\"");
    argument.push(std::path::absolute(file).unwrap_or_else(|_| file.to_path_buf()));
    argument.push("\"");
    argument
}

/// Run the system's opener (`opener`, else open on macOS and xdg-open elsewhere) on `target`, waited for on a thread.
fn open_with_system(opener: &[&str], target: &std::ffi::OsStr) {
    let opener: &[&str] = if !opener.is_empty() {
        opener
    } else if cfg!(target_os = "macos") {
        &["open"]
    } else {
        &["xdg-open"]
    };
    let mut command = tool(opener);
    command.arg(target);
    start(command);
}

/// Start what opens a window of the system's. Never under the tests or an offscreen preview.
fn start(mut command: Command) {
    if cfg!(test) || std::env::var_os("RETRO_RECOMP_PREVIEW").is_some() {
        return;
    }
    command.stdin(Stdio::null()).stdout(Stdio::null());
    // waited for on a thread, so the opener never stays behind as a zombie
    let _ = std::thread::Builder::new().name("open-page".into()).spawn(move || {
        if let Ok(mut child) = command.spawn() {
            let _ = child.wait();
        }
    });
}

// --- the clipboard -----------------------------------------------------------------------------------------------------

/// Whether a program is on PATH.
fn on_path(program: &str) -> bool {
    let Some(path) = std::env::var_os("PATH") else { return false };
    std::env::split_paths(&path).any(|folder| folder.join(program).is_file())
}

/// The system's clipboard tools, as (paste, copy) commands: PowerShell and clip on Windows, pbpaste and pbcopy on macOS,
/// wl-clipboard on Wayland, else xclip or xsel. Only those installed.
fn clipboard_tools() -> Vec<(&'static [&'static str], &'static [&'static str])> {
    if cfg!(windows) {
        return vec![(&["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"], &["clip"])];
    }
    if cfg!(target_os = "macos") {
        return vec![(&["pbpaste"], &["pbcopy"])];
    }
    let mut tools: Vec<(&'static [&'static str], &'static [&'static str])> = Vec::new();
    if std::env::var_os("WAYLAND_DISPLAY").is_some() {
        tools.push((&["wl-paste", "--no-newline"], &["wl-copy"]));
    }
    tools.push((&["xclip", "-selection", "clipboard", "-o"], &["xclip", "-selection", "clipboard"]));
    tools.push((&["xsel", "--clipboard", "--output"], &["xsel", "--clipboard", "--input"]));
    tools.into_iter().filter(|(paste, _)| on_path(paste[0])).collect()
}

fn tool(words: &[&str]) -> Command {
    let mut command = crate::process::command(words[0]);
    command.args(&words[1..]).stderr(Stdio::null());
    command
}

/// Run a clipboard tool, `input` on its standard input, for at most 3 s; its output when it succeeded.
fn run(words: &[&str], input: Option<&[u8]>) -> Option<Vec<u8>> {
    let mut command = tool(words);
    command.stdin(if input.is_some() { Stdio::piped() } else { Stdio::null() }).stdout(Stdio::piped());
    let mut child = command.spawn().ok()?;
    if let (Some(bytes), Some(mut stdin)) = (input, child.stdin.take()) {
        use std::io::Write;
        let _ = stdin.write_all(bytes);
    }
    // the output is read on a thread of its own, so a tool that writes a lot never blocks its own end
    let reader = child.stdout.take().map(|mut out| std::thread::spawn(move || {
        let mut bytes = Vec::new();
        let _ = std::io::Read::read_to_end(&mut out, &mut bytes);
        bytes
    }));
    let deadline = Instant::now() + Duration::from_secs(3);
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(10)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    };
    let output = reader.and_then(|reader| reader.join().ok()).unwrap_or_default();
    status.success().then_some(output)
}

fn clipboard_get() -> String {
    clipboard_tools().into_iter()
        .find_map(|(paste, _)| run(paste, None))
        .map(|bytes| String::from_utf8_lossy(&bytes).replace("\r\n", "\n"))
        .unwrap_or_default()
}

fn clipboard_set(text: &str) -> bool {
    // clip reads UTF-16 on Windows
    let bytes: Vec<u8> = if cfg!(windows) { text.encode_utf16().flat_map(u16::to_le_bytes).collect() } else { text.as_bytes().to_vec() };
    clipboard_tools().into_iter().any(|(_, copy)| run(copy, Some(&bytes)).is_some())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(windows)]
    #[test]
    fn explorer_is_asked_to_select_the_file_whatever_its_name() {
        let asked = |file: &str| select_argument(Path::new(file)).into_string().unwrap();
        assert_eq!(asked(r"D:\ROMs\Sega, Mega Drive\Sonic & Knuckles (W).md"), r#"/select,"D:\ROMs\Sega, Mega Drive\Sonic & Knuckles (W).md""#);
        assert_eq!(asked(r"\\nas\roms\é.sms"), r#"/select,"\\nas\roms\é.sms""#);
        assert_eq!(asked("D:/ROMs/a.sms"), r#"/select,"D:\ROMs\a.sms""#, "Explorer takes no forward slash");
    }

    fn scratch(name: &str) -> PathBuf {
        let folder = std::env::temp_dir().join(format!("retro-recomp-local-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&folder);
        std::fs::create_dir_all(&folder).unwrap();
        folder
    }

    #[test]
    fn a_folder_lists_folders_first_by_name_without_hidden_ones() {
        let folder = scratch("list");
        std::fs::create_dir(folder.join("zeta")).unwrap();
        std::fs::create_dir(folder.join("Alpha")).unwrap();
        std::fs::write(folder.join("b.sfc"), b"1234").unwrap();
        std::fs::write(folder.join("A.nes"), b"").unwrap();
        std::fs::write(folder.join(".hidden"), b"").unwrap();
        let listed = answer("list_dir", &crate::json::obj([("path", folder.to_string_lossy().as_ref().into())]), Some(&folder));
        assert!(listed.get("error").is_null(), "{listed}");
        let names: Vec<_> = listed.get("entries").arr().iter().map(|entry| entry.get("name").str().to_string()).collect();
        assert_eq!(names, ["Alpha", "zeta", "A.nes", "b.sfc"]);
        assert_eq!(listed.get("entries").at(3).get("size").num(), 4.0);
        assert!(listed.get("entries").at(0).get("dir").bool());
        let folders = answer("list_dir", &crate::json::obj([("path", folder.to_string_lossy().as_ref().into()), ("files", false.into())]), None);
        assert_eq!(folders.get("entries").arr().len(), 2);
        assert_eq!(Path::new(folders.get("parent").str()), resolved(&folder).unwrap().parent().unwrap());
        let missing = answer("list_dir", &crate::json::obj([("path", folder.join("none").to_string_lossy().as_ref().into())]), None);
        assert!(missing.get("error").opt_str().is_some());
        let _ = std::fs::remove_dir_all(&folder);
    }

    #[test]
    fn the_licences_come_in_the_order_the_notices_list_them() {
        let bundle = scratch("notices");
        std::fs::create_dir_all(bundle.join("licenses")).unwrap();
        std::fs::write(bundle.join("LICENSE"), "\u{feff}MIT License").unwrap();
        for name in ["zlib.md", "SDL2.md", "notes.txt"] {
            std::fs::write(bundle.join("licenses").join(name), name).unwrap();
        }
        let names: Vec<_> = notice_files(&bundle).iter().map(|path| path.file_name().unwrap().to_string_lossy().into_owned()).collect();
        assert_eq!(names, ["LICENSE", "SDL2.md", "zlib.md"], "missing files left out, only .md licences, by name");
        assert_eq!(notice_text(&bundle.join("LICENSE")).unwrap(), "MIT License");
        assert!(notice_text(&bundle.join("none")).is_err());
        let _ = std::fs::remove_dir_all(&bundle);
    }

    #[test]
    fn the_repository_ships_its_licences() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
        let names: Vec<_> = notice_files(root).iter().map(|path| path.file_name().unwrap().to_string_lossy().into_owned()).collect();
        assert_eq!(names[..2], ["LICENSE", "THIRD_PARTY_NOTICES.md"]);
        assert!(names.iter().any(|name| name == "Rust-window.md"));
        assert!(!names.iter().any(|name| name == "Tcl-Tk.md"));
        assert!(notice_text(&notice_files(root)[0]).unwrap().contains("MIT"));
    }

    #[test]
    fn the_window_comes_back_where_it_was_and_the_same_size() {
        use super::{placed, saved_geometry, Geometry, Screen, WINDOW_KEY};
        let data = std::env::temp_dir().join(format!("rr-geometry-{}", std::process::id()));
        std::fs::create_dir_all(&data).unwrap();
        // an older preferences file: no place kept, the window opens as it always did
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"language":"fr","log_split":0.6}"#).unwrap();
        assert_eq!(saved_geometry(&data), None);
        let kept = Geometry { x: 210, y: 64, width: 1113.0, height: 932.0, maximized: false };
        std::fs::write(data.join(PREFERENCES_FILE), format!(r#"{{"language":"fr","{WINDOW_KEY}":{}}}"#, kept.to_json())).unwrap();
        assert_eq!(saved_geometry(&data), Some(kept), "saved and read back as it was");
        let screens = [Screen { x: 0, y: 0, width: 2560, height: 1440, scale: 1.0 }];
        assert_eq!(placed(kept, &screens), kept, "on its screen: exactly there");
        let maximized = Geometry { maximized: true, ..kept };
        assert_eq!(placed(maximized, &screens), maximized, "maximised, with its last normal size for un-maximising");
        // damaged values are not taken
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"window":{"x":"a","y":0,"width":1120,"height":940}}"#).unwrap();
        assert_eq!(saved_geometry(&data), None);
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"window":{"x":0,"y":0,"width":0,"height":940}}"#).unwrap();
        assert_eq!(saved_geometry(&data), None);
        let _ = std::fs::remove_dir_all(&data);
    }

    #[test]
    fn a_place_no_screen_holds_any_more_is_centred_on_the_first_screen() {
        use super::{placed, Geometry, Screen};
        let primary = Screen { x: 0, y: 0, width: 1920, height: 1080, scale: 1.0 };
        let right = Screen { x: 1920, y: 0, width: 2560, height: 1440, scale: 1.5 };
        let on_right = Geometry { x: 2400, y: 100, width: 1200.0, height: 800.0, maximized: false };
        assert_eq!(placed(on_right, &[primary, right]), on_right, "the second screen is there: kept");
        let alone = placed(on_right, &[primary]);
        assert_eq!((alone.width, alone.height), (1200.0, 800.0));
        assert_eq!((alone.x, alone.y), ((1920 - 1200) / 2, (1080 - 800) / 2), "unplugged: centred on the first screen");
        // a place far above every screen, and a size larger than the screen: within it, never under the least size it allows
        let lost = Geometry { x: 300, y: -5000, width: 3000.0, height: 2000.0, maximized: false };
        let back = placed(lost, &[primary]);
        assert_eq!((back.width, back.height), (1920.0 - 40.0, 1080.0 - 90.0));
        assert!(back.y >= 0 && back.x >= 0);
        let small = Geometry { x: 10, y: 10, width: 400.0, height: 300.0, maximized: false };
        assert_eq!((placed(small, &[primary]).width, placed(small, &[primary]).height), (1060.0, 530.0), "the least size");
        assert_eq!(placed(small, &[]), small, "no screen known: as kept");
    }

    #[test]
    fn a_scaled_screen_gives_back_the_same_pixels_every_start() {
        // the inner size is kept in logical units at the screen's own scale, with three decimals: from physical pixels and back
        // it is the same pixel, start after start, at 100 to 200 %
        use super::Geometry;
        for scale in [1.0, 1.25, 1.5, 1.75, 2.0] {
            for physical in [1060u32, 1113, 1590, 1681, 1919, 2003] {
                let mut size = (physical, physical * 3 / 4);
                for _ in 0..10 {
                    let kept = Geometry::of_window((10, 20), size, scale, false);
                    let read = Geometry::from_json(&kept.to_json()).unwrap();
                    size = ((read.width * scale).round() as u32, (read.height * scale).round() as u32);
                }
                assert_eq!(size, (physical, physical * 3 / 4), "{scale} x, {physical} pixels");
            }
        }
    }

    /// Before the converter's services move them (retrorecomp/data_places.py) and after: the window opens with the same settings.
    #[test]
    fn the_settings_are_found_at_the_root_and_in_their_folder() {
        let data = scratch("two-places");
        assert_eq!(settings_text(&data, PREFERENCES_FILE), None);
        std::fs::write(data.join(PREFERENCES_FILE), "old").unwrap();
        assert_eq!(settings_text(&data, PREFERENCES_FILE).as_deref(), Some("old"), "not moved yet");
        let folder = data.join(SETTINGS_FOLDER);
        std::fs::create_dir_all(&folder).unwrap();
        assert_eq!(settings_text(&data, PREFERENCES_FILE).as_deref(), Some("old"), "its folder is there, not the file");
        std::fs::write(folder.join(PREFERENCES_FILE), "new").unwrap();
        assert_eq!(settings_text(&data, PREFERENCES_FILE).as_deref(), Some("new"), "both: the folder's");
        std::fs::remove_file(data.join(PREFERENCES_FILE)).unwrap();
        assert_eq!(settings_text(&data, PREFERENCES_FILE).as_deref(), Some("new"));
        // there but unreadable (not text here): never the older one in its stead
        std::fs::write(data.join(PREFERENCES_FILE), "old").unwrap();
        std::fs::write(folder.join(PREFERENCES_FILE), [0xffu8, 0xfe, 0x00]).unwrap();
        assert_eq!(settings_text(&data, PREFERENCES_FILE), None);
        // the folder is a file of the player's
        let odd = scratch("two-places-odd");
        std::fs::write(odd.join(SETTINGS_FOLDER), "a file").unwrap();
        std::fs::write(odd.join(PREFERENCES_FILE), "old").unwrap();
        assert_eq!(settings_text(&odd, PREFERENCES_FILE).as_deref(), Some("old"));
    }

    #[test]
    fn the_start_takes_the_saved_hello_and_the_preferences_on_top() {
        let data = scratch("start");
        assert!(start_answer(&data, 1.0).is_none(), "a first start has nothing to open with");
        std::fs::write(data.join(START_FILE), r#"{"protocol":1,"version":"1.15.6","language":"fr","strings":{"ready":"Prêt"},"theme":"retro",
            "systems":[{"id":"nes"}],"system_mode":"auto","log_split":0.5,"rounded_corners":true}"#).unwrap();
        let answer = start_answer(&data, 1.0).unwrap();
        assert_eq!(answer.get("strings").get("ready").str(), "Prêt");
        assert_eq!(answer.get("version").str(), env!("CARGO_PKG_VERSION"), "the first start after an update says the new version");
        assert!(!answer.get("start_front_end").bool());
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"language":"fr","theme":"dark","rounded_corners":false,"log_split":2,"look_reset":1,
            "card_width":250,"card_closed":true,"system_mode":"nes","start_front_end":true}"#).unwrap();
        let answer = start_answer(&data, 1.0).unwrap();
        assert_eq!(answer.get("theme").str(), "dark");
        assert!(!answer.get("theme_random").bool(), "a theme chosen before the random mode stays");
        assert!(!answer.get("rounded_corners").bool());
        assert_eq!(answer.get("log_split").num(), crate::grip::LOG_USUAL_SPLIT, "out of range: the default");
        assert_eq!((answer.get("card_width").num(), answer.get("card_closed").bool()), (250.0, true));
        assert_eq!(answer.get("system_mode").str(), "nes");
        assert!(answer.get("start_front_end").bool());
        assert!(answer.get("show_tips").bool(), "the tips: on unless switched off");
        let tipless = scratch("start-tips");
        std::fs::copy(data.join(START_FILE), tipless.join(START_FILE)).unwrap();
        std::fs::write(tipless.join(PREFERENCES_FILE), r#"{"language":"fr","show_tips":false}"#).unwrap();
        assert!(!start_answer(&tipless, 1.0).unwrap().get("show_tips").bool(), "the first frame is already without them");
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"system_mode":"gone"}"#).unwrap();
        assert_eq!(start_answer(&data, 1.0).unwrap().get("system_mode").str(), "auto");
        assert!(!start_answer(&data, 1.0).unwrap().get("theme_random").bool(), "no theme chosen: the same at each start (16 Dec 2026)");
        // a player of 1.15.1: the look is put back to the defaults once (gui_common.reset_look), then what is chosen stays
        let look = |answer: &Json| (answer.get("theme").str().to_string(), answer.get("theme_random").bool(), answer.get("rounded_corners").bool());
        std::fs::write(data.join(PREFERENCES_FILE), r##"{"theme":"ocean","theme_random":true,"rounded_corners":true,"theme_custom":["#101820","#F2AA4C"]}"##).unwrap();
        let answer = start_answer(&data, 1.0).unwrap();
        assert_eq!(look(&answer), ("custom".to_string(), false, false), "not reset yet: the defaults");
        assert!(answer.get("theme_custom").is_null(), "the brand's pair, not the one typed");
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"theme":"retro","theme_random":true,"rounded_corners":true,"look_reset":1}"#).unwrap();
        assert_eq!(look(&start_answer(&data, 1.0).unwrap()), ("retro".to_string(), true, true), "reset once: a choice made after it stays");
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"theme":"retro","theme_random":false,"theme_last":"lava","look_reset":1}"#).unwrap();
        let answer = start_answer(&data, 1.0).unwrap();
        assert_eq!((answer.get("theme_random").bool(), answer.get("theme_last").str()), (false, "lava"));
        // the window's style and its bar: the preferences', never the kept hello's
        let kept = std::fs::read_to_string(data.join(START_FILE)).unwrap();
        for (kept_style, saved, style, closed) in [("classic", r#"{"window_style":"modern","bar_closed":false}"#, "modern", Json::Bool(false)), ("modern", "{}", "classic", Json::Null),
                                                   ("modern", r#"{"window_style":"x","bar_closed":"x"}"#, "classic", Json::Null), ("modern", r#"{"window_style":true,"bar_closed":true}"#, "classic", Json::Bool(true))] {
            std::fs::write(data.join(START_FILE), kept.replacen('{', &format!(r#"{{"window_style":"{kept_style}","bar_closed":true,"#), 1)).unwrap();
            std::fs::write(data.join(PREFERENCES_FILE), saved).unwrap();
            let answer = start_answer(&data, 1.0).unwrap();
            assert_eq!((answer.get("window_style").str(), answer.get("bar_closed").to_string()), (style, closed.to_string()), "{saved} over {kept_style}");
            assert_eq!(saved_style(&data).name(), style);
        }
        std::fs::remove_file(data.join(PREFERENCES_FILE)).unwrap();
        assert_eq!(saved_style(&data), WindowStyle::Classic, "no preferences yet");
        std::fs::write(data.join(PREFERENCES_FILE), r#"{"language":"de"}"#).unwrap();
        assert!(start_answer(&data, 1.0).is_none(), "another language: its strings are not these");
        assert!(start_answer(&data, 2.0).is_none(), "another protocol");
        let _ = std::fs::remove_dir_all(&data);
    }

    #[test]
    fn the_data_folder_is_the_converters() {
        let root = scratch("root");
        if std::env::var_os("RETRO_RECOMP_DATA_DIR").is_none() && std::env::var_os("RETRO_RECOMP_CONVERTER").is_none() {
            assert_eq!(data_folder(&root), root.join("datas"));
            std::fs::write(root.join("RetroRecomp.py"), b"").unwrap();
            assert_eq!(data_folder(&root), root.join("Export").join("datas"));
        }
        let _ = std::fs::remove_dir_all(&root);
    }
}
