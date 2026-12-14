//! The packaged converter's one file (tools/runtime_payload.py, format 1): this program with the converter's folder appended.
//! The first start of a build unpacks that folder once into the user's cache, in a folder named after the build; every
//! later start, the window's services (`_bridge`) and the command line run the unpacked converter directly. A program with
//! nothing appended (built by Cargo, started from source) runs as before.

use std::ffi::OsString;
use std::fs::{self, File};
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::time::{Duration, SystemTime};

const MAGIC: &[u8; 8] = b"RRRUNTIM";
const FORMAT: u32 = 1;
/// start, length, build id, format, entries, MAGIC (runtime_payload.TRAILER).
const TRAILER: usize = 40;
/// kind, method, path length, size, stored size (runtime_payload.ENTRY).
const ENTRY: usize = 20;
#[cfg_attr(not(unix), allow(dead_code))]
const EXECUTABLE: u8 = 1;
const LINK: u8 = 2;
/// The variable naming this program to the converter it starts (retrorecomp/paths.program): the installation is this
/// file's folder, and an update replaces this file.
pub const LAUNCHER_VARIABLE: &str = "RETRO_RECOMP_LAUNCHER";
/// A build's folder no start has used for this long goes, once another build is unpacked.
const UNUSED: Duration = Duration::from_secs(7 * 24 * 3600);
const USED_MARK: &str = ".used";
/// The files a build was unpacked with, one « size name » a line: what a start compares the folder with.
const LIST: &str = ".files";

pub struct Runtime {
    /// The unpacked converter's folder.
    pub folder: PathBuf,
    /// This program: the file the player starts.
    pub program: PathBuf,
}

static RUNTIME: OnceLock<Runtime> = OnceLock::new();

/// The unpacked converter, once `prepare` found one.
pub fn get() -> Option<&'static Runtime> {
    RUNTIME.get()
}

fn converter(folder: &Path) -> PathBuf {
    folder.join(if cfg!(windows) { "Retro-Recomp.exe" } else { "Retro-Recomp" })
}

impl Runtime {
    pub fn converter(&self) -> PathBuf {
        converter(&self.folder)
    }

    /// The assets the converter carries (its PyInstaller contents folder).
    pub fn assets(&self) -> PathBuf {
        self.folder.join("_internal").join("assets")
    }

    /// The unpacked converter, told which file started it.
    pub fn command(&self) -> Command {
        let mut command = crate::process::command(self.converter());
        command.env(LAUNCHER_VARIABLE, &self.program);
        command
    }

    /// The installation's folder, as the converter computes it (retrorecomp/paths.workspace_directory): this file's
    /// folder, or the project above it when this file sits in a checkout's Export folder.
    pub fn root(&self) -> PathBuf {
        let application = self.program.parent().map(Path::to_path_buf).unwrap_or_default();
        match application.parent() {
            Some(project) if application.file_name().is_some_and(|name| name.eq_ignore_ascii_case("export"))
                && project.join("RetroRecomp.py").is_file() && project.join("retrorecomp").join("core.py").is_file() =>
            {
                project.to_path_buf()
            }
            _ => application,
        }
    }
}

struct Trailer {
    start: u64,
    length: u64,
    build: String,
}

fn number(bytes: &[u8]) -> u64 {
    bytes.iter().rev().fold(0, |value, &byte| value << 8 | byte as u64)
}

/// The converter this file carries, if any.
fn trailer(file: &mut File) -> Result<Option<Trailer>, String> {
    let size = file.seek(SeekFrom::End(0)).map_err(|error| error.to_string())?;
    if size < TRAILER as u64 {
        return Ok(None);
    }
    let mut end = [0u8; TRAILER];
    file.seek(SeekFrom::End(-(TRAILER as i64))).and_then(|_| file.read_exact(&mut end)).map_err(|error| error.to_string())?;
    if &end[32..40] != MAGIC {
        return Ok(None);
    }
    let (start, length) = (number(&end[0..8]), number(&end[8..16]));
    if number(&end[24..28]) != FORMAT as u64 || start.checked_add(length).and_then(|sum| sum.checked_add(TRAILER as u64)) != Some(size) {
        return Err("the converter appended to this program has an unknown or damaged form".into());
    }
    Ok(Some(Trailer { start, length, build: end[16..24].iter().map(|byte| format!("{byte:02x}")).collect() }))
}

/// Where builds are unpacked: the user's cache (XDG_CACHE_HOME or ~/.cache; %LOCALAPPDATA% on Windows), else beside
/// the program in its datas folder.
fn cache(program: &Path) -> PathBuf {
    let named = |name: &str| std::env::var_os(name).map(PathBuf::from).filter(|path| path.is_absolute());
    let base = if cfg!(windows) {
        named("LOCALAPPDATA")
    } else {
        named("XDG_CACHE_HOME").or_else(|| named("HOME").map(|home| home.join(".cache")))
    };
    match base {
        Some(base) => base.join("Retro-Recomp").join("runtime"),
        None => program.parent().unwrap_or(Path::new(".")).join("datas").join("runtime"),
    }
}

/// Find the converter appended to this program and make sure it is unpacked. None: nothing appended (a development build).
pub fn prepare() -> Result<Option<&'static Runtime>, String> {
    let program = this_program().map_err(|error| error.to_string())?;
    let mut file = File::open(&program).map_err(|error| format!("{}: {error}", program.display()))?;
    let Some(found) = trailer(&mut file)? else { return Ok(None) };
    let base = cache(&program);
    let folder = base.join(&found.build);
    if !whole(&folder) {
        // Never unpacked, or a file has gone since (an antivirus, a cleaner). A repair that fails (a full disk, the antivirus
        // again) leaves the folder as it was: what is still there is started, it may well miss nothing this start needs.
        match unpack(&mut file, &found, &base).and_then(|partial| swap(&partial, &folder, &base, &found.build)) {
            Ok(()) => tidy(&base, &found.build),
            Err(error) if !converter(&folder).is_file() => return Err(error),
            Err(_) => {}
        }
    }
    let _ = File::create(folder.join(USED_MARK));       // its date says this build is still started
    Ok(Some(RUNTIME.get_or_init(|| Runtime { folder, program })))
}

/// This program's path as the converter writes it (paths.program().resolve()): links resolved on Linux; on Windows as
/// started, since canonicalize there gives a `\\?\` path the converter never uses (the installation's token would differ).
fn this_program() -> std::io::Result<PathBuf> {
    let program = std::env::current_exe()?;
    if cfg!(windows) { Ok(program) } else { fs::canonicalize(program) }
}

/// One record's path, made of plain names only.
fn relative(name: &str) -> Option<PathBuf> {
    let path = PathBuf::from(name);
    (!name.is_empty() && path.components().all(|part| matches!(part, Component::Normal(_)))).then_some(path)
}

/// The files below `folder` as (size, name), in order; links are followed, they are files of the build too.
fn listing(folder: &Path) -> std::io::Result<String> {
    let (mut lines, mut folders) = (Vec::new(), vec![PathBuf::new()]);
    while let Some(inside) = folders.pop() {
        for entry in fs::read_dir(folder.join(&inside))? {
            let name = inside.join(entry?.file_name());
            let meta = fs::metadata(folder.join(&name))?;
            if meta.is_dir() {
                folders.push(name);
            } else {
                lines.push(format!("{} {}", meta.len(), name.to_str().ok_or(std::io::ErrorKind::InvalidData)?));
            }
        }
    }
    lines.sort();
    Ok(lines.join("\n"))
}

/// Every file the build was unpacked with is there, with its size.
fn whole(folder: &Path) -> bool {
    let Ok(list) = fs::read_to_string(folder.join(LIST)) else { return false };
    !list.is_empty() && list.lines().all(|line| line.split_once(' ').is_some_and(|(size, name)| {
        fs::metadata(folder.join(name)).is_ok_and(|meta| meta.len().to_string() == size)
    }))
}

/// Put a build just unpacked in the place of its folder, damaged or not there. Windows refuses to move the old folder while
/// another window of this build runs from it: it then stays, and the new copy goes.
fn swap(partial: &Path, folder: &Path, base: &Path, build: &str) -> Result<(), String> {
    if whole(folder) {
        let _ = fs::remove_dir_all(partial);            // another start of the same build repaired it first
        return Ok(());
    }
    let aside = base.join(format!(".old.{build}.{}", std::process::id()));
    let moved = fs::rename(folder, &aside).is_ok();
    let placed = fs::rename(partial, folder);
    if placed.is_err() {
        let _ = fs::remove_dir_all(partial);
        if moved && !folder.exists() {
            let _ = fs::rename(&aside, folder);
        }
    }
    let _ = fs::remove_dir_all(&aside);
    match placed {
        Err(error) if !folder.is_dir() => Err(format!("{}: {error}", folder.display())),
        _ => Ok(()),
    }
}

/// Unpack into a folder of this process, its name starting with a dot: the folder, complete.
fn unpack(file: &mut File, found: &Trailer, base: &Path) -> Result<PathBuf, String> {
    let mut body = vec![0u8; usize::try_from(found.length).map_err(|_| "too large")?];
    file.seek(SeekFrom::Start(found.start)).and_then(|_| file.read_exact(&mut body)).map_err(|error| error.to_string())?;
    let digest = sha256(&body);
    if digest[..8].iter().map(|byte| format!("{byte:02x}")).collect::<String>() != found.build {
        return Err("the converter appended to this program is damaged".into());
    }
    let partial = base.join(format!(".{}.{}", found.build, std::process::id()));
    let _ = fs::remove_dir_all(&partial);
    let written = write_records(&body, &partial).and_then(|_| {
        listing(&partial).and_then(|list| fs::write(partial.join(LIST), list)).map_err(|error| format!("{}: {error}", partial.display()))
    });
    if let Err(error) = written {
        let _ = fs::remove_dir_all(&partial);
        return Err(error);
    }
    Ok(partial)
}

fn write_records(body: &[u8], into: &Path) -> Result<(), String> {
    let failed = |path: &Path, error: std::io::Error| format!("{}: {error}", path.display());
    let damaged = || "the converter appended to this program is damaged".to_string();
    fs::create_dir_all(into).map_err(|error| failed(into, error))?;
    let mut links = Vec::new();
    let mut at = 0usize;
    while at < body.len() {
        let head = body.get(at..at + ENTRY).ok_or_else(damaged)?;
        let (kind, method, name_size) = (head[0], head[1], number(&head[2..4]) as usize);
        let (size, stored) = (number(&head[4..12]) as usize, number(&head[12..20]) as usize);
        at += ENTRY;
        let name = std::str::from_utf8(body.get(at..at + name_size).ok_or_else(damaged)?).map_err(|_| damaged())?;
        at += name_size;
        let data = body.get(at..at + stored).ok_or_else(damaged)?;
        at += stored;
        let path = into.join(relative(name).ok_or_else(damaged)?);
        let content = match method {
            0 => data.to_vec(),
            1 => crate::png::inflate(data).ok_or_else(damaged)?,
            _ => return Err(damaged()),
        };
        if content.len() != size {
            return Err(damaged());
        }
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent).map_err(|error| failed(parent, error))?;
        }
        if kind == LINK {
            let target = std::str::from_utf8(&content).map_err(|_| damaged())?.to_string();
            links.push((path, target));
            continue;
        }
        fs::write(&path, &content).map_err(|error| failed(&path, error))?;
        #[cfg(unix)]
        if kind == EXECUTABLE {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&path, fs::Permissions::from_mode(0o755)).map_err(|error| failed(&path, error))?;
        }
    }
    for (path, target) in links {
        // a link stays inside the folder (runtime_payload refuses any other)
        let resolved = path.parent().unwrap_or(into).join(&target);
        #[cfg(unix)]
        std::os::unix::fs::symlink(&target, &path).map_err(|error| failed(&path, error))?;
        #[cfg(not(unix))]
        fs::copy(&resolved, &path).map(|_| ()).map_err(|error| failed(&path, error))?;
        let _ = resolved;
    }
    Ok(())
}

/// Remove the builds no start has used for a week, and folders left by an unpacking that stopped.
fn tidy(base: &Path, keep: &str) {
    let Ok(entries) = fs::read_dir(base) else { return };
    let now = SystemTime::now();
    let age = |path: &Path| fs::metadata(path).and_then(|meta| meta.modified()).ok().and_then(|time| now.duration_since(time).ok());
    for entry in entries.flatten() {
        let (path, name) = (entry.path(), entry.file_name());
        if name == keep || !path.is_dir() {
            continue;
        }
        let mark = if name.to_string_lossy().starts_with('.') { path.clone() } else { path.join(USED_MARK) };
        if age(&mark).is_none_or(|age| age > UNUSED) {
            let _ = fs::remove_dir_all(&path);
        }
    }
}

/// Run the converter with these arguments (its command line), as this program: its output, input and exit code.
pub fn forward(runtime: &Runtime, arguments: &[OsString]) -> i32 {
    let mut command = runtime.command();
    command.args(arguments);
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        let error = command.exec();
        eprintln!("Retro-Recomp: {}: {error}", runtime.converter().display());
        1
    }
    #[cfg(not(unix))]
    match command.status() {
        Ok(status) => status.code().unwrap_or(1),
        Err(error) => {
            eprintln!("Retro-Recomp: {}: {error}", runtime.converter().display());
            1
        }
    }
}

/// The token and port of one installation (retrorecomp/window.instance_token).
fn instance(root: &Path) -> (String, u16) {
    let digest = sha256(root.to_string_lossy().to_lowercase().as_bytes());
    let hex: String = digest.iter().map(|byte| format!("{byte:02x}")).collect();
    let port = 49152 + (u16::from_str_radix(&hex[..4], 16).unwrap_or(0) as u32 % 16000) as u16;
    (hex[..16].to_string(), port)
}

/// True when a converter of this installation already runs: it was asked to come to the front (window.claim_instance),
/// and this start leaves before opening a window.
pub fn another_running(root: &Path) -> bool {
    let (token, port) = instance(root);
    let address = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut peer) = std::net::TcpStream::connect_timeout(&address, Duration::from_secs(1)) else { return false };
    let _ = peer.set_read_timeout(Some(Duration::from_secs(1)));
    if peer.write_all(format!("{token}\n").as_bytes()).is_err() {
        return false;
    }
    let mut answer = [0u8; 32];
    let read = peer.read(&mut answer).unwrap_or(0);
    answer[..read].starts_with(format!("RR {token}").as_bytes())
}

/// SHA-256 (FIPS 180-4).
pub fn sha256(data: &[u8]) -> [u8; 32] {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
        0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
        0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
        0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
        0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
        0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];
    let mut state: [u32; 8] = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    let mut tail = data[data.len() / 64 * 64..].to_vec();
    tail.push(0x80);
    while tail.len() % 64 != 56 {
        tail.push(0);
    }
    tail.extend_from_slice(&((data.len() as u64) * 8).to_be_bytes());
    for block in data[..data.len() / 64 * 64].chunks_exact(64).chain(tail.chunks_exact(64)) {
        let mut w = [0u32; 64];
        for (index, word) in block.chunks_exact(4).enumerate() {
            w[index] = u32::from_be_bytes([word[0], word[1], word[2], word[3]]);
        }
        for index in 16..64 {
            let s0 = w[index - 15].rotate_right(7) ^ w[index - 15].rotate_right(18) ^ (w[index - 15] >> 3);
            let s1 = w[index - 2].rotate_right(17) ^ w[index - 2].rotate_right(19) ^ (w[index - 2] >> 10);
            w[index] = w[index - 16].wrapping_add(s0).wrapping_add(w[index - 7]).wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = state;
        for index in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let choice = (e & f) ^ (!e & g);
            let first = h.wrapping_add(s1).wrapping_add(choice).wrapping_add(K[index]).wrapping_add(w[index]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let majority = (a & b) ^ (a & c) ^ (b & c);
            let second = s0.wrapping_add(majority);
            (h, g, f, e, d, c, b, a) = (g, f, e, d.wrapping_add(first), c, b, a, first.wrapping_add(second));
        }
        for (value, add) in state.iter_mut().zip([a, b, c, d, e, f, g, h]) {
            *value = value.wrapping_add(add);
        }
    }
    let mut out = [0u8; 32];
    for (index, value) in state.iter().enumerate() {
        out[index * 4..index * 4 + 4].copy_from_slice(&value.to_be_bytes());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hex(bytes: &[u8]) -> String {
        bytes.iter().map(|byte| format!("{byte:02x}")).collect()
    }

    #[test]
    fn sha256_matches_the_standard() {
        assert_eq!(hex(&sha256(b"")), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert_eq!(hex(&sha256(b"abc")), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        let long = vec![b'a'; 1000];
        assert_eq!(hex(&sha256(&long)), "41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3");
    }

    #[test]
    fn instance_matches_the_converter() {
        // retrorecomp/window.instance_token for the folder '/Games/Retro-Recomp'
        let (token, port) = instance(Path::new("/Games/Retro-Recomp"));
        assert_eq!((token.as_str(), port), ("9f0c4f9027bedb0f", 57868));
    }

    #[test]
    fn records_unpack_and_refuse_paths_that_leave() {
        // what tools/runtime_payload.py writes: one stored file, one zlib file (a stored deflate block), one link
        fn record(kind: u8, method: u8, name: &str, size: usize, data: &[u8]) -> Vec<u8> {
            let mut out = vec![kind, method];
            out.extend_from_slice(&(name.len() as u16).to_le_bytes());
            out.extend_from_slice(&(size as u64).to_le_bytes());
            out.extend_from_slice(&(data.len() as u64).to_le_bytes());
            out.extend_from_slice(name.as_bytes());
            out.extend_from_slice(data);
            out
        }
        let zlib = [0x78, 0x01, 0x01, 0x03, 0x00, 0xfc, 0xff, b'a', b'b', b'c', 0, 0, 0, 0];
        let mut body = record(0, 0, "plain.txt", 5, b"hello");
        body.extend(record(EXECUTABLE, 1, "bin/tool", 3, &zlib));
        body.extend(record(LINK, 0, "bin/again", 4, b"tool"));
        let folder = std::env::temp_dir().join(format!("rr-runtime-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&folder);
        write_records(&body, &folder).unwrap();
        assert_eq!(fs::read(folder.join("plain.txt")).unwrap(), b"hello");
        assert_eq!(fs::read(folder.join("bin/tool")).unwrap(), b"abc");
        assert_eq!(fs::read(folder.join("bin/again")).unwrap(), b"abc");
        // a build is whole with its list, and no longer once one of its files has gone or changed size
        assert!(!whole(&folder));
        let list = listing(&folder).unwrap();
        assert_eq!(list.lines().count(), 3);
        fs::write(folder.join(LIST), &list).unwrap();
        assert!(whole(&folder));
        fs::write(folder.join("plain.txt"), b"hell").unwrap();
        assert!(!whole(&folder));
        fs::write(folder.join("plain.txt"), b"hello").unwrap();
        assert!(whole(&folder));
        fs::remove_file(folder.join("bin/tool")).unwrap();
        assert!(!whole(&folder));
        // a repair takes the damaged folder's place, and one that cannot puts the folder back
        let base = folder.with_extension("base");
        let _ = fs::remove_dir_all(&base);
        let (fresh, build) = (base.join(".build.1"), base.join("build"));
        write_records(&body, &fresh).unwrap();
        fs::rename(&folder, &build).unwrap();
        swap(&fresh, &build, &base, "build").unwrap();
        assert!(build.join("bin/tool").is_file() && !fresh.exists());
        assert!(swap(&base.join(".nothing"), &build, &base, "build").is_ok());
        assert!(build.join("bin/tool").is_file());
        assert_eq!(fs::read_dir(&base).unwrap().count(), 1);
        assert!(swap(&base.join(".nothing"), &base.join("other"), &base, "other").is_err());
        let _ = fs::remove_dir_all(&base);
        assert!(write_records(&record(0, 0, "../out", 1, b"x"), &folder).is_err());
        assert!(write_records(&record(0, 0, "/abs", 1, b"x"), &folder).is_err());
        let _ = fs::remove_dir_all(&folder);
    }
}
