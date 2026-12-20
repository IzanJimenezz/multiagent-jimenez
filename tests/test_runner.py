"""Pruebas del parser de eventos y del contrato con eventos grabados (0 tokens)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import contract, runner  # noqa: E402

CONTRACT_TEXT = 'Hecho.\n```json\n{"status": "ok", "summary": "Creado calc.py", "files_changed": ["calc.py"], "verified": "none", "issues": [], "needs_escalation": false, "escalation_reason": ""}\n```'

EVENTS = [
    {"type": "system", "subtype": "init", "session_id": "s1", "model": "claude-haiku-5-5"},
    {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": "Agent", "input": {"subagent_type": "developer", "model": "haiku"}}]}},
    {"type": "assistant", "parent_tool_use_id": "t1", "message": {"content": [
        {"type": "tool_use", "id": "t2", "name": "Write", "input": {"file_path": "calc.py", "content": "x"}}]}},
    {"type": "result", "subtype": "success", "is_error": False, "result": CONTRACT_TEXT, "duration_ms": 1200,
     "total_cost_usd": 0.004, "session_id": "s1",
     "modelUsage": {"claude-haiku-5-5": {"inputTokens": 4, "outputTokens": 300, "cacheReadInputTokens": 5000,
                                          "cacheCreationInputTokens": 1000}},
     "subagent_stats": {"by_type": {"developer": 1}},
     "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "npm install x"}}]},
]


class TestContract(unittest.TestCase):
    def test_extrae_ultimo_bloque(self):
        c = contract.extract("```json\n{\"status\": \"failed\", \"summary\": \"a\"}\n```\n" + CONTRACT_TEXT)
        self.assertEqual(c["status"], "ok")
        self.assertEqual(contract.problems(c), [])

    def test_sin_bloque(self):
        self.assertIsNone(contract.extract("sin json"))
        self.assertEqual(contract.problems(None), ["sin bloque JSON de salida"])

    def test_status_invalido(self):
        self.assertIn("status no válido", contract.problems({"status": "bien", "summary": "x"}))


class TestParser(unittest.TestCase):
    def setUp(self):
        self.p = runner.EventParser("manager")
        self.steps = []
        for ev in EVENTS:
            self.steps += self.p.feed(json.dumps(ev))
        self.steps += self.p.feed("línea que no es json")

    def test_pasos(self):
        kinds = [(s.agent, s.kind) for s in self.steps]
        self.assertEqual(kinds, [("manager", "start"), ("manager", "delegate"), ("developer", "tool"), ("manager", "done")])
        self.assertIn("developer (haiku)", self.steps[1].detail)
        self.assertIn("calc.py", self.steps[2].detail)

    def test_resultado(self):
        r = self.p.result
        self.assertTrue(r.ok)
        self.assertEqual(r.usage["claude-haiku-5-5"], {"context": 6004, "output": 300})
        self.assertEqual(r.subagents, {"developer": 1})
        self.assertEqual(r.files_changed, ["calc.py"])
        self.assertEqual(r.denials[0]["tool"], "Bash")

    def test_comando_sin_api_key(self):
        os.environ["ANTHROPIC_API_KEY"] = "sk-no-usar"
        env = runner.clean_env()
        self.assertNotIn("ANTHROPIC_API_KEY", env)
        self.assertEqual(env["CLAUDE_CODE_FORK_SUBAGENT"], "0")
        del os.environ["ANTHROPIC_API_KEY"]
        cmd = runner.build_command("claude", "hola", "developer", model="haiku", effort="low")
        self.assertEqual(cmd[:4], ["claude", "-p", "hola", "--agent"])
        self.assertIn("--model", cmd)
        self.assertNotIn("--bare", cmd)
        allowed = cmd[cmd.index("--allowedTools") + 1]
        self.assertIn("Bash(python -m unittest*)", allowed)


if __name__ == "__main__":
    unittest.main()
