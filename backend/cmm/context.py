"""Material que la app pasa a cada agente para que no tenga que leer archivos.

Cada lectura de un agente es una petición nueva que recarga su contexto. Dárselo
en el mensaje (recortado) ahorra esas peticiones. 0 tokens hasta que se envía.
"""
import subprocess

from . import safegit
from pathlib import Path

SKIP = (".claude/", "cmm.json", ".gitignore", "CLAUDE.md")


def _git(root, *args):
    return subprocess.run(safegit.cmd(*args), cwd=root, capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout


def _skip(name):
    return name.startswith(SKIP) or "__pycache__" in name


def _read(root, name, limit):
    try:
        text = (Path(root) / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return text if len(text) <= limit else text[:limit] + f"\n[... recortado: {len(text) - limit} caracteres más]"


def review_material(root, max_chars=12000, per_file=4000, only=None):
    """Diff de archivos versionados + contenido de archivos nuevos, recortado.

    `only`: limita el material a los archivos que ha tocado la tarea.
    """
    parts, used = [], 0
    paths = list(only) if only is not None else ["."]
    if only is not None and not paths:
        return "(no hay cambios)"
    diff = _git(root, "diff", "--", *paths, ":(exclude).claude")
    if diff.strip():
        diff = diff if len(diff) <= max_chars // 2 else diff[: max_chars // 2] + "\n[... diff recortado]"
        parts.append("### Diff de archivos existentes\n```diff\n" + diff + "\n```")
        used += len(diff)
    for name in _git(root, "ls-files", "--others", "--exclude-standard", "-z").split("\0"):
        if only is not None and name not in only:
            continue
        if not name or _skip(name) or used >= max_chars:
            continue
        body = _read(root, name, min(per_file, max_chars - used))
        if body is None:
            continue
        parts.append(f"### Archivo nuevo: {name}\n```\n{body}\n```")
        used += len(body)
    return "\n\n".join(parts) if parts else "(no hay cambios)"


def files_material(root, names, max_chars=8000, per_file=4000):
    """Contenido de archivos concretos, recortado."""
    parts, used = [], 0
    for name in names:
        if used >= max_chars or _skip(name):
            continue
        path = Path(root) / name
        if path.is_dir():
            continue
        body = _read(root, name, min(per_file, max_chars - used))
        if body is not None:
            parts.append(f"### {name}\n```\n{body}\n```")
            used += len(body)
    return "\n\n".join(parts)
