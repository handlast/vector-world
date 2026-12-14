"""Real first-person commands in the metric arena, without autonomous evasions."""
import math
import unittest

import scene_destruction
import tactical_combat
import web_bridge


class MetricFpsProjectileContacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = web_bridge.ArenaBridge("shibuya_crossing")
        cls.addClassCleanup(cls.bridge.close)
        cls.game = cls.bridge.game
        cls.feel = cls.game.combat_feel
        cls.gojo = cls.bridge._duelist("gojo_satoru")
        cls.sukuna = cls.bridge._duelist("ryomen_sukuna")

    def setUp(self):
        scene_destruction.reset(self.game)
        self.feel.reset()
        self.bridge.director.active_chant = None
        for actor in (self.gojo, self.sukuna):
            actor.hp = actor.max_hp
            actor.base_y = 4.
            actor.stagger_remaining = actor._tactical_active_timer = 0.
            actor._vector_loadout = actor._active_counter = None

    def cast(self, caster, target, key, *, x=-7., tx=7., z=-4., pitch=0., check_sight=True):
        caster.anchor, target.anchor = (x, z), (tx, z)
        cmd = dict(type="player_control", active=True, actor_id=caster.identifier, skill_key=key,
                   view="first_person", yaw=-math.pi/2, pitch=pitch)
        if check_sight:
            ray = self.bridge._fps_aim(caster, cmd)
            self.assertIs(self.bridge._fps_trace(caster, ray, 30.)[1], target)
        ack = self.bridge.apply_command(cmd)
        self.assertTrue(ack["ok"], ack)
        chant = self.bridge.director.active_chant
        if chant:
            self.bridge.director._release_chant(self.bridge, chant)
        shot, = self.feel.projectiles
        return shot

    def flight(self, target, *, strafe=0., dt=1/60, frames=24):
        events = []
        for _ in range(frames):
            target.anchor = (target.anchor[0], target.anchor[1] + strafe * dt)
            events.extend(self.feel.step_projectiles(self.game, dt))
        return events

    def test_red_chest_aim_hits_walking_target_once_at_different_tick_rates(self):
        for dt in (1/60, .08):
            with self.subTest(dt=dt):
                self.setUp()
                s = self.sukuna
                shot = self.cast(self.gojo, s, "2", pitch=math.atan2(-.32, 14.))
                events = self.flight(s, strafe=.325/.045, dt=dt)
                self.assertEqual(events, [f"proj_hit:reversal_red:{s.identifier}"])
                self.assertLess(s.hp, s.max_hp)
                self.assertLess(shot.position[0], s.anchor[0])
                self.assertLess(shot.position[1], s.base_y + 1.9)

    def test_dismantle_hits_body_and_respects_infinity(self):
        g = self.gojo
        self.cast(self.sukuna, g, "1")
        self.assertEqual(self.flight(g), [f"proj_hit:dismantle:{g.identifier}"])
        self.assertTrue(0. < g.max_hp - g.hp < 15.)

    def test_no_free_hits_on_overflight_or_dodge(self):
        for pitch, dash in ((.45, 0.), (0., 11.5)):
            with self.subTest(pitch=pitch):
                self.setUp()
                s = self.sukuna
                shot = self.cast(self.gojo, s, "2", pitch=pitch, check_sight=not pitch)
                s.anchor = (7., -4.+dash)
                old_velocity = tuple(shot.velocity)
                self.assertFalse(self.flight(s))
                self.assertEqual(tuple(shot.velocity), old_velocity)
                self.assertEqual(s.hp, s.max_hp)

    def test_full_defence_is_not_a_damage_receipt(self):
        s = self.sukuna
        s._active_counter = tactical_combat.CounterDecision("evade_lateral", "evade", 0., .2, 0., 0.)
        s._tactical_active_timer = .5
        self.cast(self.gojo, s, "2")
        self.assertEqual(self.flight(s), [f"proj_blocked:reversal_red:{s.identifier}"])
        self.assertEqual(s.hp, s.max_hp)

    def test_body_before_real_wall_in_same_tick_wins(self):
        # At y=5.7, z=24 the wall spans approximately x=36.16..39.
        g = self.gojo
        shot = self.cast(self.sukuna, g, "3", x=32.5, tx=35.4, z=24.)
        self.assertTrue(self.game.collision.blocked_3d(32.5+.08*56., 5.7, 24.))
        self.assertEqual(self.flight(g, dt=.08, frames=1), [f"proj_hit:fuga_flame:{g.identifier}"])
        self.assertLess(shot.position[0], 35.4)
        self.assertLess(g.hp, g.max_hp)

    def test_real_wall_protects_actor_behind_it(self):
        g = self.gojo
        shot = self.cast(self.sukuna, g, "3", x=32.5, tx=40.1, z=24., check_sight=False)
        events = self.flight(g, dt=.08, frames=2)
        self.assertEqual(events, ["pierce:fuga_flame"])
        self.assertEqual(shot.hit_actor_id, "")
        self.assertEqual(g.hp, g.max_hp)
