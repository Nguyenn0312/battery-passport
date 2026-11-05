from __future__ import annotations

import os
from pathlib import Path


class Settings:
    neo4j_uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user: str = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD", "batterypass")
    # Public base URL printed in the QR codes, e.g. https://xxxx.ngrok-free.app
    public_base_url: str = os.getenv("PUBLIC_BASE_URL", "http://localhost:3000").rstrip("/")
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me-in-production-please")
    jwt_hours: int = int(os.getenv("JWT_HOURS", "12"))
    data_dir: Path = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
    export_dir: Path = Path(os.getenv("EXPORT_DIR", "/tmp/battery-passport-exports"))
    # Optional fixed "today" for reproducible scores (YYYY-MM-DD); empty = real date
    reference_date: str = os.getenv("REFERENCE_DATE", "")
    cors_origins: list[str] = [o for o in os.getenv("CORS_ORIGINS", "*").split(",") if o]


settings = Settings()
