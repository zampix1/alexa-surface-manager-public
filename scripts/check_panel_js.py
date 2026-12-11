"""Assemble the panel JS bundle and syntax-check it with ``node --check``.

Used by CI and local validation. Writes the assembled bundle to a temporary
file only; nothing is published or modified.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PANEL_JS_MODULE = REPO_ROOT / "custom_components" / "alexa_surface_manager" / "panel_js.py"


def main() -> int:
    namespace: dict = {}
    exec(PANEL_JS_MODULE.read_text(encoding="utf-8"), namespace)
    bundle = namespace["PANEL_JS"]
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "panel.js"
        target.write_text(bundle, encoding="utf-8")
        result = subprocess.run(["node", "--check", str(target)], shell=False)
        if result.returncode != 0:
            return result.returncode
    print(f"panel JS OK ({len(bundle)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
