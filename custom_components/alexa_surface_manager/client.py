"""Private Alexa cloud client used by the AlexaSurfaceManager integration."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import unicodedata
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from yarl import URL

from alexapy import AlexaAPI, AlexaLogin

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import (
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_BUILD_RENAME_ADVISOR,
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
)
from .panel_evidence import (
    PanelRejected, expected_group_mask, guard_panel_account, guard_panel_target, record_panel_report,
    requested_device_change,
)


DOMAINS = (
    "alarm_control_panel",
    "binary_sensor",
    "button",
    "camera",
    "climate",
    "cover",
    "event",
    "fan",
    "group",
    "humidifier",
    "input_boolean",
    "input_button",
    "input_datetime",
    "input_number",
    "input_select",
    "light",
    "lock",
    "media_player",
    "number",
    "person",
    "remote",
    "scene",
    "script",
    "select",
    "sensor",
    "siren",
    "switch",
    "timer",
    "vacuum",
    "water_heater",
    "weather",
    "zone",
)
ENDPOINT_RE = re.compile(rf"(?:{'|'.join(DOMAINS)})#[^\s]+$")


def normalize_group_name(value: str) -> str:
    """Use the same identity for name collision and per-apply attempt guards."""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def validate_device_change(service: str, change: Any) -> None:
    """Only accept the public selection fields belonging to the requested proposal."""
    operation = change.get("operation") if isinstance(change, dict) else None
    fields = {"rename": {"new_name"}, "add": {"destination"},
              "remove": {"source"}, "move": {"source", "destination"}}
    expected = SERVICE_BUILD_RENAME_ADVISOR if operation == "rename" else SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR
    if (service != expected or not isinstance(operation, str) or operation not in fields
            or set(change) != {"operation", "endpoint"} | fields[operation]):
        raise PanelRejected("device_change_invalid")

    def check_name(name: Any) -> None:
        if (not isinstance(name, str) or not name or name != name.strip()
                or any(unicodedata.category(char) in {"Cc", "Cs"} for char in name)):
            raise PanelRejected("device_change_invalid")

    for key in {"endpoint"} | (fields[operation] - {"new_name"}):
        target = change[key]
        mask = "endpoint_id_masked" if key == "endpoint" else "group_id_masked"
        if (not isinstance(target, dict) or set(target) != {"name", mask}
                or not isinstance(target[mask], str) or not re.fullmatch(r"sha1:[0-9a-f]{12}", target[mask])):
            raise PanelRejected("device_change_invalid")
        check_name(target["name"])
    if operation == "rename":
        check_name(change["new_name"])
        if normalize_group_name(change["new_name"]) == normalize_group_name(change["endpoint"]["name"]):
            raise PanelRejected("device_name_collision")
    if operation == "move" and change["source"]["group_id_masked"] == change["destination"]["group_id_masked"]:
        raise PanelRejected("device_membership_changed")


def validate_group_rename(current_name: str, new_name: str) -> None:
    """Keep selectors exact and reject cosmetic no-ops before proposing a rename."""
    for name in (current_name, new_name):
        validate_selector_text(name)
        if name != name.strip() or any(unicodedata.category(c) == "Cc" for c in name):
            raise ValueError("Invalid group name")
    if normalize_group_name(current_name) == normalize_group_name(new_name):
        raise ValueError("Unchanged group name")


def check_group_rename(inventory: dict[str, Any], current: str, new: str, mask: str) -> None:
    """Resolve the selected group on a complete read, including normalized collisions."""
    try:
        validate_group_rename(current, new)
    except ValueError:
        raise PanelRejected("invalid_group_rename") from None
    status = inventory.get("query_status") or {}
    query = status.get("device_groups") or {}
    groups = inventory.get("groups")
    if (query.get("ok") is not True or query.get("errors") or query.get("status") != 200
            or status.get("device_groups_complete") is not True
            or status.get("device_groups_next_token_present") is not False
            or not isinstance(groups, list) or len(groups) != (inventory.get("counts") or {}).get("groups")):
        raise PanelRejected("group_inventory_incomplete")
    seen = set()
    matches = []
    current_key, new_key = normalize_group_name(current), normalize_group_name(new)
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("group_id"), str):
            raise PanelRejected("group_inventory_incomplete")
        identity = stable_mask(group["group_id"])
        name = group.get("name")
        if not identity or identity in seen or not isinstance(name, str) or not name.strip():
            raise PanelRejected("group_inventory_incomplete")
        seen.add(identity)
        key = normalize_group_name(name)
        if key == current_key:
            matches.append((identity, name))
        if key == new_key:
            raise PanelRejected("group_name_taken")
    if matches != [(mask, current)]:
        raise PanelRejected("group_selection_changed")


def _require_complete_creation_inventory(inventory: dict[str, Any]) -> None:
    """Creation must prove absence in an explicitly complete observation."""
    status = mapping_value(inventory.get("query_status"))
    for key in ("endpoints", "device_groups"):
        query = mapping_value(status.get(key))
        http = query.get("status")
        if (query.get("ok") is not True or query.get("errors")
                or not isinstance(http, int) or isinstance(http, bool) or not 200 <= http < 300):
            raise HomeAssistantError("Group creation requires successful endpoint and group inventory queries")
    if status.get("device_groups_complete") is not True or status.get("device_groups_next_token_present") is not False:
        raise HomeAssistantError("Group creation requires explicitly complete group inventory")
    for key in ("endpoints", "groups", "members"):
        rows = inventory.get(key)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise HomeAssistantError("Group creation requires explicit inventory lists")
    for key, identity in (("endpoints", "endpoint_id"), ("groups", "group_id")):
        identifiers = [row.get(identity) for row in inventory[key]]
        if (any(not isinstance(value, str) or not value for value in identifiers)
                or len(set(identifiers)) != len(identifiers)):
            raise HomeAssistantError("Group creation requires unambiguous inventory identities")
    for group in inventory["groups"]:
        name = group.get("name")
        if not isinstance(name, str) or not normalize_group_name(name):
            raise HomeAssistantError("Group creation requires observed nonempty names for every group")
        children = group.get("child_group_ids")
        count = group.get("child_group_count")
        if (not isinstance(children, list) or not isinstance(count, int) or isinstance(count, bool)
                or count != len(children) or any(not isinstance(child, str) or not child for child in children)):
            raise HomeAssistantError("Group creation requires complete child-group relationships")


def require_masked_device_inventory(inventory: dict[str, Any]) -> None:
    """Check all public identities and membership evidence before paging or editing."""
    if not isinstance(inventory, dict):
        raise PanelRejected("device_inventory_incomplete")
    status = mapping_value(inventory.get("query_status"))
    if status.get("device_groups_complete") is not True or status.get("device_groups_next_token_present") is not False:
        raise PanelRejected("device_inventory_incomplete")
    for key in ("endpoints", "device_groups"):
        query = mapping_value(status.get(key))
        if query.get("ok") is not True or query.get("status") != 200 or query.get("errors") or query.get("error"):
            raise PanelRejected("device_inventory_incomplete")
    counts = mapping_value(inventory.get("counts"))
    for section in ("endpoints", "groups", "members"):
        rows = inventory.get(section)
        if (not isinstance(rows, list) or type(counts.get(section)) is not int or counts[section] != len(rows)
                or any(not isinstance(item, dict) for item in rows)):
            raise PanelRejected("device_inventory_incomplete")
    if (any(not isinstance(item.get(field), (str, type(None))) for item in inventory["endpoints"]
            for field in ("name", "endpoint_name", "legacy_name", "entity_id", "manufacturer"))
            or any(not isinstance(group.get("name"), str) or not normalize_group_name(group["name"])
                   for group in inventory["groups"])):
        raise PanelRejected("device_inventory_incomplete")

    def valid_mask(value: Any) -> bool:
        return isinstance(value, str) and re.fullmatch(r"sha1:[0-9a-f]{12}", value) is not None

    for section, key in (("endpoints", "endpoint_id_masked"), ("groups", "group_id_masked")):
        masks = [item.get(key) for item in inventory[section]]
        if not all(map(valid_mask, masks)) or len(set(masks)) != len(masks):
            raise PanelRejected("device_inventory_incomplete")
    # Echo and external members can be absent from the smart-home endpoint catalog.
    seen = {group["group_id_masked"]: set() for group in inventory["groups"]}
    for member in inventory["members"]:
        group, device = member.get("group_id_masked"), member.get("member_id_masked")
        if not valid_mask(group) or group not in seen or not valid_mask(device) or device in seen[group]:
            raise PanelRejected("device_inventory_incomplete")
        seen[group].add(device)
    for group in inventory["groups"]:
        if type(group.get("member_count")) is not int or group["member_count"] != len(seen[group["group_id_masked"]]):
            raise PanelRejected("device_inventory_incomplete")


def _require_device_inventory(inventory: dict[str, Any]) -> None:
    """Require the same public evidence plus exact private cloud identities for writes."""
    require_masked_device_inventory(inventory)
    try:
        _require_complete_creation_inventory(inventory)
    except HomeAssistantError:
        raise PanelRejected("device_inventory_incomplete") from None
    for section, key in (("endpoints", "endpoint_id"), ("groups", "group_id")):
        if any(item[key + "_masked"] != stable_mask(item[key]) for item in inventory[section]):
            raise PanelRejected("device_inventory_incomplete")
    group_ids = {item["group_id"] for item in inventory["groups"]}
    for member in inventory["members"]:
        group, device = member.get("group_id"), member.get("member_id")
        if (not isinstance(group, str) or group not in group_ids or not isinstance(device, str) or not device
                or member["group_id_masked"] != stable_mask(group) or member["member_id_masked"] != stable_mask(device)):
            raise PanelRejected("device_inventory_incomplete")


ENDPOINTS_QUERY = """
query CustomerSmartHome {
  endpoints(endpointsQueryParams: { paginationParams: { disablePagination: true } }) {
    items {
      id
      friendlyNameObject { value { text locale } }
      description { value { text locale } }
      manufacturer { value { text locale } }
      model { value { text locale } }
      dmsIdentifier { deviceType dsn }
      displayCategories {
        primary { value }
        all { value }
      }
      associatedUnits { id }
      legacyAppliance {
        applianceId
        applianceTypes
        friendlyName
        friendlyDescription
        manufacturerName
        connectedVia
        modelName
        entityId
        aliases
        capabilities
        customerDefinedDeviceType
        alexaDeviceIdentifierList
        driverIdentity
      }
    }
  }
}
"""

DEVICE_GROUPS_QUERY = """
query DeviceGroups {
  listDeviceGroups(
    listDeviceGroupsInput: {
      groupsPaginationParams: { disablePagination: true }
      devicesPaginationParams: { disablePagination: true }
      featureLatencyTolerance: LOW
    }
  ) {
    completeResult
    paginationInfo { nextToken }
    deviceGroups {
      id
      friendlyName { value { text locale } }
      powerState {
        overallPowerState
        devicesOnCount
        devicesOffCount
        devicesUnknownCount
      }
      childDeviceGroups {
        id
        friendlyName { value { text locale } }
      }
      memberDevices {
        paginationInfo { nextToken }
        items {
          id
          friendlyNameObject { value { text locale } }
          description { value { text locale } }
          manufacturer { value { text locale } }
          model { value { text locale } }
          dmsIdentifier { deviceType dsn }
          displayCategories {
            primary { value }
            all { value }
          }
          associatedUnits { id }
        }
      }
    }
  }
}
"""

SET_ENDPOINT_FRIENDLY_NAME_MUTATION = """
mutation SetEndpointFriendlyName($input: SetEndpointFriendlyNameInput!) {
  setEndpointFriendlyName(input: $input) {
    endpoint {
      id
      friendlyNameObject { value { text locale } }
    }
  }
}
"""

UPDATE_DEVICE_GROUP_MUTATION = """
mutation UpdateDeviceGroup($input: UpdateDeviceGroupInput) {
  updateDeviceGroup(updateDeviceGroupInput: $input) {
    deviceGroup {
      id
      friendlyName { value { text locale } }
      memberDevices {
        items {
          id
          friendlyNameObject { value { text locale } }
          manufacturer { value { text locale } }
        }
      }
    }
  }
}
"""

DELETE_DEVICE_GROUP_MUTATION = """
mutation DeleteDeviceGroup($input: DeleteDeviceGroupInput!) {
  deleteDeviceGroup(deleteDeviceGroupInput: $input) {
    deviceGroupId
  }
}
"""

CREATE_DEVICE_GROUP_MUTATION = """
mutation CreateDeviceGroup($input: CreateDeviceGroupInput!) {
  createDeviceGroup(createDeviceGroupInput: $input) {
    deviceGroup {
      id
      friendlyName { value { text locale } }
    }
  }
}
"""

START_GROUP_DISCOVERY_MUTATION = """
mutation StartGroupDiscovery($input: StartGroupDiscoveryInput!) {
  startGroupDiscovery(input: $input) {
    __typename
  }
}
"""


def stable_mask(value: Any) -> str:
    """Return a stable masked identifier for reports."""
    if value in (None, ""):
        return ""
    text = str(value)
    digest = hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"sha1:{digest}"


def name_value(item: Any) -> str:
    """Extract Alexa localized name object text."""
    if not isinstance(item, dict):
        return ""
    value = item.get("value")
    if isinstance(value, dict):
        return str(value.get("text") or "")
    return ""


def category_values(display_categories: Any) -> list[str]:
    """Extract Alexa display categories."""
    if not isinstance(display_categories, dict):
        return []
    values: list[str] = []
    primary = display_categories.get("primary")
    if isinstance(primary, dict) and primary.get("value"):
        values.append(str(primary["value"]))
    all_items = display_categories.get("all")
    if isinstance(all_items, list):
        for item in all_items:
            if isinstance(item, dict) and item.get("value"):
                values.append(str(item["value"]))
    return sorted(set(values))


def mapping_value(value: Any) -> dict[str, Any]:
    """Return a mapping or an empty mapping for partial Alexa payloads."""
    return value if isinstance(value, dict) else {}


def list_value(value: Any) -> list[Any]:
    """Return a list or an empty list for partial Alexa payloads."""
    return value if isinstance(value, list) else []


def endpoint_id_from_appliance_id(value: str | None) -> str | None:
    """Extract AASKA endpoint id, such as light#name, from legacy applianceId."""
    match = ENDPOINT_RE.search(value or "")
    return match.group(0) if match else None


def entity_id_from_endpoint_id(endpoint_id: str | None) -> str | None:
    """Convert AASKA endpoint id to HA entity id."""
    return endpoint_id.replace("#", ".", 1) if endpoint_id and "#" in endpoint_id else None


def endpoint_id_from_entity_id(entity_id: str | None) -> str | None:
    """Convert HA entity id to AASKA endpoint id."""
    return entity_id.replace(".", "#", 1) if entity_id and "." in entity_id else None


def validate_selector_text(value: str) -> str:
    """Reject empty caller selectors without rewriting opaque IDs or names."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Selector must be a non-empty string")
    return value


def validate_entity_id_selector(value: str) -> str:
    """Validate mutation input; inventory endpoint parsers remain permissive."""
    if not isinstance(value, str) or re.fullmatch(r"[a-z0-9_]+\.[a-z0-9_]+", value) is None:
        raise ValueError("entity_id must contain a valid domain and object ID")
    return value


def public_endpoint(endpoint: dict[str, Any]) -> dict[str, Any]:
    """Remove raw sensitive IDs from an endpoint row."""
    return {
        key: value
        for key, value in endpoint.items()
        if key not in {"endpoint_id", "appliance_id"}
    }


def public_group(group: dict[str, Any]) -> dict[str, Any]:
    """Remove raw sensitive IDs from a group row."""
    return {
        key: value
        for key, value in group.items()
        if key not in {"group_id", "child_group_ids"}
    }


def public_member(member: dict[str, Any]) -> dict[str, Any]:
    """Remove raw sensitive IDs from a member row."""
    return {
        key: value
        for key, value in member.items()
        if key not in {"group_id", "member_id"}
    }


_AUTH_FAILURE_STATUSES = frozenset({401, 403})
_AUTH_ERROR_CODES = frozenset(
    {"unauthorized", "unauthenticated", "forbidden", "accessdenied", "sessionexpired"}
)
_AUTH_MESSAGE_MARKERS = (
    "unauthorized",
    "unauthenticated",
    "not authenticated",
    "session expired",
    "session has expired",
    "access denied",
    "invalid session",
    "invalid token",
)


def _is_auth_failure_status(status: Any) -> bool:
    """True for HTTP statuses that mean the Alexa session is unauthorized."""
    return status in _AUTH_FAILURE_STATUSES


def _graphql_errors_indicate_auth(errors: Any) -> bool:
    """True when GraphQL errors clearly signal auth/session failure.

    Prefers structured error codes/types; falls back to bounded message markers.
    """
    if not isinstance(errors, list):
        return False
    for error in errors:
        if not isinstance(error, dict):
            continue
        code = str(
            error.get("errorType")
            or error.get("code")
            or (error.get("extensions") or {}).get("code")
            or ""
        ).replace("_", "").replace("-", "").lower()
        if code in _AUTH_ERROR_CODES:
            return True
        message = str(error.get("message") or "").lower()
        if any(marker in message for marker in _AUTH_MESSAGE_MARKERS):
            return True
    return False


def _raise_auth_failure(context: str, *, status: Any = None, has_graphql_errors: bool = False) -> None:
    """Raise a bounded, sanitized Alexa auth/session failure.

    The message carries only the operation context, the HTTP status and a
    boolean; never a response body, cookies, tokens, CSRF, ids or emails.
    """
    raise HomeAssistantError(
        f"Alexa session expired or unauthorized during {context}. "
        f"http_status={status} has_graphql_errors={bool(has_graphql_errors)}. "
        "Re-authenticate Alexa Media Player and retry."
    )


REQUEST_TIMEOUT_SECONDS = 30
MAX_READ_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 0.5
THROTTLE_STATUS = 429
_TRANSIENT_STATUSES = frozenset({408, 500, 502, 503, 504})


def _is_transient_status(status: Any) -> bool:
    """True for HTTP statuses worth a bounded retry on read-only calls."""
    return status in _TRANSIENT_STATUSES


def _raise_throttled(context: str, *, status: Any = None, attempts: int = 1) -> None:
    """Raise a bounded, sanitized Alexa rate-limit/throttle failure (never retried)."""
    raise HomeAssistantError(
        f"Alexa throttled the {context} (rate limit). "
        f"http_status={status} attempts={attempts}. "
        "Reduce Alexa request frequency and retry later."
    )


def _raise_transient(context: str, *, reason: str, status: Any = None, attempts: int = 1) -> None:
    """Raise a bounded, sanitized transient Alexa/network failure.

    Carries only context, a generic reason, the status and the attempt count;
    never a body, cookies, tokens, ids or emails.
    """
    raise HomeAssistantError(
        f"Alexa {context} failed after transient errors. "
        f"reason={reason} http_status={status} attempts={attempts}. "
        "Temporary Alexa or network issue; retry later."
    )


class _InventorySnapshot:
    """A single read-only workflow's inventory, never a global TTL cache."""

    def __init__(self, owner: Any) -> None:
        self.owner = owner
        self.active = True
        self.inventory: dict[str, Any] | None = None
        self.lock = asyncio.Lock()


_inventory_snapshot: ContextVar[_InventorySnapshot | None] = ContextVar(
    "asm_inventory_snapshot", default=None
)


class AlexaCloudClient:
    """Small private Alexa cloud API client."""

    def __init__(self, hass: HomeAssistant, account: str | None = None) -> None:
        self.hass = hass
        self.account = account
        self._account_key = uuid.uuid4().bytes

    @property
    def config_path(self) -> Path:
        """Return HA config path."""
        return Path(self.hass.config.path())

    @contextmanager
    def inventory_snapshot_scope(self):
        """Share one complete cloud observation within a read-only workflow."""
        previous = _inventory_snapshot.get()
        state = _InventorySnapshot(self)
        token = _inventory_snapshot.set(state)
        try:
            yield
        finally:
            state.active = False
            state.inventory = None
            _inventory_snapshot.reset(token)
            # A nested run must not restore an older observation afterwards.
            if previous is not None:
                previous.active = False
                previous.inventory = None

    def resolve_device_change(
        self, inventory: dict[str, Any], change: dict[str, Any], *, removing_after_add: bool = False,
    ) -> tuple[dict, list[dict]]:
        """Rebuild only the selected proposals, using the exact cloud mutation selectors."""
        _require_device_inventory(inventory)
        target = change["endpoint"]
        selected = [item for item in inventory["endpoints"]
                    if item["endpoint_id_masked"] == target["endpoint_id_masked"] and item.get("name") == target["name"]]
        if len(selected) != 1:
            raise PanelRejected("device_selection_changed")
        endpoint = selected[0]
        selector = {"name": endpoint["name"]}
        for key in ("manufacturer", "entity_id"):
            value = endpoint.get(key)
            if value not in (None, ""):
                try:
                    selector[key] = (validate_entity_id_selector if key == "entity_id" else validate_selector_text)(value)
                except ValueError:
                    raise PanelRejected("device_selection_changed") from None
        if self._select_endpoints(inventory, selector) != [endpoint]:
            raise PanelRejected("device_selection_changed")

        def action(service, **data):
            return {"service": service, "status": "manual_review", "data": {**selector, **data}}

        if change["operation"] == "rename":
            new_name = change["new_name"]
            names = [item.get(field) for item in inventory["endpoints"] if item is not endpoint
                     for field in ("name", "endpoint_name", "legacy_name")]
            names.extend(group["name"] for group in inventory["groups"])
            normalized = normalize_group_name(new_name)
            if any(normalize_group_name(name or "") == normalized for name in names):
                raise PanelRejected("device_name_collision")
            return endpoint, [action(SERVICE_RENAME_ENDPOINT, expected_current_name=endpoint["name"], new_name=new_name)]

        # A move previews both steps in the initial state. Its REMOVE must instead
        # see both memberships on a new cloud read, even outside the JS queue.
        actions = []
        present = {member["group_id"] for member in inventory["members"] if member["member_id"] == endpoint["endpoint_id"]}
        for key, service in (("destination", SERVICE_ADD_ENDPOINT_TO_GROUP), ("source", SERVICE_REMOVE_ENDPOINT_FROM_GROUP)):
            if key not in change:
                continue
            room = change[key]
            matches = [group for group in inventory["groups"]
                       if normalize_group_name(group["name"]) == normalize_group_name(room["name"])]
            if (len(matches) != 1 or matches[0]["name"] != room["name"]
                    or matches[0]["group_id_masked"] != room["group_id_masked"]):
                raise PanelRejected("device_selection_changed")
            member = matches[0]["group_id"] in present
            if key == "destination" and removing_after_add and not member:
                raise PanelRejected("device_destination_unverified")
            if member != (key == "source" or removing_after_add):
                raise PanelRejected("device_membership_changed")
            actions.append(action(service, group_name=room["name"]))
        return endpoint, actions

    async def async_device_inventory(self) -> dict[str, Any]:
        """Fail closed on inventory errors, before attempting any mutation."""
        try:
            return await self.async_fetch_inventory_fresh()
        except (HomeAssistantError, OSError):
            raise PanelRejected("device_inventory_incomplete") from None

    async def _inventory_for_action(self, service: str, execute: bool, **selectors: Any) -> dict[str, Any]:
        change = requested_device_change(service)
        if not change:
            return await self.async_fetch_inventory_fresh()
        inventory = await self.async_device_inventory()
        _, actions = self.resolve_device_change(
            inventory, change, removing_after_add=(
                execute and change["operation"] == "move" and service == SERVICE_REMOVE_ENDPOINT_FROM_GROUP
            ),
        )
        data = {key: value for key, value in selectors.items() if value is not None}
        if not any(item["service"] == service and item["data"] == data for item in actions):
            raise PanelRejected("device_selection_changed")
        return inventory

    def _invalidate_inventory_snapshot(self) -> None:
        """Any mutation path disables reuse for the remainder of this run."""
        state = _inventory_snapshot.get()
        if state is not None:
            state.active = False
            state.inventory = None

    async def async_fetch_inventory_fresh(self) -> dict[str, Any]:
        """Mutation selectors and verification always use a new cloud read."""
        self._invalidate_inventory_snapshot()
        token = _inventory_snapshot.set(None)
        try:
            return await self.async_fetch_inventory()
        finally:
            _inventory_snapshot.reset(token)

    async def async_fetch_inventory(self) -> dict[str, Any]:
        """Fetch Alexa smart-home endpoints and groups."""
        state = _inventory_snapshot.get()
        if state is not None and state.owner is self and state.active:
            async with state.lock:
                if state.active:
                    if state.inventory is None:
                        # The cloud reader rejects errors and partial groups;
                        # unsuccessful reads are never retained as snapshots.
                        inventory = await self._async_fetch_inventory_from_cloud()
                        if not state.active:
                            return deepcopy(inventory)
                        state.inventory = deepcopy(inventory)
                    return deepcopy(state.inventory)
        return await self._async_fetch_inventory_from_cloud()

    async def _async_fetch_inventory_from_cloud(self) -> dict[str, Any]:
        """Read and validate a complete inventory from Amazon."""
        login = await self._async_login()
        try:
            endpoints_result, groups_result = await asyncio.gather(
                self._async_gql(login, ENDPOINTS_QUERY, retry_safe=True),
                self._async_gql(login, DEVICE_GROUPS_QUERY, retry_safe=True),
            )
        finally:
            await login.close()

        endpoints_body = endpoints_result.get("body") if isinstance(endpoints_result.get("body"), dict) else {}
        groups_body = groups_result.get("body") if isinstance(groups_result.get("body"), dict) else {}
        for context, result, body in (
            ("endpoint inventory", endpoints_result, endpoints_body),
            ("group inventory", groups_result, groups_body),
        ):
            if _is_auth_failure_status(result.get("status")) or _graphql_errors_indicate_auth(body.get("errors")):
                _raise_auth_failure(
                    context,
                    status=result.get("status"),
                    has_graphql_errors=bool(body.get("errors")),
                )
        endpoints_ok = bool(endpoints_result.get("ok")) and not endpoints_body.get("errors")
        groups_ok = bool(groups_result.get("ok")) and not groups_body.get("errors")
        if not endpoints_ok or not groups_ok:
            raise HomeAssistantError(
                "Alexa inventory unavailable; refusing to treat a failed fetch as an empty account. "
                f"endpoints: ok={bool(endpoints_result.get('ok'))} "
                f"http_status={endpoints_result.get('status')} "
                f"has_errors={bool(endpoints_body.get('errors'))}; "
                f"device_groups: ok={bool(groups_result.get('ok'))} "
                f"http_status={groups_result.get('status')} "
                f"has_errors={bool(groups_body.get('errors'))}"
            )
        endpoint_payload = mapping_value(mapping_value(endpoints_body.get("data")).get("endpoints"))
        group_payload = mapping_value(mapping_value(groups_body.get("data")).get("listDeviceGroups"))
        if not isinstance(endpoint_payload.get("items"), list) or not isinstance(group_payload.get("deviceGroups"), list):
            raise HomeAssistantError(
                "Alexa inventory response is missing endpoint or group lists; refusing to infer an empty account"
            )
        endpoint_items = endpoint_payload["items"]
        group_items = list_value(group_payload.get("deviceGroups"))
        if any(not isinstance(item, dict) for item in endpoint_items + group_items):
            raise HomeAssistantError("Alexa inventory contains malformed endpoint or group entries")
        endpoints = [self._compact_endpoint_item(item) for item in endpoint_items if isinstance(item, dict)]
        groups: list[dict[str, Any]] = []
        members: list[dict[str, Any]] = []
        partial_member_groups = 0
        for group_item in group_items:
            child_items = group_item.get("childDeviceGroups")
            member_items = mapping_value(group_item.get("memberDevices")).get("items")
            if (not isinstance(child_items, list) or not isinstance(member_items, list)
                    or any(not isinstance(item, dict) for item in child_items + member_items)):
                raise HomeAssistantError(
                    "Alexa group inventory is missing explicit child or member lists; refusing to infer an empty group"
                )
            group = self._compact_group(group_item)
            groups.append(group)
            member_pagination = mapping_value(mapping_value(group_item.get("memberDevices")).get("paginationInfo"))
            if member_pagination.get("nextToken"):
                partial_member_groups += 1
            for member_item in member_items:
                member = self._compact_member(group, member_item)
                members.append(member)

        group_complete = group_payload.get("completeResult")
        group_next_token_present = bool(mapping_value(group_payload.get("paginationInfo")).get("nextToken"))
        if group_complete is False or group_next_token_present or partial_member_groups:
            raise HomeAssistantError(
                "Alexa group inventory is partial; refusing to treat a truncated page as complete. "
                f"complete_result={group_complete} groups_next_token={group_next_token_present} "
                f"groups_with_more_members={partial_member_groups}"
            )

        endpoints.sort(key=lambda row: ((row.get("name") or "").casefold(), row.get("manufacturer") or ""))
        groups.sort(key=lambda row: (row.get("name") or "").casefold())
        members.sort(key=lambda row: ((row.get("group_name") or "").casefold(), (row.get("member_name") or "").casefold()))

        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "query_status": {
                "endpoints": {
                    "ok": endpoints_result.get("ok"),
                    "status": endpoints_result.get("status"),
                    "errors": endpoints_body.get("errors"),
                },
                "device_groups": {
                    "ok": groups_result.get("ok"),
                    "status": groups_result.get("status"),
                    "errors": groups_body.get("errors"),
                },
                "device_groups_complete": group_payload.get("completeResult"),
                "device_groups_next_token_present": bool((group_payload.get("paginationInfo") or {}).get("nextToken")),
            },
            "counts": {
                "endpoints": len(endpoints),
                "groups": len(groups),
                "members": len(members),
                "home_assistant_endpoints": sum(1 for endpoint in endpoints if endpoint.get("manufacturer") == "Home Assistant"),
            },
            "endpoints": endpoints,
            "groups": groups,
            "members": members,
        }

    async def async_check_session(self) -> dict[str, Any]:
        """Check whether the Alexa session can run a lightweight Smart Home query."""
        started = datetime.now()
        login = await self._async_login()
        try:
            endpoints_result = await self._async_gql(login, ENDPOINTS_QUERY, retry_safe=True)
        finally:
            await login.close()

        endpoints_body = endpoints_result.get("body") if isinstance(endpoints_result.get("body"), dict) else {}
        endpoint_items = list_value(mapping_value(mapping_value(endpoints_body.get("data")).get("endpoints")).get("items"))
        errors = endpoints_body.get("errors")
        ok = bool(endpoints_result.get("ok")) and not errors
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "status": "ok" if ok else "error",
            "ok": ok,
            "http_status": endpoints_result.get("status"),
            "duration_ms": int((datetime.now() - started).total_seconds() * 1000),
            "counts": {
                "endpoints": len(endpoint_items) if isinstance(endpoint_items, list) else 0,
                "errors": len(errors) if isinstance(errors, list) else 1 if errors else 0,
            },
            "errors": errors,
        }

    async def async_rename_endpoint(
        self,
        selector: dict[str, Any],
        new_name: str,
        *,
        expected_current_name: str | None,
        execute: bool,
        allow_multiple: bool,
    ) -> dict[str, Any]:
        """Rename an Alexa endpoint or return a dry-run report."""
        self._validate_endpoint_selector(selector)
        inventory = await self._inventory_for_action(
            SERVICE_RENAME_ENDPOINT, execute, **selector, new_name=new_name, expected_current_name=expected_current_name,
        )
        rows = self._select_endpoints(inventory, selector)
        self._validate_selection(rows, allow_multiple)
        if expected_current_name:
            for row in rows:
                if row.get("name") != expected_current_name:
                    raise HomeAssistantError(
                        f"Matched endpoint {row.get('name')!r}, expected {expected_current_name!r}"
                    )

        guard_panel_target("rename_endpoint", endpoint=rows[0] if len(rows) == 1 else None)
        report_rows: list[dict[str, Any]] = []
        if execute:
            login = await self._async_login()
            try:
                for row in rows:
                    result = await self._async_gql(
                        login,
                        SET_ENDPOINT_FRIENDLY_NAME_MUTATION,
                        {"input": {"endpointId": row["endpoint_id"], "friendlyName": new_name}},
                    )
                    body = result.get("body") or {}
                    errors = body.get("errors")
                    endpoint = (((body.get("data") or {}).get("setEndpointFriendlyName") or {}).get("endpoint") or {})
                    report_rows.append(
                        {
                            **public_endpoint(row),
                            "new_name": new_name,
                            "status": result.get("status"),
                            "ok": bool(result.get("ok") and not errors),
                            "errors": errors or [],
                            "response_name": name_value(endpoint.get("friendlyNameObject")),
                        }
                    )
            finally:
                await login.close()
        else:
            report_rows = [
                {
                    **public_endpoint(row),
                    "new_name": new_name,
                    "status": "DRY_RUN",
                    "ok": False,
                    "errors": [],
                    "response_name": "",
                }
                for row in rows
            ]

        return {"execute": execute, "matched": len(rows), "rows": report_rows}

    async def async_create_group(self, group_name: str, *, execute: bool) -> dict[str, Any]:
        """Create one empty group from a reviewed repair action; never retry writes."""
        try:
            validate_selector_text(group_name)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        if group_name != group_name.strip() or any(ord(char) < 32 for char in group_name):
            raise HomeAssistantError("Group name must not contain surrounding whitespace or control characters")
        before = await self.async_fetch_inventory_fresh()
        _require_complete_creation_inventory(before)
        matches = [group for group in before["groups"] if normalize_group_name(str(group.get("name") or "")) == normalize_group_name(group_name)]
        if len(matches) > 1:
            raise HomeAssistantError("Multiple existing Alexa groups match the requested name")
        if matches:
            return {"execute": execute, "status": "SKIPPED", "ok": False, "created": False,
                    "reason": "group_already_exists", "group": public_group(matches[0]), "errors": []}
        report = {"execute": execute, "group_name": group_name, "status": "DRY_RUN",
                  "ok": False, "created": False, "errors": []}
        if not execute:
            return report
        login = await self._async_login()
        try:
            response = await self._async_gql(login, CREATE_DEVICE_GROUP_MUTATION,
                {"input": {"friendlyName": group_name, "memberDeviceIds": [], "childDeviceGroupIds": []}},
                retry_safe=False)
        finally:
            await login.close()
        body = mapping_value(response.get("body"))
        errors = body.get("errors") or []
        group = mapping_value(mapping_value(body.get("data")).get("createDeviceGroup")).get("deviceGroup")
        group = mapping_value(group)
        created_id = group.get("id")
        if not response.get("ok") or errors:
            return {**report, "status": "ERROR", "http_status": response.get("status"),
                    "errors": errors or ["create_group_request_failed"], "outcome": "unverified_do_not_retry"}
        if not isinstance(created_id, str) or not created_id or name_value(group.get("friendlyName")) != group_name:
            return {**report, "status": "ERROR", "errors": ["create_group_response_unverified"],
                    "outcome": "unverified_do_not_retry"}
        try:
            after = await self.async_fetch_inventory_fresh()
            _require_complete_creation_inventory(after)
        except Exception as err:  # noqa: BLE001
            return {**report, "status": "ERROR", "errors": [f"create_group_verification_failed:{type(err).__name__}"],
                    "outcome": "unverified_do_not_retry", "created_group_id_masked": stable_mask(created_id)}
        new = [item for item in after["groups"] if item.get("group_id") == created_id]
        named = [item for item in after["groups"] if normalize_group_name(str(item.get("name") or "")) == normalize_group_name(group_name)]
        identities = lambda rows, key: sorted((str(item.get(key) or ""), str(item.get("name") or "")) for item in rows)
        old_groups = identities(before["groups"], "group_id")
        remaining_groups = identities([item for item in after["groups"] if item.get("group_id") != created_id], "group_id")
        memberships = lambda inv: {(item.get("group_id"), item.get("member_id")) for item in inv.get("members", [])}
        child_edges = lambda inv: {(group["group_id"], child_id)
                                  for group in inv["groups"] for child_id in group["child_group_ids"]}
        verified = (
            len(new) == len(named) == 1 and new[0].get("name") == group_name
            and int(new[0].get("member_count") or 0) == int(new[0].get("child_group_count") or 0) == 0
            and old_groups == remaining_groups
            and identities(before["endpoints"], "endpoint_id") == identities(after["endpoints"], "endpoint_id")
            and memberships(before) == memberships(after)
            and child_edges(before) == child_edges(after)
        )
        if not verified:
            return {**report, "status": "ERROR", "errors": ["create_group_inventory_postconditions_failed"],
                    "outcome": "unverified_do_not_retry", "created_group_id_masked": stable_mask(created_id)}
        return {**report, "status": "EXECUTED", "ok": True, "created": True,
                "group": public_group(new[0]), "postconditions_verified": True}

    async def async_rename_group(
        self,
        group_selector: dict[str, Any],
        new_name: str,
        *,
        expected_current_name: str | None,
        execute: bool,
    ) -> dict[str, Any]:
        """Rename an Alexa DeviceGroup or return a dry-run report."""
        self._validate_group_selector(group_selector)
        inventory = await self.async_fetch_inventory_fresh()
        if mask := expected_group_mask():
            check_group_rename(inventory, expected_current_name or "", new_name, mask)
        groups = self._select_groups(inventory, group_selector)
        if len(groups) != 1:
            raise HomeAssistantError(f"Expected one group match, found {len(groups)}")
        group = groups[0]
        if expected_current_name and group.get("name") != expected_current_name:
            raise HomeAssistantError(f"Matched group {group.get('name')!r}, expected {expected_current_name!r}")
        duplicates = [
            row
            for row in inventory["groups"]
            if row.get("group_id") != group.get("group_id")
            and normalize_group_name(str(row.get("name") or "")) == normalize_group_name(new_name)
        ]
        if duplicates:
            raise HomeAssistantError(f"Alexa group {new_name!r} already exists")
        guard_panel_target("rename_group", group=group)

        if execute:
            login = await self._async_login()
            try:
                result = await self._async_gql(
                    login,
                    UPDATE_DEVICE_GROUP_MUTATION,
                    {
                        "input": {
                            "deviceGroupId": group["group_id"],
                            "friendlyName": new_name,
                            "devicesPaginationParams": {"disablePagination": True},
                        }
                    },
                )
            finally:
                await login.close()
            body = result.get("body") or {}
            errors = body.get("errors")
            device_group = (((body.get("data") or {}).get("updateDeviceGroup") or {}).get("deviceGroup") or {})
            status = result.get("status")
            ok = bool(result.get("ok") and not errors)
            response_name = name_value(device_group.get("friendlyName"))
        else:
            errors = []
            status = "DRY_RUN"
            ok = False
            response_name = ""

        return {
            "execute": execute,
            "matched": 1,
            "rows": [
                {
                    "group": public_group(group),
                    "new_name": new_name,
                    "status": status,
                    "ok": ok,
                    "errors": errors or [],
                    "response_name": response_name,
                }
            ],
        }

    async def async_delete_group(
        self,
        group_selector: dict[str, Any],
        *,
        expected_current_name: str | None,
        confirm: bool,
        execute: bool,
    ) -> dict[str, Any]:
        """Delete an empty Alexa DeviceGroup or return a dry-run report."""
        self._validate_group_selector(group_selector)
        inventory = await self.async_fetch_inventory_fresh()
        groups = self._select_groups(inventory, group_selector)
        if len(groups) != 1:
            raise HomeAssistantError(f"Expected one group match, found {len(groups)}")
        group = groups[0]
        if execute and not confirm:
            raise HomeAssistantError("delete_group requires confirm=true when execute=true")
        if expected_current_name and group.get("name") != expected_current_name:
            raise HomeAssistantError(f"Matched group {group.get('name')!r}, expected {expected_current_name!r}")
        if execute and not expected_current_name:
            raise HomeAssistantError("delete_group execute=true requires expected_current_name")

        member_count = int(group.get("member_count") or 0)
        child_group_count = int(group.get("child_group_count") or 0)
        if member_count or child_group_count:
            return {
                "matched": 1,
                "execute": execute,
                "rows": [
                    {
                        "group": public_group(group),
                        "status": "SKIPPED",
                        "ok": False,
                        "reason": "group_not_empty",
                        "member_count": member_count,
                        "child_group_count": child_group_count,
                        "errors": [],
                    }
                ],
            }

        if execute:
            login = await self._async_login()
            try:
                result = await self._async_gql(
                    login,
                    DELETE_DEVICE_GROUP_MUTATION,
                    {"input": {"deviceGroupId": group["group_id"]}},
                )
            finally:
                await login.close()
            body = result.get("body") or {}
            errors = body.get("errors")
            response_id = (((body.get("data") or {}).get("deleteDeviceGroup") or {}).get("deviceGroupId") or "")
            status = result.get("status")
            ok = bool(result.get("ok") and not errors)
        else:
            errors = []
            response_id = ""
            status = "DRY_RUN"
            ok = False

        return {
            "matched": 1,
            "execute": execute,
            "rows": [
                {
                    "group": public_group(group),
                    "status": status,
                    "ok": ok,
                    "errors": errors or [],
                    "response_group_id_masked": stable_mask(response_id),
                }
            ],
        }

    async def async_update_group_membership(
        self,
        group_selector: dict[str, Any],
        endpoint_selector: dict[str, Any],
        operation: str,
        *,
        execute: bool,
        allow_multiple_endpoints: bool,
    ) -> dict[str, Any]:
        """Add or remove endpoint membership in a DeviceGroup."""
        self._validate_group_selector(group_selector)
        self._validate_endpoint_selector(endpoint_selector)
        inventory = await self._inventory_for_action(
            SERVICE_ADD_ENDPOINT_TO_GROUP if operation == "ADD" else SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
            execute, **{**endpoint_selector, **group_selector},
        )
        groups = self._select_groups(inventory, group_selector)
        if len(groups) != 1:
            raise HomeAssistantError(f"Expected one group match, found {len(groups)}")
        group = groups[0]
        endpoints = self._select_endpoints(inventory, endpoint_selector)
        self._validate_selection(endpoints, allow_multiple_endpoints)
        guard_panel_target(
            "add_endpoint_to_group" if operation == "ADD" else "remove_endpoint_from_group",
            endpoint=endpoints[0] if len(endpoints) == 1 else None, group=group,
        )

        report_rows: list[dict[str, Any]] = []
        if execute:
            login = await self._async_login()
            try:
                result = await self._async_gql(
                    login,
                    UPDATE_DEVICE_GROUP_MUTATION,
                    {
                        "input": {
                            "deviceGroupId": group["group_id"],
                            "memberDeviceIdsUpdateOperation": operation,
                            "memberDeviceIds": [endpoint["endpoint_id"] for endpoint in endpoints],
                            "devicesPaginationParams": {"disablePagination": True},
                        }
                    },
                )
            finally:
                await login.close()
            body = result.get("body") or {}
            errors = body.get("errors")
            ok = bool(result.get("ok") and not errors)
            status = result.get("status")
        else:
            errors = []
            ok = False
            status = "DRY_RUN"

        for endpoint in endpoints:
            report_rows.append(
                {
                    "operation": operation,
                    "group": public_group(group),
                    "endpoint": public_endpoint(endpoint),
                    "status": status,
                    "ok": ok,
                    "errors": errors or [],
                }
            )
        return {"execute": execute, "operation": operation, "matched": len(report_rows), "rows": report_rows}

    async def async_update_group_membership_by_ids(
        self,
        group_id: str,
        endpoint_ids: list[str],
        operation: str,
        *,
        execute: bool,
    ) -> dict[str, Any]:
        """Add or remove raw Alexa endpoint ids from a DeviceGroup."""
        self._invalidate_inventory_snapshot()
        if not endpoint_ids:
            return {"status": "SKIPPED", "ok": False, "errors": []}
        try:
            validate_selector_text(group_id)
            for endpoint_id in endpoint_ids:
                validate_selector_text(endpoint_id)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        if not execute:
            return {"status": "DRY_RUN", "ok": False, "errors": []}

        login = await self._async_login()
        try:
            result = await self._async_gql(
                login,
                UPDATE_DEVICE_GROUP_MUTATION,
                {
                    "input": {
                        "deviceGroupId": group_id,
                        "memberDeviceIdsUpdateOperation": operation,
                        "memberDeviceIds": endpoint_ids,
                        "devicesPaginationParams": {"disablePagination": True},
                    }
                },
            )
        finally:
            await login.close()
        body = result.get("body") or {}
        errors = body.get("errors")
        return {
            "status": result.get("status"),
            "ok": bool(result.get("ok") and not errors),
            "errors": errors or [],
        }

    async def async_delete_endpoint(
        self,
        selector: dict[str, Any],
        *,
        expected_current_name: str | None,
        confirm: bool,
        execute: bool,
        allow_multiple: bool,
    ) -> dict[str, Any]:
        """Delete an Alexa endpoint by legacy applianceId."""
        self._validate_endpoint_selector(selector)
        inventory = await self.async_fetch_inventory_fresh()
        rows = self._select_endpoints(inventory, selector)
        self._validate_selection(rows, allow_multiple)
        if execute and not confirm:
            raise HomeAssistantError("delete_endpoint requires confirm=true when execute=true")
        if expected_current_name:
            for row in rows:
                if row.get("name") != expected_current_name:
                    raise HomeAssistantError(
                        f"Matched endpoint {row.get('name')!r}, expected {expected_current_name!r}"
                    )
        elif execute:
            raise HomeAssistantError("delete_endpoint execute=true requires expected_current_name")

        report_rows: list[dict[str, Any]] = []
        if execute:
            login = await self._async_login()
            try:
                for row in rows:
                    appliance_id = row.get("appliance_id")
                    if not appliance_id:
                        raise HomeAssistantError(f"Endpoint {row.get('name')!r} has no applianceId")
                    response = await self._request_with_retry(
                        login,
                        "delete",
                        f"/api/phoenix/appliance/{quote(str(appliance_id), safe='')}",
                        retry_safe=False,
                        context="endpoint delete",
                    )
                    body = await response.text() if response is not None else ""
                    report_rows.append(
                        {
                            **public_endpoint(row),
                            "status": response.status if response is not None else None,
                            "ok": bool(response is not None and 200 <= response.status < 300),
                            "body_digest": stable_mask(body),
                            "body_length": len(body),
                        }
                    )
            finally:
                await login.close()
        else:
            report_rows = [
                {**public_endpoint(row), "status": "DRY_RUN", "ok": False, "body_digest": "", "body_length": 0}
                for row in rows
            ]
        return {"execute": execute, "matched": len(rows), "rows": report_rows}

    async def async_start_discovery(
        self,
        *,
        skill_id: str,
        skill_stage: str,
        request_id: str | None,
        pams_partner_id: str | None,
        execute: bool,
    ) -> dict[str, Any]:
        """Start Alexa smart-home discovery for one skill, or return a dry-run report."""
        self._invalidate_inventory_snapshot()
        request_id = request_id or str(uuid.uuid4())
        payload = {
            "skillId": skill_id,
            "skillStage": skill_stage,
            "requestId": request_id,
        }
        if pams_partner_id:
            payload["pamsPartnerId"] = pams_partner_id
        report: dict[str, Any] = {
            "execute": execute,
            "skill_id_masked": stable_mask(skill_id),
            "skill_stage": skill_stage,
            "request_id": request_id,
            "pams_partner_id_masked": stable_mask(pams_partner_id),
            "status": "DRY_RUN",
            "ok": False,
            "errors": [],
        }
        if not execute:
            return report

        login = await self._async_login()
        try:
            result = await self._async_gql(login, START_GROUP_DISCOVERY_MUTATION, {"input": payload})
        finally:
            await login.close()
        body = result.get("body") if isinstance(result.get("body"), dict) else {}
        errors = body.get("errors") or []
        return {
            **report,
            "status": result.get("status"),
            "ok": bool(result.get("ok") and not errors),
            "errors": errors,
            "response": (body.get("data") or {}).get("startGroupDiscovery"),
        }

    async def async_write_report(self, prefix: str, payload: dict[str, Any], output_dir: str) -> str:
        """Write a JSON report under the HA config directory."""
        safe_prefix = re.sub(r"[^a-zA-Z0-9_.-]+", "_", prefix).strip("_") or "report"
        config_path = self.config_path.resolve()
        target_dir = (config_path / output_dir).resolve()
        if config_path not in target_dir.parents and target_dir != config_path:
            raise HomeAssistantError(f"Output directory must be under {config_path}")

        def write_file() -> str:
            target_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = target_dir / f"{safe_prefix}_{timestamp}.json"
            counter = 1
            while target.exists():
                counter += 1
                target = target_dir / f"{safe_prefix}_{timestamp}_{counter}.json"
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return str(target)

        path = await self.hass.async_add_executor_job(write_file)
        record_panel_report(prefix, path, payload)
        return path

    async def async_account_identity(self) -> str:
        """Resolve the current AMP account for a short-lived preview without logging in."""
        entry = await self.hass.async_add_executor_job(self._find_alexa_media_entry)
        return self._account_identity(entry)

    def _account_identity(self, entry: dict[str, Any]) -> str:
        """Bind previews to this client and the selected entry, excluding credentials."""
        data = entry.get("data")
        if not isinstance(data, dict) or not all(
            isinstance(data.get(field), str) and data[field].strip() for field in ("email", "url")
        ):
            raise HomeAssistantError("alexa_media entry is missing email/url")
        identity = json.dumps([entry.get("entry_id"), data["email"], data["url"]]).encode()
        return hashlib.blake2b(identity, key=self._account_key, digest_size=32).hexdigest()

    async def _async_login(self) -> AlexaLogin:
        entry = await self.hass.async_add_executor_job(self._find_alexa_media_entry)
        guard_panel_account(self._account_identity(entry))
        entry_data = entry["data"]
        email = entry_data["email"]
        url = entry_data["url"]
        password = entry_data.get("password") or ""
        oauth = entry_data.get("oauth") or {}
        otp_secret = entry_data.get("otp_secret") or ""

        def outputpath(relative: str) -> str:
            return str(self.config_path / relative)

        login = AlexaLogin(
            url=url,
            email=email,
            password=password,
            outputpath=outputpath,
            debug=False,
            otp_secret=otp_secret,
            oauth=oauth,
            oauth_login=True,
        )
        cookies = await login.load_cookie()
        have_cookies = bool(cookies)
        if cookies:
            login.session.cookie_jar.update_cookies(cookies, URL(f"https://alexa.{login.url}"))
        json_cookies = await self.hass.async_add_executor_job(self._load_json_cookie_snapshot, email)
        if json_cookies:
            have_cookies = True
            for host in {login.url, f"www.{login.url}", f"alexa.{login.url}", "amazon.com", "www.amazon.com", "alexa.amazon.com"}:
                login.session.cookie_jar.update_cookies(json_cookies, URL(f"https://{host}"))
        # AlexaSurfaceManager reuses the Alexa Media Player session cookies instead of
        # running alexapy's interactive login, so login_successful is set
        # manually here (it would otherwise stay False and block requests).
        # Session validity is therefore verified at request time (401/403 and
        # auth GraphQL errors -> _raise_auth_failure). But with no session
        # cookies at all the session is definitely unusable, so fail closed now
        # instead of firing doomed requests that would look like a generic
        # failure. This does not read or modify .storage.
        if not have_cookies:
            raise HomeAssistantError(
                "Alexa session unavailable: no Alexa Media Player session cookies were found. "
                "Re-authenticate Alexa Media Player and retry."
            )
        login.status["login_successful"] = True
        login._headers["Referer"] = f"https://alexa.{login.url}/spa/index.html"
        await login.get_csrf()
        AlexaAPI({}, login)
        return login

    async def _sleep(self, seconds: float) -> None:
        """Backoff hook. Overridden in tests to avoid real delays."""
        await asyncio.sleep(seconds)

    async def _request_with_retry(
        self,
        login: AlexaLogin,
        method: str,
        path: str,
        *,
        data: dict[str, Any] | None = None,
        retry_safe: bool = False,
        context: str = "request",
    ):
        """Wrap AlexaAPI._static_request with a bounded timeout and explicit
        throttle/transient classification.

        Only read-only calls (``retry_safe=True``) get the bounded timeout,
        retry and throttle/transient classification. Mutations and the Phoenix
        delete pass ``retry_safe=False`` and are a pure single-request
        passthrough, so apply/sync/delete/rename product behavior is unchanged
        (no retry that could double-apply, and no new raise where the caller
        previously reported a failed row). For read-only calls HTTP 429 is
        raised as throttling and never retried, and never treated as auth.
        """
        if not retry_safe:
            return await AlexaAPI._static_request(method, login, path, data=data)
        max_attempts = MAX_READ_ATTEMPTS
        for attempt in range(1, max_attempts + 1):
            try:
                async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
                    response = await AlexaAPI._static_request(method, login, path, data=data)
            except HomeAssistantError:
                raise
            except asyncio.TimeoutError:
                if attempt < max_attempts:
                    await self._sleep(RETRY_BACKOFF_SECONDS * attempt)
                    continue
                _raise_transient(context, reason="timeout", attempts=attempt)
            except Exception:  # noqa: BLE001 - network boundary
                if attempt < max_attempts:
                    await self._sleep(RETRY_BACKOFF_SECONDS * attempt)
                    continue
                _raise_transient(context, reason="request_error", attempts=attempt)

            status = getattr(response, "status", None) if response is not None else None
            if status == THROTTLE_STATUS:
                _raise_throttled(context, status=status, attempts=attempt)
            if response is None or _is_transient_status(status):
                if attempt < max_attempts:
                    await self._sleep(RETRY_BACKOFF_SECONDS * attempt)
                    continue
                _raise_transient(
                    context,
                    reason="empty_response" if response is None else "server_error",
                    status=status,
                    attempts=attempt,
                )
            return response
        return None  # unreachable: the loop returns or raises

    async def _async_gql(
        self,
        login: AlexaLogin,
        query: str,
        variables: dict[str, Any] | None = None,
        *,
        retry_safe: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query}
        if variables is not None:
            payload["variables"] = variables
        response = await self._request_with_retry(
            login, "post", "/nexus/v1/graphql", data=payload, retry_safe=retry_safe, context="GraphQL query"
        )
        if response is None:
            return {"ok": False, "status": None, "body": None}
        text = await response.text()
        try:
            body = json.loads(text) if text else None
        except json.JSONDecodeError:
            body = {"raw": text}
        return {"ok": 200 <= response.status < 300, "status": response.status, "body": body}

    def _find_alexa_media_entry(self) -> dict[str, Any]:
        """Select exactly one AMP entry, matching only a complete configured email."""
        try:
            path = self.config_path / ".storage" / "core.config_entries"
            entries = json.loads(path.read_text(encoding="utf-8"))["data"]["entries"]
        except (OSError, ValueError, KeyError, TypeError):
            raise HomeAssistantError("Cannot read Home Assistant config entries") from None
        if not isinstance(entries, list):
            raise HomeAssistantError("Invalid Home Assistant config entries")
        selector = self.account
        if selector not in (None, ""):
            if not isinstance(selector, str) or not selector.strip():
                raise HomeAssistantError("Set account to the full Alexa Media Player email")
            selector = selector.strip().casefold()
        matches = []
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("domain") != "alexa_media":
                continue
            if selector:
                data = entry.get("data")
                email = data.get("email") if isinstance(data, dict) else None
                if not isinstance(email, str) or email.strip().casefold() != selector:
                    continue
            matches.append(entry)
        if not matches:
            raise HomeAssistantError("No alexa_media config entry found")
        if len(matches) > 1:
            raise HomeAssistantError(
                "Multiple alexa_media entries found. Resolve duplicates or set account to a unique full email."
            )
        if matches[0].get("disabled_by"):
            raise HomeAssistantError("The selected alexa_media entry is disabled")
        return matches[0]

    def _load_json_cookie_snapshot(self, email: str) -> dict[str, str]:
        cookies: dict[str, str] = {}
        candidates = [
            self.config_path / ".storage" / f"alexa_media.{email}.pickle",
            self.config_path / ".storage" / f"alexa_media.{email}.cookies",
        ]

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                if isinstance(node.get("key"), str) and "value" in node:
                    cookies[node["key"]] = str(node["value"])
                    return
                if isinstance(node.get("name"), str) and "value" in node:
                    cookies[node["name"]] = str(node["value"])
                    return
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        for path in candidates:
            if not path.exists():
                continue
            try:
                text = path.read_text(encoding="utf-8")
                if text.lstrip().startswith("{"):
                    walk(json.loads(text))
            except (OSError, json.JSONDecodeError, UnicodeDecodeError):
                continue
        return cookies

    def _compact_endpoint_item(self, item: dict[str, Any]) -> dict[str, Any]:
        legacy = item.get("legacyAppliance") if isinstance(item.get("legacyAppliance"), dict) else {}
        appliance_endpoint_id = endpoint_id_from_appliance_id(legacy.get("applianceId"))
        endpoint_name = name_value(item.get("friendlyNameObject"))
        legacy_name = legacy.get("friendlyName")
        manufacturer = legacy.get("manufacturerName") or name_value(item.get("manufacturer"))
        caps = [
            str(cap.get("interfaceName"))
            for cap in legacy.get("capabilities") or []
            if isinstance(cap, dict) and cap.get("interfaceName")
        ]
        return {
            "endpoint_id": item.get("id"),
            "endpoint_id_masked": stable_mask(item.get("id")),
            "appliance_id": legacy.get("applianceId"),
            "appliance_id_masked": stable_mask(legacy.get("applianceId")),
            "name": endpoint_name or legacy_name,
            "endpoint_name": endpoint_name,
            "legacy_name": legacy_name,
            "manufacturer": manufacturer,
            "description": legacy.get("friendlyDescription") or name_value(item.get("description")),
            "model": legacy.get("modelName") or name_value(item.get("model")),
            "ha_endpoint_id": appliance_endpoint_id,
            "entity_id": entity_id_from_endpoint_id(appliance_endpoint_id),
            "display_categories": category_values(item.get("displayCategories")),
            "appliance_types": legacy.get("applianceTypes") or [],
            "capabilities": caps,
        }

    def _compact_group(self, item: dict[str, Any]) -> dict[str, Any]:
        group_id = item.get("id")
        power_state = mapping_value(item.get("powerState"))
        child_groups = list_value(item.get("childDeviceGroups"))
        members = list_value(mapping_value(item.get("memberDevices")).get("items"))
        return {
            "group_id": group_id,
            "group_id_masked": stable_mask(group_id),
            "name": name_value(item.get("friendlyName")),
            "member_count": len(members),
            "child_group_count": len(child_groups),
            "child_group_ids": [child.get("id") for child in child_groups if isinstance(child, dict)],
            "child_group_ids_masked": [stable_mask(child.get("id")) for child in child_groups if isinstance(child, dict)],
            "power_state": power_state.get("overallPowerState"),
            "devices_on": power_state.get("devicesOnCount"),
            "devices_off": power_state.get("devicesOffCount"),
            "devices_unknown": power_state.get("devicesUnknownCount"),
        }

    def _compact_member(self, group: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
        dms = item.get("dmsIdentifier") if isinstance(item.get("dmsIdentifier"), dict) else {}
        return {
            "group_id": group.get("group_id"),
            "group_id_masked": group.get("group_id_masked"),
            "group_name": group.get("name"),
            "member_id": item.get("id"),
            "member_id_masked": stable_mask(item.get("id")),
            "member_name": name_value(item.get("friendlyNameObject")),
            "member_description": name_value(item.get("description")),
            "manufacturer": name_value(item.get("manufacturer")),
            "model": name_value(item.get("model")),
            "display_categories": category_values(item.get("displayCategories")),
            "device_type": dms.get("deviceType"),
        }

    @staticmethod
    def _validate_endpoint_selector(selector: dict[str, Any]) -> None:
        """Do not turn a malformed or missing mutation target into a wildcard."""
        provided = {
            key: selector.get(key)
            for key in ("endpoint_id", "entity_id", "name")
            if selector.get(key) is not None
        }
        if not provided:
            raise HomeAssistantError("Pass at least one endpoint selector: endpoint_id, entity_id or name")
        try:
            for key, value in provided.items():
                (validate_entity_id_selector if key == "entity_id" else validate_selector_text)(value)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    @staticmethod
    def _validate_group_selector(selector: dict[str, Any]) -> None:
        """Validate targets before inventory I/O or group selection."""
        provided = [
            selector.get(key)
            for key in ("group_id", "group_name")
            if selector.get(key) is not None
        ]
        if not provided:
            raise HomeAssistantError("Pass group_id or group_name")
        try:
            for value in provided:
                validate_selector_text(value)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

    def _select_endpoints(self, inventory: dict[str, Any], selector: dict[str, Any]) -> list[dict[str, Any]]:
        self._validate_endpoint_selector(selector)
        endpoint_id = selector.get("endpoint_id")
        entity_id = selector.get("entity_id")
        name = selector.get("name")
        manufacturer = selector.get("manufacturer")
        target_ha_endpoint_id = endpoint_id_from_entity_id(entity_id)
        rows: list[dict[str, Any]] = []
        for endpoint in inventory["endpoints"]:
            if endpoint_id and endpoint.get("endpoint_id") != endpoint_id:
                continue
            if target_ha_endpoint_id and endpoint.get("ha_endpoint_id") != target_ha_endpoint_id:
                continue
            if name and name not in {endpoint.get("name"), endpoint.get("endpoint_name"), endpoint.get("legacy_name")}:
                continue
            if manufacturer and endpoint.get("manufacturer") != manufacturer:
                continue
            rows.append(endpoint)
        return rows

    def _select_groups(self, inventory: dict[str, Any], selector: dict[str, Any]) -> list[dict[str, Any]]:
        self._validate_group_selector(selector)
        group_id = selector.get("group_id")
        name = selector.get("group_name")
        rows: list[dict[str, Any]] = []
        for group in inventory["groups"]:
            if group_id and group.get("group_id") != group_id:
                continue
            if name and group.get("name") != name:
                continue
            rows.append(group)
        return rows

    @staticmethod
    def _validate_selection(rows: list[dict[str, Any]], allow_multiple: bool) -> None:
        if not rows:
            raise HomeAssistantError("No matching Alexa endpoint found")
        if len(rows) > 1 and not allow_multiple:
            raise HomeAssistantError(f"Matched {len(rows)} Alexa endpoints; pass allow_multiple=true")
