"""Ejecución de tareas en segundo plano y difusión de eventos por WebSocket.

El orquestador es síncrono (lanza procesos de Claude Code), así que cada tarea corre
en un hilo. Por defecto solo una tarea a la vez: con la cuota de Pro, ejecutar varias
en paralelo solo la agota antes.
"""
import asyncio
import threading
import time

from cmm import contract, orchestrator, practice, project as proj, runner, workspace


class TaskManager:
    def __init__(self, db, max_parallel=1):
        self.db = db
        self.max_parallel = max_parallel
        self.loop = None
        self.subscribers = set()          # asyncio.Queue por cliente WebSocket
        self.running = {}                 # task_id -> threading.Event de cancelación
        self.lock = threading.Lock()

    # --- difusión
    def _publish(self, message):
        if not self.loop:
            return
        for q in list(self.subscribers):
            self.loop.call_soon_threadsafe(q.put_nowait, message)

    def subscribe(self):
        q = asyncio.Queue()
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q):
        self.subscribers.discard(q)

    # --- tareas
    def busy(self):
        with self.lock:
            return len(self.running) >= self.max_parallel

    def submit(self, project, task_id, options):
        cancel = threading.Event()
        with self.lock:
            self.running[task_id] = cancel
        threading.Thread(target=self._work, args=(project, task_id, options, cancel), daemon=True).start()

    def cancel(self, task_id):
        with self.lock:
            ev = self.running.get(task_id)
        if ev:
            ev.set()
            return True
        return False

    def _work(self, project, task_id, o, cancel):
        runner.set_cancel(cancel)
        self.db.update_task(task_id, status="ejecutando")
        self._publish({"type": "task", "task": self.db.task(task_id)})

        def on_step(step):
            detail = step.detail or ""
            self.db.add_event(task_id, step.agent, step.kind, detail)
            self._publish({"type": "step", "task_id": task_id, "t": time.time(), "agent": step.agent,
                           "kind": step.kind, "detail": detail})

        root = project["path"]
        try:
            updated = proj.sync_hooks(root)   # el guardián de seguridad, siempre al día
        except OSError:
            updated = []
        if updated:
            self.db.add_audit("hooks_actualizados", ", ".join(updated), project["id"])
        before = _tree(root)   # versión de la carpeta antes de la tarea, para ver luego sus cambios
        try:
            updates = None
            if o.get("practice"):
                pr = self.db.practice(o["practice"])
                report, updates = practice.run(root, pr, o["action"], o.get("section"), o.get("profile"),
                                               o.get("allow_opus", False), on_step)
            elif o.get("coordinated"):
                report = orchestrator.run_coordinated(root, o["task"], o.get("profile"), o.get("allow_opus", False),
                                                      on_step)
            elif o.get("agent"):
                report = orchestrator.run_direct(root, o["agent"], o["task"], model=o.get("model"), on_step=on_step)
            else:
                report = orchestrator.run_auto(root, o["task"], o.get("profile"), o.get("allow_opus", False), on_step,
                                               confirm=o.get("confirm", False), use_cache=not o.get("no_cache", False))
            status = "cancelada" if cancel.is_set() else (
                "bloqueada" if report.mode == "bloqueada" else "ok" if report.ok else "revisar")
            if updates:
                self.db.update_practice(o["practice"], **updates)
            result = _result(report)
            result["versions"] = {"before": before, "after": _tree(root)}
            self.db.update_task(task_id, status=status, mode=report.mode, decision=report.decision,
                                result=result, usage=report.usage_total(), finished=time.time())
        except Exception as exc:  # noqa: BLE001 - el error se guarda y se muestra en la interfaz
            self.db.add_event(task_id, "app", "error", str(exc))
            if o.get("practice") and o.get("action") == "analizar":
                self.db.update_practice(o["practice"], status="sin_analizar")
            self.db.update_task(task_id, status="error", result={"error": str(exc)}, finished=time.time())
        finally:
            runner.set_cancel(None)
            with self.lock:
                self.running.pop(task_id, None)
            self._publish({"type": "task", "task": self.db.task(task_id)})
            if o.get("practice"):
                self._publish({"type": "practice", "practice": practice.view(self.db.practice(o["practice"]) or {})})


def _tree(root):
    try:
        return workspace.worktree_tree(root)
    except workspace.WorkspaceError:
        return None


def _result(report):
    last = report.runs[-1] if report.runs else None
    return {
        "ok": report.ok, "stopped": report.stopped, "notices": report.notices, "files": report.files,
        "tests": [{"ok": t["ok"], "output": t["output"][-2000:]} for t in report.tests],
        "escalations": report.escalations, "agents_used": report.agents_used(),
        "cached": report.cached,
        "contract": last.contract if last else (report.cached or {}).get("contract"),
        "text": contract.strip(last.text if last else (report.cached or {}).get("text", ""))[:8000]
        if (last or report.cached) else "",
        "denials": [d for r in report.runs for d in r.denials],
        "cost_estimate_usd": round(sum(r.cost_estimate_usd for r in report.runs), 6),
        "runs": [{"agent": r.agent, "ok": r.ok, "usage": r.usage, "error": r.error,
                  "duration_ms": r.duration_ms} for r in report.runs],
    }
