"""Tests for the read-only legacy-domain scanner (R2-B2).

Synthetic temporary trees only; no Home Assistant, no network, no real
configuration data. This module (like the scanner itself) may contain the
legacy domain literal — it is allowlisted in
``tests/test_portability_contracts.py``. All other sensitive-looking fixture
content (entity ids, tokens, emails) is built at runtime so no scanner
fixture ever exists as a literal in this file.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "scan_legacy_domain", REPO_ROOT / "scripts" / "scan_legacy_domain.py"
)
scanner = importlib.util.module_from_spec(_spec)
sys.modules["scan_legacy_domain"] = scanner
_spec.loader.exec_module(scanner)

LEGACY = "fuck_alexa"
KEBAB = LEGACY.replace("_", "-")
CAMEL = LEGACY.split("_")[0] + LEGACY.split("_")[1].title()


class ScannerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "config"
        self.root.mkdir()

    def write(self, rel: str, content: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def scan(self, **kwargs) -> dict:
        return scanner.scan(self.root, **kwargs)

    def run_main(self, *extra: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stderr(io.StringIO()):
            code = scanner.main([str(self.root), *extra], stream=out)
        return code, out.getvalue()

    def findings(self, **kwargs) -> list[dict]:
        return self.scan(**kwargs)["findings"]


class CategoryDetection(ScannerTestCase):
    def test_service_call(self) -> None:
        self.write(
            "automations.yaml",
            f"- alias: refresh\n  action:\n    - service: {LEGACY}.refresh_inventory\n",
        )
        found = self.findings()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["category"], "service-call")
        self.assertEqual(found[0]["classification"], "edit-required")
        self.assertEqual(found[0]["line"], 3)
        self.assertEqual(found[0]["match"], f"{LEGACY}.refresh_inventory")

    def test_event(self) -> None:
        self.write(
            "automations.yaml",
            f"trigger:\n  - platform: event\n    event_type: {LEGACY}_report\n",
        )
        categories = {f["category"] for f in self.findings()}
        self.assertIn("event", categories)

    def test_panel_route(self) -> None:
        self.write("dashboard.yaml", f"url: /{KEBAB}\n")
        found = self.findings()
        self.assertEqual([f["category"] for f in found], ["panel-route"])

    def test_api_route(self) -> None:
        self.write("rest.yaml", f"resource: /api/{LEGACY}/summary\n")
        found = self.findings()
        self.assertEqual([f["category"] for f in found], ["api-route"])

    def test_domain_declarations(self) -> None:
        self.write(
            "configuration.yaml",
            f"# custom_components/{LEGACY} lives here\n"
            f"thing:\n  domain: {LEGACY}\n"
            f"other:\n  platform: {LEGACY}\n",
        )
        found = self.findings()
        self.assertEqual(len(found), 3)
        self.assertEqual({f["category"] for f in found}, {"domain-declaration"})

    def test_entity_references(self) -> None:
        entity = "sensor." + LEGACY + "_voice_status"
        self.write(
            "templates.yaml",
            f"value: \"{{{{ states('{entity}') }}}}\"\n"
            f"unique_id: {LEGACY}_needs_attention\n",
        )
        found = self.findings()
        self.assertEqual(len(found), 2)
        self.assertEqual({f["category"] for f in found}, {"entity-reference"})

    def test_data_paths_are_review_required(self) -> None:
        self.write(
            "notes.yaml",
            f"ignore_path: {LEGACY}/ignore.yaml\n"
            f"semantic: {LEGACY}/semantic_devices.yaml\n"
            f"output_dir: {LEGACY}\n"
            f"report: /config/{LEGACY}/report.json\n",
        )
        found = self.findings()
        self.assertEqual(len(found), 4)
        for finding in found:
            self.assertEqual(finding["category"], "data-path")
            self.assertEqual(finding["classification"], "review-required")
            self.assertIn("intentional", finding["note"])

    def test_unclassified_catch_all_camel_variant(self) -> None:
        self.write("www-notes.md", f"old storage key: {CAMEL}.actionQueue.v1\n")
        found = self.findings()
        self.assertEqual([f["category"] for f in found], ["unclassified"])
        self.assertEqual(found[0]["classification"], "review-required")

    def test_storage_findings_marked_internal(self) -> None:
        self.write(
            ".storage/core.config_entries",
            json.dumps({"data": {"entries": [{"domain": LEGACY}]}}),
        )
        found = self.findings()
        self.assertTrue(found)
        for finding in found:
            self.assertEqual(finding["classification"], "internal")
            self.assertIn("never hand-edit", finding["note"])

    def test_multiple_findings_one_file_with_line_numbers(self) -> None:
        self.write(
            "scripts.yaml",
            f"a:\n  service: {LEGACY}.list_rooms\n"
            f"b:\n  service: {LEGACY}.diff_inventory\n",
        )
        found = self.findings()
        self.assertEqual([(f["line"], f["category"]) for f in found],
                         [(2, "service-call"), (4, "service-call")])


class OutputAndExitCodes(ScannerTestCase):
    def test_clean_tree_exit_zero_no_findings(self) -> None:
        self.write("configuration.yaml", "homeassistant:\n  name: Casa\n")
        code, out = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("no legacy-domain references found", out)

    def test_text_output_has_path_line_category(self) -> None:
        self.write("automations.yaml", f"service: {LEGACY}.list_rooms\n")
        code, out = self.run_main("--format", "text")
        self.assertEqual(code, 0)
        self.assertIn("automations.yaml:1: [service-call/edit-required]", out)

    def test_json_output_is_structured(self) -> None:
        self.write("automations.yaml", f"service: {LEGACY}.list_rooms\n")
        code, out = self.run_main("--format", "json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["summary"]["findings"], 1)
        self.assertEqual(payload["findings"][0]["path"], "automations.yaml")
        self.assertIn("errors", payload)
        self.assertIn("skipped", payload)

    def test_fail_on_findings_exit_code(self) -> None:
        self.write("automations.yaml", f"service: {LEGACY}.list_rooms\n")
        code, _ = self.run_main("--fail-on-findings")
        self.assertEqual(code, scanner.EXIT_FINDINGS)
        code, _ = self.run_main()
        self.assertEqual(code, scanner.EXIT_OK)

    def test_invalid_root_exit_two(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stderr(io.StringIO()):
            code = scanner.main(
                [str(self.root / "does-not-exist")], stream=out
            )
        self.assertEqual(code, scanner.EXIT_USAGE)

    def test_file_as_root_exit_two(self) -> None:
        target = self.write("a.yaml", "x: 1\n")
        with contextlib.redirect_stderr(io.StringIO()):
            code = scanner.main([str(target)], stream=io.StringIO())
        self.assertEqual(code, scanner.EXIT_USAGE)

    def test_output_survives_narrow_console_encoding(self) -> None:
        # R2-B2a: a cp1252/ascii console must not abort the scan when a
        # preview carries a character the console cannot encode.
        self.write("notes.md", f"arrow → service: {LEGACY}.list_rooms\n")
        buffer = io.BytesIO()
        stream = io.TextIOWrapper(buffer, encoding="ascii", errors="strict")
        with contextlib.redirect_stderr(io.StringIO()):
            code = scanner.main([str(self.root)], stream=stream)
        stream.flush()
        self.assertEqual(code, scanner.EXIT_OK)
        self.assertIn(b"service-call", buffer.getvalue())

    def test_deterministic_output(self) -> None:
        self.write("automations.yaml", f"service: {LEGACY}.list_rooms\n")
        self.write("scripts.yaml", f"event: {LEGACY}_report\n")
        _, first = self.run_main("--format", "json")
        _, second = self.run_main("--format", "json")
        self.assertEqual(first, second)


class SkipsAndErrors(ScannerTestCase):
    def test_binary_file_skipped_and_reported(self) -> None:
        path = self.root / "blob.json"
        path.write_bytes(b"\x00\x01" + LEGACY.encode())
        result = self.scan()
        self.assertEqual(result["findings"], [])
        self.assertEqual(
            result["skipped"], [{"path": "blob.json", "reason": "binary"}]
        )

    def test_oversized_file_skipped_and_reported(self) -> None:
        self.write("big.yaml", f"service: {LEGACY}.list_rooms\n" * 100)
        result = self.scan(max_file_size=64)
        self.assertEqual(result["findings"], [])
        self.assertEqual(
            result["skipped"], [{"path": "big.yaml", "reason": "oversized"}]
        )

    def test_invalid_utf8_scanned_with_error_note(self) -> None:
        path = self.root / "weird.yaml"
        path.write_bytes(b"\xff\xfe garbage\nservice: " + LEGACY.encode() + b".list_rooms\n")
        result = self.scan()
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(
            result["errors"],
            [{"path": "weird.yaml",
              "error": "invalid-utf8-scanned-with-replacements"}],
        )

    def test_permission_denied_does_not_abort(self) -> None:
        self.write("ok.yaml", f"service: {LEGACY}.list_rooms\n")
        blocked = self.write("blocked.yaml", f"service: {LEGACY}.diff_inventory\n")
        os.chmod(blocked, 0)
        try:
            with open(blocked, "rb"):
                pass
        except OSError:
            pass
        else:  # pragma: no cover - chmod(0) is advisory on some setups
            os.chmod(blocked, 0o644)
            self.skipTest("chmod 0 does not block reads on this platform")
        try:
            result = self.scan()
        finally:
            os.chmod(blocked, 0o644)
        self.assertEqual(len(result["findings"]), 1)
        self.assertEqual(result["errors"][0]["path"], "blocked.yaml")

    def test_excluded_directories_not_scanned(self) -> None:
        for folder in (".git", "__pycache__", "backups", "deps", ".venv"):
            self.write(f"{folder}/hit.yaml", f"service: {LEGACY}.list_rooms\n")
        self.assertEqual(self.findings(), [])

    def test_log_directories_skipped(self) -> None:
        # R2-B2a: generated-log directories are excluded even when nested.
        for folder in ("log", "logs", "www/logs"):
            self.write(f"{folder}/hit.yaml", f"service: {LEGACY}.list_rooms\n")
        self.write("ok.yaml", f"service: {LEGACY}.list_rooms\n")
        found = self.findings(include_hidden=True)
        self.assertEqual([f["path"] for f in found], ["ok.yaml"])

    def test_hidden_files_skipped_unless_include_hidden(self) -> None:
        self.write(".hidden.yaml", f"service: {LEGACY}.list_rooms\n")
        self.assertEqual(self.findings(), [])
        found = self.findings(include_hidden=True)
        self.assertEqual([f["path"] for f in found], [".hidden.yaml"])

    def test_storage_scanned_even_without_include_hidden(self) -> None:
        self.write(".storage/core.entity_registry",
                   json.dumps({"unique_id": f"{LEGACY}_voice_status"}))
        self.assertTrue(self.findings())

    def test_symlink_escape_prevented(self) -> None:
        outside = Path(self._tmp.name) / "outside"
        outside.mkdir()
        (outside / "secret.yaml").write_text(
            f"service: {LEGACY}.list_rooms\n", encoding="utf-8"
        )
        try:
            os.symlink(outside, self.root / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not permitted on this platform/user")
        result = self.scan()
        self.assertEqual(result["findings"], [])
        self.assertIn({"path": "link", "reason": "symlink"}, result["skipped"])


class Redaction(ScannerTestCase):
    def test_secrets_redacted_from_previews(self) -> None:
        token = "tok" + "4n" * 12                      # built at runtime
        jwt = "eyJ" + "AbC9" * 12                       # JWT-shaped, synthetic
        self.write(
            "rest.yaml",
            f"resource: /api/{LEGACY}/summary\n"
            f"password: {token}\n"
            f"resource2: /api/{LEGACY}/action\n"
            f"blob: {jwt}\n",
        )
        # Secrets sit on the SAME lines as findings via a second fixture.
        self.write(
            "rest2.yaml",
            f"a: /api/{LEGACY}/summary?password={token}\n"
            f"b: /api/{LEGACY}/panel {jwt}\n",
        )
        _, out = self.run_main("--format", "json")
        self.assertNotIn(token, out)
        self.assertNotIn(jwt, out)
        self.assertIn("[REDACTED]", out)

    def test_email_redacted(self) -> None:
        email = "u" + "ser@exam" + "ple.com"           # built at runtime
        self.write("notes.md", f"contact {email} about /api/{LEGACY}/summary\n")
        _, out = self.run_main("--format", "json")
        self.assertNotIn(email, out)
        self.assertIn("[REDACTED-EMAIL]", out)

    def test_preview_length_capped(self) -> None:
        self.write("long.yaml",
                   f"service: {LEGACY}.list_rooms  # " + "x y " * 200 + "\n")
        found = self.findings()
        self.assertLessEqual(
            len(found[0]["preview"]),
            scanner.MAX_PREVIEW_CHARS + len("...[truncated]"),
        )

    def test_quoted_multiword_password_redacted(self) -> None:
        # R2-B2a: quoted secret values containing spaces (YAML and JSON).
        secret = "corr" + "ect horse batt" + "ery staple"   # runtime-built
        self.write(
            "secrets_ref.yaml",
            f'a: /api/{LEGACY}/x  # password: "{secret}"\n'
            f"b: /api/{LEGACY}/y  # secret: '{secret}'\n",
        )
        self.write(
            "creds.json",
            f'{{"path": "/api/{LEGACY}/z", "password": "{secret}"}}\n',
        )
        for fmt in ("text", "json"):
            _, out = self.run_main("--format", fmt)
            self.assertNotIn(secret, out)
            self.assertIn("[REDACTED]", out)

    def test_cookie_and_set_cookie_redacted(self) -> None:
        cookie = "ses" + "sion-id=ABCDEF123; ubid-acbde=42"  # runtime-built
        self.write(
            "rest.yaml",
            f"a: /api/{LEGACY}/x Cookie: {cookie}\n"
            f"b: /api/{LEGACY}/y Set-Cookie: {cookie}\n",
        )
        for fmt in ("text", "json"):
            _, out = self.run_main("--format", fmt)
            self.assertNotIn(cookie, out)
            self.assertNotIn("ABCDEF123", out)

    def test_authorization_header_redacted(self) -> None:
        basic = "dXNl" + "cjpodW50ZXIy"                      # runtime-built
        self.write(
            "rest.yaml",
            f"a: /api/{LEGACY}/x Authorization: Basic {basic}\n",
        )
        for fmt in ("text", "json"):
            _, out = self.run_main("--format", fmt)
            self.assertNotIn(basic, out)

    def test_query_string_tokens_redacted(self) -> None:
        tok = "Qry" + "Tok" + "1a2b3c4d"                     # runtime-built
        key = "Api" + "Key" + "9z8y7x6w"                     # runtime-built
        self.write(
            "rest.yaml",
            f"u: /api/{LEGACY}/sum?access_token={tok}&api_key={key}\n",
        )
        for fmt in ("text", "json"):
            _, out = self.run_main("--format", fmt)
            self.assertNotIn(tok, out)
            self.assertNotIn(key, out)

    def test_json_deterministic_after_redaction(self) -> None:
        secret = "sw0" + "rdf1sh multi word"                 # runtime-built
        self.write(
            "rest.yaml",
            f"a: /api/{LEGACY}/x  # password: \"{secret}\"\n"
            f"b: /api/{LEGACY}/y?api_key=k3y{secret.split()[0]}\n",
        )
        _, first = self.run_main("--format", "json")
        _, second = self.run_main("--format", "json")
        self.assertEqual(first, second)
        self.assertNotIn(secret, first)

    def test_no_raw_secret_in_any_serialized_result(self) -> None:
        # R2-B2a: no field of the structured result (previews, matches,
        # skips, errors, root) may carry a raw secret.
        secrets = [
            "hunt" + "er2 multi word pass",
            "tok" + "en1234567890abcdef",
            "coo" + "kie-id=XYZ99; other=1",
            "qry" + "secret777",
        ]
        self.write(
            ".storage/core.config_entries",
            f'{{"domain": "{LEGACY}", "password": "{secrets[0]}"}}\n',
        )
        self.write(
            "rest.yaml",
            f"a: /api/{LEGACY}/x token: {secrets[1]}\n"
            f"b: /api/{LEGACY}/y Set-Cookie: {secrets[2]}\n"
            f"c: /api/{LEGACY}/z?access_token={secrets[3]}\n",
        )
        blob = json.dumps(self.scan(include_hidden=True), sort_keys=True)
        for secret in secrets:
            self.assertNotIn(secret, blob)

    def test_legacy_report_filenames_survive_blob_redaction(self) -> None:
        name = f"{LEGACY}_build_attention_report_20260101_000000.json"
        self.write("notes.yaml", f"report: {LEGACY}/{name}\n")
        found = self.findings()
        self.assertIn(name, found[0]["preview"])


class RootDisplayPrivacy(ScannerTestCase):
    """R2-B2a: the absolute scanned root is never exposed verbatim."""

    @unittest.skipUnless(
        os.name == "nt",
        "Windows drive/backslash path semantics only resolve on Windows",
    )
    def test_windows_home_path_redacted(self) -> None:
        home = "C:" + r"\Users" + r"\Someone"
        shown = scanner.display_path(home + r"\ha\config", home=home)
        self.assertNotIn("Someone", shown)
        self.assertTrue(shown.startswith("~/"))
        self.assertTrue(shown.endswith("ha/config"))

    def test_unix_home_path_redacted(self) -> None:
        shown = scanner.display_path(
            "/home/someone/ha/config", home="/home/someone"
        )
        self.assertNotIn("someone", shown)
        self.assertTrue(shown.startswith("~/"))
        self.assertTrue(shown.endswith("ha/config"))

    def test_home_itself_is_tilde(self) -> None:
        home = "C:" + r"\Users" + r"\Someone"
        self.assertEqual(scanner.display_path(home, home=home), "~")

    def test_path_outside_home_is_normalized_only(self) -> None:
        shown = scanner.display_path("/srv/ha/config", home="/home/someone")
        self.assertNotIn("someone", shown)
        self.assertNotIn("\\", shown)
        self.assertTrue(shown.endswith("srv/ha/config"))

    def test_scan_result_root_is_display_path_findings_stay_relative(self) -> None:
        self.write("automations.yaml", f"service: {LEGACY}.list_rooms\n")
        result = self.scan()
        home = os.path.realpath(os.path.expanduser("~"))
        self.assertNotIn(
            os.path.normcase(home) + os.sep,
            os.path.normcase(str(result["root"])) + os.sep,
        )
        self.assertEqual(result["findings"][0]["path"], "automations.yaml")
        # Text and JSON output must not leak the home directory either.
        for fmt in ("text", "json"):
            _, out = self.run_main("--format", fmt)
            self.assertNotIn(os.path.normcase(home), os.path.normcase(out))


class ReadOnlyGuarantees(ScannerTestCase):
    def _snapshot(self) -> list[tuple[str, int, int]]:
        entries = []
        for path in sorted(Path(self._tmp.name).rglob("*")):
            stat = path.lstat()
            entries.append(
                (str(path), stat.st_size, stat.st_mtime_ns)
            )
        return entries

    def test_scan_performs_no_writes(self) -> None:
        self.write("automations.yaml", f"service: {LEGACY}.list_rooms\n")
        self.write(".storage/core.config_entries",
                   json.dumps({"domain": LEGACY}))
        before = self._snapshot()
        self.run_main("--format", "json")
        self.run_main("--format", "text", "--include-hidden",
                      "--fail-on-findings")
        self.assertEqual(before, self._snapshot())

    def test_scanner_source_has_no_write_or_shell_calls(self) -> None:
        source = (REPO_ROOT / "scripts" / "scan_legacy_domain.py").read_text(
            encoding="utf-8"
        )
        for forbidden in (
            "subprocess", "os.system", "shutil", "os.remove", "os.unlink",
            "os.rename", "os.rmdir", "write_text", "write_bytes",
            '"w"', "'w'", '"a"', "'a'", '"wb"', "'wb'", "yaml.load",
            "eval(", "exec(",
        ):
            self.assertNotIn(
                forbidden, source,
                f"scanner must stay read-only; found {forbidden!r}",
            )


if __name__ == "__main__":
    unittest.main()
