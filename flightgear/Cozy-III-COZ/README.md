# Cozy III VH-COZ (Chase) — JSBSim flight model

Steven Mogg's Cozy III, tail VH-COZ. The aerodynamic polar and the propeller
polar are the blended 8 Dec 2026 Bootstrap plate from PR #2, loaded from
`cozy_live/data/coz_vhcoz_blended_plate_2026-12-08.json` (not retyped).
Regenerate the JSBSim files after a plate or propeller change:

```bash
python -m cozy_live.generate
```

## Which data plate

The model uses the blended 8 Dec 2026 plate from PR #2
(`Blended_plate_2026-12-08`), loaded from
`cozy_live/data/coz_vhcoz_blended_plate_2026-12-08.json`. That file is the
PR #2 artifact `bootstrap_method/data/coz_vhcoz_blended_plate_2026-12-08.json`
on `cursor/coz-blended-plate-8a1d`. The scalars are not retyped.

Empty weight is 494 kg (Steven Mogg, 11 Dec 2026), 1089.1 lb in the JSBSim
mass balance. The plate flight was about 697 kg.

| CD₀ | e | m | b | L/Dmax | Vbg at 697 kg |
|---|---|---|---|---|---|
| 0.023729 | 0.76150 | 1.14247 | −0.020743 | 13.39 | 86.43 KCAS |

That polar is the idle, windmilling polar from the blended fit. The earlier
sawtooth-grid plate (CD₀ 0.02373, e 0.7225, L/Dmax 13.05) is no longer the
model.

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
* Empty weight is 494 kg (1089.1 lb), Steven Mogg, 11 Dec 2026. A payload
  point-mass makes up the requested flight weight. The 8 Dec plate flight
  was about 697 kg.
* C.g. is fixed at FS 99.5 in, mid-range of the POH limits 97–102. Gear
  stations, eyepoint and inertias are placement guesses. Gear drag is omitted:
  the plate is the clean sawtooth ("Flaps/gear: Up").
* Two blades, and propeller inertia 2 slug·ft². Blade count was not stated.
* Nameplate pitch/diameter is 75/66 = 1.136, so the geometric pitch speed at
  2700 RPM is 167 KTAS. The CT/CP tables follow `CT = m·CP + b·J²` out to
  J = 1.85, then CT is scaled by 1.15 so 2700 RPM can hold the high cruise.
  That scale is above the pure polar. Windmill CT is floored at −0.006.
* Cruise BSFC in the local `eng_io320.xml` is 0.382 lb/hp/h, the PR #2
  implied value (stock JSBSim is 0.32). In JSBSim 1.3.3 this also changes
  power, and fuel flow is not BSFC times horsepower. Idle fuel is not given
  a second BSFC. Mixture is a simple density schedule.

## Validation

Numbers from JSBSim 1.3.3. Tolerances are the ones in `tests/test_cozy_fdm.py`.

| Point | Target | Model | Error |
|---|---|---|---|
| L/Dmax (idle polar) | 13.40 | 13.38 | −0.02 |
| Static RPM, sea level, full throttle | 2400 | 2399 | −1 RPM |
| Cruise, 700 kg, 8400 ft PA, OAT 4.4 °C, ~2700 RPM | 173 KTAS | 175.8 KTAS at 2707 RPM | +2.8 kt, +7 RPM |
| Cruise, 730 kg, GPS 6425 ft, OAT 11.5 °C, ~2700 RPM | 177 ± 3 KTAS | 173.3 KTAS at 2683 RPM | −3.7 kt (outside ±3) |
| Cruise fuel at the 8400 ft point | 28 L/h | 34.9 L/h | +6.9 L/h |
| Idle fuel at ~1100 RPM | 6 L/h | 2.4 L/h at 771 RPM | not matched |

BSFC in the local `eng_io320.xml` is 0.382 lb/hp/h, the value implied by PR #2
(`fuel.cruise.implied_bsfc_lb_per_hp_h`). In JSBSim 1.3.3 that tag also changes
brake power, and fuel flow is not BSFC times horsepower. Setting it to 0.382
is what puts static RPM on 2400 and the high cruise on about 2700 RPM. Moving
it further to chase 28 L/h drops the power and misses those RPM points. Idle
fuel stays on the same model, about 2.4 L/h with the throttle closed; there is
no separate idle BSFC. The measured 6 L/h is stored on the blended plate and
is not forced.

The leg-1 177 KTAS point is the one speed that will not sit with the others.
The same prop and polar that hold 2400 RPM static and about 176 KTAS at
8400 ft level at about 173 KTAS on the heavier low-altitude leg. The blended
plate's own full-throttle speeds are 174.7 and 175.7 KTAS, not 173 and 177.
A further thrust increase would push the 8400 ft cruise well above 173 KTAS.

## Run the JSBSim model (no FlightGear)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m cozy_live.generate
python -m cozy_live.standalone
```

`standalone` prints L/D, static RPM and the cruise point. `eng_io320.xml` in
this folder is the JSBSim engine with BSFC set to 0.382. It is LGPL-2.1, same
as the JSBSim original, with that one change noted in the file header.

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
