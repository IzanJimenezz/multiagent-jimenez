"""Lanza el binario oficial `claude` en modo no interactivo y lee sus eventos.

Nunca usa claves de API: elimina ANTHROPIC_API_KEY del entorno para que el
consumo vaya siempre contra la suscripción con la que el usuario inició sesión.
"""
import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import budget
from . import contract as contract_mod
from .permissions import ALLOWED_TOOLS

DELEGATE_TOOLS = {"Agent", "Task"}
_local = threading.local()


def set_cancel(event):
    """Asocia un threading.Event de cancelación al hilo actual (lo usa el backend)."""
    _local.cancel = event


def cancelled():
    ev = getattr(_local, "cancel", None)
    return bool(ev and ev.is_set())


def find_claude():
    exe = shutil.which("claude")
    if exe:
        return exe
    for name in ("claude.exe", "claude"):
        candidate = Path.home() / ".local" / "bin" / name
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError("No encuentro 'claude'. Instálalo con scripts\\instalar_windows.bat")


def clean_env(extra=None):
    env = dict(os.environ)
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        env.pop(key, None)
    # Subagentes en primer plano: el Manager espera a cada uno en lugar de terminar su turno
    # y volver a despertarse (y recargar su contexto) con cada notificación.
    env["CLAUDE_CODE_FORK_SUBAGENT"] = "0"
    env.update(extra or {})
    return env


def build_command(claude, prompt, agent, model=None, effort=None, permission_mode="acceptEdits",
                  allowed_tools=None):
    cmd = [claude, "-p", prompt, "--agent", agent, "--output-format", "stream-json", "--verbose",
           "--permission-mode", permission_mode]
    tools = ALLOWED_TOOLS if allowed_tools is None else allowed_tools
    if tools:
        cmd += ["--allowedTools", ",".join(tools)]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    return cmd


@dataclass
class Step:
    t: float
    agent: str
    kind: str      # start | delegate | tool | done
    detail: str


@dataclass
class RunResult:
    agent: str
    ok: bool = False
    text: str = ""
    contract: dict = None
    usage: dict = field(default_factory=dict)       # modelo -> {"context": n, "output": n}
    subagents: dict = field(default_factory=dict)    # tipo -> veces
    denials: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    session_id: str = ""
    duration_ms: int = 0
    cost_estimate_usd: float = 0.0                   # estimación a precio de API, no es lo que paga Pro
    error: str = ""
    rate_limits: list = field(default_factory=list)  # rate_limit_info recibidos (cuota real)

    @property
    def files_changed(self):
        return list((self.contract or {}).get("files_changed") or [])

    def to_record(self):
        return {
            "agent": self.agent, "ok": self.ok, "usage": self.usage, "subagents": self.subagents,
            "denials": self.denials, "session_id": self.session_id, "duration_ms": self.duration_ms,
            "cost_estimate_usd": self.cost_estimate_usd, "error": self.error, "rate_limits": self.rate_limits,
            "contract": self.contract,
        }


def _short(tool_input):
    if not isinstance(tool_input, dict):
        return ""
    for key in ("file_path", "command", "pattern", "subagent_type", "description", "path"):
        if tool_input.get(key):
            value = str(tool_input[key]).replace("\n", " ")
            return value if len(value) <= 90 else value[:87] + "..."
    return ""


class EventParser:
    """Convierte las líneas stream-json en pasos legibles y en un RunResult."""

    def __init__(self, agent, record_quota=True):
        self.result = RunResult(agent=agent)
        self.record_quota = record_quota
        self._who = {}  # tool_use_id de la delegación -> tipo de subagente

    def feed(self, line):
        line = line.strip()
        if not line.startswith("{"):
            return []
        try:
            ev = json.loads(line)
        except ValueError:
            return []
        kind = ev.get("type")
        if kind == "system" and ev.get("subtype") == "init":
            self.result.session_id = ev.get("session_id", "")
            return [Step(time.time(), self.result.agent, "start", ev.get("model", ""))]
        if kind == "rate_limit_event":
            info = ev.get("rate_limit_info") or {}
            self.result.rate_limits.append(info)
            if self.record_quota:
                budget.record_event(info)
            util = info.get("utilization")
            pct = f" {float(util) * 100:.0f} %" if isinstance(util, (int, float)) else ""
            return [Step(time.time(), "cuota", "quota", f"{info.get('status', '?')}{pct}")]
        if kind == "assistant":
            return self._assistant(ev)
        if kind == "result":
            self._finish(ev)
            return [Step(time.time(), self.result.agent, "done", "ok" if self.result.ok else "error")]
        return []

    def _assistant(self, ev):
        parent = ev.get("parent_tool_use_id")
        who = self._who.get(parent, "subagente") if parent else self.result.agent
        steps = []
        for block in (ev.get("message") or {}).get("content") or []:
            if block.get("type") != "tool_use":
                continue
            name, inp = block.get("name"), block.get("input") or {}
            if name in DELEGATE_TOOLS:
                sub = inp.get("subagent_type") or "general"
                self._who[block.get("id")] = sub
                model = inp.get("model")
                steps.append(Step(time.time(), who, "delegate", sub + (f" ({model})" if model else "")))
            else:
                steps.append(Step(time.time(), who, "tool", f"{name} {_short(inp)}".strip()))
        self.result.steps.extend(steps)
        return steps

    def _finish(self, ev):
        r = self.result
        r.text = ev.get("result") or ""
        r.ok = not ev.get("is_error") and ev.get("subtype") == "success"
        r.duration_ms = ev.get("duration_ms") or 0
        r.cost_estimate_usd = ev.get("total_cost_usd") or 0.0
        r.session_id = ev.get("session_id") or r.session_id
        for model, u in (ev.get("modelUsage") or {}).items():
            r.usage[model] = {
                "context": (u.get("inputTokens") or 0) + (u.get("cacheReadInputTokens") or 0)
                + (u.get("cacheCreationInputTokens") or 0),
                "output": u.get("outputTokens") or 0,
            }
        r.subagents = dict(((ev.get("subagent_stats") or {}).get("by_type")) or {})
        r.denials = [{"tool": d.get("tool_name"), "input": _short(d.get("tool_input"))}
                     for d in ev.get("permission_denials") or []]
        r.contract = contract_mod.extract(r.text)
        if not r.ok:
            r.error = ev.get("api_error_status") or ev.get("subtype") or "error"


def run(project_dir, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
    """Ejecuta un agente y devuelve un RunResult. on_step(Step) recibe la actividad en directo."""
    claude = find_claude()
    parser = EventParser(agent)
    extra = {"CMM_EVENTS_URL": events_url} if events_url else {}
    proc = subprocess.Popen(
        build_command(claude, prompt, agent, model, effort), cwd=str(project_dir), env=clean_env(extra),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace",
    )
    cancel = getattr(_local, "cancel", None)
    if cancel:
        def _watch():
            while proc.poll() is None:
                if cancel.wait(0.5):
                    proc.terminate()
                    return
        threading.Thread(target=_watch, daemon=True).start()
    for line in proc.stdout:
        for step in parser.feed(line):
            if on_step:
                on_step(step)
    proc.wait()
    if cancel and cancel.is_set():
        parser.result.ok = False
        parser.result.error = "cancelada por el usuario"
        return parser.result
    if not parser.result.text and not parser.result.ok:
        parser.result.error = parser.result.error or f"claude terminó con código {proc.returncode}"
    return parser.result
