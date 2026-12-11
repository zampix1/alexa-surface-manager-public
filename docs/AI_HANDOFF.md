# Candidate status

**2026-12-11 · Local preparation only.** No release or tag has been created.
The intended prerelease version is `0.1.0-beta.1`. A version in the manifest
does not establish publication, a live installation or compatibility with HACS.

## What this tree contains

- Public source, synthetic tests, CI definitions, build tooling and documentation.
  Installation data, private operations logs and credentials are excluded.
- Independent initial Git tree. Import no prior Git objects, tags, references,
  configuration, CI artifacts or operational reports into this repository.
- The semantic model now checks only the shared Matter/Shelly package by
  default. Users with other wrappers should supply the complete list through
  `package_paths`. The domain, entity identities and 60 service names remain
  unchanged. No production instance was updated.
- Public tests scan portable indicators, including the scanner source. Reviewed
  PDFs are pinned by digest. Inspect rendered text, annotations, action targets,
  metadata and embedded files before approving another PDF. Keep any local
  denylist outside the repository. Review all new content before sharing.

## Validation boundary

The integration suite runs against stubs. The repository suite covers
portability, privacy and deterministic packaging. Check the [panel review](VERIFICA_PANNELLO_IT.md)
and [service matrix](MATRICE_COMANDI_IT.md) for the separate synthetic
browser and backend review. No microphone, cloud adoption, actuator, or
end-to-end installation results are inferred from those runs.

The phases 4–10 run on Windows with Python 3.13 passed 879 tests with 8 skips
(826 integration cases and 61 repository cases). Seven require non-distributed
lab data or documents. One requires permission semantics unavailable on this
platform. Python compilation and the JavaScript syntax check passed.

The synthetic browser review covers nine views at both widths and checks
the catalog against all 59 user-facing services. The remaining service is for
configured light templates. The composite light wizard previews three YAML
fragments. Users still need to review and install the configuration.
Both Italian PDF editions match the reviewed guides.

## Before distribution

1. Recheck the new admin, account, plan, report and preview checks on
   isolated HA. Simulations include expired tickets and changed cloud IDs.
2. Verify the four queue operations and the guided navigation with real
   HA contexts on an isolated instance. Test generated light templates
   with appropriate scripts or a compatible Matter device.
3. Validate a clean installation on a second HA instance (P0-1). Check
   missing and authenticated Alexa Media Player, configuration, the panel,
   service registration, basic reports, reload and removal. Start with one
   account, without optional skill metadata or YAML files.
4. Recheck ambiguous area plans, roomless and retired endpoints, Echo context,
   controller capabilities, helper prerequisites and private discovery failures.
   Label unsupported features explicitly. Never infer adoption from an accepted
   event, or physical action from a simulated voice request.
5. Check repository links against the eventual public
   location, run CI on the chosen revision and verify the actual distribution
   artifact. Validate HACS when a public repository is available.
