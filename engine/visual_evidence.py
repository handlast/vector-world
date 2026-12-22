"""Offline entry point for checking trusted player draw exports."""
from typing import Any


def compile_visual_motion(payload: dict[str, Any]) -> dict[str, Any]:
    """Offline draw-pair compiler. Leave the normal observation path unchanged."""
    if __package__:
        from .visual_motion import compile_visual_motion as compile_pair
    else:
        from visual_motion import compile_visual_motion as compile_pair
    return compile_pair(payload)
