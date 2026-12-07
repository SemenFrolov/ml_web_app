import math
import re

from pydantic import BaseModel, ConfigDict, field_validator


NUMBER_PATTERN = re.compile(r"[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?")
INPUT_LIMIT = 1_000_000


class CalculationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x1: float
    x2: float

    @field_validator("x1", "x2", mode="before")
    @classmethod
    def validate_number(cls, value):
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError("Введите конечное число")
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Введите число")
            if len(value) > 64:
                raise ValueError("Не более 64 символов в числе")
            if not NUMBER_PATTERN.fullmatch(value):
                raise ValueError("Введите число, например 20,5")
            value = value.replace(",", ".")
        try:
            number = float(value)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Введите конечное число")
        if not math.isfinite(number):
            raise ValueError("Введите конечное число")
        if not -INPUT_LIMIT <= number <= INPUT_LIMIT:
            raise ValueError("Введите число от -1 000 000 до 1 000 000 включительно.")
        return number


class CalculationResult(BaseModel):
    id: int
    created_at: str
    x1: float
    x2: float
    y: float
    is_out_of_range: bool


class CalculationResponse(CalculationResult):
    warnings: list[str]
