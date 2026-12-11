"""S6-C contract tests: build_repair_plan extraction."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
INIT_TEXT = (ROOT / "__init__.py").read_text(encoding="utf-8")
REPAIR_TEXT = (ROOT / "service_handlers_repair.py").read_text(encoding="utf-8")
REPAIR_TREE = ast.parse(REPAIR_TEXT)


def _dataclass_fields(tree: ast.Module, name: str) -> list[str]:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return [n.target.id for n in node.body if isinstance(n, ast.AnnAssign)]
    return []


class RepairExtractionTest(unittest.TestCase):
    def test_module_parses_and_handler_is_module_level(self) -> None:
        funcs = {n.name for n in REPAIR_TREE.body if isinstance(n, ast.AsyncFunctionDef)}
        self.assertIn("build_repair_plan", funcs)
        # exclusive helpers moved here
        defs = {n.name for n in REPAIR_TREE.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("_name_warning_reasons", defs)
        self.assertIn("_suggest_repair_endpoint_name", defs)

    def test_no_import_from_init(self) -> None:
        self.assertNotIn("import __init__", REPAIR_TEXT)
        self.assertNotIn("from .__init__", REPAIR_TEXT)
        self.assertNotIn("from . import __init__", REPAIR_TEXT)

    def test_context_is_frozen_and_minimal(self) -> None:
        self.assertIn("@dataclass(frozen=True)", REPAIR_TEXT)
        self.assertEqual(
            set(_dataclass_fields(REPAIR_TREE, "RepairHandlerContext")),
            {
                "get_client", "output_dir", "alexa_room_name_for_area", "area_id",
                "entity_domain", "ha_entity_area_detail", "registry_item",
                "registry_value", "registry_values", "public_area",
            },
        )

    def test_handler_and_helpers_no_longer_in_init(self) -> None:
        self.assertNotIn("    async def build_repair_plan(", INIT_TEXT)
        self.assertNotIn("def _name_warning_reasons", INIT_TEXT)
        self.assertNotIn("def _suggest_repair_endpoint_name", INIT_TEXT)

    def test_registration_binds_partial_with_context(self) -> None:
        self.assertIn("partial(_repair_build_repair_plan, hass, _repair_ctx)", INIT_TEXT)
        self.assertIn("SERVICE_BUILD_REPAIR_PLAN,\n        partial(_repair_build_repair_plan", INIT_TEXT)

    def test_service_count_unchanged(self) -> None:
        self.assertEqual(INIT_TEXT.count("hass.services.async_register("), 1)
        self.assertEqual(INIT_TEXT.count("    register_admin_service("), 60)

    def test_module_has_no_gate_or_mutation_logic(self) -> None:
        for forbidden in (
            "expected_source_hash", "_atomic_write_text", "async_rename", "async_delete",
            "async_update_group", "recommended_expected_source_hash", "_observe_apply_result",
        ):
            self.assertNotIn(forbidden, REPAIR_TEXT)
        # read-only: exactly one report write call
        self.assertEqual(REPAIR_TEXT.count("client.async_write_report("), 1)


if __name__ == "__main__":
    unittest.main()
