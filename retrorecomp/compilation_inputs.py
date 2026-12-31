"""Content fingerprints of the inputs used by one console's exported games.

What enters a stamp is listed, never discovered: the manifest in `stamp_inputs`
names every module and file, with the consoles that own it. A file that is not
listed is ignored, a listed one that is missing is an error, so neither a stray
file on disk nor an untracked one moves a stamp. Text is hashed with normalised
line ends. This module and `stamp_inputs` define the stamps and are themselves
interface modules that no stamp hashes (see the docstring of `stamp_inputs`).
The application version is presentation metadata, not a runtime ABI version.
"""
import ast
import dataclasses
import hashlib
import importlib
import importlib.util
import inspect
import json
import os
from pathlib import Path, PurePosixPath
from types import CodeType
from functools import lru_cache

from .stamp_inputs import (  # noqa: F401  (re-exported: the tables used to live here)
    ALL, BINARY_SUFFIXES, BUILD_MODULES, HOST_FILES, HOST_MODULES, HOST_NATIVE, HOST_NATIVE_PREFIXES, HOST_PREFIXES,
    DEVELOPMENT_GAME_STAMPS, INPUTS, INTERFACE_MODULES, JUDGE_MODULES, LEGACY_GAME_STAMPS, LEGACY_GAME_STAMPS_WINDOWS, RAW_FILES, TEXT_SUFFIXES, VALUE_MODULES)
from .systems import system_ids

# Every console the converter knows: the profiles' list.
SYSTEMS = frozenset(system_ids())

# Names the algorithm in the seed of every stamp. A change of what a stamp
# hashes, or of how, must bump it (a test pins the output on a synthetic input).
# v3 (1 December 2026): judge modules leave the stamps, the profile modules are hashed by value, owners follow the builds.
# v4 (stamps after 1.15.0, P6; 7 December 2026): a module is hashed by its source's syntax tree (`source_form`), not by its
# bytecode: a comment, a blank line or a moved line changes nothing, and Python 3.13 (Linux) and 3.14 (Windows) give the
# same stamp. The frozen converter, which ships bytecode only, reads the forms packaging wrote from the same sources.
STAMP_LABEL = 'v4'
# The table of forms a frozen converter carries beside its bytecode (tools/prepare_publication.write_module_forms).
FORMS_RESOURCE = 'module-forms.json'
FORMS_SCHEMA = 1


def stamp_units(system) -> tuple:
    """The stamp units of one machine (retrorecomp/stamp_units.py, an interface module); () for a machine that is one unit."""
    from .stamp_units import units
    return units(system)


def per_unit(function, system) -> dict:
    """{unit: function(system, unit)} for each stamp unit of a machine, {'': ...} for one without: what a question about the whole machine asks."""
    return {unit: function(system, unit) for unit in (stamp_units(system) or ('',))}


def machine_names(system) -> set:
    """The inputs of one machine, whatever its units."""
    return set().union(*per_unit(manifest_names, system).values())


def _unit(system, unit) -> str:
    """The owner name a stamp of `system` (and its `unit`) is computed for. A machine cut by its sets has no whole-machine
    stamp: asking for one, or for a unit it does not declare, is refused with the units named (a wrong stamp never passes
    quietly). A machine of several cores lists '' among its units: its primary core is the whole machine."""
    units = stamp_units(system)
    if units and unit not in units:
        raise ValueError(f'{system} has stamp units {", ".join(units)}: name one (got {unit or "none"})')
    if not units and unit:
        raise ValueError(f'{system} has no stamp units (got {unit})')
    return f'{system}/{unit}' if unit else system


def _windows() -> bool:
    return os.name == 'nt'


def legacy_game_stamps(system, unit=''):
    """The previous release's game stamps whose exports stay upgradable here: those listed for every converter, and on
    Windows those listed for the Windows converter only; then those of a development build (DEVELOPMENT_GAME_STAMPS)."""
    name = _unit(system, unit)
    windows = LEGACY_GAME_STAMPS_WINDOWS.get(name, ()) if _windows() else ()
    return (*LEGACY_GAME_STAMPS.get(name, ()), *windows, *DEVELOPMENT_GAME_STAMPS.get(name, ()))


def role(name):
    """'host', 'build' or 'game' for one fingerprinted input (module or file path)."""
    if name.startswith('retrorecomp.'):
        leaf = name.rsplit('.', 1)[-1]
        return 'host' if leaf in HOST_MODULES else 'build' if leaf in BUILD_MODULES else 'game'
    if name.startswith('native/'):
        native = name[len('native/'):]
        return 'host' if native in HOST_NATIVE or native.startswith(HOST_NATIVE_PREFIXES) else 'game'
    if name in HOST_FILES or name.startswith(HOST_PREFIXES):
        return 'host'
    return 'game'


def _portable_code(value):
    if isinstance(value, CodeType):
        return value.replace(co_filename='', co_consts=tuple(_portable_code(c) for c in value.co_consts))
    return value


def _constant_key(value):
    """Canonical bytecode constants, independent of marshal reference flags.

    Frozen loaders and source compiles can intern equal objects differently.
    Frozenset iteration also depends on the process hash seed. Neither is a
    change to the generated game's compiler inputs.
    """
    if isinstance(value, CodeType):
        fields=('co_argcount','co_posonlyargcount','co_kwonlyargcount','co_nlocals',
                'co_stacksize','co_flags','co_code','co_consts','co_names',
                'co_varnames','co_freevars','co_cellvars','co_name','co_qualname',
                'co_firstlineno','co_linetable','co_exceptiontable')
        return ['code', [[field,_constant_key(getattr(value,field))] for field in fields]]
    if isinstance(value, tuple):return ['tuple',[_constant_key(item) for item in value]]
    if isinstance(value, frozenset):
        entries=[_constant_key(item) for item in value]
        return ['frozenset', sorted(entries,key=lambda item:json.dumps(item,ensure_ascii=True))]
    if isinstance(value, bytes):return ['bytes',value.hex()]
    if isinstance(value, float):return ['float',value.hex()]
    if isinstance(value, complex):return ['complex',value.real.hex(),value.imag.hex()]
    if isinstance(value, slice):return ['slice',_constant_key(value.start),_constant_key(value.stop),_constant_key(value.step)]
    if value is Ellipsis:return ['ellipsis']
    if value is None or type(value) in (str,int,bool):return [type(value).__name__,value]
    raise ValueError('Unsupported compiler bytecode constant: '+type(value).__name__)


def code_fingerprint(code):
    return hashlib.sha256(json.dumps(_constant_key(code),ensure_ascii=True,
                                    separators=(',',':')).encode('ascii')).hexdigest()


def source_form(source: bytes) -> str:
    """The fingerprint of a module's source (stamp label v4): its syntax tree without line or column, every docstring left out
    (module, class, function). Comments, blank lines and docstrings change nothing, nor a line that only shifts; the order of
    statements is code (two functions swapped give another form), and any change of what the code does changes it. Every
    string constant is written as its ascii() before the tree is dumped, so the running Python's Unicode tables (repr escapes
    what they call unprintable) never change a form. The forms were the same on Python 3.13.5 and 3.14.5 for all 522
    converter modules (7 December 2026); a new Python whose syntax tree changes moves every stamp once (docs/UPGRADES.md)."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            node.value = ascii(node.value)
    return hashlib.sha256(ast.dump(tree, annotate_fields=True, include_attributes=False).encode('utf-8')).hexdigest()


def module_source(root: Path, name: str) -> Path:
    """The source file of module `name` below `root` (a package's is its __init__.py)."""
    base = Path(root) / name.replace('.', '/')
    return base / '__init__.py' if base.is_dir() else base.with_suffix('.py')


@lru_cache(maxsize=1)
def bundled_forms() -> dict:
    """{module: form} the frozen converter carries (FORMS_RESOURCE); refused when absent or of another schema or label."""
    from .paths import ASSETS
    try:
        data = json.loads((ASSETS / FORMS_RESOURCE).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError('Missing or unreadable module forms table: ' + FORMS_RESOURCE) from error
    if not isinstance(data, dict) or data.get('schema') != FORMS_SCHEMA or data.get('label') != STAMP_LABEL or not isinstance(data.get('forms'), dict):
        raise ValueError('Invalid module forms table: ' + FORMS_RESOURCE)
    return data['forms']


def forms_table(root: Path, modules) -> dict:
    """The table packaging writes (FORMS_RESOURCE) from the public sources below `root`."""
    return {'schema': FORMS_SCHEMA, 'label': STAMP_LABEL,
            'forms': {name: source_form(module_source(root, name).read_bytes()) for name in sorted(modules)}}


@lru_cache(maxsize=512)
def _code_digest(name, size, modified):
    spec = importlib.util.find_spec(name)
    path = Path(spec.origin) if spec and spec.origin else None
    # From sources, the form of the file itself (never a pyc); frozen, the form packaging wrote from the same source.
    if path and path.is_file() and path.suffix == '.py':
        return source_form(path.read_bytes())
    form = bundled_forms().get(name)
    if not isinstance(form, str):
        raise ValueError('Cannot fingerprint the compiler module (no source, not in the bundled forms): ' + name)
    return form


def manifest_names(system=None, unit=''):
    """The listed inputs (module names and file paths), all of them or one console's (and, on a machine with stamp units,
    one unit's: the machine's own inputs and that unit's)."""
    own = _unit(system, unit) if system is not None else None
    names = set()
    for owner, listed in INPUTS.items():
        if system is None or owner == ALL or system in owner or own in owner:
            names.update(listed)
    return sorted(names)


def _inert(value) -> bool:
    """An empty default: None, False, 0, an empty text or collection (a field that says « not used »)."""
    return value is None or (type(value) in (bool, int, str, tuple, list, frozenset, set, dict) and not value)


def _value_key(value):
    """Canonical form of one declared value (a profile field, a field of its data types, a module constant).

    A field of a dataclass whose value is its own empty default is left out, so that a field added with an empty
    default changes no machine's form. Anything that is not plain data is refused (no stamp is computed)."""
    if value is None or type(value) in (bool, int, str):
        return [type(value).__name__, value]
    if isinstance(value, float):
        return ['float', value.hex()]
    if isinstance(value, bytes):
        return ['bytes', value.hex()]
    if isinstance(value, (tuple, list)):
        return [type(value).__name__, [_value_key(item) for item in value]]
    if isinstance(value, (frozenset, set)):
        entries = [_value_key(item) for item in value]
        return ['set', sorted(entries, key=lambda item: json.dumps(item, ensure_ascii=True))]
    if isinstance(value, dict):
        entries = [[_value_key(key), _value_key(item)] for key, item in value.items()]
        return ['dict', sorted(entries, key=lambda item: json.dumps(item, ensure_ascii=True))]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        fields = []
        for field in dataclasses.fields(value):
            item = getattr(value, field.name)
            if (field.default is not dataclasses.MISSING and _inert(field.default) and type(item) is type(field.default)
                    and item == field.default):
                continue
            fields.append([field.name, _value_key(item)])
        return ['dataclass', type(value).__qualname__, fields]
    raise ValueError('Unsupported declared value in a value-hashed module: ' + type(value).__name__)


def _annotated_names(cls) -> list:
    try:
        return list(inspect.get_annotations(cls))
    except (NameError, AttributeError, TypeError):   # an annotation that cannot be evaluated: its names only
        return list(cls.__dict__.get('__annotations__', {}))


def profile_values(profile) -> list:
    """The canonical form of one machine's resolved profile: every annotated field of its class and of its base classes,
    with the value the machine resolves, except a field left at its own empty default."""
    declared = {}
    for cls in reversed(type(profile).__mro__):
        for name in _annotated_names(cls):
            declared[name] = cls
    out = []
    for name in sorted(declared):
        default = declared[name].__dict__.get(name, dataclasses.MISSING)
        try:
            value = getattr(profile, name)
        except AttributeError:
            out.append([name, ['missing']])
            continue
        if default is not dataclasses.MISSING and _inert(default) and type(value) is type(default) and value == default:
            continue
        out.append([name, _value_key(value)])
    return out


def _module_constants(module) -> list:
    """The plain-data names of a value-hashed module (its constants, and the ones it re-exports)."""
    out = []
    for name, value in sorted(vars(module).items()):
        if name.startswith('_'):
            continue
        try:
            out.append([name, _value_key(value)])
        except ValueError:
            continue                    # a class, a function, a module: code, hashed where it is defined
    return out


def value_fingerprint(name: str, system: str) -> str:
    """The fingerprint of a module hashed by value (`stamp_inputs.VALUE_MODULES`) for one machine: its plain-data constants
    and, for the module that declares the profile, the values this machine's profile resolves."""
    module = importlib.import_module(name)
    content = {'constants': _module_constants(module)}
    if VALUE_MODULES[name] == 'profile':
        from .systems import get_profile
        content['profile'] = profile_values(get_profile(system))
    return hashlib.sha256(json.dumps(content, ensure_ascii=True, sort_keys=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()


def _module_inputs(system, unit=''):
    for name in manifest_names(system, unit):
        if not name.startswith('retrorecomp'):
            continue
        if name.rsplit('.', 1)[-1] in INTERFACE_MODULES | JUDGE_MODULES:
            continue
        if name in VALUE_MODULES:
            yield name, value_fingerprint(name, system)
            continue
        module = importlib.util.find_spec(name)
        if module is None:
            raise ValueError('Cannot find the listed compiler module: ' + name)
        path = Path(module.origin) if module.origin else None
        stat = path.stat() if path and path.is_file() else None
        yield name, _code_digest(name, stat.st_size if stat else 0, stat.st_mtime_ns if stat else 0)


def _resource_names(system, unit=''):
    return [name for name in manifest_names(system, unit) if not name.startswith('retrorecomp')]


def _file_kind(name):
    """'text' (line ends normalised) or 'raw' for one listed file."""
    suffix = PurePosixPath(name).suffix.lower()
    if name in RAW_FILES or suffix in BINARY_SUFFIXES:
        return 'raw'
    if suffix in TEXT_SUFFIXES:
        return 'text'
    raise ValueError('Unclassified stamp input type (TEXT_SUFFIXES or BINARY_SUFFIXES): ' + name)


def _normalized(data, kind):
    return data.replace(b'\r\n', b'\n') if kind == 'text' else data


def input_bytes(path, name):
    """The bytes a stamp hashes for one listed file (`name` is its manifest path)."""
    return _normalized(Path(path).read_bytes(), _file_kind(name))


@lru_cache(maxsize=2048)
def _file_digest(path, size, modified, kind):
    return hashlib.sha256(_normalized(Path(path).read_bytes(), kind)).hexdigest()


def state_native_files(system, unit=''):
    """The files directly below native/ that fix one console's save-state layout or
    build signature: the listed ones it owns, nothing found on disk. Returns paths."""
    from .paths import ASSETS
    paths = []
    for name in manifest_names(system, unit):
        if name.startswith('native/') and '/' not in name[len('native/'):]:
            path = ASSETS / name
            if not path.is_file():
                raise ValueError('Missing listed native file: ' + name)
            paths.append(path)
    return paths


def input_fingerprints(system, unit=''):
    if system not in SYSTEMS:
        raise ValueError('Unknown compilation profile: ' + system)
    from .paths import ASSETS
    inputs = list(_module_inputs(system, unit))
    for name in _resource_names(system, unit):
        path = ASSETS / name
        if not path.is_file():
            raise ValueError('Missing listed compilation input: ' + name)
        stat = path.stat()
        inputs.append((name, _file_digest(path, stat.st_size, stat.st_mtime_ns, _file_kind(name))))
    return sorted(inputs)


def engine_stamp(system, unit=''):
    value = hashlib.sha256(('console-inputs-%s:%s' % (STAMP_LABEL, _unit(system, unit))).encode())
    for name, fingerprint in input_fingerprints(system, unit):
        value.update(name.encode('utf-8') + b'\0' + fingerprint.encode('ascii') + b'\0')
    return value.hexdigest()


def role_stamps(system, unit=''):
    """Separate stamps of one console's game-side, host and build inputs (of one of its stamp units, when it has units: the
    seed then names 'machine/unit'; a machine without units hashes exactly what it did before units existed)."""
    values = {part: hashlib.sha256(f'console-{part}-inputs-{STAMP_LABEL}:{_unit(system, unit)}'.encode())
              for part in ('game', 'host', 'build')}
    for name, fingerprint in input_fingerprints(system, unit):
        values[role(name)].update(name.encode('utf-8') + b'\0' + fingerprint.encode('ascii') + b'\0')
    return {part: value.hexdigest() for part, value in values.items()}


def knowledge_stamp(system, identity, if_any=False):
    """A changed qualified or imported hint of this game must invalidate its export, even at 1.x.

    `identity` is the game's key in the banks: the ROM's SHA-256, or for the Neo Geo
    key(prepared cartridge, BIOS) (`SystemProfile.knowledge_identity`). What is hashed is the
    game's own record in the schema 1 form (its legacy projection, so a record whose content did
    not change keeps its stamp whatever schema the bank file is in); CPS-1 and the X68000, which
    have no schema 1 form, hash their schema 3 record. A game with no record hashes `{}`; with `if_any` its stamp is '',
    and so is the stamp while the banks are switched off."""
    if (os.environ.get('RETRO_RECOMP_LIBRARY_DIR') or os.environ.get('SMSRECOMP_LIBRARY_DIR')
            or os.environ.get('RETRO_RECOMP_BUNDLED_KNOWLEDGE') == '0'):
        return '' if if_any else 'disabled'
    # The qualified bank is the local file written from the shared base; a
    # missing or invalid one knows nothing. Its reader is bounded, validates
    # the numeric schema and notices a replaced file by size and mtime.
    from . import knowledge
    from .path_profiles import LEGACY_FIELDS
    legacy = system in LEGACY_FIELDS
    record = (knowledge.qualified_record if legacy else knowledge.qualified_game)(system, identity)
    # Imported hints count too; without them the stamp is unchanged.
    imported = (knowledge.imported_record if legacy else knowledge.imported_game)(system, identity)
    observations = knowledge.imported_observations(system, identity)
    if imported or observations:
        record = {'qualified': record, 'imported': imported}
        if observations:
            record['observations'] = observations
    if if_any and not record:
        return ''
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
