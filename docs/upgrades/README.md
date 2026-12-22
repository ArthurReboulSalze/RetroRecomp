# Change notes of the release being prepared

One file per change, so that two branches never write in the same place. At release,
`python -B tools/upgrade_notes.py --write` joins them into [UPGRADES.md](../UPGRADES.md) and removes them.

- Start one with `python -B tools/upgrade_notes.py --new "Mega Drive: what changed (1.15.7)"`: it is named after the day and
  the title.
- That name alone makes it public, without a line in `tools/public-files.txt`; any other file of this folder is ignored by git.
- It is one section of UPGRADES.md: a `## ` title that ends with the version, what a player sees, then **What moves** (the stamps
  of which machines, or none).
- Its links are written as on UPGRADES.md, from `docs/`; `python -B tools/check_doc_links.py` reads the joined page, and a link to
  the note from another page is `UPGRADES.md#its-title`, as it will be once joined.
- They are joined at the marker line of UPGRADES.md, after its rules and above the sections of the last release, the newest first
  (the highest file name).
- A correction of a section already on UPGRADES.md is made there; a new section of the coming release never is
  (`tests/test_upgrade_notes.py`).
