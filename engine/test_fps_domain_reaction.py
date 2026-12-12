"""Exercise the real FPS key -> director release -> autonomous field -> HUD, and exact scene range."""
import unittest
import numpy as np
import scene_destruction as sd
from web_bridge import ArenaBridge


class DomainCounterTests(unittest.TestCase):
    def test_fps_five_late_target_commit_does_not_consume_counter_turn(self):
        b = ArenaBridge("shibuya_crossing")
        self.addCleanup(b.close)
        g,s = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
        dm = b.game.domain_manager
        cmd = {"type":"player_control","actor_id":g.identifier,"active":True}
        for frame in range(32):
            if frame % 6 == 0:b.apply_command(cmd)
            b.advance(1/30)
        self.assertTrue(b.apply_command({**cmd,"skill_key":"5"})["ok"])
        for i in range(180):
            if i%6==0:b.apply_command(cmd)
            b.advance(1/30)
            if g.identifier in dm.active:break
        self.assertIn(g.identifier,dm.active)
        self.assertNotIn(s.identifier,dm.active)
        # Rival is already committed to a (now absent) third target. Before
        # the fix the stale-target continue consumed this exact reactive turn.
        s._committed_ai_target=("cleave","departed-other-actor")
        s.ai_pending_skill="cleave";s.ai_telegraph=.6
        s.ai_cooldown=1.;s.stagger_remaining=0.
        remaining=dm.actor_status(s)["energy"]["current"]
        b.advance(1/30)
        p=b.public_state(); fields=p["domains"]
        self.assertEqual({d["id"] for d in fields},{"unlimited_void","malevolent_shrine"})
        self.assertTrue(all(d["clashing"] for d in fields))
        self.assertEqual({d["side"] for d in fields},{"A","B"})
        self.assertEqual(sum(d["clash_percent"] for d in fields),100)
        self.assertEqual(sum(e["kind"]=="clash_start" for e in p["domain_events"]),1)
        self.assertEqual(s.ai_pending_skill,"");self.assertIsNone(s._committed_ai_target)
        energy=dm.actor_status(s)["energy"]
        self.assertAlmostEqual(remaining-energy["current"],energy["domain_cost"])
        self.assertFalse(dm.is_furnace_charging(s.identifier))

    def test_real_reaction_waits_for_control_resource_and_overlap(self):
        b=ArenaBridge("shibuya_crossing");self.addCleanup(b.close)
        g,s=b._duelist("gojo_satoru"),b._duelist("ryomen_sukuna")
        dm=b.game.domain_manager
        b.apply_command({"type":"player_control","actor_id":g.identifier,"active":True})
        self.assertTrue(b.apply_command({"type":"cast_skill","actor_id":g.identifier,"skill":"unlimited_void"})["ok"])
        # Prevent prior Void exposure in this eligibility-only case: stand
        # outside its sure-hit sphere but within overlap of a counter-domain.
        s.anchor=(g.anchor[0]+44.,g.anchor[1]);s.time_lock_remaining=1.;b.advance(.02)
        def reason():
            return next(a["domain_status"]["counter_reason"] for a in b.public_state()["actors"] if a["id"]==s.identifier)
        self.assertEqual(reason(),"locked");self.assertIsNone(dm.clash)
        s.time_lock_remaining=0.; s.stagger_remaining=.8;b.advance(.02)
        self.assertEqual(reason(),"staggered");self.assertIsNone(dm.clash)
        s.stagger_remaining=0.;s.domain_burnout=2.;b.advance(.02)
        self.assertEqual(reason(),"ct_burnout");self.assertIsNone(dm.clash)
        s.domain_burnout=0.;s._domain_energy_spent=9999.;b.advance(.02)
        self.assertEqual(reason(),"insufficient_energy");self.assertIsNone(dm.clash)
        s._domain_energy_spent=0.;base=s.anchor;s.anchor=(200.,200.);b.advance(.02)
        self.assertEqual(reason(),"out_of_range");self.assertIsNone(dm.clash)
        s.anchor=base;b.advance(.02);self.assertIsNotNone(dm.clash)

    def test_scene_vectors_at_outer_rim_cut_but_overlap_outside_and_water_spared(self):
        b=ArenaBridge("shibuya_crossing");self.addCleanup(b.close)
        game=b.game;dm=game.domain_manager
        g,s=b._duelist("gojo_satoru"),b._duelist("ryomen_sukuna")
        s.anchor=(0.,0.);g.anchor=(-25.,0.);s.base_y=g.base_y=0.
        sd._ensure_state(game)
        shrine=dm.expand(game,s);void=dm.expand(game,g)
        self.assertIsNotNone(dm.clash)
        pos=game.rasterizer.positions[:len(game._destructible_env_mask)]
        d=np.linalg.norm(pos-shrine.center,axis=1);v=np.linalg.norm(pos-void.center,axis=1)
        static=game._destructible_env_mask & ~game._bonded_mask
        clear=static & (d>31.) & (d<42.) & (v>26.)
        shielded=static & (d<42.) & (v<26.)
        outside=static & (d>42.01)
        self.assertTrue(clear.any() and shielded.any() and outside.any())
        packets=[]
        for _ in range(4):
            dm.update(game,.65)
            packets.append(next(d for d in b.public_state()["domains"] if d["id"]=="malevolent_shrine")["environment_cut"])
        claimed=game._destruction_claimed[:len(pos)]
        self.assertGreater(np.count_nonzero(claimed&clear),0)
        self.assertFalse(np.any(claimed&shielded))
        self.assertFalse(np.any(claimed&outside))
        self.assertFalse(np.any(claimed&game._terrain_env_mask))
        self.assertEqual(shrine.dust_fuel,0.)
        self.assertEqual([p["pulse"] for p in packets],[1,2,3,4])
        self.assertTrue(all(len(p["contacts"])<=4 for p in packets))
        self.assertTrue(any(p["affected"] and p["contacts"] for p in packets))
        for point in [pt for p in packets for pt in p["contacts"]]:
            self.assertLessEqual(np.linalg.norm(point-np.asarray(shrine.center)),42.0001)
            self.assertGreater(np.linalg.norm(point-np.asarray(void.center)),26.)
        self.assertTrue(b.vector_frame(include_actors=False))


if __name__=="__main__":unittest.main()
