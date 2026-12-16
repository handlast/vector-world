"""Live movement, not a visual dome: both sides of a closed domain resist traversal."""
import math
import unittest
from dataclasses import replace
from unittest.mock import patch

import boss_ai
import domain_engine
import domain_shell_contact as shell
from web_bridge import ArenaBridge


class DomainShellContactTest(unittest.TestCase):
    def setUp(self):
        self.b = ArenaBridge("shibuya_crossing")
        self.addCleanup(self.b.close)
        self.game = self.b.game
        self.dm = self.game.domain_manager
        self.g, self.s = self.b._duelist("gojo_satoru"), self.b._duelist("ryomen_sukuna")
        self.g.anchor, self.s.anchor = (-12., -4.), (12., -4.)
        self.g.base_y = self.s.base_y = self.game.collision.support_height(-12., 0., -4.)
        self.g.ai_cooldown = self.s.ai_cooldown = 99.
        self.assertTrue(self.cmd("player_control")["ok"])

    def cmd(self, kind, **opts):
        return self.b.apply_command(dict(type=kind, actor_id=self.s.identifier, **opts))

    def clash(self):
        self.assertTrue(self.cmd("domain_clash")["ok"])
        return self.dm.active[self.g.identifier]

    def test_shift_clash_slide_and_shell_break_without_phantom_barrier(self):
        dom = self.clash()
        self.assertTrue(dom.clashing)
        self.assertFalse(domain_engine.void_controlled(self.s))
        self.cmd("player_shift", phase="down")
        ack = self.cmd("player_shift", phase="up", forward=1., yaw=-math.pi/2)
        self.assertTrue(ack["blocked"])
        self.assertEqual(ack["triggered"], "ground_dash")
        self.assertAlmostEqual(math.dist(dom.center, domain_engine._actor_point(self.s)), 25.975)
        # Outward + tangent input must slide around the inside, not stick.
        for _ in range(8):
            self.cmd("player_control", yaw=0., strafe=1., forward=1.)
            self.assertTrue(domain_engine._contains(dom, domain_engine._actor_point(self.s)))
        self.assertLess(self.s.anchor[1], -5.5)
        self.assertEqual(self.s.hp, self.s.max_hp)
        self.assertEqual(dom.barrier_hp, dom.max_barrier_hp)
        surface = dom.center[0]+dom.spec.radius, *dom.center[1:]
        self.dm.apply_shell_damage(self.g.identifier, dom.center, surface, 1.e6)
        self.dm.update(self.game, .016)
        self.assertNotIn(self.g.identifier, self.dm.active)
        self.assertFalse(self.cmd("player_control", yaw=-math.pi/2, forward=1.)["blocked"])
        self.assertFalse(domain_engine._contains(dom, domain_engine._actor_point(self.s)))

    def test_outside_chord_tangent_and_live_compaction_do_not_warp(self):
        original = self.s.anchor
        dom = self.clash()
        self.assertTrue(self.dm.shrink_domain(self.game, self.g))
        self.assertEqual(self.s.anchor, original)
        self.assertFalse(domain_engine._contains(dom, domain_engine._actor_point(self.s)))
        # A single high-speed step would otherwise end outside on the far side.
        for sign in (-1, 1):
            start, end = (-12.+sign*24., -4.), (-12.-sign*24., -4.)
            stop, blocked = self.b._player_sweep(self.s).resolve(start, end)
            self.assertTrue(blocked)
            self.assertAlmostEqual((stop[0]+12.)*sign, dom.spec.radius+.025)
        side = self.cmd("player_dash", yaw=math.pi/2)
        self.assertTrue(side["blocked"])
        for _ in range(8):
            self.cmd("player_control", yaw=0., strafe=-1., forward=1.)
            self.assertFalse(domain_engine._contains(dom, domain_engine._actor_point(self.s)))
        self.assertLess(self.s.anchor[1], -5.5)
        dom.remaining = .01
        self.dm.update(self.game, .02)
        self.assertFalse(self.cmd("player_dash", yaw=math.pi/2)["blocked"])

    def test_open_shrine_exit_and_reentry_without_any_shell(self):
        spec = replace(domain_engine.BUILTIN_DOMAINS["malevolent_shrine"], radius=6.)
        dom = self.dm.expand(self.game, self.s, spec)
        self.assertIsNotNone(dom)
        for yaw, inside in ((-math.pi/2, False), (math.pi/2, True)):
            self.assertFalse(self.cmd("player_dash", yaw=yaw)["blocked"])
            self.assertEqual(domain_engine._contains(dom, domain_engine._actor_point(self.s)), inside)

    def test_ai_knockback_and_director_throw_never_turn_shell_into_a_building(self):
        dom = self.clash()
        self.s._player_controlled = False
        self.s.knockback_vel = [60., 0.]
        with patch.object(boss_ai.scene_destruction, "destroy") as destroy:
            boss_ai._step_knockback_and_wall_slam(self.game, self.s, .08)
            self.assertAlmostEqual(self.s.anchor[0], 13.975)
            boss_ai.resolve_actor_motion(self.game, self.s, 22., -4., allow_wall_pass=True)
            self.assertAlmostEqual(self.s.anchor[0], 13.975)
            boss_ai._move_actor(self.game, self.s, 10., 0., allow_wall_pass=True)
            self.assertTrue(domain_engine._contains(dom, domain_engine._actor_point(self.s)))
            self.assertEqual(self.s.hp, self.s.max_hp)
            destroy.assert_not_called()
        # The caster also cannot walk through the shell of their own domain.
        boss_ai._move_actor(self.game, self.g, -30., 0., allow_wall_pass=True)
        self.assertAlmostEqual(self.g.anchor[0], -37.975)

    def test_first_person_air_shift_cannot_jump_through_the_dome(self):
        dom = self.clash()
        self.s.base_y += 5.
        self.s._traverse_in_air = True
        self.cmd("player_shift", phase="down")
        ack = self.cmd("player_shift", phase="up", view="first_person", forward=1., yaw=0., pitch=1.25)
        self.assertEqual(ack["triggered"], "air_dash")
        self.assertTrue(ack["blocked"])
        self.assertFalse(ack["air_dash_available"])
        self.assertGreater(self.s.base_y, self.g.base_y+5.)
        self.assertTrue(domain_engine._contains(dom, domain_engine._actor_point(self.s)))

    def test_vertical_contact_uses_real_sphere_and_does_not_recharge_dash(self):
        dom = self.clash()
        self.s.base_y += 9.
        self.s._traverse_in_air = self.s._air_dash_used = True
        self.s._jump_vy = 40.
        boss_ai._step_vertical_physics(self.game, self.s, .08)
        self.assertAlmostEqual(self.s.base_y-self.g.base_y, 9.975)  # sqrt(26² - 24²)
        self.assertEqual(self.s._jump_vy, 0.)
        self.assertTrue(self.s._air_dash_used)
        self.assertTrue(domain_engine._contains(dom, domain_engine._actor_point(self.s)))
        # Overflight and a pure outside tangent must not hit an invisible cylinder.
        for z, y in ((-4., self.g.base_y+27.), (22., self.g.base_y)):
            self.assertFalse(shell.horizontal(self.game, (-42., z), (18., z), y)[1])


if __name__ == "__main__":
    unittest.main()
