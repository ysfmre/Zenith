"""Uçtan uca akış: veri → özellikler → eğitim/test → yarın tahmini → mesaj.

İki mod:
  * İleri tahmin: son ölçüm gününün ertesi günü için hava tahmini varsa o gün tahmin edilir.
  * Geriye dönük test (backtest): ertesi gün yoksa (ör. PVOD) son tam gün, model onu hiç
    görmeden "yarın" gibi tahmin edilir ve gerçekleşen üretimle karşılaştırılır.
"""

import json
from pathlib import Path

import pandas as pd

from . import STEP_H, STEPS_PER_DAY, load_config
from .advisor import advise
from .data import load_csv, make_demo_data
from .model import QuantileForecaster, build_features, evaluate


def _list(s: pd.Series):
    """JSON için: NaN → null."""
    return [None if pd.isna(v) else round(float(v), 1) for v in s]


def _split_date(measured: pd.DataFrame, cfg) -> pd.Timestamp:
    """config'te test_start tarihi varsa onu, yoksa son test_frac oranını kullanır."""
    days = measured.index.normalize().unique()
    ts = cfg["model"].get("test_start")
    if ts:
        split = pd.Timestamp(ts).tz_localize(measured.index.tz)
        if days[0] < split <= days[-1]:
            return split
    frac = cfg["model"].get("test_frac", 0.3)
    return days[int(len(days) * (1 - frac))]


def run(config_path="config.yaml", csv=None, mapping=None, out_dir="outputs"):
    cfg = load_config(config_path)
    df = load_csv(csv, mapping, cfg) if csv else make_demo_data(cfg)
    return run_df(df, cfg, out_dir)


def run_df(df: pd.DataFrame, cfg: dict, out_dir="outputs") -> dict:
    X = build_features(df, cfg)
    measured = X[X["power_kw"].notna()]
    last_day = measured.index.normalize().max()
    tomorrow = X[X.index.normalize() == last_day + pd.Timedelta(days=1)]

    backtest = tomorrow.empty
    if backtest:  # son tam günü geriye dönük tahmin et
        full_days = measured.groupby(measured.index.normalize()).size()
        target_day = full_days[full_days == STEPS_PER_DAY].index.max()
        tomorrow = X[X.index.normalize() == target_day]
        measured = measured[measured.index.normalize() < target_day]
        last_day = target_day - pd.Timedelta(days=1)
    forecast_day = tomorrow.index[0].normalize()

    # 1) Dürüst değerlendirme: geçmişle eğit, sonraki dönemde test et (zamana göre bölme)
    split = _split_date(measured, cfg)
    train, test = measured[measured.index < split], measured[measured.index >= split]
    holdout = QuantileForecaster(cfg).fit(train)
    test_pred = holdout.predict(test)
    table = evaluate(test, test_pred, cfg["pv"]["kwp"])

    # 2) Tahmin günü için: o güne kadarki tüm geçmişle yeniden eğit
    final = QuantileForecaster(cfg).fit(measured)
    pred = final.predict(tomorrow)
    advice = advise(pred, tomorrow["clearsky_kw"], tomorrow["load_kw"], cfg)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fc = pd.concat([pred, tomorrow[["physics_kw", "clearsky_kw", "load_kw"]]], axis=1).round(1)
    if backtest:
        fc["actual_kw"] = tomorrow["power_kw"].round(1)
    fc.index = fc.index.strftime("%Y-%m-%d %H:%M")
    fc.to_csv(out / "forecast_tomorrow.csv", index_label="time")  # İrem'in optimizasyon girdisi

    recent = test[test.index >= last_day - pd.Timedelta(days=6)]
    result = {
        "site": cfg["site"]["name"],
        "source": df.attrs.get("source", "csv"),
        "backtest": backtest,
        "kwp": cfg["pv"]["kwp"],
        "last_measured_day": str(last_day.date()),
        "forecast_day": str(forecast_day.date()),
        "advice": {k: (v if not isinstance(v, tuple) else [f"{t:%H:%M}" for t in v])
                   for k, v in advice.__dict__.items()},
        "metrics": table.round(2).reset_index(names="model").to_dict("records"),
        "coverage_p10_p90": round(table.attrs["coverage_p10_p90"], 1),
        "test_days": table.attrs["test_days"],
        "train_days": int(len(train) * STEP_H / 24),
        "tomorrow": {
            "time": [f"{t:%H:%M}" for t in tomorrow.index],
            "p10": _list(pred["p10"]), "p50": _list(pred["p50"]),
            "p90": _list(pred["p90"]),
            "load": _list(tomorrow["load_kw"]),
            "actual": _list(tomorrow["power_kw"])
            if backtest else None,
        },
        "recent": {
            "time": [f"{t:%Y-%m-%d %H:%M}" for t in recent.index],
            "actual": _list(recent["power_kw"]),
            "p50": _list(test_pred.loc[recent.index, "p50"]),
            "physics": _list(recent["physics_kw"]),
            "load": _list(recent["load_kw"]),
        },
    }
    if backtest:
        e_act = tomorrow["power_kw"].sum() * STEP_H
        result["backtest_actual_kwh"] = round(float(e_act), 1)
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result
