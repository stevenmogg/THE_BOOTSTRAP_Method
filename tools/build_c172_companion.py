#!/usr/bin/env python3
"""Build C172 companion template — Lowry bootstp1 Cessna 172P example data.

By default writes *_TEMPLATE.xlsx so a hand-edited C172_Sawtooth_Bootstrap_Companion.xlsx is not overwritten.
Use --out PATH to save somewhere else (e.g. to replace a file intentionally).
"""

import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from build_sawtooth_companion import apply_cessna172_lowry_example, create_companion_workbook

OUT = ROOT / "C172_Sawtooth_Bootstrap_Companion_TEMPLATE.xlsx"


def main() -> None:
    ap = argparse.ArgumentParser(description="Write C172-filled companion workbook.")
    ap.add_argument(
        "--out",
        type=Path,
        default=OUT,
        help=f"Output path (default: {OUT.name})",
    )
    args = ap.parse_args()
    out = args.out.expanduser().resolve()
    wb = create_companion_workbook()
    apply_cessna172_lowry_example(wb)
    wb.save(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
