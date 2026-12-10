import math
import struct
import unittest

import numpy as np

import domain_engine
import scene_destruction
import web_bridge


class WebBridgeTest(unittest.TestCase):
    def test_required_state_stream_has_no_ghost_colossus(self):
        bridge = web_bridge.ArenaBridge()
        try:
            for _ in range(12):
                bridge.advance(1 / 60)
            state = bridge.public_state()
            for key in (
                "scene_id",
                "battle_phase",
                "battle_phase_label",
                "time_scale",
                "message",
                "winner",
                "actors",
                "buildings",
                "rigid_blocks",
                "projectiles",
                "black_holes",
                "slash_arcs",
                "domains",
                "domain_events",
                "shock_rings",
                "impact_flash",
            ):
                self.assertIn(key, state)
            self.assertEqual(
                {actor["preset"] for actor in state["actors"]},
                {"gojo_satoru", "ryomen_sukuna"},
            )
            self.assertFalse(state["audit"]["colossus_present"])
            self.assertFalse(state["audit"]["shrine_hard_control_on_gojo"])
            for actor in state["actors"]:
                self.assertGreater(actor["hp"], 0.0)
                self.assertEqual(len(actor["pos"]), 3)
                self.assertIn(
                    actor["pose"],
                    {
                        "idle",
                        "run",
                        "windup",
                        "combo_0",
                        "combo_1",
                        "combo_2",
                        "combo_launch",
                        "dash",
                        "jump",
                        "hit",
                        "stun",
                    },
                )
        finally:
            bridge.close()

    def test_manual_world_slash_uses_completed_sukuna_casts_only(self):
        bridge = web_bridge.ArenaBridge()
        try:
            gojo = bridge._duelist("gojo_satoru")
            sukuna = bridge._duelist("ryomen_sukuna")
            def cast(skill, **extra):
                return bridge.apply_command({"type": "cast_skill", "skill": skill, **extra})
            self.assertEqual(cast("world_cutting_slash")["reason"], "world_slash_locked")
            self.assertEqual(cast("dismantle", actor_id=gojo.identifier)["reason"], "wrong_caster")
            for _ in range(3):
                self.assertTrue(cast("dismantle")["ok"])
            self.assertTrue(cast("cleave")["ok"])
            self.assertEqual(cast("world_cutting_slash")["reason"], "world_slash_locked")
            self.assertTrue(cast("cleave")["ok"])
            self.assertEqual(sukuna._duel_slash_progress, (gojo.identifier, 3, 2))
            self.assertTrue(cast("world_cutting_slash")["ok"])
        finally:
            bridge.close()

    def test_direct_domain_casts_and_snapshot_resources(self):
        bridge = web_bridge.ArenaBridge()
        try:
            gojo = bridge._duelist("gojo_satoru")
            sukuna = bridge._duelist("ryomen_sukuna")
            self.assertFalse(bridge.apply_command({
                "type": "cast_skill", "skill": "malevolent_shrine", "actor_id": gojo.identifier,
            })["ok"])
            self.assertTrue(bridge.apply_command({
                "type": "cast_skill", "skill": "unlimited_void", "form": "inverted",
            })["ok"])
            self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
            self.assertEqual({e["kind"] for e in bridge.public_state()["domain_events"]}, {"clash_start"})
            bridge.advance(0.05)
            snapshot = bridge.public_state()
            by_id = {d["id"]: d for d in snapshot["domains"]}
            void = by_id["unlimited_void"]
            self.assertEqual(void["form"], "inverted")
            self.assertTrue(void["clashing"])
            self.assertEqual(void["maintain_hp"], void["max_maintain_hp"])
            self.assertLess(void["barrier_hp"], void["max_barrier_hp"])
            shell, = [e for e in snapshot["domain_events"] if e["kind"] == "shell_hit"]
            self.assertEqual((shell["owner"], shell["target"]), (sukuna.identifier, gojo.identifier))
            self.assertEqual(len(shell["point"]), 3)

            manager = bridge.game.domain_manager
            shrine = manager.active[sukuna.identifier]
            hp_before, sustain_before = sukuna.hp, shrine.maintain_hp
            self.assertTrue(bridge.apply_command({"type": "cast_skill", "actor_id": gojo.identifier,
                                                  "skill": "black_flash"})["ok"])
            self.assertLess(sukuna.hp, hp_before)
            self.assertLess(shrine.maintain_hp, sustain_before)
            self.assertEqual(shrine.barrier_hp, shrine.max_barrier_hp)
            manager.notify_owner_damaged(bridge.game, sukuna.identifier, 500.0)
            bridge.advance(0.05)
            self.assertFalse(bridge.apply_command({
                "type": "cast_skill", "skill": "malevolent_shrine",
            })["ok"])
            # A fresh start has both actors in geometric reach; event IDs still
            # advance over a reset on the same WebSocket session.
            bridge.reset()
            gojo = bridge._duelist("gojo_satoru")
            sukuna = bridge._duelist("ryomen_sukuna")
            gojo.anchor = (-80.0, -4.0)
            sukuna.anchor = (80.0, -4.0)
            self.assertEqual(bridge.apply_command({"type": "domain_clash", "form": "compact"})["reason"],
                             "no_domain_overlap")
            self.assertEqual(gojo.anchor, (-80.0, -4.0))
            self.assertTrue(bridge.apply_command({"type": "domain_clash", "form": "compact",
                                                  "restage": True})["ok"])
            self.assertEqual(gojo.anchor, (-7.0, -4.0))
            self.assertEqual(sukuna.anchor, (7.0, -4.0))
            latest = bridge.public_state()
            by_id = {d["id"]: d for d in latest["domains"]}
            self.assertLess(by_id["unlimited_void"]["radius"], void["radius"])
            self.assertGreater(latest["domain_events"][-1]["seq"], shell["seq"])
            self.assertEqual([e["kind"] for e in latest["domain_events"]], ["clash_start"])
        finally:
            bridge.close()

    def test_explicit_domain_prompt_is_not_intercepted_as_a_projectile(self):
        bridge = web_bridge.ArenaBridge()
        try:
            clash = bridge.apply_prompt("开启 0.25x 领域对波")
            self.assertTrue(clash["ok"])
            self.assertIn(
                {"type": "set_time_scale", "scale": 0.25},
                clash["rule"]["actions"],
            )
            self.assertIn({"type": "domain_clash"}, clash["rule"]["actions"])
            state = bridge.public_state()
            self.assertEqual(state["time_scale"], 0.25)
            self.assertEqual(
                {domain["id"] for domain in state["domains"]},
                {"unlimited_void", "malevolent_shrine"},
            )

        finally:
            bridge.close()

    def test_prompt_rule_injects_domain_time_and_black_hole(self):
        bridge = web_bridge.ArenaBridge()
        try:
            black_hole = bridge.apply_prompt("召唤黑洞吞噬大楼")
            self.assertIn(
                {
                    "type": "spawn_black_hole",
                    "target": "nearest_building",
                    "radius": 13.0,
                },
                black_hole["rule"]["actions"],
            )
            self.assertTrue(bridge.game.black_holes)
            self.assertTrue(bridge.public_state()["black_holes"])
        finally:
            bridge.close()

    def test_prompt_rule_can_spawn_scale_and_heal(self):
        bridge = web_bridge.ArenaBridge()
        try:
            gojo = bridge._duelist("gojo_satoru")
            gojo.hp = 400.0
            heal = bridge.apply_prompt("给五条悟满血并放无限制茈")
            self.assertEqual(gojo.hp, gojo.max_hp)
            self.assertTrue(
                any(
                    effect.get("skill") == "unlimited_purple"
                    for effect in heal["effects"]
                )
            )
            spawn = bridge.apply_prompt("召唤魔虚罗")
            self.assertTrue(
                any(effect.get("preset") == "mahoraga" and effect.get("ok") for effect in spawn["effects"])
            )
            sukuna = bridge._duelist("ryomen_sukuna")
            scale = bridge.apply_prompt("把宿傩体型放大1.5倍")
            self.assertEqual(sukuna.size, 1.5)
            self.assertTrue(
                any(effect.get("scale") == 1.5 for effect in scale["effects"])
            )
            gravity = bridge.apply_prompt("重力减半")
            self.assertEqual(bridge.game.gravity_scale, 0.5)
            self.assertTrue(
                any(effect.get("scale") == 0.5 for effect in gravity["effects"])
            )
        finally:
            bridge.close()

    def test_scene_reset_and_slowmo_commands(self):
        bridge = web_bridge.ArenaBridge()
        try:
            self.assertEqual(
                bridge.apply_command({"type": "toggle_slowmo"})["time_scale"],
                0.25,
            )
            response = bridge.apply_command(
                {"type": "switch_scene", "scene_id": "shinjuku_ruins"}
            )
            self.assertTrue(response["ok"])
            self.assertEqual(bridge.scene_id, "shinjuku_ruins")
            self.assertEqual(bridge.game.time_scale, 1.0)
            with self.assertRaises(ValueError):
                bridge.apply_command(
                    {"type": "switch_scene", "scene_id": "https://example.com"}
                )
        finally:
            bridge.close()

    def test_player_control_moves_selected_actor_and_casts(self):
        bridge = web_bridge.ArenaBridge()
        try:
            actor = bridge._duelist("gojo_satoru")
            before = actor.anchor
            response = bridge.apply_command(
                {
                    "type": "player_control",
                    "actor_id": actor.identifier,
                    "forward": 1.0,
                    "strafe": 0.0,
                    "active": True,
                }
            )
            self.assertTrue(response["ok"])
            self.assertNotEqual(actor.anchor, before)
            self.assertTrue(actor._player_controlled)
            cast = bridge.apply_command(
                {
                    "type": "player_control",
                    "actor_id": actor.identifier,
                    "skill_key": "1",
                    "active": True,
                }
            )
            self.assertTrue(cast["ok"])
        finally:
            bridge.close()



    def test_vector_frame_streams_full_env_actors_and_destruction_delta(self):
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        try:
            full_pkt = bridge.vector_frame()
            magic, flags, env_total, env_delta, actor_count, destroyed0 = struct.unpack_from(
                "<6I", full_pkt, 0
            )
            self.assertEqual(magic, web_bridge.VEC1_MAGIC)
            self.assertTrue(flags & 1)
            self.assertTrue(flags & 2)
            self.assertGreater(env_total, 20000)
            self.assertEqual(env_delta, env_total)
            self.assertGreater(actor_count, 10000)
            expected_len = 24 + env_total * 16 + actor_count * 16
            self.assertEqual(len(full_pkt), expected_len)

            # Calm delta frame should be compact (only changed env points + actors)
            bridge.advance(1 / 60)
            calm_pkt = bridge.vector_frame()
            _, flags2, _, env_delta2, actor_count2, _ = struct.unpack_from("<6I", calm_pkt, 0)
            self.assertEqual(flags2 & 1, 0)
            self.assertLess(env_delta2, env_total)
            self.assertEqual(len(calm_pkt), 24 + env_delta2 * 20 + actor_count2 * 16)

            # Trigger black hole building destruction and verify real env delta + destroyed count
            bridge.apply_command({"type": "cast_skill", "skill": "black_hole"})
            total_deltas = 0
            for _ in range(30):
                bridge.advance(1 / 60)
                pkt = bridge.vector_frame()
                _, _, _, dcount, _, destroyed = struct.unpack_from("<6I", pkt, 0)
                total_deltas += dcount
            self.assertGreater(total_deltas, 100)
            self.assertGreater(destroyed, destroyed0)
        finally:
            bridge.close()


    def test_anime_director_runs_chant_beats_levitation_and_ray_destruction(self):
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        try:
            gojo = bridge._duelist("gojo_satoru")
            base_y0 = gojo.base_y
            ok = bridge.director.start_chant(bridge, gojo, "unlimited_purple")
            self.assertTrue(ok)
            seen_beats = []
            max_y = base_y0
            beam_seen = False
            for _ in range(240):
                bridge.advance(1 / 60)
                st = bridge.public_state()
                chant = st["director"]["chant"]
                if chant:
                    if not seen_beats or seen_beats[-1] != chant["current_beat"]:
                        seen_beats.append(chant["current_beat"])
                    max_y = max(max_y, gojo.base_y)
                if st["director"]["signature_beams"]:
                    beam_seen = True
                    break
            self.assertIn("九纲", seen_beats)
            self.assertIn("表里之间", seen_beats)
            self.assertGreater(max_y, base_y0 + 3.0)
            self.assertTrue(beam_seen)
            self.assertTrue(bridge.director.audio_cues)
        finally:
            bridge.close()


    def test_player_attack_combo_and_dash_commands(self):
        bridge = web_bridge.ArenaBridge("shibuya_crossing")
        try:
            gojo = bridge._duelist("gojo_satoru")
            sukuna = bridge._duelist("ryomen_sukuna")
            hp0 = sukuna.hp
            actions = []
            for _ in range(4):
                res = bridge.apply_command({"type": "player_attack", "actor_id": gojo.identifier})
                self.assertTrue(res["ok"])
                actions.append(res["action"])
            self.assertEqual(actions, ["combo_jab", "combo_hook", "combo_kick", "combo_launch"])
            self.assertEqual(bridge._actor_pose(gojo), "combo_launch")
            self.assertLess(sukuna.hp, hp0)
            pos_before = gojo.anchor
            dash = bridge.apply_command({"type": "player_dash", "actor_id": gojo.identifier, "forward": 1.0, "strafe": 0.0})
            self.assertTrue(dash["ok"])
            self.assertNotEqual(gojo.anchor, pos_before)
        finally:
            bridge.close()

    def test_skill_test_range_standard_bodies_auto_lock_and_three_hardness_tiers(self):
        bridge = web_bridge.ArenaBridge(scene_id="skill_test_range")
        try:
            st0 = bridge.public_state()
            self.assertEqual(st0["scene_id"], "skill_test_range")
            bldgs = st0["buildings"]
            standard = [b for b in bldgs if not b.get("target_role")]
            hardnesses = [b.get("hardness") for b in standard]
            self.assertEqual(hardnesses.count("soft"), 1)
            self.assertEqual(hardnesses.count("medium"), 1)
            self.assertEqual(hardnesses.count("hard"), 1)
            self.assertTrue(all(b["size"] == [33.333, 100.0, 100.0] for b in standard))
            by_hardness = {b["hardness"]: b for b in standard}
            self.assertEqual(by_hardness["soft"]["unit_block_size"], [4.02, 4.02, 4.02])
            self.assertEqual(by_hardness["medium"]["unit_block_size"], [6.12, 6.12, 6.12])
            self.assertEqual(by_hardness["hard"]["unit_block_size"], [7.52, 7.52, 7.52])
            self.assertEqual(by_hardness["soft"]["block_counts"], [8, 25, 25])
            self.assertEqual(by_hardness["medium"]["block_counts"], [5, 16, 16])
            self.assertEqual(by_hardness["hard"]["block_counts"], [4, 13, 13])

            # VEC1 must render each target at its authored lattice pitch; a
            # shared 3.68m facade scale makes the wider materials look porous.
            packet = bridge.vector_frame(force_full=True, include_actors=False)
            magic, flags, count, delta_count, actor_count, _ = struct.unpack_from("<6I", packet)
            self.assertEqual((magic, flags, delta_count, actor_count), (web_bridge.VEC1_MAGIC, 1, count, 0))
            scale_bytes = np.frombuffer(
                packet, "<u4", count=count, offset=24 + count * 12,
            ) >> 24
            for box, indexes in bridge._building_geometry:
                if not str(box.label).startswith("vector_block_"):
                    continue
                points = bridge.game.rasterizer.positions[indexes]
                expected_pitch = max(
                    float(np.diff(np.unique(points[:, axis])).max())
                    for axis in range(3)
                )
                rendered_pitch = float(scale_bytes[indexes].mean()) * web_bridge.ENV_MAX_SCALE / 255.0
                self.assertAlmostEqual(rendered_pitch, expected_pitch, delta=0.05)

            # Free-roam movement & passive dummy
            gojo = bridge._duelist("gojo_satoru")
            sukuna = bridge._duelist("ryomen_sukuna")
            self.assertTrue(getattr(gojo, "_player_controlled", False))
            self.assertTrue(getattr(sukuna, "_test_dummy", False))
            self.assertEqual(gojo.faction, sukuna.faction)
            start_pos = tuple(gojo.anchor)
            dummy_pos = tuple(sukuna.anchor)
            for _ in range(10):
                res = bridge.apply_command({
                    "type": "player_control",
                    "actor_id": gojo.identifier,
                    "forward": 1.0,
                    "strafe": -0.5,
                    "yaw": 0.0,
                    "active": True,
                })
                self.assertTrue(res["ok"])
                bridge.advance(1.0 / 30.0)
            self.assertGreater(
                ((gojo.anchor[0] - start_pos[0]) ** 2 + (gojo.anchor[1] - start_pos[1]) ** 2) ** 0.5,
                1.0,
            )
            # Passive dummy stays stationary and never attacks
            self.assertAlmostEqual(sukuna.anchor[0], dummy_pos[0], delta=0.5)
            self.assertAlmostEqual(sukuna.anchor[1], dummy_pos[1], delta=0.5)
            hp_before = float(sukuna.hp)
            self.assertEqual(
                bridge.apply_command({"type": "player_attack", "actor_id": gojo.identifier}),
                {"ok": False, "reason": "training_range_no_combat"},
            )
            self.assertEqual(float(sukuna.hp), hp_before)

            # The reticle ray chooses the target. Looking left at soft must not
            # silently lock the nearer middle body.
            soft = by_hardness["soft"]
            eye_y = max(2.6, float(gojo.base_y) + 0.85)
            eye = (float(gojo.anchor[0]), eye_y, float(gojo.anchor[1]))
            visible_point = (
                soft["pos"][0],
                45.0,
                soft["pos"][2] + soft["size"][2] * 0.5,
            )
            dx = visible_point[0] - eye[0]
            dz = visible_point[2] - eye[2]
            dy = visible_point[1] - eye[1]
            aim_yaw = math.atan2(-dx, -dz)
            aim_pitch = math.atan2(dy, math.hypot(dx, dz))
            lock = bridge._test_range_lock(gojo, aim_yaw, aim_pitch)
            self.assertIsNotNone(lock)
            self.assertEqual(lock["id"], soft["id"])
            cast_res = bridge.apply_command({
                "type": "player_control",
                "actor_id": gojo.identifier,
                "skill_key": "3",
                "yaw": aim_yaw,
                "pitch": aim_pitch,
                "active": True,
            })
            self.assertTrue(cast_res["ok"])
            self.assertTrue(bridge.game.combat_feel.projectiles)
            shot = bridge.game.combat_feel.projectiles[-1]
            self.assertEqual(tuple(shot.origin), tuple(lock["origin"]))
            self.assertEqual(tuple(shot.target), tuple(lock["impact"]))
            direction = [lock["impact"][i] - shot.position[i] for i in range(3)]
            distance = math.sqrt(sum(v * v for v in direction))
            speed = math.sqrt(sum(v * v for v in shot.velocity))
            alignment = sum(direction[i] * shot.velocity[i] for i in range(3)) / (distance * speed)
            self.assertGreater(alignment, 0.9999)
            self.assertEqual(float(sukuna.hp), hp_before)

            # Strict 3-tier hardness calibration (Soft=0.20, Medium=0.65, Hard=1.25)
            import scene_destruction
            soft_b = by_hardness["soft"]
            med_b = by_hardness["medium"]
            hard_b = by_hardness["hard"]
            def front_face(b):
                x, _, z = b["pos"]
                return (x, 3.5, z + b["size"][2] * 0.5 - 0.6)

            # Weak shockwave (0.35): shatters Soft, spares Medium & Hard
            self.assertGreater(scene_destruction.destroy(bridge.game, "blast", front_face(soft_b), 9.0, strength=0.35, deform_ground=False), 0)
            self.assertEqual(scene_destruction.destroy(bridge.game, "blast", front_face(med_b), 9.0, strength=0.35, deform_ground=False), 0)
            self.assertEqual(scene_destruction.destroy(bridge.game, "blast", front_face(hard_b), 9.0, strength=0.35, deform_ground=False), 0)

            # Medium shockwave (0.90): shatters Medium, spares Hard
            self.assertGreater(scene_destruction.destroy(bridge.game, "blast", front_face(med_b), 9.0, strength=0.90, deform_ground=False), 0)
            self.assertEqual(scene_destruction.destroy(bridge.game, "blast", front_face(hard_b), 9.0, strength=0.90, deform_ground=False), 0)

            # Heavy ultimate (1.50): shatters Hard
            self.assertGreater(scene_destruction.destroy(bridge.game, "blast", front_face(hard_b), 9.0, strength=1.50, deform_ground=False), 0)
            active_blocks = [
                block
                for chunk in bridge.game.debris_chunks
                for block in chunk.blocks
            ]
            self.assertTrue(active_blocks)
            self.assertLessEqual(
                max(len(block.indices) for block in active_blocks),
                scene_destruction.MAX_BOND_CELLS_PER_BLOCK,
            )
            self.assertAlmostEqual(
                domain_engine.BUILTIN_DOMAINS["malevolent_shrine"].radius,
                scene_destruction.CITY_BLOCK_CENTER_TO_CORNER_M,
            )
        finally:
            bridge.close()

    def test_training_cast_telemetry_separates_launch_contact_and_miss(self):
        bridge = web_bridge.ArenaBridge(scene_id="skill_test_range")
        try:
            actor = bridge._duelist("ryomen_sukuna")
            response = bridge.apply_command({
                "type": "player_control",
                "actor_id": actor.identifier,
                "skill_key": "3",
                "view": "first_person",
                "yaw": 0.0,
                "pitch": 0.0,
                "forward": 1.0,
                "strafe": 0.5,
                "active": True,
            })
            result = response["skill_result"]
            self.assertTrue(result["ok"])
            self.assertEqual(result["lock"]["ray_direction"], [-0.0, 0.0, -1.0])
            self.assertEqual(result["lock"]["first_contact"], result["lock"]["impact"])
            self.assertEqual(len(result["projectile_ids"]), 1)
            shot_id = result["projectile_ids"][0]
            shot = next(p for p in bridge.game.combat_feel.projectiles if p.identifier == shot_id)
            self.assertEqual(list(shot.origin), result["lock"]["ray_origin"])
            self.assertIsNone(shot.first_contact)
            for _ in range(80):
                bridge.advance(1.0 / 60.0)
            event = next(
                e for e in bridge.game.combat_feel.projectile_events
                if e["projectile"] == shot_id and e["kind"] == "structure"
            )
            self.assertEqual(event["contact"], event["destruction_center"])
            self.assertGreater(event["destroyed_units"], 0)
        finally:
            bridge.close()

        bridge = web_bridge.ArenaBridge(scene_id="skill_test_range")
        try:
            actor = bridge._duelist("ryomen_sukuna")
            response = bridge.apply_command({
                "type": "player_control",
                "actor_id": actor.identifier,
                "skill_key": "3",
                "view": "first_person",
                "yaw": math.pi / 2.0,
                "pitch": 0.0,
                "active": True,
            })
            result = response["skill_result"]
            self.assertFalse(result["ok"])
            self.assertEqual(result["reason"], "training_lock_miss")
            self.assertIsNone(result["lock"])
            self.assertEqual(result["projectile_ids"], [])
            self.assertFalse(bridge.game.combat_feel.projectiles)
        finally:
            bridge.close()

    def test_auto_shutdown_triggers_on_disconnect_and_cancels_on_reconnect(self):
        import asyncio

        class _FakeServer:
            should_exit = False

        async def _run():
            srv = _FakeServer()
            web_bridge._active_server = srv
            web_bridge._auto_shutdown_enabled = True
            web_bridge._active_ws_count = 0
            try:
                # 1) Disconnect schedules shutdown, reconnect cancels it (F5 reload safety)
                web_bridge._schedule_auto_shutdown(delay=0.15)
                await asyncio.sleep(0.05)
                web_bridge._active_ws_count = 1
                web_bridge._cancel_scheduled_shutdown()
                await asyncio.sleep(0.15)
                self.assertFalse(srv.should_exit)

                # 2) Final disconnect triggers should_exit=True
                web_bridge._active_ws_count = 0
                web_bridge._schedule_auto_shutdown(delay=0.06)
                await asyncio.sleep(0.12)
                self.assertTrue(srv.should_exit)
            finally:
                web_bridge._cancel_scheduled_shutdown()
                web_bridge._active_server = None
                web_bridge._auto_shutdown_enabled = False
                web_bridge._active_ws_count = 0

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
