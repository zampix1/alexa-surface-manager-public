"""Pure tests for AlexaSurfaceManager attention reports."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "alexa_surface_manager_attention_report",
    REPO_ROOT / "custom_components" / "alexa_surface_manager" / "attention_report.py",
)
assert SPEC and SPEC.loader
attention_report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(attention_report)


VOICE_READY_SOURCES = (
    ("check_alexa_session", "Alexa session"),
    ("diff_inventory", "Inventory drift"),
    ("audit_alexa_to_ha", "Alexa to HA"),
)


class AttentionReportTest(unittest.TestCase):
    """Validate attention report priorities and quick actions."""

    def test_missing_voice_ready_report_is_critical(self) -> None:
        report = attention_report.build_attention_report({}, VOICE_READY_SOURCES)

        self.assertEqual(report["status"], "critical")
        self.assertEqual(report["counts"]["critical"], 1)
        self.assertEqual(report["rows"][0]["status"], "missing_voice_ready_report")
        self.assertEqual(report["quick_actions"][0]["service"], "run_voice_ready_check")
        self.assertFalse(report["sources"][0]["available"])

    def test_attention_report_prioritizes_and_deduplicates_quick_actions(self) -> None:
        source_reports = {
            "build_voice_ready_report": (
                "build_voice_ready_report_20260705_120000.json",
                {
                    "rows": [
                        {
                            "severity": "warning",
                            "status": "homeless_endpoints",
                            "source": "Alexa to HA",
                            "source_file": "audit.json",
                            "count": 3,
                            "detail": "homeless endpoints",
                        },
                        {
                            "severity": "critical",
                            "status": "ha_entity_missing",
                            "source": "Alexa YAML",
                            "source_file": "yaml.json",
                            "count": 2,
                            "detail": "missing HA entities",
                        },
                        {
                            "severity": "ready",
                            "status": "yaml_cleanup_ready",
                            "source": "YAML cleanup",
                            "source_file": "cleanup.json",
                            "count": 4,
                            "detail": "safe cleanup",
                        },
                        {
                            "severity": "warning",
                            "status": "homeless_actions",
                            "source": "Homeless triage",
                            "source_file": "homeless.json",
                            "count": 1,
                            "detail": "same service as homeless_endpoints",
                        },
                    ]
                },
            ),
            "diff_inventory": ("diff_inventory_20260705_120000.json", {"counts": {}}),
        }

        report = attention_report.build_attention_report(source_reports, VOICE_READY_SOURCES)

        self.assertEqual(report["status"], "critical")
        self.assertEqual(report["counts"]["critical"], 2)
        self.assertEqual(report["counts"]["warnings"], 4)
        self.assertEqual(report["counts"]["ready_actions"], 4)
        self.assertEqual(report["rows"][0]["status"], "ha_entity_missing")
        self.assertEqual(report["rows"][0]["priority"], "P0")

        quick_services = [action["service"] for action in report["quick_actions"]]
        self.assertEqual(
            quick_services,
            [
                "build_yaml_cleanup_plan",
                "build_homeless_triage",
                "apply_alexa_yaml_plan",
            ],
        )
        self.assertEqual(len(quick_services), len(set(quick_services)))
        sources = {row["prefix"]: row["available"] for row in report["sources"]}
        self.assertTrue(sources["build_voice_ready_report"])
        self.assertTrue(sources["diff_inventory"])
        self.assertFalse(sources["check_alexa_session"])


if __name__ == "__main__":
    unittest.main()
