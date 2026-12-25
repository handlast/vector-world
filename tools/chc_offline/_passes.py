"""VW-195 R3 counterfactual passes only. Returns simulation demand, never draw authority."""
from dataclasses import dataclass
from ._scheduler import VALID_STATES


@dataclass(frozen=True)
class BenchItem:
    item_id: str
    in_frustum: bool
    cam_inside: bool
    prior_state: str  # unknown | pending | visible | occluded
    is_stale: bool = False

    def __post_init__(self):
        if type(self.prior_state) is not str or self.prior_state not in VALID_STATES:
            raise ValueError("invalid_state")
        if any(type(x) is not bool for x in (self.in_frustum, self.cam_inside, self.is_stale)):
            raise ValueError("invalid_bench_flags")


def _run_pass_a_frustum(items: list[BenchItem]) -> set[str]:
    return {it.item_id for it in items if it.in_frustum or it.cam_inside}


def _run_pass_b_conservative_chc(items: list[BenchItem]) -> tuple[set[str], int]:
    drawn: set[str] = set()
    queries = 0
    for it in items:
        if not it.in_frustum and not it.cam_inside:
            continue
        if it.cam_inside or it.is_stale or it.prior_state in ("unknown", "pending", "visible"):
            drawn.add(it.item_id)
            if it.prior_state in ("unknown", "pending") or it.is_stale:
                queries += 1
        elif it.prior_state == "occluded":
            queries += 1
        else:
            raise ValueError("invalid_state")
    return drawn, queries
