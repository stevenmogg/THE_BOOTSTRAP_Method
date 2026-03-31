from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BootstrapDataPlate:
    """Nine fixed-pitch Bootstrap Data Plate scalars (POH + flight-test derived)."""

    wing_area_s_ft2: float
    wing_span_b_ft: float
    rated_power_hp: float
    rated_engine_speed_rpm: float
    prop_diameter_d_ft: float
    parasite_cd0: float
    oswald_e: float
    prop_polar_slope_m: float
    prop_polar_intercept_b: float
    engine_dropoff_c: float = 0.12

    @property
    def aspect_ratio(self) -> float:
        return self.wing_span_b_ft**2 / self.wing_area_s_ft2

    @property
    def power_ft_lbf_per_s(self) -> float:
        return self.rated_power_hp * 550.0

    @property
    def engine_speed_rps(self) -> float:
        return self.rated_engine_speed_rpm / 60.0


@dataclass(frozen=True)
class OperatingPoint:
    """Weight and density altitude for Parts B & C."""

    gross_weight_lbf: float
    density_altitude_ft: float


@dataclass(frozen=True)
class Composites:
    """Lowry composite parameters at (W, h_ρ); PoLA ch. 7 notation."""

    E: float
    F: float
    G: float
    H: float
    K: float
    Q: float
    R: float
    U: float


@dataclass(frozen=True)
class VSpeedRow:
    """One Part B row (Table 1 style)."""

    density_altitude_ft: float
    vm_kcas: float
    vmin_kcas: float
    vx_kcas: float
    aocmax_deg: float
    vy_kcas: float
    rocmax_fpm: float
    vbg_kcas: float
    bga_deg: float
    vmd_kcas: float
    rosmin_fpm: float


@dataclass(frozen=True)
class SpeedPerformanceRow:
    """Part C row at one KCAS."""

    kcas: float
    thrust_lbf: float
    drag_lbf: float
    roc_fpm: float
    aoc_deg: float
    ros_fpm: float
    aos_deg: float
