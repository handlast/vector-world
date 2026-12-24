# Independent VW-090 review (experimental, default OFF)

Original two reproducible blockers:
- A shared checked set skips a real second actor inside a room if the first
  actor was outside the same room but in the same spatial cell.
- load() reused a mutable pack for both ContextVar modes. A restored token
  could change policy mid-session and a later OFF consumer could miss evicted
  shells. Oriented copies also shared mutable caches.

Revision captures the mode at pack initialization; enabled sessions reset
layout caches while sharing read-only map sources. The default OFF path
does not allocate the index entries. Multiple actor queries always test a
candidate for the actual point. Heavy closed-shell arrays are capped at 64;
even Scramble core shells may be evicted, and are regenerated from their
same source when requested. Temporary pin protects the requested data
during compilation and releases afterward. Metadata, actor-mounted copied
arrays and destruction ledger outlive heavy closed-shell cache eviction.

Reproduce from repository root (Linux, engine dependencies, no network):
```sh
export PYTHONPATH=engine OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m unittest -q engine/test_room_shell_spatial_lifecycle.py engine/test_room_shell_spatial_adversarial.py engine/test_ward_streaming_hysteresis.py
for pair in '0 10000' '1 10000' '1 1000' '0 1000' '0 100' '1 100' '1 10000' '0 10000'; do
  python tools/review_room_shell_spatial.py bench $pair
done
python tools/review_room_shell_spatial.py wire 0
python tools/review_room_shell_spatial.py wire 1
```

Same map records plus **synthetic** room descriptions, actually compiled
before timed near queries. Near owner identities, active/solid/material/
position/damage/offset array hashes and occupied owner sets must agree;
this is not a city with 10k authored interiors. Keep interleaved new
processes. Setup costs, wall latency and process CPU latency are distinct.
On this shared CPU, 10k previsited shells gave transition/occupancy CPU
medians of 27–31/21–24ms OFF and ~0.009–0.010/~0.0047ms ON. Cached closed
NumPy columns were 31,339,280B OFF vs 369,635B ON; ON RSS still rises with
metadata and is not an O(1) total memory claim. Large preload radii (>256m)
take a fallback scan; giant footprints and unusually dense grid cells
were not scaled to one million. Other caches (open-shell LRU, core open
arrays, templates, damage ledger) have different lifetimes.

Original real MAGNET input route retained: enter, real skill hit, traverse,
true unload, cache pressure from 80 further real mapped shell compiles,
revisit and persistent passable hole. This is server simulation, not
native GPU timing. Wire checks decode actual 24-byte VEC1 header and hash
binary bytes; single-slot mutation is synthetic codec control. No WebSocket
transport/RTT, browser rendering or GPU FPS claim. The flag is an isolated
internal context option, not a published web setting; no production push.
