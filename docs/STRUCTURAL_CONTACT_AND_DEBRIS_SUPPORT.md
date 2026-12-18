# Structural contact: current slice and next geometry contract

Two published starts: `shibuya_crossing` still authors most tall buildings as
legacy occupied vectors and detects detached sections through coarse component
connectivity; `shibuya_open` authors 31 bonded buildings, and crossing also has
one bonded arcade. They now share the same retained-debris solver after
detachment. They do **not** yet use identical static load-bearing topology.
The authored building silhouettes and street layout remain unchanged. The
viaduct gets six actual ground-reaching pier samples; deck and all treads
use one shared face-contact graph, while their individual colliders stay
addressable and use the rendered samples.

Sleeping debris is indexed by current world-space box footprint. Downward
contacts visit exact intersecting vector footprints rather than an old
building box or the first block's centroid. Removing support stages a local
recheck and wakes unsupported upper pieces. This is not a general two-moving-
body impulse solver or a guarantee of stable angular equilibrium. Bonded
compounds can break existing joints when real downward contact loads the
lowest members; generic large structural blocks split into two smaller
retained bodies under a meaningful impact. The general motion budget may land
a detached piece early, but does not erase the structural vector. Explicit
erasure, singularity and the separate authored Shrine pulverization can still
remove material.

## True inclined panels

Currently `vector_structure_shapes` is an integer-center lattice: `wedge`
and `brace` walk an XY stair profile and placement rotates only 90°.
`VEC1` carries sample ID, XYZ and RGB/one uniform size; it cannot rotate a
panel or store independent local axis extents. The shader tiles a shared box
geometry with no orientation, and player hits treat those same samples as
axis-aligned boxes. A Three.js-only rotation would introduce invisible steps
and hitboxes that disagree with the screen.

Treat rotated panels as an opt-in typed body, not a flag on lattice prisms:

* Author a stable member/sample ID, local center, finite positive
  `half_extents:[u,v,n]`, normalized quaternion (canonical sign), material,
  and face attachment IDs. Compile one immutable local basis used by rendering
  and collision. Arbitrary angular placement belongs to this type; leave the
  existing integer builders and exports unchanged.
* Use world AABB as broad phase only, OBB overlap via SAT and local-to-world
  capsule/segment sweep for collision. Recompute AABB and orientation from
  the current pose of a moved panel. A point inside an AABB corner but
  outside the oriented face is the first negative test.
* Bonds require opposing face normals, coplanarity tolerance and measured
  overlap of clipped face polygons in the local tangent plane. Adjacent
  corners, slope proximity and decorative overlap do not weld automatically.
  Expose face area for material break thresholds.
* Carry typed shape dimensions and orientation in a versioned sparse stream
  keyed by real IDs or a negotiated successor to VEC1. Include a complete
  initial snapshot and motion/removal deltas; never infer authority from
  Three.js extras. Verify slope top, opening, away-side pass, ray impact,
  face-bond strength, and a falling panel after one foot is cut.

## Dark ground at the edge of a damaged area

The terrain masks protect ground from ordinary structure deletion, and the
sky shader already pins the directional dome to far depth. The remaining
credible floor-specific failure is different: craters/trenches deform live
tile Y independently while leaving XY topology, and the sparse outer tiles
are thin boxes widened only in X/Z; two offset neighbors need not connect
vertically. In streamed mode the seamless backing is intentionally at
`y=-4.8`, which can show through those steps at glancing incidence. This
change stops an unrelated secondary building landing from carving another
automatic web crater; it does **not** claim to repair all dark edge pixels.

A sound next fix is to close deformed neighbor samples with shared edge
skirts or a watertight terrain surface compiled from the same authoritative
height data. Keep direct attack trenches visible and do not raise an opaque
fallback plane over those pits. Verify on both scenes after the same cut at
an ordinary and outer-grid seam at fixed near/far cameras, with matching
player support measurements. Compare with identical cameras before damage
to distinguish floor seams from sky/fog.
