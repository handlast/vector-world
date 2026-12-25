"""Display-only CHC replay. draw is always the original ordered IDs."""
from dataclasses import dataclass
from math import inf, isfinite, nextafter

from ._bounds import AABB, Plane, SceneItem, build_bvh, traverse_front_to_back
from ._budget import WebGL2QueryCapabilities, assess_capability_and_budget
from ._coverage import can_occluder_cover_target_rect
from ._passes import BenchItem, _run_pass_a_frustum, _run_pass_b_conservative_chc
from ._scheduler import AsyncQueryScheduler


@dataclass(frozen=True)
class View:
    """Axis aligned orthographic, looking down -Z. Distances increase away from eye."""
    eye: tuple
    half: tuple
    near: float
    far: float

    def planes(self):
        x, y, z = self.eye
        w, h = self.half
        # Expand by one ULP so rounded camera offsets stay conservative.
        offsets = (w-x, w+x, h-y, h+y, z-self.near, self.far-z)
        normals = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, -1), (0, 0, 1))
        return tuple(Plane(n, nextafter(d, inf)) for n, d in zip(normals, offsets))

    def project(self, box):
        x, y, z = self.eye
        w, h = self.half
        a, b, c = box.min_pt
        d, e, f = box.max_pt
        return ((a-x)/w, (b-y)/h, (d-x)/w, (e-y)/h), z-f, z-c


@dataclass(frozen=True)
class Ticket:
    item_id: str
    issued: int
    scene: int
    generation: int
    view_epoch: int


@dataclass(frozen=True)
class Reply:
    ticket: Ticket
    frame: int
    visible: bool
    available: bool = True


def _positive(*values):
    return all(type(v) is int and v > 0 for v in values)


def _vector(v, n):
    return (type(v) is tuple and len(v) == n and
            all(((type(x) is int and abs(x) <= 2**53) or
                 (type(x) is float and isfinite(x) and abs(x) <= 1e100)) for x in v))


def _name(x):
    return type(x) is str and bool(x.strip())


def _validate(items, view):
    if not (type(view) is View and _vector(view.eye, 3) and _vector(view.half, 2)
            and min(view.half) >= 1e-100 and _vector((view.near, view.far), 2)
            and 0 < view.near < view.far):
        raise ValueError("invalid_view")
    ids = set()
    for it in items:
        if not (type(it) is SceneItem and _name(it.item_id) and _name(it.owner_id)
                and it.item_id not in ids and it.is_dynamic is False
                and type(it.bounds) is AABB and _vector(it.bounds.min_pt, 3)
                and _vector(it.bounds.max_pt, 3) and it.bounds.is_valid()):
            raise ValueError("invalid_static_item")
        ids.add(it.item_id)


def baseline(items, view):
    """Return the 190 broad phase. Leaf spill is deliberate."""
    items = list(items)
    _validate(items, view)
    return traverse_front_to_back(build_bvh(items), view.eye, view.planes())


def _screen(front, view):
    # Bound 192 work to 16 front boxes per target. No material or depth attestation.
    projected = [(it.item_id, *view.project(it.bounds)) for it in front]
    safe = [p for p in projected if view.near < p[2] <= p[3] < view.far]
    pairs = {}
    checks = 0
    for target, rect, close, _ in safe:
        for source, outer, _, distant in safe[:16]:
            if source == target:
                continue
            checks += 1
            if can_occluder_cover_target_rect(outer, distant, rect, close)[0]:
                pairs[target] = source
                break
    return pairs, checks


class Replay:
    """Single ordered stream. All tickets, replies and capabilities are simulations."""
    def __init__(self, cap=16):
        if not _positive(cap):
            raise ValueError("invalid_cap")
        self._cap = cap
        self._clock = (0, 0, 0, 0)
        self._snapshot = None

    def _resolve(self, reply, frame):
        if type(reply) is not Reply or type(reply.ticket) is not Ticket:
            return "invalid_reply"
        t = reply.ticket
        if not (_name(t.item_id) and _positive(t.issued, t.scene, t.generation, t.view_epoch, reply.frame)
                and type(reply.visible) is bool and type(reply.available) is bool
                and t.issued < reply.frame == frame):
            return "invalid_reply"
        # Check even unavailable replies before touching the current pending record.
        if t is not self._pending.get(t.item_id):
            return "unissued_or_stale"
        if frame - t.issued >= self._sim.timeout_frames:
            return "expired"
        del self._pending[t.item_id]
        return self._sim.resolve(t.item_id, t.issued, frame, t.scene, reply.visible,
                                 generation=t.generation, available=reply.available)

    def step(self, items, view, *, frame, scene, generation, view_epoch, replies=(), simulate=None):
        """On ValueError discard this sample and keep the complete unfiltered input."""
        items = tuple(items)
        clock = (frame, scene, generation, view_epoch)
        if (not _positive(*clock) or frame <= self._clock[0]
                or any(a < b for a, b in zip(clock, self._clock))):
            raise ValueError("invalid_clock")
        front = baseline(items, view)
        if type(replies) not in (tuple, list):
            raise ValueError("invalid_reply_batch")
        planes = view.planes()
        # Mixed leaves can contain outside boxes. Keep them in A, exclude from tickets.
        eligible = [it for it in front if not it.bounds.contains(view.eye)
                    and all(p.max_corner_distance(it.bounds) >= 0 for p in planes)
                    and view.project(it.bounds)[1] > view.near]
        flags = WebGL2QueryCapabilities(False, False, False, False, False, False)
        budget = assess_capability_and_budget(flags if simulate is None else simulate,
                                               self._cap, len(eligible))
        snapshot = (items, view, clock[1:], simulate)
        reset = snapshot != self._snapshot
        if reset:
            self._sim = AsyncQueryScheduler(self._cap)
            self._pending = {}
        self._clock, self._snapshot = clock, snapshot
        events = [self._resolve(reply, frame) for reply in replies]
        pairs, checks = _screen(eligible, view)
        issued, hints = [], set()
        if budget["usable"]:
            for it in eligible:
                key = it.item_id
                if self._sim.decide_and_schedule(key, frame, scene, generation) == "candidate":
                    hints.add(key)
                elif self._sim.records[key].issued_frame == frame:
                    ticket = Ticket(key, frame, scene, generation, view_epoch)
                    issued.append(ticket)
                    self._pending[key] = ticket
        if len(self._pending) > budget["admitted_queries"]:
            raise RuntimeError("simulation pool overflow")

        states = {k: r.state for k, r in self._sim.records.items()}
        raw = [it.item_id for it in items]
        broad = {it.item_id for it in front}
        bench = [BenchItem(it.item_id, it.item_id in broad, it.bounds.contains(view.eye),
                           states.get(it.item_id, "unknown")) for it in items]
        a = _run_pass_a_frustum(bench)
        b, demand = _run_pass_b_conservative_chc(bench)
        if a - b != hints or b - a:
            raise RuntimeError("simulation state disagreement")
        return dict(draw=raw, frustum_candidates=[it.item_id for it in front],
                    rectangle_pairs=pairs, rectangle_checks=checks, reset=reset,
                    simulation_budget=budget, simulated_issued=issued, replies=events,
                    simulated_pending=len(self._pending), simulated_states=states,
                    hypothetical_omissions=sorted(hints), pass_b_query_demand=demand,
                    physical_queries=0, gpu_ms=None, pixel_truth="WAIT_INPUT",
                    occlusion_evidence="WAIT_INPUT")
