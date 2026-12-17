"""What a caller sees of each record. A field not copied here never leaves the service.

Where the data contradicts itself, the view says so (status "unconfirmed" plus a note)
instead of choosing one side and presenting it as fact.
"""

from datetime import date, datetime

from .clock import iso
from .policy import in_winter_break


def student_view(student: dict) -> dict:
    return {key: student[key] for key in ("student_id", "name", "grade", "coach_id", "status")}


def session_view(session: dict, now: datetime) -> dict:
    view = {
        "session_id": session["session_id"],
        "student_id": session["student_id"],
        "type": session["type"],
        "mentor_name": session["mentor_name"],
        "start": iso(session["start"]),
        "duration_min": session["duration_min"],
        "status": session["status"],
        "summary": session["summary"],
    }
    if session["status"] == "scheduled" and session["start"] <= now:
        view["status"] = "unconfirmed"
        view["note"] = ("The start time has passed but the record still says scheduled, so it is not confirmed "
                        "whether this session took place. Do not say it happened; the coach can confirm.")
    elif session["status"] == "scheduled" and in_winter_break(session["start"]):
        view["note"] = ("This session falls in the winter break (30 December to 3 January), when the FAQ says no "
                        "sessions run. Tell the user to confirm it with their coach before relying on it.")
    return view


def roadmap_view(roadmap: dict, today: date) -> dict:
    return {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"],
        "goals": [
            {
                "goal_id": goal["goal_id"],
                "title": goal["title"],
                "milestones": [_milestone_view(m, roadmap["updated_at"], today) for m in goal["milestones"]],
            }
            for goal in roadmap["goals"]
        ],
    }


def _milestone_view(milestone: dict, updated_at: str, today: date) -> dict:
    view = {key: milestone[key] for key in ("milestone_id", "title", "status", "due_date")}
    log = milestone.get("contradicted_by")
    if log:
        view["status"] = "unconfirmed"
        view["recorded_status"] = milestone["status"]
        view["note"] = (f"The roadmap (last updated {updated_at}) marks this {milestone['status']}, but a later "
                        f"progress entry ({log['log_id']}, {log['date'].isoformat()}) says: \"{log['text']}\" "
                        "Do not say it is done; suggest checking with the coach.")
    elif milestone["status"] != "done" and date.fromisoformat(milestone["due_date"]) < today:
        view["overdue"] = True
    return view


def progress_view(entry: dict) -> dict:
    return {
        "log_id": entry["log_id"],
        "student_id": entry["student_id"],
        "date": entry["date"].isoformat(),
        "text": entry["text"],
    }


def faq_view(faq: dict) -> dict:
    return {key: faq[key] for key in ("faq_id", "question", "answer", "updated_at")}
