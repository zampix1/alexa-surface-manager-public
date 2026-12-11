"""Offline, read-only scanner for legacy ``fuck_alexa`` domain references.

Companion tool to ``MIGRATION.md``: point it at a Home Assistant
configuration directory (or any copy of one) and it reports every remaining
reference to the pre-R2-B1 integration domain, classified so the maintainer
can tell what must be edited, what is recreated by re-adding the config
entry, and what may deliberately stay a legacy data path.

Guarantees:

- **Read-only.** Files are opened in binary read mode only. The scanner
  never creates, modifies, renames or deletes anything, never invokes shell
  commands, and never evaluates/parses-with-side-effects YAML, JSON, Python
  or templates — every file is treated as inert text.
- **Offline.** No network access of any kind; it must never be pointed at a
  live Home Assistant API.
- **Contained.** Only the supplied root is walked. Symlinks and Windows
  junctions are never followed (they are reported as skipped), so the scan
  cannot escape the root.
- **Redacted.** Likely tokens, cookies, ``Authorization``/``Cookie``/
  ``Set-Cookie`` header values, quoted multi-word credential values,
  query-string tokens (``access_token=``, ``api_key=``, ...), passwords and
  email addresses are removed from displayed lines; previews are
  length-capped. Raw unredacted lines are never printed in any format.
- **Path privacy.** The scanned root is displayed with the current user's
  home directory replaced by ``~`` (findings always use paths relative to
  the root); the full absolute root never appears in text or JSON output.
- **Deterministic.** Same tree + same options => byte-identical output.

Usage (Windows, from this repository)::

    .venv\\Scripts\\python.exe scripts\\scan_legacy_domain.py <config-path>

or with any Python 3.12+ (standard library only)::

    python3 scripts/scan_legacy_domain.py <config-path> --format json

Options: ``--format text|json``, ``--max-file-size BYTES``,
``--include-hidden``, ``--fail-on-findings``.

Exit codes:

- ``0`` — scan completed normally (findings may or may not exist).
- ``1`` — findings exist and ``--fail-on-findings`` was given.
- ``2`` — invalid input (unusable root or bad arguments).
- ``3`` — unexpected scanner failure.

Default behaviour: text/config files are scanned recursively; ``.git``,
virtualenvs, caches, backups, logs, binary and oversized files are skipped
(skips are reported); hidden dot-files/dirs are skipped unless
``--include-hidden`` — except ``.storage``, which is always scanned because
config entries and registries live there.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_FAILURE = 3

# The single legacy-domain literal; every pattern below is derived from it.
LEGACY_DOMAIN = "fuck_alexa"
_HEAD, _TAIL = LEGACY_DOMAIN.split("_", 1)
LEGACY_KEBAB = f"{_HEAD}-{_TAIL}"
# Matches snake, kebab and camel variants (with IGNORECASE).
LEGACY_ANY = rf"{_HEAD}[_\-]?{_TAIL}"
_MARKER = _HEAD.lower()

# Directory names never scanned, regardless of --include-hidden.
EXCLUDED_DIRS = frozenset({
    ".git", ".hg", ".svn", ".venv", "venv", "__pycache__", "node_modules",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache",
    "deps", "backup", "backups", "log", "logs", "tts",
})

# Hidden directory that must always be scanned (config entries, registries).
ALWAYS_SCANNED_HIDDEN = ".storage"

# Plain-text/config suffixes considered relevant outside .storage.
TEXT_SUFFIXES = frozenset({
    ".yaml", ".yml", ".json", ".conf", ".cfg", ".ini", ".toml", ".txt",
    ".md", ".rst", ".py", ".js", ".ts", ".html", ".htm", ".css",
    ".jinja", ".j2", ".template", ".sh", ".bat", ".ps1", ".csv",
})

DEFAULT_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MiB
MAX_PREVIEW_CHARS = 160

# Ordered category patterns. Earlier categories claim their text span first;
# later categories never re-report an already-claimed span.
CATEGORIES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "api-route",
        re.compile(rf"/api/{LEGACY_DOMAIN}/", re.IGNORECASE),
        "edit-required",
    ),
    (
        "domain-declaration",
        re.compile(
            rf"custom_components[/\\]+{LEGACY_DOMAIN}\b"
            rf"|\bdomain['\"]?\s*[:=]\s*['\"]?{LEGACY_DOMAIN}\b"
            rf"|\bplatform['\"]?\s*[:=]\s*['\"]?{LEGACY_DOMAIN}\b",
            re.IGNORECASE,
        ),
        "edit-required",
    ),
    (
        "data-path",
        re.compile(
            rf"{LEGACY_DOMAIN}[/\\]+ignore\.yaml"
            rf"|{LEGACY_DOMAIN}[/\\]+semantic_devices\.yaml"
            rf"|\boutput_dir['\"]?\s*[:=]\s*['\"]?[^'\"\s]*{LEGACY_DOMAIN}\b"
            rf"|{LEGACY_DOMAIN}[/\\]",
            re.IGNORECASE,
        ),
        "review-required",
    ),
    (
        "service-call",
        re.compile(rf"\b{LEGACY_DOMAIN}\.[a-z0-9_]+", re.IGNORECASE),
        "edit-required",
    ),
    (
        "event",
        re.compile(rf"\b{LEGACY_DOMAIN}_report\b", re.IGNORECASE),
        "edit-required",
    ),
    (
        "panel-route",
        re.compile(rf"\b{LEGACY_KEBAB}\b", re.IGNORECASE),
        "edit-required",
    ),
    (
        "entity-reference",
        re.compile(
            rf"\b[a-z][a-z_]*\.[a-z0-9_]*{LEGACY_DOMAIN}[a-z0-9_]*\b"
            rf"|unique_id['\"]?\s*[:=]\s*['\"]?[a-z0-9_.]*{LEGACY_DOMAIN}"
            rf"|\b{LEGACY_DOMAIN}_[a-z0-9_]+\b",
            re.IGNORECASE,
        ),
        "edit-required",
    ),
    (
        "unclassified",
        re.compile(LEGACY_ANY, re.IGNORECASE),
        "review-required",
    ),
)

CATEGORY_NOTES = {
    "data-path": "possibly intentional legacy data path (MIGRATION.md §10)",
}

_REDACTED = "[REDACTED]"
_REDACTED_EMAIL = "[REDACTED-EMAIL]"
# Credential-bearing key names (YAML/JSON keys, env-style vars, query params).
_SECRET_KEYS = (
    r"password|passwd|pwd|secret|client[_-]?secret|token|access[_-]?token|"
    r"refresh[_-]?token|id[_-]?token|api[_-]?key|apikey|x-api-key|"
    r"authorization|auth|cookie|set-cookie|session|csrf|credentials?|"
    r"signature"
)
# Whole-value headers: everything after the separator is sensitive, so the
# remainder of the line is redacted (the finding's `match` field keeps the
# legacy-domain reference regardless).
_RE_HEADER = re.compile(
    r"(?i)\b(authorization|proxy-authorization|cookie|set-cookie|"
    r"x-api-key|x-auth-token)\b(\s*[:=]\s*)(\S.*)$"
)
_RE_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{8,}")
_RE_JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}(?:\.[A-Za-z0-9_\-]+){0,2}")
# Quoted credential values may contain spaces (JSON/YAML string values).
_RE_SECRET_QUOTED = re.compile(
    rf"(?i)\b({_SECRET_KEYS})\b(['\"]?\s*[:=]\s*)"
    r"(\"(?:[^\"\\]|\\.)*\"|'[^']*')"
)
_RE_SECRET_KV = re.compile(
    rf"(?i)\b({_SECRET_KEYS})\b(\s*['\"]?\s*[:=]\s*['\"]?)"
    r"([^'\"\s,;&#]+)"
)
# Query-string tokens: ?access_token=...&api_key=... (value stops at '&').
_RE_QUERY_SECRET = re.compile(
    rf"(?i)([?&](?:{_SECRET_KEYS})=)([^&\s'\"#]+)"
)
_RE_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_RE_BLOB = re.compile(r"\b[A-Za-z0-9+=_\-]{40,}\b")


def redact(line: str) -> str:
    """Remove likely secrets and emails from a display line."""
    line = _RE_HEADER.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{_REDACTED}", line
    )
    line = _RE_JWT.sub(_REDACTED, line)
    line = _RE_BEARER.sub(_REDACTED, line)
    line = _RE_SECRET_QUOTED.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{_REDACTED}", line
    )
    line = _RE_SECRET_KV.sub(lambda m: f"{m.group(1)}{m.group(2)}{_REDACTED}", line)
    line = _RE_QUERY_SECRET.sub(lambda m: f"{m.group(1)}{_REDACTED}", line)
    line = _RE_EMAIL.sub(_REDACTED_EMAIL, line)

    def _blob(match: re.Match[str]) -> str:
        token = match.group(0)
        # Keep legacy-domain-bearing names (report filenames, ids): they are
        # the finding itself, not a credential.
        if _MARKER in token.lower():
            return token
        if any(ch.isdigit() for ch in token) and any(ch.isalpha() for ch in token):
            return _REDACTED
        return token

    return _RE_BLOB.sub(_blob, line)


def _preview(line: str) -> str:
    clean = "".join(ch if ch.isprintable() or ch == "\t" else "?" for ch in line)
    clean = redact(clean.replace("\t", " ").strip())
    if len(clean) > MAX_PREVIEW_CHARS:
        clean = clean[:MAX_PREVIEW_CHARS] + "...[truncated]"
    return clean


def display_path(path: Path | str, home: str | os.PathLike[str] | None = None) -> str:
    """Privacy-safe display form of an absolute path.

    The current user's home directory prefix is replaced with ``~`` so the
    scanned root can be shown without exposing the local account name; other
    paths are shown slash-normalized. Display-only — scanning always uses the
    real path. ``home`` is injectable for tests.
    """
    resolved = os.path.realpath(path)
    home_real = os.path.realpath(
        os.fspath(home) if home is not None else os.path.expanduser("~")
    )
    norm_resolved = os.path.normcase(resolved)
    norm_home = os.path.normcase(home_real)
    if norm_home and norm_resolved == norm_home:
        return "~"
    if norm_home and norm_resolved.startswith(norm_home + os.sep):
        return "~/" + Path(resolved[len(home_real) + 1:]).as_posix()
    return Path(resolved).as_posix()


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    isjunction = getattr(os.path, "isjunction", None)
    return bool(isjunction and isjunction(path))


def _overlaps(claimed: list[tuple[int, int]], span: tuple[int, int]) -> bool:
    return any(start < span[1] and span[0] < end for start, end in claimed)


def _classify_line(line: str, in_storage: bool) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    claimed: list[tuple[int, int]] = []
    for category, pattern, classification in CATEGORIES:
        for match in pattern.finditer(line):
            if _overlaps(claimed, match.span()):
                continue
            claimed.append(match.span())
            if in_storage and category != "data-path":
                classification_out = "internal"
                note = (
                    "inside .storage: recreated by removing/re-adding the "
                    "config entry; never hand-edit"
                )
            else:
                classification_out = classification
                note = CATEGORY_NOTES.get(category, "")
            finding = {
                "category": category,
                "classification": classification_out,
                "match": match.group(0),
            }
            if note:
                finding["note"] = note
            results.append(finding)
    return results


def _candidate(rel_posix: str, name: str) -> bool:
    if rel_posix.startswith(f"{ALWAYS_SCANNED_HIDDEN}/"):
        return True
    return Path(name).suffix.lower() in TEXT_SUFFIXES


def scan(root: Path, *, max_file_size: int = DEFAULT_MAX_FILE_SIZE,
         include_hidden: bool = False) -> dict[str, object]:
    """Scan ``root`` and return the structured result object."""
    root = Path(os.path.realpath(root))
    findings: list[dict[str, object]] = []
    skipped: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    files_scanned = 0

    def _rel(path: Path) -> str:
        return path.relative_to(root).as_posix()

    def _walk_error(error: OSError) -> None:
        label = ""
        if error.filename:
            try:
                label = _rel(Path(error.filename))
            except ValueError:
                label = str(error.filename)
        errors.append({"path": label, "error": error.__class__.__name__})

    for dirpath, dirnames, filenames in os.walk(
        root, topdown=True, followlinks=False, onerror=_walk_error
    ):
        here = Path(dirpath)
        kept = []
        for name in sorted(dirnames):
            child = here / name
            if name in EXCLUDED_DIRS:
                continue
            if _is_link(child):
                skipped.append({"path": _rel(child), "reason": "symlink"})
                continue
            if (name.startswith(".") and not include_hidden
                    and name != ALWAYS_SCANNED_HIDDEN):
                continue
            kept.append(name)
        dirnames[:] = kept

        for name in sorted(filenames):
            path = here / name
            rel = _rel(path)
            if name.startswith(".") and not include_hidden:
                continue
            if not _candidate(rel, name):
                continue
            if _is_link(path):
                skipped.append({"path": rel, "reason": "symlink"})
                continue
            try:
                size = path.lstat().st_size
                if size > max_file_size:
                    skipped.append({"path": rel, "reason": "oversized"})
                    continue
                data = path.read_bytes()
            except OSError as err:
                errors.append({"path": rel, "error": err.__class__.__name__})
                continue
            if b"\x00" in data[:8192]:
                skipped.append({"path": rel, "reason": "binary"})
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                errors.append({
                    "path": rel,
                    "error": "invalid-utf8-scanned-with-replacements",
                })
                text = data.decode("utf-8", errors="replace")
            files_scanned += 1
            in_storage = rel.startswith(f"{ALWAYS_SCANNED_HIDDEN}/")
            for lineno, line in enumerate(text.splitlines(), start=1):
                if _MARKER not in line.lower():
                    continue
                for hit in _classify_line(line, in_storage):
                    entry: dict[str, object] = {
                        "path": rel,
                        "line": lineno,
                        "preview": _preview(line),
                    }
                    entry.update(hit)
                    findings.append(entry)

    findings.sort(key=lambda f: (f["path"], f["line"], f["category"], f["match"]))
    skipped.sort(key=lambda s: (s["path"], s["reason"]))
    errors.sort(key=lambda e: (e["path"], e["error"]))
    by_category: dict[str, int] = {}
    for finding in findings:
        by_category[finding["category"]] = by_category.get(finding["category"], 0) + 1
    return {
        "root": display_path(root),
        "legacy_domain": LEGACY_DOMAIN,
        "findings": findings,
        "skipped": skipped,
        "errors": errors,
        "summary": {
            "files_scanned": files_scanned,
            "findings": len(findings),
            "by_category": by_category,
            "skipped": len(skipped),
            "errors": len(errors),
        },
    }


def render_text(result: dict[str, object]) -> str:
    lines = [f"legacy-domain scan of: {result['root']}"]
    summary = result["summary"]
    findings = result["findings"]
    if findings:
        lines.append("")
        for finding in findings:
            note = f" -- {finding['note']}" if "note" in finding else ""
            lines.append(
                f"{finding['path']}:{finding['line']}: "
                f"[{finding['category']}/{finding['classification']}]"
                f"{note}"
            )
            lines.append(f"    {finding['preview']}")
    else:
        lines.append("no legacy-domain references found")
    if result["skipped"]:
        lines.append("")
        lines.append("skipped files:")
        for item in result["skipped"]:
            lines.append(f"  {item['path']} ({item['reason']})")
    if result["errors"]:
        lines.append("")
        lines.append("errors (scan continued):")
        for item in result["errors"]:
            lines.append(f"  {item['path']}: {item['error']}")
    lines.append("")
    lines.append(
        f"scanned {summary['files_scanned']} files: "
        f"{summary['findings']} findings, {summary['skipped']} skipped, "
        f"{summary['errors']} errors"
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scan_legacy_domain",
        description=(
            "Read-only offline scan of a Home Assistant configuration "
            f"directory for legacy '{LEGACY_DOMAIN}' domain references. "
            "Never modifies anything. See MIGRATION.md."
        ),
    )
    parser.add_argument("root", help="directory to scan (HA config or a copy)")
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--max-file-size", type=int, default=DEFAULT_MAX_FILE_SIZE,
        metavar="BYTES",
        help=f"skip files larger than BYTES (default: {DEFAULT_MAX_FILE_SIZE})",
    )
    parser.add_argument(
        "--include-hidden", action="store_true",
        help="also scan hidden dot-files/dirs (.storage is always scanned)",
    )
    parser.add_argument(
        "--fail-on-findings", action="store_true",
        help=f"exit {EXIT_FINDINGS} when any finding exists",
    )
    return parser


def main(argv: list[str] | None = None, stream=None) -> int:
    stream = stream if stream is not None else sys.stdout
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        # argparse exits 2 on usage errors and 0 on --help; preserve that.
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    root = Path(args.root)
    if args.max_file_size < 0:
        print("error: --max-file-size must be >= 0", file=sys.stderr)
        return EXIT_USAGE
    if not root.is_dir():
        print(f"error: not a scannable directory: {args.root}", file=sys.stderr)
        return EXIT_USAGE
    try:
        result = scan(
            root,
            max_file_size=args.max_file_size,
            include_hidden=args.include_hidden,
        )
        if args.format == "json":
            payload = json.dumps(result, indent=2, sort_keys=True)
        else:
            payload = render_text(result)
        try:
            print(payload, file=stream)
        except UnicodeEncodeError:
            # Narrow console encodings (e.g. cp1252) must not abort the
            # scan; unencodable characters degrade to replacements.
            enc = getattr(stream, "encoding", None) or "ascii"
            print(
                payload.encode(enc, errors="replace").decode(enc, errors="replace"),
                file=stream,
            )
    except Exception as exc:  # pragma: no cover - defensive backstop
        print(f"error: scanner failure: {exc.__class__.__name__}: {exc}",
              file=sys.stderr)
        return EXIT_FAILURE
    if args.fail_on_findings and result["summary"]["findings"]:
        return EXIT_FINDINGS
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
