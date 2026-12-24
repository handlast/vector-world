# Combat receipts (optional inspector, VW-116/118)
At `/playtest?combatReadout=1`, select a player, not spectator. The bottom-left line is read-only.
It describes the last **observed** server-confirmed character contact, available windup/charge information,
and only the cooldown timers named in the committed snapshot. No fabricated damage amounts, skill mappings,
ready indicators, gameplay changes, positional/floating effects, or replacement sounds.
The default menu does not negotiate the inspector. The legacy double-confirmation of manual melee is fixed regardless of the inspector.

* Contact identity: existing per-attacker hit sequence; source and target captured by that exact authoritative call.
  Zero-damage guard can be legitimate. No contact is derived from an input ACK, HP observation, impact spark,
  terrain debris, or actor proximity. One latest sequence per attacker, not a lossless stream. Amount is unknown.
* First snapshot of a new connection/round/selected player is a baseline; old contacts aren't replayed.
  Readout is hidden for a spectator or when the selected actor is not actually under manual control.
* Charge/windup is read from existing actor-owned slash charge, pair cast, windup, or explicitly owned director chant.
  It is **not** a complete state machine: absent evidence is unreported, not idle/ready. Gojo and Yuta named
  cooldowns come from server timers, not inferred bindings; Yuta omits inactive timers. Nothing ticks on the client.
* Manual QA: choose Gojo, miss beside an opponent, then land two hits; no result for the miss, one new sequence per
  real contact, no repeats while looking away/back. Switch to Sukuna and start/cancel a charged slash; absent charge
  must stop displaying without claiming a release. Yuta's Rika request can be accepted before she appears.
  Reconnect/reset, spectate, and turn off the option; no prior opponent result should show. Test native Edge/actual gameplay separately.
* Automated checks: `PYTHONPATH=engine python -m unittest -v test_combat_readout test_triple_pillar_feel`;
  `node --test web/tests/combat_readout.test.mjs`. These verify engine, in-process WebSocket transport and the
  renderer's text projection, not native GPU, on-screen legibility or input latency.
