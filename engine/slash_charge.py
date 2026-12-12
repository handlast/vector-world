"""Server-owned hold windows and shared swept contact for charged slash input."""
from __future__ import annotations

import math

import web_fps_aim

MAX_SECONDS = 1.2
MIN_SECONDS = .10  # A quick mouse tap retains base power.
EXPIRES_SECONDS = 8.
COOLDOWN = .38
SKILLS = frozenset(("dismantle", "cleave"))
WEB_STATURES = {"gojo_satoru": 1.90, "ryomen_sukuna": 1.87, "mahoraga": 3.80}


def fraction(elapsed):
    return min(1., max(0., (elapsed - MIN_SECONDS) / (MAX_SECONDS - MIN_SECONDS)))


def direction(yaw, pitch):
    pitch = max(-1.05, min(1.05, pitch))
    return (-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch))


def along(origin, heading, distance):
    return tuple(v + h * distance for v, h in zip(origin, heading))


def _body_entry(start, end, actor, width, *, metric_height=None):
    """Swept segment against live body bounds, expanded only for blade width."""
    if metric_height is not None:
        _, height, radius = web_fps_aim.dims(actor, metric_height=metric_height)
        horizontal = radius + width
    else:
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


def first_body(start, end, actors, *, width, allowed, metric_height=None):
    best = None
    for actor in actors:
        if not actor.alive or not allowed(actor):
            continue
        t = _body_entry(start, end, actor, width, metric_height=metric_height)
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


SPIDERWEB_MIN = .88
SPIDERWEB_REACH = 4.8


def _floor(collision, x, y, z):
    # Reject a known cut-out instead of mistaking the world's base fallback
    # support height for an intact web surface.
    if collision._pass_hole(x, z, "terrain") or collision._pass_hole(x, z, "bridge"):
        return None
    h = collision.support_height(x, y, z)
    if not math.isfinite(h):
        return None
    return h


def spiderweb_contact(collision, caster, origin, heading):
    """Choose a real floor touch; flat/down aiming can use a local hand dip."""
    if heading[1] > .25 or collision is None:
        return None
    if heading[1] < -.28:
        prior = origin
        for i in range(1, 25):
            p = along(origin, heading, SPIDERWEB_REACH*i/24)
            x,y,z = p
            floor = _floor(collision, x, y, z)
            if floor is not None and y <= floor + .06 < prior[1] + .07:
                point = (x, floor, z)
                if first_solid(collision, origin, (x,floor+.07,z)) is None:
                    return point
                break
            if first_solid(collision, prior, p) is not None:
                break
            prior = p
    # At low pitch, stage the palm down at the caster's actual planted feet,
    # not at a remote roof or through a wall. No airborne automatic touch.
    x,z = caster.anchor
    floor = _floor(collision, x, float(caster.base_y), z)
    if floor is None or abs(floor - float(caster.base_y)) > .45:
        return None
    point = (float(x), floor, float(z))
    if math.dist(origin, point) > SPIDERWEB_REACH or first_solid(collision, origin, (x,floor+.07,z)) is not None:
        return None
    return point


# Offset across/forward, relative angle, backward/forward lengths.
# Long straight fractures cross a field of shorter scars. No regular rings.
_SPIDERWEB_STROKES = (
    (0.,0., .16,.91,.99),(0.,0.,1.39,.86,.91),
    (-.23,.17,-.66,.71,.74),(.18,-.25,.81,.74,.68),
    (.24,.08,-.16,.57,.77),(-.18,-.19,-1.29,.65,.56),
    (-.45,-.10,.32,.45,.60),(.43,.15,1.53,.57,.49),
    (.08,.42,.45,.62,.51),(-.10,-.44,-.13,.55,.43),
    (-.33,.40,1.04,.43,.36),(.45,-.33,-.64,.37,.51),
    (-.45,-.36,1.43,.48,.14),(.56,.35,-.22,.43,.31),
    (-.61,.10,-1.02,.21,.34),(.64,-.09,.94,.37,.26),
    (-.22,-.64,.52,.20,.43),(.23,.59,-.61,.35,.26),
    (.03,.25,-1.38,.23,.31),(.25,.13,.27,.20,.32),
    (-.29,-.06,.82,.24,.18),(.12,-.38,-.34,.24,.26),
    (-.23,.33,-.25,.18,.24),(.36,-.24,1.36,.24,.15),
)


def spiderweb_segments(collision, origin, heading, radius):
    """Intersecting scored lines; ground/obstructions clip the actual receipt."""
    x,y,z=origin
    angle=math.atan2(heading[2],heading[0])
    fx,fz=math.cos(angle),math.sin(angle)
    radius=float(radius)

    def supported(x,z):
        h=_floor(collision,x,y,z)
        if h is None or abs(h-y)>.25 or collision.blocked_3d(x,h+.065,z,radius=.035,height=.11):
            return None
        return h

    def march(ax,az,ux,uz,length):
        steps=max(1,math.ceil(length/.42))
        stop=(ax,y,az)
        for j in range(1,steps+1):
            r=length*j/steps
            px,pz=ax+ux*r,az+uz*r
            if (px-x)**2+(pz-z)**2>radius*radius+1e-8:
                break
            if supported(px,pz) is None:
                break
            # Keep strike lines straight rather than wiggling with tile noise.
            stop=(px,y,pz)
        return stop

    segments=[]
    for side,front,theta,back,forward in _SPIDERWEB_STROKES:
        ax=x+radius*(fx*front-fz*side)
        az=z+radius*(fz*front+fx*side)
        if supported(ax,az) is None:
            continue
        dx,dz=ax-x,az-z
        gap=math.hypot(dx,dz)
        if gap>.25:
            approach=march(x,z,dx/gap,dz/gap,gap)
            if math.hypot(approach[0]-ax,approach[2]-az)>.04:
                continue
        ux,uz=math.cos(angle+theta),math.sin(angle+theta)
        a=march(ax,az,-ux,-uz,radius*back)
        b=march(ax,az,ux,uz,radius*forward)
        if math.dist(a,b)>=.5:
            segments.append((a,b))
    return segments
