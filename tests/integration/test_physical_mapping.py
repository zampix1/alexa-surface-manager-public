"""Literal mapping changes preserve configuration and stop on stale evidence."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from asm_test_paths import COMPONENT as ROOT

PACKAGE = "_physical_mapping_tests"
package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules.setdefault(PACKAGE, package)
spec = importlib.util.spec_from_file_location(f"{PACKAGE}.physical_mapping", ROOT / "physical_mapping.py")
pm = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = pm
spec.loader.exec_module(pm)

TEXT = """# Header preserved
homeassistant:
  name: !secret household_name
  customize: !include customize.yaml
alexa_surface_manager:
  output_dir: reports
  room_name_map:
    "Landing": "Upper floor" # selected comment
    "Study": "Office"
    "Hall": "Entry"
automation: !include automations.yaml
template:
  - sensor:
      - name: example
        state: "{{ 'unchanged' }}"
"""
MAPPING = {"Landing": "Upper floor", "Study": "Office", "Hall": "Entry"}
REQUEST = {"type": "remove_room_mapping", "area_name": "Landing", "expected_group_name": "Upper floor"}


def complete(coro):
    try:
        coro.send(None)
    except StopIteration as stopped:
        return stopped.value
    finally:
        coro.close()
    raise AssertionError("Unexpected suspension in synchronous fixture")


class MappingTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "configuration.yaml"
        self.raw = TEXT.encode()
        self.path.write_bytes(self.raw)
        self.client = SimpleNamespace(config_path=self.root)
        self.hass = SimpleNamespace(
            data={pm.DOMAIN: {pm.CONF_ROOM_NAME_MAP: deepcopy(MAPPING)}},
            config_entries=SimpleNamespace(async_entries=lambda domain: []),
        )
        async def executor(fn, *args):
            return fn(*args)
        self.hass.async_add_executor_job = executor

    def build(self, request=None):
        return complete(pm.build_mapping_action(self.hass, self.client, request or REQUEST))

    def apply(self, action, execute=True):
        return complete(pm.apply_mapping_action(self.hass, self.client, action, execute))

    def unchanged(self, raw=None, runtime=None):
        self.assertEqual(self.path.read_bytes(), self.raw if raw is None else raw)
        self.assertEqual(self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP], MAPPING if runtime is None else runtime)

    def test_secret_include_nested_and_comments_preserved(self):
        action = self.build()
        self.assertEqual(action["status"], "READY")
        self.assertNotIn("household_name", json.dumps(action))
        self.assertNotIn("selected comment", json.dumps(action))
        result = self.apply(action)
        expected = self.raw.replace(b'    "Landing": "Upper floor" # selected comment\n', b"")
        self.assertTrue(result["ok"] and result["runtime_updated"] and result["postconditions_verified"])
        self.assertEqual(self.path.read_bytes(), expected)
        self.assertEqual(Path(result["backup_path"]).read_bytes(), self.raw)
        self.assertEqual(self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP], {"Study": "Office", "Hall": "Entry"})

    def test_crlf_and_utf8_bom_preserved_byte_for_byte(self):
        self.raw = b"\xef\xbb\xbf" + TEXT.replace("\n", "\r\n").encode()
        self.path.write_bytes(self.raw)
        result = self.apply(self.build())
        self.assertTrue(result["ok"])
        self.assertEqual(self.path.read_bytes(), self.raw.replace(
            b'    "Landing": "Upper floor" # selected comment\r\n', b""))

    def test_dry_run_creates_no_backup_and_changes_no_state(self):
        result = self.apply(self.build(), False)
        self.assertEqual(result["status"], "DRY_RUN")
        self.assertIsNone(result["backup_path"])
        self.unchanged()
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_wrong_requested_group_is_blocked(self):
        action = self.build({**REQUEST, "expected_group_name": "Other floor"})
        self.assertEqual(action["status"], "BLOCKED")
        self.unchanged()

    def test_config_entry_mode_blocked_at_build_and_apply(self):
        action = self.build()
        self.hass.config_entries.async_entries = lambda domain: [object()]
        self.assertEqual(self.build()["reason"], "config_entry_mapping_not_supported")
        self.assertEqual(self.apply(action)["reason"], "config_entry_mapping_not_supported")
        self.unchanged()

    def test_stale_source_and_tampered_candidate_are_blocked(self):
        action = self.build()
        changed = self.raw + b"# subsequent edit\n"
        self.path.write_bytes(changed)
        self.assertEqual(self.apply(action)["reason"], "stale_mapping_plan")
        self.unchanged(raw=changed)
        self.path.write_bytes(self.raw)
        action["candidate_hash"] = "0" * 64
        self.assertEqual(self.apply(action)["reason"], "stale_mapping_plan")
        self.unchanged()

    def test_runtime_full_map_mismatch_blocks_even_if_target_same(self):
        action = self.build()
        changed = {**MAPPING, "Study": "Changed"}
        self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP] = changed
        self.assertEqual(self.apply(action)["reason"], "stale_runtime_mapping")
        self.assertEqual(self.build()["reason"], "yaml_runtime_mapping_mismatch")
        self.unchanged(runtime=changed)

    def test_parser_rejects_ambiguous_or_multiline_forms(self):
        cases = [
            TEXT.replace('room_name_map:\n    "Landing": "Upper floor" # selected comment\n    "Study": "Office"\n    "Hall": "Entry"',
                         'room_name_map: {"Landing": "Upper floor", "Study": "Office", "Hall": "Entry"}'),
            TEXT.replace('"Landing": "Upper floor"', '"Landing": &room "Upper floor"'),
            TEXT + "\ncopy: *room\n",
            TEXT.replace('"Landing": "Upper floor" # selected comment', '"Landing": >-\n      Upper floor'),
            TEXT.replace('    "Hall": "Entry"', '    "Landing": "Duplicate"'),
            TEXT.replace('  room_name_map:', '  room_name_map: !include mapping.yaml\n  unused:'),
            TEXT + "\nalexa_surface_manager:\n  room_name_map: {}\n",
        ]
        for text in cases:
            with self.subTest(text=text[-70:]):
                raw = text.encode()
                self.path.write_bytes(raw)
                self.assertFalse(self.build()["ok"])
                self.unchanged(raw=raw)

    def test_last_entry_is_not_replaced_with_yaml_null(self):
        self.path.write_bytes(b"alexa_surface_manager:\n  room_name_map:\n    Landing: Upper floor\n")
        self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP] = {"Landing": "Upper floor"}
        self.assertEqual(self.build()["reason"], "last_mapping_entry_requires_explicit_empty_map")

    def test_backup_failure_keeps_configuration_and_runtime(self):
        action = self.build()
        with patch.object(pm, "_write_backup", side_effect=OSError("private-sensitive-text")):
            result = self.apply(action)
        self.assertFalse(result["ok"])
        self.assertEqual(result["errors"], ["OSError"])
        self.assertNotIn("private-sensitive-text", json.dumps(result))
        self.unchanged()

    def test_backup_verification_failure_blocks_before_replace(self):
        action = self.build()
        original = Path.read_bytes
        def corrupted_backup(path):
            return b"corrupt" if ".bak_asm_mapping_" in path.name else original(path)
        with patch.object(Path, "read_bytes", corrupted_backup):
            result = self.apply(action)
        self.assertEqual(result["reason"], "mapping_backup_verification_failed")
        self.unchanged()

    def test_edit_between_backup_and_write_is_not_overwritten(self):
        action = self.build()
        original = pm._write_backup
        changed = self.raw + b"# concurrent source update\n"
        def backup_then_edit(path, raw):
            backup = original(path, raw)
            path.write_bytes(changed)
            return backup
        with patch.object(pm, "_write_backup", backup_then_edit):
            result = self.apply(action)
        self.assertEqual(result["reason"], "configuration_changed_after_backup")
        self.unchanged(raw=changed)

    def test_atomic_write_failure_is_reported_uncertain_without_retry(self):
        action = self.build()
        with patch.object(pm, "_atomic_write_bytes", side_effect=OSError("private-detail")) as writer:
            result = self.apply(action)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["outcome"], "unverified_do_not_retry")
        self.assertEqual(writer.call_count, 1)
        self.unchanged()

    def test_bad_post_write_hash_does_not_update_runtime(self):
        action = self.build()
        def wrong_write(path, raw):
            path.write_bytes(raw + b"# interfering writer\n")
        with patch.object(pm, "_atomic_write_bytes", wrong_write):
            result = self.apply(action)
        self.assertFalse(result["ok"])
        self.assertTrue(result["changed"])
        self.assertEqual(result["reason"], "mapping_written_hash_mismatch")
        self.assertFalse(result["runtime_updated"])
        self.assertEqual(self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP], MAPPING)

    def test_runtime_change_during_io_is_preserved_and_not_reported_success(self):
        action = self.build()
        changed = {**MAPPING, "Study": "Concurrent update"}
        async def executor(fn, *args):
            result = fn(*args)
            self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP] = changed
            return result
        self.hass.async_add_executor_job = executor
        result = self.apply(action)
        self.assertFalse(result["ok"])
        self.assertTrue(result["changed"])
        self.assertFalse(result["runtime_updated"])
        self.assertEqual(result["reason"], "runtime_mapping_changed_during_operation")
        self.assertEqual(self.hass.data[pm.DOMAIN][pm.CONF_ROOM_NAME_MAP], changed)

    def test_missing_contract_and_wrong_path_are_blocked(self):
        action = self.build()
        self.assertEqual(self.apply({**action, "contract_version": 0})["reason"], "mapping_action_contract_required")
        self.assertEqual(self.apply({**action, "configuration_path": str(self.root / "other.yaml")})["reason"],
                         "stale_mapping_plan")
        self.unchanged()


if __name__ == "__main__":
    unittest.main()
