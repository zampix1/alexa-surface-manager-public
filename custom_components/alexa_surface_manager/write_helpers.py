"""AlexaSurfaceManager atomic write primitive (M4C extraction).

Moved verbatim from __init__.py. Pure: no hass/client/Alexa, no protected-path
knowledge, no confirm/execute gate. Path containment stays in the callers.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path


def _atomic_write_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` atomically.

    The content is written to a temporary file in the same directory, flushed
    and fsynced, then moved into place with ``os.replace``. A failure midway
    never leaves the runtime-critical target truncated or partially written,
    and the temporary file is removed on failure.
    """
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(directory), prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
