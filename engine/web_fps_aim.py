"""First-person intent specifies angles, never an origin, victim, reach or hit.

All distances are in game units. Dimensions match the rest-pose Three.js
rigs (heel to eye/head); the collider is a bounded upright body, not every
moving finger, cloth or hairstyle. Only the server resolves contacts.
"""
from dataclasses import dataclass
import math
import numpy as np
import boss_ai
from web_movement import _nearby_boxes

# Eye, top, and center-mass radius, in native units at size=1.
RIG = {"yuta_okkotsu": (5., 5.55, .91), "rika": (6.3, 8.77, 1.78),
       "gojo_satoru": (5.120, 5.84, .91), "ryomen_sukuna": (4.876, 5.55, .98),
       "mahoraga": (8., 10.1, 1.95), "merged_beast_agito": (5.9, 7.08, 1.48)}

# Metric profiles are calibrated against a 1.90 m adult. Other scenes retain legacy profiles.
METRIC_RIG = {"yuta_okkotsu": (1.64, 1.80, .34), "rika": (2.05, 2.85, .58),
              "gojo_satoru": (1.74, 1.90, .34), "ryomen_sukuna": (1.74, 1.90, .36),
              "mahoraga": (2.72, 3.25, .72), "merged_beast_agito": (2.05, 2.38, .54)}

def dims(actor, *, metric_height=None):
    if metric_height is None:
        profile = RIG.get(actor.preset, (4.8, 5.5, 1.))
        factor = float(actor.size)
    else:
        profile = METRIC_RIG.get(actor.preset, (1.74, 1.90, .35))
        factor = float(actor.size) * metric_height / 1.90
    eye, height, radius = (factor * n for n in profile)
    motion = getattr(actor, "_parkour", None)
    if motion is not None and getattr(actor, "_player_controlled", False):
        # Lower sight and the firing origin together. Sliding grants no
        # smaller collision volume, invulnerability or low-ceiling exploit.
        eye *= 1. - .29 * motion.crouch
    return eye, height, radius

@dataclass(frozen=True)
class Sight:
    origin: tuple
    direction: tuple

    def point(self, distance):
        return tuple(a+b*distance for a,b in zip(self.origin,self.direction))

def from_input(actor, command, *, metric_height=None):
    if command.get("view") != "first_person":
        return None
    # Reject malformed FPS requests rather than falling back to a lock-on.
    angles = tuple(command.get(k) for k in ("yaw","pitch"))
    if not all(type(a) in (int,float) and math.isfinite(a) for a in angles):
        raise ValueError("invalid first-person aim")
    yaw, pitch = angles
    pitch = max(-1.25, min(1.25, pitch))
    return Sight((float(actor.anchor[0]),float(actor.base_y)+dims(actor, metric_height=metric_height)[0],float(actor.anchor[1])),
                 (-math.sin(yaw)*math.cos(pitch),math.sin(pitch),-math.cos(yaw)*math.cos(pitch)))

def _body(sight, actor, reach, *, metric_height=None, padding=0.):
    """Closed upright cylinder: first entry along the ray, including the caps."""
    _, height, radius = dims(actor, metric_height=metric_height)
    radius += padding
    height += 2. * padding
    x,y,z = sight.origin; dx,dy,dz = sight.direction
    x -= actor.anchor[0]; z -= actor.anchor[1]; y -= actor.base_y - padding
    a = dx*dx+dz*dz; b=x*dx+z*dz; c=x*x+z*z-radius*radius
    near, far = 0., reach
    if a > 1.e-10:
        det=b*b-a*c
        if det < 0: return None
        span=math.sqrt(det)
        near=max(near,(-b-span)/a);far=min(far,(-b+span)/a)
    elif c>0: return None
    if abs(dy)>1.e-9:
        t0,t1=-y/dy,(height-y)/dy
        near=max(near,min(t0,t1));far=min(far,max(t0,t1))
    elif not (0<=y<=height): return None
    return near if near<=far else None

def first_projectile_body(game, shot, actors, *, start=None):
    """First exposed FPS body on this tick's path. No victim ID or aim correction."""
    import surface_cut
    import slash_charge

    start, end = shot.trail[-1] if start is None else start, shot.position
    ray = Sight(start, tuple(b-a for a,b in zip(start,end)))  # parameter in [0,1]
    best = None
    for actor in actors:
        if (actor.identifier == shot.owner_id or not actor.alive or not actor.roster_visible
                or not boss_ai.are_factions_hostile(shot.faction, actor.faction)):
            continue
        t = _body(ray, actor, 1., metric_height=shot.fps_metric_height, padding=shot.radius)
        if t is None or (best and (t, actor.identifier) >= best[:2]):
            continue
        # The outer edge can touch the padded cylinder while the centreline
        # is still in front of cover. Require an open path to the actual body.
        hit = ray.point(t)
        _, height, _ = dims(actor, metric_height=shot.fps_metric_height)
        y = max(actor.base_y+.05, min(hit[1], actor.base_y+height-.05))
        body = (actor.anchor[0], y, actor.anchor[1])
        vectors = getattr(game.collision, "vector_buildings", None)
        if ((vectors is not None and surface_cut.first_face(vectors, hit, body) is not None)
                or slash_charge.first_solid(game.collision, hit, body) is not None):
            continue
        best = (t, actor.identifier, actor, hit)
    return best[2:] if best else None


def _solid(bridge,sight,reach):
    # Query live vector centers (including migrated debris) along short spans.
    # Exact 3D slabs prevent both shooting through thin faces and falsely
    # blocking a clear ray above a waist-high barrier.
    game=bridge.game
    halfs=bridge._vector_half_sizes; pad=float(halfs.max(initial=0.))
    collision=getattr(game,"collision",None)
    for i in range(max(1,math.ceil(reach/8.))):
        lo=i*8.;hi=min(reach,lo+8.);a,b=sight.point(lo),sight.point(hi)
        c,h,hy,ids=_nearby_boxes(game,bridge._vector_solid,halfs,pad,
                             (a[0],a[2]),(b[0],b[2]),min(a[1],b[1])-.026,max(a[1],b[1])+.001,0.,return_ids=True)
        stop=None
        if len(c):
            frames = getattr(game, "building_frames", None)
            if frames is not None:
                from web_movement import swept_cells
                near, far = swept_cells(game, ids, c, h, sight.origin[::2], sight.direction[::2], 0.)
                near, far = np.maximum(near, lo), np.minimum(far, hi)
                slabs = ((1,hy),)
            else:
                near=np.full(len(c),lo); far=np.full(len(c),hi)
                slabs = enumerate((h,hy,h))
            for j,e in slabs:
                d=sight.direction[j];v=c[:,j]-sight.origin[j]
                if abs(d)<1.e-9:
                    near[np.abs(v)>e]=np.inf
                else:
                    t0,t1=(v-e)/d,(v+e)/d
                    near=np.maximum(near,np.minimum(t0,t1));far=np.minimum(far,np.maximum(t0,t1))
            valid=near<=far
            if valid.any(): stop=float(near[valid].min())
        # Non-vector colliders and the analytic terrain remain authority too.
        if collision is not None:
            # Settled macro bodies also publish a *rectangle* for legacy
            # ground support. In vector streets that rectangle can span open
            # air below a tilted section. Its actual boxes were tested above.
            vectors = getattr(collision, "vector_buildings", None)
            terrain = (collision.terrain_height if getattr(vectors, "floor_bins", None)
                       else collision.ground_height)
            limit=stop if stop is not None else hi
            for t in np.linspace(lo,limit,max(2,math.ceil((limit-lo)/.45)+1)):
                x,y,z=sight.point(float(t))
                if (y < terrain(x,z)
                    or collision.blocked_3d(x,y,z,include_vector_buildings=False)):
                    return float(t)
        if stop is not None: return stop
    return None

def trace(bridge, owner, sight, reach):
    reach=max(0.,min(160.,float(reach)))
    target, distance=None,reach
    for other in bridge.game.roster.actors.values():
        if other is owner or not other.alive or not other.roster_visible or not boss_ai.are_factions_hostile(owner.faction,other.faction):
            continue
        hit=_body(sight,other,distance,metric_height=bridge._metric_height())
        if hit is not None and (target is None or hit<distance):
            target,distance=other,hit
    wall=_solid(bridge,sight,distance)
    if wall is not None: return wall,None,True
    return distance,target,False
