"""Invalid panel targets must not disappear during action payload cleanup."""
from __future__ import annotations

import importlib
from types import SimpleNamespace
import unittest

from test_c3_confirm_gating import fa

panel = importlib.import_module("alexa_surface_manager.panel")


def complete(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value
    coroutine.close()
    raise AssertionError("Unexpected pending I/O")


def real_panel_functions():
    class View(panel.AlexaSurfaceManagerPanelActionView):
        def json(self, value, status_code=200):
            return {"status": status_code, "body": value}

    return {"_clean_action": panel._clean_action, "AlexaSurfaceManagerPanelActionView": View}


class PanelSelectorBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.ns = real_panel_functions()
        self.calls = []

        async def service_call(*args, **kwargs):
            self.calls.append((args, kwargs))

        self.hass = SimpleNamespace(
            services=SimpleNamespace(async_call=service_call),
            data={fa.DOMAIN: {panel.DATA_PANEL_REGISTERED: True, panel.DATA_CLIENT: object()}},
        )

    def request(self, data, execute=True, confirmation="EXECUTE", service="rename_endpoint"):
        payload = {
            "service": service, "data": data,
            "execute": execute, "confirm_execute": confirmation,
        }
        hass = self.hass

        class Request(dict):
            app = {"hass": hass}

            async def json(self):
                return payload

        return Request(hass_user=SimpleNamespace(is_admin=True, id="reviewer"))

    def test_bad_provided_selector_rejected_before_dispatch_even_with_valid_name(self):
        for execute in (False, True):
            for key, value in (
                ("entity_id", ""), ("entity_id", "missing_domain"),
                ("entity_id", " light.example"), ("entity_id", False),
                ("endpoint_id", ""), ("group_name", " "), ("group_id", []),
            ):
                with self.subTest(key=key, value=value, execute=execute):
                    view = self.ns["AlexaSurfaceManagerPanelActionView"]()
                    result = complete(view.post(self.request({
                        "name": "Target", "new_name": "Renamed",
                        "allow_multiple": True, key: value,
                    }, execute=execute)))
                    self.assertEqual(result["status"], 400)
                    self.assertEqual(result["body"]["error"], "invalid_selector")
                    self.assertEqual(self.calls, [])

    def test_valid_target_and_execution_gate_are_preserved(self):
        view = self.ns["AlexaSurfaceManagerPanelActionView"]()
        data = {"entity_id": "light.example", "new_name": "Renamed", "allow_multiple": False}
        blocked = complete(view.post(self.request(data, confirmation="")))
        self.assertEqual(blocked["body"]["error"], "execute_confirmation_required")
        self.assertEqual(self.calls, [])
        result = complete(view.post(self.request(data)))
        self.assertEqual(result["status"], 409)
        self.assertEqual(result["body"]["error"], "plan_required")
        self.assertEqual(self.calls, [])

    def test_dry_run_stays_dry_and_optional_null_is_omitted(self):
        view = self.ns["AlexaSurfaceManagerPanelActionView"]()
        result = complete(view.post(self.request({
            "entity_id": "light.example", "endpoint_id": None,
            "new_name": "Renamed",
        }, execute=False)))
        self.assertEqual(result["status"], 200)
        self.assertEqual(self.calls[0][0][2], {
            "entity_id": "light.example", "new_name": "Renamed", "execute": False,
        })

    def test_optional_label_in_non_selector_service_keeps_derived_name_behavior(self):
        cleaned = self.ns["_clean_action"](
            "build_master_feature_create_plan",
            {"name": "", "master_entity": "light.example"},
        )
        self.assertEqual(cleaned, {"master_entity": "light.example"})

    def test_light_plan_requires_three_distinct_entities_and_preserves_matter_option(self):
        view = self.ns["AlexaSurfaceManagerPanelActionView"]()
        service = "build_master_feature_create_plan"
        data = {"power_entity": "switch.relay", "master_entity": "light.virtual", "feature_entity": "light.bulb"}
        for invalid in ({}, {**data, "power_entity": "cover.test"}, {**data, "feature_entity": "light.virtual"},
                        {**data, "master_entity": "light.bad id"}, {**data, "verified_matter": "false"}):
            with self.subTest(invalid=invalid):
                result = complete(view.post(self.request(invalid, execute=False, service=service)))
                self.assertFalse(result["body"]["ok"])
        self.assertEqual(self.calls, [])
        request = {**data, "verified_matter": True, "supported_features": ["brightness"]}
        result = complete(view.post(self.request(request, execute=False, service=service)))
        self.assertEqual(result["status"], 200)
        self.assertEqual(self.calls[0][0][2], request)
        self.assertNotIn("verified_matter", panel._clean_action("list_rooms", request))

    def test_empty_or_invalid_policy_entries_never_select_all_suggestions(self):
        view = self.ns["AlexaSurfaceManagerPanelActionView"]()
        service = "build_approved_policy_plan"
        for entries in (None, [], [None], [{}], [{"key": "unsupported", "value": "a"}],
                        [{"canonical_key": "homeless_names", "value": " "}]):
            with self.subTest(entries=entries):
                result = complete(view.post(self.request({"entries": entries}, execute=False, service=service)))
                self.assertFalse(result["body"]["ok"])
        self.assertEqual(self.calls, [])
        data = {"entries": [{"canonical_key": "homeless_names", "value": "Example"}]}
        result = complete(view.post(self.request(data, execute=False, service=service)))
        self.assertEqual(result["status"], 200)
        self.assertEqual(self.calls[0][0][2], data)

    def test_voice_report_room_and_command_filters_reach_dispatch_unchanged(self):
        view = self.ns["AlexaSurfaceManagerPanelActionView"]()
        filters = {"rooms": ["Room A", "Room B"], "commands": ["covers"]}
        result = complete(view.post(self.request(
            {**filters, "unsupported_filter": "discard"}, execute=False,
            service="build_voice_command_report",
        )))
        self.assertEqual(result["status"], 200)
        self.assertEqual(self.calls, [(
            (fa.DOMAIN, "build_voice_command_report", filters), {"blocking": True},
        )])

    def test_voice_report_explicit_empty_filters_are_preserved(self):
        for filters in (
            {"rooms": [], "commands": ["covers"]},
            {"rooms": ["Room A"], "commands": []},
            {"rooms": [], "commands": []},
        ):
            with self.subTest(filters=filters):
                self.calls.clear()
                view = self.ns["AlexaSurfaceManagerPanelActionView"]()
                result = complete(view.post(self.request(
                    filters, execute=False, service="build_voice_command_report",
                )))
                self.assertEqual(result["status"], 200)
                self.assertEqual(self.calls[0][0][2], filters)
