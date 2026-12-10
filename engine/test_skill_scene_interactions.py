"""Real Shibuya flight, material, pose, and collision contracts (not VFX tests)."""
import unittest

import numpy as np

import anime_director
import boss_ai
import combat_feel
import scene_destruction as sd
import shinjuku_duel
import skill_scene_interactions as scene
import skill_runtime
import vector_loadout
import web_bridge


class SkillSceneContract(unittest.TestCase):
    def test_native_catalogs_and_composed_carriers_resolve(self):
        skills = set().union(boss_ai.SKILL_DAMAGE_PROFILE, shinjuku_duel.SHINJUKU_SKILLS,
                             combat_feel.PROJECTILE_VISUALS, vector_loadout.PROJECTILE_CARRIERS,
                             anime_director.CHANT_LIBRARY, web_bridge.PLAYER_CAST_SKILLS.values())
        self.assertEqual(skills.difference(scene.SKILLS), set())
        for skill in scene.SKILLS:
            self.assertIsNotNone(scene.rule(skill), skill)
        self.assertIsNone(scene.rule("invented"))
        self.assertEqual(scene.rule("cleave").contact, "touch")
        self.assertEqual(scene.rule("dismantle").contact, "sweep")
        self.assertEqual(scene.rule("world_cutting_slash").contact, "plane")

    def test_cut_slab_shares_the_tilted_visual_orientation(self):
        blade = scene.SweptBlade((0,0,0),(0,0,4),2.6)
        # With the +Z shot orientation the right edge rises at 0.4 per metre.
        p = np.array([[2,.8,2], [2,-.8,2], [0,1,2], [0,0,5]])
        np.testing.assert_array_equal(blade.overlaps(p,np.full(p.shape,.05)),
                                      [True,False,False,False])


class ActualShibuyaContacts(unittest.TestCase):
    def setUp(self):
        self.b = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(self.b.close)
        self.game = self.b.game
        sd._ensure_state(self.game)
        position = self.game.rasterizer.positions
        building = next(d for d in self.b._buildings if d["pos"] == [46.,0.,24.])
        self.wall = next(v[1] for d,v in zip(self.b._buildings,self.b._building_geometry)
                         if d is building)
        self.face = self.wall[position[self.wall,0] == 38.]
        for actor in self.game.roster.actors.values():
            actor.anchor = (-125., 105.)

    def launch(self, skill, a, e):
        return self.game.combat_feel.spawn_projectile(
            "test-owner", "team_a", skill, a, e, power=110,
            dest_mode="erase", dest_radius=10, strength=1.6)

    def fly(self, count):
        for _ in range(count):
            self.game.combat_feel.step_projectiles(self.game, .04)

    def test_directed_purples_lower_only_the_already_travelled_floor(self):
        game = self.game
        for skill, z, depth in (("hollow_purple",0.,2.4),("unlimited_purple",-12.,3.2)):
            shot = self.launch(skill,(-25.,3.,z),(42.,3.,z))
            self.assertEqual(game.collision.ground_height(0,z),0.)
            self.fly(3)
            self.assertLess(shot.position[0],-17.)
            self.assertAlmostEqual(game.collision.ground_height(-20,z),-depth,places=4)
            self.assertEqual(game.collision.ground_height(-15,z),0., "ahead of the projectile")
            self.fly(18)
            self.assertGreater(shot.position[0]+25.,40.)
            self.assertAlmostEqual(game.collision.ground_height(10,z), -depth,places=4)
            self.assertEqual(game.collision.ground_height(10,z+5.5),0., "outside the corridor")
            def traces_for(z): return [p for p in game.collision.skill_ground_traces.paths if p[1]==z]
            self.assertEqual(len(traces_for(z)),1)
            self.assertAlmostEqual(traces_for(z)[0][2],shot.position[0],places=3)
            self.assertFalse(game._destruction_claimed[self.wall].any(), "off-path tower")
        ids = np.array(list(game.collision.skill_ground_traces.vector_depth))
        self.assertGreater(len(ids), 100)
        self.assertTrue((game.rasterizer.offsets[ids,1]<0).all(), "actual VEC1 positions moved")
        game.reset()
        self.assertEqual(game.collision.ground_height(10,0),0.)
        self.assertFalse(game.rasterizer.offsets[ids,1].any())

    def test_local_rewind_repairs_real_floor_and_collision_then_can_recut(self):
        g = self.game
        self.launch("hollow_purple",(-25.,3.,0),(45.,3.,0)); self.fly(20)
        g.combat_feel.projectiles.clear()
        self.assertAlmostEqual(g.collision.ground_height(0,0),-2.4)
        self.assertGreater(skill_runtime.restore_environment(g,"rewind",(0.,.14,0.),6.),0)
        self.assertAlmostEqual(g.collision.ground_height(0,0),0.)
        self.assertAlmostEqual(g.collision.ground_height(-12,0),-2.4)
        ids = np.flatnonzero(g._terrain_env_mask)
        p = g.rasterizer.positions[ids]
        ids = ids[(np.abs(p[:,0])<1)&(np.abs(p[:,2])<1)]
        self.assertGreater(len(ids),0)
        self.assertTrue(np.allclose(g.rasterizer.offsets[ids,1],0,atol=1.e-5))
        self.launch("hollow_purple",(-4.,3.,0),(18.,3.,0)); self.fly(4)
        self.assertAlmostEqual(g.collision.ground_height(0,0),-2.4)
        self.assertTrue((g.rasterizer.offsets[ids,1]<-2.).all())

    def test_restore_skill_heals_one_time_and_cannot_hit_the_enemy(self):
        b,g=self.b,self.game
        actor=b._spawn_rule_actor(shinjuku_duel.AGITO_PRESET,"sukuna")
        ally=b._duelist("ryomen_sukuna"); enemy=b._duelist("gojo_satoru")
        actor.anchor, ally.anchor, enemy.anchor = (3.,-5.),(5.,-5.),(2.,-7.)
        actor.hp-=125.; ally.hp-=125.; before=(actor.hp,ally.hp,enemy.hp)
        effect=boss_ai._apply_damage_to_actor(g,actor,enemy,"agito_deer_rct",boss_ai.resolve_profile(actor))
        self.assertEqual((effect,actor.hp-before[0],ally.hp-before[1],enemy.hp-before[2]),
                         (0.,55.,45.,0.))
        actor.anchor,ally.anchor=(31.,24.),(46.,24.)
        actor.base_y,ally.base_y=6.6-actor.center_height,6.6-ally.center_height
        hp=ally.hp
        boss_ai._apply_damage_to_actor(g,actor,enemy,"agito_deer_rct",boss_ai.resolve_profile(actor))
        self.assertEqual(ally.hp,hp,"a solid wall blocked the ally's heal")
        self.assertFalse(g._destruction_claimed[self.wall].any())

    def test_high_purple_does_not_project_a_fake_cut_onto_street(self):
        self.launch("hollow_purple",(-25.,40.,0),(40.,40.,0)); self.fly(24)
        self.assertIsNone(getattr(self.game.collision,"skill_ground_traces",None))
        self.assertFalse(self.game._destruction_claimed[self.wall].any())

    def test_world_slash_cuts_traversed_slab_but_spares_same_wall_above_below(self):
        game = self.game
        shot = self.launch("world_cutting_slash",(30.,7.,24.),(70.,7.,24.))
        self.fly(1)
        self.assertFalse(game._destruction_claimed[self.face].any(), "beyond current seam")
        self.fly(3)
        self.assertGreater(shot.position[0],38.)
        p = game.rasterizer.positions[self.face]
        hit = game._destruction_claimed[self.face]
        self.assertTrue(hit[(np.abs(p[:,1]-6.6667)<.01)&(p[:,2]==24.)].all())
        self.assertFalse(hit[(p[:,1]<3.5)|(p[:,1]>11.)].any())
        self.assertFalse(game._destruction_claimed[self.wall[game.rasterizer.positions[self.wall,0]==54.]].any())

    def test_blue_does_not_detach_anchors_and_draws_only_existing_rubble(self):
        g = self.game
        self.launch("lapse_blue",(30.,6.66,24.),(60.,6.66,24.)); self.fly(10)
        self.assertFalse(g._destruction_claimed[self.wall].any())
        self.assertFalse(g.debris_chunks)
        # Detach a real piece first, then apply the exact same field effect.
        n = scene.terrain_contact(g,"dismantle",(35.,6.66,24.),(40.,6.66,24.),(38.,6.66,24.))
        self.assertGreater(n,0)
        block = g.debris_chunks[0].blocks[0]
        before = block.velocity.copy()
        anchor = block.centroid + np.array((2.,0.,0.))
        claimed = g._destruction_claimed.copy()
        self.assertGreater(scene.actor_contact(g,"lapse_blue",anchor),0)
        self.assertGreater(np.dot(block.velocity-before,anchor-block.centroid),0.)
        np.testing.assert_array_equal(g._destruction_claimed,claimed)

    def test_cleave_must_reach_a_real_surface_and_does_not_hit_behind_it(self):
        g = self.game
        actor = self.b._duelist("ryomen_sukuna")
        target = self.b._duelist("gojo_satoru")
        actor.anchor, target.anchor = (24.,24.), (57.,24.)
        actor.base_y = 6.66 - actor.center_height
        target.base_y = 6.66 - target.center_height
        health = target.hp
        self.assertFalse(self.b._spawn_skill(actor,"cleave"))
        self.assertFalse(g._destruction_claimed[self.wall].any())
        actor.anchor = (37.,24.)
        self.assertTrue(self.b._spawn_skill(actor,"cleave"))
        self.assertTrue(g._destruction_claimed[self.face].any())
        self.assertEqual(target.hp,health)
        self.assertFalse(g._destruction_claimed[self.wall[g.rasterizer.positions[self.wall,0] == 54.]].any())

    def test_red_contact_pushes_mass_but_does_not_cut_strong_material_or_ground(self):
        g = self.game
        sd._ensure_state(g)
        p = g.rasterizer.positions
        mask = g._destructible_env_mask & ~g._bonded_mask
        weak = np.flatnonzero(mask & (g._material_min_strength<.72))
        strong = np.flatnonzero(mask & (g._material_min_strength>.72))
        # Seek neighbouring brittle and strong REAL authored samples.
        for i in strong:
            d2 = ((p[weak]-p[i])**2).sum(axis=1)
            if d2.min()<9. and p[i,1]>6.:
                contact = p[i].copy()
                j=weak[np.argmin(d2)]
                break
        else:
            self.fail("No mixed hard/fragile facade in Shibuya")
        self.assertGreater(scene.terrain_contact(g,"reversal_red",contact,contact,contact),0)
        self.assertTrue(g._destruction_claimed[j])
        self.assertFalse(g._destruction_claimed[i])
        self.assertFalse(g.collision.terrain_craters)
        self.assertTrue(g.debris_chunks)
        block = g.debris_chunks[-1].blocks[-1]
        origin = block.centroid - np.array((2.,0.,0.))
        before = block.velocity.copy()
        self.assertGreater(scene.actor_contact(g,"reversal_red",origin), 0)
        self.assertGreater(np.dot(block.velocity-before,block.centroid-origin),0.)

    def test_support_skill_line_of_sight_does_not_cross_intact_wall(self):
        self.assertTrue(scene.clear_segment(self.game,(28.,6.6,24.),(32.,6.6,24.),reach=32))
        self.assertFalse(scene.clear_segment(self.game,(31.,6.6,24.),(45.,6.6,24.),reach=32))
        self.assertFalse(scene.clear_segment(self.game,(-60.,6.6,0),(50.,6.6,0),reach=32))


if __name__ == "__main__":
    unittest.main()
