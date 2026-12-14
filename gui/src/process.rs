//! The one place the window starts another program from (bridge.rs, runtime.rs, local.rs, the previews). This program has no
//! console of its own on Windows, its tests neither, so a console program it starts plainly, Python first, opens one on the
//! player's screen. The test below keeps every other file from starting one itself.

use std::ffi::OsStr;
use std::process::Command;

/// `program`, not started yet, which will show no console.
pub fn command(program: impl AsRef<OsStr>) -> Command {
    #[allow(unused_mut)]
    let mut command = Command::new(program);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    command
}

#[cfg(test)]
mod tests {
    /// No console window on Arthur's screen (14 Dec 2026: the previews opened two each).
    #[test]
    fn every_program_is_started_from_here() {
        let sources = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
        let mut read = 0;
        for entry in std::fs::read_dir(&sources).unwrap() {
            let path = entry.unwrap().path();
            if path.extension().is_none_or(|kind| kind != "rs") || path.file_name().is_some_and(|name| name == "process.rs") {
                continue;
            }
            let text = std::fs::read_to_string(&path).unwrap();
            for word in ["Command::new", "creation_flags"] {
                assert!(!text.contains(word), "{}: « {word} », use process::command", path.display());
            }
            read += 1;
        }
        assert!(read > 30, "the sources were read: {read}");
    }

    /// Windows itself says so: the child has a console, and that console has no window.
    #[cfg(windows)]
    #[test]
    fn a_console_program_gets_no_window() {
        let output = super::command("powershell.exe").args(["-NoProfile", "-NonInteractive", "-Command",
            "(Add-Type -PassThru -Name K -Namespace W -MemberDefinition '[DllImport(\"kernel32.dll\")] public static extern System.IntPtr GetConsoleWindow();')::GetConsoleWindow()"])
            .stdin(std::process::Stdio::null()).output().unwrap();
        assert_eq!(String::from_utf8_lossy(&output.stdout).trim(), "0", "{}", String::from_utf8_lossy(&output.stderr));
    }
}
