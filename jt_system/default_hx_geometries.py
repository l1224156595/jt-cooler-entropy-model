from __future__ import annotations

from dataclasses import dataclass

from hx2_simulation import HX2Geometry, HX2GeometryInputs, build_hx2_geometry


@dataclass(frozen=True)
class JTHeatExchangerGeometrySet:
    hx1: HX2Geometry
    hx2: HX2Geometry
    hx3: HX2Geometry


def hx_geometry_inputs_from_actual_length(axial_length_m: float) -> HX2GeometryInputs:
    """Return the current actual hardware geometry with a chosen axial length.

    HX1/HX2/HX3 currently share the same radial construction and fin geometry.
    The only confirmed difference is axial length:

    HX1 = 877 mm, HX2 = 510 mm, HX3 = 600 mm.
    """

    return HX2GeometryInputs(
        fin_density_per_m=215.0,
        fin_envelope_diameter_m=14.0e-3,
        helix_center_radius_m=39.5e-3,
        axial_length_m=axial_length_m,
        tube_id_m=5.35e-3,
        tube_od_m=6.35e-3,
        fin_thickness_m=0.5e-3,
        mandrel_wall_m=3.0e-3,
        shell_wall_m=2.5e-3,
        radial_clearance_m=0.5e-3,
        shell_id_cap_m=148.0e-3,
        pitch_extra_m=1.0e-3,
        shell_side_heat_enhancement_factor=1.2,
        wall_thermal_conductivity_w_m_k=450.0,
        cold_pressure_length_factor=1.0,
    )


def default_hx1_geometry() -> HX2Geometry:
    return build_hx2_geometry(hx_geometry_inputs_from_actual_length(877.0e-3))


def default_hx2_geometry() -> HX2Geometry:
    return build_hx2_geometry(hx_geometry_inputs_from_actual_length(510.0e-3))


def default_hx3_geometry() -> HX2Geometry:
    return build_hx2_geometry(hx_geometry_inputs_from_actual_length(600.0e-3))


def default_jt_hx_geometries() -> JTHeatExchangerGeometrySet:
    return JTHeatExchangerGeometrySet(
        hx1=default_hx1_geometry(),
        hx2=default_hx2_geometry(),
        hx3=default_hx3_geometry(),
    )
