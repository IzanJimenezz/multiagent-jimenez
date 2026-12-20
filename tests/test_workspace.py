"""Fase 9: archivos, cambios y versiones del proyecto (sin Claude, 0 tokens)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from cmm import workspace as ws  # noqa: E402


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@unittest.skipUnless(shutil.which("git"), "git no está instalado")
class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="cmm-ws-"))
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Prueba")
        git(self.root, "config", "user.email", "prueba@example.com")
        (self.root / ".claude" / "agents").mkdir(parents=True)
        (self.root / ".claude" / "agents" / "developer.md").write_text("agente", encoding="utf-8")
        (self.root / "app.py").write_text("print('hola')\n", encoding="utf-8")
        (self.root / ".env").write_text("SECRETO=1\n", encoding="utf-8")
        (self.root / ".gitignore").write_text(".env\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # --- rutas seguras
    def test_no_sale_del_proyecto(self):
        for bad in ("../fuera.txt", "a/../../x", "C:/Windows/win.ini", "/etc/passwd"):
            with self.assertRaises(ws.WorkspaceError, msg=bad):
                ws.read_file(self.root, bad)
        with self.assertRaises(ws.WorkspaceError):
            ws.write_file(self.root, "../fuera.txt", "x", create=True)
        self.assertFalse((self.root.parent / "fuera.txt").exists())

    @unittest.skipIf(os.name == "nt", "los enlaces simbólicos necesitan permisos en Windows")
    def test_enlace_que_sale_del_proyecto(self):
        outside = Path(tempfile.mkdtemp(prefix="cmm-out-"))
        try:
            (outside / "secreto.txt").write_text("no", encoding="utf-8")
            os.symlink(outside, self.root / "enlace")
            with self.assertRaises(ws.WorkspaceError):
                ws.read_file(self.root, "enlace/secreto.txt")
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_zonas_protegidas(self):
        for path in (".claude/agents/developer.md", ".git/config", ".env", "config/.env.local"):
            with self.assertRaises(ws.WorkspaceError, msg=path):
                ws.write_file(self.root, path, "x", create=not (self.root / path).exists())
        with self.assertRaises(ws.WorkspaceError):
            ws.read_file(self.root, ".env")
        self.assertEqual(ws.read_file(self.root, ".claude/agents/developer.md")["read_only"], True)

    # --- explorar, leer, crear y modificar
    def test_listar_oculta_git_y_marca_cambios(self):
        names = {e["name"]: e for e in ws.list_dir(self.root)["entries"]}
        self.assertNotIn(".git", names)
        self.assertEqual(names["app.py"]["status"], "nuevo")
        self.assertTrue(names[".claude"]["read_only"])
        self.assertEqual(list(names)[0], ".claude")  # carpetas primero

    def test_crear_editar_y_conflicto(self):
        ws.write_file(self.root, "src/ñandú.py", "x = 1\n", create=True)
        f = ws.read_file(self.root, "src/ñandú.py")
        self.assertEqual(f["text"], "x = 1\n")
        with self.assertRaises(ws.WorkspaceError) as e:
            ws.write_file(self.root, "src/ñandú.py", "otra", create=True)
        self.assertEqual(e.exception.status, 409)
        ws.write_file(self.root, "src/ñandú.py", "x = 2\n", base_sha=f["sha"])
        # alguien (un agente) lo cambia mientras está abierto: no se pisa
        (self.root / "src" / "ñandú.py").write_text("x = 3\n", encoding="utf-8")
        with self.assertRaises(ws.WorkspaceError) as e:
            ws.write_file(self.root, "src/ñandú.py", "x = 4\n", base_sha=f["sha"])
        self.assertEqual(e.exception.status, 409)
        self.assertEqual((self.root / "src" / "ñandú.py").read_text(encoding="utf-8"), "x = 3\n")

    def test_respeta_finales_de_linea_windows(self):
        (self.root / "w.txt").write_bytes(b"a\r\nb\r\n")
        f = ws.read_file(self.root, "w.txt")
        self.assertEqual((f["text"], f["eol"]), ("a\nb\n", "crlf"))
        ws.write_file(self.root, "w.txt", "a\nb\nc\n", base_sha=f["sha"])
        self.assertEqual((self.root / "w.txt").read_bytes(), b"a\r\nb\r\nc\r\n")

    def test_binario_y_grande(self):
        (self.root / "img.png").write_bytes(b"\x89PNG\0\0\0")
        self.assertTrue(ws.read_file(self.root, "img.png")["binary"])
        (self.root / "big.txt").write_bytes(b"x" * (ws.MAX_READ + 1))
        self.assertTrue(ws.read_file(self.root, "big.txt")["too_big"])

    # --- git
    def test_cambios_versiones_y_comparacion(self):
        info = ws.git_info(self.root)
        self.assertEqual(info["commits"], [])
        paths = {c["path"] for c in info["changes"]}
        self.assertIn("app.py", paths)
        self.assertFalse(any(p.startswith(".claude") or p == ".env" for p in paths))
        d = ws.diff(self.root)  # sin commits: todo es nuevo
        self.assertEqual({f["path"]: f["status"] for f in d["files"]}["app.py"], "nuevo")

        c1 = ws.commit(self.root, "Primera versión")
        self.assertEqual(c1["message"], "Primera versión")
        tracked = subprocess.run(["git", "ls-files"], cwd=self.root, capture_output=True, text=True).stdout
        self.assertNotIn(".claude", tracked)
        self.assertNotIn(".env", tracked)
        with self.assertRaises(ws.WorkspaceError):
            ws.commit(self.root, "nada")

        (self.root / "app.py").write_text("print('adiós')\n", encoding="utf-8")
        f = ws.diff(self.root, path="app.py")["files"][0]
        self.assertEqual((f["added"], f["removed"]), (1, 1))
        self.assertEqual([l["t"] for l in f["hunks"][0]["lines"]], ["-", "+"])
        old = ws.read_file(self.root, "app.py", ref=c1["hash"])
        self.assertEqual(old["text"], "print('hola')\n")
        self.assertTrue(old["read_only"])
        ws.commit(self.root, "Segunda")
        self.assertEqual(len(ws.git_log(self.root, path="app.py")), 2)

    def test_version_de_tarea_sin_tocar_indice(self):
        git(self.root, "add", "app.py")
        index = (self.root / ".git" / "index").read_bytes()
        before = ws.worktree_tree(self.root)
        (self.root / "nuevo.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "app.py").write_text("print(2)\n", encoding="utf-8")
        (self.root / ".claude" / "agents" / "developer.md").write_text("cambiado", encoding="utf-8")
        after = ws.worktree_tree(self.root)
        self.assertEqual((self.root / ".git" / "index").read_bytes(), index)  # índice del usuario intacto
        files = {f["path"]: f["status"] for f in ws.diff(self.root, base=before, target=after)["files"]}
        self.assertEqual(files, {"nuevo.py": "nuevo", "app.py": "modificado"})

    def test_sin_git(self):
        shutil.rmtree(self.root / ".git")
        self.assertEqual(ws.git_info(self.root)["repo"], False)
        self.assertIsNone(ws.worktree_tree(self.root))

    def test_parse_rutas_con_espacios(self):
        (self.root / "mi archivo.txt").write_text("a\n", encoding="utf-8")
        files = ws.diff(self.root)["files"]
        self.assertIn("mi archivo.txt", [f["path"] for f in files])


if __name__ == "__main__":
    unittest.main()
