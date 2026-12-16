"""Bounded, terrain-backed high-ground choices for autonomous city duels."""

from dataclasses import dataclass
import math

import vertical_traversal as traverse


DUELISTS = frozenset(("gojo_satoru", "ryomen_sukuna"))
CITY_SCENES = frozenset(("tokyo_10km", "shibuya_scramble", "shibuya_ward_2025"))
SURVEY_DELAY = .8
CANDIDATES_PER_PROBE = 2
SHORTLIST_SIZE = 8
RETRY_DELAY = 4.
SUCCESS_DELAY = 12.


@dataclass
class RoofRoute:
    box: object
    foot: tuple
    inward: tuple
    top: float
    until: float
    target_id: str
    intent: str
    phase: str = "approach"
    stalled_for: float = 0.
    via: tuple | None = None


def clear(actor, now, *, delay=RETRY_DELAY):
    if getattr(actor, "_duel_roof_route", None) is not None:
        actor._duel_roof_route = None
        if getattr(actor, "_shift_mode", "normal") == "climb":
            actor._shift_mode = "normal"
        actor._duel_roof_after = now + delay


def _inside(box, point, pad=0.):
    x, z = point
    return abs(x - box.x) < box.half_width + pad and abs(z - box.z) < box.half_depth + pad


def _edge_points(box, actor, radius):
    x, z = actor.anchor
    bx, bz = box.x, box.z
    hw, hd = box.half_width, box.half_depth
    margin = radius + .44
    for axis, (fixed, width, other, depth, nearest) in enumerate(
            ((bx, hw, bz, hd, z), (bz, hd, bx, hw, x))):
        nearest = max(other - depth + 1.2, min(other + depth - 1.2, nearest))
        tangents = dict.fromkeys(max(other - depth + 1.2, min(other + depth - 1.2, nearest + off))
                                for off in (0., -2.5, 2.5))
        for side in (-1, 1):
            for tangent in tangents:
                edge = fixed + side * (width + margin)
                yield (((edge, tangent), (-side, 0.)) if axis == 0
                       else ((tangent, edge), (0., -side)))


def _plan(game, actor, target, dist, now, intent, *, cursor=0):
    coll = game.collision
    sweep = traverse.sweep_for(game, actor)
    if sweep is None or not traverse.is_grounded(game, actor):
        return None
    max_leg = 27. if intent == "contest" else 24.
    vectors = coll.vector_buildings
    contenders = []
    for box in coll.colliders:
        if (getattr(box, "label", "") not in ("midrise", "skyscraper", "macro-building", "subway", "kiosk", "viaduct")
                or id(box) in coll.breached_colliders
                or not 2.2 <= box.height - actor.base_y <= 33.
                or min(box.half_width, box.half_depth) < 1.4):
            continue
        if intent == "contest" and (not _inside(box, target.anchor)
                                    or abs(target.base_y - box.height) > 3.):
            continue
        if _inside(box, actor.anchor) or math.hypot(
                max(0., abs(actor.anchor[0] - box.x) - box.half_width),
                max(0., abs(actor.anchor[1] - box.z) - box.half_depth)) > max_leg:
            continue
        local = []
        for foot, inward in _edge_points(box, actor, sweep.radius):
            leg = math.dist(actor.anchor, foot)
            # The retreat's first leg must buy space, not run through the foe.
            if (leg > max_leg
                    or (intent == "take_high_ground"
                        and math.dist(target.anchor, foot) < max(3.0, dist - min(5., leg * .35)))):
                continue
            rise = box.height - actor.base_y
            score = leg + rise * .20 + (16. if rise < 4. else 0.)
            local.append((score, box, foot, inward))
        contenders.extend(sorted(local, key=lambda row: row[0])[:4])

    def lane(start, end):
        landing, blocked = sweep.resolve(start, end, allow_push=False)
        return not blocked and math.dist(landing, end) <= .08

    # Probe the shortlist in small batches across decision ticks. A failed
    # survey cannot put a full street worth of live sweeps on one frame.
    shortlist = sorted(contenders, key=lambda row: row[0])[:SHORTLIST_SIZE]
    cursor %= len(shortlist) or 1
    detours = 0
    for _, box, foot, inward in shortlist[cursor:cursor + CANDIDATES_PER_PROBE]:
        # A surveyed rectangle can have street-facing setbacks or holes.
        # Probe the actual facade before spending seconds walking toward it.
        if not traverse._wall_ahead(game, actor, inward, sweep, anchor=foot):
            continue
        x, z = (foot[i] + inward[i] * (sweep.radius + 1.5) for i in (0, 1))
        # Probe the owner we actually chose instead of scanning all the
        # city's roofs for every alternate foot of the same building.
        macro_top = None
        if vectors.owns(box):
            top = vectors.roof_height(box, x, box.height + 2., z)
        else:
            top = macro_top = coll.mounted_macro_top(x, z)
        if top is None or abs(top - box.height) > 2.:
            continue
        # Analytic/proxy top alone does not guarantee solid stepping support.
        if (abs(sweep.vertical_limit(top + .08, top - .12, (x, z)) - top) > .06
                and macro_top != top):
            continue
        # Try at most one short dogleg in a planning tick. This isn't a
        # second global nav graph, and never drives through a blocked lane.
        via = None
        if not lane(actor.anchor, foot):
            if detours >= 1:
                continue
            detours += 1
            dx, dz = (foot[i] - actor.anchor[i] for i in (0, 1))
            length = math.hypot(dx, dz)
            if length < 2.:
                continue
            for side in (-1, 1):
                point = (actor.anchor[0] + dx * .55 - dz / length * side * 3.8,
                         actor.anchor[1] + dz * .55 + dx / length * side * 3.8)
                if lane(actor.anchor, point) and lane(point, foot):
                    via = point
                    break
            if via is None:
                continue
        return RoofRoute(box, foot, inward, top, now + 7., target.identifier, intent, via=via)
    return None


def _descent(game, actor, target, box, now):
    """Select an open edge toward the target, then let normal gravity take over."""
    coll = game.collision
    sweep = traverse.sweep_for(game, actor)
    if sweep is None or not traverse.is_grounded(game, actor):
        return None
    goal = tuple(float(v) for v in target.anchor)
    points = sorted(_edge_points(box, actor, sweep.radius),
                    key=lambda pair: math.dist(pair[0], goal))
    for point, axis in points:
        # Go just outside the damaged-block support radius. The exit still
        # traverses the real rooftop and never plans a pose/height change.
        point = tuple(point[i] - axis[i] * .9 for i in (0, 1))
        if (math.dist(actor.anchor, point) > 18.
                or math.dist(point, goal) >= math.dist(actor.anchor, goal)):
            continue
        ground = coll.support_height(point[0], actor.base_y, point[1])
        if not 2. <= actor.base_y - ground <= 33.:
            continue
        landing, blocked = sweep.resolve(actor.anchor, point, allow_push=False)
        if not blocked and math.dist(landing, point) < .08:
            return RoofRoute(box, point, axis, actor.base_y, now + 3.,
                             target.identifier, "drop_to_pursue", phase="descent")
    return None


def step(game, actor, target, dist, dt, now, events, move):
    """Claim only a meaningful route; otherwise the regular ground AI owns the tick."""
    route = getattr(actor, "_duel_roof_route", None)
    if (getattr(getattr(game, "scene_blueprint", None), "scene_id", "") not in CITY_SCENES
            or actor.preset not in DUELISTS or target.preset not in DUELISTS
            or getattr(actor, "_player_controlled", False)
            or getattr(target, "_player_controlled", False)
            or traverse.immobilized(actor)
            or getattr(actor, "_void_lock_sources", None)
            or actor.ai_telegraph > 0.
            or math.hypot(*getattr(actor, "knockback_vel", (0., 0.))) > 2.):
        clear(actor, now)
        return False

    if route is None:
        roof = getattr(actor, "_duel_roof_hold", None)
        if roof is not None:
            box, ready = roof
            if (id(box) in game.collision.breached_colliders
                    or not _inside(box, actor.anchor, pad=.8) or actor.base_y < box.height - 2.):
                actor._duel_roof_hold = None
            elif (now >= ready and dist >= 9. and not _inside(box, target.anchor)
                  and actor.base_y - target.base_y >= 4.):
                actor._duel_roof_hold = (box, now + SURVEY_DELAY)
                route = _descent(game, actor, target, box, now)
                if route is not None:
                    actor._duel_roof_route = route
                    events.append(f"{actor.identifier}:roof_route:drop_to_pursue")

    if route is None:
        if now < getattr(actor, "_duel_roof_after", 0.):
            return False
        # Only contest real raised support, not an airborne evasion. Gojo
        # takes elevation when pressured and recovering; Sukuna answers that
        # position instead of randomly launching another dodge.
        if 2.2 <= target.base_y - actor.base_y <= 33. and dist <= 35.:
            intent = "contest"
        elif (actor.preset == "gojo_satoru" and 2.8 <= dist <= 21.
              and (dist <= 8. or actor.ai_cooldown >= .25 or getattr(actor, "domain_burnout", 0.) > 0.) and actor.base_y < 2.):
            intent = "take_high_ground"
        else:
            return False
        actor._duel_roof_after = now + SURVEY_DELAY
        cursor = getattr(actor, "_duel_roof_cursor", 0)
        route = _plan(game, actor, target, dist, now, intent, cursor=cursor)
        if route is None:
            actor._duel_roof_cursor = (cursor + CANDIDATES_PER_PROBE) % SHORTLIST_SIZE
            return False
        actor._duel_roof_cursor = 0
        actor._duel_roof_route = route
        events.append(f"{actor.identifier}:roof_route:{intent}")

    if (now > route.until or route.target_id != target.identifier
            or id(route.box) in game.collision.breached_colliders
            or dist > 48.):
        clear(actor, now)
        return False
    if (route.intent == "contest" and route.phase == "approach"
            and not _inside(route.box, target.anchor)):
        clear(actor, now)
        return False

    before = (*actor.anchor, actor.base_y)
    if route.phase == "descent":
        if actor.base_y < route.top - .15 or math.dist(actor.anchor, route.foot) < .10:
            actor._duel_roof_hold = None
            clear(actor, now, delay=SUCCESS_DELAY)
            return False
        length = math.dist(actor.anchor, route.foot)
        scale = min(1., 9. * dt / length)
        move(game, actor, *(scale * (b - a) for a, b in zip(actor.anchor, route.foot)))

    if route.phase == "approach":
        goal = route.via if route.via is not None else route.foot
        delta = tuple(goal[i] - actor.anchor[i] for i in (0, 1))
        length = math.hypot(*delta)
        if length > .10:
            scale = min(1., 11. * dt / length)
            move(game, actor, *(v * scale for v in delta))
        elif route.via is not None:
            route.via = None
        else:
            route.phase = "climb"
    if route.phase == "climb":
        mode = traverse.climb_step(game, actor, route.inward, dt)
        if mode == "crest":
            if abs(actor.base_y - route.top) <= .12:
                move(game, actor, *(v * 5. * dt for v in route.inward))
                if (game.collision.support_height(actor.anchor[0], actor.base_y, actor.anchor[1])
                        >= route.top - .065):
                    actor._duel_roof_hold = (route.box, now + 2.)
                    clear(actor, now, delay=SUCCESS_DELAY)
                    events.append(f"{actor.identifier}:roof_landed:{route.intent}")
                    return True
        if mode is None:
            if getattr(actor, "_shift_mode", "normal") == "climb":
                actor._shift_mode = "normal"
            # A façade may be recessed slightly from its coarse planning box.
            # Approach through the normal sweep; never snap to the proxy.
            if math.dist(actor.anchor, route.foot) < .60:
                move(game, actor, *(v * 3. * dt for v in route.inward))
    displacement = math.dist(before, (*actor.anchor, actor.base_y))
    route.stalled_for = route.stalled_for + dt if displacement < 1e-4 else 0.
    if route.stalled_for > .25:
        clear(actor, now)
        return False
    return True
