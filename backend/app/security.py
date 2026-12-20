"""Seguridad local: token de acceso, Host y Origin.

- El servicio solo escucha en 127.0.0.1 (lo fija el arranque).
- Cada petición lleva un token aleatorio guardado en ~/.cmm/token (fuera del repositorio).
- Se rechazan Host u Origin que no sean de esta máquina (protección frente a DNS rebinding
  y frente a páginas web que intenten llamar a la API desde el navegador).
"""
import hmac
import os
import secrets
import time
from pathlib import Path

from fastapi import HTTPException, Request, WebSocket

from cmm import budget


def token_path():
    return Path(budget.HOME) / "token"


def get_or_create_token():
    p = token_path()
    if p.exists():
        value = p.read_text(encoding="utf-8").strip()
        if len(value) >= 32:
            return value
    p.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(32)
    p.write_text(value, encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return value


def allowed_hosts(port):
    return {f"127.0.0.1:{port}", f"localhost:{port}"}


def allowed_origins(port, dev_port=5173):
    return {f"http://127.0.0.1:{port}", f"http://localhost:{port}",
            f"http://127.0.0.1:{dev_port}", f"http://localhost:{dev_port}"}


def check_host_origin(headers, port):
    host = headers.get("host", "")
    if host not in allowed_hosts(port):
        raise HTTPException(403, "Host no permitido")
    origin = headers.get("origin")
    if origin and origin not in allowed_origins(port):
        raise HTTPException(403, "Origen no permitido")


def _check(headers, port, given_token, token):
    check_host_origin(headers, port)
    if not given_token or not hmac.compare_digest(given_token.encode(), token.encode()):
        raise HTTPException(401, "Token no válido")


def require_token(request: Request):
    auth = request.headers.get("authorization", "")
    given = auth[7:] if auth.lower().startswith("bearer ") else request.headers.get("x-cmm-token", "")
    try:
        _check(request.headers, request.app.state.port, given, request.app.state.token)
    except HTTPException as exc:
        hook = getattr(request.app.state, "on_auth_fail", None)
        if hook:
            hook(exc.status_code, request.url.path)
        raise


class LoginCode:
    """Código de un solo uso para la URL que abre la app.

    Así el token de verdad no queda en el historial del navegador ni en la consola:
    la URL lleva un código que se canjea una vez (10 minutos) por el token.
    """

    def __init__(self, ttl=600, max_attempts=10):
        self.value = secrets.token_urlsafe(16)
        self.expires = time.time() + ttl
        self.used = False
        self.attempts = 0
        self.max_attempts = max_attempts

    def redeem(self, code):
        self.attempts += 1
        if self.used or time.time() > self.expires or self.attempts > self.max_attempts:
            return False
        if code and hmac.compare_digest(code.encode(), self.value.encode()):
            self.used = True
            return True
        return False


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}


def csp(port):
    return ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "font-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
            f"connect-src 'self' ws://127.0.0.1:{port} ws://localhost:{port}")


async def check_ws(ws: WebSocket):
    """Los navegadores no pueden poner cabeceras en un WebSocket: el token va en ?token=."""
    try:
        _check(ws.headers, ws.app.state.port, ws.query_params.get("token", ""), ws.app.state.token)
    except HTTPException:
        await ws.close(code=4401)
        return False
    return True
