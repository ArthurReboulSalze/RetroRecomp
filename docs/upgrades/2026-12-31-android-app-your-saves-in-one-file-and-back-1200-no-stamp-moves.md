## Android app: your saves in one file, and back (1.20.0, no stamp moves)

Until now, removing the app or changing phones could lose every save. In the menu of the app (code 38 and later):

- **« Save a copy of my saves »** writes one file where the player chooses, through Android's own window: Downloads, a USB stick, a cloud. No new permission. It is made and checked on the phone first, then read back from where it was put before the app says that it is written.
- **« Bring my saves back »** reads such a file, on the same phone, on another one, or in an app that was removed and installed again, signed with another key included.
- **What is in it:** the saves, the quick states, « Resume last session », the settings, the favourites and the names given to games, for every game, a deleted one included.
  No game, no BIOS, no picture, nothing of a computer. One exception: an Amstrad CPC game saves on its own disk, so the disks that were written are in it, marked as such, and the app says to keep the file for oneself.
- **A save goes to its game** by the machine and the dump, whatever the title; it waits for a game that is not on the phone yet.
- **Nothing is replaced without a tick.** A save the phone has already is listed with both dates. A file that is damaged, cut short or of something else is refused whole; an app closed in the middle puts back what was there at its next start.
- **A game that comes back under another title** now keeps its own settings and « Resume last session » too, not its saves alone.
  On the PC Engine and the MSX its saves were given the wrong name when the old title was a single word, and the game started without them: corrected. A transfer stopped at the last moment, or an app closed
  then, no longer leaves the saves under the new title and the game under the old one.
- **What moves:** no stamp, neither the requests between the computer and the phone, nor what a game asks of the app.
- **Checked on a computer:** `arm64/android/app/check_saves.py` (there and back, a file that lies, a full phone, the app killed at each step) and `check_screens.py` on Android 10 and 15; and with the small Linux games of ten machines, whose last
  session was taken up again in another folder. **Not seen yet:** a real phone, a USB stick, a cloud.
