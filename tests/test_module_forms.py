"""A module is hashed by its source's syntax tree (stamp label v4; stamps after 1.15.0, P6; the lead's go of 7 December 2026).

A comment, a blank line or a moved line moves no stamp; a change of what the code does moves its owners' stamps. The frozen
converter, which carries bytecode only, reads the forms packaging wrote from the same public sources
(tools/prepare_publication.write_module_forms, checked by audit_executable): computed from sources or read from that table,
every machine's stamps are the same. No ROM, no window, nothing written in the tree.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import compilation_inputs as inputs

ROOT = Path(__file__).resolve().parents[1]


class SourceFormTests(unittest.TestCase):
    def test_comments_blank_lines_and_docstrings_do_not_change_a_form(self):
        source = (ROOT / 'retrorecomp/feedback.py').read_bytes()
        form = inputs.source_form(source)
        moved = (b'# a comment above everything\n\n\n' + source.replace(b'\ndef ', b'\n\n# a note\ndef ')
                 .replace(b'"""', b'"""Another word. ', 1))
        self.assertEqual(inputs.source_form(moved), form)
        self.assertEqual(inputs.source_form(source.replace(b'\n', b'\r\n')), form)

    def test_the_running_python_s_unicode_tables_never_change_a_form(self):
        # repr() escapes what the running Python calls unprintable: chr(0x1FAE9) is printable on 3.14 (Unicode 16.0), escaped
        # on 3.13 (15.1). String constants are dumped as their ascii(), the same on every Python.
        source = ('NAME = "' + chr(0x1FAE9) + chr(0xE9) + '"\n').encode('utf-8')
        form = inputs.source_form(source)
        with patch('builtins.repr', side_effect=lambda value: ascii(value)):
            self.assertEqual(inputs.source_form(source), form)
        self.assertNotEqual(inputs.source_form(b'NAME = "x"\n'), form)

    def test_the_order_of_statements_is_code(self):
        # A shifted line is free; two functions swapped are another program text (and may behave otherwise).
        first, second = b'def f():\n    return 1\n', b'def g():\n    return 2\n'
        self.assertEqual(inputs.source_form(first + b'\n\n' + second), inputs.source_form(first + second))
        self.assertNotEqual(inputs.source_form(second + first), inputs.source_form(first + second))

    def test_a_change_of_what_the_code_does_changes_the_form(self):
        source = (ROOT / 'retrorecomp/feedback.py').read_bytes()
        form = inputs.source_form(source)
        self.assertIn(b'LIMIT = 4096', source)
        self.assertNotEqual(inputs.source_form(source.replace(b'LIMIT = 4096', b'LIMIT = 4097')), form)
        self.assertNotEqual(inputs.source_form(source + b'\nEXTRA = 1\n'), form)
        # A string that is not a docstring is code: an error message changed is a change.
        self.assertNotEqual(inputs.source_form(source.replace(b"'Invalid runtime feedback record.'",
                                                              b"'Invalid record.'")), form)


class StampMovesTests(unittest.TestCase):
    """Through the real stamps: a copy of a listed module stands in for it."""

    def stamps_with(self, module, source: bytes) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / (module.rsplit('.', 1)[-1] + '.py')
            copy.write_bytes(source)
            real = importlib.util.find_spec

            def find_spec(name, *rest):
                return SimpleNamespace(origin=str(copy), loader=None) if name == module else real(name, *rest)
            with patch('importlib.util.find_spec', side_effect=find_spec):
                return {system: inputs.role_stamps(system) for system in ('md', 'snes', 'nes')}

    def test_a_comment_moves_no_stamp_and_a_code_change_moves_its_owners(self):
        module = 'retrorecomp.megadrive_bus'
        source = Path(importlib.util.find_spec(module).origin).read_bytes()
        self.assertIn(module, inputs.manifest_names('md'))
        self.assertNotIn(module, inputs.manifest_names('nes'))
        before = {system: inputs.role_stamps(system) for system in ('md', 'snes', 'nes')}
        self.assertEqual(self.stamps_with(module, b'# a comment\n\n' + source + b'\n\n# the end\n'), before)
        changed = self.stamps_with(module, source + b'\nRETRO_RECOMP_TEST_VALUE = 1\n')
        self.assertNotEqual(changed['md']['game'], before['md']['game'])
        self.assertEqual(changed['nes'], before['nes'])


class FrozenFormsTests(unittest.TestCase):
    def test_the_frozen_table_gives_the_stamps_of_the_sources(self):
        from tools.prepare_publication import PUBLIC_MODULES, write_module_forms
        with tempfile.TemporaryDirectory() as folder:
            path = write_module_forms(Path(folder), ROOT)
            self.assertEqual(path.name, inputs.FORMS_RESOURCE)
            table = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual((table['schema'], table['label']), (inputs.FORMS_SCHEMA, inputs.STAMP_LABEL))
            self.assertEqual(set(table['forms']), set(PUBLIC_MODULES))
            listed = {name for name in inputs.manifest_names() if name.startswith('retrorecomp.')}
            self.assertLessEqual(listed, set(table['forms']))
            systems = sorted(inputs.SYSTEMS)
            from_sources = {system: inputs.per_unit(inputs.role_stamps, system) for system in systems}
            real = importlib.util.find_spec

            def frozen(name, *rest):
                # As in the executable: the module is there, its source is not.
                spec = real(name, *rest)
                return SimpleNamespace(origin='frozen', loader=getattr(spec, 'loader', None)) if name.startswith('retrorecomp') else spec
            inputs._code_digest.cache_clear()
            inputs.bundled_forms.cache_clear()
            try:
                # The table as the frozen converter reads it (FORMS_RESOURCE at the bundle's root)...
                with patch('retrorecomp.paths.ASSETS', Path(folder)):
                    forms = inputs.bundled_forms()
                self.assertEqual(forms, table['forms'])
                # ...and every stamp computed from it, the files read where they are.
                with patch.object(inputs, 'bundled_forms', lambda: forms), \
                        patch('importlib.util.find_spec', side_effect=frozen):
                    frozen_stamps = {system: inputs.per_unit(inputs.role_stamps, system) for system in systems}
            finally:
                inputs._code_digest.cache_clear()
                inputs.bundled_forms.cache_clear()
        self.assertEqual(frozen_stamps, from_sources)

    def test_a_frozen_module_missing_from_the_table_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / inputs.FORMS_RESOURCE).write_text(json.dumps(
                {'schema': inputs.FORMS_SCHEMA, 'label': inputs.STAMP_LABEL, 'forms': {}}), encoding='utf-8')
            real = importlib.util.find_spec
            inputs._code_digest.cache_clear()
            inputs.bundled_forms.cache_clear()
            try:
                with patch('retrorecomp.paths.ASSETS', Path(folder)), patch(
                        'importlib.util.find_spec',
                        side_effect=lambda name, *rest: SimpleNamespace(origin='frozen') if name == 'retrorecomp.core'
                        else real(name, *rest)):
                    with self.assertRaisesRegex(ValueError, 'not in the bundled forms'):
                        inputs._code_digest('retrorecomp.core', 0, 0)
            finally:
                inputs._code_digest.cache_clear()
                inputs.bundled_forms.cache_clear()


if __name__ == '__main__':
    unittest.main()
