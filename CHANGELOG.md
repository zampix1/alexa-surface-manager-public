# Changelog

## 0.1.0-beta.2 · 2026-12-15

- Recheck Matter hue and saturation once if they still disagree after
  leaving white mode. The controller keeps the original verification
  deadline and sends no extra light command.
- Require a fresh readiness check after interrupted power recovery.
  When brightness is requested on startup, check both power and level
  before writing and resample a stale level once. Reject invalid brightness
  feedback and tighten the tolerance near minimum.
- Move synthetic tests and fixtures outside the integration directory.
  The Marketplace installs this whole directory, including 98 test files
  in the original beta tag. The new source layout and the manual ZIP now
  ship the same runtime files. The beta.1 tag and ZIP are unchanged.
- Update both Italian guides, including Marketplace upgrades and how to
  verify the light after power returns. The domain, service schemas and
  configuration entry are unchanged.

## 0.1.0-beta.1 · 2026-12-15

First public beta for manual installation. Use a single Alexa Media Player
account and review every proposed change.

### Composite lights and room safety

- Check the relay and bulb together after a command. Report partial
  shutdown if the bulb cannot be reached. Check the advertised modes
  and white temperature range before sending a Matter command.
- Warn about missing helper scripts. Verified templates use the bulb's
  temperature limits when available.
- Treat ambiguous room names and conflicting area corrections as unsafe.
  Regenerate previous repair plans and select the intended direction.
- Refresh the Italian guides and include local integration icons.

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

### Phase 14H large inventories and duplicate names

- Device and group editors can read more than 250 devices, groups or
  memberships. The panel checks each page against the same report revision
  before enabling edits. A partial response cannot authorize removal.
- Search all pages by name, alias, manufacturer, room or HA entity ID.
  Exact IDs take priority. Filter room choices and larger group lists.
- Review shared names and aliases with **Solo nomi duplicati**. Check
  the entity and room, rename one device and verify it after refresh.
  The panel disables choices that cannot identify a unique device.
- See the [test matrix](docs/MATRICE_SERVIZI_14A_IT.md#fase-14h) for
  separate synthetic inventories and live virtual-device checks.

### Phase 14G direct device management

- Added **Risolvi → Gestisci un dispositivo Alexa**. Search by name or
  room, see current assignments and prepare a rename, addition, move or
  removal. The panel verifies the result against a new inventory.
- Require a unique device, current group identities and matching memberships
  at preview and execution. Both rooms must contain the device before the
  removal step of a move. Existing HA service fields are unchanged.
- Verified the installed panel with a temporary virtual device and two
  temporary groups. The [matrix](docs/MATRICE_SERVIZI_14A_IT.md#fase-14g)
  documents the live checks, rejected requests and recovery.

### Phase 14F virtual device and room changes

- Verified endpoint renaming, addition and removal through the panel queue
  on Alexa. The queue confirmed the destination before removing the source.
  ASM removed both temporary groups and the restored virtual device.
  Three subsequent inventories matched the original catalog structure.
- Added offline coverage for the full cycle and for an accepted addition
  missing from the next inventory. The latter preserves the original
  membership. No changes to the installed component in this phase.

### Phase 14E group rename proposals

- Fixed ASM-026. Prepare a group rename in **Risolvi** and review the old
  and new names in the queue. Technical names can also produce a suggestion.
  The autofix planner retains mandatory manual review and blocks invalid
  proposals. Automatic application skips group renames.
- Recheck availability, group identity and inventory completeness. Verify
  the name on the same group after execution. The [test matrix](docs/MATRICE_SERVIZI_14A_IT.md#fase-14e)
  separates authenticated previews from simulated writes.

### Phase 14D live Alexa group test

- Created an empty group with a reviewed repair plan. Ran the panel queue
  preview and execution against Alexa, verified the new name on the same
  group and deleted it with a separate confirmation. Two inventories
  matched the original catalog. Updated the [matrix](docs/MATRICE_SERVIZI_14A_IT.md#fase-14d).
- Recorded ASM-026. The rename required a manual proposal and the planner
  marked it as unsupported even though the queue succeeded. No runtime
  changes in this phase.

### Phase 14C writes and recovery

- ASM-022. A mismatched source hash for YAML, policy or repair plans and a
  nonempty `ignore_path` on room sync now produce HTTP 400. The panel
  forwards explicit hashes on those three previews. Validation and parsing
  use the same bytes, including ordinary repair plans.
- ASM-023. Each change to an existing protected file creates a unique
  backup. ASM verifies the original bytes, including CRLF line endings.
  Recovery from these backups remains manual.
- ASM-024. Rollback of an entity area assigned by the suggestions service
  checks the recorded target, area and inherited device state. It skips
  stale or incomplete evidence and verifies the restored state.
- ASM-025. Physical plans now read the iterable device registry exposed by
  Core 2026.12.2. Invalid or repeated device IDs stop the plan.
- Repeated the [service matrix](docs/MATRICE_SERVIZI_14A_IT.md) on a
  separate installation. Exercised local writes and recovery there.
  Tested the four queued mutations and two reverse renames offline.

### Phase 14B service fixes

- ASM-016 and ASM-017 require explicit, nonempty selections for policy and
  YAML approvals. Each selection must match its source. A single foreign,
  altered, ambiguous or blocked item rejects the batch. Review saved direct
  callers and regenerate old approval plans before applying them.
- ASM-018 separates group power and device counts from structural changes.
  Swapping a child group is detected even if the group count stays the same.
- ASM-019 reports missing light configuration and unregistered Matter lights
  as actionable validation errors before sending a command.
- ASM-020 aligns the HA form requirements for YAML actions, policy entries
  and deletion previews. Execution still requires the current name.
- ASM-021 rejects incompatible input to the YAML cleanup planner. A valid
  plan with no actions remains a valid result.
- Updated the [test matrix](docs/MATRICE_SERVIZI_14A_IT.md) and Italian
  reference after testing the new package on a separate Home Assistant instance.

### Phase 14A service review

- Documented direct calls to all 60 registered services, including rejection
  for a standard user and for unexpected fields. The [matrix](docs/MATRICE_SERVIZI_14A_IT.md)
  records 59 verified reports and one blocked internal light controller.
- Updated the Italian service reference and its PDF with explicit policy
  selection and YAML review guidance. Added a test matching matrix rows and
  form fields to the service catalog.
- Recorded six findings for phase 14B. Phase 14A excluded cloud writes
  and physical control.

### Before testing

Use a single authenticated Alexa Media Player account. Group discovery can fail. Read the [known limits](README.md#limits-of-this-candidate)
and [support scope](SUPPORT.md) before making changes.
