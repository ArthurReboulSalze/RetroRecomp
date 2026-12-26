"""The window's question about the BIOS of the Neo Geo games about to be converted, and its answer (bios_choice.py). It is for every player
whose own BIOS is set, at their first Neo Geo conversion, and for one with none set who made some of these games with their own BIOS; one
who chose already, in Options too, is not asked (Arthur, 26 December 2026).

The window asks `ng_firmware_question` before `copies` and the conversion. A card closed without an answer saves nothing: the
conversion goes on with the player's own BIOS (with none set, those games are left as they are: bios_choice.waits), and the question comes
again next time."""
from __future__ import annotations

from . import bios_choice
from .ui_bridge_games import background

NO_QUESTION = {'ask': False, 'games': 0, 'saves': ''}


class BiosServices:
    """Mixed into the Bridge (`items`, `saved`, `line`, `compiled_inventory`, `chosen_games`, `set_preferences`)."""

    @background
    def op_ng_firmware_question(self, keys, where='queue'):
        """{'ask', 'games', 'saves'}: whether to ask, for the rows `keys` of the queue (`queue`) or of Compiled Games (`games`); how
        many of these games were made with the player's own BIOS (0: none is made yet); what becomes of their scores with the free one
        (`carried`, `fresh`, '' = no such game)."""
        choice = bios_choice.of('ng')
        if choice is None or self.line is not None or bios_choice.answer(choice, self.saved) is not None:
            return dict(NO_QUESTION)
        try:
            keys = list(keys)
            if not self.has_neo_geo(keys, where):
                return dict(NO_QUESTION)
            made = sum((bios_choice.of_game(game) or bios_choice.of_export(game.system, game.executable)) == bios_choice.OWN
                       for game in self.games_made(keys, where))
            if not made and not bios_choice.own_set(choice, self.saved):
                return dict(NO_QUESTION)
        except Exception as error:              # never in the way of a conversion
            from .game_logs import swallowed
            swallowed('the BIOS question', error)
            return dict(NO_QUESTION)
        return {'ask': True, 'games': made, 'saves': '' if not made else 'carried' if choice.saves else 'fresh'}

    def queue_rows(self, keys) -> list:
        from .ui_bridge import QUEUE_LOCK
        with QUEUE_LOCK:
            return [self.items[key] for key in keys if key in self.items]

    def has_neo_geo(self, keys, where) -> bool:
        return any(row.system == 'ng' for row in (self.chosen_games(keys) if where == 'games' else self.queue_rows(keys)))

    def games_made(self, keys, where) -> list:
        """The Neo Geo games of these rows that are already made."""
        if where == 'games':
            return [game for game in self.chosen_games(keys) if game.system == 'ng']
        items = self.queue_rows(keys)
        wanted = {item.sha256 for item in items if item.system == 'ng' and item.sha256}
        made = {game.identity: game for game in self.compiled_inventory.snapshot() if game.system == 'ng' and game.identity in wanted}
        return list(made.values())

    def firmware_of(self, game) -> dict:
        """The card's line: {'firmware': {'id', 'label'}}, or {} for a machine without the choice or a report that does not say."""
        value = bios_choice.of_game(game)
        return {'firmware': {'id': value, 'label': bios_choice.label(game.system, value, self.tr)}} if value else {}

    def op_ng_firmware_answer(self, choice):
        """The card's answer: it is the setting from now on, and the question is not asked again."""
        known = bios_choice.of('ng')
        if known is None or choice not in known.values():
            raise ValueError(f'unknown BIOS choice: {choice}')
        self.set_preferences({known.option: choice})
        return {'value': choice}
