"""Zenith: ertesi gün üretim tahmini.

  python run.py                                  # sentetik demo verisi
  python run.py --pvod data/pvod --station station01   # PVOD gerçek verisi (geriye dönük test)
  python run.py --csv veri.csv --map time=... power_kw=... ghi_fc=... temp_fc=...

Çıktılar (--out, varsayılan outputs/):
  forecast_tomorrow.csv  → 96 satır, P10/P50/P90 + tüketim (İrem'in optimizasyonu için)
  result.json            → metrikler, mesaj, grafik verisi
  dashboard.html         → tarayıcıda açılan panel
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from zenith import load_config  # noqa: E402
from zenith.dashboard import build_dashboard  # noqa: E402
from zenith.pipeline import run, run_df  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Zenith ertesi gün üretim tahmini")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--csv", help="gerçek veri CSV yolu")
    ap.add_argument("--map", nargs="*", default=[], help="sütun eşlemesi: hedef=kaynak")
    ap.add_argument("--pvod", help="PVOD klasörü (metadata.csv ve stationXX.csv)")
    ap.add_argument("--station", default="station01", help="PVOD tesisi, ör. station01")
    ap.add_argument("--out", default="outputs")
    a = ap.parse_args()

    if a.pvod:
        from zenith.pvod import load_station
        df, cfg = load_station(a.pvod, a.station, load_config(a.config))
        result = run_df(df, cfg, a.out)
    else:
        mapping = dict(kv.split("=", 1) for kv in a.map) if a.csv else None
        result = run(a.config, csv=a.csv, mapping=mapping, out_dir=a.out)
    html = build_dashboard(result, Path(a.out) / "dashboard.html")

    print(f"\n{result['site']} · tahmin günü {result['forecast_day']}"
          + (" (geriye dönük test)" if result.get("backtest") else ""))
    print(result["advice"]["message"])
    if result.get("backtest"):
        print(f"Gerçekleşen üretim: {result['backtest_actual_kwh']:,.0f} kWh")
    print(f"\nTest: {result['test_days']} gün · P10–P90 kapsamı %{result['coverage_p10_p90']}")
    for r in result["metrics"]:
        print(f"  {r['model']:<20} MAE {r['MAE_kW']:9.1f} kW   nRMSE %{r['nRMSE_pct']:5.1f}"
              f"   beceri %{r['skill_pct']:5.1f}")
    print(f"\nPanel: {html.resolve()}")


if __name__ == "__main__":
    main()
