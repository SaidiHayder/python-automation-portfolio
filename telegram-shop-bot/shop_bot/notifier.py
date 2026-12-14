"""Where messages go: the console (demo) or a Telegram chat (live)."""
from __future__ import annotations

from pathlib import Path


class ConsoleNotifier:
    """Prints messages and keeps a copy in a log file. Used in demo mode."""

    def __init__(self, log_path: Path | None = None):
        self.log_path = log_path
        self.sent: list[str] = []
        if log_path:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text("", encoding="utf-8")

    def send(self, text: str) -> None:
        self.sent.append(text)
        print(text)
        print("-" * 60)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(text + "\n" + "-" * 60 + "\n")


class TelegramNotifier:
    """Sends messages through the Telegram Bot HTTP API.

    The token is passed in from the environment by the caller; it is never
    stored in the code or printed.
    """

    API = "https://api.telegram.org/bot{token}/{method}"

    def __init__(self, token: str, chat_id: str, timeout: int = 15):
        import requests  # imported here so demo mode works without it

        self._requests = requests
        self._token = token
        self.chat_id = chat_id
        self.timeout = timeout

    def call(self, method: str, **params):
        url = self.API.format(token=self._token, method=method)
        # getUpdates long-polls, so the HTTP timeout must be longer than its own timeout
        timeout = self.timeout + int(params.get("timeout", 0))
        response = self._requests.post(url, json=params, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram API error on {method}: {payload.get('description')}")
        return payload["result"]

    def send(self, text: str, chat_id: str | None = None) -> None:
        self.call("sendMessage", chat_id=chat_id or self.chat_id, text=text)
