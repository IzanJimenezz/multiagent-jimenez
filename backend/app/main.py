"""API local de Claude Multiagent Manager.

Arranque:  python -m app   (desde backend/, escucha solo en 127.0.0.1)
Todas las rutas /api exigen el token de ~/.cmm/token; el WebSocket lo recibe en ?token=.
"""
import asyncio
import base64
import binascii
import json
import os
import subprocess
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cmm import budget, orchestrator, policy, practice as daw, project as proj, router, runner, terminal as term, workspace as files
from . import security
from .db import DB
from .tasks import TaskManager
from .terminal_runs import NeedsConfirmation, TerminalManager, run_targets

REPO = Path(__file__).resolve().parents[2]
AGENTS_DIR = REPO / "claude-template" / "claude" / "agents"
FRONTEND = REPO / "frontend" / "dist"
FORBIDDEN = {"windows", "program files", "program files (x86)", "programdata", "system32", "etc", "usr", "bin"}

AgentName = Literal["developer", "architect", "code-reviewer", "tester", "tutor", "security-auditor"]
Profile = Literal["ahorro", "automatico", "calidad"]


class UTF8JSONResponse(JSONResponse):
    media_type = "application/json; charset=utf-8"


class ProjectIn(BaseModel):
    path: str = Field(min_length=3, max_length=500)
    name: Optional[str] = Field(None, max_length=100)
    create: bool = False
    test_command: Optional[str] = Field(None, max_length=300)


class TaskIn(BaseModel):
    task: str = Field(min_length=2, max_length=8000)
    profile: Optional[Profile] = None
    agent: Optional[AgentName] = None
    coordinated: bool = False
    model: Optional[Literal["haiku", "sonnet"]] = None
    allow_opus: bool = False
    confirm: bool = False
    no_cache: bool = False


class FileIn(BaseModel):
    path: str = Field(min_length=1, max_length=400)
    content: str = Field("", max_length=1_100_000)
    base_sha: Optional[str] = Field(None, max_length=64)


class DirIn(BaseModel):
    path: str = Field(min_length=1, max_length=400)


class CommitIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)


Mode = Literal["aprendizaje", "practica", "desarrollo"]


class PracticeIn(BaseModel):
    title: Optional[str] = Field(None, max_length=120)
    mode: Mode = "practica"
    text: Optional[str] = Field(None, max_length=60000)
    file_name: Optional[str] = Field(None, max_length=200)
    file_b64: Optional[str] = Field(None, max_length=3_000_000)
    profile: Optional[Profile] = None


class PracticePatch(BaseModel):
    mode: Optional[Mode] = None
    test_command: Optional[str] = Field(None, max_length=200)
    tests_allowed: Optional[bool] = None


class PracticeRun(BaseModel):
    action: Literal["analizar", "pista", "revisar", "resolver", "completa", "explicar", "probar"]
    section: Optional[str] = Field(None, max_length=10)
    profile: Optional[Profile] = None
    allow_opus: bool = False


class CommandIn(BaseModel):
    command: str = Field(min_length=1, max_length=1000)
    cwd: str = Field("", max_length=400)
    stdin: Optional[str] = Field(None, max_length=20000)
    background: bool = False
    timeout: int = Field(120, ge=5, le=600)
    confirm: Optional[str] = Field(None, max_length=64)


class SessionIn(BaseModel):
    code: str = Field(min_length=8, max_length=64)


class ExplainIn(BaseModel):
    task: str = Field(min_length=2, max_length=8000)
    profile: Optional[Profile] = None
    allow_opus: bool = False


def validate_project_path(raw, create):
    p = Path(raw).expanduser()
    if not p.is_absolute():
        raise HTTPException(400, "La ruta debe ser absoluta.")
    p = p.resolve()
    if p == Path(p.anchor) or p == Path.home().resolve():
        raise HTTPException(400, "No se puede usar la raíz del disco ni tu carpeta personal entera.")
    home = Path.home()
    whole = {home / n for n in ("Desktop", "Escritorio", "Documents", "Documentos", "Downloads", "Descargas",
                                "OneDrive")} | {home / "OneDrive" / n for n in ("Desktop", "Escritorio", "Documents")}
    if any(p == w.resolve() for w in whole if w.exists()):
        raise HTTPException(400, f"Elige una carpeta dentro de {p.name}, no {p.name} entero: escribe al final "
                                 "el nombre de la carpeta del proyecto.")
    if any(part.lower() in FORBIDDEN for part in p.parts[1:2]) or ".claude" in [x.lower() for x in p.parts]:
        raise HTTPException(400, "Carpeta del sistema o protegida.")
    protected = [REPO, Path(budget.HOME).resolve(), (Path.home() / ".claude").resolve()]
    if any(p == x or x in p.parents or p in x.parents for x in protected):
        raise HTTPException(400, "Esa carpeta contiene la propia app o sus datos: elige otra para el proyecto.")
    if p.exists() and not p.is_dir():
        raise HTTPException(400, "La ruta no es una carpeta.")
    if not p.exists():
        if not create:
            raise HTTPException(404, "La carpeta no existe. Marca 'crear' para crearla.")
        if not p.parent.is_dir():
            raise HTTPException(400, "La carpeta padre no existe.")
    return p


def desktop_dir():
    """Escritorio del usuario (también si OneDrive lo ha movido); si no existe, su carpeta personal."""
    home = Path.home()
    for c in (home / "Desktop", home / "OneDrive" / "Desktop", home / "Escritorio", home / "OneDrive" / "Escritorio"):
        if c.is_dir():
            return c
    return home


def read_agents():
    agents = []
    for f in sorted(AGENTS_DIR.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        meta = {}
        if text.startswith("---"):
            head = text.split("---", 2)[1]
            for line in head.strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
        agents.append({"id": meta.get("name", f.stem), "description": meta.get("description", ""),
                       "model": meta.get("model", ""), "effort": meta.get("effort", ""),
                       "tools": [t.strip() for t in meta.get("tools", "").split(",") if t.strip()],
                       "max_turns": meta.get("maxTurns")})
    return agents


_health_cache = {"t": 0, "data": None}


def claude_health():
    if _health_cache["data"] and time.time() - _health_cache["t"] < 60:
        return _health_cache["data"]
    data = {"found": False, "version": None, "logged_in": None, "plan": None, "api_key_in_env": False}
    data["api_key_in_env"] = bool(os.environ.get("ANTHROPIC_API_KEY"))
    try:
        exe = runner.find_claude()
        data["found"] = True
        env = runner.clean_env()
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, env=env)
        data["version"] = out.stdout.strip() or None
        st = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=20, env=env)
        info = json.loads(st.stdout or "{}")
        # Solo lo imprescindible: no se guardan ni muestran correo, organización ni tokens
        data["logged_in"] = info.get("loggedIn")
        data["plan"] = info.get("subscriptionType")
    except (FileNotFoundError, subprocess.SubprocessError, ValueError, OSError) as exc:
        data["error"] = str(exc)[:200]
    _health_cache.update(t=time.time(), data=data)
    return data


def usage_summary(db):
    by_model, by_agent, by_day = {}, {}, {}
    cached = escalations = total = 0
    est = 0.0
    for t in db.tasks(limit=1000):
        total += 1
        r = t.get("result") or {}
        if r.get("cached"):
            cached += 1
        escalations += len(r.get("escalations") or [])
        est += r.get("cost_estimate_usd") or 0
        day = time.strftime("%Y-%m-%d", time.localtime(t["created"]))
        for model, u in (t.get("usage") or {}).items():
            m = by_model.setdefault(model, {"calls": 0, "context": 0, "output": 0})
            for k in m:
                m[k] += u.get(k, 0)
            d = by_day.setdefault(day, {"context": 0, "output": 0})
            d["context"] += u.get("context", 0)
            d["output"] += u.get("output", 0)
        for agent, n in (r.get("agents_used") or {}).items():
            by_agent[agent] = by_agent.get(agent, 0) + n
    return {"tasks": total, "cached_tasks": cached, "escalations": escalations, "by_model": by_model,
            "by_agent": by_agent, "by_day": by_day,
            "cost_estimate_usd": round(est, 4),
            "notes": {"tokens": "real: lo informa Claude Code en cada ejecución",
                      "cost_estimate_usd": "estimación a precio de API; con Pro no se cobra"}}


def create_app(port=8000, db_path=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.tm.loop = asyncio.get_running_loop()
        yield
        app.state.term.shutdown()   # al cerrar la app no quedan servidores ni procesos sueltos

    app = FastAPI(title="Claude Multiagent Manager", docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan, default_response_class=UTF8JSONResponse)
    app.state.port = port
    app.state.token = security.get_or_create_token()
    app.state.db = DB(db_path or Path(budget.HOME) / "cmm.db")
    app.state.tm = TaskManager(app.state.db)
    app.state.login = security.LoginCode()
    db = app.state.db
    last_fail = {"t": 0.0}

    def on_auth_fail(status, path):
        if time.time() - last_fail["t"] > 10:   # como mucho una entrada cada 10 s
            last_fail["t"] = time.time()
            db.add_audit("acceso_rechazado", f"{status} en {path}")

    app.state.on_auth_fail = on_auth_fail
    app.state.term = TerminalManager(app.state.db, app.state.tm._publish, app.state.tm.busy, audit=db.add_audit)
    auth = [Depends(security.require_token)]
    MAX_BODY = 8 * 1024 * 1024

    @app.middleware("http")
    async def protect(request: Request, call_next):
        """Para todas las rutas, también la interfaz: solo este ordenador, cuerpos limitados y cabeceras seguras."""
        try:
            security.check_host_origin(request.headers, port)
        except HTTPException as exc:
            on_auth_fail(exc.status_code, request.url.path)
            return UTF8JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
        length = request.headers.get("content-length")
        if length and (not length.isdigit() or int(length) > MAX_BODY):
            return UTF8JSONResponse({"detail": "Petición demasiado grande."}, status_code=413)
        response = await call_next(request)
        for k, v in security.SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        response.headers.setdefault("Content-Security-Policy", security.csp(port))
        return response

    @app.post("/api/session")
    def session(body: SessionIn):
        """Canjea el código de un solo uso de la URL de arranque por el token."""
        if not app.state.login.redeem(body.code):
            db.add_audit("acceso_rechazado", "código de inicio no válido, usado o caducado")
            raise HTTPException(401, "El enlace ya se usó o ha caducado. Pega el token de ~/.cmm/token.")
        db.add_audit("sesion_iniciada", "con el enlace de arranque")
        return {"token": app.state.token}

    @app.get("/api/audit", dependencies=auth)
    def audit_log(project: Optional[int] = None, limit: int = 200):
        return db.audit(min(max(limit, 1), 1000), project)

    @app.exception_handler(term.TerminalError)
    async def terminal_error(_request: Request, exc: term.TerminalError):
        return UTF8JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(NeedsConfirmation)
    async def needs_confirmation(_request: Request, exc: NeedsConfirmation):
        return UTF8JSONResponse({"detail": "Este comando necesita tu permiso.", **exc.data}, status_code=428)

    @app.exception_handler(daw.PracticeError)
    async def practice_error(_request: Request, exc: daw.PracticeError):
        return UTF8JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(files.WorkspaceError)
    async def workspace_error(_request: Request, exc: files.WorkspaceError):
        return UTF8JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.get("/api/health", dependencies=auth)
    def health():
        return {"claude": claude_health(), "quota": _quota(), "busy": app.state.tm.busy()}

    def _quota():
        b = budget.check(policy.load().get("brakes"))
        return {"level": b.level, "pct": b.pct, "message": b.message, "resets_at": b.resets_at,
                "windows": b.windows}

    @app.get("/api/quota", dependencies=auth)
    def quota():
        return _quota()

    @app.get("/api/agents", dependencies=auth)
    def agents():
        return read_agents()

    @app.get("/api/profiles", dependencies=auth)
    def profiles():
        cfg = policy.load()
        return {"default": cfg["default_profile"], "profiles": cfg["profiles"], "brakes": cfg.get("brakes")}

    @app.get("/api/defaults", dependencies=auth)
    def defaults():
        return {"project_base": str(desktop_dir()), "sep": os.sep}

    @app.get("/api/projects", dependencies=auth)
    def projects():
        return app.state.db.projects()

    @app.post("/api/projects", dependencies=auth, status_code=201)
    def add_project(body: ProjectIn):
        p = validate_project_path(body.path, body.create)
        try:
            test_cmd = term.check_test_command(body.test_command) if body.test_command else None
        except term.TerminalError as exc:
            raise HTTPException(400, str(exc)) from None
        if any(x["path"] == str(p) for x in app.state.db.projects()):
            raise HTTPException(409, "Ese proyecto ya está registrado.")
        force = (p / ".claude").exists()
        proj.init_project(p, test_cmd, force=force)
        pid = app.state.db.add_project(body.name or p.name, str(p))
        db.add_audit("proyecto_añadido", str(p), pid)
        return app.state.db.project(pid)

    @app.delete("/api/projects/{pid}", dependencies=auth)
    def remove_project(pid: int):
        """Quita el proyecto de la lista. No borra ningún archivo de su carpeta."""
        p = _project(pid)
        if app.state.tm.busy():
            raise HTTPException(409, "Hay una tarea en marcha.")
        app.state.db.remove_project(pid)
        db.add_audit("proyecto_quitado", f"{p['path']} (sin borrar archivos)")
        return {"removed": p["id"], "path": p["path"], "files_deleted": False}

    def _project(pid):
        p = app.state.db.project(pid)
        if not p:
            raise HTTPException(404, "Proyecto no encontrado.")
        return p

    @app.get("/api/projects/{pid}", dependencies=auth)
    def get_project(pid: int):
        p = _project(pid)
        return {**p, "config": proj.load_config(p["path"]), "has_tests": router.project_has_tests(p["path"])}

    @app.post("/api/projects/{pid}/explain", dependencies=auth)
    def explain(pid: int, body: ExplainIn):
        p = _project(pid)
        cfg = proj.load_config(p["path"])
        d = router.classify(body.task, has_tests=router.project_has_tests(p["path"]) or not cfg.get("test_command"))
        models = {}
        for a in dict.fromkeys(x for x in d.steps if x != "pruebas"):
            c = policy.choose(a, d.level, body.profile, body.allow_opus, len(d.code_files) if a == "developer" else 0)
            models[a] = {"model": c.model, "effort": c.effort, "notes": c.notes}
        pf = orchestrator.preflight(p["path"], body.task, d)
        return {"mode": d.mode, "steps": d.steps, "level": d.level, "daw_mode": d.daw_mode, "files": d.files,
                "reasons": d.reasons, "models": models, "preflight": {"ok": pf.ok, "messages": pf.messages}}

    @app.post("/api/projects/{pid}/tasks", dependencies=auth, status_code=202)
    def add_task(pid: int, body: TaskIn):
        p = _project(pid)
        if app.state.tm.busy():
            raise HTTPException(409, "Ya hay una tarea en marcha. Espera a que termine o cancélala.")
        options = body.model_dump()
        tid = app.state.db.add_task(pid, body.task, options)
        app.state.tm.submit(p, tid, options)
        return app.state.db.task(tid)

    @app.get("/api/projects/{pid}/tasks", dependencies=auth)
    def list_tasks(pid: int):
        _project(pid)
        return app.state.db.tasks(pid)

    @app.get("/api/tasks", dependencies=auth)
    def all_tasks():
        return app.state.db.tasks()

    @app.get("/api/tasks/{tid}", dependencies=auth)
    def get_task(tid: int):
        t = app.state.db.task(tid)
        if not t:
            raise HTTPException(404, "Tarea no encontrada.")
        return {**t, "events": app.state.db.events(tid)}

    @app.post("/api/tasks/{tid}/cancel", dependencies=auth)
    def cancel(tid: int):
        if not app.state.tm.cancel(tid):
            raise HTTPException(409, "La tarea no está en marcha.")
        return {"cancelling": True}

    # --- archivos y versiones (fase 9). Escribir está bloqueado mientras trabaja un agente.
    def _idle():
        if app.state.tm.busy():
            raise HTTPException(409, "Hay una tarea en marcha: espera a que termine para cambiar archivos.")

    @app.get("/api/projects/{pid}/fs", dependencies=auth)
    def fs_list(pid: int, path: str = ""):
        return files.list_dir(_project(pid)["path"], path)

    @app.get("/api/projects/{pid}/fs/file", dependencies=auth)
    def fs_read(pid: int, path: str, ref: Optional[str] = None):
        return files.read_file(_project(pid)["path"], path, ref)

    @app.put("/api/projects/{pid}/fs/file", dependencies=auth)
    def fs_write(pid: int, body: FileIn):
        root = _project(pid)["path"]
        _idle()
        r = files.write_file(root, body.path, body.content, base_sha=body.base_sha)
        db.add_audit("archivo_modificado", r["path"], pid)
        return r

    @app.post("/api/projects/{pid}/fs/file", dependencies=auth, status_code=201)
    def fs_create(pid: int, body: FileIn):
        root = _project(pid)["path"]
        _idle()
        r = files.write_file(root, body.path, body.content, create=True)
        db.add_audit("archivo_creado", r["path"], pid)
        return r

    @app.post("/api/projects/{pid}/fs/dir", dependencies=auth, status_code=201)
    def fs_mkdir(pid: int, body: DirIn):
        root = _project(pid)["path"]
        _idle()
        r = files.make_dir(root, body.path)
        db.add_audit("carpeta_creada", r["path"], pid)
        return r

    @app.get("/api/projects/{pid}/git", dependencies=auth)
    def git_info(pid: int):
        return files.git_info(_project(pid)["path"])

    @app.get("/api/projects/{pid}/git/diff", dependencies=auth)
    def git_diff(pid: int, path: Optional[str] = None, base: str = "HEAD"):
        return files.diff(_project(pid)["path"], base=base, path=path)

    @app.get("/api/projects/{pid}/git/log", dependencies=auth)
    def git_log(pid: int, path: Optional[str] = None):
        return files.git_log(_project(pid)["path"], path=path)

    @app.post("/api/projects/{pid}/git/commit", dependencies=auth, status_code=201)
    def git_commit(pid: int, body: CommitIn):
        root = _project(pid)["path"]
        _idle()
        c = files.commit(root, body.message)
        db.add_audit("version_guardada", f"{c['short']} {c['message']}", pid)
        return c

    @app.get("/api/tasks/{tid}/diff", dependencies=auth)
    def task_diff(tid: int):
        t = app.state.db.task(tid)
        if not t:
            raise HTTPException(404, "Tarea no encontrada.")
        v = (t.get("result") or {}).get("versions") or {}
        if not v.get("before") or not v.get("after"):
            raise HTTPException(404, "Esta tarea no guardó versiones (el proyecto no tenía git cuando se lanzó).")
        root = _project(t["project_id"])["path"]
        try:
            return files.diff(root, base=v["before"], target=v["after"])
        except files.WorkspaceError:
            raise HTTPException(410, "Las versiones de esta tarea ya no están disponibles en git.") from None

    # --- prácticas DAW (fase 10)
    def _practice(prid):
        pr = app.state.db.practice(prid)
        if not pr:
            raise HTTPException(404, "Práctica no encontrada.")
        return pr

    def _launch_practice(pr, action, section=None, profile=None, allow_opus=False):
        p = _project(pr["project_id"])
        if app.state.tm.busy():
            raise HTTPException(409, "Ya hay una tarea en marcha. Espera a que termine o cancélala.")
        names = {"analizar": "Analizar el enunciado", "pista": f"Pista del apartado {section}",
                 "revisar": f"Revisar mi código{f' (apartado {section})' if section else ''}",
                 "resolver": f"Resolver el apartado {section}", "completa": "Resolver la práctica completa",
                 "explicar": "Explicar el resultado", "probar": "Ejecutar las pruebas (0 tokens)"}
        options = {"practice": pr["id"], "action": action, "section": section, "profile": profile,
                   "allow_opus": allow_opus}
        if action == "analizar":
            app.state.db.update_practice(pr["id"], status="analizando")
        tid = app.state.db.add_task(p["id"], f"[Práctica: {pr['title']}] {names[action]}", options)
        app.state.tm.submit(p, tid, options)
        return app.state.db.task(tid)

    @app.get("/api/projects/{pid}/practices", dependencies=auth)
    def list_practices(pid: int):
        _project(pid)
        return [daw.view(x) for x in app.state.db.practices(pid)]

    @app.post("/api/projects/{pid}/practices", dependencies=auth, status_code=201)
    def add_practice(pid: int, body: PracticeIn):
        p = _project(pid)
        if app.state.tm.busy():
            raise HTTPException(409, "Ya hay una tarea en marcha. Espera a que termine o cancélala.")
        data = None
        if body.file_b64:
            if not body.file_name:
                raise HTTPException(400, "Falta el nombre del archivo.")
            try:
                data = base64.b64decode(body.file_b64, validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(400, "Archivo mal codificado.") from None
            daw.statement_text(body.file_name, data)  # valida tipo y tamaño antes de guardar nada
        elif not (body.text or "").strip():
            raise HTTPException(400, "Pega el enunciado o sube un archivo.")
        title = (body.title or "").strip() or (Path(body.file_name).stem if body.file_name else "Práctica")
        taken = {x["slug"] for x in app.state.db.practices(pid)}
        slug = daw.unique_slug(p["path"], title, taken)
        source = daw.save_statement(p["path"], slug, text=body.text, name=body.file_name, data=data)
        prid = app.state.db.add_practice(pid, title, slug, body.mode, source)
        task = _launch_practice(app.state.db.practice(prid), "analizar", profile=body.profile)
        return {"practice": daw.view(app.state.db.practice(prid)), "task": task}

    @app.get("/api/practices/{prid}", dependencies=auth)
    def get_practice(prid: int):
        return daw.view(_practice(prid))

    @app.patch("/api/practices/{prid}", dependencies=auth)
    def patch_practice(prid: int, body: PracticePatch):
        _practice(prid)
        fields = {}
        if body.mode:
            fields["mode"] = body.mode
        if body.test_command is not None:
            fields["test_command"] = daw.check_test_command(body.test_command)
            fields["tests_allowed"] = 0   # un comando nuevo hay que volver a aprobarlo
        if body.tests_allowed is not None:
            cmd = fields.get("test_command", _practice(prid)["test_command"])
            if body.tests_allowed and not cmd:
                raise HTTPException(400, "Primero escribe el comando de pruebas.")
            fields["tests_allowed"] = int(body.tests_allowed)
        if fields:
            app.state.db.update_practice(prid, **fields)
            pr = _practice(prid)
            if "tests_allowed" in fields:
                db.add_audit("pruebas_permitidas" if fields["tests_allowed"] else "pruebas_sin_permiso",
                             f"{pr['title']}: {pr['test_command']}", pr["project_id"])
        return daw.view(_practice(prid))

    @app.post("/api/practices/{prid}/run", dependencies=auth, status_code=202)
    def run_practice(prid: int, body: PracticeRun):
        pr = _practice(prid)
        if body.action != "analizar" and not pr.get("plan"):
            raise HTTPException(409, "Primero hay que analizar el enunciado.")
        if body.action in ("pista", "resolver") and not body.section:
            raise HTTPException(400, "Indica el apartado.")
        allowed = {"aprendizaje": {"analizar", "pista", "revisar", "probar"},
                   "practica": {"analizar", "pista", "revisar", "resolver", "explicar", "probar"},
                   "desarrollo": {"analizar", "completa", "explicar", "revisar", "probar"}}[pr["mode"]]
        if body.action == "probar" and not (pr["tests_allowed"] and pr["test_command"]):
            raise HTTPException(400, "Primero permite el comando de pruebas.")
        if body.action not in allowed:
            raise HTTPException(400, f"En modo {pr['mode']} no se puede «{body.action}».")
        if body.section and pr.get("plan") and body.section not in {s["id"] for s in pr["plan"]["sections"]}:
            raise HTTPException(404, "Ese apartado no existe.")
        return _launch_practice(pr, body.action, body.section, body.profile, body.allow_opus)

    @app.delete("/api/practices/{prid}", dependencies=auth)
    def remove_practice(prid: int):
        """Quita la práctica de la lista. Sus archivos en practicas/ se quedan."""
        pr = _practice(prid)
        if app.state.tm.busy():
            raise HTTPException(409, "Hay una tarea en marcha.")
        app.state.db.remove_practice(prid)
        return {"removed": prid, "folder": f"practicas/{pr['slug']}", "files_deleted": False}

    # --- terminal (fase 11)
    @app.get("/api/projects/{pid}/terminal", dependencies=auth)
    def terminal_info(pid: int):
        p = _project(pid)
        return {"targets": run_targets(p["path"]), "running": app.state.term.running(pid),
                "history": app.state.db.commands(pid)}

    @app.post("/api/projects/{pid}/terminal", dependencies=auth, status_code=202)
    def terminal_run(pid: int, body: CommandIn):
        p = _project(pid)
        return app.state.term.start(p, body.command, body.cwd, body.stdin, body.background, body.timeout, body.confirm)

    @app.get("/api/terminal/{rid}", dependencies=auth)
    def terminal_get(rid: int):
        r = app.state.db.command(rid)
        if not r:
            raise HTTPException(404, "Comando no encontrado.")
        live = app.state.term.output(rid)
        if live is not None:
            r["output"] = live
        return r

    @app.post("/api/terminal/{rid}/stop", dependencies=auth)
    def terminal_stop(rid: int):
        if not app.state.term.stop(rid):
            raise HTTPException(404, "Ese comando ya no está en marcha.")
        return {"stopping": rid}

    @app.get("/api/usage", dependencies=auth)
    def usage():
        return usage_summary(app.state.db)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        if not await security.check_ws(websocket):
            return
        await websocket.accept()
        q = app.state.tm.subscribe()
        try:
            await websocket.send_json({"type": "hello", "busy": app.state.tm.busy()})
            while True:
                msg = await q.get()
                await websocket.send_json(msg)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            app.state.tm.unsubscribe(q)

    if FRONTEND.is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(FRONTEND / "index.html")

        @app.get("/favicon.svg")
        def favicon():
            return FileResponse(FRONTEND / "favicon.svg")

    return app
