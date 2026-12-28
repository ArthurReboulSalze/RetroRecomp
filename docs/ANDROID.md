# Retro-Recomp on an Android phone (beta)

**A beta, and a separate download.** Your PC makes the games, your phone plays them. This page says what it does today, what it does not, how to
install it, and how to tell me what goes wrong.

- [What you need](#what-you-need)
- [Install it](#install-it)
- [Get your games](#get-your-games)
- [Play](#play)
- [Machines](#machines)
- [What it does not do](#what-it-does-not-do)
- [Updates, and your saves](#updates-and-your-saves)
- [Your network](#your-network)
- [Report a problem](#report-a-problem)

## What you need

- An Android phone or tablet with a **64-bit ARM** processor (nearly all of them) and **Android 10 or newer** (Xiaomi's MIUI has numbers of its own: « MIUI 12 » can be Android 10).
- Retro-Recomp on a PC with Windows or Linux, and games you converted with it. On Linux, Retro-Anvil too (Options, Build tools).
- The PC and the phone on the same home network.

No root, no account. If the phone answers « There was a problem parsing the package », its Android is older than that. The app holds no game and no BIOS.

## Install it

1. On the phone, download `Retro-Recomp-Android-beta.apk` from the [releases page](https://github.com/ArthurReboulSalze/RetroRecomp/releases) and from nowhere else.
2. Open it. Android may say that this app is not allowed to install others: allow it for this once, go back, and choose Install. Google Play may offer to scan the file first:
   on our Xiaomi it did, and found nothing.

The app is called **Retro-Recomp Beta**.

## Get your games

1. On the phone, tap the round arrows, then « Get games from my PC ». A number appears.
2. On the PC, open Retro-Recomp, then « My phone », and type the number. Once is enough: from then on the two find each other as soon as the app is open.
3. **From the PC:** right-click a game, or a ROM of the queue, then « Convert for Android ». The PC makes the phone's version (one to a few minutes, by machine) and keeps it.
   Open Retro-Recomp on the phone, now or another day: it comes by itself. You can prepare as many games as you like in advance.
4. **From the phone:** tap the round arrows, « Get games from my PC », tick the games you want, then « Get ». One that is not ready on the PC is made then.

A bar on the phone shows where each game stands; touch it to read what the PC says. Keep the app in front until the end: the phone stops listening when another app, a
game or a dark screen takes its place, and goes on when you are back.

### What stays the same on both

| | |
|---|---|
| Made on the PC, not on the phone | sent when the app is open |
| Newer on the PC | sent, in the place of the older one; your save stays |
| Deleted on the phone | the PC keeps its version, and does not send it again by itself. Ask for it again on the PC, or tick it on the phone |
| Android version removed on the PC | the phone keeps its game |
| Game converted again on the PC | its Android version is made again with it, then sent |
| Retro-Recomp updated on the PC | nothing is made again by itself: the version you have still plays |
| Another phone, or the app installed again | what is ready on the PC is ticked in its first list: nothing is converted again |

With two PCs, each has its turn while the app is open.

If the PC does not find the phone, it asks for the address that the phone shows under the number. The three last digits of the number are the end of that
address. If the phone finds no network, look at its settings: some phones (LineageOS) can forbid the network to one app.

## Play

- **On the screen:** a pad drawn over the picture. Its place and size, and a keyboard for the computers, are in the game's menu.
- **With a controller:** Bluetooth or USB. The drawn pad goes away by itself.
- **The game's menu:** the small round button, or your controller's Home button. It is the menu of the PC's game: looks, controls, quick saves.
- **Swipe** left or right on the list to change machine; hold a game to rename or delete it.

## Machines

A machine is offered only once one of its games was made by the PC and played on a real phone.

| Machine | Tried on the phone |
|---|---|
| Nintendo NES | Super Mario Bros. 3, Duck Hunt (shoot by touching the screen) |
| Game Boy, Game Boy Color | Super Mario Land; Dropzone |
| Master System, Game Gear, SG-1000 | Alex Kidd in Miracle World, Shooting Gallery (by touch); Sonic the Hedgehog; Flicky |
| PC Engine / TurboGrafx-16 (cards) | Victory Run |
| ColecoVision | Bump 'n' Jump, with its keypad on the screen |
| MSX, MSX2 | Nemesis; Vampire Killer |
| ZX Spectrum, Amstrad CPC | Manic Miner; Bomb Jack, with a keyboard on the screen |

Tried means started and seen on a Samsung Galaxy A70 (2019) with Android 15 (LineageOS). Sonic and Super Mario Bros. 3 were also played on a Xiaomi Redmi Note 8 Pro with
Android 10 (MIUI 12, not rooted). No other phone, and no Android from 11 to 14, has been tried: if yours works, or does not, [tell me](#report-a-problem).

The other machines of Retro-Recomp are listed as « not on Android yet ».

## What it does not do

- It does not convert on the phone. The PC does it.
- No game with a friend yet.
- No game on several discs, no arcade board, no 3D console yet.
- Your saves of the PC do not go to the phone, nor the other way.
- It is not on Google Play, and does not update itself: you install the new file over the old one.

## Updates, and your saves

Install the new app over the old one: games and saves stay. When the app and the PC are too far apart, the PC says which one to update.
When a newer version of a game comes, its save stays with it, a quick save of the old version may be refused.

**Uninstalling removes everything.** Android can ask whether to keep the app's data: say yes to keep your games and saves for the next time. Not every
phone asks.

## Your network

Nothing goes through the Internet: the PC talks to the phone directly, only while the app is on the phone's screen, never while you play. A PC that did not
type the number can neither send nor take anything, and the number serves once. What is sent is **not encrypted**: somebody who listens on your Wi-Fi could
read it. Use it at home, not on a public network. « Forget my PCs », on the same page, asks for the number again.

## Report a problem

Menu › About › « Report a problem… » prepares a text: the phone's model, its Android, and what the last game said. Share it on
[Discord](https://discord.gg/VZeJYfNZgz) or in a [GitHub issue](https://github.com/ArthurReboulSalze/RetroRecomp/issues) with the game's name and what you saw.
Nothing is sent by itself. Never attach a ROM.
