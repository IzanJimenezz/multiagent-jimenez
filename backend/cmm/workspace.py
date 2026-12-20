"""Archivos y versiones de un proyecto (0 tokens: no llama a Claude).

- Explorar, leer, crear y modificar archivos, siempre dentro de la carpeta del proyecto.
- Consultar cambios y comparar versiones con git.
- Guardar el estado de la carpeta antes y después de cada tarea, sin tocar el índice
  ni las ramas del usuario: se usa un índice temporal y solo se escriben objetos en .git.
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

from . import safegit
from pathlib import Path

HIDDEN_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache"}
READ_ONLY = (".claude",)        # configuración de los agentes y del guardián: solo lectura desde la interfaz
MAX_READ = 512 * 1024
MAX_WRITE = 1024 * 1024
MAX_DIFF = 400 * 1024
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
REF_RE = re.compile(r"^(HEAD|[0-9a-f]{7,40})$")
EXCLUDE = [":(exclude).claude"]  # lo gestiona la app; no se muestra en cambios ni se incluye en versiones


class WorkspaceError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


# --- rutas

def rel_of(root, p):
    return Path(p).relative_to(root).as_posix() if Path(p) != Path(root) else ""


def resolve(root, rel):
    """Ruta absoluta de `rel` comprobando que no sale del proyecto (ni con .., ni con enlaces)."""
    root = Path(root).resolve()
    rel = (rel or "").replace("\\", "/").strip("/")
    if rel and (":" in rel or any(part in ("..", "") for part in rel.split("/"))):
        raise WorkspaceError(400, "Ruta no válida.")
    p = (root / rel).resolve()
    if p != root and root not in p.parents:
        raise WorkspaceError(403, "La ruta sale de la carpeta del proyecto.")
    return root, p


def _is_secret(rel):
    return Path(rel).name.lower().startswith(".env")


def _check_writable(rel):
    first = rel.split("/")[0]
    if first in HIDDEN_DIRS or first in READ_ONLY:
        raise WorkspaceError(403, f"{first}/ es de solo lectura desde la app.")
    if _is_secret(rel):
        raise WorkspaceError(403, "Los archivos .env no se abren ni se editan desde la app, por seguridad.")


# --- archivos

def list_dir(root, rel=""):
    root, p = resolve(root, rel)
    if not p.is_dir():
        raise WorkspaceError(404, "La carpeta no existe.")
    changes = {c["path"]: c["status"] for c in git_changes(root)} if is_repo(root) else {}
    entries = []
    for child in p.iterdir():
        name = child.name
        if name in HIDDEN_DIRS:
            continue
        r = rel_of(root, child)
        try:
            is_dir = child.is_dir()
            size = None if is_dir else child.stat().st_size
        except OSError:
            continue
        if is_dir:
            prefix = r + "/"
            status = "cambios" if any(k.startswith(prefix) for k in changes) else None
        else:
            status = changes.get(r)
        entries.append({"name": name, "path": r, "type": "dir" if is_dir else "file", "size": size,
                        "status": status, "read_only": r.split("/")[0] in READ_ONLY or _is_secret(r)})
    entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
    return {"path": rel_of(root, p), "entries": entries}


def _decode(data):
    if b"\0" in data[:8192]:
        return None
    for enc in ("utf-8", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return None


def read_file(root, rel, ref=None):
    root, p = resolve(root, rel)
    rel = rel_of(root, p)
    if _is_secret(rel):
        raise WorkspaceError(403, "Los archivos .env no se abren desde la app, por seguridad.")
    if ref:
        if not REF_RE.match(ref):
            raise WorkspaceError(400, "Versión no válida.")
        data = _git(root, "show", f"{ref}:{rel}", binary=True)
    else:
        if not p.is_file():
            raise WorkspaceError(404, "El archivo no existe.")
        if p.stat().st_size > MAX_READ:
            return {"path": rel, "size": p.stat().st_size, "too_big": True, "binary": False, "text": None, "sha": None}
        data = p.read_bytes()
    text = _decode(data)
    eol = "crlf" if text and "\r\n" in text else "lf"
    return {"path": rel, "size": len(data), "too_big": False, "binary": text is None, "eol": eol, "ref": ref,
            "text": text.replace("\r\n", "\n") if text is not None else None,
            "sha": hashlib.sha256(data).hexdigest(),
            "read_only": rel.split("/")[0] in READ_ONLY or bool(ref)}


def write_file(root, rel, content, base_sha=None, create=False):
    """Crea (create=True) o modifica un archivo. Si cambió desde que se abrió (base_sha), no lo pisa."""
    root, p = resolve(root, rel)
    rel = rel_of(root, p)
    if not rel:
        raise WorkspaceError(400, "Falta el nombre del archivo.")
    _check_writable(rel)
    data_len = len(content.encode("utf-8"))
    if data_len > MAX_WRITE:
        raise WorkspaceError(413, "El archivo es demasiado grande para editarlo aquí (máx. 1 MB).")
    eol = "lf"
    if create:
        if p.exists():
            raise WorkspaceError(409, "Ya existe un archivo con ese nombre.")
        p.parent.mkdir(parents=True, exist_ok=True)
    else:
        if not p.is_file():
            raise WorkspaceError(404, "El archivo no existe.")
        current = p.read_bytes()
        if base_sha and hashlib.sha256(current).hexdigest() != base_sha:
            raise WorkspaceError(409, "El archivo ha cambiado desde que lo abriste (quizá lo tocó un agente). "
                                      "Vuelve a abrirlo antes de guardar.")
        text = _decode(current)
        if text is None:
            raise WorkspaceError(400, "Es un archivo binario: no se edita aquí.")
        if "\r\n" in text:
            eol = "crlf"
    body = content.replace("\r\n", "\n")
    if eol == "crlf":
        body = body.replace("\n", "\r\n")
    data = body.encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".cmm-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return {"path": rel, "size": len(data), "sha": hashlib.sha256(data).hexdigest(), "created": create}


def make_dir(root, rel):
    root, p = resolve(root, rel)
    rel = rel_of(root, p)
    if not rel:
        raise WorkspaceError(400, "Falta el nombre de la carpeta.")
    _check_writable(rel + "/")
    if p.exists():
        raise WorkspaceError(409, "Ya existe.")
    p.mkdir(parents=True)
    return {"path": rel}


# --- git

def is_repo(root):
    return (Path(root) / ".git").exists() and shutil.which("git") is not None


def _git(root, *args, env=None, binary=False, ok_codes=(0,)):
    try:
        proc = subprocess.run(safegit.cmd(*args), cwd=root, capture_output=True,
                              env=env, timeout=60)
    except FileNotFoundError:
        raise WorkspaceError(500, "No se encuentra git.") from None
    except subprocess.TimeoutExpired:
        raise WorkspaceError(504, "git tardó demasiado.") from None
    if proc.returncode not in ok_codes:
        msg = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise WorkspaceError(400, (msg[-1] if msg else "git falló")[:300])
    return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")


def _has_commits(root):
    try:
        _git(root, "rev-parse", "--verify", "-q", "HEAD")
        return True
    except WorkspaceError:
        return False


STATUS = {"?": "nuevo", "A": "nuevo", "M": "modificado", "D": "borrado", "R": "renombrado", "C": "nuevo",
          "T": "modificado", "U": "conflicto"}


def git_changes(root):
    out = _git(root, "status", "--porcelain=v1", "-z", "-uall", "--", ".", *EXCLUDE)
    items, parts, i = [], out.split("\0"), 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        xy, path = entry[:2], entry[3:]
        if "R" in xy or "C" in xy:
            i += 1  # el siguiente campo es la ruta original
        code = xy[1] if xy[1] not in (" ", "?") else xy[0]
        if xy == "??":
            code = "?"
        items.append({"path": path, "status": STATUS.get(code, "modificado")})
    return items


def git_log(root, path=None, n=30):
    if not _has_commits(root):
        return []
    args = ["log", f"-n{n}", "--format=%H%x1f%h%x1f%an%x1f%at%x1f%s%x1e"]
    if path:
        root, p = resolve(root, path)
        args += ["--follow", "--", rel_of(root, p)]
    out = _git(root, *args)
    commits = []
    for rec in out.split("\x1e"):
        f = rec.strip("\n").split("\x1f")
        if len(f) == 5:
            commits.append({"hash": f[0], "short": f[1], "author": f[2], "time": int(f[3]), "message": f[4]})
    return commits


def git_info(root):
    if not is_repo(root):
        return {"repo": False, "branch": None, "changes": [], "commits": []}
    try:
        branch = _git(root, "symbolic-ref", "--short", "-q", "HEAD").strip() or None
    except WorkspaceError:
        branch = None
    return {"repo": True, "branch": branch, "changes": git_changes(root), "commits": git_log(root)}


def worktree_tree(root):
    """Guarda en git el estado actual de la carpeta y devuelve el id del árbol.

    Usa un índice temporal: no cambia el índice, las ramas ni los archivos del usuario.
    Respeta .gitignore y deja fuera .claude/. Devuelve None si no es un repositorio.
    """
    if not is_repo(root):
        return None
    tmpdir = tempfile.mkdtemp(prefix="cmm-index-")
    try:
        index = os.path.join(tmpdir, "index")
        real = Path(root) / ".git" / "index"
        if real.is_file():
            shutil.copyfile(real, index)   # aprovecha la caché de git: más rápido en proyectos grandes
        env = dict(os.environ, GIT_INDEX_FILE=index)
        _git(root, "add", "-A", "--", ".", *EXCLUDE, env=env)
        _git(root, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".claude", env=env)
        return _git(root, "write-tree", env=env).strip()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _base(root, base):
    if base in (None, "", "HEAD"):
        return "HEAD" if _has_commits(root) else EMPTY_TREE
    if not REF_RE.match(base):
        raise WorkspaceError(400, "Versión no válida.")
    return base


def diff(root, base="HEAD", target=None, path=None):
    """Diferencias entre `base` (commit o árbol) y `target` (árbol; por defecto, la carpeta ahora)."""
    if not is_repo(root):
        raise WorkspaceError(400, "El proyecto no tiene git.")
    b = _base(root, base)
    t = target or worktree_tree(root)
    args = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "-M", b, t, "--"]
    if path:
        root, p = resolve(root, path)
        args.append(rel_of(root, p))
    else:
        args += [".", *EXCLUDE]
    out = _git(root, *args)
    truncated = len(out) > MAX_DIFF
    return {"base": b, "target": t, "truncated": truncated, "files": parse_diff(out[:MAX_DIFF])}


HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)$")


def _strip_prefix(s):
    s = s.rstrip("\t")
    if s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    return s[2:] if s[:2] in ("a/", "b/") else s


def parse_diff(text):
    files, f, hunk, o, n = [], None, None, 0, 0
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            f = {"path": None, "old_path": None, "status": "modificado", "added": 0, "removed": 0,
                 "binary": False, "hunks": []}
            files.append(f)
            hunk = None
            m = re.match(r'^diff --git "?a/(.*?)"? "?b/(.*?)"?$', line)
            if m:
                f["old_path"], f["path"] = m.group(1), m.group(2)
            continue
        if f is None:
            continue
        if hunk is None:
            if line.startswith("new file"):
                f["status"] = "nuevo"
            elif line.startswith("deleted file"):
                f["status"] = "borrado"
            elif line.startswith("rename from "):
                f["status"], f["old_path"] = "renombrado", line[12:]
            elif line.startswith("rename to "):
                f["path"] = line[10:]
            elif line.startswith("Binary files"):
                f["binary"] = True
            elif line.startswith("--- ") and line[4:] != "/dev/null":
                f["old_path"] = _strip_prefix(line[4:])
            elif line.startswith("+++ ") and line[4:] != "/dev/null":
                f["path"] = _strip_prefix(line[4:])
        m = HUNK.match(line)
        if m:
            o, n = int(m.group(1)), int(m.group(2))
            hunk = {"header": line, "lines": []}
            f["hunks"].append(hunk)
            continue
        if hunk is None or not line or line.startswith("\\"):
            continue
        t, body = line[0], line[1:]
        if t == "+":
            hunk["lines"].append({"t": "+", "text": body, "o": None, "n": n})
            n += 1
            f["added"] += 1
        elif t == "-":
            hunk["lines"].append({"t": "-", "text": body, "o": o, "n": None})
            o += 1
            f["removed"] += 1
        elif t == " ":
            hunk["lines"].append({"t": " ", "text": body, "o": o, "n": n})
            o += 1
            n += 1
    for x in files:
        if x["path"] is None:
            x["path"] = x["old_path"]
    return files


def commit(root, message):
    """Guarda una versión con todos los cambios del proyecto (menos .claude/). Solo si el usuario lo pide."""
    if not is_repo(root):
        raise WorkspaceError(400, "El proyecto no tiene git.")
    message = (message or "").strip()
    if not message:
        raise WorkspaceError(400, "Escribe un mensaje para la versión.")
    if not git_changes(root):
        raise WorkspaceError(409, "No hay cambios que guardar.")
    name = _git(root, "config", "user.name", ok_codes=(0, 1)).strip()
    email = _git(root, "config", "user.email", ok_codes=(0, 1)).strip()
    if not name or not email:
        raise WorkspaceError(400, 'Git no sabe tu nombre. En una terminal: git config --global user.name "Tu Nombre" '
                                  'y git config --global user.email "tu@correo"')
    _git(root, "add", "-A", "--", ".", *EXCLUDE)
    _git(root, "commit", "-q", "-m", message[:500])
    return git_log(root, n=1)[0]
