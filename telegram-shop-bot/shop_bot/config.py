"""Settings, read from environment variables (and an optional .env file).

No secret is ever hard-coded: the Telegram token only comes from the
environment, and demo mode does not need it at all.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path) -> None:
    """Tiny .env loader (KEY=value lines) so we don't need an extra dependency.

    Values already set in the real environment win over the file.
    """
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    output_dir: Path
    telegram_token: str | None
    admin_chat_id: str | None
    low_stock_threshold: int = 5
    high_value_order_tnd: float = 250.0
    delayed_after_hours: int = 24

    @classmethod
    def from_env(cls, data_dir: Path | None = None, output_dir: Path | None = None) -> "Settings":
        load_dotenv(PROJECT_ROOT / ".env")
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        if token in (None, "", "put-your-bot-token-here"):
            token = None
        return cls(
            data_dir=data_dir or PROJECT_ROOT / "data",
            output_dir=output_dir or PROJECT_ROOT / "output",
            telegram_token=token,
            admin_chat_id=os.getenv("ADMIN_CHAT_ID") or None,
            low_stock_threshold=int(os.getenv("LOW_STOCK_THRESHOLD", "5")),
            high_value_order_tnd=float(os.getenv("HIGH_VALUE_ORDER_TND", "250")),
            delayed_after_hours=int(os.getenv("DELAYED_AFTER_HOURS", "24")),
        )
