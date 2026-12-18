"""One surveyed corner, fixed input ticks, real first-person controller and physics."""
from __future__ import annotations

import math
from pathlib import Path
import random
import sys
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
import boss_ai
import web_bridge
import vertical_traversal

SCENE = "shibuya_scramble"
PART = "shibuya2025-layout-v1:557eda346632"
TARGET = (1., -39.)
AIM = math.atan2(-7.5, 13.)
# 11 walk ticks + 118 sprint ticks, arriving at the same surveyed fork.
APPROACH = vertical_traversal.WALK_SPEED * (11 + 118 * vertical_traversal.SPRINT_SPEED_MULT) / 60
START = (-6.5 + APPROACH * math.sin(AIM), -26. + APPROACH * math.cos(AIM))
CUT = AIM - .12
PITCH = -.04
HZ = 60
STEPS = 255


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def heading(start, end):
    return math.atan2(start[0] - end[0], start[1] - end[1])


def dash_endpoint(origin, yaw):
    return tuple(c - vertical_traversal.TAP_DASH_DISTANCE * d
                 for c, d in zip(origin, (math.sin(yaw), math.cos(yaw))))


def run(case, capture=None):
    """Freeze boss decisions, not player motion, chant, shot or rubble."""
    require(case in ("around", "breach", "miss"), "unknown route")
    random.seed(324)
    np.random.seed(324)
    bridge = web_bridge.ArenaBridge(SCENE, materials1024=True)
    try:
        with patch.object(boss_ai, "step_all", lambda game, dt: game.combat_feel.step_projectiles(game, dt)):
            return _drive(bridge, case, capture)
    finally:
        bridge.close()


def _drive(b, case, capture):
    player = b._duelist("gojo_satoru")
    target = b._duelist("ryomen_sukuna")
    player.anchor, target.anchor = START, TARGET
    player.base_y = target.base_y = 0.
    initial_hp = target.hp
    game = b.game
    q = next(p for p in b.public_state()["survey_battle"]["parts"] if p["part_id"] == PART)
    claimed = game._destruction_claimed[q["start"]:q["stop"]]
    samples, commands, contacts = [], [], {}
    lane = None
    path = 0.
    arrival = None
    dash_at = 154 if case == "breach" else 138
    yaw = AIM

    def command(kind="player_control", **args):
        payload = dict(type=kind, view="first_person", actor_id=player.identifier,
                       yaw=yaw, pitch=PITCH, **args)
        ack = b.apply_command(payload)
        commands.append(dict(tick=tick, input=payload, ack=ack))
        require(ack.get("ok"), f"{case} input failed at {tick}: {ack}")
        return ack

    for tick in range(STEPS):
        prev = player.anchor
        if tick == 0:
            command(active=True)
            command("player_shift", phase="down")
            if case != "around":
                require(command(active=True, skill_key="2").get("skill") == "reversal_red", "key 2 changed")
        if tick < 129 and tick % 3 == 0:
            command(active=True, continuous_walk=True, forward=1., shift_held=True)
        if tick == 129:
            released = command("player_shift", phase="up")
            require(released.get("previous_mode") == "sprint", "hold did not sprint")
            lane = (player.anchor, dash_endpoint(player.anchor, CUT))
            cover = b._player_sweep(player)._vector_limit(*lane)
            require(cover < .85 and not claimed.any(), f"Shortcut not blocked before shot: {cover}")
            if case == "miss":
                yaw = AIM + .21
                command(active=True)
        if case != "miss":
            if tick >= dash_at - 7 and tick <= dash_at:
                aim = CUT if case == "breach" else AIM - .55
                yaw = AIM + (aim - AIM) * (tick - dash_at + 7) / 7
            if tick == dash_at - 3:
                command("player_shift", phase="down")
            if tick == dash_at:
                before_dash = b._player_sweep(player)._vector_limit(*lane)
                ack = command("player_shift", phase="up", forward=1.)
                require(ack["triggered"] == "ground_dash" and not ack["blocked"], f"Dash failed: {ack}")
                if case == "breach":
                    require(before_dash == 1. and claimed.any(), "No passable QFRONT opening")
                else:
                    require(before_dash < .85, "Intact corner stopped blocking")
            if tick > dash_at:
                yaw += (heading(player.anchor, target.anchor) - yaw) / max(1, 10 - (tick - dash_at))
                if tick >= dash_at + 9 and (tick - dash_at) % 3 == 0 and arrival is None:
                    command(active=True, continuous_walk=True, forward=1.)
        b.advance(1. / HZ)
        path += math.dist(prev, player.anchor)
        for e in game.combat_feel.projectile_events:
            if e["owner_id"] == player.identifier and e["skill"] == "reversal_red":
                contacts.setdefault(e["seq"], dict(tick=tick, **e))
        distance = math.dist(player.anchor, target.anchor)
        if case != "miss" and distance <= 2.6 and arrival is None:
            ray = b._fps_aim(player, dict(view="first_person", yaw=yaw, pitch=PITCH))
            if b._fps_trace(player, ray, 3.)[1] is target:
                arrival = tick
                command(active=True, continuous_walk=True)
        require(math.dist(target.anchor, TARGET) < .01, "Target departed the controlled fixture")
        sample = dict(tick=tick, yaw=yaw, pitch=PITCH, pos=list(player.anchor),
                      target_hp=target.hp, claimed=int(claimed.sum()), path_m=round(path, 3),
                      distance_m=round(distance, 3))
        samples.append(sample)
        if capture:
            capture(b, sample)
    events = list(contacts.values())
    late_contacts = []
    late_cover = b._player_sweep(player)._vector_limit(*lane, contacts=late_contacts)
    if case == "breach":
        require(arrival is not None, f"B did not reacquire: {samples[-1]}")
        require(late_cover < .9 and any(game._destruction_claimed[i] for i in late_contacts),
                f"Displaced rubble did not reseal the original lane: {late_cover}, {late_contacts}")
        impacts = [e for e in events if e["target_kind"] == "actor"]
        require(len(impacts) == 1 and impacts[0]["target_id"] == target.identifier
                and impacts[0]["kind"] == "red_impact" and events[0]["target_kind"] == "terrain"
                and events[0]["kind"] == "red_pierce" and events[0]["id"] == impacts[0]["id"]
                and events[0]["tick"] <= impacts[0]["tick"] < dash_at and target.hp < initial_hp,
                f"Expected single wall-to-target Red, got {events}")
        damage_ticks = [s["tick"] for prev, s in zip(samples, samples[1:])
                        if s["target_hp"] < prev["target_hp"]]
        require(damage_ticks == [impacts[0]["tick"]], f"Damage/contact mismatch: {damage_ticks}")
        require(math.dist(samples[dash_at]["pos"], lane[1]) < .05,
                "Unblocked dash did not actually reach the far side of the opening")
    else:
        require(target.hp == initial_hp, f"Unexpected HP loss: {case}")
        if case == "around":
            require(not claimed.any() and arrival is not None, f"A did not reacquire: {samples[-1]}")
        else:
            require(events and events[-1]["kind"] == "red_impact"
                    and all(e["target_kind"] == "terrain" for e in events)
                    and not game.combat_feel.projectiles, f"Miss not exercised: {events}")
    return dict(case=case, contacts=events, start=START, target=TARGET, hp_loss=initial_hp - target.hp,
                late_contact_ids=late_contacts, shortcut=lane,
                arrival_tick=arrival, distance_at_arrival_m=samples[arrival]["path_m"] if arrival else None,
                shortcut_fraction=(cover, before_dash if case != "miss" else None, late_cover),
                samples=samples, commands=commands)
