"""First-person Blue gesture. Inputs express intent; the bridge owns the orb."""
from dataclasses import dataclass
import math

import blue_field
import boss_ai
from domain_engine import void_controlled
import web_fps_aim
from anime_director import CHANT_LIBRARY

HOLD_SECONDS = .24
SUSTAIN_SECONDS = 1.
WATCHDOG = 2.0
MIN_RANGE, DEFAULT_RANGE, MAX_RANGE = 3., 9., 34.
PLACE_SPEED = 24.
BURST_RADIUS = 5.5


@dataclass
class Hold:
    token: int
    started: float
    last_seen: float
    yaw: float
    pitch: float
    distance: float = DEFAULT_RANGE
    moved: bool = False
    field_id: str | None = None
    beat: int = 0
    next_beat: float = 0.


class ManualBlueControl:
    def __init__(self):
        self.holds = {}
        self.ready_at = {}

    def clear(self):
        self.holds.clear()
        self.ready_at.clear()

    @staticmethod
    def _available(bridge, actor):
        return (not blue_field._blocked(actor) and actor.preset == "gojo_satoru"
                and getattr(actor, "_player_controlled", False) and not void_controlled(actor)
                and not blue_field._busy(bridge.director, actor)
                and not (getattr(actor, "_vector_loadout", None) and actor._vector_loadout.get("1")))

    @staticmethod
    def _anchor(bridge, owner):
        return next((o for o in bridge.director.limitless_orbs
                     if o["kind"] == "blue_persistent" and o.get("owner") == owner
                     and o["remaining"] > 0.), None)

    def state(self, bridge, owner):
        hold = self.holds.get(owner)
        if not hold:
            return None
        age = bridge.game.elapsed - hold.started
        return dict(stage=("sustain" if age >= SUSTAIN_SECONDS else "steer" if hold.moved else "arming"),
                    distance=round(hold.distance, 1), field_id=hold.field_id)

    @staticmethod
    def _aim(bridge, actor, hold):
        return bridge._fps_aim(actor, dict(view="first_person", yaw=hold.yaw, pitch=hold.pitch))

    @staticmethod
    def _point(bridge, sight, distance):
        hit = web_fps_aim._solid(bridge, sight, distance)
        return sight.point(distance if hit is None else max(0., hit - .35))

    def _move(self, bridge, orb, destination, dt):
        prev = tuple(orb["pos"])
        distance = math.dist(prev, destination)
        if distance < 1.e-4:
            return
        ray = web_fps_aim.Sight(prev, tuple((b-a)/distance for a,b in zip(prev,destination)))
        step = min(distance, PLACE_SPEED * dt)
        orb["pos"][:] = self._point(bridge, ray, step)

    def advance(self, bridge, dt):
        now = float(bridge.game.elapsed)
        for owner, hold in tuple(self.holds.items()):
            actor = bridge._actor(owner)
            if now-hold.last_seen > WATCHDOG or not self._available(bridge, actor):
                self.holds.pop(owner, None)
                continue
            if now-hold.started < HOLD_SECONDS:
                continue
            orb = self._anchor(bridge, owner)
            if hold.moved and (orb is None or orb["id"] != hold.field_id):
                # Red consumed the field (or it was replaced): no ghost respawn.
                self.holds.pop(owner, None)
                continue
            sight = self._aim(bridge, actor, hold)
            desired = self._point(bridge, sight, hold.distance)
            if orb is None:
                if math.dist(sight.origin, desired) <= .4:
                    continue
                bridge.director._seq_id += 1
                orb = blue_field.create(bridge.director, bridge, actor, desired,
                                        origin=sight.origin, placement=desired)
            if not hold.moved:
                hold.field_id = orb["id"]
                hold.moved = True
                hold.next_beat = hold.started + SUSTAIN_SECONDS
            elif dt > 0:
                self._move(bridge, orb, desired, dt)
            if now >= hold.next_beat:
                spec = CHANT_LIBRARY["lapse_blue"]
                index = hold.beat % len(spec.beats)
                bridge.director._hud_event(owner, actor.preset, f"blue-sustain:{orb['id']}:{hold.token}",
                                          spec, hold.beat, "line", spec.beats[index])
                hold.beat += 1
                hold.next_beat = now + spec.beat_interval
                # Refresh the same anchor, not a new cast or a second projectile.
                orb["remaining"] = max(orb["remaining"], blue_field.LIFETIME)

    def consume_for_punch(self, bridge, actor):
        hold = self.holds.get(actor.identifier)
        if not hold or not self._available(bridge, actor):
            return False
        if bridge.game.elapsed-hold.last_seen > WATCHDOG:
            return False
        self.holds.pop(actor.identifier, None)
        orb = self._anchor(bridge, actor.identifier)
        if hold.field_id and orb is not None and orb["id"] == hold.field_id:
            orb["remaining"] = 0.
        return True

    def handle(self, bridge, command):
        phase = command.get("phase")
        owner = str(command.get("actor_id", ""))
        token = command.get("token")
        ack = dict(command="blue_control", phase=phase, actor=owner, token=token, ok=False)
        if type(token) is not int or not 0 <= token <= 2**31-1 or phase not in ("start", "aim", "release", "cancel"):
            return {**ack, "reason": "invalid_blue_control"}
        hold = self.holds.get(owner)
        if phase == "cancel":
            if hold and hold.token == token:
                self.holds.pop(owner, None)
            return {**ack, "ok": True}
        actor = bridge._actor(owner)
        if not self._available(bridge, actor):
            return {**ack, "reason": "caster_unavailable"}
        angles = (command.get("yaw"), command.get("pitch"))
        distance = command.get("distance", DEFAULT_RANGE)
        if not all(type(v) in (int, float) and math.isfinite(v) for v in (*angles, distance)):
            return {**ack, "reason": "invalid_aim"}
        now = float(bridge.game.elapsed)
        distance = min(MAX_RANGE, max(MIN_RANGE, distance))
        if phase == "start":
            if hold or now < self.ready_at.get(owner, -1.):
                return {**ack, "reason": "busy_or_cooldown"}
            self.holds[owner] = Hold(token, now, now, *angles, distance)
            return {**ack, "ok": True}
        if not hold or hold.token != token or now-hold.last_seen > WATCHDOG:
            return {**ack, "reason": "no_matching_hold"}
        hold.yaw, hold.pitch = angles
        hold.last_seen = now
        actor._last_player_input_at = now
        hold.distance = distance
        if phase == "aim":
            return {**ack, "ok": True}
        self.holds.pop(owner, None)
        if hold.moved or now-hold.started >= HOLD_SECONDS:
            return {**ack, "ok": True, "outcome": "placed" if hold.moved else "no_anchor"}
        sight = self._aim(bridge, actor, hold)
        orb = self._anchor(bridge, owner)
        center = tuple(orb["pos"]) if orb else self._point(bridge, sight, DEFAULT_RANGE)
        if not orb and math.dist(sight.origin, center) <= .4:
            return {**ack, "reason": "blocked_placement"}
        if orb:
            orb["remaining"] = 0.
        self.ready_at[owner] = now + .85
        game = bridge.game
        radius = BURST_RADIUS + (orb["level"]-1 if orb else 0)
        hits = []
        for target in game.roster.actors.values():
            if target is actor or not target.alive or not target.roster_visible or not boss_ai.are_factions_hostile(actor.faction, target.faction):
                continue
            torso = (target.anchor[0], target.base_y + bridge._body_dims(target)[1]*.62, target.anchor[1])
            gap = math.dist(center, torso)
            if gap > radius:
                continue
            if gap > 1.e-4:
                ray = web_fps_aim.Sight(center, tuple((b-a)/gap for a,b in zip(center,torso)))
                wall = web_fps_aim._solid(bridge, ray, gap)
                if wall is not None and wall < gap-.01:
                    continue
            dealt = boss_ai._apply_damage_to_actor(game, actor, target, "lapse_blue", boss_ai.resolve_profile(actor),
                         impact=(torso, tuple(b-a for a,b in zip(center,torso))), power_scale=1.-.55*gap/radius)
            if dealt > 0:
                hits.append(target.identifier)
        game.combat_feel.spawn_shock_ring(center, max_radius=radius, color="#4de8ff", duration=.42)
        return {**ack, "ok": True, "outcome": "detonated", "point": list(center), "hits": hits}
