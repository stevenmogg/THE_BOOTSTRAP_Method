"""Tabular outputs (Part B / Part C) as pandas DataFrames."""

from __future__ import annotations

from typing import Iterable

import pandas as pd

from bootstrap_method.atmosphere import density_altitude_ft_to_sigma, kcas_to_true_airspeed_ft_per_s
from bootstrap_method.composites import composite_parameters
from bootstrap_method.models import BootstrapDataPlate, OperatingPoint
from bootstrap_method.steady_flight import (
    angle_of_climb_from_roc_deg,
    glide_angle_from_ros_deg,
    power_off_sink_fpm,
    roc_fpm,
)
from bootstrap_method.thrust_drag import drag_lbf, thrust_lbf
from bootstrap_method.vspeeds import vspeed_row


def performance_vs_speed(
    bdp: BootstrapDataPlate,
    op: OperatingPoint,
    kcas_grid: Iterable[float],
) -> pd.DataFrame:
    """Part C style table: thrust, drag, climb, glide vs KCAS."""
    c = composite_parameters(bdp, op)
    sigma = density_altitude_ft_to_sigma(op.density_altitude_ft)
    w = op.gross_weight_lbf
    rows = []
    for kcas in kcas_grid:
        v = kcas_to_true_airspeed_ft_per_s(kcas, sigma)
        t = thrust_lbf(c, v)
        d = drag_lbf(c, v)
        roc = roc_fpm(c, v, w)
        aoc = angle_of_climb_from_roc_deg(roc, v)
        ros = power_off_sink_fpm(c, v, w)
        aos = glide_angle_from_ros_deg(ros, v)
        rows.append(
            {
                "KCAS": kcas,
                "thrust_lbf": t,
                "drag_lbf": d,
                "ROC_fpm": roc,
                "AOC_deg": aoc,
                "ROS_fpm": ros,
                "AOS_deg": aos,
            }
        )
    return pd.DataFrame(rows)


def part_b_table(
    bdp: BootstrapDataPlate,
    gross_weight_lbf: float,
    density_altitude_ft_list: Iterable[float],
) -> pd.DataFrame:
    """Part B: one row per density altitude."""
    rows = []
    for h in density_altitude_ft_list:
        op = OperatingPoint(gross_weight_lbf=gross_weight_lbf, density_altitude_ft=float(h))
        r = vspeed_row(bdp, op)
        rows.append(
            {
                "density_altitude_ft": r.density_altitude_ft,
                "VM_kcas": r.vm_kcas,
                "Vm_kcas": r.vmin_kcas,
                "Vx_kcas": r.vx_kcas,
                "AOCmax_deg": r.aocmax_deg,
                "Vy_kcas": r.vy_kcas,
                "ROCmax_fpm": r.rocmax_fpm,
                "Vbg_kcas": r.vbg_kcas,
                "BGA_deg": r.bga_deg,
                "Vmd_kcas": r.vmd_kcas,
                "ROSmin_fpm": r.rosmin_fpm,
            }
        )
    return pd.DataFrame(rows)
