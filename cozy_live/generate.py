"""Write the Cozy-III-COZ JSBSim files from the current Bootstrap plate.

    python -m cozy_live.generate
"""

from __future__ import annotations

import argparse
from pathlib import Path

import jsbsim

from cozy_live.fdm_xml import render_aircraft_xml
from cozy_live.plate import REPO_ROOT, load_plate
from cozy_live.propeller import render_propeller_xml

AIRCRAFT_DIR = REPO_ROOT / "flightgear" / "Cozy-III-COZ"
ENGINES_DIR = AIRCRAFT_DIR / "Engines"
AIRCRAFT_XML = AIRCRAFT_DIR / "Cozy-III-COZ.xml"
PROPELLER_XML = ENGINES_DIR / "silver_bullet_66x75.xml"
ENGINE_LINK = ENGINES_DIR / "eng_io320.xml"


def stock_engine_xml() -> Path:
    return Path(jsbsim.__file__).resolve().parent / "engine" / "eng_io320.xml"


def ensure_stock_engine_link() -> Path:
    """Keep a local eng_io320.xml next to the propeller.

    A symlink is replaced so edits cannot land in the installed JSBSim package.
    The committed file is the stock JSBSim engine with BSFC changed to match
    the measured 28 L/h cruise. Its header stays the JSBSim header (LGPL-2.1).
    """
    ENGINES_DIR.mkdir(parents=True, exist_ok=True)
    if ENGINE_LINK.is_symlink():
        ENGINE_LINK.unlink()
    if not ENGINE_LINK.exists():
        src = stock_engine_xml()
        if not src.is_file():
            raise FileNotFoundError(f"JSBSim engine file not found at {src}")
        ENGINE_LINK.write_text(src.read_text())
    return ENGINE_LINK


def write_fdm(workbook: Path | None = None) -> CozyWrite:
    plate = load_plate(workbook)
    AIRCRAFT_DIR.mkdir(parents=True, exist_ok=True)
    ENGINES_DIR.mkdir(parents=True, exist_ok=True)
    aircraft = render_aircraft_xml(plate)
    propeller = render_propeller_xml(plate.prop_m, plate.prop_b, plate.prop_diameter_in)
    AIRCRAFT_XML.write_text(aircraft)
    PROPELLER_XML.write_text(propeller)
    ensure_stock_engine_link()
    return CozyWrite(plate=plate, aircraft_xml=AIRCRAFT_XML, propeller_xml=PROPELLER_XML)


class CozyWrite:
    def __init__(self, plate, aircraft_xml: Path, propeller_xml: Path):
        self.plate = plate
        self.aircraft_xml = aircraft_xml
        self.propeller_xml = propeller_xml


def main() -> None:
    parser = argparse.ArgumentParser(description="Regenerate the Cozy III JSBSim FDM from the workbook.")
    parser.add_argument("--workbook", type=Path, default=None)
    args = parser.parse_args()
    written = write_fdm(args.workbook)
    plate = written.plate
    print(f"Wrote {written.aircraft_xml}")
    print(f"Wrote {written.propeller_xml}")
    print(
        f"Plate CD0={plate.cd0:.5f} e={plate.oswald_e:.4f} m={plate.prop_m:.4f} "
        f"b={plate.prop_b:.5f} L/Dmax={plate.ld_max:.2f}"
    )
    print(plate.plate_source)


if __name__ == "__main__":
    main()
