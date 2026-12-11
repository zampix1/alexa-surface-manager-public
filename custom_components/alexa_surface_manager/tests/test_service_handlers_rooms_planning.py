"""S6-B contract tests: rooms/planning read-only handler extraction."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
INIT_TEXT = (ROOT / "__init__.py").read_text(encoding="utf-8")
ROOMS_TEXT = (ROOT / "service_handlers_rooms.py").read_text(encoding="utf-8")
PLANNING_TEXT = (ROOT / "service_handlers_planning.py").read_text(encoding="utf-8")

ROOMS_TREE = ast.parse(ROOMS_TEXT)
PLANNING_TREE = ast.parse(PLANNING_TEXT)
INIT_TREE = ast.parse(INIT_TEXT)


def _async_funcs(tree: ast.Module) -> set[str]:
    return {n.name for n in tree.body if isinstance(n, ast.AsyncFunctionDef)}


def _dataclass_fields(tree: ast.Module, name: str) -> list[str]:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return [n.target.id for n in node.body if isinstance(n, ast.AnnAssign)]
    return []


class RoomsPlanningExtractionTest(unittest.TestCase):
    ROOMS_HANDLERS = {
        "audit_alexa_to_ha",
        "build_room_sync_plan",
        "build_room_assignment_editor",
        "suggest_ha_areas_from_alexa",
    }
    PLANNING_HANDLERS = {"build_autofix_plan"}

    def test_modules_parse_and_expose_module_level_handlers(self) -> None:
        self.assertTrue(self.ROOMS_HANDLERS.issubset(_async_funcs(ROOMS_TREE)))
        self.assertTrue(self.PLANNING_HANDLERS.issubset(_async_funcs(PLANNING_TREE)))

    def test_no_import_from_init(self) -> None:
        for text in (ROOMS_TEXT, PLANNING_TEXT):
            self.assertNotIn("import __init__", text)
            self.assertNotIn("from .__init__", text)
            self.assertNotIn("from . import __init__", text)

    def test_contexts_are_frozen_and_minimal(self) -> None:
        rooms_fields = _dataclass_fields(ROOMS_TREE, "RoomsHandlerContext")
        planning_fields = _dataclass_fields(PLANNING_TREE, "PlanningHandlerContext")
        self.assertEqual(
            set(rooms_fields),
            {
                "get_client", "output_dir", "load_ignore_policy", "alexa_to_ha_audit_report",
                "build_room_sync_plan_from_audit", "room_assignment_editor_report",
                "alexa_room_name_for_area", "registry_value", "registry_values",
                "ha_entity_area_detail", "area_id",
            },
        )
        self.assertEqual(
            set(planning_fields),
            {
                "get_client", "output_dir", "report_path_from_call",
                "rooms_report_from_inventory", "complex_device_policy_report",
                "annotate_action", "bucket_annotated_action",
            },
        )
        self.assertIn("@dataclass(frozen=True)", ROOMS_TEXT)
        self.assertIn("@dataclass(frozen=True)", PLANNING_TEXT)

    def test_handlers_no_longer_nested_in_init(self) -> None:
        for name in self.ROOMS_HANDLERS | self.PLANNING_HANDLERS:
            self.assertNotIn(f"    async def {name}(", INIT_TEXT)
        # build_repair_plan extracted in S6-C
        self.assertNotIn("    async def build_repair_plan(", INIT_TEXT)

    def test_registration_binds_partials_with_context(self) -> None:
        for handler, ctx in (
            ("_rooms_audit_alexa_to_ha", "_rooms_ctx"),
            ("_rooms_build_room_sync_plan", "_rooms_ctx"),
            ("_rooms_build_room_assignment_editor", "_rooms_ctx"),
            ("_rooms_suggest_ha_areas_from_alexa", "_rooms_ctx"),
            ("_planning_build_autofix_plan", "_planning_ctx"),
        ):
            self.assertIn(f"partial({handler}, hass, {ctx})", INIT_TEXT)

    def test_service_count_unchanged(self) -> None:
        self.assertEqual(INIT_TEXT.count("hass.services.async_register("), 1)
        self.assertEqual(INIT_TEXT.count("    register_admin_service("), 60)

    def test_no_cloud_mutation_or_protected_write_in_modules(self) -> None:
        for text in (ROOMS_TEXT, PLANNING_TEXT):
            for forbidden in ("async_rename", "async_delete", "async_update_group", "_atomic_write_text", "expected_source_hash"):
                self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
