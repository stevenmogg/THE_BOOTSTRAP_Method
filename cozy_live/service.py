"""HTTP and optional line-socket API for the live Cozy FDM.

    python -m cozy_live.service --port 8765
    python -m cozy_live.service --port 8765 --socket 8766

The socket speaks one JSON object per line and returns one JSON object per line.
Both interfaces call the same functions in ``cozy_live.performance``.
"""

from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import StreamRequestHandler, ThreadingTCPServer
from typing import Any

from cozy_live.performance import best_glide, climb, cruise, glide, static_rpm, trim, zero_thrust_ld_max
from cozy_live.plate import load_plate
from cozy_live.session import CozyModel

_LOCK = threading.Lock()
_MODEL: CozyModel | None = None


def model() -> CozyModel:
    global _MODEL
    if _MODEL is None:
        _MODEL = CozyModel(load_plate())
    return _MODEL


def health() -> dict[str, Any]:
    plate = model().plate
    return {
        "ok": True,
        "aircraft": "Cozy-III-COZ",
        "tail": plate.tail,
        "cd0": plate.cd0,
        "oswald_e": plate.oswald_e,
        "prop_m": plate.prop_m,
        "prop_b": plate.prop_b,
        "ld_max": plate.ld_max,
        "prop_diameter_in": plate.prop_diameter_in,
        "plate_source": plate.plate_source,
    }


def dispatch(op: str, payload: dict[str, Any]) -> dict[str, Any]:
    m = model()
    with _LOCK:
        if op in ("health", "plate"):
            return health()
        if op == "static":
            return static_rpm(m)
        if op == "ldmax":
            return zero_thrust_ld_max(m)
        if op == "glide":
            return glide(
                m,
                weight_kg=float(payload["weight_kg"]),
                altitude_ft=float(payload["altitude_ft"]),
                ias_kt=float(payload["ias_kt"]),
                mode=str(payload.get("mode", "zero_thrust")),
                isa_dev_c=float(payload.get("isa_dev_c", 0.0)),
            )
        if op == "best_glide":
            return best_glide(
                m,
                weight_kg=float(payload["weight_kg"]),
                altitude_ft=float(payload["altitude_ft"]),
                mode=str(payload.get("mode", "zero_thrust")),
                isa_dev_c=float(payload.get("isa_dev_c", 0.0)),
            )
        if op == "cruise":
            return cruise(
                m,
                weight_kg=float(payload["weight_kg"]),
                altitude_ft=float(payload["altitude_ft"]),
                rpm=float(payload["rpm"]),
                isa_dev_c=float(payload.get("isa_dev_c", 0.0)),
            )
        if op == "climb":
            kcas = payload.get("kcas")
            return climb(
                m,
                weight_kg=float(payload["weight_kg"]),
                altitude_ft=float(payload["altitude_ft"]),
                isa_dev_c=float(payload.get("isa_dev_c", 0.0)),
                kcas=None if kcas is None else float(kcas),
            )
        if op == "trim":
            return trim(
                m,
                weight_kg=float(payload["weight_kg"]),
                altitude_ft=float(payload["altitude_ft"]),
                ias_kt=None if payload.get("ias_kt") is None else float(payload["ias_kt"]),
                tas_kt=None if payload.get("tas_kt") is None else float(payload["tas_kt"]),
                throttle=None if payload.get("throttle") is None else float(payload["throttle"]),
                rpm=None if payload.get("rpm") is None else float(payload["rpm"]),
                isa_dev_c=float(payload.get("isa_dev_c", 0.0)),
            )
    raise ValueError(f"unknown op {op!r}")


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send(self, code: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            if path in ("/health", "/plate"):
                self._send(200, dispatch("health", {}))
            else:
                self._send(404, {"error": "not found"})
        except Exception as exc:
            self._send(500, {"error": str(exc)})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0].strip("/")
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode() or "{}")
            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object")
            self._send(200, dispatch(path, payload))
        except (KeyError, ValueError, TypeError) as exc:
            self._send(400, {"error": str(exc)})
        except Exception as exc:
            self._send(500, {"error": str(exc)})


class _LineHandler(StreamRequestHandler):
    def handle(self) -> None:
        line = self.rfile.readline()
        if not line:
            return
        try:
            payload = json.loads(line.decode())
            op = str(payload.pop("op"))
            body = dispatch(op, payload)
        except Exception as exc:
            body = {"error": str(exc)}
        self.wfile.write(json.dumps(body).encode() + b"\n")


def serve(host: str, port: int, socket_port: int | None) -> None:
    httpd = ThreadingHTTPServer((host, port), _Handler)
    print(f"Cozy FDM HTTP on http://{host}:{port}")
    threads = []
    if socket_port is not None:
        tcp = ThreadingTCPServer((host, socket_port), _LineHandler)
        t = threading.Thread(target=tcp.serve_forever, daemon=True)
        t.start()
        threads.append(tcp)
        print(f"Cozy FDM socket on {host}:{socket_port} (one JSON object per line)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()
        for tcp in threads:
            tcp.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the Cozy III JSBSim model.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--socket", type=int, default=None, help="Optional line-delimited JSON port")
    args = parser.parse_args()
    serve(args.host, args.port, args.socket)


if __name__ == "__main__":
    main()
