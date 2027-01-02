# Compiled games

Since 1.1.8, a controller can browse the visible game list with the D-pad or
left stick. **A** launches the selected game, **L2** and **R2** move a page; the
**Play** button, Enter and double-click remain available. Holding a direction
repeats after a short delay.

Outside the front-end, the controller also moves through the whole window
(1.15.2). Each tile's hint shows its button, and Help (**?** in the toolbar)
has the same table:

| Controller | What it does |
|---|---|
| **LB** / **RB** | The part before or after: Recompile, Play, Multiplayer (from Options: LB Recompile, RB Play) |
| **Start** | Open the front-end (**B** in the front-end comes back) |
| **Y** | Visible on the network, on or off |
| D-pad, left stick, **L2** / **R2** | Move in the list of games or in the conversion queue, a page with L2/R2 |
| **A** | Play the selected game (Play) |
| **L3+R3** held half a second | « Quit Retro-Recomp? », the card of the window's close button: with nothing running Yes or No (No chosen), with a conversion running stop it now or let the games in hand end (waiting chosen), with an update running Yes or No. The D-pad moves, **A** answers, **B** cancels. Always L3+R3 here: the games let you change their Quit combination in F2, the window does not. The front-end shows the same card |

The front-end keeps its own buttons, shown at the bottom of its screen and in
the [table below](#front-end-180). The controller answers the question shown (a question that opens waits until
the controller is at rest, so a press already under way never answers it), and
waits whenever a game is running, a panel is open,
you type in a field (the search, a chat, Options), or the converter loses
focus; release held buttons before resuming. A controller plugged in or
reconnected (Bluetooth) is read at once, in the window as in the front-end.
It uses the same small SDL2 controller bridge on Windows and Linux. This
requires no additional Python package or controller remapping in the
converter.

The collection is restored from `datas/settings/compiled-games.json` beside Retro-Recomp.
It keeps export paths, exact machine/cartridge identities, source paths and
favorites. No executable or ROM scan is needed at startup. An explicit scan
updates the collection and removes entries whose files are confirmed missing.
Unavailable drives or unreadable folders stay listed so an offline library is
not lost. Cancelled or incomplete scans do not prune entries. Click the star, sort its
column or enable Favorites only. Favorites survive rescans and regeneration.

The inventory remembers the converter's base folder. Moving the app together
with `Games` and `datas` rebases its own game/report paths and scan folders;
external libraries and ROM folders keep their own locations; the rebased
inventory is saved once, in a background task, when Compiled Games opens. No scan
of game contents is required on reopening. An inventory that records no base
(written by a release before 1.6.0) is read as it is: its paths are not guessed
and no copy of it is made (backward compatibility is owed to the previous release
only, [UPGRADES.md](UPGRADES.md#the-rule-the-previous-release-only)).
Two existing exports in separate folders remain separate collection entries.

## Names in the list (1.15.2)

**Rename…** (the right-click menu of a game, here and in the front-end) gives a game the name the list shows: in the list,
the card, the front-end and the search (which still finds the game's own title). **Original name** takes it back. The name is
kept on this PC in `datas/settings/game-names.json`, by machine and dump identity, never by path, so a Windows and a Linux export of one
dump share it. When two games of the library show the same title, the list adds what their arcade catalogue tells apart: the
players count, then the set's region or version, as MAME's Turtles in Time in « (2P) » and « (4P) »; a given name replaces
the title and the difference follows it, unless the name already holds it. A damaged `game-names.json` is kept aside as
`game-names.json.bad` (then `.bad2`…) at the next rename, never written over. Both are presentation only (`retrorecomp/game_names.py`): no export, report, request or stamp changes, no game is converted
again, and box-art searches keep the real title.

## Front-end (1.8.0)

The **Front-end** tile, in the band at the top of the window, shows the same compiled games as a wall of box art, one machine at a time, each
game's name under its cover, made to be used from the sofa with a gamepad (keyboard and mouse work too):

| Gamepad | Keyboard | What it does |
| --- | --- | --- |
| LB / RB | Shift+Tab / Tab, or Ctrl+Left / Ctrl+Right | Previous / next machine (the current one stays in the middle of the top strip) |
| D-pad, stick | Arrows, Page Up / Down, Home / End | Move in the wall |
| A | Enter | Play the game |
| Y (when let go) | Space or the Menu key | Actions: play or host the game, multiplayer, sort, favourite, open the folder, reconvert, choose, search or remove the box art, delete the game |
| X (when let go) | F11 | Full screen / window (the button at the right of the strip does the same) |
| X and Y together | A right click on any machine of the strip | The list of machines: A goes to the chosen one, B or X + Y again closes it. Neither X nor Y acts alone that time (Arthur, 6 December 2026) |
| R2 / L2 | − / + (or Ctrl + wheel) | Fewer / more covers per row (4 to 12, kept per machine) |
| B | Esc or Backspace | Back; leaving the front-end asks first |
| Back (View) | Ctrl+F or F3 | Search a title, from any shelf; on the magnifier of the strip, A or Enter |
| | A letter | The next game whose title starts with it |
| | Ctrl+A | Every game of the shelf, for an action on all of them |
| Start | Shift+F10 | Actions, as Y |
| L3 + R3 held half a second | | « Quit Retro-Recomp? », the window's own card, as in the games: No is chosen, A quits, B cancels (Arthur, 16 December 2026) |

The strip at the top holds a magnifier (the search), your favourites, **All machines**, **Shoot** (the games played with a light gun, when you have any), then each
machine. The front-end opens on your favourites the first time, then where you left it. The strip is its first
line, in the window as in full screen, and the gold cross at its left closes it.

The star shows your favourites and the magnifier searches a title, over every machine; an on-screen keyboard lets you type with
the gamepad. Passing over the strip's magnifier opens nothing: a click on it, A or Enter does. The box closes once the search is done or on
a click elsewhere, and what was found stays on the magnifier with the words typed; up, from the first row, goes back to the magnifier. A game whose box art is not saved yet shows its machine's icon; **Find missing covers** (Actions menu) fetches
covers for the front-end only (the games and their icons do not change). **Remove the box art** puts the machine's icon in its place, on the
game's file too, and no search brings the old image back by itself ([BOXART.md](BOXART.md#removing-a-cover)). **Delete game…** asks first, names
the game and says what goes: its executable and its report, to the Recycle Bin where there is one; the saves and the ROM stay. (In Compiled Games, the same choice of
the right-click menu can take the saves too, when you tick it.) **Options › General** can start Retro-Recomp straight in
the front-end, and then in full screen (the second box is available once the first is ticked). Nothing is converted again: the
front-end is another view of this list. Beside Favorites, **Other** holds any program of your own ([FRONT_END_OTHER.md](FRONT_END_OTHER.md)).

## What the status says

Each game shows how much of it ran on the interpreter during the conversion's checks: « No saved fallback », « Fallback during conversion checks », or « Native · cartridge chip interpreted »
when only its cartridge's own chip is (CX4, Super FX, SA-1: interpreted by design, and counted). « Report missing » means that the executable was copied without its
`datas/reports` folder. None of them says that a game is complete.

## The cover and the multiplayer pane

The selected game's cover and card stand at the right of the list. The gold handle between them makes them narrower; pushed to the window's edge, it
hides the cover, and the small arrow left at the edge brings it back. While the multiplayer pane is open in a small window, the cover gives it room, then
takes its width again. The **Multiplayer** tile opens a pane under the list, with
a gold handle of its own ([MULTIPLAYER.md](MULTIPLAYER.md#hosting-and-joining)): folded, the handle stays under the list, and a press opens the pane again. The window remembers both sizes, and whether each pane is open.

## Keeping the list current

Each row remembers the sizes and dates of the files it shows: the game, its
report and its gameplay hints. When a game launched with **Play** closes, its
row is read again at once, so discoveries saved on exit appear without a
scan. When the collection is shown or the window regains focus, only rows
whose files changed are read again (about 0.2 s for 1,068 unchanged games).

**Scan** looks in the folders themselves, for executables added, moved or deleted outside Retro-Recomp:

- **With a machine picked** beside the list, the button says « Scan PlayStation » and looks at that machine's folders alone. « All », beside it, scans every
  machine; with « All systems » picked, **Scan games** does. In « Modern », a right click on a machine offers its scan too. The front-end's button scans the machine shown.
- **A games folder just added** is looked at alone, every machine in it. It joins the folders the next scans look at.
- **While it runs**, a panel under the list (the bottom line in the front-end) says which file it reads, how many folders are done of how many, the games found and
  the new ones. The folders are counted first, so the bar is a real share. **Stop** keeps what was found and removes nothing.
- **At the end** it says what changed: « PlayStation: 1 game added, 19 unchanged, 0 removed », and the files it did not recognise, with why. The sentence stays
  until its × or the next scan; in the front-end, also until another machine is shown.
- **The log says everything**, in English: what is scanned, each folder with its games and its time, and why it is read again, each new, moved, replaced, removed or unrecognised
  file, and the total. A step longer than two seconds says which file it is at, and its size.
- **The button shows how far it is** and Stop stands beside it. A grey button says why in its tooltip, here and in the conversion queue.

A folder that did not change is not read again. In one that did, no executable is opened that the list, a report or the folder's
index already names with the same size and date: on a hard disk the first opening of each costs about a second. One that comes without its report is read whole, once.

**New paths (N)**, one toolbar picture shared by both views (a red dot on it while some games have new paths, the
count in its hover hint), opens the list of the games whose play found new paths since their last conversion, all
ticked: **Reconvert** reconverts only the ticked ones, upgrading them without rediscovery when nothing else
changed, and **Cancel** does nothing. Games whose ROM cannot be found are left for later. Closing
Retro-Recomp no longer asks about them (1.12.1 showed a card): they stay in this list. **Sync with the shared
base**, in the Knowledge menu, sends the new discoveries once
signed in. With *Send my new discoveries after batches* (Options ›
Retro-Recomp account), they also leave in the background after each batch
and after each reconversion from the collection; see
[the shared base](COMPILATION_LIBRARY.md) for what is fetched before a batch.

## Toolbar

The band at the top holds four tiles, each a picture without words that leads to its page: the conversion queue, Compiled Games,
the front-end and Multiplayer. On the right, beside the player's name, the radio sign has the ON / OFF switch of Multiplayer's **Visible**. A gold bar under a tile says
which page is shown; it slides to the next one when the page changes.
Multiplayer opens beside Compiled Games: while its pane is open, three short strokes stand under its tile. The hover hint names a tile:
**Recompile**, **Play**, **Front-end**, **Multiplayer**. Tab goes over them and Enter presses the one lit. Under the pointer
or with Tab, a tile's picture plays once and the tile takes the theme's gold, its picture in negative. The portrait's animation and the name's style move while the pointer is over them. A click on the Retro-Recomp lettering goes home: Recompile, every list at its top, Options on its General part, the log, the cover's pane and the multiplayer pane back at their usual place (a pane in use stays open, and nothing typed is lost); open Options are saved first. A narrow window shortens the account's lines first, then drops the motto.

The toolbar under it has two groups of pictures. A picture's hover hint names it first.

- **At the left, the buttons of the visible view.** In the conversion queue: Add ROMs, Add games ROM folder and Clear list. In
  Compiled Games: Play game, Scan games (« All » beside it while a machine is picked), Add games exe folder, and Stop while a line runs. **Open folder** and **New paths (N)** come next in both.
- **At the right:** Discord, **Knowledge** (a click shows four choices: sync with the shared base, import shared discoveries, export yours, Game memory), Options,
  updates, Help, the credits and **Report a problem**.

In the conversion queue, a narrow panel stands at the left of the list: Convert all and Convert, with **Pause**, Stop and Retry beside them. Under them
come two lists: **Machine: auto** (or the machine you choose) and **Screen: auto**, the selected game's video
timing (Auto / PAL / NTSC); the small « i » beside each explains it. Then a small spinning circle and
« 3 running · 7/11 », which count the conversions, and the window's one information text. At the foot of the panel stand a tip (picked at random at each start; the small arrow
shows the next) and the language, which is in Options › General too.

While a line runs, **Convert all** and **Retry** add only the games it does not hold yet, and Compiled Games can be scanned. Changing the
video timing of a converted game puts it back to waiting, so that the next conversion applies it.

In the conversion queue, a gold handle between the list and the log moves the split, and the window remembers it. Dragged to the bottom edge, it hides the log; dragged up again or pressed, the
log comes back, at the height it had. The log's text is selected with the mouse (Shift extends the selection) and copied with Ctrl+C; a right click offers both.

**Pause** suspends every process the running conversions started (builds,
validations, packing, helpers; they keep their memory and go on at once with **Resume**, the same button), and nothing new starts
meanwhile. The indicator says « Pausing… » until every process of the conversions is suspended, then « Paused » (a conversion
inside its own code generation goes on until its next step, which then waits). A game that fails after a pause is converted again
once, unchanged, before anything else is tried. Adding games, applying a cover or building the ScummVM pack from Options is never
paused nor stopped (the pack may wait while a paused conversion prepares the shared tools it needs too). The time paused
counts in no step's time limit and in no conversion timing, however long the pause (a report says `paused_seconds`). Only the
conversions' processes are touched, never your games or other programs. Stop and closing the window ask as usual, and stop
before they resume. If the converter is killed while paused, the frozen processes are ended with it (those conversions are
lost, nothing was published); on Linux, a kill of the converter's whole process group can leave them stopped until the session
ends. The cover that goes into an exe is chosen from the right-click menu
of a row. While games are being reconverted, the last two converter lines appear
quietly under the list, above the same small spinning circle. The middle of the window's last line counts the ROMs of the queue, or the
games the list shows.

When the ROMs you add (files, a folder or a mixed drop) include games that
already have an export in the output folder, the queue asks once whether to
keep them for a reconversion. **No** leaves them out and keeps only the games
not compiled yet, so a mixed folder needs no sorting by hand; the log says how
many were left out.

Under the cover, the game card shows a few small lines of text without a
frame or scrollbar. The mouse wheel scrolls them. Left untouched, they scroll
on their own and then return to the top.

## Another core for one game

On a machine that can be converted with several cores, the right click of one game has **Reconvert with …**, one row for each other core this
installation offers that can make it (an Amiga 500 install that needs a Kickstart has none for RR-Chips). A card first says what stays: only what is
true of these two cores (`machine_cores.change_words`). The game then keeps that core as long as Options say « Automatic »; a core named there for the whole
machine takes it back at the next conversion. When the game's original cannot be read as the menu opens (a drive that sleeps), the row is there and the
reconversion checks again: a core that cannot make the game leaves it as it is and says so.

**One game, one version** (1.21). When you name a core, here, in Options or with `--core`, the new game replaces the version made with the former core
(`retrorecomp/one_version.py`). When it is not certain that a file is that version, both stay and the log says why.

- The new game keeps that version's file name, the one you gave it included, and its custom settings, favourite, cover and saves.
- **The newest save goes on.** Saves are looked at when the core or the title of a game changed since its last conversion, with the game closed. On the
  PlayStation, where each core has its own memory card, and where saves are named after the title (Master System, Game Gear, PlayStation, CD32, CDTV), the newest
  one that is whole and not empty is copied where the new game looks for it. The one that was there gets a dated name beside it
  (`….2027-01-02_15-30-00.old`): none is deleted. If nothing says which is the newest (the same date, or a date to come), the game keeps the save under its name.
  One that cannot be read at that moment is looked at again at the next conversion. The log names both saves.
- The games of one Amiga archive share one folder of saves: it is only added to, never replaced.
- On the Master System and the Game Gear, a « last session » older than the save that goes on is set aside at the next start, so that it cannot bring the
  older save back.
- Copies of the same original made with the former core are removed without a question, renamed or not. Copies made with the same core are still asked about.
- An Amiga game made from another archive of the same install counts as the same game. Its saves are then copied; its quick states, its last session and its
  play record (F12) belong to the former file and stay behind. Copies of that former game under other names stay too, and so does one whose report is
  missing. Two archives of one game converted together are never made at the same time: the second finds the first and is left out. Added to a
  running line one after the other, both can be made.
- Nothing is removed before the new game is in place and the saves are copied. A conversion that fails, is stopped or is refused leaves the former version as it
  was. If something stops the work halfway (a power cut, a full disk), the next conversion of that game ends it; until then the former version may be
  beside, as « Game (replaced) ».
- A version that is running stays, and the log says so: convert the game again once it is closed.
- The same file converted again in another video standard is one game: the new version replaces the former, and the log says so.
- Two files that differ by more than the core stay two games, even with the same bytes: `Game NTSC.lha` beside `Game.lha`, or an install in a CD32
  folder. So does a file that holds another game, or does not prove which one it holds.
- **PlayStation, Amiga CD32 and CDTV:** an exe of these machines does not say its core; only its conversion report does. A game whose report names it is
  replaced like any other. A renamed game or a pasted copy that no report names stays.
- **Amiga 1200:** the exe does not say its pads either. A renamed game whose report is missing stays, unless its slave names the CD32 pad.
- Removed exes go to the Recycle Bin or the trash where their drive has one. A copy in another folder is not looked for, and a bundle keeps the games it holds.

« Automatic » changes nothing: a game already made keeps its core, and its copies stay.

## Finding a source again

Options includes a ROM folder for each machine, on both Windows and Linux.
Reconvert tries remembered paths, other known copies and then that folder and
its subfolders. ZIPs use the same machine reader as conversion; names only order
the search. The exact normalized cartridge identity must match. Neo Geo sets
are revalidated with their parent-set context. The search runs in a worker and
does not write beside ROMs. `datas/settings/rom-index.json` caches unchanged candidates;
conversion independently checks the selected source before using it.

When no source is found, Reconvert takes the original back from the converted game itself, on nearly every machine
([the list](UPGRADES.md#reconvert-or-update-a-game-without-its-original)).

When Reconvert still finds no source for some games, it no longer asks for each
ROM file in turn. It asks once per machine for the **folder** that holds that
machine's ROMs, then searches it (subfolders and ZIPs included, up to twelve
levels) for every missing ROM of that machine in the selection at once, by the
same exact identity as above. The folder opens on the one saved in Options when
it exists, and a folder that found at least one ROM is saved there as the
machine's ROM folder, so the next lookup needs no question. ROMs still missing
after the search get one more question for that machine: **Yes** picks another
folder (searched the same way), **No** skips those games, **Cancel** stops the
reconversion. After that second search, ROMs still missing are skipped and
listed in the log; the other games are reconverted. Cancelling the first folder
dialog stops the reconversion, and **New paths**
still skips a missing ROM without asking. Nothing is written beside the ROMs.

New conversion reports also retain `source_rom` and the published directory.
The collection retains manually relocated sources after successful validation.
An unavailable old source still needs the original cartridge, not merely a game
with the same title. Windows and Linux can have different source-folder paths.

## Covers and short summaries

The right-hand pane loads local data only when selecting a game. It tries the
converter's cached artwork and conversion report first, then exported artwork
or the Linux launcher icon. As a last resort it can read PE icon resources or
the SDL bitmap in an uncompressed ELF; it never executes the game. A compacted
standalone ELF may need its cache, exported icon or a manual cover instead.

Choose cover copies an image into the converter's private card folder. Search
online explicitly uses the existing cover sources and requires a front cover.
Both choices become an exact-game override used by subsequent conversions,
including reconversion from the collection. The original image may be removed
after choosing it.

A cover reaches the executable without a reconversion (Arthur's rule: a game is
never converted again only for its cover): **Choose cover**, and **Apply the
front-end covers to the games** (right-click a game, a selection or a machine's
shelf in the front-end, or games in this list) rewrite only the icon, as
[BOXART.md](BOXART.md#applying-a-cover-to-an-exported-game) describes. A
confirmation says how many games change and how many are left as they are
(without a cover found, converting, already showing it); **Undo the applied
cover** puts the previous file back (one level). A new cover is never written
into an executable that changed since its conversion.

**Refresh info** runs only when you press it. It is also available by right-clicking
one or several selected games. Bulk searches reuse existing cards, proceed one
game at a time and can stop after the current request. Opening the collection,
selecting a game or scanning executables never searches online for metadata.

Configured IGDB or TheGamesDB accounts can supply descriptions. Otherwise a
public Wikidata search restricts matches to the machine and offers ambiguous
results for selection. Wikipedia's TextExtracts API can supply a short existing
introduction in the requested language, or English when available. No generated
or machine-translated synopsis is used. Descriptions are capped at 850 characters;
missing descriptions stay missing. Release dates without platform qualifiers
are labelled as the first release across platforms. Fields absent from a source
are omitted rather than invented.

Cards, covers, source attribution, original text language and retrieval date
are retained under `datas/game-cards/<console>/<exact-identity>/`. They remain
available offline and after moving an export. Wikipedia text retains its source
link and CC BY-SA attribution; Wikidata facts are CC0. API credentials remain in
the existing protected account storage and are excluded from cards.

These private display records are separate from compilation observations and
the qualified shared knowledge snapshot. They are not bundled or published.

Sources: [IGDB API](https://api-docs.igdb.com/),
[TheGamesDB API](https://api.thegamesdb.net/),
[Wikibase API](https://www.wikidata.org/w/api.php),
[TextExtracts](https://www.mediawiki.org/wiki/Extension:TextExtracts).
