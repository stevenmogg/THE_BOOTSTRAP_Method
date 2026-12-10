"""Values the Bootstrap data plate does not determine.

Every quantity in this module is an assumption. Each one is repeated in the
generated JSBSim file header. None of them are flight-test results from the
workbook.

Published Cozy III Pilot's Operating Handbook figures (plans POH, about 1986;
the workbook's 95.6 ft² is that POH's total area) are used only to place the
masses, the canard, and the gear. They are not a second drag polar.
"""

from __future__ import annotations

# --- POH geometry the workbook does not repeat (placement only) ---
# Wing span in the workbook is 313/12 ft = 26.083 ft, the POH's 26.1 ft.
# Total area in the workbook is 95.6 ft² = main wing 81.9 + canard 13.6.
POH_LENGTH_FT = 16.8
POH_CANARD_SPAN_FT = 12.5
POH_CANARD_AREA_FT2 = 13.6
POH_MAIN_WING_AREA_FT2 = 81.9
POH_HEIGHT_FT = 7.9
POH_CG_FORWARD_IN = 97.0
POH_CG_AFT_IN = 102.0
POH_FUEL_FS_IN = 104.5
POH_FUEL_USGAL = 52.0
AVGAS_LB_PER_GAL = 6.0

# Empty weight is EMPTY_WEIGHT_KG (Steven Mogg, 11 Dec 2026), converted to
# pounds at the bottom of this file. The prototype POH figure is about 900 lb.
# The 8 Dec 2026 plate flight was about 697 kg. Steady performance uses the
# requested total weight; empty weight is the mass baseline plus a payload.

# Mid-range of the POH c.g. limits. The payload sits on this station so weight
# changes do not move the c.g. Real loading does move it; that shift is not
# in the workbook.
CG_FS_IN = 0.5 * (POH_CG_FORWARD_IN + POH_CG_AFT_IN)  # 99.5 in

# Section lift slope assumed when turning aspect ratio into CLα.
# Prandtl lifting line, a0 = 2π per radian. Not a wind-tunnel measurement.
SECTION_LIFT_SLOPE_PER_RAD = 6.283185307179586

# CL at zero geometric alpha. Sets the rigged incidence. Not identified.
CL0 = 0.20
# Canard-limited aircraft CLmax. The canard is meant to stall first.
# Not in the data plate. Conservative for a light canard (many published
# estimates sit near 1.3–1.5).
CL_MAX = 1.30
# Static margin as a fraction of the reference chord S/b. Sign is stable.
STATIC_MARGIN_FRACTION = 0.10

# Control-surface limits, degrees, trailing-edge down positive (JSBSim).
# Canard elevator: stick aft drives trailing edge down, which raises the nose.
ELEVATOR_MIN_DEG = -15.0
ELEVATOR_MAX_DEG = 20.0
AILERON_LIMIT_DEG = 20.0
RUDDER_LIMIT_DEG = 20.0

# Per-radian stability and control derivatives about the c.g.
# Signs are the stable canard/winglet set. Magnitudes are modest so the
# model is flyable. They are not derived from the Bootstrap plate.
# Cm_de is positive: on a canard, trailing-edge down increases forward lift
# and pitches the nose up. (A conventional tail has the opposite sign.)
CM_DE_PER_RAD = 0.35
CL_DE_PER_RAD = 0.15
CM_Q_PER_RAD = -12.0
CL_BETA_PER_RAD = -0.10
CL_P_PER_RAD = -0.45
CL_R_PER_RAD = 0.05
CL_DA_PER_RAD = 0.18
CL_DR_PER_RAD = 0.015
CY_BETA_PER_RAD = -0.40
CN_BETA_PER_RAD = 0.08
CN_P_PER_RAD = -0.03
CN_R_PER_RAD = -0.12
CN_DA_PER_RAD = -0.02
CN_DR_PER_RAD = 0.08

# Inertias of the empty aeroplane about the c.g., slug·ft².
# Radius-of-gyration guesses, not a swing test:
#   k_roll ≈ 0.22·span, k_pitch ≈ 0.28·length, k_yaw ≈ 0.25·span.
IXX_SLUG_FT2 = 900.0
IYY_SLUG_FT2 = 800.0
IZZ_SLUG_FT2 = 1500.0

# Steven Mogg, 11 Dec 2026. Not the prototype POH figure of about 900 lb.
EMPTY_WEIGHT_KG = 494.0

# Silver Bullet blade count was not stated. Hertzler cruise props of this
# size are two-blade; treat two blades as an assumption.
PROP_BLADE_COUNT = 2
# Propeller rotational inertia. Affects spool-up, not the steady RPM.
PROP_IXX_SLUG_FT2 = 2.0
# Same rotation sense as the stock JSBSim IO-320 tractor (c172). Torque
# direction only; steady performance does not depend on it.
PROP_SENSE = -1
PROP_P_FACTOR = 5.0

# Gear geometry, inches, structural frame (X aft, Z up). Not in the workbook.
# The Bootstrap polar is the clean sawtooth (gear up). Gear drag is NOT added;
# the contacts exist so the aeroplane can sit on the ground.
NOSE_GEAR_FS_IN = 40.0
MAIN_GEAR_FS_IN = 115.0
MAIN_GEAR_HALF_TRACK_IN = 36.0
GEAR_Z_IN = -8.0
CG_Z_IN = 36.0
# Front-seat eyepoint. The Long-EZ 3D model has its own origin, so this
# eyepoint will not line up with that mesh until someone measures it.
EYEPOINT_FS_IN = 70.0
EYEPOINT_Z_IN = 48.0
# Pusher propeller at the tail.
PROP_FS_IN = 190.0

# Default fuel load used when building the mass (the service then trims the
# payload point-mass to the requested weight).
DEFAULT_FUEL_LB = 120.0

# Prior plate quoted alongside the workbook, not stored as cells.
# CD0 0.023, e 0.81, A 7.12, S 95.6 ft² → L/Dmax about 14.0 at CL 0.6455.
PRIOR_CD0 = 0.023
PRIOR_E = 0.81
PRIOR_ASPECT_RATIO = 7.12
PRIOR_WING_AREA_FT2 = 95.6

# Figures described as "identified in the workbook" that are not stored as
# Part_A_summary cells and are not what the sawtooth-grid reduction returns.
# Kept so the validation report can show them beside the plate actually used.
RECALLED_CD0 = 0.0248
RECALLED_E = 0.69
RECALLED_M = 1.21
RECALLED_B = -0.0222

# Owner-confirmed propeller and flight points (Steven Mogg; same figures as
# open PR #1). Diameter on main's workbook is still 66.5 in (`=5*12+6.5`);
# the model uses 66 in.
OWNER_PROP_DIAMETER_IN = 66.0
OWNER_PROP_PITCH_IN = 75.0
OWNER_STATIC_RPM = 2400.0
OWNER_CRUISE_RPM = 2700.0
OWNER_CRUISE_KTAS_ABOUT = 175.0
# 8 Dec 2026 flight: about 173 KTAS at 8,511 ft, ISA+6, about 700 kg.
FLIGHT_CRUISE_KTAS = 173.0
FLIGHT_CRUISE_ALT_FT = 8511.0
FLIGHT_CRUISE_ISA_DEV_C = 6.0
FLIGHT_CRUISE_WEIGHT_KG = 700.0
FLIGHT_GLIDE_WEIGHT_KG = 697.0
FLIGHT_TAKEOFF_WEIGHT_KG = 741.0
FLIGHT_IDLE_IAS_KT = 90.0
FLIGHT_IDLE_RPM = 1100.0
FLIGHT_IDLE_LD_LOW = 13.2
FLIGHT_IDLE_LD_HIGH = 13.5

LB_PER_KG = 2.2046226218
EMPTY_WEIGHT_LB = EMPTY_WEIGHT_KG * LB_PER_KG

# Blended VH-COZ plate, 8 Dec 2026. Scalars are read from
# cozy_live/data/coz_vhcoz_blended_plate_2026-12-08.json, which is the file
# bootstrap_method/data/coz_vhcoz_blended_plate_2026-12-08.json on branch
# cursor/coz-blended-plate-8a1d (PR #2), plate_id Blended_plate_2026-12-08.
# Do not retype CD0, e, m, b, L/Dmax or Vbg here.
BLENDED_PLATE_JSON = "cozy_live/data/coz_vhcoz_blended_plate_2026-12-08.json"
BLENDED_PLATE_SOURCE_BRANCH = "cursor/coz-blended-plate-8a1d"
BLENDED_PLATE_ID = "Blended_plate_2026-12-08"

# Flight points recorded on that plate (assumptions text and metrics[].actual).
# High cruise: 700 kg, pressure altitude 8400 ft, OAT 4.4 C (ISA+6), GPS 8511 ft,
# density altitude about 9107 ft inside the stated 9100–9400 ft band, about 2700 RPM.
# Leg 1: 730 kg, density altitude 7500 ft (centre of 7350–7650), mean GPS 6425 ft,
# OAT 11.5 C, 177 kt ± 3. Idle glide L/D 13.4. Cruise fuel 28 L/h. Idle fuel 6 L/h
# at about 1100 RPM is measured; the piston model has one BSFC and does not
# have a separate idle fuel flow.
CRUISE_HIGH_PA_FT = 8400.0
CRUISE_HIGH_OAT_C = 4.4
CRUISE_HIGH_GPS_FT = 8511.0
CRUISE_HIGH_WEIGHT_KG = 700.0
LEG1_WEIGHT_KG = 730.0
LEG1_DA_FT = 7500.0
LEG1_GPS_ALT_FT = (6493.0 + 6385.0 + 6398.0) / 3.0
LEG1_OAT_C = 11.5
AVGAS_KG_PER_L = 0.72
