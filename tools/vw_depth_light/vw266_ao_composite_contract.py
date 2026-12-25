"""VW-266: Conservative linear AO composite contract and buffer byte budget."""
from __future__ import annotations


def compose_ao(base_rgb: tuple[float, float, float], ao: float, enabled: bool) -> tuple[float, float, float]:
    """Multiply ambient base RGB by clamped AO when enabled (preserves legacy contract)."""
    if not enabled:
        return base_rgb
    a = max(0.0, min(1.0, ao))
    return tuple(c * a for c in base_rgb)  # type: ignore[return-value]


def compose_linear_lighting(
    ambient_rgb: tuple[float, float, float],
    direct_rgb: tuple[float, float, float],
    emissive_rgb: tuple[float, float, float],
    ao: float,
    enabled: bool = True,
    baked_ao_applied: bool = False,
) -> tuple[float, float, float]:
    """Apply AO ONLY to ambient term, protecting direct and emissive light.

    Prevents double-darkening when baked AO is already applied.
    """
    eff_ao = max(0.0, min(1.0, ao)) if (enabled and not baked_ao_applied) else 1.0
    return (
        ambient_rgb[0] * eff_ao + direct_rgb[0] + emissive_rgb[0],
        ambient_rgb[1] * eff_ao + direct_rgb[1] + emissive_rgb[1],
        ambient_rgb[2] * eff_ao + direct_rgb[2] + emissive_rgb[2],
    )


def estimate_ao_buffer_bytes(width: int, height: int, half_res: bool = True, bytes_per_pixel: int = 2) -> dict:
    """Estimate offscreen AO buffer memory budget (CPU accounting; GPU unmeasured)."""
    if width <= 0 or height <= 0 or bytes_per_pixel <= 0:
        raise ValueError("invalid_dimensions")
    tw = max(1, (width + 1) // 2) if half_res else width
    th = max(1, (height + 1) // 2) if half_res else height
    ao_bytes = tw * th * bytes_per_pixel
    # Ping-pong blur buffer + optional depth hierarchy overhead (4/3 factor)
    total_bytes = ao_bytes * 2 + int(tw * th * 4 * (4.0 / 3.0))
    return {
        "target_w": tw,
        "target_h": th,
        "ao_bytes": ao_bytes,
        "total_bytes": total_bytes,
        "gpu_time_ms": "WAIT_INPUT",
    }
