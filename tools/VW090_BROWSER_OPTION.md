# VW-090 browser opt in

- `/playtest?shellIndex=1` enables the independent visited-room shell index.
- Ordinary `/playtest` and `/playtest?shellIndex=0` retain the original policy.
- Standard wardEdges behavior is unchanged; returning to the hub preserves an explicit option.
- The selector propagates only 0/1 into the real vector WebSocket.
- ArenaBridge records the option per session and restores its ContextVar after world construction; it reapplies the same option on reset.
- An enabled session reports actual `room_shell_index.enabled`, retained and indexed shell counts, evictions and candidate counts in state. No field is added to the OFF state.

Reproduce using actual Chromium and server fixture (passive opponent, standard player keyboard, deterministic street spawn):
```sh
export PYTHONPATH=engine
python tools/verify_room_shell_browser.py --chromium /path/to/chromium --out tmp/vw090-browser --steps
python -m unittest -q engine/test_room_shell_spatial_lifecycle.py engine/test_room_shell_spatial_adversarial.py engine/test_ward_streaming_hysteresis.py
```

The browser probe checks actual selected URL, WebSocket request, reported backend pack mode, first binary frame equality and real movement. It walks into MAGNET, exits, moves north until both core room apertures unload, then returns and reenters. QFRONT live portal state is observed but not a walk inside QFRONT. No synthetic hit event, game balance/graphics edits or native GPU timing. Independent native tests cover real destruction and forced eviction/revisit, not just an intact walk. No production publication.
