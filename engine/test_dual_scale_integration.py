import sys
import unittest
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import boss_ai
import prompt_rule_compiler
import web_bridge
import world_boss
import world_runtime


class DualScaleIntegrationTests(unittest.TestCase):
    def test_prompt_compiler_recognizes_dual_scale_pivot(self):
        compiled = prompt_rule_compiler.compile_prompt("召唤双尺枢机")
        self.assertEqual(
            compiled.program["actions"],
            [{"type": "spawn_actor", "preset": "dual_scale_pivot", "faction": "sukuna"}],
        )

    def test_blueprint_loaded_and_ai_archetype_registered(self):
        bridge = web_bridge.ArenaBridge()
        self.addCleanup(bridge.close)
        self.assertIn("dual_scale_pivot", world_boss.CUSTOM_BOSS_BLUEPRINTS)
        self.assertIn("dual_scale_pivot", world_runtime.PRESETS)
        self.assertEqual(boss_ai.PRESET_DEFAULT_ARCHETYPE.get("dual_scale_pivot"), "brawler")

        res = bridge.apply_prompt("召唤双尺枢机")
        self.assertTrue(res["ok"])
        self.assertTrue(any(e.get("preset") == "dual_scale_pivot" and e.get("ok") for e in res["effects"]))

        # Advance simulation to verify AI and state serialization work without error.
        for _ in range(5):
            bridge.advance(0.05)

        state = bridge.public_state()
        matches = [a for a in state["actors"] if a["preset"] == "dual_scale_pivot"]
        self.assertEqual(len(matches), 1)
        actor_state = matches[0]
        self.assertEqual(actor_state["severed_parts"], [])
        self.assertGreaterEqual(actor_state["phase"], 1)

        # Simulate backend right-arm severance and verify WS payload reflects it.
        actor = bridge.game.roster.actors[actor_state["id"]]
        actor.severed_parts.add("right_blade_arm")
        state_after = bridge.public_state()
        actor_state_after = next(a for a in state_after["actors"] if a["id"] == actor.identifier)
        self.assertEqual(actor_state_after["severed_parts"], ["right_blade_arm"])

    def test_direct_spawn_actor_command(self):
        bridge = web_bridge.ArenaBridge()
        self.addCleanup(bridge.close)
        res = bridge.apply_command({"type": "spawn_actor", "preset": "dual_scale_pivot"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["preset"], "dual_scale_pivot")
        self.assertEqual(res["faction"], "team_b")

        state = bridge.public_state()
        self.assertTrue(any(a["preset"] == "dual_scale_pivot" for a in state["actors"]))


    def test_auto_shutdown_after_last_client_closes(self):
        import asyncio

        class _DummyServer:
            should_exit = False

        async def _run():
            dummy = _DummyServer()
            web_bridge._active_server = dummy
            web_bridge._active_ws_clients = 0
            try:
                # 1. If a client reconnects (e.g. page refresh) before delay, shutdown cancels.
                task = asyncio.create_task(web_bridge._delayed_shutdown(0.05))
                web_bridge._shutdown_task = task
                await asyncio.sleep(0.01)
                web_bridge._active_ws_clients = 1
                web_bridge._cancel_pending_shutdown()
                await asyncio.sleep(0.06)
                self.assertFalse(dummy.should_exit)

                # 2. When last client stays disconnected past delay, server exits cleanly.
                web_bridge._active_ws_clients = 0
                await web_bridge._delayed_shutdown(0.02)
                self.assertTrue(dummy.should_exit)
            finally:
                web_bridge._cancel_pending_shutdown()
                web_bridge._active_server = None
                web_bridge._active_ws_clients = 0

        asyncio.run(_run())



    def test_crosshair_live_chant_aim_and_cast_skill_sight(self):
        import math
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor, sukuna.anchor = (0.0, -40.0), (18.0, -40.0)
        gojo.base_y = sukuna.base_y = 0.0
        gojo.ai_cooldown = sukuna.ai_cooldown = 999.0

        # Start chant aiming yaw=0, then rotate crosshair mid-chant to yaw=0.75, pitch=0.18
        ack = bridge.apply_command({
            "type": "player_control", "actor_id": gojo.identifier, "active": True,
            "skill_key": "2", "view": "first_person", "yaw": 0.0, "pitch": 0.0,
        })
        self.assertTrue(ack["ok"], ack)
        chant = bridge.director.active_chant
        self.assertIsNotNone(chant)
        bridge.apply_command({
            "type": "player_control", "actor_id": gojo.identifier, "active": True,
            "view": "first_person", "yaw": 0.75, "pitch": 0.18,
        })
        for _ in range(120):
            bridge.director.step(bridge, 0.04)
            if chant.released:
                break
        self.assertTrue(chant.released)
        shot = next(p for p in bridge.game.combat_feel.projectiles if p.skill_name == "reversal_red")
        speed = math.hypot(*shot.velocity)
        vx, vy, vz = [c / speed for c in shot.velocity]
        ex = -math.sin(0.75) * math.cos(0.18)
        ey = math.sin(0.18)
        ez = -math.cos(0.75) * math.cos(0.18)
        self.assertGreater(vx * ex + vy * ey + vz * ez, 0.995)

        # cast_skill also respects explicit first-person crosshair sight
        bridge.game.combat_feel.projectiles.clear()
        res = bridge.apply_command({
            "type": "cast_skill", "actor_id": gojo.identifier, "skill": "lapse_blue",
            "view": "first_person", "yaw": -0.6, "pitch": 0.12,
        })
        self.assertTrue(res["ok"], res)
        shot2 = bridge.game.combat_feel.projectiles[-1]
        s2 = math.hypot(*shot2.velocity)
        d2 = [c / s2 for c in shot2.velocity]
        e2 = [-math.sin(-0.6) * math.cos(0.12), math.sin(0.12), -math.cos(-0.6) * math.cos(0.12)]
        self.assertGreater(sum(a * b for a, b in zip(d2, e2)), 0.999)

    def test_domain_clash_restage_succeeds_even_after_active_domain_or_burnout(self):
        bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(bridge.close)
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        # Open Gojo's domain first and put Sukuna in burnout + far away
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "unlimited_void"})["ok"])
        sukuna.domain_burnout = 8.0
        sukuna.anchor = (90.0, 90.0)
        res = bridge.apply_command({"type": "domain_clash", "form": "standard", "restage": True})
        self.assertTrue(res["ok"], res)
        domains = bridge.public_state()["domains"]
        self.assertEqual({d["id"] for d in domains}, {"unlimited_void", "malevolent_shrine"})
        self.assertTrue(all(d["clashing"] for d in domains))



    def test_falling_blossom_emotion_mitigates_shrine_and_works_in_burnout(self):
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor, sukuna.anchor = (0.0, 0.0), (10.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0
        gojo._player_controlled = True
        gojo.domain_burnout = 9.0

        # Usable even during CT burnout via hotkey "7"
        res = bridge.apply_command({
            "type": "player_control", "actor_id": gojo.identifier, "active": True, "skill_key": "7"
        })
        self.assertTrue(res["ok"], res)
        self.assertGreater(res["falling_blossom"], 7.0)
        gojo_pub = next(a for a in bridge.public_state()["actors"] if a["id"] == gojo.identifier)
        self.assertIn("落花之情", gojo_pub["tags"])
        self.assertGreater(gojo_pub["falling_blossom"], 7.0)

        # Prompt rule trigger also works
        prompt_res = bridge.apply_command({"type": "prompt_rule", "prompt": "五条开启落花之情"})
        self.assertTrue(prompt_res["ok"], prompt_res)

        # Verify 72% Malevolent Shrine sure-hit damage mitigation
        shrine = bridge.game.domain_manager.expand(bridge.game, sukuna)
        self.assertIsNotNone(shrine)
        gojo.hp = gojo.max_hp
        bridge.game.domain_manager._apply_sure_hit(bridge.game, shrine, gojo, 1.0, bridge.game.elapsed)
        # Separate the hit receipt from Gojo's automatic post-hit RCT.
        # Here the reduced 14 HP hit is healed in full, not a 0% hit.
        dmg_with_fbe = gojo.last_hit
        self.assertAlmostEqual(dmg_with_fbe, 14.)
        self.assertAlmostEqual(gojo.hp, gojo.max_hp)

        gojo.falling_blossom_remaining = 0.0
        gojo.hp = gojo.max_hp
        bridge.game.domain_manager._apply_sure_hit(bridge.game, shrine, gojo, 1.0, bridge.game.elapsed + 1.0)
        dmg_without_fbe = gojo.last_hit
        self.assertAlmostEqual(dmg_without_fbe, 50.)
        self.assertAlmostEqual(gojo.max_hp - gojo.hp, 34.)
        self.assertAlmostEqual(dmg_with_fbe / dmg_without_fbe, 0.28, places=2)


    def test_actor_separation_and_player_no_clipping(self):
        """Fighters never clip through each other, and player cannot walk through an enemy."""
        bridge = web_bridge.ArenaBridge()
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (-1.6, 0.0)
        sukuna.anchor = (0.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0
        gojo._player_controlled = True

        # Player tries to walk straight into Sukuna's chest
        blocked = bridge._move_player(gojo, 1.4, 0.0, slide=True)
        self.assertTrue(blocked)
        dist_after = ((gojo.anchor[0] - sukuna.anchor[0]) ** 2 + (gojo.anchor[1] - sukuna.anchor[1]) ** 2) ** 0.5
        radii = bridge._body_dims(gojo)[2] + bridge._body_dims(sukuna)[2]
        self.assertAlmostEqual(dist_after, radii)

        # AI overlap separation pushes overlapping non-player actors apart
        gojo.anchor = (0.0, 0.0)
        sukuna.anchor = (0.1, 0.0)
        import boss_ai
        boss_ai._separate_overlapping_actors(bridge.game, [gojo, sukuna])
        dist_sep = ((gojo.anchor[0] - sukuna.anchor[0]) ** 2 + (gojo.anchor[1] - sukuna.anchor[1]) ** 2) ** 0.5
        self.assertAlmostEqual(dist_sep, radii)

    def test_universal_hit_feedback_and_infinity_block(self):
        """Hits trigger hit_flash, recoil pose, shock rings, and Infinity block feedback."""
        bridge = web_bridge.ArenaBridge()
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (-6.0, 0.0)
        sukuna.anchor = (6.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0

        import boss_ai
        bridge.game.combat_feel.shock_rings.clear()
        dmg = boss_ai._apply_damage_to_actor(
            bridge.game, gojo, sukuna, "reversal_red", boss_ai.resolve_profile(gojo)
        )
        self.assertGreater(dmg, 0.0)
        self.assertGreater(float(getattr(sukuna, "_hit_flash", 0.0)), 0.0)
        self.assertGreater(float(getattr(sukuna, "_recoil_timer", 0.0)), 0.0)
        self.assertGreater(len(bridge.game.combat_feel.shock_rings), 0)
        sukuna_pub = next(a for a in bridge.public_state()["actors"] if a["id"] == sukuna.identifier)
        self.assertIn(sukuna_pub["pose"], ("hit", "hit_heavy"))
        self.assertGreater(sukuna_pub["hit_flash"], 0.0)

        # Gojo Infinity block feedback (normal dismantle blocked by Infinity)
        bridge.game.combat_feel.shock_rings.clear()
        bridge.game.combat_feel.floating_texts.clear()
        blocked_dmg = boss_ai._apply_damage_to_actor(
            bridge.game, sukuna, gojo, "dismantle", boss_ai.resolve_profile(sukuna)
        )
        if blocked_dmg <= 0.1:
            texts = [t.text for t in bridge.game.combat_feel.floating_texts]
            self.assertTrue(any("无下限" in t for t in texts), texts)
            self.assertGreater(len(bridge.game.combat_feel.shock_rings), 0)

    def test_player_cannot_fall_through_floor_or_stacked_craters(self):
        """Stacked craters are capped and vertical physics catches actors from falling under floor."""
        bridge = web_bridge.ArenaBridge()
        gojo = bridge._duelist("gojo_satoru")
        gojo.anchor = (0.0, 0.0)
        gojo.base_y = 0.0
        gojo._player_controlled = True

        # Stack 12 deep craters at origin
        for _ in range(12):
            bridge.game.collision.terrain_craters.append((0.0, 0.0, 8.0, 3.0, 0.2))
        th = bridge.game.collision.terrain_height(0.0, 0.0)
        self.assertGreaterEqual(th, -4.1)

        # Force player slightly below floor while traversing with downward velocity
        gojo.base_y = -6.0
        gojo._jump_vy = -25.0
        gojo._traverse_in_air = True
        bridge.advance(0.05)
        self.assertGreaterEqual(gojo.base_y, -4.5)
        self.assertEqual(float(getattr(gojo, "_jump_vy", 0.0)), 0.0)
        self.assertFalse(bool(getattr(gojo, "_traverse_in_air", False)))


    def test_gojo_and_sukuna_melee_combo_kits(self):
        """Gojo and Sukuna each have distinct 4-hit modular melee combo kits with hit feedback."""
        bridge = web_bridge.ArenaBridge()
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (0.0, 0.0)
        sukuna.anchor = (2.2, 0.0)
        gojo.base_y = sukuna.base_y = 0.0

        gojo_moves = []
        for _ in range(4):
            gojo.anchor = (0.0, 0.0)
            sukuna.anchor = (2.2, 0.0)
            res = bridge.apply_command({"type": "player_attack", "actor_id": gojo.identifier})
            self.assertTrue(res["ok"], res)
            gojo_moves.append(res["move"])
        self.assertEqual(len(set(gojo_moves)), 4)
        self.assertTrue(all(m.startswith("gojo_") for m in gojo_moves), gojo_moves)

        sukuna_moves = []
        for _ in range(4):
            gojo.anchor = (0.0, 0.0)
            sukuna.anchor = (2.2, 0.0)
            res = bridge.apply_command({"type": "player_attack", "actor_id": sukuna.identifier})
            self.assertTrue(res["ok"], res)
            sukuna_moves.append(res["move"])
        self.assertEqual(len(set(sukuna_moves)), 4)
        self.assertTrue(all(m.startswith("sukuna_") for m in sukuna_moves), sukuna_moves)
        self.assertNotEqual(gojo_moves, sukuna_moves)


    def test_passive_black_flash_and_domain_shrink_and_interrupt(self):
        """Black Flash triggers passively on melee, Gojo can shrink domain mid-clash, and heavy melee breaks domains."""
        bridge = web_bridge.ArenaBridge()
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (0.0, 0.0)
        sukuna.anchor = (2.2, 0.0)
        gojo.base_y = sukuna.base_y = 0.0

        # Passive Black Flash proc on melee hit grants Black Flash Zone
        gojo._force_next_black_flash = True
        bf_res = bridge.apply_command({"type": "player_attack", "actor_id": gojo.identifier})
        self.assertTrue(bf_res["ok"] and bf_res["black_flash"], bf_res)
        self.assertTrue(bf_res["in_zone"])
        gojo_pub = next(a for a in bridge.public_state()["actors"] if a["id"] == gojo.identifier)
        self.assertIn("黑闪ZONE", gojo_pub["tags"])

        # Gojo expands standard Unlimited Void, then actively shrinks it live into compact (basketball) form
        self.assertTrue(bridge._open_domain(gojo, "unlimited_void", form="standard") is not None)
        dom = bridge.game.domain_manager.active[gojo.identifier]
        r_before = dom.spec.radius
        shrink_res = bridge.apply_command({"type": "cast_skill", "actor": "gojo", "skill": "shrink_domain"})
        self.assertTrue(shrink_res["ok"], shrink_res)
        self.assertEqual(shrink_res["barrier_form"], "compact")
        self.assertLess(dom.spec.radius, r_before)

        # Heavy melee interruption during domain clash shatters Sukuna's active domain
        shrine = bridge.game.domain_manager.expand(bridge.game, sukuna)
        self.assertIsNotNone(shrine)
        shrine.maintain_hp = 50.0
        gojo.anchor = (0.0, 0.0)
        sukuna.anchor = (2.2, 0.0)
        gojo._force_next_black_flash = True
        bridge.apply_command({"type": "player_attack", "actor_id": gojo.identifier})
        self.assertNotIn(sukuna.identifier, bridge.game.domain_manager.active)

    def test_blue_red_midair_fusion_and_gojo_blue_warp(self):
        """Gojo's Lapse Blue + Reversal Red colliding mid-air fuse into Unlimited Hollow Purple, and Gojo warps to Blue."""
        bridge = web_bridge.ArenaBridge()
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (-14.0, 0.0)
        sukuna.anchor = (2.0, 0.0)
        gojo.base_y = sukuna.base_y = 0.0
        hp_before = sukuna.hp

        # Spawn Gojo's Lapse Blue and Reversal Red colliding right near Sukuna
        bridge.game.combat_feel.spawn_projectile(
            gojo.identifier, gojo.faction, "lapse_blue", (-2.0, 2.2, 0.0), (2.0, 2.2, 0.0), power=45.0, dest_mode="uproot", dest_radius=7.2, strength=1.25
        )
        bridge.game.combat_feel.spawn_projectile(
            gojo.identifier, gojo.faction, "reversal_red", (2.0, 2.2, 0.0), (-2.0, 2.2, 0.0), power=55.0, dest_mode="blast", dest_radius=6.8, strength=1.35
        )
        ev = bridge.game.combat_feel.step_projectiles(bridge.game, 0.02)
        self.assertTrue(any("purple_fusion" in e for e in ev), ev)
        self.assertLess(sukuna.hp, hp_before)
        self.assertTrue(any(o.get("kind") == "unlimited_purple" for o in bridge.director.limitless_orbs))

        # Gojo warps directly to an active Blue orb via terrain_vault ([4] / [F])
        bridge.director.limitless_orbs.append({
            "id": "blue-test-warp",
            "kind": "blue_persistent",
            "pos": [8.0, 2.2, 0.0],
            "vel": [0.0, 0.0, 0.0],
            "radius": 2.2,
            "remaining": 5.0,
        })
        warp_res = bridge.apply_command({"type": "cast_skill", "actor": "gojo", "skill": "terrain_vault"})
        self.assertTrue(warp_res["ok"] and warp_res["mode"] == "blue_warp", warp_res)
        self.assertGreater(gojo.anchor[0], 0.0)


if __name__ == "__main__":
    unittest.main()
