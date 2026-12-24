"""VW140 isolated 2.5D reference model, not an engine or support solver.

A wall is a disjoint union of convex intact polygons extruded over one local
axis. Subtract each event from those polygons, never from their bounding boxes.
Retain enough data to independently audit each event and reconstruct the state.
"""
from dataclasses import dataclass, replace
import math
from fracture_oracle import MATERIAL_PROPS, HitEvent, polygon_area, normalize_ccw, voronoi_tessellate

MAX_EVENTS, MAX_PIECES = 512, 8192
AREA_EPS = 1e-12

def finite(x):
    return type(x) in (float, int) and math.isfinite(x)

def ring(points):
    p = []
    for x,y in points:
        if not (finite(x) and finite(y)): raise ValueError("nonfinite vertex")
        pt = (float(x),float(y))
        if not p or math.dist(pt,p[-1])>1e-12: p.append(pt)
    if len(p)>1 and math.dist(p[0],p[-1])<=1e-12: p.pop()
    return tuple(normalize_ccw(p)) if len(p)>=3 and polygon_area(p)>AREA_EPS else ()

def rect(x,y,X,Y):
    return ((x,y),(X,y),(X,Y),(x,Y))

def source(entry):
    m=entry['member']; xy=ring(m['poly']); z=tuple(m['z']); uv=tuple(entry['plane_axes'])
    if len(z)!=2 or not all(map(finite,z)) or z[0]>=z[1] or not xy: raise ValueError("invalid prism")
    if len(set(xy))!=len(xy) or any(
        (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]) < -AREA_EPS
        for a,b in zip(xy,xy[1:]+xy[:1]) for c in xy): raise ValueError("expected convex source face")
    if len(uv)!=2 or len(set(uv))!=2 or not set(uv)<=set('xyz'): raise ValueError("bad plane axes")
    ax={'x':[p[0] for p in xy],'y':[p[1] for p in xy],'z':z}
    u,v=uv; (w,)=set(ax)-set(uv)
    if 'z' not in uv:
        face=xy if uv==('x','y') else ring((y,x) for x,y in xy)
    else:
        # Rotating the extrusion axis of a non-box is not a constant-depth prism.
        corners=set(rect(min(ax['x']),min(ax['y']),max(ax['x']),max(ax['y'])))
        if set(xy)!=corners: raise ValueError("non-box must use its actual extrusion axis")
        face=rect(min(ax[u]),min(ax[v]),max(ax[u]),max(ax[v]))
    return face,min(ax[w]),max(ax[w])

def split(poly,nx,ny,d):
    """Exact-side clipping. Both halves share the SAME computed intersection."""
    inside=[]; outside=[]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        da=nx*a[0]+ny*a[1]-d; db=nx*b[0]+ny*b[1]-d
        if da<=0: inside.append(a)
        if da>=0: outside.append(a)
        if (da<0<db) or (db<0<da):
            k=da/(da-db)
            q=(a[0]+k*(b[0]-a[0]),a[1]+k*(b[1]-a[1]))
            inside.append(q); outside.append(q)
    return ring(inside),ring(outside)

@dataclass(frozen=True)
class Event:
    hit_id:str; cu:float; cv:float; radius_u:float; radius_v:float; seed:int
    kind:str; oblique_angle_deg:float; shard_count:int|None

    @classmethod
    def from_input(cls,h):
        if (not isinstance(h.hit_id,str) or not h.hit_id or len(h.hit_id)>160
          or h.kind not in ('local','graze','miss','oblique')
          or not all(finite(x) for x in (h.cu,h.cv,h.radius_u,h.radius_v,h.oblique_angle_deg))
          or min(h.radius_u,h.radius_v)<0 or type(h.seed) is not int
          or (h.shard_count is not None and (type(h.shard_count) is not int or not 1<=h.shard_count<=64))):
            raise ValueError("invalid event")
        return cls(**{k:getattr(h,k) for k in cls.__dataclass_fields__})

    def planes(self):
        if self.kind=='oblique':
            a=math.radians(self.oblique_angle_deg); x,y=math.cos(a),math.sin(a)
            return ((-x,-y,-(x*self.cu+y*self.cv)),)
        return ((-1,0,-(self.cu-self.radius_u)),(1,0,self.cu+self.radius_u),
                (0,-1,-(self.cv-self.radius_v)),(0,1,self.cv+self.radius_v))

@dataclass(frozen=True)
class Solid:
    child_id:str; parent_id:str; hit_id:str|None; hit_seq:int; material:str; poly:tuple
    depth0:float; depth1:float; density:float

    @property
    def thickness(self): return self.depth1-self.depth0
    @property
    def volume_m3(self): return polygon_area(self.poly)*self.thickness
    @property
    def mass_kg(self): return self.volume_m3*self.density

@dataclass(frozen=True)
class Record:
    event:Event; seq:int; removed:float; status:str

@dataclass(frozen=True)
class Wall:
    original:Solid; intact_pieces:tuple; shards:tuple=(); journal:tuple=()
    dust_volume_m3:float=0.0
    @property
    def dust_mass_kg(self): return self.dust_volume_m3*self.density_kg_m3
    @property
    def density_kg_m3(self): return self.original.density
    @property
    def dust_frac(self): return MATERIAL_PROPS[self.original.material]['dust_frac']
    @property
    def applied_hit_ids(self): return [r.event.hit_id for r in self.journal if r.seq]
    @property
    def hit_seq(self): return sum(bool(r.seq) for r in self.journal)

def init(entry):
    m=entry['member']; f,z0,z1=source(entry); mat=m['role']; density=MATERIAL_PROPS[mat]['density_kg_m3']
    owner=m['id']
    p=Solid(f'{owner}::root',owner,None,0,mat,f,z0,z1,density)
    return Wall(p,(p,))

def apply(state,h):
    """Return (immutable new state, result). Retry/conflict and errors never alter input."""
    event=Event.from_input(h)
    for r in state.journal:
        if r.event.hit_id==event.hit_id:
            return state,'idempotent_noop' if r.event==event else 'id_conflict'
    if len(state.journal)>=MAX_EVENTS: return state,'budget_exceeded'
    intact=[]; shards=[]; removed=0.0; seq=state.hit_seq+1; planes=event.planes()
    dust=state.dust_frac; orig=state.original
    n=event.shard_count or MATERIAL_PROPS[orig.material]['default_shards']
    for ix,p in enumerate(state.intact_pieces):
        current=p.poly; scraps=[]
        for plane in planes:
            current,out=split(current,*plane)
            if out: scraps.append(out)
            if not current: break
        if not current:
            intact.append(p);continue # preserve exact geometry and IDs, even if clipped along the way
        base=dict(hit_id=event.hit_id,hit_seq=seq)
        for j,f in enumerate(scraps):
            intact.append(replace(p,child_id=f'{p.parent_id}::h{seq}_rem_{ix}_{j}',poly=f,**base))
        area=polygon_area(current); removed+=area
        # Material converted to dust is the unoccupied depth at the back of each shard.
        # This is a volume ledger model, not dust particle physics.
        depth1=p.depth0+p.thickness*(1-dust)
        cells=voronoi_tessellate(list(current),event.seed+ix*997,n)
        faces=[r for c in cells if (r:=ring(c))]
        if not faces or abs(sum(map(polygon_area,faces))-area)>1e-9*max(area,1):
            raise ValueError('failed closed: incomplete tessellation')
        for j,f in enumerate(faces):
            shards.append(replace(p,child_id=f'{p.parent_id}::h{seq}_shard_{ix}_{j}',poly=f,depth1=depth1,**base))
        if len(intact)+len(shards)+len(state.shards)>MAX_PIECES: return state,'budget_exceeded'
    if len(intact)+len(shards)+len(state.shards)>MAX_PIECES: return state,'budget_exceeded'
    status='fractured' if shards else 'miss'
    rec=Record(event,seq if shards else 0,removed,status)
    if not shards: return replace(state,journal=state.journal+(rec,)),status
    return replace(state,intact_pieces=tuple(intact),shards=state.shards+tuple(shards),
                   dust_volume_m3=state.dust_volume_m3+removed*orig.thickness*dust,
                   journal=state.journal+(rec,)),status

def replay_matches(entry,state):
    """Exact deterministic journal replay: catches changed identities, cells, ledger or claims.
    Not authentication; the independent witness is a separately supplied original event sequence.
    """
    candidate=init(entry)
    for r in state.journal:
        candidate,status=apply(candidate,r.event)
        if status!=r.status: return False
    return candidate==state
