"""Hook PreToolUse de Claude Multiagent Manager.

Bloquea (exit 2) acciones peligrosas o fuera de los límites de cada agente.
No llama al modelo: cuesta 0 tokens. Se prueba con tests/test_guard.py.
"""
import json
import os
import re
import sys
from datetime import datetime

# Comandos bloqueados para todos (incluida la sesión principal).
# Los marcados como "aprobación" los podrá autorizar el usuario desde la app.
DANGEROUS = [
    (r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+", "borrado recursivo o forzado (rm -r/-f)"),
    (r"\brmdir\s+/s\b|\bdel\s+(/[sqf]\s*)+|\bRemove-Item\b.*-Recurse", "borrado recursivo en Windows"),
    (r"\b(mkfs|format|diskpart|shutdown|reboot|halt|poweroff)\b", "operación de sistema"),
    (r"\bsudo\b|\brunas\b", "elevación de privilegios"),
    (r"\bgit\s+push\b", "git push (requiere aprobación)"),
    (r"\bgit\s+(reset\s+--hard|clean\s+-[a-z]*f)", "git destructivo"),
    (r"(curl|wget|iwr|Invoke-WebRequest)\b[^|]*\|\s*(sh|bash|iex|python|pwsh|powershell)\b", "descargar y ejecutar"),
    (r"\b(iex|Invoke-Expression)\b", "ejecución dinámica de código"),
    (r"\b(npm|pnpm|yarn)\s+(i|install|add)\b|\bpip3?\s+install\b|\bcomposer\s+(require|install)\b|\bwinget\s+install\b|\bapt(-get)?\s+install\b",
     "instalar dependencias (requiere aprobación)"),
    (r"\bchmod\s+-R\s+777\b", "permisos inseguros"),
    (r"(^|[\s;&|])(cat|type|more|less|Get-Content)\s+[^\n]*\.env\b", "leer secretos (.env)"),
    (r"(>|\btee\b|Set-Content|Add-Content|Out-File|\bcp\b|\bmv\b|\bcopy\b|\bmove\b|\bsed\s+-i)[^\n]*"
     r"(\bcmm\.json\b|\bCLAUDE\.md\b|\.claude[\\/])",
     "modificar la configuración del proyecto (cmm.json, CLAUDE.md o .claude/)"),
    (r"\.credentials\.json|[\\/]\.ssh[\\/]|[\\/]\.cmm[\\/]", "acceder a credenciales"),
]

# Archivos que solo cambia el usuario: el comando de pruebas (cmm.json) y las reglas (CLAUDE.md).
PROTECTED_FILES = {"cmm.json", "claude.md"}

# Agentes con Bash restringido a una lista blanca (sin encadenar comandos).
BASH_ALLOW = {
    "code-reviewer": r"git\s+(diff|status|log|show)\b",
    "security-auditor": r"git\s+(diff|status|log|show)\b",
    "tester": r"(python3?\s+-m\s+(pytest|unittest)|pytest|php\s+-l|(php\s+)?vendor/bin/phpunit|npm\s+(test|run\s+test)|node\s+--test|git\s+diff)\b",
}
CHAINING = re.compile(r"[;&|`]|\$\(|>|<")

# Agentes que solo pueden escribir dentro de una carpeta del proyecto.
WRITE_DIRS = {"architect": "docs", "tester": "tests", "tutor": "practicas"}
READ_ONLY = {"code-reviewer", "security-auditor", "manager"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}


def _norm(p):
    return os.path.normcase(os.path.realpath(os.path.abspath(p)))


def _inside(path, root):
    path, root = _norm(path), _norm(root)
    return path == root or path.startswith(root.rstrip("\\/") + os.sep)


def check(data):
    """Devuelve None si se permite o un texto con el motivo del bloqueo."""
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    agent = data.get("agent_type") or "main"
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()

    if tool == "Bash":
        cmd = (inp.get("command") or "").strip()
        for pattern, why in DANGEROUS:
            if re.search(pattern, cmd, re.IGNORECASE):
                return f"Bloqueado: {why}."
        allow = BASH_ALLOW.get(agent)
        if allow is not None:
            if CHAINING.search(cmd) or not re.match(r"^\s*" + allow, cmd, re.IGNORECASE):
                return f"Bloqueado: el agente {agent} solo puede ejecutar comandos de su lista ({allow})."
        return None

    if tool in WRITE_TOOLS:
        target = inp.get("file_path") or inp.get("notebook_path") or ""
        if not target:
            return None
        full = target if os.path.isabs(target) else os.path.join(root, target)
        if agent in READ_ONLY:
            return f"Bloqueado: el agente {agent} es de solo lectura."
        if not _inside(full, root):
            return "Bloqueado: escritura fuera de la carpeta del proyecto."
        if _inside(full, os.path.join(root, ".claude")):
            return "Bloqueado: los agentes no pueden modificar su propia configuración (.claude/)."
        if os.path.basename(full).lower().startswith(".env"):
            return "Bloqueado: archivo de secretos (.env)."
        if os.path.normcase(os.path.dirname(os.path.abspath(full))) == os.path.normcase(os.path.abspath(root)) \
                and os.path.basename(full).lower() in PROTECTED_FILES:
            return "Bloqueado: cmm.json y CLAUDE.md solo los cambia el usuario (comando de pruebas y reglas)."
        sub = WRITE_DIRS.get(agent)
        if sub and not _inside(full, os.path.join(root, sub)):
            return f"Bloqueado: el agente {agent} solo puede escribir en {sub}/."
    return None


def _log(data, reason):
    try:
        root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
        logdir = os.path.join(root, ".claude", "logs")
        os.makedirs(logdir, exist_ok=True)
        with open(os.path.join(logdir, "guard.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "t": datetime.now().isoformat(timespec="seconds"),
                "agent_type": data.get("agent_type") or "main",
                "tool": data.get("tool_name"),
                "reason": reason,
            }, ensure_ascii=False) + "\n")
    except OSError:
        pass


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        sys.stderr.write("Bloqueado: el filtro de seguridad no pudo leer la acción.\n")
        return 2
    reason = check(data)
    if reason:
        _log(data, reason)
        sys.stderr.write(reason + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
