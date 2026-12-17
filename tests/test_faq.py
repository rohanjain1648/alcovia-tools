"""search_faqs: the right entry first, internal entries only for coaches, and an empty list,
not a nearest guess, when the FAQ does not answer the question."""

import unittest

from helpers import ToolTestCase


class FaqSearch(ToolTestCase):
    def first(self, query, caller=("P001", "parent")):
        results = self.ok("search_faqs", *caller, {"query": query})["results"]
        return results[0]["faq_id"] if results else None

    def test_common_questions_find_the_right_entry_first(self):
        cases = {
            "how long is a mentor session": "F004",
            "Can we move Thursday's session to next week?": "F017",
            "how much notice do I need to reschedule": "F017",
            "can I get my money back": "F018",
            "Are there sessions during Christmas?": "F016",
            "When are workshops held?": "F009",
            "How do I talk to my coach?": "F006",
            "Can I change my mentor?": "F010",
            "Can the program be paused for exams?": "F011",
            "Is there a discount for siblings?": "F015",
            "Is my child's data safe?": "F019",
            "what happens if my son misses a session": "F005",
            "will you write my college applications": "F024",
            "what payment methods do you accept": "F014",
            "whatsapp support hours": "F022",
            "What is a roadmap?": "F012",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(expected, self.first(query))

    def test_questions_the_faq_does_not_answer_return_nothing(self):
        # "programme fee": F015 mentions the fee, but only to describe a sibling discount.
        for query in ("what is the programme fee", "how much does it cost", "can I bring my dog to sessions",
                      "what is the capital of France", "what is it"):
            with self.subTest(query=query):
                self.assertEqual([], self.ok("search_faqs", "ST001", "teen", {"query": query})["results"])

    def test_results_have_the_documented_shape(self):
        results = self.ok("search_faqs", "ST004", "teen", {"query": "how long is a mentor session"})["results"]
        self.assertEqual({"faq_id", "question", "answer", "updated_at"}, set(results[0]))

    def test_coach_only_entries(self):
        self.assertEqual("F021", self.first("escalation SLA", caller=("C02", "coach")))
        self.assertIsNone(self.first("escalation SLA", caller=("P002", "parent")))

    def test_query_is_required(self):
        for args in ({}, {"query": "  "}, {"query": 42}):
            with self.subTest(args=args):
                self.err("invalid_request", "search_faqs", "ST001", "teen", args)


if __name__ == "__main__":
    unittest.main()
