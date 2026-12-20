"""git sin ejecutar código del repositorio.

Un proyecto descargado puede traer en .git/config o .git/hooks órdenes que git ejecutaría
al hacer status, diff o commit (hooks, core.fsmonitor, filtros de diff). La app nunca las
ejecuta: desactiva los hooks y fsmonitor en cada llamada y usa --no-ext-diff/--no-textconv
en los diff. Tus hooks de pre-commit no se ejecutan al guardar versiones desde la app.
"""
import os
import secrets
import tempfile

# Carpeta que no existe: con core.hooksPath apuntando a ella, git no encuentra ningún hook
NO_HOOKS = os.path.join(tempfile.gettempdir(), "cmm-sin-hooks-" + secrets.token_hex(6))

SAFE = ["-c", f"core.hooksPath={NO_HOOKS}", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
        "-c", "diff.external=", "-c", "core.pager=cat"]


def cmd(*args):
    return ["git", *SAFE, *args]
