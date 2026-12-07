import json
import math
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

MODEL_DIR = Path(__file__).resolve().parents[1] / "model"


class InputRangeError(ValueError):
    """The supplied finite values overflow the model's arithmetic."""


@lru_cache(maxsize=1)
def load_model():
    return joblib.load(MODEL_DIR / "model.joblib")


@lru_cache(maxsize=1)
def load_model_info():
    with (MODEL_DIR / "model_info.json").open(encoding="utf-8") as file:
        return json.load(file)


def calculate(x1, x2):
    info = load_model_info()
    values = {"X1": x1, "X2": x2}
    warnings = []
    for item in info["inputs"]:
        name = item["name"]
        low, high = item["min"], item["max"]
        if not low <= values[name] <= high:
            warnings.append(f"{name} вне диапазона обучения ({low:g}–{high:g}).")
    if warnings:
        warnings.append("Точность результата не гарантируется.")
    inputs = [values[name] for name in info["input_order"]]
    try:
        with np.errstate(over="raise", invalid="raise"):
            y = float(load_model().predict([inputs])[0])
    except FloatingPointError as exc:
        raise InputRangeError("Значения слишком велики для расчета. Уменьшите X1 и X2.") from exc
    if not math.isfinite(y):
        raise ValueError("Модель вернула неконечное значение")
    return y, warnings
