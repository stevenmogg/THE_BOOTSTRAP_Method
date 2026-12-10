"""Re-check the propeller tuning knobs against JSBSim.

Edit ``PROP_CP0`` and ``PROP_J_PITCH`` in ``cozy_live/propeller.py``, regenerate
with ``python -m cozy_live.generate``, then run this module. It prints the
sea-level static RPM and one level-flight point at 173 KTAS.

    python -m cozy_live.tune_prop
"""

from __future__ import annotations

from cozy_live.performance import static_rpm
from cozy_live.propeller import PROP_CP0, PROP_J_PITCH
from cozy_live.session import CozyModel


def main() -> None:
    print(f"CP0={PROP_CP0}  J_pitch={PROP_J_PITCH}")
    model = CozyModel()
    static = static_rpm(model)
    point = model.level_flight(altitude_ft=8511, tas_kt=173, isa_dev_c=6, weight_lb=1543.2)
    print(f"static RPM {static['rpm']:.0f}  thrust {static['thrust_lbf']:.0f} lbf  hp {static['power_hp']:.0f}")
    print(
        f"173 KTAS level-seek: RPM {point.rpm:.0f}  throttle {point.throttle:.2f}  "
        f"thrust {point.thrust_lbf:.0f}  drag {point.drag_lbf:.0f}  lift {point.lift_lbf:.0f}"
    )


if __name__ == "__main__":
    main()
