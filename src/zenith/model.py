"""Tahmin modelleri: naif temel → fizik modeli → AI (kantil gradient boosting).

AI modeli fizik modelinin çıktısını girdi olarak alır (hibrit yaklaşım) ve
sistematik hatalarını (ör. toz kirliliği, sıcaklık etkisi) düzeltmeyi öğrenir.
Her kantil (P10/P50/P90) için ayrı model eğitilir → belirsizlik aralığı.

Not: sklearn HistGradientBoostingRegressor kullanıldı (LightGBM ile aynı fikir,
ek kurulum gerektirmiyor). LightGBM'e geçmek için yalnızca _new_model değişir.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import STEP_H, STEPS_PER_DAY
from .solar import physics_forecast

FEATURES = [
    "physics_kw", "clearsky_kw", "cloud_fc", "temp_fc", "elevation", "azimuth",
    "hour_sin", "hour_cos", "doy_sin", "doy_cos",
    "pr_yesterday", "days_since_rain",
]


def build_features(df: pd.DataFrame, cfg) -> pd.DataFrame:
    """Tahmin anında (bir gün önce) bilinen bilgilerden özellik tablosu."""
    phys = physics_forecast(df.index, df["ghi_fc"], df["temp_fc"], cfg)
    X = pd.concat([df, phys], axis=1)
    hour = X.index.hour + X.index.minute / 60
    doy = X.index.dayofyear
    X["hour_sin"], X["hour_cos"] = np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)
    X["doy_sin"], X["doy_cos"] = np.sin(2 * np.pi * doy / 365), np.cos(2 * np.pi * doy / 365)

    # Dünkü performans oranı: ölçülen / fizik modeli (toz ve kayıpları yakalar)
    day = X.index.normalize()
    daily = X.groupby(day).agg(meas=("power_kw", "sum"), phys=("physics_kw", "sum"),
                               cloud=("cloud_fc", "mean"))
    pr = (daily["meas"] / daily["phys"].where(daily["phys"] > 1)).clip(0, 1.5)
    X["pr_yesterday"] = pr.shift(1).ffill().reindex(day).to_numpy()

    # Son kapalı (yağmurlu) günden bu yana geçen gün: toz birikimi için vekil
    rainy = (daily["cloud"] > 0.7).to_numpy()
    since = np.zeros(len(rainy))
    for i in range(1, len(rainy)):
        since[i] = 0 if rainy[i - 1] else since[i - 1] + 1
    X["days_since_rain"] = pd.Series(since, index=daily.index).reindex(day).to_numpy()
    X["persistence_kw"] = persistence(X)  # karşılaştırma için, modele girmez
    return X


def persistence(X: pd.DataFrame) -> pd.Series:
    """Naif temel: yarın = bugün (bir gün kaydırılmış ölçüm)."""
    return X["power_kw"].shift(STEPS_PER_DAY)


def _new_model(q, cfg):
    m = cfg["model"]
    return HistGradientBoostingRegressor(
        loss="quantile", quantile=q, max_iter=m["max_iter"],
        learning_rate=m["learning_rate"], min_samples_leaf=m["min_samples_leaf"],
        random_state=m["seed"])


class QuantileForecaster:
    """Kantil modeller + konformal kalibrasyon (CQR).

    Kantil modeller tek başına aralığı genelde fazla dar verir (özellikle mevsim
    değişince). Eğitim verisinin son `conformal_frac` kadarı kalibrasyona ayrılır:
    orada aralığın dışında kalma payı ölçülür (açık gök gücüne oranla) ve test
    sırasında P10/P90 bu payla genişletilir. P50 değişmez.
    """

    def __init__(self, cfg):
        self.cfg = cfg
        self.quantiles = cfg["model"]["quantiles"]
        self.models = {}
        self.qhat = 0.0

    def _fit_models(self, X):
        day = (X["elevation"] > 0) & X["power_kw"].notna()
        return {q: _new_model(q, self.cfg).fit(X.loc[day, FEATURES], X.loc[day, "power_kw"])
                for q in self.quantiles}

    def _scale(self, X):
        return X["clearsky_kw"].clip(lower=0.05 * self.cfg["pv"]["kwp"])

    def fit(self, X: pd.DataFrame):
        frac = self.cfg["model"].get("conformal_frac", 0)
        days = X.index.normalize().unique()
        if frac and len(days) >= 40:
            cut = days[int(len(days) * (1 - frac))]
            core, cal = X[X.index < cut], X[X.index >= cut]
            self.models = self._fit_models(core)
            p = self._raw_predict(cal)
            m = (cal["elevation"] > 0) & cal["power_kw"].notna()
            y = cal["power_kw"]
            score = (np.maximum(p["p10"] - y, y - p["p90"]) / self._scale(cal))[m]
            level = self.quantiles[-1] - self.quantiles[0]  # 0.8
            self.qhat = float(np.quantile(score, min(1.0, level * (1 + 1 / len(score)))))
        self.models = self._fit_models(X)  # son model: tüm eğitim verisi
        return self

    def _raw_predict(self, X):
        preds = np.column_stack([self.models[q].predict(X[FEATURES]) for q in self.quantiles])
        preds = np.sort(preds, axis=1)  # kantiller çaprazlanmasın: P10 <= P50 <= P90
        cols = [f"p{int(round(q * 100))}" for q in self.quantiles]
        return pd.DataFrame(preds, index=X.index, columns=cols)

    def predict(self, X: pd.DataFrame) -> pd.DataFrame:
        p = self._raw_predict(X)
        if self.qhat > 0:
            w = self.qhat * self._scale(X)
            p["p10"], p["p90"] = p["p10"] - w, p["p90"] + w
        p = p.clip(0, self.cfg["pv"]["ac_limit_kw"])
        p[X["elevation"].to_numpy() <= 0] = 0.0
        return p


def metrics(y_true, y_pred, kwp, daylight) -> dict:
    """Yalnızca gündüz saatlerinde hata (gece sıfırları sonucu yapay iyileştirir)."""
    m = daylight & y_true.notna() & y_pred.notna()
    e = (y_pred[m] - y_true[m]).to_numpy()
    mae, rmse = np.abs(e).mean(), np.sqrt((e ** 2).mean())
    return {"MAE_kW": mae, "RMSE_kW": rmse, "nMAE_pct": 100 * mae / kwp,
            "nRMSE_pct": 100 * rmse / kwp}


def evaluate(X_test, pred, kwp) -> pd.DataFrame:
    daylight = X_test["elevation"] > 0
    y = X_test["power_kw"]
    rows = {
        "Naif (dün = yarın)": metrics(y, X_test["persistence_kw"], kwp, daylight),
        "Fizik modeli": metrics(y, X_test["physics_kw"], kwp, daylight),
        "AI (P50)": metrics(y, pred["p50"], kwp, daylight),
    }
    table = pd.DataFrame(rows).T
    base = table.loc["Naif (dün = yarın)", "RMSE_kW"]
    table["skill_pct"] = 100 * (1 - table["RMSE_kW"] / base)
    m = daylight & y.notna()
    inside = (y[m] >= pred.loc[m, "p10"]) & (y[m] <= pred.loc[m, "p90"])
    table.attrs["coverage_p10_p90"] = 100 * inside.mean()
    table.attrs["test_days"] = int(len(X_test) / STEPS_PER_DAY)
    return table


def daily_energy_kwh(series: pd.Series) -> float:
    return float(series.sum() * STEP_H)
