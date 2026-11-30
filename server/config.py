import os

# Настройки RabbitMQ
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", 5672))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "admin")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "admin123")

# Маршрутизация (1 Topic Exchange -> 2 Очереди)
EXCHANGE_NAME = os.getenv("EXCHANGE_NAME", "pc_monitor")
METRICS_QUEUE = os.getenv("METRICS_QUEUE", "pc_telemetry")
ALERTS_QUEUE = os.getenv("ALERTS_QUEUE", "pc_alerts")

# Настройки локальной MongoDB
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "pc_monitoring")

# Сколько дней хранить историю замеров в MongoDB (TTL-индекс)
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", 7))