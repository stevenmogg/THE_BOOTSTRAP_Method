"""Fixed-pitch CT(J) and CP(J) for the Silver Bullet 66×75.

Lowry's propeller polar, as implemented in ``composite_parameters``, is

    CT = m · CP + b · J²

with J = V / (n D). That is one relation, not a full map. A fixed-pitch prop
still needs a CP(J) shape. The shape used here is a smooth blend from CP(0)
to the polar's zero-thrust CP at ``J_pitch``:

    CP(J_pitch) = −b · J_pitch² / m    so CT(J_pitch) = 0 on the polar.

``CP0``, ``J_pitch`` and the two scale factors are the tuning knobs. They were
fitted against JSBSim 1.3.3's stock ``eng_io320`` (160 hp, 2700 rpm) so that:

* full-throttle static RPM at sea level is about 2400
* level flight near 2700 RPM at 700 kg, 8511 ft, ISA+6 is about 175 KTAS

Nominal geometric pitch is 75 in on a 66 in diameter, so pitch/D = 1.136 and
the pitch speed at 2700 RPM is 167 KTAS. The flight point (about 173–175 KTAS
at about 2700 RPM) sits at J ≈ 1.19, which is past that geometric pitch speed,
where a prop with zero thrust exactly at pitch/D cannot still be producing the
thrust this drag polar requires. ``J_pitch`` is therefore an effective
zero-thrust advance ratio, coarser than the nameplate 75 in, chosen so the
flight point stays on the thrusting side of the map. The CT–CP pairs themselves
stay on the Bootstrap polar (then multiplied by the scale factors below).

Re-fit with ``python -m cozy_live.tune_prop`` if the plate or the engine file
changes. Do not hand-edit the generated XML; edit these constants and regenerate.
"""

from __future__ import annotations

import math

# Tuning knobs for the blended 8 Dec 2026 plate and eng_io320 BSFC 0.382.
# Fitted on JSBSim 1.3.3.
# CP0 = 0.101 → full-throttle sea-level static RPM 2400.
# J_pitch = 1.85 and CT scale 1.15 → level flight near 2700 RPM is about
# 174 KTAS at the pre-glide cruise (700 kg, 8400 ft PA, OAT 4.4 C).
# The 15% CT scale is extra thrust above the Bootstrap polar CT = m*CP + b*J^2.
# Without it, that same RPM is several knots slower than 173 KTAS.
# The leg-1 177 KTAS point is still about 5 kt fast for this prop; raising
# CT further would push the 8400 ft cruise off 173 KTAS. See the PR notes.
# Re-fit with python -m cozy_live.tune_prop if the plate or the engine changes.
PROP_CP0 = 0.101
PROP_J_PITCH = 1.85
PROP_CP_SCALE = 1.00
PROP_CT_SCALE = 1.15
# Floor on windmill CT. The plate's CD0 already comes from an idle glide, so a
# large negative CT would count propeller drag twice. A small floor keeps the
# idle glide near the plate instead of well below it.
WINDMILL_CT_FLOOR = -0.006

# Nameplate pitch speed, for the file header. Not the tuned zero-thrust J.
NAMEPLATE_PITCH_OVER_DIAMETER = 75.0 / 66.0


def _cp_of_j(j: float, cp0: float, j_pitch: float, m: float, b: float) -> float:
    cp_pitch = max(0.004, -b * j_pitch * j_pitch / m)
    if j_pitch <= 0.0:
        return cp0
    x = j / j_pitch
    if x <= 0.0:
        return cp0
    if x >= 1.0:
        # Past zero thrust, CP stays at the profile-power value (windmilling).
        return cp_pitch
    # Smoothstep: flat derivative at J = 0 and at J = J_pitch.
    s = x * x * (3.0 - 2.0 * x)
    return cp0 + (cp_pitch - cp0) * s


def ct_cp_of_j(j: float, m: float, b: float) -> tuple[float, float]:
    """Return (CT, CP) at advance ratio J, on the scaled Bootstrap polar."""
    cp = _cp_of_j(j, PROP_CP0, PROP_J_PITCH, m, b) * PROP_CP_SCALE
    ct = (m * (cp / PROP_CP_SCALE) + b * j * j) * PROP_CT_SCALE
    # Re-apply CP scale inside the polar: CT = (m*CP_unscaled + b J²)*CT_SCALE,
    # and CP_unscaled = cp/CP_SCALE, so CT = (m*cp/CP_SCALE + b J²)*CT_SCALE.
    # The line above does that. Below J_pitch, CT follows the polar.
    if j > PROP_J_PITCH:
        ct = max(ct, WINDMILL_CT_FLOOR)
    cp = max(cp, 0.002)
    return ct, cp


def polar_residual(j: float, m: float, b: float) -> float:
    """CT − (m·CP + b·J²), before the windmill floor. Zero on the polar."""
    cp_unscaled = _cp_of_j(j, PROP_CP0, PROP_J_PITCH, m, b)
    ct_unscaled = m * cp_unscaled + b * j * j
    ct, cp = ct_cp_of_j(j, m, b)
    # Compare the unscaled polar identity, which the tables obey up to J_pitch
    # when the scale factors are equal. Returned in coefficient units.
    if j > PROP_J_PITCH:
        return ct - (m * cp + b * j * j)  # floor may break the polar here
    expected = ct_unscaled * PROP_CT_SCALE
    return ct - expected


def table_rows(m: float, b: float, j_max: float = 2.4, step: float = 0.1) -> list[tuple[float, float, float]]:
    """Rows of (J, CT, CP) from 0 to j_max inclusive."""
    n = int(round(j_max / step))
    rows = []
    for i in range(n + 1):
        j = round(i * step, 10)
        ct, cp = ct_cp_of_j(j, m, b)
        rows.append((j, ct, cp))
    return rows


def render_propeller_xml(m: float, b: float, diameter_in: float) -> str:
    rows = table_rows(m, b)
    ct_lines = "\n".join(f"        {j:4.2f}  {ct:9.5f}" for j, ct, _cp in rows)
    cp_lines = "\n".join(f"        {j:4.2f}  {cp:9.5f}" for j, _ct, cp in rows)
    # β at 75% radius for a constant-pitch blade: tan β = pitch / (2 π r), r = 0.75 R,
    # so tan β = (pitch/D) / (1.5 π).
    pitch_deg = math.degrees(math.atan(NAMEPLATE_PITCH_OVER_DIAMETER / (1.5 * math.pi)))
    return f"""<?xml version="1.0"?>
<!--
  Silver Bullet 66x75 fixed-pitch propeller for Cozy III VH-COZ.
  Designer Gary Hertzler; current maker Dale Martin. SAE 2 mount.
  Nameplate pitch/diameter = {NAMEPLATE_PITCH_OVER_DIAMETER:.4f} (pitch speed 167 KTAS at 2700 RPM).

  CT and CP obey the Bootstrap propeller polar CT = m*CP + b*J^2
  up to the effective zero-thrust advance ratio J_pitch = {PROP_J_PITCH:.3f}
  (coarser than the nameplate, so the measured ~175 KTAS / ~2700 RPM cruise
  is still a thrusting point). m = {m:.6f}, b = {b:.6f}.
  CP(0) = {PROP_CP0:.4f} before scale. CP scale = {PROP_CP_SCALE:.3f}, CT scale = {PROP_CT_SCALE:.3f}.
  Windmill CT is floored at {WINDMILL_CT_FLOOR:.3f} because the data-plate CD0
  already comes from an idle glide.

  Blade angle below is the nameplate geometric angle at 75% radius. JSBSim
  uses the CT/CP tables for a fixed-pitch prop; the angle is documentation.
  Generated by cozy_live. Do not edit by hand.
-->
<propeller name="Silver Bullet 66x75">
  <ixx unit="SLUG*FT2"> 2.0 </ixx>
  <diameter unit="IN"> {diameter_in:.2f} </diameter>
  <numblades> 2 </numblades>
  <gearratio> 1.0 </gearratio>
  <minpitch unit="DEG"> {pitch_deg:.2f} </minpitch>
  <maxpitch unit="DEG"> {pitch_deg:.2f} </maxpitch>
  <minrpm> 500 </minrpm>
  <maxrpm> 2800 </maxrpm>
  <table name="C_THRUST" type="internal">
    <tableData>
{ct_lines}
    </tableData>
  </table>
  <table name="C_POWER" type="internal">
    <tableData>
{cp_lines}
    </tableData>
  </table>
</propeller>
"""
