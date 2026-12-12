"""Budgeted occupied-cell buildings for the opt-in open district.

Each tower has three (or fewer) load-bearing tiers. Walls/glass are cladding,
not alternate anchors. The same member cells author rendering, collision and
the graph; no inert building mesh/body is required.
"""
import numpy as np

from bonded_structure import Assembly, Joint, Member
from vector_structure_shapes import shape_cells

PREFAB = "bonded_shibuya_v1"
STEP = 3.66
BASE_Y = 1.84
REAL_BOND_BASE = -1.46
FLOOR_INTERIOR = .10
STORY = 3


def building_members(prop):
    if prop.get("scale_revision") == 2:
        return measured_members(prop)
    width = min(5, max(4, round(float(prop["width"]) / STEP)))
    depth = min(5, max(4, round(float(prop["depth"]) / STEP)))
    height = min(23, max(4, round(float(prop["height"]) / STEP)))
    # 1/2/3 tiers spaced over height, at most 44 members per building.
    tiers = (height + 7) // 8
    slabs = [round(height * (i + 1) / tiers) - 1 for i in range(tiers)]
    corners = ((0, 0), (width-1, 0), (0, depth-1), (width-1, depth-1))
    members = [Member("base", "concrete", tuple(
        (x, 0, z) for x, _, z in shape_cells("panel", (width, 1, depth))
        if (x, z) not in corners
    ), True)]
    edges = []
    for i, (x, z) in enumerate(corners):
        members.append(Member(f"foot-{i}", "concrete", ((x, 0, z),), True))

    faces = (
        ((x, 0) for x in range(1, width-1)),
        ((x, depth-1) for x in range(1, width-1)),
        ((0, z) for z in range(1, depth-1)),
        ((width-1, z) for z in range(1, depth-1)),
    )
    faces = tuple(tuple(face) for face in faces)
    first_y = 1
    for tier, top in enumerate(slabs):
        slab = f"slab-{tier}"
        for i, (x, z) in enumerate(corners):
            post = f"post-{tier}-{i}"
            below = f"foot-{i}" if tier == 0 else f"slab-{tier-1}"
            members.append(Member(post, "steel", tuple((x, y, z) for y in range(first_y, top + 1))))
            edges.extend((Joint(below, post, 2.15), Joint(post, slab, 2.05)))
        members.append(Member(slab, "concrete", tuple(
            (x, top, z) for x, _, z in shape_cells("panel", (width, 1, depth))
            if (x, z) not in corners
        )))

        for face, line in enumerate(faces):
            glass, wall = [], []
            for y in range(first_y, top):
                for column, (x, z) in enumerate(line):
                    layer = glass if (y-first_y) % 3 != 0 and column % 2 == 0 else wall
                    layer.append((x, y, z))
            for material, cells, area in (("concrete", wall, .90), ("glass", glass, .95)):
                if cells:
                    key = f"face-{tier}-{face}-{material}"
                    members.append(Member(key, material, tuple(cells)))
                    edges.append(Joint(slab, key, area))
        first_y = top + 1
    return tuple(members), tuple(edges)



def measured_members(prop):
    """Distinct structural bays and light brick infill.

    Slabs sit on columns, not on brick. Each facade bay/corridor wall owns
    separate cell IDs, allowing local breaches without ghost walls.
    """
    width = min(12, max(7, round(float(prop["width"]) / STEP)))
    depth = min(10, max(7, round(float(prop["depth"]) / STEP)))
    stories = min(8, max(2, int(prop["stories"])))
    room_plan = prop.get("interior") == "three_bay_hall"
    x_lanes = tuple(width//3 - 1 + i*(width//3+1) for i in range(2))
    collars = ((0,0), (width-1,0), (0,depth-1), (width-1,depth-1))
    # The large hall also has two genuinely load-bearing interior columns.
    if room_plan:
        collars += tuple((x,depth//2+1) for x in x_lanes)
    supports = set(collars)
    plane = tuple((x,z) for x,_,z in shape_cells("panel", (width,1,depth)))
    members = [Member("base", "concrete", tuple((x,0,z) for x,z in plane if (x,z) not in supports), True)]
    joints = []
    for column, (x,z) in enumerate(collars):
        members.append(Member(f"foot-{column}", "concrete", ((x,0,z),), True))

    ext_faces = [
        tuple((x,0) for x in range(1,width-1)),
        tuple((x,depth-1) for x in range(1,width-1)),
        tuple((0,z) for z in range(1,depth-1)),
        tuple((width-1,z) for z in range(1,depth-1)),
    ]
    for tier in range(stories):
        floor_y = tier*STORY
        slab = f"slab-{tier}"
        if tier:
            previous = f"slab-{tier-1}"
        for ci,(x,z) in enumerate(collars):
            post = f"post-{tier}-{ci}"
            members.append(Member(post,"steel", tuple((x,y,z) for y in range(floor_y+1, floor_y+STORY+1))))
            joints.extend((
                Joint(f"foot-{ci}" if tier == 0 else previous, post, 3.65),
                Joint(post, slab, 3.50),
            ))
        members.append(Member(slab,"concrete", tuple((x,floor_y+STORY,z) for x,z in plane if (x,z) not in supports)))

        for face, line in enumerate(ext_faces):
            # Segment each face into independent 3-cell bays.
            for off in range(0,len(line),3):
                brick, glass = [], []
                for x,z in line[off:off+3]:
                    door = tier == 0 and ((face == 1 and x in (width//2-1,width//2)) or
                                           (room_plan and face == 2 and z in (depth//2-1,depth//2)))
                    if door:
                        continue
                    brick.append((x,floor_y+1,z))
                    (glass if (x+z)%3 != 0 else brick).append((x,floor_y+2,z))
                for mat, cells, area in (("brick", brick, 1.10),("glass", glass, 1.05)):
                    if cells:
                        tag = f"face-{tier}-{face}-{off//3}-{mat}"
                        members.append(Member(tag,mat,tuple(cells)))
                        joints.append(Joint(slab,tag,area))
        if room_plan:
            for j,x in enumerate(x_lanes):
                for bay, zs in enumerate((range(1,depth//2),range(depth//2,depth-1))):
                    points = tuple((x,y,z) for z in zs
                                   for y in (floor_y+1,floor_y+2)
                                   if z not in (2, depth-3) and (x,z) not in supports)
                    if points:
                        tag = f"part-{tier}-{j}-{bay}"
                        members.append(Member(tag,"brick",points))
                        joints.append(Joint(slab,tag,.92))
    return tuple(members), tuple(joints)

def add_building(builder, colliders, prop, collider_class):
    cx, cz = float(prop["x"]), float(prop["z"])
    members, _ = building_members(prop)
    width = max(x for m in members for x, _, _ in m.cells) + 1
    depth = max(z for m in members for _, _, z in m.cells) + 1
    revised = prop.get("scale_revision") == 2
    base_y = REAL_BOND_BASE if revised else BASE_Y
    roof = max(y for m in members for _, y, _ in m.cells) * STEP + base_y
    materials = {
        "concrete": prop.get("wall_color", "#465575"),
        "steel": "#43495c",
        "brick": prop.get("wall_color", "#67565a"),
        "glass": prop.get("neon_color", prop.get("glass_color", "#779ab2")),
    }
    for member in members:
        for x, y, z in member.cells:
            cy = FLOOR_INTERIOR if revised and y == 0 else base_y + y*STEP
            builder.add((cx+(x-(width-1)*.5)*STEP, cy, cz+(z-(depth-1)*.5)*STEP),
                        (0., .3, 1.), "+" if member.material == "glass" else "#",
                        materials[member.material], f"bond-{member.material}-{member.key}")
    colliders.append(collider_class(cx, cz, width*STEP*.5, depth*STEP*.5, prop["kind"], height=roof))


class DistrictBuilding(Assembly):
    """Cheap immutable broad phase until any part can actually move."""

    MAX_MEMBERS, MAX_EDGES, MAX_SAMPLES = 300, 360, 2200

    def __init__(self, prop, start, game):
        super().__init__(*building_members(prop), start)
        self.authored_bounds = self._live_bounds(game)

    def _live_bounds(self, game):
        points, half = self._samples(game, self.all_ids)
        if not len(points):
            return np.full(3, np.inf), np.full(3, -np.inf)
        return (points - half).min(axis=0), (points + half).max(axis=0)

    def _bounds(self, game):
        return self._live_bounds(game) if self.groups else self.authored_bounds

    def sphere(self, game, center, radius, inner, strength):
        low, high = self._bounds(game)
        if np.any(center + radius < low) or np.any(center - radius > high):
            return {}
        return super().sphere(game, center, radius, inner, strength)

    def curve(self, game, curve, width, strength):
        low, high = self._bounds(game)
        points = np.asarray(curve.points)
        if (np.any(points.max(axis=0) + width < low)
                or np.any(points.min(axis=0) - width > high)):
            return {}
        return super().curve(game, curve, width, strength)
