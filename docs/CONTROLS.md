# Controls

The shortcut table below applies to the machine profiles in the current build,
including the Sharp X68000.
Machine-specific F5 functions and cartridge buttons are described below.
Keyboard labels use the active Windows layout: pressing W on an AZERTY
keyboard displays W in F2. Unsaved letter defaults also follow that layout.
Saved mappings keep their physical key positions; changing the UI language
does not change the keyboard layout or overwrite custom controls.
On every machine, F2 gathers all settings on pages, including the gun page of
recognised Light Phaser, Zapper, Menacer and Super Scope games: see
[F2 settings pages](#f2-settings-pages), [NES controls](NES.md) and
[16-bit gun controls](GUNS_16BIT.md).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Keys of every game

| Key | Action |
| --- | --- |
| F1 | Help; **Shift+F1** restarts at once, without confirmation (so does the F2 tile **Restart the game**; in multiplayer the host's only) |
| F2 | The menu: tiles for the **Controls**, the **Display** mode, the **Options**, the DIP switches of an arcade board, the **Saves**, **Restart**, **Help** (the page of F1) and **Quit** ([F2 settings pages](#f2-settings-pages)). Enter opens a page, Esc comes back. In the options, Graphics, **Fit the picture** (D65; also Space, or the pad's X, on the Display tile): its width and height, a **Scale** that moves both at the same shape (on the pad: the right stick for the width and the height, L2/R2 for the scale), and « Frame on this screen », which takes off the black borders shown; the window and full screen each keep their own size |
| F3 | Next look: sharp, Scale2x, xBR smooth, light scanlines, strong scanlines, then the CRT look in each style (light, soft, sharp, Hyllian, arcade), flat or curved as the **Curved screen** row says (F2, Options), and the LCD looks (soft screen, then real screen) on the Game Boy, Game Boy Color, Game Boy Advance and Game Gear ([VIDEO.md](VIDEO.md#crt-and-lcd-looks)); the CRT style (in the same order) and the LCD style (soft screen, real screen, grid, SameBoy, Authentic GBC) are also rows of the options page. On a 3D machine (PlayStation, Nintendo 64): the Graphics part of the options, see [Sticks, vibration, graphics and discs](#sticks-vibration-graphics-and-discs) |
| Alt+Enter | Fullscreen and back: from the window to the last fullscreen mode you used (pixel-perfect the first time), from any of them to the window. Neither key reaches the game, a menu or the chat. On a computer whose whole keyboard is the machine's (Ctrl+Alt+K) it is the computer's: **Ctrl+Alt+Enter** there. Adventure (ScummVM) has its own Alt+Enter |
| F4 | Window (at whole pixels; resized, it snaps to the nearest whole multiple of the picture, which fills it, D63) → pixel-perfect fullscreen → fit fullscreen → **stretched fullscreen** (1.7.4: the whole screen, the aspect ignored) → window; a short notice names the mode. In full screen, F2 › Options › **Real full screen** (Graphics): OFF is borderless, ON sets the screen to the game's rate (D54) |
| F5 | Master System, Game Gear, SG-1000, ColecoVision and NES: toggle extra sprites (flicker reduction); Neo Geo: toggle enhanced mode; on the computers **Ctrl+F5** held is fast loading, which the Amiga, the Atari ST and the Commodore 64 also do by themselves while they read a disk behind a still picture, and the MSX's sprite flicker reduction is a row of the F2 options page. On the Game Gear the option exists from 1.6.5 on (before, F5 answered "Config unavailable", since 0.25.0) |
| F6 | Keyboard/gamepad autofire on/off for mapped fire buttons |
| F7 | Next menu language: EN → FR → IT → ES → DE |
| F8 | Save/replace the game's quick state |
| F9 | Load that state, including after quitting/restarting |
| Gamepad | Since 1.7.5, **Quick save** and **Quick load** can be bound on player 1's gamepad page (F2): held 0.25 s saves, held 0.5 s loads (0.5 s and 1 s until 1.15), once per hold; unassigned by default |
| Shift+F3 | **Previous look**: F3's list the other way round (Ctrl+Shift+F3 on a computer whose F keys are its own); also a row of player 1's gamepad page, unassigned by default |
| Keyboard | Since 1.15.2 the keys of **Quick save, Quick load, Fast forward, Max speed, Options, Autofire, Rewind, Picture, Previous look, Display and Frame** can be moved too, on player 1's keyboard page (F2), next to the pad's: one key or up to three together, at the press, never a hold; Home (or the pad's Y) puts the selected row back to its own key, Restore defaults gives them all back. On the consoles and handhelds only: on a computer and an arcade board these keys stay fixed, shown greyed on the page (Quit, Restart and Screenshot can still be moved there, and every pad combination) |
| Gamepad | **Picture** and **Display**, what F3 and F4 do, can be bound on player 1's gamepad page too: Picture at the press (the next look), Display held 0.25 s (the next display mode); unassigned by default |
| Ctrl+F4 | **Frame the picture** at once: the black borders of the picture shown now go, and this game keeps its framing (the others keep theirs); « Normal size » in Fit the picture clears it. Ctrl+Shift+F4 on a computer whose F1-F10 are its own, Ctrl+Alt+C on the ZX Spectrum; on the pad, a **Frame** row (held 0.25 s, unassigned by default) and Y on the Display tile of F2; in a multiplayer match too, on each PC for itself |
| Gamepad | Since 1.7.6 a control can also be bound to a stick direction (left or right stick), on every machine |
| Gamepad | Since 1.7.6, **Fast forward** (held, R2 by default) and **Max speed** (a press toggles it, L2 by default) are rows of player 1's gamepad page too: move them, or clear them (Delete) to leave L2 and R2 to the game. Tab and ` stay the keys |
| F10 | **Screenshot**: the picture as you see it (the game's area, its size on the screen, the F3 look; no menu) goes to the system's Pictures folder ([Screenshots](#screenshots)); the key can be moved or cleared, and a gamepad button added. Games exported by an earlier release: free |
| F11 | Neo Geo: switch Arcade / Home and restart (a game made with NeoFree BIOS), or arcade MVS / console AES (compatible cartridge and AES BIOS required); arcade-only cartridges show "Arcade Only" without restarting |
| F12 | Toggle shutdown-only fallback recording; on by default, remembered for this exact game. On the machines of the shared Z80 chain (MSX, MSX2, MSX2+, SG-1000, ColecoVision, ZX Spectrum, Amstrad CPC) the kind is reserved and nothing is recorded from play: the key does nothing, F1 shows it dim and F2 has no row for it (the same on the Game Boy Advance, the PC Engine CD and the Sega 32X) ([RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)) |
| Enter / keypad Enter / P | Pause/resume: the Master System uses Enter, its default Start/Menu key (its Pause button is on the console). Game Gear and Game Boy use P. On Mega Drive, SNES, NES, Neo Geo and CPS-1, P is free: Enter (the cartridge Start) pauses the game itself |
| Tab (held) / right trigger | Fast-forward at 2.5 times the speed, on every machine since 1.6.3 (see [Speed and sound](#speed-and-sound)); the trigger of player 1's controller |
| ` (backquote) / left trigger | Toggle the maximum speed, 5 times (see below); the trigger of player 1's controller. It is the key under Esc on a French keyboard (²): the game shows « Sous Echap » |
| M | Mute or unmute the sound |
| Esc | Close a menu. In play: asks **Quit? No / Yes** (1.7.4) before the game closes. The last tile of F2, **Quit the game**, asks the same question (the last row of the options page from 1.7.6 to 1.8.0) |
| Guide (gamepad) | Opens and closes the F2 tiles, as F2 does: the **Options** row of player 1's gamepad page, movable or clearable (before: the options page directly) |

**On a computer** (Amiga, Atari ST, Amstrad CPC, MSX, Sharp X68000) F1 to F10 belong to the computer, and every function key of this table is that key **with Ctrl**:
Ctrl+F2 opens the menu (so does F12), Ctrl+F8 saves. The ZX Spectrum, which has no function key, keeps the table as it is
([the details](#computer-function-keys-the-computers)).

On every machine whose controller has a **Start** button (Game Gear, Game Boy,
NES, Mega Drive, SNES, Neo Geo, CPS-1), the default keyboard layout is the
same since 1.5.0: **Enter** is Start and **Shift** is Select (the coin on
arcade boards; Mode on a six-button Mega Drive pad). Either Shift works: a
binding on one Shift also answers to the other one, unless that other key has
a binding of its own on any player's page. F2 shows the bound key ("Left
Shift"); everything stays rebindable there, and saved bindings are kept. The
Master System has no Start on its pad, so Enter remains its Pause/Menu key.

Since 1.7.6, player 1's buttons are on **S D F** (buttons 1-3) and **E R T** (4-6) on the Master System, Game Gear, Game Boy,
NES, Mega Drive, Super Nintendo (L and R on F and T), Game Boy Advance, Neo Geo, CPS-1/2, PC Engine and the four computers'
joystick: keys at the same place on QWERTY and AZERTY. The PlayStation and the Nintendo 64 keep their keys. A key you chose in
F2 stays; one still on the former default (W X C, A S D) moves by itself.

Every machine uses the same two system shortcuts: **F1** opens help and
**Shift+F1** restarts the game. The help shows F1 to F12 at once (a dim key
does nothing on this machine), then, lower on the same page: this machine's own
keys, the gamepad's combinations, and this game's controls as you set them, the
keyboard and the gamepad side by side. Up/Down or the wheel scroll, Left/Right go
from one section to the next, Page Up/Down a screen; the D-pad does the same.
On a controller, **Start+Select (Back)** held for half a second restarts and
**L3+R3** held for half a second quits (one second until 1.15); both can be changed or cleared at the
bottom of player 1's F2 gamepad page (keyboard combinations: keyboard page, where a combination holds Ctrl or Alt and a key, not a Ctrl or Alt that plays the game, and acts at its press, never held, never in a menu nor, but for Ctrl + F1 to F12, while a computer has the whole keyboard; a key alone set in 1.15.0 is put aside once, with a notice).
Since 1.7.4 quitting asks first: **L3+R3** held, like **Esc** in
play, opens **Quit? No / Yes** in the game's own menu (No is selected; A or
Enter answers, B or Esc cancels). When a game opens, a plate at the bottom of
the picture recalls F1, F2 and Esc for a few seconds, with these two
combinations when a gamepad is plugged in; on a computer (X68000, Amiga, Atari
ST, MSX) it says instead whether the keyboard plays the game controls or
belongs to the computer alone. The **Start-up reminders** row of the options
page turns these plates off, for every game of the folder.
Since 1.6.9 both are watched on **player 1's controller only**, like the
triggers' speed controls: on an arcade board Start+Coin is every player's
normal play, and another player holding it no longer restarts the game for
everyone. This holds on every machine: on a two-player machine too, player 2
holding Start+Select (or L3+R3) no longer restarts (or quits) the game; only
player 1's controller does. Player 1 playing on the keyboard has the keyboard
combinations, Shift+F1 and Esc.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Controls by machine

F1 in a game lists the keys of that game, as you set them (its last section, **This game**).

| Machine | On this page | On the machine's page |
| --- | --- | --- |
| Master System | [defaults](#master-system-defaults) | [MASTER_SYSTEM.md](MASTER_SYSTEM.md#controls-and-options) |
| Game Gear | [defaults](#game-gear-defaults) | [GAME_GEAR.md](GAME_GEAR.md#controls-and-options) |
| Game Boy | [defaults](#game-boy-defaults) | [GAME_BOY.md](GAME_BOY.md#controls-and-options) |
| Game Boy Color | [here](#game-boy-color) |  |
| Game Boy Advance | [here](#game-boy-advance) |  |
| NES |  | [NES.md](NES.md#5-controls-and-options) |
| Mega Drive |  | [MEGADRIVE.md](MEGADRIVE.md#controls-and-options) |
| Sega 32X | the Mega Drive's keys and pads, up to four players on the games that read the Team Player | [MEGADRIVE.md](MEGADRIVE.md#controls-and-options) |
| Mega-CD | the Mega Drive's keys and pad | [MEGADRIVE.md](MEGADRIVE.md#controls-and-options) |
| Sega Saturn |  | [SEGA_SATURN.md](SEGA_SATURN.md#3-the-game-you-get) |
| Super Nintendo |  | [SNES.md](SNES.md#controls-and-options) |
| Neo Geo | [defaults](#neo-geo-defaults) | [NEOGEO.md](NEOGEO.md#controls-and-options) |
| Capcom CPS-1 | [here](#capcom-cps-1) |  |
| Capcom CPS-2 | [here](#capcom-cps-2) | [CPS2.md](CPS2.md#players-switches-and-the-test-menu) |
| Sega's, Konami's and Mitchell's arcade boards | [here](#the-arcade-boards-of-1150), then each board | each board's page |
| PC Engine | [here](#pc-engine) |  |
| PC Engine CD | [here](#pc-engine-cd) |  |
| MSX, MSX2, MSX2+ | [here](#msx-and-msx2) | [MSX.md](MSX.md#4-controls) |
| SG-1000 | [here](#sg-1000) | [SG1000.md](SG1000.md#4-controls) |
| ColecoVision | [here](#colecovision) |  |
| Sharp X68000 | [function keys](#computer-function-keys-the-computers), [mouse](#the-mouse-of-a-computer) | [X68000.md](X68000.md#5-controls-and-options) |
| Atari ST | [keyboard games](#keyboard-games-on-a-computer) | [ATARI_ST.md](ATARI_ST.md#4-controls) |
| Amiga and Amiga 1200 | [second joystick](#the-amigas-second-joystick-175), [mouse](#the-mouse-of-a-computer), [the CD32's pad](#the-cd32s-pad-amiga-1200) | [AMIGA.md](AMIGA.md) |
| Amiga CD32 | [keys](#the-amiga-cd32-and-the-cdtv), [mouse](#the-mouse-of-a-computer), [the CD32's pad](#the-cd32s-pad-amiga-1200) | [AMIGA_CD32.md](AMIGA_CD32.md#3-the-conversion) |
| Commodore CDTV | [keys](#the-amiga-cd32-and-the-cdtv), [mouse](#the-mouse-of-a-computer) | [AMIGA_CDTV.md](AMIGA_CDTV.md#3-the-conversion) |
| Philips CD-i | [the pointer](#the-pointer-of-a-cd-i) | [CDI.md](CDI.md#4-the-game) |
| ZX Spectrum, Amstrad CPC | [keyboard games](#keyboard-games-on-a-computer) |  |
| Commodore 64 | [here](#commodore-64) | [COMMODORE_64.md](COMMODORE_64.md#4-controls-saves-and-states) |
| PlayStation, Nintendo 64 | [sticks, vibration, graphics and discs](#sticks-vibration-graphics-and-discs) | [Nintendo 64](NINTENDO_64.md#4-in-the-game), [PlayStation](PLAYSTATION.md#1-what-is-converted) |

### Capcom CPS-1

Arrows move; S/D/F are buttons 1–3 and E/R/T buttons 4–6 (Light Punch to
Heavy Kick in Street Fighter II). Enter is Start and Shift (or Back on a
controller) inserts a coin. On a controller, buttons 1 to 4 are the bottom, right, left and top ones. A game with
six buttons has the arcade's two rows since 1.20.0: buttons 1 to 3 (the punches) on the left one, the top one and L1, buttons 4 to 6 (the
kicks) on the bottom one, the right one and R1 ([by place](#pad-buttons-by-place)). Those games have a gamepad page of their own: a change there does not
reach the games with fewer buttons, nor the other way round. Player 2 uses the numeric keypad or the second
controller. Only the buttons a game reads do anything; its F2 page still lists
all six. Three- and four-player boards (Captain Commando, The King of Dragons,
Knights of the Round, Mercs) add F2 pages for players 3 and 4, played with
the third and fourth controllers or with the keys of
[players 3 and 4](#players-3-and-4) (since 1.6.9; before, they had no
keyboard keys until you bound some). Each player has a coin and Start of
their own.

#### Players 3 and 4

A board with three or four players gives them default keys of their own
(1.6.9), chosen clear of player 1's letters, player 2's numeric keypad and
every shortcut. They are physical keys, the same letters on QWERTY and
AZERTY (F2 shows the names of your layout):

| Player | Up / Down / Left / Right | Buttons 1 / 2 / 3 | Start | Coin |
| --- | --- | --- | --- | --- |
| 3 | I / K / J / L | U / O / N | 3 | 7 |
| 4 | G / B / V / H | C / X / 9 | 4 | 8 |

Start and the coin sit on the digit row as in the usual arcade layout (starts
on 1 to 4, coins on 5 to 8). The keyboard has no clean room for buttons 4 to 6
of players 3 and 4: they have no default key, and F2 binds them. Every three-
and four-player set of the CPS-1 catalogue reads two or three buttons for
those players (three on Saturday Night Slam Masters and Muscle Bomber), so the
defaults cover them. Any key can be changed in F2. Since 1.7.6 players 3 and 4 have these keys (before: player 3 T G F H
with R Y B, player 4 I K J L with U O N), clear of player 1's new buttons; a saved key still on a former default moves by
itself, and a key you chose is kept.

The **DIP switches** page, after the control pages, lists the board's
switches with MAME's names and settings (coinage, difficulty, lives, number
of players…); Up/Down choose one, Enter/A or + the next setting, - the
previous. Switches that only apply under another setting appear when it is
chosen. Most boards read their switches at power-on: restart with Shift+F1.
The choice is kept per game; conversions always check the default settings.

**Forgotten Worlds** (and Lost Worlds) turns its two dials with the mouse for player 1, or with buttons 2 and 3 (D and F) for both players. On the **CPS Changer** cartridges
(the home console), Select does what the coin does on an arcade board. Nobody has played these games yet ([CPS1.md](CPS1.md#forgotten-worlds-pang-3-and-the-cps-changer)).
**Captain Commando starts as a two-player board.** For four players: F2, the DIP switches page, **Play Mode: 4 Players**, then Shift+F1
to restart (the switch is read at power-on). The boards with three players (The King of Dragons, Knights of the Round, Mercs) start with
three players already on, and Warriors of Fate, Cadillacs and Dinosaurs and Slam Masters have no switch for it.

### Capcom CPS-2

The controls are the CPS-1's: six buttons, a coin and a Start for each of up to four players, with the keys of players 3 and 4 above. The board
has no DIP switches. A game keeps its settings (the number of players, coinage, difficulty, language) in its EEPROM, and changes them in its
own test menu, which the board's service switch opens. The DIP switches page of a CPS-2 game therefore has one setting, **Service switch (the
game's test menu)**: set it to *On* and restart with Shift+F1; the test menu opens, with player 1's Up/Down and button 1 to choose and
Left/Right to change; choose *Save and exit*, then set the switch back to *Off* and restart. The settings are kept in the game's save file.

A game that has never been started begins with the number of players its EEPROM gives it: four in Dungeons & Dragons: Tower of Doom, three in
Armored Warriors, but two in Dungeons & Dragons: Shadow over Mystara and Battle Circuit, whose players 3 and 4 do nothing until the test
menu (Configuration, System, *Chute type* in Shadow over Mystara) is set to more players.

### The arcade boards of 1.15.0

Sega's System 16, 18, 24, 32, X Board and Y Board, Konami's 68000 and GX400 boards, and Mitchell's board from 1.20.0, share one player:

- **Keys and pad**: those of a [CPS-1](#capcom-cps-1) game with fewer than six buttons (arrows, S/D/F then E/R/T for the buttons, Enter for Start, Shift or Back for a coin), a page in F2 for each of up to four players.
- **Test** (key 0) and **Service** (key 9) are the buttons inside the cabinet: Test opens the game's own menu, Service often moves in it. They have no pad button until you give them one. A board that reads its test switch
  at power-on wants the key held while you restart (Shift+F1).
- **DIP switches** are a page of F2, with MAME's names: Up/Down choose one, Enter or A the next setting. Most boards read them at power-on: restart with Shift+F1. The choice is kept per game;
  in a match the host's switches are everyone's.
- **Quick states**: F8, F9 and F2 › Saves, as on every machine. A state belongs to one romset and one build of its game.
- **What the cabinet keeps without power** (a battery's memory, an EEPROM, a disk's tracks) is one file a set, in `datas/saves` beside the game, written while you play and when you quit. Whether a
  game keeps its scores there is its own business.

The sections below say what is special to each board.

### Sega System 16 and System 18

Most sets play with two players, some with three or four (D. D. Crew, Michael Jackson's Moonwalker, Alien Storm, Passing Shot,
Quartet). **Laser Ghost** takes up to three guns: the mouse or pad 1 for the first, pads 2 and 3 for the others ([SEGA_SYSTEM16.md](SEGA_SYSTEM16.md#4-controls)).
Its cabinet has no Start button: a coin, then the trigger. Start follows the rule of the [Konami cabinets without one](#konami-68000); the credits it keeps are used with the trigger.

### Sega System 24

The shared arcade player's keys, as above. The left stick or the directions turn the wheel of **Hot Rod** and **Rough Racer**; Hot Rod's race starts with the
pedal. The golf games' club is a pedal, pressed for the swing ([SEGA_SYSTEM24.md](SEGA_SYSTEM24.md#4-controls)).

### Sega System 32

The keys and the pad are the shared arcade player's, those of the CPS-1 above (S/D/F are
buttons 1 to 3, E/R/T buttons 4 to 6, Enter is Start, Shift or Back a coin), with the cabinet's **Test** (key 0) and **Service** (key 9) buttons: Test
opens a game's test menu, where the settings are kept in its EEPROM.

- **Wheel games** (Slip Stream, Rad Mobile, F1 Super Lap): the left stick or the arrows steer. The right stick pushed up accelerates and pulled down
  brakes, as R2 and L2 do; by button it is the first two buttons the game does not read: 2 and 3 on Slip Stream, 3 and 4 on Rad Mobile, 4 and 5 on F1 Super Lap. Button 1 of Slip Stream
  is the two-position gear lever: each press changes the gear, and the window says « Gear: High » or « Gear: Low ».
- **SegaSonic The Hedgehog**: the left stick or the arrows roll the trackball, for up to three players. The mouse does not roll it yet.
- **Jurassic Park and Alien 3: The Gun**: mouse or pad pointer, two players. A gun game starts calibrated; its own adjustment stays in the test menu ([SYSTEM32.md](SYSTEM32.md)).

### Sega X Board

The shared arcade player's keys, as above. The left stick or the directions move the flight stick or the wheel (pulling back climbs, as on the cabinet). On a
flight cabinet the right stick's height is the throttle, which comes back to the middle speed when you let go. In a racing game R2 accelerates and L2
brakes. **Line of Fire** takes two guns ([SEGA_XBOARD.md](SEGA_XBOARD.md#4-controls)).

### Konami 68000

The keys and the pad are the shared arcade player's, those of the CPS-1 above (S/D/F are
buttons 1 to 3, Enter is Start, Shift or Back a coin), with a page for each of up to four players.

- **Cabinets without a Start button** (the four-player Teenage Mutant Ninja Turtles, Turtles in Time, Sunset Riders, Punk Shot): put a coin in, then press an attack button. Start
  works too, to join or to continue: a coin makes it ready, and once the player has joined, with Start or with button 1, and plays, it does nothing until the next coin. A choice
  the game offers after that (the field of Punk Shot) and a credit kept from before (Sunset Riders) take an attack button. Each player has his own coin. On free play Start
  works as before, until a quick state is loaded or a coin is put in: then an attack button starts the next game.
- **X-Men** has three buttons: attack, jump and the mutant power. Its self-test lasts about 18 seconds and takes no coin.
- **Run and Gun** takes no coin before its version screen has gone, about 23 seconds. It starts as a game for two; for four players set **Number of players** on the DIP switches page
  and restart with Shift+F1.
- **Settings** are on the DIP switches page for Teenage Mutant Ninja Turtles, M.I.A., Punk Shot and Lightning Fighters, and in the game's own test menu (key 0, then key 9 and the stick) for those that keep them in their EEPROM: Thunder Cross II, Bells &
  Whistles, Sunset Riders, Turtles in Time, X-Men and Run and Gun.

### Konami GX400

The same keys. TwinBee, Gradius, Galactic Warriors and Red Fighter first show their « WARMING UP NOW » screen and count down
for about 20 seconds, as the board did: it is the game's own, and the coin counts after it.

- **Konami GT and Red Fighter**: the left stick or the arrows turn the wheel, button 1 accelerates, button 2 brakes. On Konami GT button 3 is the gear lever: each press changes the gear, and the
  window says which one.
- **Hyper Crash**: the left stick or the arrows steer, the right stick pushed up or button 1 accelerates, buttons 2 and 3 are the cabinet's own. Leave its « Cabinet » switch on WEC Le Mans 24: the two Konami GT cabinets
  of that switch have a wheel that this machine does not drive.
- **City Bomber** is played with the joystick and three buttons. Leave its « Device Type » switch on Joystick: nothing turns the wheel here.

### Mitchell

The shared arcade player's keys, as above; these games have no DIP switches: their settings are in the game's own test menu (key 0), and the board keeps them.

- **One coin slot**, player 1's, as on the board: player 2's coin key does nothing. Player 1 inserts the coins for both, then each player presses their own Start. Two sets of Block Block, `block` and `blockr1`, have a slot for each player.
- **Pang and Super Pang**: the directions and button 1 to fire.
- **Quiz games**: the four answers are buttons 1 to 4. Quiz Tonosama no Yabou and Quiz Sangokushi pass their operator's menu by themselves at the start; key 0 brings it back.
- **Block Block**: some sets are played with a joystick, others with the cabinet's dial (`blockr2`, `blockj`, `blockbl`): left and right turn it, and so does the left stick; the mouse does not. On those three the first coin counts after the
  warning screen, about 15 seconds after the start.

### Sega Y Board

As on the X Board. **Rail Chase** takes two guns. **Power Drift**'s gear lever stays where you put it: each press of Button 3 moves it, and the window says
« Gear: High » or « Gear: Low » ([SEGA_YBOARD.md](SEGA_YBOARD.md#4-controls)).

### PC Engine

Arrows move; **D** is button I, **S** is button II, **Enter** is Run and **Shift** is Select. Player 2 uses the numeric
keypad (9 and 8 for I and II, Enter for Run, 0 for Select). On a controller, B is I, A is II, Start is Run and Back is
Select. Games that use the six-button pad (the Street Fighter II board) read **F / E / R / T** as III to VI (controller: X, Y
and the two shoulder buttons). Most games pause on Run, so the first press of a new game may be a pause. F8/F9 quick states,
F6 autofire and the F2 pages work as on the other machines. A converted game takes two players, and
up to four on the games known to read the multitap (Bomberman '93 today). The console's multitap takes five; the fifth player is never offered.

### PC Engine CD

The controls are the PC Engine's (same keys, same pad). The System Card waits for **Run** at its start screen before it starts the disc, and Run pauses in most games; a game that
reads the six-button pad is built with two buttons today.

### Game Boy Advance

One player, ten buttons. Arrows move; **D** is A, **S** is B, **E** is L, **R** is R, **Enter** is Start and **Shift** is Select. On a controller,
B is A, A is B, the shoulder buttons are L and R, Start is Start and Back is Select, and the D-pad moves. Every key can be changed in F2
(see the common rules above); there is no player 2. The quick states (F8/F9), autofire (F6), the F2 pages, the speed and sound controls
below and the two shortcuts F1 and Shift+F1 are the common ones of the host kit, not repeated here. The cartridge save (SRAM, Flash or
EEPROM) is kept in `datas/saves` and written when it changes and at exit. F1 lists these keys.

### Game Boy Color

One player, with the Game Boy's keys and pad: arrows move, **S/D** are A/B, **Enter** is
cartridge Start and either **Shift** is cartridge Select; P pauses; F6 autofire, F8 and F9 quick states, the F2 pages and the
speed and sound controls are the common ones. There is no palette choice: a Color game uses its own colours, F5 only shows a
notice saying so, and the options page has no palette row. A rumble cartridge does not make the pad vibrate
([GAME_BOY_COLOR.md](GAME_BOY_COLOR.md)).

### MSX and MSX2

The MSX1 and MSX2 profiles share these controls. The MSX2 picture is 544 x 228.

Joystick 1 is on the **arrow keys**, which also press the MSX cursor keys. Trigger A is **D** (it also presses the SPACE key) and trigger B is **S**.
**Start** (Enter, pad Start) presses the MSX SPACE key and **Select** (right Shift, pad Back) presses the MSX **F1**; on a controller, the D-pad moves and A and
B are the triggers. **Ctrl+Alt+K** hands the whole keyboard to the MSX (the same switch as on the other computers). F1 to F5 are the MSX's own keys, and the host's
shortcuts are under Ctrl (Ctrl+F1 help, and so on; [Computer function keys](#computer-function-keys-the-computers)). The F2 pages (also on F12), autofire (Ctrl+F6) and the
speed and sound controls are the common ones. **Sprite flicker reduction** (off by default, picture only) is a row of
the F2 options page, not F5: Ctrl+F5 held stays fast loading, as on the other computers. Ctrl+F8 saves a quick state and Ctrl+F9 loads it, refused when the cartridge, the BIOS, the options or the build differ. See
[MSX.md](MSX.md#4-controls).

### SG-1000

The pad is the console's own: the D-pad and
buttons 1 and 2, on two pads, and **Pause**, the console's NMI. Player 1: the arrow keys, **S** is button 1, **D** is button 2 and **Enter** is Pause;
player 2: the numeric keypad (5, 2, 1, 3 move, 8 and 9 are the buttons, 7 is Pause). On a controller, the D-pad moves, A is button 1, B is button 2 and
Start is Pause. Pause raises the console's NMI once: the game's own pause routine runs, the kit's Pause menu is not used. Every key can be changed in F2
(see the common rules above); F6 autofire, F8 and F9 quick states, the F2 pages and the speed and sound controls are the common ones
([SG1000.md](SG1000.md#4-controls)). **F5** is sprite flicker reduction, as on the Master System (below).

### ColecoVision

The stick is on the
arrow keys, the two fire buttons on **D** and **S**, the keypad's digits on the top-row and numeric-pad digit keys, `*` and `#` on the `[` and `]` keys (and the
numeric pad's `*` and `/`); on a gamepad, the D-pad moves, A and B are the fire buttons, and Y opens a short on-screen keypad (the D-pad moves on it, A presses a key, B or Y
closes it; the game keeps running). Player 2 plays on I J K L, U (fire 1) and O (fire 2), with the numeric pad's digits for the keypad. The console has no Pause button. Every key can
be changed in F2; F6 autofire never pulses a keypad key, F8 and F9 are quick states, and the F2 pages, the speed and the sound controls are the common ones.
**F5** is sprite flicker reduction, as on the Master System (below). See [COLECOVISION.md](COLECOVISION.md#3-how-it-works).

### LCD handhelds (Game & Watch)

These games have keys of their own, not the table above: the mouse presses the drawn buttons, F1 shows the keys, right click opens the menu. There is no F3 look, no quick save
and no full screen. All of it is in [GAME_AND_WATCH.md](GAME_AND_WATCH.md#the-game).

## In a multiplayer match

The keys change meaning in a match ([MULTIPLAYER.md](MULTIPLAYER.md)): **F8** and **F9** save and load the match for
everyone, and **Shift+F1** restarts it for everyone, from the host only (a guest is told so). The pause and the F1 / F2
menus pause everyone. **Y**, or **R3 + Select** on the gamepad, opens the chat. The speed keys (Tab, the Max speed key),
fast loading, changing a disc and the settings the host sets are refused with a short line. A computer's keyboard and
mouse do not reach the game.

## Speed and sound

Since 1.6.3 every machine has the speed and sound controls that only the Game Boy player had before 1.6.3 (the keys are
the Game Boy's own):

- **Tab, held**, or the **right trigger** of player 1's controller (since 1.6.9; any player's before): fast-forward at 250% of the
  machine's speed. It lasts as long as the key is down.
- **` (the backquote key, left of 1 on a US keyboard, below Esc on many others)**, or the **left trigger** of player 1's controller: toggles the maximum
  speed, 500%, until pressed again (shown in the options page and by a short notice). If both are active the maximum speed wins.
- **M**: mutes and unmutes the sound (a short notice); the choice is kept for this machine.
- **Backspace, held**: rewinds, where F2 › Options › **Rewind** is on (off by default; 30 s or 1 min). The row is there on the NES, the Super Nintendo, the Mega Drive, the
  PC Engine, the CPS-1 and the CPS-2, and reads « Not with this game » for a game that writes its save memory all the time. A pad combination can do it too
  (the « Rewind » row of player 1's gamepad page, no button by default). It goes back no further than the game's own last save, and never in a
  multiplayer match. Pressed while it is off, it says so and where to turn it on.
- **On a computer** (X68000, Amiga, Atari ST, MSX, Amstrad CPC, Commodore 64) these keys are under Ctrl in play, as the function keys are:
  **Ctrl+M** mutes, **Ctrl+`** toggles the maximum speed, **Ctrl+Tab** held fast-forwards, **Ctrl+Backspace** held rewinds where
  Rewind is on. On the **ZX Spectrum**, whose Ctrl is SYMBOL SHIFT (and Right Ctrl the Fire), they are **Ctrl+Alt+S** (sound),
  **Ctrl+Alt+`**, **Ctrl+Alt+T** held (turbo) and **Ctrl+Alt+R** held (Ctrl+Alt+M still releases the mouse, Ctrl+Alt+F still
  turns rapid fire on and off). The bare keys are the computer's own (with the game's controls on
  the keyboard, every key no control takes reaches it). In the menus the bare M and backquote work too.
- Options page of F2: **Volume** (0 to 200%, steps of 10, 100% leaves the sound as the machine made it), **M Sound** (ON, OFF
  when muted), **Output device** (the system default, then each output device SDL lists; the sound moves to the new device at
  once) and **` Max speed**.

Only the pacing changes: the machine runs the same frames in the same order, faster, and the sound is dropped while the speed is
not 100% (as the Game Boy player did; mute and volume only touch what reaches the device, never the machine's sound).
Autofire counts guest frames, quick states are taken at the same safe boundary, and a menu stops the machine whatever the speed.
A key you have bound to a control of the game keeps that control: Tab, ` and M then do nothing as shortcuts. They are meant for the
keys' default roles; no default control uses them. On the **X68000** they work in game-shortcut mode (the default); in full guest
typing (Ctrl+Alt+K) the keyboard belongs to the computer, and the options page still has the rows. The X68000's own **F5** (fast
loading, held; unthrottled and silent) is unchanged. On the F1 page Tab turns the menu's pages.
The preferences are `audio_volume`, `audio_muted` and `audio_device` under `[<Console>.Options]` of `datas/Retro-Recomp.ini`.

## Pad buttons by place

A game's default buttons stand by their place on the pad, not by the letter printed on it (1.20.0), as on the console's own pad or the arcade's panel, whether yours is an Xbox, a
PlayStation or a Nintendo pad:

| Machine | Left | Bottom | Right | Top | L1 | R1 |
|---|---|---|---|---|---|---|
| Super Nintendo | Y | B | A | X | L | R |
| NES | | B | A | | | |
| Mega Drive, Mega-CD, 32X | A | B | C | Y | X | Z |
| Saturn (L and R on the triggers) | A | B | C | Y | X | Z |
| CPS-1 and CPS-2, games with six buttons | light punch | light kick | medium kick | medium punch | heavy punch | heavy kick |
| CD32 | green | red | blue | yellow | reverse | forward |

- **A Nintendo pad**, or one with Nintendo's letters (many 8BitDo pads): the same places as any other pad, on every machine. F2 shows the letter
  printed on your pad. In the menus A still accepts and B still goes back, as printed. A pad whose buttons are not in a diamond (the Nintendo 64's,
  the Mega Drive's, 8BitDo's M30) stays as it was.
- **A PlayStation pad**: the menus, the gamepad page and the notices show its signs (cross, circle, square, triangle).
- **Buttons you chose in F2 do not move**, on any pad: once you have bound one of these buttons on a player's page, the whole page is yours.
- **To have the new places on a page you had changed:** F2, that player's gamepad page, **Restore defaults** (the last row).
- **To go back to the former ones:** on the same page, choose a button of the game and press the one you want, then the next.
- The pad drawn on a phone's screen shows its own letters and works as before.

## Sticks, vibration, graphics and discs

Since 1.7.0 the games can have analog sticks, rumble, a 3D renderer or several discs. Each row below shows on the machines that use it, the PlayStation and the Nintendo 64
first:

- **Analog sticks**: the sticks go to the game as sticks, so the left stick no longer moves the four directions (the d-pad
  still does). Each player's gamepad page of F2 ends with a **Stick dead zone** row: Enter steps it by 5% up to 30%, Delete
  gives the default back: 0% (the raw stick) on the consoles and computers, 15% on an arcade board with a wheel, a flight stick or another analogue control. Kept as `deadzone` in `[<Console>.Gamepad.PlayerN]`.
- **More controls**: a pad of up to twenty controls (eighteen on a PlayStation). A control page of F2 then shows fourteen rows at
  a time and scrolls with Up/Down (small arrows at the right edge say more rows lie above or below). Where the machine's pad has
  L2 and R2, the triggers of the controller can be those buttons (bindable in F2 by pulling them; the machine's defaults may put
  them there). Only a trigger that is **bound** to a control of player 1 stops being the fast-forward or maximum-speed control;
  an unbound trigger keeps it, and Tab and the backquote key always do.
- **More options**: F2's options are one list in three parts ([below](#f2-settings-pages)); it shows thirteen lines at a time and scrolls the same way.
- **Filter in the Graphics part**: sharp pixels, light and strong scanlines, and the CRT looks. Scale2x and xBR smooth are pixel-art
  filters and are not offered on a 3D machine (since 1.11.1; a saved one reads as sharp pixels). Scanlines need a window at
  least twice as tall as the picture's rows and a picture of 300 lines or fewer (since 1.11.1, every machine: a 480-line
  picture has no dark lines); otherwise the Filter row says "(not at this size)" and the picture is shown without the filter.
- **Vibration**: a row **Vibration: ON/OFF** of the options page, on by default, the same setting for every such machine
  (`[Manettes] rumble`).
- **Pad light** (1.15.0, every machine): the light of a DualShock 4 or a DualSense, **Dim orange** (the default), **Off** or
  **Leave as it is**, one choice for every game of the folder (`[Manettes] pad_light`); the converter's Options set it for the
  front-end and its games. The colour stays once the game closes (the pad keeps it until it is switched off or another program
  sets its own). Over Bluetooth it turns on the pad's full mode, as the gyro does; a pad behind Steam Input keeps Steam's colour
  ([HOST_KIT D61](HOST_KIT.md#d61)).
- **The Graphics part of the options** (F2, Options; a page of its own before 1.15.0, which F3 opened until 1.15: F3 now walks the looks here too, as on every machine).
  One row per option of the machine's renderer (internal resolution and the like; Enter/A the next value, - the one before), the **Filter** row (above), then **Curved screen**, **CRT style** and **CRT mask**, greyed while the filter is not a CRT look ([VIDEO](VIDEO.md#crt-and-lcd-looks)),
  the **CRT picture** row (since 1.11.1: **Internal resolution**, the default, keeps the picture as drawn at 2x, 4x or 8x under
  the CRT look; **Console resolution** reduces it to the machine's lines first, a television picture), and **Restore graphics
  defaults**.
  Esc, B or F3 closes it; the game waits meanwhile. Kept under `[<Console>.Video]`.
- **Change disc**: a control of the F2 pages like the others (its default key is the machine's); in play it takes the next
  disc, after the last the first, and shows "Disc 2/3".

## Sync to display (1.7.7)

A row of the options page on every machine, kept for each machine (`[<Console>.Video] sync`):

- **Auto** (the default): the game measures your screen's refresh when it opens. When its own rate is within 1 % of it (most
  machines on a 60 Hz screen: 59.92 Hz, 60.10 Hz), it is **locked** to the screen: each of its frames is shown for exactly one
  refresh, with no periodic hitch. It then runs at the screen's rate, 60.00 Hz instead of 59.92 (0.13 % faster), and its sound
  is resampled by the same fraction so it stays in step. Otherwise (a 144 Hz screen, a 50 Hz PAL game on a 60 Hz screen) it
  runs on its own clock as before 1.7.7. The row shows **Auto (locked)** or **Auto (free)**.
- **Locked**: the same, up to 3 % (the Neo Geo's 59.19 Hz on a 60 Hz screen).
- **Free**: the game's own clock, vsync off (on Linux too).
- **Variable refresh**: for a FreeSync, G-Sync or HDMI VRR screen. The game runs on its own clock and the screen refreshes when
  each frame arrives, at the game's own rate, PAL games included. On Windows it takes effect at the next start; play in
  fullscreen (F4) unless Windows' variable refresh for windowed games is on. Whether the screen really follows depends on the
  monitor, the graphics driver and, on Linux, the desktop: the game cannot detect it, so Auto never picks it.

A notice says what the row decided ("Locked: 60.00 Hz, game 59.92 Hz (+0.13 %)"). The menus, pause, fast forward and the
other speeds are never locked. None of this is a latency figure: physical latency is not measured.

## F2 settings pages

F2 gathers every setting in one place, on every machine. It opens a **menu of tiles**, on the first one: the arrows (or the D-pad) choose a tile, **Enter**
(or A) opens it, **Esc** (or B) comes back to the tiles and then to the game, and F2 closes everything at once. The tiles, in this order (1.15.0):

- **Controls**, a second set of tiles: each player's **keyboard** then **gamepad** page; the **Wheel and pedals** page where a wheel makes sense
  ([below](#wheels-and-pedals)); in a gun game, the **gun page** (Light Phaser, Zapper, Menacer, Justifier, GunCon, Super Scope, Virtua Gun or an arcade gun): cross, dot or hidden, size,
  colour, the shot's flash, Super Scope turbo, the pad's aim and buttons, the border of a real gun with a camera ([Real light guns](#real-light-guns)), a pad's gyro and
  touchpad ([below](#a-pads-gyro-and-touchpad)). A game with a mouse has a page **Pointer** instead, with the gyro and touchpad rows, when player 1's pad has one of them. Player 1's
  pages end with the combinations: Quit, Restart and the others.
- **Display**: each press goes to the next window or full-screen mode, as F4 does; Space, or the pad's X, opens **Fit the picture** there (its line under the tiles says so), and Esc or B comes back.
- **Options**: one list in three parts. **Graphics**: the F3 look and its style, the display mode, Real full screen, Fit the picture, the picture's shape (square pixels, or as wide as on a television: NES, Super Nintendo, Master System, Mega Drive, Mega-CD and 32X), the screen format, Sync to display,
  a machine's own picture rows. **Misc**: « Settings » (below), the language, autofire, a machine's own rows, vibration, the sound (on or off, volume, filter, output device), a
  computer's function keys, the pad's light, the start-up reminders, Resume last session, Rewind. **Optimisations**: Precision mode, the processor's speed or the
  Neo Geo's enhanced mode where they exist, Max speed and the fallback recording. Enter or A on a row that names a function key does exactly what that key does; the keys keep
  working outside the menu.
- The **machine's own page**: the DIP switches of an arcade board.
- **Saves**: the quick save and ten slots, each with the picture of the moment it was saved. Left/Right choose one; Enter or A loads it, or saves in an empty slot; S or X saves;
  Delete or Y deletes; Up reaches **Undo** and **Redo**, which go back up to sixteen steps while the game runs. Not in a match, nor on a Master System or Game Gear game
  made with the « Functions » core, which keeps no state ([GAME_STATES.md](GAME_STATES.md#storage-and-compatibility)).
- In a multiplayer match: **Chat**, and the tiles that pass or share the controller.
- **Restart the game** (in a match, the host's only), **Help** (the page of F1), then **Quit the game**, always last.

Inside a page, Left/Right, Tab/Shift+Tab and LB/RB go to the next page and wrap around: the players' pages, the wheel, the machine's pages (the gun's first, then the DIP
switches), the options, then F1's help page (Left/Right turn the pages there too; its section tabs light up as it scrolls). Small squares at the top right show how many pages there are: those up to the current page are filled, the
current one brightest. Up/Down choose a row; Enter/A binds a control or changes
a value (+ next, - previous on gun and option rows). A held arrow, D-pad direction or left stick repeats, in every menu. Moving between control
pages keeps the selected row. A control page shows fourteen rows at once; a
longer one (a PlayStation's or a Nintendo 64's gamepad page) scrolls with the
selected row, a small arrow saying that more lies above or below.
The game stays paused while F2 is open.

**Settings: Shared / This game** (the first row of Misc, 1.15.0; not in a match). **Shared**: the game uses the settings of all the games of its machine. **This game**: it has
settings of its own, a copy of the shared ones the first time, and what you change in the game's menus then changes this game only. It is the same choice as « Custom settings »
in the converter's list ([HOST_KIT D36](HOST_KIT.md#d36)).

**Clearing and restoring (1.7.6).** On any control page of any machine, Delete
or Backspace (the pad's X) clears the selected binding or combination without
waiting for a new one: the row shows "-" (or "Unassigned") and stays empty at
the next start. X is the pad's button for "clear" on every F2 row (the gamepad
choice, the dead zone) and never moves or confirms anything, so browsing with
the D-pad, A and B cannot clear by accident. Each control page ends with
**Restore defaults**: Enter (or A) gives that page's keys or buttons back as a
first start gives them (a default another control holds swaps with it, as F2
does), on player 1's pages the combinations of that page too, and on a gamepad
page the stick dead zone; the gamepad choice stays. A row a machine drives from
a stick (the Nintendo 64's Stick rows: "Left stick") keeps that stick; a button
bound there is a second way to push it ("X / Left stick"), and clearing it
leaves the stick alone.

The former gun shortcuts are gone: F10 and G on
the Master System, F5 on Mega Drive and SNES gun games.

### Screenshots

**F10** in play writes the picture to a PNG file in the **Retro-Recomp** folder of the system's Pictures folder (Windows: Pictures; Linux:
the desktop's own setting, else `~/Pictures`; the home folder itself when the desktop is set to have no Pictures folder), named after the game and the time; a short notice says so. The **Screenshot** rows of
player 1's keyboard and gamepad pages (F2) move it, clear it (Delete) or give it a gamepad button: a press, not a hold; no gamepad
button by default. F1 to F9, F11, F12, Tab and the backquote are refused there: Retro-Recomp uses them. A player whose Quit or Restart
combination already has F10 keeps it: Screenshot then starts without a key.

- The file holds the game's picture as it is on the screen, at that size, with the F3 look. What is drawn over it is left out: menu, notice, crosshair, a gun's border; and so
  are the black bands beside it. If the screen cannot be read, the machine's own picture is saved instead, without the look ([HOST_KIT D43](HOST_KIT.md#d43)).
- It does nothing under a menu. The game does not wait: the file is written by a thread of its own.
- On a computer (F1-F10 are the computer's), F10 is the computer's and **Ctrl+F10** is the
  screenshot; any other key chosen for it is the computer's while the full guest typing is on.

### Wheels and pedals

A wheel set up in one game is known by the games of every other machine of the same folder, when Retro-Recomp starts them; a machine where you set it up
again keeps its own.

The tile shows in an arcade game driven with a wheel, and on the Mega Drive, the Super Nintendo, the PlayStation and the Nintendo 64 while a steering wheel is plugged in
(or was set up before). F2 › **Controls** › **Wheel and pedals** sets up any steering wheel Windows or Linux sees as a joystick, and turns a gamepad's triggers into
pedals. Choose **Set up**, then follow the four steps; Enter, or any button of the wheel or the pad, goes to the next one:

1. wheel straight, pedals free;
2. turn right to the full lock you want, and hold. Stop where your arms like it: 135 degrees makes a 900-degree wheel feel like a cabinet's;
3. press the accelerator fully, and hold;
4. press the brake fully, and hold.

A control you do not move is left out: with a gamepad, leave the wheel out and pull R2 and L2. The wheel then belongs to that player
(the **Gamepad** row), its buttons (the first twelve) are bound in F2 like a pad's, Start included: none of them is
Start, Select, L3, R3 or Guide of its own, so that no button of the wheel quits or restarts by chance. The bars at the bottom of the page show what the game gets. The
other rows: **The wheel is straight now** (centre), sensitivity, dead zone, how it steers a game made for a d-pad (**Pulses**: a small
turn stays small; **Threshold**: all or nothing), the buttons the pedals press, or the right stick on the PlayStation, and
**Forget this set-up**. The set-up is kept for that device beside the games of the same machine.

- The wheel steers in proportion on the Nintendo 64, on a PlayStation pad in analogue mode and on the arcade cabinets with a wheel.
- In an arcade game with pedals, a pad needs no set-up: R2 accelerates and L2 brakes, in proportion; the right stick, up and down, works too.
- A trigger used as a pedal no longer speeds the game up (Fast forward, Max speed).
- Two pedals that the driver puts on one axis cancel out when both are pressed: choose « separate pedals » in the wheel's software if it offers it.
- The wheel's rotation and its force belong to its driver. Games do not drive its force feedback.
- Nobody has tried a real wheel yet: tell us how yours behaves.

### Real light guns

A light gun that acts as a mouse (OpenFIRE, GUN4IR, Sinden with its own software) aims the games that have a gun page. Nobody has tried one
with this version yet. Its trigger is the left button; the right, middle and side buttons are in the table of each machine's page.

- **Crosshair:** the first row of the gun page: **Cross**, **Dot** or **Hidden** (a real gun needs none, and some games draw their own).
- **Shot flash** (1.15.0): most gun games flash the screen white or black at each shot, that is how they see where the gun points. **Hidden**, the
  default, keeps the flash for the game and shows you the picture before it; **Shown** gives it back, for a real gun that reads a tube television.
  Details: [HOST_KIT D64](HOST_KIT.md#d64).
- **Border:** a gun with a camera needs a frame around the screen. **Border** (Off, Thin, Medium, Wide) and **Border color** (white, red, green,
  blue) are rows of the gun page. It shows in fullscreen only, at the edges of the screen, and the game is drawn inside it. Switch off the
  border of the gun's own software then. Once set, it shows whatever aims, a gun, a mouse or a gamepad.
- **One gun and a mouse:** both move the same cursor, so the one that moved last aims. A gun with a camera reports all the time, so it wins over a mouse at rest.
- **Two guns:** pull the trigger of the first gun in the game, then of the second. Each aims where it points when the system sees two
  absolute mice (Windows, or Linux in an X11 session). **Mice** on the same page swaps them or forgets them.
- **Player 2's Start without a pad** (1.20.0), with a second mouse or a second gun: player 2's Start key, keypad 7 on the Mega Drive, the Mega-CD and the Super Nintendo; F2 › **Controls** › player 2's keyboard moves it.
- **Recoil** is the gun's own: nothing is sent to it.
- **A plain mouse** plays every gun game ([HOST_KIT D49](HOST_KIT.md#d49)): left is the trigger, right the gun's second button, and a turn of the **wheel** is the
  shot off the screen, the reload of most gun games (the side button does it too).

### A pad's gyro and touchpad

A pad with a gyro (DualShock 4, DualSense, and any pad SDL gives a gyro) aims a gun by turning it, and moves the mouse of the Amiga, the Atari
ST, the X68000 and the CD-i (the dial of the CPS-2 boards, left and right). Its rows are at the end of the gun page, and on a page **Pointer** in a
game with a mouse ([HOST_KIT D47](HOST_KIT.md#d47)). Nobody has tried a real pad with this version yet: the speeds are guesses.

- **Gyro sensitivity** (Off, 1 to 10; Off): turn the pad left and right or tilt it to a side to move across, tilt it up and down to move down. A higher
  value needs less tilt: at 5, 15 degrees cross the picture's height, and a degree moves as far across as down on the screen, on every machine and
  screen. The crosshair glides between the machine's pixels; the game still gets whole pixels. It adds to the stick: the gyro for the fine aim, the
  stick for the long way; the precision button slows both. **Gyro while** keeps it to a held button (let go, the crosshair stays: that is how to re-aim).
  **Gyro vertical** inverts the tilt. **Recentre** (guns) gives a button that puts the crosshair in the middle. Put the pad down a second: it
  calibrates itself (a gyro drifts a little). In a game whose gun is an option, turning the gyro on turns the pad's aim on; turning it off gives it back.
- **Touchpad sensitivity** (Off, 1 to 10; 5): slide a finger to move, as on a laptop; a higher value needs a shorter swipe (at 5, four fifths of the
  touchpad cross a 4:3 picture). Its movement is spread evenly over two frames (half a frame later), the touchpad scanning at its own rate. Press the
  pad to click: one finger is the left button (a gun's trigger), two fingers the right one. A touchpad button bound to one of the game's controls stays that control.
- **Bluetooth:** a DualShock 4 or a DualSense shows neither until it is put in its full mode, which the game does only once you turn one of the rows on.
  Other programs that read the pad through DirectInput then lose it until it reconnects. By cable there is no such limit. A pad behind Steam Input or
  DS4Windows looks like an Xbox pad: no gyro, no touchpad, no row. The row's short help says « Bluetooth: turns on full mode », then « DirectInput
  loses the pad until reconnect ».
- **Pads tried by a hand:** Arthur's DualShock 4 (7 December 2026, Shooting Gallery): touchpad and gyro aim; the speeds, the gyro's hops and the tilt
  across were tuned from his tries.

### Computer function keys (the computers)

On the computers (the Amiga, the Atari ST, the Amstrad CPC, the MSX and the X68000) **F1 to F10 are the computer's own**
(Arthur, 6 December 2026, after a request on Discord: many computer games use them, Pinball Dreams picks its table with F1 to F4), and every
Retro-Recomp shortcut is under **Ctrl**: Ctrl+F1 help, Ctrl+F2 the controls and options, Ctrl+F3 the filter or the graphics page, Ctrl+F4 the
display mode, Ctrl+F5 fast loading (held), Ctrl+F6 autofire, Ctrl+F7 the language, Ctrl+F8 and Ctrl+F9 quick save and load, Ctrl+Shift+F1 restart,
Ctrl+F12 the fallback hints. **F12 also opens the menu** (and closes it), as Ctrl+F2 does; **F11 pauses**, and a function key does what it does
for Retro-Recomp while a menu is open. The consoles and the arcade boards are unchanged (F1, F2, F8...). **Ctrl+Alt+K** still gives the whole
keyboard to the computer, **Ctrl+Alt+M** lets the mouse go, **Ctrl+Alt+Enter** changes the display mode, **Ctrl+Alt+H** opens the help, **Ctrl+Alt+O** the options and **Ctrl+Alt+Q** quits; on the X68000 and the Atari ST, **Ctrl+Alt+Page Up**
and **Page Down** change the disk. The help page (Ctrl+F1) lists them, under the computer's name. The Amiga's HELP key stays on Insert. Only the keys a computer really has go to it: the CPC's F1 to F9 and F10 press its
f1 to f9 and f0, the MSX's F1 to F5 its own and F6 to F10 its Shift+F1 to Shift+F5, and **the ZX Spectrum, which has none, keeps every function
key for Retro-Recomp** (F1 help, F2 menu, F8/F9 states...). A shortcut under Ctrl keeps its Ctrl: the computer's own Ctrl key (SYMBOL SHIFT on the
Spectrum, CTRL on the MSX) is not pressed while a Retro-Recomp shortcut is held, and an F key taken by the host stays the host's until you let it go.

The options page has a row **F1-F10 keys: X68000 / Retro-Recomp** (the computer's name), on the computer by default and saved as
`fkeys_machine` in the machine's `[<Machine>.Options]` section of `datas/Retro-Recomp.ini`; set to Retro-Recomp, the keys are the former ones
(F1 help, F2 menu...) and F12 is the fallback hints again. A player who had chosen Retro-Recomp's keys on the X68000 keeps that choice.
The start-up reminder and the help page name the keys that apply. Ctrl+F1-F12 also work in full guest typing (Ctrl+Alt+K).

### Keyboard games on a computer

A game played at the keyboard needs its keys, while the keys bound to the pad would press the joystick at the same time. The
options page of F2 has a row **Keyboard (Ctrl+Alt+K): game controls / computer only**, the same switch as Ctrl+Alt+K. On
"computer only" the whole keyboard goes to the computer, the keys bound to the pad stop, and a real gamepad plays the joystick
(a notice says when none is connected); Ctrl+Alt chords and Ctrl+F1–F12 keep working, so the player can always switch back.
The choice is kept per game, in the game's own `player.cfg`; each game starts with the game controls.

### A key of the computer on the pad

On the ZX Spectrum, Amstrad CPC, MSX, Amiga, Atari ST and Sharp X68000, the gamepad page of F2 (Controls) has one more column: what each control presses. It is the
joystick, or the key the joystick interface stands for on a Spectrum, until you choose a key of the machine:

1. Select the control (Left, for instance) and press **K**, or **Y** on the pad.
2. Press the key on your keyboard; or, with the pad alone, walk the machine's keyboard with the D-pad and press **A**. **B** or Escape goes back. The first cell gives the joystick back.

So a game played with Q A O P and SPACE is played with the pad. The directions and the buttons can all hold a key, and so can Start and Select. Six more controls, **Key 1** to **Key 6**,
wait for the other keys of a game (P to pause, 1 to start): they are on X, Y, L1 and R1 of the pad, the last two on no button, and press nothing until you give them a key. A
button or a combination you had already chosen keeps its button: the Key row that would have used it has none.

A control with a key no longer presses the joystick. The keys work whatever **Ctrl+Alt+K** says. They are kept for each game, in `pad-keys.cfg` beside the game's `player.cfg`, for each player;
**Restore defaults** on the page removes them. The machine's own ESC can be given too (two presses break a BASIC program on a CPC). On a CPC, the keys 6 5 R T G F share the second
joystick's line, as on the machine.

In a multiplayer match everyone plays with the host's keys, for player 1 and for player 2; each player keeps their own buttons. The keys cannot be changed during the match.

### The pointer of a CD-i

The only controller of a Philips CD-i player is a pointing device with two buttons. The mouse is captured while the game plays (its left and right
buttons are buttons 1 and 2; a click of the middle button releases it, a left click takes it back). The arrows, a pad's directions and its left stick move the
same pointer (a direction as fast as the stick pushed to the end); S and D, or A and B of a pad, are buttons 1 and 2. The player's own menu comes first: press
PLAY CD-I.

### Commodore 64

In play, **player 1's joystick is in control port 2** (where the games for one player
read it) and player 2's in port 1; **Ctrl+Alt+J** swaps them, kept per game (the row **Swap ports** of the combinations: a button of the pad can do it too, [below](#one-key-for-the-pad-or-the-mouse)). The pad's A is the fire button; **Ctrl+Alt+K** sends every key to the machine.
The keyboard is read by position: **Escape** is RUN/STOP, **Tab** CTRL, the left **Ctrl** (and left Alt) the Commodore key, **Page Up** RESTORE, **F1 to F8** the
machine's f1 to f8 (an even one is SHIFT with the key before it), and the cursor keys are its two cursor keys. **Ctrl+Alt+Page Up / Page Down** change the disk of the set, the
blank save disk last; a game on several disks says so at start, and the help lists both keys first. As on the other computers, the common shortcuts are under Ctrl: **Ctrl+M**, **Ctrl+`**, **Ctrl+Tab** held, **Ctrl+Backspace** held.
While the first program loads (a minute or more on the real drive) the player fast-forwards by itself; any input stops it for a moment.

### The mouse of a computer

On the Amiga, player 2's gamepad page starts with a **Mouse port** row (1.7.5): Auto (the device used last), Mouse or Pad 2;
Enter or A changes it, and its icon shows what is plugged in the port now.

On the Atari ST and the Amiga, player 1's gamepad page starts with an **Acts as** row (1.20.0): Joystick, or Mouse for a game that reads the
mouse only, or **Both** at once (1.20.0; never at first: many two-player games read the mouse's port as the second joystick, so the pad would press for player 2 as well, until a second pad has played). As the mouse, the left stick and the directions move the pointer, Button A is the left click, Button B the right click and Start
the Return key. It is kept per game; Captain Blood on the Atari ST starts on Mouse, every other game on Joystick. On the Amiga, choosing Mouse puts **Mouse port** back to Auto when it was on Pad 2, and a CD32 install
has no such row. The two consoles with a disc drive have it, with a third value, **Both** ([below](#the-amiga-cd32-and-the-cdtv)): as the mouse, a CD32's pad keeps Play and its four other buttons.

### One key for the pad or the mouse

**Ctrl+Alt+J** changes **Acts as** at once, in play (since 1.20.0): on the Amiga 500 and 1200 and the Atari ST the pad is the joystick, then the mouse (**Both** is chosen on the row); on the CD32 and the CDTV it is both, the
joystick, then the mouse. A plate says it (« Pad: mouse »), and it is kept per game like the row, which shows the key. On the Commodore 64 the same key swaps the two joystick ports.

It is a row of player 1's combinations in F2, **Pad or mouse** (**Swap ports** on the Commodore 64), the last one. Its keys can be moved or cleared there, always with Ctrl or Alt, and the gamepad page gives it a
button or a combination of the pad, which has none at first. In a multiplayer match everyone's pad is their own; a guest who has a controller port of their own plays it as a joystick, and the key says so.

On the computers (Sharp X68000 and Commodore Amiga), a click in the window captures the mouse and a mouse game
captures it at launch. **Ctrl+Alt+M** or, since 1.7.0, a **press of the middle button** (the wheel) releases it: neither
machine's mouse had a middle button, so the game never needs it. Losing the window's focus releases it too.

### The Amiga's second joystick (1.7.5)

On a real Amiga a two-player game (Lotus 2's split screen, Speedball 2) takes the mouse out of port 1 and a second joystick in. Here
player 2's pad does it: as soon as it is used, port 1 holds the joystick, and a motion or a click of the mouse gives the port back to the
mouse; a plate says which device the port holds. **Mouse port**, on player 2's pad page, keeps the port on one device for a game that
needs it (Auto, Mouse or Pad 2, kept per game). Player 2's keys and buttons are set on player 2's own pages, as on the other machines.

### The Amiga CD32 and the CDTV

They were sold without a keyboard, so since 1.20.0 Retro-Recomp's keys are direct there, as on a console: F1 help, F2 menu, F3 picture, F5 held for fast loading, F8 and F9 the quick
states, M the sound, Tab held for fast forward. A game that wants the Amiga's function keys gets them with **Ctrl+F1 to Ctrl+F10** (F4 with Ctrl+Shift+F4, since Ctrl+F4 frames the picture on every
console). **Ctrl+Alt+K** gives the whole keyboard to the game: F1 to F10, M and Tab are then the Amiga's and Retro-Recomp's keys are under Ctrl, as on the Amiga 500, until the same keys give it back.

**A game made for the mouse** is played with the pad from its first second. On the CDTV the pad is the joystick and the mouse at once, as its remote control is either; on a disc that hears the mouse only it is
the mouse, and on one that the mouse stops it is the joystick. On the CD32 it is the console's pad, whose games read the mouse's port as a second player's pad, and the mouse on a disc made for the mouse. The conversion
decides from what the disc answered on its routes (`controls` in the report); **Acts as** on player 1's gamepad page (Joystick, Mouse, Both) changes it, per game. Once a second pad plays in the mouse's port, the first one
leaves it alone. The PC's own mouse is taken by a click in the window.

### The CD32's pad (Amiga 1200)

A CD32 install is played with the console's seven-button pad ([AMIGA.md](AMIGA.md#7-the-amiga-1200-a1200)). On a gamepad, the bottom button is the red one, the right one blue, the left one green and the top
one yellow, as on the console's own pad (since 1.20.0; before, green and yellow were the other way); L1 and R1 are Reverse and Forward, and **Start** is Play. On the keyboard: S red, D blue, A yellow,
W green, Q reverse, E forward, Enter play. F2 names them and moves them like any other control.

## Game options (1.1.8)

The audio filter is in the Misc part of F2's options. The quit and restart combinations
close player 1's control pages. The game
pauses while F2 is open. Use Up/Down, Enter/A (or +) for the next value, - for
the previous one, Esc/B to close, or click a row with the mouse; Left/Right turn
pages.

- **Audio filter:** Off (default), Light, Soft. These optional tone controls
  gently reduce high frequencies at the final PCM output. Off bypasses sample
  processing byte for byte. They add no audio queue or lookahead; physical
  latency and personal listening preferences still require real-device tests.
  They do not replace each machine's existing chip behavior or resampling.
- **Quit (keyboard page / gamepad page):** select the row, release the activation button,
  press a single key or button, or the desired combination together, then
  release it. Keyboard combinations accept up to three keys. Each controller
  combination belongs to one controller, not buttons split between players,
  and in play only player 1's controller holds it (since 1.6.9).
  The keyboard row is unassigned by default; the gamepad default is
  **L3+R3**. Delete/Backspace or controller X clears the selected
  combination; Esc cancels capture.
- **Restart (keyboard page / gamepad page):** assigned the same way. The keyboard row is
  unassigned by default (Shift+F1 always restarts); the gamepad default is
  **Start+Select (Back)**. A held restart fires once, then waits for release.
- **Quick save and Quick load (gamepad page, 1.7.5):** assigned the same way, buttons only (the
  keyboard page shows F8 and F9, which stay the keys). L2 and R2 count as buttons here, alone or with others, as in
  Quit and Restart; a trigger used by one of these combinations no longer changes the speed. Since 1.7.5 a game control
  can also be bound to L2 or R2 on every machine's gamepad page (before, on the PlayStation and the Nintendo 64 only). Unassigned by default. In play, held a quarter of a second
  the Quick save combination saves the quick state, held half a second the Quick load combination loads it,
  once per hold, as F8 and F9 do; inside a menu they do nothing. Their rows say the time, and a hold let go too soon is told once in play
  (unless the game uses one of these buttons itself).
- **Autofire (gamepad page):** a press switches it, as F6; no button by default.
- **Pause/Menu, Change disc, Analog, the computers' Pause and the ColecoVision's on-screen keypad** take a combination too, on each player's own
  gamepad page (until 1.12.1, one button). The game's own controls stay one button each. Sticks are not part of a combination.
- **How many buttons:** as many as you press together, L2 and R2 included; the page has room for about four names.
- **Combinations inside one another** (Select for Screenshot, Select + R1 for Quick save): the longest one held wins, and the shorter one does nothing
  until it is let go. A press that is inside a longer combination acts when you **let it go**; Pause after 0.2 s at the latest. A press that is inside
  none acts at once. Fast forward starts at once and stops when a longer combination is complete.
  With the default Quit (L3 + R3) and Restart (Start + Select) combinations, a Screenshot on L3, R3, Start or Select alone is therefore taken when the
  button is let go.
- **What the game gets:** until a combination acts, every button of it, with no delay: Select + R1 does press Select, then R1, in the game, and a game that
  reads Start + Select itself keeps it until the hold is over. From the moment it acts, a combination of two buttons or more is kept from the game until
  all its buttons are up. A single button given to the host and to the game does both. A gun's own buttons and the sticks are never kept back.
- **A combination another row already has** (Quit, Restart, the quick ones, Fast forward, Max speed, Options, Screenshot, Autofire, Rewind, the rows of the
  line above): the page names that row and asks to move it here. Enter or A moves it and frees the other row; Esc, B or anything else changes nothing. Until 1.12.1 it was refused.
- **Hold the button or combination for half a second** (a key or a keyboard combination acts at its press) to quit through the normal shutdown
  path, preserving ordinary saves and shutdown-only fallback hints. Configured
  quit buttons take priority over host pause/reset shortcuts; cartridge inputs
  otherwise retain their usual behavior. Focus loss or disconnect cancels an
  incomplete hold.

Settings are saved by machine in `datas/Retro-Recomp.ini`, alongside the games,
on Windows and Linux. Existing game executables must be regenerated; updating
the converter does not modify games already exported.

F12 changes recording only: the interpreter still runs when necessary and its
use remains visible. Interpreter disabling is deferred; no such
shortcut is added. See [fallback recovery and moved games](RUNTIME_FEEDBACK.md).

The xBR implementation is shared by Master System, Game Gear, Game Boy, NES,
Mega Drive, Super Nintendo, Neo Geo, the arcade boards and the computers; it comes
after Scale2x in the F3 cycle, before the scanlines.

In F2, Enter selects a binding instead of pausing. Left/Right (or Tab) turns
the pages: player 1 keyboard, player 1 gamepad, player 2 keyboard, player 2
gamepad, and so on for every player of the game (up to eight pages on a
four-player CPS-1 board), then the wheel, the machine's own pages (gun, DIP switches),
the options and the help. Up/Down selects a row, and Enter begins capture. Press the
desired key or the selected player's controller button. Esc cancels capture.
Since 1.6.9 a key that another action already uses, of any player (they
share the keyboard), is not given twice: the two actions swap their keys.
A controller button another action of the same player uses swaps the same
way. **Restore defaults**, at the end of each page, gives that page's defaults back; you can also delete the player's `[<Console>.Keyboard.PlayerN]` or
`[<Console>.Gamepad.PlayerN]` section of `datas/Retro-Recomp.ini` while the
game is closed. On each gamepad page the last row,
Gamepad, chooses the controller of that player ([pad slots](HOST_KIT.md): Automatic
by default, a connected controller, or None).

<a id="game-gear-defaults"></a>

Game Gear has one player and no gun. Arrows and S/D control the game; **Enter**
is the cartridge Start button (S before 1.5.0). On a gamepad, A/B are the two
game buttons, Start reaches the cartridge and Back opens the pause/menu. **P**
opens that menu on the keyboard (Enter did before 1.5.0; a saved Pause/Menu
binding is kept, and a saved Enter there wins over the cartridge Start), while
F1 opens help and Shift+F1 restarts the game. F2 maps the single player's keys
and buttons; there is no second-player or Light Phaser page. Game Gear key
bindings have their own INI sections so they do not overwrite Master System
controls when games share an executable folder.

<a id="neo-geo-defaults"></a>

The Neo Geo MVS profile shares the same menus and the F3 filters, the CRT looks included.
Player 1: arrows, **S/D/F/E** for **A/B/C/D**, **Enter** for Start and either
**Shift** for Coin. Player 2: keypad **5/2/1/3**, **8/9/6/4**, keypad Enter and
keypad 0 respectively. Two controllers use D-pad/left stick, A/B/X/Y, Start
and Back (Coin in arcade MVS). In console AES, the Coin action is inactive:
Back/Select does not open the BIOS menu. **F1** opens help and **Shift+F1** restarts. Stick clicks have no game action by default. F2 remaps each player's keyboard and gamepad on their own pages;
there is no gun page. P no longer pauses: Enter is the cartridge Start. F3/F4/F6/F7 preferences persist in the common local INI
with independent NeoGeo video/mapping sections. F8/F9 includes fresh-process
loading with exact cartridge/BIOS identity. See [Neo Geo scope](NEOGEO.md).

Neo Geo **Test** (1.15.0): the cabinet's Test button, a last row of each player's keyboard page, **0** by default (the key of the arcade boards' Test), no pad
button until you bind one. Hold it and the BIOS opens its system menu (soft DIP switches, calendar, memory management: its « clear backup RAM » erases the
game's saves, so look before you press). Arcade MVS only: a console AES has no such button and the row does nothing there.

Neo Geo **F5** directly switches enhanced mode on/off. It doubles the virtual
68000 clock and extends rendering from 96 to 381 sprite columns per line.
The video and sound clocks retain their normal rates. Enhanced mode is the
default since 1.0.2; the last F5 choice is remembered under `NeoGeo.Runtime/enhanced` in
`datas/Retro-Recomp.ini`. F1 help shows the active setting. Quick states retain their
saved machine mode, so loading an older standard state returns to standard mode;
press F5 after F9 to compare the same scene in enhanced mode. This is an optional
change to the machine's original limits, qualified on the documented Metal Slug 3
paths rather than every game.

<a id="game-boy-defaults"></a>

Game Boy has one player and no gun. Arrows move, **S/D** are A/B,
**Enter** is cartridge Start and either **Shift** is cartridge Select.
These letter bindings follow the active keyboard layout. On a controller, the
D-pad/left stick moves, the two primary face buttons are A/B, Start and
Back are cartridge Start/Select, and the Guide button opens F2, which pauses. Since
1.6.3 Game Boy runs the same player shell as every other machine (the host kit):
F2 has the keyboard and gamepad pages of player 1 with the Quit and Restart
combinations and the Gamepad row, then the options; the Pause/Menu action
(P; no controller button by default) is a row of the page like the Game Gear's. F3 cycles every
look, as on every machine; F4 the same four display
modes. F5 immediately switches between pseudo black-and-white monochrome
(the default) and classic green, without opening a menu or pausing the game.
The palette choice is saved with the other Game Boy settings.
F6 toggles autofire for held keyboard/gamepad A/B (with the shared "Autofire ON/OFF" notice), F7 changes menu language,
and F8/F9 use one quick state, taken between two frames. P pauses, F2 maps controls, F1 opens help
and Shift+F1 restarts. Enter selects a binding inside F2. Escape closes a menu or quits.
Fallback stays visible in the window title and pause menu, with no overlay
in fullscreen. Tab, the backquote key, M, the triggers, the volume and the output device
are the shell's, as on every machine (see [Speed and sound](#speed-and-sound));
the second binding of each button (the shoulders) no longer exists.

<a id="master-system-defaults"></a>

Master System defaults:

| Player | Directions | Buttons | Menu |
| --- | --- | --- | --- |
| J1 keyboard | Arrows | S / D | Enter (P no longer pauses) |
| J2 keyboard | Keypad 5 / 2 / 1 / 3 | Keypad 8 / 9 | Keypad 7 |
| Each gamepad | D-pad / left stick | A / B | Start/Menu |

Start/Menu is configurable on both keyboard and gamepad pages. A key or
button used for gameplay that is bound to it swaps with it (since 1.6.9;
before, both actions kept it). Like every other
machine, the Master System restarts with Shift+F1 or the held restart
combination (Start+Select by default); it has no separate Select/Reset row.
Earlier `select` entries for either player are ignored without rewriting the
INI. J2 binding details appear only on its mapping page.

Since 1.6.3 the Master System and the Game Gear run on the common host kit, with the same pad rules as the other
machines: controllers go to players in plug order (Automatic), and each player's Gamepad row in F2 can pin a
controller to that player or leave the player on the keyboard (None); a controller plugged in during play goes to the player
it left or to the first free one, and while a pinned controller is missing another one stands in until it returns
([D11](HOST_KIT.md#d11), 27 November 2026); the first-player preference and the C swap of earlier
releases are gone. The stick threshold is 16000 like everywhere else, opposite directions cancel, autofire
(F6) follows the common rule and shows the common "Autofire ON / OFF" notice, and F2 captures a pad press only from the
selected player's own controller. The Start/Menu key (Enter by default) or button of any player opens the Pause menu; F1 and F2
opened from it come back to it. Settings are shared in `datas/Retro-Recomp.ini` under
`[MasterSystem.*]` and `[GameGear.*]` sections (keyboard and gamepad bindings per player, `[MasterSystem.Pointer]`
for the Light Phaser reticle, `device` and `name` of each pinned controller); the French sections of earlier
releases (`[Clavier]`, `[Manette]`, `[Video]`, `[LightPhaser]`, and `SMSRecomp.ini` while no `Retro-Recomp.ini` exists)
are still read where the new key is absent and never deleted or rewritten.
Defaults live in memory. Starting a game, opening a menu or reading an INI
creates no files; only a changed setting creates/updates the shared INI
(a legacy `SMSRecomp.ini` is copied first, on the first write).

On Master System and Game Gear, **F5** switches sprite flicker reduction on/off immediately.
The initial default retains the console's eight sprites per scanline. When
enabled, extra sprites submitted by the game can also be drawn, and confirmed
rapid sprite-list reversals are stabilized to reduce overlap flicker. Current
positions/animation pixels are used without frame blending. Collision and overflow flags still use the
original eight slots. The choice is shared by Master System games in
`[MasterSystem.Video] reduce_sprite_flicker` and by Game Gear games in `[GameGear.Video] reduce_sprite_flicker`, saved only when changed. This is
an optional display enhancement, not a recompilation coverage setting. It cannot
restore sprites a game deliberately leaves out. Stabilization can change which
overlapping character appears in front; ambiguous identities, raster rewrites
and lasting priority changes retain cartridge ordering. The Game Gear VDP has the same eight-sprite line limit and uses
the same renderer, so the option works the same way there (new in 1.6.5, off by default; exports of 1.6.4 and before answer
"Config unavailable" to F5 on the Game Gear until they are rebuilt). Sprites outside the 160 × 144 window are never shown.

On the SG-1000 and the ColecoVision, **F5** is the same option on their TMS9918A video chip, whose limit is **four** sprites a line:
off by default (the console's picture), saved in `[SG1000.Video]` and `[ColecoVision.Video] reduce_sprite_flicker`. Turned on, the
sprites past the fourth are also drawn, behind the others; the fifth-sprite and collision flags, and everything the game reads, stay as
without it, so quick states and multiplayer are unchanged and each player of a match chooses their own. It is a picture switch, not a
fidelity setting: a game that counts on the limit to hide a sprite can show it (Bump 'N' Jump draws cars over its status line), and
it does nothing for a game that redraws the screen while it is displayed.

On NES, **F5** draws objects 9 to 64 of a scanline where none of the eight
original sprite units is opaque, in OAM order and with their own background
priority. Secondary OAM, the overflow flag, sprite-0 hit, OAM, PPU bus fetches
and mapper counters/latches are unchanged: extra patterns are read from the
mapped CHR window without a bus access. MMC5 keeps the original limit. The
choice is saved in `[NES.Video] reduce_sprite_flicker`; off by default.

The menus of every machine share the converter's identity: near-black panels, gold
lettering and its brown-gold selection, defined once in `native/retro_menu.h`
(colours only, no new asset in games). Menu text uses the public-domain X.Org
Misc Fixed 10x20 bitmap (3.8 KB in each game), drawn for the window's scale by
area coverage in 5 x 10 cells of the 256 x 192 menu grid: solid pixels stay
solid and only the edges blend. The cells are a sixth smaller than before, so
help lists one function key per line and every control of a page fits without
scrolling (up to fourteen rows: twelve SNES or six-button Mega Drive actions
plus quit and restart). A 256x192 window keeps the 6x10 font, narrowed to the
cell. Game menus draw plain ASCII: accents are dropped and German umlauts
become ae/oe/ue, so games carry no glyph table.

The first fullscreen mode keeps integer pixel sizes. Press F4 again for the
largest image that fits the display while preserving the visible game's
aspect ratio; some letterboxing remains when the display has a different
ratio. Press it a third time to restore the previous window size and position.
The fit mode also supports all filters and mouse aiming, including HiDPI and
the automatically cropped left hardware border.

The last F4 mode and F3 filter are saved when changed and restored on the next
launch. Settings are shared by games of the same machine. Master System,
Game Gear, NES, Mega Drive and SNES use distinct video sections in their shared
`datas/Retro-Recomp.ini` (Game Boy since 1.6.3, `[GameBoy.Video]`, with its
monochrome/green palette; the `datas/Retro-Recomp-GameBoy.ini` of earlier releases is only read). Reading settings creates no folders or files.
Older Sega `[Video] filtre` entries remain readable until an explicit change.

Scanlines use one gap per raster row of the original machine. Fractional fullscreen
scaling integrates partial opacity, keeping the bands proportional to the
image instead of snapping them to uneven thicknesses. Below 2× resolution the
mask is omitted to preserve game detail. Window status text always uses English
("Native code", "Interpreter fallback"; on a game that runs on a complete emulator
core, "Native CPU, emulated hardware" instead of "Native code"); menu language remains configurable.

F8/F9 also save and restore the qualified 16-bit games after closing the EXE.
Each quick state uses the game's name and exact ROM identity in `datas/states`.
See [state formats and compatibility](GAME_STATES.md#mega-drive-and-super-nintendo).

F6 autofire is off by default. It pulses held, mapped fire/face buttons from
**both keyboard and gamepad**, independently for each player and button; on the
X68000 (since 1.6.3) both game buttons pulse, a key or a mouse button bound to
one of them is that button, and Ctrl+Alt+F is the same switch as F6. A new
press fires immediately. Each pulse is one guest frame pressed and one released:
about 30 pulses per second on 60 Hz machines, 25 in PAL, and 29.6 on Neo Geo.
This replaces the earlier 40 Hz timer, whose pulses could be missed by games
sampling once per frame. Repeated reads within a frame stay stable; pausing
freezes the phase. Directions, Start/Select/Coin and mouse gun triggers are not
pulsed. The game's own firing limits still apply.

L3/R3 (stick clicks) have no default game binding and remain assignable to game
actions through F2. Together, held for half a second, they quit by default (game
options). Existing explicitly saved bindings remain in effect. Use P to pause
and Shift+F1 to restart.

The setting is shared through `Manettes/autofire` in `datas/Retro-Recomp.ini`
(the X68000 keeps `X68000/autofire`);
since 1.6.3 the Game Boy writes it there too and reads its former `input.autofire` setting while that key is absent. Existing games need
regeneration to receive these input changes.

Starting with 0.10.6, catalogue-selected Light Phaser games use the mouse on
port 1: left click triggers, right click shoots off-screen. The Light Phaser
page of F2, after the four control pages, holds the gun options. In 0.10.7 the
default is a small red cross. Choose cross or dot, a common size from 1 to 5,
and red, white or pure green. Up/Down selects a row; Enter/A or + changes it,
- goes back. Clicking the left part of a row steps back, elsewhere forward.
These settings are shared;
fullscreen, HiDPI and the cropped left border use the image's actual viewport.
See [Light Phaser support and limits](LIGHT_PHASER.md).

Game states are available in newly generated native banked executables; one
slot per ROM is stored in its own `datas/games` directory. F8/F9 closes an
open menu and resumes the game. See [storage and compatibility](GAME_STATES.md).
F9 with no state creates nothing. Gameplay learning and automatic disk logs
are disabled; fallback remains counted and reported in the window title.
Fullscreen hides interpreter overlays, not counters. The left
hardware mask is cropped automatically when the rendered frame requests it;
there is no manual border switch.
