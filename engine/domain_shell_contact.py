"""Swept actor contact with live closed domains, not terrain or sure-hit effects."""
import math

# Match the sample used for domain membership. Keep a small gap on the
# original side so even a very fast next step cannot start across the shell.
ACTOR_POINT_HEIGHT = 1.5
_SKIN = .025


def _limit(game, x, feet, z, dx, dy, dz):
    active = getattr(getattr(game, "domain_manager", None), "active", None)
    if not active:
        return 1., None
    a = dx*dx + dy*dy + dz*dz
    if a < 1e-16:
        return 1., None
    limit, hit = 1., None
    for dom in active.values():
        if (dom.spec.domain_type != "closed_barrier" or dom.remaining <= 1e-9
                or dom.barrier_hp <= 1e-9 or dom.maintain_hp <= 1e-9):
            continue
        owner = getattr(getattr(game, "roster", None), "actors", {}).get(dom.owner_id)
        if owner is not None and not owner.alive:
            continue
        cx, cy, cz = dom.center
        rx, ry, rz = x-cx, feet+ACTOR_POINT_HEIGHT-cy, z-cz
        b = rx*dx + ry*dy + rz*dz
        c = rx*rx + ry*ry + rz*rz - dom.spec.radius**2
        # Solve a*t²+2*b*t+c=0. From outside, use the entry root even
        # when a dash ends beyond the far side. Tangencies don't cross.
        if c >= 0. and b >= 0.:
            continue
        disc = b*b - a*c
        if disc <= 0.:
            continue
        root = math.sqrt(disc)
        t = (-b + root if c < 0. else -b - root) / a
        if 0. <= t <= limit:
            limit = max(0., t - _SKIN / math.sqrt(a))
            hit = dom
    return limit, hit


def horizontal(game, start, end, feet, *, slide=False):
    dx, dz = end[0]-start[0], end[1]-start[1]
    t, hit = _limit(game, start[0], feet, start[1], dx, 0., dz)
    if t >= 1.:
        return end, False
    stop = start[0]+dx*t, start[1]+dz*t
    if not slide:
        return stop, True

    # Spend only the remaining tangent component, never redirect a head-on
    # hit. Inside a round shell the tangent would leave the sphere: bend
    # it back onto our own side. Outside, the tangent already clears it.
    cx, _, cz = hit.center
    rx, rz = stop[0]-cx, stop[1]-cz
    radius = math.hypot(rx, rz)
    if radius <= 1e-8:
        return stop, True
    nx, nz = rx/radius, rz/radius
    tangent = (dz*nx - dx*nz)*(1.-t)
    if abs(tangent) < 1e-8:
        return stop, True
    inner = math.dist((start[0], feet+ACTOR_POINT_HEIGHT, start[1]), hit.center) < hit.spec.radius
    scale = radius / math.hypot(radius, tangent) if inner else 1.
    goal = cx + (rx-nz*tangent)*scale, cz + (rz+nx*tangent)*scale
    # The area can contain multiple shells. Re-sweep the actual travel
    # segment against all of them before terrain and body resolution.
    return horizontal(game, start, goal, feet)[0], True


def vertical(game, actor, target_y):
    x, z = actor.anchor
    y = actor.base_y
    t, _ = _limit(game, x, y, z, 0., target_y-y, 0.)
    return target_y if t >= 1. else y + t*(target_y-y)
