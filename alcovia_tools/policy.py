"""Programme rules for moving a session. Every rule comes from the data, and cites where.

forbidden       = the programme does not allow this change (do not retry; offer the coach).
invalid_request = this session or this new time cannot be used (pick another).
"""

from datetime import datetime, timedelta

from .clock import IST, iso
from .data import Dataset
from .errors import forbidden, invalid

# FAQ F017 (updated 2026-09-01) replaces F002 (2025-08-10), which said 24 hours and 2 a month.
NOTICE = timedelta(hours=12)
MONTHLY_LIMIT = 3


def in_winter_break(moment: datetime) -> bool:
    """FAQ F016: there are no sessions from 30 December to 3 January."""
    day = moment.astimezone(IST).date()
    return (day.month, day.day) >= (12, 30) or (day.month, day.day) <= (1, 3)


def _overlaps(start_a: datetime, minutes_a: int, start_b: datetime, minutes_b: int) -> bool:
    return start_a < start_b + timedelta(minutes=minutes_b) and start_b < start_a + timedelta(minutes=minutes_a)


def _clashes_with_workshop(start: datetime, minutes: int) -> bool:
    """FAQ F009: workshops run on the 2nd and 4th Saturday of each month, 11 AM to 1 PM IST."""
    local = start.astimezone(IST)
    if local.weekday() != 5 or (local.day - 1) // 7 + 1 not in (2, 4):
        return False
    workshop = local.replace(hour=11, minute=0, second=0, microsecond=0)
    return _overlaps(local, minutes, workshop, 120)


def check_reschedule(data: Dataset, session: dict, new_start: datetime, used_this_month: int) -> None:
    """Raise a ToolError if this session may not be moved to new_start. Return None if it may."""
    now, sid, start = data.now, session["session_id"], session["start"]

    # The session itself.
    if session["status"] != "scheduled":
        raise invalid(f"Session {sid} is {session['status']}, so it cannot be rescheduled.")
    if start <= now:
        raise invalid(f"Session {sid} was due at {iso(start)}, which has passed, so it cannot be rescheduled. "
                      "Its record was never updated; the coach can say whether it took place.")
    if start - now < NOTICE:
        raise forbidden(f"Session {sid} starts at {iso(start)}, less than 12 hours from now. Sessions can only "
                        "be rescheduled with at least 12 hours' notice (FAQ F017). Offer to escalate to the coach.")
    if used_this_month >= MONTHLY_LIMIT:
        raise forbidden(f"This student has already rescheduled {used_this_month} sessions this month, and the "
                        f"limit is {MONTHLY_LIMIT} (FAQ F017). Offer to escalate to the coach.")

    # The new time.
    if new_start == start:
        raise invalid(f"Session {sid} is already at {iso(start)}. Nothing was changed.")
    if new_start - now < NOTICE:
        raise invalid(f"The new time {iso(new_start)} is in the past or less than 12 hours from now "
                      f"({iso(now)}). Ask the user for a time at least 12 hours ahead.")
    if in_winter_break(new_start):
        raise invalid(f"The new time {iso(new_start)} is in the winter break (30 December to 3 January), when "
                      "no sessions run (FAQ F016). Ask the user for another date.")
    if _clashes_with_workshop(new_start, session["duration_min"]):
        raise invalid(f"The new time {iso(new_start)} clashes with the programme workshop (2nd and 4th "
                      "Saturday, 11 AM to 1 PM IST, FAQ F009). Ask the user for another time.")
    for other in data.sessions.values():
        if other is session or other["status"] != "scheduled":
            continue
        if not _overlaps(new_start, session["duration_min"], other["start"], other["duration_min"]):
            continue
        if other["student_id"] == session["student_id"]:
            raise invalid(f"The new time clashes with the student's session {other['session_id']} at "
                          f"{iso(other['start'])}. Ask the user for another time.")
        if other["mentor_id"] == session["mentor_id"]:
            raise invalid(f"{session['mentor_name']} already has another session at that time. "
                          "Ask the user for another time.")
