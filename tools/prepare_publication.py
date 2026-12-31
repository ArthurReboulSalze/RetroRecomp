"""Prepare and audit public sources and converter releases; never upload them."""
from __future__ import annotations

import argparse
import hashlib
import json
import marshal
import os
from pathlib import Path
import re
import shutil
import tempfile
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import __version__ as VERSION
from tools import upgrade_notes
PUBLIC_LIST = "tools/public-files.txt"


def read_public_list(path: Path) -> tuple[str, ...]:
    """The explicit list of the public files: one path per line, `#` for the notes at its head."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return tuple(sorted({line.strip() for line in lines if line.strip() and not line.startswith("#")}))


def public_list_text(path: Path) -> str:
    """The list in its one form (sorted, none twice): sorted, two branches that add files rarely meet."""
    notes = [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("#")]
    return "\n".join([*notes, *read_public_list(path)]) + "\n"


PUBLIC_FILES = read_public_list(ROOT / PUBLIC_LIST)
PUBLIC_SET = frozenset(PUBLIC_FILES)


def is_public(name: str) -> bool:
    """On the public list, or a change note of the coming release (docs/upgrades/, tools/upgrade_notes.py): its text goes into
    docs/UPGRADES.md, a public page, so the notes are not listed one by one."""
    return name in PUBLIC_SET or upgrade_notes.is_fragment(name)


# Every public converter module is frozen into the executable, including ones
# no application path imports yet (profiles in development): packaging passes
# these as hidden imports and audit_executable checks each against its source.
PUBLIC_MODULES = tuple(sorted(name[:-3].replace("/", ".").removesuffix(".__init__")
                              for name in PUBLIC_FILES if name.startswith("retrorecomp/") and name.endswith(".py")))


# Third-party modules the converter needs that PyInstaller's analysis can miss (none since the Tk window left: the window is the
# Rust program in gui/, bundled beside the modules, WINDOW_BINARY).
RUNTIME_MODULES = ()


def write_module_forms(directory: Path, source: Path = None) -> Path:
    """The table of module forms the frozen converter reads for its stamps (compilation_inputs.FORMS_RESOURCE, stamp label
    v4): every public module's form, from the public sources. Packaging bundles it at the executable's root."""
    from retrorecomp.compilation_inputs import FORMS_RESOURCE, forms_table
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / FORMS_RESOURCE
    table = forms_table(source or Path(__file__).resolve().parents[1], PUBLIC_MODULES)
    path.write_bytes((json.dumps(table, indent=0, sort_keys=True) + "\n").encode("ascii"))
    return path


# What the converter never uses is left out of the executable, so the onefile unpack at each start writes less (Arthur,
# 7 December 2026: the packed converter stood still about 4 s, most of it the unpack writing 2025 files). Tk and Tcl entirely
# (the window is the Rust program, WINDOW_BINARY; the converter shows no Tk window since 1.15), Pillow's Tk bridge, and Pillow's
# AVIF codec (no cover source serves AVIF; a picture it cannot read is a cover not found), 7.9 MB. audit_executable refuses an
# executable that carries them.
PACKAGING_EXCLUDED_MODULES = ("numpy", "PIL.AvifImagePlugin", "PIL._avif", "tkinter", "_tkinter", "PIL.ImageTk",
                              "PIL._tkinter_finder")
PACKAGING_EXCLUDED_PAYLOAD = ("_tcl_data/", "_tk_data/", "tcl8/", "PIL/_avif")
# The window (gui/, cargo build --release): bundled at the executable's root, started by retrorecomp/window.py from the unpack
# folder, so the download stays one file and an update replaces the window with the converter.
WINDOW_BINARY = "RetroRecomp-gui.exe" if os.name == "nt" else "RetroRecomp-gui"


def build_window(root: Path) -> Path:
    """`cargo build --release` of the window (gui/), for the packaging scripts; the path of the program it made."""
    import subprocess
    subprocess.run(["cargo", "build", "--release", "--locked"], cwd=root / "gui", check=True)
    target = Path(os.environ.get("CARGO_TARGET_DIR") or root / "gui" / "target")
    path = target / "release" / WINDOW_BINARY
    if not path.is_file():
        raise RuntimeError(f"The window was not built: {path}")
    return path


def packaging_exclude_args() -> list:
    """PyInstaller's arguments leaving PACKAGING_EXCLUDED_MODULES out (both packaging scripts)."""
    return [part for module in PACKAGING_EXCLUDED_MODULES for part in ("--exclude-module", module)]


def excluded_payload(name: str) -> bool:
    """True for a file of the executable that PACKAGING_EXCLUDED_PAYLOAD leaves out."""
    return name.replace("\\", "/").startswith(PACKAGING_EXCLUDED_PAYLOAD)


# The PyInstaller both packaging scripts check before building.
PYINSTALLER_VERSION = "6.22.3"
# The Pillow whose notice is licenses/Pillow.md (THIRD_PARTY_NOTICES.md names it too): another one brings other codecs, under other texts.
PILLOW_VERSION = "13.0.0"


def write_module_hook(directory: Path) -> Path:
    """PyInstaller hook listing PUBLIC_MODULES (a command line would be too long on Windows)."""
    directory.mkdir(parents=True, exist_ok=True)
    hook = directory / "hook-retrorecomp.py"
    hook.write_text("hiddenimports = " + repr(list(PUBLIC_MODULES) + list(RUNTIME_MODULES)) + "\n", encoding="utf-8")
    return hook
# Each converter carries only the UPX build that packs its own games
# (retrorecomp/packing.py): the Windows one, or the Linux x86-64 one.
PACKERS = frozenset(("assets/tools/upx.exe", "assets/tools/upx-amd64_linux"))
PACKER = "assets/tools/upx.exe" if os.name == "nt" else "assets/tools/upx-amd64_linux"
# Public in the repository but never packaged: the maintainer campaigns' source
# for the shared base. The executable carries no compilation path; the base
# travels as Retro-Recomp-base.zip beside it.
UNBUNDLED_FILES = frozenset(("assets/compilation-knowledge.json.gz",))
# The X68000 generators the SDK stamp reads (x68000_conversion.SDK_TOOLS, checked by
# test_packing); the other public X68000 tools are development checks, never packaged.
X68000_SDK_TOOLS = ("x68000_native.py", "x68000_reference.py", "x68000_reference_check.py",
                    "x68000_base74.py", "x68000_state_hardware.py")
BUNDLED_FILES = frozenset(p for p in PUBLIC_FILES
                          if p not in UNBUNDLED_FILES
                          and (p.startswith(("native/", "assets/", "profiles/", "MEDIAS/trackers_chiploom/"))
                          or (p.startswith("licenses/") and p.endswith(".md"))
                          or p in {"LICENSE", "THIRD_PARTY_NOTICES.md"}
                          # X68000 generators: hashed into the SDK stamp, read as files by CMake.
                          or p.removeprefix("tools/") in X68000_SDK_TOOLS)
                          and (p not in PACKERS or p == PACKER))
# Game and system data, which neither the repository nor the executable may hold. Two exceptions, each by its name and its content: NeoFree BIOS,
# our own MIT system ROM of the Neo Geo (retrorecomp/neogeo_neofree.py), and emibios, a free BIOS of the Game Boy Advance (LGPL,
# retrorecomp/gba_emibios.py), with its source. `free_bioses` names them.
GAME_DATA = (".sms", ".gg", ".gb", ".nes", ".fds", ".rom", ".bin", ".sfc", ".smc", ".gen", ".smd", ".neo", ".rrfb",
             ".rrstate", ".rrsave", ".manifest", ".patterns", "bios.zip")
# In the repository only: PyInstaller puts a base_library.zip of its own in the executable.
ARCHIVES = (".zip", ".7z", ".rar", ".iso", ".chd", ".cue", ".pbp", ".gbc", ".gba", ".pce", ".sgx", ".col", ".sg", ".32x", ".z64", ".n64", ".v64",
            ".adf", ".ipf", ".st", ".stx", ".msa", ".dsk", ".d64", ".g64", ".tap", ".tzx", ".sna", ".z80", ".lha",
            ".sp1", ".sfix", ".lo", ".img", ".dat", ".gz", ".tar", ".xz", ".cas", ".cdt", ".crt", ".cdi", ".gdi", ".mdf")
# The two archives of the repository besides NeoFree BIOS: the maintainer campaigns' source, whose content is checked below, and UPX's own
# source, by its SHA-256.
UPX_SOURCE = ("licenses/upx-5.3.1-src.tar.xz", "ece4a0cbbe9b6584de2e39d0d887b3ecdfd1648d5ad8e20266485a76de09c28a")
KNOWN_ARCHIVES = frozenset((*UNBUNDLED_FILES, UPX_SOURCE[0]))
# How an archive starts, whatever it is called: ZIP (also an empty one), 7z, RAR, gzip, XZ, bzip2, CHD.
ARCHIVE_STARTS = (b"PK\x03\x04", b"PK\x05\x06", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07", b"\x1f\x8b", b"\xfd7zXZ\0", b"BZh", b"MComprHD")


def free_bioses() -> dict:
    """{file: (its SHA-256, what it is)}: the free system ROMs the repository and the executable hold, and the source that goes with one."""
    from retrorecomp import gba_emibios, neogeo_neofree
    return {neogeo_neofree.ARCHIVE: (neogeo_neofree.ARCHIVE_SHA256, f'the accepted release {neogeo_neofree.VERSION} of NeoFree BIOS'),
            gba_emibios.ARCHIVE: (gba_emibios.SHA256, f'the accepted release {gba_emibios.VERSION} of emibios'),
            gba_emibios.SOURCE: (gba_emibios.SOURCE_SHA256, f'the source archive of emibios {gba_emibios.VERSION}')}


def game_extensions() -> tuple:
    """Every ending refused in the repository: those above and those of our own machines (a new machine's join by themselves). A Mega Drive
    `.md` is not: it is a document's too."""
    from retrorecomp.systems import ALL_PROFILES
    machines = {ending.lower() for profile in ALL_PROFILES for ending in profile.extensions} - {".md"}
    return tuple(sorted({*GAME_DATA, *ARCHIVES, *machines}))
TEXT_EXTENSIONS = {".py", ".md", ".c", ".cpp", ".h", ".inc", ".ps1", ".toml", ".yml", ".json", ".html", ".css"}
SENSITIVE = {
    "private drive path": re.compile(r"(?i)\b[A-Z]:[\\/](?:Users|Projects)[\\/]"),
    "private network path": re.compile(r"\\\\(?:\d{1,3}\.){3}\d{1,3}\\"),
    "GitHub credential": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    "GitHub fine-grained credential": re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    "API credential": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}"),
    "AWS credential": re.compile(r"\bAKIA[A-Z0-9]{16}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "literal password": re.compile(r"(?i)\b(?:password|api_key|access_token)\s*=\s*['\"][^'\"]{8,}['\"]"),
}


def check_public_file(name: str, data: bytes) -> None:
    """Fail with the rule name only, without printing sensitive contents."""
    if not is_public(name):
        raise ValueError(f"Not on the public allowlist: {name}")
    free = free_bioses()
    if name in free:
        if digest(data) != free[name][0]:
            raise ValueError(f'Not {free[name][1]}: {name}')
    elif name not in KNOWN_ARCHIVES and (name.lower().endswith(game_extensions()) or data.startswith(ARCHIVE_STARTS)):
        raise ValueError(f'Game or system data in the repository: {name}')
    if name == UPX_SOURCE[0] and digest(data) != UPX_SOURCE[1]:
        raise ValueError(f"Not UPX's source archive: {name}")
    if name == 'assets/cover-references.json':
        from retrorecomp.cover_references import MAX_BYTES, validate_payload
        if len(data) > MAX_BYTES:
            raise ValueError('Cover references exceed their size limit.')
        validate_payload(json.loads(data))
    if name == 'assets/neogeo-catalogue.json':
        from retrorecomp.neogeo_catalogue import SHA256
        if hashlib.sha256(data).hexdigest()!=SHA256:
            raise ValueError('Neo Geo catalogue failed its integrity check.')
    if name == 'assets/cps1-catalogue.json':
        from retrorecomp.cps1_catalogue import SHA256
        if hashlib.sha256(data).hexdigest()!=SHA256:
            raise ValueError('CPS-1 catalogue failed its integrity check.')
    if name == 'assets/compilation-knowledge.json.gz':
        import gzip, io
        from retrorecomp.knowledge import MAX_BYTES, validate_payload
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Compilation knowledge exceeds its size limit.')
        validate_payload(json.loads(raw))
    if Path(name).suffix.lower() in TEXT_EXTENSIONS or name == "LICENSE":
        content = data.decode("utf-8-sig")
        for label, pattern in SENSITIVE.items():
            if pattern.search(content):
                raise ValueError(f"{name}: {label}")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def audit_sources(root: Path) -> dict:
    entries = []
    for name in PUBLIC_FILES:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing or symbolic-link public file: {name}")
        data = path.read_bytes()
        check_public_file(name, data)
        entries.append({"path": name, "bytes": len(data), "sha256": digest(data)})
    return {"files": entries, "count": len(entries)}


def stage_sources(root: Path, target: Path) -> dict:
    if pending := upgrade_notes.fragments(root):
        raise ValueError(f"{len(pending)} change notes are not in docs/UPGRADES.md yet: run tools/upgrade_notes.py --write")
    report = audit_sources(root)
    if target == root or root.is_relative_to(target):
        raise ValueError("The public snapshot must be separate from the source root.")
    target.mkdir(parents=True, exist_ok=True)
    # Repeated preparation overwrites only approved files; never delete user data.
    for name in PUBLIC_FILES:
        dest = target / name
        if dest.is_symlink() or not dest.resolve().is_relative_to(target.resolve()):
            raise ValueError(f"Unsafe snapshot path: {name}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, dest)
    audit_sources(target)
    extras = [p.relative_to(target).as_posix() for p in target.rglob("*")
              if p.is_file() and p.relative_to(target).as_posix() not in PUBLIC_SET
              and not any(part in {".git", ".build", "Export", "__pycache__"}
                          for part in p.relative_to(target).parts)]
    if extras:
        raise ValueError(f"Unexpected snapshot files: {extras}")
    return report


def audit_staged(root: Path) -> dict:
    names = subprocess.check_output(["git", "diff", "--cached", "--name-only",
                                     "--diff-filter=ACMR", "-z"], cwd=root)
    paths = [p.decode("utf-8") for p in names.split(b"\0") if p]
    for name in paths:
        data = subprocess.check_output(["git", "show", f":{name}"], cwd=root)
        check_public_file(name, data)
    return {"staged_count": len(paths), "staged_files": paths}


def audit_tracked(root: Path) -> dict:
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    paths = [p.decode("utf-8") for p in names.split(b"\0") if p]
    if (root / PUBLIC_LIST).read_bytes().decode("utf-8") != public_list_text(root / PUBLIC_LIST):
        raise ValueError(f"{PUBLIC_LIST} is not sorted, or names a file twice: run tools/prepare_publication.py --sort")
    for name in paths:
        if not is_public(name):
            raise ValueError(f"Not on the public allowlist: {name}")
        check_public_file(name, (root / name).read_bytes())
    missing = sorted(PUBLIC_SET.difference(paths))
    if missing:         # on this disk perhaps, but a clone has not got it (a new file .gitignore hides)
        raise ValueError(f"On the public allowlist, not in git: {', '.join(missing)}")
    return {"tracked_count": len(paths), "tracked_files": paths}


class _FolderArchive:
    """A folder build's files (PyInstaller --onedir, `contents`: its _internal folder) read like a onefile archive's: its
    executable's own archive holds the Python modules, the folder the rest."""

    def __init__(self, archive, contents: Path):
        self.archive, self.contents = archive, contents
        self.toc = dict(archive.toc)
        for path in sorted(contents.rglob('*')):
            if path.is_file():
                self.toc.setdefault(path.relative_to(contents).as_posix(), None)

    def extract(self, name):
        if self.archive.toc.get(name) is not None:
            return self.archive.extract(name)
        return (self.contents / name).read_bytes()

    def open_embedded_archive(self, name):
        if name in self.archive.toc:
            return self.archive.open_embedded_archive(name)
        from PyInstaller.archive.readers import ZlibArchiveReader
        return ZlibArchiveReader(str(self.contents / name))


def audit_executable(executable: Path, source: Path, contents: Path | None = None) -> dict:
    """Inspect decompressed PyInstaller assets and our compiled Python modules. `contents`: the _internal folder of a
    folder build (tools/package_linux.py), whose files are beside the executable rather than inside it."""
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(executable))
    if contents is not None:
        archive = _FolderArchive(archive, contents)
    bundled = {}
    audio = []
    gamepads = []
    for original in archive.toc:
        name = original.replace("\\", "/")
        if excluded_payload(name):
            raise ValueError(f"The executable carries a file it leaves out (PACKAGING_EXCLUDED_PAYLOAD): {name}")
        if name.startswith('player-runtime/'):
            leaf = Path(name).name
            if leaf not in ('retro_gamepad.dll', 'libretro_gamepad.so'):
                raise ValueError('Unexpected controller library: ' + name)
            built = source / '.build/player-gamepad/runtime' / leaf
            if not built.is_file() or archive.extract(original) != built.read_bytes():
                raise ValueError('Controller library differs from native build: ' + name)
            gamepads.append(name)
        if name.startswith('credits-runtime/'):
            leaf = Path(name).name
            if leaf not in ('retro_credits.dll', 'libretro_credits.so'):
                raise ValueError('Unexpected credits audio library: ' + name)
            built = source / '.build/credits-audio/runtime' / leaf
            if not built.is_file() or archive.extract(original) != built.read_bytes():
                raise ValueError('Credits audio differs from the native build: ' + name)
            audio.append(name)
        if name.startswith(("native/", "assets/", "profiles/", "licenses/", "MEDIAS/trackers_chiploom/",
                            "tools/x68000_")) or name in {"LICENSE", "THIRD_PARTY_NOTICES.md"}:
            if name not in BUNDLED_FILES:
                raise ValueError(f"Unexpected executable payload: {name}")
            data = archive.extract(original)
            if data != (source / name).read_bytes():
                raise ValueError(f"Executable payload differs from public source: {name}")
            if name in free_bioses() or name == 'assets/cover-references.json':
                check_public_file(name, data)
            bundled[name] = digest(data)
        if name.lower().endswith(GAME_DATA) and name not in free_bioses():
            raise ValueError(f"Game data in executable: {name}")
    if set(bundled) != BUNDLED_FILES:
        raise ValueError("The executable is missing public resources.")
    if len(audio) != 1:
        raise ValueError('The executable needs exactly one native credits player.')
    if len(gamepads) != 1:
        raise ValueError('The executable needs exactly one controller bridge.')
    pyz = archive.open_embedded_archive("PYZ.pyz")
    for module in PACKAGING_EXCLUDED_MODULES:
        if module in pyz.toc:
            raise ValueError(f"The executable carries a module it leaves out (PACKAGING_EXCLUDED_MODULES): {module}")
    modules = []
    for module in PUBLIC_MODULES:
        name = module.replace(".", "/") + ("/__init__.py" if (source / module.replace(".", "/")).is_dir() else ".py")
        actual = pyz.extract(module)
        expected = compile((source / name).read_text(encoding="utf-8-sig"),
                           actual.co_filename, "exec", dont_inherit=True, optimize=0)
        if actual != expected:
            raise ValueError(f"Frozen Python differs from public source: {module}")
        modules.append(module)
    # The forms its stamps read (stamp label v4) are those of the public sources, for every public module.
    from retrorecomp.compilation_inputs import FORMS_RESOURCE, forms_table
    try:
        carried = json.loads(archive.extract(FORMS_RESOURCE))
    except Exception as error:
        raise ValueError(f"The executable lacks its module forms ({FORMS_RESOURCE}).") from error
    if carried != forms_table(source, PUBLIC_MODULES):
        raise ValueError(f"The executable's module forms ({FORMS_RESOURCE}) differ from the public sources.")
    for module in RUNTIME_MODULES:
        try:
            pyz.extract(module)
        except Exception as error:
            raise ValueError(f"The executable lacks a module its interface needs: {module}") from error
    entry = marshal.loads(archive.extract("RetroRecomp"))
    expected = compile((source / "RetroRecomp.py").read_text(encoding="utf-8-sig"),
                       entry.co_filename, "exec", dont_inherit=True, optimize=0)
    if entry != expected:
        raise ValueError("Frozen entrypoint differs from public source.")
    return {"archive_entries": len(archive.toc), "resources": bundled,
            "modules": modules, "sha256": digest(executable.read_bytes())}


CONVERTER_NAME = "Retro-Recomp.exe" if os.name == "nt" else "Retro-Recomp"


def make_one_file(window: Path, folder: Path, destination: Path, source: Path, *, icon: Path | None = None,
                  version_file: Path | None = None) -> dict:
    """The one file both packaging scripts publish: the window (build_window), with the converter's PyInstaller folder build
    (`folder`) appended (tools/runtime_payload.py; gui/src/runtime.rs unpacks it once). The folder is audited first. On
    Windows the window takes the converter's icon and version details, which Explorer shows for the file."""
    from tools import runtime_payload
    proof = audit_executable(folder / CONVERTER_NAME, source, folder / "_internal")
    head = destination.with_name(destination.name + ".window")
    shutil.copyfile(window, head)
    try:
        if os.name == "nt":
            from PyInstaller import config as pyinstaller_config
            from PyInstaller.utils.win32 import icon as icons, versioninfo
            # CopyIcons reads PyInstaller's work folder even for a plain .ico; outside a PyInstaller run nobody set it (KeyError).
            pyinstaller_config.CONF.setdefault("workpath", tempfile.gettempdir())
            if icon is not None:
                icons.CopyIcons(str(head), str(icon))
            if version_file is not None:
                versioninfo.write_version_info_to_executable(
                    str(head), versioninfo.load_version_info_from_text_file(str(version_file)))
        build = runtime_payload.write(head, folder, destination)
    finally:
        head.unlink(missing_ok=True)
    data = destination.read_bytes()
    records = runtime_payload.read(data)
    program = records.get(CONVERTER_NAME)
    if program is None or (os.name != "nt" and program[0] != runtime_payload.EXECUTABLE) or "_internal/" + PACKER not in records:
        raise ValueError("The appended converter lacks its program or its packer.")
    proof.update(build=build, sha256=digest(data), bytes=len(data))
    return proof


def audit_one_file(executable: Path, source: Path) -> dict:
    """audit_executable for a one file (make_one_file): its appended converter, unpacked to a scratch folder."""
    import tempfile
    from tools import runtime_payload
    data = executable.read_bytes()
    with tempfile.TemporaryDirectory(prefix="rr-one-file-") as scratch:
        folder = Path(scratch)
        for name, (kind, content) in runtime_payload.read(data).items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if kind == runtime_payload.LINK:
                continue        # a second name for a file the audit reads under its first
            path.write_bytes(content)
        proof = audit_executable(folder / CONVERTER_NAME, source, folder / "_internal")
    proof.update(build=runtime_payload.read_trailer(data)[2], sha256=digest(data))
    return proof


def make_standalone(source: Path, executable: Path, target: Path) -> dict:
    """Publish the converter as a single EXE with linked source and bundled notices."""
    from tools import runtime_payload
    with executable.open("rb") as file:
        file.seek(max(0, executable.stat().st_size - runtime_payload.TRAILER.size))
        one_file = file.read().endswith(runtime_payload.MAGIC)
    proof = audit_one_file(executable, source) if one_file else audit_executable(executable, source)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.exe.pending')
    shutil.copyfile(executable, temporary)
    temporary.replace(target)
    sha = digest(target.read_bytes())
    return {"exe": str(target), "sha256": sha, "bytes": target.stat().st_size,
            "executable": proof}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--stage", type=Path, help="Create an allowlisted public source snapshot.")
    parser.add_argument("--staged", action="store_true", help="Audit outgoing Git index files.")
    parser.add_argument("--tracked", action="store_true", help="Audit all tracked public files (CI).")
    parser.add_argument("--sort", action="store_true", help=f"Only put {PUBLIC_LIST} in order (sorted, none twice).")
    parser.add_argument("--exe", type=Path, help="Clean converter to inspect for --standalone.")
    parser.add_argument("--standalone", type=Path, help="Write a single-file converter.")
    parser.add_argument("--report", type=Path, help="Write a local JSON audit (never bundled).")
    args = parser.parse_args()
    root = args.source.resolve()
    if args.sort:
        (root / PUBLIC_LIST).write_bytes(public_list_text(root / PUBLIC_LIST).encode("utf-8"))
        return
    report = {"version": VERSION, "source": audit_sources(root)}
    if args.staged:
        report["git"] = audit_staged(root)
    if args.tracked:
        report["tracked"] = audit_tracked(root)
    if args.stage:
        report["snapshot"] = stage_sources(root, args.stage.resolve())
    if args.standalone:
        if not args.exe:
            parser.error("--standalone requires --exe")
        report["standalone"] = make_standalone(root, args.exe.resolve(), args.standalone.resolve())
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"public_files": report["source"]["count"],
                      "snapshot": str(args.stage) if args.stage else None,
                      "staged_files": report.get("git", {}).get("staged_count"),
                      "standalone": report.get("standalone", {}).get("exe"),
                      "sha256": report.get("standalone", {}).get("sha256")}, indent=2))


if __name__ == "__main__":
    main()
