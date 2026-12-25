# Offline rectangular facade-member period preparation
Pinned base: `149ce7a9807f399219a0905b68eff081053c9367`, tree `7b2d188dda9ddd9ed443ca1107b7d92a039ab3e1`.

This is intentionally less than a facade adapter: it uses the successful rectangular member, six material-cell roles, and integer-N mathematical kernels. **It does not decide that a wall, building, chart or material change is approved.** It does not group by height or sum perimeters across members. No actual texture scaling, UV rewriting, geometry mutation, runtime import, OpenGL or screenshots. A building ID is only an ownership scope.

## Reproduce from repository root (Node >=24 and Python >=3.10, no npm download)

```sh
node tools/facade_member_period_prep/capture.mjs . > /tmp/member-capture.json
python3 -B tools/facade_member_period_prep/audit.py /tmp/member-capture.json > /tmp/member-report.json
python3 -B tests/test_facade_member_period_prep.py -v
```
For PowerShell use writable paths without /tmp and ensure UTF-8 JSON. The capture checks nine exact Git blob IDs (district, grammar, palette, baker, shader, RNG, finish palette, vendor Three.js core/module), then uses the repository's actual planDistrict, generateBuilding and bakeSector with the pinned vendored Three.js via a process-local Node import resolver. All exports are offline CPU observations; no browser renderer is created. The Python tool consumes the exported JSON and does not authenticate a manually authored replacement JSON; to reproduce provenance rerun capture, don't edit payload.

## Restricted contract
Only canonical `p.poly = [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]`, `x1>x0,y1>y0`, positive finite depth interval `p.z=[z0,z1]`, finite numeric yaw/origin, valid scope and ID, exact four actual baked wall bottom edges with complete 4-corner incidence. Reject source reversed/noncanonical/missing/boolean/self-intersection/nonrectangles, duplicate scoped IDs, unknown material role, and mismatch against the actual baked edge endpoints. Do not coerce malformed geometry into a min/max bounding box. Upper wall vertices, caps, openings, material boundaries, whole facade connectivity and collision are explicitly outside scope. Eligible roles are concrete/precast/parapet (cell 2.4m x 1.2m) and cladding/stone/tile (cell 0.48m x 0.22m); other roles are counted excluded, not quietly approved. These are physical shader cell dimensions, not a proof of global texture periodicity.

The numerical diagnostic compares N=floor(L/P) and ceil(L/P), each at least 1, minimizing |L/(N*P)-1|. It returns only the hypothetical N and relative period error, never an adjusted texture period and never an authorization to apply it. The 2% count is explicitly a hypothetical numeric comparison, not a material policy. Existing baked U cell-phase gaps are measured from paired bottom vertices; cell alignment alone does not guarantee color/noise/staggered-pattern continuity. There is no scale application.

## Native offline evidence on pinned source
Seed 11: all 30 buildings, 12,641 emitted building members; 3,892 eligible actual single-member wall bakes; 8,749 excluded different roles. All 3,892 source-to-bake lower-edge checks passed; maximum endpoint discrepancy 0.002744mm, perimeter discrepancy 0.013096mm. Both source and actual baked perimeters yield 1,763/3,892 under the hypothetical 2% period error; not approved for application. All 3,892 have an existing U cell-phase difference above 0.01 repeats at some corner. No assertion that they are all visible seams: shader noise/stagger, occlusion, visual material and independent face mapping need real pixel acceptance. This is not proof of a continuous building facade.

Before a product adapter: verify source geometry roles/overlap ownership, actual coplanar material-region connectivity and openings, explicit authored seam/scale policy and chart phase, independent true facade and same-camera render A/B, plus actual /playtest gameplay/owner/collision/eye state acceptance and rollback as appropriate. This tool is offline and reversible, with no game import or default enable.
