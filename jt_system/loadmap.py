from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator, RegularGridInterpolator


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOADMAP_CSV = ROOT / "data" / "precooler_loadmap_digitized.csv"


@dataclass(frozen=True)
class PulseTubeLoadMap:
    """Two-stage pulse-tube precooler load map.

    q1_w: first-stage heat load, W.
    q2_w: second-stage heat load, W.
    t1_k: first-stage cold-head temperature, K.
    t2_k: second-stage cold-head temperature, K.

    The direct interpolation direction is loads -> temperatures.
    The inverse interpolation direction is temperatures -> loads and is built
    from the digitized scattered points.
    """

    q1_axis_w: np.ndarray
    q2_axis_w: np.ndarray
    t1_grid_k: np.ndarray
    t2_grid_k: np.ndarray

    @classmethod
    def from_csv(cls, path: str | Path = DEFAULT_LOADMAP_CSV) -> "PulseTubeLoadMap":
        data = np.genfromtxt(path, delimiter=",", names=True)
        q1_axis = np.unique(data["q1_w"]).astype(float)
        q2_axis = np.unique(data["q2_w"]).astype(float)
        t1_grid = np.empty((len(q2_axis), len(q1_axis)), dtype=float)
        t2_grid = np.empty_like(t1_grid)
        for row in data:
            i = int(np.where(q2_axis == float(row["q2_w"]))[0][0])
            j = int(np.where(q1_axis == float(row["q1_w"]))[0][0])
            t1_grid[i, j] = float(row["t1_k"])
            t2_grid[i, j] = float(row["t2_k"])
        return cls(
            q1_axis_w=q1_axis,
            q2_axis_w=q2_axis,
            t1_grid_k=t1_grid,
            t2_grid_k=t2_grid,
        )

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "_t1_from_loads",
            RegularGridInterpolator(
                (self.q2_axis_w, self.q1_axis_w),
                self.t1_grid_k,
                bounds_error=True,
            ),
        )
        object.__setattr__(
            self,
            "_t2_from_loads",
            RegularGridInterpolator(
                (self.q2_axis_w, self.q1_axis_w),
                self.t2_grid_k,
                bounds_error=True,
            ),
        )
        q1_mesh, q2_mesh = np.meshgrid(self.q1_axis_w, self.q2_axis_w)
        points_t = np.column_stack([self.t1_grid_k.ravel(), self.t2_grid_k.ravel()])
        q1_values = q1_mesh.ravel()
        q2_values = q2_mesh.ravel()
        object.__setattr__(self, "_q1_from_t", LinearNDInterpolator(points_t, q1_values))
        object.__setattr__(self, "_q2_from_t", LinearNDInterpolator(points_t, q2_values))
        object.__setattr__(self, "_q1_nearest_from_t", NearestNDInterpolator(points_t, q1_values))
        object.__setattr__(self, "_q2_nearest_from_t", NearestNDInterpolator(points_t, q2_values))

    @property
    def q1_min_w(self) -> float:
        return float(self.q1_axis_w.min())

    @property
    def q1_max_w(self) -> float:
        return float(self.q1_axis_w.max())

    @property
    def q2_min_w(self) -> float:
        return float(self.q2_axis_w.min())

    @property
    def q2_max_w(self) -> float:
        return float(self.q2_axis_w.max())

    def temperatures_from_loads(self, q1_w: float, q2_w: float) -> tuple[float, float]:
        """Return (T1, T2) for first- and second-stage loads."""

        point = np.array([[float(q2_w), float(q1_w)]], dtype=float)
        t1 = float(self._t1_from_loads(point)[0])
        t2 = float(self._t2_from_loads(point)[0])
        return t1, t2

    def loads_from_temperatures(
        self,
        t1_k: float,
        t2_k: float,
        *,
        nearest_if_outside: bool = False,
    ) -> tuple[float, float]:
        """Return (Q1, Q2) for cold-head temperatures.

        Linear interpolation is used inside the convex hull of digitized
        load-map points. Outside the hull, set nearest_if_outside=True to
        return the nearest digitized point instead of raising ValueError.
        """

        point = np.array([[float(t1_k), float(t2_k)]], dtype=float)
        q1 = float(self._q1_from_t(point)[0])
        q2 = float(self._q2_from_t(point)[0])
        if np.isnan(q1) or np.isnan(q2):
            if not nearest_if_outside:
                raise ValueError(
                    "Temperature point is outside the digitized load-map hull. "
                    "Use nearest_if_outside=True only for rough extrapolation."
                )
            q1 = float(self._q1_nearest_from_t(point)[0])
            q2 = float(self._q2_nearest_from_t(point)[0])
        return q1, q2


def default_precooler_loadmap() -> PulseTubeLoadMap:
    return PulseTubeLoadMap.from_csv(DEFAULT_LOADMAP_CSV)
