"""Check that relative links in the documentation point at existing files.

    python tools/check_doc_links.py            # every Markdown file of the checkout
    python tools/check_doc_links.py --public   # Git-tracked files only

Inline Markdown links, image links and HTML ``href`` attributes are checked.
The anchor of a link to a Markdown page must be a heading of that page (as GitHub
names it) or an ``id`` written in it. Upstream licence texts under ``licenses/`` are
skipped: their links refer to files of the original projects.
docs/UPGRADES.md is read as the release will have it, with the change notes that
wait in docs/upgrades/ (tools/upgrade_notes.py); the notes are not read apart. The
links of the pages that are dead until that join are counted, not refused.

In ``--public`` mode a link from a public file to a file outside the public
allowlist is an error too: such a link is broken for readers of the public
repository. Name a local document as plain text instead.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import upgrade_notes  # noqa: E402
INLINE = re.compile(r"\]\(<?([^)<>\s]+?)>?(?:\s+\"[^\"]*\")?\)")
HREF = re.compile(r"""href=["']([^"'?]+)""")
HEADING = re.compile(r" {0,3}#{1,6}\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"\s*(```|~~~)")
ID = re.compile(r"""<[^>]*\b(?:id|name)=["']([^"']+)["']""")
SKIP_PARTS = {".build", ".deps", "Export", "licenses", "__pycache__", ".git", "site"}
LOCAL_ROOTS = ("README.md", "AGENTS.md", "CONTRIBUTING.md", "THIRD_PARTY_NOTICES.md", "docs", "native")


@dataclass
class Report:
    files: int = 0
    links: int = 0
    broken: list[tuple[str, str]] = field(default_factory=list)
    private: list[tuple[str, str]] = field(default_factory=list)
    waiting: list[tuple[str, str]] = field(default_factory=list)       # to a section that is still a change note


def _skipped(path: Path, root: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.relative_to(root).parts)


def markdown_files(root: Path, public: bool) -> list[Path]:
    if public:
        try:
            raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
            names = [name.decode("utf-8") for name in raw.split(b"\0") if name]
        except (OSError, subprocess.CalledProcessError):
            sys.path.insert(0, str(root))
            from tools.prepare_publication import PUBLIC_FILES
            names = list(PUBLIC_FILES)
        paths = [root / name for name in names if name.endswith(".md")]
    else:
        paths = []
        for name in LOCAL_ROOTS:
            start = root / name
            if start.is_file():
                paths.append(start)
            elif start.is_dir():
                paths.extend(sorted(start.rglob("*.md")))
    return [path for path in paths if path.is_file() and not _skipped(path, root)
            and not upgrade_notes.is_fragment(path.relative_to(root).as_posix())]


def page_text(path: Path, root: Path) -> str:
    """A page's text; docs/UPGRADES.md with the change notes that wait."""
    if path == root / upgrade_notes.PAGE:
        return upgrade_notes.joined(root)
    return path.read_text(encoding="utf-8")


def anchors(text: str) -> set[str]:
    """The anchors of a Markdown page: GitHub's name of each heading (a repeated one gets -1, -2...) and the ids written by hand."""
    found, seen, fenced = set(ID.findall(text)), {}, False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        heading = None if fenced else HEADING.match(line)
        if heading is None:
            continue
        title = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading[1])
        title = re.sub(r"<[^>]+>|[`*]", "", title)
        name = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        count = seen.get(name, 0)
        seen[name] = count + 1
        found.add(f"{name}-{count}" if count else name)
    return found


def check_links(root: Path = ROOT, public: bool = False) -> Report:
    public_set = None
    if public:
        sys.path.insert(0, str(root))
        from tools.prepare_publication import PUBLIC_SET as public_set
    report = Report()
    pages: dict[Path, set[str]] = {}
    upgrades = root / upgrade_notes.PAGE
    written = upgrades.read_text(encoding="utf-8") if upgrades.is_file() else ""       # the page as it is today, without the notes
    today = anchors(written)

    def note_only(path: Path, target: str, anchor: str) -> bool:
        return anchor not in today and (path != upgrades or target in written)

    for path in markdown_files(root, public):
        report.files += 1
        text = page_text(path, root)
        for target in INLINE.findall(text) + HREF.findall(text):
            if "://" in target or target.startswith("mailto:"):
                continue
            clean, _, anchor = target.partition("#")
            clean = clean.split("?", 1)[0]
            if not clean:
                if anchor and anchor not in pages.setdefault(path, anchors(text)):
                    report.broken.append((path.relative_to(root).as_posix(), target))
                elif anchor and path == upgrades and note_only(path, target, anchor):
                    report.waiting.append((upgrade_notes.PAGE, target))
                continue
            report.links += 1
            resolved = path.parent / clean
            relative = Path(os.path.relpath(resolved.resolve(), root)).as_posix()
            source = path.relative_to(root).as_posix()
            if public_set is not None and relative not in public_set:
                report.private.append((source, target))
                continue
            if not resolved.exists():
                report.broken.append((source, target))
            elif anchor and resolved.suffix == ".md":
                page = resolved.resolve()
                if page not in pages:
                    pages[page] = anchors(page_text(page, root.resolve()))
                if anchor not in pages[page]:
                    report.broken.append((source, target))
                elif page == upgrades.resolve() and note_only(path, target, anchor):
                    report.waiting.append((source, target))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--public", action="store_true", help="check Git-tracked files only")
    args = parser.parse_args()
    report = check_links(args.root.resolve(), args.public)
    print(f"{report.files} files, {report.links} relative links, {len(report.broken)} broken")
    if report.waiting:
        print(f"{len(report.waiting)} links wait for the join (tools/upgrade_notes.py --write)")
    for source, target in report.broken:
        print(f"  broken: {source}: {target}")
    if report.private:
        print(f"{len(report.private)} links from public files to files that are not public (name them as plain text):")
        for source, target in report.private:
            print(f"  not public: {source}: {target}")
    return 1 if report.broken or report.private else 0


if __name__ == "__main__":
    raise SystemExit(main())
