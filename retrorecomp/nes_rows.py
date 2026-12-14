"""The NES games of a Zapper or a Four Score, by their own titles (nes_catalog.py says what they are and where the lists come from).

No stamp hashes this module (stamp_inputs.INTERFACE_MODULES): each game's request holds what its conversion uses of these
tables (request_rows.py), so a row added, changed or removed converts that game again and no other, and a game without a row
is reached by no edit here. Data only: keep code and rules that reach every game out of this module.
"""

# Licensed games that support the Zapper as an option, and the pad-game multicarts with a Zapper game on them: the pad plays the
# game (the host kit starts them with pad aiming Off, RR_NES_ZAPPER_OPTIONAL; the mouse still aims the Zapper).
ZAPPER_OPTIONAL = (
    "Operation Wolf", "Mechanized Attack", "The Adventures of Bayou Billy", "Adventures of Bayou Billy, The",
    "Track & Field II", "Laser Invasion", "The Lone Ranger", "Lone Ranger, The", "Day Dreamin' Davey",
    "Mad City", "Super Mario Bros. + Duck Hunt", "Super Mario Bros. + Duck Hunt + World Class Track Meet",
)

ZAPPER_TITLES = (
    # Licensed games that need the Zapper
    "Duck Hunt", "Hogan's Alley", "Wild Gunman", "Gumshoe", "Gotcha! The Sport!", "Shooting Range", "Freedom Force",
    "To the Earth", "Barker Bill's Trick Shooting",
    # Licensed games that support it as an option, and the multicarts (above)
    *ZAPPER_OPTIONAL,
    # Unlicensed games that support it
    "Baby Boomer", "Chiller",
    # Aliases the converter already carried
    "LaserScope",
)

FOUR_SCORE_TITLES = (
    # Games written for the NES Four Score / NES Satellite (two extra controllers on the two ports), by their own titles.
    # Facts only, as for the Zapper above; a revision, hack or translation whose file name is not one of these titles and whose
    # header does not name the adapter runs with two controllers, as before. The list is the one the adapter's games are known
    # by; a title is only a request for the Four Score (the game reads the signature or it does not, and then plays as ever):
    # docs/UPGRADES.md says which titles were run on a dump.
    "Bomberman II", "Danny Sullivan's Indy Heat", "Gauntlet II", "Greg Norman's Golf Power", "Harlem Globetrotters",
    "Kings of the Beach", "M.U.L.E.", "Monster Truck Rally", "NES Play Action Football", "Nintendo World Cup",
    "R.C. Pro-Am II", "Rampart", "Roundball: 2-on-2 Challenge", "Smash T.V.", "Super Off Road", "Ivan 'Ironman' Stewart's Super Off Road",
    "A Nightmare on Elm Street", "Nightmare on Elm Street, A", "Top Players' Tennis", "Championship Bowling", "Arch Rivals",
)
