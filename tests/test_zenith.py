import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from zenith import STEPS_PER_DAY, load_config  # noqa: E402
from zenith.advisor import advise  # noqa: E402
from zenith.consumption import load_profile  # noqa: E402
from zenith.data import time_index  # noqa: E402
from zenith.pipeline import run  # noqa: E402
from zenith.solar import solar_position  # noqa: E402


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.yaml")


def test_solar_noon_elevation_gaziantep(cfg):
    # 37,06° K enleminde öğle yüksekliği: Haziran gündönümü ~76,4°, Aralık ~29,5°
    for day, expected in [("2026-06-21", 76.4), ("2026-12-21", 29.5)]:
        t = time_index(day, day, cfg)
        pos = solar_position(t, cfg["site"]["latitude"], cfg["site"]["longitude"])
        assert abs(pos["elevation"].max() - expected) < 0.6
        assert pos["elevation"].iloc[0] < 0  # gece yarısı güneş ufkun altında


def test_time_index_is_15_min(cfg):
    t = time_index("2026-12-09", "2026-12-09", cfg)
    assert len(t) == STEPS_PER_DAY == 96
    assert (t[1] - t[0]) == pd.Timedelta(minutes=15)


def test_load_profile_follows_shifts(cfg):
    t = time_index("2026-12-09", "2026-12-09", cfg)  # Çarşamba
    load = pd.Series(load_profile(t, cfg, noisy=False), index=t)
    base = cfg["consumption"]["base_kw"]
    assert load.at[t[12 * 4]] == pytest.approx(base + 520)  # 12:00, gündüz vardiyası
    assert load.at[t[20 * 4]] == pytest.approx(base + 610)  # 20:00, akşam vardiyası


def _day(p50, cs, load):
    t = pd.date_range("2026-12-09", periods=96, freq="15min", tz="UTC")
    p50 = pd.Series(p50, index=t)
    pred = pd.DataFrame({"p10": p50 * 0.8, "p50": p50, "p90": p50 * 1.2})
    return pred, pd.Series(cs, index=t), pd.Series(load, index=t)


def test_advisor_verdicts(cfg):
    bell = np.clip(np.sin(np.linspace(-0.6, np.pi + 0.6, 96)), 0, None) * 600
    for ratio, verdict in [(0.9, "EVET"), (0.55, "KISMEN"), (0.2, "HAYIR")]:
        a = advise(*_day(bell * ratio, bell, np.full(96, 500.0)), cfg)
        assert a.verdict == verdict
        assert a.message.startswith("Yarın")
    sunny = advise(*_day(bell * 0.9, bell, np.full(96, 300.0)), cfg)
    assert sunny.surplus_kwh > 0 and sunny.window is not None


def test_pipeline_end_to_end(cfg, tmp_path):
    r = run(ROOT / "config.yaml", out_dir=tmp_path)
    fc = pd.read_csv(tmp_path / "forecast_tomorrow.csv")
    assert len(fc) == 96
    assert (fc["p10"] <= fc["p50"]).all() and (fc["p50"] <= fc["p90"]).all()
    assert (fc["p50"] <= cfg["pv"]["ac_limit_kw"]).all()
    skill = {m["model"]: m["skill_pct"] for m in r["metrics"]}
    assert skill["AI (P50)"] > skill["Fizik modeli"]  # AI fizik modelini geçmeli


def _fake_pvod(root, days=60):
    """PVOD biçiminde küçük sahte veri: UTC zaman damgası, MW cinsinden güç."""
    import numpy as np
    root.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"Station_ID": "station99", "Capacity": 1000, "Array_Tilt": "South 33°",
                   "Longitude": 115.0, "Latitude": 38.0}]).to_csv(root / "metadata.csv", index=False)
    t = pd.date_range("2019-03-01 16:00", periods=days * 96, freq="15min")  # UTC
    local_h = ((t.hour + 8) % 24) + t.minute / 60
    sun = np.clip(np.sin((local_h - 6) / 12 * np.pi), 0, None)
    rng = np.random.default_rng(0)
    cloud = np.repeat(rng.uniform(0.6, 1.0, days), 96)[: len(t)]
    pd.DataFrame({
        "date_time": t.strftime("%Y-%m-%d %H:%M:%S"),
        "nwp_globalirrad": 900 * sun * cloud, "nwp_temperature": 15.0,
        "power": 0.8 * sun * cloud,  # MW
    }).to_csv(root / "station99.csv", index=False)


def test_pvod_adapter_converts_time_and_units(cfg, tmp_path):
    from zenith.pvod import load_station
    _fake_pvod(tmp_path)
    df, scfg = load_station(tmp_path, "station99", cfg)
    assert scfg["pv"]["kwp"] == 1000 and scfg["pv"]["tilt_deg"] == 33
    assert df.index.tz.utcoffset(None) == pd.Timedelta(hours=8)
    peak_hour = df.groupby(df.index.hour)["power_kw"].mean().idxmax()
    assert 11 <= peak_hour <= 13  # UTC değil yerel saat: tepe öğlen
    assert df["power_kw"].max() == pytest.approx(800, rel=0.05)  # MW → kW
    assert len(df) % STEPS_PER_DAY == 0  # yalnızca tam günler


def test_backtest_mode_and_conformal(cfg, tmp_path):
    from zenith.pipeline import run_df
    from zenith.pvod import load_station
    _fake_pvod(tmp_path / "pvod")
    df, scfg = load_station(tmp_path / "pvod", "station99", cfg)
    r = run_df(df, scfg, out_dir=tmp_path / "out")
    assert r["backtest"] is True
    assert r["forecast_day"] == str(df.index.normalize().max().date())
    assert len(r["tomorrow"]["actual"]) == 96
    fc = pd.read_csv(tmp_path / "out" / "forecast_tomorrow.csv")
    assert "actual_kw" in fc and (fc["p10"] <= fc["p90"]).all()
