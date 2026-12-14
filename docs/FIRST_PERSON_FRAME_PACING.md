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
remain authoritative. This is independent of the opt-in structural rules pilot.
Software WebGL measurements are an A/B check, not a target FPS estimate for
Windows hardware.
