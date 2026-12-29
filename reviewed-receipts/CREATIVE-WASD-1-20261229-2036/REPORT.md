# WASD creative camera pan — isolated candidate

Base: da34bdeb4d674ec84f37944408cbb4d72bb2c499
Candidate: dd5cc6f670139723b8c4f3823b859bb753e94c07

The existing Three.js OrbitControls, real camera and viewChanged listener remain the sole view. WASD pans horizontally relative to current camera heading. The camera position and OrbitControls target translate together; Y and orientation are preserved. Keyboard motion is 4 m/s at ordinary frame intervals, with normalized diagonals, max .1 s integration step, one pending frame only while accepted keys are held. No board writes, second camera, pointer lock, player/avatar input, asset changes or shader changes. The existing viewChanged handles rendering/preview, not rebuilding the authoritative board. Move mode, active drawing, pointer capture, rotation/resize/advanced inputs, open menu, text/IME/modifier events gate navigation; pointerdown, blur, hide, wheel, edit shortcuts and Escape stop previously held input. Native keyboard autorepeat after cancellation cannot silently restart motion. Mouse orbit, wheel, touch remain their original handlers. Existing home and street view return paths unchanged. Startup helper and street menu explain controls.

Patch: 4 files, +152/-2. Test-only new module accompanies view input. No modification of product main, original candidate or other working trees, no remote writes or external sources. Reversible tree replay exact (see replay.log). Built the actual 48-module offline HTML using the established packer, not a mock. SHA256: f60cdb2516cbeb8dd5924481fdc41c7d23cebb33d297eb05bfcded9c607f266a, 1,661,730 bytes.

## Tests
- Node24.24.0 actual new camera tests 35/35 (9 positive +26 negative); full original 292 and new 35 = 327/327.
- Actual Chromium software WebGL2 standalone keyboard sequence evidence keyboard_probe.json and keyboard_probe.py, confirmed: W/A/S/D each accepted actual key hold, respectively 0.467/0.823/0.480/0.566 m (different real browser frame times, not a hardware speed measure), direction expected within dot tolerance, camera and target equal displacement, exact height/quaternion tolerance, no post-release movement, source board revision7/7 parts/history head/rows/real six buffer hashes unchanged. 
- Real W+D simultaneous held keys move in expected normalized diagonal direction (0.8m measured for the sampled software frames; direction checked, speed/diagonal magnitude equivalence confirmed by unit tests, not hardware timing). Menu open, seed input focus, Ctrl+W and synthetic keyboard event leave camera and board unchanged. Real Escape while holding W freezes camera; repeated real W down before release remains frozen. Zero page error and external requests in these completed stages.
- First browser sequence then attempted a drag on a smaller viewport after Home; it did not start a stroke (gesture inactive, board and camera unchanged). The test point was not proven to be a canvas/platform hit; we do not claim the drag check passed. The second actual browser probe uses the prior independent successful default camera after zoom and explicitly verifies platform/canvas points: the 8m, 175-child/2100-triangle stroke remains active and captured across a real W hold. At this step camera/target, authoritative geometry UUID, board rev7/7 parts/history/rows and all six buffer hashes are exactly unchanged. Mouse release gives rev8/8 parts, ordinary Ctrl+Z gives rev9/7 parts and exactly restores all six buffers. Mouse dragging rotates the actual camera significantly while authoritative geometry UUID and six source buffers stay unchanged. Explicit DOM blur (not an OS focus handoff) freezes previously held input. Zero WebGL errors, console/page errors, external requests. The initial native wheel event zooms out from [5.2, 4.15, 6.45] home to [6.5163, 4.8841, 8.0827]; however, final outward wheel is already at maxDistance (numerical difference ~1e-15 only) and is a clamp check, **not** additional measurable zoom. See edit_probe.py / edit_probe.json / edit.log. The first incomplete probe remains preserved transparently; the second completes all its assertions.
- Actual physical Windows/mobile hardware, real GPU timing, production/first-person avatar or pointer-lock integration WAIT.

Replay from candidate source (Node 24):
```sh
VW_CHECKOUT="$PWD" node --import /tmp/vw-he-20261229-1020/three-hook.mjs --test tools/creative_corner/*.test.mjs research/vw_636/test*.mjs research/vw_657/test*.mjs research/vw_633_635_r5/test*.mjs research/vw_659/test*.mjs
O=/tmp/vw-wasd-20261229-2027/out node --experimental-vm-modules /tmp/vw-astra-evidence/pack.mjs
cd /tmp/vw-wasd-20261229-2027/out
# First probe has a known viewport-specific nonstart at the last drag test; prior stages are captured.
python3 -u keyboard_probe.py > browser.log 2>&1
# Reliable tested platform coordinates, edit/undo and mouse rotation:
python3 -u edit_probe.py > edit.log 2>&1
```
