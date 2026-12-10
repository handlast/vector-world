"""Small authored assemblies, not real-world structural engineering.

Lengths are in arena units; interface impulse and capacity are gameplay quantities.
Source VEC1 sample IDs never change when an assembly becomes one or more bodies.
"""
from dataclasses import dataclass
import numpy as np

from vector_structure_shapes import shape_cells

PREFAB = "bonded_arcade_v1"
MAX_MEMBERS, MAX_EDGES, MAX_SAMPLES = 48, 128, 512
STEP = 3.60
HALF = STEP * 0.5
# Relative mass and interface resistance. Contact area is an authored multiplier.
MATERIAL = {"glass": (0.35, .4), "steel": (1.20, 1.5), "concrete": (1.0, .95), "brick": (.62, .33)}
COLORS = {"steel": "#aa7654", "concrete": "#8595ae", "glass": "#51b1be"}


@dataclass(frozen=True)
class Member:
    key: str
    material: str
    cells: tuple
    anchored: bool = False


@dataclass(frozen=True)
class Joint:
    a: str
    b: str
    area: float


def arcade():
    """Shopfront: solid side frames, two hanging panels and three roof beams.

    Coordinates enumerate the actual boxes used for both rendering and collision.
    The rear central bay is open. Glass panels carry no roof load.
    """
    members, edges = [], []
    for side, x in (("L", -2), ("R", 2)):
        members.append(Member(side+"foot", "concrete", tuple((x,0,z) for z in (-1,0,1)), True))
        members.append(Member(side+"post", "steel", tuple((x,y,z) for y in (1,2,3,4) for z in (-1,0,1))))
        edges.append(Joint(side+"foot", side+"post", 1.35))
        for i in range(3):
            edges.append(Joint(side+"post", "beam"+str(i), .95))
    for i, z in enumerate((-1,0,1)):
        members.append(Member("beam"+str(i), "concrete", shape_cells('beam', (5,1,1), origin=(-2,5,z))))
        if i:
            edges.append(Joint("beam"+str(i-1), "beam"+str(i), 1.25))
    for key, columns in (("narrow", (-1,)), ("wide", (0,1))):
        members.append(Member(key, "glass", shape_cells('panel', (len(columns),5,1), origin=(columns[0],0,1))))
        edges.append(Joint(key, "beam2", .75 * len(columns)))
    return tuple(members), tuple(edges)


def add_arcade(builder, colliders, prop, collider_class):
    cx, cz = float(prop["x"]), float(prop["z"])
    for m in arcade()[0]:
        for x,y,z in m.cells:
            builder.add((cx+x*STEP, 1.84+y*STEP, cz+z*STEP), (0.,.2,1.),
                        "+" if m.material == "glass" else "#", COLORS[m.material],
                        "bond-"+m.material+"-"+m.key)
    # A metadata/ownership marker on the web only: VectorBuildings ignores
    # this volume in collision and queries the actual active vector samples.
    colliders.append(collider_class(cx, cz, 2.5*STEP, 1.5*STEP, "midrise", height=1.84+5*STEP))


class Assembly:
    MAX_MEMBERS, MAX_EDGES, MAX_SAMPLES = MAX_MEMBERS, MAX_EDGES, MAX_SAMPLES

    def __init__(self, members, joints, first_index):
        self.members = {m.key: m for m in members}
        if (not members or len(members) != len(self.members) or len(members) > self.MAX_MEMBERS
                or len(joints) > self.MAX_EDGES or sum(len(m.cells) for m in members) > self.MAX_SAMPLES):
            raise ValueError("invalid or oversized bonded prefab")
        self.ids = {}
        cursor = first_index
        for m in members:
            self.ids[m.key] = np.arange(cursor, cursor + len(m.cells), dtype=np.intp)
            cursor += len(m.cells)
        self.all_ids = np.arange(first_index, cursor, dtype=np.intp)
        self.joints = {}
        for edge in joints:
            m, n = self.members[edge.a], self.members[edge.b]
            self.joints[edge.a,edge.b] = min(MATERIAL[m.material][1], MATERIAL[n.material][1])*edge.area
        self.reset()

    def reset(self):
        self.live_edges = set(self.joints)
        self.removed = set()
        self.groups = set()  # Unanchored connected components currently in debris physics.

    def resolve(self, delivered, *, erase=False):
        """Return obsolete debris groups, new free groups, annihilated members.

        Delivered maps member -> *peak*, not a total over glyphs/frames. Equal
        capacity holds. Reachability, not proximity, decides which nodes fall.
        """
        destroyed = set(delivered) - self.removed if erase else set()
        broken = {e for e in self.live_edges if destroyed.intersection(e)
                  or max(delivered.get(e[0], 0.), delivered.get(e[1], 0.)) > self.joints[e]}
        if not broken and not destroyed:
            return set(), set(), set()
        self.live_edges.difference_update(broken)
        self.removed.update(destroyed)
        adj = {key:set() for key in self.members if key not in self.removed}
        for a,b in self.live_edges:
            adj[a].add(b); adj[b].add(a)
        todo = set(adj)
        free = set()
        while todo:
            first = min(todo)
            comp, stack = {first}, [first]
            todo.remove(first)
            while stack:
                new = adj[stack.pop()] & todo
                todo -= new
                comp |= new
                stack.extend(new)
            if not any(self.members[k].anchored for k in comp):
                free.add(tuple(sorted(comp)))
        old, self.groups = self.groups, free
        return old-free, free-old, destroyed

    def _samples(self, game, ids):
        r = game.rasterizer
        idx = ids[r.active[ids]]
        points = r.positions[idx] + r.offsets[idx]
        field = getattr(getattr(game, "collision", None), "vector_buildings", None)
        h = field.half_sizes[idx] if field is not None else np.full(len(idx), HALF)
        hy = np.where((points[:,1] > -.35) & (points[:,1] < .45), h*.28, h)
        return points, np.column_stack((h,hy,h))

    def sphere(self, game, center, radius, inner, strength):
        delivered = {}
        for name, ids in self.ids.items():
            if name in self.removed:
                continue
            points, half = self._samples(game,ids)
            if not len(points):
                continue
            # Sphere vs actual block volume, including at the edge of large pieces.
            delta = np.abs(points - center)
            dist = np.linalg.norm(np.maximum(0., delta-half), axis=1)
            intersect = (dist <= radius)
            if inner > 0:
                intersect &= np.linalg.norm(delta+half, axis=1) >= inner
            if intersect.any():
                d = float(dist[intersect].min())
                delivered[name] = float(strength) * max(.0, 1.-.65*d/max(1e-6,radius))
        return delivered

    def curve(self, game, curve, width, strength):
        """Segment slab intersections with the live, expanded vector boxes."""
        delivered = {}
        segments = tuple(curve.sample_segments())
        for name,ids in self.ids.items():
            if name in self.removed:
                continue
            points, half = self._samples(game, ids)
            if not len(points):
                continue
            for start,end,_ in segments:
                start=np.asarray(start)
                d=np.asarray(end)-start
                lo,hi=points-half-width-start, points+half+width-start
                entering,exiting=np.zeros(len(points)),np.ones(len(points))
                for k in range(3):
                    if abs(d[k]) < 1.e-8:
                        exiting[(lo[:,k]>0.) | (hi[:,k]<0.)]=-1.
                    else:
                        t0,t1=lo[:,k]/d[k],hi[:,k]/d[k]
                        entering=np.maximum(entering,np.minimum(t0,t1))
                        exiting=np.minimum(exiting,np.maximum(t0,t1))
                if np.any(entering <= exiting):
                    delivered[name]=float(strength)
                    break
        return delivered
