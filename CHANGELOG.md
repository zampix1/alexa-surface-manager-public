# Changelog

## Unreleased

The first beta candidate uses manifest version `0.1.0-beta.1`. No release
has been published.

### Included

- Home Assistant configuration flow, administrator panel and local reports.
- Alexa Media Player session checks, device inventory, snapshot comparisons
  and voice-target analysis.
- Room and group comparisons, reviewed membership edits, optional YAML
  exposure plans and device policies.
- Discovery previews and optional targeted adoption through a configured
  Home Assistant Smart Home skill.
- A catalog of 60 services, including an internal controller for explicitly
  configured Matter light and power relay pairs.

### Reviewed actions and optional inputs

- Bound the four executable panel operations to fresh previews. Added
  active-admin checks for user service calls and unique AMP selection.
- Correlated reports to individual requests and distinguished simulated,
  blocked, failed, skipped, partial and unverified outcomes.
- Kept room and inventory summaries available without optional Alexa YAML.
  Reviewed service form fields and validated the native state report input.

### Guided panel and documentation

- Linked proposals to their target and queue. Open the appropriate input
  form when a skill ID, selection or report is required.
- Consolidated navigation and removed repeated counters from the mobile
  header. The catalog distinguishes actions from informational cards.
- Added a relay and bulb wizard with capability selection, script and
  Matter modes, and separate previews for the light, semantic relationship
  and Alexa exposure. Installation remains manual.
- Updated the Italian guides and reviewed both PDF editions. Recorded the
  synthetic browser checks separately from the original audit.

### Diagnostic privacy and lifecycle

- ASM-012 removes report paths, output directories and detailed attributes
  from entity states. Administrators retain the report details in the panel.
- ASM-013 removes services and the sidebar when no active configuration remains.
  Retained routes return HTTP 404 until setup runs again. Explicit YAML can
  resume when a config entry is removed. Existing reports are preserved.
- ASM-014 derives each diagnostic state from its own source. Session status
  can show success or failure before a repair plan exists.
- ASM-015 reloads changed options and invalidates previews from the old client.
- Verified a clean manual installation and a subsequent upgrade on a separate
  Home Assistant instance. Tested role checks, read-only inventory, removal,
  immediate reinstallation and automatic option changes.

### Before testing

Use a single authenticated Alexa Media Player account. Group discovery can fail. Read the [known limits](README.md#limits-of-this-candidate)
and [support scope](SUPPORT.md) before making changes.
