# VW-141 independent verification

**NO-GO for production integration.** The original SHA-256
10d5db2720dc56b76d2a569bf101c32bfc3e552241497b2f8164cee112d2d631
reapplies to exact tree 2352eeca13c35af4a135fce9a67075a85dff9894 from
373b13d21ccd6fd33e913c68ecfb8be7726bcd3b (base tree
c48919d077fb105c1a66d04117cf2bf931b6e321). Original suite: 7/7. The real
streamer control found 128 building slot-range changes. Its separate 2+1
pure fragment model uses invented states; slot movement is not evidence
of integrated rigid-body restoration.

## Independent gate

- The standalone 112 ordinary + 64 reserve + 1 pending test preserves all
  ordinary records, reports the overflow hidden and noncollidable, and
  resumes into a freed reserve place with exact pose, damage, and lineage.
  Both explicit pending damage/impulse policies pass in the model; repeated
  deferred wave applies once.
- The production probe seeds 112 rigid records and a separately destroyed
  control into actual QFRONT members. It moves both actors directly to
  exercise the real Ward streamer in two 1100m unload/return rounds, without
  stepping physics or claiming natural skill-driven pressure. Main has no
  reserve pool. This is not the previously tested Neon backup/parking path.
- Production result: ordinary list 112→0; old slot 9064 is reused by another
  owner while away. The zero-offset representative loses its claim and rigid
  state even though damage 9 survives. The displaced representative keeps
  offset (0.35, -0.10, 0.15) and damage 31, but loses its rigid state, linear
  and angular velocity, and fracture stage. The destroyed control stays
  inactive after both returns. This is not a renderer, collision, or full
  non-resurrection pass.

## What failed within the submitted model

- Failure in the second restored body in a two-window batch leaves the first
  committed; original single-body rollback does not establish batch atomicity.
- A delayed same-identity destroyed record deletes current live state. The
  model has no scene generation or revision to reject stale material.
- No restore reader or original pool recorded; custom displacement tolerance
  is omitted from serialization. Test round-trip restoration before claiming
  persistence beyond a single in-memory instance.
- A different scene with matching chunk coordinates can restore pending state.
  If there must be a separate pool per scene, enforce this in the model/caller.
- Invalid nonfinite hits mutate both normal and pending records. The pending
  hit can poison the queued restore; validate before recording or applying it.
- A linear impulse on an already-resident settled fragment leaves it settled.
- The slot release API can discard an in-motion member and its damage; enforce
  terminal preconditions or supply an explicit preserved transition.

Next gate: scoped logical owner and freshness, serialized group and complete
kinematics, atomic bounded admission, inactive-vs-destroyed state shared by
evidence/render/collision, and live pressure retry with true secondary fracture.
Actual integrated urban playtest: WAIT_INPUT. Real keyboard/mouse, browser,
pixels, GPU performance: UNTESTED. No production edits or push.

## Reproduce

From the exact checkout with Python NumPy/Numba dependencies:

    PYTHONPATH=engine python -m unittest -v engine.test_vw141_rigid_residency_ward
    PYTHONPATH=engine python tools/vw141_independent_audit.py --strict

Strict exit 1 reports observed gate failures; --pure-only omits the production
control. Host wall duration is not a display frame timing benchmark.
