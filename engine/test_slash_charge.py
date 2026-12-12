import math
import unittest
from unittest.mock import patch

import web_bridge


class ChargedSlashTest(unittest.TestCase):
    def setUp(self):
        self.arena = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.arena.close)
        self.caster = self.arena._duelist("ryomen_sukuna")
        self.target = self.arena._duelist("gojo_satoru")
        self.caster.anchor, self.target.anchor = (0, 0), (0, -12)
        self.caster.base_y = self.target.base_y = 1.0
        self.target.domain_burnout = 3.0
        self.caster._player_controlled = True
        self.feel = self.arena.game.combat_feel

    def slash(self, phase, skill="dismantle", **more):
        return self.arena.apply_command({"type": "slash_charge", "actor_id": self.caster.identifier,
                                         "view": "first_person", "yaw": 0., "pitch": 0.,
                                         "phase": phase, "skill": skill, **more})

    def launch(self, seconds, skill="dismantle", **more):
        self.assertTrue(self.slash("start", skill)["ok"])
        self.arena.game.elapsed += seconds
        return self.slash("release", skill, **more)

    def test_tap_hold_clamp_cooldown_and_duplicate_release(self):
        self.assertEqual(self.slash("release")["reason"], "not_charging")
        starter = self.slash("start", yaw=math.pi/2)
        self.assertTrue(starter["ok"])
        self.assertEqual(starter["command"], "slash_charge")
        self.assertFalse(self.feel.projectiles)
        self.assertEqual(self.slash("start")["reason"], "cast_busy")
        tap = self.slash("release", duration=99, charge=1)
        self.assertEqual(tap["charge"], 0)
        self.assertEqual(tap["direction"], [0.,0.,-1.])
        baseline, = self.feel.projectiles
        self.assertEqual(self.slash("release")["reason"], "not_charging")
        self.assertEqual(self.slash("start")["reason"], "cooldown")
        self.arena.game.elapsed += .4
        charged = self.launch(3.)
        self.assertEqual(charged["charge"], 1)
        shot = self.feel.projectiles[-1]
        self.assertGreater(shot.radius, baseline.radius)
        self.assertGreater(shot.dest_radius, baseline.dest_radius)
        self.assertGreater(shot.power_scale, baseline.power_scale)
        self.assertAlmostEqual(shot.remaining * math.dist((0, 0, 0), shot.velocity), 64.)

    def test_cancel_stun_and_non_player(self):
        self.assertTrue(self.slash("start")["ok"])
        self.assertTrue(self.slash("cancel")["ok"])
        self.assertFalse(self.slash("release")["ok"])
        self.assertTrue(self.slash("start")["ok"])
        self.caster.time_lock_remaining = 1.
        self.assertEqual(self.slash("release")["reason"], "interrupted")
        self.caster.time_lock_remaining = 0.
        self.caster._player_controlled = False
        self.assertEqual(self.slash("start")["reason"], "not_player_controlled")
        self.assertFalse(self.feel.projectiles)

    def test_cleave_is_close_only_and_records_one_confirmed_hit(self):
        old_hp = self.target.hp
        self.assertEqual(self.launch(.75,"cleave")["outcome"], "miss")
        self.assertEqual(self.target.hp, old_hp)
        self.assertEqual(len(self.feel.skill_contacts), 0)
        self.target.anchor = (0, -3.0)
        self.arena.game.elapsed += .4
        game = self.arena.game
        with patch.object(game.collision,"blocked_3d",return_value=False), patch("surface_cut.trace",return_value=None):
            reply = self.launch(.75,"cleave")
        self.assertEqual(reply["outcome"], "actor_hit")
        hit, = self.feel.skill_contacts
        self.assertEqual(hit["target_id"], self.target.identifier)
        self.assertAlmostEqual(hit["charge"],.5909,places=4)
        self.assertLess(self.target.hp, old_hp)
        self.assertFalse(self.feel.projectiles)

    def test_dismantle_release_aim_and_first_solid_win(self):
        game = self.arena.game
        old_hp = self.target.hp
        with patch.object(game.collision, "blocked_3d", side_effect=lambda x,y,z,**_: -7.5 < z < -7.), patch("surface_cut.trace",return_value=None):
            self.assertTrue(self.launch(.6)["ok"])
            for _ in range(30):
                self.feel.step_projectiles(game,1/60)
        self.assertEqual(self.target.hp, old_hp)
        receipt, = self.feel.skill_contacts
        self.assertEqual(receipt["kind"],"net_contact")
        self.assertEqual(receipt["density"],3)
        self.assertGreater(receipt["charge"],0.)
        self.assertEqual(self.feel.projectiles,[])

    def test_flight_resolves_and_higher_charge_changes_damage(self):
        game = self.arena.game
        old_hp = self.target.hp
        self.target.base_y -= .5  # both shots meet the torso above the waist seam
        for seconds in (0.,1.2):
            self.target.hp = old_hp
            self.arena.game.elapsed += .4
            with patch.object(game.collision,"blocked_3d",return_value=False), patch("surface_cut.trace",return_value=None), patch("surface_cut.first_face",return_value=None):
                self.assertTrue(self.launch(seconds)["ok"])
                self.assertEqual(self.target.hp, old_hp)
                for _ in range(30):
                    self.feel.step_projectiles(game,1/60)
        hits = [r for r in self.feel.skill_contacts if r["kind"] == "actor_hit"]
        net, = [r for r in self.feel.skill_contacts if r["kind"] == "net_contact"]
        self.assertEqual(net["density"],9)
        self.assertEqual(net["width"],11.4)
        self.assertEqual(net["height"],6.4)
        self.assertAlmostEqual(net["point"][0], 0.)
        tap, full = hits
        self.assertEqual((tap["kind"],full["kind"]),("actor_hit","actor_hit"))
        self.assertAlmostEqual(full["damage"] / tap["damage"],1.85,delta=.01)
        for hit in (tap, full):
            self.assertEqual(hit["body_part"], "Torso")
            self.assertEqual(hit["body_normal"], [0, 0, 1])
            self.assertEqual(hit["body_uv"][2], 1.0)

    def test_dismantle_legacy_envelope_graze_damages_without_a_skin_mark(self):
        game = self.arena.game
        # Aim beside the head, within the old proxy but outside real mesh
        # even with the existing tap lane's .65 arena-unit blade margin.
        self.target.anchor = (1.42, -12.)
        self.target.base_y = self.caster.base_y - 2.0
        before = self.target.hp
        with patch.object(game.collision, "blocked_3d", return_value=False), patch("surface_cut.trace", return_value=None), patch("surface_cut.first_face", return_value=None):
            self.assertTrue(self.launch(0.)["ok"])
            for _ in range(30):
                self.feel.step_projectiles(game,1/60)
        receipt, = self.feel.skill_contacts
        self.assertEqual(receipt["kind"], "actor_hit")
        self.assertEqual(receipt["target_id"], self.target.identifier)
        self.assertNotIn("body_part", receipt)
        self.assertLess(self.target.hp, before)

    def test_real_vector_wall_is_beyond_tap_and_receives_net_from_bounded_lanes(self):
        # Position Sukuna on a clear Shinjuku avenue 45m south of a tall real vector tower
        # (beyond tap 38m reach, inside full-charge 64m reach).
        arena = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(arena.close)
        caster = arena._duelist("ryomen_sukuna")
        target = arena._duelist("gojo_satoru")
        target.anchor = (120.0, 120.0)
        # Find a tall vector skyscraper with an unobstructed 45m approach along -Z or +Z
        import boss_ai, slash_charge, surface_cut
        vectors = arena.game.collision.vector_buildings
        chosen = None
        for b in arena.game.collision.colliders:
            if getattr(b, "label", "") != "skyscraper" or getattr(b, "height", 0) < 25.0:
                continue
            for sign, yaw in ((1.0, 0.0), (-1.0, math.pi)):
                sx, sz = b.x, b.z + sign * (b.half_depth + 45.0)
                if math.hypot(sx, sz) > arena.game.collision.playable_radius - 6.0:
                    continue
                by = arena.game.collision.ground_height(sx, sz)
                caster.anchor = (sx, sz)
                caster.base_y = by
                orig = boss_ai.slash_release_point(caster)
                heading = slash_charge.direction(yaw, 0.0)
                tap_end = slash_charge.along(orig, heading, 38.0)
                full_end = slash_charge.along(orig, heading, 64.0)
                if (slash_charge.first_solid(arena.game.collision, orig, tap_end) is None
                        and surface_cut.trace(vectors, orig, tap_end, "blade") is None
                        and surface_cut.trace(vectors, orig, full_end, "blade") is not None):
                    chosen = (sx, sz, by, yaw)
                    break
            if chosen:
                break
        self.assertIsNotNone(chosen, "Expected an unobstructed 45m skyscraper face in shinjuku_ruins")
        sx, sz, by, yaw = chosen
        caster.anchor = (sx, sz)
        caster.base_y = by
        self.assertTrue(arena.apply_command({"type":"player_control","actor_id":caster.identifier,"active":True})["ok"])
        def command(phase):
            return arena.apply_command({"type":"slash_charge","actor_id":caster.identifier,
                                       "skill":"dismantle","phase":phase,"yaw":yaw})
        for seconds, kind in ((0.,"miss"),(1.2,"surface_cut")):
            arena.game.elapsed += .4
            self.assertTrue(command("start")["ok"])
            arena.game.elapsed += seconds
            self.assertTrue(command("release")["ok"])
            for _ in range(60):
                arena.game.combat_feel.step_projectiles(arena.game,1/60)
            self.assertEqual(arena.public_state()["projectile_events"][-1]["kind"],kind)
        state = arena.public_state()
        self.assertGreater(len(state["surface_cuts"]),1)
        report, = state["skill_contacts"]
        self.assertEqual(report["kind"],"net_contact")
        self.assertGreaterEqual(report["density"],3)
        self.assertTrue(state["surface_cuts"][0]["polygons"])

    def test_partial_lane_sizes_and_separated_victims(self):
        import slash_charge
        for charge,n in ((0.,1),(.3,3),(.60,5),(.95,9)):
            offsets,w,h=slash_charge.net_lanes((0.,0.,-1.),charge)
            self.assertEqual(len(offsets),n)
            self.assertEqual(len(set(offsets)),n)
            self.assertTrue(all(z==0. for x,y,z in offsets))
        offsets,width,height=slash_charge.net_lanes((0.,0.,-1.),1.)
        self.assertAlmostEqual(max(abs(x) for x,y,z in offsets),5.7)
        self.assertAlmostEqual(max(abs(y) for x,y,z in offsets),3.2)
        self.assertAlmostEqual(width,11.4)
        self.assertAlmostEqual(height,6.4)
        # x=6.5 exceeds the previous outer-lane envelope (4.5+1.53).
        self.target.anchor=(6.5,-12)
        self.target.base_y=self.caster.base_y=.35
        game=self.arena.game
        baseline=self.target.hp
        self.launch(0.)
        for _ in range(60):
            self.feel.step_projectiles(game,1/60)
        self.assertEqual(self.target.hp,baseline)
        self.arena.game.elapsed+=.4
        self.launch(1.2)
        for _ in range(60):
            self.feel.step_projectiles(game,1/60)
        self.assertLess(self.target.hp,baseline)
        self.assertEqual(len([r for r in self.feel.skill_contacts if r["kind"]=="actor_hit"]),1)

    def test_full_cleave_needs_ground_and_records_real_radial_floor(self):
        collision=self.arena.game.collision
        x,z=self.caster.anchor
        floor=collision.support_height(x, self.caster.base_y,z)
        self.caster.base_y=floor+5.
        self.assertEqual(self.launch(1.2,"cleave")["reason"],"no_ground_contact")
        self.assertFalse(self.feel.skill_contacts)
        self.arena.game.elapsed+=.4
        self.caster.base_y=floor
        self.assertEqual(self.launch(1.2,"cleave")["outcome"],"spiderweb")
        web,=self.feel.skill_contacts
        self.assertEqual(web["kind"],"spiderweb")
        self.assertEqual(web["radius"],12.)
        self.assertGreaterEqual(len(web["segments"]),8)
        self.assertTrue(all(a[1]>=0 and b[1]>=0 for a,b in web["segments"]))
        self.assertTrue(self.feel.surface_cuts)
        self.assertTrue(all(record[1]==[0.,1.,0.] for record in self.feel.surface_cuts))


if __name__ == "__main__":
    unittest.main()
