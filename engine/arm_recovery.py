"""Time-budgeted body RCT. It never spends or refunds technique-burnout strain."""
from __future__ import annotations

import body_links
from domain_engine import void_controlled

REPAIR_SECONDS = 2.4
FOCUSED_SECONDS = .8


def _arm(actor):
    if (not getattr(actor, "body_breaks", None) and not getattr(actor, "severed_parts", None)):
        return None
    if (actor.preset != "gojo_satoru" or not actor.alive or actor.severed
            or body_links.WAIST in actor.body_breaks):
        return None
    broken = body_links.broken(actor)
    if actor.arm_rct_zone in broken:
        return actor.arm_rct_zone
    # Keep repairing the older wound when a second cut lands.
    return min((z for z in (body_links.RIGHT, body_links.LEFT) if z in broken),
               key=lambda z: actor.body_breaks.get(z, {}).get("at", 0.), default=None)


def status(actor):
    zone = _arm(actor)
    if zone is None:
        return None
    remaining = actor.arm_rct_remaining if actor.arm_rct_zone == zone else REPAIR_SECONDS
    return {"zone": zone, "remaining": round(remaining, 3),
            "can_focus": bool(getattr(actor, "_player_controlled", False)
                              and not void_controlled(actor) and remaining > FOCUSED_SECONDS
                              and getattr(actor, "domain_burnout", 0.) <= 0)}


def focus(actor):
    # No instant repairs by tapping R repeatedly. This explicit intent cannot
    # silently spend HP if the client sent it just before a domain collapsed.
    current = status(actor)
    if current is None or not current["can_focus"]:
        return {"ok": False, "reason": "arm_focus_unavailable", "actor": actor.identifier}
    actor.arm_rct_zone = current["zone"]
    actor.arm_rct_remaining = FOCUSED_SECONDS
    return {"ok": True, "actor": actor.identifier, "repairing_arm": current["zone"]}


def advance(game, actor, dt):
    zone = _arm(actor)
    if zone is None:
        if getattr(actor, "arm_rct_zone", ""):
            actor.arm_rct_zone, actor.arm_rct_remaining = "", 0.
        return
    if dt <= 0 or void_controlled(actor):
        return
    if zone != actor.arm_rct_zone:
        actor.arm_rct_zone, actor.arm_rct_remaining = zone, REPAIR_SECONDS
    actor.arm_rct_remaining -= dt
    if actor.arm_rct_remaining <= 1e-9:
        actor.arm_rct_zone, actor.arm_rct_remaining = "", 0.
        if body_links.restore_arm(actor, zone, getattr(game, "rasterizer", None)):
            return zone
