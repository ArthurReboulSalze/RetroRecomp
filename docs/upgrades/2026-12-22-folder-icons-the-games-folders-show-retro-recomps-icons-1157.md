## Folder icons: the games folders show Retro-Recomp's icons (1.15.7)

In your file manager, the games folder shows Retro-Recomp's icon and each machine's folder under it shows that machine's cartridge (the
set of [the machine's icon](BOXART.md#the-machines-icon-when-there-is-no-cover)). The layout does not change: the same folders, nothing
moved. Options, « Folder icons » (on by default): switched on, the folders that already exist are marked at once, and at each start; each
conversion marks the folder it made. `retro-recomp folder-icons [on|off]` does the same from a terminal (`--no-folder-icons` on `convert`
and `batch` skips it once). Details, and what was run and what was only read: [Folder icons](BOXART.md#folder-icons).

- **Windows:** a `desktop.ini` and a picture in the machine folder's own `datas`, the folder marked as a system folder. The icon follows a
  folder you move or copy. Explorer may need F5 on a window already open, and may show the plain icon on a network share.
- **Linux, best effort:** KDE's `.directory` and, where `gio` answers, GNOME's `metadata::custom-icon`. Never a failure.
- A folder that already has its own `desktop.ini` or `.directory` is left exactly as it is. Switched off, only ours is removed.
- Drawn from the machine's PNG the converter already fetches and checks: no new download, no new pin.
- **What moves:** no stamp, no game converted again. `retrorecomp/folder_icons.py` is an interface module that no host, build or game
  module imports; the three cover modules and the Options page are unchanged in what they do for a game.
