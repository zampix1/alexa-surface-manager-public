# Beta validation record

**2026-12-15 · Beta `0.1.0-beta.2`.** See the
[releases page](https://github.com/zampix1/alexa-surface-manager/releases)
for published files. Manual installation and the built-in Marketplace
were tested separately. Beta.2 includes the Marketplace layout fix
and the verified Matter controller changes described in phases 18A and 18B.

The [project history](../HISTORY.md) distinguishes the original prototype
from the independent public Git history. The canonical repository is
[`zampix1/alexa-surface-manager`](https://github.com/zampix1/alexa-surface-manager).
Its GitHub repository ID, public tags and integration domain are unchanged.
Use the canonical URL in new documentation and release metadata. Keep the
former public URL available for clients following redirects.

## What this tree contains

- Public source, synthetic tests, CI definitions, build tooling and documentation.
  Installation data, private operations logs and credentials are excluded.
- Independent initial Git tree. Import no prior Git objects, tags, references,
  configuration, CI artifacts or operational reports into this repository.
- The semantic model now checks only the shared Matter/Shelly package by
  default. Users with other wrappers should supply the complete list through
  `package_paths`. The domain, entity identities and 60 service names remain
  unchanged. The separate physical trial updated only the light controller.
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

The beta.1 run on Windows with Python 3.13 passed 1,001 tests with 8 skips
(945 integration cases and 64 repository cases). Seven require non-distributed
lab data or documents. One requires permission semantics unavailable on this
platform. Python compilation and the JavaScript syntax check passed.

The synthetic browser review covers nine views at both widths and checks
the catalog against all 59 user-facing services. The remaining service is for
configured light templates. The composite light wizard previews three YAML
fragments. Users still need to review and install the configuration.
Both reviewed PDF editions include the device editor and the latest safety checks.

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

## Phase 14B · Fixes and installed regression tests

Rebuilt the candidate and upgraded the same test instance. Verified all 51
files, the 19 diagnostic entity IDs, the 60 services and the required flags
for all 252 form fields. Repeated the 60 calls and rejected both unexpected
fields and non-admin requests. The [matrix](MATRICE_SERVIZI_14A_IT.md#rilievi)
records the six fixes and how to reproduce them.

- ASM-016/017. The approval services require nonempty, explicit selections
  from the named source. Partial matches, duplicates and mixed batches fail
  as a unit. Regenerate plans created before this change. The optional
  filter on `apply_alexa_yaml_plan` still defaults to the plan's safe actions.
- ASM-018. Power-only changes, including in detailed legacy diffs, produce
  no structural drift. Replacing a child at constant count still raises it.
- ASM-019/020. The light controller returned HTTP 400 with a specific
  message for missing policy and for a non-Matter entity. Phase 18B later
  covered successful previews and commands on registered Matter bulbs.
  Form requirements agree with registered schemas.
- ASM-021. The cleanup planner rejected the audit and accepted its derived
  plan. An empty plan with a valid structure has a separate local test.

The test instance still lacks the default inputs for 13 optional steps.
The second analysis completed 22 steps without errors. Explicit fixtures
exercised the other paths. No cloud writes or physical tests were performed.

## Phase 14C · Writes and recovery

The [service matrix](MATRICE_SERVIZI_14A_IT.md#fase-14c) includes a repeat
of all 60 calls after the last registry fix. Checked the 51 installed files,
252 fields, permission denials, invalid fields, 59 report digests and
controller event. The standard test account was disabled again.

- ASM-022. REST and panel requests returned HTTP 400 for bad source hashes
  on 20, 38 and 58 and unsupported exclusions on 48. Both ordinary and
  physical repair plans were checked. The three readers parse the same
  bytes they hash.
- ASM-023. Changed three existing synthetic files through 16, 20 and 58.
  Verified the preview, missing confirmation, approved result, repeat with
  no change and manual recovery of each exact CRLF original. Pruned one
  disposable report with 07 and retained the newest.
- ASM-024. Applied an entity area with 50. Verified through the registry,
  restored it with 41 and rejected replay. Both the explicit override
  and inherited device state matter when validating the inverse operation.
- ASM-025. A real plan failed on the iterable device view in Core 2026.12.2.
  After the fix, 37 and 38 created a test floor and assigned one temporary
  area. A fresh plan skipped the existing assignment. Removed the temporary
  area and floor using HA registries and compared the full lists.
- On the authenticated test instance the panel API issued four distinct
  preview tokens for synthetic proposals against the current catalog. Each
  report matched its revision and one target. A changed plan returned 409.
  Verified that the original output directory was restored in memory and on
  disk. No live Alexa writes were requested.
- In an isolated process running the installed code with a fake cloud
  transport, verified all four queued changes, six rejected replays,
  changed proposal and target, and two reverse renames via 41. The
  real queue action reports and the reversible repair report have
  different formats. Keep these tests separate.

## Phase 14D · One live group rename

The [targeted retest](MATRICE_SERVIZI_14A_IT.md#fase-14d) used the same
51 installed files as 14C. Services 01 and 02 checked the inventory and
session. Services 37 and 38 planned, previewed and created one empty Alexa
group. A single operator-supplied proposal in an isolated report directory
went through 39. The panel JavaScript ran under Node.js with simulated UI
controls and the live panel API. Its normal queue checked the preview
and confirmed execution of 43. A new inventory verified the same masked
identifier, the requested name and no members or nested groups.

After another preview, 44 deleted only that empty group and returned the
expected identifier. Two new inventories matched the original endpoint
and group identities, names, memberships and hierarchy. Restored panel
options, removed test files and checked the original reports and installed
files by digest. No device commands or voice tests were involved.

## Phase 14E · ASM-026 fixed

The [group rename form](VERIFICA_PANNELLO_IT.md#fase-14e) sends the selected
group name, masked identity and proposed name to the panel action route.
The advisor reads the inventory again and creates a manual proposal. Review
uses the original queue, plan revision and single-use preview. Keep this
input scoped to the advisor request. The 60 service schemas are unchanged.
The separate autofix planner marks a valid group rename for manual review.
Automatic application skips it. Invalid or revoked proposals are blocked.

Verified the installed package against 51 hashes, checked the HA configuration
and rechecked 60 registered services and 19 diagnostics. Ran the installed
panel buttons with authenticated AMP through preview, checked the report
revision, cleared the queue and observed HTTP 409 for a name collision.
The original inventory structure, reports and options were preserved.
The 14E test made no Alexa writes. Chrome tests at 1366 and 380 pixels
used simulated cloud data with real panel handlers. Verified cancellation,
one confirmed rename per run, readback by identity and empty queue on reload.
The [matrix](MATRICE_SERVIZI_14A_IT.md#fase-14e) records these boundaries.

## Phase 14F · Virtual device on Alexa

The [targeted run](MATRICE_SERVIZI_14A_IT.md#fase-14f) used the same 51
installed files as 14E. An existing Smart Home skill published a single
in-memory virtual switch with a targeted event. The separate test instance
observed it through AMP. Account-wide discovery and the built-in adoption
workflow remain untested. No physical commands were issued.

The panel JavaScript ran in Node with simulated controls and live API calls.
Operator proposals went through 39. The queue executed six reviewed writes
across 42, 45 and 46. Selecting removal first still resulted in addition,
an inventory read confirming both memberships, then removal. Independent
reads confirmed the destination alone, later no membership and finally the
original name. The offline regression also covers a missing destination.

After separate previews and confirmations, 44 deleted both empty groups
and 47 removed the test endpoint. Three distinct inventories matched the
original identities, names, memberships and hierarchy. Verify report files
and revisions when correlating events from both the panel and direct calls.
We restored panel options, removed temporary files and checked the original
reports, installed files, services and diagnostics. All four queue operation
types now have live coverage across 14D and 14F.

## Phase 14G · Direct device management

The [installed panel](VERIFICA_PANNELLO_IT.md#fase-14g) prepares one
operation at a time. The panel-only `device_change` request belongs to
the rename advisor or room membership editor. The generated report
contains the masked selection. Preview and execution reconstruct the
permitted action from fresh inventory and retain the original account,
user, revision and target checks. The REMOVE step of a move requires both
memberships. An isolated removal has different semantics.

We checked 51 installed hashes, 60 schemas, 252 fields and 19 diagnostics
on the test instance. The [live cycle](MATRICE_SERVIZI_14A_IT.md#fase-14g)
used Chrome with a restricted transport to the installed panel and real
API. It covered cancellation, rename, add, move, remove, restore, readback
and reload. An earlier interrupted test run required a separate verified
name restoration. Five invalid proposals returned HTTP 409. Three final
inventories matched the original catalog structure. The original options
and reports were preserved. No hardware commands or microphone tests.

Synthetic Chrome runs at 1366 and 380 pixels also covered conflicts after
preview and missing destination membership. Automated regression tests
cover the panel, backend request guards and readback. In 14G the editor
required complete lists within the initial response.

## Phase 14H · Inventory pages and duplicate names

The administrator-only `panel-data` endpoint supports zero-based
`inventory_page` with `file` and `revision`. Ordinary report sections
remain capped. Each compact page is derived from the latest complete
inventory and exposes only the fields needed for identification and
membership checks. The browser checks the page sequence, report identity,
list lengths, unique masks, membership pairs and group totals. Echo members
may be absent from the smart-home device list. The editor and queue use
the complete inventory. Search and paging through results are local.

Names and aliases are grouped for review independently of exact write
selectors. An exact HA entity ID takes precedence in search. Devices that
cannot be selected uniquely stay disabled. Renames still require the
existing preview and confirmation. No automatic merges or deletions.

The [installed test](MATRICE_SERVIZI_14A_IT.md#fase-14h) used a synthetic
inventory of 604 devices, 525 groups and 523 memberships. Chrome read three
API pages, traversed 13 result pages and checked two actionable and two
blocked homonyms. A separate 608-device simulation covered edits, stale
pages and rejected writes at both widths. These large catalogs were synthetic.

The authenticated catalog fit one API page and spanned multiple result
pages. Chrome used the installed editor through a restricted transport.
We checked navigation, filters, cancellation, five confirmations, six
previewed writes, intermediate membership, final readbacks and reload.
Five invalid proposals returned HTTP 409. The two empty groups and the
virtual device were removed. Three subsequent inventories matched the
original structure. We verified the original reports, options, 51 runtime
files, 19 diagnostics and the schemas for 60 services with 252 fields.
No existing device was edited or actuated. No voice commands were tested.

## Phases 14I, 14L, 15 and 16

See the [beta matrix](MATRICE_SERVIZI_14A_IT.md#beta-1) and the
[browser checks](VERIFICA_PANNELLO_IT.md#fase-15). The two generated
light templates ran inside an isolated HA Core process using simulated
relay and bulb services. A separate integrated test exercised service 59
with a simulated Matter client. The repair planner now treats opposite
correction directions as alternatives. Regenerate older plans before use.

The clean configuration flow, duplicate rejection, unload, reload and
removal ran in an isolated configuration on the test host. The upgraded
instance matched all 53 files including local brand assets. We checked
the 60 schemas, 252 fields, 19 diagnostics and the authenticated workflow
with 22 successful steps and 13 unavailable optional steps. No errors.
We restored the original report directory and options. No physical commands
or changes to existing Alexa devices were part of this run.

## Phase 18A · Marketplace installation and update

See the [installation contract](INSTALLATION_CONTRACT.md#marketplace)
and [test matrix](MATRICE_SERVIZI_14A_IT.md#fase-18a). On Core 2026.12.2
the Marketplace recognized the custom repository as an integration.
Enabling prereleases exposed the beta tag in place of a short branch SHA.
The Marketplace install command downloaded revision `0fdac9f` to an
empty component directory with the HA entry retained. After a Core restart
the update entity was on. We selected **Update** and confirmed the beta
in the real Marketplace browser dialog. After the second restart and
refresh, the update entity was off with `0.1.0-beta.1` installed and
available. The same ASM entry, options, report digest, diagnostic IDs and
service schemas survived both restarts.

The original tag installs 53 runtime files and 98 test files through
Marketplace. In the new tree, tests and fixtures live in `tests/integration/`.
The repository suite compares the entire tracked component tree with the
manual ZIP. A temporary directory on the test host passed native Marketplace
extraction and manifest checks with the same 53 runtime hashes. We archived
only the matching test files outside the installed directory, verified the
remaining hashes and repeated clean setup, duplicate rejection, unload,
setup and removal in an isolated Core. No Alexa writes were involved.
The lab update subscription remains configured for prereleases.

Run both test commands in [CONTRIBUTING.md](../CONTRIBUTING.md). The new
package regression brings the local run to 945 integration and 65 repository
cases, with 1,002 passing and eight skipped. The beta.1 tag retains
the original layout. Beta.2 is the first tag targeting the new layout.

## Phase 18B · Matter lights with switched power

The [hardware matrix](MATRICE_SERVIZI_14A_IT.md#fase-18b) covers two
existing verified-mode template bindings on a separate Core 2026.12.1
installation. Each template called the ASM service for a dedicated relay
and Matter bulb. The original controller on disk predated the clean
repository version. One of 26 initial requests returned HTTP 500 after
switching from white to saturated blue. A separate node read confirmed
the requested saturation without another command.

The controller now allows one additional RGB/HS sample inside the
existing settlement window. It retains pending readiness per physical
pair across failed, cancelled and superseded startups, and rejects
invalid or excessively rounded minimum brightness feedback.

After updating just the controller and restarting Core, both service
previews succeeded and both white-to-blue transitions matched fresh node
reads. One cold start still reported the previous brightness. Two further
cold starts succeeded with independent reads. The failed request lacked
that independent sample, so the cause remains unconfirmed. When a level
is requested after power restoration, the follow-up change checks both
OnOff and CurrentLevel before writing and allows a second level sample
if feedback disagrees. A persistent mismatch still fails.

We deployed only `master_control.py` from `65289a0` to the same hardware
installation. Both template bindings and the 60 services were present
after Core restarted. Both cold starts reported the requested HA level
of 40. Separate node interviews returned a raw Matter level of 41.
All 26 commands in this final run matched the service events and HA
states, including both power cycles. Ten independent node reads covered
startup, maximum and minimum levels, saturated blue and power restoration.
Both relays ended off at zero watts. The raw bulb state can still be
cached after the relay cuts power. These observations do not establish
how often the internal retry ran.

Tests use synthetic states, including interrupted requests and persistent
mismatches. The two suites cover 956 integration and 65 repository cases,
with 1,013 passing and eight skipped. No public release was changed.

## Further verification

1. If a suitable test account becomes available, repeat the full workflow
   with more than 250 real rows in one list. Further live writes require dedicated targets and
   authorization. Keep expired tickets and changed cloud IDs in simulation.
2. Verify a fresh installation from generated templates, the separate
   script-backed mode and other Matter models. The existing physical
   bindings do not test wizard installation or voice interpretation.
3. Recheck ambiguous area plans, roomless and retired endpoints, Echo context,
   controller capabilities, helper prerequisites and private discovery failures.
   Label unsupported features explicitly. Never infer adoption from an accepted
   event, or physical action from a simulated voice request.
4. On the next release, check update detection without a restart.
   The test instance detected beta.2 after a restart with beta.1 installed
   and prereleases enabled. After updating and restarting, all 53 files
   matched the published ZIP. Old test files had already been moved out
   before the upgrade, so automatic removal remains unverified. Standalone
   HACS on older Core versions remains untested.
