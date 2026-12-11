"""Load a fresh cloud client and its relative imports without starting the HA package."""

import importlib.util
from pathlib import Path
import sys
from types import ModuleType


def load_client(name: str) -> ModuleType:
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        name, root / "client.py", submodule_search_locations=[str(root)]
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
