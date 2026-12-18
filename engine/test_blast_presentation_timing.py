"""The renderer's two snapshot clocks must describe actual wave advancement."""
import unittest
from unittest.mock import patch

from web_bridge import ArenaBridge


class BlastPresentationTiming(unittest.TestCase):
    def test_flying_terminal_uses_terrain_clock_in_slow_motion(self):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        owner = bridge._duelist("gojo_satoru")
        shot = game.combat_feel.spawn_projectile(
            owner.identifier, owner.faction, "hollow_purple",
            (-12.6, 25., -22.), (-12.6, 25., -23.), power=88., dest_mode="erase",
            dest_radius=7.5, strength=1.5, fps_metric_height=1.9)
        shot.remaining = .008
        game.time_scale = .25
        with patch("boss_ai.step_all", side_effect=lambda g, dt: g.combat_feel.step_projectiles(g, dt)):
            bridge.advance(.05)
            snap = bridge.public_state()
            burst, = [e for e in snap["projectile_events"] if e["kind"] == "purple_burst"]
            self.assertEqual(burst["at"], snap["world_time"])
            for _ in range(8):
                bridge.advance(.05)
            snap = bridge.public_state()
            wave, = game.destruction_waves
            age = snap["world_time"] - burst["at"]
            self.assertAlmostEqual(age, .10)
            self.assertAlmostEqual(wave.current_radius, age * burst["speed"])
            self.assertEqual([e for e in snap["projectile_events"] if e["kind"] == "purple_burst"], [burst])

    def test_paid_ring_survives_shrine_loss_and_crosses_actor_only_once(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        dm = game.domain_manager
        owner = bridge._duelist("ryomen_sukuna")
        other = bridge._duelist("gojo_satoru")
        owner.anchor, other.anchor = (0., 0.), (250., 0.)
        self.assertTrue(bridge.apply_command(dict(type="cast_skill", actor_id=owner.identifier,
                                                  skill="malevolent_shrine"))["ok"])
        dom = dm.active[owner.identifier]
        dom.dust_fuel = 100.
        dm._release_furnace(game, dom, list(game.roster.actors.values()), dm._sim_time)
        dom.remaining = .001
        before = other.hp
        dm.update(game, .01)
        self.assertNotIn(owner.identifier, dm.active)
        receipt, = [e for e in bridge.public_state()["domain_events"] if e["kind"] == "furnace_release"]
        inner = receipt["radius"] / receipt["terrain_speed"]
        # This clock is deliberately independent from elapsed and wall time.
        for at in (inner-.001, inner+.001, inner+.624, inner+.625, inner+.85):
            current = dm._sim_time - receipt["at"]
            dm.update(game, at-current)
            snap = bridge.public_state()
            self.assertFalse(snap["domains"])
            age = snap["domain_time"] - receipt["at"]
            front = min(200., age*55.) + max(0., age-inner)*80.
            self.assertAlmostEqual(front, dm._furnace_waves[0].current_radius, delta=.0001)
            if at < inner+.625:
                self.assertEqual(other.hp, before)
            elif at == inner+.625:
                self.assertLess(other.hp, before)
                hit = other.hp
            else:
                self.assertEqual(other.hp, hit)
