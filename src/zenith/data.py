"""Veri katmanı: 15 dakikalık ortak tablo.

Tablonun sütunları (her kaynak bu şemaya çevrilir):
    power_kw      ölçülen AC üretim (hedef değişken; tahmin günü için boş)
    ghi_fc        bir gün önce yayımlanmış hava tahmini: yatay ışınım (W/m²)
    temp_fc       tahmin: hava sıcaklığı (°C)
    cloud_fc      tahmin: bulutluluk (0–1)
    load_kw       fabrika tüketimi (kW)

İki kaynak var:
  * make_demo_data → gerçek veri gelene kadar sentetik veri (açıkça etiketli)
  * load_csv       → PVOD / PVDAQ / fabrika verisi; config'teki sütun eşlemesiyle
"""

from datetime import timedelta, timezone

import numpy as np
import pandas as pd

from . import STEP_MIN, STEPS_PER_DAY
from .consumption import load_profile
from .solar import clearsky_ghi, extraterrestrial, poa_irradiance, pv_power_kw, solar_position

COLUMNS = ["power_kw", "ghi_fc", "temp_fc", "cloud_fc", "load_kw"]


def site_tz(cfg) -> timezone:
    return timezone(timedelta(hours=cfg["site"]["utc_offset_hours"]))


def time_index(start, end_inclusive, cfg) -> pd.DatetimeIndex:
    """start gününün 00:00'ından end gününün 23:45'ine 15 dakikalık eksen."""
    tz = site_tz(cfg)
    first = pd.Timestamp(start).tz_localize(tz)
    last = pd.Timestamp(end_inclusive).tz_localize(tz) + pd.Timedelta(minutes=24 * 60 - STEP_MIN)
    return pd.date_range(first, last, freq=f"{STEP_MIN}min")


def cloud_to_ghi(clearsky, cloud):
    """Kasten–Czeplak: bulutluluğa göre ışınım azalması."""
    return clearsky * (1 - 0.75 * np.power(cloud, 3.4))


def make_demo_data(cfg) -> pd.DataFrame:
    """Gaziantep benzeri iklimde sentetik ama fiziksel olarak tutarlı veri.

    Gerçekte olan:  bulut, sıcaklık, toz kirliliği (yağmurla sıfırlanır) → ölçülen üretim.
    Tahminde olan:  bir gün önceki hava tahmini (hatalı ve daha pürüzsüz).
    Fizik modeli tozu bilmez; AI modelinin düzeltebileceği sistematik hata budur.
    Tahmin günü (end + 1) için ölçüm yoktur.
    """
    d = cfg["demo"]
    rng = np.random.default_rng(d["seed"])
    end_fc = pd.Timestamp(d["end"]) + pd.Timedelta(days=1)
    times = time_index(d["start"], end_fc, cfg)
    n_days = len(times) // STEPS_PER_DAY
    site, pv = cfg["site"], cfg["pv"]

    pos = solar_position(times, site["latitude"], site["longitude"])
    zen, az = pos["zenith"].to_numpy(), pos["azimuth"].to_numpy()
    cs = clearsky_ghi(zen)
    e0 = extraterrestrial(times)
    doy = times.dayofyear.to_numpy()
    hour = times.hour.to_numpy() + times.minute.to_numpy() / 60

    # Günlük hava rejimi: kışın bulutlu gün olasılığı yüksek, yazın düşük; kalıcılık var.
    day_doy = doy[::STEPS_PER_DAY]
    winterness = (np.cos(2 * np.pi * (day_doy - 15) / 365) + 1) / 2  # Ocak 1, Temmuz 0
    p_cloudy = 0.08 + 0.45 * winterness
    regime_mean = {0: 0.05, 1: 0.45, 2: 0.88}  # açık / parçalı / kapalı
    regime_sd = {0: 0.04, 1: 0.18, 2: 0.08}
    regimes = np.zeros(n_days, dtype=int)
    for i in range(n_days):
        if i > 0 and rng.random() < 0.45:
            regimes[i] = regimes[i - 1]
        else:
            r = rng.random()
            regimes[i] = 2 if r < p_cloudy[i] * 0.5 else (1 if r < p_cloudy[i] else 0)

    # Gün içi bulut: AR(1) dalgalanma
    cloud = np.empty(len(times))
    eps = 0.0
    for i in range(n_days):
        m, s = regime_mean[regimes[i]], regime_sd[regimes[i]]
        for k in range(STEPS_PER_DAY):
            eps = 0.92 * eps + rng.normal(0, s * 0.4)
            cloud[i * STEPS_PER_DAY + k] = m + eps
    cloud = np.clip(cloud, 0, 1)

    # Hava tahmini: günlük ortalama hatası + pürüzsüzleştirme (gün içi detayı kaçırır)
    smooth = pd.Series(cloud).rolling(12, center=True, min_periods=1).mean().to_numpy()
    day_err = np.repeat(rng.normal(0.03, 0.12, n_days), STEPS_PER_DAY)
    cloud_fc = smooth + day_err
    # Bazı günlerde tahmin rejimi tamamen ıskalar (ör. açık denir, kapalı gelir)
    miss = rng.random(n_days) < 0.15
    for i in np.flatnonzero(miss):
        wrong = rng.choice([r for r in (0, 1, 2) if r != regimes[i]])
        sl = slice(i * STEPS_PER_DAY, (i + 1) * STEPS_PER_DAY)
        cloud_fc[sl] = regime_mean[wrong] + rng.normal(0, 0.05)
    cloud_fc = np.clip(cloud_fc, 0, 1)

    # Sıcaklık: mevsim + gün içi döngü, bulut serinletir
    temp = (17 + 13 * np.sin(2 * np.pi * (doy - 110) / 365)
            + 6 * np.sin(2 * np.pi * (hour - 9) / 24) - 4 * cloud
            + np.repeat(rng.normal(0, 2, n_days), STEPS_PER_DAY))
    temp_fc = temp + np.repeat(rng.normal(0, 1.5, n_days), STEPS_PER_DAY)

    # Toz kirliliği: kurak günlerde birikir, kapalı (yağmurlu) günde temizlenir
    soil_day = np.zeros(n_days)
    for i in range(1, n_days):
        soil_day[i] = 0.0 if regimes[i - 1] == 2 else min(soil_day[i - 1] + 0.0025, 0.12)
    soiling = np.repeat(soil_day, STEPS_PER_DAY)

    ghi = cloud_to_ghi(cs, cloud)
    poa = poa_irradiance(ghi, zen, az, e0, pv["tilt_deg"], pv["azimuth_deg"], pv["albedo"])
    power = pv_power_kw(poa, temp, pv, extra_loss=soiling)
    power = np.clip(power * (1 + rng.normal(0, 0.015, len(times))), 0, pv["ac_limit_kw"])

    df = pd.DataFrame({
        "power_kw": power,
        "ghi_fc": cloud_to_ghi(cs, cloud_fc),
        "temp_fc": temp_fc,
        "cloud_fc": cloud_fc,
        "load_kw": load_profile(times, cfg, rng=rng),
    }, index=times)
    future = df.index.normalize() > pd.Timestamp(d["end"]).tz_localize(site_tz(cfg))
    df.loc[future, "power_kw"] = np.nan  # tahmin günü: ölçüm yok
    df.loc[future, "load_kw"] = load_profile(df.index[future], cfg, noisy=False)  # plan profili
    df.attrs["source"] = "demo"
    return df


def load_csv(path, mapping: dict, cfg) -> pd.DataFrame:
    """Gerçek veri: CSV'yi ortak şemaya çevirir ve 15 dakikalık eksene oturtur.

    mapping örneği (PVOD için kaynak sütun adları indirildikten sonra yazılır):
        {"time": "date_time", "power_kw": "power", "ghi_fc": "nwp_globalirrad",
         "temp_fc": "nwp_temperature", "cloud_fc": None, "load_kw": None}
    None verilen sütunlar boş kalır; load_kw boşsa config'teki vardiya profili kullanılır.
    """
    raw = pd.read_csv(path)
    t = pd.to_datetime(raw[mapping["time"]])
    if t.dt.tz is None:
        t = t.dt.tz_localize(site_tz(cfg))
    out = pd.DataFrame(index=pd.DatetimeIndex(t))
    for col in COLUMNS:
        src = mapping.get(col)
        out[col] = raw[src].to_numpy() if src else np.nan
    out = out.sort_index().resample(f"{STEP_MIN}min").mean()
    if out["load_kw"].isna().all():
        out["load_kw"] = load_profile(out.index, cfg, noisy=False)
    if out["cloud_fc"].isna().all():
        cs = clearsky_ghi(solar_position(out.index, cfg["site"]["latitude"],
                                         cfg["site"]["longitude"])["zenith"].to_numpy())
        ratio = np.where(cs > 50, out["ghi_fc"].to_numpy() / np.maximum(cs, 1), np.nan)
        out["cloud_fc"] = np.clip(1 - ratio, 0, 1)  # kaba vekil
    out.attrs["source"] = str(path)
    return out
