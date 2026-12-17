"""The data is messy. Each test pins one thing found in it, and what the tools do about it.

"now" is Monday 2026-12-21 10:00 IST (data/meta.json); the system clock is never used.
"""

import unittest

from helpers import ToolTestCase


class Timestamps(ToolTestCase):
    def test_utc_session_times_are_returned_in_ist(self):
        # S007 is stored as 2026-12-21T06:00:00Z and S008 as 2026-12-20T12:30:00Z.
        self.assertEqual("2026-12-21T11:30:00+05:30", self.session("ST007", "teen", "ST007", "S007")["start"])
        self.assertEqual("2026-12-20T18:00:00+05:30", self.session("ST010", "teen", "ST010", "S008")["start"])

    def test_a_utc_session_later_today_counts_as_upcoming(self):
        # Compared as text, "2026-12-21T06:00:00Z" sorts before "now" and would look past. It is 11:30 IST today.
        upcoming = self.ok("list_sessions", "P008", "parent", {"student_id": "ST007", "status": "upcoming"})
        self.assertEqual(["S007", "S040"], [s["session_id"] for s in upcoming["sessions"]])

    def test_now_comes_from_meta_json_not_the_system_clock(self):
        past = self.ok("list_sessions", "ST001", "teen", {"student_id": "ST001", "status": "past"})["sessions"]
        self.assertEqual(["S015", "S014", "S013"], [s["session_id"] for s in past])


class Sessions(ToolTestCase):
    def test_duplicate_session_record_is_listed_once(self):
        sessions = self.ok("list_sessions", "P012", "parent", {"student_id": "ST012"})["sessions"]
        self.assertEqual(1, [s["session_id"] for s in sessions].count("S057"))

    def test_past_session_still_marked_scheduled_is_unconfirmed_and_not_upcoming(self):
        # S006 (15 Dec) still says "scheduled"; it is neither a future session nor a confirmed past one.
        upcoming = self.ok("list_sessions", "P002", "parent", {"student_id": "ST002", "status": "upcoming"})
        self.assertEqual(["S020"], [s["session_id"] for s in upcoming["sessions"]])
        s006 = self.session("P002", "parent", "ST002", "S006", status="past")
        self.assertEqual("unconfirmed", s006["status"])
        self.assertIn("not confirmed", s006["note"])

    def test_cancelled_future_session_is_not_upcoming(self):
        upcoming = self.ok("list_sessions", "P005", "parent", {"student_id": "ST004", "status": "upcoming"})
        self.assertEqual(["S028"], [s["session_id"] for s in upcoming["sessions"]])
        self.assertEqual("cancelled", self.session("P005", "parent", "ST004", "S009")["status"])

    def test_sessions_are_sorted_earliest_first(self):
        sessions = self.ok("list_sessions", "C02", "coach", {"student_id": "ST006"})["sessions"]
        self.assertEqual(["S035", "S034", "S033", "S003", "S004", "S036"], [s["session_id"] for s in sessions])

    def test_missing_summaries_are_null_whether_stored_as_empty_or_null(self):
        self.assertIsNone(self.session("ST001", "teen", "ST001", "S001")["summary"])   # stored as ""
        self.assertIsNone(self.session("P009", "parent", "ST009", "S011")["summary"])  # stored as null

    def test_session_in_the_winter_break_carries_a_warning(self):
        # S068 (3 Jan) falls inside "no sessions from 30 December to 3 January" (FAQ F016).
        s068 = self.session("P015", "parent", "ST015", "S068", status="upcoming")
        self.assertEqual("scheduled", s068["status"])
        self.assertIn("winter break", s068["note"])

    def test_invalid_status_filter_is_rejected_not_ignored(self):
        for status in ("completed", "all", 5, ["upcoming"]):
            with self.subTest(status=status):
                self.err("invalid_request", "list_sessions", "ST001", "teen", {"student_id": "ST001", "status": status})
        self.assertEqual(2, len(self.ok("list_sessions", "ST001", "teen",
                                        {"student_id": "ST001", "status": " Upcoming "})["sessions"]))


class Roadmaps(ToolTestCase):
    def test_student_without_a_roadmap_gets_not_found_not_an_empty_plan(self):
        message = self.err("not_found", "get_roadmap", "P015", "parent", {"student_id": "ST015"})
        self.assertIn("no roadmap", message)

    def test_milestone_contradicted_by_a_later_progress_log_is_unconfirmed(self):
        # Roadmap (updated 1 Dec) says "Build the first prototype" is done; L057 (18 Dec) says it is still pending.
        roadmap = self.ok("get_roadmap", "P002", "parent", {"student_id": "ST002"})
        milestones = {m["milestone_id"]: m for g in roadmap["goals"] for m in g["milestones"]}
        prototype = milestones["ST002-G1-M2"]
        self.assertEqual("unconfirmed", prototype["status"])
        self.assertEqual("done", prototype["recorded_status"])
        self.assertIn("L057", prototype["note"])
        self.assertEqual("done", milestones["ST002-G2-M2"]["status"], "other milestones are untouched")

    def test_unfinished_milestones_past_their_due_date_are_marked_overdue(self):
        roadmap = self.ok("get_roadmap", "ST004", "teen", {"student_id": "ST004"})
        milestones = {m["milestone_id"]: m for g in roadmap["goals"] for m in g["milestones"]}
        self.assertTrue(milestones["ST004-G1-M2"].get("overdue"))      # in_progress, due 2026-12-09
        self.assertNotIn("overdue", milestones["ST004-G2-M2"])         # done
        self.assertNotIn("overdue", milestones["ST004-G1-M3"])         # due 2027-02-02


class ProgressLogs(ToolTestCase):
    def test_day_first_dates_are_read_as_dd_mm_yyyy(self):
        # L006 is "17/12/2026", which can only be day-first, so the file's slashed dates are DD/MM/YYYY.
        december = self.ok("get_progress", "P002", "parent",
                           {"student_id": "ST002", "from": "2026-12-01", "to": "2026-12-31"})["entries"]
        self.assertEqual([("L005", "2026-12-07"), ("L006", "2026-12-17"), ("L057", "2026-12-18")],
                         [(e["log_id"], e["date"]) for e in december])
        l023 = self.ok("get_progress", "P004", "parent", {"student_id": "ST006", "from": "2026-12-01"})["entries"]
        self.assertEqual([("L023", "2026-12-07")], [(e["log_id"], e["date"]) for e in l023])
        l042 = self.ok("get_progress", "P011", "parent",
                       {"student_id": "ST011", "from": "2026-11-09", "to": "2026-11-09"})["entries"]
        self.assertEqual(["L042"], [e["log_id"] for e in l042])

    def test_lowercase_student_id_in_a_log_still_belongs_to_that_student(self):
        entries = self.ok("get_progress", "P003", "parent", {"student_id": "ST003"})["entries"]
        self.assertEqual(["L010", "L009", "L011", "L012"], [e["log_id"] for e in entries])
        self.assertTrue(all(e["student_id"] == "ST003" for e in entries))

    def test_range_is_inclusive_and_entries_are_sorted(self):
        entries = self.ok("get_progress", "ST001", "teen",
                          {"student_id": "ST001", "from": "2026-11-17", "to": "2026-11-25"})["entries"]
        self.assertEqual(["L003", "L002", "L004"], [e["log_id"] for e in entries])

    def test_empty_range_is_an_empty_list(self):
        self.assertEqual([], self.ok("get_progress", "P015", "parent", {"student_id": "ST015"})["entries"])

    def test_bad_ranges_are_rejected(self):
        self.err("invalid_request", "get_progress", "ST001", "teen",
                 {"student_id": "ST001", "from": "2026-12-21", "to": "2026-11-01"})
        self.err("invalid_request", "get_progress", "ST001", "teen", {"student_id": "ST001", "from": "last month"})


class Names(ToolTestCase):
    def test_badly_typed_name_is_cleaned(self):
        students = self.ok("list_students", "P011", "parent")["students"]
        self.assertEqual("Aarav Khanna", students[0]["name"])  # stored as " aarav khanna"

    def test_ambiguous_first_name_returns_every_match_for_the_model_to_ask_about(self):
        matches = self.ok("list_students", "C02", "coach", {"name": "aarav"})["students"]
        self.assertEqual(["ST003", "ST011"], [s["student_id"] for s in matches])
        self.assertEqual(["ST011"], [s["student_id"] for s in
                                     self.ok("list_students", "C02", "coach", {"name": "Khanna"})["students"]])
        self.assertEqual(["ST003"], [s["student_id"] for s in
                                     self.ok("list_students", "C02", "coach", {"name": "  AARAV   mehta "})["students"]])

    def test_paused_student_is_shown_as_paused(self):
        self.assertEqual("paused", self.ok("list_students", "P013", "parent")["students"][0]["status"])


class ConflictingFaqs(ToolTestCase):
    def test_only_the_newest_version_of_a_repeated_question_is_returned(self):
        # F002 (2025) says 24 hours and 2 a month; F017 (2026-09-01) says 12 hours and 3 a month.
        # F003 (2025) says 30 days full refund; F018 (2026-07-15) says pro-rata within 14 days.
        for query, current, stale in (("How do I reschedule a session?", "F017", "F002"),
                                      ("What is the refund policy?", "F018", "F003")):
            results = self.ok("search_faqs", "P001", "parent", {"query": query})["results"]
            self.assertEqual(current, results[0]["faq_id"])
            self.assertNotIn(stale, [r["faq_id"] for r in results])


if __name__ == "__main__":
    unittest.main()
