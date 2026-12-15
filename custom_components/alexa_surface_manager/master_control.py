"""Bounded relay/bulb control through an injected application port."""

from __future__ import annotations

import asyncio
import colorsys
import math
import re
import time
from typing import Any, Callable, Protocol


class MasterControlPort(Protocol):
    def state(self, entity_id: str) -> dict[str, Any]: ...

    async def call(self, domain: str, service: str, data: dict[str, Any]) -> None: ...

    async def read(self, feature_entity: str, kind: str) -> dict[str, Any]: ...


class MasterControlError(Exception):
    """A failed operation, retaining its cause and structured outcome."""

    def __init__(self, code: str, outcome: dict[str, Any]) -> None:
        super().__init__(code)
        self.code = code
        self.outcome = dict(outcome, status="error", error=code)


class _Superseded(Exception):
    pass


class MasterController:
    """Serialize each physical pair; a newer request invalidates older work.

    The port validates fresh read responses and updates the application model.
    Only reads are retried. No command is retried after an uncertain result.
    """

    def __init__(self, *, readiness_timeout: float = 25.0, read_timeout: float = 4.0,
                 retry_interval: float = 0.25, state_timeout: float = 2.0,
                 clock=time.monotonic, sleep=asyncio.sleep) -> None:
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0
               for value in (readiness_timeout, read_timeout, retry_interval, state_timeout)):
            raise ValueError("timeouts and retry interval must be positive")
        self.readiness_timeout = readiness_timeout
        self.read_timeout = read_timeout
        self.retry_interval = retry_interval
        self.state_timeout = state_timeout
        self._clock = clock
        self._sleep = sleep
        self._locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._generations: dict[tuple[str, str], int] = {}
        self._pending_readiness: set[tuple[str, str]] = set()

    async def control(self, master_entity: str, power_entity: str, feature_entity: str,
                      operation: str, payload: dict[str, Any], port: MasterControlPort) -> dict[str, Any]:
        outcome = {"status": "pending", "refreshed": False,
                   "readiness_verified": False, "warnings": []}
        self._validate(master_entity, power_entity, feature_entity, operation, payload, outcome)
        payload = {key: list(value) if isinstance(value, (list, tuple)) else value
                   for key, value in payload.items()}
        pair = (power_entity, feature_entity)
        generation = self._generations.get(pair, 0) + 1
        self._generations[pair] = generation

        def current() -> None:
            if self._generations[pair] != generation:
                raise _Superseded

        try:
            async with self._locks.setdefault(pair, asyncio.Lock()):
                current()
                if operation == "turn_off":
                    # Power may return externally before HA invalidates the bulb cache.
                    self._pending_readiness.add(pair)
                    await self._off(power_entity, feature_entity, port, current, outcome)
                else:
                    def powered() -> bool:
                        return port.state(power_entity).get("state") == "on"

                    if not powered():
                        # Remember the transition before the first await. A replacement
                        # request must finish the probe even after failure or cancellation.
                        self._pending_readiness.add(pair)
                        await port.call(power_entity.split(".", 1)[0], "turn_on", {"entity_id": power_entity})
                        if not await self._settled(powered, current):
                            raise MasterControlError("power_on_verification_failed", outcome)
                    elif port.state(feature_entity).get("state") not in {"on", "off"}:
                        self._pending_readiness.add(pair)
                    if pair in self._pending_readiness:
                        # The level probe also reads OnOff. A reconnecting bulb
                        # must answer for the requested level cluster before use.
                        probe = "level" if "brightness" in payload else "ready"
                        await self._ready(feature_entity, probe, port, current, outcome)
                        if not powered():
                            raise MasterControlError("power_on_verification_failed", outcome)
                        self._pending_readiness.discard(pair)
                    await port.call("light", "turn_on", {"entity_id": feature_entity, **payload})
                    current()
                    await self._sleep(0)
                    current()
                    await self._verify_on(power_entity, feature_entity, payload, port, current, outcome)
                    outcome["status"] = "on"
                return outcome
        except _Superseded:
            return dict(outcome, status="superseded")
        except MasterControlError:
            raise
        except Exception as err:
            raise MasterControlError("action_failed", outcome) from err

    async def _verify_on(self, power: str, feature: str, payload: dict[str, Any],
                         port: MasterControlPort, current, outcome: dict[str, Any]) -> None:
        after_startup = outcome["readiness_verified"]
        checks = [("ready", "on_verification_failed", lambda state: state.get("state") == "on")]
        if any(key in payload for key in ("hs_color", "rgb_color", "color_temp_kelvin")):
            checks.append(("color", "color_verification_failed", lambda state: self._matches_color(state, payload)))
        if "brightness" in payload:
            checks.append(("level", "level_verification_failed", lambda state: self._matches_level(state, payload)))
        for kind, code, matches in checks:
            if not matches(port.state(feature)):
                await self._refresh(feature, kind, port, current, outcome)
                if kind == "ready":
                    outcome["readiness_verified"] = True

                def confirmed() -> bool:
                    return matches(port.state(feature))

                deadline = self._clock() + self.state_timeout
                if (kind == "color" and "color_temp_kelvin" not in payload) or (kind == "level" and after_startup):
                    # A first sample can still have pre-reconnect brightness
                    # or the saturation from white mode. Allow notifications
                    # half the window, then sample once more. Never resend.
                    midpoint = deadline - self.state_timeout / 2
                    if not await self._settled(confirmed, current, deadline=midpoint):
                        if port.state(power).get("state") != "on":
                            raise MasterControlError("power_on_verification_failed", outcome)
                        if self._clock() < deadline:
                            await self._refresh(feature, kind, port, current, outcome, deadline=deadline)
                if not await self._settled(confirmed, current, deadline=deadline):
                    raise MasterControlError(code, outcome)

        # A later read can invalidate earlier feedback (e.g. level also reads OnOff).
        if port.state(power).get("state") != "on":
            raise MasterControlError("power_on_verification_failed", outcome)
        final = port.state(feature)
        for _, code, matches in checks:
            if not matches(final):
                raise MasterControlError(code, outcome)

    async def _ready(self, feature: str, probe: str, port: MasterControlPort, current,
                     outcome: dict[str, Any]) -> None:
        deadline = self._clock() + self.readiness_timeout
        last_error: Exception | None = None
        while (remaining := deadline - self._clock()) > 0:
            current()
            try:
                fresh = await asyncio.wait_for(port.read(feature, probe), min(self.read_timeout, remaining))
                current()
                if not isinstance(fresh, dict) or not fresh:
                    raise ValueError("empty fresh read")
                await self._sleep(0)
                current()
                if port.state(feature).get("state") not in {"on", "off"}:
                    raise ValueError("feature not ready in Home Assistant")
                outcome["readiness_verified"] = True
                return
            except _Superseded:
                raise
            except Exception as err:
                last_error = err
                current()
            remaining = deadline - self._clock()
            if remaining > 0:
                await self._sleep(min(self.retry_interval, remaining))
                current()
        raise MasterControlError("readiness_timeout", outcome) from last_error

    async def _refresh(self, feature: str, kind: str, port: MasterControlPort, current,
                       outcome: dict[str, Any], *, deadline: float | None = None) -> None:
        try:
            timeout = self.read_timeout if deadline is None else min(self.read_timeout, deadline - self._clock())
            fresh = await asyncio.wait_for(port.read(feature, kind), timeout)
            current()
            if not isinstance(fresh, dict) or not fresh:
                raise ValueError("empty fresh read")
            await self._sleep(0)
            current()
        except _Superseded:
            raise
        except Exception as err:
            current()
            raise MasterControlError("refresh_failed", outcome) from err
        outcome["refreshed"] = True

    async def _settled(self, matches: Callable[[], bool], current: Callable[[], None],
                       *, deadline: float | None = None) -> bool:
        """Allow HA's debounced state publication to follow the fresh device read."""
        if deadline is None:
            deadline = self._clock() + self.state_timeout
        while True:
            current()
            if matches():
                return True
            remaining = deadline - self._clock()
            if remaining <= 0:
                return False
            await self._sleep(min(0.05, remaining))

    async def _off(self, power: str, feature: str, port: MasterControlPort, current,
                   outcome: dict[str, Any]) -> None:
        failed = False
        try:
            if port.state(feature).get("state") == "unavailable":
                failed = True
                outcome["warnings"].append({"code": "bulb_unavailable", "outcome_uncertain": True})
            else:
                await asyncio.wait_for(port.call("light", "turn_off", {"entity_id": feature}), self.read_timeout)
        except Exception as err:
            failed = True
            outcome["warnings"].append({"code": "bulb_off_failed", "error_type": type(err).__name__,
                                        "outcome_uncertain": isinstance(err, TimeoutError)})
        current()
        # Cutting power must still happen when the bulb command failed.
        await port.call(power.split(".", 1)[0], "turn_off", {"entity_id": power})
        current()
        await self._sleep(0)
        current()
        deadline = self._clock() + self.state_timeout
        while port.state(power).get("state") != "off":
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise MasterControlError("power_off_verification_failed", outcome)
            await self._sleep(min(0.05, remaining))
            current()
        outcome["status"] = "power_only_off" if failed else "off"

    @staticmethod
    def _number(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    @classmethod
    def _validate(cls, master, power, feature, operation, payload, outcome) -> None:
        valid_entities = all(isinstance(value, str) and re.fullmatch(pattern, value)
                             for value, pattern in ((master, r"light\.[a-z0-9_]+"),
                                                    (power, r"(?:switch|light)\.[a-z0-9_]+"),
                                                    (feature, r"light\.[a-z0-9_]+")))
        valid = valid_entities and len({master, power, feature}) == 3
        valid = valid and isinstance(operation, str) and operation in {"turn_on", "turn_off"} and isinstance(payload, dict)
        if not valid:
            raise MasterControlError("invalid_request", outcome)
        if set(payload) - {"brightness", "hs_color", "rgb_color", "color_temp_kelvin"}:
            raise MasterControlError("invalid_payload", outcome)
        color_keys = set(payload) & {"hs_color", "rgb_color", "color_temp_kelvin"}
        valid = len(color_keys) <= 1 and (operation != "turn_off" or not payload)
        for key, value in payload.items():
            if key == "brightness":
                valid = valid and type(value) is int and 1 <= value <= 255
            elif key == "color_temp_kelvin":
                valid = valid and type(value) is int and value > 0
            elif key == "hs_color":
                valid = valid and isinstance(value, (list, tuple)) and len(value) == 2
                valid = valid and all(cls._number(v) for v in value) and 0 <= value[0] <= 360 and 0 <= value[1] <= 100
            else:
                valid = valid and isinstance(value, (list, tuple)) and len(value) == 3
                valid = valid and all(type(v) is int and 0 <= v <= 255 for v in value)
        if not valid:
            raise MasterControlError("invalid_payload", outcome)

    @classmethod
    def _matches_color(cls, state: dict[str, Any], payload: dict[str, Any]) -> bool:
        attrs = state.get("attributes") or {}
        if "color_temp_kelvin" in payload:
            actual, expected = attrs.get("color_temp_kelvin"), payload["color_temp_kelvin"]
            return (attrs.get("color_mode") == "color_temp" and cls._number(actual)
                    and abs(actual - expected) <= max(50, expected * 0.01))
        if attrs.get("color_mode") not in {"hs", "rgb", "rgbw", "rgbww", "xy"}:
            return False
        actual = attrs.get("hs_color")
        if not isinstance(actual, (list, tuple)) or len(actual) != 2 or not all(cls._number(v) for v in actual):
            return False
        expected = payload.get("hs_color")
        if expected is None:
            hue, saturation, _ = colorsys.rgb_to_hsv(*(v / 255 for v in payload["rgb_color"]))
            expected = (hue * 360, saturation * 100)
        hue_error = abs((actual[0] - expected[0] + 180) % 360 - 180)
        return abs(actual[1] - expected[1]) <= 2 and (expected[1] <= 2 or hue_error <= 3)

    @classmethod
    def _matches_level(cls, state: dict[str, Any], payload: dict[str, Any]) -> bool:
        actual = (state.get("attributes") or {}).get("brightness")
        if not cls._number(actual) or not 1 <= actual <= 255:
            return False
        expected = payload["brightness"]
        # Near the minimum, allow one step of Matter/HA rounding. The usual
        # three-step tolerance would accept quadruple the requested level.
        tolerance = 1 if min(actual, expected) <= 3 else 3
        return abs(actual - expected) <= tolerance
