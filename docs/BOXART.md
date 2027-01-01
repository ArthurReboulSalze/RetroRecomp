# Box art and game icons

Linux uses the same cover search, front-cover rules, curated links and download
cache as Windows. Optional API credentials use the desktop Secret Service
keyring, while Windows retains DPAPI. Credentials are never stored in plaintext
as a fallback. A locked keyring does not erase saved accounts when changing
the cover style. See [LINUX.md](LINUX.md) for desktop setup and package scope.

## Private X68000 development review

The approved Air Combat — Yuugekiou II front scan is recorded as a public image
URL, with its source page and X68000 title/identity selectors. The image itself
stays in the local download cache. A reviewed reference replaces an earlier
saved screenshot and can then be reused without network access on Windows and
Linux. No scanned cover pixels are bundled with the converter.

Choujin and Metal Unit II — Power Unit still have no verified front cover in
this review. Their existing title/gameplay artwork is explicitly classified
as an icon fallback, not as a found or user-approved box cover. Review galleries
must keep those images out of the selection presented for cover approval.

Automatically cached game-card thumbnails follow the conversion report's
revision, so regenerating a game with corrected artwork refreshes an earlier
card image. An unchanged card stays offline and avoids parsing the report
again. Manual cover overrides keep priority, and an unavailable moved report
does not discard the existing thumbnail or summary.

## Additional reviewed Neo Geo fronts — v1.1.0

Bang Bead and Voltage Fighter Gowcaizer add two user-approved front-cover links,
bringing the link-only catalogue to 38 entries. The converter also recognizes
explicit Neo Geo alternate titles and short archive identifiers such as
`fatfury1` and `goalx3`, which are not sequel numbers. Battle Flip Shot uses its
verified artwork name. These rules stay scoped to the known Neo Geo catalogue;
unrelated titles, sequels and prototype editions remain distinct.
All 50 prefetched campaign covers are reused successfully with the network
blocked. Images stay in the local cache; existing EXEs need regeneration to
receive a changed icon. This local converter update does not restart the paused
game campaign.

RetroRecomp uses the same icon pipeline for every machine.
Select **Options → Box art** to configure online sources.
Front covers are the default; real three-quarter boxes are an optional preference.
Icons are embedded during conversion;
existing game executables need regeneration to receive a different icon.

Release 1.0.3 adds two approved Neo Geo fronts to the link-only catalogue:
Art of Fighting 3 and Rage of the Dragons. An updated reviewed reference also
invalidates the automatic-artwork export receipt so the next generation can
replace an older icon. Explicitly selected images retain priority.

## Source order

1. An explicitly selected image.
2. A reviewed online reference for the exact machine and ROM identity or full
   edition name, reusing its cached download whenever available.
3. Previously validated online covers in the converter's `datas/BoxArt/<console>`,
   matching the machine, ROM identity and requested style.
4. Configured services: ScreenScraper, TheGamesDB, then IGDB. Each machine's
   platform on each service comes from its profile (`catalogues`), checked
   against the service's own platform list.
5. The public Libretro `Named_Boxarts` library on GitHub. (The
   [Libretro thumbnail server](https://docs.libretro.com/guides/roms-playlists-thumbnails/#thumbnails)
   is no longer asked: since November 2026 it answers « not found » to every request.)
6. For the arcade boards (Capcom's, the Neo Geo, Sega's and Konami's), ArcadeItalia's public
   MAME database: the set's flyer, then its parent's. It comes after the Libretro
   boxes, so a home box (the Neo Geo's AES boxes) is never replaced by a flyer.
7. Matching local artwork in the machine's BoxArt directory, if online boxes
   are unavailable.
8. If no usable box art exists, the matching machine's `Named_Titles` image,
   then its `Named_Snaps` image. No API credentials are needed for these sources.

Configured APIs select only box/front-cover media. Fan art, logos, cartridge
images, back covers and mixed-media compositions are excluded from API searches.
Public title screens and in-game images are used only after cover sources fail;
the log and icon report identify them as fallback images, not box art.
The machine is checked in the service response as well as the request. Title
matching preserves sequel numbers: a similarly named sequel is not a cover
match. Ambiguous game identities or unidentified front-cover editions are
skipped rather than selecting the first search result.
Trailing articles keep their regional tags during exact matching:
`The Game (USA)` can select `Game, The (USA)` without confusing other editions.

Each collection's naming is read as it is written. No-Intro thumbnails that give a
game several names (`Columns _ Shapes and Columns`, from "Columns / Shapes and
Columns") answer to their first name only, exactly, and below a file named after the
game itself; a later name alone is never taken (Super Tennis is not "Tennis Ace _
Super Tennis"). An arcade set's MAME description (`Street Fighter II - The World
Warrior (World 910522)`) names its edition before the title does, then its parent's; when none has a box, another official edition of
the same maker, by its exact name (megaman2's box is filed under rockman2j); bootlegs
and hacks never stand in.
WHDLoad archive names (`AlienBreed3D_v1.0_AGA_Fixed_0624`, `Turrican2_v1.4`) give the
game's name beside the name inside the install.

The same title matcher is shared by every machine, local/downloaded artwork,
Libretro and the configured cover APIs. Exact names remain first. Additional
matches tolerate accents, punctuation, article placement, optional Disney
branding, `Bros.`/`Brothers`, `vs`/`versus`, Roman sequel numerals and a missing
subtitle when the catalogue identifies one clear game. Long-form spelling aliases
also cover verified naming mistakes such as `A Ressha de Gyoukou MD`.
Small spelling errors allow one edit or adjacent letter swap; titles of at least
16 letters can allow two edits. Titles shorter than six letters are not guessed.

Sequel numbers, compilation counts and years must agree; `Mega Man X` remains
distinct from `Mega Man 10`. A truncated export label cannot drop a sequel number
from the ROM's name. Full-title spelling matches beat matches to a longer subtitle;
hacks, Redux/DX editions, compilations and previews must be requested by name.
Equally plausible different titles are skipped. Region and
edition preferences apply only after choosing the game. TheGamesDB and IGDB can
try up to three search strings after a miss, including verified aliases, subtitles
and Roman/digit variants; successful first lookups make no additional requests.
Machine filters, front-only media selection and the existing cache rules remain
in force. These relaxed rules apply only to artwork, never ROM identification,
duplicate detection or compilation knowledge.

Local images are read without changing them. Downloaded images are validated,
limited to 8 MiB and 16 million pixels, converted to PNG and cached locally.
**Prefer online box art** is enabled by default. Automatic matches from local
collections can be mixed-media compositions, so a real online cover takes
priority. An explicitly selected image always keeps priority.
Disabling **Prefer online box art** prevents all cover network requests;
existing local images and downloads remain usable offline. Missing artwork or
network failures do not prevent a game conversion.
Within one search, a blocked host is not retried for every image type. A failed
GitHub request can use the public server without a GitHub API catalogue.

Downloaded artwork is retained under `datas/BoxArt/<console>/Downloaded` beside
the converter. A small `Saved` record associates each ROM's SHA-256 with its image
using relative paths. Regeneration reuses the validated image before browsing local
collections or making any network request, even after a ROM rename (a list of disks
or tracks, `.m3u` or `.cue`, is known by its name and its folder's too), a new export
folder, a converter restart or changes to API credentials. Moving the app together
with `datas` preserves the cache. Conversions share this behavior across all machines.

Changing the box-style preference looks for the saved version of that style first.
If it is missing, an online search can fetch it; switching back reuses the earlier
version. Separate image-content directories prevent one download from overwriting
another style or revision. Older named downloads remain readable and are indexed
on first reuse. The former Master System cache at `datas/BoxArt/Downloaded` (a release
before 1.6.0) is no longer imported; the converter downloads the cover again. The converter never writes to the source ROM/boxart library.

A cached 3D box can be replaced with a Libretro front even without API accounts.
An online search in front-cover mode never reuses a known 3D box, even after a
failed style refresh. It continues with the other sources and fallback media.
The old box stays available for offline use or an explicit 3D preference; a later
online conversion can retry the front search. Offline use needs no request.
Cached title screens and screenshots are also reused during regeneration. New API
settings or an older image-policy marker do not trigger another download. A manual
image selection always overrides saved artwork. Missing, damaged or checksum-mismatched
images fall back to the regular search; empty cache lookups create no files.
To request artwork again, remove that game's cached image and its `Saved` record.

## Reviewed online references

`assets/cover-references.json` supplies small, reviewed corrections when an
automatic search misses a subtitle, regional alias or homebrew cover. It contains
**public HTTPS links and metadata only**: machine, exact ROM SHA-256 identities,
full edition names, image style and source page. No cover bitmap, ROM data,
credential or local filesystem path is included in this file or bundled with
the converter. The publication audit enforces this restricted schema.

Before adding a reference, retrieve the actual image into a private review/cache
directory, confirm its machine and edition, and have its appearance reviewed.
Use a real front image by default; do not invent a box spine or substitute a
game screenshot for an approved cover. Rejected candidates stay outside the
shared references. The initial references use the Libretro Master System front
collection and a front image from LaunchBox for Digger Chan.
The twelve approved references include Golvellius and Shooting Gallery; their
480 × 680 front scans replace older gameplay/title images. The shared catalogue
stores their URLs, not the downloaded scans. Existing reviewed Shadow Dancer and
World Cup Italia '90 fronts were also verified in the published EXE resources.

A reviewed link can replace an older wrong `Saved` choice. The approved download
is retained in the local converter cache and associated with the reference's
metadata revision. Regeneration, ROM renaming and other revisions with an exact
listed name reuse it without another download. A changed reference requests its
new image; an explicit user-selected image keeps priority. Offline mode never
contacts reference hosts. An unavailable reference falls through to the regular
sources and does not prevent conversion. This mechanism is shared by all machines.

## Official service access

| Source | Access needed | Artwork used |
| --- | --- | --- |
| [ScreenScraper](https://www.screenscraper.fr/webapi2.php) | Developer ID and developer password; optional user name/password | Front covers by default; optional real 3D boxes with a front fallback; region preference follows the ROM name |
| [TheGamesDB](https://api.thegamesdb.net/key.php) | TheGamesDB API key, shown on that page once signed in on thegamesdb.net; the site's login is never entered in the converter | Front box art for the matching machine and an unambiguous title |
| [IGDB](https://api-docs.igdb.com/#account-creation) | Client ID and Client Secret of an application registered on the [Twitch developer console](https://dev.twitch.tv/console); no login or password | Platform-filtered front covers |
| [ArcadeItalia](https://adb.arcadeitalia.net/service_scraper.php) | Nothing: its MAME API is public | The flyer of an arcade board's MAME set (Capcom's, the Neo Geo, Sega's and Konami's), asked by the set's own name, then its parent's; its placeholder (MAME's logo, sent for a set without a flyer) is refused |
| [Libretro](https://github.com/libretro-thumbnails/libretro-thumbnails) | None | Machine-specific front box art; title screen or game image as last resort; GitHub (raw files, and its API for the catalogues: 60 requests an hour without an account) |

Ordinary website accounts alone do not supply the developer access needed by
the first three APIs. The options page links to each service's access
documentation. ScreenScraper developer credentials must be obtained from that
service; IGDB uses a registered Twitch application, not an IGDB user password.
RetroRecomp does not bundle shared credentials or borrow credentials from other
scraper applications.

ArcadeItalia is asked only for the arcade boards' MAME sets, by the set's own
name (`mslug`, `sf2`) and then its parent's, at most one request a second. It
answers every image request, with MAME's logo (140 x 105) for a set it has no
flyer for: that image, or any picture under 200 pixels, is never a cover.
ScreenScraper is asked by the file's identity (`jeuInfos.php`: name, size, CRC, MD5
and SHA-1), so a renamed dump is still recognised: the dump inside a ZIP of one file,
the first disk of an `.m3u` playlist. A file over 128 MiB (a disc image), an arcade
set's ZIP, a ZIP of several files or a game folder is looked up by name and size,
never read whole. ScreenScraper asks every program for developer credentials of its
own; Retro-Recomp has none of its own and does not bundle any, so the player enters
them (Options › Box art). It is never queried for a
console game: an arcade game with the same name is not the console edition's box
art.

Every machine's profile names its platform on each service (ScreenScraper and
TheGamesDB numbers, IGDB slug), or « none » when the service has no such
platform (ScummVM on TheGamesDB and IGDB); a test refuses a machine left
unreviewed. The numbers were checked on 20 November 2026 against ScreenScraper's
platform menu and TheGamesDB's platform list; IGDB's slugs against Wikidata's
record of them (IGDB's own pages refuse automated reads), and the converter asks
IGDB for the slug's exact platform before any search, so a wrong slug finds
nothing rather than another machine's cover.

Requests to each authenticated provider are serialized across concurrent game
conversions. API calls are spaced apart, and authentication/quota refusals cause
a temporary backoff. IGDB application tokens stay in memory. Provider failures
fall through to the next usable source.

The Libretro catalogue uses the GitHub tree API rather than a directory listing
limited to 1,000 files: the repository's root, then the category's own folder (a
recursive tree of a large repository, the PlayStation's, is refused). A complete,
filtered catalogue is cached for seven days; truncated responses are rejected.
Each machine uses its own repository and cache. When GitHub refuses the API for its
hourly limit, the converter remembers it until the reset time GitHub gives: no
catalogue is asked again until then, exact file names still are, the conversion log
says until when, and the front-end says « search again after HH:MM ».

Every search of the converter (the conversions and the front-end's) shares each
host's health: a host that does not answer twice in a row (a timeout, a refused
connection, a server error; never a plain « not found ») is skipped for 10 minutes.
A search made after the conversion (the front-end's « Find missing covers »,
a game card) asks as the game it was converted from: its source, else the file its
report names, when still on disk, else that file's name (an arcade set's MAME name);
it takes boxes only, never a title screen or a game image. An Amiga install's WHDLoad
archive name (`ChaosEngine_v1.2_AGA_1324`) is also tried as a title (`Chaos
Engine`), beside the slave's own name.

## Applying a cover to an exported game

A cover chosen or found after the conversion reaches the executable by rewriting
its icon only, never by converting the game again (`retrorecomp/cover_apply.py`,
an interface module: no stamp moves). On a scratch copy of the executable:

1. a file packed by UPX is unpacked (the bundled, verified UPX);
2. the icon files are made by the conversion's own code from the image, with the
   game's tags;
3. Windows: the executable's icon group is replaced;
4. the window icon linked into the program (Linux, and the Master System / Game
   Gear player) is overwritten in place, in the room it has, only where an icon of its
   exact shape (packed since 1.20.0, a BMP before) holds the previous picture (read from the icon resource or the
   launcher's icon), exactly once; anything else leaves the game as it is;
5. the copy is packed again with the converter's own packing (method, level,
   call filter, `upx -t`);
6. an adventure (ScummVM) keeps its appended game files byte for byte (checked
   before and after: every member, and the data's SHA-256); only the index's
   offsets follow the program's new length. A PlayStation or PC Engine CD game
   keeps the disc it holds the same way (1.11.1): the disc is set apart, read from
   the file rather than held in memory, and appended byte for byte to the new
   program; the PlayStation manifest's offsets (or the PC Engine CD trailer's) move
   by the program's change of length, and the result is read back as the runtime
   reads it: every disc file's bytes, an EBOOT disc's header, block table and blocks
   included, and the SHA-256 of the disc data, identical before and after;
7. the copy starts once, hidden and silent (`retrorecomp/cover_start.py`): 300
   frames headless with its machine's own command, exit code 0 and the game's own
   output saying it ran those frames. An adventure has no frame-limited run: its
   check reads the pack and computes the launch arguments, the engine does not run;
8. the published file is replaced through the converter's own publication (its
   lock; a game still running gets it when it closes); the previous one stays beside it as
   `<name>.cover-backup` (one level: « Undo the applied cover »; the games scan
   never counts it as a game). On Linux the launcher's icon
   (`datas/launchers/<identity>.png`) changes too, and is kept the same way.

The report records it in `cover_applied`: the previous and new SHA-256, the date,
what was replaced, the appended pack's checks and the start check.
`export_receipt.sha256` and `packing.published` name the new bytes, so the next
conversion and the library still find the game their own. A later conversion
rebuilds the executable: Reconvert from the collection uses the card's cover; after
any other rebuild, apply the cover again; `packed_candidate_sha256` keeps naming the bytes the conversion
replayed against its reference. The rewritten file is never called replayed: its
start check is not a replay and says nothing about native code, CPU or hardware
fidelity, gameplay or latency.

Nothing is applied to a program that carries other data after itself (data
whose reader's offsets are not the converter's to move), to a PlayStation or PC
Engine CD export of 1.11.0 (an identity trailer after its disc keeps it from
starting; the upgrade publishes it again), to a game that is converting or that the converter started and still runs, to a game whose executable changed since its conversion, or to a
game without a cover found; the confirmation counts each. A game the start check
or UPX refuses is left as it was, with the reason in the log.

Checked on 28 November 2026 on scratch copies of three exports: a Windows Game
Boy game (packed; icon resource replaced, 300 frames), a Linux Game Boy Color
game in WSL (packed; the window icon found once with the previous icon's bytes,
replaced, then found once again as the new icon in the unpacked result; the
launcher icon changed; 300 frames) and a Windows adventure (its seven game files
identical, the index moved by 19,456 bytes, launch check passed).

## The machine's icon, when there is no cover

A game whose cover is not found (or with covers switched off) takes **its machine's icon**; with the preference
`machine_icon_always` every game takes it, whatever its cover. Retro-Recomp's cartridge is used only when neither can be
had: offline with nothing cached, or a machine the set has no icon for yet.

The icons are the public set [retro-machines-icons](https://github.com/ArthurReboulSalze/retro-machines-icons) (MIT, by
Retro-Recomp's author). `retrorecomp/machine_icon_pins.py` pins one commit and the SHA-256 of one PNG a machine (in no stamp: a changed icon
makes no export out of date): a file is
fetched once, from raw.githubusercontent.com, kept in `datas/BoxArt/MachineIcons`, and used only when it matches.
Nothing is fetched when online covers are off, and a conversion waits at most five seconds for it.

The preference is read when a game's icon is made and is no part of its request, so changing it asks for no
reconversion. A game already converted takes the machine's icon through « Apply the front-end covers » (or
`covers apply`), which rewrites the icon in the executable as for a cover. A Windows game converted before this with no
cover has no icon resource to rewrite: it gets one at its next conversion. In the report, `artwork.stand_in` is
`machine` or `cartridge`, and `artwork.source` still says why the cover is not there (`missing`, `disabled`,
`forced`); neither counts as box art (the front-end does not show it as one, and the window still asks for a cover).

## Folder icons

If you ask for it, the games folder shows Retro-Recomp's icon in the file manager, and each machine's folder under it shows that machine's
cartridge (the icons of the set above). The layout is the one of today: `Games`, then one folder a machine; nothing moves. Options, « Folder icons »
(`folder_icons`, **off by default**: a folder does not change its look unless the player asks; one constant, `folder_icons.DEFAULT_ON`);
`retro-recomp folder-icons [on|off]` from a terminal. Switched on, the folders that already exist are marked at once and at each start (in
a worker, after the window is up), and a conversion marks the folder it made. Presentation only, like a cover: no stamp moves and no
game is converted again.

**After 1.20.0.** 1.20.0 marked the folders unasked, and its Options saved « on » even untouched, so no saved « on » counts as a
choice: at the first start of 1.21 (the window's, or `convert`, `batch` and `folder-icons`) the option is switched off, once
(`folder_icons_revision`), and ours are taken away from the games folder of that day, by the rules of « off » (`folder_icons_cleanup`
keeps what is still to do). A chosen games folder on a disk that is away is cleaned at a later start, however late; a folder that
refuses is tried at three starts and named once; switching the option on drops what was left to clean.

**Which folders.** The games folder of Options (never a drive's or a share's root itself: its machine folders are marked and « off »
finds them) and its direct children named like a machine's export folder that hold an export of ours (`datas/Retro-Recomp.ini`,
`datas/reports`: an emulator's folder called « Neo Geo » is none; bare executables with no `datas` get theirs at their next conversion). A
conversion marks only inside that games folder: a one-off `--output` is left alone. A link (a junction, a symbolic link) is never
followed: a machine folder or a `datas` that is one gets nothing. The player's own folders (`Hacks`) are never touched. A `desktop.ini` or
a `.directory` that is not ours (or whose section Explorer or Dolphin has changed: it is then the player's file), a folder that was
already SYSTEM, a gio icon that is not ours: left as it is, and that folder gets nothing. Switched off, ours is removed (the file,
the picture, the mark, an empty `datas` we made), folder by folder: one that refuses is named in the log and the next « off » tries it
again; an « on » pass in flight stops at its next folder, and a games folder changed in Options has the old one cleaned. A conversion
by the window, a reconversion or the command line marks each folder once, in a worker or after the batch. The machines' pictures follow the
« online covers » choice (and `--no-online-cover`): a picture not cached and not allowed to be fetched gives no icon for that folder yet.
A folder that cannot be written is left, quietly, with one English line in the log for it, and the others go on; an icon never delays or
fails a conversion or the window's start.

**Windows (run on Windows 11, build 26300).** `desktop.ini` with `IconResource=datas\folder-<8 hex>.ico,0`, hidden and system, and the
folder marked **system** (read-only works too, but a read-only folder cannot be removed by a plain `rmtree`). The path is relative:
the icon follows a folder that is moved or copied (robocopy, `copytree` and the shell's copy kept it; `xcopy` without `/H` drops
the hidden `desktop.ini`, so the plain icon comes back). A folder that already existed is read again at once, with no restart. The
picture is drawn locally from the machine's PNG, 16 to 256 pixels (about 90 KB), kept in the machine folder's own `datas`, under a
name made of a digest of its source (the shell keeps the first picture it saw under one name). `tests/test_folder_icons.py` reads
back what the shell draws, with a positive control (the shell answers « plain folder » to everything unless COM is initialised).
*Not shown:* through a network share by name or address (SMB loopback to `C$`): the plain icon; `\\localhost` worked. Explorer may not show
the icon on a share, and a window that is already open may need F5. *Not run:* Windows 10, a folder synchronised by a cloud client
(these tools are said to skip `desktop.ini`), the owner's NAS, any Explorer window.

**Linux, best effort (read in the desktops' own trackers, never run on a desktop).** Written only where `XDG_CURRENT_DESKTOP` names a
desktop we know: KDE (Dolphin): `.directory` with `Icon=` (what the player adds to the file stays, « off » removes only our `Icon=` line, found by its shape, a picture of ours under a `datas`, and
the file only when nothing else is in it); the GNOME family (GNOME, Cinnamon, MATE, Budgie, Unity...): gio. Nothing on Xfce, LXQt or
a server. KDE: the
path is **absolute**, because relative paths are an open wish, so that icon does not follow a moved folder (the next pass writes it
again). `gio set -t string DIR metadata::custom-icon file://…` (where `gio` answers), kept in the user's profile and not in the folder,
so also absolute. GNOME Files uses it; Nemo and Caja probably do. Known limits of the desktops: not shown on an SMB
share, ignored by KDE while folder previews are on. The commands and files are tested with `gio` replaced; in WSL `gio set` answers
« not supported » (no gvfs metadata), so the look was never seen.

## Covers for front-ends

With « Write gamelist.xml » on, each game's cover is also copied to `Artwork/<machine folder>/covers/<exe name>.png` in
Retro-Recomp's own folder, beside the default `Games` (also when your games folder is elsewhere), and the game's entry in
`gamelist.xml` names it in `<image>` by a relative path (`./../../Artwork/Mega Drive/covers/Sonic.png`).

- An `<image>` of yours or of a scraper is never changed. Retro-Recomp knows its own by what it recorded in the machine
  folder's `datas/gamelist-links.json`, not by where the path leads.
- A games folder on another disk or network share than Retro-Recomp gets no `<image>`: no relative path leads there. Nor does
  one whose path would go through a folder named after your user account (the program in your profile, the games outside
  it): your name does not go into `gamelist.xml`. The pictures are in `Artwork` all the same.
- Only the pictures Retro-Recomp wrote are ever replaced or removed (recorded, with the games that use them, in its
  `datas/artwork-users/<machine folder>.json`). A picture you put there, or changed, is left alone.
- Deleting a game, or « Remove the box art », takes our picture and our link with it, once no other game uses the picture.
  A box art changed or brought back afterwards, and a removal made while another program held `gamelist.xml`, follow at the
  next write of that game (its conversion, or « Write gamelist.xml now »); a renamed exe, at the next write of its folder.
- The same game in two games folders shares one picture. Another game with the same machine folder and file name (a hack
  kept apart, say) gets none: the first keeps the name.
- A games folder deleted or renamed by hand (or Retro-Recomp moved with its games) cannot be told from a disk that is
  away: it still counts. Its pictures stay in `Artwork`, and another game under one of their names gets no cover. Erasing
  that picture and `datas/artwork-users/<machine folder>.json`, then « Write gamelist.xml now », puts it right.
- A `datas/artwork-users` record written by a later version of Retro-Recomp is left as it is, and no picture is touched.
- A picture that cannot be written (folder protected, disk full, file open) never stops `gamelist.xml`.
- The uninstallers keep `Artwork`, as they keep your games. A front-end that gets a copy of `Games` alone shows no cover:
  copy `Artwork` beside `Games`, in the same places, to keep the pictures.
- Before 1.21 the covers were in `Games/media`. The first start of 1.21 moves those Retro-Recomp wrote; yours stay where
  they are, and a folder that is left empty goes. A cover that cannot be moved yet (disk away, file open) stays and is tried
  again at the next start.

**None of the front-ends has been tried**; this comes from their documentation and source code:

- **Batocera** and **RetroBat** (their EmulationStation, commit `af8667cd`) follow an `<image>` path that starts with `./../`
  out of the system's folder, and show nothing when the picture is not there.
- **ES-DE** does not read `<image>`. It looks for `<media folder>/<its system name>/covers/<game>.png`; its one media folder
  for all systems is set in *Main menu > Other settings > Game media directory*
  ([its user guide](https://gitlab.com/es-de/emulationstation-de/-/blob/master/USERGUIDE.md)). Its system names are short
  (`megadrive`), ours are not (`Mega Drive`): only a custom system that carries our folder's name would match.

## Removing a cover

**Remove the box art** (the front-end's Actions menu, the right-click menu of Compiled Games; one game or a selection) puts the machine's icon in the
image's place at once, and gives it to the executable through the same rewrite as a cover (the previous file is kept, and « Undo the applied cover »
brings the file and the image back). A game converting or running keeps its icon until « Apply the front-end covers ».

The game's card remembers it (`cover.removed` in `card.json`), and nothing that runs by itself brings an image back: not the conversion's own
picture nor the saved download, not « Search the missing box art » nor `covers`, and not a reconversion, which then looks for no cover and takes the
machine's icon. An image chosen, or a search asked for that game, ends it.

## Readable titles, and a title typed when the search misses

A file named `SMW_final2.sfc` or `Kickoff2_v1.3_0034.lha` is still one known game. The title of a game waiting in the
queue comes, in this order, from (`retrorecomp/game_titles.py`):

1. a title the player typed for this game (kept over everything else);
2. the media itself, where it names the game: an Amiga WHDLoad slave (`Kick Off 2`, where the archive says `Kickoff2`);
3. the name a cover search received with the picture: when ScreenScraper identified the file by its checksums, its name for
   the game (world, then Europe, USA, its own, Japan) is kept in the saved cover's record;
4. the dump's fingerprint in the libretro-database No-Intro DAT of its machine: CRC32 and size, or SHA-1, of the file, of
   the dump inside a ZIP of one file, and of the dump without its header (iNES and FDS 16 bytes, Lynx 64, Atari 7800 128,
   a 512-byte copier header, a Nintendo 64 dump put back in big-endian order).

The file's own name is the last resort, as before. A title is the DAT name without its tags and with its article in front
(`Legend of Zelda, The - A Link to the Past (USA)` becomes `The Legend of Zelda - A Link to the Past`); the DAT's names are
also the thumbnails' names, so a title found this way is the exact name of the box.

**What is asked, and what is not.** The DATs are read at run time into the player's cache (`BoxArt/<machine>/Downloaded/dat-index.json`,
7 days, a bounded download through the same host health as the covers), only when « online covers » is on, one file a machine
(0.3 MB for the Master System, 0.9 MB for the Super Nintendo, 3 MB for the NES). They are never in the repository or in
an executable. The libretro-database repository is CC BY-SA 4.0; the names are read, nothing of it is redistributed. A DAT
the server does not have is remembered as absent for the week; a host that is down is not. Discs (Redump keys a disc by
its tracks or its serial), computers and arcade boards (a set's description is already its title) are not asked. ScreenScraper's name costs no
request: it comes in the answer the cover search already received, and only when the checksums confirmed the file.

**Which games are retitled.** A row waiting for its first conversion. A game that already has an export keeps its name: its
report and executable are found by it, and a second name would make the same game a new one. The library shows, for a game
already exported, a title the player typed or one a search learned (the executable and its report keep their names).

**The typed title.** When the search for a game's box finds nothing, the game card asks for the title (« Type the game's title to search its box art ») and the front-end's right-click menu has « Search the box art by title… ». The search is then for the typed
title alone: the file's name and its checksums are not used (they already missed). A title that found a box is kept for the game.
The window asks for the title itself (`gui/src/covers.rs`, `gui/src/wall_app.rs`).

## Front covers and optional three-quarter boxes

**Prefer real three-quarter boxes** is disabled by default. Automatic online
searches request front covers. Enable the option to look for real 3D images,
including their original spine and transparency. ScreenScraper then prefers
that media type and prefers PNG among equivalent editions. An explicitly saved
preference is retained across updates.

When only a front cover exists, RetroRecomp uses it flat. No spine, perspective,
border or decoration is generated. Local artwork retains its existing silhouette.

Explicitly selected images and local artwork keep their original appearance;
a three-quarter local image is not reshaped into a fabricated front. All icons preserve the full
image's aspect ratio within a transparent square. The ICO contains 16, 20, 24,
32, 40, 48, 64, 128 and 256 pixel sizes. The optional shooting badge remains a
separate, small overlay for applicable Master System games.

ScreenScraper selects the largest image for the preferred box type and edition,
without requesting thumbnail dimensions. TheGamesDB uses its original image URL
when supplied. IGDB uses its documented 1080p Fit image size, preserving the entire
front. The original download stays in the local cache. Every icon frame is rendered
directly from the full source, avoiding repeated scaling through a small thumbnail.
Transparent margins are trimmed so the cover uses the available icon area.

Windows Explorer's extra-large icon list uses 256 physical pixels, as described in
[Microsoft's icon documentation](https://learn.microsoft.com/en-us/windows/win32/menurc/about-icons).
The converter supplies a 256 × 256 frame along with the smaller sizes. Increasing
the source resolution improves detail up to that limit; enlarging a tiny source
cannot restore missing detail.

Icon generation only runs during conversion; it adds no rendering work or API
dependency to the generated game's runtime.

## Private settings and provenance

API settings live in the converter's `datas/cover-sources.json`, separate from
general preferences and game settings. Credential fields are encrypted with
Windows DPAPI for the current Windows account. Moving the file to another
account may require entering credentials again. Loading empty/default settings
does not create a file. Removing all credentials removes the encrypted payload.

Credentials are never included in generated games, icon reports, cache metadata
or publication resources. Authenticated request URLs and raw API error responses
are not logged. In the packaged Windows transport, private request details are
sent to curl through stdin rather than command-line arguments.

ScreenScraper receives the ROM filename, machine ID, size, CRC32 and SHA-1 for
identification. Other cover sources receive the game name and machine. ROM bytes
and local paths are never uploaded.

Each cached image has a `.png.json` sidecar with provider, public source page,
image hash, download date and media style. Authenticated media addresses are
discarded. Conversion reports identify real 3D sources, original source dimensions
and the largest icon size. All caches stay local; source ROM/cover directories can be
read-only. None of these downloads or private settings belongs in a release.

## Verification

Unit tests use authored image fixtures and simulated API replies to check exact
machine/title matching, media filters, private transport, encrypted storage,
provider failures, offline caches and the 3D icon resource pipeline. The GUI
initialization check covers the four service panels in English and French.

On 7 October 2026, public downloads of Super Mario Land, Tetris and Lazlos' Leap
were validated, and Factory Panic's existing Game Gear download was read
successfully. The live Game Boy catalogue contained 1,647 box-art entries.
An isolated packaged-converter test then generated Alex Kidd in Miracle World
(Master System), Factory Panic (Game Gear), Super Mario Land (Game Boy) and
Super Mario Bros. (NES), each with a newly downloaded Libretro front cover and
an initially generated three-quarter box icon. That synthetic-box behavior was
subsequently removed: the same front artwork now stays flat. The test used empty local artwork and learning
folders, local ROM copies and no Batocera access. All nine embedded icon sizes
matched their compiled ICO resources in each EXE. Final coverage probes recorded
zero interpreter cycles and the respective CPU reference checks passed on their
tested scenarios; visual gameplay and physical latency were not measured.
Authenticated APIs still require user-supplied credentials for a live account
test; fixture checks are not a claim of live authenticated validation.

On 8 October 2026, seven Mega Drive exports with missing art received real
front covers from the public collection. (A live download with GitHub deliberately
unavailable then succeeded through the thumbnail server; that server has answered
« not found » to everything since November 2026 and is no longer asked.) Synthetic fixtures
cover title-screen/snapshot fallback, offline reuse, later cover replacement,
exact regional article matching and rejection of similarly named sequels.
Existing game code is retained when replacing only icon resources locally.

Later that day, a fresh-client lookup with no local artwork, download cache or
API account found the SNES front covers for A Link to the Past and Super Metroid
in the public Libretro collection (512 × 357 pixels each). The two icon-only
updates retained identical native `.text`, cartridge data, identity, notices and
Windows metadata, with all nine ICO sizes verified. Automatic online priority,
manual selection, local fallback and cache reuse are covered by fixtures.

Seven older Mega Drive three-quarter icons were also replaced with public front
covers, preserving their regional editions and shooting tags. All nine icon
sizes and unchanged native code/cartridge/metadata resources were checked;
the other 39 game exports were untouched. Front-mode fixtures also reject a
known 3D cache after a failed refresh, including metadata written by the older
policy, and reject a provider returning a 3D image for a front request.

Persistent-cache fixtures exercise all six machines with authored ROM/image data:
regeneration after ROM rename with network and directory browsing blocked, relative
paths after moving the cache, image corruption recovery, legacy SMS migration and
face/3D reuse. No commercial ROM or cover is included in these fixtures.

```powershell
python -X utf8 -m unittest discover -s tests
```
