# Steering: live first-person parkour and dash

The normal `/playtest` player controls use the current split-action protocol.
The old Shift-tap dash pilot is no longer the live control scheme.

- **Shift + direction:** hold to sprint. Tapping Shift alone neither dashes
  nor climbs in live play. Releasing the hold stops sprint input.
- **Space:** jump. Sprint and jump alongside a supported, live wall to run
  along it; press Space again to kick away. Loss of contact or valid movement
  interrupts the run; it cannot restore a spent air dash.
- **Z:** slide during an active ground sprint. Space can carry slide momentum
  into a jump. The eye and shot origin lower together; collision clearance is
  unchanged, so this does not permit sliding under a low obstacle.
- **Q:** dash on the action key press, along movement on
  ground or the reticle in air. In the live protocol the command is
  `player_traverse` with `action:"dash"`. Ground and airborne dashes share
  the two-second cooldown; only a supported landing restores a spent air
  charge. Rejected cooldown commands are not queued. The cooldown is
  displayed on the Q slot.
- Historical command replays may still use legacy dash and unqualified
  traversal through non-live command paths. The live socket intentionally
  rejects those alternate commands to avoid multiple dash paths.

See [QFRONT live parkour](QFRONT_PARKOUR_PLAYTEST.md) for the reproduction
route. These are controls and collision semantics, not a native GPU or
Windows frame-pacing result.
