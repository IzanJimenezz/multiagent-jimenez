"""Frenos de cuota, caché de tareas y aviso de tareas grandes (0 tokens)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import budget, cache, orchestrator, project, router, runner  # noqa: E402


class TmpHome(unittest.TestCase):
    def setUp(self):
        self._home = budget.HOME
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-home-"))

    def tearDown(self):
        budget.HOME = self._home

    def set_quota(self, util, status="allowed", resets_in=3600):
        budget.record_event({"status": status, "utilization": util, "resetsAt": int(time.time()) + resets_in,
                             "rateLimitType": "five_hour"})


class TestFrenos(TmpHome):
    def test_sin_datos(self):
        self.assertEqual(budget.check().level, "sin_datos")

    def test_umbrales(self):
        for util, level in [(0.2, "libre"), (0.55, "solo_haiku"), (0.8, "confirmar"), (0.93, "detener")]:
            with self.subTest(util=util):
                self.set_quota(util)
                b = budget.check()
                self.assertEqual(b.level, level)
                self.assertAlmostEqual(b.pct, util * 100)

    def test_estado_sin_porcentaje(self):
        self.set_quota(None, status="allowed")
        b = budget.check()
        self.assertEqual(b.level, "libre")
        self.assertIn("umbral de aviso", b.message)
        self.set_quota(None, status="allowed_warning")
        self.assertEqual(budget.check().level, "solo_haiku")

    def test_rechazo_detiene(self):
        self.set_quota(None, status="rejected")
        self.assertEqual(budget.check().level, "detener")

    def test_ventana_caducada_no_cuenta(self):
        self.set_quota(0.95, resets_in=-10)
        self.assertEqual(budget.check().level, "sin_datos")

    def test_status_line(self):
        (budget.HOME / "statusline.json").write_text(json.dumps(
            {"rate_limits": {"five_hour": {"used_percentage": 77, "resets_at": int(time.time()) + 600}}}))
        self.assertEqual(budget.check().level, "confirmar")

    def test_evento_en_el_stream(self):
        p = runner.EventParser("tutor")
        steps = p.feed(json.dumps({"type": "rate_limit_event", "rate_limit_info": {
            "status": "allowed_warning", "utilization": 0.6, "resetsAt": int(time.time()) + 900}}))
        self.assertEqual(steps[0].kind, "quota")
        self.assertIn("60 %", steps[0].detail)
        self.assertEqual(budget.check().level, "solo_haiku")


class FakeTutor:
    def __init__(self):
        self.calls = []

    def __call__(self, root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
        self.calls.append((agent, model))
        r = runner.RunResult(agent=agent, ok=True, usage={f"claude-{model}": {"context": 4000, "output": 100}})
        r.text = "Una cookie es..."
        r.contract = {"status": "ok", "summary": "Explicado qué es una cookie"}
        return r


class TestCacheYPreflight(TmpHome):
    def setUp(self):
        super().setUp()
        self.root = Path(tempfile.mkdtemp(prefix="cmm-cache-"))
        project.init_project(self.root)
        (self.root / "index.php").write_text("<?php echo 1;", encoding="utf-8")
        self.fake = FakeTutor()
        self._orig = runner.run
        runner.run = self.fake

    def tearDown(self):
        runner.run = self._orig
        super().tearDown()

    def test_pregunta_repetida_sale_de_cache(self):
        r1 = orchestrator.run_auto(self.root, "Explica qué es una cookie en PHP")
        r2 = orchestrator.run_auto(self.root, "explica  que es una COOKIE en php")
        self.assertEqual(len(self.fake.calls), 1)
        self.assertTrue(r1.ok and r2.ok)
        self.assertEqual(r2.mode, "caché")
        self.assertEqual(r2.runs, [])

    def test_cambio_en_archivos_invalida_cache(self):
        orchestrator.run_auto(self.root, "Explica qué es una cookie en PHP")
        time.sleep(0.01)
        (self.root / "index.php").write_text("<?php echo 2; // cambiado", encoding="utf-8")
        orchestrator.run_auto(self.root, "Explica qué es una cookie en PHP")
        self.assertEqual(len(self.fake.calls), 2)

    def test_sin_cache(self):
        orchestrator.run_auto(self.root, "Explica qué es una cookie en PHP")
        orchestrator.run_auto(self.root, "Explica qué es una cookie en PHP", use_cache=False)
        self.assertEqual(len(self.fake.calls), 2)

    def test_freno_detener_no_llama(self):
        self.set_quota(0.95)
        r = orchestrator.run_auto(self.root, "Explica qué es una cookie en PHP")
        self.assertEqual(r.mode, "bloqueada")
        self.assertEqual(self.fake.calls, [])

    def test_freno_confirmar(self):
        self.set_quota(0.8)
        self.assertEqual(orchestrator.run_auto(self.root, "Explica qué es una sesión").mode, "bloqueada")
        self.assertTrue(orchestrator.run_auto(self.root, "Explica qué es una sesión", confirm=True).ok)

    def test_freno_solo_haiku(self):
        self.set_quota(0.6)
        orchestrator.run_auto(self.root, "Audita la seguridad de index.php")
        self.assertEqual(self.fake.calls[-1], ("security-auditor", "haiku"))

    def test_tarea_grande_pide_confirmacion(self):
        d = router.classify("Refactoriza todo el proyecto para usar POO")
        self.assertFalse(orchestrator.preflight(self.root, "Refactoriza todo el proyecto para usar POO", d).ok)
        self.assertTrue(orchestrator.preflight(self.root, "Refactoriza todo el proyecto para usar POO", d,
                                               confirm=True).ok)

    def test_estado_del_proyecto(self):
        s1 = cache.project_state(self.root)
        self.assertEqual(s1, cache.project_state(self.root))
        (self.root / "nuevo.py").write_text("x = 1", encoding="utf-8")
        self.assertNotEqual(s1, cache.project_state(self.root))


if __name__ == "__main__":
    unittest.main()
