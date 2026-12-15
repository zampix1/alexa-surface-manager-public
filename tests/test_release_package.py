"""R2-A: deterministic release-package validation.

Builds the release ZIP locally (never published) and verifies the publication
contract: the package carries only the runtime integration files, the
integration metadata is publication-ready, the service catalog stays at 60,
and rebuilding an unchanged tree is byte-identical.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "build_release_zip", REPO_ROOT / "scripts" / "build_release_zip.py"
)
build_release_zip = importlib.util.module_from_spec(_spec)
sys.modules["build_release_zip"] = build_release_zip
_spec.loader.exec_module(build_release_zip)

EXPECTED_SERVICE_COUNT = 60

# R2-B2: the intended first public prerelease. manifest.json is the single
# authoritative version source; everything else must agree with it.
INTENDED_VERSION = "0.1.0-beta.1"

# R2-B1: the pre-rename integration domain. Only its profanity prefix is
# scanned for, so every case/separator variant is caught in one pass.
LEGACY_DOMAIN = "fuck_alexa"

FORBIDDEN_ENTRY_MARKERS = (
    "/tests/",
    "/fixtures/",
    "__pycache__",
    ".venv",
    "scratchpad",
    "/docs/",
    ".storage",
    "secrets",
    ".pyc",
    ".log",
    ".pickle",
    ".cookies",
    "ignore.yaml",
    "semantic_devices.yaml",
)

# Generated runtime reports are timestamped JSON files; none may ship.
GENERATED_REPORT_RE = re.compile(r"_\d{8}_\d{6}(?:_\d+)?\.json$")

REQUIRED_ENTRIES = (
    "custom_components/alexa_surface_manager/__init__.py",
    "custom_components/alexa_surface_manager/manifest.json",
    "custom_components/alexa_surface_manager/services.yaml",
    "custom_components/alexa_surface_manager/config_flow.py",
    "custom_components/alexa_surface_manager/client.py",
    "custom_components/alexa_surface_manager/policy_paths.py",
    "custom_components/alexa_surface_manager/panel.py",
    "custom_components/alexa_surface_manager/strings.json",
)


class ReleasePackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tempdir = tempfile.TemporaryDirectory()
        cls.zip_path = Path(cls.tempdir.name) / "release.zip"
        cls.names = build_release_zip.build_zip(cls.zip_path)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tempdir.cleanup()

    def test_only_integration_runtime_files_are_packaged(self) -> None:
        self.assertTrue(self.names)
        for name in self.names:
            self.assertTrue(
                name.startswith("custom_components/alexa_surface_manager/"),
                f"unexpected entry outside the integration: {name}",
            )
            wrapped = f"/{name}"
            for marker in FORBIDDEN_ENTRY_MARKERS:
                self.assertNotIn(
                    marker, wrapped, f"forbidden content in release: {name}"
                )
            self.assertIsNone(
                GENERATED_REPORT_RE.search(name),
                f"generated report must not ship: {name}",
            )

    def test_required_runtime_files_are_present(self) -> None:
        for required in REQUIRED_ENTRIES:
            self.assertIn(required, self.names)
        self.assertTrue(
            any(name.startswith("custom_components/alexa_surface_manager/translations/") for name in self.names),
            "translations must ship in the release",
        )

    def test_manifest_is_publication_ready(self) -> None:
        with zipfile.ZipFile(self.zip_path) as zf:
            manifest = json.loads(zf.read("custom_components/alexa_surface_manager/manifest.json"))
        self.assertEqual(manifest["domain"], "alexa_surface_manager")
        self.assertEqual(manifest["name"], "Alexa Surface Manager")
        self.assertEqual(manifest["after_dependencies"], ["alexa", "matter"])
        self.assertEqual(manifest["dependencies"], ["alexa_media", "frontend", "http"])
        self.assertEqual(manifest["codeowners"], ["@zampix1"])
        self.assertEqual(
            manifest["documentation"],
            "https://github.com/zampix1/alexa-surface-manager-public",
        )
        self.assertEqual(
            manifest["issue_tracker"],
            "https://github.com/zampix1/alexa-surface-manager-public/issues",
        )
        self.assertTrue(manifest.get("version"))

    def test_service_catalog_stays_at_60(self) -> None:
        import yaml

        with zipfile.ZipFile(self.zip_path) as zf:
            services = yaml.safe_load(
                zf.read("custom_components/alexa_surface_manager/services.yaml")
            )
        self.assertEqual(len(services), EXPECTED_SERVICE_COUNT)

    def test_hacs_source_tree_matches_manual_zip(self) -> None:
        # HACS copies the source directory, without the ZIP builder's exclusions.
        # Include all of custom_components to catch a second integration too.
        tracked = subprocess.check_output(
            ["git", "ls-files", "-z", "--", "custom_components"], cwd=REPO_ROOT
        ).decode("utf-8").split("\0")
        with zipfile.ZipFile(self.zip_path) as archive:
            self.assertCountEqual(filter(None, tracked), archive.namelist())

    def test_hacs_metadata_exists_in_repository(self) -> None:
        hacs = json.loads((REPO_ROOT / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(hacs["name"], "Alexa Surface Manager")
        self.assertFalse(hacs.get("content_in_root"))
        self.assertFalse(hacs.get("zip_release"))
        self.assertFalse(hacs.get("filename"))

    def test_local_brand_assets_are_trimmed_pngs_without_metadata(self) -> None:
        import struct

        with zipfile.ZipFile(self.zip_path) as archive:
            for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
                data = archive.read("custom_components/alexa_surface_manager/brand/" + name)
                self.assertEqual(data[:8], bytes.fromhex("89504e470d0a1a0a"))
                self.assertEqual(struct.unpack_from(">II", data, 16), (size, size))
                offset, chunks = 8, []
                while offset < len(data):
                    length, chunk = struct.unpack_from(">I4s", data, offset)
                    self.assertIn(chunk, {b"IHDR", b"IDAT", b"pHYs", b"IEND"})
                    chunks.append(chunk)
                    offset += 12 + length
                self.assertEqual(offset, len(data))
                self.assertEqual((chunks[0], chunks[-1]), (b"IHDR", b"IEND"))
                self.assertIn(b"IDAT", chunks)

    def test_no_legacy_domain_in_release(self) -> None:
        # R2-B1: the legacy domain identifier must never ship in a published
        # artifact — not in entry names and not in file content.
        legacy_prefix = LEGACY_DOMAIN[:4]
        with zipfile.ZipFile(self.zip_path) as zf:
            for name in zf.namelist():
                self.assertNotIn(legacy_prefix, name.lower())
                self.assertNotIn(
                    legacy_prefix.encode(), zf.read(name).lower(),
                    f"legacy-domain residue in packaged file: {name}",
                )

    def test_version_is_consistent_everywhere(self) -> None:
        # manifest.json (authoritative), pyproject.toml, the component
        # changelog and the default ZIP filename must all agree on the
        # intended prerelease version.
        with zipfile.ZipFile(self.zip_path) as zf:
            manifest = json.loads(
                zf.read("custom_components/alexa_surface_manager/manifest.json")
            )
        self.assertEqual(manifest["version"], INTENDED_VERSION)
        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{INTENDED_VERSION}"', pyproject)
        component_changelog = (
            REPO_ROOT / "custom_components/alexa_surface_manager/CHANGELOG.md"
        ).read_text(encoding="utf-8")
        self.assertIn(f"## {INTENDED_VERSION}", component_changelog)

    def test_default_zip_filename_matches_intended_version(self) -> None:
        self.assertEqual(
            build_release_zip.default_output().name,
            f"alexa_surface_manager-{INTENDED_VERSION}.zip",
        )

    def test_migration_docs_not_in_release(self) -> None:
        # R2-B2: MIGRATION.md is repository documentation for the single
        # legacy private install; it never ships in the release artifact.
        self.assertTrue((REPO_ROOT / "MIGRATION.md").is_file())
        for name in self.names:
            self.assertNotIn("migration", name.lower())

    def test_rebuild_is_byte_identical(self) -> None:
        second = Path(self.tempdir.name) / "release-rebuild.zip"
        build_release_zip.build_zip(second)
        self.assertEqual(
            self.zip_path.read_bytes(),
            second.read_bytes(),
            "release build is not deterministic",
        )


if __name__ == "__main__":
    unittest.main()
