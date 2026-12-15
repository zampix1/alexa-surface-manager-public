"""Read-only workflow snapshot isolation and mutation freshness, no network."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import unittest
from unittest.mock import AsyncMock

from test_mutation_selectors import client_module as cm, RecordingClient


def observation(number=1):
    return {"generated_at": str(number), "endpoints": [{"name": "Example"}],
            "groups": [], "members": [], "query_status": {"device_groups_complete": True}}


class InventorySnapshotScopeTest(unittest.IsolatedAsyncioTestCase):
    def client(self):
        client = cm.AlexaCloudClient(None)
        client._async_fetch_inventory_from_cloud = AsyncMock(side_effect=[observation(n) for n in range(1, 30)])
        return client

    async def test_eighteen_read_builders_share_one_observation(self):
        client = self.client()
        with client.inventory_snapshot_scope():
            reports = [await client.async_fetch_inventory() for _ in range(18)]
        self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 1)
        self.assertEqual({r["generated_at"] for r in reports}, {"1"})

    async def test_individual_calls_always_read_cloud(self):
        client = self.client()
        one = await client.async_fetch_inventory()
        two = await client.async_fetch_inventory()
        self.assertNotEqual(one["generated_at"], two["generated_at"])
        self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 2)

    async def test_consumer_cannot_mutate_shared_snapshot(self):
        client = self.client()
        with client.inventory_snapshot_scope():
            one = await client.async_fetch_inventory()
            one["endpoints"][0]["name"] = "Changed"
            one["groups"].append({"name": "Injected"})
            two = await client.async_fetch_inventory()
        self.assertEqual(two, observation())

    async def test_scope_exit_invalidates_observation(self):
        client = self.client()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
        with client.inventory_snapshot_scope():
            second = await client.async_fetch_inventory()
        self.assertEqual(second["generated_at"], "2")

    async def test_scope_exception_restores_fresh_reads(self):
        client = self.client()
        with self.assertRaisesRegex(RuntimeError, "synthetic"):
            with client.inventory_snapshot_scope():
                await client.async_fetch_inventory()
                raise RuntimeError("synthetic")
        self.assertEqual((await client.async_fetch_inventory())["generated_at"], "2")

    async def test_failed_fetch_is_not_cached(self):
        client = self.client()
        client._async_fetch_inventory_from_cloud = AsyncMock(side_effect=[cm.HomeAssistantError("synthetic"), observation(2)])
        with client.inventory_snapshot_scope():
            with self.assertRaises(cm.HomeAssistantError):
                await client.async_fetch_inventory()
            self.assertEqual((await client.async_fetch_inventory())["generated_at"], "2")
            self.assertEqual((await client.async_fetch_inventory())["generated_at"], "2")
        self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 2)

    async def test_client_accounts_cannot_share_snapshot(self):
        client, other = self.client(), self.client()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
            await other.async_fetch_inventory()
            await other.async_fetch_inventory()
            await client.async_fetch_inventory()
        self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 1)
        self.assertEqual(other._async_fetch_inventory_from_cloud.await_count, 2)

    async def test_concurrent_workflows_are_isolated(self):
        client = self.client()
        async def run():
            with client.inventory_snapshot_scope():
                first = await client.async_fetch_inventory()
                await asyncio.sleep(0)
                second = await client.async_fetch_inventory()
                self.assertEqual(first, second)
                return first["generated_at"]
        self.assertEqual(set(await asyncio.gather(run(), run())), {"1", "2"})
        self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 2)

    async def test_concurrent_readers_use_one_fetch(self):
        client = self.client()
        async def fetch():
            await asyncio.sleep(0)
            return observation()
        client._async_fetch_inventory_from_cloud = AsyncMock(side_effect=fetch)
        with client.inventory_snapshot_scope():
            reports = await asyncio.gather(*(client.async_fetch_inventory() for _ in range(5)))
        self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 1)
        self.assertTrue(all(r == observation() for r in reports))

    async def test_child_task_cannot_reuse_closed_scope(self):
        client = self.client()
        gate = asyncio.Event()
        async def child():
            await gate.wait()
            return await client.async_fetch_inventory()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
            task = asyncio.create_task(child())
        gate.set()
        self.assertEqual((await task)["generated_at"], "2")

    async def test_nested_scope_does_not_restore_older_snapshot(self):
        client = self.client()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
            with client.inventory_snapshot_scope():
                self.assertEqual((await client.async_fetch_inventory())["generated_at"], "2")
            self.assertEqual((await client.async_fetch_inventory())["generated_at"], "3")

    async def test_fresh_verification_disables_scope_reuse(self):
        client = self.client()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
            self.assertEqual((await client.async_fetch_inventory_fresh())["generated_at"], "2")
            self.assertEqual((await client.async_fetch_inventory())["generated_at"], "3")

    async def test_other_client_mutation_also_invalidates_active_observation(self):
        client, other = self.client(), self.client()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
            await other.async_fetch_inventory_fresh()
            self.assertEqual((await client.async_fetch_inventory())["generated_at"], "2")

    async def test_nested_other_client_scope_does_not_restore_older_observation(self):
        client, other = self.client(), self.client()
        with client.inventory_snapshot_scope():
            await client.async_fetch_inventory()
            with other.inventory_snapshot_scope():
                await other.async_fetch_inventory()
                await client.async_fetch_inventory_fresh()
            self.assertEqual((await client.async_fetch_inventory())["generated_at"], "3")

    async def test_every_selecting_mutator_bypasses_an_existing_snapshot(self):
        calls = [
            lambda c: c.async_rename_endpoint({"name": "Old"}, "New", expected_current_name=None, execute=False, allow_multiple=False),
            lambda c: c.async_rename_group({"group_name": "Room"}, "New", expected_current_name=None, execute=False),
            lambda c: c.async_delete_group({"group_name": "Room"}, expected_current_name="Room", confirm=True, execute=False),
            lambda c: c.async_update_group_membership({"group_name": "Room"}, {"name": "Old"}, "ADD", execute=False, allow_multiple_endpoints=False),
            lambda c: c.async_delete_endpoint({"name": "Old"}, expected_current_name="Old", confirm=True, execute=False, allow_multiple=False),
        ]
        for call in calls:
            with self.subTest(call=call):
                source = RecordingClient()
                client = cm.AlexaCloudClient(None)
                client._async_fetch_inventory_from_cloud = AsyncMock(return_value=deepcopy(source.inventory))
                with client.inventory_snapshot_scope():
                    await client.async_fetch_inventory()
                    await call(client)
                    await client.async_fetch_inventory()
                self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 3)

    async def test_raw_membership_and_discovery_paths_invalidate_scope(self):
        for operation in ("raw", "discovery"):
            with self.subTest(operation=operation):
                client = self.client()
                with client.inventory_snapshot_scope():
                    await client.async_fetch_inventory()
                    if operation == "raw":
                        await client.async_update_group_membership_by_ids("group-example", ["endpoint-example"], "ADD", execute=False)
                    else:
                        await client.async_start_discovery(skill_id="example", skill_stage="LIVE", request_id="example", pams_partner_id=None, execute=False)
                    await client.async_fetch_inventory()
                self.assertEqual(client._async_fetch_inventory_from_cloud.await_count, 2)

    async def test_real_cloud_reader_does_not_cache_partial_or_graphql_error(self):
        for failure in ("partial", "graphql"):
            with self.subTest(failure=failure):
                client = cm.AlexaCloudClient(None)
                login = type("Login", (), {"close": AsyncMock()})()
                client._async_login = AsyncMock(return_value=login)
                async def gql(login, query, **kwargs):
                    if query == cm.ENDPOINTS_QUERY:
                        body = {"data": {"endpoints": {"items": []}}}
                        if failure == "graphql":
                            body["errors"] = [{"message": "synthetic error"}]
                    else:
                        body = {"data": {"listDeviceGroups": {"deviceGroups": [], "completeResult": failure != "partial"}}}
                    return {"ok": True, "status": 200, "body": body}
                client._async_gql = AsyncMock(side_effect=gql)
                with client.inventory_snapshot_scope():
                    for _ in range(2):
                        with self.assertRaises(cm.HomeAssistantError):
                            await client.async_fetch_inventory()
                self.assertEqual(client._async_gql.await_count, 4)


if __name__ == "__main__":
    unittest.main()
