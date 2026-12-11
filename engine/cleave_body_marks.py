"""Server-only attachment of slash marks to authored voxel collision parts."""
from __future__ import annotations

import json
import math
from pathlib import Path

import slash_charge

ARENA_UNITS_PER_METRE = 5.844 / 1.8  # matches voxel_actor_adapter.js
# Empty for unbound legacy characters: never invent a wound on a different model.
_PROFILES = json.loads(Path(__file__).with_name("data").joinpath("cleave_voxel_body_bounds.json").read_text(encoding="utf8"))
_ALIASES = {"rika_orimoto": "rika", "orimoto_rika": "rika"}
_EPS = 1e-7


def _profile(actor):
    name = getattr(actor, "preset", "")
    return _PROFILES.get(_ALIASES.get(name, name), {})


def _facing(actor, actors, hostile):
    """Identical facing convention to ArenaBridge._actor_yaw/_opponent."""
    x,z = actor.anchor
    opponents = (other for other in actors
                 if other is not actor and other.alive
                 and getattr(other, "roster_visible", True) and hostile(actor.faction, other.faction))
    target = min(opponents, key=lambda a: math.hypot(a.anchor[0]-x, a.anchor[1]-z), default=None)
    return math.atan2(target.anchor[0]-x, target.anchor[1]-z) if target else 0.0


def _interval(start, end, lo, hi, padding):
    enter, exit = 0.0, 1.0
    for a,b,l,h,p in zip(start,end,lo,hi,padding):
        d=b-a
        if abs(d)<_EPS:
            if not l-p-_EPS <= a <= h+p+_EPS:
                return None
            continue
        u,v=sorted(((l-p-a)/d,(h+p-a)/d))
        enter,exit=max(enter,u),min(exit,v)
        if enter>exit:
            return None
    return enter


def part_contact(start, end, target, actors, hostile, *, width=0.0, parts=None):
    """First contacted authored body part; report actual box face, not expanded edge.

    Bounds are axis-aligned in the asset bind space and yawed with the live actor
    root. Animation-derived joint motion is cosmetic; it never trusts client data.
    """
    profile=_profile(target)
    scale=ARENA_UNITS_PER_METRE*float(getattr(target,"size",1.0))
    if not profile or not math.isfinite(scale) or scale <= _EPS:
        return None
    x,z=target.anchor
    y=float(target.base_y)
    theta=_facing(target,actors,hostile)
    c,s=math.cos(theta),math.sin(theta)

    def local(p):
        dx,dy,dz=p[0]-x,p[1]-y,p[2]-z
        return ((c*dx-s*dz)/scale,dy/scale,(s*dx+c*dz)/scale)

    a,b=local(start),local(end)
    grow=max(0.0,width)/scale
    padding=(grow,grow*.4,grow)
    best=None
    severed=getattr(target,"severed_parts",())
    for part,bounds in profile.items():
        if (parts is not None and not parts(part)) or part in severed:
            continue
        lo,hi=bounds[:3],bounds[3:]
        t=_interval(a,b,lo,hi,padding)
        if t is None or (best is not None and t >= best[0]-_EPS):
            continue
        q=tuple(a[i]+(b[i]-a[i])*t for i in range(3))
        if width:
            # Reject inflated-box corners outside the actual swept blade envelope.
            delta=[max(lo[i]-q[i],q[i]-hi[i],0.0) / padding[i] for i in range(3)]
            if sum(v*v for v in delta)>1.00001:
                # At a rounded corner, the exact closest point can occur later.
                # Solve locally with the convex squared distance to the box.
                dl=[b[i]-a[i] for i in range(3)]
                def dist2_at(u):
                    sample=[a[i]+dl[i]*u for i in range(3)]
                    return sum((max(lo[i]-sample[i],sample[i]-hi[i],0.)/padding[i])**2 for i in range(3))
                l,h=t,1.
                for _ in range(26):
                    u=l+(h-l)/3; v=h-(h-l)/3
                    if dist2_at(u)<=dist2_at(v): h=v
                    else: l=u
                hi_t=(l+h)*.5
                if dist2_at(hi_t)>1.00001:
                    continue
                lo_t=t
                for _ in range(18):
                    mid=(lo_t+hi_t)*.5
                    if dist2_at(mid)>1.0: lo_t=mid
                    else: hi_t=mid
                t=hi_t
                if best is not None and t>=best[0]-_EPS:
                    continue
                q=tuple(a[i]+dl[i]*t for i in range(3))
        # An inflated hit is outside the real box. Project to a face it
        # actually approaches, not a numerically closer, unrelated cap (e.g.
        # a horizontal strike near the waist used to mark the top of Hips).
        # At a real corner prefer the plane most aligned with lane entry.
        outside=[(i,-1) if q[i]<lo[i]-_EPS else (i,1)
                 for i in range(3) if q[i]<lo[i]-_EPS or q[i]>hi[i]+_EPS]
        if outside:
            axis,sign=min(outside,key=lambda p:(p[1]*(b[p[0]]-a[p[0]]),p[0]==1,
                                        -abs(q[p[0]]-(lo if p[1]<0 else hi)[p[0]])))
        else:
            # Prefer an entering side on a tie, not an underside mark when
            # the line happens to lie exactly on the shoe sole.
            axis,sign=min(((i,k) for i in range(3) for k in (-1,1)),
                      key=lambda p:(abs(q[p[0]]-(lo if p[1]<0 else hi)[p[0]]),
                                    p[0]==1,-abs(b[p[0]]-a[p[0]])))
        face=[min(hi[i],max(lo[i],q[i])) for i in range(3)]
        face[axis]=(lo if sign<0 else hi)[axis]
        normal=[0,0,0]; normal[axis]=sign
        uv=[round((face[i]-lo[i])/max(_EPS,hi[i]-lo[i]),5) for i in range(3)]
        px,py,pz=(v*scale for v in face)
        best=(t,(x+c*px+s*pz,y+py,z-s*px+c*pz),{
            "body_part":part,"body_uv":uv,"body_normal":normal,
        })
    return best


def _eligible(attacker, target, hostile):
    if target is attacker or not target.alive or not getattr(target,"roster_visible",True):
        return False
    if not hostile(attacker.faction,target.faction):
        return False
    return bool(_profile(target))


def first_ordinary_body(game, attacker, start, end, width, hostile):
    """Earliest real oriented-part hit; retain legacy solid collision for unbound actors."""
    actors=tuple(game.roster.actors.values())
    allowed=lambda a: (a is not attacker and getattr(a,"roster_visible",True)
                       and hostile(attacker.faction,a.faction))
    unbound=(a for a in actors if not _profile(a))
    legacy=slash_charge.first_body(start,end,unbound,width=width,allowed=allowed)
    best=(legacy[0],legacy[1],legacy[2],None) if legacy else None
    for target in actors:
        if not _eligible(attacker,target,hostile):
            continue
        contact=part_contact(start,end,target,actors,hostile,width=width)
        if contact is not None and (best is None or contact[0]<best[0]):
            best=(contact[0],target,contact[1],contact)
    return best


def ordinary_attachment(game, attacker, target, start, end, width, hostile):
    actors=tuple(game.roster.actors.values())
    # A finishing blow may mark a body that was alive on adjudication. Caller
    # should compute the attachment before apply_damage, not after.
    if not _eligible(attacker,target,hostile):
        return None
    contact=part_contact(start,end,target,actors,hostile,width=width)
    if contact is None:
        return None
    if slash_charge.first_solid(game.collision,start,contact[1]) is not None:
        return None
    return contact


def dismantle_attachment(game, attacker, target, start, end, width, hostile):
    """Optional mark on a damaged actor along the original, finite blade lane.

    Damage still uses Dismantle's legacy hit envelope. Looking past its broad
    entry here may find the real surface within the remaining blade reach; it
    cannot change who is damaged, the travel, or which lane stops.
    """
    if not _eligible(attacker, target, hostile):
        return None
    actors = tuple(game.roster.actors.values())
    contact = part_contact(start, end, target, actors, hostile, width=width)
    if contact is None:
        return None
    import surface_cut
    t, point, _ = contact
    sight = tuple(a + (b - a) * t for a, b in zip(start, end))
    collision = game.collision
    vectors = getattr(collision, "vector_buildings", None)
    # Check both the flown route and the blade's local reach to the exact face.
    # Probing only a diagonal from the launch to the skin can skip thin cover.
    for a, b in ((start, sight), (sight, point), (start, point)):
        if math.dist(a, b) > _EPS and (
            slash_charge.first_solid(collision, a, b) is not None
            or (vectors is not None and surface_cut.first_face(vectors, a, b) is not None)
        ):
            return None
    return contact


def chest_target(actor):
    bounds=_profile(actor).get("Torso")
    scale=ARENA_UNITS_PER_METRE*float(actor.size)
    y=float(actor.base_y)+(bounds[1]+bounds[4])*.5*scale if bounds else float(actor.base_y)+float(actor.center_height)
    return (float(actor.anchor[0]),y,float(actor.anchor[1]))


def emit_spiderweb_marks(game, attacker, segments, web_seq, charge, hostile):
    """Touch only lower character parts shared by the confirmed surface strokes.

    This does not invoke damage, flinch, status, XP, adaptation or knockback.
    """
    if not game.combat_feel or not segments:
        return
    actors=tuple(game.roster.actors.values())
    emitted=0
    for target in actors:
        if not _eligible(attacker,target,hostile) or "slash" in getattr(target,"adaptation_immune",()):
            continue
        touched={}
        for raw_a,raw_b in segments:
            # Clip/probe at surface, not through the ground, and never lift
            # the injury volume by the visual fragment height.
            a=(raw_a[0],raw_a[1]+.065,raw_a[2])
            b=(raw_b[0],raw_b[1]+.065,raw_b[2])
            delta=tuple(v-u for u,v in zip(a,b))
            hit=part_contact(a,b,target,actors,hostile,width=.018)
            if hit is None:
                continue
            _,point,shape=hit
            if shape["body_part"] in touched:
                continue
            # Independently guard the specific surface contact; an off-curve
            # margin cannot put a decal through a step, wall, or roof layer.
            contact_probe=(point[0],max(point[1],a[1]+.005),point[2])
            if slash_charge.first_solid(game.collision,a,contact_probe) is not None:
                continue
            touched[shape["body_part"]]=(point,delta,shape)
            if len(touched)>=2:
                break
        for point,delta,shape in touched.values():
            game.combat_feel.observe_skill_contact(
                "cleave","spiderweb_actor_contact",point=point,direction=delta,
                actor_id=attacker.identifier,target_id=target.identifier,charge=charge,
                web_seq=web_seq,variant="spiderweb",**shape,
            )
            emitted+=1
            if emitted>=12:
                return
