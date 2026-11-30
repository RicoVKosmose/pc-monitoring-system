import json
import time
from datetime import datetime, timezone
import pika
from pymongo import MongoClient, ASCENDING, DESCENDING

from config import (
    RABBITMQ_HOST,
    RABBITMQ_PORT,
    RABBITMQ_USER,
    RABBITMQ_PASS,
    EXCHANGE_NAME,
    METRICS_QUEUE,
    ALERTS_QUEUE,
    MONGO_URI,
    MONGO_DB_NAME,
    RETENTION_DAYS,
)


def init_mongo():
    """Подключается к MongoDB и настраивает индексы для всех коллекций."""
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    db = client[MONGO_DB_NAME]

    telemetry_col = db["telemetry"]
    machines_col = db["machines"]
    alerts_col = db["alerts"]

    # Индексы для истории замеров + автоочистка старых записей (TTL)
    telemetry_col.create_index([("machine_id", ASCENDING), ("created_at", DESCENDING)])
    telemetry_col.create_index("created_at", expireAfterSeconds=RETENTION_DAYS * 86400)

    # Уникальный индекс по machine_id в реестре подключённых ПК
    machines_col.create_index("machine_id", unique=True)

    # Индексы для журнала предупреждений (алертов)
    alerts_col.create_index([("created_at", DESCENDING)])
    alerts_col.create_index([("machine_id", ASCENDING), ("created_at", DESCENDING)])

    print(f"[MongoDB] Подключено к {MONGO_URI} (БД: {MONGO_DB_NAME})")
    return telemetry_col, machines_col, alerts_col


def start_consumer():
    telemetry_col, machines_col, alerts_col = init_mongo()

    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    params = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=30,
    )

    def on_telemetry(ch, method, properties, body):
        """Обрабатывает общий поток метрик (ключ telemetry.#)."""
        try:
            data = json.loads(body.decode("utf-8"))
            machine_id = data.get("machine_id")
            if not machine_id:
                ch.basic_ack(delivery_tag=method.delivery_tag)
                return

            now_utc = datetime.now(timezone.utc)
            data["created_at"] = now_utc

            # 1. Сохраняем точку в историю замеров
            telemetry_col.insert_one(data)

            # 2. Обновляем карточку ПК (текущий статус и свежие показатели)
            host_info = data.get("host", {})
            machines_col.update_one(
                {"machine_id": machine_id},
                {
                    "$set": {
                        "machine_id": machine_id,
                        "hostname": host_info.get("hostname", "Unknown"),
                        "os": host_info.get("os", "Unknown"),
                        "last_seen": now_utc,
                        "latest_metrics": {
                            "cpu": data.get("cpu"),
                            "gpu": data.get("gpu"),
                            "memory": data.get("memory"),
                            "disk": data.get("disk"),
                            "network": data.get("network"),
                        },
                    }
                },
                upsert=True,
            )

            ch.basic_ack(delivery_tag=method.delivery_tag)
            print(
                f"[Telemetry] {host_info.get('hostname')} | "
                f"CPU: {data['cpu']['usage_percent']}% | RAM: {data['memory']['percent']}%"
            )
        except Exception as e:
            print(f"[Telemetry] Ошибка записи в БД: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            time.sleep(1)

    def on_alert(ch, method, properties, body):
        """Обрабатывает критические предупреждения (ключ telemetry.alert)."""
        try:
            data = json.loads(body.decode("utf-8"))
            alerts_list = data.get("alerts", [])
            if alerts_list:
                host_info = data.get("host", {})
                alert_doc = {
                    "machine_id": data.get("machine_id"),
                    "hostname": host_info.get("hostname", "Unknown"),
                    "reasons": alerts_list,
                    "created_at": datetime.now(timezone.utc),
                    "resolved": False,
                }
                alerts_col.insert_one(alert_doc)
                print(f"[ALERT!] {host_info.get('hostname')}: {', '.join(alerts_list)}")

            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            print(f"[Alert] Ошибка записи алерта: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            time.sleep(1)

    while True:
        try:
            connection = pika.BlockingConnection(params)
            channel = connection.channel()

            # Объявляем Topic Exchange
            channel.exchange_declare(
                exchange=EXCHANGE_NAME,
                exchange_type="topic",
                durable=True,
            )

            # Очередь 1: все метрики
            channel.queue_declare(queue=METRICS_QUEUE, durable=True)
            channel.queue_bind(
                exchange=EXCHANGE_NAME,
                queue=METRICS_QUEUE,
                routing_key="telemetry.#",
            )

            # Очередь 2: только предупреждения
            channel.queue_declare(queue=ALERTS_QUEUE, durable=True)
            channel.queue_bind(
                exchange=EXCHANGE_NAME,
                queue=ALERTS_QUEUE,
                routing_key="telemetry.alert",
            )

            channel.basic_qos(prefetch_count=10)
            channel.basic_consume(queue=METRICS_QUEUE, on_message_callback=on_telemetry)
            channel.basic_consume(queue=ALERTS_QUEUE, on_message_callback=on_alert)

            print(f"[Consumer] Слушаем '{METRICS_QUEUE}' и '{ALERTS_QUEUE}' (Ctrl+C для выхода)...")
            channel.start_consuming()
        except KeyboardInterrupt:
            print("\n[Consumer] Остановлен пользователем.")
            break
        except Exception as e:
            print(f"[Consumer] Потеряна связь с RabbitMQ ({e}). Переподключение через 5 сек...")
            time.sleep(5)


if __name__ == "__main__":
    start_consumer()