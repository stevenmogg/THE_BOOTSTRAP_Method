#!/usr/bin/env python3
"""Fit the Cozy VH-COZ blended plate and, with --write, store it.

The fit lives in bootstrap_method.coz_blended_plate. This script prints the
predicted-versus-actual table. ``--write`` refreshes the JSON data file and
the Cozy workbook sheet Blended_plate_2026-12-08.
"""

from __future__ import annotations

import argparse

from bootstrap_method.coz_blended_plate import (
    build_document,
    default_json_path,
    default_workbook_path,
    format_report,
    save_document,
    update_companion_workbook,
)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the JSON plate and update the Cozy workbook",
    )
    args = parser.parse_args(argv)
    document = build_document()
    print(format_report(document))
    if args.write:
        json_path = save_document(document)
        workbook = update_companion_workbook(document)
        print(f"\nWrote {json_path}")
        print(f"Updated {workbook}")
    else:
        print(f"\nDry run. --write stores {default_json_path()} and updates {default_workbook_path()}.")


if __name__ == "__main__":
    main()
