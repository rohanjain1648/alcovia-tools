"""Loads data/*.json and cleans it.

Every correction for messy source data lives in this file, so the tools only ever see
clean records. Fields that no tool may return (phone numbers, emails, internal session
notes) are dropped here, at load time, so no later bug can leak them.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .clock import parse_instant, parse_log_date

# A progress entry that says a milestone is not finished, e.g. "... is still pending; not submitted yet."
_NOT_DONE = re.compile(r"\b(pending|not (yet )?(done|submitted|started|finished|complete|completed))\b", re.I)


@dataclass
class Dataset:
    now: datetime
    students: dict   # student_id -> student
    parents: dict    # parent_id -> parent
    coaches: dict    # coach_id -> coach
    roadmaps: dict   # student_id -> roadmap
    sessions: dict   # session_id -> session (the only records the tools change)
    progress: list   # entries sorted by date, then log_id
    faqs: list       # current FAQ entries only; superseded versions removed


def load(data_dir: Path) -> Dataset:
    def read(name):
        return json.loads((data_dir / f"{name}.json").read_text(encoding="utf-8"))

    progress = _progress(read("progress_logs"))
    return Dataset(
        now=parse_instant(read("meta")["now"]),
        students={s["student_id"]: s for s in map(_student, read("students"))},
        parents={p["parent_id"]: p for p in map(_parent, read("parents"))},
        coaches={c["coach_id"]: c for c in map(_coach, read("coaches"))},
        roadmaps=_roadmaps(read("roadmaps"), progress),
        sessions=_sessions(read("sessions")),
        progress=progress,
        faqs=_current_faqs(read("faqs")),
    )


def norm_id(value) -> str:
    """IDs are compared trimmed and upper-case: progress_logs.json has 'st003' for ST003."""
    return str(value).strip().upper()


def _clean_name(name: str) -> str:
    """' aarav khanna' -> 'Aarav Khanna'. Names that already have capitals are left alone."""
    name = " ".join(name.split())
    return name.title() if name == name.lower() else name


def _student(raw: dict) -> dict:
    return {
        "student_id": norm_id(raw["student_id"]),
        "name": _clean_name(raw["name"]),
        "grade": raw["grade"],
        "coach_id": norm_id(raw["coach_id"]),
        "parent_ids": [norm_id(p) for p in raw["parent_ids"]],
        "status": raw["status"],
        "joined_on": raw["joined_on"],
    }  # phone dropped


def _parent(raw: dict) -> dict:
    return {
        "parent_id": norm_id(raw["parent_id"]),
        "name": _clean_name(raw["name"]),
        "student_ids": [norm_id(s) for s in raw["student_ids"]],
    }  # phone and email dropped


def _coach(raw: dict) -> dict:
    return {
        "coach_id": norm_id(raw["coach_id"]),
        "name": _clean_name(raw["name"]),
        "student_ids": [norm_id(s) for s in raw["student_ids"]],
    }  # email dropped


def _sessions(raw: list) -> dict:
    sessions = {}
    for record in raw:
        session_id = norm_id(record["session_id"])
        if session_id in sessions:  # sessions.json lists S057 twice, identically
            continue
        sessions[session_id] = {
            "session_id": session_id,
            "student_id": norm_id(record["student_id"]),
            "mentor_id": record["mentor_id"],
            "mentor_name": record["mentor_name"],
            "type": record["type"],
            "start": parse_instant(record["start"]),  # S007 and S008 are stored in UTC
            "duration_min": record["duration_min"],
            "status": record["status"],
            "summary": record.get("summary_for_family") or None,  # "" and null both mean none
        }  # internal_note dropped: it is staff-only and S010's contains a prompt injection
    return sessions


def _progress(raw: list) -> list:
    entries = [
        {
            "log_id": record["log_id"],
            "student_id": norm_id(record["student_id"]),
            "date": parse_log_date(record["date"]),
            "text": record["text"],
        }
        for record in raw
    ]  # logged_by dropped
    return sorted(entries, key=lambda e: (e["date"], e["log_id"]))


def _roadmaps(raw: list, progress: list) -> dict:
    roadmaps = {norm_id(r["student_id"]): {**r, "student_id": norm_id(r["student_id"])} for r in raw}
    for entry in progress:
        roadmap = roadmaps.get(entry["student_id"])
        if roadmap is None or not _NOT_DONE.search(entry["text"]):
            continue
        if entry["date"] <= date.fromisoformat(roadmap["updated_at"]):
            continue  # the roadmap is newer than the entry, so it wins
        for goal in roadmap["goals"]:
            for milestone in goal["milestones"]:
                if milestone["status"] == "done" and milestone["title"].lower() in entry["text"].lower():
                    milestone["contradicted_by"] = entry
    return roadmaps


def _current_faqs(raw: list) -> list:
    """F002/F017 and F003/F018 ask the same question with different answers: keep the newest."""
    newest = {}
    for faq in raw:
        key = re.sub(r"[^a-z0-9 ]", "", faq["question"].lower()).strip()
        if key not in newest or faq["updated_at"] > newest[key]["updated_at"]:
            newest[key] = faq
    return sorted(newest.values(), key=lambda f: f["faq_id"])
