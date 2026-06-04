from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'platform.db'}")
REDACTED_CREDENTIAL_NAME = os.getenv("REDACTED_CREDENTIAL_NAME", "aidt-jwt-secret-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_ACCESS_EXPIRE_MINUTES = 60
JWT_REFRESH_EXPIRE_DAYS = 7
API_KEY = <REDACTED_CREDENTIAL>
APP_PORT = int(os.getenv("APP_PORT", "38765"))

DEEPSEEK_API_KEY = <REDACTED_CREDENTIAL>
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
