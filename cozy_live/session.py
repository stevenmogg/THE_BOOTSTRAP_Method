"""JSBSim session for Cozy-III-COZ.

In-air performance points set ``fcs/performance-freeze`` so body-axis forces
are cancelled and true airspeed stays on the initial condition while the
Lycoming and the propeller find a torque balance. FlightGear leaves that
property at zero, so the same file flies normally.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import jsbsim

from cozy_live.assumptions import CL0, DEFAULT_FUEL_LB, EMPTY_WEIGHT_LB
from cozy_live.generate import AIRCRAFT_DIR, ENGINES_DIR, ensure_stock_engine_link
from cozy_live.plate import CozyPlate, load_plate

REPO_PARENT = AIRCRAFT_DIR.parent
KTS_TO_FPS = 1.687809857


def mixture_for_sigma(sigma: float) -> float:
    """Lean-of-peak-rich mixture for the JSBSim piston model. Not a Cozy number."""
    return float(min(0.92, max(0.75, 0.55 + 0.35 * sigma)))


@dataclass
class Point:
    tas_kt: float
    alpha_deg: float
    throttle: float
    rpm: float
    power_hp: float
    thrust_lbf: float
    lift_lbf: float
    drag_lbf: float
    weight_lb: float
    fuel_flow_gph: float
    sigma: float
    temperature_f: float
    elevator_deg: float
    running: bool

    @property
    def axial_lbf(self) -> float:
        """Thrust minus drag along the velocity vector. Positive accelerates."""
        a = math.radians(self.alpha_deg)
        return self.thrust_lbf * math.cos(a) - self.drag_lbf

    @property
    def normal_lbf(self) -> float:
        """Lift plus the thrust component normal to the velocity. Positive up."""
        a = math.radians(self.alpha_deg)
        return self.lift_lbf + self.thrust_lbf * math.sin(a)


class CozyModel:
    def __init__(self, plate: CozyPlate | None = None):
        ensure_stock_engine_link()
        self.plate = plate if plate is not None else load_plate()
        self.fdm = jsbsim.FGFDMExec(None)
        self.fdm.set_debug_level(0)
        self.fdm.set_aircraft_path(str(REPO_PARENT))
        self.fdm.set_engine_path(str(ENGINES_DIR))
        if not self.fdm.load_model("Cozy-III-COZ"):
            raise RuntimeError("JSBSim failed to load Cozy-III-COZ")

    def aero_only(self, *, altitude_ft: float, tas_kt: float, alpha_deg: float, isa_dev_c: float = 0.0) -> tuple[float, float, float]:
        """Lift, drag and dynamic pressure with the engine not driving the state.

        One initial-condition evaluation. Used to check the Bootstrap polar
        without waiting for the piston to start.
        """
        fdm = self.fdm
        self._set_ic(altitude_ft, tas_kt, alpha_deg, isa_dev_c, weight_lb=None, freeze=True)
        fdm.run_ic()
        return (
            float(fdm["forces/fwz-aero-lbs"]),
            float(fdm["forces/fwx-aero-lbs"]),
            float(fdm["aero/qbar-psf"]),
        )

    def settle(
        self,
        *,
        altitude_ft: float,
        tas_kt: float,
        alpha_deg: float,
        throttle: float,
        isa_dev_c: float = 0.0,
        weight_lb: float | None = None,
        seconds: float = 9.0,
        hold_alpha: bool = True,
        ground_static: bool = False,
    ) -> Point:
        """Run the engine to a torque balance at fixed airspeed.

        ``ground_static`` is the brake-held sea-level run. Otherwise speed is
        frozen in the air and, after the engine catches, the canard elevator
        is driven toward ``alpha_deg``.
        """
        fdm = self.fdm
        self._set_ic(
            altitude_ft,
            0.0 if ground_static else tas_kt,
            0.0 if ground_static else alpha_deg,
            isa_dev_c,
            weight_lb,
            freeze=not ground_static,
        )
        if ground_static:
            fdm["ic/h-sl-ft"] = 4.0
            fdm["ic/theta-deg"] = 0.0
        fdm.run_ic()
        dt = fdm.get_delta_t()
        trim = 0.0
        steps = int(seconds / dt)
        for i in range(steps):
            t = i * dt
            rpm = float(fdm["propulsion/engine[0]/engine-rpm"])
            running = float(fdm["propulsion/engine[0]/set-running"])
            fdm["propulsion/starter_cmd"] = 0.0 if (running > 0.5 and rpm > 1100.0) else 1.0
            fdm["propulsion/magneto_cmd"] = 3
            fdm["fcs/performance-freeze"] = 0.0 if ground_static else 1.0
            fdm["fcs/throttle-cmd-norm"] = throttle
            fdm["fcs/throttle-pos-norm"] = throttle
            mix = mixture_for_sigma(self._sigma())
            fdm["fcs/mixture-cmd-norm"] = mix
            fdm["fcs/mixture-pos-norm"] = mix
            fdm["atmosphere/delta-T"] = isa_dev_c * 9.0 / 5.0
            if ground_static:
                fdm["fcs/left-brake-cmd-norm"] = 1.0
                fdm["fcs/right-brake-cmd-norm"] = 1.0
                trim = 0.0
            elif hold_alpha and t > 4.5:
                error = alpha_deg - float(fdm["aero/alpha-deg"])
                q = float(fdm["velocities/q-rad_sec"])
                trim += 0.02 * error - 0.30 * q
                trim = max(-0.8, min(0.8, trim))
            fdm["fcs/pitch-trim-cmd-norm"] = trim
            fdm.run()
        return self._read(throttle)

    def level_flight(
        self,
        *,
        altitude_ft: float,
        tas_kt: float,
        isa_dev_c: float = 0.0,
        weight_lb: float,
        seconds: float = 11.0,
    ) -> Point:
        """One run that seeks lift = weight and thrust = drag at this TAS."""
        fdm = self.fdm
        alpha_cmd = self._alpha_for_weight(tas_kt, altitude_ft, isa_dev_c, weight_lb)
        self._set_ic(altitude_ft, tas_kt, alpha_cmd, isa_dev_c, weight_lb, freeze=True)
        fdm.run_ic()
        dt = fdm.get_delta_t()
        trim = 0.0
        throttle = 0.75
        for i in range(int(seconds / dt)):
            t = i * dt
            rpm = float(fdm["propulsion/engine[0]/engine-rpm"])
            running = float(fdm["propulsion/engine[0]/set-running"])
            fdm["propulsion/starter_cmd"] = 0.0 if (running > 0.5 and rpm > 1100.0) else 1.0
            fdm["propulsion/magneto_cmd"] = 3
            fdm["fcs/performance-freeze"] = 1.0
            fdm["atmosphere/delta-T"] = isa_dev_c * 9.0 / 5.0
            mix = mixture_for_sigma(self._sigma())
            fdm["fcs/mixture-cmd-norm"] = mix
            fdm["fcs/mixture-pos-norm"] = mix
            if t > 5.0 and running > 0.5:
                thrust = float(fdm["propulsion/engine[0]/thrust-lbs"])
                drag = float(fdm["forces/fwx-aero-lbs"])
                weight = float(fdm["inertia/weight-lbs"])
                throttle += 0.00015 * (drag - thrust)
                throttle = max(0.35, min(1.0, throttle))
                qbar = float(fdm["aero/qbar-psf"])
                area = float(fdm["metrics/Sw-sqft"])
                cl = weight / max(qbar * area, 1.0)
                alpha_cmd = (cl - CL0) / self.plate.cl_alpha_per_deg
                alpha_cmd = max(-2.0, min(8.0, alpha_cmd))
                error = alpha_cmd - float(fdm["aero/alpha-deg"])
                q = float(fdm["velocities/q-rad_sec"])
                trim += 0.02 * error - 0.30 * q
                trim = max(-0.8, min(0.8, trim))
            fdm["fcs/throttle-cmd-norm"] = throttle
            fdm["fcs/throttle-pos-norm"] = throttle
            fdm["fcs/pitch-trim-cmd-norm"] = trim
            fdm.run()
        return self._read(throttle)

    def _alpha_for_weight(self, tas_kt, altitude_ft, isa_dev_c, weight_lb) -> float:
        # Rough dynamic pressure from the Bootstrap density ratio. The elevator
        # loop trims the last bit once JSBSim's own density is known.
        from cozy_live.plate import oat_f_from_isa_dev
        from bootstrap_method.atmosphere import sigma_from_pressure_altitude_ft_and_oat_f

        sig = sigma_from_pressure_altitude_ft_and_oat_f(
            altitude_ft, oat_f_from_isa_dev(altitude_ft, isa_dev_c)
        )
        v = tas_kt * KTS_TO_FPS
        q = 0.5 * 0.002377 * sig * v * v
        cl = weight_lb / max(q * self.plate.wing_area_ft2, 1.0)
        alpha = (cl - CL0) / self.plate.cl_alpha_per_deg
        return max(-2.0, min(8.0, alpha))

    def _sigma(self) -> float:
        rho = float(self.fdm["atmosphere/rho-slugs_ft3"])
        return rho / 0.0023769 if rho > 0 else 1.0

    def _set_ic(self, altitude_ft, tas_kt, alpha_deg, isa_dev_c, weight_lb, freeze: bool) -> None:
        fdm = self.fdm
        fdm["fcs/performance-freeze"] = 1.0 if freeze else 0.0
        fdm["ic/h-sl-ft"] = float(altitude_ft)
        fdm["ic/vt-kts"] = max(float(tas_kt), 0.5)
        fdm["ic/alpha-deg"] = float(alpha_deg)
        fdm["ic/theta-deg"] = float(alpha_deg)
        fdm["ic/gamma-deg"] = 0.0
        fdm["ic/beta-deg"] = 0.0
        fdm["ic/phi-deg"] = 0.0
        fdm["ic/psi-deg"] = 0.0
        fdm["atmosphere/delta-T"] = float(isa_dev_c) * 9.0 / 5.0
        fdm["propulsion/magneto_cmd"] = 3
        if weight_lb is not None:
            fuel = min(DEFAULT_FUEL_LB, max(40.0, weight_lb - EMPTY_WEIGHT_LB - 50.0))
            payload = weight_lb - EMPTY_WEIGHT_LB - fuel
            fdm["inertia/pointmass-weight-lbs"] = payload
            fdm["propulsion/tank[0]/contents-lbs"] = fuel

    def _read(self, throttle: float) -> Point:
        fdm = self.fdm
        ff = float(fdm["propulsion/engine[0]/fuel-flow-rate-gph"])
        elev = math.degrees(float(fdm["fcs/elevator-pos-rad"]))
        return Point(
            tas_kt=float(fdm["velocities/vt-fps"]) / KTS_TO_FPS,
            alpha_deg=float(fdm["aero/alpha-deg"]),
            throttle=throttle,
            rpm=float(fdm["propulsion/engine[0]/engine-rpm"]),
            power_hp=float(fdm["propulsion/engine[0]/power-hp"]),
            thrust_lbf=float(fdm["propulsion/engine[0]/thrust-lbs"]),
            lift_lbf=float(fdm["forces/fwz-aero-lbs"]),
            drag_lbf=float(fdm["forces/fwx-aero-lbs"]),
            weight_lb=float(fdm["inertia/weight-lbs"]),
            fuel_flow_gph=ff,
            sigma=self._sigma(),
            temperature_f=float(fdm["atmosphere/T-R"]) - 459.67,
            elevator_deg=elev,
            running=float(fdm["propulsion/engine[0]/set-running"]) > 0.5,
        )
