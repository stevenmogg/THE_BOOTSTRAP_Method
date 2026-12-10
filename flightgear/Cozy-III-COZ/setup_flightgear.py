"""Install Cozy-III-COZ for FlightGear without committing the GPL Long-EZ model.

FlightGear's Long-EZ (Aircraft/Long-EZ, Emmanuel Baranger, GPL v2) supplies the
3D model. This repository has no licence file. The Long-EZ meshes and textures
are downloaded into the destination folder at install time and are not committed.

The destination layout is::

    <dest>/Cozy-III-COZ/     JSBSim FDM, propeller, -set.xml
    <dest>/Long-EZ/          downloaded visuals (GPL v2)

Then, on macOS with FlightGear 2024.1.x::

    /Applications/FlightGear.app/Contents/MacOS/fgfs \\
        --fg-aircraft=<dest> \\
        --aircraft=Cozy-III-COZ

Or add ``<dest>`` as an additional aircraft folder in the FlightGear launcher.

Preferred download is FGAddon branch ``release-2024.1`` via ``svn``. If svn is
not installed, the script falls back to the FGMEMBERS git mirror of the same
aircraft (also GPL v2, Emmanuel Baranger).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

import jsbsim

REPO = Path(__file__).resolve().parents[2]
SRC = Path(__file__).resolve().parent
FGADDON = "https://svn.code.sf.net/p/flightgear/fgaddon/branches/release-2024.1/Aircraft/Long-EZ"
FGMEMBERS = "https://github.com/FGMEMBERS/Long-EZ.git"
JSBSIM_ENGINE_URL = "https://raw.githubusercontent.com/JSBSim-Team/jsbsim/v1.3.3/engine/eng_io320.xml"

SET_XML = """<?xml version="1.0" encoding="UTF-8"?>
<PropertyList>
  <sim>
    <description>Cozy III VH-COZ (Chase) — JSBSim FDM, Long-EZ visuals</description>
    <author>Steven Mogg (aircraft). FDM generated from THE_BOOTSTRAP_Method Bootstrap plate. 3D model: Emmanuel Baranger, GPL v2, loaded from Aircraft/Long-EZ and not relicensed.</author>
    <status>early-production</status>
    <flight-model>jsb</flight-model>
    <aero>Cozy-III-COZ</aero>
    <model>
      <path>Aircraft/Long-EZ/Models/long-ez.xml</path>
    </model>
    <rating>
      <FDM type="int">2</FDM>
      <systems type="int">1</systems>
      <cockpit type="int">1</cockpit>
      <model type="int">3</model>
    </rating>
    <tags>
      <tag>canard</tag>
      <tag>experimental</tag>
      <tag>single-engine</tag>
      <tag>piston</tag>
      <tag>fixed-pitch</tag>
    </tags>
  </sim>
  <controls>
    <engines>
      <engine n="0">
        <magnetos>3</magnetos>
        <mixture>0.85</mixture>
      </engine>
    </engines>
  </controls>
</PropertyList>
"""


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, cwd=cwd, check=True)


def download_long_ez(dest_long_ez: Path) -> None:
    if (dest_long_ez / "Models").is_dir():
        print(f"Long-EZ already present at {dest_long_ez}")
        return
    dest_long_ez.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("svn"):
        print(f"svn export {FGADDON}")
        _run(["svn", "export", "--force", FGADDON, str(dest_long_ez)])
        return
    print("svn not found; cloning the FGMEMBERS Long-EZ mirror (GPL v2).")
    tmp = dest_long_ez.parent / "_Long-EZ.git"
    if tmp.exists():
        shutil.rmtree(tmp)
    _run(["git", "clone", "--depth", "1", FGMEMBERS, str(tmp)])
    if dest_long_ez.exists():
        shutil.rmtree(dest_long_ez)
    tmp.rename(dest_long_ez)


def install_engine(engines_dir: Path) -> None:
    engines_dir.mkdir(parents=True, exist_ok=True)
    target = engines_dir / "eng_io320.xml"
    packaged = Path(jsbsim.__file__).resolve().parent / "engine" / "eng_io320.xml"
    if packaged.is_file():
        shutil.copyfile(packaged, target)
        return
    import urllib.request

    urllib.request.urlretrieve(JSBSIM_ENGINE_URL, target)


def install(dest: Path) -> None:
    dest = dest.resolve()
    download_long_ez(dest / "Long-EZ")
    cozy = dest / "Cozy-III-COZ"
    if cozy.exists():
        shutil.rmtree(cozy)
    cozy.mkdir(parents=True)
    for name in ("Cozy-III-COZ.xml", "reset_cruise.xml"):
        src = SRC / name
        if src.is_file():
            shutil.copyfile(src, cozy / name)
    engines_src = SRC / "Engines"
    engines = cozy / "Engines"
    engines.mkdir()
    prop = engines_src / "silver_bullet_66x75.xml"
    if prop.is_file():
        shutil.copyfile(prop, engines / "silver_bullet_66x75.xml")
    install_engine(engines)
    (cozy / "Cozy-III-COZ-set.xml").write_text(SET_XML)
    print(f"Installed {cozy}")
    print("FlightGear 2024.1.x, macOS:")
    print(f"  /Applications/FlightGear.app/Contents/MacOS/fgfs --fg-aircraft={dest} --aircraft=Cozy-III-COZ")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dest",
        type=Path,
        default=REPO / "flightgear" / "build" / "fg-aircraft",
        help="Folder FlightGear will scan with --fg-aircraft (parent of the aircraft folders).",
    )
    args = parser.parse_args()
    install(args.dest)


if __name__ == "__main__":
    main()
