"""Cuota real de la suscripción y frenos automáticos (0 tokens).

Fuentes, de más a menos reciente:
- eventos `rate_limit_event` que Claude Code emite en cada ejecución (`utilization` 0-1);
- la status line de una sesión interactiva (`rate_limits.*.used_percentage`).
El estado se guarda por cuenta en ~/.cmm/quota.json, no por proyecto.
Si no hay datos vigentes, no se inventan: el freno queda "sin datos".
"""
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path(os.environ.get("CMM_HOME") or Path.home() / ".cmm")
QUOTA = "quota.json"
STATUSLINE = "statusline.json"
DEFAULT_BRAKES = {"haiku_only": 50, "confirm": 75, "stop": 90}


def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def record_event(info, now=None):
    """Guarda un rate_limit_info (formato CLI o SDK). Devuelve la entrada normalizada o None."""
    if not isinstance(info, dict):
        return None
    kind = info.get("rateLimitType") or info.get("rate_limit_type") or "five_hour"
    util = info.get("utilization")
    resets = info.get("resetsAt") or info.get("resets_at")
    entry = {"status": info.get("status"), "resets_at": resets, "t": now or time.time(), "source": "claude -p"}
    if util is not None:
        entry["used_pct"] = round(float(util) * 100, 1) if float(util) <= 1 else float(util)
    HOME.mkdir(parents=True, exist_ok=True)
    data = _load(HOME / QUOTA)
    data[kind] = {**data.get(kind, {}), **entry}
    (HOME / QUOTA).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data[kind]


def current(now=None):
    """Ventanas vigentes {tipo: {used_pct, resets_at, status, source}}; caducadas fuera."""
    now = now or time.time()
    windows = {}
    sl = _load(HOME / STATUSLINE).get("rate_limits") or {}
    sl_t = (HOME / STATUSLINE).stat().st_mtime if (HOME / STATUSLINE).exists() else 0
    for kind in ("five_hour", "seven_day"):
        w = sl.get(kind) or {}
        if w.get("used_percentage") is not None:
            windows[kind] = {"used_pct": float(w["used_percentage"]), "resets_at": w.get("resets_at"),
                             "status": None, "t": sl_t, "source": "status line"}
    for kind, e in _load(HOME / QUOTA).items():
        if kind in windows and windows[kind]["t"] >= e.get("t", 0):
            continue
        prev = windows.get(kind, {})
        windows[kind] = {**prev, **{k: v for k, v in e.items() if v is not None}}
    return {k: w for k, w in windows.items() if not w.get("resets_at") or w["resets_at"] > now}


@dataclass
class Brake:
    level: str                    # libre | sin_datos | solo_haiku | confirmar | detener
    pct: float = None
    message: str = ""
    resets_at: int = None
    windows: dict = field(default_factory=dict)


def check(brakes=None, now=None):
    brakes = {**DEFAULT_BRAKES, **(brakes or {})}
    windows = current(now)
    five = windows.get("five_hour") or {}
    pct, status = five.get("used_pct"), five.get("status")
    if status == "rejected":
        pct = max(pct or 0, 100.0)
    reset = five.get("resets_at")
    when = time.strftime("%H:%M", time.localtime(reset)) if reset else "?"
    if pct is None:
        # Claude Code solo envía el % cuando te acercas al límite; el estado sí llega siempre.
        if status == "allowed":
            return Brake("libre", message=f"Cuota de 5 h por debajo del umbral de aviso de Claude Code "
                                          f"(no informa el % exacto). Se reinicia a las {when}.",
                         resets_at=reset, windows=windows)
        if status == "allowed_warning":
            return Brake("solo_haiku", message=f"Claude Code avisa de que te acercas al límite de 5 h: solo Haiku; "
                                               f"Sonnet requiere --confirmar. Se reinicia a las {when}.",
                         resets_at=reset, windows=windows)
        return Brake("sin_datos", message="Cuota de 5 h: sin datos todavía (se leerá en la primera ejecución).",
                     windows=windows)
    if pct >= brakes["stop"]:
        return Brake("detener", pct, f"Cuota de 5 h al {pct:.0f} %: todo detenido hasta las {when}.", reset, windows)
    if pct >= brakes["confirm"]:
        return Brake("confirmar", pct, f"Cuota de 5 h al {pct:.0f} %: confirma para lanzar tareas nuevas (--confirmar).",
                     reset, windows)
    if pct >= brakes["haiku_only"]:
        return Brake("solo_haiku", pct, f"Cuota de 5 h al {pct:.0f} %: solo Haiku; Sonnet requiere --confirmar.",
                     reset, windows)
    return Brake("libre", pct, f"Cuota de 5 h al {pct:.0f} %.", reset, windows)
