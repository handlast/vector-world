# VW-140 independent QA: prototype NO-GO for runtime
**Evidence scope:** base `373b13d21ccd6fd33e913c68ecfb8be7726bcd3b` tree `c48919d077fb105c1a66d04117cf2bf931b6e321`, original attachment tree `37066b090dd10daae9fc2a375650dfaea54b18a1`. The latest preview is an exterior generator, not gameplay. This QA only measures the planar CPU prototype and actual source sample geometry; it does not repair, release or imply browser/GPU, physics, structural-solver, or real playtest coverage.

Replay in a disposable copy (the original scripts rewrite their fixture/evidence files). Python 3 with `libgeos_c`, and Node 24:

```sh
node tools/VW-140-local-fracture/extract_city_members.mjs
python3 tools/VW-140-local-fracture/test_VW-140_local_fracture.py
python3 tools/VW-140-local-fracture/test_independent_geometry_qa.py
python3 tools/VW-140-local-fracture/independent_geometry_qa.py
```

The original extractor replayed the attached sample JSON byte for byte: 30 generated plots, 12,641 source parts, five selected extruded prisms. Original tests 6/6; independent gate tests 7/7. The final command intentionally returns 2 for independently observed geometry violations (3 if the isolated checks no longer detect those violations but real inputs are still missing). GEOS 3.13.1 independently computes geometry union, overlap, missing material, and per-hit areas from the original prism vertices and impact data; geometry tolerance is `1e-8 m²`, exact-source volume tolerance `1e-8 m³`. No external installs were needed here.

| Check | Independent outcome |
| --- | --- |
| First central hit | All five planar partitions valid; each retry with identical payload leaves full dataclass state unchanged. Single diagonal cut, graze, and outside miss also match their planar expectations. |
| Target coverage | `floor_slab` is really `sw_07/terrace/deck` with role `roof`; playable interior slabs are not proven. All five are prismatic examples, not general concave solids. |
| Diagonal cut then a shot at the already empty corner | The shot lies inside the remnant's bounding box but not the remnant. It wrongly reports 0.096465 m² new damage and recreates 4.310096 m² of intact wall inside the previous breach; total partition overlap is 4.406561 m². |
| Two legitimate disjoint local holes | Correct geometry and per-hit partition, but original continuity check fails because it compares old shards against the newest hit's bounding box. |
| Copy one shard polygon into another while preserving claimed areas/volumes/masses | Original PASS; independent FAIL (0.073376 m² duplicate overlap, 0.361679 m² missing). |
| Replace a shard hit ID with a nonexistent event | Original PASS, original state checksum unchanged; strict provenance FAIL. Changed payload reusing a valid hit ID is silently a no-op; conflict handling remains unspecified. |
| Exact source-volume/mass conservation | Rounded thickness loses 0.00058480 m³ on the long wall and adds 0.00017229 m³ on the column, despite original PASS. At the prototype's assumed densities, those are −1.34503 kg and +0.45658 kg. These are accounting differences, not measured material properties. |
| Debris volume vs displayed solid | The prototype subtracts the dust fraction from ledger volume, but keeps shard polygon and full thickness. If rendered/used for collision as declared full-depth prisms, five cases double-count 0.00007206–0.05485974 m³ vs their shard-volume ledgers. No gameplay geometry was tested. |
| Support/cascade | Not verified: proximity is a 2D bounding-box test with 0.15 m margin; the scalar is clipped to its own cap, so it cannot validate a physical support graph. |

Before integration, keep each remnant as its actual polygon when subtracting the next impact, retain exact transforms and thickness and per-hit coverage, and make the dust/debris geometry and accounting agree. Test real adjacent support, identity/generation, intact-cover collision, breach traversal and unload/revisit through the live playtest. No matrix of isolated unit tests substitutes for those gates.
