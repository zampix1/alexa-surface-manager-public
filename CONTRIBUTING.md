# Contributing

Start with the [validation notes](docs/AI_HANDOFF.md) and
[installation contract](docs/INSTALLATION_CONTRACT.md).

## Ground rules

- **Use synthetic data.** Keep real hostnames, addresses, tokens, cookies,
  account identifiers, endpoint IDs, device and room names out of the
  repository. Review PDFs, links, screenshots, commit metadata and attachments
  too. Automated privacy checks cannot detect every disclosure.
- Synthetic Home Assistant entity IDs belong in
  `custom_components/alexa_surface_manager/tests/`. The portability tests
  also cover reviewed examples in service hints and specific documentation.
  Do not broaden exceptions to admit real installation data.
- **Preserve contracts.** Keep the `alexa_surface_manager` domain, the 60
  registered services and their schemas, config-entry data and options,
  report formats and panel routes stable. Discuss behavior changes with the
  maintainer before implementation. See the [domain decision](docs/DOMAIN_MIGRATION_DECISION.md).
- **Preserve review and execution checks.** Keep dry runs and human review
  before execution. Preserve each action's `execute` and `confirm`
  requirements. Some direct services only accept `execute`. Setup, unload
  and removal must never change Alexa state.
- Mock cloud clients and device commands in tests. Distinguish offline
  test results, deployment and observations of actual Alexa behavior.

## Development setup

Use Git, Python 3.12 or later and Node.js. The test suite uses Home Assistant
stubs and synthetic fixtures. Activate a virtual environment before installing
the test dependencies.

```sh
python -m venv .venv
# POSIX
. .venv/bin/activate
# In PowerShell, use .\.venv\Scripts\Activate.ps1 for activation instead.
python -m pip install -r requirements_test.txt
```

## Checks that must pass

From the repository root, run the integration and repository suites,
compilation, panel syntax and whitespace checks.

```sh
python -m unittest discover -s custom_components/alexa_surface_manager/tests -v
python -m unittest discover -s tests -v
python -m compileall -q custom_components/alexa_surface_manager tests scripts
python scripts/check_panel_js.py
git diff --check
git diff --cached --check
```

The repository tests cover portability, privacy and deterministic packaging.
Check all tracked files, Git author metadata and the ZIP before distribution.
Keep any site-specific patterns in a separate private check. For revised PDFs
inspect all links, actions, embedded files, text and metadata before updating
the reviewed hashes in `tests/test_portability_contracts.py`.

The CI workflows also include Hassfest and HACS checks. HACS validation
requires a public repository.

To build a local ZIP from tracked integration files, run
`python scripts/build_release_zip.py`. Check the archive contents before
distribution. A local build does not publish a release.

## Versioning

During the beta, setup flows and internal contracts may change. Read the
[changelog](CHANGELOG.md) before upgrading. Breaking public service changes
during `0.x` require a minor version bump and an explicit changelog entry.
Installations using a legacy domain must follow the [migration guide](MIGRATION.md).
Keep domain migrations out of ordinary releases.

The manifest currently identifies the candidate as `0.1.0-beta.1`.
Recheck the version and release notes before tagging.

## Pull requests

- Keep diffs focused and avoid unrelated reformatting.
- Add regression tests for behavior changes and failure cases. Keep existing
  coverage intact.
- Fill in the pull request checklist and report results, skips and any
  remaining verification limits.
