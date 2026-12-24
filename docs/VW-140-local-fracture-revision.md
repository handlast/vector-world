# VW-140: local fracture revision (standalone CPU prototype only)

Use `tools/VW-140-local-fracture/fracture_revised.py` for the revised model.
The earlier oracle and its defect-detecting tests are retained unchanged for A/B;
their historical PASS is not the release gate of this revision. Nothing here is
imported by the game. There are no collision, support or rendering changes.

**Geometry.** Input is a convex planar polygon extruded at constant thickness
in its original local frame. A box may also be represented in a different axis
pair; an incompatible extrusion is rejected, not approximated by a box.
Depth comes from the original vertices, not the four-decimal dimensions summary.
Intact material is a disjoint set of convex polygons. On each rectangular breach
or oblique cut, split the *current* intact polygon by successive half-planes,
keeping the rejected pieces; the final intersection alone enters the seeded
Voronoi tessellation. Empty intersections preserve the existing solids/IDs.
Thus intact unions can be concave, disconnected, or have multiple holes.
Full-depth removed prism volume is split between real finite-thickness
fragment prisms and an abstract dust volume, not claimed twice. Non-convex
source outlines, arbitrary 3D booleans, dust/fragment motion and mesh baking
are outside this experiment.

**Identity.** A wall instance owns an immutable event journal (including
misses). Same ID and identical payload has no effect, a different payload
with that ID conflicts without mutation. Hits affecting intact material alone
advance fragment sequence numbers. Budget exhaustion or invalid input cannot
partially commit. There are at most 512 recorded events and 8192 pieces per
instance; there is no compaction/durable cross-zone persistence or scene-level
authority. An exact deterministic journal replay checks local integrity; the
test gate independently supplies the original event order to GEOS, rather than
trusting the candidate to provide its own witness. Digests are not evidence
that an event actually happened.

**Verification from the repository root:**

    node tools/VW-140-local-fracture/extract_city_members.mjs
    python3 tools/VW-140-local-fracture/test_revised.py
    python3 tools/VW-140-local-fracture/bench_revised.py

The geometric witness requires the GEOS C library installed. The basic model
only needs the Python standard library and the retained geometric utilities.
Node regenerated the same five source samples (30 buildings, 12,641 underlying
parts). The case named floor_slab really is a *terrace roof deck*, not an
inhabited floor. A synthetic nonrectangular convex face is an additional case.

Previously an oblique cut followed by an empty-corner hit reported a spurious
0.096465 m² of damage and restored 4.310096 m² of already cut wall. Now it is a
miss, removing exactly zero area, with identical intact/shard objects. Two
disjoint holes both retain independent provenance. Changed ID payload, copied
shard polygons, fake IDs/parent/depth or claimed event area are caught. Across
60 mixed prefixes of seeded events over the five source fixtures, GEOS vs
candidate maximum intact symmetric difference was 1.13e-14 m², maximum
partition overlap 5.69e-14 m², maximum exact-source ledger discrepancy
1.92e-13 m³. This is numerical tolerance, not exact-arithmetic proof.

CPU wall times (Python 3.12.16, shared x86-64 host, 250 samples per row;
fixture initialization included, alternating versions after warm-up):

| sample | legacy p50/p95 ms | revision p50/p95 ms |
|---|---:|---:|
| single central event | 0.607 / 1.363 | 0.578 / 1.089 |
| 8 local events | 13.255 / 27.234 | 8.634 / 18.663 |

These are public prototype call costs, not a kernel speedup comparison (legacy
also hashes state, revision does not), and not a game frame time. Rendering,
authoritative world contact, stable identity across unload, traversal, support
and dynamics all remain untested. Do not promote this result to live gameplay.
