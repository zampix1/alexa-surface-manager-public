"""Local file operations. Callers enforce path containment and confirmation."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path


def _read_original(path: Path) -> tuple[bytes, str]:
    """Keep the original bytes for recovery and normalized text for diffs."""
    raw = path.read_bytes()
    return raw, raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def _backup_before_write(path: Path, original: bytes | None) -> str | None:
    """Save an exclusive, verified copy. Never replace a previous backup."""
    if original is None:
        if path.exists():
            raise FileExistsError("Target created during review")
        return None
    if path.read_bytes() != original:
        raise OSError("Target changed before backup")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    fd, name = tempfile.mkstemp(
        dir=path.parent, prefix=f"{path.name}.bak_alexa_surface_manager_{stamp}_"
    )
    backup = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        if backup.read_bytes() != original:
            raise OSError("Backup verification failed")
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    if path.read_bytes() != original:
        raise OSError("Target changed during backup")
    return str(backup)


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
