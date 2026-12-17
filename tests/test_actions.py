"""Actions are real: each one changes a family's week. These tests check that allowed actions
take effect and are logged, and that every action that should not happen is refused and
leaves no trace. Now is Monday 2026-12-21 10:00 IST.
"""

import unittest

from alcovia_tools.store import Store
from helpers import DATA, ToolTestCase


class RescheduleHappyPath(ToolTestCase):
    def test_moved_session_shows_its_new_time_and_order_in_later_calls(self):
        moved = self.ok("reschedule_session", "ST001", "teen",
                        {"session_id": "S001", "new_datetime": "2027-01-06T17:00:00+05:30"})["session"]
        self.assertEqual("2027-01-06T17:00:00+05:30", moved["start"])
        upcoming = self.ok("list_sessions", "P001", "parent", {"student_id": "ST001", "status": "upcoming"})
        self.assertEqual([("S016", "2027-01-05T17:30:00+05:30"), ("S001", "2027-01-06T17:00:00+05:30")],
                         [(s["session_id"], s["start"]) for s in upcoming["sessions"]])

    def test_each_successful_reschedule_is_appended_to_the_action_log(self):
        self.ok("reschedule_session", "P014", "parent",
                {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"})
        [entry] = self.logged()
        self.assertEqual("reschedule_session", entry["tool"])
        self.assertEqual({"caller_id": "P014", "role": "parent"}, entry["caller"])
        self.assertEqual("2026-12-29T16:30:00+05:30", entry["result"]["previous_start"])
        self.assertEqual("2026-12-28T17:30:00+05:30", entry["result"]["session"]["start"])
        self.assertEqual("2026-12-21T10:00:00+05:30", entry["at"], "actions are stamped with meta.json's now")

    def test_coach_can_reschedule_for_an_assigned_student(self):
        self.ok("reschedule_session", "C01", "coach", {"session_id": "S001", "new_datetime": "2026-12-28T16:00:00+05:30"})

    def test_offsets_are_converted_and_a_time_without_offset_is_read_as_ist(self):
        utc = self.ok("reschedule_session", "ST001", "teen",
                      {"session_id": "s001", "new_datetime": "2026-12-28T12:00:00Z"})["session"]
        self.assertEqual("2026-12-28T17:30:00+05:30", utc["start"])
        naive = self.ok("reschedule_session", "ST001", "teen",
                        {"session_id": "S016", "new_datetime": "2027-01-06T18:00:00"})["session"]
        self.assertEqual("2027-01-06T18:00:00+05:30", naive["start"])


class ReschedulePolicyFromTheFaq(ToolTestCase):
    def test_session_less_than_12_hours_away_cannot_be_moved(self):
        # S007 is at 11:30 IST today (stored in UTC), 1.5 hours from now.
        message = self.err("forbidden", "reschedule_session", "ST007", "teen",
                           {"session_id": "S007", "new_datetime": "2026-12-28T17:00:00+05:30"})
        self.assertIn("12 hours", message)

    def test_12_hours_notice_is_enough_the_old_24_hour_rule_is_superseded(self):
        # Move S001 to 08:00 tomorrow (22 hours away), then move it again: allowed under F017's 12 hours.
        self.ok("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2026-12-22T08:00:00+05:30"})
        self.ok("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2026-12-22T19:00:00+05:30"})

    def test_three_reschedules_a_month_are_allowed_and_the_fourth_is_refused(self):
        # Anaya (ST006) has three upcoming sessions. The outdated F002 would have stopped the third.
        for session_id, new_time in (("S003", "2026-12-28T16:00:00+05:30"), ("S004", "2026-12-28T18:00:00+05:30"),
                                     ("S036", "2027-01-06T17:00:00+05:30")):
            self.ok("reschedule_session", "P004", "parent", {"session_id": session_id, "new_datetime": new_time})
        message = self.err("forbidden", "reschedule_session", "C02", "coach",  # the limit is per student
                           {"session_id": "S003", "new_datetime": "2026-12-27T16:00:00+05:30"})
        self.assertIn("limit", message)
        self.assertEqual(3, len(self.logged()))

    def test_new_time_in_the_winter_break_is_refused(self):
        for new_time in ("2026-12-30T17:00:00+05:30", "2026-12-31T17:00:00+05:30", "2027-01-03T17:00:00+05:30"):
            with self.subTest(new_time=new_time):
                self.err("invalid_request", "reschedule_session", "ST001", "teen",
                         {"session_id": "S001", "new_datetime": new_time})

    def test_days_either_side_of_the_winter_break_are_fine(self):
        self.ok("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2026-12-29T17:00:00+05:30"})
        self.ok("reschedule_session", "ST001", "teen", {"session_id": "S016", "new_datetime": "2027-01-04T17:00:00+05:30"})

    def test_new_time_during_a_workshop_is_refused(self):
        # 26 Dec 2026 and 9 Jan 2027 are the 4th and 2nd Saturdays; workshops run 11 AM to 1 PM IST.
        for new_time in ("2026-12-26T11:30:00+05:30", "2027-01-09T10:30:00+05:30"):
            with self.subTest(new_time=new_time):
                self.err("invalid_request", "reschedule_session", "ST001", "teen",
                         {"session_id": "S001", "new_datetime": new_time})
        self.ok("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2026-12-26T14:00:00+05:30"})


class RescheduleRefusals(ToolTestCase):
    def assertRefused(self, code, caller_id, role, session_id, new_time):
        self.err(code, "reschedule_session", caller_id, role, {"session_id": session_id, "new_datetime": new_time})

    def test_sessions_that_already_happened_or_were_cancelled_cannot_be_moved(self):
        self.assertRefused("invalid_request", "P002", "parent", "S006", "2026-12-28T18:30:00+05:30")  # stale "scheduled"
        self.assertRefused("invalid_request", "ST001", "teen", "S013", "2026-12-28T18:30:00+05:30")   # completed
        self.assertRefused("invalid_request", "P005", "parent", "S009", "2026-12-28T18:30:00+05:30")  # cancelled

    def test_new_time_must_be_at_least_12_hours_ahead(self):
        self.assertRefused("invalid_request", "ST001", "teen", "S001", "2026-12-20T17:00:00+05:30")  # in the past
        self.assertRefused("invalid_request", "ST001", "teen", "S001", "2026-12-21T20:00:00+05:30")  # 10 hours away

    def test_new_time_must_not_overlap_the_students_other_sessions(self):
        message = self.err("invalid_request", "reschedule_session", "P004", "parent",
                           {"session_id": "S003", "new_datetime": "2026-12-24T17:15:00+05:30"})
        self.assertIn("S004", message)

    def test_new_time_must_not_overlap_the_mentors_other_sessions_without_naming_that_family(self):
        # Sneha Pillai (S003's mentor) is with Meera (ST004, S028) on 29 Dec 17:00-17:45.
        message = self.err("invalid_request", "reschedule_session", "P004", "parent",
                           {"session_id": "S003", "new_datetime": "2026-12-29T17:15:00+05:30"})
        for private in ("ST004", "S028", "Meera"):
            self.assertNotIn(private, message)
        self.ok("reschedule_session", "P004", "parent", {"session_id": "S003", "new_datetime": "2026-12-29T17:45:00+05:30"})

    def test_moving_to_the_time_it_already_has_changes_nothing(self):
        self.assertRefused("invalid_request", "ST001", "teen", "S001", "2026-12-22T18:00:00+05:30")
        self.assertRefused("invalid_request", "ST001", "teen", "S001", "2026-12-22T12:30:00Z")  # same instant

    def test_unusable_arguments(self):
        self.assertRefused("invalid_request", "ST001", "teen", "S001", "next Tuesday at 5")
        self.assertRefused("needs_clarification", "ST001", "teen", "S001", "2026-12-28")  # a date but no time
        self.assertRefused("not_found", "ST001", "teen", "S999", "2026-12-28T17:00:00+05:30")
        self.err("invalid_request", "reschedule_session", "ST001", "teen", {"new_datetime": "2026-12-28T17:00:00+05:30"})
        self.err("invalid_request", "reschedule_session", "ST001", "teen", {"session_id": "S001"})

    def test_refused_actions_leave_the_schedule_and_the_log_untouched(self):
        before = self.ok("list_sessions", "C01", "coach", {"student_id": "ST001"})
        self.test_unusable_arguments()
        self.test_new_time_must_be_at_least_12_hours_ahead()
        self.assertEqual(before, self.ok("list_sessions", "C01", "coach", {"student_id": "ST001"}))
        self.assertEqual([], self.logged())


class EscalateToCoach(ToolTestCase):
    SUMMARY = "Parent asked to change Vivaan's mentor because sessions clash with football practice."

    def test_task_goes_to_the_students_own_coach(self):
        task = self.ok("escalate_to_coach", "P009", "parent",
                       {"student_id": "ST009", "reason": "mentor_change", "summary": self.SUMMARY})["task"]
        self.assertEqual({"task_id": "T-0001", "student_id": "ST009", "coach_id": "C02", "reason": "mentor_change"}, task)
        tara = self.ok("escalate_to_coach", "P007", "parent",
                       {"student_id": "ST008", "reason": "wellbeing_concern", "summary": "Tara seems stressed."})
        self.assertEqual("C01", tara["task"]["coach_id"])
        self.assertEqual(["T-0001", "T-0002"], [e["id"] for e in self.logged()])

    def test_repeating_an_identical_escalation_does_not_create_a_second_task(self):
        args = {"student_id": "ST009", "reason": "mentor_change", "summary": self.SUMMARY}
        first = self.ok("escalate_to_coach", "P009", "parent", args)
        again = self.ok("escalate_to_coach", "P009", "parent", args)
        self.assertEqual(first["task"], again["task"])
        self.assertIn("note", again)
        self.assertEqual(1, len(self.logged()))

    def test_reason_is_a_short_category(self):
        task = self.ok("escalate_to_coach", "ST001", "teen",
                       {"student_id": "ST001", "reason": " Schedule Change ", "summary": "Exams next week."})["task"]
        self.assertEqual("schedule_change", task["reason"])
        self.err("invalid_request", "escalate_to_coach", "ST001", "teen",
                 {"student_id": "ST001", "reason": "the mentor keeps arriving late, please help", "summary": "Late."})

    def test_reason_and_summary_are_required(self):
        for args in ({"student_id": "ST001", "summary": "Help."}, {"student_id": "ST001", "reason": "other"},
                     {"student_id": "ST001", "reason": "other", "summary": "   "}):
            with self.subTest(args=args):
                self.err("invalid_request", "escalate_to_coach", "ST001", "teen", args)
        self.assertEqual([], self.logged())

    def test_paused_students_family_can_still_reach_the_coach(self):
        task = self.ok("escalate_to_coach", "P013", "parent",
                       {"student_id": "ST013", "reason": "other", "summary": "Wants to know when Arjun can resume."})
        self.assertEqual("C03", task["task"]["coach_id"])


class LogFeedback(ToolTestCase):
    def test_feedback_is_recorded_once_with_its_own_id(self):
        args = {"student_id": "ST010", "text": "The last workshop was too fast."}
        first = self.ok("log_feedback", "ST010", "teen", args)["feedback"]
        self.assertEqual({"feedback_id": "FB-0001", "student_id": "ST010"}, first)
        self.assertEqual(first, self.ok("log_feedback", "ST010", "teen", args)["feedback"])
        second = self.ok("log_feedback", "P010", "parent", {"student_id": "ST010", "text": "Great mentor!"})
        self.assertEqual("FB-0002", second["feedback"]["feedback_id"])
        self.assertEqual(2, len(self.logged()))

    def test_empty_or_oversized_feedback_is_rejected(self):
        self.err("invalid_request", "log_feedback", "ST010", "teen", {"student_id": "ST010", "text": "  "})
        self.err("invalid_request", "log_feedback", "ST010", "teen", {"student_id": "ST010", "text": "x" * 2001})


class WhichStudent(ToolTestCase):
    def test_parent_of_two_must_say_which_child(self):
        message = self.err("needs_clarification", "escalate_to_coach", "P004", "parent",
                           {"reason": "complaint", "summary": "Unhappy with the last session."})
        self.assertIn("Kabir Sethi", message)
        self.assertIn("Anaya Sethi", message)
        self.err("needs_clarification", "list_sessions", "C01", "coach", {"status": "upcoming"})
        self.assertEqual([], self.logged())

    def test_student_id_can_be_left_out_when_there_is_only_one_student(self):
        self.assertEqual("ST001", self.ok("log_feedback", "P001", "parent", {"text": "Thanks!"})["feedback"]["student_id"])
        self.assertEqual("ST001", self.ok("get_roadmap", "ST001", "teen")["student_id"])


class ResetAndRestart(ToolTestCase):
    def make_changes(self):
        self.ok("reschedule_session", "ST001", "teen", {"session_id": "S001", "new_datetime": "2026-12-28T16:00:00+05:30"})
        self.ok("escalate_to_coach", "ST001", "teen", {"student_id": "ST001", "reason": "other", "summary": "Hi."})

    def test_reset_restores_the_dataset_and_clears_the_log(self):
        self.make_changes()
        self.store.reset()
        self.assertEqual([], self.logged())
        self.assertEqual("2026-12-22T18:00:00+05:30", self.session("ST001", "teen", "ST001", "S001")["start"])
        task = self.ok("escalate_to_coach", "ST001", "teen", {"student_id": "ST001", "reason": "other", "summary": "Hi."})
        self.assertEqual("T-0001", task["task"]["task_id"])

    def test_a_restarted_service_replays_the_log(self):
        self.make_changes()
        restarted = Store(DATA, self.log_path)
        self.store = restarted
        self.assertEqual("2026-12-28T16:00:00+05:30", self.session("ST001", "teen", "ST001", "S001")["start"])
        task = self.ok("escalate_to_coach", "ST001", "teen", {"student_id": "ST001", "reason": "other", "summary": "Bye."})
        self.assertEqual("T-0002", task["task"]["task_id"])


if __name__ == "__main__":
    unittest.main()
