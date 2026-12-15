# Migrating from the legacy `fuck_alexa` domain

Only use this guide if you already run an older development version.
New installations use `alexa_surface_manager` directly. There are no
automatic migrations or service aliases. Back up your configuration first.

Placeholders used below: `<config>` is the Home Assistant configuration
directory; `<workstation>` is any machine with Python 3.12+ where a copy of
the configuration can be inspected offline.

---

## 0. Choose your installation mode

The migration steps depend on **how the old integration was configured**.
There are two supported modes:

- **Mode A — config entry.** The old integration was added through the UI
  (Settings → Devices & services) and appears as a config entry. Follow
  sections 1–17 as written; the config-entry-specific steps are 4, 7 and 9.
- **Mode B — legacy YAML.** The old integration was configured by a
  top-level `fuck_alexa:` key in `configuration.yaml` (no config entry).
  Use the Mode B alternatives in sections 4, 7 and 9 below.

To tell which mode you are in: if Settings → Devices & services lists an
entry for the integration, you are Mode A; if instead the integration is
declared in `configuration.yaml`/`packages/` and no entry exists, you are
Mode B. The offline scanner (section 6) and the shared sections (backup,
hashes, output-dir preservation, rollback, unsupported-automatic-migration)
apply to **both** modes.

Mode-B differences at a glance:

| Section | Mode A (config entry) | Mode B (legacy YAML) |
| --- | --- | --- |
| 4 Record options | read the config entry's options | read the `fuck_alexa:` block in `configuration.yaml` |
| 7 Remove old | delete the config entry + old code dir | swap only the code dir; **no entry to delete** |
| 9 Add new | re-add via UI and re-enter options | rename the `configuration.yaml` key to `alexa_surface_manager:`; set `output_dir: fuck_alexa` |
| Restarts | one (after re-add) | **two** (swap+rename, then package edits) |

## 1. Scope and warnings

- The rename is a **breaking change**. There are **no service aliases, no
  compatibility shims and no automatic migration** of any kind (see
  section 17).
- The original **59 service names** are unchanged; old and new service calls differ
  **only by namespace**: `fuck_alexa.<service>` →
  `alexa_surface_manager.<service>`.
- The old report event `fuck_alexa_report` becomes
  **`alexa_surface_manager_report`**.
- The old sidebar panel route `/fuck-alexa` becomes
  **`/alexa-surface-manager`**.
- The old panel API paths `/api/fuck_alexa/*` become
  **`/api/alexa_surface_manager/*`**.
- Diagnostic entity unique IDs are **recreated under the new domain**
  (prefix `fuck_alexa_` → `alexa_surface_manager_`). Previous entity
  history may **not** remain attached (section 13).
- Existing data under `<config>/fuck_alexa/` (reports, policies) **may
  remain in place**; nothing requires moving or deleting it (section 10).
- `ignore.yaml` and `semantic_devices.yaml` must **never be overwritten or
  deleted** during migration. Verify their hashes before and after
  (section 5).
- **No real migration may be performed without a verified backup**
  (section 3).

## 2. Preconditions

- Home Assistant is healthy: no pending restarts, no half-applied Alexa
  mutation plans, no in-flight discovery.
- Alexa Media Player is installed and its session is authenticated
  (`check_alexa_session` reports a working session on the old install).
- You have admin access to Home Assistant and file-level access to
  `<config>` (SSH, Samba or console).
- The new component version to install is at hand: the release ZIP built by
  `scripts/build_release_zip.py` (intended prerelease `0.1.0-beta.2`) or a
  checkout of this repository at the corresponding commit.
- A maintenance window: Alexa-related automations can be left broken until
  section 12 is finished.
- The offline scan (section 6) has been run and every finding is triaged.

## 3. Mandatory backup

1. Create a full Home Assistant backup (Settings → System → Backups) and
   **download it off the machine**.
2. Additionally copy, at file level, to a location outside `<config>`:
   - `custom_components/fuck_alexa/` (the old component code),
   - the entire `<config>/fuck_alexa/` data directory,
   - your automations/scripts/dashboard files that reference the old domain
     (as found by the scan in section 6).
3. Verify the backup is restorable (at minimum: open the archive and check
   the copied files are present and non-empty).

Do not continue until this step is complete.

## 4. Record the current config-entry options

> **Mode B (legacy YAML):** there is no config entry. Instead, copy the
> existing top-level `fuck_alexa:` block from `configuration.yaml` verbatim
> to a secure location. Retain all options, including the output directory.

Before removing anything, write down the old config entry's settings
(Settings → Devices & services → old integration → Configure):

| Option | Meaning | Typical legacy value |
| --- | --- | --- |
| `account` | Alexa Media Player account/email selector (initial setup only) | often empty |
| `output_dir` | report/policy directory relative to `<config>` | `fuck_alexa` (old default) |
| `room_name_map` | HA area name → Alexa room/group name map (key = HA area, value = Alexa room; runtime `mapping.get(area_name) or area_name`) | your custom mapping |

You will re-enter these when re-adding the entry (section 9).

## 5. Protected-file SHA-256 capture

Record checksums of the two protected policy files so you can prove they
were untouched by the migration:

Linux / HA OS shell:

```sh
sha256sum <config>/fuck_alexa/ignore.yaml \
          <config>/fuck_alexa/semantic_devices.yaml
```

Windows (on a copy of the config):

```bat
certutil -hashfile <copy>\fuck_alexa\ignore.yaml SHA256
certutil -hashfile <copy>\fuck_alexa\semantic_devices.yaml SHA256
```

Store the values with your migration notes. Re-run the same commands after
section 11 and compare: the hashes must be identical.

## 6. Offline legacy-reference scan

Run the read-only scanner from this repository against the configuration
(directly on the host, or against a copy on `<workstation>`):

```bat
.venv\Scripts\python.exe scripts\scan_legacy_domain.py <config-path>
```

```sh
python3 scripts/scan_legacy_domain.py <config-path> --format json
```

The scanner is offline and strictly read-only: it never modifies, renames
or deletes anything, never executes user files, and redacts likely secrets
(including quoted multi-word values, `Authorization`/`Cookie`/`Set-Cookie`
headers and query-string tokens) and email addresses from its output.
Generated-log directories (`log/`, `logs/`) are skipped, and the scanned
root is displayed with your home directory shortened to `~` (findings are
always relative to the root). See `scripts/scan_legacy_domain.py --help`
for `--format`, `--max-file-size`, `--include-hidden` and
`--fail-on-findings`.

Triage every finding using the table in Appendix A:

- `edit-required` findings are the worklist for section 12.
- `internal` findings (config entry, entity registry) are resolved by
  sections 7–9; **never hand-edit `.storage` files**.
- `review-required` path findings may be intentional (section 10) — decide
  and note the decision.

## 7. Remove / disable the old component

> **Mode B (legacy YAML):** skip the config-entry deletion below — there is
> none. You only swap the code directory and rename the
> `configuration.yaml` key. The old `<config>/fuck_alexa/`
> **data** directory is still never touched.

1. Delete the old **config entry** (Settings → Devices & services → the
   old integration entry → Delete). This removes its entities, services,
   panel and API routes.
2. Delete the old component **code** directory
   `custom_components/fuck_alexa/` (you have a copy from section 3).
3. Do **not** touch the `<config>/fuck_alexa/` **data** directory —
   component code and data directory merely share a name.
4. Restart Home Assistant and confirm the old panel and old services are
   gone.

## 8. Install the new component

Install `custom_components/alexa_surface_manager/` per `README.md` /
`docs/INSTALLATION_CONTRACT.md`: unpack the release ZIP into
`<config>/custom_components/` (or copy the directory from this repository),
then restart Home Assistant. Verify the directory contains `manifest.json`
with `"domain": "alexa_surface_manager"`.

## 9. Re-add the config entry

> **Mode B (legacy YAML):** do **not** add a config entry. Rename the
> top-level `configuration.yaml` key `fuck_alexa:` to
> `alexa_surface_manager:`, keep the `room_name_map` values unchanged, and
> add `output_dir: fuck_alexa` to keep writing to the existing data
> directory. The new component supports YAML setup
> (`CONFIG_SCHEMA` + `async_setup`); no entry is created.

Add the integration (Settings → Devices & services → Add integration →
"Alexa Surface Manager") and re-enter the options recorded in section 4.
Only one config entry is supported, exactly as before.

## 10. Preserving the existing legacy output directory

Two supported layouts — both are ordinary configuration, not a
compatibility mode:

- **Keep writing to the legacy directory:** set `output_dir` to
  `fuck_alexa` in the options flow. New reports continue to land in
  `<config>/fuck_alexa/`, next to the existing history. Note the *policy*
  defaults still point to `alexa_surface_manager/ignore.yaml` and
  `alexa_surface_manager/semantic_devices.yaml`; to keep using the legacy
  policy files, pass explicit `ignore_path` / semantic-model paths in
  service calls, or copy (never move) the two files into
  `<config>/alexa_surface_manager/` **only if no file exists there yet**,
  leaving the originals in place.
- **Adopt the new default directory:** leave `output_dir` at its default
  (`alexa_surface_manager`). The legacy directory simply stays behind as a
  read-only archive.

Either way: nothing is migrated, moved or deleted automatically, and the
protected files are never overwritten.

## 11. Read-only smoke validation

Run only read-only services (all of these are report-only):

1. `alexa_surface_manager.check_alexa_session` — session is healthy.
2. `alexa_surface_manager.refresh_inventory` — inventory report written to
   the configured `output_dir`.
3. `alexa_surface_manager.build_attention_report` — completes and the
   panel (`/alexa-surface-manager`) renders its dashboard.
4. Confirm an `alexa_surface_manager_report` event fires for the report
   (Developer tools → Events).
5. Re-run the section 5 hash commands: `ignore.yaml` and
   `semantic_devices.yaml` are byte-identical.

Do not run any mutating service during smoke validation.

## 12. Manual automation / script / dashboard changes

Update, by hand, everything the section 6 scan flagged as
`edit-required`:

- service calls: `fuck_alexa.<service>` → `alexa_surface_manager.<service>`
  (names unchanged, namespace only);
- event triggers: `event_type: fuck_alexa_report` →
  `alexa_surface_manager_report`;
- dashboard/sidebar links: `/fuck-alexa` → `/alexa-surface-manager`;
- REST/webhook consumers: `/api/fuck_alexa/*` →
  `/api/alexa_surface_manager/*`;
- templates or scripts referencing entities whose unique IDs started with
  `fuck_alexa_` — point them at the new entities created in section 9.

Reload automations/scripts (or restart), then re-run the scanner: only
findings you deliberately keep (section 10 paths) should remain.

## 13. Entity/history discontinuity

The diagnostic entities are new registry entries under the new domain with
new unique IDs. Recorder history and long-term statistics recorded against
the old entity IDs **do not automatically attach** to the new entities.
If continuity matters, you may rename the new entities' entity IDs to the
old IDs *after* the old entry is deleted (the IDs are then free); accept
that a gap covering the migration window remains either way.

## 14. Mutation-gate verification

Verify the dry-run-first safety model survived the migration **without
executing any mutation**: call one mutating service (for example
`alexa_surface_manager.prune_reports`) **without** `execute` and
`confirm`, and confirm the result is a dry-run report only — nothing is
deleted or changed on the Alexa side or on disk. Do not proceed to real
mutations as part of the migration.

## 15. Rollback

If anything fails:

1. Delete the new config entry and remove
   `custom_components/alexa_surface_manager/`.
2. Restore `custom_components/fuck_alexa/` from the section 3 copy (or
   restore the full backup).
3. Restart Home Assistant and re-add/verify the old entry.

The rollback is complete because the data directory, policies and your
automations were never modified by the new component — only your manual
section 12 edits need reverting (restore the copied YAML from section 3).

## 16. Post-migration cleanup

Only after the new install has run correctly for a comfortable period:

- optionally archive (never blind-delete) the legacy
  `<config>/fuck_alexa/` directory if you adopted the new default
  directory — keep `ignore.yaml` and `semantic_devices.yaml` copies in the
  backup regardless;
- remove stale browser localStorage keys `fuckAlexa.actionQueue.v1` and
  `fuckAlexa.actionQueueResult.v1` (browser dev tools → Storage); the
  panel now uses `alexaSurfaceManager.*` keys;
- delete old panel bookmarks;
- keep the section 3 backup until you would no longer roll back.

## 17. Explicitly unsupported: automatic migration

The integration will **not**:

- register `fuck_alexa.*` service aliases or forward old service calls;
- migrate, rewrite or adopt old config entries, unique IDs or entities;
- move, rename, delete or rewrite anything under `<config>/fuck_alexa/`;
- overwrite `ignore.yaml` or `semantic_devices.yaml` — under any path, in
  any step.

The migration is manual. Decision record:
`docs/DOMAIN_MIGRATION_DECISION.md`.

---

## Appendix A — legacy → new reference table

“Edited by” legend: **user** = you normally write it in YAML/dashboards and
must update it by hand; **internal** = Home Assistant manages it, never
hand-edit (recreated by re-adding the entry); **optional-legacy** = may
deliberately remain pointing at the legacy path (section 10).

| # | Reference | Legacy | New | Edited by |
| --- | --- | --- | --- | --- |
| 1 | Service namespace | `fuck_alexa.<service>` | `alexa_surface_manager.<service>` | user |
| 2 | Report event | `fuck_alexa_report` | `alexa_surface_manager_report` | user |
| 3 | Panel URL | `/fuck-alexa` | `/alexa-surface-manager` | user |
| 4 | Panel API paths | `/api/fuck_alexa/*` | `/api/alexa_surface_manager/*` | user |
| 5 | Entity unique-ID prefix | `fuck_alexa_` | `alexa_surface_manager_` | internal |
| 6 | Component directory | `custom_components/fuck_alexa/` | `custom_components/alexa_surface_manager/` | internal (replaced in sections 7–8) |
| 7 | Default output directory | `<config>/fuck_alexa/` | `<config>/alexa_surface_manager/` | optional-legacy via `output_dir` |
| 8 | Ignore policy path | `fuck_alexa/ignore.yaml` | `alexa_surface_manager/ignore.yaml` | optional-legacy via `ignore_path` |
| 9 | Semantic devices path | `fuck_alexa/semantic_devices.yaml` | `alexa_surface_manager/semantic_devices.yaml` | optional-legacy via per-call path |
| 10 | Browser localStorage keys | `fuckAlexa.actionQueue.v1`, `fuckAlexa.actionQueueResult.v1` | `alexaSurfaceManager.actionQueue.v1`, `alexaSurfaceManager.actionQueueResult.v1` | internal (browser-side; old keys are inert leftovers) |

Rows 1–4 are the normal manual-edit worklist. Rows 5–6 are handled
entirely by removing and re-adding the integration (Mode A) or by the
component-directory swap plus the `configuration.yaml` domain-key rename
(Mode B).
Rows 7–9 are the only places where a `fuck_alexa` string may
**intentionally** survive the migration; the scanner classifies them
`review-required` instead of `edit-required` for exactly this reason. Keep the existing output directory when it contains policies or reports.
