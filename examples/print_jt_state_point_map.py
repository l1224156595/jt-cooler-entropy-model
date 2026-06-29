from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import device_connection_rows, state_point_table_rows


def main() -> None:
    print("State points:")
    for number, code, description in state_point_table_rows():
        print(f"{number:2d}  {code:<38s}  {description}")

    print("\nDevice connections:")
    for device, inlet, outlet, side, description in device_connection_rows():
        print(f"{device:<10s} {inlet:2d} -> {outlet:2d}  {side:<14s}  {description}")


if __name__ == "__main__":
    main()
