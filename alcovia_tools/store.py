"""Service state: the cleaned dataset plus every action taken since the last reset.

actions_log.jsonl is the record of actions. A line is written before the change is
applied in memory, and on start-up the log is replayed, so a restarted service shows
the same schedule as before it stopped.
"""

import json
import threading
from pathlib import Path

from .clock import iso, parse_instant
from .data import load


class Store:
    def __init__(self, data_dir: Path, log_path: Path):
        self.data_dir = Path(data_dir)
        self.log_path = Path(log_path)
        self.lock = threading.Lock()  # tool calls run one at a time
        self.data = load(self.data_dir)
        self.actions = []
        self._replay()

    def reset(self) -> None:
        """Restore the original dataset (the JSON files are never written) and clear the log."""
        with self.lock:
            self.data = load(self.data_dir)
            self.actions = []
            self.log_path.write_text("", encoding="utf-8")

    def next_id(self, prefix: str) -> str:
        count = sum(1 for a in self.actions if a["id"].startswith(prefix + "-"))
        return f"{prefix}-{count + 1:04d}"

    def record(self, action_id: str, tool: str, caller, student_id: str, args: dict, result: dict) -> None:
        entry = {
            "id": action_id,
            "tool": tool,
            "at": iso(self.data.now),
            "caller": {"caller_id": caller.caller_id, "role": caller.role},
            "student_id": student_id,
            "args": args,
            "result": result,
        }
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._apply(entry)

    def find_action(self, tool: str, caller, student_id: str, args: dict):
        """An identical earlier action by the same caller, if there is one."""
        for action in self.actions:
            if (action["tool"], action["student_id"], action["args"]) == (tool, student_id, args) and \
                    action["caller"] == {"caller_id": caller.caller_id, "role": caller.role}:
                return action
        return None

    def reschedules_this_month(self, student_id: str) -> int:
        month = self.data.now.strftime("%Y-%m")
        return sum(
            1 for a in self.actions
            if a["tool"] == "reschedule_session" and a["student_id"] == student_id and a["at"][:7] == month
        )

    def _apply(self, entry: dict) -> None:
        if entry["tool"] == "reschedule_session":
            moved = entry["result"]["session"]
            self.data.sessions[moved["session_id"]]["start"] = parse_instant(moved["start"])
        self.actions.append(entry)

    def _replay(self) -> None:
        if not self.log_path.exists():
            return
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                self._apply(json.loads(line))
