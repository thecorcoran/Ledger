"""One source for today's date, in local (Olympia) time."""

from datetime import datetime
from zoneinfo import ZoneInfo


def today() -> str:
    """Returns today's date as YYYY-MM-DD in America/Los_Angeles."""
    return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
