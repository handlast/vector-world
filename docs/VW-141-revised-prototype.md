# VW-141 revised offline residency contract (not a game patch)

Base product tree c48919d077fb105c1a66d04117cf2bf931b6e321. This revision
replaces only the previously proposed VW-141 reference model and adds its
own tests/benchmark. The original Helium report and Sol independent review
retained in this packet describe earlier versions, not current guarantees.

## Guarantees of the offline model

- All fitting eligible FIFO records are prepared and validated before any
  active/pending mutation. Insufficient capacity leaves remaining fragments
  pending/invisible/non-collidable; it never displaces a resident implicitly.
- Only a trusted scene transition can advance scene generation. Delayed
  commands carry the captured logical owner generation, active-window scope,
  and, for a resident hit/release/destroy, the captured mount epoch. Explicit
  omission of a token is a synchronous local operation, not a network API.
  A stale snapshot cannot replace a current live fragment or its tombstone.
- Explicit release archives complete state. It cannot immediately reappear
  unless explicitly requested; unload instead queues it for eligible return.
  This distinction avoids the old bug that deleted a living fragment to free
  a slot. Returning reserve fragments prefer reserve; preserving previous
  pool identity does not require an unlimited reserve or prohibit fallback.
  Before a first unload, the original pool is implicit in current residency.
  A never-mounted pending record has no prior origin.
- Both deferred and live hits validate token, damage, impulse, angular delta
  and finite **result** before recording a replay receipt. Deferred state is
  conserved on disk; linear or angular impulse wakes a settled body only
  when applied. Rejected hits do not consume their token.
- Versioned JSON checkpoint stores scene generations, original pool on
  departure, current pool, FIFO order, archived/dead records, mount epochs,
  linear and angular motion, offsets, lineage, optional remaining lifetime,
  support/damage and past/deferred wave tokens. Missing schema fields,
  foreign active bodies, duplicate records, stale generations, forbidden
  reusable slots and over-capacity checkpoints are rejected. Import builds a
  fresh validated pool, without mutating an existing one. Checkpoints are
  validated local data, not cryptographic authenticity guarantees.

## Verification

Use PYTHONPATH=engine for the test modules. First run the untouched independent
audit with `python tools/vw141_independent_audit.py --strict`. Its 12 standalone
controls improve from 4/12 to 12/12, including 112+64+1 pressure and rollback
when the second member fails. **The process intentionally exits 1:** the
unchanged actual Ward control still drops from 112 live rigid records to zero
after each of two 1100 m unload/revisit cycles. A previously destroyed control
remains absent. All other success numbers here are not game integration.

    python -m unittest engine.test_vw141_revised_contract engine.test_vw141_rigid_residency_ward engine.test_city_destruction_authority.CityDestructionAuthorityTest.test_10_shibuya_true_building_unload_and_revisit_preserves_breach
    python tools/vw141_revised_bench.py --samples 35

19 tests pass: 11 new, 7 previous, 1 existing playable-area headless control.
The isolated Python benchmark measures one synthetic batch of 176 prepared
fragments with 112 ordinary and 64 reserve slots (not a render frame).
Its JSON checkpoint encode/decode is deliberately not proposed for the
main game thread. Archives, tombstones, diagnostic events and unique wave
receipts grow with recorded history; finite *resident* capacities are not
a total memory or history limit. No time stepping, lifetime expiration,
hinge/assembly rehydration, native GPU, browser input or player-facing
recovery is tested or implemented by this stand-alone contract.
