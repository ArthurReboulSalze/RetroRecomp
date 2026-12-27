"""The reviewed per-install tables of the Amiga (500 and 1200): slaves that need a 68020, route answers and stops, installs
that keep the normal CPU speed. Numbers about an install or a slave, never its bytes.

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): each game's request holds what its conversion uses of these
tables (request_rows.py), so a row added, changed or removed converts that game again and no other, and a game without a row
is reached by no edit here. Data only: keep code and rules that reach every game out of this module.
"""

# Slaves that need a faster processor than the 68000 and do not say so in their flags, by the SHA-256 of the slave file. Each was run on
# both machines (13 December 2026, or the date said): no picture on the Amiga 500, the game on the Amiga 1200.
SLAVES_FOR_A_68020 = {
    '6dd9704f2308e00a900bf04a6848338bcd90fcad9704a7e9b8029864a99577a4': 'BMX Simulator: its OSEmu runs TRAPEQ, an instruction of the 68020',
    '286e7dcb077988fcc698026f4b77a8fb75caa5ef11d883e490fcae9c5e147c77': 'Suspicious Cargo: takes 8 bytes off an exception frame, 6 on a 68000',
    '8e1808647d7db44aa6eb2713c98ec5afb1ec609d16dbebc6bef5589139d2e12d': 'Raider: waits for line 0 in a loop a 68000 is too slow for',
    # Both on 27 December 2026 (players' reports 323 and 349).
    '0a0fc08b2798d6148f66ae2f352b9e5a17efca8543df2a22da245a35217983da': 'Fusion: its start-up code writes at an odd address, which stops a 68000',
    '5f057824c61b8d4d173a96e255f5f64440868529055f37054b24f928644fec30': 'Steel: writes at an odd address after closing a file, which stops a 68000',
}

# Installs whose routes must first answer a screen no generic script passes, by the install's SHA-256 (numbers about an install,
# never its bytes): the frames a route needs at least, the answer, the frame from which the generic route follows it, and the
# kinds of event the generic route must leave out (`drop`). Every route of such an install starts with the answer. The answer is
# the input the game's owner would give; a protection is never patched or skipped.
# Monkey Island 2 (its "lame-o" copy protection takes any recipe digits, then a box clicked with the mouse; Arthur, 12 Nov).
# Another World (FR) (its code wheel, answered with the joystick: three submissions; the lead, 13 Nov). Its slave maps the left
# button, C and port 1's second button to the access-code screen, which ends the game's threads before the protection has passed,
# so its generic routes leave the mouse out.
# Lemmings (Image) (its menu: after the intro, the pointer moved onto "1 PLAYER" and clicked, then the level's briefing clicked).
ROUTE_ANSWERS = {
    'f9811f6041b178fa9669cb3508137ebd65ae7bc5eedc334f4f2591268a112596': {
        'frames': 7000, 'then': 3100,
        'events': ([(1900, 1906, 'key', 0x44, 1)] + [(2200 + 50 * n, 2206 + 50 * n, 'key', code, 1) for n, code in enumerate((1, 2, 3, 4))]
                   + [(2450, 2456, 'key', 0x44, 1), (2800, 2814, 'mouse', 0, 3), (2850, 2872, 'mouse', 1, 6), (3000, 3006, 'mouse', 2, 1)])},
    '87f9ecbba2c2ef98bb9cc806f58e60c3f4be0f99f218d356079c8369df7caf9b': {
        'frames': 7000, 'then': 1500, 'drop': ('mouse',),
        'events': [(begin + f, begin + f + 8, 'joy', bit, 1) for begin in (500, 900, 1300)
                   for f, bit in ((0, 4), (20, 4), (40, 4), (60, 4), (100, 3), (130, 3), (160, 3), (200, 4))]},
    '37b8afa13b085e804015599e9f67833a9dbdcdbead90438f9a46a2a6aeda21c5': {
        'frames': 7200, 'then': 4800,
        'events': [(3600, 3614, 'mouse', 0, 3), (3600, 3627, 'mouse', 1, 6), (3660, 3666, 'mouse', 2, 1), (4200, 4212, 'mouse', 2, 1),
                   (4500, 4512, 'mouse', 2, 1)]},
}

# What the routes of an install are known to stop on before play, by the install's SHA-256: words about a game, never its bytes, read on the
# captures of a panel and carried into the report's `route_warnings` (gate G9 names each panel game whose routes do not reach play, with
# its reason). It changes nothing a conversion does: no route is chosen from it.
ROUTE_STOPS = {
    'f9811f6041b178fa9669cb3508137ebd65ae7bc5eedc334f4f2591268a112596':
        "Monkey Island 2: the routes answer its protection and then play its opening (the LucasArts logo, the credits, Scabb Island, the campfire story); "
        "the 18,000-frame route ends in that story, before the first scene the player controls (Escape, which skips a scene, is not among the route's keys)",
}

# The second joystick on the proof routes, by the install's SHA-256: the main route of an install listed here is its two-player route, the
# inputs two players give (player 1's joystick `joy` chooses two players in the game's menu, then `joy2`, port 1's joystick, the second
# player's, which takes the port from the mouse when it is used), so that a two-player path runs on the fresh reference and the native game
# alike. Reviewed data; the exploration and long routes, and every route of another install, do not change. In play no table is needed:
# port 1 follows the device used last (amiga_session.cpp, rr_amiga_joystick2).
# Lotus 2 (the menu's PLAYERS row set to two, GAME, then a split-screen race: both players accelerate, each steers a little; 14 Nov).
ROUTE_PLAYER2: dict[str, dict] = {
    '827a20e727a7825848febba8cf2afdc9fa94d73072b5865f303bacc917edbfb1': {
        'events': [(600, 608, 'joy', 4, 1), (1000, 1008, 'joy', 0, 1), (1060, 1068, 'joy', 0, 1), (1120, 1128, 'joy', 4, 1),
                   (1180, 1188, 'joy', 1, 1), (1240, 1248, 'joy', 1, 1), (1300, 1308, 'joy', 4, 1), (1700, 3600, 'joy', 4, 1),
                   (1700, 3600, 'joy2', 4, 1), (2200, 2260, 'joy2', 2, 1), (2600, 2650, 'joy', 3, 1), (3000, 3060, 'joy2', 3, 1)]},
}

# The installs that need the normal CPU speed, by the install's SHA-256, with what breaks when it is raised (a timing loop, music tied to the
# CPU's speed, a Blitter not waited for). Reviewed data, added only once a game has been seen to break at x2 or x4: the game's CPU row then
# stays at Normal and says so (RR_AMIGA_CPU_STOCK_ONLY). WHDLoad has no flag for it, and every other game offers the choice (HOST_KIT D14's
# exception, 15 November 2026). The conversion's routes and checks run at the normal speed for every game.
CPU_STOCK_ONLY: dict[str, str] = {}
