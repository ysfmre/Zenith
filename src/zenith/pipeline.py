"""Uçtan uca akış: veri → özellikler → eğitim/test → yarın tahmini → mesaj."""

import json
from pathlib import Path

import pandas as pd

from . import STEP_H, load_config
from .advisor import advise
from .data import load_csv, make_demo_data
from .model import QuantileForecaster, build_features, evaluate


def run(config_path="config.yaml", csv=None, mapping=None, out_dir="outputs"):
    cfg = load_config(config_path)
    df = load_csv(csv, mapping, cfg) if csv else make_demo_data(cfg)
    X = build_features(df, cfg)

    measured = X[X["power_kw"].notna()]
    last_day = measured.index.normalize().max()
    tomorrow = X[X.index.normalize() == last_day + pd.Timedelta(days=1)]
    if tomorrow.empty:
        raise ValueError("Tahmin günü için hava tahmini satırı yok (son ölçüm gününün ertesi).")

    # 1) Dürüst değerlendirme: geçmişle eğit, sonraki dönemde test et (zamana göre bölme)
    split = pd.Timestamp(cfg["model"]["test_start"]).tz_localize(X.index.tz)
    train, test = measured[measured.index < split], measured[measured.index >= split]
    holdout = QuantileForecaster(cfg).fit(train)
    test_pred = holdout.predict(test)
    table = evaluate(test, test_pred, cfg["pv"]["kwp"])

    # 2) Yarın için: tüm geçmişle yeniden eğit
    final = QuantileForecaster(cfg).fit(measured)
    pred = final.predict(tomorrow)
    advice = advise(pred, tomorrow["clearsky_kw"], tomorrow["load_kw"], cfg)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fc = pd.concat([pred, tomorrow[["physics_kw", "clearsky_kw", "load_kw"]]], axis=1).round(1)
    fc.index = fc.index.strftime("%Y-%m-%d %H:%M")
    fc.to_csv(out / "forecast_tomorrow.csv", index_label="time")  # İrem'in optimizasyon girdisi

    recent_days = 7
    recent = test[test.index >= last_day - pd.Timedelta(days=recent_days - 1)]
    result = {
        "site": cfg["site"]["name"],
        "source": df.attrs.get("source", "csv"),
        "kwp": cfg["pv"]["kwp"],
        "last_measured_day": str(last_day.date()),
        "forecast_day": str((last_day + pd.Timedelta(days=1)).date()),
        "advice": {k: (v if not isinstance(v, tuple) else [f"{t:%H:%M}" for t in v])
                   for k, v in advice.__dict__.items()},
        "metrics": table.round(2).reset_index(names="model").to_dict("records"),
        "coverage_p10_p90": round(table.attrs["coverage_p10_p90"], 1),
        "test_days": table.attrs["test_days"],
        "train_days": int(len(train) * STEP_H / 24),
        "tomorrow": {
            "time": [f"{t:%H:%M}" for t in tomorrow.index],
            "p10": pred["p10"].round(1).tolist(), "p50": pred["p50"].round(1).tolist(),
            "p90": pred["p90"].round(1).tolist(),
            "load": tomorrow["load_kw"].round(1).tolist(),
        },
        "recent": {
            "time": [f"{t:%Y-%m-%d %H:%M}" for t in recent.index],
            "actual": recent["power_kw"].round(1).tolist(),
            "p50": test_pred.loc[recent.index, "p50"].round(1).tolist(),
            "physics": recent["physics_kw"].round(1).tolist(),
            "load": recent["load_kw"].round(1).tolist(),
        },
    }
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
