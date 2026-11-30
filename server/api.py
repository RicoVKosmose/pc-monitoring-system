from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional
from bson import ObjectId
from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pymongo import MongoClient, DESCENDING

from config import MONGO_URI, MONGO_DB_NAME
from auth import (
    ensure_initial_admin,
    verify_password,
    create_access_token,
    get_current_user,
    users_col,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_initial_admin()
    yield


app = FastAPI(title="PC Monitoring System API", version="2.1.0", lifespan=lifespan)

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
db = client[MONGO_DB_NAME]
machines_col = db["machines"]
telemetry_col = db["telemetry"]
alerts_col = db["alerts"]

WEB_DIR = Path(__file__).resolve().parent / "web"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

if ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


class LoginRequest(BaseModel):
    username: str
    password: str


def serialize_doc(doc: dict) -> dict:
    """Преобразует ObjectId и datetime для JSON-ответа."""
    result = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            result[k] = str(v)
        elif isinstance(v, datetime):
            if v.tzinfo is None:
                v = v.replace(tzinfo=timezone.utc)
            result[k] = v.isoformat()
        elif isinstance(v, dict):
            result[k] = serialize_doc(v)
        else:
            result[k] = v
    return result


def is_machine_online(last_seen: Optional[datetime], now_utc: datetime) -> bool:
    if not last_seen:
        return False
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    return (now_utc - last_seen) <= timedelta(seconds=15)


# --- HTML-страницы ---

@app.get("/login")
def serve_login_page():
    return FileResponse(str(WEB_DIR / "login.html"))


@app.get("/")
def serve_overview_page():
    return FileResponse(str(WEB_DIR / "index.html"))


@app.get("/machine")
def serve_machine_page():
    return FileResponse(str(WEB_DIR / "machine.html"))


@app.get("/alerts")
def serve_alerts_page():
    return FileResponse(str(WEB_DIR / "alerts.html"))


# --- Эндпоинты авторизации ---

@app.post("/api/auth/login")
def login(data: LoginRequest):
    """Проверяет логин/пароль и выдаёт JWT-токен."""
    user = users_col.find_one({"username": data.username.strip()})
    if not user or not verify_password(data.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")

    if not user.get("is_active", False):
        raise HTTPException(status_code=403, detail="Учётная запись заблокирована")

    token = create_access_token(username=user["username"], role=user.get("role", "operator"))
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user["username"],
        "role": user.get("role", "operator"),
    }


@app.get("/api/auth/me")
def get_me(current_user: dict = Depends(get_current_user)):
    """Возвращает данные текущего авторизованного пользователя."""
    return current_user


# --- Защищённое API: Страница 1 (Общая сводка) ---

@app.get("/api/overview")
def get_overview(current_user: dict = Depends(get_current_user)):
    now_utc = datetime.now(timezone.utc)
    all_machines = list(machines_col.find())

    total = len(all_machines)
    online_count = 0
    cpu_values = []
    ram_values = []

    for m in all_machines:
        if is_machine_online(m.get("last_seen"), now_utc):
            online_count += 1
            lm = m.get("latest_metrics") or {}
            if lm.get("cpu") and "usage_percent" in lm["cpu"]:
                cpu_values.append(lm["cpu"]["usage_percent"])
            if lm.get("memory") and "percent" in lm["memory"]:
                ram_values.append(lm["memory"]["percent"])

    unresolved_alerts = alerts_col.count_documents({"resolved": False})

    return {
        "total_machines": total,
        "online_machines": online_count,
        "offline_machines": total - online_count,
        "avg_cpu_percent": round(sum(cpu_values) / len(cpu_values), 1) if cpu_values else 0.0,
        "avg_ram_percent": round(sum(ram_values) / len(ram_values), 1) if ram_values else 0.0,
        "unresolved_alerts": unresolved_alerts,
    }


@app.get("/api/machines")
def get_machines(current_user: dict = Depends(get_current_user)):
    now_utc = datetime.now(timezone.utc)
    machines = []

    for doc in machines_col.find().sort("hostname", 1):
        item = serialize_doc(doc)
        item["online"] = is_machine_online(doc.get("last_seen"), now_utc)
        item["active_alerts"] = alerts_col.count_documents(
            {"machine_id": doc.get("machine_id"), "resolved": False}
        )
        machines.append(item)

    return {"machines": machines}


# --- Защищённое API: Страница 2 (Детализация по конкретному ПК) ---

@app.get("/api/machines/{machine_id}")
def get_machine_detail(machine_id: str, current_user: dict = Depends(get_current_user)):
    doc = machines_col.find_one({"machine_id": machine_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Узел не найден")

    now_utc = datetime.now(timezone.utc)
    item = serialize_doc(doc)
    item["online"] = is_machine_online(doc.get("last_seen"), now_utc)

    latest_telemetry = telemetry_col.find_one(
        {"machine_id": machine_id}, sort=[("created_at", DESCENDING)]
    )
    if latest_telemetry:
        item["hardware"] = {
            "host": latest_telemetry.get("host", {}),
            "cpu": latest_telemetry.get("cpu", {}),
            "gpu": latest_telemetry.get("gpu", {}),
            "memory": latest_telemetry.get("memory", {}),
            "disk": latest_telemetry.get("disk", {}),
        }

    return item


@app.get("/api/machines/{machine_id}/history")
def get_machine_history(
    machine_id: str,
    range_str: str = Query("15m", alias="range", pattern="^(15m|1h|24h)$"),
    max_points: int = 80,
    current_user: dict = Depends(get_current_user),
):
    now_utc = datetime.now(timezone.utc)
    deltas = {
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "24h": timedelta(hours=24),
    }
    since = now_utc - deltas[range_str]

    cursor = telemetry_col.find(
        {"machine_id": machine_id, "created_at": {"$gte": since}}
    ).sort("created_at", 1)

    raw_records = list(cursor)
    total = len(raw_records)

    if total > max_points:
        step = total / max_points
        sampled = [raw_records[int(i * step)] for i in range(max_points)]
    else:
        sampled = raw_records

    return {"range": range_str, "history": [serialize_doc(doc) for doc in sampled]}


# --- Защищённое API: Страница 3 (Предупреждения) ---

@app.get("/api/alerts/stats")
def get_alerts_stats(current_user: dict = Depends(get_current_user)):
    now_utc = datetime.now(timezone.utc)
    start_of_today = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = now_utc - timedelta(days=7)
    month_ago = now_utc - timedelta(days=30)

    today_count = alerts_col.count_documents({"created_at": {"$gte": start_of_today}})
    week_count = alerts_col.count_documents({"created_at": {"$gte": week_ago}})
    month_count = alerts_col.count_documents({"created_at": {"$gte": month_ago}})
    unresolved_count = alerts_col.count_documents({"resolved": False})

    daily_counts = {}
    for i in range(6, -1, -1):
        day_key = (now_utc - timedelta(days=i)).strftime("%d.%m")
        daily_counts[day_key] = 0

    for doc in alerts_col.find({"created_at": {"$gte": week_ago}}, {"created_at": 1}):
        dt = doc.get("created_at")
        if dt:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            key = dt.strftime("%d.%m")
            if key in daily_counts:
                daily_counts[key] += 1

    return {
        "today": today_count,
        "week": week_count,
        "month": month_count,
        "unresolved": unresolved_count,
        "daily_chart": {
            "labels": list(daily_counts.keys()),
            "values": list(daily_counts.values()),
        },
    }


@app.get("/api/alerts")
def get_alerts(
    machine_id: Optional[str] = None,
    only_unresolved: bool = False,
    limit: int = 50,
    current_user: dict = Depends(get_current_user),
):
    query = {}
    if machine_id:
        query["machine_id"] = machine_id
    if only_unresolved:
        query["resolved"] = False

    cursor = alerts_col.find(query).sort("created_at", DESCENDING).limit(min(limit, 200))
    return {"alerts": [serialize_doc(doc) for doc in cursor]}


@app.post("/api/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: str, current_user: dict = Depends(get_current_user)):
    try:
        oid = ObjectId(alert_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Некорректный ID")

    res = alerts_col.update_one({"_id": oid}, {"$set": {"resolved": True}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Алерт не найден")
    return {"status": "ok"}


@app.post("/api/alerts/resolve-all")
def resolve_all_alerts(
    machine_id: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    query = {"resolved": False}
    if machine_id:
        query["machine_id"] = machine_id
    res = alerts_col.update_many(query, {"$set": {"resolved": True}})
    return {"status": "ok", "modified_count": res.modified_count}