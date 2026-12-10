"""Non-secret configuration for the local engineering skeleton."""
from dataclasses import dataclass
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
APP_VERSION = "0.1.0"


@dataclass(frozen=True)
class Config:
    root: Path = ROOT
    log_path: Path = ROOT / "logs" / "events.jsonl"
    db_path: Path = ROOT / "data" / "restaurant.sqlite3"
    max_json_bytes: int = 65536
    zone_name: str = "Asia/Yekaterinburg"

    @property
    def zone(self):
        return ZoneInfo(self.zone_name)

    @classmethod
    def from_env(cls):
        path = os.environ.get("LESSON08_LOG_PATH")
        db = os.environ.get("LESSON08_DB_PATH")
        return cls(log_path=Path(path).resolve() if path else ROOT / "logs" / "events.jsonl",
                   db_path=Path(db).resolve() if db else ROOT / "data" / "restaurant.sqlite3")
