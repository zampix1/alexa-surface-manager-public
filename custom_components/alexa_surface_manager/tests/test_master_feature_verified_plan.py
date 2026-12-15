"""Portable AST execution of the opt-in Matter master creation plan."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import re
import unittest

from jinja2.nativetypes import NativeEnvironment
import yaml


ROOT = Path(__file__).resolve().parents[1]


def _builders():
    names = {
        "_quoted_template", "_master_feature_template_snippet", "_semantic_policy_snippet",
        "_alexa_master_feature_yaml_snippet", "_master_feature_create_plan_report",
        "_slug_from_name", "_entity_domain",
    }
    tree = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
    namespace = {"json": json, "yaml": yaml, "re": re}
    module = ast.fix_missing_locations(ast.Module(body=[future, *nodes], type_ignores=[]))
    exec(compile(module, str(ROOT / "__init__.py"), "exec"), namespace)
    return namespace


class VerifiedMatterCreatePlanTest(unittest.TestCase):
    def setUp(self):
        self.builders = _builders()
        self.data = dict(
            name="Fixture lamp", master_entity="light.fixture_master",
            power_entity="switch.fixture_power", feature_entity="light.fixture_bulb",
            area="Fixture area", supported_features=["brightness", "color_temperature", "color"],
            inferred_supported_features=[], entity_exists={}, package_path="packages/example.yaml",
            yaml_path="alexa.yaml", semantic_policy_path="alexa_surface_manager/semantic_devices.yaml",
            display_category="LIGHT",
        )

    def _plan(self, **values):
        return self.builders["_master_feature_create_plan_report"](**{**self.data, **values})

    def test_default_plan_and_legacy_package_are_unchanged(self):
        self.assertEqual(self._plan(), self._plan(verified_matter=False))
        snippet = self.builders["_master_feature_template_snippet"](
            name=self.data["name"], unique_id="fixture_master",
            master_entity=self.data["master_entity"], power_entity=self.data["power_entity"],
            feature_entity=self.data["feature_entity"], supported_features=self.data["supported_features"],
        )
        # SHA-256 of the same synthetic fixture from the generator before this opt-in.
        self.assertEqual(hashlib.sha256(snippet.encode()).hexdigest(),
                         "9f538ea46fe3322bdee45a23fba73c53f9f77eca2a243428e235ba9280ad980e")

    def test_invalid_entities_and_feedback_loops_never_generate_snippets(self):
        for invalid in ({"power_entity": "light.fixture_bulb"}, {"feature_entity": "switch.fixture"},
                        {"power_entity": "switch.fixture\ninvalid"}, {"master_entity": "light.fixture_bulb"}):
            with self.subTest(invalid=invalid):
                report = self._plan(**invalid)
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["counts"]["snippets"], 0)
                self.assertEqual(report["counts"]["suggested_actions"], 0)

    def test_preview_identifies_template_and_exact_scripts(self):
        report = self._plan(supported_features=["brightness"])
        self.assertEqual(report["status"], "preview")
        row = report["rows"][0]
        self.assertEqual(row["template_type"], "scripts")
        self.assertFalse(row["verified_matter"])
        self.assertEqual(row["required_scripts"], [
            "script.matter_shelly_master_off", "script.matter_shelly_master_on", "script.matter_shelly_master_set_level",
        ])

    def test_verified_plan_routes_every_action_through_bound_service(self):
        row = self._plan(verified_matter=True, feature_platform="matter")["rows"][0]
        self.assertTrue(row["verified_matter"])
        self.assertEqual(row["template_type"], "verified_matter")
        self.assertEqual(row["required_scripts"], [])
        self.assertEqual(row["status"], "ready")
        light = yaml.safe_load(row["snippets"]["package_yaml"])["template"][0]["light"][0]
        for name in ("turn_on", "turn_off", "set_level", "set_temperature", "set_hs", "set_rgb"):
            with self.subTest(action=name):
                self.assertEqual(len(light[name]), 1)
                action = light[name][0]
                self.assertEqual(action["service"], "alexa_surface_manager.control_master_light")
                data = action["data"]
                for key in ("master_entity", "power_entity", "feature_entity"):
                    self.assertEqual(data[key], self.data[key])
                self.assertIs(data["execute"], True)
                self.assertIs(data["confirm"], True)
                self.assertEqual(data["operation"], "turn_off" if name == "turn_off" else "turn_on")
        self.assertNotIn("brightness", light["turn_off"][0]["data"])
        self.assertEqual(light["set_temperature"][0]["data"]["color_temp_kelvin"],
                         "{{ color_temp_kelvin | default(none) }}")
        self.assertEqual(light["set_hs"][0]["data"]["hs_color"], ["{{ h }}", "{{ s }}"])
        self.assertEqual(light["set_rgb"][0]["data"]["rgb_color"], ["{{ r }}", "{{ g }}", "{{ b }}"])
        self.assertNotIn("script.matter_shelly_master", row["snippets"]["package_yaml"])
        policy = yaml.safe_load(row["snippets"]["semantic_policy_yaml"])["semantic_devices"]
        binding = next(iter(policy.values()))
        self.assertEqual(binding["master_entity"], self.data["master_entity"])
        self.assertEqual(binding["power_entities"], [self.data["power_entity"]])
        self.assertEqual(binding["feature_entities"], [self.data["feature_entity"]])

    def test_unspecified_brightness_remains_none_and_explicit_level_is_forwarded(self):
        row = self._plan(verified_matter=True, feature_platform="matter")["rows"][0]
        light = yaml.safe_load(row["snippets"]["package_yaml"])["template"][0]["light"][0]
        env = NativeEnvironment()
        for action in ("turn_on", "set_temperature", "set_hs", "set_rgb"):
            expression = light[action][0]["data"]["brightness"]
            self.assertIsNone(env.from_string(expression).render())
            self.assertIsNone(env.from_string(expression).render(brightness=None))
            self.assertEqual(env.from_string(expression).render(brightness=73), 73)
        self.assertEqual(env.from_string(light["set_level"][0]["data"]["brightness"]).render(brightness=41), 41)

    def test_standard_scripts_keep_optional_level_sentinel_and_color_values(self):
        row = self._plan()["rows"][0]
        light = yaml.safe_load(row["snippets"]["package_yaml"])["template"][0]["light"][0]
        env = NativeEnvironment()
        actions = {
            "turn_on": ({}, {}),
            "set_hs": ({"h": 210, "s": 60}, {"hue": 210, "saturation": 60}),
            "set_rgb": ({"r": 0, "g": 31, "b": 255}, {"red": 0, "green": 31, "blue": 255}),
            "set_temperature": ({"color_temp": 285, "color_temp_kelvin": 3500},
                                {"color_temp": 285, "color_temp_kelvin": 3500}),
        }
        for action, (inputs, expected) in actions.items():
            data = light[action][0]["data"]
            for variables, level in (({}, 0), ({"brightness": None}, 0), ({"brightness": 12}, 12)):
                with self.subTest(action=action, variables=variables):
                    for key, value in {**expected, "brightness": level}.items():
                        self.assertEqual(env.from_string(data[key]).render(**inputs, **variables), value)

    def test_verified_cct_uses_reversed_kelvin_limits_with_fallback(self):
        row = self._plan(verified_matter=True, feature_platform="matter")["rows"][0]
        light = yaml.safe_load(row["snippets"]["package_yaml"])["template"][0]["light"][0]
        env = NativeEnvironment()
        for low, high, expected in ((2200, 5000, (200, 455)), (2700, 6500, (154, 370)),
                                    (None, None, (153, 555)), (0, 5000, (153, 555)),
                                    (5000, 2200, (153, 555)), ("unknown", "bad", (153, 555))):
            def attr(entity, key):
                self.assertEqual(entity, self.data["feature_entity"])
                return {"min_color_temp_kelvin": low, "max_color_temp_kelvin": high}[key]
            with self.subTest(low=low, high=high):
                limits = tuple(env.from_string(light[key]).render(state_attr=attr)
                               for key in ("min_mireds", "max_mireds"))
                self.assertEqual(limits, expected)

    def test_non_matter_and_unknown_platforms_block_without_snippets(self):
        for platform in ("", "mqtt", "zha", "template"):
            with self.subTest(platform=platform):
                report = self._plan(verified_matter=True, feature_platform=platform)
                row = report["rows"][0]
                self.assertEqual(report["counts"]["blocked"], 1)
                self.assertEqual(row["status"], "blocked")
                self.assertIn("verified_matter_requires_matter_feature", row["errors"])
                self.assertEqual(row["snippets"], {})
                self.assertEqual(row["suggested_actions"], [])

    def test_only_selected_capabilities_add_actions(self):
        row = self._plan(verified_matter=True, feature_platform="matter", supported_features=["brightness"])["rows"][0]
        light = yaml.safe_load(row["snippets"]["package_yaml"])["template"][0]["light"][0]
        self.assertIn("set_level", light)
        for name in ("set_temperature", "set_hs", "set_rgb"):
            self.assertNotIn(name, light)


if __name__ == "__main__":
    unittest.main()
