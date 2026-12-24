# VW-136/137 — shared source shell + first three interior levels (offline)
Use Node 24, from repository root. No install, third-party assets, or runtime modification.

    node tools/vw136_137_shell/verify.mjs
    node tools/vw136_137_shell/export.mjs 11 nw_02 open
    node tools/vw136_137_shell/export.mjs 11 nw_02 closed

Preflight review inputs: VW-136 and VW-137 vs source main 373b13d. This is a replacement
standalone prototype, not a splice of those two fixtures. Calls the unmodified grammar,
district, streetscape, and (QA only) vendored Three.js city geometry baker. No hardcoded
house ID, styled exception, dependency on either old prototype, or alternative map.

**Geometry and scope**
- Existing visible source facade is retained, opaque solid core replaced with hollow space.
  Each authored door resolves its own glass, stile, hinge, transom, and precisely cut plinth.
  Closed and fully open endpoints preserve leaf/stile volume and identity. No moving-door
  sweep, gameplay damage policy, lock, door state persistence, or runtime editor.
- Use exact disjoint decomposition of the original corner post solids, not a larger rectangle.
  Source setback terrace is the one deck at its transition; interior floor panels stop at the
  actual tier footprint, explicitly cut around each incoming staircase. No duplicate ground
  slab: ground refers to original block sidewalk geometry (including its actual origin).
- Floor zero, one and two each have a physically divided side room when the design fits.
  Two oppositely directed flights preserve 0.24m minimum tread depth and 0.20m maximum rise.
  End landings, real wall apertures, available sidewalk extent and room width drive the
  route. For shallow, wide plans, the same two flights turn 90° in plan, with front access
  corridor and end room. The six source lots without a full outside sidewalk standing pad
  use the existing asphalt base as a route start and cross actual street/curb/sidewalk geometry;
  no invented apron, no claim of a pedestrian-safe route or clearance from parked cars. A secondary side entrance opens through its own ground partition. Higher floors
  have slabs, **not** a verified route. Only axis-aligned, rectangular prisms in the lot's
  cardinal local frame are supported. Neither two-flight orientation is universally guaranteed.
- Render-adapter outputs real prisms with original source palette/semantics (new treads use
  stone, partitions precast, slabs concrete). Bounds and identities are shared with the
  collision oracle; existing shader/LOD/render runtime remains unchanged. This is **not**
  an industrial BIM solver, a playable city, or automatic art approval.

**What the checker proves**
- Seeds 11/23/37 × 30 source buildings. Geometry occupancy at every open subcell of corner
  union before/after; disjoint ownership; floor footprint, shaft area, no deck/slab overlap.
  All 120 primary and secondary door centres traversable across a 1.8m perpendicular segment
  when open; all 120 hit actual glazing or stile when closed. No claim about moving hinges.
- A vertical capsule (radius 0.55m, total height 1.80m) travels from a raised exterior
  standing pad or actual asphalt base, through the true source front portal, two solid flights, and a partition
  opening into a room, then returns. Solve its bottom-sphere support height from real box
  tops and edges. Bound the full swept volume per interval, recursively subdivide where
  needed, reject uncertified segments and support discontinuities; no coarse waypoint-only test.
  Ground, facade, upper solids and headroom are obstacles too. This is a **geometric existence**
  certificate; no native production movement solver, dynamic rigid body, stair stepping,
  instanced street props, adjacent occupants, destructibility, server/client, browser or GPU claim.
- 90/90 bidirectional routes (84 longitudinal, six transverse). Six shallow source lots
  (nw_08 and ne_08 in the three seeds) now use the dimension-driven alternative orientation.
  All 9 prior source representatives (first office/shopfront/mansion for each seed) pass;
  the baker-vertex check uses their and the additional six lots' actual complete mesh buffers.
  Five injected defects in each orientation are rejected in both directions, including a
  45mm landing clearance loss and a shaft fill; the new path rejects missing asphalt support.
- JSON reports exact subset/error, returns and failure reasons plus elapsed local CPU
  generation/check time. These samples are not FPS, native GPU, or production tick cost.
- Turning this into play requires registering these same solids as authoritative gameplay
  data, handling core removal, triangle/identity/placement parity, real movement,
  damage/stream return and actual camera/WS verification. This prototype registers nothing.
