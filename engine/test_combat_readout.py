"""Actual arena commands and WebSocket endpoint. No invented contact/ACK."""
import asyncio
import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from starlette.websockets import WebSocketDisconnect
import combat_feel
import web_bridge


class ReadoutWire(unittest.TestCase):
    def test_valid_contact_only_once_and_same_round(self):
        arena = web_bridge.ArenaBridge("shibuya_crossing")
        g, s = arena._duelist("gojo_satoru"), arena._duelist("ryomen_sukuna")
        g.anchor, s.anchor = (-2., -4.), (.5, -4.)
        g.base_y = s.base_y = 0.
        g._player_controlled, g._vector_loadout = True, None
        states, acks = [], []
        def punch(yaw):
            return dict(type="player_attack", actor_id=g.identifier, view="first_person", yaw=yaw, pitch=-.17)
        def pilot(a):
            return {"type":"player_control","active":True,"actor_id":a.identifier,"view":"first_person","yaw":0.,"pitch":0.}
        def slash(phase):
            return {"type":"slash_charge","actor_id":s.identifier,"skill":"dismantle","phase":phase,
                    "view":"first_person","yaw":0.,"pitch":0.}
        events=iter([pilot(g),punch(0),punch(-math.pi/2),punch(-math.pi/2),{"type":"resync_vectors"},
                     pilot(s),slash("start"),slash("start"),slash("cancel"),slash("release"),{"type":"reset"}])
        class Conn:
            query_params={"combatReadout":"1","diag":"0","scene":"shibuya_crossing"}
            async def receive_json(self):
                try: return next(events)
                except StopIteration: raise WebSocketDisconnect()
            async def send_json(self,v):
                if "actors" in v: states.append(v)
                elif v.get("type")=="ack": acks.append(v)
            async def send_bytes(self,v): pass
            async def accept(self): pass
        with patch.object(web_bridge,"ArenaBridge",return_value=arena), patch("boss_ai.step_all"), patch("melee_combos._roll_passive_black_flash",return_value=False):
            asyncio.run(web_bridge.websocket_endpoint(Conn()))
        def row(st,a): return next(x for x in st["actors"] if x["id"]==a.identifier)
        self.assertTrue(acks[0]["ok"],acks)
        self.assertFalse(acks[1]["ok"],acks)
        self.assertIn(acks[1].get("reason"),("aim_miss","path_blocked"))
        self.assertNotIn("fps_contact",row(states[1],g))
        for n,i in ((1,2),(2,3),(2,4)):
            self.assertIn("fps_contact",row(states[i],g),(i,acks,[(st["tick"],[(x["id"],x["pos"],x["fps_hit"],x["player_controlled"]) for x in st["actors"]]) for st in states]))
            rec=row(states[i],g)["fps_contact"]
            self.assertEqual((rec["source"],rec["target"],rec["seq"]), (g.identifier,s.identifier,n))
            self.assertEqual(row(states[i],g)["fps_hit"],{"seq":n,"tier":rec["tier"]})
            self.assertNotIn("fps_contact",row(states[i],s))
            if i in (2,3): self.assertLess(row(states[i],s)["hp"],row(states[i-1],s)["hp"])
        self.assertEqual(row(states[0],g)["gojo_technique"]["cooldowns"]["reversal_red"],0.)
        self.assertTrue(acks[6]["ok"],acks)
        self.assertEqual(acks[7].get("reason"),"cast_busy",acks)
        self.assertEqual(row(states[7],s)["slash_charge"]["skill"],"dismantle")
        self.assertTrue(acks[8]["ok"],acks)
        self.assertIsNone(row(states[8],s)["slash_charge"])
        self.assertEqual(acks[9].get("reason"),"not_charging",acks)
        self.assertEqual(states[0]["combat_session"]["round"],1)
        self.assertEqual(states[-1]["combat_session"]["round"],2)
        self.assertTrue(all("fps_contact" not in a for a in states[-1]["actors"]))
        self.assertTrue(all("combat_session" not in ack for ack in acks))
    def test_terrain_damage_is_not_character_contact(self):
        from test_red_breach_metadata import _fire_red
        arena=web_bridge.ArenaBridge("shibuya_ward_2025", materials1024=True)
        try:
            g,s=arena._duelist("gojo_satoru"),arena._duelist("ryomen_sukuna")
            hp=s.hp
            ev=_fire_red(arena,-12.6,z=-22.,yaw=0.,pitch=0.)
            self.assertTrue(any(e.get("target_kind")=="terrain" and e.get("kind") in
                                ("red_pierce","red_impact") for e in ev),ev)
            self.assertEqual(s.hp,hp)
            self.assertIsNone(getattr(g,"_fps_hit",None))
            self.assertIsNone(getattr(g,"_fps_contact_target",None))
        finally:
            arena.close()

    def test_yuta_ack_is_not_release_and_negotiation(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                self.run_yuta(enabled)
    def run_yuta(self,enabled):
        states,acks=[],[]
        class Conn:
            query_params={"scene":"shibuya_scramble","fighter":"yuta","pilot":"1","diag":"0"}
            if enabled: query_params["combatReadout"]="1"
            step=0
            async def receive_json(self):
                self.step+=1
                if self.step==1: return None
                if self.step>4: raise WebSocketDisconnect()
                actor=next(a for a in states[-1]["actors"] if a["preset"]=="yuta_okkotsu")
                return dict(type="player_control",actor_id=actor["id"],active=True,view="first_person",
                            yaw=0.,pitch=0.,skill_key=["2","4","1"][self.step-2],input_seq=self.step)
            async def send_json(self,v):
                if "actors" in v: states.append(v)
                if v.get("type")=="ack": acks.append(v)
            async def send_bytes(self,v): pass
            async def accept(self): pass
        with patch("boss_ai.step_all"):
            asyncio.run(web_bridge.websocket_endpoint(Conn()))
        self.assertEqual([a.get("reason") for a in acks[:2]],["need_rika","need_domain"])
        self.assertTrue(acks[2]["ok"],acks)
        for st in states:
            self.assertEqual("combat_session" in st,enabled)
            self.assertTrue(all("fps_contact" not in a for a in st["actors"]))
        before=next(a for a in states[0]["actors"] if a["preset"]=="yuta_okkotsu")
        after=next(a for a in states[-1]["actors"] if a["preset"]=="yuta_okkotsu")
        self.assertFalse(before["pair"]["spent"])
        self.assertFalse(after["pair"]["spent"]) # accepted, still winding up; no release yet.
        self.assertEqual(acks[2]["skill"],"rika_link")
        if enabled:
            self.assertEqual(after["pair_windup"]["skill"],"rika_link")
            self.assertGreater(after["pair_windup"]["remaining"],0)
        else:
            self.assertNotIn("pair_windup",after)

    def test_invalid_damage_does_not_advance_authority(self):
        g=SimpleNamespace(_player_controlled=True,identifier="g"); t=SimpleNamespace(identifier="s",alive=True)
        for d in (True, -1, float("nan"), float("inf"), "3", 1j):
            combat_feel.confirm_player_hit(g,t,d,guarded=True)
        combat_feel.confirm_player_hit(g,t,0,guarded="false")
        self.assertFalse(hasattr(g,"_fps_hit"))
        combat_feel.confirm_player_hit(g,t,0,guarded=True)
        self.assertEqual(g._fps_contact_target,(1,"s"))
