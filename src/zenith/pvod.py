"""PVOD veri seti adaptörü (10 tesis, Hebei, Çin; 15 dakikalık; 2018–2019).

Kaynak: Yao ve ark. (2021), "A photovoltaic power output dataset: Multi-source
photovoltaic power output dataset with Python toolkit", Solar Energy 230:122–130.
Veri: Science Data Bank, doi:10.11922/sciencedb.01094. Yalnızca bilimsel araştırma
amacıyla kullanılabilir; veri dosyaları repoya eklenmez (data/pvod/ altına konur).

Veriyle ilgili tespitler:
  * date_time UTC'dir (üretim tepe noktası 04:00 UTC = 12:00 yerel). Yerel saate
    (UTC+8) çevrilir; yoksa günler sabah 08:00'de bölünür.
  * power MW, metadata'daki Capacity kW'tır → power × 1000.
  * NWP (nwp_*) meteoroloji servisinin tahminidir; tahmin ufku makalede belirtilmemiştir.
  * Bulutluluk tahmini yoktur; ışınım / açık gök oranından vekil türetilir.
  * Tüketim yoktur: fabrika profili tesis gücüne ölçeklenir (varsayımsal).
"""

import copy
import re
from datetime import timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import STEP_MIN
from .consumption import load_profile
from .solar import clearsky_ghi, solar_position

PVOD_UTC_OFFSET = 8


def station_config(base_cfg: dict, meta_row: pd.Series) -> dict:
    """config.yaml'ı tesisin konumu, gücü ve eğimiyle günceller."""
    cfg = copy.deepcopy(base_cfg)
    kwp = float(meta_row["Capacity"])
    tilt = re.search(r"(\d+(?:\.\d+)?)", str(meta_row["Array_Tilt"]))
    cfg["site"].update({
        "name": f"PVOD {meta_row['Station_ID']} · Hebei, Çin ({kwp / 1000:.1f} MW)".replace(".", ","),
        "latitude": float(meta_row["Latitude"]),
        "longitude": float(meta_row["Longitude"]),
        "utc_offset_hours": PVOD_UTC_OFFSET,
    })
    cfg["pv"].update({
        "kwp": kwp,
        "ac_limit_kw": kwp,  # AC sınırı metadata'da tutarlı değil; kurulu güç alınır
        "tilt_deg": float(tilt.group(1)) if tilt else cfg["pv"]["tilt_deg"],
        "azimuth_deg": 180,  # metadata: "South"
    })
    # Tüketim: 1 MWp'lik demo fabrikası tesis gücüne ölçeklenir (varsayımsal)
    scale = kwp / 1000
    cons = cfg["consumption"]
    cons["base_kw"] = cons["base_kw"] * scale
    cons["shifts"] = [{**s, "kw": s["kw"] * scale} for s in cons["shifts"]]
    cfg["model"]["test_start"] = None  # tarih yerine son %30 test (model.test_frac)
    return cfg


def load_station(root, station_id: str, base_cfg: dict):
    root = Path(root)
    meta = pd.read_csv(root / "metadata.csv").set_index("Station_ID").loc[station_id]
    meta["Station_ID"] = station_id
    cfg = station_config(base_cfg, meta)

    raw = pd.read_csv(root / f"{station_id}.csv")
    t = (pd.to_datetime(raw["date_time"]).dt.tz_localize("UTC")
         .dt.tz_convert(timezone(timedelta(hours=PVOD_UTC_OFFSET))))
    df = pd.DataFrame({
        "power_kw": raw["power"].to_numpy() * 1000,
        "ghi_fc": raw["nwp_globalirrad"].to_numpy(),
        "temp_fc": raw["nwp_temperature"].to_numpy(),
    }, index=pd.DatetimeIndex(t))
    df = df[~df.index.duplicated()].sort_index()

    # Tam günler: ilk ve son yarım günleri at, eksik zaman adımlarını NaN ile doldur
    first = df.index.min().normalize() + pd.Timedelta(days=1)
    last = df.index.max().normalize() - pd.Timedelta(minutes=STEP_MIN)
    full = pd.date_range(first, last, freq=f"{STEP_MIN}min")
    df = df.reindex(full)

    pos = solar_position(df.index, cfg["site"]["latitude"], cfg["site"]["longitude"])
    cs = clearsky_ghi(pos["zenith"].to_numpy())
    ratio = np.where(cs > 50, df["ghi_fc"].to_numpy() / np.maximum(cs, 1), np.nan)
    df["cloud_fc"] = (pd.Series(np.clip(1 - ratio, 0, 1), index=df.index)
                      .groupby(df.index.normalize()).transform("mean").fillna(0.5))
    df["load_kw"] = load_profile(df.index, cfg, noisy=False)  # varsayımsal plan profili
    df.attrs["source"] = f"PVOD {station_id}"
    df.attrs["backtest"] = True
    return df, cfg
