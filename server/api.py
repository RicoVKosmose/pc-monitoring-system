from datetime import datetime, timezone, timedelta
from pathlib import Path
from bson import ObjectId
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pymongo import MongoClient, DESCENDING

from config import MONGO_URI, MONGO_DB_NAME

app = FastAPI(title="PC Monitoring System API")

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


@app.get("/")
def serve_dashboard():
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Файл server/web/index.html не найден")
    return FileResponse(str(index_file))


@app.get("/api/machines")
def get_machines():
    """Возвращает список всех ПК со статусом Online/Offline."""
    now_utc = datetime.now(timezone.utc)
    machines = []

    for doc in machines_col.find().sort("hostname", 1):
        item = serialize_doc(doc)
        last_seen = doc.get("last_seen")
        if last_seen:
            if last_seen.tzinfo is None:
                last_seen = last_seen.replace(tzinfo=timezone.utc)
            # Считаем ПК онлайн, если данные приходили не позднее 15 секунд назад
            item["online"] = (now_utc - last_seen) <= timedelta(seconds=15)
        else:
            item["online"] = False
        machines.append(item)

    return {"machines": machines}


@app.get("/api/machines/{machine_id}/history")
def get_machine_history(machine_id: str, limit: int = 40):
    """Возвращает последние N замеров для построения графиков."""
    cursor = (
        telemetry_col.find({"machine_id": machine_id})
        .sort("created_at", DESCENDING)
        .limit(min(limit, 200))
    )
    records = [serialize_doc(doc) for doc in cursor]
    records.reverse()  # Разворачиваем в хронологический порядок для графиков
    return {"history": records}


@app.get("/api/alerts")
def get_alerts(limit: int = 30):
    """Возвращает последние критические предупреждения из очереди pc_alerts."""
    cursor = alerts_col.find().sort("created_at", DESCENDING).limit(min(limit, 100))
    return {"alerts": [serialize_doc(doc) for doc in cursor]}


@app.post("/api/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: str):
    """Помечает предупреждение как просмотренное/решённое."""
    try:
        oid = ObjectId(alert_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Некорректный ID")

    res = alerts_col.update_one({"_id": oid}, {"$set": {"resolved": True}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Алерт не найден")
    return {"status": "ok"}