# Survey building frames: first playable upright shell

Run `python engine/web_bridge.py --port=8767` then open
`http://127.0.0.1:8767/?scene=shibuya_scramble&play=1`.
The enabled owner is `shibuya2025-layout-v1:30d0dffc9e52` at XZ (29.93,64.19).
Its street-facing edge runs from (20.37,61.98) to (38.41,59.26).
The undamaged LOD already uses the survey polygon. Inspect the live wall
**after** a hit: no axis-aligned replacement or second collision shell.
The building is a game proxy; column positions, floors and glazing are not
claims about the measured internal structure.

## Contract

* `lattice: survey_rectangle` opts a structural profile into four-corner,
  single-ring fitting (centimetre tolerance). The measured axes and world
  centers are authoritative. A small cell overlap fits both outside faces;
  compressed corners cannot become diagonal structural connections.
* Basis rows are local unit axes in world space. World hash bounds include
  the projected half extents. Local SAT + world slabs preserve the existing
  square player footprint. Aim, pressure probes, shallow cuts, grounding,
  structural connectivity and impact child masks use the same frame.
* VEC1 stays unchanged. Setup/full sync and changes to rotated child
  ownership send a small `building_frames` palette and half-open slot
  ranges. Key 0 is identity; up to 15 authored frames. In the surveyed
  scene each compact fill/outline instance carries one byte of frame ID.
  Other maps retain their original shader variant. This scene changes
  from 40,888 to 41,039 environment slots (+151) including the same
  864-slot impact reserve. No whole-city subdivision.
* Only upright yaw is enabled. The rigid basis can represent pitch/roll,
  but runtime rejects tilted owners until true 3D movement/ground support
  is available. This does not add per-debris angular pose updates, rotate
  arbitrary concave footprints, or change streamed ward or Tokyo maps.
  Actor recovery from existing penetration and advisory AI path grids
  remain approximate; the final movement sweep tests the live cells.

## Regression

From `engine/`, run `python -m unittest test_building_frames test_impact_subcells test_structural_first_hit test_structural_support_rules test_shibuya_scramble_battle`.
The live breach case uses a player command and real pressure carrier, then
15 destruction ticks before checking a 4 m body sweep through the opening
and a surviving flank. A separate small hit checks each surviving child's
obstruction, VEC1 position, sparse frame inheritance and reset.
From the root run `node --test web/tests/vec1_visible_instances.test.mjs web/tests/shibuya_scramble_battle_lod.test.mjs web/tests/vector_upload.test.mjs`.
