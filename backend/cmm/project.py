"""Proyectos de trabajo: preparar la carpeta, leer su configuración y ejecutar sus pruebas."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import safegit, terminal as term

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / "claude-template"
CONFIG = "cmm.json"
GITIGNORE_LINES = [".claude/logs/", ".claude/settings.local.json", "__pycache__/"]


def init_project(path, test_command=None, force=False):
    """Copia la plantilla (claude/ -> .claude/), CLAUDE.md, cmm.json e inicia git."""
    root = Path(path).resolve()
    root.mkdir(parents=True, exist_ok=True)
    dot = root / ".claude"
    if dot.exists() and not force:
        raise FileExistsError(f"{root} ya tiene .claude/. Usa --forzar para actualizar la plantilla.")
    shutil.copytree(TEMPLATE / "claude", dot, dirs_exist_ok=True)
    if not (root / "CLAUDE.md").exists():
        shutil.copy2(TEMPLATE / "CLAUDE.md", root / "CLAUDE.md")
    gi = root / ".gitignore"
    current = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    missing = [line for line in GITIGNORE_LINES if line not in current]
    if missing:
        gi.write_text("\n".join(current + missing) + "\n", encoding="utf-8")
    cfg = load_config(root)
    if test_command is not None:
        cfg["test_command"] = test_command
    (root / CONFIG).write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not (root / ".git").exists():
        subprocess.run(safegit.cmd("init", "-q"), cwd=root, check=False)
    return root


def load_config(root):
    f = Path(root) / CONFIG
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"test_command": None, "max_fix_cycles": 2}


def snapshot(root):
    """Estado de los archivos del proyecto: {ruta: (tamaño, fecha)}. -z evita nombres con escapes."""
    out = subprocess.run(safegit.cmd("ls-files", "-co", "--exclude-standard", "-z"), cwd=root, capture_output=True,
                         text=True, encoding="utf-8", errors="replace").stdout
    state = {}
    for name in out.split("\0"):
        if not name or name.startswith(".claude/") or "__pycache__" in name:
            continue
        try:
            st = os.stat(Path(root) / name)
        except OSError:
            continue
        state[name] = (st.st_size, st.st_mtime_ns)
    return state


def touched(root, before):
    """Archivos creados, modificados o borrados desde la instantánea `before`."""
    after = snapshot(root)
    names = {n for n in after if before.get(n) != after[n]} | {n for n in before if n not in after}
    return sorted(n for n in names if not n.startswith(("cmm.json", ".gitignore", "CLAUDE.md")))


def changed_files(root):
    """Archivos modificados o nuevos según git (0 tokens)."""
    out = subprocess.run(safegit.cmd("status", "--porcelain", "-uall"), cwd=root, capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    files = []
    for line in out.splitlines():
        name = line[3:].strip().strip('"')
        if name and not name.startswith((".claude/", "cmm.json", ".gitignore", "CLAUDE.md")) and "__pycache__" not in name:
            files.append(name)
    return files


def run_tests(root, command, tail=40, timeout=300):
    """Ejecuta el comando de pruebas sin llamar al modelo. Devuelve (ok, últimas líneas de la salida).

    El comando sale de cmm.json o de una práctica, y un agente podría haber tocado cmm.json:
    por eso se vuelve a validar aquí (solo comandos de pruebas conocidos) y se ejecuta sin
    shell, con el entorno limpio de la terminal y el .venv del proyecto si existe.
    """
    root = Path(root).resolve()
    try:
        cmd = term.check_test_command(command)
        argv, _ = term.prepare(root, term.split(cmd), root)
    except term.TerminalError as exc:
        return False, f"La app no ejecuta este comando de pruebas: {exc}"
    env = term.clean_env(root)
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(argv, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, **flags)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        term.kill_tree(proc)
        proc.communicate()
        return False, f"Las pruebas superaron {timeout} s."
    lines = out.decode("utf-8", "replace").strip().splitlines()
    return proc.returncode == 0, "\n".join(lines[-tail:])


HOOKS = TEMPLATE / "claude" / "hooks"


def sync_hooks(root):
    """Los hooks de seguridad los gestiona la app: si la plantilla es más nueva, se actualizan."""
    dest = Path(root) / ".claude" / "hooks"
    if not dest.is_dir():
        return []
    updated = []
    for f in HOOKS.glob("*.py"):
        target = dest / f.name
        if not target.exists() or target.read_bytes() != f.read_bytes():
            shutil.copy2(f, target)
            updated.append(f.name)
    return updated