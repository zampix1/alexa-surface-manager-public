"""Semantic / master-feature read-only service handlers (S6-A extraction).

Module-level handlers extracted from ``_async_register_services``. Init-local
dependencies are injected via ``SemanticHandlerContext`` and bound at
registration with ``functools.partial``; this module never imports
``__init__``. Behavior is identical to the original nested handlers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall

from .report_helpers import _config_child_path, _missing_optional_file, _read_json_path
from .policy_paths import resolve_policy_path
from .const import (
    DOMAIN,
    EVENT_REPORT,
    SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN,
    SERVICE_BUILD_MASTER_FEATURE_WIZARD,
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_RENDER_SEMANTIC_POLICY,
    SERVICE_VALIDATE_SEMANTIC_POLICY,
)


@dataclass(frozen=True)
class SemanticHandlerContext:
    """Dependencies required by the semantic/master-feature read-only cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    report_path_from_call: Callable[[Any, ServiceCall, str], Any]
    load_yaml_mapping: Callable[..., dict[str, Any]]
    load_optional_yaml_mapping: Callable[..., tuple[dict[str, Any], Any]]
    semantic_policy_validation_report: Callable[..., dict[str, Any]]
    semantic_device_model_report: Callable[..., dict[str, Any]]
    master_feature_wizard_report: Callable[[dict[str, Any]], dict[str, Any]]
    master_feature_create_plan_report: Callable[..., dict[str, Any]]
    render_semantic_policy_report: Callable[[dict[str, Any]], dict[str, Any]]
    title_from_slug: Callable[[str], str]
    supported_features_from_light_attrs: Callable[[dict[str, Any]], list[str]]
    normalized_supported_features: Callable[[Any], list[str]]


async def validate_semantic_policy(hass: HomeAssistant, ctx: SemanticHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    config_path = client.config_path.resolve()
    report = await hass.async_add_executor_job(
        ctx.semantic_policy_validation_report,
        config_path,
        resolve_policy_path(hass, call.data.get("semantic_policy_path"), "semantic_devices.yaml"),
    )
    report["generated_at"] = datetime.now().isoformat(timespec="seconds")
    path = await client.async_write_report(SERVICE_VALIDATE_SEMANTIC_POLICY, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_semantic_policy_validation"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_VALIDATE_SEMANTIC_POLICY, "path": path, "counts": report["counts"]})


async def build_semantic_device_model(hass: HomeAssistant, ctx: SemanticHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    config_path = client.config_path.resolve()
    package_paths = call.data.get("package_paths") or [
        "packages/matter_shelly_master_lights.yaml",
    ]

    def read_semantic_sources() -> tuple[
        str, str, str, bool, dict[str, Any], dict[str, Any], dict[str, Any], list[tuple[str, dict[str, Any]]], list[str], list[str],
    ]:
        read_errors: list[str] = []
        missing_defaults: list[str] = []
        yaml_path = _config_child_path(
            config_path,
            call.data.get("yaml_path"),
            default_name="alexa.yaml",
            label="Alexa YAML",
        )
        yaml_payload = ctx.load_yaml_mapping(yaml_path, label="Alexa YAML")

        scripts_path = _config_child_path(
            config_path,
            call.data.get("scripts_path"),
            default_name="scripts.yaml",
            label="Scripts YAML",
        )
        if (call.data.get("scripts_path", "scripts.yaml") == "scripts.yaml"
                and _missing_optional_file(config_path / "scripts.yaml")):
            scripts_payload = {}
            missing_defaults.append("scripts.yaml")
        else:
            scripts_payload, scripts_error = ctx.load_optional_yaml_mapping(scripts_path, label="Scripts YAML")
            if scripts_error:
                read_errors.append(scripts_error)

        policy_path = _config_child_path(
            config_path,
            resolve_policy_path(hass, call.data.get("semantic_policy_path"), "semantic_devices.yaml"),
            default_name="alexa_surface_manager/semantic_devices.yaml",
            label="Semantic policy YAML",
        )
        policy_exists = policy_path.exists()
        policy_payload: dict[str, Any] = {}
        if policy_exists:
            policy_payload, policy_error = ctx.load_optional_yaml_mapping(policy_path, label="Semantic policy YAML")
            if policy_error:
                read_errors.append(policy_error)

        packages: list[tuple[str, dict[str, Any]]] = []
        for raw_path in package_paths:
            package_path = _config_child_path(
                config_path,
                raw_path,
                default_name="packages/matter_shelly_master_lights.yaml",
                label="Semantic package YAML",
            )
            if not call.data.get("package_paths") and _missing_optional_file(config_path / raw_path):
                missing_defaults.append(raw_path)
                continue
            package_payload, package_error = ctx.load_optional_yaml_mapping(package_path, label="Semantic package YAML")
            if package_error:
                read_errors.append(package_error)
                continue
            packages.append((str(package_path), package_payload))
        return (
            str(yaml_path),
            str(scripts_path),
            str(policy_path),
            policy_exists,
            yaml_payload,
            scripts_payload,
            policy_payload,
            packages,
            read_errors,
            missing_defaults,
        )

    (
        yaml_path,
        scripts_path,
        semantic_policy_path,
        semantic_policy_exists,
        yaml_payload,
        scripts_payload,
        policy_payload,
        package_payloads,
        read_errors,
        missing_defaults,
    ) = await hass.async_add_executor_job(read_semantic_sources)
    report = {
        "generated_at": inventory["generated_at"],
        "yaml_path": yaml_path,
        "scripts_path": scripts_path,
        "semantic_policy_path": semantic_policy_path,
        "semantic_policy_exists": semantic_policy_exists,
        "package_paths": [path for path, _payload in package_payloads],
        "missing_optional_files": missing_defaults,
        **ctx.semantic_device_model_report(
            hass,
            inventory,
            yaml_payload,
            package_payloads,
            policy_payload,
            semantic_policy_path if semantic_policy_exists else None,
            scripts_payload,
            read_errors,
        ),
    }
    path = await client.async_write_report(SERVICE_BUILD_SEMANTIC_DEVICE_MODEL, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_semantic_device_model"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_SEMANTIC_DEVICE_MODEL, "path": path, "counts": report["counts"]})


async def build_master_feature_wizard(hass: HomeAssistant, ctx: SemanticHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    semantic_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_SEMANTIC_DEVICE_MODEL)

    def read_semantic_and_build() -> dict[str, Any]:
        semantic_report = _read_json_path(semantic_path)
        semantic_report["path"] = str(semantic_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.master_feature_wizard_report(semantic_report),
        }

    report = await hass.async_add_executor_job(read_semantic_and_build)
    path = await client.async_write_report(SERVICE_BUILD_MASTER_FEATURE_WIZARD, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_master_feature_wizard"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_MASTER_FEATURE_WIZARD, "path": path, "counts": report["counts"]},
    )


async def build_master_feature_create_plan(hass: HomeAssistant, ctx: SemanticHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    master_entity = str(call.data.get("master_entity") or "").strip()
    power_entity = str(call.data.get("power_entity") or "").strip()
    feature_entity = str(call.data.get("feature_entity") or "").strip()
    name = str(call.data.get("name") or "").strip() or ctx.title_from_slug(master_entity.split(".", 1)[-1])
    feature_state = hass.states.get(feature_entity) if feature_entity else None
    inferred_supported_features = ctx.supported_features_from_light_attrs(dict(feature_state.attributes)) if feature_state else []
    supported_features = ctx.normalized_supported_features(call.data.get("supported_features") or [])
    verified_options: dict[str, Any] = {}
    if call.data.get("verified_matter", False):
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
        entry = registry.async_get(feature_entity) if registry is not None else None
        verified_options = {
            "verified_matter": True,
            "feature_platform": str(getattr(entry, "platform", "") or ""),
        }
    entity_exists = {
        master_entity: hass.states.get(master_entity) is not None if master_entity else False,
        power_entity: hass.states.get(power_entity) is not None if power_entity else False,
        feature_entity: feature_state is not None if feature_entity else False,
    }
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.master_feature_create_plan_report(
            name=name,
            master_entity=master_entity,
            power_entity=power_entity,
            feature_entity=feature_entity,
            area=str(call.data.get("area") or "").strip(),
            supported_features=supported_features,
            inferred_supported_features=inferred_supported_features,
            entity_exists=entity_exists,
            package_path=str(call.data.get("package_path") or "packages/matter_shelly_master_lights.yaml"),
            yaml_path=str(call.data.get("yaml_path") or "alexa.yaml"),
            semantic_policy_path=resolve_policy_path(hass, call.data.get("semantic_policy_path"), "semantic_devices.yaml"),
            display_category=str(call.data.get("display_category") or "LIGHT").strip().upper() or "LIGHT",
            **verified_options,
        ),
    }
    # Check only the script actions selected for this preview. Scripts may
    # still be installed after review, so a missing action is a warning.
    row = report["rows"][0]
    has_service = getattr(hass.services, "has_service", None)
    if callable(has_service):
        for action in row["required_scripts"]:
            if not has_service(*action.split(".", 1)):
                row["warnings"].append(f"Home Assistant non trova l'azione {action}. Verifica gli script.")
        report["counts"]["warnings"] = len(row["warnings"])
    path = await client.async_write_report(SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_master_feature_create_plan"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, "path": path, "counts": report["counts"]},
    )


async def render_semantic_policy(hass: HomeAssistant, ctx: SemanticHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    semantic_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_SEMANTIC_DEVICE_MODEL)

    def read_semantic_and_render() -> dict[str, Any]:
        semantic_report = _read_json_path(semantic_path)
        semantic_report["path"] = str(semantic_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "semantic_report_path": str(semantic_path),
            **ctx.render_semantic_policy_report(semantic_report),
        }

    report = await hass.async_add_executor_job(read_semantic_and_render)
    path = await client.async_write_report(SERVICE_RENDER_SEMANTIC_POLICY, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_render_semantic_policy"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_RENDER_SEMANTIC_POLICY, "path": path, "counts": report["counts"]})
