"""Load a fresh cloud client and its relative imports without starting the HA package."""

import importlib.util
import sys
from types import ModuleType

from asm_test_paths import COMPONENT


def load_client(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        name, COMPONENT / "client.py", submodule_search_locations=[str(COMPONENT)]
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
