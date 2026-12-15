# Steering: first-person street parkour, Shift tap dash and hold sprint

- In player control, a Shift tap shorter than 180 ms dashes on release. Holding Shift and direction instead sprints; pressing forward into a live climbable face retains the existing wall climb. Releasing a hold does not dash.
- One server-side cooldown of 2 seconds covers ground and airborne Shift dashes that actually move the actor. An immediate retry or an unmoving collision does not refresh the timer, and a cooldown rejection is not queued. A partial, nontrivial dash still counts. Dash distance is unchanged.
- The separate one-air-dash-per-airtime condition still applies, and only a supported landing restores the air charge. The cooldown is independent of sprinting and is shown in the Shift slot.
- Space no longer sends a dash from the game UI. It jumps or kicks off an active wall run. On touch screens hold or tap the Shift slot. Both the pointer and keyboard airborne tap use the reticle direction.
- Legacy recorded scenarios can still call the historical `player_dash` command. The player UI does not use that path.

## First-person street parkour

- Hold Shift + a direction. Face **into** the wall for the existing climb. Jump with Space **alongside** the wall, or sprint off a ledge alongside it, to run along its side. The player needs an actual live wall within a shoulder's reach (0.42 m beyond the footprint), not a distant visual proxy. Release Shift or turn away to detach. Press Space again during the run to kick off; holding Space is not successive jumps.
- Sprint is 13.175 m/s, the wall carries at 16 m/s. A kick carries 86% of that tangent and adds 13 m/s outward, then restores air steering. One wall grants up to 1.1 s; up to 2.2 s and two kicks per landing. Contact uses voxel faces or mounted building proxies; a breach, a blocking corner, or loss of a leased movement command interrupts the run. A flat wall cannot repeatedly recharge it. Neither wall contact nor a kick refreshes the air dash.
- Z during a held ground sprint starts a short momentum slide (17.5 m/s initially, 0.65 s, 1.05 s cooldown). Space carries slide speed into a jump. Sight and shot origin lower together; collision height remains full. This is not low-gap crouching. Movement never rolls the reticle. No controls change for AI observation, director or free camera.
- Repro in `/?scene=shibuya_ward_2025&play=1`: stand on the street beside QFRONT's south wall, wall on your left, facing east. At XZ (-9, -29.40), press Shift+W, Space after ~0.21 s, Space again once wall-running (~0.12 s later). Continue forward; after landing, press Z then Space. This short straight section ends at a chamfer, so start near its west end. A controlled two-wall transfer and corner test use a separate 6 m alley fixture.
- Regression: `cd engine && python -m unittest test_fps_street_parkour test_shift_dash_climb test_live_climb_contacts`; from the repository root `node --test web/tests/fps_walk_eye.test.mjs`.
