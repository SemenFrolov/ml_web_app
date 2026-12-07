import logging
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import database, model
from app.schemas import CalculationInput, CalculationResponse, CalculationResult

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
logger = logging.getLogger(__name__)
app = FastAPI(title="ML-калькулятор")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    fields = {}
    for issue in exc.errors():
        name = issue["loc"][-1] if issue["loc"] else None
        if name not in ("x1", "x2"):
            continue
        if issue["type"] == "missing":
            fields[name] = f"Введите {name.upper()}."
        else:
            fields[name] = str(issue.get("ctx", {}).get("error", "Введите конечное число"))
    detail = "Проверьте выделенные поля." if fields else "Некорректные входные данные."
    return JSONResponse(status_code=422, content={"detail": detail, "fields": fields})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/calculate", response_model=CalculationResponse)
def calculate(data: CalculationInput):
    try:
        y, warnings = model.calculate(data.x1, data.x2)
    except model.InputRangeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        logger.exception("Ошибка расчета модели")
        raise HTTPException(status_code=500, detail="Не удалось выполнить расчет модели.")
    try:
        result = database.save_calculation(data.x1, data.x2, y, bool(warnings))
    except sqlite3.Error:
        logger.exception("Ошибка сохранения расчета")
        raise HTTPException(status_code=500, detail="Не удалось сохранить результат в базе данных.")
    return {**result, "warnings": warnings}


@app.get("/api/history", response_model=list[CalculationResult])
def history():
    try:
        return database.get_history()
    except sqlite3.Error:
        logger.exception("Ошибка получения истории")
        raise HTTPException(status_code=500, detail="Не удалось загрузить историю расчетов.")


@app.delete("/api/history")
def clear_history():
    try:
        return {"deleted": database.clear_history()}
    except sqlite3.Error:
        logger.exception("Ошибка очистки истории")
        raise HTTPException(status_code=500, detail="Не удалось очистить историю расчетов.")
