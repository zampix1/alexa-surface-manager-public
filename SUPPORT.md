# Support

This is an unreleased beta candidate. Support is best-effort, with no
guaranteed response time.

## Test scope

Use the [manual installation procedure](README.md#installation) on an isolated
Home Assistant instance with one authenticated Alexa Media Player (AMP)
account and administrator access. Start with [session and inventory checks](README.md#first-check).
Clean-install validation on a second instance (P0-1) is still pending.

The panel checks administrator access. Permissions for direct service calls
still need validation. Keep access restricted to trusted administrators.
Review every proposed cloud or configuration change first. Follow the
individual action's `execute` and, where required, `confirm` settings.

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
