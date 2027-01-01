"""Which start script of the engine's own repository a .mgw game is started with. MIT, Retro-Recomp.

A .mgw begins with a start script (`main.bs`). The files in circulation are older than the engine at its pin: in some of them the script hands the
engine nothing back and then reads a table it no longer returns, and the drawn cross and action buttons of most answer no press, because the
original program was dragged by them. The engine's author rewrote these scripts (gw-libretro, `games/<name>/main.lua`, zlib licence) with the place,
the name and the key of every button. The player's file keeps its game script, pictures and sounds; only this start is replaced.

One row per game script, by the SHA-256 of its `unit1.bs` (gamewatch_rom.Simulation.script_sha256), written after the game was run with it, every
button pressed. A game with no row starts with its own script. This is data about one game: each game's request holds its own row
(`request_identity`), so a row added or changed converts that game alone again.
"""
from __future__ import annotations

from dataclasses import dataclass

# Donkey Kong Jr. (Nintendo, Panorama Screen): where the game speeds up, its script says `math.floorself.timer_game` for `self.timer_game` (a slip of the
# tool that converted it): that step failed, and the game never got faster. The name is given its meaning before the game starts.
FLOOR_OF_SELF = """system.loadunit( 'math' ).floorself = setmetatable( {}, {
  __index = function( _, name ) return system.loadunit( 'unit1' ).form1[ name ] end
} )
"""

# Some scripts look one cell past the end of a table. The original program read its neighbouring memory there and went on; the script engine has nothing
# there and ends that step of the game, with what was left to do in it. The cells outside read as `value`, and what is written there is lost. (These games
# seemed to stop for good there, Tron with its sound going on: that was the engine's own fault, repaired in gamewatch_build.EDITS. Without these rows they
# now lose the one step, 1 January 2027.)
OUTSIDE = """local outside = setmetatable( {{}}, {{ __index = function() return {value} end, __newindex = function() end }} )
local inside = {{ __index = function() return {value} end }}
for _, row in pairs( system.loadunit( 'unit1' ).{table} ) do setmetatable( row, inside ) end
setmetatable( system.loadunit( 'unit1' ).{table}, {{ __index = function() return outside end }} )
"""
NOTHING_THERE = OUTSIDE.format(table='aitems', value=0)      # Hot Line, Engine Room: no object where the player's character stands outside the rooms
WALL_AROUND = OUTSIDE.format(table='agrid', value=3)         # Tron: both kinds of wall around the light cycles' grid, so that the other one turns back
# Donkey Kong Jr., three consoles with one script: the coconut asked for, once it has fallen, at a place where it has no picture.
NO_COCONUT = """setmetatable( system.loadunit( 'unit1' ).aim_coconut, { __index = function() return {} end } )
"""


@dataclass(frozen=True)
class Start:
    """`script`: the engine's folder of the game. `edits`: (old, new) texts of that script, for a file whose game script has older names. `before`: Lua
    that runs first."""
    script: str
    edits: tuple[tuple[str, str], ...] = ()
    before: str = ''

    def identity(self) -> str:
        """What the game's request holds: the script's name alone, or with a digest of what this row changes."""
        if not self.edits and not self.before:
            return self.script
        import hashlib
        return self.script + '-' + hashlib.sha256(repr((self.edits, self.before)).encode('utf-8')).hexdigest()[:12]


OWN = Start('')
START_SCRIPTS = {
    '1f06d701a58398fe75340f8d150d797fa137ca4b86bbdbcb3cebc25c9a4988ef': Start('armorbtl'),       # Armor Battle (Mattel Electronics)
    '2d57fef5b2c48c8f2e1797bf68ee6a915a21153d37425b412aee95dc51fba29b': Start('banana'),         # Banana (VTech, Time and Fun)
    '54733ea99801e8485904df425f50e7a152f48ac4a6d2f4b6856aeddf0ec79978': Start('baseball'),       # Baseball (VTech, Explorer Time and Fun)
    'e8b11276c922d67805ae798bd0c4e19cfcd9e0dd000f2760f11a76dcbb537590': Start('bombfgt'),        # Bomb Fight (VTech, Mini Time and Fun)
    '886cfe3beedcfbc4ca1c66f8c5014e807b9f751771f91cf57da50ffabad1408e': Start('caccial'),        # Caccia al Ladro (VTech, Mini Time and Fun)
    '119f1c14e70fa0e8eda1757ac12eb2683eb5a6bd2787b06a2f0dae39f6963c1b': Start('cessatef'),       # Cessate il Fuoco (VTech, Mini Time and Fun)
    '8e050b6998c9dedfc847b1ff2b09e6b86fee9c837c9bb16a46aa5733097c7860': Start('chickyw'),        # Chicky Woggy (VTech, Arcade Time and Fun)
    '2291f19f12bfc6e9b5868e868eb33d03b03975e030aab6c8c6d1dee67452f1b9': Start('chickywt'),       # Chicky Woggy (VTech, Electronic Tini-Arcade)
    '890743645b02f0bafc5ab3c81ece7741cbdf0db4f4d2736165d74172573e6321': Start('condor'),         # Condor (VTech, Time and Fun)
    'd779c8ef3f17f894490c3763904c026d0797511588550cb51283059667ca2d8a': Start('crazycwt'),       # Crazy Chewy (VTech, Electronic Tini-Arcade)
    'dcfca7fb868e6513dc36817bdffed5d7033a93f71cee3ed4f4869e590927a37c': Start('defendo'),        # Defendo (VTech, Explorer Time and Fun)
    '0ec7798ea9be16cd7eeff1bb2ea22782589feeb173c6a632f28ef6e6107dd0c9': Start('dkongc'),         # Donkey Kong (Coleco)
    'aa0668d3c42e96806c15de501ca662224cc9edd263c9d018f21a9e47225d1ad3': Start('dkong'),          # Donkey Kong (Nintendo, Multi Screen)
    '2f1daac8621cd281ff5558c26ab9d37fd8a2cf85e57b619f545e48713608e83c': Start('dkongcrp'),       # Donkey Kong Circus (Nintendo, Panorama Screen)
    '82a9e7eb68aa8a298118e1542cf66a01b836f42949ed4f0035e8e2669bd7f0bd': Start('dkong2'),         # Donkey Kong II (Nintendo, Multi Screen)
    '9829a427fd29ede5cc471ea5e3bfc1ea881b432761722b37964e5a4949de39fa': Start('dkongjrc', before=NO_COCONUT),  # Donkey Kong Jr. (Coleco)
    'fe54e68ced22b3410a6489d5ee8ddf9e41992f12d615b8048d971995a9b19afc': Start('dkongjrp', before=FLOOR_OF_SELF + NO_COCONUT),  # Donkey Kong Jr. (Nintendo, Panorama Screen)
    '5d835d5e9cb04b18dd7cd12fa8c85504ba21c5a4fa244af29e99a06df02a7270': Start('dkongjrt', before=NO_COCONUT),  # Donkey Kong Jr. (Nintendo, Table Top)
    '16c83f28d93c4d315e965926649251365321b918b1639b985653e21ae236c16b': Start('dnd'),            # Dungeons and Dragons (Mattel Electronics, Arcade Action Series)
    '4c537312b79a49028b8c396d97ace4ca2138c26d47065fe081ed9a8e8516ddd1': Start('egg'),            # Egg (Nintendo, Wide Screen)
    '42c44e3b59c738832d7be7174ed652904a00e6b24c7875eea3c920dac2653ee2': Start('enginer', before=NOTHING_THERE),  # Engine Room (VTech, Explorer Time and Fun)
    '896d244a2187b2b3c51c6712a8bbfb085383e0660c290bfa421558b99011071e': Start('escape'),         # Escape (VTech, Time and Fun)
    'e9279d1dcaa405f61d57fc89a9d4225bb04002fe3a1bffdec6aea59b1c665e5c': Start('egg-mg13'),       # Explorers of Space (Elektronika)
    'c80959f1524ab8aead08813bb752d00bf8fe7c8bc23d129773754abaaa424d37': Start('egg-mg18'),       # Fowling (Elektronika)
    'fab3c48fa5c9b6bc7293b18e069463bc2c6982541c4269bf70fae8b7ccddf3f1': Start('galaxyii', edits=(('unit1.pfs_', 'unit1.pfs'),)), # Galaxy II (Epoch)
    'ad24900a45bead7256653b6fd76567c5e5b280daea791e599e89d4e98377b996': Start('grabman'),        # Grab Man (unknown manufacturer, Game and Time)
    'e54ff0daa8763265c7bb2a29e791b71a3d0128eec9091f4540ae82fa0bb445a4': Start('hippot'),         # Hippo Teeth (VTech Mini Time and Fun)
    '9625b3793401573132478d9f750c189f52ab99813eb3d0a5e3d848f9aac6e2e2': Start('hippots'),        # Hippo Teeth (VTech, Sporty Time and Fun)
    'aa0d7fbdef223ebcd7505fcc216a1f9fa49c49de3cb6fa9787bf458175e1391f': Start('hotline', before=NOTHING_THERE),  # Hot Line (VTech Mini Time and Fun)
    '1ba9bbe5d28ddd086e0aa56f357bca04fc27ffe1d19b933ea7e8f853f9b73bba': Start('hotlines', before=NOTHING_THERE),  # Hot Line (VTech, Sporty Time and Fun)
    '1b3a92528d3947368fbc64d37360f3f801aacd4c3c813bfaab93b0f54f6ece8a': Start('lasvegas'),       # Las Vegas (Bandai, LCD Game Digital)
    'a01a9c8d4178be6242ad9ee2c6f06e3935d845d65f5de7031703b44a336fa3ba': Start('lifeboat'),       # Lifeboat (Nintendo, Multi Screen)
    '0a8a46dbfacb4c2c36031c6c251cffb120eb2e7a663c65bd80ad988a4185baaf': Start('mariobro'),       # Mario Bros. (Nintendo, Multi Screen)
    '9213d43e7c2528ef6b1610d113e909a1ed92d535e42d5b62d868d8c906354b44': Start('mariosba'),       # Mario's Bombs Away (Nintendo, Panorama Screen)
    '6691a3be9b0f3d727fb853dcd520bd61f94b3b78986eb14694517bb43a456fca': Start('mickeymp'),       # Mickey Mouse (Nintendo, Panorama Screen)
    'd9bd909961a21bb0de1bf8c4d1478a38f7b84d5cf887263ed8b92f4615c81176': Start('mickeymw'),       # Mickey Mouse (Nintendo, Wide Screen)
    '6824c43de39d86ce7d3279cbd1fa37cba16de19d368372cb40d60f80b834c80f': Start('monkey'),         # Monkey (VTech, Time and Fun)
    'c3977948a6553f99af5b10d6601e5daaa1e138914fa8740d0de27aca63c040f0': Start('monkeyj'),        # Monkey Jump (VTech, Arcade Time and Fun)
    '0c2afc4e76585f6f03b2141a27f1028ae2f2e330a39652af83ab4d6ef04462d3': Start('motorcr'),        # Motor Cross (Queentex)
    '2149a8b0d259af82f4a5094a0b5fb66e22c3be1c8fed22fbd1671ae062fd59d8': Start('pacmant'),        # Pac Man (Tomytronic)
    'f9fcf4083bfff8ea743cad87f99d79601d3f2f5fe2b416141b67ffc1c0d3bfe0': Start('pancake'),        # Pancake (VTech, Time and Fun)
    '2b1783dcc9cf1bfa29a070c4ef76a97c63e75f3610992b2879a19bcb90c8c624': Start('parachut'),       # Parachute (Nintendo, Wide Screen)
    '0af67520363bc5cf393fffac336bc3be58a5bb82ccc9cf301132561528b109d0': Start('pirate'),         # Pirate (VTech, Time and Fun)
    '41e2aff2d807d439898d98aeba788d66eabde99335191a62c73ccab205de021b': Start('rollerc'),        # Roller Coaster (VTech, Explorer Time and Fun)
    'be3128d364ae50c52a972de47433fe68e04480e9dd98e99a99b54000b6bdcda3': Start('safari'),         # Safari (VTech, Time and Fun)
    'f19f2c30198566392d0f8d32e0e94318e70e48dea9d02a7fa5769135b0411f35': Start('sleepwlk'),       # Sleep Walker (VTech, Time and Fun)
    'd774c411ed7cbfa777a15174a978cab418640bd224f013022f04eb29ca3e091f': Start('snoopyp'),        # Snoopy (Nintendo, Panorama Screen)
    '9965ba844449bd169ea1355abac37d8c902b73a6c88d62f49110192f2826c2a5': Start('snoopyt'),        # Snoopy (Nintendo, Table Top)
    'a715fe0c9aeae69fcf685ed144d6e58128e5febbcd92ae6be01ce34504a98db7': Start('snoopytn'),       # Snoopy Tennis (Nintendo, Wide Screen)
    '69999c1237037b2feeb73cd50034b088d573b6865c39a6111ac65970b7ab329b': Start('subchase'),       # Sub Chase (Mattel Electronics)
    'bbbf29a7c55a76e0fe57986a29bae0afe7471ecd8c100bc64617210ed7601596': Start('tennisms'),       # Tennis Menace (VTech, Sporty Time and Fun)
    '961e49b099d2088a88d5a4d59ae1a41702e87274e609ac9df4a8b4269ac64a01': Start('towering'),       # Towering Rescue (Gakken, LCD Card Game)
    'fd8f141d5e96a64c5898211a0467a445da965000b40d6b8133edd74ebb99825a': Start('tron', before=WALL_AROUND),  # Tron (Tomytronic)
    'e0f0708dde27d63cd6ba49a0cf6479842960fc5125ad4b8cc10ce16c1b4e2f57': Start('turtlebr'),       # Turtle Bridge (Nintendo, Wide Screen)
}


def start_of(script_sha256: str) -> Start:
    """The start of a game, `OWN` (an empty name) when it starts with its own script."""
    return START_SCRIPTS.get(script_sha256, OWN)
