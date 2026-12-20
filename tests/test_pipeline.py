"""La cadena automática con un runner simulado (0 tokens)."""
import os
import sys
import tempfile
import shutil as _sh
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import orchestrator, project, router, runner  # noqa: E402

GOOD = "def suma(a, b):\n    return a + b\n"
BAD = "def suma(a, b):\n    return a - b\n"
TEST = ("import unittest, sys, os\nsys.path.insert(0, os.getcwd())\nfrom calc import suma\n"
        "class T(unittest.TestCase):\n    def test_suma(self):\n        self.assertEqual(suma(2, 3), 5)\n")


PY = "python" if _sh.which("python") else "python3"  # la app solo acepta comandos de pruebas conocidos

class Fake:
    """developer escribe calc.py (bien a partir de la llamada `good_from`); tester escribe la prueba."""

    def __init__(self, root, good_from=1):
        self.root, self.good_from, self.calls = Path(root), good_from, []

    def __call__(self, root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
        self.calls.append({"agent": agent, "model": model, "prompt": prompt})
        dev_calls = sum(1 for c in self.calls if c["agent"] == "developer")
        if agent == "developer":
            (self.root / "calc.py").write_text(GOOD if dev_calls >= self.good_from else BAD, encoding="utf-8")
        if agent == "tester":
            (self.root / "tests").mkdir(exist_ok=True)
            (self.root / "tests" / "test_calc.py").write_text(TEST, encoding="utf-8")
        r = runner.RunResult(agent=agent, ok=True, usage={f"claude-{model}": {"context": 1000, "output": 10}})
        r.contract = {"status": "ok", "summary": "x"}
        return r


class TestCadena(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cmm-cadena-"))
        project.init_project(self.root, test_command=f'{PY} -m unittest discover -s tests -q')
        self._orig = runner.run

    def tearDown(self):
        runner.run = self._orig

    def _run(self, fake, task="Crea calc.py con suma, escribe pruebas y revisa el código"):
        runner.run = fake
        d = router.classify(task, has_tests=False)
        return orchestrator.run_pipeline(self.root, task, d, profile="ahorro")

    def test_cadena_completa_sin_manager(self):
        fake = Fake(self.root)
        report = self._run(fake)
        self.assertEqual([c["agent"] for c in fake.calls], ["developer", "tester", "code-reviewer"])
        self.assertTrue(report.ok)
        self.assertNotIn("manager", report.agents_used())

    def test_tester_y_revisor_reciben_el_material(self):
        fake = Fake(self.root)
        self._run(fake)
        tester, reviewer = fake.calls[1]["prompt"], fake.calls[2]["prompt"]
        self.assertIn("def suma", tester)
        self.assertIn("no lo leas de disco", tester)
        self.assertIn("calc.py", reviewer)
        self.assertIn("test_calc.py", reviewer)
        self.assertIn("Pruebas ejecutadas por la app: PASAN", reviewer)
        self.assertNotIn(".claude", reviewer.split("Todo el material")[1].split("\n", 2)[2][:200])

    def test_escalado_registrado(self):
        # developer falla 2 veces con haiku (1 inicial + 1 corrección); la 3.ª, ya en sonnet, lo arregla
        fake = Fake(self.root, good_from=3)
        report = self._run(fake)
        dev_models = [c["model"] for c in fake.calls if c["agent"] == "developer"]
        self.assertEqual(dev_models, ["haiku", "haiku", "sonnet"])
        self.assertEqual(len(report.escalations), 1)
        self.assertEqual((report.escalations[0]["from"], report.escalations[0]["to"]), ("haiku", "sonnet"))
        self.assertTrue(report.ok)

    def test_se_detiene_sin_bucle_infinito(self):
        fake = Fake(self.root, good_from=99)
        report = self._run(fake)
        dev_calls = [c for c in fake.calls if c["agent"] == "developer"]
        self.assertLessEqual(len(dev_calls), 3)
        self.assertTrue(report.stopped)
        self.assertFalse(report.ok)
        self.assertNotIn("code-reviewer", [c["agent"] for c in fake.calls])


if __name__ == "__main__":
    unittest.main()
