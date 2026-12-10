"""Server-led traversal: real Web commands, VEC1 walls and actual projectile HP."""
import math
import unittest
from contextlib import contextmanager
import numpy as np

import boss_ai
import vertical_traversal as traversal
from web_bridge import ArenaBridge


class VerticalTraversalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge('shibuya_crossing')
        cls.addClassCleanup(cls.bridge.close)

    def setUp(self):
        self.game = self.bridge.game
        self.gojo = self.bridge._duelist('gojo_satoru')
        self.sukuna = self.bridge._duelist('ryomen_sukuna')
        self.game.combat_feel.projectiles.clear()
        self.bridge.director.reset()
        self.game.domain_manager.active.clear()
        for a, x in ((self.gojo,-12.),(self.sukuna,12.)):
            self.place(a,x,-4.)
            a.ai_telegraph = a._dodge_cd = a.stagger_remaining = a.time_lock_remaining = a.freeze_remaining = 0.
            a.ai_pending_skill = ''
            a._player_controlled = False
            a.hp = a.max_hp
            a._tactical_active_timer = 0.

    def place(self, a, x, z):
        a.anchor = x,z
        a.base_y = self.game.collision.support_height(x,0,z)
        a._traverse_in_air = False
        a._traverse_ready_at = -1
        a._jump_vy = 0.

    def command(self, a=None, **args):
        return self.bridge.apply_command(dict(type='player_traverse',actor_id=(a or self.gojo).identifier,**args))

    def control(self,a):
        return self.bridge.apply_command(dict(type='player_control',actor_id=a.identifier,active=True))

    @contextmanager
    def ceiling(self,a,height):
        # Place an actual existing movable vector above the capsule's head;
        # original hash cell is far away, so this also tests moving-debris lookup.
        raster = self.game.rasterizer
        mask = self.bridge._vector_solid
        i = int(np.flatnonzero(mask & (raster.positions[:len(mask),0] > 40))[0])
        h = self.bridge._vector_half_sizes[i]
        previous = raster.offsets[i].copy(), bool(self.game.slash_system.claimed[i])
        x,z = a.anchor
        raster.offsets[i] = np.array([x,height+h,z])-raster.positions[i]
        self.game.slash_system.claimed[i] = True
        try:
            yield i
        finally:
            raster.offsets[i], self.game.slash_system.claimed[i] = previous

    def test_live_bridge_press_steps_rises_and_lands_without_retrigger(self):
        a=self.gojo
        self.assertEqual(self.command()['reason'],'not_controlled')
        self.control(a)
        self.sukuna.freeze_remaining=10.
        start, h = a.anchor,a.base_y
        ack = self.command(yaw=-math.pi/2)
        self.assertEqual(ack['mode'],'air_step')
        self.assertFalse(self.command()['ok'])
        heights=[]
        for i in range(100):
            self.bridge.advance(.02)
            state = next(s for s in self.bridge._serialize_actors() if s['id']==a.identifier)
            heights.append(state['pos'][1])
            if i == 10:
                self.assertEqual(self.command(y=10000)['reason'],'cooldown')
        self.assertGreater(max(heights),h+3.)
        self.assertAlmostEqual(a.base_y,self.game.collision.support_height(a.anchor[0], a.base_y, a.anchor[1]),places=2)
        self.assertGreater(a.anchor[0],start[0]+2.)
        self.assertLess(a.anchor[0],start[0]+4.)
        self.assertFalse(a._traverse_in_air)
        self.assertFalse(self.bridge.invincible_until)

    def test_facade_impulse_and_no_remote_rooftop_warp(self):
        a=self.gojo
        self.place(a,35.52,24.);self.control(a)
        result=self.command(forward=1,strafe=.3,yaw=-math.pi/2)
        self.assertEqual(result['mode'],'wall_run')
        previous=a.base_y
        for i in range(14):
            boss_ai._step_vertical_physics(self.game,a,.02)
            self.assertLess(a.anchor[0],36.)
            # Gradual real ascent; never inside the western facade.
            self.assertLess(a.base_y-previous,1.)
            previous=a.base_y
        self.assertGreater(a.base_y,8.)
        self.assertGreater(a.anchor[1],24.3)  # tangential travel along wall, not through it
        self.place(a,0.,-4.)
        self.assertFalse(boss_ai._start_roof_approach(self.game,a,46.,45.,24.,[]))
        self.assertEqual(a.anchor,(0.,-4.))

    def test_actual_ceiling_clips_and_destroyed_ceiling_reopens_route(self):
        a=self.sukuna
        self.control(a); sw=traversal.sweep_for(self.game,a)
        h,feet=sw.head-sw.feet,a.base_y
        with self.ceiling(a,sw.head+.4) as i:
            self.assertEqual(self.command(a)['reason'],'low_ceiling')
            r=self.game.rasterizer
            r.active[i]=False
            try:
                self.assertTrue(self.command(a)['ok'])
            finally:
                r.active[i]=True
            a._traverse_drive=0.
            for _ in range(4):
                boss_ai._step_vertical_physics(self.game,a,.02)
                self.assertLessEqual(a.base_y + h,feet+h+.4)
            self.assertLessEqual(a._jump_vy,0.)

    def test_control_loss_cancels_powered_ascent_but_preserves_gravity(self):
        a=self.sukuna;self.control(a)
        a.stagger_remaining=.5
        self.assertEqual(self.command(a)['reason'],'immobilized')
        a.stagger_remaining=0
        self.assertTrue(self.command(a)['ok'])
        boss_ai._step_vertical_physics(self.game,a,.05)
        peak=a.base_y
        a.time_lock_remaining=.3
        boss_ai.step_all(self.game,.04)
        self.assertLess(a.base_y,peak)
        self.assertEqual(a._traverse_drive,0.)
        a.time_lock_remaining=0
        old=a.preset
        try:
            a.preset='mahoraga'
            self.assertEqual(self.command(a)['reason'],'ground_bound')
        finally:
            a.preset=old

    def projectile(self, a, xOffset, y, skill='dismantle'):
        owner=self.gojo
        x,z=a.anchor
        return self.game.combat_feel.spawn_projectile(owner.identifier,owner.faction,skill,
            (x-xOffset,y,z),(x+8,y,z),power=40.,dest_mode='shred',dest_radius=2.,strength=1.)

    def test_ai_reads_real_low_shot_no_rng_and_airborne_is_not_immune(self):
        a=self.sukuna
        self.place(a,8.,-4.)
        y=boss_ai._actor_pos(a)[1]
        shot=self.projectile(a,25.,y-2.6)
        events=[]
        self.assertTrue(boss_ai._try_evade_incoming_projectiles(self.game,a,.02,events))
        self.assertIn('jump_evade',events[0])
        # Real time-of-contact under the ordinary shot resolver.
        before=a.hp
        for _ in range(20):
            self.game.combat_feel.step_projectiles(self.game,.02)
            boss_ai._step_vertical_physics(self.game,a,.02)
        self.assertEqual(a.hp,before)
        self.assertGreater(a.base_y,4.)
        # Same skill, now fired through the fighter's actual airborne height.
        s=self.projectile(a,1.,boss_ai._actor_pos(a)[1])
        self.game.combat_feel.step_projectiles(self.game,.01)
        self.assertEqual(s.hit_actor_id,a.identifier)
        self.assertLess(a.hp,before)

    def test_ai_ignores_harmless_overflight_and_does_not_jump_into_a_ceiling(self):
        a=self.sukuna
        y=boss_ai._actor_pos(a)[1]
        shot=self.projectile(a,25.,y+12.)
        self.assertFalse(boss_ai._try_evade_incoming_projectiles(self.game,a,.02,[]))
        shot.position[1]=y-2.6
        with self.ceiling(a,traversal.sweep_for(self.game,a).head+.35):
            events=[]
            self.assertTrue(boss_ai._try_evade_incoming_projectiles(self.game,a,.02,events))
            self.assertIn('flash_dodge',events[0])
            self.assertEqual(a._jump_vy,0.)

    def test_calibrated_open_city_storey_remains_a_ceiling_not_a_floor(self):
        b = ArenaBridge("shibuya_open")
        self.addCleanup(b.close)
        g = b.game
        a = b._duelist("gojo_satoru")
        a.anchor = (40., .5)
        a.base_y = g.collision.support_height(40., .5, .5)
        ground = a.base_y
        sweep = traversal.sweep_for(g, a)
        stop = sweep.vertical_limit(ground, ground+40., a.anchor)
        self.assertGreater(stop, ground+.9)
        self.assertLess(stop, ground+2.)
        self.assertEqual(traversal.launch(g,a)[0], "air_step")
        heights=[]
        for _ in range(100):
            boss_ai._step_vertical_physics(g,a,.02)
            heights.append(a.base_y)
        self.assertAlmostEqual(max(heights),stop,places=4)
        self.assertAlmostEqual(a.base_y,ground,places=4)
        self.assertFalse(a._traverse_in_air)

    def test_takeover_ignores_paused_ai_intent_but_not_actual_manual_cast(self):
        from types import SimpleNamespace
        a = self.sukuna
        a.ai_telegraph, a.ai_pending_skill = .30, "dismantle"
        self.assertEqual(traversal.launch(self.game, a)[1], "committed")
        self.control(a)
        self.bridge.director.active_chant = SimpleNamespace(caster_id=a.identifier)
        try:
            self.assertEqual(self.command(a)["reason"], "committed")
        finally:
            self.bridge.director.active_chant = None
        self.bridge._manual_cleave[a.identifier] = ("cast-id", self.gojo.identifier, 1.)
        try:
            self.assertEqual(self.command(a)["reason"], "committed")
        finally:
            self.bridge._manual_cleave.pop(a.identifier)
        self.assertTrue(self.command(a)["ok"])
