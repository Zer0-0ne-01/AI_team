"""Tests for ReviewerAgent. Run: python -m unittest -v test_reviewer_agent.py"""
import json
import unittest

from reviewer_agent import (
    LLMError,
    ReviewResult,
    ReviewerAgent,
    ReviewValidationError,
)


def fake_complete(response: str):
    """Fake LLM that records messages and returns a canned response."""
    calls: list[list[dict[str, str]]] = []

    async def _complete(messages):
        calls.append(messages)
        return response

    _complete.calls = calls  # type: ignore[attr-defined]
    return _complete


def review_json(verdict: str, findings: list[dict[str, str]] | None = None, summary: str = "ok") -> str:
    return json.dumps({"verdict": verdict, "findings": findings or [], "summary": summary})


class TestReviewerAgent(unittest.IsolatedAsyncioTestCase):
    # P4-05: корректный diff -> approved
    async def test_approved(self):
        agent = ReviewerAgent(fake_complete(review_json("approved", summary="All criteria met.")))
        result = await agent.review(
            task="Add email validation",
            acceptance_criteria=["Reject strings without @", "Reject empty strings"],
            source_context="def create_user(email):\n    pass\n",
            diff="--- a/app.py\n+++ b/app.py\n+def create_user(email):\n+    if not email or '@' not in email:\n+        raise ValueError('invalid')\n",
        )
        self.assertIsInstance(result, ReviewResult)
        self.assertTrue(result.approved)
        self.assertEqual(result.findings, [])

    # P4-05: пропущенное требование -> changes_requested + blocker
    async def test_missing_requirement(self):
        response = review_json(
            "changes_requested",
            [{"file": "app.py", "description": "Email validation is not implemented", "severity": "blocker"}],
            "Validation from the acceptance criteria is missing.",
        )
        agent = ReviewerAgent(fake_complete(response))
        result = await agent.review(
            task="Add email validation",
            acceptance_criteria=["Reject strings without @"],
            diff="--- a/app.py\n+++ b/app.py\n+def create_user(email):\n+    return {'email': email}\n",
        )
        self.assertEqual(result.verdict, "changes_requested")
        self.assertEqual(len(result.blockers), 1)
        self.assertIn("app.py", result.blockers[0]["file"])

    # P4-05: логическая ошибка -> blocker с конкретным файлом
    async def test_logic_error(self):
        response = review_json(
            "changes_requested",
            [{"file": "calc.py", "description": "Division by zero when divisor is 0", "severity": "blocker"}],
            "Potential ZeroDivisionError on the new code path.",
        )
        agent = ReviewerAgent(fake_complete(response))
        result = await agent.review(
            task="Add ratio()",
            acceptance_criteria=["ratio(a, b) returns a / b"],
            diff="--- a/calc.py\n+++ b/calc.py\n+def ratio(a, b):\n+    return a / b\n",
        )
        self.assertEqual(result.verdict, "changes_requested")
        self.assertTrue(any("zero" in f["description"].lower() for f in result.findings))

    async def test_markdown_fences_are_stripped(self):
        wrapped = "```json\n" + review_json("approved") + "\n```"
        agent = ReviewerAgent(fake_complete(wrapped))
        result = await agent.review("t", ["c"], "", "")
        self.assertEqual(result.verdict, "approved")

    async def test_invalid_json_raises(self):
        agent = ReviewerAgent(fake_complete("not json at all"))
        with self.assertRaises(LLMError):
            await agent.review("t", ["c"], "", "")

    async def test_invalid_verdict_raises(self):
        agent = ReviewerAgent(fake_complete(json.dumps({"verdict": "lgtm", "findings": [], "summary": ""})))
        with self.assertRaises(LLMError):
            await agent.review("t", ["c"], "", "")

    async def test_invalid_severity_raises(self):
        response = review_json("approved", [{"file": "a.py", "description": "x", "severity": "critical"}])
        agent = ReviewerAgent(fake_complete(response))
        with self.assertRaises(LLMError):
            await agent.review("t", ["c"], "", "")

    async def test_empty_task_raises(self):
        agent = ReviewerAgent(fake_complete(review_json("approved")))
        with self.assertRaises(ReviewValidationError):
            await agent.review("   ", ["c"], "", "")

    async def test_empty_criteria_raises(self):
        agent = ReviewerAgent(fake_complete(review_json("approved")))
        with self.assertRaises(ReviewValidationError):
            await agent.review("t", [], "", "")

    async def test_consistency_downgrades_approved_with_blockers(self):
        response = review_json(
            "approved",
            [{"file": "a.py", "description": "Unhandled None", "severity": "blocker"}],
        )
        agent = ReviewerAgent(fake_complete(response))
        result = await agent.review("t", ["c"], "", "")
        self.assertEqual(result.verdict, "changes_requested")
        self.assertIn("Auto-downgraded", result.summary)

    async def test_result_is_plain_mapping(self):
        agent = ReviewerAgent(fake_complete(review_json("rejected", summary="Unrelated change.")))
        result = await agent.review("t", ["c"], "", "diff")
        self.assertEqual(set(result), {"verdict", "findings", "summary"})
        self.assertEqual(json.loads(json.dumps(result))["verdict"], "rejected")
        self.assertIn("rejected", result.to_markdown())


if __name__ == "__main__":
    unittest.main()
