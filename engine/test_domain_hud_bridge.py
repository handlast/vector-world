"""Wire representation reflects the same domain gate used by player input."""
import unittest

import web_bridge


class DomainHudBridgeTest(unittest.TestCase):
    def test_reserve_and_recovery_share_authority_on_the_wire(self):
        b = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(b.close)
        s = b._duelist("ryomen_sukuna")
        g = b._duelist("gojo_satoru")

        def status(actor):
            return next(a["domain_status"] for a in b.public_state()["actors"] if a["id"] == actor.identifier)

        self.assertEqual(status(g)["energy"]["mode"], "effective_infinite")
        self.assertEqual(status(s)["energy"]["current"], 1000)
        self.assertTrue(status(s)["can_expand"])
        cast = {"type": "cast_skill", "skill": "malevolent_shrine"}
        self.assertTrue(b.apply_command(cast)["ok"])
        self.assertEqual(b.apply_command(cast)["reason"], "active")
        self.assertEqual(status(s)["energy"]["current"], 790)

        # Recreate a real technique burnout state without advancing the other AI.
        b.game.domain_manager.reset()
        s.domain_burnout = 2.5
        recover = {"type": "rct_ct_recovery", "actor_id": s.identifier}
        self.assertEqual(b.apply_command(recover)["reason"], "not_controlled")
        self.assertTrue(b.apply_command({"type": "player_control", "actor_id": s.identifier})["ok"])
        self.assertEqual(b.apply_command({"type": "player_control", "actor_id": s.identifier, "skill_key": "5"})["reason"], "ct_burnout")
        before = s.hp
        self.assertEqual(b.apply_command(recover)["hp_cost"], 55)
        self.assertEqual(before - s.hp, 55)
        self.assertEqual(status(s)["energy"]["current"], 710)
        self.assertEqual(status(s)["recovery_strain"], 1)
        self.assertEqual(status(s)["next_recovery_hp_cost"], 90)
        self.assertTrue(status(s)["can_expand"])

    def test_player_control_and_snapshots_do_not_refill_or_block_regen(self):
        b = web_bridge.ArenaBridge("shibuya_scramble")
        self.addCleanup(b.close)
        s = b._duelist("ryomen_sukuna")
        cmd = dict(type="player_control", actor_id=s.identifier, active=True)
        self.assertTrue(b.apply_command(cmd)["ok"])
        s._domain_energy_spent = 1000.
        def read():
            return next(a["domain_status"]["energy"] for a in b.public_state()["actors"] if a["id"] == s.identifier)
        for _ in range(3):
            b.apply_command(cmd)
            self.assertEqual(read()["current"], 0.)
        for _ in range(5):
            b.advance(.04)
        self.assertAlmostEqual(read()["current"], 2.4)
        self.assertEqual(read()["regen_per_second"], 12.)
