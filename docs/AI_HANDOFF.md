# Candidate status

**2026-12-12 · Tested on a separate Home Assistant instance.** No release or tag has been created.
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
and [panel command matrix](MATRICE_COMANDI_IT.md) for the separate synthetic
browser and backend review. No microphone, cloud adoption, actuator, or
end-to-end installation results are inferred from those runs.

The phase 14A run on Windows with Python 3.13 passed 898 tests with 8 skips
(844 integration cases and 62 repository cases). Seven require non-distributed
lab data or documents. One requires permission semantics unavailable on this
platform. Python compilation and the JavaScript syntax check passed.

The synthetic browser review covers nine views at both widths and checks
the catalog against all 59 user-facing services. The remaining service is for
configured light templates. The composite light wizard previews three YAML
fragments. Users still need to review and install the configuration.
Both Italian PDF editions match the reviewed guides.

## Verified in phases 11–13B

- Started from a clean HAOS 18.4 installation with Core 2026.12.2. Tested
  missing AMP, installed AMP 5.24.1 without an account and one authenticated
  account. Tested a manual install and a subsequent upgrade. All 51 packaged
  files on the test instance matched the locally built artifact.
- ASM-012. Compared administrator, standard and anonymous requests. The
  non-admin account could read diagnostic states, including aggregate counts,
  with only standard HA metadata. The detailed admin views remained restricted.
  Existing recorder history and backups were left intact.
- ASM-013. Disabling or removing the only entry without explicit YAML left
  no sidebar, services or diagnostic states. The shell and three handlers
  returned 404 to an administrator. Re-enabling and re-adding restored one
  panel, 60 services and the original 19 entity IDs without restarting Core.
- ASM-014/015. Switched to an empty report directory through the options
  flow. Confirmed a live session check before any repair plan, then a
  separate synthetic error with a zero count. Restored the original directory
  through the same flow. No manual reload was needed for any of the changes.
- A final read-only session check, inventory comparison and complete analysis
  succeeded. Optional YAML and bridge inputs were absent. Denied actions
  left reports unchanged. No writes to Alexa, voice commands or actuator tests
  were performed. YAML fallback and failed unload paths have synthetic coverage.

## Phase 14A · Service calls on the test instance

The [Italian service matrix](MATRICE_SERVIZI_14A_IT.md) covers the 60 services
on `caf3278` and all 252 form fields. The installed files matched the package.
The standard user received HTTP 401 on all 60 services. An unexpected field
was rejected in every schema. Admin calls produced 59 distinct JSON reports.
The internal controller emitted a failure event without a policy and again
with a synthetic binding and no registered Matter light. All 17 services
with an execution flag were called with execution disabled.

The second analysis completed 22 steps, with 13 optional steps unavailable
and zero errors. Separate fixtures exercised the optional paths. Two native
directives reached the simulation. No cloud changes or physical actions were
requested. The catalog structure, original report hashes and installed files
were unchanged. Temporary files, states and the binding were removed.

Start follow-up work with ASM-016 and ASM-017. Require explicit selections
and verify them against the source before preparing an approved plan.
Recheck existing panel and direct callers before changing behavior. ASM-018
through ASM-021 cover state-only inventory drift, controller diagnostics,
form requirements and cleanup input validation. All six remain open.

## Before distribution

1. Test the positive execution path for approved queue operations in a
   dedicated account. Only rejection paths were exercised on the live account.
   Simulations include expired tickets and changed cloud IDs.
2. Test generated light templates with the required scripts or compatible
   Matter hardware. Verify recovery from power loss and state readback.
3. Recheck ambiguous area plans, roomless and retired endpoints, Echo context,
   controller capabilities, helper prerequisites and private discovery failures.
   Label unsupported features explicitly. Never infer adoption from an accepted
   event, or physical action from a simulated voice request.
4. Check repository links against the eventual public
   location, run CI on the chosen revision and verify the actual distribution
   artifact. Validate HACS when a public repository is available.
