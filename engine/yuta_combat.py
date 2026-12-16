"""Optional pair duel. Decisions, wind-ups, collision and the sword deck live here."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import actor_cues
import body_links
import boss_ai
import domain_engine
import skill_scene_interactions as scene
import web_fps_aim as aim
import world_boss
import world_runtime

YUTA, RIKA, DOMAIN = "yuta_okkotsu", "rika", "authentic_mutual_love"
BOND, VOICE, BEAM, DRAW, ICE, CUT = "rika_link", "cursed_speech", "pair_beam", "draw_copy", "thin_ice", "copied_cut"
SLASHES = ("iaido", "return_cut", "crescent")
CLAW, POUND = "rika_claw", "rika_slam"
SLOTS = {"1": BOND, "2": VOICE, "3": BEAM, "4": DRAW, "5": DOMAIN, "6": ICE}
# distance, wind-up, recovery, cooldown, CE, damage, resistance channel
MOVES = {
    BOND: (0, .32, .32, 300, 80, 0, ""),
    VOICE: (28, .22, .38, 5., 42, 18, "impact"),
    BEAM: (72, .58, .5, 7., 92, 145, "impact"),
    ICE: (12, .24, .38, 3., 35, 72, "spatial_subdivision"),
    CUT: (24, .17, .38, 0., 0, 82, "slash"),
    CLAW: (4.4, .28, .47, 0., 0, 44, "slash"),
    POUND: (4.4, .4, .55, 0., 0, 65, "impact"),
    SLASHES[0]: (3.6, .09, .24, .33, 0, 32, "slash"),
    SLASHES[1]: (3.7, .11, .26, .37, 0, 36, "slash"),
    SLASHES[2]: (4., .17, .35, .52, 0, 49, "slash"),
}


def register():
    for preset, hp, skills, ranged in (
        (YUTA, 1650., SLASHES + (VOICE, BEAM, ICE, BOND), (VOICE, BEAM, ICE)),
        (RIKA, 840., (CLAW, POUND), ()),
    ):
        world_runtime.register_boss_preset(preset, hp)
        boss_ai.PRESET_DEFAULT_ARCHETYPE[preset] = preset
        boss_ai.ARCHETYPE_PROFILES[preset] = boss_ai.AIProfile(
            preset, 2.4, 13.5, .59, .34, skills, ranged_skills=ranged, seek_touch=True)
        boss_ai.CONTEXT_SKILL_PICKERS[preset] = pick
    for move, (reach, _, _, _, _, damage, channel) in MOVES.items():
        if damage:
            boss_ai.SKILL_DAMAGE_PROFILE[move] = (damage, channel, "blast", 2.8 if reach < 20 else 4.8, .9)


def build_proxy(builder, ground, x, z, preset, identifier):
    # The server only needs hit proxies. Web uses the native authoring rigs.
    base, parts, start = ground(x, z), {}, len(builder.glyphs)
    h = 2.85 if preset == RIKA else 1.8

    def tube(part, a, b, r, tint):
        parts[part] = []
        def at(p):
            return x + p[0]*h, base + p[1]*h, z
        world_boss._add_lofted_tube(builder, parts, at(a), at(b), r*h, .84*r*h,
                                    part, tint, rings=7, slices=9)
    tube("torso", (0, .35), (0, .79), .17, "#ebe8da")
    tube("head", (0, .8), (0, .96), .11, "#c3bfbd" if preset == RIKA else "#292534")
    for s, side in ((-1, "right"), (1, "left")):
        tube("arm-" + side, (.17*s, .76), (.21*s, .43), .06, "#ece7de")
        tube("leg-" + side, (.075*s, .4), (.08*s, .04), .07, "#24233a")
    return world_boss._make_boss_actor(builder, start, base, x, z, preset, identifier,
                                      840 if preset == RIKA else 1650, 140, 13.5, h*.6, (1., 0.), 2., parts)


def companion(game, actor):
    ally = game.roster.actors.get(getattr(actor, "_rika_id", None))
    if ally and ally.alive and ally.roster_visible and game.elapsed < ally._bond_until:
        return ally


def summon(game, actor):
    if getattr(actor, "_rika_id", None):
        return False
    x, z = actor.anchor
    coll = game.collision
    for dx, dz in ((0, -2.2), (0, 2.2), (-2.2, 0), (2.2, 0), (2.3, 2.3), (-2.3, -2.3)):
        spot = x + dx, z + dz
        y = coll.support_height(spot[0], actor.base_y, spot[1])
        if abs(y-actor.base_y) > 1. or coll.blocked_3d(spot[0], y, spot[1], radius=.58, height=2.85):
            continue
        if not scene.clear_segment(game, (x, actor.base_y+1, z), (spot[0], y+1, spot[1]), reach=4):
            continue
        spawn = world_runtime.basic_spawn(RIKA, anchor=spot, hp=840., faction=actor.faction)
        ally = game.roster._create_dynamic_actor(spawn)
        if not ally:
            break
        game.roster._apply_spawn_stats(ally, spawn)
        ally.base_y, ally._bond_until = y, game.elapsed + 300.
        ally._bond_owner, actor._rika_id = actor.identifier, ally.identifier
        game.roster.actors[ally.identifier] = ally
        actor_cues.release(game, ally, BOND, recovery=.65)
        return True
    return False


def field(game, actor):
    dom = game.domain_manager.active.get(actor.identifier)
    if dom is None or dom.spec.domain_id != DOMAIN:
        return None
    if not hasattr(dom, "_copies"):
        # One reveal per sword. RNG is stable within a match and not sent to the client.
        rng = random.Random(f"{actor.identifier}:{dom.opened_at}")
        deck = [VOICE, CUT, ICE] * 7
        rng.shuffle(deck)
        dom._copies, dom._held = {}, None
        x, z = actor.anchor
        for i, move in enumerate(deck):
            angle, r = 2.399963*i, 1.15 if i == 0 else 3.2 + 3.65*(i//5)
            # Centre on the shell, never follow a moving owner.
            sx, sz = dom.center[0]+math.cos(angle)*r, dom.center[2]+math.sin(angle)*r
            y = game.collision.support_height(sx, actor.base_y, sz)
            if not game.collision.blocked_3d(sx, y, sz, radius=.18, height=1.45):
                dom._copies[i] = ((sx, y, sz), move)
    return dom


def nearest(game, actor, dom):
    if dom is None or dom._held:
        return None
    pos = actor.anchor[0], actor.base_y, actor.anchor[1]
    candidates = ((math.dist(pos, pt), i) for i, (pt, _) in dom._copies.items()
                  if math.dist(pos, pt) <= 3.2 and scene.clear_segment(game,
                      (pos[0], pos[1]+.8, pos[2]), (pt[0], pt[1]+.8, pt[2]), reach=3.2))
    return min(candidates, default=(0, None))[1]


def status(game, actor):
    dom, ally = field(game, actor), companion(game, actor)
    return {"bond": round(ally._bond_until-game.elapsed, 1) if ally else 0,
            "spent": bool(getattr(actor, "_rika_id", None)),
            "cooldowns": {k: round(t-game.elapsed, 2) for k, t in getattr(actor, "_pair_cd", {}).items()
                          if t > game.elapsed},
            "held": dom._held if dom else None, "near": nearest(game, actor, dom),
            "swords": [[i, *(round(c, 2) for c in pt)] for i, (pt, _) in dom._copies.items()] if dom else []}


def reason(game, actor, move, *, copied=False):
    if move in SLASHES and {body_links.LEFT, body_links.RIGHT} <= set(body_links.broken(actor)):
        return "no_striking_limb"
    if move not in SLASHES and actor.preset == YUTA and getattr(actor, "domain_burnout", 0.) > 0:
        return "ct_burnout"
    if move == BOND and getattr(actor, "_rika_id", None):
        return "bond_spent"
    if move == BEAM and not companion(game, actor):
        return "need_rika"
    if move in (VOICE, ICE) and not copied and not companion(game, actor):
        return "need_rika"
    if not copied and game.elapsed < getattr(actor, "_pair_cd", {}).get(move, 0.):
        return "cooldown"
    dm = game.domain_manager
    if not copied and MOVES[move][4] and dm._reserve(actor, dm._resource_profile(actor)) < MOVES[move][4]:
        return "low_energy"


def resolve(game, actor, move, target, point, *, copied=False):
    reach, _, recovery, cd, cost, _, _ = MOVES[move]
    amount = 0.
    if move == BOND:
        if not summon(game, actor):
            return False
    elif target and target.alive and target.roster_visible and game.elapsed >= getattr(
            game, "_invincible_until", {}).get(target.identifier, 0):
        amount = boss_ai._apply_damage_to_actor(game, actor, target, move,
                                               boss_ai.resolve_profile(actor), impact=(point, tuple(x-y for x, y in zip(point, chest(game, actor)))))
        if amount > 0 and move == VOICE:
            target.time_lock_remaining = max(target.time_lock_remaining, .85)
    if move == BEAM:
        actor_cues.release(game, companion(game, actor), move, recovery=recovery)
    if not copied:
        actor._pair_cd = {**getattr(actor, "_pair_cd", {}), move: game.elapsed + cd}
        if cost:
            dm = game.domain_manager
            dm._spend(actor, dm._resource_profile(actor), cost)
    actor_cues.release(game, actor, move, point=point, amount=amount, recovery=recovery)
    actor._pair_recover = game.elapsed + recovery
    return True


@dataclass(frozen=True)
class Cast:
    skill: str
    start: float
    due: float
    direction: tuple
    field: object = None


def command(bridge, actor, key, sight):
    game, now = bridge.game, bridge.game.elapsed
    move = SLOTS.get(key)
    if key == "LMB":
        step = actor._pair_step if now < getattr(actor, "_pair_chain", -1.) else 0
        move = SLASHES[step]

    def ack(ok=True, why=""):
        return {"ok": ok, "skill": move, "actor": actor.identifier, **({"reason": why} if why else {})}

    if not actor.alive or not actor.roster_visible or getattr(actor, "frozen", False) or actor.time_lock_remaining > 0:
        return ack(False, "disabled")
    if not move:
        return ack(False, "unknown_slot")
    if getattr(actor, "_pair_cast", None) or now < getattr(actor, "_pair_recover", 0.):
        return ack(False, "cast_busy")
    if move == DOMAIN:
        dom = bridge._open_domain(actor, DOMAIN)
        if not dom:
            return ack(False, "domain_unavailable")
        field(game, actor)
        actor_cues.release(game, actor, move, recovery=.52)
        return ack()
    copied = None
    if move == DRAW:
        copied = field(game, actor)
        if not copied:
            return ack(False, "need_domain")
        if not copied._held:
            index = nearest(game, actor, copied)
            if index is None:
                return ack(False, "approach_blade")
            _, copied._held = copied._copies.pop(index)
            actor_cues.release(game, actor, move, recovery=.22)
            actor._pair_recover = now + .22
            return {**ack(), "reveal": copied._held}
        move = copied._held
    why = reason(game, actor, move, copied=bool(copied))
    if why:
        return ack(False, why)
    if not sight and move != BOND:
        return ack(False, "aim_required")
    if copied:
        copied._held = None
    actor._pair_cast = Cast(move, now, now+MOVES[move][1], sight.direction if sight else (0, 0, 1), copied)
    if key == "LMB":
        actor._pair_step, actor._pair_chain = (step+1) % 3, now+1.25
    return {**ack(), "windup": MOVES[move][1]}


def advance(bridge):
    game = bridge.game
    for actor in list(game.roster.actors.values()):
        owner_id = getattr(actor, "_bond_owner", None)
        if owner_id and actor.alive:
            owner = game.roster.actors.get(owner_id)
            if not owner or not owner.alive or game.elapsed >= actor._bond_until:
                actor.hp, actor.dead, actor.roster_visible = 0., True, False
                game.roster._sync_visibility()
        cast = getattr(actor, "_pair_cast", None)
        if not cast:
            continue
        if (not actor.alive or not actor.roster_visible or not getattr(actor, "_player_controlled", False)
                or actor.time_lock_remaining > 0 or getattr(actor, "frozen", False) or domain_engine.void_controlled(actor)
                or (cast.field and field(game, actor) is not cast.field)
                or reason(game, actor, cast.skill, copied=bool(cast.field))):
            actor._pair_cast = None
            continue
        if game.elapsed < cast.due:
            continue
        actor._pair_cast = None
        start = actor.anchor[0], actor.base_y + bridge._body_dims(actor)[0], actor.anchor[1]
        sight = aim.Sight(start, cast.direction)
        distance, target, _ = aim.trace(bridge, actor, sight, MOVES[cast.skill][0])
        if not resolve(game, actor, cast.skill, target, sight.point(distance), copied=bool(cast.field)):
            bridge.event_feed.append({"text": "「里香」周围没有落脚点", "t": game.elapsed})


def pick(actor, target, profile, *, game=None):
    n = getattr(actor, "ai_cast_count", 0)
    d = math.dist(actor.anchor, target.anchor)
    if actor.preset == RIKA:
        return (CLAW, POUND)[n % 2] if d <= 4.3 else ""
    choices = [BOND]
    if game.domain_manager.can_expand(actor) and n >= 3 and d < 19.:
        return DOMAIN
    if d <= 3.7:
        choices.append(SLASHES[n % 3])
    choices.extend((ICE, VOICE, BEAM))
    return next((m for m in choices if (m == BOND or d <= MOVES[m][0]) and not reason(game, actor, m)), "")


def chest(game, actor):
    return (actor.anchor[0], actor.base_y + .65 * aim.dims(
        actor, metric_height=getattr(game, "_metric_height", None))[1], actor.anchor[1])


def ai_release(game, actor, target, move):
    if move == DOMAIN:
        if game.domain_manager.expand(game, actor):
            field(game, actor)
            actor_cues.release(game, actor, move, recovery=.52)
            return True
        return False
    if move not in MOVES or reason(game, actor, move):
        return False
    origin, point = chest(game, actor), chest(game, target)
    if move != BOND and not scene.clear_segment(game, origin, point, reach=MOVES[move][0]):
        return False
    return resolve(game, actor, move, target, point)
