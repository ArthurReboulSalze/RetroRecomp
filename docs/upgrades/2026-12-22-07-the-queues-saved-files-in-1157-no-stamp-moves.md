## The queue's saved files in 1.15.7 (no stamp moves)

What 1.15.6 left is read as it is; nothing is asked of the player.

- `datas/settings/queue.json` stays at schema 2, written compact (a full set of 30,000 games comes back: past 16 MB it was saved, then refused at the next
  start). It also keeps why a file is no game, so that it is not read again at each start. An error whose reason may lie outside the file (a drive,
  a missing tool, a set beside it) is read again. Its `reading` number says which recognition code made the readings
  (`queue_state.READING_REVISION`): they now survive an update. The number is raised when recognising the same file can give
  another answer; `tests/test_reading_revision.py` fails when that code changes, until the number or its pins (`tests/reading_pins.json`) say that the
  change was looked at. The readings of 1.15.6 are those of revision 1. 1.15.7 is revision 2
  (a ColecoVision cartridge dumped as `.bin` or `.rom` is recognised in any folder): of a 1.15.6 queue, only the `.bin` and `.rom` files are
  read again, once (`READ_AGAIN_SINCE`). Revision 3 reads a playlist of PlayStation discs whole (each disc checked, a disc in its own ZIP read): of a
  1.15.6 queue, the `.bin`, `.rom` and `.m3u` files are read again; of a revision 2 queue, the `.m3u` files. A queue that kept the discs of one
  PlayStation game as separate rows brings them back as one row, with the first disc's video timing and box art.
- The queue is written about a second after it changes, off the requests, and always when the window closes: a kill loses that second.
- A row is not lost in silence: files out of reach keep their rows in `queue.json` and one log line counts them; a file that cannot be read at
  all is kept beside it as `queue-<date>.unread`, and named in the log.
- `datas/pending-batches` holds unfinished runs only. A run that ended or was cleared deletes its files, and the first start deletes those earlier versions
  left. Several unfinished runs come back together; a row that a newer run converted does not come back from an older one. A run stopped, then converted or
  cleared in the same window, does not come back either. The games folder stays the one of Options after a restored run.
- In the settings, `bios_free` counts only for a field a free replacement runs without; the others are filled from the BIOS folder when empty.
