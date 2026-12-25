"""Offline VW307–314 R2 predicates on represented binary64 coordinates only."""

import math
import struct
import sys
from fractions import Fraction
from itertools import combinations

__all__ = ["decode", "query", "polygon"]


class _Invalid(ValueError):
    pass


def _seq(xs, size=None):
    if type(xs) not in (list, tuple) or (size is not None and len(xs) != size):
        raise _Invalid("SHAPE")
    return xs


def _number(v):
    if type(v) is int:
        if abs(v) > sys.float_info.max or int(float(v)) != v:
            raise _Invalid("LOSSY_INTEGER")
        return float(v)
    if type(v) is not float or not math.isfinite(v):
        raise _Invalid("EXPECTED_FINITE_BINARY64")
    return v


def _parts(x):
    # VW308 bit decoding after the public guard. Both signed zeros map to 0.
    bits, = struct.unpack(">Q", struct.pack(">d", x))
    sign = -1 if bits >> 63 else 1
    exponent = (bits >> 52) & 0x7ff
    frac = bits & ((1 << 52) - 1)
    if exponent == 0:
        return (sign * frac, -1074) if frac else (0, 0)
    return sign * ((1 << 52) + frac), exponent - 1075


def _fraction(x):
    m, e = _parts(x)
    return Fraction(m << e) if e >= 0 else Fraction(m, 1 << -e)


def _unknown(error):
    return dict(status="UNKNOWN", sign=None, reason=str(error))


def decode(x):
    """Return x = m * 2**e and its reduced ratio."""
    try:
        v = _number(x)
    except _Invalid as error:
        return _unknown(error)
    m, e = _parts(v)
    q = _fraction(v)
    return dict(status="EXACT", m=m, e=e, numerator=q.numerator, denominator=q.denominator)


def _sign(d):
    return (d > 0) - (d < 0)


def _det(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _interval(a, b):
    # VW309 specialized to two singleton products. No rounded differences
    # from point translation may enter this path.
    if sys.float_info.mant_dig != 53 or math.nextafter(0., 1.) == 0.:
        return None
    x, y = a[0] * b[1], a[1] * b[0]
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    step, inf = math.nextafter, math.inf
    lo = step(step(x, -inf) - step(y, inf), -inf)
    hi = step(step(x, inf) - step(y, -inf), inf)
    if math.isfinite(lo) and math.isfinite(hi) and lo <= hi:
        if lo > 0:
            return 1
        if hi < 0:
            return -1
    return None


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _orient(a, b, c):
    # VW310 translated exact determinant
    return _sign(_det(_sub(a, c), _sub(b, c)))


def _det3(a, b, c):
    return a[0] * _det(b[1:], c[1:]) + b[0] * _det(c[1:], a[1:]) + c[0] * _det(a[1:], b[1:])


def _incircle(a, b, c, d):
    orientation = _orient(a, b, c)
    if not orientation:
        return _degenerate("COLLINEAR_BASE")
    if d in (a, b, c):
        return _degenerate("REPEATED_QUERY")
    # VW312 exact lift after translation to D, normalize CW bases.
    a, b, c = _sub(a, d), _sub(b, d), _sub(c, d)

    def lift(p):
        return p[0] ** 2 + p[1] ** 2

    det = lift(a) * _det(b, c) - lift(b) * _det(a, c) + lift(c) * _det(a, b)
    s = orientation * _sign(det)
    return dict(status={1: "INSIDE", -1: "OUTSIDE", 0: "COCIRCULAR"}[s], sign=s, stage="EXACT")


def _degenerate(reason, **detail):
    return dict(status="DEGENERATE", sign=None, reason=reason, **detail)


_SHAPE = {"det2": (2, 2), "interval_det2": (2, 2), "det3": (3, 3),
          "orient2d": (3, 2), "orient3d": (4, 3), "incircle": (4, 2), "segments": (4, 2)}


def query(op, rows):
    """Validate before evaluation. Only interval_det2 opts into VW309."""
    if type(op) is not str or op not in _SHAPE:
        return _unknown("OPERATION")
    n, dim = _SHAPE[op]
    try:
        pts = [tuple(_number(v) for v in _seq(p, dim)) for p in _seq(rows, n)]
    except _Invalid as error:
        return _unknown(error)
    stage = "EXACT"
    if op == "interval_det2":
        s = _interval(*pts)
        if s is not None:
            return dict(status="SIGNED", sign=s, stage="INTERVAL")
        stage = "EXACT_FALLBACK"
    q = [tuple(map(_fraction, p)) for p in pts]
    if op == "segments":
        if q[0] == q[1] or q[2] == q[3]:
            return _degenerate("ZERO_LENGTH")
        return dict(status=_segments(*q), sign=None, stage=stage)
    if op == "incircle":
        return _incircle(*q)
    if op == "orient2d":
        s = _orient(*q)
    elif op == "orient3d":
        # VW311 sign det(A-D, B-D, C-D)
        s = _sign(_det3(*(_sub(p, q[3]) for p in q[:3])))
    elif op == "det3":
        s = _sign(_det3(*q))
    else:
        s = _sign(_det(*q))
    if s:
        return dict(status="SIGNED", sign=s, stage=stage)
    reason = {"orient2d": "COLLINEAR", "orient3d": "COPLANAR"}.get(op, "SINGULAR")
    if op.startswith("orient") and len(set(q)) < len(q):
        reason = "REPEATED_POINT"
    return dict(status="DEGENERATE", reason=reason, sign=0, stage=stage)


# VW313 on guarded exact points only. Lexicographic order is monotone on a line.
def _segments(a, b, c, d):
    if any(max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i])
           for i in (0, 1)):
        return "DISJOINT"
    u, v = _orient(a, b, c), _orient(a, b, d)
    w, t = _orient(c, d, a), _orient(c, d, b)
    if u * v < 0 and w * t < 0:
        return "PROPER_CROSS"
    if u * v > 0 or w * t > 0:
        return "DISJOINT"
    if u == v == 0 and max(min(a, b), min(c, d)) < min(max(a, b), max(c, d)):
        return "COLLINEAR_OVERLAP"
    return "BOUNDARY_TOUCH"


def _edges(ring):
    return list(zip(ring, ring[1:] + ring[:1]))


def _locate(pt, ring):
    inside = False
    for a, b in _edges(ring):
        s = _orient(a, b, pt)
        if s == 0 and min(a, b) <= pt <= max(a, b):
            return "BOUNDARY"
        if (a[1] > pt[1]) != (b[1] > pt[1]) and (s > 0) == (a[1] < b[1]):
            inside = not inside
    return "INSIDE" if inside else "OUTSIDE"


def _ring(ring, index):
    if len(ring) < 3:
        return _degenerate("SHORT_RING", ring=index)
    if len(set(ring)) != len(ring):
        return _degenerate("REPEATED_VERTEX", ring=index)
    edges = _edges(ring)
    area2 = sum(_det(a, b) for a, b in edges)
    for (i, ab), (j, cd) in combinations(enumerate(edges), 2):
        adjacent = j == i + 1 or (i == 0 and j == len(ring) - 1)
        relation = _segments(*ab, *cd)
        if relation != ("BOUNDARY_TOUCH" if adjacent else "DISJOINT"):
            return _degenerate("SELF_" + relation, ring=index, edges=[i, j])
    if not area2:
        return _degenerate("ZERO_AREA", ring=index)
    return _sign(area2)


def _point(p):
    return tuple(_fraction(_number(v)) for v in _seq(p, 2))


_NO_POINT = object()


def polygon(rings, point=_NO_POINT):
    """Implicitly closed outer ring followed by disjoint strictly interior holes."""
    try:
        if not _seq(rings):
            raise _Invalid("MISSING_OUTER")
        if len(rings) > 32 or sum(len(_seq(r)) for r in rings) > 512:
            raise _Invalid("LIMIT")
        loops = [[_point(v) for v in r] for r in rings]
        pt = None if point is _NO_POINT else _point(point)
    except _Invalid as error:
        return _unknown(error)
    winding = []
    for i, ring in enumerate(loops):
        result = _ring(ring, i)
        if isinstance(result, dict):
            return result
        winding.append(result)
    for (i, a), (j, b) in combinations(enumerate(loops), 2):
        ea, eb = _edges(a), _edges(b)
        if any(_segments(*u, *v) != "DISJOINT" for u in ea for v in eb):
            return _degenerate("RINGS_MEET", rings=[i, j])
        if not i and _locate(b[0], a) != "INSIDE":
            return _degenerate("EXTERIOR_HOLE", ring=j)
        if i and (_locate(b[0], a) == "INSIDE" or _locate(a[0], b) == "INSIDE"):
            return _degenerate("NESTED_HOLES", rings=[i, j])
    status = "VALID"
    if pt is not None:
        status = _locate(pt, loops[0])
        for hole in loops[1:]:
            loc = _locate(pt, hole)
            if loc != "OUTSIDE":
                status = "HOLE_BOUNDARY" if loc == "BOUNDARY" else "IN_HOLE"
                break
    return dict(status=status, winding=winding, sign=None, stage="EXACT")
