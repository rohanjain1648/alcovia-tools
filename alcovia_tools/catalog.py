"""What GET /tools returns: each tool's name, description and JSON schema for its args.

The reader is the model that decides which tool to call. Every description says when to
use the tool, what to pass, what comes back, and what each error means for the next step.
"""

_IDENTITY = (" The user is identified by the app (caller_id and role outside args); you never pass "
             "identity in args, and a user can only reach their own students: a teen themselves, a parent "
             "their own children, a coach their assigned students.")

_STUDENT_ERRORS = (" Errors: forbidden = this user is not linked to that student (tell them you can't help with "
                   "that student; do not try other ids); not_found = no such student_id; needs_clarification = "
                   "student_id was left out and the user has several students (ask which one).")

_STUDENT_ID = {
    "type": "string",
    "description": "The student's id, e.g. ST001. Get it from list_students if you only know a name.",
}

CATALOG = [
    {
        "name": "list_students",
        "description": (
            "Lists the students this user can ask about or act for. Call it first when you need a student_id, "
            "for example to turn \"my son Kabir\" or \"Aarav\" into an id, or to answer \"which of my children...\". "
            "The optional name filter matches the start of a first name or surname, ignoring case. If several "
            "students match, ask the user which one they mean; never pick one yourself. An empty list means none of "
            "this user's students has that name; say so and do not look further. Returns students[] with "
            "student_id, name, grade, coach_id and status (active, or paused: the programme is on hold)." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional. Part of a student's name, e.g. \"Kabir\"."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_roadmap",
        "description": (
            "Returns a student's roadmap: their goals, and the milestones under each goal with status (done, "
            "in_progress, not_started) and due_date. Use it for \"what's left on the roadmap?\" or \"is the "
            "prototype done?\". updated_at is when the roadmap was last updated. A milestone may carry overdue: "
            "true (due date passed and not done), or status \"unconfirmed\" with a note: the roadmap and a later "
            "progress entry disagree, so tell the user it is unconfirmed and do not call it done. If the student "
            "has no roadmap yet you get not_found: say that, and never describe goals they do not have."
            + _STUDENT_ERRORS + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {"student_id": _STUDENT_ID},
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_sessions",
        "description": (
            "Lists a student's mentor sessions, earliest first; times are ISO 8601 in IST (+05:30). "
            "status=\"upcoming\" returns only sessions still scheduled after now (cancelled ones are left out), so "
            "its first item answers \"when is my next session?\". status=\"past\" returns sessions whose start time "
            "has passed. Leave status out to get all sessions, including cancelled ones. Each session has "
            "session_id (needed by reschedule_session), type, mentor_name, start, duration_min, status and summary "
            "(what was covered, written for the family; null if there is none). status is scheduled, completed, "
            "cancelled, or unconfirmed: the time has passed but the record was never updated, so do not say "
            "whether it happened. When a session has a note, pass it on to the user. To find \"Thursday's "
            "session\", match the date of start; if more than one session fits, ask the user which one."
            + _STUDENT_ERRORS + " invalid_request = status was not upcoming or past." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": _STUDENT_ID,
                "status": {
                    "type": "string",
                    "enum": ["upcoming", "past"],
                    "description": "Optional. upcoming = still to happen; past = start time has passed. "
                                   "Leave out for all sessions.",
                },
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_progress",
        "description": (
            "Returns the dated progress entries the coach logged for a student, earliest first. Use it for "
            "\"how has she been doing this month?\" and quote entries rather than summarising beyond them. from and "
            "to are optional YYYY-MM-DD dates and both are inclusive; leave both out to get every entry. An empty "
            "list means nothing was logged in that range: say so, and do not infer how the student is doing."
            + _STUDENT_ERRORS + " invalid_request = a date is not YYYY-MM-DD, or from is after to." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": _STUDENT_ID,
                "from": {"type": "string", "format": "date", "description": "Optional. First day, e.g. 2026-12-01."},
                "to": {"type": "string", "format": "date", "description": "Optional. Last day, e.g. 2026-12-21."},
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_faqs",
        "description": (
            "Searches the programme FAQ: rescheduling rules, refunds, payments and discounts, breaks and pauses, "
            "workshops, session length, changing mentor, contacting the coach, privacy, certificates. Call it before "
            "stating any programme policy, and pass the user's question in their own words. Results are best match "
            "first: answer from the first result, and treat later ones as related reading. Only the current version "
            "of each policy is returned; updated_at says when it last changed. An empty results list means the FAQ "
            "does not answer the question: say you don't know and suggest asking the coach; never guess a policy. "
            "Errors: invalid_request = query was empty." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1,
                          "description": "The user's question, e.g. \"how long is a mentor session\"."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reschedule_session",
        "description": (
            "Moves one upcoming session to a new date and time. This changes a real family's schedule, so call it "
            "only after the user has asked to move that specific session and has confirmed the exact new date and "
            "time. Get session_id from list_sessions with status=\"upcoming\". The rules are checked for you; the "
            "move is refused if the session is not scheduled or its time has passed; if it starts less than 12 "
            "hours from now; if the student has already rescheduled 3 sessions this month; or if the new time is "
            "less than 12 hours away, falls in the winter break (30 December to 3 January), overlaps a workshop "
            "(2nd and 4th Saturday, 11 AM to 1 PM IST) or overlaps another session of the student or the mentor. "
            "Returns the updated session; later list_sessions calls show the new time. Errors: forbidden = not "
            "allowed (the user is not linked to this session, the 12-hour notice has passed, or the monthly limit "
            "is used): do not retry; explain, and offer escalate_to_coach. invalid_request = this session or this "
            "new time cannot be used: tell the user why and ask for another time. needs_clarification = ask the "
            "user (e.g. for a time when only a date was given). not_found = unknown session_id." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "The session to move, e.g. S001, from list_sessions."},
                "new_datetime": {
                    "type": "string",
                    "format": "date-time",
                    "description": "New start in ISO 8601 with offset, e.g. 2026-12-28T17:30:00+05:30. "
                                   "A time without an offset is read as IST.",
                },
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "Creates a follow-up task for the student's own coach (chosen from the student's record; you cannot pick "
            "another coach). Use it when a person has to act: something the tools cannot do (changing mentor, a "
            "reschedule that was refused, payment or refund questions), a complaint that needs a response, or any "
            "worry about the student's wellbeing or safety. Confirm with the user before calling. Sends no message "
            "to anyone; the coach sees the task. reason is a short category: mentor_change, schedule_change, "
            "wellbeing_concern, progress_concern, complaint, payment, other. summary must let the coach act without "
            "reading the chat: who asked, what they want, and any constraints, in the user's terms. Returns the task "
            "(task_id, student_id, coach_id, reason). Repeating an identical escalation returns the existing task, "
            "with a note, instead of creating a second one." + _STUDENT_ERRORS
            + " invalid_request = reason or summary missing, or reason is not a short category." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": _STUDENT_ID,
                "reason": {
                    "type": "string",
                    "maxLength": 40,
                    "pattern": "^[a-z0-9_]+$",
                    "description": "Short category, e.g. mentor_change, schedule_change, wellbeing_concern, "
                                   "progress_concern, complaint, payment, other.",
                },
                "summary": {"type": "string", "minLength": 1, "maxLength": 2000,
                            "description": "What happened and what is wanted, in 1-4 sentences."},
            },
            "required": ["student_id", "reason", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_feedback",
        "description": (
            "Records feedback or a complaint about the programme (a session, a mentor, a workshop, the app) for the "
            "Alcovia team to review. Use it when the user wants to share an opinion; if they also need someone to "
            "act or reply, use escalate_to_coach as well. Pass the feedback in the user's own words and add nothing "
            "they did not say. Sends nothing to anyone. Returns the feedback_id. Identical feedback from the same "
            "user is recorded once; a repeat returns the same id with a note." + _STUDENT_ERRORS
            + " invalid_request = text missing or over 2000 characters." + _IDENTITY
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": _STUDENT_ID,
                "text": {"type": "string", "minLength": 1, "maxLength": 2000,
                         "description": "The feedback, in the user's words."},
            },
            "required": ["student_id", "text"],
            "additionalProperties": False,
        },
    },
]
