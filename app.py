import threading
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from astrotalk import (
    build_greeting,
    get_birth_sun_info,
    get_daily_reading,
    get_today_sky_data,
    parse_dob,
)

app = FastAPI(title="Daily Horoscope")
INDEX_FILE = Path(__file__).with_name("index.html")
READING_LOCK = threading.Lock()


class HoroscopeRequest(BaseModel):
    name: str
    dob: str


@app.get("/")
def home() -> FileResponse:
    if not INDEX_FILE.exists():
        raise HTTPException(status_code=500, detail="index.html not found next to app.py.")
    return FileResponse(INDEX_FILE)


@app.post("/api/horoscope")
def create_horoscope(payload: HoroscopeRequest) -> dict:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Please enter your name.")

    try:
        dob = parse_dob(payload.dob)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        sun_info = get_birth_sun_info(name, dob)
        sky_data = get_today_sky_data()
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not calculate planetary positions right now.",
        )

    try:
        with READING_LOCK:
            reading = get_daily_reading(sun_info, sky_data)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    planets = [
        line.lstrip("- ").strip()
        for line in sky_data["planets_text"].splitlines()
        if line.strip()
    ]

    return {
        "greeting": build_greeting(name, sun_info["sign"]),
        "sun": sun_info,
        "sky": {
            "timestamp_utc": sky_data["timestamp_utc"],
            "moon_phase": sky_data["moon_phase"],
            "retrograde": sky_data["retrograde_text"],
            "planets": planets,
        },
        "reading": reading.model_dump(),
    }