"""Example: ask a running Cozy FDM service for the 8 Dec 2026 cruise point.

Start the service first:

    python -m cozy_live.service --port 8765

Then:

    python examples/cozy_client.py
"""

from cozy_live.client import CozyClient


def main() -> None:
    client = CozyClient("http://127.0.0.1:8765")
    print("plate", client.health()["ld_max"])
    glide = client.glide(
        weight_kg=697,
        altitude_ft=6000,
        ias_kt=90,
        mode="zero_thrust",
        isa_dev_c=0,
    )
    print(f"zero-thrust glide at 90 KIAS: L/D {glide['ld']} sink {glide['sink_fpm']} fpm")
    cruise = client.cruise(weight_kg=700, altitude_ft=8511, rpm=2700, isa_dev_c=6)
    print(
        f"cruise near 2700 RPM: TAS {cruise['tas_kt']} kt, "
        f"RPM {cruise['rpm']}, fuel {cruise['fuel_flow_gph']} gph"
    )


if __name__ == "__main__":
    main()
