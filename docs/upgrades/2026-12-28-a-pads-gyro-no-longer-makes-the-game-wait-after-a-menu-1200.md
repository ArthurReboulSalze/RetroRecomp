## A pad's gyro no longer makes the game wait after a menu (1.20.0)

With the gyro of a DualShock 4 or a DualSense on (light gun and mouse games), each return from a menu, a pause or another window turned it on again, and the pad was asked for its calibration while the game waited, over Bluetooth too. The gyro now stays on until its row is turned off; what the pad turns in a menu still moves nothing. A pad given to another player from the Controls page keeps it on as well, and it goes off with the row.

Seen in SDL's code and checked with made-up pads (`tools/hostkit_guns_selftest.py`); the wait itself was not measured on a real pad.

**What moves:** the host stamps of every machine: a game made before keeps playing, and has the change once it is upgraded or made again. No game stamp.
