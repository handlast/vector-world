# QFRONT parkour: default controls and acceptance

Open `/?scene=shibuya_ward_2025&play=1` to try the normal player controls.

- Hold Shift to sprint. Tapping it never dashes or climbs in the live game.
- Space jumps, or kicks away from a wall you are currently running on.
  Jump next to a wall along its face with Shift held to enter a wall run.
- Z slides during an active ground sprint. Space can carry slide momentum
  into a jump. The eye and shot origin lower together; the body still needs full clearance.
- Q dashes along movement on the ground or along the reticle in the air.
  It uses the existing cooldown and one air dash per supported landing.
- Keeping movement input holds the route through jumps. Releasing all inputs
  ends horizontal drive, while gravity stays active.
- Free camera height: PageUp / PageDown in free view. F still locks the
  observer camera; Tab, N, R and 9 retain their original actions.

Physical test: in full Shibuya, start next to the south face of QFRONT
at XZ (-9, -29.40); face east (-π/2), with the wall on your left. Sprint
alongside it for about 0.15 s before jumping, then press Space once attached (before the chamfer). After landing on clear
ground, try slide → jump. The test fixture positions the fighters there
but uses the live surveyed collision data, not a fabricated wall. The
opposite-wall transfer test uses a separate synthetic six-metre alley.

For A/B, compare the same surveyed route against the previous commit.
Log completed actions, wall/run interruption after a real breach, and
shots in/out of real cover. Use identical camera/view/input and report
visible frame gaps separately from backend timings. The headless tests
are not Windows GPU frame pacing evidence.
