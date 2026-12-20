"""Pruebas de la API local con un runner simulado (0 tokens).

Necesitan las dependencias de backend/requirements-dev.txt; si no están, se saltan.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except ImportError:  # pragma: no cover
    HAVE_FASTAPI = False

from cmm import budget, runner  # noqa: E402

BASE = "http://127.0.0.1:8000"


def fake_run(root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
    if on_step:
        on_step(runner.Step(time.time(), agent, "start", f"claude-{model}"))
    if agent == "developer":
        (Path(root) / "hola.py").write_text("print('hola')\n", encoding="utf-8")
    r = runner.RunResult(agent=agent, ok=True, usage={f"claude-{model or 'haiku'}": {"context": 4000, "output": 50}})
    r.text = "Respuesta"
    r.contract = {"status": "ok", "summary": "hecho"}
    return r


def slow_run(root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
    for _ in range(100):
        if runner.cancelled():
            break
        time.sleep(0.02)
    return runner.RunResult(agent=agent, ok=False, error="cancelada por el usuario")


@unittest.skipUnless(HAVE_FASTAPI, "FastAPI no instalado")
class TestAPI(unittest.TestCase):
    def setUp(self):
        from app.main import create_app
        self._home, self._run = budget.HOME, runner.run
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-api-home-"))
        runner.run = fake_run
        self.app = create_app(port=8000, db_path=budget.HOME / "test.db")
        self.client = TestClient(self.app, base_url=BASE)
        self.client.__enter__()
        self.h = {"Authorization": f"Bearer {self.app.state.token}"}
        self.dir = Path(tempfile.mkdtemp(prefix="cmm-api-proj-"))

    def tearDown(self):
        self.client.__exit__(None, None, None)
        for _ in range(100):  # espera a que el hilo de la tarea suelte la base de datos
            if not self.app.state.tm.busy():
                break
            time.sleep(0.02)
        self.app.state.db.close()
        budget.HOME, runner.run = self._home, self._run

    def _project(self):
        r = self.client.post("/api/projects", headers=self.h, json={"path": str(self.dir), "name": "demo"})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def _wait(self, tid, states=("ok", "revisar", "error", "cancelada", "bloqueada")):
        for _ in range(200):
            t = self.client.get(f"/api/tasks/{tid}", headers=self.h).json()
            if t["status"] in states:
                return t
            time.sleep(0.02)
        self.fail("la tarea no terminó")

    # --- seguridad
    def test_sin_token_401(self):
        self.assertEqual(self.client.get("/api/projects").status_code, 401)
        self.assertEqual(self.client.get("/api/projects", headers={"Authorization": "Bearer malo"}).status_code, 401)

    def test_origen_ajeno_403(self):
        r = self.client.get("/api/projects", headers={**self.h, "Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_host_ajeno_403(self):
        r = self.client.get("/api/projects", headers={**self.h, "Host": "evil.example:8000"})
        self.assertEqual(r.status_code, 403)

    def test_token_fuera_del_repo(self):
        self.assertTrue(str(budget.HOME) in str(Path(budget.HOME) / "token"))
        self.assertGreaterEqual(len(self.app.state.token), 32)

    # --- proyectos
    def test_rutas_no_validas(self):
        for path in ["relativa/ruta", "/", str(Path.home())]:
            with self.subTest(path=path):
                r = self.client.post("/api/projects", headers=self.h, json={"path": path})
                self.assertIn(r.status_code, (400, 404, 422), r.text)

    def test_crear_proyecto_copia_plantilla(self):
        p = self._project()
        self.assertTrue((self.dir / ".claude" / "agents" / "developer.md").exists())
        self.assertEqual(self.client.post("/api/projects", headers=self.h, json={"path": str(self.dir)}).status_code, 409)
        self.assertEqual(self.client.get(f"/api/projects/{p['id']}", headers=self.h).json()["name"], "demo")

    # --- tareas
    def test_explicar_no_llama_a_claude(self):
        p = self._project()
        runner.run = lambda *a, **k: self.fail("no debería llamar a Claude")
        r = self.client.post(f"/api/projects/{p['id']}/explain", headers=self.h,
                             json={"task": "Audita la seguridad de login.php"}).json()
        self.assertEqual(r["steps"], ["security-auditor"])
        self.assertEqual(r["models"]["security-auditor"]["model"], "sonnet")

    def test_tarea_completa_y_eventos(self):
        p = self._project()
        r = self.client.post(f"/api/projects/{p['id']}/tasks", headers=self.h, json={"task": "Explica qué es PDO"})
        self.assertEqual(r.status_code, 202)
        t = self._wait(r.json()["id"])
        self.assertEqual(t["status"], "ok")
        self.assertEqual(t["result"]["contract"]["summary"], "hecho")
        self.assertTrue(any(e["kind"] == "route" for e in t["events"]))
        u = self.client.get("/api/usage", headers=self.h).json()
        self.assertEqual(u["tasks"], 1)
        self.assertIn("claude-haiku", u["by_model"])

    def test_websocket_recibe_pasos(self):
        p = self._project()
        with self.client.websocket_connect(f"ws://127.0.0.1:8000/ws?token={self.app.state.token}") as ws:
            self.assertEqual(ws.receive_json()["type"], "hello")
            self.client.post(f"/api/projects/{p['id']}/tasks", headers=self.h, json={"task": "Explica qué es PDO"})
            kinds = set()
            for _ in range(10):
                msg = ws.receive_json()
                kinds.add(msg["type"])
                if msg["type"] == "task" and msg["task"]["status"] == "ok":
                    break
            self.assertIn("step", kinds)

    def test_websocket_sin_token(self):
        from starlette.websockets import WebSocketDisconnect
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("ws://127.0.0.1:8000/ws") as ws:
                ws.receive_json()

    def test_una_tarea_a_la_vez_y_cancelar(self):
        p = self._project()
        runner.run = slow_run
        t1 = self.client.post(f"/api/projects/{p['id']}/tasks", headers=self.h, json={"task": "Explica algo largo"})
        t2 = self.client.post(f"/api/projects/{p['id']}/tasks", headers=self.h, json={"task": "Otra cosa"})
        self.assertEqual(t2.status_code, 409)
        time.sleep(0.05)
        self.assertEqual(self.client.post(f"/api/tasks/{t1.json()['id']}/cancel", headers=self.h).status_code, 200)
        self.assertEqual(self._wait(t1.json()["id"])["status"], "cancelada")

    def test_validacion_de_entrada(self):
        p = self._project()
        bad = [{"task": ""}, {"task": "x" * 9000}, {"task": "hola", "agent": "root"}, {"task": "hola", "model": "opus"}]
        for body in bad:
            with self.subTest(body=str(body)[:40]):
                r = self.client.post(f"/api/projects/{p['id']}/tasks", headers=self.h, json=body)
                self.assertEqual(r.status_code, 422)

    def test_no_acepta_el_escritorio_entero(self):
        from app.main import desktop_dir
        r = self.client.post("/api/projects", headers=self.h, json={"path": str(desktop_dir())})
        if desktop_dir() != Path.home():
            self.assertEqual(r.status_code, 400, r.text)

    def test_quitar_proyecto_no_borra_archivos(self):
        p = self._project()
        r = self.client.delete(f"/api/projects/{p['id']}", headers=self.h).json()
        self.assertFalse(r["files_deleted"])
        self.assertTrue((self.dir / ".claude").exists())
        self.assertEqual(self.client.get("/api/projects", headers=self.h).json(), [])

    def test_texto_sin_bloque_json(self):
        p = self._project()
        r = self.client.post(f"/api/projects/{p['id']}/tasks", headers=self.h, json={"task": "Explica qué es PDO"})
        t = self._wait(r.json()["id"])
        self.assertEqual(t["result"]["text"], "Respuesta")

    def test_ruta_por_defecto_escritorio(self):
        d = self.client.get("/api/defaults", headers=self.h).json()
        self.assertTrue(Path(d["project_base"]).is_dir())

    # --- fase 9: archivos y versiones
    def test_archivos_y_cambios_de_la_tarea(self):
        pid = self._project()["id"]
        r = self.client.post(f"/api/projects/{pid}/fs/file", headers=self.h, json={"path": "docs/notas.md", "content": "# Notas\n"})
        self.assertEqual(r.status_code, 201, r.text)
        f = self.client.get(f"/api/projects/{pid}/fs/file", headers=self.h, params={"path": "docs/notas.md"}).json()
        self.assertEqual(f["text"], "# Notas\n")
        r = self.client.put(f"/api/projects/{pid}/fs/file", headers=self.h,
                            json={"path": "docs/notas.md", "content": "# Notas\nmás\n", "base_sha": f["sha"]})
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.put(f"/api/projects/{pid}/fs/file", headers=self.h,
                            json={"path": "docs/notas.md", "content": "x", "base_sha": f["sha"]})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.client.get(f"/api/projects/{pid}/fs/file", headers=self.h,
                                         params={"path": "../fuera"}).status_code, 400)
        self.assertEqual(self.client.put(f"/api/projects/{pid}/fs/file", headers=self.h,
                                         json={"path": ".claude/hooks/guard.py", "content": ""}).status_code, 403)
        names = [e["name"] for e in self.client.get(f"/api/projects/{pid}/fs", headers=self.h).json()["entries"]]
        self.assertIn("docs", names)
        self.assertNotIn(".git", names)

        t = self.client.post(f"/api/projects/{pid}/tasks", headers=self.h, json={"task": "Crea hola.py", "agent": "developer"}).json()
        t = self._wait(t["id"])
        d = self.client.get(f"/api/tasks/{t['id']}/diff", headers=self.h)
        self.assertEqual(d.status_code, 200, d.text)
        self.assertEqual([(f["path"], f["status"]) for f in d.json()["files"]], [("hola.py", "nuevo")])

        g = self.client.get(f"/api/projects/{pid}/git", headers=self.h).json()
        self.assertTrue(g["repo"])
        self.assertIn("hola.py", [c["path"] for c in g["changes"]])
        self.assertFalse(any(c["path"].startswith(".claude") for c in g["changes"]))

    def test_no_se_edita_con_una_tarea_en_marcha(self):
        runner.run = slow_run
        pid = self._project()["id"]
        t = self.client.post(f"/api/projects/{pid}/tasks", headers=self.h, json={"task": "Algo largo", "agent": "developer"}).json()
        r = self.client.post(f"/api/projects/{pid}/fs/file", headers=self.h, json={"path": "a.txt", "content": "x"})
        self.assertEqual(r.status_code, 409)
        self.client.post(f"/api/tasks/{t['id']}/cancel", headers=self.h)
        self._wait(t["id"])

    def test_agentes_y_perfiles(self):
        ids = {a["id"] for a in self.client.get("/api/agents", headers=self.h).json()}
        self.assertEqual(ids, {"manager", "developer", "architect", "code-reviewer", "tester", "tutor",
                               "security-auditor"})
        r = self.client.get("/api/profiles", headers=self.h)
        self.assertEqual(r.json()["default"], "ahorro")
        self.assertIn("charset=utf-8", r.headers["content-type"])


if __name__ == "__main__":
    unittest.main()
