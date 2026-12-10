# Cozy III VH-COZ (Chase) — JSBSim flight model

Steven Mogg's Cozy III, tail VH-COZ. The aerodynamic polar and the propeller
polar come from this repository's Bootstrap data plate (John T. Lowry), read
out of `Cozy_COZ_Sawtooth_Bootstrap_Companion.xlsx` by
`bootstrap_method.lowry_bdp_identification`. They are not typed in by hand.
Regenerate the model whenever the workbook's sawtooth grid changes:

```bash
python -m cozy_live.generate
```

## Which data plate

The workbook stores wing area 95.6 ft², span 313/12 ft, 160 hp and 2700 RPM.
It does not store CD₀, e, m or b. Those four are identified from the sawtooth
grid with the same rule as `_summarize_sawtooth`: the climb row with the
smallest KCAS×Δt product and the glide row with the largest.

| | Climb | Glide |
|---|---|---|
| Grid (used) | 76 KCAS, 29.00 s | 85 KCAS, 40.63 s |
| Cached `Part_A_summary` (not used) | 81 KCAS, 30.86 s | 85 KCAS, **27.41 s** |

27.41 s is the climb time at 85 KCAS, not the glide. Using it yields L/Dmax
about 8.8, which disagrees with the grid and with the measured idle glide.
The grid reduction, with the owner-confirmed 66 in propeller (the workbook
cell on `main` is still 66.5 in), is:

| CD₀ | e | m | b | AR | L/Dmax |
|---|---|---|---|---|---|
| 0.02373 | 0.7225 | 1.152 | −0.02152 | 7.117 | 13.05 |

That glide is an idle glide, so this CD₀ already includes a windmilling
propeller. It is not a pure zero-thrust polar.

Two other plates were considered and are **not** what the model uses:

* Prior plate quoted alongside the book (not stored as cells): CD₀ 0.023,
  e 0.81, A 7.12, S 95.6 ft². L/Dmax **14.03** at CL 0.646. This is the
  "zero-thrust Bootstrap predicts about 14" figure.
* Recalled identification (CD₀ 0.0248, e 0.69, m 1.21, b −0.0222) is not in
  the sheet and is not what the grid reduction returns. L/Dmax of that set is
  about 12.5.

Owner-confirmed, same figures as PR #1: Lycoming IO-320, 160 hp at 2700 RPM;
Silver Bullet fixed-pitch 66×75, SAE 2, designed by Gary Hertzler, currently
made by Dale Martin; static RPM about 2400; cruise about 175 KTAS at about
2700 RPM above 6000 ft. The 8 Dec 2026 flight was about 173 KTAS at 8511 ft,
ISA+6, about 700 kg.

## Assumptions (not in the workbook)

Listed in `cozy_live/assumptions.py` and repeated in the FDM file header.

* CLα from Prandtl lifting line with section slope 2π, using the Bootstrap
  aspect ratio. Reference chord is S/b (total area over main span), not the
  main-wing geometric chord.
* CL at α = 0 is 0.20. CLmax is 1.30 (canard-limited). Static margin is 10%
  of the reference chord, so Cmα is stable. Cm₀ is set so neutral elevator
  trims near the L/Dmax alpha.
* Canard elevator: stick aft is trailing-edge down, and Cm_de is **positive**
  (nose up). A conventional tail has the opposite sign.
* Lateral derivatives are a stable canard/winglet set with modest magnitudes.
  They are for a flyable model, not a handling-qualities match.
* Empty weight 1100 lb is a round figure so a payload point-mass can hit any
  requested flight weight. The prototype POH empty weight is about 900 lb;
  VH-COZ flies heavier (697–741 kg). Steady performance uses the requested
  total weight.
* C.g. is fixed at FS 99.5 in, mid-range of the POH limits 97–102. Gear
  stations, eyepoint and inertias are placement guesses. Gear drag is omitted:
  the plate is the clean sawtooth ("Flaps/gear: Up").
* Two blades, and propeller inertia 2 slug·ft². Blade count was not stated.
* Nameplate pitch/diameter is 75/66 = 1.136, so the geometric pitch speed at
  2700 RPM is 167 KTAS. The flight point (about 173–175 KTAS at about 2700
  RPM) is past that pitch speed. The CT/CP tables follow the Bootstrap polar
  `CT = m·CP + b·J²` up to an effective zero-thrust advance ratio J = 1.70,
  which is coarser than the nameplate so the cruise point is still thrusting.
  Windmill CT is floored at −0.006 so the idle glide is not charged for
  propeller drag twice (the plate CD₀ already comes from an idle glide).
* Fuel flow is the stock JSBSim `eng_io320` brake specific fuel consumption
  (0.32 lb/hp/hr), not a Cozy measurement. Mixture is a simple density
  schedule so the piston model is not stuck full-rich.

## Validation

Numbers from JSBSim 1.3.3, `eng_io320`, the grid plate above. Tolerances are
the ones in `tests/test_cozy_fdm.py`.

| Point | Target | Bootstrap plate | JSBSim |
|---|---|---|---|
| L/Dmax, aero only | prior plate ~14.0; flight idle 13.2–13.5 | 13.05 | 13.03 |
| 697 kg, 6000 ft, 90 KIAS, zero thrust | idle flight 13.2–13.5 | 12.99 | 12.99 |
| Static RPM, sea level, full throttle | 2400 | — | 2492 (thrust 497 lbf) |
| 700 kg, 8511 ft, ISA+6, requested 2700 RPM | 173 KTAS (about 175) | full-throttle TAS 173.6 | 168.7 KTAS at 2725 RPM, 5.2 gph |

The plate's full-throttle cruise at that weight and density altitude is about
174 KTAS, which matches the 8 Dec 2026 flight. The JSBSim piston model keeps
making power above 2700 RPM, so the fixed-pitch torque balance at 173 KTAS
sits a little above 2700 RPM rather than exactly on it. Throttling back to
2700 RPM costs a few knots. That gap is the main open item under the propeller.

## Run the JSBSim model (no FlightGear)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m cozy_live.generate
python -m cozy_live.standalone
```

`standalone` prints L/D, static RPM and the cruise point. The engine file
`eng_io320.xml` is symlinked from the installed JSBSim package (LGPL-2.1) and
is gitignored.

A JSBSim script that spools the engine at the cruise initial condition:

```bash
# From a JSBSim root prepared as aircraft/Cozy-III-COZ plus engine/
jsbsim --root=<jsbsim-data-root> \
  --script=flightgear/Cozy-III-COZ/scripts/run_cruise.xml
```

The Python API is the supported headless path. The script needs the aircraft
and both engine files on a JSBSim root (`aircraft/` and `engine/`).

## Live service

Other programs can query the same model over HTTP. One JSON object in, one
JSON object out. Optional second port speaks one JSON line per request.

```bash
python -m cozy_live.service --host 127.0.0.1 --port 8765 --socket 8766
```

| Method | Path | Body |
|---|---|---|
| GET | `/health` | plate summary |
| POST | `/glide` | `weight_kg`, `altitude_ft`, `ias_kt`, `mode` (`zero_thrust` or `idle`), `isa_dev_c` |
| POST | `/best_glide` | `weight_kg`, `altitude_ft`, `mode`, `isa_dev_c` |
| POST | `/cruise` | `weight_kg`, `altitude_ft`, `rpm`, `isa_dev_c` |
| POST | `/climb` | `weight_kg`, `altitude_ft`, `isa_dev_c`, optional `kcas` |
| POST | `/trim` | `weight_kg`, `altitude_ft`, `ias_kt` or `tas_kt`, `throttle` or `rpm` |
| POST | `/static` | `{}` |
| POST | `/ldmax` | `{}` |

KIAS is converted with the companion sheet's bracket calibration. Example:

```bash
python -m cozy_live.client glide --weight-kg 697 --altitude-ft 6000 --ias 90 --mode zero_thrust
python examples/cozy_client.py
```

Socket example, one line:

```json
{"op":"glide","weight_kg":697,"altitude_ft":6000,"ias_kt":90,"mode":"zero_thrust"}
```

## FlightGear 2024.1.x on macOS

The 3D model is the FGAddon Long-EZ (Emmanuel Baranger, GPL v2). Its own FDM
is YASim. This package does **not** commit those meshes or textures. The
setup script downloads them and writes a `-set.xml` that points the visual
model at Long-EZ and the flight model at this JSBSim aircraft.

```bash
python flightgear/Cozy-III-COZ/setup_flightgear.py --dest "$HOME/Documents/FlightGear/Aircraft"
```

`svn` is used for FGAddon `release-2024.1` when it is on `PATH`. Otherwise the
script clones the FGMEMBERS git mirror of the same GPL aircraft.

```bash
/Applications/FlightGear.app/Contents/MacOS/fgfs \
  --fg-aircraft="$HOME/Documents/FlightGear/Aircraft" \
  --aircraft=Cozy-III-COZ
```

In the launcher, add that folder as an additional aircraft directory and pick
**Cozy III VH-COZ (Chase)**. The Long-EZ nasal instruments and the YASim
systems are not wired up; the 3D airframe is. The eyepoint is an assumption
and will not line up with the Long-EZ mesh until someone measures it. Expect
a nasal error from the Long-EZ model (it references `passenger_door`); the
airframe still draws.

## Licence question for Steven

This repository has **no licence file**. GitHub reports the licence as unset.

* The Long-EZ 3D model and textures are GPL v2. They are not committed.
  Putting them in this tree would make the licence question urgent: GPL
  assets do not belong in an unlicensed tree, and adopting GPL for the whole
  repository is a decision only you can make.
* `eng_io320.xml` is JSBSim's stock Lycoming IO-320 (JSBSim is LGPL-2.1; the
  file's own header names Ron Jensen and does not add a different licence).
  It is not vendored. The runtime symlinks or, for FlightGear, copies the
  file from the installed JSBSim 1.3.x package and leaves the header intact.
  The copy in a FlightGear aircraft folder stays under JSBSim's LGPL-2.1.

## Tests

```bash
python -m pytest -q
```

The Cozy FDM tests skip if `jsbsim` is not installed. They do not need
FlightGear. Existing Bootstrap tests are unchanged.

## Open questions

* Is the working plate the sawtooth-grid set (L/Dmax 13.05), or do you want
  the prior CD₀ 0.023 / e 0.81 plate (L/Dmax 14.0) as the zero-thrust airframe,
  with the idle glide's extra drag modelled only on the propeller?
* The cached Part_A glide time 27.41 s looks like the 85 KCAS climb time.
  Worth correcting in the workbook when you next edit it (this change does
  not touch the workbook).
* Silver Bullet blade count is assumed to be two.
* Nameplate 75 in pitch cannot geometrically reach 175 KTAS at 2700 RPM
  (pitch speed is 167 KTAS). The tables use an effective J of 1.70. Is the
  75 in figure a 75%-radius geometric pitch you want kept as a hard limit?
* JSBSim's piston model produces more than 160 hp when RPM is above 2700 at
  high manifold pressure, and much less when RPM is held at 2700 in thin air.
  A measured fuel flow or a manifold-pressure/RPM pair at the 173 KTAS point
  would pin the cruise throttle.
* Empty weight, c.g. versus loading, and gear-down drag are not in the plate.
* Long-EZ visuals versus a Cozy nose and canopy: licence, and whether the
  eyepoint should be matched to your seating position.
* Confirm the repository licence before any GPL or LGPL file is committed.
