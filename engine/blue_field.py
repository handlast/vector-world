"""Finite, caster-owned Blue anchors. Only simulation ticks change field state."""
import math
from collections import deque

from boss_ai import are_factions_hostile
from domain_engine import void_controlled
from skill_scene_interactions import clear_segment, move_loose

LIFETIME = 9.0
RADII = (0.0, 8.0, 13.0, 18.0)
ACCELERATION = (0.0, 32.0, 51.0, 74.0)
CHANT_TIME = .60
MODES = {"stronger": "凝引", "softer": "缓引", "ride": "借势"}
# A spatial target lock is not a flying object. Red fusion is handled by
# the director's homing carrier, not by rewriting its target here.
TRAVEL_SKILLS = frozenset(("dismantle", "reversal_red", "lapse_blue", "fuga_flame",
                           "arcane_impact", "starfall_meteor", "agito_nue_lightning",
                           "debris_throw", "stone_shard"))


def create(director, bridge, owner, aim, *, origin=None, placement=None):
    """Place an anchor along the actual cast's near lane, never behind a wall."""
    ax, az = map(float, owner.anchor)
    ox, oy, oz = origin or (ax, float(owner.base_y) + 3.4, az)
    dx, dz = aim[0] - ox, aim[2] - oz
    dist = math.hypot(dx, dz)
    reach = min(.65 * dist, 9.)
    dest = (ax + dx * reach / max(.001, dist), az + dz * reach / max(.001, dist))
    if placement is None:
        landing, _ = bridge._player_sweep(owner).resolve((ax, az), dest)
        placement = (landing[0], float(oy), landing[1])
    # Otherwise the caller already traced the actual 3D eye ray against live geometry.
    director.limitless_orbs[:] = [
        b for b in director.limitless_orbs
        if not (b["kind"] == "blue_persistent" and b.get("owner") == owner.identifier)]
    orb = dict(id=f"blue-{director._seq_id}", owner=owner.identifier, kind="blue_persistent",
               pos=list(placement), vel=[0., 0., 0.],
               radius=2.4, remaining=LIFETIME, duration=LIFETIME, color="#38d8ff", accent="#ffffff",
               level=1, cooldown=0., focus=None, ride_left=0., bent_count=0, _bent_ids=set(), _pulse=.5)
    director.limitless_orbs.append(orb)
    return orb


def field_packet(orb):
    focus = orb.get("focus")
    mode = orb.get("output_mode", "active")
    return dict(owner=orb.get("owner"), level=orb["level"], output_mode=mode, managed_output=bool(orb.get("manual_output")),
                influence_radius=0. if mode == "standby" else RADII[orb["level"]],
                cooldown=round(orb["cooldown"], 3), bent_count=orb["bent_count"],
                focus_mode=focus[0] if focus else None,
                chant_remaining=round(focus[1], 3) if focus else 0.,
                ride_remaining=round(orb["ride_left"], 3))


def _blocked(actor):
    return (actor is None or not actor.alive or not actor.roster_visible or any(
        float(getattr(actor, k, 0.0)) > 0 for k in
        ("domain_burnout", "time_lock_remaining", "freeze_remaining", "stagger_remaining")))


def _busy(director, actor):
    chant, combo = director.active_chant, director.active_combo
    return bool((chant and chant.caster_id == actor.identifier) or
                (combo and actor.identifier in (getattr(combo, "attacker_id", ""), getattr(combo, "defender_id", ""))) or
                float(getattr(actor, "ai_telegraph", 0)) > 0)


def _voice(director, actor, field, mode, phase, text):
    # Reuse the established per-actor, opt-in voiced HUD; the final label is
    # deliberately not another native Blue release.
    from anime_director import CHANT_LIBRARY
    director._hud_event(actor.identifier, actor.preset, field["_focus_id"], CHANT_LIBRARY["lapse_blue"],
                        0 if phase == "line" else 1, phase, text)


def request(bridge, actor_id, field_id, mode, *, ai=False):
    actor = bridge._actor(actor_id)
    d = bridge.director
    def ack(ok, reason, message):
        return dict(command="blue_focus", actor=actor_id, field_id=field_id, ok=ok, reason=reason, message=message)
    if mode not in MODES: return ack(False, "invalid_mode", "未知的苍调控")
    if void_controlled(actor): return ack(False, "void_control", "无量空处 · 不能续咏")
    if (_blocked(actor) or actor.preset != "gojo_satoru" or
            bool(getattr(actor, "_player_controlled", False)) == ai):
        return ack(False, "caster_unavailable", "当前不能调控苍")
    orb = next((o for o in d.limitless_orbs if o["kind"] == "blue_persistent"
                and o["id"] == field_id and o.get("owner") == actor.identifier and o["remaining"] > CHANT_TIME), None)
    if orb is None: return ack(False, "anchor_unavailable", "引力锚已消散")
    if orb.get("output_mode") == "standby":
        return ack(False, "anchor_standby", "苍 · 按住 1 续咏后再调控")
    if orb["focus"] or orb["cooldown"] > 1e-6 or _busy(d, actor):
        return ack(False, "cast_busy", "尚未收势")
    if (mode == "stronger" and orb["level"] == 3) or (mode == "softer" and orb["level"] == 1):
        return ack(False, "strength_limit", "吸力已到边界")
    if mode == "ride" and math.dist(actor.anchor, (orb["pos"][0], orb["pos"][2])) > RADII[orb["level"]] + 5:
        return ack(False, "out_of_reach", "已超出借势距离")
    d._seq_id += 1
    orb["_focus_id"] = f"blue-focus:{d._seq_id}"
    orb["focus"] = [mode, CHANT_TIME, ai]
    _voice(d, actor, orb, mode, "line", MODES[mode])
    return ack(True, "", f"苍 · {MODES[mode]}，开始续咏")


def _bend(game, shot, pos, radius, accel, dt):
    if shot.skill_name not in TRAVEL_SKILLS or shot.slash_lock is not None:
        return False
    v = shot.velocity
    speed = math.sqrt(sum(c*c for c in v))
    r = [pos[i] - shot.position[i] for i in range(3)]
    dist = math.sqrt(sum(c*c for c in r))
    if dist >= radius or dist < .1 or speed < 1e-6: return False
    unit = [c/speed for c in v]
    axial = sum(r[i]*unit[i] for i in range(3))
    sideways = [r[i] - axial * unit[i] for i in range(3)]
    norm = math.sqrt(sum(c*c for c in sideways))
    if norm < .01: return False
    if not clear_segment(game, shot.position, pos, reach=radius): return False
    turn = min(speed*.075, accel*dt*(1-dist/radius)) * min(1., norm/dist)
    raw = [v[i] + sideways[i]*turn/norm for i in range(3)]
    fac = speed/math.sqrt(sum(c*c for c in raw))
    v[:] = [c*fac for c in raw]
    return True


def _ride_intercept(bridge, actor, orb, shot):
    """Would the visible shot cross the caster after the chant, and does riding
    actually leave its lane? This neither targets the shooter nor grants dodge."""
    if (shot.skill_name not in TRAVEL_SKILLS or shot.slash_lock is not None or
            not are_factions_hostile(actor.faction, shot.faction) or shot.owner_id == actor.identifier):
        return False
    at = (actor.anchor[0], actor.base_y + 3.4, actor.anchor[1])
    toward = [b-a for a,b in zip(shot.position, at)]
    vv = sum(v*v for v in shot.velocity)
    if vv < 1: return False
    t = sum(a*v for a,v in zip(toward, shot.velocity)) / vv
    if not CHANT_TIME+.04 < t < min(1.30, shot.remaining): return False
    separation = math.sqrt(sum((a-v*t)**2 for a,v in zip(toward, shot.velocity)))
    threshold = 1.3 + min(shot.radius, 2.6)
    if separation > threshold: return False
    dx,dz=orb["pos"][0]-at[0],orb["pos"][2]-at[2]
    distance=math.hypot(dx,dz)
    if not 2. < distance < RADII[orb["level"]]+5.: return False
    vx,vz=shot.velocity[0],shot.velocity[2]
    lateral=abs(dx*vz-dz*vx)/max(1.,math.hypot(vx,vz))
    if lateral < 2.2: return False
    return clear_segment(bridge.game,shot.position,at,reach=50.)


def step(bridge, orb, dt):
    """Read surviving real projectiles after authority's collision step; the next
    flight segment uses this velocity and its normal continuous world checks."""
    actor = bridge._actor(orb.get("owner"))
    if _blocked(actor):
        orb["remaining"] = 0.
        if actor is not None and orb.get("focus"):
            _voice(bridge.director, actor, orb, orb["focus"][0], "interrupted", "苍 · 续咏中断")
        return False
    if dt <= 0: return True
    if orb.get("output_mode") == "standby":
        # A dim anchor is still available for Red fusion, but does no physics work.
        orb["focus"] = None
        orb["ride_left"] = 0.
        return True
    d = bridge.director
    orb["cooldown"] = max(0., orb["cooldown"]-dt)
    held = void_controlled(actor)
    if held:
        # The existing field is physical; the caster's new or queued orders aren't.
        if orb["focus"]:
            _voice(d, actor, orb, orb["focus"][0], "interrupted", "苍 · 续咏中断")
            orb["focus"] = None
        orb["ride_left"] = 0.
    focus = orb["focus"]
    if focus:
        mode, left, ai = focus
        if _busy(d, actor) or bool(getattr(actor, "_player_controlled", False)) == ai:
            _voice(d, actor, orb, mode, "interrupted", "苍 · 续咏中断")
            orb["focus"] = None
        elif left > dt + 1e-8:
            focus[1] -= dt
        else:
            orb["level"] += {"stronger": 1, "softer": -1, "ride": 0}[mode]
            orb["focus"] = None
            orb["radius"] = 2.4 + .45 * (orb["level"] - 1)  # visible core, not the gameplay range
            orb["cooldown"] = .55
            if mode == "ride": orb["ride_left"] = .34
            _voice(d, actor, orb, mode, "release", f"苍 · {MODES[mode]}")
    pos, level = orb["pos"], orb["level"]
    radius = RADII[level]
    if orb["ride_left"] > 0:
        dx, dz = pos[0]-actor.anchor[0], pos[2]-actor.anchor[1]
        dist = math.hypot(dx, dz)
        consume = min(dt, orb["ride_left"])
        speed = 13. + level*3.
        delta = min(max(0., dist-1.15), speed*consume)
        orb["ride_left"] -= consume
        if dist > radius + 5 or delta <= 1e-6 or bridge._move_player(actor, dx*delta/dist, dz*delta/dist):
            orb["ride_left"] = 0.
    in_flight = []
    for shot in bridge.game.combat_feel.projectiles:
        if shot.owner_id != actor.identifier and are_factions_hostile(actor.faction, shot.faction) and _bend(bridge.game,shot,pos,radius,ACCELERATION[level],dt):
            in_flight.append(shot)
            if shot.identifier not in orb["_bent_ids"]:
                orb["bent_count"] += 1
                orb["_bent_ids"].add(shot.identifier)
    # Bound bookkeeping by currently living shots, not battle duration.
    if orb["_bent_ids"]:
        orb["_bent_ids"].intersection_update(p.identifier for p in bridge.game.combat_feel.projectiles)
    for other in bridge.game.roster.actors.values():
        if (other is actor or not other.alive or not other.roster_visible or
                str(other.faction).lower() == "neutral" or not are_factions_hostile(other.faction, actor.faction)): continue
        dx,dz=pos[0]-other.anchor[0],pos[2]-other.anchor[1]
        dist=math.hypot(dx,dz)
        if dist < .01 or math.hypot(dist,pos[1]-other.base_y-3.4) >= radius:continue
        delta=min(max(0.,dist-1.5),(2.2+level*1.5)*dt)
        torso=(other.anchor[0],other.base_y+3.4,other.anchor[1])
        if delta>0 and clear_segment(bridge.game,pos,torso,reach=radius):
            bridge._move_player(other,dx*delta/dist,dz*delta/dist)
    orb["_pulse"] -= dt
    if orb["_pulse"] <= 0:
        orb["_pulse"] += .5
        move_loose(bridge.game, pos, radius=radius, impulse=-(1.+.65*level), require_los=True)
    if (not held and not getattr(actor, "_player_controlled", False) and not orb["focus"]
            and not _busy(d,actor) and not orb["cooldown"]):
        # A read of nearby physical shots, not a clairvoyant target detector.
        if any(_ride_intercept(bridge,actor,orb,shot) for shot in bridge.game.combat_feel.projectiles):
            request(bridge,actor.identifier,orb["id"],"ride",ai=True)
        elif in_flight and level<3:
            request(bridge,actor.identifier,orb["id"],"stronger",ai=True)
    return True


def observe_casts(bridge):
    """A real release is observable even if its shot hit before this tick."""
    tickets = getattr(getattr(bridge.game, "combat_feel", None), "blue_releases", None)
    if not isinstance(tickets, deque) or not tickets:  # a presentation-only director has no flight authority
        return
    director = bridge.director
    seen = set()
    while tickets:
        shot, origin, aim = tickets.popleft()
        owner = bridge._actor(shot.owner_id)
        key = (shot.owner_id, shot.loadout_cast_id or shot.identifier)
        if key in seen or _blocked(owner) or owner.preset != "gojo_satoru":
            continue
        seen.add(key)
        director._seq_id += 1
        create(director,bridge,owner,aim,origin=(origin[0],owner.base_y+3.4,origin[2]))
