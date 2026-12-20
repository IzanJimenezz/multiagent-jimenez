"""Pruebas del orquestador con un runner simulado (0 tokens)."""
import json
import os
import sys
import tempfile
import shutil as _sh
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import orchestrator, project, runner  # noqa: E402


PY = "python" if _sh.which("python") else "python3"  # la app solo acepta comandos de pruebas conocidos

class FakeRunner:
    """Simula a developer: la primera vez deja un error, la segunda lo corrige."""

    def __init__(self, root):
        self.root, self.calls = Path(root), []

    def __call__(self, root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
        self.calls.append((agent, model, prompt))
        r = runner.RunResult(agent=agent, ok=True, usage={"claude-haiku-5-5": {"context": 5000, "output": 100}})
        good = len(self.calls) > 1
        (self.root / "calc.py").write_text("def suma(a, b):\n    return a + b\n" if good else
                                           "def suma(a, b):\n    return a - b\n", encoding="utf-8")
        r.contract = {"status": "ok", "summary": "calc", "files_changed": ["calc.py"]}
        return r


class TestOrquestador(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cmm-orq-"))
        project.init_project(self.root, test_command=f'{PY} -m unittest discover -s tests -q')
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_calc.py").write_text(
            "import unittest, sys, os\nsys.path.insert(0, os.getcwd())\nfrom calc import suma\n"
            "class T(unittest.TestCase):\n    def test_suma(self):\n        self.assertEqual(suma(2, 3), 5)\n",
            encoding="utf-8")
        self.fake = FakeRunner(self.root)
        self._orig = runner.run
        runner.run = self.fake

    def tearDown(self):
        runner.run = self._orig

    def test_init_copia_plantilla(self):
        self.assertTrue((self.root / ".claude" / "agents" / "developer.md").exists())
        self.assertTrue((self.root / ".claude" / "settings.json").exists())
        self.assertIn(".claude/logs/", (self.root / ".gitignore").read_text(encoding="utf-8"))

    def test_directo_corrige_tras_fallo(self):
        report = orchestrator.run_direct(self.root, "developer", "crea suma")
        self.assertEqual([t["ok"] for t in report.tests], [False, True])
        self.assertEqual([c[0] for c in self.fake.calls], ["developer", "developer"])
        self.assertIn("Final de la salida", self.fake.calls[1][2])
        self.assertTrue(report.ok)
        log = (self.root / ".claude" / "logs" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(log[-1])["agents_used"], {"developer": 2})

    def test_limite_de_ciclos(self):
        runner.run = lambda *a, **k: self._broken()
        report = orchestrator.run_direct(self.root, "developer", "crea suma")
        self.assertEqual(len(report.tests), 3)  # 1 inicial + 2 ciclos de corrección como máximo
        self.assertFalse(report.ok)

    def _broken(self):
        (self.root / "calc.py").write_text("def suma(a, b):\n    return 0\n", encoding="utf-8")
        return runner.RunResult(agent="developer", ok=True)

    def test_sin_cambios_no_ejecuta_pruebas(self):
        runner.run = lambda *a, **k: runner.RunResult(agent="tutor", ok=True)
        report = orchestrator.run_direct(self.root, "tutor", "explica sesiones")
        self.assertEqual(report.tests, [])

    def test_solo_archivos_de_la_tarea_y_unicode(self):
        (self.root / "Documentación previa.zip").write_bytes(b"x")  # ya estaba antes de la tarea
        runner.run = self.fake
        report = orchestrator.run_direct(self.root, "developer", "crea suma")
        self.assertIn("calc.py", report.files)
        self.assertNotIn("Documentación previa.zip", report.files)
        (self.root / "nuevo ñ.py").write_text("x", encoding="utf-8")
        before = project.snapshot(self.root)
        (self.root / "nuevo ñ.py").write_text("xy", encoding="utf-8")
        self.assertEqual(project.touched(self.root, before), ["nuevo ñ.py"])

    def test_manager_no_valido_en_directo(self):
        with self.assertRaises(ValueError):
            orchestrator.run_direct(self.root, "manager", "x")


if __name__ == "__main__":
    unittest.main()
