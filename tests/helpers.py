"""Shared test set-up: every test gets a fresh store over the real data and its own action log."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from alcovia_tools.store import Store
from alcovia_tools.tools import call_tool

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def raw(name: str):
    """The source JSON exactly as shipped, for building expectations independently of the service."""
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


class ToolTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log_path = self.tmp / "actions_log.jsonl"
        self.store = Store(DATA, self.log_path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, tool: str, caller_id: str, role: str, args: dict = None) -> dict:
        return call_tool(self.store, tool, {"caller_id": caller_id, "role": role, "args": args or {}})

    def ok(self, tool: str, caller_id: str, role: str, args: dict = None) -> dict:
        response = self.call(tool, caller_id, role, args)
        self.assertTrue(response["ok"], response)
        return response["data"]

    def err(self, code: str, tool: str, caller_id: str, role: str, args: dict = None) -> str:
        response = self.call(tool, caller_id, role, args)
        self.assertFalse(response["ok"], response)
        self.assertEqual(code, response["error"]["code"], response)
        return response["error"]["message"]

    def logged(self) -> list:
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def session(self, caller_id: str, role: str, student_id: str, session_id: str, status: str = None) -> dict:
        args = {"student_id": student_id, **({"status": status} if status else {})}
        sessions = self.ok("list_sessions", caller_id, role, args)["sessions"]
        matches = [s for s in sessions if s["session_id"] == session_id]
        return matches[0] if matches else None
