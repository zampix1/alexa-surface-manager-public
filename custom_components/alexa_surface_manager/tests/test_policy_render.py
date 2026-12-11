from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("alexa_surface_manager_policy_render", ROOT / "policy_render.py")
assert spec is not None
policy_render = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(policy_render)

render_ignore_policy_report = policy_render.render_ignore_policy_report


class AlexaSurfaceManagerPolicyRenderTest(unittest.TestCase):
    def test_render_policy_normalizes_legacy_keys_and_adds_suggestions(self) -> None:
        report = render_ignore_policy_report(
            {
                "path": "/config/alexa_surface_manager/ignore.yaml",
                "exists": True,
                "ignored_entities": ["script.old_radar"],
                "homeless_entities": ["input_boolean.keep"],
            },
            source_triage_path="/config/alexa_surface_manager/build_homeless_triage_fixture.json",
            suggested_ignore_entries=[
                {"key": "homeless_entities", "value": "script.alexa_quante_finestre_aperte", "reason": "global_helper_review"},
                {"key": "homeless_entities", "value": "input_boolean.keep", "reason": "already_present"},
            ],
        )

        self.assertTrue(report["ok"])
        self.assertEqual(report["counts"]["rendered_keys"], 1)
        self.assertEqual(report["counts"]["suggestions"], 1)
        self.assertEqual(report["counts"]["suggested_duplicates"], 1)
        self.assertEqual(report["counts"]["legacy_keys"], 1)
        self.assertEqual(
            report["rendered_policy"]["homeless_entities"],
            ["input_boolean.keep", "script.alexa_quante_finestre_aperte", "script.old_radar"],
        )
        self.assertIn("homeless_entities:", report["rendered_yaml"])
        self.assertIn("script.alexa_quante_finestre_aperte", report["rendered_yaml"])

    def test_render_policy_reports_unknown_and_invalid_values(self) -> None:
        report = render_ignore_policy_report(
            {
                "path": "/config/alexa_surface_manager/ignore.yaml",
                "exists": True,
                "bad_key": ["x"],
                "homeless_names": [42, ""],
            }
        )

        self.assertFalse(report["ok"])
        self.assertEqual(report["counts"]["unknown_keys"], 1)
        self.assertEqual(report["counts"]["invalid_values"], 2)
        self.assertEqual(report["rendered_yaml"], "{}\n")


if __name__ == "__main__":
    unittest.main()
