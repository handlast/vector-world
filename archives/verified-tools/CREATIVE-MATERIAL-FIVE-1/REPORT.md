# CREATIVE-MATERIAL-FIVE-1
Exact base f6a50e4c91b6f959eb414496e367111cb13fc8f6; candidate 64a92cb8f414cbe2d9c60770980caf57d59a8e34; exact reverse and reapplication staged trees. Two new files only: tools/creative_corner/framed_panel_family.mjs and framed_panel_family.test.mjs. Original material_panel_family.mjs/test untouched; no app/index, main, remote, transaction, city generator changes.

## Independent construction profiles
Existing derivePanelFamily/bakePanelFamily continues to handle strips, stagger, precast subdivisions, solid or ribs. Generic deriveFramedPanelFamily/bakeFramedPanelFamily adds equal fitted cells with optional actual in-plane gaps; four separate disjoint border strips and optional separate inset infill. Frame/infill have freely chooseable role and color, independent positive thickness at most source thickness and centered in its actual z interval; the aperture clearance is explicit. Uses existing canonical source validation and actual bakeSector; no duplicate board/transaction. Every triangle maps stable derivative child to source. IDs are stable for same source/recipe; invalid or oversized inputs fail closed. Frame breadth is independent of depth. User can use same profile with any legal material; no automatic rule mapping all wood to slats or all metal to a grid. MATERIAL_CONSTRUCTION_PRESETS is only optional data (slats, runningBond, precast, solid, thinRibs, openFrame, glazedFrame); bakeMaterialConstruction dispatches explicit profile kind, not material name.

## Verification
11/11 Node test groups (6 previous + 5 new) using repo-vendored Three; true rotated metal aperture ray misses, actual opaque frame ray hit; separate glass panes/borders and clearance gaps; independent material/depth/width/height, offset local bounds, no positive XY overlap, each component twelve canonical triangles, source and revision preserved, deterministic child/triangle mapping; invalid budget, geometry, parameters, role and aperture rejects. Concrete or metal solid remains possible.

Actual 1500×1490 screenshot five-materials.png; left same dimensions/tint solid source (one prism/12 triangles), right:
- wood: 15 true slats / 180 triangles;
- bricks: 60 independent running bond blocks / 720;
- concrete: 8 independent larger precast panels / 96;
- metal: 32 independent strips/frames / 384;
- glass: 32 opaque strips plus eight real thin infill panes = 40 components / 480.
All sources outer dimensions 4.3×1.43×0.20 m; proof frame depth .13 m or metal .08 m, pane .025 m. The frame and pane components are true source-derived rectangular prisms, not surface patterns. The evidence uses genuine Three.js alpha blending on the glass-pane triangles so the colored backing is visible; frame triangles remain opaque. Identical scene alpha 0.28 vs opaque 1.0 changes 71,040 pixels confined to right glass region; reverting to 0.28 yields exact unchanged screenshot, zero differing pixels. Evidence-only alpha display (not physical refraction/transmission); current production material shader transparency and real editor integration, collision, support, physics, and LOD remain unverified. No claim of physically empty glass: rays hit actual glass panes correctly. Software Chromium WebGL2 GL0, no external network/page error.

Portable evidence HTML Material-Five-Evidence.html; fixture source and capture script located in evidence package, outside product patch. Full screenshot, opaque-control screenshot and restored screenshot included.
