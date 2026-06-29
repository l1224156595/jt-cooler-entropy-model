"""Standalone HX2 heat-exchanger simulation module."""

from .core import (
    CoolPropFluid,
    FluidState,
    HX2ColdInletPressureOperatingPoint,
    HX2Geometry,
    HX2GeometryInputs,
    HX2OperatingPoint,
    HX2SimulationResult,
    REFPROPFluid,
    build_hx2_geometry,
    simulate_hx2,
    simulate_hx2_with_cold_inlet_pressure,
)
from .series import HX2SeriesBoundary, HX2SeriesResult, simulate_hx2_series

__all__ = [
    "CoolPropFluid",
    "FluidState",
    "HX2ColdInletPressureOperatingPoint",
    "HX2Geometry",
    "HX2GeometryInputs",
    "HX2OperatingPoint",
    "HX2SimulationResult",
    "REFPROPFluid",
    "build_hx2_geometry",
    "simulate_hx2",
    "simulate_hx2_with_cold_inlet_pressure",
    "HX2SeriesBoundary",
    "HX2SeriesResult",
    "simulate_hx2_series",
]
