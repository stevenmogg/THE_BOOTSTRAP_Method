"""Physical constants aligned with bootstp1.xls (see cells P5–P9 on the spreadsheet)."""

# bootstp1 cell P5: knot/(ft/sec) = 0.5924838 → ft/s per knot at the reference used in the sheet.
# True airspeed: V_fps = KCAS * KNOTS_TO_FPS / sqrt(σ).
KNOTS_TO_FPS: float = 1.0 / 0.5924838

RHO0_SLUG_FT3: float = 0.002377
ENGINE_DROPOFF_C: float = 0.12

# ISA troposphere (SI) for density ratio vs density altitude — matches bootstp1 ~1e-5 relative.
T0_ISA_K: float = 288.15
Lapse_ISA_K_PER_M: float = 0.0065
Exponent_density_ratio: float = 4.255876  # rho/rho0 = (T/T0)^Exponent_density_ratio in troposphere
