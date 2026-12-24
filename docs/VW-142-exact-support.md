# VW-142 corrected reference: exact city boxes, owner-bound damage and support

Offline candidate, not wired into the city viewer, gameplay, physics, or any production file.
Use these entry points, not the historical v1 comparator:

    node --test tests/vw142-exact-source.test.mjs
    OPENBLAS_NUM_THREADS=1 python3 tests/test_vw142_exact_support.py -v
    OPENBLAS_NUM_THREADS=1 python3 tools/vw142_exact_check.py --samples 35 --out /tmp/vw142-exact.json

Base: main 373b13d. The exporter calls the real city generator. It accepts ONLY the source
four-corner rectangle extruded on a common building-local orthonormal frame. Reject a trapezoid,
polygon, mixed yaw or different per-part origin, rather than silently replacing it with its bounds.
Extract Y relative to the source lot's ground once. At mount add the new base once. Pick/facade
source, cut fragments, instance props, unsupported ground shapes, and other owners are not physics data.

The cache computes its own key from the validated snapshot of sorted stable IDs, seed, dimensions,
exact local bounds, role, material color and solver schema. No externally supplied pre-key or mutable
arrays are accepted. Named tuples, tuples, numbers and strings are the entire shared template;
there is no independently mutable duplicate CSR. The LRU is bounded at 32 by default, max 256.
The graph compares actual interval intersection rather than sums of half widths for nested boxes.
Faces need at most 0.085 m separation and more than 0.015 m overlap on two axes. Not a stress solver.
The single upright-owner oriented route uses a shared local coordinate frame for narrow phase,
so rigid yaw does not change adjacency. A distinct world-AABB interpretation is admitted only at
cardinal yaw; a diagonal world AABB is larger than its rotated box, and that route is rejected.
No pitched/scaled/sheared/independently rotated members or arbitrary polygon contact.
The material-role policy is explicit and unknown roles fail. Grounding is a fresh flat-plane
interval check with 0.12 m tolerance; decorations may be supported but do not transmit load.

Each owner mount has an explicitly opened (scene, epoch), monotonically increasing generation and
edit revision. Fresh clones have no inherited damage. Only stable string member IDs may be edited;
negative indices, mixed valid/unknown edits, stale handles and foreign snapshots raise before state
replacement. Every changed batch computes a new immutable state before publication. The in-memory
journal binds the latest departure to its owner and exact geometry key. Revisit validates all
snapshot fields against that trusted departure, carries damage, and recomputes support at the new
pose. Eviction of a template does not mint an owner identity. Closing the scene drops its mutable
owner records and retains an epoch tombstone. This models a single-threaded in-process authority:
no disk/transport serializer, multiworker transaction, actual external foundations, moving/broken
piece velocities, cross-building support, or playable terrain/dynamic actor integration. Do not
substitute for the separate fragment residency work or present as a validated Rust/game speedup.

## Checks

Seed 11: 5 types, 30 lots, 12,641 boxes. All 101,128 transformed source corner positions match the
generator. The independent all-pairs graph and fixed-point reachability agree on 49,781 neighbor
pairs, 771 flat-ground candidates and 9,411 supported members. Removing three grounded load-bearing
IDs per lot leaves 9,307. Cardinal world box and projected true 45° common-frame results match in
all lots; enclosing 45° world-AABBs differ for every lot. Raised and entirely buried placements
ground none. Source identity/reordering, cache eviction, immutable topology, blocked material
transmission, interrupted batch, foreign/stale ledgers and no-damage fresh clones are checked.

The former unmerged Neon hotspot is NOT Ward's cached neighbor function. Matching its signed
intersection rule on identical world bounds is a narrow check of adjacency, not an equivalence
claim for game physics, ground contact, roles, or chunk streaming.

Timing is paired over >=30 resident raw-source objects, with alternating cold/warm order, same
pose/ground/BFS and same authoritative journal replay. Cold starts with an empty cache; warm
recomputes the complete content key rather than trusting a stored key. JSON carries every sample
alongside p50/p95/max. It excludes JS generation, IO, disk persistence, browser, GPU and whole-engine
streaming. Build/restore passes here do **not** convert old production failures into a pass.

One 35-sample CPU run (p50 / p95 / max, ms): cold clean 22.7042 / 83.2397 / 84.4608,
warm clean 4.2224 / 10.7998 / 37.3480, cold dirty 24.3138 / 92.9276 / 142.6420,
warm dirty 4.6698 / 9.6660 / 12.5454. Fresh validation + key alone 3.6585 / 11.6018 /
14.8193. These are per-building interleaved samples, not a whole-district average or frame time.
