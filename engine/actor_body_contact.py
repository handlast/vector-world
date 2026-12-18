"""Contact between actors, independent of AI spacing and attack impulses."""
import math


def _body(game, actor):
    scene = getattr(game, "scene_blueprint", None)
    if getattr(scene, "unit_system", None) == "metre" and scene.human_body_height:
        from web_fps_aim import dims
        _, height, radius = dims(actor, metric_height=scene.human_body_height)
        return height, radius
    # Preserve the old contact footprint in uncalibrated worlds.
    return 3.2, .58 * max(1., float(getattr(actor, "size", 1.)))


def contact_radius(game, a, b):
    """Sum of radii, or zero for disjoint vertical spans (e.g. on a roof)."""
    ah, ar = _body(game, a)
    bh, br = _body(game, b)
    dy = float(getattr(b, "base_y", 0.)) - float(getattr(a, "base_y", 0.))
    return ar + br if -bh < dy < ah else 0.


def first_contact(game, actor, start, end, *, players_only=False):
    """Sweep to the first entering contact. Return the stop point and outward normal.

    A pre-existing overlap can always escape. Tangent travel does not add
    motion or push another actor. A fast dash cannot skip a thin body.
    """
    dx, dz = end[0] - start[0], end[1] - start[1]
    length2 = dx*dx + dz*dz
    if length2 < 1e-14:
        return end, None
    best, normal = 1., None
    for other in getattr(getattr(game, "roster", None), "actors", {}).values():
        if (other is actor or not other.alive or not getattr(other, "roster_visible", True)
                or (players_only and not getattr(other, "_player_controlled", False))):
            continue
        x, z = start[0] - other.anchor[0], start[1] - other.anchor[1]
        approach = -(x*dx + z*dz)
        if approach <= 1e-10:
            continue
        radius = contact_radius(game, actor, other)
        if not radius:
            continue
        discriminant = approach**2 - length2 * (x*x + z*z - radius**2)
        if discriminant <= 1e-12 * length2:
            continue
        t = max(0., (approach - math.sqrt(discriminant)) / length2)
        if t < best:
            nx, nz = x + dx*t, z + dz*t
            size = math.hypot(nx, nz)
            normal = nx / size, nz / size
            best = t
    return (start[0] + dx*best, start[1] + dz*best), normal


def resolve_player(game, actor, start, end, sweep, *, slide):
    """Clip against bodies before touching rubble; recheck wall-slide paths."""
    stop, normal = first_contact(game, actor, start, end)
    landing, wall = sweep.resolve(start, stop, slide=slide)
    if wall and slide:
        # A wall may have redirected us towards an entirely different body.
        # Never interpolate the chord of a wall slide through solid geometry.
        contact, hit = first_contact(game, actor, start, landing)
        if hit:
            landing, _ = sweep.resolve(start, contact, allow_push=False)
    elif normal and slide:
        # Spend only the remaining tangent component. In particular a head-on
        # walk has zero tangent and never creates a random sideways nudge.
        nx, nz = normal
        tangent = (end[1] - stop[1])*nx - (end[0] - stop[0])*nz
        if abs(tangent) > 1e-6:
            goal = stop[0] - nz*tangent, stop[1] + nx*tangent
            goal, _ = first_contact(game, actor, stop, goal)
            landing, _ = sweep.resolve(stop, goal, allow_push=False)
    return landing, wall or normal is not None
