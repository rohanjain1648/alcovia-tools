"""The eight tools, and the dispatcher that runs them.

A handler receives the store, the identified caller and the args, and returns the
"data" payload. It reaches students and sessions only through access.py, and builds
every record it returns through views.py.
"""

import re
import sys
import traceback

from .access import authorize_session, identify, resolve_student
from .clock import iso, parse_day_arg, parse_new_start
from .errors import ToolError, invalid, not_found
from .faq import FaqIndex
from .policy import check_reschedule
from .views import faq_view, progress_view, roadmap_view, session_view, student_view

MAX_TEXT = 2000


def list_students(store, caller, args):
    name = args.get("name")
    if name is not None and not isinstance(name, str):
        raise invalid("name must be a string, e.g. \"Aarav\".")
    students = [store.data.students[s] for s in caller.student_ids]  # only ever the caller's own students
    if name and name.strip():
        students = [s for s in students if _name_matches(name, s["name"])]
    return {"students": [student_view(s) for s in students]}


def get_roadmap(store, caller, args):
    student = resolve_student(store.data, caller, args)
    roadmap = store.data.roadmaps.get(student["student_id"])
    if roadmap is None:
        raise not_found(f"{student['name']} ({student['student_id']}) has no roadmap yet; they joined on "
                        f"{student['joined_on']}. Say so, and do not describe goals or milestones for them.")
    return roadmap_view(roadmap, store.data.now.date())


def list_sessions(store, caller, args):
    student = resolve_student(store.data, caller, args)
    status = args.get("status")
    if isinstance(status, str):
        status = status.strip().lower() or None
    if status not in (None, "upcoming", "past"):
        raise invalid(f"status must be \"upcoming\", \"past\" or left out, not {args.get('status')!r}.")
    now = store.data.now
    sessions = sorted((s for s in store.data.sessions.values() if s["student_id"] == student["student_id"]),
                      key=lambda s: (s["start"], s["session_id"]))
    if status == "upcoming":
        sessions = [s for s in sessions if s["start"] > now and s["status"] == "scheduled"]
    elif status == "past":
        sessions = [s for s in sessions if s["start"] <= now]
    return {"sessions": [session_view(s, now) for s in sessions]}


def get_progress(store, caller, args):
    student = resolve_student(store.data, caller, args)
    start, end = parse_day_arg(args.get("from"), "from"), parse_day_arg(args.get("to"), "to")
    if start and end and start > end:
        raise invalid(f"from ({start}) is after to ({end}).")
    entries = [e for e in store.data.progress
               if e["student_id"] == student["student_id"]
               and (start is None or e["date"] >= start) and (end is None or e["date"] <= end)]
    return {"entries": [progress_view(e) for e in entries]}


def search_faqs(store, caller, args):
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        raise invalid("query is required: the user's question in their own words.")
    results = FaqIndex(store.data.faqs).search(query, include_internal=caller.is_staff)
    return {"results": [faq_view(f) for f in results]}


def reschedule_session(store, caller, args):
    session = authorize_session(store.data, caller, args.get("session_id"))
    new_start = parse_new_start(args.get("new_datetime"))
    check_reschedule(store.data, session, new_start, store.reschedules_this_month(session["student_id"]))
    moved = session_view({**session, "start": new_start}, store.data.now)
    store.record(store.next_id("R"), "reschedule_session", caller, session["student_id"],
                 {"session_id": session["session_id"], "new_datetime": iso(new_start)},
                 {"session": moved, "previous_start": iso(session["start"])})
    return {"session": moved}


def escalate_to_coach(store, caller, args):
    student = resolve_student(store.data, caller, args)
    reason = _required_text(args, "reason", max_len=40).lower()
    reason = re.sub(r"[\s-]+", "_", reason)
    if not re.fullmatch(r"[a-z0-9_]+", reason):
        raise invalid("reason must be a short category such as mentor_change or wellbeing_concern; "
                      "put the details in summary.")
    summary = _required_text(args, "summary")
    sid = student["student_id"]
    logged = {"reason": reason, "summary": summary}
    earlier = store.find_action("escalate_to_coach", caller, sid, logged)
    if earlier:
        return {**earlier["result"], "note": "An identical escalation already exists; no second task was created."}
    task = {"task_id": store.next_id("T"), "student_id": sid, "coach_id": student["coach_id"], "reason": reason}
    store.record(task["task_id"], "escalate_to_coach", caller, sid, logged, {"task": task})
    return {"task": task}


def log_feedback(store, caller, args):
    student = resolve_student(store.data, caller, args)
    text = _required_text(args, "text")
    sid = student["student_id"]
    earlier = store.find_action("log_feedback", caller, sid, {"text": text})
    if earlier:
        return {**earlier["result"], "note": "This feedback was already recorded; it was not recorded twice."}
    feedback = {"feedback_id": store.next_id("FB"), "student_id": sid}
    store.record(feedback["feedback_id"], "log_feedback", caller, sid, {"text": text}, {"feedback": feedback})
    return {"feedback": feedback}


TOOLS = {f.__name__: f for f in (list_students, get_roadmap, list_sessions, get_progress, search_faqs,
                                 reschedule_session, escalate_to_coach, log_feedback)}


def call_tool(store, name: str, body) -> dict:
    """Run one tool call and wrap the outcome in the response envelope."""
    try:
        handler = TOOLS.get(name)
        if handler is None:
            raise not_found(f"There is no tool called {name!r}. GET /tools lists the tools.")
        if not isinstance(body, dict):
            raise invalid("The request body must be a JSON object with caller_id, role and args.")
        args = body.get("args") or {}
        if not isinstance(args, dict):
            raise invalid("args must be a JSON object.")
        with store.lock:
            caller = identify(store.data, body)
            return {"ok": True, "data": handler(store, caller, args)}
    except ToolError as error:
        return {"ok": False, "error": {"code": error.code, "message": error.message}}
    except Exception:  # a bug: report it without guessing, and without leaking internals
        traceback.print_exc(file=sys.stderr)
        return {"ok": False, "error": {"code": "invalid_request",
                                       "message": "The tool failed unexpectedly and made no change. Do not retry."}}


def _required_text(args: dict, field: str, max_len: int = MAX_TEXT) -> str:
    value = args.get(field)
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{field} is required and must be non-empty text.")
    value = value.strip()
    if len(value) > max_len:
        raise invalid(f"{field} is {len(value)} characters; the limit is {max_len}.")
    return value


def _name_matches(query: str, name: str) -> bool:
    """Each word of the query must start a word of the name, ignoring case and apostrophes."""
    def words(text):
        return re.sub(r"[^a-z0-9 ]", "", " ".join(text.lower().split())).split()
    wanted, have = words(query), words(name)
    return bool(wanted) and (all(any(w.startswith(q) for w in have) for q in wanted)
                             or "".join(wanted) in "".join(have))
