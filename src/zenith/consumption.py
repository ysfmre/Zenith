"""Fabrika tüketim profili (ilk sürüm: vardiya bazlı).

İrem'den gerçek sayaç verisi geldiğinde load_kw sütunu doğrudan veriden okunur;
bu fonksiyon yalnızca tahmin günü için plan profili üretir.
"""

import numpy as np
import pandas as pd


def load_profile(times: pd.DatetimeIndex, cfg, rng=None, noisy=True) -> np.ndarray:
    c = cfg["consumption"]
    hour = times.hour.to_numpy() + times.minute.to_numpy() / 60
    load = np.full(len(times), float(c["base_kw"]))
    for s in c["shifts"]:
        on = (hour >= s["start_hour"]) & (hour < s["end_hour"])
        load = load + np.where(on, s["kw"], 0.0)

    # Vardiya başında makineler kademeli devreye girer (ilk 30 dk %70)
    for s in c["shifts"]:
        ramp = (hour >= s["start_hour"]) & (hour < s["start_hour"] + 0.5)
        load = np.where(ramp, load - 0.3 * s["kw"], load)

    days = times.normalize()
    sunday = times.dayofweek.to_numpy() == 6
    load = np.where(sunday, c["base_kw"] + (load - c["base_kw"]) * c["sunday_factor"], load)
    holidays = pd.to_datetime(c.get("holidays") or [])
    if len(holidays):
        is_hol = np.isin(days.tz_localize(None).normalize(), holidays)
        load = np.where(is_hol, c["base_kw"], load)

    if noisy:
        rng = rng or np.random.default_rng(0)
        load = load * (1 + rng.normal(0, c["noise_pct"], len(times)))
    return np.maximum(load, 0)
