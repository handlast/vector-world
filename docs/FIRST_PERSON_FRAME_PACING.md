# First-person frame pacing

The integrated playtest keeps input, camera aspect, hit detection, collision and VEC1
world state at their normal cadence. First-person play and first-person spectating
may lower only the scene drawing-buffer resolution when frame intervals stay
long. The CSS canvas size and DOM crosshair/HUD do not change. Resolution climbs
back slowly after stable pacing to avoid repeated reallocations. Normal
cinematic, capture and explicit visual-benchmark runs keep native resolution.
World Slash still uses the signed-alpha compositor for the entire negative slit.

Open `/?scene=shibuya_scramble&play=1`. Add `&fpsRender=fixed` for a native-resolution
comparison or `&fpsRender=fast` to lock a smaller drawing buffer in first person.
The default is adaptive. Compare the same window size, viewpoint, walk, mouse
turn and impact. Inspect frame times (median, P95, and max), not just the FPS
counter; a server hitch and a GPU bottleneck can feel alike. The browser's
diagnostics expose the active tier and pixel ratio.

The surveyed shell's first-cut footing queries are batched by floor tile bin.
The support graph, live tile transforms, collision, and detached voxel IDs
remain authoritative. The profiled survey structures now use the current structural
rules engine; the old two-building experimental branch is not a separate
runtime requirement.
Software WebGL measurements are an A/B check, not a target FPS estimate for
Windows hardware.

### Collect evidence from the affected tab

Start at `/playtest?diag=1`, reproduce the stall, then inspect
`window.__vwDiag.dump()` in that tab's browser console. For the matching
engine timings run `await window.__vwDiag.backend()`. Each browser tab has its
own arena; the backend dump uses the same game socket, not another client's state.

`input_to_move_ms` measures a movement keydown to receipt of the state frame
confirming that input's own walk step. `send_to_move_ms` also includes held-key
updates. An accepted ACK alone, displacement by another action, or a declined
command cannot produce a sample. Missing measurements for traversal actions,
stationary/blocked movement or controls without a keyed walk are not zero
latency. Neither measure includes GPU presentation. RAF gaps, server tick
time and input latency are different observations; don't add them together.

Run `python tools/playtest_freeze_probe.py . probe.json` with a compatible
Chromium on PATH, or specify its executable via `VW_CHROMIUM`. This drives
keys and checks accepted street motion and Red cast, the spectator route,
re-entry, and both level 7 km calibration lanes. It does not certify a hit
on a particular wall, an indoor route, a Windows GPU frame time, or the
cause of a previously observed stall. A failed checkpoint exits nonzero.
