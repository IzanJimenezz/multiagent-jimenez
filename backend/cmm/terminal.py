"""Terminal del proyecto: qué se puede ejecutar, con qué permiso y cómo (0 tokens).

No es una consola completa: ejecuta UN comando cada vez, sin shell (sin ; && | > <),
dentro de la carpeta del proyecto, con un entorno limpio (sin claves ni tokens), sin
teclado (la entrada se da antes), con tiempo y salida limitados y matando todo el árbol
de procesos al parar.

Cada comando se clasifica antes de ejecutarlo:
- normal: se ejecuta directamente (python, node, php, pruebas, git de consulta...).
- dependencias: instala o quita paquetes -> pide permiso.
- peligroso: borra, mueve, publica, usa la red, sale del proyecto, expone a la red,
  ejecuta código escrito en el propio comando o es un programa desconocido -> pide permiso.
- bloqueado: nunca (otras consolas, administración del sistema, credenciales, claude).
"""
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

CATEGORIES = ("normal", "dependencias", "peligroso", "bloqueado")
META = re.compile(r"[;&|<>`^%]|\$\(")

SHELLS = {"cmd", "powershell", "pwsh", "bash", "sh", "zsh", "wsl", "fish", "start", "explorer"}
SYSTEM = {"format", "shutdown", "reg", "regedit", "diskpart", "sudo", "runas", "su", "mkfs", "dd", "bcdedit",
          "cipher", "takeown", "icacls", "net", "netsh", "sc", "schtasks", "wmic", "vssadmin", "attrib", "setx",
          "chown", "chmod", "systemctl", "launchctl", "crontab", "taskkill", "kill", "killall"}
DESTRUCTIVE = {"rm", "del", "erase", "rmdir", "rd", "remove-item", "mv", "move", "ren", "rename", "truncate", "shred"}
NETWORK = {"curl", "wget", "invoke-webrequest", "iwr", "scp", "ssh", "sftp", "ftp", "nc", "ncat", "telnet", "rsync"}
SECRET_PARTS = (".ssh", ".aws", ".credentials", "id_rsa", "id_ed25519", ".netrc", ".git-credentials", ".npmrc",
                ".pypirc", ".cmm")
KNOWN = {"python", "python3", "py", "pip", "pip3", "node", "npm", "npx", "php", "composer", "java", "javac", "jar",
         "git", "pytest", "ruby", "gem", "go", "cargo", "rustc", "dotnet", "mvn", "gradle", "tsc", "deno", "yarn",
         "pnpm", "phpunit", "where", "which", "whoami", "hostname", "sqlite3", "mysql", "psql", "docker"}
GIT_READ = {"status", "log", "diff", "show", "ls-files", "blame", "rev-parse", "shortlog", "describe", "--version",
            "help", "grep"}
GIT_NORMAL = {"add", "commit", "init", "switch", "stash", "tag", "fetch", "pull", "merge", "mv"}
INSTALL_WORDS = {"install", "i", "ci", "add", "uninstall", "remove", "rm", "update", "upgrade", "require", "un"}
CODE_FLAGS = {("python", "-c"), ("python3", "-c"), ("py", "-c"), ("node", "-e"), ("node", "--eval"), ("node", "-p"),
              ("php", "-r"), ("ruby", "-e"), ("deno", "eval")}
PATH_LIKE = re.compile(r"^(~|[a-zA-Z]:|/|\\\\)|[\\/]")
EXPOSE = re.compile(r"(^|[=:\s])0\.0\.0\.0(\b|:)|^::$|^\[::\]")
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SECRET_ENV = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|SESSION|COOKIE|AUTH)", re.IGNORECASE)
KEEP_ENV = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "HOME",
            "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
            "PROGRAMFILES(X86)", "COMMONPROGRAMFILES", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS",
            "LANG", "LC_ALL", "TERM", "USERNAME", "USER", "LOGNAME", "JAVA_HOME", "NODE_PATH", "GOPATH",
            "COMPUTERNAME", "SHELL", "TZ"}


class TerminalError(Exception):
    pass


SAFE_TEST = re.compile(
    r"^\s*((python3?|py)\s+-m\s+(unittest|pytest)|pytest|php\s+-l|(php\s+)?vendor/bin/phpunit|"
    r"node\s+--test|npm\s+(test|run\s+test))(\s|$)", re.IGNORECASE)
CHAINING = re.compile(r"[;&|`<>]|\$\(|\.\.")


def check_test_command(cmd):
    """Solo comandos de pruebas conocidos, sin encadenar órdenes ni salir de la carpeta."""
    cmd = (cmd or "").strip()
    if not cmd:
        return None
    if len(cmd) > 200 or CHAINING.search(cmd) or not SAFE_TEST.match(cmd):
        raise TerminalError("Comando de pruebas no permitido. Usa uno de pruebas (python -m unittest, pytest, "
                            "php -l, vendor/bin/phpunit, node --test, npm test) sin ; & | > < ni ..")
    return cmd


def kill_tree(proc):
    """Para el proceso y todo lo que abrió."""
    import signal
    import subprocess
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(2)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, OSError, subprocess.TimeoutExpired):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def split(command):
    """Divide el comando en argumentos sin interpretar \\ (rutas de Windows)."""
    command = (command or "").strip()
    if not command:
        raise TerminalError("Escribe un comando.")
    if len(command) > 1000:
        raise TerminalError("El comando es demasiado largo.")
    if "\n" in command or "\r" in command:
        raise TerminalError("Un comando por línea.")
    if META.search(command):
        raise TerminalError("La terminal ejecuta un comando cada vez: sin ; & | < > ` ^ % ni $( ). "
                            "Escribe los comandos de uno en uno.")
    lex = shlex.shlex(command, posix=True)
    lex.whitespace_split = True
    lex.escape = ""
    lex.commenters = ""
    try:
        return list(lex)
    except ValueError:
        raise TerminalError("Hay unas comillas sin cerrar.") from None


def exe_name(arg0):
    name = Path(arg0.replace("\\", "/")).name.lower()
    for ext in (".exe", ".cmd", ".bat", ".com", ".ps1"):
        if name.endswith(ext):
            return name[: -len(ext)]
    return name


def resolve_cwd(root, sub=""):
    root = Path(root).resolve()
    sub = (sub or "").replace("\\", "/").strip("/")
    p = (root / sub).resolve()
    if p != root and root not in p.parents:
        raise TerminalError("La carpeta de trabajo tiene que estar dentro del proyecto.")
    if not p.is_dir():
        raise TerminalError("Esa carpeta no existe.")
    return root, p


def _inside(root, path):
    return path == root or root in path.parents


def classify(root, argv, cwd=None):
    """(categoría, motivos). La categoría más grave gana."""
    root = Path(root).resolve()
    cwd = Path(cwd or root).resolve()
    exe = exe_name(argv[0])
    args = argv[1:]
    low = [a.lower() for a in args]
    reasons = {"bloqueado": [], "peligroso": [], "dependencias": []}

    if exe in SHELLS:
        reasons["bloqueado"].append("la terminal no abre otras consolas: escribe el comando directamente")
    if exe in SYSTEM:
        reasons["bloqueado"].append("comando de administración del sistema")
    if exe == "claude":
        reasons["bloqueado"].append("Claude se usa desde Tareas, con su control de consumo")
    for a in [argv[0], *args]:
        al = a.lower().replace("\\", "/")
        if any(part in al for part in SECRET_PARTS) or "/.claude" in al and not al.startswith(".claude") \
                or al.startswith("~/.claude"):
            reasons["bloqueado"].append(f"toca credenciales o datos privados: {a}")
            break

    if exe in DESTRUCTIVE:
        reasons["peligroso"].append("borra o mueve archivos")
    if exe in NETWORK:
        reasons["peligroso"].append("descarga o envía datos por la red")
    if exe == "docker":
        reasons["peligroso"].append("Docker puede montar carpetas y abrir puertos")
    if (exe, (args[0].lower() if args else "")) in CODE_FLAGS or exe == "deno" and low[:1] == ["eval"]:
        reasons["peligroso"].append("ejecuta código escrito en el propio comando")
    if exe == "python" or exe in ("python3", "py"):
        if low[:2] == ["-m", "pip"] and len(low) > 2 and low[2] in INSTALL_WORDS:
            reasons["dependencias"].append("instala o quita paquetes de Python")
    if exe in ("pip", "pip3") and low[:1] and low[0] in INSTALL_WORDS:
        reasons["dependencias"].append("instala o quita paquetes de Python")
    if exe in ("npm", "yarn", "pnpm", "composer", "gem", "cargo") and (not low and exe == "yarn" or low[:1] and low[0] in INSTALL_WORDS):
        reasons["dependencias"].append(f"instala o quita paquetes con {exe}")
    if exe == "npx":
        reasons["dependencias"].append("npx puede descargar y ejecutar paquetes")
    if exe == "git":
        sub = low[0] if low else ""
        if sub == "push":
            reasons["peligroso"].append("publica tus cambios fuera de tu ordenador")
        elif sub in ("reset", "clean", "checkout", "restore", "rebase", "rm", "filter-branch", "gc", "reflog"):
            reasons["peligroso"].append(f"git {sub} puede descartar trabajo")
        elif sub == "branch" and any(x in ("-d", "-D", "--delete") for x in args):
            reasons["peligroso"].append("borra una rama")
        elif sub == "stash" and len(low) > 1 and low[1] in ("drop", "clear"):
            reasons["peligroso"].append("borra cambios guardados")
        elif sub in ("remote", "config", "clone", "submodule", "worktree") or sub not in GIT_READ | GIT_NORMAL | {"branch", "stash"}:
            if sub:
                reasons["peligroso"].append(f"git {sub} cambia la configuración o usa la red")

    # Servidores: solo en este ordenador
    for i, a in enumerate(args):
        al = a.lower()
        nxt = low[i + 1] if i + 1 < len(low) else ""
        if EXPOSE.search(al) or (al in ("--host", "--bind", "-b", "--listen") and nxt and nxt not in LOCAL_HOSTS
                                 and not nxt.startswith("127.")):
            reasons["peligroso"].append("abre el servidor a otros equipos de la red (usa 127.0.0.1)")
            break
    if exe == "php" and "-s" in low:
        i = low.index("-s")
        host = (low[i + 1] if i + 1 < len(low) else "").rsplit(":", 1)[0]
        if host and host not in LOCAL_HOSTS and not host.startswith("127."):
            reasons["peligroso"].append("abre el servidor a otros equipos de la red (usa 127.0.0.1)")

    # Rutas fuera del proyecto y archivos de secretos
    for a in [argv[0], *args]:
        val = a.split("=", 1)[1] if a.startswith("--") and "=" in a else a
        if val.startswith("-") or "://" in val or not PATH_LIKE.search(val):
            if Path(val).name.lower().startswith(".env"):
                reasons["peligroso"].append(f"{val} puede contener secretos")
            continue
        p = Path(os.path.expanduser(val))
        p = (p if p.is_absolute() else cwd / p).resolve()
        if not _inside(root, p):
            reasons["peligroso"].append(f"usa una ruta fuera del proyecto: {a}")
        elif p.name.lower().startswith(".env"):
            reasons["peligroso"].append(f"{a} puede contener secretos")

    # Programas desconocidos: solo con permiso, salvo los del propio proyecto
    if exe not in KNOWN | DESTRUCTIVE | NETWORK | SHELLS | SYSTEM | {"claude"}:
        local = PATH_LIKE.search(argv[0]) and _inside(root, (cwd / argv[0]).resolve())
        if not local:
            reasons["peligroso"].append(f"«{argv[0]}» no es un comando conocido de desarrollo")

    for cat in ("bloqueado", "peligroso", "dependencias"):
        if reasons[cat]:
            extra = [r for c in ("peligroso", "dependencias") if c != cat for r in reasons[c]]
            return cat, list(dict.fromkeys(reasons[cat] + (extra if cat != "bloqueado" else [])))
    return "normal", []


def venv_python(root):
    root = Path(root)
    for cand in (root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python"):
        if cand.exists():
            return str(cand)
    return None


def prepare(root, argv, cwd):
    """argv listo para ejecutar: usa el .venv del proyecto para python/pip y resuelve el programa.

    Devuelve (argv, notas).
    """
    notes = []
    exe = exe_name(argv[0])
    vpy = venv_python(root)
    if vpy and exe in ("python", "python3", "py"):
        argv = [vpy, *argv[1:]]
        notes.append("usa el Python del entorno .venv del proyecto")
    elif vpy and exe in ("pip", "pip3"):
        argv = [vpy, "-m", "pip", *argv[1:]]
        notes.append("usa el pip del entorno .venv del proyecto")
    elif not vpy and (exe in ("pip", "pip3") or exe in ("python", "python3", "py") and argv[1:3] == ["-m", "pip"]) \
            and len(argv) > 2 and argv[-1] not in ("--version", "list", "freeze"):
        sub = argv[1] if exe in ("pip", "pip3") else (argv[3] if len(argv) > 3 else "")
        if sub.lower() in INSTALL_WORDS:
            raise TerminalError("No hay entorno .venv en el proyecto: pip instalaría en el Python de todo tu "
                                "ordenador. Créalo antes con: python -m venv .venv")
    if PATH_LIKE.search(argv[0]):
        p = Path(argv[0])
        p = p if p.is_absolute() else (Path(cwd) / p)
        if not p.exists() and sys.platform == "win32" and Path(str(p) + ".exe").exists():
            p = Path(str(p) + ".exe")
        argv = [str(p), *argv[1:]]
    else:
        found = shutil.which(argv[0])
        if not found:
            raise TerminalError(f"No se encuentra «{argv[0]}» en este ordenador. "
                                "Las órdenes internas de cmd (dir, type, cd, echo) no están disponibles: "
                                "mira los archivos en la sección Archivos.")
        argv = [found, *argv[1:]]
    if argv[0].lower().endswith((".cmd", ".bat")) and any(re.search(r'["&|<>^%!]', a) for a in argv[1:]):
        raise TerminalError("Ese programa es un .cmd: no admite comillas ni símbolos especiales en los argumentos.")
    return argv, notes


def clean_env(root):
    """Entorno mínimo: sin claves, tokens ni contraseñas del usuario."""
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV and not SECRET_ENV.search(k)}
    env.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1", NO_COLOR="1",
               FORCE_COLOR="0", PIP_DISABLE_PIP_VERSION_CHECK="1")
    vpy = venv_python(root)
    if vpy:
        bindir = str(Path(vpy).parent)
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
        env["VIRTUAL_ENV"] = str(Path(vpy).parent.parent)
    return env


def ensure_ignored(root, folder):
    """Añade la carpeta de dependencias a .gitignore para que no llene los cambios de git."""
    gi = Path(root) / ".gitignore"
    line = folder.rstrip("/") + "/"
    text = gi.read_text(encoding="utf-8") if gi.exists() else ""
    if any(x.strip().rstrip("/") == folder.rstrip("/") for x in text.splitlines()):
        return False
    gi.write_text(text + ("" if not text or text.endswith("\n") else "\n") + line + "\n", encoding="utf-8")
    return True


DEP_DIRS = {"pip": ".venv", "venv": ".venv", "npm": "node_modules", "yarn": "node_modules", "pnpm": "node_modules",
            "composer": "vendor"}


def dep_folder(argv):
    """Carpeta que va a llenar el comando (para que git la ignore), o None."""
    exe = exe_name(argv[0])
    low = [a.lower() for a in argv[1:]]
    if exe in ("python", "python3", "py") and low[:2] == ["-m", "venv"]:
        return low[2] if len(low) > 2 and low[2] == ".venv" else None
    is_pip = exe in ("pip", "pip3") and low[:1] and low[0] in INSTALL_WORDS or \
        exe in ("python", "python3", "py") and low[:2] == ["-m", "pip"] and len(low) > 2 and low[2] in INSTALL_WORDS
    if is_pip:
        return ".venv"
    if exe in ("npm", "yarn", "pnpm", "composer") and (not low or low[0] in INSTALL_WORDS):
        return DEP_DIRS[exe]
    return None


# --- qué se puede ejecutar en este proyecto (0 tokens)

def targets(root, config=None):
    root = Path(root)
    out, deps = [], []
    test = (config or {}).get("test_command")
    if test:
        out.append({"label": "Pruebas del proyecto", "command": test, "background": False, "kind": "test"})
    pkg = root / "package.json"
    if pkg.is_file():
        import json
        try:
            scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {}
        except (ValueError, OSError):
            scripts = {}
        for name, label, bg in (("dev", "Servidor de desarrollo", True), ("start", "Arrancar", True),
                                ("test", "Pruebas (npm)", False), ("build", "Compilar", False)):
            if name in scripts:
                cmd = f"npm {'run ' if name in ('dev', 'build') else ''}{name}"
                out.append({"label": label, "command": cmd, "background": bg, "kind": "run"})
        deps.append({"label": "Instalar dependencias de Node", "command": "npm install", "file": "package.json",
                     "installed": (root / "node_modules").is_dir()})
    if (root / "composer.json").is_file():
        deps.append({"label": "Instalar dependencias de PHP", "command": "composer install", "file": "composer.json",
                     "installed": (root / "vendor").is_dir()})
    if (root / "manage.py").is_file():
        out.append({"label": "Servidor Django", "command": "python manage.py runserver 127.0.0.1:8000",
                    "background": True, "kind": "run"})
    for doc in ("public", "."):
        if (root / doc / "index.php").is_file():
            out.append({"label": "Servidor PHP", "command": f"php -S 127.0.0.1:8000 -t {doc}", "background": True,
                        "kind": "run"})
            break
    else:
        if (root / "index.html").is_file():
            out.append({"label": "Servir la web", "command": "python -m http.server 8000 --bind 127.0.0.1",
                        "background": True, "kind": "run"})
    for main in ("main.py", "app.py"):
        if (root / main).is_file() and not (root / "manage.py").is_file():
            out.append({"label": f"Ejecutar {main}", "command": f"python {main}", "background": False, "kind": "run"})
            break
    if (root / "requirements.txt").is_file():
        if venv_python(root):
            deps.append({"label": "Instalar dependencias de Python", "file": "requirements.txt",
                         "command": "python -m pip install -r requirements.txt", "installed": None})
        else:
            deps.append({"label": "Crear el entorno .venv (necesario antes de instalar)", "file": "requirements.txt",
                         "command": "python -m venv .venv", "installed": False})
    return {"run": out, "deps": deps, "venv": bool(venv_python(root))}


# --- errores en la salida (0 tokens)

ERR_PATTERNS = [
    ("python", re.compile(r'File "(?P<file>[^"]+)", line (?P<line>\d+)')),
    ("php", re.compile(r"(?:PHP )?(?P<msg>(?:Parse|Fatal|Warning|Notice)[^\n]*?) in (?P<file>\S+?\.php)(?: on line |:)(?P<line>\d+)")),
    ("java", re.compile(r"(?P<file>[\w./\\:-]+\.java):(?P<line>\d+): (?:error:\s*)?(?P<msg>[^\n]+)")),
    ("node", re.compile(r"\(?(?P<file>(?:[a-zA-Z]:)?[\w./\\ -]+\.(?:m?js|ts|jsx|tsx)):(?P<line>\d+):\d+\)?")),
    ("pytest", re.compile(r"^(?P<file>[\w./\\ -]+\.py):(?P<line>\d+): (?P<msg>\w+.*)$", re.MULTILINE)),
]
PY_LAST = re.compile(r"^(?P<msg>(?:[\w.]+(?:Error|Exception|Exit|Interrupt|Warning))(?::.*)?)$", re.MULTILINE)
JS_LAST = re.compile(r"^(?P<msg>(?:\w*Error|Uncaught \w+)(?::.*)?)$", re.MULTILINE)


def find_errors(root, cwd, output, limit=8):
    """Lugares del código que salen en la salida, con su mensaje, priorizando los del proyecto."""
    root = Path(root).resolve()
    cwd = Path(cwd).resolve()
    found = []
    py_msg = (PY_LAST.findall(output) or [None])[-1]
    js_msg = (JS_LAST.findall(output) or [None])[-1]
    for kind, pat in ERR_PATTERNS:
        for m in pat.finditer(output):
            raw = m.group("file").strip()
            p = Path(raw)
            p = (p if p.is_absolute() else cwd / p)
            try:
                p = p.resolve()
            except OSError:
                continue
            if not _inside(root, p) or not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if rel.startswith((".venv/", "node_modules/", "vendor/")):
                continue
            msg = (m.groupdict().get("msg") or (py_msg if kind in ("python", "pytest") else js_msg) or "").strip()
            found.append({"file": rel, "line": int(m.group("line")), "message": msg[:300], "kind": kind})
    # Para Python, el último marco del proyecto es el que importa: va primero
    seen, out = set(), []
    for e in reversed(found):
        key = (e["file"], e["line"])
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out[:limit]


URL = re.compile(r"https?://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d+)?[^\s\"'<>)]*")


def find_url(output):
    m = URL.search(output)
    return m.group(0).rstrip(".,") if m else None
