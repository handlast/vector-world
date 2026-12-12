"""Authored structural pilot, exercised through the real Three.js bridge."""
import math
import struct
import unittest

import numpy as np

import bonded_structure as bs
import scene_destruction as sd
import skill_runtime
import web_bridge


class BondedArcadeTest(unittest.TestCase):
    def setUp(self):
        self.b = b = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(b.close)
        self.g = b.game
        sd._ensure_state(self.g)
        self.assertEqual(len(self.g._bonded_assemblies), 1)
        self.a, = self.g._bonded_assemblies

    def blast(self, p, power, radius=.55, mode="blast"):
        return sd.destroy(self.g,mode,p,radius,strength=power,deform_ground=False)

    def dash(self, x):
        actor=self.b._duelist("gojo_satoru")
        actor.anchor, actor.base_y = (x,33.),0.
        return self.b.apply_command({"type":"player_dash","actor_id":actor.identifier,"yaw":0.})

    def test_load_threshold_wide_and_narrow_have_different_capacity(self):
        a=self.a
        self.assertEqual(len(a.all_ids), 60)
        self.assertEqual(len(a.members),9)
        self.assertEqual(len(set(len(ids) for ids in a.ids.values())),4)
        self.assertEqual({m.material for m in a.members.values()},{"steel","glass","concrete"})
        cap=a.joints["wide","beam2"]
        for _ in range(4):
            self.assertEqual(self.blast((-46.,5.44,28.),cap),0)
        self.assertEqual(len(a.live_edges),12)
        self.assertEqual(self.blast((-49.6,5.44,28.),cap),5)
        self.assertEqual(a.groups,{("narrow",)})
        self.assertEqual(self.blast((-46.,5.44,28.),math.nextafter(cap,math.inf)),10)
        self.assertEqual(a.groups,{("wide",),("narrow",)})

    def test_actual_sweep_and_vec1_delta_follow_glass_without_erasing_neighbors(self):
        b,g,a=self.b,self.g,self.a
        original=g.rasterizer.positions[a.ids["wide"]].copy()
        b.vector_frame(force_full=True)
        self.assertTrue(self.dash(-46.)["blocked"])
        self.assertEqual(self.blast((-47.,5.44,29.4),2.4),10)
        self.assertTrue(self.dash(-46.)["blocked"]) # intact slab still occupies the opening
        for _ in range(85):
            sd.update(g,1/60)
        frame=b.vector_frame(include_actors=False)
        magic,flags,_,n,_,_=struct.unpack_from("<6I",frame)
        self.assertFalse(flags&1)
        ids=np.frombuffer(frame,"<u4",count=n,offset=24)
        pts=np.frombuffer(frame,"<f4",count=n*3,offset=24+4*n).reshape((-1,3))
        self.assertEqual(set(ids),set(a.ids["wide"]))
        real=g.rasterizer.positions[ids]+g.rasterizer.offsets[ids]
        np.testing.assert_allclose(pts,real,atol=.001)
        self.assertGreater(np.linalg.norm(pts[0]-original[0]),2.0)
        for x,y,z in real:
            self.assertTrue(g.collision.vector_buildings.blocked(x,y,z))
        # Detaching the glass is not equivalent to clearing the path. This
        # particular fall still leaves solid glass inside the capsule sweep.
        self.assertTrue(self.dash(-46.)["blocked"])
        clip = next(point for point in real if set(a.sphere(g, point, .1, 0., 1.)) == {"wide"})
        self.assertEqual(self.blast(clip, 2.4, radius=.10, mode="erase"), len(a.ids["wide"]))
        self.assertFalse(self.dash(-46.)["blocked"])
        self.assertTrue(self.dash(-49.6)["blocked"])

    def test_only_unsupported_roof_falls_and_loose_compound_splits_again(self):
        a,g=self.a,self.g
        for key in ("Lpost","Rpost"):
            p=g.rasterizer.positions[a.ids[key][7]] # centered within this steel member
            self.blast(p,2.5,radius=.2)
            if key=="Lpost":
                self.assertTrue(all(not g._destruction_claimed[a.ids[k]].any()
                                    for k in ("beam0","beam1","beam2")))
        roof=tuple(sorted(("beam0","beam1","beam2","wide","narrow")))
        self.assertIn(roof,a.groups)
        self.assertTrue(g._destruction_claimed[a.ids["beam0"]].all())
        self.assertFalse(g._destruction_claimed[a.ids["Rfoot"]].any())
        sd.update(g,.1)
        # Pivoting about the lowest floor contact can raise one beam end;
        # assert an actual unanchored motion, not one directional component.
        self.assertGreater(float(np.linalg.norm(g.rasterizer.offsets[a.ids["beam0"]],axis=1).mean()),.10)
        # Cut just the first roof beam while the disconnected assembly is moving.
        idx=a.ids["beam0"][2];p=g.rasterizer.positions[idx]+g.rasterizer.offsets[idx]
        self.blast(p,2.3,radius=.15)
        self.assertNotIn(roof,a.groups)
        self.assertIn(("beam0",),a.groups)
        owners=[int(i) for c in g.debris_chunks for b in c.blocks for i in b.indices]
        self.assertEqual(len(owners),len(set(owners)))

    def test_reset_and_local_restore_leave_adjacent_panel_unchanged(self):
        a,g=self.a,self.g
        self.blast((-49.6,5.44,28.),1.)
        self.blast((-46.,5.44,28.),1.4)
        for _ in range(180):sd.update(g,1/60)
        self.assertEqual(skill_runtime.restore_environment(g,"rewind",(-46.,5.44,27.6),.3),10)
        self.assertTrue(g._destruction_claimed[a.ids["narrow"]].all())
        self.assertFalse(g._destruction_claimed[a.ids["wide"]].any())
        self.assertNotIn(("wide",),a.groups)
        np.testing.assert_array_equal(g.rasterizer.offsets[a.ids["wide"]],0.)
        self.assertEqual(self.blast((-46.,5.44,28.),1.4),10)
        sd.reset(g)
        self.assertEqual(a.groups,set())
        self.assertFalse(g._destruction_claimed[a.all_ids].any())
        self.assertEqual(a.live_edges,set(a.joints))


if __name__ == "__main__":
    unittest.main()
