# Multiplayer

Play a converted game with friends: one PC **hosts** a room, the others **join** it with an invitation, and every PC runs
its own copy of the same export. Only the controllers travel between the PCs, never the game. Every game checks
continuously that it stays identical to the host's copy, and a match stops with a reason rather than letting two screens
drift apart. Physical latency (from a button to the picture) is not measured. The input delay below is counted in frames,
which is not the same measure.

There is a [short video](https://retro-recomp.com/#video-multiplayer) on the website ([other languages](SCREENSHOTS.md#videos)), and the pane is in the [screenshots](SCREENSHOTS.md#multiplayer).

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Hosting and joining

- **Where it is:** the **Multiplayer** tile of the converter's band opens **Compiled Games** with a pane under the list. The pane
  hosts, joins, finds the PCs of your network, lists the online games and holds the room (the invitation and **Launch** at the left, the
  players in the middle, the chat at the right). Its gold handle changes its height. Its cross, the tile pressed again or the handle pulled to the bottom fold it; the handle then stays
  under the list, and a press on it opens the pane again.
  **Folding the pane never leaves a room**: a green light on the tile says that one is open, and a press on the tile shows it again. **Leave the
  room** leaves it, after asking. In the front-end, the same functions are in a window of their own.
- **Host:** select the game in the list, then **Open the room**. A right click on a game offers **Host a multiplayer game…** too. Choose
  the controls first if you like, then **Copy** the invitation and send it to your friends. The invitation holds the room's secret: share it
  only with the players. While the room is open you can look at other games in the list: the room keeps its game, until you press
  **Play … instead**. In the front-end, a game's menu has both: **Host this game…**, and **Multiplayer** for the rest (join, online games).
- **Join:** **Multiplayer**, then **Join**, then paste the invitation. The room checks that you have the same game in the same
  version, and says « Same game » under your name. If yours differs, it names the reason (another converter version, another option, a
  missing firmware). An option is named with both values, « Video standard: PAL here, NTSC on the host ». **Reconvert** (or
  **Reconvert in NTSC**) converts that game alone again as the host's. When only the host, or an update of your Retro-Recomp, can
  make the two games the same, the room says so instead.
- **A game converted again while the room is open is seen by itself**, within a second or two, since 1.21: from the room, from
  Compiled Games, from Convert or by an update of all the games; the same when it is renamed, moved, added or deleted. Nobody leaves the
  room. When it is the host's game, the room picks it again and every player's game is checked again; a host's game that was deleted leaves the room, and comes back with its files. During a match the change waits for its
  end. The chat tells the others when the conversion starts, and whether it ended well. A player on 1.20.0 still has to leave the room and come back after converting.
- When the host picks a game converted by an earlier version, the room offers to convert it again
  while it stays open. A host whose pick was converted with a forced standard is told so in the room.
- To play on another PC, copy the game's executable **and** its `datas/reports/<game>` folder. The room tells your game from
  its conversion report. Since 1.20.0, two exports made by two versions of the converter are the same game when everything
  that computes it is equal (the engine, the options, the firmware and the generated code). A guest on an older version still
  has to convert again. For an executable copied alone, the converter recreates a short report from what the executable
  says. That report does not say which version the game is, so the room asks you to copy the original folder or
  to reconvert. It never says « same game ».
- **Windows and Linux play together.** Each player converts the game on their own PC, and the room compares what computes it, not the
  system. On 7 December 2026 the owner, on Windows, hosted a player on Linux over the Internet, from France to Egypt, with a preview of
  1.15: Contra (NES), Streets of Rage 2 (Mega Drive) and Tetris (Game Boy). The other way round, a Linux host and a Windows guest, was
  checked by automatic runs only: Mario Kart 64 on two PCs of one network in November 2026, and Streets of Rage 2 on 1.15.6 with both
  systems on one PC (Linux in WSL). The other machines were not all tried between the two systems.
- When your game matches, press the big **I'm ready** button. The host clicks **Launch**, and the game opens on every PC.
- The lobby has a chat, and the room shows each player's link while a match runs.
- **Remove** on a player's row (the host only) asks first, then takes that player out of the room. They cannot come back from the
  same address while it is open, nor can anyone behind it (over IPv6, the same home network). A PC that has IPv4 and IPv6 has
  two addresses: the room refuses the one it saw, and that player's own converter refuses to go back for a day. A converter
  someone changed could go back by the other one; closing the room and opening a new one makes a new key. Removing someone who is playing ends the match for everyone.
- With a gamepad, left or right goes from the list to the room's buttons (a player's, Ready or Launch, Copy, Leave), A presses
  the one ringed in gold and B goes back to the list.
- **Joining a match that runs.** Tick **Keep seats open** at the launch, and a friend who enters the room later with the same game can be
  let in to play (**Let in**) or to watch (**Watch**), without starting again. You can even launch alone and wait for friends. Who arrives during the match waits in the room and can
  ask to play or to watch; up to eight can watch. It works on fourteen machines: the Master System, the Game Gear,
  the Game Boy, the NES, the Mega Drive, the Super Nintendo, the PC Engine, the MSX, MSX2 and MSX2+, the Neo Geo, the CPS-1 and CPS-2
  and the Atari ST (the Amiga 500 is off for now). Your PC takes a match in progress only from a room you chose yourself, by a
  pasted invitation or a call nearby, never from a room of the online list: there you play from the next start. On the other machines, and in a match over the link cable, the room says that the newcomer plays from the next start.
- The host must let the room's port (24611, TCP and UDP) in through its firewall. The room itself uses TCP and the match UDP:
  when only TCP passes, everybody meets in the room, the match does not start, and the room names the closed UDP port on
  both sides. A guest only needs to connect out. The
  installer offers an optional rule for it (unticked by default), for private networks only: it opens those ports, whatever the version of Retro-Recomp. When Windows' firewall would
  block the guests anyway, the host's room says why in plain words: no rule, every incoming connection blocked, or a rule that
  covers another kind of network than the room's (a hotspot may count as public). It only reads the firewall; it never
  changes it. The room reads it again while it is open, and the warning goes once you added the rule or a guest got in.
- **This PC's address**, behind **Address and port…** on the pane's first page, lists each address with its adapter's name and says which one is a hotspot this PC makes, a VPN or a
  virtual machine's network. The network with a gateway comes first, then a hotspot this PC makes. Choose the network your
  friends are on. A local room needs neither a box nor the Internet, so a hotspot should do; this has not been tried on a
  real hotspot yet. On Linux with firewalld, the PC that makes the hotspot usually refuses the room's port there: let the
  other PC host.

## How a match plays

| | |
|---|---|
| **Controls** | Three modes on every machine: **One controller per player**, **Everyone** (shared controls, all at once) and **Turns** (shared controls, one player at a time). One controller per player puts each player on the machine's ports, up to four players. On the handhelds (Game Boy, Game Boy Color, Game Gear, Game Boy Advance) it is their **link cable** (below), said under the choice; there is no separate « link » mode. |
| **Turns** | The player who has the controller passes it with F2's **Pass the controller** tile; the host gives it to anyone (**Give the controller to…**) and switches between Everyone and Turns, in the game or in the room. A badge shows who has it (it can be hidden in F2's options). |
| **Link cable** | On the Game Boy, the Game Boy Color, the Game Gear and the Game Boy Advance, **One controller per player** plays over the link cable: each player plays their own console, linked as by a real cable. Every PC runs every console, so only the controllers travel, and each PC shows and plays the sound of its own player's console (F2 says « You are P2 »). Two consoles. Every console starts from the host's save, and only the host's console's save is written back at the end. On the Game Boy Advance every game links: the code only the cable runs is interpreted when the game's cable code has not been reviewed (counted and written in the game's log, never a stop of the match). Single-Pak (multiboot) link modes, where one cartridge sends its game to consoles that have none (Bomberman Tournament's Group mode, Mario Kart's one-cartridge race), are not supported yet. |
| **Advanced mode (rollback)** | The game does not wait for the other players' buttons. It guesses them and corrects itself at once when the true ones arrive, so a far player does not slow the game down. Up to five frames are guessed; a slower link adds input delay instead. |
| **Standard mode (synchronised)** | Every PC waits for every player's buttons, one or two frames on a local network. It is used for the PlayStation, the Nintendo 64, the Game Boy Advance, the Mega-CD, the Sega 32X and the Sega Saturn, and for any game that cannot rewind. |
| **Input delay** | The host measures the link just before the first frame and chooses the delay for the whole match. It takes about half a second on a calm link, up to three seconds or a little more when the link stands still or is irregular. One pause during it is left out; a link that stands still again and again gets the longer delay it needs. A new launch measures again. The room log says what was measured. |
| **Pause** | The pause and the menus (F1, F2) pause the match for everyone. The player who paused, or the host, resumes it. |
| **A player who stops** | A PC that gives nothing for ten seconds (its game held by a system dialog, its window dragged, its line cut) ends the match for everyone. |
| **Restart** | Shift+F1, the pad's Restart combination or F2's **Restart the game** tile restarts the game for everyone, from the host only. On the Amiga and the Atari ST, once somebody joined or watched a match that was running, it starts the whole match again. |
| **Quick save and load** | F8 and F9 (or the pad's combinations) save and load the match for everyone, from the host only. That save lives in memory for the current match: your own quick states are never read or written. |
| **The game's own saves** | Battery saves, memory cards, EEPROMs and save files are the host's for the match: the guests play on a copy in memory and never write their own. |
| **The host's settings** | Settings that change how the game runs (PGXP, the CPU resolution and, in a game with the choice, the device of port 1 on the PlayStation, the CPU speed of the Amiga and the Nintendo 64, the Neo Geo's clock and system, the sprite limit of the NES and Master System, the DIP switches of the arcade boards, the controller paks of the Nintendo 64, Precision mode…) are the host's for everyone: the guests see them greyed. The host can change one during the match: a question asks first, then the game starts again for everyone with the new setting. Settings that only change the picture stay your own. |
| **The computer's keyboard** | On the Amiga, Atari ST, X68000 and MSX, the host types for everyone: Ctrl+Alt+K hands the host's keyboard to the computer, and every PC's computer gets the same keys at the same frame. The guests stay on their controllers. The function keys stay the converter's in a match. |
| **Chat** | Y on the keyboard, or R3 + Select on the gamepad, opens the in-game chat, with ready-made phrases or free text. |
| **Clock** | Machines with a real-time clock start on the same date on every PC. |
| **Light guns** | The Light Phaser, the Zapper, the Super Scope, the Menacer, the Justifier and the PlayStation's guns are aimed with each player's own mouse or pad stick, the same on every PC. A one-gun game is played turn by turn: whoever has the turn aims. A gun-and-pad game (Duck Hunt) gives player 1 the gun and player 2 a pad, on the machines that read a pad beside the gun (Master System, NES, PlayStation; not the Mega Drive or the Super Nintendo, where the gun takes the second port, nor a PlayStation game that wants a pad in the first port and the gun in the second: one player holds both). A two-gun game (Lethal Enforcers, Point Blank, and the arcade's Laser Ghost, Alien3, Jurassic Park, Line of Fire and Rail Chase) gives each of the first two players a gun, and is played no other way. The lobby offers only the modes the game can play and says why the others are missing; for a one-gun game the host can still choose between turns and a gun and a pad. |
| **The computer's mouse** | On the Amiga, the Atari ST and the X68000, the host's mouse moves the computer's mouse for everyone (click in the game window to capture it, as alone). On the Amiga, the mouse and player 2's gamepad share a port: the gamepad takes it when it is used, a click of the mouse takes it back. On the Amiga and the Atari ST, so does the gamepad of a host who set it to **Acts as: Mouse**; with shared controls, the gamepad of whoever plays. |
| **Spinner and paddle** | On the CPS-2 dial boards (Eco Fighters, Puzz Loop 2), each of the first two players turns the dial with their own mouse, the same on every PC (checked with scripted inputs; not yet tried on two PCs). |

Not carried yet: a guest's keyboard and a guest's mouse on a computer. On the Nintendo 64, restarting is not available during a
match. On the PlayStation, a disc cannot be changed during a match.

<!-- The README and the index link to this heading: keep its words, or change the links with it (check_doc_links.py). -->
## Machines

| Machine | Mode | Players | Notes |
|---|---|---|---|
| NES | advanced | up to 4 | Four Score / NES Satellite games read players 3 and 4 |
| Master System | advanced | 2 | |
| Game Gear | advanced | shared, or 2 by link cable | |
| Mega Drive | advanced | up to 4 | Team Player, EA 4 Way Play and J-Cart, chosen per game from three players on |
| Super Nintendo | advanced | up to 4 | every enhancement chip; Super Multitap games from three players on |
| PC Engine | advanced | up to 4 | the multitap is always plugged for a game built for two or more |
| PC Engine CD | advanced | the game's own count: up to 4 for Dungeon Explorer II (a reviewed table keyed by the disc), 2 for every other disc | the System Card, the drive and the backup memory travel with the snapshot; the backup memory is the session's save; the room refuses another System Card (« firmware »); automatic runs on one PC and on two (Dungeon Explorer II, four seats), not yet played on two PCs |
| Neo Geo | advanced | 2 | |
| CPS-1, CPS-1.5, CPS-2 | advanced | up to 4 | |
| Sega System 24 | advanced | the set's own number, up to 4 | automatic runs on one PC and on two; **played by the owner on two PCs** (Bonanza Bros, 30 December 2026) |
| Sega Y Board | advanced | up to 2, one-player games in turns or shared | automatic runs on one PC and on two; **played by the owner on two PCs** (Rail Chase, 30 December 2026) |
| Sega X Board | advanced | up to 2, one-player games in turns or shared | automatic runs on one PC and on two (Line of Fire, its buttons only, no gun aimed, 30 December 2026) |
| Sega System 16, Sega System 18 | advanced | the set's own number, up to 4 | automatic runs on one PC and on two; **played by the owner on two PCs** (Altered Beast and Alien Storm, 30 December 2026) |
| Konami 68000 | advanced | the set's own number, up to 4 | automatic runs on one PC and on two (Turtles in Time, 30 December 2026) |
| Konami GX400 | advanced | 2, one on the driving games | automatic runs on one PC and on two; **played by the owner on two PCs** (Salamander, 30 December 2026) |
| Mitchell | advanced | 2 | one coin slot on most sets: player 1 inserts the coins for both ([CONTROLS.md](CONTROLS.md#mitchell)); automatic runs on one PC and on two; **played by the owner on two PCs** (Super Pang, 30 December 2026) |
| Sega System 32 | advanced | up to 4 | automatic runs on one PC and on two; **played by the owner on two PCs** (Golden Axe: The Revenge of Death Adder, 30 December 2026) |
| MSX, MSX2, MSX2+ | advanced | 2 | the host types on the keyboard |
| SG-1000 | advanced | 2 | Pause is a bit of each seat's word; automatic runs on one PC and on two |
| ColecoVision | advanced | 2 | the keypad's keys travel in the word, both PCs need the same BIOS; automatic runs on one PC and on two |
| ZX Spectrum | advanced | 2 | player 1 on the snapshot's joystick, player 2 on the Interface 2 keys player 1 does not use; the host types on the keyboard; both PCs need the same ROMs; automatic runs on one PC and on two, the latter with a one-player game only |
| Amstrad CPC | advanced | 2 | the host types on the keyboard; the host's disk A is the match's save, both PCs need the same firmware; automatic runs on one PC and on two (Bomb Jack) |
| Game Boy | advanced | shared, or 2 by link cable | |
| Game Boy Color | advanced | shared, or 2 by link cable | the cable joins two Color consoles of the same game, in every pairing of normal and double speed (no Color with a Game Boy) |
| Game Boy Advance | standard | shared, or 2 by link cable | the cable on every game (not Single-Pak) |
| Amiga 500 and 1200 | advanced | 2 | the host types on the keyboard |
| Atari ST | advanced | 2 | the host types on the keyboard |
| Commodore 64 | advanced | 2 | player 1 in port 2, as alone; the host types on the keyboard; the disks the host's game wrote are the match's save; both PCs need the same four ROMs; automatic runs on one PC and on two; **played by the owner on two PCs** (IK+, 30 December 2026) |
| X68000 | advanced | 2 | the host types on the keyboard |
| PlayStation | standard | 2 | PGXP kept and set by the host; on the PSXRecomp core, experimental, no PGXP is the host's. **A PC too slow for the game breaks the sound of both**: with a laptop of 2012, Tekken 3 ran at about 70 % of its speed in a fight while its graphics card drew, and at full speed in the fight with **Renderer: CPU** on that PC, its sound broken only by drops of the Wi-Fi (two matches each, 31 December 2026; each player chooses their own renderer) |
| Nintendo 64 | standard | up to 4 | analogue sticks carried |
| Sega 32X | standard | 2, up to 4 for a cartridge that declares the Team Player | the host's battery memory is the match's save; F8 and F9 work; no BIOS is used, so none is compared; automatic runs on one PC and on two; **played by the owner on two PCs** (Knuckles' Chaotix, 30 December 2026) |
| Mega-CD | standard | 2 | the host's backup memory is the match's save; both players need the same BIOS and their own disc; a light-gun game is played in turns; automatic runs on one PC and on two; **played by the owner on two PCs** (Final Fight CD, 30 December 2026); Sonic CD in automatic runs only |
| Philips CD-i | advanced | shared, up to 4 | **one pointer for everyone**, moved together or in turns: nobody has a pointer of their own, so a two-player game that needs the second controller cannot be played by two. The host's mouse moves it too; the player's battery memory is the match's save; automatic runs on one PC only |
| Sega Saturn | standard | 2 | the host's battery memory, with the console's clock and language, is the match's; both players need the same BIOS and their own disc; each keeps their own picture settings; automatic runs on two converted games, on one PC and between two; **a PC too slow for the game breaks the sound of both**: a laptop of 2012 needs 21 ms for each frame of a two-player race of Sega Rally Championship, where 16.7 are allowed, alone as in a match (31 December 2026) |
| Adventure (ScummVM) | not offered | | one player |
| LCD handhelds (Game & Watch) | not offered | | one player |

## Networks

When you host, the room is **Local** (the default, every time) or **Internet** (next section).

- **Local:** the invitation names an address of the local network (10.x, 172.16-31.x, 192.168.x, 169.254.x) or of a **VPN
  between friends** such as Tailscale or ZeroTier (100.64.0.0/10). A VPN also crosses home routers and mobile networks on its
  own: each player installs it and joins the same network, and the host uses its VPN address in the room.
- **Internet:** the host's public address, with a port its box opens or that you open. A relay of our own is not offered:
  when the host cannot be reached, the window says so.

## Finding the PCs nearby

- **Visible**, the ON / OFF switch under the radio sign, beside the player's name at the top right, lets the PCs on your local network or VPN see this PC. It is off
  every time the converter starts. While it is on, a number on the Multiplayer tile counts the PCs nearby; click it
  to see them.
- **Multiplayer › Nearby** lists the PCs that answered: the name their player chose (or « PC » and four letters), and
  whether a room is open there, with its machine and free seats. A PC answers only PCs on a local network or a VPN. Its
  answer never holds its PC's name, an account, the game's title or the room's invitation.
- **Call** asks first: **Host** (chosen) with one of your games, or **Join**. The other PC shows the name you gave, your
  PC's name and your address, and its player says yes or no; nothing opens on either side before that yes.
  - **Host:** « Arthur invites you to play Contra » (the game's title goes to the PC you call, and only to it). On its yes
    your room opens by itself, on the network of the call, and goes to that PC encrypted for this call only; it joins it
    with the usual game and stamp check. Nobody in it after a minute: the room closes and the call ends as « No answer ».
  - **Join:** « Arthur wants to join your game », on a PC with a game ready: a room open, or a game chosen on its host's
    page (its room then opens by itself). A PC with none says so to both players. Accepted, your converter receives the
    room's invitation, encrypted for this call only, and joins as if you had pasted it.
  - A no, or no answer within 30 seconds, ends the call: « said no » or « No answer ».
- **The risk.** Acceptance is by name, a choice made on purpose: anyone on the same network can give the name « Lucas ».
  Check the PC's name and its address before you accept, and accept only a PC you know. Someone let in this way gets
  what any guest gets: a seat in the room, the chat and the match, nothing else of your PC. The host can
  still close the room. An invitation you send yourself is still the safest way in.
- Tailscale carries no broadcast: add a friend's Tailscale address on the Nearby page and the search asks it directly.
  ZeroTier networks carry the search as a home network does.
- The search and the calls use **UDP port 24612**, beside the rooms' 24611. The installer's optional firewall rule
  covers both. Without that rule Windows may keep the other PCs from finding yours.

## Online games

The online list is for finding a game with people you do not know. It opened with 1.15.0.

- **Internet only.** In Local, **Online games** is greyed (players nearby use **Nearby**), and a Local room is never
  listed, whatever its card says.
- **Browsing** needs no account. Go to **Multiplayer › Online games** to see the open rooms:
  - each row shows the machine, the game, the players, the mode and the host's account name;
  - « Only my games » keeps the games you have converted, compared on your PC;
  - a **Public** room also shows its ping.
- **Asking to enter** needs a retro-recomp.com account. The host sees your account name and accepts, refuses, or refuses
  and blocks your account. Accepted, your converter receives the room's key, encrypted for you alone, with a pass that is
  yours alone, and joins as if you had pasted it. The room then shows your account name, whatever name you typed. The site
  never sees the key.
- **Publishing your room** needs an account and an Internet room that others can reach: your box opened the port, or you
  opened it and typed your address, or a player already came in from the Internet. Tick **Publish in the online list**
  in the room, or open it with **Create** beside **Browse**: that room is listed as soon as it can be. Otherwise the box
  is off every time you open a room. There are two kinds:
  - **On request**, the default: your address stays hidden, and only the players you accept receive it;
  - **Public**: your address is in the list, which anyone who reads it can see, not only the players of the converter.
    Players see your ping. Public needs an IPv4 route to your room; a room reachable over IPv6 alone is offered « On request ».
  Nobody watches from the list since 1.20.0: a room offers no spectator place there, and an ask to watch from an older
  converter is refused. Friends who have your key can still watch. A spectator never takes a seat by itself, neither by
  « Ready » nor at your next launch.
  You can set a maximum ping. A player whose link is slower is turned away, and both of you see the number.
- **Blocking.** « Block » on a member who came from the list, or « Refuse and block » when someone asks, refuses that
  account from then on, without asking you again. The member leaves the room, and its address stays out of it until you
  close it (whoever shares that address too). The room's key does not change: a new room has a new one. The list of blocked accounts stays on your PC; your room is published
  again at once to tell the site. It holds no name, only a code that is different for every host.
- **The limit.** Between strangers, the site introduces you; there is no number to compare. A site that lied could read a
  key meant for someone else. What protects you: you accept each person by their account name, you can block an account,
  and a room gives access to the match only, nothing else of your PC.
- The list is light for the site. It is read only while the page is open and the window is not minimised, and the site sets
  the pace. When the site asks to slow down, the converter waits as long as it says, for every kind of request.
- A published room is withdrawn when you close the room, sign out or quit Retro-Recomp.

## Playing over the Internet

The owner played over the Internet between two PCs on 19 November 2026, one of them on a phone's connection. That is a play
test: the input delay is still counted in frames, and physical latency is not measured.

- **The key.** The host's room shows a key that starts with `RR2-`. A guest pastes it, as with a local invitation. The
  host can also give the three parts by hand: the address, the port (24611 by default) and the code.
- **Local stays the default**, every time you host or join. Choosing **Internet** shows three warnings, and you confirm
  them before it is on: your public address is in the key you share; your box opens a port while the room is open and
  closes it after; share the key only with people you trust. **Options › General › Internet warning**, on by default, turns them
  off: Internet then goes straight on.
- **How the host's address is found**, in this order: your box (UPnP, then NAT-PMP), then, only when it does not answer and
  the window says so, retro-recomp.com, which answers with the address it saw. That says nothing about the port, which is
  then yours to open. You can always type the IPv4 address yourself. When it is another address of your own PC, in one
  of the ranges a room accepts, the room listens there too until it closes, and the key carries it. Those ranges are the home networks'
  (10.x, 172.16.x to 172.31.x, 192.168.x, 169.254.x) and 100.64.x to 100.127.x, which Tailscale uses. A VPN that gives other
  addresses, such as Radmin VPN (26.x) or Hamachi (25.x), cannot carry a room: the room says that it could not listen there, and the
  address stays out of the key. The converter does not check an address that is not your PC's: if it does not lead to your PC,
  guests get no answer.
- **IPv6.** When your PC has a public IPv6 address, the room listens on it as well, on the same port, and the key carries both
  addresses. A guest tries IPv6 first and IPv4 right after. So you can host behind an operator's shared IPv4 (CGNAT, DS-Lite,
  many 4G lines) if your line has IPv6, for guests who have IPv6 too: nothing joins a guest with IPv4 only to a host with IPv6
  only. A converter of 1.15.6 joins by the key's IPv4 address; given a key with IPv6 alone, it asks to be updated.
  - This address is your PC's own, not your box's. It is a stable one, never the temporary ones your PC changes every day. If it
    changes while the room is open, so does the key: the room says so. When your PC has no other stable address, it is made from
    the network card's own number, which then travels in the key too.
  - Many boxes have an IPv6 firewall. The converter asks the box to let the port in (UPnP, then PCP) and takes it back when the
    room closes. **This has not been tried on a real box yet**: if nobody gets in, allow port 24611, TCP and UDP, to this PC in
    the box's IPv6 firewall.
- **The port.** The host must be reachable on port 24611, TCP and UDP. The box opens it when it agrees, and is asked again
  for as long as the room is open. Some boxes only take a rule without an end: it goes when the room closes, but a PC that
  stops dead leaves it there, to be removed in the box. When it refuses,
  you open it by hand in the box ("port forwarding", "NAT/PAT") towards your PC's local address; the window's help gives
  the steps for the usual French boxes, and you remove the rule after playing.
- **When the host cannot be reached** (an address shared with other subscribers, a second router, a phone hotspot), the
  window says so and suggests three ways out: let another player host, open the port in the box, or put the friends on a
  VPN such as Tailscale or ZeroTier. A guest is never affected.
- **Encryption** is the one described in [What is checked](#what-is-checked); the Internet room adds no other.

## What is checked

Everything a room sends is encrypted: each connection agrees a fresh key with an X25519 exchange tied to the invitation's
secret, and every message and every match packet is sealed with ChaCha20-Poly1305 (the `cryptography` package). Someone on
the same network or on the path sees that two PCs talk, not the names, the chat or the buttons, and cannot join without
the invitation.

Every seat folds the inputs it was given into a running digest, and compares a digest of its machine's state with the
host's every second. Before the first frame, the state after setup is compared too: a different save, option or firmware
is refused with its reason. Each machine's rewinding was checked on real games run as two copies with simulated latency
and lost packets, and on two PCs on a home network for part of them: the [table](#machines) says which machines had
automatic runs on one PC only. The results are in [UPGRADES.md](UPGRADES.md).

## When a game closes by itself

Each PC keeps what happened in the converter's `datas/logs` folder. Nothing in it is ever sent anywhere.

- `room.log`: the room's events, the host's and the guest's, with one line per match saying how it ended: the outcome, the
  game's exit code and the game's own reason line, for example
  « match 5 over: broke (the machine stopped), exit 0 - [host] the link cable stopped: … ».
  A line at the start of each match gives its input delay and what was measured of the link.
- `games/`: what each game started by the converter wrote (multiplayer, Compiled Games, the Front-end), one file per
  launch. Each file is cut to its last 64 KB and only the 20 most recent are kept.

Attach the room log and the game's file to a problem report when a match ends on its own.
