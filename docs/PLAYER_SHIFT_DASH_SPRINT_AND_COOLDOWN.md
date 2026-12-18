# Steering: Shift tap dash and Shift hold sprint

- In player control, a Shift tap shorter than 180 ms dashes on release. Holding Shift and direction instead sprints; pressing forward into a live climbable face retains the existing wall climb. Releasing a hold does not dash.
- One server-side cooldown of 2 seconds covers ground and airborne Shift dashes that actually move the actor. An immediate retry or an unmoving collision does not refresh the timer, and a cooldown rejection is not queued. A partial, nontrivial dash still counts. Dash distance is unchanged.
- The separate one-air-dash-per-airtime condition still applies, and only a supported landing restores the air charge. The cooldown is independent of sprinting and is shown in the Shift slot.
- Space no longer sends a dash from the game UI. It is not rebound to jump in this change. On touch screens hold or tap the Shift slot. Both the pointer and keyboard airborne tap use the reticle direction.
- Legacy recorded scenarios can still call the historical `player_dash` command. The player UI does not use that path.
