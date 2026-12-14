# Support

This is an unreleased beta candidate. Support is best-effort, with no
guaranteed response time.

## Test scope

Use the [manual installation procedure](README.md#installation) on an isolated
Home Assistant instance with one authenticated Alexa Media Player (AMP)
account and administrator access. Start with [session and inventory checks](README.md#first-check).
The manual installation and a representative set of access checks passed
on Home Assistant OS 18.4 with Core 2026.12.2 and AMP 5.24.1. The checks
covered administrator, standard and anonymous requests to panel endpoints,
direct HA service access and rejection of missing queue previews.
The [service matrix](docs/MATRICE_SERVIZI_14A_IT.md#fase-14h) lists
local writes, verified recovery and all four live queue operations.
The first live queue test renamed an empty group on Alexa. ASM created and
deleted the group through separate services. The test used a manually supplied
proposal. The new form was tested through preview on an authenticated
instance and through execution with a synthetic catalog. If the name is
taken, choose another name. If the selection changed, refresh the group
list before preparing a new proposal.

The [device editor](docs/VERIFICA_PANNELLO_IT.md#fase-14g) generated
proposals for a virtual device on a live catalog. The test covered renaming,
adding, moving, removing from a room and restoring the original name.
The editor loads larger lists in pages of 250 from a single inventory.
If loading fails or another refresh replaces a page, use **Aggiorna elenco**
and check the selection again. **Solo nomi duplicati** counts devices with
shared names or aliases. If a choice is disabled, give the device a distinct
name in the Alexa app and refresh. See the [search guide](docs/VERIFICA_PANNELLO_IT.md#fase-14h).
If the destination cannot be
confirmed, keep the original membership. Refresh the inventory and inspect
both rooms before preparing any further changes. See the
[validation notes](docs/AI_HANDOFF.md) for the limits of these tests.

Review every proposed cloud or configuration change first. Follow the
individual action's `execute` and, where required, `confirm` settings.

If a request returns HTTP 400 for `expected_source_hash`, review the
current report and compare its SHA-256 with the value you sent. For room
sync, a nonempty `ignore_path` is rejected because this operation does
not apply exclusions. Review all proposed memberships before proceeding.

Private Amazon group discovery can fail. Check the latest inventory before
assuming that a requested change succeeded. Amazon can change the private
interfaces at any time.

## Outside the test scope

- Multiple AMP accounts, untested Amazon regions or Amazon account setup.
- Provisioning a Smart Home skill or configuring AWS.
- Partial installations, modified forks and installations still using a
  legacy domain. See the [migration guide](MIGRATION.md).
- Unattended changes or public exposure of Home Assistant and the ASM panel.

## Getting help

1. Read the [installation contract](docs/INSTALLATION_CONTRACT.md) for
   failure modes and recovery steps.
2. For ordinary bugs, search existing issues when the tracker is available.
   Use the issue template for a new report. Include Home Assistant, AMP and
   ASM versions, steps with synthetic data, the expected result and the
   actual result.
3. Review the [redaction checklist](SECURITY.md#redaction-checklist).
   Never attach raw reports, credentials or Alexa payloads.

Report security problems [privately](SECURITY.md#reporting-a-vulnerability).
