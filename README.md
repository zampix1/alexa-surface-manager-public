# Alexa Surface Manager

Alexa Surface Manager (ASM) lets a Home Assistant administrator compare
Alexa's device and room inventory with Home Assistant. Use it to investigate
duplicate device names, missing room assignments and differences between
what Home Assistant exposes and what Alexa has actually added.

[**Beta 0.1.0-beta.2**](https://github.com/zampix1/alexa-surface-manager/releases/tag/0.1.0-beta.2) · [Guida in italiano](docs/USO_QUOTIDIANO_IT.md) · [Project history](HISTORY.md)

ASM began on **4 July 2026** as a way to check why an Echo might control
the wrong light. The first public beta followed on **15 December 2026**.

## Moving a light between Alexa rooms

In this example, a lamp has moved from the study (*Studio*) to the library
(*Biblioteca*). The screenshots show the Italian panel with a simulated
inventory. Choosing **Prepara la modifica** prepares the move for review.

![Device editor with Lampada Studio selected and Biblioteca as the destination](docs/screenshots/room-move.png)

**Anteprima coda** shows two actions for one move. After confirmation,
ASM adds the lamp to the library and checks that Alexa lists it there
before removing it from the study. Its Home Assistant area stays the same.

![Queue preview for the same lamp with both actions ready for confirmation](docs/screenshots/room-review.png)

## Getting started

**Upgrading from beta.1?** Back up Home Assistant and use your existing
installation method. In Marketplace, include prereleases, refresh the
repository and select **Update** for `0.1.0-beta.2`. Restart Home Assistant
and check the installed version. Keep your existing integration entry.
See the [changelog](CHANGELOG.md) for fixes to brightness and color
verification on Matter lights with switched power.

The manual ZIP and the built-in Marketplace were tested on a separate
Home Assistant OS 18.4 instance with Core 2026.12.2 and Alexa Media
Player 5.24.1. Use one account. On a test instance missing your real
Home Assistant entities, review
the inventory only. Reconciliation proposals could affect the shared account.

**Start with read-only analysis.** The panel keeps selection references only.
Queue execution requires a fresh proposal and a matching preview. We created
an empty Alexa group, renamed it through the queue from a manually prepared
proposal and deleted it through ASM. Two fresh inventories matched the
original catalog. On a temporary virtual device we also verified the other
three [queue operations on Alexa](docs/MATRICE_SERVIZI_14A_IT.md#fase-14f).
ASM renamed it, added it to one room, moved it to another and removed it
from that room. We restored the name and removed all test objects.
We also verified file writes, backup recovery, floor assignment and entity
area rollback on the separate Home Assistant instance.

**Manage a device.** Choose **Risolvi → Gestisci un dispositivo Alexa**.
Refresh the list, search by device or room, then choose rename, add, move
or remove. **Prepara la modifica** opens a review of just that change.
Check the names and both rooms before confirming. A move adds the destination
and verifies membership before dropping the source. Removing from a room
keeps the device on Alexa. Home Assistant areas and entity IDs stay unchanged.
Search across the entire inventory by name, alias, room, manufacturer or
HA entity ID. Results appear 50 at a time. **Solo nomi duplicati** shows
devices that share a name or alias. Check the entity and room, then rename
one device at a time. Ambiguous choices are disabled. See the
[device walkthrough](docs/VERIFICA_PANNELLO_IT.md#fase-14h).

**Rename an Alexa group.** Choose **Risolvi → Rinomina un gruppo Alexa**.
Select the group, enter the new name and choose **Prepara la rinomina**.
Review both names and run **Anteprima coda** before confirming. The panel
checks the group identity again after execution. If verification fails,
refresh the inventory before retrying. The [panel walkthrough](docs/VERIFICA_PANNELLO_IT.md#fase-14e)
covers this flow and its test scope.

**Upgrading direct service calls.** Regenerate the source reports and review
the selection before applying changes. `build_approved_policy_plan` requires
one or more entries suggested by the policy editor. `build_approved_yaml_plan`
requires each selected service and its full data to match a single proposal.
Both reject empty or mismatched selections. The separate `apply_alexa_yaml_plan`
uses the plan's safe actions when its filter is empty or omitted. Keep
execution disabled while reviewing the diff. See the [60-service test
matrix](docs/MATRICE_SERVIZI_14A_IT.md) for examples and verification limits.

**Recovery.** Save the reviewed report and its SHA-256. A mismatch on
`apply_alexa_yaml_plan`, `apply_policy` or `apply_repair_plan` returns HTTP
400. Review the current source before retrying. The hash identifies the
report. Check the target file separately. For an existing file, restore
the exact backup recorded in `backup_path` manually. For an entity assigned
by `apply_ha_area_suggestions`, preview `rollback_apply_report` on the
successful execution report. A stale assignment is skipped.

## Before installing

- **Amazon access.** ASM reuses the authenticated session of Alexa Media Player
  (AMP) for queries and explicitly requested changes. It has no separate Amazon
  login. It reads AMP session material without updating AMP's session files.
  Private Amazon interfaces may change without warning. Review the terms
  applicable to your account before testing.
- **Access control.** Data, actions and user-initiated services require an
  active administrator. The iframe can load its static HTML anonymously.
  Trusted internal HA contexts can still run automations. Users with access
  to diagnostic entities can see their counts and status. Detailed report
  attributes and file paths are excluded from those states. See the
  [installation contract](docs/INSTALLATION_CONTRACT.md#6-lifecycle-contract).
  Public exposure of Home Assistant or the panel is unsupported.
- **Backups.** Back up Home Assistant before installation and before changing
  configuration. Preserve policy files and reports separately. Restoring a
  local backup cannot undo changes to the Alexa account, including discovery,
  device deletion or changes to group membership.
- **Privacy.** Reports contain sensitive device names, rooms, identifiers and
  account metadata. Keep reports local. Read the [redaction guidance](SECURITY.md)
  before sharing any logs, screenshots or diagnostics.

## Installation

The test path uses Home Assistant with config entries and custom panels,
an administrator account and a working AMP session. A minimum Home Assistant
version has yet to be verified. No custom skill, `alexa.yaml` or policy file
is required for inventory or room analysis.

1. Install **Alexa Media Player** (`alexa_media`) and verify that it can
   access the intended account. Use exactly one configured AMP account.
2. Download [the beta ZIP](https://github.com/zampix1/alexa-surface-manager/releases/download/0.1.0-beta.2/alexa_surface_manager-0.1.0-beta.2.zip).
   Extract it and copy `custom_components/alexa_surface_manager/` into
   `<config>/custom_components/`. Keep a single `custom_components` level.
   Restart Home Assistant.
3. Open **Settings → Devices & services → Add integration** and select
   **Alexa Surface Manager**.
4. Keep the optional settings at their defaults for the first check. Open
   the **Alexa Surface Manager** sidebar panel as an administrator.

The integration supports one config entry. Configuration and setup alone do
not contact Alexa or modify its inventory. See the [installation contract](docs/INSTALLATION_CONTRACT.md)
for prerequisites, recovery and lifecycle details. If upgrading from a legacy
domain, follow the [manual migration guide](MIGRATION.md) first.

### Marketplace (HACS)

Starting with Home Assistant 2026.11, [HACS is the built-in Marketplace](https://www.hacs.xyz/docs/marketplace/).
Use these steps in place of copying the ZIP. Keep one installation method.

1. Back up Home Assistant and install Alexa Media Player as described above.
2. In **Settings → Marketplace → Add from link**, paste
   `https://github.com/zampix1/alexa-surface-manager`.
   [Connect GitHub](https://www.home-assistant.io/integrations/marketplace/#connecting-github)
   when prompted. Select **Integration** if asked.
3. Open **Alexa Surface Manager**. Select the prerelease `0.1.0-beta.2`
   explicitly. Use **Install another version** if the default is a short
   commit ID. That short ID identifies the development branch head.
4. Install, restart Home Assistant if requested and add the integration
   under **Devices & services**. Keep prereleases enabled for beta updates.
   Choose **Settings → Updates** for subsequent updates.

For version checks, rollback and the scope of the test, see the
[installation contract](docs/INSTALLATION_CONTRACT.md#marketplace).
The standalone HACS integration on earlier Core versions remains untested.

## First check

In **Developer tools → Actions**, run these actions in order with the default
settings. Both query Alexa and write local reports without changing Alexa.

1. `alexa_surface_manager.check_alexa_session` checks the AMP session.
   If authorization fails, sign in again through AMP before continuing.
2. `alexa_surface_manager.refresh_inventory` reads endpoints, groups and
   memberships. Check for query errors or incomplete results before
   interpreting a missing device as a configuration problem.

Start with one room. Compare its Echo, lights and covers with the devices
listed in Home Assistant. A matching inventory shows how devices are grouped.
Only an observed command can establish how Alexa interpreted a spoken request.

## What you can investigate

| Question | Where to start |
| --- | --- |
| Why does Alexa ask which device I mean? | Review duplicate names, voice targets and rename suggestions. |
| Is the device in the correct room? | Compare Home Assistant areas with Alexa groups and review proposed membership changes. |
| Did a device appear after discovery? | Refresh the inventory and compare snapshots. |
| Which entities does my skill expose? | Audit an existing AASKA/HAASKA-style `alexa.yaml` and preview the proposed edits. |
| Which findings should I ignore or group together? | Preview the ignore and semantic-device policies before writing files. |
| What would a native bridge send? | Inspect discovery and directive previews without dispatching commands. |

## Reviewing changes

1. Run a dry run with `execute: false` where available. Review the exact
   targets, changes and backup options. Stop if a target is ambiguous.
2. For approved changes, follow the selected action's schema. Direct renames
   and membership changes take `execute: true`. Deletions also require
   `confirm: true`. For a panel rename or a room membership edit, run
   **Anteprima coda** and review each action. Within five minutes type
   `EXECUTE` and confirm the list. A reload requires new previews.
3. Read back the affected state. If the result is uncertain, check a fresh
   inventory before taking any further action. Avoid automatic retries.
   Recovery varies by action. Some file edits provide a local `.bak`,
   while cloud deletions and report pruning have no automatic rollback.

## Limits of this candidate

- **Discovery.** Group discovery through the private Amazon API can fail.
  A separate, optional path uses a configured Home Assistant Smart Home
  skill to send a targeted `AddOrUpdateReport` event for one eligible entity.
  Event acceptance alone does not establish that the device appeared in
  Alexa's inventory.
- **Room plans.** Ambiguous area names, retired devices and missing room
  assignments can affect suggestions. Check each target before applying
  changes. Avoid unattended bulk changes.
- **Account selection.** Use one enabled AMP account and leave `account`
  empty. An explicit selector must match one full email address, ignoring
  case. Missing, disabled or ambiguous selections stop the operation.
  Multi-account use remains untested end to end.
- **Composite lights.** In **Strumenti avanzati**, search for **Crea una luce
  composta** to pair a relay with a smart bulb. Review the three YAML
  fragments before installing them manually. Choose the script or Matter
  mode according to your setup.
- **Compatibility.** Untested regions, new Amazon account onboarding and
  custom skill provisioning are outside the beta scope. See the
  [current validation notes](docs/AI_HANDOFF.md) and [support scope](SUPPORT.md).

## Settings and removal

Use **Configure** to change the optional `output_dir` for reports (default
`alexa_surface_manager` under `<config>`) or `room_name_map` (a JSON
object mapping Home Assistant area names to Alexa room names).

Saving changes automatically reloads the entry. Review proposals again
after a reload. Each diagnostic sensor becomes available when its own
report supplies a valid value. A session check works before the first
repair plan.

Removing or disabling the last active configuration immediately removes
the sidebar and services. The retained routes return HTTP 404 to an
administrator until setup runs again. Explicit legacy YAML can keep ASM
active. Remove the YAML declaration as well for a full uninstall.

Remove the integration under **Settings → Devices & services**, remove
`<config>/custom_components/alexa_surface_manager/` and restart Home Assistant.
Reports and policies remain in the configured output directory. Review them
before manual cleanup. Removing ASM leaves Alexa's inventory and your
`alexa.yaml` in place.

## Documentation

The Italian user manual and service reference cover
the revised panel. The catalog has 61 cards for 59 distinct services. Some
services have more than one preset. The remaining service is the internal
controller used by light templates.

- [Guida rapida in italiano](docs/USO_QUOTIDIANO_IT.md)
- [Manuale utente](docs/MANUALE_UTENTE_IT.md) · [PDF](docs/pdf/Manuale_Utente_Alexa_Surface_Manager_IT.pdf)
- [Riferimento servizi](docs/RIFERIMENTO_SERVIZI_IT.md) · [PDF](docs/pdf/Riferimento_Servizi_Alexa_Surface_Manager_IT.pdf)
- [Collaudo dei 60 servizi su Home Assistant](docs/MATRICE_SERVIZI_14A_IT.md)
- [Contributing and local checks](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
- [Security](SECURITY.md) · [Support](SUPPORT.md) · [Apache 2.0 license](LICENSE)
