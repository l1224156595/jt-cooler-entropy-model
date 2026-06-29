from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from math import nan

try:
    from ctREFPROP.ctREFPROP import REFPROPFunctionLibrary
except ImportError:  # pragma: no cover
    REFPROPFunctionLibrary = None


_FLUID_FILES = {
    "HE": "HELIUM.FLD",
    "HELIUM": "HELIUM.FLD",
    "ARGON": "ARGON.FLD",
    "AR": "ARGON.FLD",
}


@dataclass(frozen=True)
class RefpropState:
    temperature_k: float
    pressure_pa: float
    density_kg_m3: float
    cp_j_kg_k: float
    viscosity_pa_s: float
    conductivity_w_m_k: float
    prandtl: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float
    quality: float | None


def _fluid_file(fluid: str) -> str:
    key = fluid.strip().upper()
    return _FLUID_FILES.get(key, f"{key}.FLD")


@lru_cache(maxsize=8)
def get_refprop(fluid: str = "Helium") -> "RefpropFluid":
    return RefpropFluid(fluid)


class RefpropFluid:
    """REFPROP 9-compatible pure-fluid wrapper using SI mass units."""

    def __init__(self, fluid: str = "Helium", root: str | None = None) -> None:
        if REFPROPFunctionLibrary is None:
            raise RuntimeError("ctREFPROP is required to use REFPROP properties.")
        self.fluid = fluid
        self.root = root or os.environ.get("RPPREFIX") or os.environ.get("REFPROP_PATH")
        if not self.root:
            raise RuntimeError("Set RPPREFIX or REFPROP_PATH to the REFPROP directory.")
        self._rp = REFPROPFunctionLibrary(self.root)
        self._rp.SETPATHdll(self.root)
        setup = self._rp.SETUPdll(1, _fluid_file(fluid), "HMX.BNC", "DEF")
        if setup.ierr != 0:
            raise RuntimeError(f"REFPROP SETUP failed for {fluid}: {setup.herr}")
        self.z = [1.0]
        self.molar_mass_g_mol = float(self._rp.WMOLdll(self.z))
        self._cache_tp: dict[tuple[float, float], RefpropState] = {}
        self._cache_ph: dict[tuple[float, float], RefpropState] = {}

    def _mass_h_to_molar(self, h_j_kg: float) -> float:
        return float(h_j_kg) * self.molar_mass_g_mol / 1000.0

    def _molar_h_to_mass(self, h_j_mol: float) -> float:
        return float(h_j_mol) * 1000.0 / self.molar_mass_g_mol

    def _molar_s_to_mass(self, s_j_mol_k: float) -> float:
        return float(s_j_mol_k) * 1000.0 / self.molar_mass_g_mol

    def _molar_cp_to_mass(self, cp_j_mol_k: float) -> float:
        return float(cp_j_mol_k) * 1000.0 / self.molar_mass_g_mol

    def _state_from_flash(
        self,
        flash,
        pressure_pa: float,
        temperature_k: float,
        enthalpy_j_mol: float | None = None,
        use_transport: bool = True,
        quality_override: float | None = None,
    ) -> RefpropState:
        if flash.ierr != 0:
            raise RuntimeError(f"REFPROP flash failed: {flash.herr}")
        raw_quality = quality_override if quality_override is not None else getattr(flash, "q", None)
        quality = (
            float(raw_quality)
            if raw_quality is not None and -0.5 <= float(raw_quality) <= 1.5
            else None
        )
        rho = float(flash.D) * self.molar_mass_g_mol
        cp = self._molar_cp_to_mass(flash.Cp) if float(flash.Cp) > -1.0e6 else nan
        mu = nan
        conductivity = nan
        pr = nan
        if use_transport:
            transport = self._rp.TRNPRPdll(temperature_k, flash.D, self.z)
            if transport.ierr != 0:
                raise RuntimeError(f"REFPROP transport failed: {transport.herr}")
            mu = float(transport.eta) * 1.0e-6
            conductivity = float(transport.tcx)
            pr = cp * mu / conductivity
        return RefpropState(
            temperature_k=float(temperature_k),
            pressure_pa=float(pressure_pa),
            density_kg_m3=rho,
            cp_j_kg_k=cp,
            viscosity_pa_s=mu,
            conductivity_w_m_k=conductivity,
            prandtl=pr,
            enthalpy_j_kg=self._molar_h_to_mass(
                flash.h if enthalpy_j_mol is None else enthalpy_j_mol
            ),
            entropy_j_kg_k=self._molar_s_to_mass(flash.s),
            quality=quality,
        )

    def state_tp(self, temperature_k: float, pressure_pa: float) -> RefpropState:
        t = round(max(float(temperature_k), 2.2), 4)
        p_pa = round(max(float(pressure_pa), 1.0), 3)
        key = (t, p_pa)
        cached = self._cache_tp.get(key)
        if cached is not None:
            return cached
        flash = self._rp.TPFLSHdll(t, p_pa / 1000.0, self.z)
        state = self._state_from_flash(flash, p_pa, t)
        self._cache_tp[key] = state
        return state

    def state_ph(self, pressure_pa: float, enthalpy_j_kg: float) -> RefpropState:
        p_pa = round(max(float(pressure_pa), 1.0), 3)
        h = round(float(enthalpy_j_kg), 6)
        key = (p_pa, h)
        cached = self._cache_ph.get(key)
        if cached is not None:
            return cached
        h_molar = self._mass_h_to_molar(h)
        flash = self._rp.PHFLSHdll(p_pa / 1000.0, h_molar, self.z)
        state = self._state_from_flash(flash, p_pa, flash.T, enthalpy_j_mol=h_molar)
        self._cache_ph[key] = state
        return state

    def state_tq(self, temperature_k: float, quality: float) -> RefpropState:
        q = float(quality)
        if not 0.0 <= q <= 1.0:
            raise ValueError("Quality must be between 0 and 1.")
        t = round(max(float(temperature_k), 2.2), 4)
        flash = self._rp.TQFLSHdll(t, q, self.z, 1)
        return self._state_from_flash(
            flash,
            float(flash.P) * 1000.0,
            t,
            use_transport=(q <= 0.0 or q >= 1.0),
            quality_override=q,
        )

    def state_pq(self, pressure_pa: float, quality: float) -> RefpropState:
        q = float(quality)
        if not 0.0 <= q <= 1.0:
            raise ValueError("Quality must be between 0 and 1.")
        p_pa = round(max(float(pressure_pa), 1.0), 3)
        flash = self._rp.PQFLSHdll(p_pa / 1000.0, q, self.z, 1)
        return self._state_from_flash(
            flash,
            p_pa,
            float(flash.T),
            use_transport=(q <= 0.0 or q >= 1.0),
            quality_override=q,
        )

    def pressure_for_temperature_enthalpy(
        self,
        temperature_k: float,
        enthalpy_j_kg: float,
        *,
        pressure_min_pa: float = 1.0e3,
        pressure_max_pa: float = 5.0e6,
        samples: int = 240,
        tolerance_h_j_kg: float = 1.0e-5,
    ) -> float:
        """Return pressure for a target temperature and mass enthalpy."""

        import numpy as np

        target_h = float(enthalpy_j_kg)
        t = float(temperature_k)

        try:
            psat_l = self._rp.TQFLSHdll(t, 0.0, self.z, 1)
            psat_v = self._rp.TQFLSHdll(t, 1.0, self.z, 1)
            if psat_l.ierr == 0 and psat_v.ierr == 0:
                h_l = self._molar_h_to_mass(psat_l.h)
                h_v = self._molar_h_to_mass(psat_v.h)
                if min(h_l, h_v) <= target_h <= max(h_l, h_v):
                    return float(psat_l.P) * 1000.0
        except Exception:
            pass

        pressures = np.geomspace(pressure_min_pa, pressure_max_pa, samples)
        values: list[tuple[float, float]] = []
        for pressure in pressures:
            try:
                state = self.state_tp(t, float(pressure))
            except Exception:
                continue
            values.append((float(pressure), state.enthalpy_j_kg - target_h))

        if not values:
            raise ValueError("REFPROP could not evaluate the target temperature range.")

        best_p, best_f = min(values, key=lambda item: abs(item[1]))
        if abs(best_f) <= tolerance_h_j_kg:
            return best_p

        for (p0, f0), (p1, f1) in zip(values[:-1], values[1:]):
            if f0 == 0.0:
                return p0
            if f0 * f1 > 0.0:
                continue
            lo, hi = p0, p1
            flo = f0
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                fmid = self.state_tp(t, mid).enthalpy_j_kg - target_h
                if abs(fmid) <= tolerance_h_j_kg:
                    return mid
                if flo * fmid <= 0.0:
                    hi = mid
                else:
                    lo = mid
                    flo = fmid
            return 0.5 * (lo + hi)

        raise ValueError(
            "No REFPROP pressure solution was found for "
            f"T={temperature_k:.6g} K and h={enthalpy_j_kg:.6g} J/kg. "
            f"Closest sample was P={best_p:.6g} Pa with dh={best_f:.6g} J/kg."
        )
