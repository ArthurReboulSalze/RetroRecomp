# Change notes of the release being prepared

One file per change, so that two branches never write in the same place. At release,
`python -B tools/upgrade_notes.py --write` joins them into [UPGRADES.md](../UPGRADES.md) and removes them.

- Start one with `python -B tools/upgrade_notes.py --new "Mega Drive: what changed (1.15.7)"`: it is named after the day and
  the title.
- It is one section of UPGRADES.md: a `## ` title that ends with the version, what a player sees, then **What moves** (the stamps
  of which machines, or none).
- Its links are written as on UPGRADES.md, from `docs/`; `python -B tools/check_doc_links.py` reads the joined page, and a link to
  the note from another page is `UPGRADES.md#its-title`, as it will be once joined.
- On the joined page the newest note comes first (the highest file name).
- A change to a section already on UPGRADES.md is made there.
