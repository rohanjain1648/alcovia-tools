"""The contract with the caller: sample_calls.json, the envelope, GET /tools and the HTTP routes."""

import json
import threading
import unittest
import urllib.error
import urllib.request

from alcovia_tools.catalog import CATALOG
from alcovia_tools.server import ToolServer
from alcovia_tools.tools import TOOLS
from helpers import ToolTestCase, raw

GENERATED_IDS = {"task_id", "feedback_id"}  # "can be any unique string"


def without_generated_ids(value):
    if isinstance(value, dict):
        return {k: without_generated_ids(v) for k, v in value.items() if k not in GENERATED_IDS}
    if isinstance(value, list):
        return [without_generated_ids(v) for v in value]
    return value


class SampleCalls(ToolTestCase):
    def test_every_sample_call_returns_exactly_the_expected_response(self):
        for sample in raw("sample_calls"):
            with self.subTest(tool=sample["tool"]):
                response = self.call(sample["tool"], **{k: sample["request"][k] for k in ("caller_id", "role")},
                                     args=sample["request"]["args"])
                self.assertEqual(without_generated_ids(sample["response"]), without_generated_ids(response))


class Catalog(unittest.TestCase):
    def test_every_tool_is_described_once_with_a_schema(self):
        self.assertEqual(sorted(TOOLS), sorted(t["name"] for t in CATALOG))
        for tool in CATALOG:
            with self.subTest(tool=tool["name"]):
                self.assertGreater(len(tool["description"]), 200)
                schema = tool["input_schema"]
                self.assertEqual("object", schema["type"])
                self.assertTrue(set(schema.get("required", [])) <= set(schema["properties"]))

    def test_descriptions_tell_the_model_what_errors_mean(self):
        for tool in CATALOG:
            if tool["name"] not in ("list_students", "search_faqs"):
                with self.subTest(tool=tool["name"]):
                    self.assertIn("forbidden", tool["description"])


class Http(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.server = ToolServer(("127.0.0.1", 0), self.store)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def request(self, method, path, body=None, raw_body=None):
        data = raw_body if raw_body is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    def test_tool_call_over_http_uses_the_envelope(self):
        status, body = self.request("POST", "/tools/list_students", {"caller_id": "P001", "role": "parent", "args": {}})
        self.assertEqual(200, status)
        self.assertEqual({"ok": True, "data": {"students": [
            {"student_id": "ST001", "name": "Ishaan Verma", "grade": 8, "coach_id": "C01", "status": "active"}]}}, body)

    def test_errors_arrive_in_the_envelope(self):
        status, body = self.request("POST", "/tools/get_roadmap",
                                    {"caller_id": "P001", "role": "parent", "args": {"student_id": "ST002"}})
        self.assertEqual((200, False, "forbidden"), (status, body["ok"], body["error"]["code"]))
        self.assertIsInstance(body["error"]["message"], str)

    def test_malformed_json_and_unknown_tools(self):
        _, body = self.request("POST", "/tools/list_students", raw_body=b"{not json")
        self.assertEqual("invalid_request", body["error"]["code"])
        _, body = self.request("POST", "/tools/delete_student", {"caller_id": "C01", "role": "coach", "args": {}})
        self.assertEqual("not_found", body["error"]["code"])

    def test_get_tools_lists_the_eight_tools(self):
        status, body = self.request("GET", "/tools")
        self.assertEqual(200, status)
        self.assertEqual(8, len(body["data"]["tools"]))
        self.assertEqual({"name", "description", "input_schema"}, set(body["data"]["tools"][0]))

    def test_reset_restores_data_and_clears_the_log(self):
        self.request("POST", "/tools/log_feedback",
                     {"caller_id": "ST001", "role": "teen", "args": {"student_id": "ST001", "text": "Nice app"}})
        self.request("POST", "/tools/reschedule_session", {"caller_id": "ST001", "role": "teen",
                     "args": {"session_id": "S001", "new_datetime": "2026-12-28T16:00:00+05:30"}})
        self.assertEqual(2, len(self.logged()))
        status, body = self.request("POST", "/reset")
        self.assertEqual((200, True), (status, body["ok"]))
        self.assertEqual("", self.log_path.read_text())
        self.assertEqual("2026-12-22T18:00:00+05:30", self.session("ST001", "teen", "ST001", "S001")["start"])


if __name__ == "__main__":
    unittest.main()
