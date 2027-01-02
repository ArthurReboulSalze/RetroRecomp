## Compiled Games: scan one machine, and see what the scan does (1.21)

- **One machine only.** With a machine picked beside the list, the scan button says « Scan PlayStation » and looks at that machine's folders alone. « All », beside it, scans
  everything in one press. In « Modern », a right click on a machine in the side bar offers its scan too. The front-end's button names the machine it scans.
- **A games folder you add** is looked at alone, with every machine in it. Before, adding one scanned the whole library again.
- **While it runs**, a panel under the list says the file being read, the folders done of how many, the games found and the new ones, with a real bar and **Stop**. The folders are
  counted first: no total is shown before it is known. The front-end says the same on its bottom line. Stop keeps what was found and removes nothing.
- **At the end, a sentence stays**: « PlayStation: 1 game added, 19 unchanged, 0 removed », with the files not recognised and why (not made by Retro-Recomp, no game identity
  inside, made by a later version…). The log has it too, in English.
- **Fast again.** Since bundles came, a scan opened every executable of a folder it read again, to see that it was no bundle: about a second each at its first opening on a hard
  disk. None is opened now when the list, its report or the folder's index already names it with the same size and date. On a library of 2,091 games on such a disk, a folder of 33 games
  went from 60 seconds to 1.5. A game copied back without its report was read whole two or three times; now once. A conversion no longer reads other games' executables whole
  when their reports are missing.
- **The log speaks**: what is scanned, each folder with its games, its time and why it is read again, every new, moved, replaced, removed or unrecognised file, the total, and the file
  it is at when a step is long. Past 50 files of a kind in one folder, it says how many more. The conversion list says how many files it looked at and how many games it added, at the
  start too. Convert, Reconvert, a rescan, a deletion, box art and the other long jobs say so in the log as soon as they are pressed.
- **A grey button says why**, in its tooltip. While a scan runs, its button shows how far it is and Stop stands beside it.
- **A folder out of reach is said**: a drive unplugged or a share asleep gives « Cannot be read: K:\Games. Is its drive connected? », its games are counted « out of reach » and none
  leaves the list, also when the drive goes in the middle of a scan. A folder just added that is not there is not kept.
- **A game copied in while a scan runs** is found by it or by the next one.
- **Fixed:** an executable whose reading failed half-way was remembered as « no game inside » and never looked at again; such an answer kept by an earlier version is checked once
  more. An error while the list was being made left the scan buttons grey until the next start.
- **Fixed:** a game without its report, found while a conversion ran, never got one afterwards. The next scan, or the next quiet refresh of its machine, now writes it.

**What moves:** nothing: the window and its list only.
