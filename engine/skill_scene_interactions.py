"""Bounded contacts between native skill carriers and the authoritative scene.

Delivery decides *where/when* an effect may operate. A damage tag, animation
or elemental attachment cannot grant extra range or a second terrain hit.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import islice

import numpy as np

import scene_destruction as sd
from skill_effects import SpatialCurve


@dataclass(frozen=True)
class SceneRule:
    contact: str
    radius: float = 0.
    strength: float = 0.
    flight: str = ""
    depth: float = 0.
    ground_reach: float = 0.


# Profiles are reusable by data-authored skills. Non-offensive policies identify
# the existing authority; a support/defense is not permission to crater a city.
RULES = {
    "draw": SceneRule("uproot", 7.2, 1.25),
    "pressure": SceneRule("pressure", 6.8, 1.35),
    "cut": SceneRule("sweep", 1.45, 1.45),
    "world_cut": SceneRule("plane", 2.6, 2.),
    "touch": SceneRule("touch", .9, 1.15),
    "strike": SceneRule("loose", 2.6, 2.),
    "blast": SceneRule("blast", 5.5, 1.3),
    "fire": SceneRule("blast", 7., 1.5),
    "pull": SceneRule("uproot", 6., 1.15),
    "purple": SceneRule("erase", 3.5, 1.6, "furrow", 2.4, 12.5),
    "great_purple": SceneRule("erase", 4.5, 1.9, "furrow", 3.2, 15.5),
    "shrine": SceneRule("domain_shred"), "void": SceneRule("domain_boundary"),
    "shadow": SceneRule("spawn_clearance"), "route": SceneRule("swept_motion"),
    "ward": SceneRule("touch_occlusion"), "recovery": SceneRule("self_recovery"),
    "relay": SceneRule("healing_los"),
}
SKILLS = {
    "lapse_blue":"draw", "reversal_red":"pressure", "dismantle":"cut", "zero_dismantle":"touch",
    "spatial_slash":"touch", "cleave":"touch", "world_cutting_slash":"world_cut",
    "black_flash":"strike", "arcane_impact":"strike", "agito_serpent_lash":"touch",
    "fuga_flame":"fire", "starfall_meteor":"blast", "agito_nue_lightning":"blast",
    "black_hole":"pull", "hollow_purple":"purple", "unlimited_purple":"great_purple",
    "debris_throw":"strike", "malevolent_shrine":"shrine", "unlimited_void":"void",
    "summon_mahoraga":"shadow", "summon_agito":"shadow", "domain_amplification":"ward", "falling_blossom_emotion":"ward",
    "player_dash":"route", "blue_evasion":"route", "rct_ct_recovery":"recovery",
    "agito_deer_rct":"relay",
}
def rule(skill):
    return RULES.get(SKILLS.get(skill))


def move_loose(game, center, *, radius, impulse, require_los=False):
    """Impulse only bodies already detached. A positive impulse pushes, negative draws.
    Wake settled bodies without keeping their old support/collision. Stay within
    physics budgets: never evict another body to start a purely cosmetic response.
    """
    if getattr(game, "rasterizer", None) is None:
        return 0
    chunks = getattr(game, "debris_chunks", ())
    ledger = getattr(game, "_settled_debris", {})
    if not chunks and not ledger:
        return 0
    center = np.asarray(center, dtype=float)
    radius = min(18., max(0., radius)); impulse = max(-12., min(12., impulse))
    by_id = {id(b):(b,ch) for ch in chunks for b in ch.blocks}
    # Settled city rubble can be large. Incrementally visit a bounded sample;
    # refresh iterator after mutation. Active bodies are bounded by the solver.
    scan = getattr(game, "_scene_rubble_scan", None)
    if scan is None:
        scan = iter(ledger.values())
    try:
        batch = list(islice(scan, 64))
    except RuntimeError:
        scan = iter(ledger.values()); batch = list(islice(scan, 64))
    game._scene_rubble_scan = scan if len(batch) == 64 else None
    for b in batch:
        by_id.setdefault(id(b), (b,None))
    candidates = []
    for b, ch in by_id.values():
        n = b.centroid - center
        d2 = float(n @ n)
        if d2 < radius * radius and d2 > 1e-8 and len(b.indices):
            candidates.append((d2, int(b.indices[0]), b, ch))
    active_count = sum(len(ch.blocks) for ch in chunks)
    moved = 0
    for d2, key, b, ch in sorted(candidates, key=lambda c:c[:2])[:12]:
        if require_los and not clear_segment(game, center, b.centroid, reach=radius):
            continue
        if b.settled:
            if ch is None and (len(chunks) >= sd.MAX_ACTIVE_CHUNKS or active_count >= sd.MAX_ACTIVE_BLOCKS):
                continue
            sd._remove_block_support(game, b)
            ledger.pop(key, None)
            b.settled = False
            if ch is None:
                ch = sd.DebrisChunk(b.indices, [b], 2.2, "loose_impulse", tuple(center))
                chunks.append(ch)
                active_count += 1
            ch.remaining = max(ch.remaining, 1.0)
        d = math.sqrt(d2)
        delta = (b.centroid - center) * (impulse * (1.0 - d/radius) / d)
        b.velocity[:] = np.clip(b.velocity + delta, -28., 28.)
        moved += 1
    return moved


def clear_segment(game, start, end, *, reach):
    length = math.dist(start, end)
    if length > reach: return False
    vectors = getattr(getattr(game, "collision", None), "vector_buildings", None)
    if vectors is None: return True
    steps = max(1, math.ceil(length/.85))
    for i in range(1, steps):
        x,y,z = (a+(b-a)*i/steps for a,b in zip(start,end))
        if vectors.blocked(x,y-.16,z,radius=.22,height=.32):
            return False
    return True


class SweptBlade:
    """Closed slab travelled by a planar seam, with OBB-vs-vector-box narrow phase.

    Same transverse tilt (+0.4 in local Y) and shortest +Z-to-velocity rotation
    as the Three.js seam. Its tiny visual notches are not individual colliders.
    """
    def __init__(self, start, end, radius):
        a, b = np.asarray(start, float), np.asarray(end, float)
        length = float(np.linalg.norm(b-a))
        forward = (b-a) / length
        x,y,z = forward
        if 1.+z < 1.e-8:
            right, up = np.array((-1.,0.,0.)), np.array((0.,1.,0.))
        else:
            k = 1./(1.+z)
            right = np.array((1.-x*x*k, -x*y*k, -x))
            up = np.array((-x*y*k, 1.-y*y*k, -y))
        side = (right + .4*up) / math.sqrt(1.16)
        self.basis = np.array((forward,side,np.cross(forward,side)))
        self.half = np.array((length*.5,radius*math.sqrt(1.16),radius*.115))
        self.center = (a+b)*.5
        self.extent = self.half @ np.abs(self.basis)

    def overlaps(self, points, halves):
        # The fifteen separating axes for this oriented box and world-axis boxes.
        delta = np.asarray(points)-self.center
        broad = (np.abs(delta) <= halves+self.extent).all(axis=1)
        ids = np.flatnonzero(broad)
        if not len(ids):
            return broad
        delta = delta[ids]
        halves = halves[ids]
        axes = np.vstack((self.basis, np.cross(self.basis[:,None,:],np.eye(3)).reshape(-1,3)))
        extent = np.abs(axes @ self.basis.T) @ self.half
        broad[ids] = (np.abs(delta @ axes.T) <= extent + halves @ np.abs(axes.T) + 1.e-6).all(axis=1)
        return broad

    def candidates(self, game):
        field = getattr(game.collision,"vector_buildings",None)
        # Static city buckets plus moving bonded members, which no longer live
        # in their authored bucket. The latter are bounded by debris budgets.
        ids = sd._query_cells(game,self.center,float(np.max(self.extent)) + (field.half_max if field else 1.0))
        extra = [assembly.ids[name] for assembly in getattr(game,"_bonded_assemblies",())
                 for group in assembly.groups for name in group]
        if extra:
            ids = np.unique(np.concatenate([ids,*extra]))
        mask = game._destructible_env_mask | game._bonded_mask
        ids = ids[ids<len(mask)]
        ids = ids[mask[ids] & game.rasterizer.active[ids]]
        if not len(ids):
            return ids
        points = game.rasterizer.positions[ids] + game.rasterizer.offsets[ids]
        half = field.half_sizes[ids] if field is not None else np.full(len(ids), .70)
        hy = np.where((points[:,1]>-.35)&(points[:,1]<.45),half*.28,half)
        return ids[self.overlaps(points,np.column_stack((half,hy,half)))]


def cut_surface(game, skill, start, end, polygons, charge, *, normal=None):
    """The blade already clipped its footprint to the first struck face.
    Use those exact structural IDs, not a sphere or a second centreline ray.
    """
    reach = math.dist(start, end)
    if not polygons or not reach:
        return ()
    r = rule(skill)
    # Several clipped subfaces may belong to one physical bay.
    ids = np.fromiter(dict.fromkeys(i for i, _ in polygons), dtype=np.intp)
    curve = SpatialCurve((tuple(start), tuple(end)), (reach,), reach)
    # Keep the exact clipped line even on a grazing contact. Only its
    # incident component works against each material's existing threshold.
    delivered = r.strength * (1. + .55 * charge)
    if normal is not None:
        incidence = abs(sum((b-a)*n for a,b,n in zip(start,end,normal))) / reach
        delivered *= min(1., incidence)
    return sd.shred_curve(game, curve, r.radius, strength=delivered, shape_hits=ids)


def terrain_contact(game, skill, start, end, contact, *, scale=1.):
    """Only called for a confirmed solid contact; coordinates are actual flight geometry."""
    r = rule(skill)
    if r is None or getattr(game, "rasterizer", None) is None:
        return 0
    scale = max(0., min(1., scale))
    if r.contact == "loose":
        return move_loose(game, contact, radius=r.radius, impulse=r.strength*scale)
    if r.contact in ("sweep","touch","plane"):
        distance = math.dist(start,end)
        if distance < 1.e-8:
            return 0
        curve = SpatialCurve((tuple(start),tuple(end)), (distance,), distance)
        if r.contact == "plane":
            sd._ensure_state(game)
            direct = SweptBlade(start,end,r.radius).candidates(game)
            if not len(direct):
                return 0
            return len(sd.shred_curve(game,curve,r.radius,strength=r.strength*scale,shape_hits=direct))
        return len(sd.shred_curve(game, curve, r.radius, strength=r.strength*scale))
    if r.contact == "pressure":
        move_loose(game, contact, radius=r.radius*1.5, impulse=7.*scale)
        # Material thresholds distinguish brittle glass from an intact steel core.
        return sd.destroy(game, "blast", contact, r.radius, strength=r.strength*scale,
                          deform_ground=False, shape="box_contact", bound_outer=True)
    if r.contact in ("blast","erase","uproot"):
        if r.contact == "uproot":
            move_loose(game, contact, radius=r.radius * 1.4, impulse=-7.5 * scale)
        elif r.contact == "blast":
            move_loose(game, contact, radius=r.radius * 1.5, impulse=9.0 * scale)
        return sd.destroy(game, r.contact, contact, r.radius, strength=r.strength*scale,
                          deform_ground=not r.flight)
    return 0


def actor_contact(game, skill, contact, *, scale=1.):
    """Actor contact is not also a structure hit. Affect nearby *loose* mass
    or resolve a bounded local burst; never project new rays beyond the hit."""
    r = rule(skill)
    if r is None or getattr(game, "rasterizer", None) is None:
        return 0
    if r.contact == "loose":
        return move_loose(game, contact, radius=r.radius, impulse=r.strength*scale)
    if r.contact == "pressure":
        return move_loose(game, contact, radius=r.radius*1.5, impulse=7.*scale)
    if r.contact in ("blast", "uproot"):
        moved = move_loose(game, contact, radius=r.radius * 1.4, impulse=(-7.5 if r.contact == "uproot" else 9.0) * scale)
        return moved + sd.destroy(game,r.contact,contact,r.radius,strength=r.strength*scale)
    # Touch/sweep did not touch an environmental object; Purple already swept
    # its travelled lane, and a stance or healing skill is not an impact blast.
    return 0


class GroundTraces:
    """Index straight spans of real flight by horizontal cell. Physics and
    raster share the same flat-ended depression, not a chain of wide craters.
    Contiguous collinear substeps extend one span. A full ledger refuses new
    spans (never evicts solid collision under an existing visual trench).
    """
    CELL = 12.
    LIMIT = 256
    def __init__(self):
        self.paths, self.by_cell, self.last = [], {}, {}
        self.revision = 0
        self.vector_depth = {}
        # Local terrain heals are ordered, like strokes. The cutoff prevents
        # an old repair from erasing a newly fired Purple over the same place.
        self.repairs = {}
        self.repair_count = 0

    @classmethod
    def cell(cls, x, z):
        return math.floor(x/cls.CELL), math.floor(z/cls.CELL)

    def extend(self, key, x,z, ex,ez, width,depth):
        dx,dz=ex-x,ez-z
        length=math.hypot(dx,dz)
        if length <= 1e-6: return False
        ux,uz=dx/length,dz/length
        idx=self.last.get(key)
        if idx is not None:
            sx,sz,oldx,oldz,ox,oz,_,_ = self.paths[idx]
            if (math.hypot(x-oldx,z-oldz) > .01 or ox*ux+oz*uz < .999999
                    or abs((ex-sx)*oz-(ez-sz)*ox) > .02):
                idx=None
        if idx is None:
            if len(self.paths)>=self.LIMIT: return False
            idx=len(self.paths); self.paths.append([x,z,ex,ez,ux,uz,width,depth])
            self.last[key]=idx
        else:
            self.paths[idx][2:4]=[ex,ez]
        lo=self.cell(min(x,ex)-width,min(z,ez)-width); hi=self.cell(max(x,ex)+width,max(z,ez)+width)
        for xx in range(lo[0],hi[0]+1):
            for zz in range(lo[1],hi[1]+1):
                self.by_cell.setdefault((xx,zz),set()).add(idx)
        self.revision += 1
        return True

    def restore(self, game, ids, center, radius):
        """Restore only actual road vectors hit by this 3D heal and their nearby
        continuous surface. Preserve pre-trench offsets and adjacent ground."""
        if not len(ids) or self.repair_count >= 512:
            return 0
        p = game.rasterizer.positions[ids]
        cx,cy,cz = center
        # A given local ground patch is cut only once; healing cannot touch
        # a floor/road outside the spell's actual sphere.
        surface_y = float(np.median(p[:,1]))
        xz2 = radius*radius - (cy-surface_y)**2
        if xz2 <= 0:
            return 0
        rr = math.sqrt(xz2)
        covered = {(cx_i,cz_i) for cx_i,cz_i in self.by_cell
                   if (cx_i+1)*self.CELL >= cx-rr and cx_i*self.CELL <= cx+rr
                   and (cz_i+1)*self.CELL >= cz-rr and cz_i*self.CELL <= cz+rr}
        if not covered:
            return 0
        patch = (cx,cz,xz2,len(self.paths))
        for k in covered:
            self.repairs.setdefault(k,[]).append(patch)
        self.repair_count += 1
        self.revision += 1
        self.last.clear()  # a later substep starts a distinct, post-repair span
        for i in ids:
            i = int(i)
            delta = self.vector_depth.pop(i,0.)
            game.rasterizer.offsets[i,1] += delta
            if not np.any(np.abs(game.rasterizer.offsets[i])>1.e-5):
                game.displaced_env_indexes.discard(i)
        return len(ids)

    def depth_at(self,x,z):
        amount=0.
        cell = self.cell(x,z)
        cutoff = max((age for cx,cz,r2,age in self.repairs.get(cell,())
                     if (x-cx)**2+(z-cz)**2 <= r2), default=0)
        for idx in self.by_cell.get(cell,()):
            if idx < cutoff:
                continue
            sx,sz,ex,ez,ux,uz,width,depth=self.paths[idx]
            along=(x-sx)*ux+(z-sz)*uz
            if 0. <= along <= (ex-sx)*ux+(ez-sz)*uz:
                side=abs((x-sx)*uz-(z-sz)*ux)/width
                if side < 1.: amount=max(amount,depth*(1.-side*side))
        return amount


def step_flight_scene(game, shot, start, end):
    """One sweep after movement stops/contacts are resolved. No release-time ray."""
    r=rule(shot.skill_name)
    if not r or r.flight != "furrow" or getattr(game,"rasterizer",None) is None:
        return 0
    col=getattr(game,"collision",None)
    if col is None or not hasattr(col,"ground_height"): return 0
    x,y,z=start; ex,ey,ez=end; span=math.hypot(ex-x,ez-z)
    if not 1e-7 < span <= 128.: return 0  # reject nonphysical teleports
    grid=getattr(col,"skill_ground_traces",None)
    # Use the pre-cut local terrain datum, not a hilltop projected to y=0 or
    # the bottom of the trench left by the previous substep.
    mx,mz=(x+ex)*.5,(z+ez)*.5
    floor=col.ground_height(mx,mz)+(grid.depth_at(mx,mz) if grid else 0.)
    height=(y+ey)*.5-floor
    if height < -r.depth or height > r.ground_reach: return 0
    sd._ensure_state(game)
    if grid is None:
        grid=col.skill_ground_traces=GroundTraces()
    # The same authoritative segment is used to lower road vectors and to
    # answer grounded movement queries, even between sparse road samples.
    if not grid.extend(shot.identifier,x,z,ex,ez,r.radius,r.depth): return 0
    center=(mx,floor,mz); mask=game._terrain_env_mask
    ids=sd._query_cells(game,center,span*.5+r.radius)
    ids=ids[ids<len(mask)]
    ids=ids[mask[ids] & game.rasterizer.active[ids]]
    coords=game.rasterizer.positions[ids]
    ux,uz=(ex-x)/span,(ez-z)/span
    along=(coords[:,0]-x)*ux+(coords[:,2]-z)*uz
    side=np.abs((coords[:,0]-x)*uz-(coords[:,2]-z)*ux)/r.radius
    hit=(along>=-.00001)&(along<=span+.00001)&(side<1.)
    changed=0
    for identifier,side_frac in zip(ids[hit],side[hit]):
        index=int(identifier); desired=r.depth*(1.-float(side_frac)**2)
        previous=grid.vector_depth.get(index,0.)
        if desired>previous:
            game.rasterizer.offsets[index,1]-=desired-previous
            game.displaced_env_indexes.add(index)
            grid.vector_depth[index]=desired
            changed+=1
    return changed


def try_touch_surface(game, actor, target, *, aim=None, skill="cleave"):
    """A contact technique may intercept a static surface within hand reach.
    Never apply actor damage or grant a confirmed duel hit for touching cover.
    """
    from boss_ai import _actor_pos
    if getattr(game,"rasterizer",None) is None: return False
    start=_actor_pos(actor)
    end=aim if aim is not None else (_actor_pos(target) if target is not None else None)
    if end is None: return False
    delta=tuple(b-a for a,b in zip(start,end)); length=math.dist(start,end)
    if length<1e-8: return False
    reach=min(length,2.5*min(2.,max(.5,float(getattr(actor,"size",1.)))))
    end=tuple(a+v*reach/length for a,v in zip(start,delta))
    changed=terrain_contact(game, skill, start,end,end)
    if changed:
        feel=getattr(game,"combat_feel",None)
        if feel is not None:
            feel.observe_skill_contact(skill,"terrain_hit",point=end,direction=delta,actor_id=actor.identifier)
    return bool(changed)
