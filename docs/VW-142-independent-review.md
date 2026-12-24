# VW-142 independent review: CPU prototype, no production promotion

> Historical record of v1, **not the supported entry point or latest benchmark**. For the corrected standalone route see [v2 exact support](VW-142-exact-support.md).

Original attachment 53,007 bytes, SHA256 fbf3ac20a6b92ea53640135ddbcff7fa4ab82e2f6b1cd36a0b25766dfcecaef9.
Main 373b13d21ccd6fd33e913c68ecfb8be7726bcd3b tree c48919d077fb105c1a66d04117cf2bf931b6e321;
four original new files apply to tree e0a4326cf58f3d9db1ecbc3c8498210ca1eaf412.
Original 5/5 tests pass in isolated Python 3.12.16 / NumPy 2.3.5 / SciPy 1.17.0 / Node 24.24.0.

## Verified versus missing

- Unmodified city generator yields 30 preview lots, 12,641 source parts and all five archetypes at seed 11.
  KDTree contacts match brute-force pairs on all 30 for the stated local-box rule, including true
  rigid cardinal re-placement. Independent fixed-point support and per-building damage compare
  bit-for-bit when Y and ground are injected consistently. That is not physical/city-runtime
  validation: preview has solid cores, and roles are not authoritative collision, foundation,
  deformation or material data.
- Source centers already include base height 0.16 m. Original exporter calls them local,
  and default spawn and Ward benchmark add base a second time. Default spawn gets **zero
  grounded or supported members** all 30. Actual source center/extent vs ground with the
  reference thresholds gives 771 grounded / 9,135 supported; remove up to three grounded
  bearing roots per lot and 8,975 remain supported (160 fewer, including destroyed members).
  The original truth test uses different base/floor parameters from the benchmark.
- Ward comparison rotates centers but not X/Z radii: 24/30 graphs differ from the local
  prototype. Rotating both still differs 20/30 because Ward's X-only candidate radius changes
  the result. Arbitrary 45 degree world AABB approximations differ 30/30. Shared local form
  does not establish equivalence to a different world-AABB support policy.
- Caller-supplied cache key is not revalidated against arrays. Changed coordinates under old
  key return HIT with old geometry. Renamed/duplicated member IDs are ignored; recoloring
  unchanged role does not change role-only key (not proof that active material parameters are
  covered). Rounded scale labels do not transform geometry. Ledger binds only topology hash
  and ordinal positions; wrong geometry/seed with equal topology accepts old damage, and
  negative ordinal -1 deletes the last member. Clone arrays and diagnostics are fresh;
  owner/generation validation remains missing. Read-only arrays can be toggled writeable
  and CSR data reassignment can diverge from the separately stored adjacency tuple.
- The earlier measured warm-remount hotspot was the unmerged Neon TwBuilding support graph
  method under TW chunk sync, not the Ward face-contact function. Different actual world
  bounds intersection, 0.085/0.015 m tolerances, ground semantics and downstream policy.
  Exact old-method comparison from separate isolated private evidence finds that applying the
  reference model to the same world boxes drops 61 of its edges across three source placements.
  This packet does not require or include the unpublished candidate.

## Costs in the same reference model only

Original timing creates keys before both cold and warm sampling; warm also excludes
support. Ward input prep happens outside most per-building timers and its ledger comparator
does not solve support. New paired CPU timing uses identical algorithm and dirty ledger replay,
with output equivalence checked, alternating order and 35 samples per phase (all 30 real preview
lots represented), prepared source arrays, and key preparation, lookup/build, allocation and
support included as labelled. No Node generation, native swap or GPU is included.

| Phase | p50 ms | p95 ms | Max ms |
|---|---:|---:|---:|
| Rebuild / key / allocate / support | 18.109 | 93.762 | 168.764 |
| Warm / key / allocate / support | 0.897 | 2.155 | 6.846 |
| Warm / precomputed key / allocate / support | 0.616 | 1.247 | 1.667 |
| Key alone | 0.279 | 0.545 | 0.996 |
| Dirty restore rebuild + key | 18.385 | 96.081 | 117.571 |
| Dirty restore warm + key | 0.946 | 1.899 | 2.463 |

Next: bind exact canonical geometry, role/collision schema and rule to audited stable IDs;
make shared storage actually immutable; apply terrain contacts and generation-bound ledger
separately for each mount. Then demand identical graph/ground/output on the actual gameplay
candidate and real unload/revisit with clean and dirty pairs. Time parsing, key lookup,
ledger, cache eviction, and mount separately. **NO-GO** for production; no live/GPU/Rust claim.

## Re-run

    OPENBLAS_NUM_THREADS=1 python3 tests/VW-142-test-support-template-cache.py -v
    OPENBLAS_NUM_THREADS=1 python3 tests/test_vw142_independent_support_qa.py -v
    OPENBLAS_NUM_THREADS=1 python3 tools/vw142_independent_support_qa.py --samples 35 --out /tmp/vw142-full.json
