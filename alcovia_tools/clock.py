"""Dates and times. The programme runs on IST, and "now" always comes from data/meta.json."""

import re
from datetime import date, datetime, timedelta, timezone

from .errors import clarify, invalid

IST = timezone(timedelta(hours=5, minutes=30))
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DAY_FIRST = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def parse_instant(text: str) -> datetime:
    """Parse an ISO 8601 timestamp ('Z' or any offset) into IST. No offset means IST."""
    moment = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=IST)
    return moment.astimezone(IST)


def iso(moment: datetime) -> str:
    """Format a moment the one way every tool returns times: 2026-12-22T18:00:00+05:30."""
    return moment.astimezone(IST).isoformat(timespec="seconds")


def parse_log_date(text: str) -> date:
    """Dates in progress_logs.json are ISO, except a few typed as DD/MM/YYYY (e.g. 17/12/2026)."""
    match = _DAY_FIRST.match(text.strip())
    if match:
        day, month, year = (int(part) for part in match.groups())
        return date(year, month, day)
    return date.fromisoformat(text.strip())


def parse_new_start(value) -> datetime:
    """Parse the time a user wants a session moved to."""
    example = "2026-12-28T17:30:00+05:30"
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"new_datetime is required: an ISO 8601 date and time such as {example}.")
    text = value.strip()
    if _DATE_ONLY.match(text):
        raise clarify(
            f"new_datetime {text!r} has a date but no time. Ask the user what time they want, "
            f"then call again with a full date and time such as {text}T17:30:00+05:30."
        )
    try:
        return parse_instant(text)
    except ValueError:
        raise invalid(f"new_datetime {text!r} is not an ISO 8601 date and time. Use a form such as {example}.") from None


def parse_day_arg(value, field: str):
    """Parse an optional YYYY-MM-DD argument. A full timestamp is accepted and reduced to its IST date."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise invalid(f"{field} must be a date string in YYYY-MM-DD form, e.g. 2026-12-01.")
    text = value.strip()
    try:
        return date.fromisoformat(text) if _DATE_ONLY.match(text) else parse_instant(text).date()
    except ValueError:
        raise invalid(f"{field} {text!r} is not a valid date. Use YYYY-MM-DD, e.g. 2026-12-01.") from None
