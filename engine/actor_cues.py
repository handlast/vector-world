"""Read-only per-actor visual clocks. No UI callback can confirm a hit."""
from __future__ import annotations


def release(game, actor, skill, *, point=None, amount=0., recovery=.42):
    now = float(getattr(game, "elapsed", 0.))
    stamp = {"skill": skill, "at": now, "duration": recovery, "amount": round(float(amount), 2)}
    if point is not None:
        stamp["point"] = [round(float(c), 3) for c in point]
    actor._action_release = stamp


def sample(actor, now, windup=None, chant=None):
    cast = getattr(actor, "_pair_cast", None) or getattr(actor, "_pair_assist", None)
    if cast:
        return {"skill": cast.skill, "stage": "windup", "p": round(max(0., min(1.,
                (now - cast.start) / (cast.due - cast.start))), 4)}
    if (not windup and chant and not chant.released and chant.caster_id == actor.identifier
            and chant.spec.skill == "world_cutting_slash"):
        duration = max(.001, len(chant.spec.beats) * chant.spec.beat_interval)
        windup = {"skill": chant.spec.skill, "duration": duration, "remaining": duration - chant.elapsed}
    if windup:
        duration = max(.001, windup.get("duration", .4))
        return {"skill": windup["skill"], "stage": "windup",
                "p": round(max(0., min(1., 1. - windup["remaining"] / duration)), 4)}
    stamp = getattr(actor, "_action_release", None)
    if stamp:
        age = now - stamp["at"]
        if 0 <= age < stamp["duration"]:
            return {**stamp, "stage": "release", "p": round(age / stamp["duration"], 4)}
    return None
