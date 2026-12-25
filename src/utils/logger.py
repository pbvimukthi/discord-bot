from __future__ import annotations

import sys
from datetime import datetime


class _Colors:
    RESET = "\x1b[0m"
    DIM = "\x1b[2m"
    PINK = "\x1b[38;5;218m"
    CYAN = "\x1b[36m"
    GREEN = "\x1b[32m"
    YELLOW = "\x1b[33m"
    RED = "\x1b[31m"
    MAGENTA = "\x1b[35m"


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


class Logger:
    """Color-coded console logger for Mimi."""

    def info(self, msg: str) -> None:
        print(f"{_Colors.DIM}[{_ts()}]{_Colors.RESET} {_Colors.CYAN}[INFO]{_Colors.RESET} {msg}")

    def success(self, msg: str) -> None:
        print(f"{_Colors.DIM}[{_ts()}]{_Colors.RESET} {_Colors.GREEN}[SUCCESS]{_Colors.RESET} {msg}")

    def warn(self, msg: str) -> None:
        print(f"{_Colors.DIM}[{_ts()}]{_Colors.RESET} {_Colors.YELLOW}[WARN]{_Colors.RESET} {msg}", file=sys.stderr)

    def error(self, msg: str) -> None:
        print(f"{_Colors.DIM}[{_ts()}]{_Colors.RESET} {_Colors.RED}[ERROR]{_Colors.RESET} {msg}", file=sys.stderr)

    def ai(self, msg: str) -> None:
        print(f"{_Colors.DIM}[{_ts()}]{_Colors.RESET} {_Colors.PINK}[MIMI-AI]{_Colors.RESET} {msg}")

    def voice(self, msg: str) -> None:
        print(f"{_Colors.DIM}[{_ts()}]{_Colors.RESET} {_Colors.MAGENTA}[VOICE]{_Colors.RESET} {msg}")


logger = Logger()
