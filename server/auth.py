import hashlib
import hmac
import os
from datetime import datetime, timezone, timedelta
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pymongo import MongoClient

from config import (
    MONGO_URI,
    MONGO_DB_NAME,
    ADMIN_USER,
    ADMIN_PASSWORD,
    JWT_SECRET,
    JWT_EXPIRE_HOURS,
)

JWT_ALGORITHM = "HS256"
security = HTTPBearer(auto_error=False)

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
db = client[MONGO_DB_NAME]
users_col = db["users"]


def hash_password(password: str) -> str:
    """Создаёт солёный PBKDF2-SHA256 хэш пароля."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Проверяет пароль по солёному хэшу."""
    try:
        salt_hex, dk_hex = stored_hash.split(":")
        salt = bytes.fromhex(salt_hex)
        expected_dk = bytes.fromhex(dk_hex)
        actual_dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
        return hmac.compare_digest(actual_dk, expected_dk)
    except Exception:
        return False


def ensure_initial_admin():
    """Создаёт учётную запись главного администратора при первом запуске, если БД пуста."""
    users_col.create_index("username", unique=True)
    if users_col.count_documents({}) == 0:
        users_col.insert_one(
            {
                "username": ADMIN_USER,
                "password_hash": hash_password(ADMIN_PASSWORD),
                "role": "admin",
                "is_active": True,
                "created_at": datetime.now(timezone.utc),
            }
        )
        print(f"[Auth] Создан первичный администратор: '{ADMIN_USER}'")


def create_access_token(username: str, role: str) -> str:
    """Выпускает подписанный JWT-токен."""
    now_utc = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": now_utc,
        "exp": now_utc + timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """Зависимость FastAPI: проверяет JWT и актуальный статус пользователя в MongoDB."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация",
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        username = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Некорректный токен")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Срок действия сессии истёк")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Недействительный токен")

    # Проверяем в БД, что пользователь не удалён и не заблокирован
    user = users_col.find_one({"username": username})
    if not user or not user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Учётная запись отключена или удалена",
        )

    return {
        "username": user["username"],
        "role": user.get("role", "operator"),
    }