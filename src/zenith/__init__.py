"""Zenith · ertesi gün güneş üretim tahmini (ilk sürüm)."""

from pathlib import Path

import yaml

STEP_MIN = 15
STEPS_PER_DAY = 24 * 60 // STEP_MIN  # 96
STEP_H = STEP_MIN / 60  # 0.25 saat: kW → kWh çevrimi


def load_config(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)
