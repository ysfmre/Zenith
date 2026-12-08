"""Firmaya kısa mesaj: "Yarın üretim yapabilecek mi?"

Kural tabanlı ilk sürüm. İrem'in optimizasyonu geldiğinde öneri kısmı
onun çıktısıyla değiştirilir; karar mantığı aynı kalır.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import STEP_H

DAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
             "Eylül", "Ekim", "Kasım", "Aralık"]


@dataclass
class Advice:
    verdict: str          # "EVET" / "KISMEN" / "HAYIR"
    sky: str              # güneşli / parçalı bulutlu / kapalı
    energy_kwh: float     # P50 günlük üretim
    energy_low: float     # P10
    energy_high: float    # P90
    load_kwh: float
    solar_share_pct: float      # tüketimin güneşle karşılanan payı
    surplus_kwh: float          # tüketimi aşan üretim (saatlik mahsuplaşmada değeri düşük)
    window: tuple | None        # en iyi saat aralığı (başlangıç, bitiş)
    window_share_pct: float     # pencere içinde güneşin karşıladığı pay
    message: str


def _fmt(x):
    return f"{x:,.0f}".replace(",", ".")


def _best_window(p50: pd.Series, frac: float):
    """P50'nin tepe değerin `frac` katını aştığı en uzun kesintisiz aralık."""
    if p50.max() <= 0:
        return None
    ok = (p50 >= frac * p50.max()).to_numpy()
    best, start = (0, None, None), None
    for i, v in enumerate(np.append(ok, False)):
        if v and start is None:
            start = i
        if not v and start is not None:
            if i - start > best[0]:
                best = (i - start, start, i - 1)
            start = None
    if best[1] is None:
        return None
    idx = p50.index
    return idx[best[1]], idx[best[2]] + pd.Timedelta(minutes=15)


def advise(day_pred: pd.DataFrame, clearsky_kw: pd.Series, load_kw: pd.Series, cfg) -> Advice:
    a = cfg["advisor"]
    p50 = day_pred["p50"]
    e50 = p50.sum() * STEP_H
    e_cs = clearsky_kw.sum() * STEP_H
    ratio = e50 / e_cs if e_cs > 0 else 0

    if ratio >= a["sunny_ratio"]:
        verdict, sky = "EVET", "güneşli"
    elif ratio >= a["partly_ratio"]:
        verdict, sky = "KISMEN", "parçalı bulutlu"
    else:
        verdict, sky = "HAYIR", "kapalı"

    used = np.minimum(p50, load_kw)
    load_kwh = load_kw.sum() * STEP_H
    share = 100 * used.sum() * STEP_H / load_kwh if load_kwh else 0
    surplus = np.maximum(p50 - load_kw, 0).sum() * STEP_H

    win = _best_window(p50, a["window_frac_of_peak"])
    win_share = 0.0
    if win:
        m = (p50.index >= win[0]) & (p50.index < win[1])
        win_share = 100 * used[m].sum() / load_kw[m].sum()

    d = p50.index[0]
    date_txt = f"{d.day} {MONTHS_TR[d.month - 1]} {DAYS_TR[d.dayofweek]}"
    e_low, e_high = day_pred["p10"].sum() * STEP_H, day_pred["p90"].sum() * STEP_H
    head = {
        "EVET": "Evet, yarın verimli üretim bekleniyor.",
        "KISMEN": "Kısmen, yarın üretim normalin altında kalacak.",
        "HAYIR": "Hayır, yarın düşük üretim bekleniyor.",
    }[verdict]
    lines = [f"Yarın ({date_txt}), {sky}. {head}",
             f"Tahmini üretim: {_fmt(e50)} kWh (olası aralık {_fmt(e_low)}–{_fmt(e_high)} kWh)."]
    if win and verdict != "HAYIR":
        lines.append(f"En verimli saatler {win[0]:%H:%M}–{win[1]:%H:%M}. Bu saatlerde güneş, "
                     f"tüketiminizin %{win_share:.0f}'ini karşılıyor; ağır yükleri bu aralığa alın.")
    else:
        lines.append("Yükleri kaydırmaya değmez; planlanan çalışma düzeniyle devam edin.")
    if surplus > 1:
        lines.append(f"Tüketimi aşan üretim: {_fmt(surplus)} kWh. Bu enerji saatlik "
                     f"mahsuplaşmada düşük değerle şebekeye gider.")

    return Advice(verdict, sky, e50, e_low, e_high, load_kwh, share, surplus, win,
                  win_share, " ".join(lines))
