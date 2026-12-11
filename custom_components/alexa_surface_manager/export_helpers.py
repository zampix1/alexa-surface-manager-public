"""Pure report export/rendering helpers for AlexaSurfaceManager.

Extracted from __init__.py (S4-M5). No Home Assistant or integration imports;
behavior-identical to the original definitions. _first_text intentionally
stays in __init__.py because it has consumers outside this cluster; the one
cluster function that needs it (_exportable_report_rows) also stays there.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any


def _compact_json(value: Any) -> str:
    if value in (None, "", [], {}):
        return ""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _exportable_report_sections(payload: dict[str, Any], sections: set[str]) -> list[tuple[str, list[dict[str, Any]]]]:
    result: list[tuple[str, list[dict[str, Any]]]] = []
    for key, value in payload.items():
        if sections and key not in sections:
            continue
        if not isinstance(value, list):
            continue
        rows = [item for item in value if isinstance(item, dict)]
        if rows:
            result.append((key, rows))
    return result


def _report_rows_to_csv(rows: list[dict[str, str]]) -> str:
    fields = ["section", "status", "room", "name", "entity_id", "manufacturer", "service", "reason", "detail"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _markdown_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def _report_rows_to_markdown(rows: list[dict[str, str]]) -> str:
    fields = ["section", "status", "room", "name", "entity_id", "manufacturer", "service", "reason"]
    lines = [
        "| " + " | ".join(fields) + " |",
        "| " + " | ".join("---" for _ in fields) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_markdown_escape(row.get(field, "")) for field in fields) + " |")
    return "\n".join(lines) + "\n"
