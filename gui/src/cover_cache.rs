//! The front-end's covers kept scaled on disk (wall_app.rs's decoder): reading a cover's PNG and scaling it takes some 20 ms
//! (its inflate and the averaging), reading the scaled picture back a fraction of one. A picture is kept under a name made
//! from what it was made of and for: the digest of the PNG's bytes (the services' thumbnails are named by digest and made
//! again with the same bytes, so a cover keeps its pictures when its thumbnail is written anew), the slot's width x height
//! and the share of it the picture takes. The folder is bounded in size, the least recently used out first; it is read,
//! written and trimmed only on the decoder's thread. Presentation only: nothing here is read by a converter or a game.
//!
//! The folder also remembers, for each game, the PNG its cover was last read from, so that a later opening of the front-end
//! shows the covers it already has before the services have said where each one is (they say it again, and a cover that
//! changed meanwhile is read anew).

use crate::gfx::Image;
use crate::wall::Cover;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

/// In the converter's data folder.
pub const FOLDER: &str = "wall-covers";
/// The services' thumbnails, the PNGs the covers are read from (box_art_cache.py).
pub const THUMBNAILS: &str = "ui-thumbnails";
/// The box-art cache of Options › Disk space: one size in MB for the services' thumbnails and these pictures, the thumbnails
/// taking THUMBNAILS_SHARE of it; about 2,400 covers in each at the default. The window's copy of box_art_cache.py's
/// bounds and rule, tied to them by tests/test_bridge_games.py (the window reads the size before the services answer).
pub const DEFAULT_MB: u64 = 1024;
pub const LEAST_MB: u64 = 128;
pub const MOST_MB: u64 = 4096;
pub const THUMBNAILS_SHARE: f64 = 0.6;
const PREFERENCE: &str = "box_art_cache_mb";

/// The size a saved or typed value stands for (box_art_cache.chosen): a number of 1 or more, whole MB within the bounds;
/// anything else (none, 0, less, not a number) the default.
pub fn chosen(value: Option<f64>) -> u64 {
    value.filter(|mb| mb.is_finite() && *mb >= 1.0).map_or(DEFAULT_MB, |mb| (mb as u64).clamp(LEAST_MB, MOST_MB))
}

/// This folder's share of a box-art cache of `mb` (as `chosen` gives it), in bytes.
pub fn limit(mb: u64) -> u64 {
    ((mb.clamp(LEAST_MB, MOST_MB) << 20) as f64 * (1.0 - THUMBNAILS_SHARE)) as u64
}

/// The size chosen in the preferences beside this folder (read on the decoder's thread).
pub fn chosen_mb(folder: &Path) -> u64 {
    let saved = folder.parent().and_then(|data| std::fs::read_to_string(data.join(crate::local::PREFERENCES_FILE)).ok())
        .and_then(|text| crate::json::Json::parse(&text));
    chosen(saved.and_then(|saved| saved.get(PREFERENCE).opt_num()))
}
const MAGIC: &[u8; 4] = b"RRWC";
/// The pictures' format and the way they are made: a change here gives every picture another name (the old ones age out).
const FORMAT: u32 = 1;
const SUFFIX: &str = ".cover";
const PATHS: &str = "paths.tsv";

/// FNV-1a over `bytes`, from `seed`.
fn fnv(bytes: &[u8], seed: u64) -> u64 {
    bytes.iter().fold(seed, |hash, byte| (hash ^ *byte as u64).wrapping_mul(0x0000_0100_0000_01b3))
}

/// The digest of a PNG's bytes (two FNV-1a passes from two seeds: 128 bits, not a security measure).
pub fn digest(bytes: &[u8]) -> u128 {
    (fnv(bytes, 0xcbf2_9ce4_8422_2325) as u128) << 64 | fnv(bytes, 0x6c62_272e_07bb_0142) as u128
}

/// The file name of a picture made from a PNG of this digest, for a slot of `bound` px and this share of it.
pub fn name(source: u128, bound: (i32, i32), share: f32) -> String {
    let key = format!("{FORMAT}:{source:032x}:{}x{}:{:08x}", bound.0, bound.1, share.to_bits());
    format!("{:016x}{:016x}{SUFFIX}", fnv(key.as_bytes(), 0xcbf2_9ce4_8422_2325), fnv(key.as_bytes(), 0x6c62_272e_07bb_0142))
}

/// A cover's two pictures and its shape (width / height of its source), as kept on disk.
pub fn encode(cover: &Cover, ratio: f32) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(32 + (cover.normal.pixels.len() + cover.grown.pixels.len()) * 4);
    bytes.extend_from_slice(MAGIC);
    for value in [FORMAT, cover.normal.width as u32, cover.normal.height as u32, cover.grown.width as u32, cover.grown.height as u32,
                  ratio.to_bits()] {
        bytes.extend_from_slice(&value.to_le_bytes());
    }
    for image in [&cover.normal, &cover.grown] {
        for pixel in &image.pixels {
            bytes.extend_from_slice(&pixel.to_le_bytes());
        }
    }
    bytes
}

/// The cover kept in `bytes`, for `bound`; None when they are not one (cut short, another format).
pub fn decode(bytes: &[u8], bound: (i32, i32)) -> Option<(Cover, f32)> {
    if bytes.get(..4)? != MAGIC {
        return None;
    }
    let word = |at: usize| -> Option<u32> { Some(u32::from_le_bytes(bytes.get(4 + at * 4..8 + at * 4)?.try_into().ok()?)) };
    if word(0)? != FORMAT {
        return None;
    }
    let (normal, grown) = ((word(1)? as usize, word(2)? as usize), (word(3)? as usize, word(4)? as usize));
    let ratio = f32::from_bits(word(5)?);
    let pixels = bytes.get(28..)?;
    // sizes read from a file: a damaged one never overflows (it is refused)
    let count = normal.0.checked_mul(normal.1)?.checked_add(grown.0.checked_mul(grown.1)?)?;
    if Some(pixels.len()) != count.checked_mul(4) {
        return None;
    }
    let mut words = pixels.chunks_exact(4).map(|px| u32::from_le_bytes([px[0], px[1], px[2], px[3]]));
    let mut take = |(width, height): (usize, usize)| Image { width, height, pixels: words.by_ref().take(width * height).collect() };
    let cover = Cover { normal: take(normal), grown: take(grown), bound };
    Some((cover, ratio))
}

/// A write cut short is removed at the next opening, unless it is this recent: another instance of the window may be writing it.
const PART_AGE: std::time::Duration = std::time::Duration::from_secs(60);
/// Over its bound, the folder is trimmed to this share of it (box_art_cache.py's TRIM). It is measured again before (another
/// instance of the window may write to it too), and after every tenth of its bound written here.
const TRIM: f64 = 0.9;

/// The pictures on disk: their sizes and when each was last used, read from the folder at the opening and before each trim.
pub struct Disk {
    folder: PathBuf,
    files: HashMap<String, (u64, SystemTime)>,
    total: u64,
    limit: u64,
    /// Written here since the folder was last measured.
    unmeasured: u64,
}

impl Disk {
    pub fn open(folder: PathBuf, limit: u64) -> Disk {
        let mut disk = Disk { folder, files: HashMap::new(), total: 0, limit, unmeasured: 0 };
        disk.measure(true);
        disk.trim();
        disk
    }

    /// The pictures in the folder as they are now; at the opening, the writes cut short (older than PART_AGE) go.
    fn measure(&mut self, opening: bool) {
        self.files.clear();
        self.unmeasured = 0;
        let now = SystemTime::now();
        for entry in std::fs::read_dir(&self.folder).into_iter().flatten().flatten() {
            let name = entry.file_name().to_string_lossy().into_owned();
            let Ok(meta) = entry.metadata() else { continue };
            let modified = meta.modified().unwrap_or(SystemTime::UNIX_EPOCH);
            if name.ends_with(SUFFIX) && meta.is_file() {
                self.files.insert(name, (meta.len(), modified));
            } else if opening && name.ends_with(".part") && now.duration_since(modified).is_ok_and(|age| age >= PART_AGE) {
                let _ = std::fs::remove_file(entry.path());
            }
        }
        self.total = self.files.values().map(|(size, _)| size).sum();
    }

    #[cfg(test)]
    pub fn total(&self) -> u64 {
        self.total
    }

    /// Another bound (Options): lowered, the least recently used go now.
    pub fn set_limit(&mut self, limit: u64) {
        self.limit = limit;
        self.trim();
    }

    /// Every picture removed (« Clear » in Options); the games' paths stay.
    pub fn clear(&mut self) {
        for name in std::mem::take(&mut self.files).into_keys() {
            let _ = std::fs::remove_file(self.folder.join(name));
        }
        self.total = 0;
    }

    /// A picture's bytes, marked as just used.
    pub fn read(&mut self, name: &str) -> Option<Vec<u8>> {
        self.files.get(name)?;
        let path = self.folder.join(name);
        let Ok(bytes) = std::fs::read(&path) else {
            self.forget(name);
            return None;
        };
        let now = SystemTime::now();
        if let Ok(file) = std::fs::File::options().write(true).open(&path) {
            let _ = file.set_modified(now);       // the order of use survives the next start
        }
        if let Some(entry) = self.files.get_mut(name) {
            entry.1 = now;
        }
        Some(bytes)
    }

    /// Keep a picture (written whole, then named), the least recently used out while the folder is over its bound.
    pub fn write(&mut self, name: &str, bytes: &[u8]) {
        if std::fs::create_dir_all(&self.folder).is_err() {
            return;
        }
        let path = self.folder.join(name);
        let partial = path.with_extension("part");
        if std::fs::write(&partial, bytes).is_err() || std::fs::rename(&partial, &path).is_err() {
            let _ = std::fs::remove_file(&partial);
            return;
        }
        self.forget(name);
        self.files.insert(name.to_string(), (bytes.len() as u64, SystemTime::now()));
        self.total += bytes.len() as u64;
        self.unmeasured += bytes.len() as u64;
        self.trim();
    }

    fn forget(&mut self, name: &str) {
        if let Some((size, _)) = self.files.remove(name) {
            self.total -= size;
        }
    }

    fn trim(&mut self) {
        if self.total <= self.limit && self.unmeasured <= self.limit / 10 {
            return;
        }
        self.measure(false);
        if self.total <= self.limit {
            return;
        }
        let target = (self.limit as f64 * TRIM) as u64;
        while self.total > target {
            let Some(oldest) = self.files.iter().min_by_key(|(_, (_, used))| *used).map(|(name, _)| name.clone()) else { break };
            let _ = std::fs::remove_file(self.folder.join(&oldest));
            self.forget(&oldest);
        }
    }

    /// The PNG each game's cover was last read from.
    pub fn paths(&self) -> HashMap<String, String> {
        let text = std::fs::read_to_string(self.folder.join(PATHS)).unwrap_or_default();
        text.lines().filter_map(|line| line.split_once('\t')).map(|(key, path)| (key.to_string(), path.to_string())).collect()
    }

    pub fn save_paths(&self, paths: &HashMap<String, String>) {
        if std::fs::create_dir_all(&self.folder).is_err() {
            return;
        }
        let mut lines: Vec<String> = paths.iter().filter(|(key, path)| !key.contains(['\t', '\n']) && !path.contains(['\t', '\n']))
            .map(|(key, path)| format!("{key}\t{path}")).collect();
        lines.sort();
        let path = self.folder.join(PATHS);
        let partial = path.with_extension("part");
        if std::fs::write(&partial, lines.join("\n")).is_err() || std::fs::rename(&partial, &path).is_err() {
            let _ = std::fs::remove_file(&partial);
        }
    }
}

/// The folder of the pictures in this data folder; none in a test that did not choose its data folder (a test never writes
/// the player's data).
pub fn folder(data: Option<&Path>) -> Option<PathBuf> {
    if cfg!(test) && std::env::var_os("RETRO_RECOMP_DATA_DIR").is_none() {
        return None;
    }
    data.map(|data| data.join(FOLDER))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cover(width: usize, height: usize, bound: (i32, i32)) -> Cover {
        let image = |w: usize, h: usize| Image { width: w, height: h, pixels: (0..(w * h) as u32).map(|at| 0xff00_0000 | at).collect() };
        Cover { normal: image(width, height), grown: image(width + 1, height + 2), bound }
    }

    fn scratch(name: &str) -> PathBuf {
        let folder = std::env::temp_dir().join(format!("retro-recomp-cover-cache-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&folder);
        folder
    }

    #[test]
    fn the_name_follows_the_source_the_slot_and_the_share() {
        let source = digest(b"a cover's PNG");
        let base = name(source, (150, 208), 1.0);
        assert_eq!(base, name(digest(b"a cover's PNG"), (150, 208), 1.0), "the same bytes, the same name");
        assert_ne!(base, name(digest(b"another PNG"), (150, 208), 1.0), "another picture");
        assert_ne!(base, name(source, (151, 208), 1.0), "another width");
        assert_ne!(base, name(source, (150, 209), 1.0), "another height");
        assert_ne!(base, name(source, (150, 208), crate::wall_decode::ICON_SHARE), "an icon's share of the slot");
        assert!(base.ends_with(SUFFIX) && base.len() == 32 + SUFFIX.len());
    }

    #[test]
    fn a_cover_comes_back_as_it_was_kept() {
        let kept = cover(3, 4, (3, 4));
        let (back, ratio) = decode(&encode(&kept, 0.7), (3, 4)).unwrap();
        assert_eq!((back.normal.width, back.normal.height, back.grown.width, back.grown.height), (3, 4, 4, 6));
        assert_eq!((back.normal.pixels, back.grown.pixels, ratio), (kept.normal.pixels, kept.grown.pixels, 0.7));
        let bytes = encode(&cover(3, 4, (3, 4)), 0.7);
        assert!(decode(&bytes[..bytes.len() - 1], (3, 4)).is_none(), "cut short");
        assert!(decode(b"PNG", (3, 4)).is_none());
        // a damaged header's sizes overflow: refused, never a panic
        let mut huge = bytes.clone();
        for at in 1..5 {
            huge[4 + at * 4..8 + at * 4].copy_from_slice(&u32::MAX.to_le_bytes());
        }
        assert!(decode(&huge, (3, 4)).is_none());
    }

    #[test]
    fn the_least_recently_used_go_first_once_over_the_bound() {
        let folder = scratch("evict");
        let picture = encode(&cover(8, 8, (8, 8)), 1.0);        // 28 + 4 * (64 + 90) bytes
        let size = picture.len() as u64;
        let file = |at: usize| format!("{at}{SUFFIX}");
        let pause = || std::thread::sleep(std::time::Duration::from_millis(20));
        let mut disk = Disk::open(folder.clone(), size * 10);
        for at in 0..10 {
            disk.write(&file(at), &picture);
            pause();
        }
        assert_eq!(disk.total(), size * 10, "at the bound, nothing goes");
        assert!(disk.read(&file(0)).is_some(), "the first one used again");
        pause();
        disk.write(&file(10), &picture);
        assert_eq!(disk.total(), size * 9, "over the bound: trimmed to 90 % of it");
        assert!(disk.read(&file(1)).is_none() && disk.read(&file(2)).is_none(), "the least recently used went");
        assert!(disk.read(&file(0)).is_some());
        pause();
        // the order of use is read again from the folder at the next start
        drop(disk);
        let mut again = Disk::open(folder.clone(), size * 5);
        assert_eq!(again.total(), size * 4, "trimmed to 90 % of a smaller bound");
        assert!(again.read(&file(3)).is_none(), "the least recently used of the last run");
        assert!(again.read(&file(10)).is_some());
        // a smaller size chosen in Options: the least recently used go at once; « Clear »: all of them
        again.set_limit(size * 2);
        assert_eq!(again.total(), size);
        assert!(again.read(&file(10)).is_some(), "the one just used stays");
        again.clear();
        assert_eq!(again.total(), 0);
        assert_eq!(std::fs::read_dir(&folder).unwrap().flatten().filter(|entry| entry.file_name().to_string_lossy().ends_with(SUFFIX)).count(), 0);
        let _ = std::fs::remove_dir_all(&folder);
    }

    #[test]
    fn another_window_writing_to_the_folder_is_counted_and_left_alone() {
        let folder = scratch("two");
        let picture = encode(&cover(8, 8, (8, 8)), 1.0);
        let size = picture.len() as u64;
        std::fs::create_dir_all(&folder).unwrap();
        // a write cut short a while ago goes; one being made now by another window stays
        let (old, young) = (folder.join("old.part"), folder.join("young.part"));
        std::fs::write(&old, b"cut").unwrap();
        std::fs::write(&young, b"being written").unwrap();
        let long_ago = SystemTime::now() - std::time::Duration::from_secs(120);
        std::fs::File::options().write(true).open(&old).unwrap().set_modified(long_ago).unwrap();
        let mut disk = Disk::open(folder.clone(), size * 4);
        assert!(!old.exists() && young.exists());
        // pictures the other window wrote: measured before trimming, so the folder stays within the bound
        disk.write("mine.cover", &picture);
        for at in 0..4 {
            std::fs::write(folder.join(format!("theirs{at}{SUFFIX}")), &picture).unwrap();
        }
        disk.write("mine2.cover", &picture);
        let on_disk: u64 = std::fs::read_dir(&folder).unwrap().flatten().filter(|entry| entry.file_name().to_string_lossy().ends_with(SUFFIX))
            .map(|entry| entry.metadata().unwrap().len()).sum();
        assert!(on_disk <= size * 4, "{on_disk} bytes over a bound of {}", size * 4);
        assert_eq!(disk.total(), on_disk);
        let _ = std::fs::remove_dir_all(&folder);
    }

    /// A saved size and the MB it stands for, on both sides (box_art_cache.chosen); kept on one line.
    const CASES: &str = r#"[[null, 1024], [0, 1024], [-5, 1024], [0.5, 1024], [1, 128], [50, 128], [128, 128], [1500.7, 1500], [4096, 4096], [99999, 4096], ["2048", 1024], ["many", 1024], [true, 1024]]"#;

    #[test]
    fn the_size_is_read_from_the_preferences_and_shared_with_the_thumbnails() {
        let data = scratch("preferences");
        let folder = data.join(FOLDER);
        assert_eq!(chosen_mb(&folder), DEFAULT_MB, "nothing saved");
        std::fs::create_dir_all(&data).unwrap();
        // one table for both sides: tests/test_bridge_games.py reads it here and gives it to box_art_cache.chosen
        for case in crate::json::Json::parse(CASES).unwrap().arr() {
            let (saved, mb) = (case.at(0).to_string(), case.at(1).num() as u64);
            std::fs::write(data.join(crate::local::PREFERENCES_FILE), format!(r#"{{"language":"fr","box_art_cache_mb":{saved}}}"#)).unwrap();
            assert_eq!(chosen_mb(&folder), mb, "{saved}");
        }
        assert_eq!(limit(1000), 400 << 20, "the window's covers take 40 % of the size, the thumbnails 60 %");
        assert_eq!(limit(1), limit(LEAST_MB));
        let _ = std::fs::remove_dir_all(&data);
    }

    #[test]
    fn the_games_paths_are_remembered() {
        let folder = scratch("paths");
        let disk = Disk::open(folder.clone(), limit(DEFAULT_MB));
        let paths: HashMap<String, String> = [("/export/a".to_string(), "C:/datas/ui-thumbnails/a.png".to_string())].into();
        disk.save_paths(&paths);
        assert_eq!(Disk::open(folder.clone(), limit(DEFAULT_MB)).paths(), paths);
        let _ = std::fs::remove_dir_all(&folder);
    }
}
