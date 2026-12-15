# Changelog

## 0.1.0-beta.2

- Check power and brightness together on Matter reconnection. Recheck
  stale startup brightness or RGB/HS feedback without repeating the command.
- Preserve the startup check when another command interrupts recovery.
  Reject invalid brightness levels and tighten the tolerance near minimum.
- Keep synthetic tests outside the directory installed by Marketplace.
  Existing configuration entries and all 60 service schemas are unchanged.

## 0.1.0-beta.1

- Search paged device and room inventories, identify shared names and
  review one device change at a time. Verify both memberships before removing
  the old assignment in a move.
- Check power, brightness, color and temperature feedback before reporting
  success. Surface missing helper scripts in the standard template plan.
- Protect ambiguous room assignments and include local brand icons.

### Diagnostic privacy and lifecycle

- Remove report paths and detailed attributes from all diagnostic entities.
  Evaluate each state against its source report, including before the first
  repair plan.
- Apply options via a config entry reload and expire old previews. Detach
  services and the sidebar and disable the retained HTTP routes when no
  active configuration remains. Preserve explicit YAML and local reports.

### Verified Matter master control

- Add one guarded runtime service, `control_master_light`, bringing the catalog
  to 60 services while preserving the original 59 tools and their panel routes.
- Require an exact semantic-policy binding and execute/confirm; resolve the
  registered Matter node and endpoint internally before any device command.
- Check a fresh device read after restoring power, serialize pair commands,
  and prevent superseded work from issuing later actions. Never retry writes.
- Refresh only relevant attributes when color/brightness feedback disagrees,
  publishing a complete real snapshot through the HA Matter model. Verify on
  and off outcomes, including an explicit power-only-off warning on bulb failure.
- Allow bounded HA state publication after a fresh read before declaring an
  ON, color or brightness mismatch; retain true failures and supersession.
- Add opt-in `verified_matter` package generation. Existing helper-based master
  generation remains the default; unsupported feature platforms are blocked.

First public beta. Use a single Alexa Media Player account.

For migration instructions, see the repository-level `MIGRATION.md`.
The semantic model checks the shared Matter/Shelly package by default.
Include any additional sources explicitly in `package_paths`.

### Fixed

- Resolve voice diagnostics exclude native bridge implementation work, fixture
  rows and duplicate summaries. Theoretical commands are marked as simulations;
  discovery history has its own explanation and opens the matching report.
- Recalculate discovery outcome from saved reports without starting a discovery
  or presenting a historical failed attempt as a device incompatibility.
- Voice analysis uses explicit HA group membership, including saved group
  options when state attributes are absent, and distinguishes covered members
  from unavailable or unknown targets.
- Reject invalid provided selectors before inventory I/O or mutations, including
  requests with `allow_multiple`. Valid explicit selectors keep their identity.
- Preserve old room memberships until the intended target membership is freshly
  observed. Failed or uncertain adds and inventory failures block dependent
  removals; reports use sanitized exception types.
- Remove nine automatic ignore-policy form overrides; omitted policy paths use
  the integration's configured data directory.
- The panel refreshes the complete analysis and checks operation results instead
  of presenting HTTP completion alone as success.

### Changed

- The overview guides one device/problem at a time with effects, prerequisites,
  dated functional evidence and preview before confirmation. Advanced service
  tools stay in their dedicated view; report totals are not device-failure totals.
- See `docs/USO_QUOTIDIANO_IT.md` for the updated workflow and verification limits.

### Previously fixed

- Default ignore and semantic policy paths follow the integration's configured
  data directory, independently of per-service report-directory overrides.
  Explicit policy paths, configuration-directory containment and confirmation
  gates are preserved; new installations still use `alexa_surface_manager`.
