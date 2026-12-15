"""Compact reads of one complete, current, synthetic inventory."""

from copy import deepcopy
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import FakeHass, fa
from test_panel_bound_preview import Request, panel


class PageView(panel.AlexaSurfaceManagerPanelDataView):
    def json(self, body, status_code=200):
        return status_code, body


def inventory(size):
    endpoints = [{"endpoint_id_masked": panel.stable_mask(f"lamp-{i}"), "name": f"Lamp {i}",
                  "endpoint_id": "raw-endpoint", "appliance_id": "raw-appliance"} for i in range(size)]
    groups = [{"group_id_masked": panel.stable_mask(f"room-{i}"), "name": f"Room {i}",
               "member_count": 1, "group_id": "raw-group"} for i in range(size)]
    members = [{"member_id_masked": item["endpoint_id_masked"], "group_id_masked": group["group_id_masked"],
                "member_id": "raw-member"} for item, group in zip(endpoints, groups)]
    return {
        "generated_at": datetime.now().astimezone().isoformat(),
        "query_status": {"endpoints": {"ok": True, "status": 200}, "device_groups": {"ok": True, "status": 200},
                         "device_groups_complete": True, "device_groups_next_token_present": False},
        "endpoints": endpoints, "groups": groups, "members": members,
        "counts": {"endpoints": size, "groups": size, "members": size, "private": "raw-count"},
    }


class InventoryPages(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "inventory_20260101_120000_2.json"
        self.hass = FakeHass(temporary.name)
        self.hass.data[fa.DOMAIN].update({
            panel.DATA_CLIENT: object(), panel.CONF_OUTPUT_DIR: ".", panel.DATA_PANEL_REGISTERED: True,
        })
        self.request = Request(hass_user=SimpleNamespace(is_admin=True, is_active=True))
        self.request.app = {"hass": self.hass}
        self.save(inventory(1))

    def save(self, payload):
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        self.params = {"file": self.path.name, "revision": panel.revision(payload), "inventory_page": "0"}

    async def get(self, **params):
        self.request.query = params
        return await PageView().get(self.request)

    async def test_complete_reassembly_uses_original_order_without_raw_fields(self):
        report = inventory(501)
        # A group can contain an Echo outside the catalog of smart-home endpoints.
        report["endpoints"] = report["endpoints"][:251]
        report["counts"]["endpoints"] = 251
        self.save(report)
        status, original = await self.get()
        self.assertEqual(status, 200)
        initial = original["reports"]["inventory"]
        self.assertEqual(initial["revision"], self.params["revision"])
        self.assertEqual(len(initial["data"]["endpoints"]), 250)
        keys = {
            "endpoints": {"name", "endpoint_name", "legacy_name", "entity_id", "manufacturer", "endpoint_id_masked"},
            "groups": {"name", "group_id_masked", "member_count"},
            "members": {"member_id_masked", "group_id_masked"},
        }
        for page in range(3):
            status, body = await self.get(**{**self.params, "inventory_page": str(page)})
            self.assertEqual(status, 200)
            self.assertEqual(set(body), {"file", "revision", "page", "page_size", "counts", "data"})
            self.assertNotIn("raw-", json.dumps(body))
            self.assertEqual((body["page"], body["page_size"]), (page, 250))
            self.assertEqual(body["file"], self.path.name)
            self.assertEqual(body["revision"], initial["revision"])
            self.assertEqual(body["counts"], {section: len(report[section]) for section in keys})
            for section, allowed in keys.items():
                rows = report[section][page * 250:(page + 1) * 250]
                self.assertEqual(body["data"][section], [{k: row.get(k) for k in allowed} for row in rows])
        self.assertEqual((await self.get(**{**self.params, "inventory_page": "3"}))[0], 409)

    async def test_empty_snapshot_and_exact_boundary(self):
        for size in (0, 250):
            self.save(inventory(size))
            self.assertEqual((await self.get(**self.params))[0], 200)
            self.assertEqual((await self.get(**{**self.params, "inventory_page": "1"}))[0], 409)

    async def test_admin_only_strict_query_and_no_path_input(self):
        self.request["hass_user"].is_admin = False
        with self.assertRaises(panel.Unauthorized):
            await self.get(**self.params)
        self.request["hass_user"].is_admin = True
        with patch.object(panel, "_load_inventory_page") as loader:
            for key, values in {
                "inventory_page": ["-1", "00", "1.0", "1 ", "٢", "1" * 1000, True],
                "file": ["../" + self.path.name, "inventory_other.json", str(self.path), self.path.name + "/.."],
                "revision": ["", "a" * 63, "g" * 64], "extra": ["1"],
            }.items():
                for value in values:
                    self.assertEqual((await self.get(**{**self.params, key: value}))[0], 400)
            for key in self.params:
                self.assertEqual((await self.get(**{k: v for k, v in self.params.items() if k != key}))[0], 400)
            loader.assert_not_called()

    async def test_changed_ambiguous_expired_and_failed_workflow_snapshots(self):
        self.assertEqual((await self.get(**{**self.params, "revision": "0" * 64}))[0], 409)
        for hours in (-25, 1):
            self.save({**inventory(1), "generated_at": (datetime.now() + timedelta(hours=hours)).isoformat()})
            self.assertEqual((await self.get(**self.params))[1]["error"], "inventory_expired")
        self.save(inventory(1))
        newer = self.path.with_name("inventory_20260101_121000.json")
        newer.write_bytes(self.path.read_bytes())
        stamp = self.path.stat().st_mtime_ns
        for offset in (0, 1_000_000_000):
            os.utime(newer, ns=(stamp, stamp + offset))
            self.assertEqual((await self.get(**self.params))[1]["error"], "inventory_changed")
        os.utime(newer, ns=(stamp, stamp - 1_000_000_000))
        workflow = self.path.with_name("run_voice_ready_check_20260101_121000.json")
        workflow.write_text(json.dumps({"results": [{"service": "refresh_inventory", "status": "FAILED"}]}))
        os.utime(workflow, ns=(stamp, stamp + 1_000_000_000))
        self.assertEqual((await self.get(**self.params))[0], 409)

    async def test_report_superseded_during_validation_cannot_supply_a_page(self):
        validate = panel.require_masked_device_inventory

        def supersede(report):
            validate(report)
            newer = self.path.with_name("inventory_20260101_120100.json")
            newer.write_bytes(self.path.read_bytes())
            stamp = self.path.stat().st_mtime_ns + 1_000_000_000
            os.utime(newer, ns=(stamp, stamp))

        with patch.object(panel, "require_masked_device_inventory", side_effect=supersede):
            self.assertEqual(await self.get(**self.params), (409, {"ok": False, "error": "inventory_changed"}))

    async def test_all_rows_checked_even_when_corruption_is_beyond_first_page(self):
        original = inventory(251)
        for section, field, invalid in (
            ("members", "group_id_masked", panel.stable_mask("unknown")),
            ("members", "member_id_masked", "raw-member"),
            ("groups", "member_count", True),
            ("groups", "group_id_masked", original["groups"][0]["group_id_masked"]),
            ("endpoints", "endpoint_id_masked", original["endpoints"][0]["endpoint_id_masked"]),
            ("endpoints", "manufacturer", {"other": "raw-field"}),
        ):
            payload = deepcopy(original)
            payload[section][-1][field] = invalid
            self.save(payload)
            self.assertEqual(await self.get(**self.params), (409, {"ok": False, "error": "device_inventory_incomplete"}))
        original["members"].append(original["members"][-1])
        original["counts"]["members"] += 1
        original["groups"][-1]["member_count"] += 1
        self.save(original)
        self.assertEqual((await self.get(**self.params))[0], 409)

    async def test_malformed_partial_and_failed_reports_are_not_served(self):
        for path, error in (
            ("counts.endpoints", True), ("counts.members", 0), ("groups", None), ("errors", ["raw-error"]),
            ("status", "partial"), ("complete", False), ("query_status.endpoints.status", 206),
            ("query_status.device_groups.ok", False), ("query_status.endpoints.errors", ["raw-error"]),
            ("query_status.device_groups_next_token_present", True), ("query_status.device_groups_complete", None),
        ):
            payload = inventory(1)
            target = payload
            *keys, field = path.split(".")
            for key in keys:
                target = target[key]
            target[field] = error
            self.save(payload)
            self.assertEqual(await self.get(**self.params), (409, {"ok": False, "error": "device_inventory_incomplete"}))
