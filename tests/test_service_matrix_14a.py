"""Keep the service matrix and its retests aligned with the public catalog."""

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

    def test_execution_evidence_is_separate_from_previews(self) -> None:
        matrix = MATRIX.read_text(encoding="utf-8")
        rows = {
            int(cells[0]): cells[5]
            for line in matrix.splitlines()
            if re.match(r"^\| \d\d \|", line)
            for cells in [line.strip("| ").split(" | ")]
        }
        local = {
            "Scrittura e recupero", "Pulizia locale", "Scrittura HA",
            "Scrittura HA e Alexa", "Ripristino HA",
        }
        self.assertEqual({i for i, status in rows.items() if status in local}, {7, 16, 20, 38, 41, 50, 58})
        self.assertEqual(
            {i: status for i, status in rows.items() if "Alexa" in status},
            {
                38: "Scrittura HA e Alexa", 42: "Rinomina Alexa", 43: "Rinomina Alexa",
                44: "Eliminazione Alexa", 45: "Aggiunta Alexa", 46: "Rimozione Alexa",
                47: "Eliminazione Alexa",
            },
        )
        self.assertEqual({i for i, status in rows.items() if status == "Anteprima"}, {3, 40})
        self.assertEqual(rows[22], "Proposta")
        self.assertEqual(rows[39], "Piano")
        self.assertEqual(rows[40], "Anteprima")
        self.assertEqual(rows[60], "Proposta")
        self.assertIn("## Beta 1", matrix)
        self.assertIn("## Fase 14H", matrix)
        self.assertIn("## Fase 14G", matrix)
        self.assertIn("## Fase 14F", matrix)
        self.assertIn("## Fase 14E", matrix)
        self.assertIn("## Fase 14D", matrix)
        self.assertIn("## Fase 14C", matrix)
        self.assertIn("trasporto Amazon simulato", matrix)
