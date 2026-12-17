"""Who may see and act for which student.

This is the only place permissions are decided. Every tool identifies the caller with
identify() and reaches a student or session only through authorize_student(),
resolve_student() or authorize_session(). Identity comes from the top-level caller_id
and role, never from args, so a model cannot widen its own access.
"""

from dataclasses import dataclass

from .data import Dataset, norm_id
from .errors import clarify, forbidden, invalid, not_found

ROLES = ("teen", "parent", "coach")


@dataclass(frozen=True)
class Caller:
    caller_id: str
    role: str
    student_ids: tuple  # the students this caller may see and act for, sorted

    @property
    def is_staff(self) -> bool:
        return self.role == "coach"


def identify(data: Dataset, body: dict) -> Caller:
    caller_id, role = body.get("caller_id"), body.get("role")
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise invalid("caller_id is required: the id of the logged-in user, e.g. ST001, P001 or C01.")
    role = role.strip().lower() if isinstance(role, str) else role
    if role not in ROLES:
        raise invalid(f"role must be one of teen, parent or coach, not {role!r}.")
    caller_id = norm_id(caller_id)

    if role == "teen":
        known = caller_id in data.students
        student_ids = {caller_id}
    elif role == "parent":
        parent = data.parents.get(caller_id)
        known = parent is not None
        # A link counts only if both files agree on it.
        student_ids = {s for s in (parent or {}).get("student_ids", [])
                       if s in data.students and caller_id in data.students[s]["parent_ids"]}
    else:
        coach = data.coaches.get(caller_id)
        known = coach is not None
        student_ids = {s for s in (coach or {}).get("student_ids", [])
                       if s in data.students and data.students[s]["coach_id"] == caller_id}

    if not known:
        raise forbidden(f"{caller_id} is not a known {role}, so the assistant cannot act for this caller.")
    return Caller(caller_id, role, tuple(sorted(student_ids)))


def authorize_student(data: Dataset, caller: Caller, student_id) -> dict:
    """Return the student if the caller may see and act for them."""
    if not isinstance(student_id, str) or not student_id.strip():
        raise invalid("student_id must be a student id such as ST001. Call list_students to find it.")
    student_id = norm_id(student_id)
    student = data.students.get(student_id)
    if student is None:
        raise not_found(f"There is no student with id {student_id}. Call list_students to see the students "
                        "this user can ask about.")
    if student_id not in caller.student_ids:
        raise forbidden(f"This {caller.role} is not linked to student {student_id}, so their information "
                        "is not available and no action can be taken for them. Do not try other ids.")
    return student


def resolve_student(data: Dataset, caller: Caller, args: dict) -> dict:
    """Like authorize_student, but student_id may be left out when there is only one possible student."""
    if args.get("student_id") not in (None, ""):
        return authorize_student(data, caller, args["student_id"])
    if len(caller.student_ids) == 1:
        return data.students[caller.student_ids[0]]
    if not caller.student_ids:
        raise forbidden(f"This {caller.role} is not linked to any student.")
    choices = ", ".join(f"{s} ({data.students[s]['name']})" for s in caller.student_ids)
    raise clarify(f"student_id is needed because this {caller.role} can act for more than one student: "
                  f"{choices}. Ask the user which student they mean.")


def authorize_session(data: Dataset, caller: Caller, session_id) -> dict:
    """Return the session if it belongs to a student the caller may act for."""
    if not isinstance(session_id, str) or not session_id.strip():
        raise invalid("session_id is required, e.g. S001. Call list_sessions to find it.")
    session_id = norm_id(session_id)
    session = data.sessions.get(session_id)
    if session is None:
        raise not_found(f"There is no session with id {session_id}. Call list_sessions with "
                        "status=upcoming to see the student's sessions.")
    if session["student_id"] not in caller.student_ids:
        # Do not name the student: that would tell the caller whose session it is.
        raise forbidden(f"Session {session_id} does not belong to a student this {caller.role} is linked to, "
                        "so it cannot be seen or changed. Do not try other ids.")
    return session
