"""Behavioral regressions for bounded control with an in-memory port."""

import asyncio
import copy
import importlib.util
import unittest

from asm_test_paths import COMPONENT

_spec = importlib.util.spec_from_file_location("asm_master_control_test", COMPONENT / "master_control.py")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
MasterController = _module.MasterController
MasterControlError = _module.MasterControlError

MASTER, POWER, BULB = "light.fixture_master", "switch.fixture_power", "light.fixture_bulb"


class Port:
    def __init__(self, power="off"):
        self.states = {POWER: {"state": power, "attributes": {}},
                       BULB: {"state": "on", "attributes": {"available": True, "color_mode": "hs", "hs_color": [0, 65.7]}}}
        self.calls = []
        self.reads = []
        self.read_results = []
        self.fail_action = None
        self.after_read = None

    def state(self, entity):
        return copy.deepcopy(self.states[entity])

    async def call(self, domain, service, data):
        self.calls.append((domain, service, data))
        if self.fail_action == (domain, service):
            raise RuntimeError("Channel is closed")
        if domain == "switch":
            self.states[POWER]["state"] = "on" if service == "turn_on" else "off"

    async def read(self, entity, kind):
        self.reads.append((entity, kind))
        result = self.read_results.pop(0) if self.read_results else {"fresh": True}
        if isinstance(result, Exception):
            raise result
        if self.after_read:
            self.after_read(kind)
        return result


class MasterControlTest(unittest.IsolatedAsyncioTestCase):
    def controller(self, **kwargs):
        config = {"readiness_timeout": .03, "read_timeout": .005, "retry_interval": .001, "state_timeout": .02}
        config.update(kwargs)
        return MasterController(**config)

    async def control(self, controller, port, operation="turn_on", payload=None):
        return await controller.control(MASTER, POWER, BULB, operation, payload or {}, port)

    def feedback_controller(self):
        # Keep the second read deterministic even on low resolution event loops.
        elapsed = 0.0

        async def sleep(delay):
            nonlocal elapsed
            elapsed += delay
            await asyncio.sleep(0)

        return self.controller(clock=lambda: elapsed, sleep=sleep, state_timeout=2, read_timeout=1)

    async def test_cached_available_does_not_bypass_fresh_read_and_only_reads_retry(self):
        port = Port()
        port.read_results = [RuntimeError("Channel is closed"), {"fresh": True}]
        result = await self.control(self.controller(), port)
        self.assertTrue(result["readiness_verified"])
        self.assertEqual(len(port.reads), 2)
        self.assertEqual([call[:2] for call in port.calls], [("switch", "turn_on"), ("light", "turn_on")])

    async def test_new_on_inherits_unfinished_startup_despite_cached_on(self):
        controller, port = self.controller(read_timeout=1, readiness_timeout=1), Port()
        started, release = asyncio.Event(), asyncio.Event()

        async def read(entity, kind):
            port.reads.append((entity, kind))
            if len(port.reads) == 1:
                started.set()
                await release.wait()
                raise RuntimeError("Channel is closed")
            return {"fresh": True}

        port.read = read
        first = asyncio.create_task(self.control(controller, port))
        await asyncio.wait_for(started.wait(), 1)
        second = asyncio.create_task(self.control(controller, port))
        await asyncio.sleep(0)
        release.set()
        old, latest = await asyncio.gather(first, second)
        self.assertEqual(old["status"], "superseded")
        self.assertTrue(latest["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")] * 2)
        self.assertEqual([call[:2] for call in port.calls], [("switch", "turn_on"), ("light", "turn_on")])

    async def test_cancelled_relay_activation_requires_read_before_next_command(self):
        controller, port = self.controller(), Port()
        activated = asyncio.Event()
        call = port.call

        async def pause_after_relay(domain, service, data):
            await call(domain, service, data)
            if domain == "switch":
                activated.set()
                await asyncio.Event().wait()

        port.call = pause_after_relay
        first = asyncio.create_task(self.control(controller, port))
        await asyncio.wait_for(activated.wait(), 1)
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.assertEqual(port.states[POWER]["state"], "on")
        self.assertFalse(port.reads)
        result = await self.control(controller, port)
        self.assertTrue(result["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")])
        self.assertEqual([call[:2] for call in port.calls], [("switch", "turn_on"), ("light", "turn_on")])

    async def test_readiness_timeout_keeps_blocking_until_pair_recovers(self):
        controller, port = self.controller(), Port()
        read = port.read

        async def disconnected(entity, kind):
            raise RuntimeError("Channel is closed")

        port.read = disconnected
        for _ in range(2):
            with self.assertRaises(MasterControlError) as caught:
                await self.control(controller, port)
            self.assertEqual(caught.exception.code, "readiness_timeout")
        self.assertEqual(port.calls, [("switch", "turn_on", {"entity_id": POWER})])
        port.read = read
        self.assertTrue((await self.control(controller, port))["readiness_verified"])
        self.assertFalse((await self.control(controller, port))["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")])

    async def test_fast_power_return_rechecks_only_the_switched_pair(self):
        controller, port = self.controller(), Port("on")
        await self.control(controller, port, "turn_off")
        port.states[POWER]["state"] = "on"  # Physical switch restored power, bulb state still cached.
        other_power, other_bulb = "switch.other_relay", "light.other_bulb"
        port.states[other_power] = {"state": "on"}
        port.states[other_bulb] = {"state": "on"}
        await controller.control("light.other_master", other_power, other_bulb, "turn_on", {}, port)
        self.assertFalse(port.reads)
        self.assertTrue((await self.control(controller, port))["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")])
        self.assertEqual([call[:2] for call in port.calls],
                         [("light", "turn_off"), ("switch", "turn_off"),
                          ("light", "turn_on"), ("light", "turn_on")])

    async def test_relay_on_without_feedback_stops_before_read_or_bulb_command(self):
        port = Port()
        async def call(domain, service, data):
            port.calls.append((domain, service, data))
        port.call = call
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "power_on_verification_failed")
        self.assertEqual(port.calls, [("switch", "turn_on", {"entity_id": POWER})])
        self.assertFalse(port.reads)

    async def test_power_drop_during_startup_stops_before_bulb_command(self):
        port = Port()
        port.after_read = lambda kind: port.states[POWER].update(state="off")
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "power_on_verification_failed")
        self.assertEqual(port.calls, [("switch", "turn_on", {"entity_id": POWER})])
        self.assertEqual(port.reads, [(BULB, "ready")])

    async def test_unavailable_bulb_needs_fresh_read_and_ha_recovery_even_with_relay_on(self):
        port = Port("on")
        port.states[BULB]["state"] = "unavailable"
        def publish(kind):
            if len(port.reads) == 2:
                port.states[BULB]["state"] = "on"
        port.after_read = publish
        result = await self.control(self.controller(readiness_timeout=.25), port)
        self.assertTrue(result["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")] * 2)
        self.assertEqual(port.calls, [("light", "turn_on", {"entity_id": BULB})])

    async def test_unavailable_bulb_without_ha_recovery_receives_no_command(self):
        port = Port("on")
        port.states[BULB]["state"] = "unavailable"
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "readiness_timeout")
        self.assertFalse(port.calls)
        self.assertTrue(port.reads)

    async def test_unavailable_bulb_off_reports_only_verified_relay_cut(self):
        port = Port("on")
        port.states[BULB]["state"] = "unavailable"
        result = await self.control(self.controller(), port, "turn_off")
        self.assertEqual(result["status"], "power_only_off")
        self.assertEqual(result["warnings"][0]["code"], "bulb_unavailable")
        self.assertEqual(port.calls, [("switch", "turn_off", {"entity_id": POWER})])
        self.assertEqual(port.states[POWER]["state"], "off")

    async def test_combined_rgb_and_level_require_one_consistent_final_state(self):
        cases = (("relay", "power_on_verification_failed"), ("bulb", "on_verification_failed"),
                 ("color", "color_verification_failed"), ("ok", None))
        for change, code in cases:
            with self.subTest(change=change):
                port = Port("on")
                def publish(kind):
                    if kind == "color":
                        port.states[BULB]["attributes"].update(hs_color=[240, 100])
                        return
                    port.states[BULB]["attributes"].update(brightness=123)
                    if change == "relay":
                        port.states[POWER]["state"] = "off"
                    if change == "bulb":
                        port.states[BULB]["state"] = "off"
                    if change == "color":
                        port.states[BULB]["attributes"].update(color_mode="color_temp")
                port.after_read = publish
                payload = {"rgb_color": [0, 0, 255], "brightness": 123}
                if code:
                    with self.assertRaises(MasterControlError) as caught:
                        await self.control(self.controller(), port, payload=payload)
                    self.assertEqual(caught.exception.code, code)
                else:
                    result = await self.control(self.controller(), port, payload=payload)
                    self.assertEqual(result["status"], "on")
                self.assertEqual(port.calls, [("light", "turn_on", {"entity_id": BULB, **payload})])
                self.assertEqual(port.reads, [(BULB, "color"), (BULB, "level")])

    async def test_readiness_deadline_never_sends_bulb_command(self):
        port = Port()
        async def read(entity, kind):
            await asyncio.sleep(1)
        port.read = read
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "readiness_timeout")
        self.assertEqual(len(port.calls), 1)

    async def test_empty_read_cannot_prove_ready(self):
        port = Port()
        async def read(entity, kind):
            return {}
        port.read = read
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "readiness_timeout")
        self.assertFalse(caught.exception.outcome["readiness_verified"])
        self.assertEqual(len(port.calls), 1)

    async def test_stale_saturation_is_refreshed_without_repeating_color_command(self):
        port = Port("on")
        port.after_read = lambda kind: port.states[BULB]["attributes"].update(hs_color=[0, 100])
        result = await self.control(self.controller(), port, payload={"hs_color": [0, 100]})
        self.assertEqual(result["status"], "on")
        self.assertTrue(result["refreshed"])
        self.assertEqual(port.reads, [(BULB, "color")])
        self.assertEqual(len(port.calls), 1)

    async def test_white_to_color_rereads_stale_saturation_without_rewriting(self):
        for request in ({"rgb_color": [0, 0, 255]}, {"hs_color": [240, 100]}):
            with self.subTest(request=request):
                port = Port("on")
                attrs = port.states[BULB]["attributes"]
                attrs.update(color_mode="color_temp", brightness=84, color_temp_kelvin=4000)

                def publish(kind):
                    self.assertEqual(kind, "color")
                    attrs.update(color_mode="hs", hs_color=[239.5, 35 if len(port.reads) == 1 else 100])

                port.after_read = publish
                data = {**request, "brightness": 84}
                result = await self.control(self.feedback_controller(), port, payload=data)
                self.assertEqual(result["status"], "on")
                self.assertEqual(port.reads, [(BULB, "color")] * 2)
                self.assertEqual(port.calls, [("light", "turn_on", {"entity_id": BULB, **data})])

    async def test_color_retry_aborts_when_power_is_lost(self):
        port = Port("on")
        port.after_read = lambda _: port.states[POWER].update(state="off")
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.feedback_controller(), port, payload={"hs_color": [240, 100]})
        self.assertEqual(caught.exception.code, "power_on_verification_failed")
        self.assertEqual(port.reads, [(BULB, "color")])
        self.assertEqual(len(port.calls), 1)

    async def test_second_color_read_failure_cannot_confirm_mixed_feedback(self):
        port = Port("on")
        port.read_results = [{"fresh": True}, TimeoutError()]
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.feedback_controller(), port, payload={"hs_color": [0, 100]})
        self.assertEqual(caught.exception.code, "refresh_failed")
        self.assertEqual(port.reads, [(BULB, "color")] * 2)
        self.assertEqual(len(port.calls), 1)

    async def test_failed_or_fake_refresh_never_claims_verified_color(self):
        for response in ({}, RuntimeError("read failed"), {"fresh": True}):
            with self.subTest(response=response):
                port = Port("on")
                port.read_results = [response]
                with self.assertRaises(MasterControlError) as caught:
                    await self.control(self.feedback_controller(), port, payload={"hs_color": [0, 100]})
                self.assertIn(caught.exception.code, {"refresh_failed", "color_verification_failed"})
                self.assertEqual(len(port.calls), 1)
                self.assertEqual(len(port.reads), 2 if response == {"fresh": True} else 1)

    async def test_action_error_is_not_retried(self):
        port = Port("on")
        port.fail_action = ("light", "turn_on")
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "action_failed")
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)
        self.assertEqual(len(port.calls), 1)
        self.assertFalse(port.reads)

    async def test_plain_on_does_not_claim_success_for_unchanged_off_state(self):
        port = Port("on")
        port.states[BULB]["state"] = "off"
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port)
        self.assertEqual(caught.exception.code, "on_verification_failed")
        self.assertEqual(port.reads, [(BULB, "ready")])
        self.assertEqual(len(port.calls), 1)

    async def test_plain_on_refreshes_actual_power_feedback_without_second_command(self):
        port = Port("on")
        port.states[BULB]["state"] = "off"
        port.after_read = lambda kind: port.states[BULB].update(state="on")
        result = await self.control(self.controller(), port)
        self.assertEqual(result["status"], "on")
        self.assertTrue(result["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")])
        self.assertEqual(len(port.calls), 1)

    async def test_off_cuts_power_even_when_bulb_off_fails(self):
        port = Port("on")
        port.fail_action = ("light", "turn_off")
        result = await self.control(self.controller(), port, "turn_off")
        self.assertEqual(result["status"], "power_only_off")
        self.assertEqual(result["warnings"][0]["code"], "bulb_off_failed")
        self.assertEqual(port.states[POWER]["state"], "off")
        self.assertFalse(port.reads)

    async def test_relay_off_failure_is_a_typed_error_not_success(self):
        port = Port("on")
        port.fail_action = ("switch", "turn_off")
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port, "turn_off")
        self.assertEqual(caught.exception.code, "action_failed")
        self.assertEqual(len(port.calls), 2)
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)

    async def test_relay_off_success_response_with_unchanged_state_is_error(self):
        port = Port("on")
        async def call(domain, service, data):
            port.calls.append((domain, service, data))
        port.call = call
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port, "turn_off")
        self.assertEqual(caught.exception.code, "power_off_verification_failed")
        self.assertEqual(len(port.calls), 2)

    async def test_relay_off_accepts_delayed_report_without_repeating_command(self):
        port = Port("on")
        tasks = []
        async def publish():
            await asyncio.sleep(.02)
            port.states[POWER]["state"] = "off"
        async def call(domain, service, data):
            port.calls.append((domain, service, data))
            if domain == "switch":
                tasks.append(asyncio.create_task(publish()))
        port.call = call
        result = await self.control(self.controller(state_timeout=.08), port, "turn_off")
        await asyncio.gather(*tasks)
        self.assertEqual(result["status"], "off")
        self.assertEqual(port.states[POWER]["state"], "off")
        self.assertEqual(len(port.calls), 2)

    def test_state_timeout_must_be_finite_positive(self):
        for value in (0, -1, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.controller(state_timeout=value)

    async def test_hanging_bulb_off_is_bounded_and_power_still_cut(self):
        port = Port("on")
        original = port.call
        async def call(domain, service, data):
            if domain == "light":
                port.calls.append((domain, service, data))
                await asyncio.sleep(1)
            else:
                await original(domain, service, data)
        port.call = call
        result = await self.control(self.controller(), port, "turn_off")
        self.assertEqual(result["status"], "power_only_off")
        self.assertEqual(result["warnings"][0]["error_type"], "TimeoutError")
        self.assertTrue(result["warnings"][0]["outcome_uncertain"])
        self.assertEqual(port.states[POWER]["state"], "off")
        self.assertEqual(len(port.calls), 2)

    async def test_cold_level_waits_for_cluster_and_rechecks_stale_startup_brightness(self):
        port = Port()
        port.read_results = [TimeoutError(), {"fresh": True}]
        controls_seen = []

        def publish(kind):
            controls_seen.append(len(port.calls))
            port.states[BULB]["attributes"]["brightness"] = 40 if len(port.reads) == 4 else 97

        port.after_read = publish
        result = await self.control(self.feedback_controller(), port, payload={"brightness": 40})
        self.assertEqual(result["status"], "on")
        self.assertTrue(result["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "level")] * 4)
        self.assertEqual(controls_seen, [1, 2, 2])
        self.assertEqual(port.calls, [("switch", "turn_on", {"entity_id": POWER}),
                                      ("light", "turn_on", {"entity_id": BULB, "brightness": 40})])

    async def test_cold_level_persistent_mismatch_remains_a_failure(self):
        port = Port()
        port.states[BULB]["attributes"]["brightness"] = 97
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.feedback_controller(), port, payload={"brightness": 40})
        self.assertEqual(caught.exception.code, "level_verification_failed")
        self.assertEqual(port.reads, [(BULB, "level")] * 3)
        self.assertEqual(len(port.calls), 2)

    async def test_level_refresh_updates_feedback_without_repeating_brightness(self):
        port = Port("on")
        port.after_read = lambda kind: port.states[BULB]["attributes"].update(brightness=128)
        result = await self.control(self.controller(), port, payload={"brightness": 128})
        self.assertTrue(result["refreshed"])
        self.assertEqual(port.reads, [(BULB, "level")])
        self.assertEqual(len(port.calls), 1)

    async def test_low_brightness_mismatch_triggers_read_not_second_write(self):
        for requested, reported in ((1, -1), (1, 0), (1, 4), (3, 6), (255, 256)):
            with self.subTest(requested=requested, reported=reported):
                port = Port("on")
                port.states[BULB]["attributes"]["brightness"] = reported
                with self.assertRaises(MasterControlError) as caught:
                    await self.control(self.controller(), port, payload={"brightness": requested})
                self.assertEqual(caught.exception.code, "level_verification_failed")
                self.assertEqual(port.reads, [(BULB, "level")])
                self.assertEqual(len(port.calls), 1)

    async def test_commanded_on_accepts_delayed_ha_state_without_resending(self):
        port = Port("on")
        port.states[BULB]["state"] = "off"
        original = port.call
        tasks = []
        async def publish():
            await asyncio.sleep(.02)
            port.states[BULB]["state"] = "on"
        async def call(domain, service, data):
            await original(domain, service, data)
            tasks.append(asyncio.create_task(publish()))
        port.call = call
        result = await self.control(self.controller(state_timeout=.15), port)
        await asyncio.gather(*tasks)
        self.assertEqual(result["status"], "on")
        self.assertTrue(result["readiness_verified"])
        self.assertEqual(port.reads, [(BULB, "ready")])
        self.assertEqual(len(port.calls), 1)

    async def test_refreshed_color_and_level_accept_debounced_ha_publication(self):
        cases = (({"hs_color": [0, 100]}, {"hs_color": [0, 100]}, "color"),
                 ({"color_temp_kelvin": 2700}, {"color_mode": "color_temp", "color_temp_kelvin": 2702}, "color"),
                 ({"brightness": 77}, {"brightness": 76}, "level"))
        for payload, attrs, kind in cases:
            with self.subTest(payload=payload):
                port = Port("on")
                tasks = []
                async def publish():
                    await asyncio.sleep(.02)
                    port.states[BULB]["attributes"].update(attrs)
                port.after_read = lambda _: tasks.append(asyncio.create_task(publish()))
                result = await self.control(self.controller(state_timeout=.15), port, payload=payload)
                await asyncio.gather(*tasks)
                self.assertEqual(result["status"], "on")
                self.assertTrue(result["refreshed"])
                self.assertEqual(port.reads, [(BULB, kind)])
                self.assertEqual(len(port.calls), 1)

    async def test_persistent_mismatch_still_fails_at_bounded_settlement_deadline(self):
        cases = (({}, "off", "on_verification_failed", "ready"),
                 ({"hs_color": [0, 100]}, "on", "color_verification_failed", "color"),
                 ({"brightness": 77}, "on", "level_verification_failed", "level"))
        for payload, state, code, kind in cases:
            with self.subTest(payload=payload):
                port = Port("on")
                port.states[BULB]["state"] = state
                elapsed = 0.0
                delays = []
                async def sleep(delay):
                    nonlocal elapsed
                    delays.append(delay)
                    elapsed += delay
                    await asyncio.sleep(0)
                controller = self.controller(state_timeout=.12, clock=lambda: elapsed, sleep=sleep)
                with self.assertRaises(MasterControlError) as caught:
                    await self.control(controller, port, payload=payload)
                self.assertEqual(caught.exception.code, code)
                self.assertAlmostEqual(elapsed, .12)
                self.assertTrue(all(0 <= delay <= .05 for delay in delays))
                self.assertEqual(port.reads, [(BULB, kind)] * (2 if kind == "color" else 1))
                self.assertEqual(len(port.calls), 1)

    async def test_off_supersedes_operation_waiting_for_ha_state_publication(self):
        await self.check_supersession({"brightness": 77}, "level")

    async def test_off_supersedes_color_before_second_read(self):
        await self.check_supersession({"hs_color": [240, 100]}, "color")

    async def check_supersession(self, payload, kind):
        port = Port("on")
        waiting, release = asyncio.Event(), asyncio.Event()
        async def sleep(delay):
            if delay > 0:
                waiting.set()
                await release.wait()
            else:
                await asyncio.sleep(0)
        controller = self.controller(state_timeout=.15, sleep=sleep)
        first = asyncio.create_task(self.control(controller, port, payload=payload))
        await asyncio.wait_for(waiting.wait(), 1)
        off = asyncio.create_task(self.control(controller, port, "turn_off"))
        await asyncio.sleep(0)
        release.set()
        outcomes = await asyncio.gather(first, off)
        self.assertEqual([item["status"] for item in outcomes], ["superseded", "off"])
        self.assertEqual(port.reads, [(BULB, kind)])
        self.assertEqual([call[:2] for call in port.calls],
                         [("light", "turn_on"), ("light", "turn_off"), ("switch", "turn_off")])
        self.assertEqual(port.states[POWER]["state"], "off")

    async def test_color_temperature_outside_tolerance_remains_error_after_refresh(self):
        port = Port("on")
        port.states[BULB]["attributes"] = {"color_mode": "color_temp", "color_temp_kelvin": 5300}
        with self.assertRaises(MasterControlError) as caught:
            await self.control(self.controller(), port, payload={"color_temp_kelvin": 5500})
        self.assertEqual(caught.exception.code, "color_verification_failed")
        self.assertEqual(port.reads, [(BULB, "color")])
        self.assertEqual(len(port.calls), 1)

    async def test_off_supersedes_reading_on_and_pending_on(self):
        controller, port = self.controller(), Port()
        started, finish = asyncio.Event(), asyncio.Event()
        async def read(entity, kind):
            started.set()
            await finish.wait()
            return {"fresh": True}
        port.read = read
        first = asyncio.create_task(self.control(controller, port))
        await started.wait()
        pending = asyncio.create_task(self.control(controller, port))
        await asyncio.sleep(0)
        off = asyncio.create_task(self.control(controller, port, "turn_off"))
        await asyncio.sleep(0)
        finish.set()
        outcomes = await asyncio.gather(first, pending, off)
        self.assertEqual([item["status"] for item in outcomes], ["superseded", "superseded", "off"])
        self.assertFalse(any(domain == "light" and service == "turn_on" for domain, service, _ in port.calls))
        self.assertEqual(port.states[POWER]["state"], "off")

    async def test_rgb_cct_and_brightness_tolerances(self):
        for payload, attrs in (({"rgb_color": [0, 0, 255]}, {"color_mode": "hs", "hs_color": [239.5, 100]}),
                               ({"hs_color": [359, 100]}, {"color_mode": "hs", "hs_color": [1, 99]}),
                               ({"color_temp_kelvin": 5500}, {"color_mode": "color_temp", "color_temp_kelvin": 5524}),
                               ({"brightness": 1}, {"brightness": 1}),
                               ({"brightness": 1}, {"brightness": 2}),
                               ({"brightness": 128}, {"brightness": 131}),
                               ({"brightness": 255}, {"brightness": 254})):
            with self.subTest(payload=payload):
                port = Port("on")
                port.states[BULB]["attributes"] = attrs
                result = await self.control(self.controller(), port, payload=payload)
                self.assertEqual(result["status"], "on")
                self.assertFalse(port.reads)

    async def test_invalid_request_cannot_reach_port(self):
        for payload in ({"hs_color": [0, float("nan")]}, {"brightness": True}, {"brightness": 0}, {"arbitrary": 1},
                        {"rgb_color": [255, 0, 0], "color_temp_kelvin": 3000}):
            port = Port()
            with self.assertRaises(MasterControlError):
                await self.control(self.controller(), port, payload=payload)
            self.assertFalse(port.calls)
            self.assertFalse(port.reads)
