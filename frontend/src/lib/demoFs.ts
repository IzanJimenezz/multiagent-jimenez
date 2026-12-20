// Archivos y versiones de ejemplo para el modo demostración (?demo). Todo en memoria.
import type { Commit, Diff, DiffFile, DiffLine, FsEntry, FsFile, GitInfo } from "./api";

const T = Date.now() / 1000;

const CALC = `"""Operaciones básicas de una calculadora."""


def suma(a, b):
    return a + b


def division(a, b):
    if b == 0:
        raise ValueError("No se puede dividir entre cero")
    return a / b
`;

const TEST_CALC = `import unittest

from calc import division, suma


class CalcTest(unittest.TestCase):
    def test_suma(self):
        self.assertEqual(suma(2, 3), 5)

    def test_division(self):
        self.assertEqual(division(9, 3), 3)

    def test_division_entre_cero(self):
        with self.assertRaises(ValueError):
            division(1, 0)
`;

const LOGIN_OLD = `<?php
session_start();
require "db.php";

$usuario = $_POST["usuario"] ?? "";
$clave = $_POST["clave"] ?? "";

$sql = "SELECT id, hash FROM usuarios WHERE nombre = '$usuario'";
$fila = $pdo->query($sql)->fetch();

if ($fila && password_verify($clave, $fila["hash"])) {
    $_SESSION["usuario"] = $fila["id"];
    header("Location: panel.php");
    exit;
}
echo "Usuario o contraseña incorrectos";
`;

const LOGIN_NEW = `<?php
session_start();
require "db.php";

$usuario = $_POST["usuario"] ?? "";
$clave = $_POST["clave"] ?? "";

$consulta = $pdo->prepare("SELECT id, hash FROM usuarios WHERE nombre = ?");
$consulta->execute([$usuario]);
$fila = $consulta->fetch();

if ($fila && password_verify($clave, $fila["hash"])) {
    session_regenerate_id(true);
    $_SESSION["usuario"] = $fila["id"];
    header("Location: panel.php");
    exit;
}
echo "Usuario o contraseña incorrectos";
`;

const README = `# Prácticas DAW

Ejercicios de 2.º de DAW: PHP, sesiones, formularios y pruebas.

- \`calc.py\`: calculadora con pruebas.
- \`login.php\`: inicio de sesión con PDO.
`;

const ARQ = `# Arquitectura

- \`src/\`: lógica de la aplicación.
- \`tests/\`: pruebas automáticas.
- \`docs/\`: decisiones y notas.
`;

const VALIDACION = `<?php
function validar_email(string $email): bool
{
    return filter_var($email, FILTER_VALIDATE_EMAIL) !== false;
}
`;

const AGENT = `---
name: developer
model: haiku
effort: low
---
Implementa los cambios pedidos dentro del proyecto.
`;

const COMMITS: Commit[] = [
  { hash: "c3a1f0e9b2d4c6a8e0f1a2b3c4d5e6f7a8b9c0d1", short: "c3a1f0e", author: "Alumno", time: T - 3600 * 5, message: "Login con sesiones" },
  { hash: "b72d9e1c4a6f8b0d2e4f6a8c0e2b4d6f8a0c2e4b", short: "b72d9e1", author: "Alumno", time: T - 86400, message: "Calculadora con pruebas" },
  { hash: "a10e5c7b9d1f3a5c7e9b1d3f5a7c9e1b3d5f7a9c", short: "a10e5c7", author: "Alumno", time: T - 86400 * 3, message: "Primera versión" },
];

// Contenido en el último commit y ahora
const HEAD: Record<string, string> = { "calc.py": CALC, "tests/test_calc.py": TEST_CALC, "login.php": LOGIN_OLD, "README.md": README, "cmm.json": '{\n  "test_command": "python -m unittest",\n  "max_fix_cycles": 2\n}\n', "CLAUDE.md": "# Reglas\n\n- Responde en español.\n" };
const NOW: Record<string, string> = { ...HEAD, "login.php": LOGIN_NEW, "docs/arquitectura.md": ARQ, "src/validacion.php": VALIDACION };
const READ_ONLY: Record<string, string> = { ".claude/agents/developer.md": AGENT };
const FILE_COMMITS: Record<string, Commit[]> = { "login.php": [COMMITS[0]], "calc.py": [COMMITS[1]], "tests/test_calc.py": [COMMITS[1]], "README.md": [COMMITS[0], COMMITS[2]] };

function status(path: string): string | null {
  if (!(path in HEAD)) return path in NOW ? "nuevo" : null;
  if (!(path in NOW)) return "borrado";
  return HEAD[path] === NOW[path] ? null : "modificado";
}

// Diferencias línea a línea (LCS): los archivos de la demo son pequeños.
function lineDiff(path: string, a: string | undefined, b: string | undefined): DiffFile {
  const x = a ? a.replace(/\n$/, "").split("\n") : [];
  const y = b ? b.replace(/\n$/, "").split("\n") : [];
  const L = Array.from({ length: x.length + 1 }, () => new Array<number>(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--)
    L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const lines: DiffLine[] = [];
  let i = 0, j = 0;
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j]) { lines.push({ t: " ", text: x[i], o: ++i, n: ++j }); }
    else if (j < y.length && (i >= x.length || L[i][j + 1] >= L[i + 1][j])) { lines.push({ t: "+", text: y[j], o: null, n: ++j }); }
    else { lines.push({ t: "-", text: x[i], o: ++i, n: null }); }
  }
  // Solo el contexto cercano a los cambios, como git (3 líneas)
  const keep = lines.map((_l, k) => lines.slice(Math.max(0, k - 3), k + 4).some((m) => m.t !== " "));
  const hunks: DiffFile["hunks"] = [];
  let cur: DiffLine[] | null = null;
  lines.forEach((l, k) => {
    if (!keep[k]) { cur = null; return; }
    if (!cur) { cur = []; hunks.push({ header: `@@ -${l.o ?? 0} +${l.n ?? 0} @@`, lines: cur }); }
    cur.push(l);
  });
  return { path, old_path: path, status: a === undefined ? "nuevo" : b === undefined ? "borrado" : "modificado",
    added: lines.filter((l) => l.t === "+").length, removed: lines.filter((l) => l.t === "-").length, binary: false, hunks };
}

const all = () => [...new Set([...Object.keys(NOW), ...Object.keys(READ_ONLY)])];

export const demoFs = {
  list: async (_pid: number, path = ""): Promise<{ path: string; entries: FsEntry[] }> => {
    const prefix = path ? path + "/" : "";
    const seen = new Map<string, FsEntry>();
    for (const f of all().filter((f) => f.startsWith(prefix))) {
      const rest = f.slice(prefix.length);
      const name = rest.split("/")[0];
      const full = prefix + name;
      const isDir = rest.includes("/");
      const st = isDir ? (Object.keys(NOW).some((k) => k.startsWith(full + "/") && status(k)) ? "cambios" : null) : status(full);
      seen.set(name, { name, path: full, type: isDir ? "dir" : "file", size: isDir ? null : (NOW[full] ?? READ_ONLY[full]).length, status: st, read_only: full.startsWith(".claude") });
    }
    const entries = [...seen.values()].sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === "dir" ? -1 : 1));
    return { path, entries };
  },
  readFile: async (_pid: number, path: string, ref?: string): Promise<FsFile> => {
    const text = ref ? HEAD[path] : NOW[path] ?? READ_ONLY[path];
    if (text === undefined) throw new Error("El archivo no existe.");
    return { path, size: text.length, too_big: false, binary: false, text, sha: String(text.length), eol: "lf", ref: ref ?? null, read_only: !!ref || path.startsWith(".claude") };
  },
  saveFile: async (_pid: number, path: string, content: string) => { NOW[path] = content; return { path, sha: String(content.length) }; },
  createFile: async (_pid: number, path: string, content = "") => {
    if (path in NOW) throw new Error("Ya existe un archivo con ese nombre.");
    NOW[path] = content; return { path, sha: String(content.length) };
  },
  createDir: async (_pid: number, path: string) => { NOW[`${path}/.gitkeep`] = ""; return { path }; },
  git: async (): Promise<GitInfo> => ({ repo: true, branch: "main", commits: COMMITS,
    changes: all().filter((p) => !p.startsWith(".claude") && status(p)).map((p) => ({ path: p, status: status(p)! })) }),
  diff: async (_pid: number, path?: string): Promise<Diff> => {
    const paths = path ? [path] : all().filter((p) => !p.startsWith(".claude") && status(p));
    return { base: "HEAD", target: "ahora", truncated: false,
      files: paths.filter((p) => HEAD[p] !== NOW[p]).map((p) => lineDiff(p, HEAD[p], NOW[p])) };
  },
  fileLog: async (_pid: number, path: string) => FILE_COMMITS[path] ?? [],
  commit: async (_pid: number, message: string): Promise<Commit> => {
    const c: Commit = { hash: Math.random().toString(16).slice(2).padEnd(40, "0"), short: Math.random().toString(16).slice(2, 9), author: "Alumno", time: Date.now() / 1000, message };
    for (const p of Object.keys(NOW)) HEAD[p] = NOW[p];
    COMMITS.unshift(c);
    return c;
  },
  taskDiff: async (tid: number): Promise<Diff> => {
    if (tid === 5) return { base: "antes", target: "después", truncated: false, files: [lineDiff("calc.py", undefined, CALC), lineDiff("tests/test_calc.py", undefined, TEST_CALC)] };
    if (tid > 5) return { base: "antes", target: "después", truncated: false, files: [lineDiff("src/validacion.php", undefined, VALIDACION)] };
    throw new Error("Esta tarea no cambió archivos.");
  },
};
