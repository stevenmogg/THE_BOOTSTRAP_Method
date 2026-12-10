"""Small client for the Cozy FDM HTTP service.

    python -m cozy_live.client health
    python -m cozy_live.client glide --weight-kg 697 --altitude-ft 6000 --ias 90 --mode zero_thrust
    python -m cozy_live.client cruise --weight-kg 700 --altitude-ft 8511 --isa-dev-c 6 --rpm 2700
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from typing import Any


class CozyClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8765"):
        self.base_url = base_url.rstrip("/")

    def _post(self, op: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{self.base_url}/{op}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode())

    def health(self) -> dict[str, Any]:
        with urllib.request.urlopen(f"{self.base_url}/health", timeout=30) as resp:
            return json.loads(resp.read().decode())

    def glide(self, **payload: Any) -> dict[str, Any]:
        return self._post("glide", payload)

    def best_glide(self, **payload: Any) -> dict[str, Any]:
        return self._post("best_glide", payload)

    def cruise(self, **payload: Any) -> dict[str, Any]:
        return self._post("cruise", payload)

    def climb(self, **payload: Any) -> dict[str, Any]:
        return self._post("climb", payload)

    def trim(self, **payload: Any) -> dict[str, Any]:
        return self._post("trim", payload)

    def static(self) -> dict[str, Any]:
        return self._post("static", {})


def main() -> None:
    parser = argparse.ArgumentParser(description="Query a running Cozy FDM service.")
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    sub.add_parser("static")
    g = sub.add_parser("glide")
    g.add_argument("--weight-kg", type=float, required=True)
    g.add_argument("--altitude-ft", type=float, required=True)
    g.add_argument("--ias", type=float, required=True)
    g.add_argument("--mode", default="zero_thrust", choices=("zero_thrust", "idle"))
    g.add_argument("--isa-dev-c", type=float, default=0.0)
    c = sub.add_parser("cruise")
    c.add_argument("--weight-kg", type=float, required=True)
    c.add_argument("--altitude-ft", type=float, required=True)
    c.add_argument("--rpm", type=float, required=True)
    c.add_argument("--isa-dev-c", type=float, default=0.0)
    args = parser.parse_args()
    client = CozyClient(args.url)
    if args.cmd == "health":
        body = client.health()
    elif args.cmd == "static":
        body = client.static()
    elif args.cmd == "glide":
        body = client.glide(
            weight_kg=args.weight_kg,
            altitude_ft=args.altitude_ft,
            ias_kt=args.ias,
            mode=args.mode,
            isa_dev_c=args.isa_dev_c,
        )
    else:
        body = client.cruise(
            weight_kg=args.weight_kg,
            altitude_ft=args.altitude_ft,
            rpm=args.rpm,
            isa_dev_c=args.isa_dev_c,
        )
    print(json.dumps(body, indent=2))


if __name__ == "__main__":
    main()
