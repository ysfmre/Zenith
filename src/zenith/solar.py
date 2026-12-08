"""Güneş geometrisi ve PV güç modeli (fizik tabanlı temel model).

Bağımlılık olmadan numpy ile yazıldı. İleride pvlib ile değiştirilebilir:
solar_position → pvlib.solarposition, clearsky_ghi → pvlib Ineichen,
poa_irradiance → pvlib.irradiance.get_total_irradiance.
Zaman damgaları 15 dakikalık aralığın BAŞLANGICINI gösterir; geometri
aralığın ortasında (+7,5 dk) hesaplanır.
"""

import numpy as np
import pandas as pd

from . import STEP_MIN

SOLAR_CONST = 1367.0  # W/m²


def solar_position(times: pd.DatetimeIndex, lat: float, lon: float) -> pd.DataFrame:
    """NOAA yaklaşımıyla zenit, azimut (kuzeyden saat yönünde) ve yükseklik açısı."""
    mid = times + pd.Timedelta(minutes=STEP_MIN / 2)
    t = mid.tz_convert("UTC")
    doy = t.dayofyear.to_numpy()
    hour = t.hour.to_numpy() + t.minute.to_numpy() / 60
    g = 2 * np.pi / 365 * (doy - 1 + (hour - 12) / 24)
    eqtime = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                       - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g)
            - 0.006758 * np.cos(2 * g) + 0.000907 * np.sin(2 * g)
            - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    true_solar_min = hour * 60 + eqtime + 4 * lon
    ha = np.deg2rad(true_solar_min / 4 - 180)
    latr = np.deg2rad(lat)
    cosz = np.clip(np.sin(latr) * np.sin(decl) + np.cos(latr) * np.cos(decl) * np.cos(ha), -1, 1)
    zen = np.arccos(cosz)
    cos_az = (np.sin(decl) - np.sin(latr) * cosz) / (np.cos(latr) * np.maximum(np.sin(zen), 1e-6))
    az = np.arccos(np.clip(cos_az, -1, 1))
    az = np.where(ha > 0, 2 * np.pi - az, az)
    return pd.DataFrame(
        {"zenith": np.rad2deg(zen), "azimuth": np.rad2deg(az), "elevation": 90 - np.rad2deg(zen)},
        index=times,
    )


def extraterrestrial(times: pd.DatetimeIndex) -> np.ndarray:
    doy = times.dayofyear.to_numpy()
    return SOLAR_CONST * (1 + 0.033 * np.cos(2 * np.pi * doy / 365))


def clearsky_ghi(zenith_deg: np.ndarray) -> np.ndarray:
    """Haurwitz açık gök modeli (W/m²)."""
    cosz = np.cos(np.deg2rad(zenith_deg))
    with np.errstate(divide="ignore", over="ignore"):
        ghi = 1098 * cosz * np.exp(-0.057 / cosz)
    return np.where(cosz > 0, ghi, 0.0)


def decompose_erbs(ghi, zenith_deg, e0):
    """GHI'yi doğrudan (DNI) ve yaygın (DHI) bileşenlere ayırır (Erbs modeli)."""
    cosz = np.cos(np.deg2rad(zenith_deg))
    valid = cosz > 0.065  # ufka çok yakın açılarda bölmeyi önle
    kt = np.where(valid, ghi / np.maximum(e0 * cosz, 1e-6), 0)
    kt = np.clip(kt, 0, 1)
    kd = np.where(kt <= 0.22, 1 - 0.09 * kt,
         np.where(kt <= 0.80,
                  0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4,
                  0.165))
    dhi = np.where(valid, kd * ghi, ghi)
    dni = np.where(valid, (ghi - dhi) / np.maximum(cosz, 1e-6), 0)
    return np.maximum(dni, 0), np.maximum(dhi, 0)


def poa_irradiance(ghi, zenith_deg, azimuth_deg, e0, tilt_deg, panel_az_deg, albedo):
    """Panel yüzeyine düşen ışınım (izotropik gök modeli)."""
    dni, dhi = decompose_erbs(ghi, zenith_deg, e0)
    z, a = np.deg2rad(zenith_deg), np.deg2rad(azimuth_deg)
    b, pa = np.deg2rad(tilt_deg), np.deg2rad(panel_az_deg)
    cos_aoi = np.cos(z) * np.cos(b) + np.sin(z) * np.sin(b) * np.cos(a - pa)
    beam = dni * np.maximum(cos_aoi, 0)
    sky = dhi * (1 + np.cos(b)) / 2
    ground = ghi * albedo * (1 - np.cos(b)) / 2
    return np.where(zenith_deg < 90, beam + sky + ground, 0.0)


def pv_power_kw(poa, t_air_c, pv: dict, extra_loss=0.0) -> np.ndarray:
    """POA ışınımı ve hava sıcaklığından AC güç (kW)."""
    t_cell = t_air_c + poa * (pv["noct_c"] - 20) / 800
    p_dc = pv["kwp"] * poa / 1000 * (1 + pv["temp_coeff_per_c"] * (t_cell - 25))
    p_ac = p_dc * (1 - pv["system_losses"]) * (1 - extra_loss)
    return np.clip(p_ac, 0, pv["ac_limit_kw"])


def physics_forecast(times, ghi, t_air, cfg) -> pd.DataFrame:
    """Hava tahmininden fizik tabanlı üretim tahmini + yardımcı geometri sütunları."""
    site, pv = cfg["site"], cfg["pv"]
    pos = solar_position(times, site["latitude"], site["longitude"])
    e0 = extraterrestrial(times)
    cs = clearsky_ghi(pos["zenith"].to_numpy())
    poa = poa_irradiance(np.asarray(ghi), pos["zenith"].to_numpy(), pos["azimuth"].to_numpy(),
                         e0, pv["tilt_deg"], pv["azimuth_deg"], pv["albedo"])
    poa_cs = poa_irradiance(cs, pos["zenith"].to_numpy(), pos["azimuth"].to_numpy(),
                            e0, pv["tilt_deg"], pv["azimuth_deg"], pv["albedo"])
    return pd.DataFrame({
        "elevation": pos["elevation"].to_numpy(),
        "azimuth": pos["azimuth"].to_numpy(),
        "clearsky_ghi": cs,
        "poa_fc": poa,
        "physics_kw": pv_power_kw(poa, np.asarray(t_air), pv),
        "clearsky_kw": pv_power_kw(poa_cs, np.asarray(t_air), pv),
    }, index=times)
