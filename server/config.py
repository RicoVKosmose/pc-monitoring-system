import os
from pathlib import Path
from dotenv import load_dotenv

# Загружаем .env из корня проекта
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

# Настройки RabbitMQ
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", 5672))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "admin")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "admin123")

# Маршрутизация
EXCHANGE_NAME = os.getenv("EXCHANGE_NAME", "pc_monitor")
METRICS_QUEUE = os.getenv("METRICS_QUEUE", "pc_telemetry")
ALERTS_QUEUE = os.getenv("ALERTS_QUEUE", "pc_alerts")

# Настройки MongoDB
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "pc_monitoring")
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", 30))

# Настройки авторизации и первичного администратора
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
JWT_SECRET = os.getenv("JWT_SECRET", "change-this-secret-key")
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", 24))