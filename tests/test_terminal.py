"""Fase 11: terminal con permisos y ejecución aislada (0 tokens)."""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import budget, terminal as term  # noqa: E402

try:
    from fastapi.testclient import TestClient
    HAVE_FASTAPI = True
except ImportError:  # pragma: no cover
    HAVE_FASTAPI = False

PY = "python" if shutil.which("python") else "python3"


class TestClasificar(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cmm-term-")).resolve()
        (self.root / "src").mkdir()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def cat(self, command, cwd=None):
        return term.classify(self.root, term.split(command), cwd or self.root)[0]

    def test_un_comando_cada_vez(self):
        for bad in ("python a.py; del x", "npm test && npm run build", "python a.py > salida.txt", "type a | more",
                    "echo $(whoami)", "python a.py\nrm x", "echo %USERPROFILE%"):
            with self.assertRaises(term.TerminalError, msg=bad):
                term.split(bad)
        self.assertEqual(term.split(r'python "mi script.py" C:\Users\x'), ["python", "mi script.py", r"C:\Users\x"])

    def test_normales(self):
        for ok in ("python main.py", "py -3 app.py", "node index.js", "php -l index.php", "npm test", "npm run dev",
                   "git status", "git diff", "git commit -m 'Primera versión'", "pytest", "javac Main.java",
                   "java Main", "php -S 127.0.0.1:8000 -t public", "python -m http.server 8000 --bind 127.0.0.1",
                   "python -m venv .venv", "python src/app.py", "python manage.py runserver 127.0.0.1:8000"):
            self.assertEqual(self.cat(ok), "normal", ok)

    def test_dependencias_piden_permiso(self):
        for dep in ("pip install requests", "python -m pip install -r requirements.txt", "npm install",
                    "npm i express", "composer require monolog/monolog", "npx create-vite", "yarn"):
            self.assertEqual(self.cat(dep), "dependencias", dep)

    def test_peligrosos_piden_permiso(self):
        cases = {
            "rm -rf src": "borra", "git push": "publica", "git reset --hard": "descartar", "git clean -fd": "descartar",
            "curl https://example.com": "red", "python -c 'import os'": "código escrito",
            "node -e 'process.exit()'": "código escrito", "php -S 0.0.0.0:8000": "red",
            "python -m http.server 8000 --bind 0.0.0.0": "red", "python ../fuera.py": "fuera del proyecto",
            "python C:/Windows/x.py" if os.name == "nt" else "python /etc/x.py": "fuera del proyecto",
            "programa_raro": "no es un comando conocido", "python leer.py .env": "secretos",
            "git remote add origin https://x": "configuración", "docker run x": "Docker",
        }
        for cmd, why in cases.items():
            cat, reasons = term.classify(self.root, term.split(cmd), self.root)
            self.assertEqual(cat, "peligroso", cmd)
            self.assertTrue(any(why in r for r in reasons), (cmd, reasons))

    def test_bloqueados(self):
        for cmd in ("powershell -c dir", "cmd /c dir", "bash script.sh", "shutdown /s", "reg add x", "claude -p hola",
                    "python leer.py ~/.ssh/id_rsa", "python x.py C:/Users/yo/.claude/.credentials.json",
                    "taskkill /IM explorer.exe", "sudo apt install x", "format C:"):
            self.assertEqual(self.cat(cmd), "bloqueado", cmd)

    def test_programa_del_propio_proyecto(self):
        exe = self.root / "src" / "programa"
        exe.write_text("", encoding="utf-8")
        self.assertEqual(self.cat("./programa", cwd=self.root / "src"), "normal")
        self.assertEqual(self.cat("src/programa"), "normal")

    def test_carpeta_de_trabajo(self):
        with self.assertRaises(term.TerminalError):
            term.resolve_cwd(self.root, "../")
        self.assertEqual(term.resolve_cwd(self.root, "src")[1], self.root / "src")

    def test_entorno_limpio(self):
        os.environ["CMM_TEST_API_KEY"] = "secreto"
        os.environ["GITHUB_TOKEN"] = "secreto"
        os.environ["ANTHROPIC_API_KEY"] = "secreto"
        try:
            env = term.clean_env(self.root)
        finally:
            for k in ("CMM_TEST_API_KEY", "GITHUB_TOKEN", "ANTHROPIC_API_KEY"):
                os.environ.pop(k, None)
        self.assertNotIn("secreto", json.dumps(env))
        self.assertIn("PATH", env)
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")

    def test_pip_sin_venv_no_instala_en_el_sistema(self):
        with self.assertRaises(term.TerminalError) as e:
            term.prepare(self.root, ["pip", "install", "requests"], self.root)
        self.assertIn("python -m venv .venv", str(e.exception))
        # con .venv, python y pip usan el del proyecto
        bindir = self.root / ".venv" / ("Scripts" if os.name == "nt" else "bin")
        bindir.mkdir(parents=True)
        vpy = bindir / ("python.exe" if os.name == "nt" else "python")
        vpy.write_text("", encoding="utf-8")
        argv, notes = term.prepare(self.root, ["pip", "install", "requests"], self.root)
        self.assertEqual(argv[:3], [str(vpy), "-m", "pip"])
        self.assertTrue(notes)

    def test_gitignore_de_dependencias(self):
        self.assertTrue(term.ensure_ignored(self.root, "node_modules"))
        self.assertFalse(term.ensure_ignored(self.root, "node_modules"))
        self.assertEqual(term.dep_folder(["npm", "install"]), "node_modules")
        self.assertEqual(term.dep_folder(["python", "-m", "venv", ".venv"]), ".venv")
        self.assertIsNone(term.dep_folder(["npm", "test"]))

    def test_errores_enlazados_al_codigo(self):
        (self.root / "src" / "app.py").write_text("x\n" * 20, encoding="utf-8")
        (self.root / "index.php").write_text("<?php\n", encoding="utf-8")
        (self.root / "Main.java").write_text("", encoding="utf-8")
        (self.root / "app.js").write_text("", encoding="utf-8")
        out = (f'Traceback (most recent call last):\n  File "{self.root / "src" / "app.py"}", line 12, in <module>\n'
               '  File "/usr/lib/python3/json/__init__.py", line 3, in loads\nZeroDivisionError: division by zero\n')
        e = term.find_errors(self.root, self.root, out)
        self.assertEqual(e[0], {"file": "src/app.py", "line": 12, "message": "ZeroDivisionError: division by zero", "kind": "python"})
        e = term.find_errors(self.root, self.root, "PHP Parse error:  syntax error, unexpected '}' in index.php on line 7\n")
        self.assertEqual((e[0]["file"], e[0]["line"]), ("index.php", 7))
        e = term.find_errors(self.root, self.root, "Main.java:5: error: ';' expected\n")
        self.assertEqual((e[0]["file"], e[0]["line"], e[0]["message"]), ("Main.java", 5, "';' expected"))
        e = term.find_errors(self.root, self.root, f"TypeError: x is not a function\n    at f ({self.root / 'app.js'}:3:9)\n")
        self.assertEqual((e[0]["file"], e[0]["line"], e[0]["message"]), ("app.js", 3, "TypeError: x is not a function"))
        self.assertEqual(term.find_url("Server running at http://127.0.0.1:8000/ ..."), "http://127.0.0.1:8000/")

    def test_objetivos_de_ejecucion(self):
        (self.root / "public").mkdir()
        (self.root / "public" / "index.php").write_text("<?php", encoding="utf-8")
        (self.root / "requirements.txt").write_text("requests\n", encoding="utf-8")
        (self.root / "package.json").write_text(json.dumps({"scripts": {"dev": "vite", "test": "vitest"}}), encoding="utf-8")
        t = term.targets(self.root, {"test_command": "python -m unittest"})
        cmds = [x["command"] for x in t["run"]]
        self.assertEqual(cmds, ["python -m unittest", "npm run dev", "npm test", "php -S 127.0.0.1:8000 -t public"])
        self.assertEqual([d["command"] for d in t["deps"]], ["npm install", "python -m venv .venv"])
        for c in cmds:  # lo que propone la app nunca necesita permiso
            self.assertEqual(self.cat(c), "normal", c)


@unittest.skipUnless(HAVE_FASTAPI, "FastAPI no instalado")
class TestAPITerminal(unittest.TestCase):
    def setUp(self):
        from app.main import create_app
        self._home = budget.HOME
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-term-api-"))
        self.app = create_app(port=8000, db_path=budget.HOME / "t.db")
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8000")
        self.client.__enter__()
        self.h = {"Authorization": f"Bearer {self.app.state.token}"}
        self.dir = Path(tempfile.mkdtemp(prefix="cmm-term-proj-")).resolve()
        self.pid = self.client.post("/api/projects", headers=self.h, json={"path": str(self.dir)}).json()["id"]

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.app.state.term.shutdown()
        self.app.state.db.close()
        budget.HOME = self._home
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_cmd(self, **body):
        return self.client.post(f"/api/projects/{self.pid}/terminal", headers=self.h, json=body)

    def wait(self, rid, secs=30):
        for _ in range(secs * 20):
            r = self.client.get(f"/api/terminal/{rid}", headers=self.h).json()
            if r["status"] != "ejecutando":
                return r
            time.sleep(0.05)
        self.fail("no terminó")

    def test_ejecuta_con_entrada_y_detecta_errores(self):
        (self.dir / "hola.py").write_text("n = input('Nombre: ')\nprint('Hola,', n)\nprint(1/0)\n", encoding="utf-8")
        r = self.run_cmd(command=f"{PY} hola.py", stdin="Ana")
        self.assertEqual(r.status_code, 202, r.text)
        r = self.wait(r.json()["id"])
        self.assertEqual(r["status"], "error")
        self.assertIn("Hola, Ana", r["output"])
        self.assertEqual((r["errors"][0]["file"], r["errors"][0]["line"]), ("hola.py", 3))
        self.assertIn("ZeroDivisionError", r["errors"][0]["message"])
        hist = self.client.get(f"/api/projects/{self.pid}/terminal", headers=self.h).json()["history"]
        self.assertEqual(hist[0]["command"], f"{PY} hola.py")

    def test_permiso_por_comando_y_de_un_solo_uso(self):
        (self.dir / "x.py").write_text("print('ok')", encoding="utf-8")
        r = self.run_cmd(command=f"{PY} -c \"print('hola')\"")
        self.assertEqual(r.status_code, 428)
        token = r.json()["token"]
        self.assertIn("código escrito", r.json()["reasons"][0])
        # el permiso vale solo para ese comando exacto
        other = self.run_cmd(command=f"{PY} -c \"print('adios')\"", confirm=token)
        self.assertEqual(other.status_code, 428)
        r = self.run_cmd(command=f"{PY} -c \"print('hola')\"")
        token = r.json()["token"]
        ok = self.run_cmd(command=f"{PY} -c \"print('hola')\"", confirm=token)
        self.assertEqual(ok.status_code, 202, ok.text)
        self.assertTrue(self.wait(ok.json()["id"])["confirmed"])
        again = self.run_cmd(command=f"{PY} -c \"print('hola')\"", confirm=token)
        self.assertEqual(again.status_code, 428)

    def test_bloqueado_y_sin_shell(self):
        r = self.run_cmd(command="powershell -c Get-ChildItem")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Bloqueado", r.json()["detail"])
        self.assertEqual(self.run_cmd(command=f"{PY} a.py && del x").status_code, 400)
        self.assertEqual(self.run_cmd(command=f"{PY} a.py", cwd="..").status_code, 400)

    def test_tiempo_maximo(self):
        (self.dir / "lento.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
        r = self.wait(self.run_cmd(command=f"{PY} lento.py", timeout=5).json()["id"], 20)
        self.assertEqual(r["status"], "tiempo_agotado")

    def test_servidor_en_segundo_plano(self):
        (self.dir / "index.html").write_text("<h1>Hola</h1>", encoding="utf-8")
        import socket
        with socket.socket() as s:           # un puerto libre: el 8765 puede estar ocupado por otra cosa
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        r = self.run_cmd(command=f"{PY} -m http.server {port} --bind 127.0.0.1", background=True).json()
        url = None
        for _ in range(100):
            info = self.client.get(f"/api/terminal/{r['id']}", headers=self.h).json()
            if info.get("url"):
                url = info["url"]
                break
            time.sleep(0.1)
        self.assertEqual(url, f"http://127.0.0.1:{port}/")
        running = self.client.get(f"/api/projects/{self.pid}/terminal", headers=self.h).json()["running"]
        self.assertEqual([x["id"] for x in running], [r["id"]])
        self.assertEqual(self.client.post(f"/api/terminal/{r['id']}/stop", headers=self.h).status_code, 200)
        self.assertEqual(self.wait(r["id"])["status"], "detenido")


if __name__ == "__main__":
    unittest.main()
