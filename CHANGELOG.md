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

### Before testing

Use a single authenticated Alexa Media Player account. Clean-install testing
on a second Home Assistant instance and non-admin service permission checks
are pending. Group discovery can fail. Read the [known limits](README.md#limits-of-this-candidate)
and [support scope](SUPPORT.md) before making changes.
