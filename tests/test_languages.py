import json
import hashlib
from pathlib import Path
import re
import string
import tempfile
import unittest

from retrorecomp.i18n import STRINGS, catalog, tr
from retrorecomp.languages import GAME_LANGUAGES, LANGUAGES, LANGUAGE_NAMES, language_code, language_name
from retrorecomp.paths import ASSETS, save_game_language


class LanguageTests(unittest.TestCase):
    def test_all_ui_catalogues_are_complete_and_format_compatible(self):
        fields=lambda text:[field for _,field,_,_ in string.Formatter().parse(text) if field is not None]
        for code in LANGUAGES[2:]:
            values=catalog(code)['ui']
            self.assertEqual(set(values),set(STRINGS),code)
            for key,(english,_) in STRINGS.items():
                self.assertTrue(values[key],(code,key))
                self.assertEqual(sorted(fields(english)),sorted(fields(values[key])),(code,key))
                self.assertEqual(tr(key,code),values[key]) if not fields(english) else None

    def test_a_message_that_says_where_an_option_is_uses_the_words_of_the_options_list(self):
        # Options is one page with the list of its parts (23 December 2026): « Options → Machines → Neo Geo », « Options → Account »
        for code in LANGUAGES:
            machines,account=tr('options_machines',code),tr('options_account_short',code)
            for key in ('amiga_kickstart_required','amiga_kickstart_required_unnamed','ng_bios_required','gba_bios_required','qsound_rom_required',
                        'route_verdict_needs_tos'):
                self.assertRegex(tr(key,code,game='',wanted=''),rf'(→|>) {re.escape(machines)} (→|>) ',(code,key))
            self.assertIn(f'→ {account}',tr('counts_told',code),code)

    def test_no_string_of_the_converter_is_written_twice(self):
        # A dict literal keeps the last of two equal keys, without a word; interface_strings.joined refuses a key in two areas.
        import ast
        from retrorecomp import interface_strings
        folder=Path(interface_strings.__file__).parent
        self.assertEqual({path.stem for path in folder.glob('*.py')},{'__init__',*interface_strings.MODULES})
        count=0
        for module in interface_strings.MODULES:
            tree=ast.parse((folder/f'{module}.py').read_text(encoding='utf-8'))
            keys=[key.value for node in tree.body if isinstance(node,ast.Assign) for key in node.value.keys]
            self.assertEqual(sorted(key for key in set(keys) if keys.count(key)>1),[],module)
            count+=len(keys)
        self.assertEqual(count,len(STRINGS))

    def test_the_locales_are_sorted_by_key(self):
        # Sorted, two branches that add strings write them in different places (a list that grows at its end always conflicts).
        import sys
        sys.path.insert(0, str(ASSETS / 'tools'))
        import build_languages
        for code in LANGUAGES[1:]:
            path=ASSETS/'assets/locales'/f'{code}.json'
            self.assertEqual(path.read_bytes().decode('utf-8'),build_languages.locale_text(build_languages.read_locale(path)),
                             f'{path.name}: run python -B tools/build_languages.py --sort')
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'xx.json'
            path.write_text('{"ui": {"b": "é", "a": "1"}}',encoding='utf-8')
            self.assertEqual(build_languages.sort_locales(Path(temp)),['xx.json'])
            self.assertEqual(path.read_bytes(),'{\n  "ui": {\n    "a": "1",\n    "b": "é"\n  }\n}\n'.encode('utf-8'))
            self.assertEqual(build_languages.sort_locales(Path(temp)),[])
            path.write_text('{"ui": {"a": "1", "a": "2"}}',encoding='utf-8')
            with self.assertRaises(ValueError):build_languages.sort_locales(Path(temp))

    def test_stable_codes_and_persistent_shared_setting(self):
        self.assertEqual(len(LANGUAGES),8)
        self.assertEqual(GAME_LANGUAGES,('en','fr','it','es','de'))
        self.assertEqual(language_code('ja-JP'),'ja')
        self.assertEqual(language_code('zh_CN'),'zh')
        self.assertEqual(language_code('invalid'),'en')
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)
            for code in LANGUAGES:
                save_game_language(output,code)
                data=(output/'datas/Retro-Recomp.ini').read_bytes()
                # Win32 may choose UTF-16 once another entry contains Unicode.
                text=data.decode('utf-16') if data[:2] in (b'\xff\xfe',b'\xfe\xff') else data.decode('utf-8-sig')
                # Generated games carry the Latin-script languages only.
                expected=code if code in GAME_LANGUAGES else 'en'
                self.assertIn('language='+expected,text.replace(' = ','='))
                self.assertTrue(language_name(code))
            with self.assertRaises(ValueError):save_game_language(output,'xx')

    def test_runtime_printf_formats_and_plain_ascii_game_catalogue(self):
        values={c:catalog(c)['runtime'] for c in LANGUAGES[1:]}
        spec=lambda s:re.findall(r'%(?!%)[-+ #0]*\d*(?:\.\d+)?(?:ll|[hlz])?[diuoxXfFeEgGcs]',s)
        catalogue=(ASSETS/'native/runtime_catalog.inc').read_bytes()
        self.assertIn(b'rr_language_codes[5] = {"en","fr","it","es","de"}',catalogue)
        self.assertIn(b'rr_language_names[5] = {"English","Francais","Italiano","Espanol","Deutsch"}',catalogue)
        for code,rows in values.items():
            self.assertEqual(set(rows),set(values['fr']),code)
            for english,text in rows.items():
                self.assertEqual(spec(english),spec(text),(code,english))
        # Games draw plain ASCII: no accents, escapes or glyph table.
        self.assertTrue(catalogue.isascii())
        self.assertNotIn(b'\\3',catalogue)
        self.assertIn(b'"Schliessen"',catalogue)
        self.assertFalse((ASSETS/'native/runtime_glyphs.inc').exists())

    def test_the_game_catalogue_is_the_one_the_locales_make(self):
        # A row written by hand in the table is lost the next time it is generated, and its notice then stays in English (« Saved since the last session », December 2026).
        import sys
        sys.path.insert(0, str(ASSETS / 'tools'))
        import build_languages
        data={code:catalog(code) for code in LANGUAGES[1:]}
        self.assertEqual((ASSETS/'native/runtime_catalog.inc').read_bytes().decode('ascii'),build_languages.catalogue_text(data),
                         'write the words in assets/locales, then run python -B tools/build_languages.py')

    def test_a_word_the_games_ask_for_has_its_translations(self):
        # rr_tr names an English word alone: without a row it stays in English. A row is one of the locales, or of a table beside the code (rr_words_add).
        known={word for section,rows in catalog('fr').items() if section.startswith('runtime') for word in rows}
        literal=r'"((?:[^"\\\n]|\\.)*)"'
        texts={path:path.read_text(encoding='utf-8',errors='replace') for path in sorted((ASSETS/'native').rglob('*'))
               if path.suffix in ('.c','.h','.inc','.cpp','.hpp') and path.name not in ('runtime_catalog.inc','language_checks.c')}
        missing=[]
        for path,text in texts.items():
            own=set(re.findall(r'\{'+literal+r'\s*,\s*"',text))
            for call in re.findall(r'\brr_tr\(([^;]*?)\)',text):
                missing+=[(path.name,word) for word in re.findall(literal,call) if re.search(r'[A-Za-z]{2}',word) and word not in own and json.loads(f'"{word}"') not in known]
        self.assertEqual(missing,[])

    def test_word_groups_are_generated_from_their_sections(self):
        # A machine's own game-menu words (stamps after 1.15.0, P4): the locales' section runtime:<group> becomes
        # native/hostkit/words/<group>.inc, a table of its own, and no file there is anything else.
        import sys
        sys.path.insert(0, str(ASSETS / 'tools'))
        import build_languages
        data={code:catalog(code) for code in LANGUAGES[1:]}
        groups=build_languages.word_groups(data)
        folder=ASSETS/'native/hostkit/words'
        found=sorted(path.name for path in folder.glob('*')) if folder.is_dir() else []
        self.assertEqual(found,sorted(Path(build_languages.word_file(group)).name for group in groups))
        for group in groups:
            self.assertEqual((ASSETS/build_languages.word_file(group)).read_bytes(),
                             build_languages.group_table(data,group).encode('ascii'),group)
        # A group's table: its own rows, sorted, the same shape as the shell's catalogue.
        sample={code:{**value,'runtime:dummy16':{'Zz group word':'Mot du groupe' if code=='fr' else 'Zz group word'}}
                for code,value in data.items()}
        self.assertEqual(build_languages.word_groups(sample),sorted([*groups,'dummy16']))
        table=build_languages.group_table(sample,'dummy16')
        self.assertIn('static const char *const rr_words_dummy16[][5] = {',table)
        self.assertIn('{"Zz group word","Mot du groupe","Zz group word","Zz group word","Zz group word"},',table)
        clash={code:{**value,'runtime:dummy16':{'Game paused':'x'}} for code,value in data.items()}
        with self.assertRaises(AssertionError):
            build_languages.group_table(clash,'dummy16')

    def test_a_group_word_is_used_by_its_adapter_only(self):
        # A word of a group table is found only once its adapter has registered the table (rrhk_bind): named anywhere else, it
        # would stay in English there. Each group is named after an adapter (native/hostkit/adapters/rrhk_<group>.*), which
        # includes its table and registers it, and no other file names one of its words. A word that two machines need is a row of
        # both tables (« Acts as », the Atari ST's and the Amiga's): the shell's catalogue would move every machine's host stamp.
        # It is then named by those adapters, all of them, and nowhere else.
        import sys
        sys.path.insert(0, str(ASSETS / 'tools'))
        import build_languages
        data={code:catalog(code) for code in LANGUAGES[1:]}
        groups=build_languages.word_groups(data)
        self.assertEqual(set(groups),{'amiga','atarist','c64','cd32','cdi','cdtv','coleco','cpc','gamewatch','gba','msx','ng','psx','saturn'})
        sources=[path for path in (*(ASSETS/'native').rglob('*'),*(ASSETS/'retrorecomp').rglob('*.py'),*(ASSETS/'tools').rglob('*.py'))
                 if path.is_file() and path.suffix in ('.c','.h','.inc','.cpp','.py') and 'words' not in path.parts
                 and path.name!='runtime_catalog.inc']
        def code(path):
            # C comments are not uses (hostkit.h quotes an adapter's values in one).
            text=path.read_text(encoding='utf-8',errors='replace')
            return text if path.suffix=='.py' else re.sub(r'//[^\n]*','',re.sub(r'/\*.*?\*/','',text,flags=re.S))
        texts={path:code(path) for path in sources}
        owners={}
        # A part several adapters include, each after its own table: a word may stand there instead (the Amiga's two disc consoles; the pad as the mouse).
        folder=ASSETS/'native/hostkit/adapters'
        parts={folder/'rrhk_amiga_cd.inc':('cd32','cdtv'),folder/'rrhk_pad_mouse.inc':('amiga','atarist','cd32','cdtv')}
        # The LCD handhelds (Game & Watch) have a player of their own in the place of an adapter.
        players={'gamewatch':[ASSETS/'native/gamewatch_player/gw_main.c']}
        adapters_of=lambda group: players.get(group) or sorted(folder.glob(f'rrhk_{group}.*'))
        for group in groups:
            for word in data['fr']['runtime:'+group]:
                shared=[part for part,users in parts.items() if group in users and json.dumps(word) in texts[part]]
                owners.setdefault(word,set()).update(str(path.relative_to(ASSETS)) for path in
                                                     (shared or adapters_of(group)))
        for code in data:       # one word, one translation
            rows=[(word,text) for group in groups for word,text in data[code]['runtime:'+group].items()]
            self.assertEqual(len(dict(rows)),len(set(rows)),code)
        for group in groups:
            adapters=adapters_of(group)
            self.assertEqual(len(adapters),1,group)
            adapter=texts[adapters[0]]
            self.assertIn(f'#include "hostkit/words/{group}.inc"',adapter)
            self.assertIn(f'RR_WORDS_{group.upper()}_ROWS',adapter)
            self.assertIn(f'RR_WORDS_{group.upper()}_COUNT',adapter)
            for word in data['fr']['runtime:'+group]:
                literal=json.dumps(word) if adapters[0].suffix!='.py' else None
                users=sorted(str(path.relative_to(ASSETS)) for path,text in texts.items()
                             if literal in text or repr(word) in text)
                self.assertEqual(users,sorted(owners[word]),(group,word))
        # Every adapter that registers a table registers its own.
        for path in (ASSETS/'native/hostkit/adapters').glob('rrhk_*'):
            for group in re.findall(r'RR_WORDS_([A-Z0-9_]+)_ROWS',texts.get(path,'')):
                self.assertEqual(path.stem,'rrhk_'+group.lower())

    def test_process_font_subsets_are_small_and_valid(self):
        coverage=json.loads((ASSETS/'assets/font-coverage.json').read_text(encoding='ascii'))
        text=''.join(LANGUAGE_NAMES)+''.join(''.join(pair) for pair in STRINGS.values())
        text+=''.join(''.join(catalog(code)['ui'].values()) for code in LANGUAGES[2:])
        self.assertTrue({ord(c) for c in text if ord(c)>=32}<=set(coverage['codepoints']))
        for face in ('JP','SC'):
            data=(ASSETS/'assets'/f'RetroRecomp-UI-{face}.otf').read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),coverage['font_sha256'][face])
            self.assertEqual(data[:4],b'OTTO')
            self.assertLess(len(data),700_000)


if __name__=='__main__':unittest.main()
