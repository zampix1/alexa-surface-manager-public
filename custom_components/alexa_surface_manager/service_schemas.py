"""AlexaSurfaceManager service schemas."""

import math

import voluptuous as vol
from homeassistant.helpers import config_validation as cv

from .client import validate_entity_id_selector, validate_selector_text
from .const import (
    CONF_IGNORE_PATH,
    CONF_OUTPUT_DIR,
    DEFAULT_ROOM_SYNC_DOMAINS,
    DEFAULT_VOICE_COMMANDS,
    DEFAULT_VOICE_SURFACE_DOMAINS,
    SERVICE_AUDIT_ALEXA_TO_HA,
)

endpoint_selector = {
        vol.Optional("endpoint_id"): vol.All(cv.string, validate_selector_text),
        vol.Optional("entity_id"): vol.All(cv.string, validate_entity_id_selector),
        vol.Optional("name"): vol.All(cv.string, validate_selector_text),
        vol.Optional("manufacturer"): cv.string,
        vol.Optional("allow_multiple", default=False): cv.boolean,
        vol.Optional(CONF_OUTPUT_DIR): cv.string,
    }
group_selector = {
        vol.Optional("group_id"): vol.All(cv.string, validate_selector_text),
        vol.Optional("group_name"): vol.All(cv.string, validate_selector_text),
    }
execute_field = {vol.Optional("execute", default=False): cv.boolean}


def _master_integer(value):
    """Accept actual integers without treating booleans as numeric commands."""
    if type(value) is not int:
        raise vol.Invalid("expected an integer")
    return value


def _master_number(value):
    """Keep color components numeric and finite."""
    if type(value) not in (int, float) or not math.isfinite(value):
        raise vol.Invalid("expected a finite number")
    return value


CONTROL_MASTER_LIGHT_SCHEMA = vol.Schema(
    {
        vol.Required("master_entity"): vol.All(cv.entity_id, vol.Match(r"^light\.[a-z0-9_]+$")),
        vol.Required("power_entity"): vol.All(cv.entity_id, vol.Match(r"^(switch|light)\.[a-z0-9_]+$")),
        vol.Required("feature_entity"): vol.All(cv.entity_id, vol.Match(r"^light\.[a-z0-9_]+$")),
        vol.Required("operation"): vol.In(("turn_on", "turn_off")),
        vol.Optional("brightness"): vol.Any(None, vol.All(_master_integer, vol.Range(min=1, max=255))),
        vol.Optional("color_temp_kelvin"): vol.Any(None, vol.All(_master_integer, vol.Range(min=1))),
        vol.Optional("hs_color"): vol.Any(
            None,
            vol.All(list, vol.ExactSequence([
                vol.All(_master_number, vol.Range(min=0, max=360)),
                vol.All(_master_number, vol.Range(min=0, max=100)),
            ])),
        ),
        vol.Optional("rgb_color"): vol.Any(
            None,
            vol.All(list, vol.ExactSequence([vol.All(_master_integer, vol.Range(min=0, max=255))] * 3)),
        ),
        **execute_field,
        vol.Optional("confirm", default=False): cv.boolean,
    }
)

REFRESH_INVENTORY_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

CHECK_ALEXA_SESSION_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

START_DISCOVERY_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("skill_id", default=""): cv.string,
                vol.Optional("skill_stage", default="LIVE"): cv.string,
                vol.Optional("request_id"): cv.string,
                vol.Optional("pams_partner_id"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

DIFF_INVENTORY_SCHEMA = vol.Schema(
            {
                vol.Optional("before_path"): cv.string,
                vol.Optional("after_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_POST_DISCOVERY_DRIFT_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

EXPORT_REPORT_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_prefix", default=SERVICE_AUDIT_ALEXA_TO_HA): cv.string,
                vol.Optional("format", default="csv"): vol.In(["csv", "md", "markdown"]),
                vol.Optional("sections", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

PRUNE_REPORTS_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("keep_latest", default=5): vol.Coerce(int),
                vol.Optional("keep_days", default=14): vol.Coerce(int),
                vol.Optional("prefixes", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

VALIDATE_POLICY_SCHEMA = vol.Schema(
            {
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_POLICY_EDITOR_SCHEMA = vol.Schema(
            {
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional("triage_report_path"): cv.string,
                vol.Optional("include_suggestions", default=True): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

RENDER_POLICY_SCHEMA = vol.Schema(
            {
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional("triage_report_path"): cv.string,
                vol.Optional("include_suggestions", default=True): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_APPROVED_POLICY_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("approval_note", default="panel_selected_policy_entries"): cv.string,
                vol.Optional("entries", default=[]): vol.All(cv.ensure_list, [dict]),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

APPLY_POLICY_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("report_path"): cv.string,
                vol.Optional("expected_source_hash"): cv.string,
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

AUDIT_ALEXA_YAML_SCHEMA = vol.Schema(
            {
                vol.Optional("yaml_path", default="alexa.yaml"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_ALEXA_YAML_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_YAML_EDITOR_SCHEMA = vol.Schema(
            {
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("plan_report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_YAML_CLEANUP_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_SEMANTIC_YAML_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_APPROVED_YAML_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("approval_note", default="panel_selected_yaml_actions"): cv.string,
                vol.Required("actions"): vol.All(cv.ensure_list, [dict]),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

RENDER_ALEXA_YAML_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

RENDER_SEMANTIC_POLICY_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

APPLY_SEMANTIC_POLICY_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("report_path"): cv.string,
                vol.Optional("semantic_policy_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_VOICE_READY_REPORT_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

BUILD_ATTENTION_REPORT_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

RUN_VOICE_READY_CHECK_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

APPLY_ALEXA_YAML_PLAN_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("expected_source_hash"): cv.string,
                vol.Optional("yaml_path", default=""): cv.string,
                vol.Optional("actions", default=[]): vol.All(cv.ensure_list, [dict]),
                vol.Optional("max_actions", default=10): vol.Coerce(int),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

LIST_ROOMS_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

BUILD_ROOM_MEMBERSHIP_EDITOR_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

BUILD_ROOM_ASSIGNMENT_EDITOR_SCHEMA = vol.Schema(
            {
                vol.Optional("domains", default=list(DEFAULT_ROOM_SYNC_DOMAINS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("manufacturer", default=""): cv.string,
                vol.Optional("include_external", default=False): cv.boolean,
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

AUDIT_COMPLEX_DEVICES_SCHEMA = vol.Schema({vol.Optional(CONF_OUTPUT_DIR): cv.string})

VALIDATE_SEMANTIC_POLICY_SCHEMA = vol.Schema(
            {
                vol.Optional("semantic_policy_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_SEMANTIC_DEVICE_MODEL_SCHEMA = vol.Schema(
            {
                vol.Optional("yaml_path", default="alexa.yaml"): cv.string,
                vol.Optional("scripts_path", default="scripts.yaml"): cv.string,
                vol.Optional("semantic_policy_path"): cv.string,
                vol.Optional("package_paths", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_MASTER_FEATURE_WIZARD_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_MASTER_FEATURE_CREATE_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("name", default=""): cv.string,
                vol.Optional("master_entity", default=""): cv.string,
                vol.Optional("power_entity", default=""): cv.string,
                vol.Optional("feature_entity", default=""): cv.string,
                vol.Optional("area", default=""): cv.string,
                vol.Optional("supported_features", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("verified_matter", default=False): cv.boolean,
                vol.Optional("display_category", default="LIGHT"): cv.string,
                vol.Optional("package_path", default="packages/matter_shelly_master_lights.yaml"): cv.string,
                vol.Optional("yaml_path", default="alexa.yaml"): cv.string,
                vol.Optional("semantic_policy_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_NATIVE_DISCOVERY_PREVIEW_SCHEMA = vol.Schema(
            {
                vol.Optional("yaml_path", default="alexa.yaml"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_NATIVE_READINESS_REPORT_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_NATIVE_DIRECTIVE_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_NATIVE_HANDLER_FIXTURES_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_NATIVE_DISPATCH_DRY_RUN_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional("state_report_path"): vol.All(str, str.strip, vol.Length(min=1)),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_NATIVE_STATE_REPORT_PREVIEW_SCHEMA = vol.Schema(
            {
                vol.Optional("report_path"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

AUDIT_ALEXA_TO_HA_SCHEMA = vol.Schema(
            {
                vol.Optional("domains", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("manufacturer", default=""): cv.string,
                vol.Optional("include_external", default=True): cv.boolean,
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_ROOM_SYNC_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("domains", default=list(DEFAULT_ROOM_SYNC_DOMAINS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("manufacturer", default=""): cv.string,
                vol.Optional("include_external", default=False): cv.boolean,
                vol.Optional("include_empty_groups", default=False): cv.boolean,
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_REPAIR_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("physical_changes"): vol.All(cv.ensure_list, [dict]),
                vol.Optional("domains", default=list(DEFAULT_ROOM_SYNC_DOMAINS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("manufacturer", default="Home Assistant"): cv.string,
                vol.Optional("include_snapshot", default=True): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

APPLY_REPAIR_PLAN_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("expected_source_hash"): cv.string,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("sections", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("max_actions", default=50): vol.Coerce(int),
                vol.Optional("allow_delete", default=False): cv.boolean,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_AUTOFIX_PLAN_SCHEMA = vol.Schema(
            {
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("include_delete_groups", default=False): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

APPLY_AUTOFIX_PLAN_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("include_manual_review", default=False): cv.boolean,
                vol.Optional("allow_delete_groups", default=False): cv.boolean,
                vol.Optional("max_actions", default=50): vol.Coerce(int),
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

ROLLBACK_APPLY_REPORT_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("sections", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("max_actions", default=50): vol.Coerce(int),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

RENAME_ENDPOINT_SCHEMA = vol.Schema(
            {
                **endpoint_selector,
                **execute_field,
                vol.Required("new_name"): cv.string,
                vol.Optional("expected_current_name"): cv.string,
            }
        )

RENAME_GROUP_SCHEMA = vol.Schema(
            {
                **group_selector,
                **execute_field,
                vol.Required("new_name"): cv.string,
                vol.Optional("expected_current_name"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

DELETE_GROUP_SCHEMA = vol.Schema(
            {
                **group_selector,
                **execute_field,
                vol.Optional("expected_current_name"): cv.string,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

ADD_ENDPOINT_TO_GROUP_SCHEMA = vol.Schema({**group_selector, **endpoint_selector, **execute_field})

REMOVE_ENDPOINT_FROM_GROUP_SCHEMA = vol.Schema({**group_selector, **endpoint_selector, **execute_field})

DELETE_ENDPOINT_SCHEMA = vol.Schema(
            {
                **endpoint_selector,
                **execute_field,
                vol.Optional("expected_current_name"): cv.string,
                vol.Optional("confirm", default=False): cv.boolean,
            }
        )

SYNC_ROOMS_FROM_HA_AREAS_SCHEMA = vol.Schema(
            {
                vol.Optional("domains", default=list(DEFAULT_ROOM_SYNC_DOMAINS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("manufacturer", default="Home Assistant"): cv.string,
                vol.Optional("remove_wrong_groups", default=False): cv.boolean,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("max_actions", default=50): vol.Coerce(int),
                **execute_field,
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

SUGGEST_HA_AREAS_FROM_ALEXA_SCHEMA = vol.Schema(
            {
                vol.Optional("domains", default=list(DEFAULT_ROOM_SYNC_DOMAINS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("manufacturer", default="Home Assistant"): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

APPLY_HA_AREA_SUGGESTIONS_SCHEMA = vol.Schema(
            {
                **execute_field,
                vol.Optional("confirm", default=False): cv.boolean,
                vol.Optional("plan_path"): cv.string,
                vol.Optional("report_path"): cv.string,
                vol.Optional("actions", default=["suggest_set_area"]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("max_actions", default=50): vol.Coerce(int),
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_VOICE_SURFACE_REPORT_SCHEMA = vol.Schema(
            {
                vol.Optional("domains", default=list(DEFAULT_VOICE_SURFACE_DOMAINS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("include_external", default=True): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_VOICE_COMMAND_REPORT_SCHEMA = vol.Schema(
            {
                vol.Optional("commands", default=list(DEFAULT_VOICE_COMMANDS)): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("rooms", default=[]): vol.All(cv.ensure_list, [cv.string]),
                vol.Optional("include_external", default=True): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_HOMELESS_TRIAGE_SCHEMA = vol.Schema(
            {
                vol.Optional("include_external", default=True): cv.boolean,
                vol.Optional(CONF_IGNORE_PATH): cv.string,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )

BUILD_RENAME_ADVISOR_SCHEMA = vol.Schema(
            {
                vol.Optional("manufacturer", default=""): cv.string,
                vol.Optional("include_external", default=False): cv.boolean,
                vol.Optional(CONF_OUTPUT_DIR): cv.string,
            }
        )
