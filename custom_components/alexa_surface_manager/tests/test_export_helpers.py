from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("alexa_surface_manager_export_helpers", ROOT / "export_helpers.py")
assert spec is not None
export_helpers = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(export_helpers)

_compact_json = export_helpers._compact_json
_exportable_report_sections = export_helpers._exportable_report_sections
_report_rows_to_csv = export_helpers._report_rows_to_csv
_markdown_escape = export_helpers._markdown_escape
_report_rows_to_markdown = export_helpers._report_rows_to_markdown


class AlexaSurfaceManagerExportHelpersTest(unittest.TestCase):
    def test_imports_clean(self) -> None:
        self.assertTrue(callable(_report_rows_to_csv))
        self.assertTrue(callable(_report_rows_to_markdown))

    def test_compact_json_serialization_unchanged(self) -> None:
        self.assertEqual(_compact_json(None), "")
        self.assertEqual(_compact_json(""), "")
        self.assertEqual(_compact_json([]), "")
        self.assertEqual(_compact_json({}), "")
        self.assertEqual(_compact_json({"b": 1, "a": "x"}), '{"b":1,"a":"x"}')
        self.assertEqual(_compact_json({"n": "città"}), '{"n":"città"}')

    def test_exportable_sections_empty_and_invalid(self) -> None:
        self.assertEqual(_exportable_report_sections({}, set()), [])
        # non-list values and empty lists dropped
        self.assertEqual(_exportable_report_sections({"a": 1, "b": [], "c": ["x"]}, set()), [])
        # only dict rows retained
        self.assertEqual(
            _exportable_report_sections({"s": [{"k": 1}, "skip", 5]}, set()),
            [("s", [{"k": 1}])],
        )
        # section filter honored
        self.assertEqual(_exportable_report_sections({"s": [{"k": 1}]}, {"other"}), [])

    def test_csv_output_unchanged(self) -> None:
        rows = [{"section": "s", "status": "ok", "name": "Luce", "detail": '{"a":1}'}]
        out = _report_rows_to_csv(rows)
        self.assertEqual(
            out,
            "section,status,room,name,entity_id,manufacturer,service,reason,detail\n"
            's,ok,,Luce,,,,,"{""a"":1}"\n',
        )

    def test_markdown_output_and_escaping_unchanged(self) -> None:
        rows = [{"section": "s", "status": "a|b", "name": "line1\nline2", "reason": "r\rx"}]
        out = _report_rows_to_markdown(rows)
        lines = out.split("\n")
        self.assertEqual(lines[0], "| section | status | room | name | entity_id | manufacturer | service | reason |")
        self.assertEqual(lines[1], "| --- | --- | --- | --- | --- | --- | --- | --- |")
        self.assertEqual(lines[2], "| s | a\\|b |  | line1 line2 |  |  |  | r x |")
        self.assertTrue(out.endswith("\n"))

    def test_markdown_escape_primitive(self) -> None:
        self.assertEqual(_markdown_escape("a|b\nc\rd"), "a\\|b c d")


if __name__ == "__main__":
    unittest.main()
