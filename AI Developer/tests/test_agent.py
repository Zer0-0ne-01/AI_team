import asyncio
import json
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import ChangeValidationError, DeveloperAgent, LLMError, write_changes

class DeveloperAgentTests(unittest.TestCase):
    def test_run_returns_contract_and_unified_diff(self):
        response = json.dumps({"summary": "Add greeting", "changes": [{"path": "src/app.py", "content": "def greet():\n    return \"hi\"\n"}], "notes": []})
        agent = DeveloperAgent(lambda messages: response)
        result = asyncio.run(agent.run("Add greet", {"implementation_plan": ["edit app"]}, {"src/app.py": "def old():\n    pass\n"}))
        self.assertEqual(result["summary"], "Add greeting")
        self.assertEqual(result["changed_files"], ["src/app.py"])
        self.assertIn("--- a/src/app.py", result["diff"])
        self.assertIn("+++ b/src/app.py", result["diff"])
        self.assertIn("+def greet()", result["diff"])

    def test_revise_passes_reviewer_feedback(self):
        captured = []
        def complete(messages):
            captured.extend(messages)
            return json.dumps({"summary": "Fixed", "changes": [], "notes": []})
        agent = DeveloperAgent(complete)
        asyncio.run(agent.revise("Original task", {}, {}, {"summary": "Initial"}, {"required_changes": ["add edge case"]}))
        self.assertIn("Original task", captured[1]["content"])
        self.assertIn("add edge case", captured[1]["content"])
        self.assertIn("previous_development", captured[1]["content"])

    def test_rejects_path_traversal(self):
        agent = DeveloperAgent(lambda messages: json.dumps({"changes": [{"path": "../outside.py", "content": "x"}]}))
        with self.assertRaises(ChangeValidationError):
            asyncio.run(agent.run("task", {}, {}))

    def test_rejects_malformed_model_response(self):
        agent = DeveloperAgent(lambda messages: "not json")
        with self.assertRaises(LLMError):
            asyncio.run(agent.run("task", {}, {}))

    def test_write_changes_stays_inside_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            written = write_changes(directory, {"src/new.py": "value = 1\n"})
            self.assertEqual(written, ["src/new.py"])
            self.assertEqual((Path(directory) / "src" / "new.py").read_text(encoding="utf-8"), "value = 1\n")
            with self.assertRaises(ChangeValidationError):
                write_changes(directory, {"../../outside.py": "bad"})

if __name__ == "__main__":
    unittest.main()
