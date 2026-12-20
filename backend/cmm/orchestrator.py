"""Modos de trabajo.

- directo: un especialista.
- cadena: la app encadena los pasos (developer -> pruebas -> tester -> pruebas -> revisor)
  sin un Manager con IA, y pasa a cada agente el material que necesita.
- coordinado: el Manager reparte la tarea (solo si se pide).

Las pruebas las ejecuta siempre la app (0 tokens). Si fallan: un intento de corrección
con el mismo modelo y, como mucho, un escalado al modelo superior. Cada escalado se registra.
"""
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import re

from . import budget, cache, context, policy, router, runner
from . import project as proj

AGENTS = ("manager", "developer", "architect", "code-reviewer", "tester", "tutor", "security-auditor")


@dataclass
class TaskReport:
    mode: str
    task: str
    decision: dict = None
    runs: list = field(default_factory=list)          # RunResult
    tests: list = field(default_factory=list)         # {"ok": bool, "output": str}
    files: list = field(default_factory=list)
    escalations: list = field(default_factory=list)   # {"agent", "from", "to", "reason"}
    stopped: str = ""                                  # motivo si la cadena se detuvo
    notices: list = field(default_factory=list)        # avisos de cuota, caché, tamaño
    cached: dict = None                                # resultado reutilizado (0 tokens)

    @property
    def ok(self):
        if self.cached:
            return True
        if not self.runs and self.tests and not self.stopped:   # solo pruebas, sin agentes (0 tokens)
            return self.tests[-1]["ok"]
        if self.stopped or not self.runs or not self.runs[-1].ok:
            return False
        return not self.tests or self.tests[-1]["ok"]

    def usage_total(self):
        total = {}
        for r in self.runs:
            for model, u in r.usage.items():
                t = total.setdefault(model, {"context": 0, "output": 0, "calls": 0})
                t["context"] += u["context"]
                t["output"] += u["output"]
                t["calls"] += 1
        return total

    def agents_used(self):
        used = {}
        for r in self.runs:
            used[r.agent] = used.get(r.agent, 0) + 1
            for sub, n in r.subagents.items():
                used[sub] = used.get(sub, 0) + n
        return used


def _record(root, report):
    logdir = Path(root) / ".claude" / "logs"
    logdir.mkdir(parents=True, exist_ok=True)
    line = {"t": datetime.now().isoformat(timespec="seconds"), "mode": report.mode, "task": report.task,
            "decision": report.decision, "ok": report.ok, "stopped": report.stopped, "files": report.files,
            "notices": report.notices, "cached": bool(report.cached),
            "tests": report.tests, "escalations": report.escalations,
            "agents_used": report.agents_used(), "usage": report.usage_total(),
            "runs": [r.to_record() for r in report.runs]}
    with open(logdir / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


class _Session:
    """Estado de una tarea: modelo actual de developer, escalados y límites."""

    def __init__(self, root, report, profile, allow_opus, on_step, events_url, cfg):
        self.root, self.report, self.profile, self.allow_opus = root, report, profile, allow_opus
        self.before = proj.snapshot(root)   # para saber qué archivos toca esta tarea
        self.on_step, self.events_url, self.cfg = on_step, events_url, cfg
        self.dev_model = None
        self.max_model = None   # freno de cuota: no subir de este modelo

    def touched(self):
        return proj.touched(self.root, self.before)

    def step(self, agent, kind, detail):
        if self.on_step:
            self.on_step(runner.Step(0, agent, kind, detail))

    def call(self, agent, prompt, model, effort=None):
        if runner.cancelled():
            self.report.stopped = "Cancelada por el usuario."
            r = runner.RunResult(agent=agent, error="cancelada por el usuario")
            self.report.runs.append(r)
            return r
        self.step(agent, "model", (model or "modelo del agente") + (f", esfuerzo {effort}" if effort else ""))
        r = runner.run(self.root, agent, prompt, model=model, effort=effort, on_step=self.on_step,
                       events_url=self.events_url)
        self.report.runs.append(r)
        return r

    def escalate(self, agent, model, reason):
        if len(self.report.escalations) >= int(self.cfg.get("max_escalations", 1)):
            return None
        if self.max_model and policy._rank(self.max_model) <= policy._rank(model):
            self.step(agent, "note", f"no se escala: freno de cuota (máximo {self.max_model})")
            return None
        new = policy.escalate(model, self.profile, self.allow_opus, self.cfg)
        if new:
            self.report.escalations.append({"agent": agent, "from": model, "to": new, "reason": reason[:300]})
            self.step(agent, "escalate", f"{model} → {new}: {reason[:80]}")
        return new

    def tests_with_fixes(self, cmd=None):
        """Ejecuta las pruebas y corrige con developer: 1 intento por modelo, máx. 1 escalado.

        `cmd`: comando propio (p. ej. el de una práctica, aprobado por el usuario); si no, el del proyecto.
        """
        own = cmd is not None
        cmd = cmd or proj.load_config(self.root).get("test_command")
        if not cmd:
            return True
        if not own and not router.project_has_tests(self.root):
            self.step("app", "note", "aún no hay pruebas en tests/: se ejecutarán cuando existan")
            return True
        attempts = 0
        while True:
            if runner.cancelled():
                self.report.stopped = "Cancelada por el usuario."
                return False
            ok, output = proj.run_tests(self.root, cmd)
            self.report.tests.append({"ok": ok, "output": output})
            self.step("app", "tests", "pruebas OK (EJECUTADO)" if ok else "pruebas FALLAN (EJECUTADO)")
            if ok:
                return True
            model = self.dev_model or "haiku"
            if attempts >= int(self.cfg.get("max_fix_attempts_per_model", 1)):
                last = output.strip().splitlines()[-1] if output.strip() else ""
                new = self.escalate("developer", model, f"las pruebas siguen fallando: {last}")
                if not new:
                    self.report.stopped = "Las pruebas siguen fallando tras los intentos permitidos."
                    return False
                self.dev_model, attempts = new, 0
            attempts += 1
            prompt = ("Las pruebas del proyecto fallan. Corrige solo la causa.\n"
                      f"Comando: {cmd}\nFinal de la salida:\n{output}")
            self.call("developer", prompt, self.dev_model)


def _tutor_prompt(task, daw_mode):
    return f"Modo {daw_mode}.\n{task}" if daw_mode else task


def run_direct(root, agent, task, model=None, effort=None, daw_mode=None, on_step=None, events_url=None):
    if agent not in AGENTS or agent == "manager":
        raise ValueError(f"Agente no válido para modo directo: {agent}")
    cfg = policy.load()
    report = TaskReport("directo", task)
    s = _Session(root, report, None, False, on_step, events_url, cfg)
    s.dev_model = model
    prompt = _tutor_prompt(task, daw_mode) if agent == "tutor" else task
    r = s.call(agent, prompt, model, effort)
    if agent in ("developer", "tester") and r.ok and s.touched():
        s.tests_with_fixes()
    report.files = s.touched()
    _record(root, report)
    return report


def run_pipeline(root, task, decision, profile=None, allow_opus=False, on_step=None, events_url=None,
                 max_model=None):
    cfg = policy.load()
    report = TaskReport("cadena", task, decision=_decision_dict(decision))
    s = _Session(root, report, profile, allow_opus, on_step, events_url, cfg)
    s.max_model = max_model
    n_code = len(decision.code_files)
    for agent in decision.steps:
        if report.stopped or runner.cancelled():
            report.stopped = report.stopped or "Cancelada por el usuario."
            break
        if agent == "pruebas":
            s.tests_with_fixes()
            continue
        choice = policy.choose(agent, decision.level, profile, allow_opus, n_code if agent == "developer" else 0, cfg,
                               max_model)
        for note in choice.notes:
            s.step(agent, "note", note)
        if agent == "developer":
            s.dev_model = choice.model
            r = s.call("developer", task, choice.model, choice.effort)
            c = r.contract or {}
            if not r.ok or c.get("status") == "failed" or c.get("needs_escalation"):
                new = s.escalate("developer", choice.model,
                                 c.get("escalation_reason") or r.error or "developer no completó la tarea")
                if not new:
                    report.stopped = "developer no completó la tarea y no se puede escalar más."
                    break
                s.dev_model = new
                s.call("developer", task, new, choice.effort)
        elif agent == "tester":
            code = [f for f in s.touched() if not f.startswith("tests")]
            existing = [f for f in s.touched() if f.startswith("tests")]
            prompt = (f"Tarea original: {task}\n\nEscribe las pruebas en tests/. Este es el código a probar; "
                      "ya lo tienes aquí, no lo leas de disco. No ejecutes nada: la app ejecuta las pruebas.\n\n"
                      + context.files_material(root, code))
            if existing:
                prompt += ("\n\nYa existen estas pruebas. Si cubren la tarea, no las reescribas: responde solo "
                           "con el contrato.\n\n" + context.files_material(root, existing))
            s.call("tester", prompt, choice.model, choice.effort)
        elif agent == "code-reviewer":
            tests = report.tests[-1] if report.tests else None
            tested = ("Pruebas ejecutadas por la app: " + ("PASAN" if tests["ok"] else "FALLAN") + ". "
                      "Cuenta como EJECUTADO; no hace falta que las ejecutes.\n") if tests else ""
            prompt = (f"Revisa los cambios de esta tarea: {task}\n{tested}\nTodo el material está aquí; no abras "
                      "archivos salvo para resolver una referencia concreta.\n\n"
                      + context.review_material(root, only=s.touched()))
            s.call("code-reviewer", prompt, choice.model, choice.effort)
    report.files = s.touched()
    _record(root, report)
    return report


def run_coordinated(root, task, profile=None, allow_opus=False, on_step=None, events_url=None):
    cfg = policy.load()
    rec = ", ".join(f"{a}={policy.choose(a, 2, profile, allow_opus, cfg=cfg).model}"
                    for a in AGENTS if a != "manager")
    prompt = (f"{task}\n\nModelos recomendados por el enrutador: {rec}. "
              "Usa solo los agentes imprescindibles, cada uno una vez.")
    report = TaskReport("coordinado", task)
    s = _Session(root, report, profile, allow_opus, on_step, events_url, cfg)
    s.dev_model = policy.choose("developer", 2, profile, allow_opus, cfg=cfg).model
    r = s.call("manager", prompt, "haiku")
    if r.ok and s.touched():
        s.tests_with_fixes()
    report.files = s.touched()
    _record(root, report)
    return report


def _decision_dict(d):
    return {"mode": d.mode, "steps": d.steps, "level": d.level, "daw_mode": d.daw_mode,
            "files": d.files, "reasons": d.reasons}


@dataclass
class Preflight:
    ok: bool
    messages: list
    max_model: str = None


LARGE = r"\b(todo el proyecto|toda la aplicacion|todos los archivos|aplicacion completa|desde cero)\b"


def preflight(root, task, decision, confirm=False, cfg=None):
    """Frenos de cuota y aviso de tareas grandes, antes de gastar nada."""
    cfg = cfg or policy.load()
    brake = budget.check(cfg.get("brakes"))
    msgs, max_model = [brake.message], None
    if brake.level == "detener":
        return Preflight(False, msgs)
    if brake.level == "confirmar" and not confirm:
        return Preflight(False, msgs)
    if brake.level == "solo_haiku" and not confirm:
        max_model = "haiku"
    n_code = cache.code_file_count(root)
    big = decision.level >= 3 or len(decision.code_files) >= 4 or (
        re.search(LARGE, router._plain(task)) and n_code > 20)
    if big and decision.mode != "directo" and not confirm:
        msgs.append(f"Tarea grande (nivel {decision.level}, {n_code} archivos de código en el proyecto). "
                    "Considera dividirla, o repite con --confirmar.")
        return Preflight(False, msgs)
    return Preflight(True, msgs, max_model)


def run_auto(root, task, profile=None, allow_opus=False, on_step=None, events_url=None, confirm=False,
             use_cache=True):
    """Enrutador (0 tokens) -> caché -> frenos -> modo elegido."""
    has_tests = router.project_has_tests(root) or not proj.load_config(root).get("test_command")
    d = router.classify(task, has_tests=has_tests)
    if on_step:
        on_step(runner.Step(0, "enrutador", "route", f"{d.mode}: {' → '.join(d.steps)} | " + "; ".join(d.reasons)))
    key = cache.task_key(task, d.steps, profile)
    if use_cache:
        hit = cache.lookup(root, key)
        if hit:
            report = TaskReport("caché", task, decision=_decision_dict(d), cached=hit)
            report.notices.append(f"Resultado reutilizado del {hit.get('t', '?')}: nada ha cambiado desde entonces "
                                  "(0 tokens). Usa --sin-cache para repetirla.")
            return report
    pf = preflight(root, task, d, confirm)
    if not pf.ok:
        report = TaskReport("bloqueada", task, decision=_decision_dict(d), notices=pf.messages,
                            stopped="No se ha lanzado: " + pf.messages[-1])
        return report
    if d.mode == "cadena":
        report = run_pipeline(root, task, d, profile, allow_opus, on_step, events_url, pf.max_model)
    elif d.mode == "coordinado":
        report = run_coordinated(root, task, profile, allow_opus, on_step, events_url)
    else:
        c = policy.choose(d.agent, d.level, profile, allow_opus, len(d.code_files), max_model=pf.max_model)
        for note in c.notes:
            if on_step:
                on_step(runner.Step(0, d.agent, "note", note))
        report = run_direct(root, d.agent, task, c.model, c.effort, d.daw_mode, on_step, events_url)
    report.decision = _decision_dict(d)
    report.notices = pf.messages + report.notices
    if report.ok and not report.escalations:
        last = report.runs[-1] if report.runs else None
        cache.store(root, key, {"t": datetime.now().isoformat(timespec="minutes"), "mode": report.mode,
                                "contract": last.contract if last else None,
                                "text": (last.text or "")[:4000] if last else "", "files": report.files})
    return report
