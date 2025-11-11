import os, time, requests
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI

KEY = os.getenv("OPENWEATHER_KEY")

LOCATIONS = [
    {"state": "Bayelsa", "lat": 4.924, "lon": 6.264},
    {"state": "Benue", "lat": 7.190, "lon": 8.130},
    {"state": "Lagos", "lat": 6.524, "lon": 3.379},
]

app = FastAPI()
@app.get("/ping")
def ping():
    return {"ok": True}
LATEST = {"generated_at": None, "advisories": []}

import requests
from datetime import datetime, timedelta, timezone

def get_onecall(lat, lon):
    url = "https://api.openweathermap.org/data/3.0/onecall"
    return requests.get(url, params={"lat": lat, "lon": lon, "appid": KEY, "units": "metric"}, timeout=20)

def get_forecast3h(lat, lon):
    url = "https://api.openweathermap.org/data/2.5/forecast"
    return requests.get(url, params={"lat": lat, "lon": lon, "appid": KEY, "units": "metric"}, timeout=20)

def six_hour_precip_onecall(hourly):
    mm = 0.0
    for h in hourly[:6]:
        mm += float(h.get("rain", {}).get("1h", 0.0)) + float(h.get("snow", {}).get("1h", 0.0))
    return round(mm, 1)

def six_hour_precip_3h(blocks):
    mm = 0.0
    for b in blocks[:2]:  # 2 × 3h = 6h
        mm += float(b.get("rain", {}).get("3h", 0.0)) + float(b.get("snow", {}).get("3h", 0.0))
    return round(mm, 1)

def thunder_prob_onecall(hourly):
    hits = 0
    for h in hourly[:6]:
        for w in h.get("weather", []):
            if 200 <= int(w.get("id", 0)) < 300:
                hits += 1; break
    return round(hits/6, 2)

def classify(mm):
    if mm < 5: return "LOW"
    if mm < 20: return "MODERATE"
    if mm < 50: return "HIGH"
    return "SEVERE"

def build_advisory(state, lat, lon, mm, thunder, provider):
    now = datetime.now(timezone.utc)
    return {
        "state": state, "lat": lat, "lon": lon,
        "window_start": now.isoformat(),
        "window_end": (now + timedelta(hours=6)).isoformat(),
        "precip_mm_window": mm,
        "prob_thunder": thunder,
        "risk_level": classify(mm),
        "recommendation": [
            "Avoid flood-prone routes; never wade through moving water.",
            "Move valuables/electronics above floor level; prepare a go-bag."
        ],
        "expires_at": (now + timedelta(hours=8)).isoformat(),
        "source": provider
    }

def refresh_all():
    advisories = []
    for loc in LOCATIONS:
        r = get_onecall(loc["lat"], loc["lon"])
        provider = "OpenWeather One Call 3.0"
        if r.status_code == 200 and r.headers.get("content-type","").startswith("application/json"):
            data = r.json()
            hourly = data.get("hourly", [])
            mm = six_hour_precip_onecall(hourly)
            thunder = thunder_prob_onecall(hourly) if hourly else 0.0
        else:
            r = get_forecast3h(loc["lat"], loc["lon"])
            r.raise_for_status()
            provider = "OpenWeather 5-day/3h"
            data = r.json()
            mm = six_hour_precip_3h(data.get("list", []))
            thunder = 0.0
        advisories.append(build_advisory(loc["state"], loc["lat"], loc["lon"], mm, thunder, provider))
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "advisories": advisories}

@app.get("/advisories/latest")
def latest():
    global LATEST
    if not LATEST["advisories"]:
        LATEST = refresh_all()
    return LATEST

@app.get("/run/pull")
def run_pull():
    global LATEST
    LATEST = refresh_all()
    return {"status": "ok", "count": len(LATEST["advisories"])}
# (rest of your app code below)