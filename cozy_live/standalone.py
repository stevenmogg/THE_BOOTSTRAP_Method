"""Print a validation table from the headless JSBSim model. No FlightGear.

    python -m cozy_live.standalone
"""

from __future__ import annotations

from cozy_live.performance import cruise, glide, static_rpm, zero_thrust_ld_max
from cozy_live.plate import load_plate
from cozy_live.session import CozyModel


def main() -> None:
    plate = load_plate()
    model = CozyModel(plate)
    ld = zero_thrust_ld_max(model)
    glide_row = glide(model, weight_kg=697, altitude_ft=6000, ias_kt=90, mode="zero_thrust")
    static = static_rpm(model)
    point = cruise(model, weight_kg=700, altitude_ft=8511, rpm=2700, isa_dev_c=6)
    print(plate.plate_source)
    print(f"L/Dmax aero {ld['ld']:.2f}  plate {ld['bootstrap_ld_max']:.2f}  prior-plate {ld['prior_plate_ld_max']:.2f}")
    print(f"90 KIAS zero-thrust L/D {glide_row['ld']:.2f}  bootstrap {glide_row['bootstrap_ld']:.2f}")
    print(f"Static RPM {static['rpm']:.0f}  (target {static['target_rpm']:.0f})  thrust {static['thrust_lbf']:.0f} lbf")
    print(
        f"Cruise near 2700 RPM: TAS {point['tas_kt']:.1f} kt  RPM {point['rpm']:.0f}  "
        f"fuel {point['fuel_flow_gph']:.1f} gph  throttle {point['throttle']:.2f}"
    )
    print(f"Bootstrap full-throttle TAS at that weight and density altitude: {point['bootstrap_full_throttle_tas_kt']}")


if __name__ == "__main__":
    main()
