//! The converter's services: `RetroRecomp.py _bridge` (or the frozen converter's `_bridge`), started beside the window,
//! newline-separated JSON on its standard input and output (retrorecomp/ui_bridge.py). A reader thread hands every line to
//! the window's event loop; requests carry a number and their answer comes back with it.

use crate::json::{obj, Json};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};

/// A line from the bridge: an answer to request `re`, or an event.
pub enum Incoming {
    Answer(u64, Json),
    Event(String, Json),
    Closed(String),
}

pub struct Bridge {
    child: Child,
    input: ChildStdin,
    next: u64,
}

/// Where the converter is: the folder holding RetroRecomp.py (from source) or the frozen RetroRecomp executable, found
/// beside this program or in one of the folders above it; RETRO_RECOMP_ROOT overrides.
pub fn converter_root() -> Option<PathBuf> {
    if let Some(root) = std::env::var_os("RETRO_RECOMP_ROOT") {
        return Some(PathBuf::from(root));
    }
    if let Some(runtime) = crate::runtime::get() {
        return Some(runtime.root());
    }
    let exe = std::env::current_exe().ok()?;
    exe.ancestors().skip(1).take(6).find(|folder| folder.join("RetroRecomp.py").is_file() || frozen(folder).is_some())
        .map(Path::to_path_buf)
}

/// The packaged converter: named by the converter that started this window (RETRO_RECOMP_CONVERTER), else found in `folder`.
fn frozen(folder: &Path) -> Option<PathBuf> {
    if let Some(path) = std::env::var_os("RETRO_RECOMP_CONVERTER").map(PathBuf::from).filter(|path| path.is_file()) {
        return Some(path);
    }
    let names: &[&str] = if cfg!(windows) { &["Retro-Recomp.exe", "RetroRecomp.exe"] } else { &["Retro-Recomp", "RetroRecomp"] };
    // never this program itself (a one file whose converter is unpacked elsewhere): it would start itself again and again
    let this = std::env::current_exe().and_then(std::fs::canonicalize).ok();
    names.iter().map(|name| folder.join(name))
        .find(|path| path.is_file() && std::fs::canonicalize(path).ok() != this)
}

fn command(root: &Path) -> Command {
    let mut command = if let Some(runtime) = crate::runtime::get() {
        // the converter unpacked from this program (runtime.rs)
        let mut command = runtime.command();
        command.arg("_bridge");
        command
    } else if root.join("RetroRecomp.py").is_file() && std::env::var_os("RETRO_RECOMP_CONVERTER").is_none() {
        let python = std::env::var_os("RETRO_RECOMP_PYTHON")
            .unwrap_or_else(|| if cfg!(windows) { "python".into() } else { "python3".into() });
        let mut command = Command::new(python);
        command.args(["-B", "RetroRecomp.py", "_bridge"]);
        command
    } else if let Some(exe) = frozen(root) {
        let mut command = Command::new(exe);
        command.arg("_bridge");
        command
    } else {
        // nothing to start: the spawn fails and the window says so
        Command::new(root.join("RetroRecomp.py"))
    };
    command.current_dir(root).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit());
    command.env("PYTHONIOENCODING", "utf-8");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no console behind the window
    }
    command
}

impl Bridge {
    /// Start the converter's services; `deliver` receives every line, on the reader thread.
    pub fn start(root: &Path, deliver: impl Fn(Incoming) + Send + 'static) -> Result<Bridge, String> {
        Bridge::start_in(root, None, deliver)
    }

    /// The same, the services' data folder set to `data` (a scratch folder: RETRO_RECOMP_DATA_DIR).
    pub fn start_in(root: &Path, data: Option<&Path>, deliver: impl Fn(Incoming) + Send + 'static) -> Result<Bridge, String> {
        let mut command = command(root);
        if let Some(data) = data {
            // a scratch run (the tests): its own data folder, and it never takes the installation's single instance
            command.env("RETRO_RECOMP_DATA_DIR", data).env("RETRO_RECOMP_SINGLE_INSTANCE", "0");
        }
        let mut child = command.spawn().map_err(|error| format!("{}: {error}", root.display()))?;
        let input = child.stdin.take().ok_or("no input")?;
        let output = child.stdout.take().ok_or("no output")?;
        std::thread::Builder::new().name("bridge-reader".into()).spawn(move || {
            let mut reader = BufReader::new(output);
            let mut line = String::new();
            loop {
                line.clear();
                match reader.read_line(&mut line) {
                    Ok(0) | Err(_) => break,
                    Ok(_) => {}
                }
                let Some(message) = Json::parse(line.trim()) else { continue };
                if let Some(number) = message.get("re").opt_num() {
                    deliver(Incoming::Answer(number as u64, message));
                } else {
                    let name = message.get("ev").str().to_string();
                    deliver(Incoming::Event(name, message));
                }
            }
            deliver(Incoming::Closed("the converter's services stopped".into()));
        }).map_err(|error| error.to_string())?;
        Ok(Bridge { child, input, next: 1 })
    }

    /// Send request `op` with its fields; returns its number (the answer carries it).
    pub fn send(&mut self, op: &str, fields: Json) -> u64 {
        let number = self.next;
        self.next += 1;
        let mut message = obj([("id", Json::Num(number as f64)), ("op", op.into())]);
        if let (Json::Obj(all), Json::Obj(more)) = (&mut message, fields) {
            all.extend(more);
        }
        let mut line = message.to_string();
        line.push('\n');
        let _ = self.input.write_all(line.as_bytes()).and_then(|_| self.input.flush());
        number
    }

    /// Ask the services to end, and wait for them: a running conversion is stopped first, a published room withdrawn (2.5 s)
    /// and an update's download removed (5 s, UPDATE_STOP_WAIT). They usually end at once; 8 s at most, then they are ended.
    pub fn quit(&mut self) {
        self.send("quit", Json::Obj(Vec::new()));
        for _ in 0..200 {
            if let Ok(Some(_)) = self.child.try_wait() {
                return;
            }
            std::thread::sleep(std::time::Duration::from_millis(40));
        }
        let _ = self.child.kill();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::mpsc;

    /// The window's side against the real services (Python runs, so it is asked for: `cargo test -- --ignored`).
    #[test]
    #[ignore]
    fn hello_through_the_real_services_is_kept_for_the_next_start() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let scratch = std::env::temp_dir().join(format!("retro-recomp-bridge-{}", std::process::id()));
        std::fs::create_dir_all(&scratch).unwrap();
        let (sender, receiver) = mpsc::channel();
        let mut bridge = Bridge::start_in(&root, Some(&scratch), move |incoming| {
            let _ = sender.send(incoming);
        }).unwrap();
        let answer = |receiver: &mpsc::Receiver<Incoming>, number: u64| loop {
            match receiver.recv_timeout(std::time::Duration::from_secs(60)).unwrap() {
                Incoming::Answer(re, message) if re == number => return message,
                Incoming::Closed(why) => panic!("{why}"),
                _ => {}
            }
        };
        let hello = answer(&receiver, bridge.send("hello", Json::Obj(Vec::new())));
        assert_eq!(hello.get("protocol").num(), 1.0);
        assert!(!hello.get("systems").arr().is_empty());
        assert!(hello.get("strings").get("ready").opt_str().is_some());
        // the hello is kept for the next start, which reads it before any bridge runs (local.rs)
        let early = crate::local::start_answer(&scratch, 1.0).expect("the hello kept in the data folder");
        assert_eq!(early.get("strings").get("ready").str(), hello.get("strings").get("ready").str());
        bridge.quit();
        let _ = std::fs::remove_dir_all(&scratch);
    }
}
