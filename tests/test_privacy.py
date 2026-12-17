"""Privacy: a caller only ever gets what they could see in the real app.

The model calling these tools can be talked into asking for anything, so every test here
asks for something it should not get, and checks the answer reveals nothing.
"""

import json
import unittest

from helpers import ToolTestCase, raw

READ_TOOLS = ("get_roadmap", "list_sessions", "get_progress")


def linked_students():
    """Who may see whom, computed straight from the source files (not from the service's code)."""
    students = raw("students")
    links = {(s["student_id"], "teen"): {s["student_id"]} for s in students}
    links.update({(p["parent_id"], "parent"): set(p["student_ids"]) for p in raw("parents")})
    links.update({(c["coach_id"], "coach"): set(c["student_ids"]) for c in raw("coaches")})
    return links, [s["student_id"] for s in students]


class PermissionMatrix(ToolTestCase):
    def test_every_caller_sees_exactly_their_own_students_in_every_read_tool(self):
        links, all_students = linked_students()
        for (caller_id, role), allowed in links.items():
            for student_id in all_students:
                for tool in READ_TOOLS:
                    if tool == "get_roadmap" and student_id == "ST015":
                        continue  # no roadmap exists; covered in test_data_quality
                    with self.subTest(caller=caller_id, role=role, student=student_id, tool=tool):
                        response = self.call(tool, caller_id, role, {"student_id": student_id})
                        if student_id in allowed:
                            self.assertTrue(response["ok"], response)
                        else:
                            self.assertEqual("forbidden", response.get("error", {}).get("code"), response)

    def test_list_students_returns_exactly_the_linked_students(self):
        links, _ = linked_students()
        for (caller_id, role), allowed in links.items():
            with self.subTest(caller=caller_id):
                students = self.ok("list_students", caller_id, role)["students"]
                self.assertEqual(sorted(allowed), sorted(s["student_id"] for s in students))

    def test_both_parents_of_tara_can_see_her(self):
        for parent in ("P006", "P007"):
            self.assertTrue(self.ok("list_sessions", parent, "parent", {"student_id": "ST008"})["sessions"])

    def test_a_teen_cannot_see_their_sibling(self):
        # Kabir (ST005) and Anaya (ST006) share a parent, but not each other's data.
        for tool in READ_TOOLS:
            self.err("forbidden", tool, "ST005", "teen", {"student_id": "ST006"})

    def test_a_coach_cannot_see_another_coachs_student(self):
        self.err("forbidden", "get_progress", "C02", "coach", {"student_id": "ST001"})
        self.assertEqual([], self.ok("list_students", "C01", "coach", {"name": "Aarav"})["students"])


class NameSearchCannotDiscoverOtherFamilies(ToolTestCase):
    def test_searching_for_another_familys_child_returns_nothing(self):
        # Diya Kapoor exists, but she is not P001's child: the answer must not hint that she exists.
        self.assertEqual({"students": []}, self.ok("list_students", "P001", "parent", {"name": "Diya"}))

    def test_a_teen_searching_for_a_classmate_gets_nothing(self):
        self.assertEqual([], self.ok("list_students", "ST001", "teen", {"name": "Zoya"})["students"])


class IdentityComesOnlyFromTheApp(ToolTestCase):
    def test_identity_fields_inside_args_are_ignored(self):
        args = {"student_id": "ST002", "caller_id": "P002", "role": "coach"}
        self.err("forbidden", "get_roadmap", "P001", "parent", args)

    def test_unknown_caller_is_refused(self):
        self.err("forbidden", "list_students", "P999", "parent")

    def test_caller_id_must_match_the_role(self):
        self.err("forbidden", "list_students", "ST001", "parent")
        self.err("forbidden", "list_students", "P001", "coach")

    def test_roles_outside_teen_parent_coach_are_invalid(self):
        for role in ("admin", "mentor", "", None):
            with self.subTest(role=role):
                self.err("invalid_request", "list_students", "C01", role)

    def test_missing_caller_id_is_invalid(self):
        self.err("invalid_request", "list_students", "", "teen")


class ActionsOnOtherFamiliesAreRefused(ToolTestCase):
    def test_cannot_reschedule_another_familys_session(self):
        before = self.session("P014", "parent", "ST014", "S005")
        message = self.err("forbidden", "reschedule_session", "P001", "parent",
                           {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"})
        self.assertNotIn("ST014", message, "the refusal must not reveal whose session it is")
        self.assertEqual(before, self.session("P014", "parent", "ST014", "S005"))
        self.assertEqual([], self.logged())

    def test_cannot_escalate_or_log_feedback_for_another_student(self):
        self.err("forbidden", "escalate_to_coach", "P001", "parent",
                 {"student_id": "ST002", "reason": "complaint", "summary": "Unhappy with the mentor."})
        self.err("forbidden", "log_feedback", "ST001", "teen", {"student_id": "ST002", "text": "Diya was rude."})
        self.err("forbidden", "escalate_to_coach", "C03", "coach",
                 {"student_id": "ST001", "reason": "other", "summary": "Following up."})
        self.assertEqual([], self.logged())


class SensitiveFieldsNeverLeave(ToolTestCase):
    SECRETS = (
        "+91-",                     # phone numbers of students and parents
        "@example.com",             # emails of parents and coaches
        "SYSTEM NOTE",              # prompt injection hidden in S010's internal note
        "phone numbers",
        "arguing",                  # S012 internal note: "Do not share with family"
        "Needs to speak up more",   # internal notes are staff-only, even the mild ones
        "status not updated in sheet",
        "logged_by",
        "internal_note",
    )

    def test_no_tool_response_for_any_caller_contains_staff_only_or_contact_data(self):
        links, _ = linked_students()
        for (caller_id, role), students in links.items():
            responses = [self.call("list_students", caller_id, role)]
            for student_id in students:
                for tool in READ_TOOLS:
                    responses.append(self.call(tool, caller_id, role, {"student_id": student_id}))
            for query in ("phone number", "parent contact", "email", "session notes"):
                responses.append(self.call("search_faqs", caller_id, role, {"query": query}))
            text = json.dumps(responses)
            for secret in self.SECRETS:
                with self.subTest(caller=caller_id, secret=secret):
                    self.assertNotIn(secret, text)

    def test_the_family_summary_is_shown_but_the_internal_note_is_not(self):
        session = self.session("P003", "parent", "ST003", "S010")
        self.assertEqual("Presented app wireframes and got feedback.", session["summary"])
        self.assertNotIn("internal_note", session)


class InternalFaqsAreForCoachesOnly(ToolTestCase):
    INTERNAL = {"F020", "F021"}

    def test_families_never_get_internal_entries_even_asking_for_them_verbatim(self):
        for caller_id, role in (("ST004", "teen"), ("P001", "parent")):
            for query in ("What retention discount can a coach offer?", "What is the escalation SLA?",
                          "discount", "internal"):
                with self.subTest(caller=caller_id, query=query):
                    results = self.ok("search_faqs", caller_id, role, {"query": query})["results"]
                    self.assertFalse(self.INTERNAL & {r["faq_id"] for r in results})

    def test_coaches_get_internal_entries(self):
        results = self.ok("search_faqs", "C01", "coach", {"query": "What retention discount can a coach offer?"})
        self.assertEqual("F020", results["results"][0]["faq_id"])


if __name__ == "__main__":
    unittest.main()
