"""One local simultaneous-move zero-sum game. Not a whole-match Nash claim."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import blake2s


@dataclass(frozen=True)
class DuelMix:
    repel: float
    close: float
    value: float


def _maximin(a, b, c, d):
    """Maximize the lower envelope of two affine returns on [0,1]."""
    def floor(p):
        return min(p*a + (1-p)*c, p*b + (1-p)*d)

    candidates = [1., 0.]
    delta = (a-c) - (b-d)
    if abs(delta) > 1e-12:
        candidates.append(min(1., max(0., (d-c)/delta)))
    best = max(candidates, key=floor)
    return best, floor(best)


def solve(a, b, c, d):
    """Row maximizes, column minimizes [[a, b], [c, d]], including saddles."""
    p, value = _maximin(a, b, c, d)
    q, _ = _maximin(-a, -c, -b, -d)
    return DuelMix(p, q, value)


def exchange(repel, pull, touch, poke, *, can_repel, can_pull, can_close, can_poke):
    """Inputs are effective pressure as fractions of *remaining* opposing HP.

    Columns: approach for contact / stay at range. Rows: repel / pull.
    Positional discounts are heuristics, NOT changes to live damage: a push
    denies most of a closing exchange; a pull is most useful against spacing.
    """
    a, b = repel - .25*touch, .5*repel - poke
    c, d = pull - touch, pull - .5*poke
    if not (can_repel or can_pull) or not (can_close or can_poke):
        return None
    # Remove an illegal row/column, rather than giving it a zero payoff
    # (zero beats a loss). Enforce that action mask even on exact ties.
    if not can_repel:
        a, b = c, d
    if not can_pull:
        c, d = a, b
    if not can_close:
        a, c = b, d
    if not can_poke:
        b, d = a, c
    mix = solve(a, b, c, d)
    return DuelMix(mix.repel if can_repel else 0., mix.close if can_close else 0., mix.value)


def sample(actor, target, probability):
    """Stable per actor and exchange; never reroll on each simulation frame."""
    key = f"{actor.identifier}:{target.identifier}:{actor.ai_cast_count}"
    n = int.from_bytes(blake2s(key.encode(), digest_size=4).digest(), "big")
    return n / 2**32 < probability
