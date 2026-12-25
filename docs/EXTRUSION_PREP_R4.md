# Bounded R3/R4 extrusion preparation (offline only)

Pinned baseline main 7a505ccd74d3570e982eacd9a4bc7ee198f22bf1. Only the supplied tools/tests/docs additions; no import from runtime, no renderer or collision alteration, no production flag. Six original audited modules copied byte-for-byte from reviewed R3 (183/184) and R4 (185–188). The adapter is separate.

## Reproduce from repository root after applying candidate patch
```sh
node tools/extrusion_prep/capture.mjs . > /tmp/extrusion-parts.json
python3 -B tools/extrusion_prep/compose.py /tmp/extrusion-parts.json > /tmp/extrusion-result.json
python3 -B tests/test_extrusion_prep.py -v
```
Node v24 and Python 3.10+; no extra packages. Change output locations for Windows. capture checks five source file git blob hashes before evaluating the actual district/grammar modules. A changed source refuses to run. compose consumes the emitted JSON; supplied JSON alone is not independent source provenance. Input contract caps file bytes, buildings, member count, ID size, local coordinates, profile steps, and synthetic event dimensions. It is **not** a general untrusted JSON import API.

## What was actually captured
Seed 11, the three first genuine urban lots. 387, 1081, 334 total members emitted by generateBuilding. Sample 10 per lot: 8 rectangular main-tier corner pilasters + 2 actual front floor-1 spandrel bands. Their original poly/Z interval, local coordinates, role, id, yaw, origin are preserved. No substitution of lot rectangles for facade members. Test is only of individual axis-aligned local box prisms; world yaw is retained and checked for supported cardinal rotations, not verified in runtime. They are rendered as display meshes by render.mjs / bakeSector, **not** routed into the playable world.

## What is not ready
* 30/30 individual original forms pass contract/sweep/manifold gates, 26/30 split forms pass; 4 thin bands lose triangles at 0.4m quantization and block. All valid base forms can undo to the same exact triangle geometry, after scoped fresh segment identities. Do not silently quantize away a thin feature.
* 12 positive overlaps among the sampled corners (same local-to-world transform, direct box interval intersection); all 12 are rejected by 185 but not for the specific overlapping-shell reason. Preserve the independent exact axis-box positive-volume gate. This is not general 3D overlap approval or a statement that display layering itself is a bug; solver needs explicit physical/component ownership/union policy rather than loading every decorative solid.
* 30 individual perimeter charts fixed at the diagnostic 2m period fail integer wrap phase. A hypothetical complete-box phase fit is computed but **not authorized** (max period drift 34.35%). Real closed facade rings have different extents and multiple material/geometry roles. Do not treat a part's sides as the whole wall. VW339 actual facade-chart/period/seam policy and art verification still WAIT. Cap triangles remain uncharted. No rendering changes.
* 188 synthetic queue/event counts are measured only under tiny capped input. Declared bytes are estimates, not process heap or gameplay frame time. Reject before queuing larger input; no claim of runtime event complexity or memory.
* No holes/openings, floors/stairs, walkability, contact or destructive semantics; geometry is not a usable house.

## Next product gate, and rollback
Use actual generated parts before bakeSector. Derive one shared product record of typed geometry, owner/member identity, transforms, openings, material/UV policy and physical/visual role. Preserve shape and placement, never treat the recessed solid core as a walkable room. Resolve thin-geometry quantization and corner ownership before physical conversion. Resolve UV closed wrap or explicit seam in true facade source, with authored material-specific policy (separate U/V scale tolerance), not by rescaling all component perimeters. Actual game integration targets ArenaBridge /playtest, ShibuyaWardStreamer, ward_interiors.compile_room_parts, renderer and typed eye. All should read authoritative product records, not separate geometry estimates; requires separately reviewed and authorized product code.

Acceptance must include real `/playtest` HTTP+WS, doorway/stairs/upper room/return, expected wall blocking, shared owner/member IDs and shape/eye/renderer parity, leave/revisit persistence, before/after pixels with same camera and assets, resource/frame profile and old-mode regression. Record exact base and candidate identity. Make reversible single scoped commit with flag and OFF/ON/OFF result; no merge or default-enable merely from offline tests. This offline candidate has no runtime import or state migration and can simply be reverted as a unit.
