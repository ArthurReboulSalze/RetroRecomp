# Retro-Recomp on an Android phone (beta)

**A beta, and a separate download:** `Retro-Recomp-Android-beta.apk`, out with Retro-Recomp 1.20.0, free. Your PC makes the games, your phone plays them. This page says what it does today, what it does not, how to
install it, and how to tell me what goes wrong.

- [What you need](#what-you-need)
- [Install it](#install-it)
- [Get your games](#get-your-games)
- [Play](#play)
- [Machines](#machines)
- [What it does not do](#what-it-does-not-do)
- [Updates, and your saves](#updates-and-your-saves)
- [A copy of your saves](#a-copy-of-your-saves)
- [Your network](#your-network)
- [Report a problem](#report-a-problem)

## What you need

- An Android phone or tablet with a **64-bit ARM** processor (nearly all of them) and **Android 10 or newer** (Xiaomi's MIUI has numbers of its own: « MIUI 12 » can be Android 10).
- Retro-Recomp on a PC with Windows or Linux, and games you converted with it. On Linux, Retro-Anvil too (Options, Build tools).
- The PC and the phone on the same home network.

**An ordinary phone is enough: no root, no account, no special mode.** The app is not on Google Play, so Android asks you to allow its installation, once
([below](#install-it)). It is the only thing to allow. If the phone answers « There was a problem parsing the package », its Android is older than that. The app holds no game and no BIOS.

## Install it

**With your PC, the simplest.** At its first start, or later under « My phone », Retro-Recomp shows a code: scan it with the phone's camera, and the phone downloads the app of that very version. « Download to this PC »
fetches the same file instead, checks it, and shows where it is, to put it on the phone with a cable. **Without it,** the file is attached to each version on the
[releases page](https://github.com/ArthurReboulSalze/RetroRecomp/releases). Take it from nowhere else. Then, on the phone:

1. Open the file. Because the file does not come from Google Play, Android stops you the first time: « For your security, your phone is not allowed to install unknown apps from this
   source » (the words change a little with the phone). This is **the one permission to give**: touch Settings, turn on « Allow from this source », go back, and choose Install.
   It is given to the app you opened the file with (your browser, or Files), not to Retro-Recomp; you can turn it off again afterwards.
2. Google Play may offer to scan the file: on our Xiaomi it did, and found nothing.

The app is called **Retro-Recomp Beta**. It is signed with Retro-Recomp's own key, always the same: once it is installed, Android takes an update only from the same key. For those who check such things, the SHA-256 of its
certificate is `887895864cbaaf7f189993dc5d79442b16703f8c5fdeb52fbb4cc3efaae0f8b6`.

### If Google asks for a « verified developer »

Google is beginning to ask that the developers of Android apps register with it, with their identity. Retro-Recomp is not registered. What Google's pages said on 31 December 2026:

- The first phase, set for 30 September 2026, is for **Brazil, Indonesia, Singapore and Thailand**, and for apps that come from [some stores](https://developer.android.com/developer-verification); an app installed by hand, like
  this one, is [not concerned « yet »](https://developer.android.com/developer-verification/guides/faq). Another of its pages is
  [stricter](https://developer.android.com/developer-verification/guides/limited-distribution), so I cannot promise anything in these four countries. The rest of the world is announced for 2027.
- A phone that refuses such an app has a way to allow it, the « advanced flow »: turn on the developer mode, confirm that nobody is telling you what to do, restart the phone, wait one day, confirm with your finger or your
  PIN, then choose 7 days or no limit. Turned off again, it stops the updates too. An installation from a computer with `adb` is not concerned.

I have seen none of this on a phone. If yours refuses the app, [tell me](#report-a-problem) what it says, and in which country.

### If you had a trial version

An app from before 1.20.0 was signed with another key, and Android refuses to put this one over it (« App not installed »). Once, and only once: [save a copy of your saves](#a-copy-of-your-saves), uninstall the old
app, install this one, bring your saves back, and get your games again from the PC.

## Get your games

1. On the phone, tap the round arrows, then « Get games from my PC ». A number appears.
2. On the PC, open Retro-Recomp, click the phone beside the antenna, at the top (« My phone »), and type the number. Once is enough: next time the two find each other. It also turns the switch under the phone on; turned off, your PC
   looks for no phone and sends nothing.
3. On the phone, tick the games you want, then « Get ». Keep the app in front until the end: the phone stops listening when another app, or a dark screen, takes its place,
   and goes on when you are back. A bar shows where each game stands; touch it to read what the PC says.

**Ready in advance.** A game that is not ready is made when you ask for it: one to a few minutes, by machine. To have it at once, prepare it on the PC: right-click a game, or a
ROM of the queue, then « Convert for Android »; or choose « For: PC + Android » at the left, and every conversion makes both. It is marked « ready » on the phone, at the top of the list. The PC keeps these versions, for the next phone too: about 3 MB a game. A small phone beside a game's
name says that its version is there; « My phone » lists them, and a cross removes one from the PC.

**What is where.** The phone's list says what is new and what has a newer version. A newer version that is ready is ticked for you, and your save stays with its game.
A game deleted on one side stays on the other. The page shows the games of one PC, the first that answers: with two, turn « My phone » off on the other. After an update of Retro-Recomp on the PC nothing is made again by itself: the version you have still plays.

If the PC does not find the phone, it asks for the address that the phone shows under the number. The three last digits of the number are the end of that
address. If the phone finds no network, look at its settings: some phones (LineageOS) can forbid the network to one app.

## Play

- **On the screen:** a pad drawn over the picture. Its place and size, and a keyboard for the computers, are in the game's menu.
- **Light-gun games:** touch where you want to shoot. No crosshair is drawn under a finger; it comes with a controller, or with the cross of the drawn pad (menu, Options, Misc, « Touch pad »).
- **With a controller:** Bluetooth or USB. The drawn pad goes away by itself.
- **The game's menu:** the small round button, or your controller's Home button. It is the menu of the PC's game: looks, controls, quick saves. It opens in the app's language; you can change it there.
- **Game & Watch:** press the buttons of the drawn console itself. A long press on the game gives two more ways: play it over the home screen (a finger moves the console, two change its size, Back opens the
  menu), or put the console on the home screen as a widget; a touch there opens it.
- **The name in gold** at the top is the machine shown: tap it for the list of all of them, and tap one to go straight there. With a controller, X.
- **Its colours** are those of Retro-Recomp on your PC, your own two colours included: they come with the list of games, stay when the PC is off, and change when you change them there. Menu › Theme keeps another one.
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
| LCD handhelds (Game & Watch) | Egg, Donkey Kong, Pac Man, by touches sent from the PC: the console fills the screen, and its own drawn buttons are pressed |

Tried means started and seen on a Samsung Galaxy A70 (2019) with Android 15 (LineageOS). The LCD handhelds were seen there only, on 2 January 2027; nobody has held them in hand or heard them yet. The app also works on two ordinary phones, neither of them rooted: a Google Pixel 8
with its latest Android (December 2026), where allowing the installation was all there was to do, and a Xiaomi Redmi Note 8 Pro with Android 10 (MIUI 12), where Sonic and
Super Mario Bros. 3 were played, and games were received from the PC with the latest app. Two real controllers were played with on Android, a Mocute and a PS4 controller. No other phone, and no Android from 11 to 14, has been tried: if yours works, or does not, [tell me](#report-a-problem).

The other machines of Retro-Recomp are listed as « not on Android yet ».

## What it does not do

- It does not convert on the phone. The PC does it.
- No game with a friend yet.
- No game on several discs, no arcade board, no 3D console yet.
- Your saves of the PC do not go to the phone, nor the other way.
- It is not on Google Play, and does not update itself: you install the new file over the old one.

## Updates, and your saves

Install the new app over the old one: games and saves stay. It is downloaded as the first time. When the app and the PC are too far apart, the PC says which one to update.
When a newer version of a game comes, its save stays with it, a quick save of the old version may be refused.

**Uninstalling removes everything.** Android can ask whether to keep the app's data: say yes to keep your games and saves for the next time. Not every
phone asks, so [save a copy of your saves](#a-copy-of-your-saves) first.

## A copy of your saves

Before you remove the app, or change phones:

1. Menu › **« Save a copy of my saves »**. Android asks where: Downloads, a USB stick, your cloud. Wait for « The copy is written and checked ». If the phone itself goes, keep the file somewhere else.
2. In the new app, Menu › **« Bring my saves back »**, and choose that file. Your PC sends the games again; do it before or after, each save finds its own.

The file holds your saves, your quick saves, « Resume last session », your settings, your favourites and the names you gave, for every game, one you deleted included. It holds no game and nothing of your PC. A quick save is the memory of the machine at that moment, with what the game or a BIOS had put in it.
**One exception, the Amstrad CPC:** its games save on their own disk, so the file holds the disks they saved on, with the game on them, and their quick saves can hold them too. A disk
on which nothing was written is not in it. The app says so when it writes the file: keep that file for yourself.

A save that is already on the phone is never replaced without you: it is listed with both dates, and you tick those that the copy replaces. Nothing else changes when the file is damaged or is not a copy.
The app's own settings (language, theme, order) are not in it, and saves do not go to the PC's games.

## Your network

Nothing goes through the Internet: the PC talks to the phone directly, only while the phone shows « My PC » or a transfer. A PC that did not
type the number can neither send nor take anything, and the number serves once. From then on, each side proves to the other that it is the one you connected, without saying the
secret they share: what somebody overhears cannot be used again. Of itself the PC says its name, its list of games and its window's colours. What is sent is **not encrypted**: somebody who listens on your Wi-Fi could
read it. Use it at home, not on a public network. « Forget my PCs », on the same page, asks for the number again.

## Report a problem

Menu › About › « Report a problem… » prepares a text: the phone's model, its Android, and what the last game said. Share it on
[Discord](https://discord.gg/VZeJYfNZgz) or in a [GitHub issue](https://github.com/ArthurReboulSalze/RetroRecomp/issues) with the game's name and what you saw.
Nothing is sent by itself. Never attach a ROM.
