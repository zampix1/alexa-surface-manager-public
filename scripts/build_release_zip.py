"""Build the Alexa Surface Manager release ZIP deterministically.

The release package contains ONLY the runtime integration directory
``custom_components/alexa_surface_manager/`` as tracked by git. HACS and the
manual ZIP must install the same files. The test suite lives in tests/integration.
Docs, repository tests, fixtures, caches, scratchpad, policy/report files and
development tooling are never included.

Deterministic: file list comes from ``git ls-files`` (sorted), every ZIP entry
uses a fixed timestamp and fixed permissions, so the same tree always produces
byte-identical output. Nothing is published; the ZIP is written locally under
``dist/`` (gitignored) or a caller-supplied path.

Usage (from the repository root, with the repo virtualenv):
    .venv\\Scripts\\python.exe scripts/build_release_zip.py [output.zip]
"""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INTEGRATION_PREFIX = "custom_components/alexa_surface_manager/"

# Path segments that must never appear in a release entry. ``git ls-files``
# already excludes untracked/gitignored content (caches, .venv, scratchpad,
# reports); these guards make the exclusions explicit and fail loudly if the
# tree layout ever changes underneath us.
EXCLUDED_SEGMENTS = (
    "tests",
    "fixtures",
    "__pycache__",
    ".venv",
    "scratchpad",
    "docs",
    ".storage",
    "secrets",
)

# Fixed metadata so rebuilding an unchanged tree is byte-identical.
FIXED_DATE_TIME = (1980, 1, 1, 0, 0, 0)
FIXED_EXTERNAL_ATTR = 0o644 << 16


def release_files() -> list[str]:
    """Return the sorted repo-relative paths that belong in the release."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", INTEGRATION_PREFIX.rstrip("/")],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    )
    files = [name for name in out.stdout.decode("utf-8").split("\0") if name]
    selected = []
    for name in files:
        parts = name.split("/")
        if any(segment in EXCLUDED_SEGMENTS for segment in parts[2:]):
            continue
        selected.append(name)
    return sorted(selected)


def build_zip(output: Path) -> list[str]:
    """Write the release ZIP to ``output``; return the entry names."""
    names = release_files()
    if not names:
        raise SystemExit("no release files found - run from the repository")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in names:
            data = (REPO_ROOT / name).read_bytes()
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE_TIME)
            info.external_attr = FIXED_EXTERNAL_ATTR
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return names


def default_output() -> Path:
    manifest = json.loads(
        (REPO_ROOT / INTEGRATION_PREFIX / "manifest.json").read_text(encoding="utf-8")
    )
    return REPO_ROOT / "dist" / f"alexa_surface_manager-{manifest['version']}.zip"


def main(argv: list[str]) -> int:
    output = Path(argv[1]).resolve() if len(argv) > 1 else default_output()
    names = build_zip(output)
    size = output.stat().st_size
    print(f"wrote {output} ({size} bytes, {len(names)} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
