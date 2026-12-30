"""The window's question about the BIOS of the games about to be converted, and its answer, for the machines that have the choice
(bios_choice.CHOICES), one machine at a time. It is for a player who made some of these games with their own BIOS: a game never made takes
the free one, and nothing is asked. One who chose already, in Options too, is not asked (Arthur, 26 and 27 December 2026).

The window (gui/src/firmware_app.rs) asks `firmware_question` before `copies` and every conversion that would start a line. A card closed
without an answer saves nothing and converts nothing, and the question comes again next time. What joins a running line is not asked about: it
takes that line's BIOS. Once a machine is answered the window asks again: another one may have its own question."""
from __future__ import annotations

from pathlib import Path

from . import bios_choice
from .ui_bridge_games import background

NO_QUESTION = {'ask': False, 'machine': '', 'option': '', 'games': 0, 'saves': '', 'console': False}


def console_mode(choice, saved: dict, made) -> bool:
    """Whether the player's own Neo Geo BIOS has the console mode (AES, F11), which goes away with the free one: in the archive set, or in a game of
    `made`. True when the archive set, or a game's report, cannot be read: it cannot be told then."""
    from .bios_tree import lookup
    from .compiled_games import read_json
    from .paths import selected_bios_path
    own = selected_bios_path(saved.get(choice.path)) or lookup([choice.path]).get(choice.path)
    try:
        return bool(own and 'aes' in choice.validate(Path(own))
                    or any((read_json(game.report).get('runtime_modes') or {}).get('aes_available') is True for game in made))
    except (OSError, ValueError, TypeError, AttributeError):
        return True


class BiosServices:
    """Mixed into the Bridge (`items`, `saved`, `line`, `compiled_inventory`, `chosen_games`, `set_preferences`)."""

    @background
    def op_firmware_question(self, keys, where='queue'):
        """{'ask', 'machine', 'option', 'games', 'saves', 'console'}: whether to ask, for the rows `keys` of the queue (`queue`) or of
        Compiled Games (`games`), or for a room's reconversion (`room`: the host's pick, or no key for a guest's own export); the first
        machine with something to ask, and its setting, which names the card's words; how many of its games were made with the player's own
        BIOS (0: nothing is asked); what becomes of their saves with the free one (`carried`: the scores are taken over; `kept`: the save
        file is the same one; '' = no such game); whether the player's BIOS has a console mode of its own, which the free one replaces."""
        choices = {system: bios_choice.of(system) for system in bios_choice.CHOICES} if self.line is None else {}
        waiting = {system: choice for system, choice in choices.items() if choice is not None and bios_choice.answer(choice, self.saved) is None}
        if not waiting:
            return dict(NO_QUESTION)
        try:
            keys = list(keys)
            if where == 'room':
                entry = self.mp_entry(keys[0]) if keys else (self.mp_own_answer() or {}).get('entry')
                keys, where = [entry.key] if entry is not None else [], 'games'
            there = self.games_made(keys, where, waiting)
            for system, choice in waiting.items():
                made = [game for game in there if game.system == system
                        and bios_choice.made_with_own(system, bios_choice.game_report(game), [game.executable])]
                if made:
                    return {'ask': True, 'machine': system, 'option': choice.option, 'games': len(made),
                            'saves': 'carried' if choice.saves else 'kept',
                            'console': system == 'ng' and console_mode(choice, self.saved, made)}
        except Exception as error:              # never in the way of a conversion
            from .game_logs import swallowed
            swallowed('the BIOS question', error)
        return dict(NO_QUESTION)

    def queue_rows(self, keys) -> list:
        from .ui_bridge import QUEUE_LOCK
        with QUEUE_LOCK:
            return [self.items[key] for key in keys if key in self.items]

    def games_made(self, keys, where, systems) -> list:
        """The games of these rows, of the machines `systems`, that are already made."""
        if where == 'games':
            return [game for game in self.chosen_games(keys) if game.system in systems]
        wanted = {(item.system, item.sha256) for item in self.queue_rows(keys) if item.system in systems and item.sha256}
        made = {(game.system, game.identity): game for game in self.compiled_inventory.snapshot() if (game.system, game.identity) in wanted}
        return list(made.values())

    def firmware_of(self, game) -> dict:
        """The card's lines: {'firmware': {'id', 'label', 'scores_wait'}}, or {} for a machine without the choice or a report that does not say."""
        value = bios_choice.of_game(game)
        return {'firmware': {'id': value, 'label': bios_choice.label(game.system, value, self.tr),
                             'scores_wait': bios_choice.scores_wait(game)}} if value else {}

    def op_firmware_answer(self, machine, choice):
        """The card's answer for one machine, `free` or `own`: it is the setting from now on, and the question is not asked again."""
        known = bios_choice.of(machine)
        if known is None or choice not in ('free', bios_choice.OWN):
            raise ValueError(f'unknown BIOS choice: {machine} {choice}')
        value = known.free if choice == 'free' else choice
        self.set_preferences({known.option: value})
        return {'option': known.option, 'value': value}
