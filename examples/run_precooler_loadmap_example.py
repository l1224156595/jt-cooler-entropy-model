from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jt_system import default_precooler_loadmap


def main() -> None:
    loadmap = default_precooler_loadmap()

    t1, t2 = loadmap.temperatures_from_loads(q1_w=50.0, q2_w=15.0)
    print(f"Q1=50 W, Q2=15 W -> T1={t1:.2f} K, T2={t2:.2f} K")

    q1, q2 = loadmap.loads_from_temperatures(t1_k=47.13, t2_k=10.54)
    print(f"T1=47.13 K, T2=10.54 K -> Q1={q1:.2f} W, Q2={q2:.2f} W")

    t1_mid, t2_mid = loadmap.temperatures_from_loads(q1_w=25.0, q2_w=12.0)
    print(f"Q1=25 W, Q2=12 W -> T1={t1_mid:.2f} K, T2={t2_mid:.2f} K")


if __name__ == "__main__":
    main()
