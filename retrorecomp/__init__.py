"""Retro-Recomp local cartridge-to-native build tool."""
__version__ = "1.12.0"

import sys as _sys


class _ImportedStoreBinding:
    """Binds the per-game store's readers (`imported_store.install`) as soon as `retrorecomp.knowledge` is loaded, in
    every process, without importing it before it is needed. knowledge.py is a stamped module (every machine's game
    stamp fingerprints its code): it is left as it is, and its imported-bank readers are served from the store
    instead of the former whole-bank files (Arthur's go of 1 December 2026)."""

    NAME = __name__ + '.knowledge'

    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name != cls.NAME:
            return None
        _sys.meta_path.remove(cls)                  # once: the module is found by the other finders, as always
        from importlib.util import find_spec
        spec = find_spec(name)
        if spec is not None and spec.loader is not None:
            spec.loader = _BindingLoader(spec.loader)
        return spec


class _BindingLoader:
    """The loader that found knowledge.py, unchanged, plus the binding once the module has run."""

    def __init__(self, loader):
        self._loader = loader

    def __getattr__(self, name):                    # get_code, get_source, is_package...: the original loader's
        return getattr(self._loader, name)

    def create_module(self, spec):
        return self._loader.create_module(spec)

    def exec_module(self, module):
        self._loader.exec_module(module)
        from .imported_store import install
        install(module)


_sys.meta_path.insert(0, _ImportedStoreBinding)
