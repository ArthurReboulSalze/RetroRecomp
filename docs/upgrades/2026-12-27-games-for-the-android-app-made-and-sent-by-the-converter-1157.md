## Games for the Android app, made and sent by the converter (1.15.7)

In development, not offered to players: « My phone » and « Convert for Android » appear only where the Android kit can be had, and that kit is not
published yet.

- **Made on the computer, kept there.** Asked for with a right-click on a game or on a ROM of the queue, or ticked on the phone. A ROM gives both games
  from one conversion, and the queue keeps that choice. The Android version stays in `datas/android`, about 3 MB a game.
- **Sent by itself.** The app listens as soon as it is open, never while a game is played: what was asked for on the computer comes without a tick, and a
  newer version takes the place of the older, its save kept. A game deleted on the phone does not come back by itself; an Android version removed on the
  computer leaves the phone's game alone. After an update of the converter nothing is made again by itself.
- **A number, once.** The phone shows it, the player types it in « My phone ». It serves once and ends with the phone's address, the only place the
  computer says it to. A computer that was not paired sends nothing to the phone and gets nothing from it; a known phone proves that it is the same
  before anything is said to it. Nothing is encrypted. Read by two people who did not write it; `arm64/android/app/check_link.py` runs the app's own
  network code against the converter's.
- **The Android kit** is packed from Android's public source repositories, with the terms of each part ([THIRD_PARTY_NOTICES](../THIRD_PARTY_NOTICES.md)).
- **The app is a beta,** a download of its own: [ANDROID.md](ANDROID.md).
- **The computer's games are not touched:** the Android version is made in a folder of its own, with the same core, firmware and video standard.
- **Windows and Linux,** with the compiler the converter already has. Linux needs Retro-Anvil.
- **In a gun game,** the pad drawn on a phone's screen has no cross, by default; Options, Misc, « Touch pad » brings it back.
- **What moves:** the **host stamp** of every machine, for the « Touch pad » row (with the menus by finger, above). Nothing else: the new
  modules and `assets/android/` are in no stamp.
- **From Android 10 on,** tried on a phone that is not rooted (Android 10) and on Android 15.
- **Tried** from the real window, on Windows and on Linux, to a real phone; each of the twelve machines made on Windows and started there.
- **Not tried:** an Android from 11 to 14, games on several discs, the machines outside `android_build.MACHINES`.
