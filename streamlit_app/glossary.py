"""UI glossary for abbreviated variables shown in Streamlit pages."""

from __future__ import annotations

GLOSSARY: dict[str, str] = {
    "S": "Wing reference area in square feet.",
    "B": "Wing span in feet.",
    "P0": "Rated engine power at sea-level standard conditions (horsepower).",
    "N0": "Rated engine speed in RPM.",
    "d": "Propeller diameter in feet.",
    "CD0": "Parasite drag coefficient (zero-lift drag term).",
    "e": "Oswald efficiency factor for induced drag.",
    "m": "Slope of Lowry linearized propeller polar.",
    "b": "Intercept of Lowry linearized propeller polar.",
    "AR": "Wing aspect ratio, B^2/S.",
    "KIAS": "Indicated airspeed in knots.",
    "KCAS": "Calibrated airspeed in knots.",
    "Vx_kcas": "Best angle-of-climb speed in KCAS.",
    "Vy_kcas": "Best rate-of-climb speed in KCAS.",
    "Vbg_kcas": "Best-glide speed in KCAS.",
    "VM_kcas": "Minimum-power-required speed in KCAS (sheet VM).",
    "Vm_kcas": "Minimum-drag speed in KCAS (sheet Vmd).",
    "Vmd_kcas": "Minimum-drag speed in KCAS.",
    "AOCmax_deg": "Maximum angle of climb (degrees).",
    "ROCmax_fpm": "Maximum rate of climb in feet per minute.",
    "BGA_deg": "Best-glide angle (degrees, positive down in sheet convention).",
    "ROSmin_fpm": "Minimum sink rate in feet per minute.",
    "density_altitude_ft": "Density altitude in feet.",
    "thrust_lbf": "Propeller thrust in pounds-force.",
    "drag_lbf": "Aerodynamic drag in pounds-force.",
    "ROC_fpm": "Rate of climb in feet per minute.",
    "AOC_deg": "Angle of climb in degrees.",
    "ROS_fpm": "Rate of sink in feet per minute.",
    "AOS_deg": "Angle of sink in degrees.",
    "rho0": "Sea-level air density in slug/ft^3.",
    "sigma": "Density ratio rho/rho0.",
}


def tip(key: str, fallback: str = "") -> str:
    """Return short tooltip text for an abbreviation key."""
    return GLOSSARY.get(key, fallback)

