"""Adapter registry for the five archived Vector World research tools."""

from __future__ import annotations

from .base import AdapterContext, AdapterResult, ToolAdapter, detect_node_binary
from .chc_adapter import ChcOfflineAdapter
from .depth_light_adapter import VwDepthLightAdapter
from .extrusion_adapter import ExtrusionPrepAdapter
from .facade_period_adapter import FacadeMemberPeriodAdapter
from .numeric_truth_adapter import NumericTruthAdapter

ADAPTER_CLASSES: tuple[type[ToolAdapter], ...] = (
    ExtrusionPrepAdapter,
    ChcOfflineAdapter,
    VwDepthLightAdapter,
    NumericTruthAdapter,
    FacadeMemberPeriodAdapter,
)


def get_default_adapters() -> list[ToolAdapter]:
    return [cls() for cls in ADAPTER_CLASSES]


__all__ = [
    "ADAPTER_CLASSES",
    "AdapterContext",
    "AdapterResult",
    "ChcOfflineAdapter",
    "ExtrusionPrepAdapter",
    "FacadeMemberPeriodAdapter",
    "NumericTruthAdapter",
    "ToolAdapter",
    "VwDepthLightAdapter",
    "detect_node_binary",
    "get_default_adapters",
]
