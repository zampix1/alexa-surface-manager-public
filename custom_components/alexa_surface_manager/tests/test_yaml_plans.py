from __future__ import annotations

import sys
import unittest
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

spec = importlib.util.spec_from_file_location("alexa_surface_manager_yaml_plans", ROOT / "yaml_plans.py")
assert spec is not None
yaml_plans = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(yaml_plans)

build_alexa_yaml_plan_report = yaml_plans.build_alexa_yaml_plan_report
build_semantic_yaml_plan_report = yaml_plans.build_semantic_yaml_plan_report
build_yaml_cleanup_plan_report = yaml_plans.build_yaml_cleanup_plan_report


class AlexaSurfaceManagerYamlPlanTest(unittest.TestCase):
    def test_cleanup_plan_promotes_only_missing_ha_cleanup(self) -> None:
        audit_report = {
            "path": "alexa_surface_manager/audit_alexa_yaml_fixture.json",
            "yaml_path": "alexa.yaml",
            "rows": [
                {"entity_id": "sensor.old_debug", "issues": ["ha_entity_missing"]},
                {"entity_id": "light.old_lamp", "issues": ["ha_entity_missing"]},
                {"entity_id": "sensor.name_mismatch", "issues": ["alexa_name_mismatch"]},
            ],
        }

        plan = build_alexa_yaml_plan_report(audit_report)
        cleanup = build_yaml_cleanup_plan_report(plan)

        self.assertEqual(cleanup["counts"]["safe_actions"], 2)
        self.assertEqual(cleanup["counts"]["manual_review_actions"], 2)
        self.assertEqual(cleanup["counts"]["blocked_actions"], 0)
        self.assertEqual({row["data"]["entity_id"] for row in cleanup["safe_actions"]}, {"sensor.old_debug"})
        self.assertEqual({row["data"]["entity_id"] for row in cleanup["manual_review_actions"]}, {"light.old_lamp"})
        self.assertEqual(
            {row["review_reason"] for row in cleanup["manual_review_actions"]},
            {"high_value_voice_domain_requires_manual_review"},
        )

    def test_cleanup_plan_blocks_malformed_actions(self) -> None:
        cleanup = build_yaml_cleanup_plan_report(
            {
                "manual_review_actions": [
                    "not-a-mapping",
                    {
                        "service": "yaml_remove_include_entity",
                        "reason": "included_entity_references_existing_ha_entity",
                        "data": {"entity_id": "sensor.keep"},
                    },
                    {
                        "service": "yaml_remove_entity_config",
                        "reason": "entity_config_references_missing_ha_entity",
                        "data": {},
                    },
                ]
            }
        )

        self.assertEqual(cleanup["counts"]["blocked_actions"], 3)
        self.assertEqual(
            {row["blocked_reason"] for row in cleanup["blocked_actions"]},
            {
                "source_action_is_not_a_mapping",
                "cleanup_action_reason_not_missing_ha_entity",
                "missing_entity_id",
            },
        )

    def test_semantic_yaml_plan_buckets_safe_review_and_blocked_actions(self) -> None:
        report = {
            "path": "alexa_surface_manager/build_semantic_device_model_fixture.json",
            "yaml_path": "alexa.yaml",
            "rows": [
                {
                    "master_entity": "light.lampada_test",
                    "raw_entities_in_include": ["switch.raw_power"],
                }
            ],
            "suggested_actions": [
                {
                    "service": "yaml_add_exclude_entity",
                    "data": {"entity_id": "switch.raw_power", "covered_by_master": "light.lampada_test"},
                },
                {
                    "service": "yaml_add_exclude_entity",
                    "data": {"entity_id": "light.raw_feature", "covered_by_master": "light.lampada_test"},
                },
                {
                    "service": "yaml_add_entity_config",
                    "data": {"entity_id": "light.lampada_test", "entity_config": {"name": "Lampada test"}},
                },
                {"service": "yaml_add_include_entity", "data": {"entity_id": "light.lampada_test"}},
                {
                    "service": "remove_endpoint_from_group",
                    "data": {"entity_id": "switch.raw_power", "group_name": "Salotto"},
                },
            ],
        }

        plan = build_semantic_yaml_plan_report(report)

        self.assertEqual(plan["counts"], {"safe_actions": 2, "manual_review_actions": 2, "blocked_actions": 1, "actions": 5})
        self.assertEqual(
            [row["service"] for row in plan["safe_actions"]],
            ["yaml_add_exclude_entity", "yaml_add_entity_config"],
        )
        self.assertEqual(plan["manual_review_actions"][0]["review_reason"], "remove_raw_entity_from_include_entities_before_adding_exclude")
        self.assertEqual(plan["blocked_actions"][0]["blocked_reason"], "non_yaml_action_for_semantic_yaml_plan")


if __name__ == "__main__":
    unittest.main()
