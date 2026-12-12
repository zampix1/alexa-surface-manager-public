"""Keep the service matrix and its 14B retest aligned with the public catalog."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "custom_components/alexa_surface_manager/services.yaml"
MATRIX = ROOT / "docs/MATRICE_SERVIZI_14A_IT.md"


class ServiceMatrix14ATest(unittest.TestCase):
    def test_documented_services_and_fields(self) -> None:
        services = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
        self.assertEqual(sum(len(s["fields"]) for s in services.values()), 252)
        self.assertEqual(sum("execute" in s["fields"] for s in services.values()), 17)
        rows = [
            line.strip()
            for line in MATRIX.read_text(encoding="utf-8").splitlines()
            if re.match(r"^\s*\|\s*\d+\s*\|", line)
        ]
        self.assertEqual(len(services), 60)
        self.assertEqual(len(rows), len(services))

        for index, (service, spec) in enumerate(services.items(), start=1):
            with self.subTest(row=index, service=service):
                row = rows[index - 1]
                self.assertTrue(row.endswith("|"), row)
                cells = [part.strip() for part in re.split(r"(?<!\\)\|", row[1:-1])]
                self.assertEqual(len(cells), 7, row)
                self.assertNotIn("", cells)
                self.assertEqual(cells[0], f"{index:02d}")
                self.assertEqual(cells[1], f"`{service}`")
                self.assertCountEqual(
                    cells[2].split(", "), [f"`{field}`" for field in spec["fields"]]
                )
                expected_http = "400" if service == "control_master_light" else "200"
                self.assertEqual(cells[4], expected_http)
