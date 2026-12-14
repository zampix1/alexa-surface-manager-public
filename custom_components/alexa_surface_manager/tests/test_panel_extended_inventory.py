"""Run the actual panel logic with synthetic compact pages and no HA session."""

import runpy
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "node not available")
class ExtendedInventoryPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = runpy.run_path(str(Path(__file__).resolve().parents[1] / "panel_js.py"))["PANEL_JS"]
        cls.js = source[:source.index('    document.querySelectorAll("[data-open-expert]")')]

    def run_panel(self, scenario):
        harness = r"""
        const assert = require("node:assert/strict");
        const mask = i => "sha1:" + i.toString(16).padStart(12, "0");
        const endpoints = Array.from({length:501}, (_,i) => ({
          endpoint_id_masked:mask(i), name:"Device "+i, entity_id:"switch.test_"+i
        }));
        const groups = endpoints.map((e,i) => ({group_id_masked:mask(i+600), name:"Room "+i, member_count:1}));
        const members = groups.map((g,i) => ({group_id_masked:g.group_id_masked, member_id_masked:mask(i)}));
        const full = {groups, members, endpoints};
        const slice = page => Object.fromEntries(Object.entries(full).map(([k,rows])=>[k,rows.slice(page*250,page*250+250)]));
        const calls = [];
        let serial = 0, intercept = () => {};
        function install() {
          const inventory = {file:"inventory_20261201_110000.json", available:true, generated_at:new Date().toISOString(),
            revision:(++serial).toString(16).padStart(64,"0"), max_panel_rows:250, groups_complete:true,
            endpoints_complete:true, counts:{endpoints:501, groups:501, members:501}, data:slice(0)};
          state.data = {reports:{inventory}};
          return inventory;
        }
        authFetch = async url => {
          const q = new URL(url,"https://panel.invalid").searchParams;
          const {file,revision,counts} = state.data.reports.inventory;
          const page = Number(q.get("inventory_page"));
          assert.equal(q.get("revision"),revision);
          assert.equal(q.get("file"),file);
          calls.push(page);
          const body = structuredClone({file,revision,counts,page,page_size:250,data:slice(page)});
          const status = intercept(body) || 200;
          return {ok:status===200, status, text:async()=>JSON.stringify(body)};
        };
        """
        script = self.js + harness + "\n(async()=>{\n" + scenario + """
        })().then(()=>console.log("done")).catch(error=>{console.error(error);process.exitCode=1;});
        """
        result = subprocess.run(["node", "-"], input=script, capture_output=True,
                                text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-2500:])
        self.assertEqual(result.stdout.strip(), "done")

    def test_all_pages_share_one_read_and_never_expand_other_reports(self):
        self.run_panel(r"""
        const original = install();
        const loading = ensureInventoryPages();
        assert.equal(deviceInventory(),null);
        await Promise.all([loading,ensureInventoryPages()]);
        const inv = deviceInventory();
        assert.equal(inv.devices.length,501);
        assert.equal(inv.rooms.length,501);
        assert.equal(original.data.endpoints.length,250);
        assert.equal(inv.assignments.get(mask(500)).size,1);
        assert.equal(filterDevices(inv.devices,"room 500",false)[0].entity_id,"switch.test_500");
        state.data.reports.inventory = structuredClone(original);
        await ensureInventoryPages(original);
        assert.equal(deviceInventory().devices.length,501);
        assert.deepEqual(calls,[0,1,2]);
        install().generated_at = new Date(0).toISOString();
        await ensureInventoryPages();
        assert.equal(deviceInventory(),null);
        assert.equal(calls.length,3);
        """)

    def test_mixed_pages_conflicts_and_missing_evidence_block_edits(self):
        self.run_panel(r"""
        for (const corrupt of [
          b=>{b.revision = "a".repeat(64)}, b=>{b.page=0}, b=>{b.file+="x"},
          b=>{b.data.groups=[]}, b=>{b.counts.endpoints--}, b=>{b.page_size=1},
          b=>{b.data.endpoints[0]=endpoints[0]}, b=>{b.data.members[0]=members[0]},
          b=>{b.data.members[0].group_id_masked=mask(3000)}, b=>{b.data.groups[0].member_count++},
          b=>409, b=>{throw Error("offline")}
        ]) {
          install();
          intercept = b => b.page === 2 ? corrupt(b) : undefined;
          await ensureInventoryPages();
          assert.equal(deviceInventory(),null);
          assert.equal(usableGroupInventory(editorInventoryReport()),false);
          assert.ok(inventoryMessage());
        }
        intercept = () => {};
        install();
        await ensureInventoryPages();
        assert.equal(deviceInventory().devices.length,501);
        """)

    def test_revision_changed_in_flight_discards_old_result(self):
        self.run_panel(r"""
        install();
        const first = ensureInventoryPages();
        const next = install();
        await first;
        assert.equal(deviceInventory(),null);
        await ensureInventoryPages();
        assert.equal(deviceInventory().revision,next.revision);
        assert.deepEqual(calls,[0,0,1,2]);
        """)

    def test_aliases_exact_ids_and_qualified_homonyms(self):
        self.run_panel(r"""
        Object.assign(endpoints[0],{name:"Luce_caffè",entity_id:"light.reader_lamp",manufacturer:"Demo"});
        Object.assign(endpoints[1],{name:"Lampada",entity_id:"light.reader_wall",manufacturer:"Demo"});
        Object.assign(endpoints[2],{name:"Spot",legacy_name:"Spot",entity_id:null});
        Object.assign(endpoints[499],{name:"Spot LED",endpoint_name:"Spot",entity_id:null});
        Object.assign(endpoints[500],{name:"Luce_caffè",entity_id:"light.reader_twin",manufacturer:"Demo"});
        install();
        await ensureInventoryPages();
        const {devices} = deviceInventory();
        const duplicates = filterDevices(devices,"",true);
        assert.equal(duplicates.length,4);
        const qualified = filterDevices(devices,"CAFFE luce",true);
        assert.equal(qualified.length,2);
        assert.ok(qualified.every(e=>!e.ambiguous && e.label.includes(e.entity_id)));
        assert.deepEqual(filterDevices(devices,"light.reader_lamp",false).map(e=>e.name),["Luce_caffè"]);
        assert.deepEqual(duplicates.filter(e=>e.ambiguous).map(e=>e.name),["Spot"]);
        assert.equal(duplicates.find(e=>e.name==="Spot LED").sharedAlias,"Spot");
        assert.ok(!deviceProposalWith(duplicates.find(e=>e.ambiguous)));
        function deviceProposalWith(e) {
          globalThis.document = {getElementById:()=>({value:e.endpoint_id_masked,dataset:{revision:deviceInventory().revision}})};
          return deviceProposal(deviceInventory());
        }
        """)

    def test_move_requires_new_destination_on_last_page_before_removal(self):
        self.run_panel(r"""
        install();
        await ensureInventoryPages();
        const addition = {ok:true,endpointMask:mask(500),groupMask:mask(1100),groupName:"Room 500",entity:"switch.test_500"};
        const removal = {deviceChange:{},data:{name:"Device 500",entity_id:"switch.test_500",group_name:"Room 0"}};
        runAction = async service=>{
          assert.equal(service,"refresh_inventory");
          install();
          await ensureInventoryPages();
          return {ok:true,observed:true,operation_ok:true};
        };
        assert.ok((await verifyQueuedTargetMembership(addition,removal)).ok);
        members[500].member_id_masked = mask(7000);
        const rejected = await verifyQueuedTargetMembership(addition,removal);
        assert.equal(rejected.reason,"target_group_membership_not_verified");
        intercept = b => b.page === 2 ? 409 : 200;
        assert.equal((await verifyQueuedTargetMembership(addition,removal)).ok,false);
        """)
