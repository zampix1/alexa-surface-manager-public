"""Verify unique local AMP selection and request binding without a cloud session."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import _make, fa
from alexa_surface_manager import client as cloud
from alexa_surface_manager.panel_evidence import PanelRejected, capture_panel_report


def _entry(email="first@example.org", entry_id="entry-a", url="example.org"):
    return {
        "domain": "alexa_media",
        "entry_id": entry_id,
        "title": "Synthetic account",
        "data": {"email": email, "url": url},
    }


class AccountSelectionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        hass, _, config, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.path = Path(config, ".storage", "core.config_entries")
        self.path.parent.mkdir()
        self.client = cloud.AlexaCloudClient(hass)

    def write(self, *entries):
        self.path.write_text(json.dumps({"data": {"entries": entries}}), encoding="utf-8")

    async def test_exact_email_only_even_when_other_fields_mention_it(self):
        second = _entry("second@example.org", "entry-b")
        misleading = _entry()
        misleading["title"] = "second@example.org"
        misleading["data"].update(oauth={"description": "second@example.org"}, notes="second@example.org")
        self.write(misleading, second)
        self.client.account = "  SECOND@example.org "
        self.assertEqual(self.client._find_alexa_media_entry(), second)
        self.write(misleading)
        for value in ("second@example.org", "first@", "org", "entry-a", "  ", 42):
            self.client.account = value
            with self.subTest(selector=value), self.assertRaises(fa.HomeAssistantError):
                await self.client.async_account_identity()

    async def test_duplicate_matches_are_never_resolved_by_order_or_disclosed(self):
        self.write(_entry(), _entry("FIRST@example.org", "entry-b", "example.net"))
        with patch.object(cloud, "AlexaLogin") as login:
            for value in (None, "", "first@example.org"):
                self.client.account = value
                with self.subTest(selector=value), self.assertRaises(fa.HomeAssistantError) as error:
                    await self.client._async_login()
                for private in ("Synthetic account", "entry-a", "entry-b", "example.org", "example.net"):
                    self.assertNotIn(private, str(error.exception))
            login.assert_not_called()

    async def test_missing_disabled_and_incomplete_entries_fail_before_login(self):
        with patch.object(cloud, "AlexaLogin") as login:
            for entries in ([], [{**_entry(), "disabled_by": "user"}], [_entry(url="")],
                            [_entry(email="  ")], [{**_entry(), "data": None}]):
                self.write(*entries)
                with self.subTest(entries=entries), self.assertRaises(fa.HomeAssistantError):
                    await self.client._async_login()
            login.assert_not_called()

    async def test_unreadable_storage_errors_do_not_expose_paths_or_contents(self):
        for content in (None, "invalid", "null", '{"data":{"entries":{}}}'):
            if content is not None:
                self.path.write_text(content, encoding="utf-8")
            with self.subTest(content=content), self.assertRaises(fa.HomeAssistantError) as error:
                await self.client.async_account_identity()
            self.assertNotIn(str(self.path), str(error.exception))
            self.assertNotIn("invalid", str(error.exception))

    async def test_identity_survives_credential_refresh_but_expires_on_reload(self):
        entry = _entry()
        self.write(entry)
        identity = await self.client.async_account_identity()
        self.assertRegex(identity, r"^[a-f0-9]{64}$")
        entry["data"]["oauth"] = {"generation": 2}
        self.write(entry)
        self.assertEqual(identity, await self.client.async_account_identity())
        reloaded = cloud.AlexaCloudClient(self.client.hass)
        self.assertNotEqual(identity, await reloaded.async_account_identity())

    async def test_account_switch_during_request_invalidates_login_before_session_creation(self):
        self.write(_entry())
        identity = await self.client.async_account_identity()
        with capture_panel_report("rename_endpoint", account=identity), patch.object(cloud, "AlexaLogin") as login:
            for entry in (_entry(entry_id="entry-b"), _entry(email="second@example.org"), _entry(url="example.net")):
                self.write(entry)
                with self.subTest(entry=entry), self.assertRaisesRegex(PanelRejected, "panel_account_changed"):
                    await self.client._async_login()
            login.assert_not_called()

    async def test_capture_requires_successful_report_write(self):
        with capture_panel_report("inventory") as evidence:
            with patch.object(Path, "write_text", side_effect=OSError):
                with self.assertRaises(OSError):
                    await self.client.async_write_report("inventory", {"status": "unwritten"}, "reports")
            self.assertFalse(evidence.file)
            self.assertIsNone(evidence.report)
            result = await self.client.async_write_report("inventory", {"status": "recorded"}, "reports")
            self.assertEqual(evidence.file, Path(result).name)
            self.assertEqual(evidence.report, {"status": "recorded"})
