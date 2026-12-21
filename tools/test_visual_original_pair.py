"""Exercise the real probe and CLI adapter on simulated draw calls, offline."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import unittest

if __package__:
    from .compile_visual_motion import ORIGINAL_V2, compile_pair
else:
    from compile_visual_motion import ORIGINAL_V2, compile_pair

from visual_evidence import compile_visual_motion as compile_engine_motion


# Run the injected script with a tiny draw counter. The second draw reuses
# state_seq. Moving the live node after submission must not affect the record.
PROBE = r"""
import {readFileSync} from "node:fs";
import {webcrypto as crypto} from "node:crypto";
const window = {}, segment = "tab/0", cameraMode = "player";
let playerActorId = "viewer", playerDrawReceipts, row, object, entry;
const node = {isMesh:true, uuid:"ordinary"};
const scene = {}, renderer = {domElement:{width:320,height:180}, info:{render:{calls:0}},
  renderBufferDirect(){ this.info.render.calls++; }};
const evidenceRegistry = {
  _entries:new Map(),
  measureFrame(renderer, camera, scene, meta, render) {
    render();
    return {draws:new Map([[node,1]]), meta, view:camera.matrixWorld, projection:camera.projectionMatrix,
      bindings:new Map([[entry.instanceId, {objects:[node], source:entry.sourceEventId, owner:["cast",null]}]])};
  }
};
const __vwDiag = {
  frameHistory: q=>q ? {status:"ok",frames:[structuredClone(row)]} : {enabled:true, segment},
  withRenderedFrame: f=>f(),
  quickObserve: async ()=>{
    node.matrixWorld.elements[12]=999;
    return {frame_id:{...row, terrain_version:1}, snapshot_status:"matched_frame",
      terrain_provenance:row.terrain_provenance, objects:[object]};
  }
};
eval(readFileSync("visual_original_pair_probe.js","utf8"));
const world=x=>[1,0,0,0, 0,1,0,0, 0,0,1,0, x,0,-4,1];
async function take(n, id="subject", viewer="viewer", after=0) {
  playerActorId=viewer;
  object={id, event_id:"event", source_event_id:"event", cast_id:"cast", phase:"flight",
          render_state:"submitted_isolated"};
  entry={instanceId:id, sourceEventId:"event", phase:"flight", isolatedTargetOnly:true,
         nodes:[{traverse:f=>f(node)}]};
  evidenceRegistry._entries=new Map([[id,entry]]);
  const meta={epoch:1, render_frame_id:n, state_seq:7, rendered_terrain_version:1, state_terrain_version:1,
    terrain_alignment:"matched",terrain_provenance:{status:"matched",reason:null,scene_id:"room",applied_state_seq:6}};
  const eye=world(-0); eye[14]=0;
  const p=[1,0,0,0, 0,2,0,0, 0,0,-1.01,-1, 0,0,-0.2,0];
  const camera={matrixWorld:{elements:eye}, projectionMatrix:{elements:p}};
  node.matrixWorld={elements:world(n)};
  playerDrawReceipts=evidenceRegistry.measureFrame(renderer,camera,scene,meta,
    ()=>renderer.renderBufferDirect(camera,scene,null,null,node));
  row={...meta, segment, page_ms:n*1.25, camera:{mode:cameraMode,world:eye,projection:p,viewport_px:[320,180]}};
  return window.readOriginalDraw({waitMs:1000,after});
}
console.log(JSON.stringify([await take(11), await take(12, "subject","viewer",11),
  await take(12,"different"), await take(12,"subject","other")]));
"""


class OriginalDrawReceipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = subprocess.check_output(["node", "--input-type=module", "-e", PROBE],
                                       cwd=Path(__file__).parent, text=True)
        cls.a, cls.b, cls.other, cls.observer = json.loads(data)

    def compile(self, b):
        return compile_pair(dict(schema=ORIGINAL_V2, fixture="visual_fixture", frames=[self.a, b]))

    def test_actual_probe_captures_submitted_pose(self):
        result = self.compile(self.b)
        self.assertEqual(result["status"], "CONFIRMED", result.get("reason"))
        self.assertEqual(result["clocks"]["state_seq_delta"], 0)
        self.assertEqual(result["motion"]["submitted"]["common_delta_m"], [1, 0, 0])
        self.assertEqual(result["evidence"]["geometry_sha256"], "matched")
        self.assertEqual(result["pixel_contribution"], "UNKNOWN")

    def test_cli_uses_engine_v2_compiler(self):
        fixture = dict(schema=ORIGINAL_V2, fixture="visual_fixture", frames=[self.a, self.b])
        result = compile_engine_motion(fixture)
        self.assertEqual(result["status"], "CONFIRMED")
        self.assertEqual(result, self.compile(self.b))

    def test_wrong_draw_object_observer_and_stale_geometry(self):
        for invalid in (self.a, self.other, self.observer):
            self.assertEqual(self.compile(invalid)["status"], "UNKNOWN")
        for change in (
            lambda b: b.pop("draw_receipt"),
            lambda b: b.update(draw_receipt=self.a["draw_receipt"]),
            lambda b: b["draw_receipt"].update(instance_id="wrong"),
            lambda b: b["draw_receipt"].update(geometry_sha256=""),
            lambda b: b["draw_receipt"].update(applied_state_seq=7),
            lambda b: b["draw_receipt"].update(part_ids=[]),
            lambda b: b["object"].update(cast_id="wrong"),
            lambda b: b.update(object=self.a["object"]),
            lambda b: b["frame"]["camera"]["world"].__setitem__(12,2),
            lambda b: b["frame"]["camera"]["projection"].__setitem__(0,2),
            lambda b: b["frame"].update(page_ms=100),
        ):
            with self.subTest(line=change.__code__.co_firstlineno):
                b = deepcopy(self.b)
                change(b)
                report = self.compile(b)
                self.assertEqual(report["status"], "UNKNOWN")
                self.assertIsNone(report["motion"])
