## Linux: the folder buttons always open something (1.15.7)

On Linux, a « Choose… » button asks the desktop's own dialog, `zenity` or `kdialog`. When that program failed to open, Retro-Recomp
took it for a player who had cancelled: the button did nothing, each time. A player reported it on CachyOS.

- **What changes:** when one program fails, the other is tried; when none opens, Retro-Recomp's own list of folders opens instead.
- **A dialog out of sight:** if it opens behind the window or never comes, click the button again: it is closed and our own list opens.
- **Where:** every button that chooses a folder or files: ROM folders, « Find BIOS… », the paths of the Options, « Add ROMs… ».
- **Not claimed:** why the dialog failed on that player's PC is not known yet.

No stamp moves, and nothing changes on Windows.
