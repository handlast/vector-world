"""Server-owned hold windows and shared swept contact for charged slash input."""
from __future__ import annotations

import math

MAX_SECONDS = 1.2
MIN_SECONDS = .10  # A quick mouse tap retains base power.
EXPIRES_SECONDS = 8.
COOLDOWN = .38
SKILLS = frozenset(("dismantle",))
WEB_STATURES = {"gojo_satoru": 1.90, "ryomen_sukuna": 1.87, "mahoraga": 3.80}


def fraction(elapsed):
    return min(1., max(0., (elapsed - MIN_SECONDS) / (MAX_SECONDS - MIN_SECONDS)))


def direction(yaw, pitch):
    pitch = max(-1.05, min(1.05, pitch))
    return (-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch))


def along(origin, heading, distance):
    return tuple(v + h * distance for v, h in zip(origin, heading))


def _body_entry(start, end, actor, width):
    """Swept segment against live body bounds, expanded only for blade width."""
    size = float(actor.size)
    stature = WEB_STATURES.get(actor.preset)
    height = stature * (5.844 / 1.8) * size if stature else max(2.4, float(actor.center_height) * 1.6)
    horizontal = .93 * size + width
    x, z = actor.anchor
    lo, hi = (x-horizontal, actor.base_y-width*.4, z-horizontal), (x+horizontal, actor.base_y+height+width*.4, z+horizontal)
    near, far = 0., 1.
    for v, end_v, lower, upper in zip(start, end, lo, hi):
        d = end_v - v
        if abs(d) < 1e-9:
            if not lower <= v <= upper:
                return None
            continue
        a, b = sorted(((lower-v)/d, (upper-v)/d))
        near, far = max(near, a), min(far, b)
        if near > far:
            return None
    return near


def first_body(start, end, actors, *, width, allowed):
    best = None
    for actor in actors:
        if not actor.alive or not allowed(actor):
            continue
        t = _body_entry(start, end, actor, width)
        if t is not None and (best is None or t < best[0]):
            best = (t, actor, tuple(a+(b-a)*t for a,b in zip(start,end)))
    return best


def first_solid(collision, start, end):
    if collision is None:
        return None
    delta = math.dist(start, end)
    steps = max(1, math.ceil(delta / .23))
    for i in range(1, steps + 1):
        t = i / steps
        point = tuple(a+(b-a)*t for a,b in zip(start,end))
        if collision.blocked_3d(*point, radius=.025, height=.051):
            return point
    return None


def net_lanes(heading, charge):
    """One bounded cross-section; perpendicular rays independently collide."""
    if charge < .25:
        return [(0., 0., 0.)], 0., 0.
    x, y, z = heading
    mag = math.hypot(x, z)
    side = (-z/mag, 0., x/mag) if mag > 1e-6 else (1., 0., 0.)
    up = (y*side[2], z*side[0] - x*side[2], -y*side[0])
    span = 1.25 + 4.45*charge
    rise = .75 + 2.45*charge
    offsets = [(0,0),(-1,0),(1,0)]
    if charge >= .55:
        offsets.extend([(0,-1),(0,1)])
    if charge >= .85:
        offsets.extend([(-1,-1),(-1,1),(1,-1),(1,1)])
    return [tuple(a*span*u + b*rise*v for u,v in zip(side,up)) for a,b in offsets], 2*span, 2*rise if charge >= .55 else 0.
