"""Replace a name in every module of the bridge that imported it (the window's code is spread over several)."""
from __future__ import annotations

import contextlib
from unittest.mock import patch

from retrorecomp import gui_common, shared_run, ui_bridge, ui_bridge_extras, ui_bridge_online

MODULES = (gui_common, shared_run, ui_bridge, ui_bridge_extras, ui_bridge_online)


@contextlib.contextmanager
def patch_bridge(name: str, value):
    found = [module for module in MODULES if hasattr(module, name)]
    assert found, name
    with contextlib.ExitStack() as stack:
        for module in found:
            stack.enter_context(patch.object(module, name, value))
        yield value
