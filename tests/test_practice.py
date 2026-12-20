"""Fase 10: modo prácticas DAW con un runner simulado (0 tokens)."""
import base64
import io
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import budget, practice as daw, project as proj, runner  # noqa: E402

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except ImportError:  # pragma: no cover
    HAVE_FASTAPI = False

PLAN = {"title": "Calculadora", "language": "python",
        "requirements": ["Sumar dos números", "Dividir controlando el cero"],
        "knowledge": ["funciones en Python", "excepciones", "pruebas con unittest", "consultas SQL", "algo raro"],
        "sections": [{"id": "1", "title": "Suma", "description": "Función suma(a, b).", "kind": "codigo"},
                     {"id": "2", "title": "División", "description": "division(a, b) con ValueError.", "kind": "código"},
                     {"id": "3", "title": "Pregunta", "description": "¿Qué es una excepción?", "kind": "teoria"}],
        "test_command": "python -m unittest discover -s practicas/calculadora"}

CALLS = []


def fake_run(root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
    CALLS.append((agent, model, prompt))
    r = runner.RunResult(agent=agent, ok=True, usage={f"claude-{model or 'haiku'}": {"context": 4000, "output": 80}})
    contract = {"status": "ok", "summary": "hecho", "files_changed": [], "verified": "none"}
    folder = Path(root) / "practicas" / "calculadora"
    if prompt.startswith("Modo análisis"):
        contract["plan"] = PLAN
    elif agent == "tutor" and "Resuelve SOLO el apartado 1" in prompt:
        (folder / "calc.py").write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")
    elif agent == "developer" and "práctica completa" in prompt:
        (folder / "calc.py").write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")
        (folder / "test_calc.py").write_text(
            "import unittest\nfrom calc import suma\n\nclass T(unittest.TestCase):\n"
            "    def test_suma(self):\n        self.assertEqual(suma(2, 3), 5)\n", encoding="utf-8")
    elif agent == "tutor" and "README.md con" in prompt:
        (folder / "README.md").write_text("# Calculadora\n", encoding="utf-8")
    r.text = "Respuesta del agente"
    r.contract = contract
    return r


def docx_bytes(paragraphs):
    xml = ('<?xml version="1.0"?><w:document xmlns:w="w"><w:body>'
           + "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs) + "</w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


class TestPiezas(unittest.TestCase):
    def test_slug_y_modulos(self):
        self.assertEqual(daw.slugify("Práctica 3: Login con sesiones!"), "practica-3-login-con-sesiones")
        self.assertEqual(daw.module_of("Sesiones en PHP"), "Desarrollo web en entorno servidor")
        self.assertEqual(daw.module_of("JOIN entre tablas"), "Bases de datos")
        self.assertEqual(daw.module_of("Flexbox"), "Diseño de interfaces web")
        self.assertEqual(daw.module_of("manipular el DOM"), "Desarrollo web en entorno cliente")
        self.assertEqual(daw.module_of("herencia"), "Programación")
        self.assertEqual(daw.module_of("algo raro"), "General")
        self.assertEqual(daw.module_of("Formularios en HTML"), "Lenguajes de marcas")
        self.assertEqual(daw.module_of("Formularios con POST"), "Desarrollo web en entorno servidor")
        # Visto en la prueba real: "relación" no debe llevarlo a Bases de datos
        self.assertEqual(daw.module_of("Tipos numéricos en Python: int, float y la relación bool ⊂ int"), "Programación")

    def test_comando_de_pruebas(self):
        for ok in ("python -m unittest discover -s practicas/x", "php -l practicas/x/index.php", "pytest practicas/x",
                   "npm test", "vendor/bin/phpunit tests"):
            self.assertEqual(daw.check_test_command(ok), ok)
        for bad in ("rm -rf /", "python -m unittest; del *", "npm test && curl x", "python script.py",
                    "pytest ../../otro", "php -l x > salida.txt", "powershell -c algo"):
            with self.assertRaises(daw.PracticeError, msg=bad):
                daw.check_test_command(bad)
        self.assertIsNone(daw.check_test_command(""))

    def test_enunciado_en_varios_formatos(self):
        self.assertEqual(daw.statement_text("e.docx", docx_bytes(["1. Crea un login", "2. Usa sesiones &amp; cookies"])),
                         "1. Crea un login\n2. Usa sesiones & cookies")
        html = b"<html><style>p{}</style><body><h1>Pr\xc3\xa1ctica</h1><p>Haz un CRUD</p></body></html>"
        self.assertEqual(daw.statement_text("e.html", html), "Práctica\nHaz un CRUD")
        self.assertIsNone(daw.statement_text("e.pdf", b"%PDF-1.4"))
        with self.assertRaises(daw.PracticeError):
            daw.statement_text("e.exe", b"MZ")
        with self.assertRaises(daw.PracticeError):
            daw.statement_text("e.txt", b"x" * (daw.MAX_UPLOAD + 1))

    def test_plan_normalizado_y_asignacion(self):
        plan = daw.normalize_plan(PLAN, "calculadora")
        self.assertEqual([s["kind"] for s in plan["sections"]], ["codigo", "codigo", "teoria"])
        self.assertEqual(plan["knowledge"][3]["module"], "Bases de datos")
        self.assertEqual(plan["suggested_test_command"], PLAN["test_command"])
        bad = dict(PLAN, test_command="python -m unittest; rm -rf /")
        self.assertIsNone(daw.normalize_plan(bad, "x")["suggested_test_command"])
        with self.assertRaises(daw.PracticeError):
            daw.normalize_plan({"sections": []}, "x")
        sec = plan["sections"][0]
        self.assertEqual(daw.assign(sec, "aprendizaje"), "tutor")
        self.assertEqual(daw.assign(sec, "practica"), "tutor")
        self.assertEqual(daw.assign(sec, "desarrollo"), "developer")
        self.assertEqual(daw.assign(plan["sections"][2], "desarrollo"), "tutor")


class TestAcciones(unittest.TestCase):
    def setUp(self):
        self._run, runner.run = runner.run, fake_run
        self._home = budget.HOME
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-daw-home-"))
        self.root = Path(tempfile.mkdtemp(prefix="cmm-daw-"))
        proj.init_project(self.root)
        CALLS.clear()
        src = daw.save_statement(self.root, "calculadora", text="1. Suma\n2. División\n3. ¿Qué es una excepción?")
        self.pr = {"id": 1, "title": "Calculadora", "slug": "calculadora", "mode": "practica", "status": "sin_analizar",
                   "source": src, "plan": None, "test_command": None, "tests_allowed": 0}

    def tearDown(self):
        runner.run, budget.HOME = self._run, self._home
        shutil.rmtree(self.root, ignore_errors=True)

    def _analyze(self):
        report, up = daw.run(self.root, self.pr, "analizar")
        self.pr.update(up)
        return report, up

    def test_analizar_una_llamada_barata(self):
        report, up = self._analyze()
        self.assertEqual(len(CALLS), 1)
        agent, model, prompt = CALLS[0]
        self.assertEqual((agent, model), ("tutor", "haiku"))
        self.assertIn("1. Suma", prompt)  # el enunciado va en el mensaje: no hace falta leerlo
        self.assertEqual(up["status"], "lista")
        self.assertEqual(len(up["plan"]["sections"]), 3)
        self.assertEqual(up["test_command"], PLAN["test_command"])
        self.assertTrue((self.root / "practicas" / "calculadora" / "plan.json").exists())

    def test_pista_no_crea_archivos_y_solo_lleva_su_apartado(self):
        self._analyze()
        report, up = daw.run(self.root, self.pr, "pista", "2")
        agent, model, prompt = CALLS[-1]
        self.assertEqual(agent, "tutor")
        self.assertIn("Modo aprendizaje", prompt)
        self.assertIn("División", prompt)
        self.assertNotIn("Suma:", prompt)
        self.assertEqual(report.files, [])
        self.assertEqual(up["plan"]["sections"][1]["status"], "con_pista")

    def test_resolver_apartado_sin_pruebas_aprobadas(self):
        self._analyze()
        report, up = daw.run(self.root, self.pr, "resolver", "1")
        self.assertEqual(report.files, ["practicas/calculadora/calc.py"])
        self.assertEqual(report.tests, [])  # el comando no está aprobado: la app no ejecuta nada
        self.assertEqual(up["plan"]["sections"][0]["status"], "hecho")
        self.assertEqual(up["status"], "en_curso")

    def test_completa_con_pruebas_revision_y_readme(self):
        self._analyze()
        self.pr.update(mode="desarrollo", tests_allowed=1,
                       test_command="python -m unittest discover -s practicas/calculadora")
        report, up = daw.run(self.root, self.pr, "completa")
        self.assertEqual([c[0] for c in CALLS[1:]], ["developer", "code-reviewer", "tutor"])
        self.assertTrue(report.tests and report.tests[-1]["ok"], report.tests)
        self.assertIn("Pruebas ejecutadas por la app: pasan", CALLS[-1][2])
        self.assertIn("practicas/calculadora/README.md", report.files)
        self.assertEqual(up["status"], "terminada")
        self.assertTrue(all(s["status"] == "hecho" for s in up["plan"]["sections"]))

    def test_sin_comando_la_app_lo_propone_y_probar_no_gasta(self):
        self._analyze()
        self.pr.update(mode="desarrollo", test_command=None, tests_allowed=0)
        report, up = daw.run(self.root, self.pr, "completa")
        self.assertEqual(report.tests, [])
        # el developer dejó test_calc.py en la carpeta: la app propone el comando, pero no lo ejecuta sin permiso
        self.assertEqual(up["test_command"], "python -m unittest discover -s practicas/calculadora")
        self.pr.update(up, tests_allowed=1)
        n = len(CALLS)
        report, _ = daw.run(self.root, self.pr, "probar")
        self.assertEqual(len(CALLS), n)  # 0 llamadas a Claude
        self.assertTrue(report.ok and report.tests[-1]["ok"], report.tests)
        self.pr["tests_allowed"] = 0
        with self.assertRaises(daw.PracticeError):
            daw.run(self.root, self.pr, "probar")

    def test_comando_por_defecto(self):
        folder = self.root / "practicas" / "calculadora"
        self.assertIsNone(daw.default_test_command(self.root, "calculadora"))
        (folder / "test_x.py").write_text("", encoding="utf-8")
        cmd = daw.default_test_command(self.root, "calculadora")
        self.assertEqual(cmd, "python -m unittest discover -s practicas/calculadora")
        self.assertEqual(daw.check_test_command(cmd), cmd)
        (folder / "test_x.py").unlink()
        (folder / "index.php").write_text("<?php", encoding="utf-8")
        self.assertEqual(daw.default_test_command(self.root, "calculadora"), "php -l practicas/calculadora/index.php")

    def test_revisar_codigo_del_alumno(self):
        self._analyze()
        (self.root / "practicas" / "calculadora" / "calc.py").write_text("def suma(a, b): return a - b\n", encoding="utf-8")
        daw.run(self.root, self.pr, "revisar", "1")
        agent, _, prompt = CALLS[-1]
        self.assertEqual(agent, "code-reviewer")
        self.assertIn("return a - b", prompt)
        self.assertIn("sin darle el código corregido", prompt)

    def test_sin_plan_no_avanza(self):
        with self.assertRaises(daw.PracticeError):
            daw.run(self.root, self.pr, "resolver", "1")


@unittest.skipUnless(HAVE_FASTAPI, "FastAPI no instalado")
class TestAPIPracticas(unittest.TestCase):
    def setUp(self):
        from app.main import create_app
        self._home, self._run = budget.HOME, runner.run
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-daw-api-"))
        runner.run = fake_run
        self.app = create_app(port=8000, db_path=budget.HOME / "t.db")
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8000")
        self.client.__enter__()
        self.h = {"Authorization": f"Bearer {self.app.state.token}"}
        self.dir = Path(tempfile.mkdtemp(prefix="cmm-daw-proj-"))
        self.pid = self.client.post("/api/projects", headers=self.h, json={"path": str(self.dir)}).json()["id"]

    def tearDown(self):
        self.client.__exit__(None, None, None)
        for _ in range(100):
            if not self.app.state.tm.busy():
                break
            time.sleep(0.02)
        self.app.state.db.close()
        budget.HOME, runner.run = self._home, self._run

    def _wait(self, tid):
        for _ in range(200):
            t = self.client.get(f"/api/tasks/{tid}", headers=self.h).json()
            if t["status"] not in ("en_cola", "ejecutando"):
                return t
            time.sleep(0.02)
        self.fail("la tarea no terminó")

    def test_flujo_completo(self):
        r = self.client.post(f"/api/projects/{self.pid}/practices", headers=self.h,
                             json={"title": "Calculadora", "mode": "practica", "text": "1. Suma\n2. División"})
        self.assertEqual(r.status_code, 201, r.text)
        prid = r.json()["practice"]["id"]
        self.assertEqual(r.json()["practice"]["status"], "analizando")
        self._wait(r.json()["task"]["id"])
        p = self.client.get(f"/api/practices/{prid}", headers=self.h).json()
        self.assertEqual(p["status"], "lista")
        self.assertEqual([s["agent"] for s in p["plan"]["sections"]], ["tutor", "tutor", "tutor"])
        self.assertEqual(p["tests_allowed"], 0)

        # El comando lo aprueba el usuario; uno peligroso se rechaza
        bad = self.client.patch(f"/api/practices/{prid}", headers=self.h, json={"test_command": "python -m unittest; del x"})
        self.assertEqual(bad.status_code, 400)
        ok = self.client.patch(f"/api/practices/{prid}", headers=self.h, json={"tests_allowed": True})
        self.assertEqual(ok.json()["tests_allowed"], 1)
        again = self.client.patch(f"/api/practices/{prid}", headers=self.h, json={"test_command": "pytest practicas/calculadora"})
        self.assertEqual(again.json()["tests_allowed"], 0)  # comando nuevo: hay que volver a aprobarlo

        # En modo práctica no se resuelve todo de golpe; en desarrollo sí, y cambian los agentes
        self.assertEqual(self.client.post(f"/api/practices/{prid}/run", headers=self.h, json={"action": "completa"}).status_code, 400)
        p = self.client.patch(f"/api/practices/{prid}", headers=self.h, json={"mode": "desarrollo"}).json()
        self.assertEqual([s["agent"] for s in p["plan"]["sections"]], ["developer", "developer", "tutor"])
        self.assertEqual(self.client.post(f"/api/practices/{prid}/run", headers=self.h,
                                          json={"action": "resolver", "section": "9"}).status_code, 400)

        t = self.client.post(f"/api/practices/{prid}/run", headers=self.h, json={"action": "completa"}).json()
        t = self._wait(t["id"])
        self.assertEqual(t["status"], "ok", t)
        self.assertTrue(t["task"].startswith("[Práctica: Calculadora]"))
        self.assertEqual(self.client.get(f"/api/practices/{prid}", headers=self.h).json()["status"], "terminada")
        self.assertTrue((self.dir / "practicas" / "calculadora" / "README.md").exists())

        r = self.client.delete(f"/api/practices/{prid}", headers=self.h).json()
        self.assertFalse(r["files_deleted"])
        self.assertTrue((self.dir / "practicas" / "calculadora").exists())

    def test_subir_docx(self):
        data = base64.b64encode(docx_bytes(["1. Crea un login", "2. Usa sesiones"])).decode()
        r = self.client.post(f"/api/projects/{self.pid}/practices", headers=self.h,
                             json={"mode": "aprendizaje", "file_name": "Práctica login.docx", "file_b64": data})
        self.assertEqual(r.status_code, 201, r.text)
        p = r.json()["practice"]
        self.assertEqual(p["slug"], "practica-login")
        folder = self.dir / "practicas" / "practica-login"
        self.assertTrue((folder / "enunciado.docx").exists())
        self.assertIn("Usa sesiones", (folder / "enunciado.md").read_text(encoding="utf-8"))
        self._wait(r.json()["task"]["id"])
        bad = self.client.post(f"/api/projects/{self.pid}/practices", headers=self.h,
                               json={"file_name": "x.exe", "file_b64": base64.b64encode(b"MZ").decode()})
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.client.post(f"/api/projects/{self.pid}/practices", headers=self.h,
                                          json={"text": "   "}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
