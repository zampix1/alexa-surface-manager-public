"""Exercise the actual disk-report adapter, including clipping and v2 metadata."""

from copy import deepcopy
import importlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from test_c3_confirm_gating import fa  # Install the existing HA import stubs.

panel = importlib.import_module("alexa_surface_manager.panel")


def finding(index, scope="current"):
    return {
        "id": f"fixture:{scope}:{index}", "scope": scope, "category": "voice",
        "cause": "ha_target_unavailable", "severity": "warning", "count": 1,
        "object": {"entity_id": f"light.fixture_{index}", "name": f"Fixture {index}"},
        "source_refs": [{"report_key": "audit_alexa_yaml", "file": "synthetic_audit.json"}],
        "affected_phrases": [],
    }


class PanelReportAdapterQualityTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="asm-panel-adapter-")
        self.addCleanup(self.directory.cleanup)
        self.report_dir = Path(self.directory.name)

    def write(self, prefix, payload, *, stamp="20260102_120000", mtime=None):
        path = self.report_dir / f"{prefix}_{stamp}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def canonical(self, current=1, history=0, information=0):
        rows = [finding(i) for i in range(current)]
        historical = [finding(i, "history") for i in range(history)]
        informational = [finding(i, "information") for i in range(information)]
        return {
            "generated_at": "2026-01-02T12:00:00+00:00", "schema_version": 2,
            "canonical": True, "complete": True, "status": "warning",
            "findings": [*rows, *historical, *informational], "rows": rows,
            "history": historical, "information": informational,
            "missing_sources": [], "stale_sources": [], "partial_sources": [],
            "counts": {
                "current_total": current, "critical": 0, "warnings": current,
                "historical_total": history, "informational_total": information,
                "current_by_category": {"voice": current, "rooms": 0, "exposure": 0, "analysis": 0, "policy": 0},
            },
            "sources": [{"prefix": "audit_alexa_yaml", "available": True}],
            "freshness": {"max_age_seconds": 21600, "max_cohort_lag_seconds": 900},
            "coverage": {"physical_voice_commands_verified": False, "identity": "object and cause"},
            "quick_actions": [{"service": "build_voice_command_report", "dry_run_first": True}],
        }

    def load(self, prefix):
        result = panel._load_panel_data(self.report_dir, {"synthetic_summary": True})
        self.assertEqual(result["summary"], {"synthetic_summary": True})
        return result["reports"][prefix]

    def test_top_level_clipping_preserves_authoritative_counts_and_complete(self):
        prefix = "build_attention_report"
        source = self.canonical(current=301, history=2, information=3)
        path = self.write(prefix, source)
        result = self.load(prefix)
        self.assertEqual(result["counts"], source["counts"])
        self.assertEqual(len(result["data"]["findings"]), 250)
        self.assertEqual(len(result["data"]["rows"]), 250)
        self.assertEqual(len(result["data"]["history"]), 2)
        self.assertEqual(len(result["data"]["information"]), 3)
        self.assertEqual(set(result["truncated_sections"]), {"findings", "rows"})
        self.assertEqual(result["max_panel_rows"], 250)
        self.assertIs(result["data"]["complete"], True)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), source)

    def test_nested_phrase_and_source_evidence_is_actually_clipped_and_marked(self):
        prefix = "build_voice_ready_report"
        source = self.canonical()
        row = source["rows"][0]
        row["affected_phrases"] = [{"room": "Fixture", "command": f"command_{i}", "phrase": f"Phrase {i}"} for i in range(253)]
        row["source_refs"] = [{"report_key": "audit_alexa_yaml", "file": f"synthetic_{i}.json"} for i in range(251)]
        self.write(prefix, source)
        result = self.load(prefix)
        self.assertEqual(set(result["truncated_sections"]), {"findings", "rows"})
        for section in ("findings", "rows"):
            adapted = result["data"][section][0]
            self.assertEqual(len(adapted["affected_phrases"]), 250)
            self.assertEqual(len(adapted["source_refs"]), 250)
            self.assertEqual(adapted["affected_phrases"][-1]["command"], "command_249")
        self.assertIs(result["data"]["complete"], True)
        self.assertEqual(result["counts"]["current_total"], 1)

    def test_exact_limit_is_not_reported_as_truncation(self):
        prefix = "build_attention_report"
        source = self.canonical(current=250)
        source["rows"][0]["affected_phrases"] = [{"phrase": str(i)} for i in range(250)]
        self.write(prefix, source)
        result = self.load(prefix)
        self.assertEqual(result["truncated_sections"], [])
        self.assertEqual(len(result["data"]["rows"]), 250)
        self.assertEqual(len(result["data"]["rows"][0]["affected_phrases"]), 250)

    def test_v2_quality_and_coverage_metadata_survive_for_both_canonical_reports(self):
        for prefix in ("build_attention_report", "build_voice_ready_report"):
            with self.subTest(prefix=prefix):
                source = self.canonical()
                source.update(complete=False, missing_sources=["missing_report"],
                              stale_sources=["old_report"], partial_sources=["incomplete_report"])
                self.write(prefix, source)
                result = self.load(prefix)
                self.assertIs(result["available"], True)
                for key in ("schema_version", "canonical", "complete", "missing_sources",
                            "stale_sources", "partial_sources", "freshness", "coverage", "sources"):
                    self.assertEqual(result["data"][key], source[key], key)
                self.assertEqual(result["counts"]["current_by_category"], source["counts"]["current_by_category"])
                self.assertEqual(result["truncated_sections"], [])
                self.assertEqual(result["observation"]["status"], "warning")

    def test_operation_history_is_distinct_from_report_file_history_and_latest_wins(self):
        prefix = "build_attention_report"
        old = self.canonical(current=3, history=2)
        latest = self.canonical(current=1, history=1)
        self.write(prefix, old, stamp="20260102_110000", mtime=1000)
        path = self.write(prefix, latest, stamp="20260102_120000", mtime=2000)
        result = self.load(prefix)
        self.assertEqual(result["file"], path.name)
        self.assertEqual(result["counts"]["current_total"], 1)
        self.assertEqual(len(result["history"]), 2)
        self.assertEqual(result["history"][0]["file"], path.name)
        self.assertEqual(len(result["data"]["history"]), 1)
        self.assertEqual(result["data"]["history"][0]["scope"], "history")
        self.assertEqual(result["data"]["history"][0]["id"], "fixture:history:0")

    def test_missing_and_legacy_reports_do_not_acquire_canonical_success_markers(self):
        missing = self.load("build_attention_report")
        self.assertEqual(missing, {"available": False})
        source = {"counts": {"warnings": 1}, "rows": [{"status": "homeless_endpoints", "count": 1}]}
        self.write("build_attention_report", source)
        legacy = self.load("build_attention_report")
        self.assertIsNone(legacy["data"]["canonical"])
        self.assertIsNone(legacy["data"]["schema_version"])
        self.assertIsNone(legacy["data"]["complete"])
        self.assertEqual(legacy["data"]["rows"], source["rows"])

    def test_adapter_does_not_mutate_nested_caller_data_when_limiting(self):
        source = {"findings": [{"affected_phrases": list(range(260))}]}
        original = deepcopy(source)
        limited = panel._limit_section(source)
        self.assertEqual(source, original)
        self.assertEqual(len(limited["findings"][0]["affected_phrases"]), 250)
        self.assertIsNot(limited["findings"][0], source["findings"][0])


if __name__ == "__main__":
    unittest.main()
