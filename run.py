"""Zenith ilk sürüm: python run.py

Demo verisiyle uçtan uca çalışır ve şunları üretir:
  outputs/forecast_tomorrow.csv  → 96 satır, P10/P50/P90 + tüketim (İrem'in optimizasyonu için)
  outputs/result.json            → metrikler, mesaj, grafik verisi
  outputs/dashboard.html         → tarayıcıda açılan panel

Gerçek veriyle:  python run.py --csv veri.csv --map time=date_time power_kw=power ghi_fc=nwp_globalirrad temp_fc=nwp_temperature
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from zenith.dashboard import build_dashboard  # noqa: E402
from zenith.pipeline import run  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Zenith ertesi gün üretim tahmini")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--csv", help="gerçek veri CSV yolu (boşsa demo verisi)")
    ap.add_argument("--map", nargs="*", default=[], help="sütun eşlemesi: hedef=kaynak")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()

    mapping = dict(kv.split("=", 1) for kv in a.map) if a.csv else None
    result = run(a.config, csv=a.csv, mapping=mapping, out_dir=a.out)
    html = build_dashboard(result, Path(a.out) / "dashboard.html")

    print("\n" + result["advice"]["message"] + "\n")
    for r in result["metrics"]:
        print(f"  {r['model']:<20} MAE {r['MAE_kW']:7.1f} kW   RMSE {r['RMSE_kW']:7.1f} kW   beceri %{r['skill_pct']:5.1f}")
    print(f"\nPanel: {html.resolve()}")


if __name__ == "__main__":
    main()
