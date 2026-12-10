import struct
import unittest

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
            self.assertFalse(cast("cleave")["ok"])
            sx, sz = sukuna.anchor
            gojo.anchor = (sx + 5.0, sz)
            self.assertTrue(cast("cleave")["ok"])
            self.assertEqual(cast("world_cutting_slash")["reason"], "world_slash_locked")
            self.assertTrue(cast("cleave")["ok"])
            self.assertEqual(sukuna._duel_slash_progress, (gojo.identifier, 3, 2))
            contacts = bridge.public_state()["skill_contacts"]
            self.assertEqual([contact["skill"] for contact in contacts], ["cleave", "cleave"])
            self.assertEqual([contact["target_id"] for contact in contacts], [gojo.identifier] * 2)
            self.assertTrue(all(c["damage"] > 0 if c["kind"] == "actor_hit" else c["damage"] == 0 for c in contacts))
            self.assertFalse(bridge.public_state()["slash_arcs"])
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
            gojo.anchor, sukuna.anchor = (-2., -4.), (0., -4.)
            gojo.base_y = sukuna.base_y = 0.
            hp0 = sukuna.hp
            actions = []
            for _ in range(4):
                res = bridge.apply_command({"type": "player_attack", "actor_id": gojo.identifier})
                self.assertTrue(res["ok"])
                actions.append(res["action"])
            self.assertEqual(actions, ["combo_jab", "combo_hook", "combo_kick", "combo_launch"])
            self.assertLess(sukuna.hp, hp0)
            pos_before = gojo.anchor
            dash = bridge.apply_command({"type": "player_dash", "actor_id": gojo.identifier, "forward": 1.0, "strafe": 0.0})
            self.assertTrue(dash["ok"])
            self.assertNotEqual(gojo.anchor, pos_before)
        finally:
            bridge.close()

    def test_mahoraga_snapshot_only_reports_real_family_progress(self):
        bridge = web_bridge.ArenaBridge()
        try:
            actor = bridge._spawn_rule_actor("mahoraga", "sukuna")
            self.assertIsNotNone(actor)

            def adaptation():
                actors = bridge.public_state()["actors"]
                self.assertTrue(all("adaptation" not in other for other in actors
                                    if other["id"] != actor.identifier))
                return next(item["adaptation"] for item in actors if item["id"] == actor.identifier)

            idle = {"last_family": None, "turn_seq": 0, "families": []}
            self.assertEqual(adaptation(), idle)
            actor.ai_pending_skill = "dismantle"
            actor.ai_telegraph = 0.4
            self.assertEqual(adaptation(), idle, "A telegraph is not a hit")
            actor.resolve_skill_interaction("dismantle", "slash_spatial", 30.0)
            cut = {"last_family": "slash", "turn_seq": 1,
                   "families": [{"id": "slash", "stacks": 1, "immune": False}]}
            self.assertEqual(adaptation(), cut)
            self.assertEqual(adaptation(), cut, "Reading a snapshot must not rotate the wheel")
            actor.reset()
            self.assertEqual(adaptation(), idle)
        finally:
            bridge.close()


    def test_ten_shadows_snapshot_reports_actual_summon_gates(self):
        bridge = web_bridge.ArenaBridge()
        try:
            sukuna = bridge._duelist("ryomen_sukuna")
            state = lambda: bridge.public_state()["ten_shadows"]
            sukuna.hp = sukuna.max_hp * 0.30
            bridge.game.battle_phase = 1
            self.assertEqual(state()["mahoraga"]["state"], "phase_locked")
            bridge.game.battle_phase = 2
            m, a = state()["mahoraga"], state()["agito"]
            self.assertEqual(state()["void_turns"], 0)
            self.assertEqual(state()["turns_required"], 4)
            self.assertEqual(m["state"], "wait_pressure")
            self.assertEqual(a["state"], "wait_mahoraga")
            sukuna._mahoraga_summoned = True
            self.assertFalse(state()["agito"]["ready"])
            sukuna.domain_burnout = 1.0
            self.assertEqual(state()["agito"]["state"], "burnout")
            sukuna.domain_burnout = 0.0

            gojo = bridge._duelist("gojo_satoru")
            self.assertIn("无穷", bridge._actor_tags(gojo))
            gojo.domain_burnout = 1.0
            tags = bridge._actor_tags(gojo)
            self.assertNotIn("无穷", tags)
            self.assertTrue(any(tag.startswith("术式熔断") for tag in tags))
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
