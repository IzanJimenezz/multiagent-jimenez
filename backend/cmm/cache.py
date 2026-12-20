"""Caché de tareas: no repetir trabajo ya hecho sobre archivos que no han cambiado (0 tokens).

Huella de la tarea = texto normalizado + pasos + perfil.
Estado del proyecto = ruta, tamaño y fecha de cada archivo (sin leer su contenido).
Si la misma tarea ya terminó bien y el proyecto sigue exactamente como quedó, se
devuelve el resultado guardado sin llamar al modelo.
"""
import hashlib
import json
import os
import subprocess
from pathlib import Path

from .router import _plain
from . import safegit

FILE = "cache.json"


def _git_files(root):
    out = subprocess.run(safegit.cmd("ls-files", "-co", "--exclude-standard", "-z"), cwd=root, capture_output=True,
                         text=True, encoding="utf-8", errors="replace").stdout
    return sorted(f for f in out.split("\0") if f and not f.startswith(".claude/") and "__pycache__" not in f)


def project_state(root):
    h = hashlib.sha256()
    for name in _git_files(root):
        try:
            st = os.stat(Path(root) / name)
        except OSError:
            continue
        h.update(f"{name}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()[:16]


def task_key(task, steps, profile):
    text = " ".join(_plain(task).split())
    return hashlib.sha256(f"{text}|{'>'.join(steps)}|{profile or ''}".encode()).hexdigest()[:16]


def _path(root):
    return Path(root) / ".claude" / "logs" / FILE


def lookup(root, key):
    try:
        entry = json.loads(_path(root).read_text(encoding="utf-8")).get(key)
    except (OSError, ValueError):
        return None
    if entry and entry.get("state_after") == project_state(root):
        return entry
    return None


def store(root, key, entry):
    p = _path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data[key] = {**entry, "state_after": project_state(root)}
    if len(data) > 200:  # conserva solo las 200 más recientes
        data = dict(list(data.items())[-200:])
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def code_file_count(root):
    exts = (".php", ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".html", ".css", ".sql")
    return sum(1 for f in _git_files(root) if f.endswith(exts))
