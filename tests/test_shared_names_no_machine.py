"""A file every machine owns names no machine (stamps after 1.15.0, P5; Arthur, 7 December 2026).

A file owned by every machine (`stamp_inputs.ALL`) or by a whole family (`family:*`) is in every one of their stamps: a
machine's case written there moves everyone's (5b4ddb7c moved every host stamp to teach metadata.py the Mega-CD's guns). A
machine's own facts are values of its profile; what a profile does is an optional method read with `getattr`, never a new
base hook (systems/registry.py, freshness.request_parts).

The test reads the code of those files, comments and docstrings left out, and fails when a machine id appears as a text that
the reviewed list below does not hold: the older consoles' branches, kept until they move to their profiles. A new machine
adds nothing to it. The public names of `systems/hooks.py` are pinned the same way: a new base hook is a decision.
"""
import ast
import importlib.util
import re
import unittest
from pathlib import Path

from retrorecomp import compilation_inputs as inputs
from retrorecomp import stamp_inputs
from retrorecomp.systems import ALL_PROFILES

ROOT = Path(__file__).resolve().parents[1]
# The machine ids a shared file still names (reviewed 7 December 2026): the first consoles' branches in the converter's
# trunk. They may shrink, never grow; a new machine's id is never added here.
REVIEWED = {
    'retrorecomp.artwork': {'sms', 'ng'},
    'retrorecomp.console16_optimization': {'md', 'snes'},
    'retrorecomp.console16_state': {'md', 'snes'},
    'retrorecomp.core': {'sms', 'gg', 'gb', 'nes', 'md', 'snes'},
    'retrorecomp.feedback': {'gb', 'nes'},
    'retrorecomp.knowledge': {'snes', 'ng'},
    'retrorecomp.library': {'sms'},
    'retrorecomp.metadata': {'sms'},           # the default of game_metadata's system_id
    'retrorecomp.path_profiles': {'sms', 'gg', 'gb', 'nes', 'md', 'snes', 'ng', 'x68', 'cps1'},
    'retrorecomp.systems.console16': {'md', 'snes'},
}
# The base hooks of every profile (systems/hooks.py, a game input of every machine), reviewed 7 December 2026.
BASE_HOOKS = ('available', 'check_sample', 'convert', 'declared_notice_files', 'default_video_mode', 'experimental',
              'identify_content', 'identify_path', 'knowledge_identity', 'load_bodies', 'option_key_names', 'options_tab',
              'read_rom', 'refine_match', 'request_identity', 'simulation_files')


def shared_files() -> list:
    """The inputs owned by every machine or by a whole family."""
    families = {stamp_inputs.ALL, *(owners for owners in stamp_inputs._FAMILIES.values())}
    return sorted({name for owners, names in stamp_inputs.INPUTS.items() if owners in families for name in names})


def python_texts(name: str) -> set:
    tree = ast.parse(Path(importlib.util.find_spec(name).origin).read_text(encoding='utf-8'))
    documents = {id(node.body[0].value) for node in ast.walk(tree)
                 if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body
                 and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return {node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in documents}


def c_texts(name: str) -> set:
    text = (ROOT / name).read_text(encoding='utf-8', errors='replace')
    text = re.sub(r'//[^\n]*', '', re.sub(r'/\*.*?\*/', '', text, flags=re.S))
    return set(re.findall(r'"([^"\\\n]*)"', text))


class SharedNamesTests(unittest.TestCase):
    def test_a_file_every_machine_owns_names_no_new_machine(self):
        ids = {profile.id for profile in ALL_PROFILES}
        found = {}
        for name in shared_files():
            if name.startswith('retrorecomp.'):
                texts = python_texts(name)
            elif name.endswith(('.c', '.h', '.inc', '.cpp', '.hpp')):
                texts = c_texts(name)
            else:
                continue
            named = texts & ids
            if named:
                found[name] = named
        extra = {name: sorted(named - REVIEWED.get(name, set())) for name, named in found.items()
                 if named - REVIEWED.get(name, set())}
        self.assertEqual(extra, {}, 'a machine\'s case belongs to its profile (a value, or an optional method read with getattr)')
        # The list only shrinks: an entry nobody needs any more is removed.
        stale = {name: sorted(allowed - found.get(name, set())) for name, allowed in REVIEWED.items()
                 if allowed - found.get(name, set())}
        self.assertEqual(stale, {})

    def test_the_base_hooks_are_the_reviewed_ones(self):
        from retrorecomp.systems import hooks
        public = sorted(name for cls in vars(hooks).values() if isinstance(cls, type) and cls.__module__ == hooks.__name__
                        for name in vars(cls) if not name.startswith('_'))
        self.assertEqual(public, sorted(BASE_HOOKS), 'a new base hook moves every game stamp: make it an optional method '
                                                     'of the profiles that need it, read with getattr')


if __name__ == '__main__':
    unittest.main()
