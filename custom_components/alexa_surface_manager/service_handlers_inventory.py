"""Inventory/session read-only service handlers (S5-A extraction).

Module-level handlers extracted from ``_async_register_services`` in
``__init__.py``. They take their infrastructure dependencies explicitly
(``get_client``/``get_output_dir``) and are wired via ``functools.partial`` at
registration time, so this module never imports ``__init__`` and no closure
over local registration state remains. Behavior — report keys, report
filenames, events, exceptions — is identical to the original nested handlers.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall

from .client import AlexaCloudClient, public_endpoint, public_group, public_member
from .const import (
    DOMAIN,
    EVENT_REPORT,
    SERVICE_CHECK_ALEXA_SESSION,
    SERVICE_REFRESH_INVENTORY,
)

GetClient = Callable[[HomeAssistant], AlexaCloudClient]
GetOutputDir = Callable[[HomeAssistant, ServiceCall], str]


async def refresh_inventory(
    hass: HomeAssistant,
    get_client: GetClient,
    get_output_dir: GetOutputDir,
    call: ServiceCall,
) -> None:
    client = get_client(hass)
    inventory = await client.async_fetch_inventory()
    public_inventory = {
        "generated_at": inventory["generated_at"],
        "query_status": inventory["query_status"],
        "counts": inventory["counts"],
        "endpoints": [public_endpoint(endpoint) for endpoint in inventory["endpoints"]],
        "groups": [public_group(group) for group in inventory["groups"]],
        "members": [public_member(member) for member in inventory["members"]],
    }
    path = await client.async_write_report("inventory", public_inventory, get_output_dir(hass, call))
    hass.data[DOMAIN]["last_inventory"] = public_inventory
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_REFRESH_INVENTORY, "path": path, "counts": public_inventory["counts"]},
    )


async def check_alexa_session(
    hass: HomeAssistant,
    get_client: GetClient,
    get_output_dir: GetOutputDir,
    call: ServiceCall,
) -> None:
    client = get_client(hass)
    try:
        report = await client.async_check_session()
    except Exception as err:  # noqa: BLE001
        report = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "status": "error",
            "ok": False,
            "http_status": None,
            "counts": {"endpoints": 0, "errors": 1},
            "error": str(err),
        }
    path = await client.async_write_report(SERVICE_CHECK_ALEXA_SESSION, report, get_output_dir(hass, call))
    hass.data[DOMAIN]["last_check_alexa_session"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_CHECK_ALEXA_SESSION, "path": path, "counts": report["counts"]},
    )
