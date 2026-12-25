"""VW-192 R3 rectangle filter. No verified depth buffer or material input."""
import math


def can_occluder_cover_target_rect(
    occ_rect: tuple[float, float, float, float],  # (x0, y0, x1, y1) NDC
    occ_max_depth: float,
    tgt_rect: tuple[float, float, float, float],
    tgt_min_depth: float,
) -> tuple[bool, str]:
    """Conservative 2D screen-rect + depth-interval check (necessary condition only)."""
    if (type(occ_rect) is not tuple or len(occ_rect) != 4
            or type(tgt_rect) is not tuple or len(tgt_rect) != 4
            or any(type(v) not in (int, float) or abs(v) > 1e202
                   for v in (*occ_rect, *tgt_rect, occ_max_depth, tgt_min_depth))):
        return False, "invalid_projection"
    if not all(math.isfinite(v) for v in (*occ_rect, *tgt_rect, occ_max_depth, tgt_min_depth)):
        return False, "non_finite_projection"
    if occ_max_depth >= tgt_min_depth:
        return False, "target_not_strictly_behind_occluder"
    ox0, oy0, ox1, oy1 = occ_rect
    tx0, ty0, tx1, ty1 = tgt_rect
    if ox0 >= ox1 or oy0 >= oy1:
        return False, "invalid_or_inverted_occluder_rect"
    if tx0 >= tx1 or ty0 >= ty1:
        return False, "invalid_or_inverted_target_rect"
    if ox0 <= tx0 and oy0 <= ty0 and ox1 >= tx1 and oy1 >= ty1:
        return True, "conservatively_covered_pending_real_depth_buffer"
    return False, "partial_or_no_screen_coverage"
