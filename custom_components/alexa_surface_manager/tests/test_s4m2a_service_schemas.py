"""S4-M2A: inline service schemas were extracted to service_schemas.py.

Static text checks only (service_schemas.py imports Home Assistant, so it is not
imported here). Verifies the mechanical extraction: 60 schema constants defined,
60 register calls reference a *_SCHEMA constant, no inline vol.Schema remains,
and the shared selector helpers moved along with the schemas.
"""

from __future__ import annotations

import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
INIT = (ROOT / "__init__.py").read_text(encoding="utf-8")
SCHEMAS = (ROOT / "service_schemas.py").read_text(encoding="utf-8")


class ServiceSchemaExtractionTest(unittest.TestCase):
    def test_registration_uses_named_schemas(self):
        self.assertEqual(INIT.count("hass.services.async_register("), 1)
        self.assertEqual(INIT.count("    register_admin_service("), 60)
        self.assertEqual(len(re.findall(r"schema=[A-Z_]+_SCHEMA", INIT)), 60)
        self.assertNotIn("schema=vol.Schema", INIT)

    def test_schema_constants_defined(self):
        defined = set(re.findall(r"^([A-Z_]+_SCHEMA) = ", SCHEMAS, re.M))
        self.assertEqual(len(defined), 60)
        referenced = set(re.findall(r"schema=([A-Z_]+_SCHEMA)", INIT))
        self.assertEqual(referenced, defined)

    def test_selectors_moved(self):
        for sel in ("endpoint_selector", "group_selector", "execute_field"):
            self.assertIn(sel, SCHEMAS)
        self.assertIn("from .service_schemas import", INIT)

    def test_execute_and_hash_fields_preserved(self):
        self.assertIn('"execute"', SCHEMAS)
        self.assertIn("expected_source_hash", SCHEMAS)


if __name__ == "__main__":
    unittest.main()
