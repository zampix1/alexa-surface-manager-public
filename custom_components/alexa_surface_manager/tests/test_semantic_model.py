from __future__ import annotations

import importlib.util
from types import SimpleNamespace
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

spec = importlib.util.spec_from_file_location("alexa_surface_manager_semantic_model", ROOT / "semantic_model.py")
assert spec is not None
semantic_model = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(semantic_model)

build_semantic_device_model_report = semantic_model.build_semantic_device_model_report
semantic_models_from_package_payload = semantic_model.semantic_models_from_package_payload
semantic_models_from_policy_payload = semantic_model.semantic_models_from_policy_payload


PACKAGE = {
    "template": [
        {
            "light": [
                {
                    "name": "Lampada Test",
                    "unique_id": "lampada_test_master",
                    "default_entity_id": "light.lampada_test",
                    "turn_on": {
                        "service": "script.lampada_test_on",
                    },
                    "set_temperature": {
                        "service": "light.turn_on",
                        "target": {"entity_id": "light.raw_feature"},
                    },
                }
            ]
        }
    ]
}

SCRIPTS = {
    "lampada_test_on": {
        "sequence": [
            {
                "service": "switch.turn_on",
                "target": {"entity_id": "switch.raw_power"},
            }
        ]
    }
}


class AlexaSurfaceManagerSemanticModelTest(unittest.TestCase):
    def test_package_and_policy_models_are_extracted(self) -> None:
        package_models = semantic_models_from_package_payload(
            PACKAGE,
            source_path="packages/lampada_test.yaml",
            scripts_by_service={"script.lampada_test_on": SCRIPTS["lampada_test_on"]},
        )
        policy_models, errors = semantic_models_from_policy_payload(
            {
                "semantic_devices": {
                    "policy_lamp": {
                        "name": "Policy lamp",
                        "master_entity": "light.policy_lamp",
                        "power_entities": ["switch.policy_power"],
                        "feature_entities": ["light.policy_feature"],
                        "supported_features": ["brightness", "color_temperature"],
                    }
                }
            },
            source_path="alexa_surface_manager/semantic_devices.yaml",
        )

        self.assertEqual(errors, [])
        self.assertEqual(package_models[0]["master_entity"], "light.lampada_test")
        self.assertEqual(package_models[0]["power_entities"], ["switch.raw_power"])
        self.assertEqual(package_models[0]["feature_entities"], ["light.raw_feature"])
        self.assertEqual(package_models[0]["supported_features"], ["color_temperature"])
        self.assertEqual(policy_models[0]["master_entity"], "light.policy_lamp")
        self.assertEqual(policy_models[0]["supported_features"], ["brightness", "color_temperature"])

    def test_semantic_report_flags_raw_endpoint_exposure(self) -> None:
        report = build_semantic_device_model_report(
            inventory={
                "endpoints": [
                    {
                        "endpoint_id": "master-id",
                        "name": "Lampada Test",
                        "entity_id": "light.lampada_test",
                        "manufacturer": "Home Assistant",
                        "capabilities": ["Alexa.ColorTemperatureController"],
                    },
                    {
                        "endpoint_id": "raw-power-id",
                        "name": "raw power",
                        "entity_id": "switch.raw_power",
                        "manufacturer": "Home Assistant",
                    },
                ],
                "members": [
                    {
                        "group_id": "room-id",
                        "group_name": "Salotto",
                        "member_id": "master-id",
                        "member_name": "Lampada Test",
                    },
                    {
                        "group_id": "room-id",
                        "group_name": "Salotto",
                        "member_id": "raw-power-id",
                        "member_name": "raw power",
                    },
                ],
            },
            yaml_payload={
                "smart_home": {
                    "filter": {
                        "include_entities": ["light.lampada_test", "switch.raw_power"],
                        "exclude_entities": ["light.raw_feature"],
                    },
                    "entity_config": {
                        "light.lampada_test": {"name": "Lampada Test", "display_categories": "LIGHT"},
                    },
                }
            },
            package_payloads=[("packages/lampada_test.yaml", PACKAGE)],
            policy_payload={},
            policy_path=None,
            scripts_payload=SCRIPTS,
            read_errors=[],
            state_lookup=lambda entity_id: SimpleNamespace(state="on") if entity_id == "light.lampada_test" else None,
        )

        self.assertEqual(report["counts"]["semantic_devices"], 1)
        self.assertEqual(report["counts"]["needs_fix"], 1)
        self.assertEqual(report["rows"][0]["raw_entities_in_include"], ["switch.raw_power"])
        self.assertEqual(report["rows"][0]["raw_entities_in_exclude"], ["light.raw_feature"])
        self.assertNotIn("endpoint_id", report["rows"][0]["master_endpoint"])
        self.assertNotIn("group_id", report["rows"][0]["master_memberships"][0])
        self.assertEqual(
            report["counts"]["actions_by_service"],
            {
                "remove_endpoint_from_group": 1,
                "yaml_add_exclude_entity": 1,
                "yaml_remove_include_entity": 1,
            },
        )


if __name__ == "__main__":
    unittest.main()
