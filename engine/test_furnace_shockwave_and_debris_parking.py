"""V5 acceptance tests: 200m cylinder furnace + 300m shockwave falloff + budgeted park queue."""
import math
import unittest

import numpy as np

import domain_engine as de
import scene_destruction as sd
from test_domain_geometry import actor, world, SHRINE
from web_bridge import ArenaBridge


class V5FurnaceAndParkTests(unittest.TestCase):
    def test_distance_falloff_monotonic_closer_is_higher(self):
        dists = (0.0, 25.0, 100.0, 199.0, 200.0, 201.0, 250.0, 299.0, 300.0)
        results = [de.furnace_distance_falloff(d, 200.0, 100.0, 175.0) for d in dists]
        dmgs = [r[0] for r in results]
        kbs = [r[2] for r in results]
        for a, b in zip(dmgs, dmgs[1:]):
            self.assertGreater(a, b)
        for a, b in zip(kbs, kbs[1:]):
            self.assertGreaterEqual(a, b)
        self.assertGreater(dmgs[-1], 0.0)
        self.assertEqual(de.furnace_distance_falloff(301.0, 200.0, 100.0, 175.0), (0.0, 0.0, 0.0))

    def test_200m_furnace_receipt_and_250m_301m_shockwave_timing(self):
        from dataclasses import replace

        s = actor("shrine", "b", 0.0, skill=SHRINE.domain_id)
        opener = actor("opener", "a", 15.0)
        mid = actor("mid", "a", 120.0)
        edge = actor("edge", "a", 199.0)
        sw = actor("sw250", "a", 250.0)
        far = actor("far301", "a", 301.0)
        for a in (opener, mid, edge, sw, far):
            a.max_hp = a.hp = 1000.0
        g = world(s, opener, mid, edge, sw, far)
        dm = de.DomainManager()
        spec_200 = replace(de.BUILTIN_DOMAINS["malevolent_shrine"], radius=200.0)
        dom = dm.expand(g, s, spec_200)
        dom.dust_fuel = 100.0
        opener.ai_telegraph = 5.0

        # Charge & release
        dm.update(g, 0.1)
        dm.update(g, 0.90)
        rel = next(e for e in dm.domain_events if e["kind"] == "furnace_release")
        self.assertEqual(rel["radius"], 200.0)
        self.assertEqual(rel["terrain_radius"], 200.0)
        self.assertEqual(rel["terrain_shape"], "cylinder")
        self.assertEqual(rel["terrain_speed"], 55.0)
        self.assertEqual(rel["shockwave_distance"], 100.0)
        self.assertEqual(rel["shockwave_speed"], 80.0)
        self.assertEqual(rel["vaporize_size"], 25.0)
        self.assertTrue(rel.get("cast_id"))
        self.assertIn("point", rel)
        self.assertIn("ground_y", rel)

        # Immediately at release, distant targets are untouched
        self.assertEqual(sw.hp, 1000.0)
        self.assertEqual(far.hp, 1000.0)

        # Advance to t=3.8s (core reached 200m at 200/55=3.636s; shockwave at ~213m < 250m)
        for _ in range(38):
            g.elapsed += 0.1
            dm.update(g, 0.1)
        self.assertLess(opener.hp, 1000.0)
        self.assertLess(mid.hp, 1000.0)
        self.assertLess(edge.hp, 1000.0)
        self.assertEqual(sw.hp, 1000.0, "250m target must not take damage before shockwave arrives")
        self.assertEqual(far.hp, 1000.0)

        # Advance past 250m arrival (200/55 + 50/80 = 4.261s -> step to 4.5s)
        for _ in range(7):
            g.elapsed += 0.1
            dm.update(g, 0.1)
        hp_after_hit = sw.hp
        self.assertLess(hp_after_hit, 1000.0, "250m target must take damage when shockwave arrives")
        self.assertTrue(hasattr(sw, "knockback_vel") and math.hypot(*sw.knockback_vel) > 1.0)

        # Continue well past 300m completion (to 6.0s): 250m hit only once, 301m untouched
        for _ in range(15):
            g.elapsed += 0.1
            dm.update(g, 0.1)
        self.assertEqual(sw.hp, hp_after_hit, "250m target must only take damage once")
        self.assertEqual(far.hp, 1000.0, "301m target must remain unaffected")
        self.assertFalse(getattr(far, "knockback_vel", None))
        self.assertFalse(dm._furnace_waves)

        # Closer targets take strictly more damage
        dmg_opener = 1000.0 - opener.hp
        dmg_mid = 1000.0 - mid.hp
        dmg_edge = 1000.0 - edge.hp
        dmg_sw = 1000.0 - sw.hp
        self.assertGreater(dmg_opener, dmg_mid)
        self.assertGreater(dmg_mid, dmg_edge)
        self.assertGreater(dmg_edge, dmg_sw)

    def test_tokyo_10km_199m_building_hit_and_outer_ring_not_demolished(self):
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        game = bridge.game
        sd._ensure_state(game)
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo = bridge._duelist("gojo_satoru")
        sukuna.anchor, sukuna.base_y = (0.0, -4.0), 0.0
        gojo.anchor, gojo.base_y = (15.0, -4.0), 0.0
        gojo.ai_telegraph = 5.0
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        dom = game.domain_manager.active[sukuna.identifier]
        dom.dust_fuel = 100.0

        # Release furnace on tokyo_10km
        game.elapsed += 0.1
        game.domain_manager.update(game, 0.1)
        game.elapsed += 0.90
        game.domain_manager.update(game, 0.90)

        rel = next(e for e in game.domain_manager.domain_events if e["kind"] == "furnace_release")
        self.assertEqual(rel["radius"], 200.0)
        self.assertEqual(rel["terrain_radius"], 200.0)
        self.assertEqual(rel["terrain_shape"], "cylinder")
        self.assertEqual(rel["terrain_speed"], 55.0)
        self.assertEqual(rel["shockwave_distance"], 100.0)
        self.assertEqual(rel["shockwave_speed"], 80.0)
        self.assertEqual(rel["vaporize_size"], 25.0)

        # Run core wave + shockwave to completion (~5.2s in 1/20s steps)
        for _ in range(110):
            game.elapsed += 0.05
            game.domain_manager.update(game, 0.05)
            sd.update(game, 0.05)

        self.assertFalse(game.destruction_waves)
        self.assertFalse(game.domain_manager._furnace_waves)
        n = bridge._vector_env_count
        pos = game.rasterizer.positions[:n]
        cx, _, cz = dom.center
        horiz = np.hypot(pos[:, 0] - cx, pos[:, 2] - cz)
        claimed = game._destruction_claimed[:n]
        # Buildings near 190-200m must be hit by the 200m cylinder wave
        near_rim = (horiz >= 185.0) & (horiz <= 200.0) & game._destructible_env_mask[:n]
        self.assertTrue(near_rim.any())
        self.assertTrue((claimed & near_rim).any(), "Buildings near 199m must be hit")
        # Outer shockwave band (220-300m) must NOT be directly demolished by the shockwave
        outer_band = (horiz >= 235.0) & (horiz <= 300.0) & game._destructible_env_mask[:n]
        self.assertTrue(outer_band.any())
        self.assertFalse((claimed & outer_band).any(), "Outer 200-300m shockwave must not demolish buildings")

        # Destructible vectors inside the 25x25m core are directly vaporized (active=False)
        in_vap = ((np.abs(pos[:, 0] - cx) <= 12.5) & (np.abs(pos[:, 2] - cz) <= 12.5)
                  & game._destructible_env_mask[:n] & ~game._bonded_mask[:n])
        if in_vap.any():
            self.assertFalse(game.rasterizer.active[:n][in_vap].any(), "25x25m core must be vaporized")

        # Scene switch clears both shockwaves and park queue cleanly
        res = bridge.apply_command({"type": "switch_scene", "scene_id": "shibuya_open"})
        self.assertTrue(res["ok"])
        self.assertFalse(bridge.game.domain_manager._furnace_waves)
        self.assertEqual(len(getattr(bridge.game, "_pending_park_queue", ())), 0)


if __name__ == "__main__":
    unittest.main()
