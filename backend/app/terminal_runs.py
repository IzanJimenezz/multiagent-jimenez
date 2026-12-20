"""Procesos de la terminal: permisos, ejecución sin shell, salida en directo y registro."""
import hashlib
import secrets
import subprocess
import sys
import threading
import time

from cmm import project as proj, terminal as term

MAX_OUTPUT = 200_000      # caracteres guardados por comando (se conserva el final)
MAX_BACKGROUND = 3
CONFIRM_TTL = 120         # segundos para confirmar un comando


def _decode(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")


kill_tree = term.kill_tree


class NeedsConfirmation(Exception):
    def __init__(self, data):
        super().__init__("Hace falta tu permiso")
        self.data = data


class TerminalManager:
    def __init__(self, db, publish, agent_busy, audit=None):
        self.db = db
        self.audit = audit or (lambda *a, **k: None)
        self.publish = publish
        self.agent_busy = agent_busy
        self.lock = threading.Lock()
        self.live = {}       # run_id -> {"proc", "chunks", "background", "stop"}
        self.pending = {}    # token -> (huella del comando, caducidad)

    # --- permisos
    @staticmethod
    def _fingerprint(pid, cwd, command, stdin, background):
        raw = "\0".join([str(pid), cwd, command, stdin or "", "1" if background else "0"])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _ask(self, pid, cwd, command, stdin, background, category, reasons):
        now = time.time()
        with self.lock:
            for t in [t for t, (_, exp) in self.pending.items() if exp < now]:
                self.pending.pop(t, None)
            token = secrets.token_urlsafe(18)
            self.pending[token] = (self._fingerprint(pid, cwd, command, stdin, background), now + CONFIRM_TTL)
        raise NeedsConfirmation({"needs_confirmation": True, "category": category, "reasons": reasons,
                                 "command": command, "cwd": cwd, "background": background, "token": token,
                                 "expires_in": CONFIRM_TTL})

    def _consume(self, token, pid, cwd, command, stdin, background):
        with self.lock:
            item = self.pending.pop(token or "", None)
        return bool(item) and item[1] >= time.time() and \
            item[0] == self._fingerprint(pid, cwd, command, stdin, background)

    # --- ejecutar
    def running(self, pid=None):
        with self.lock:
            ids = list(self.live)
        out = [self.db.command(i) for i in ids]
        return [r for r in out if r and (pid is None or r["project_id"] == pid)]

    def start(self, project, command, cwd="", stdin=None, background=False, timeout=120, confirm=None):
        root = project["path"]
        argv = term.split(command)
        root_p, cwd_p = term.resolve_cwd(root, cwd)
        cwd_rel = cwd_p.relative_to(root_p).as_posix() if cwd_p != root_p else ""
        category, reasons = term.classify(root_p, argv, cwd_p)
        if category == "bloqueado":
            self.audit("comando_bloqueado", f"{command} ({'; '.join(reasons)})", project["id"])
            raise term.TerminalError("Bloqueado: " + "; ".join(reasons) + ".")
        confirmed = False
        if category in ("dependencias", "peligroso"):
            if self.agent_busy():
                raise term.TerminalError("Hay una tarea de agentes en marcha: espera a que termine para este comando.")
            if not self._consume(confirm, project["id"], cwd_rel, command, stdin, background):
                self.audit("permiso_pedido", f"[{category}] {command}", project["id"])
                self._ask(project["id"], cwd_rel, command, stdin, background, category, reasons)
            self.audit("permiso_concedido", f"[{category}] {command}", project["id"])
            confirmed = True
        with self.lock:
            bg = sum(1 for v in self.live.values() if v["background"])
            fg = sum(1 for v in self.live.values() if not v["background"])
        if background and bg >= MAX_BACKGROUND:
            raise term.TerminalError(f"Ya hay {MAX_BACKGROUND} procesos en segundo plano: para alguno antes.")
        if not background and fg:
            raise term.TerminalError("Ya hay un comando en marcha: espera o páralo.")
        folder = term.dep_folder(argv)
        argv, notes = term.prepare(root_p, argv, cwd_p)
        if folder and term.ensure_ignored(root_p, folder):
            notes.append(f"añadido {folder}/ a .gitignore")
        rid = self.db.add_command(project["id"], command, cwd_rel, category, reasons, confirmed, background, notes)
        flags = {}
        if sys.platform == "win32":
            flags["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            flags["start_new_session"] = True
        try:
            proc = subprocess.Popen(argv, cwd=cwd_p, env=term.clean_env(root_p),
                                    stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **flags)
        except OSError as exc:
            self.db.finish_command(rid, "error", None, f"No se pudo ejecutar: {exc}", [], None)
            raise term.TerminalError(f"No se pudo ejecutar: {exc}") from None
        info = {"proc": proc, "chunks": [], "size": 0, "background": background, "stop": None, "url": None}
        with self.lock:
            self.live[rid] = info
        self.publish({"type": "term_start", "run": self.db.command(rid)})
        threading.Thread(target=self._work, args=(rid, info, stdin, timeout, root_p, cwd_p), daemon=True).start()
        return self.db.command(rid)

    def _work(self, rid, info, stdin, timeout, root, cwd):
        proc = info["proc"]
        if stdin:
            try:
                proc.stdin.write(stdin.replace("\r\n", "\n").encode("utf-8") + (b"" if stdin.endswith("\n") else b"\n"))
                proc.stdin.close()
            except OSError:
                pass
        pending, last = [], time.time()

        def flush():
            nonlocal pending, last
            if pending:
                self.publish({"type": "term_out", "id": rid, "text": "".join(pending)})
                pending, last = [], time.time()

        def watchdog():
            if not info["background"] and proc.poll() is None:
                info["stop"] = "tiempo_agotado"
                kill_tree(proc)

        timer = None if info["background"] else threading.Timer(timeout, watchdog)
        if timer:
            timer.daemon = True
            timer.start()
        for raw in iter(proc.stdout.readline, b""):
            text = _decode(raw)
            info["chunks"].append(text)
            info["size"] += len(text)
            while info["size"] > MAX_OUTPUT and len(info["chunks"]) > 1:
                info["size"] -= len(info["chunks"].pop(0))
            pending.append(text)
            if info["background"] and not info["url"]:
                url = term.find_url(text)
                if url:
                    info["url"] = url
                    self.db.set_command_url(rid, url)
                    flush()
                    self.publish({"type": "term_url", "id": rid, "url": url})
            if time.time() - last > 0.15 or len(pending) > 80:
                flush()
        code = proc.wait()
        proc.stdout.close()
        if timer:
            timer.cancel()
        flush()
        output = "".join(info["chunks"])
        status = info["stop"] or ("ok" if code == 0 else "error")
        errors = term.find_errors(root, cwd, output) if status != "ok" or "Traceback" in output else []
        if status == "tiempo_agotado":
            output += "\n[La app paró el comando: superó el tiempo máximo. Para servidores usa «en segundo plano».]"
        self.db.finish_command(rid, status, code, output, errors, info["url"])
        with self.lock:
            self.live.pop(rid, None)
        self.publish({"type": "term_end", "run": self.db.command(rid)})

    def output(self, rid):
        with self.lock:
            info = self.live.get(rid)
        return "".join(info["chunks"]) if info else None

    def stop(self, rid):
        with self.lock:
            info = self.live.get(rid)
        if not info:
            return False
        info["stop"] = "detenido"
        kill_tree(info["proc"])
        return True

    def shutdown(self):
        with self.lock:
            items = list(self.live.values())
        for info in items:
            info["stop"] = "detenido"
            kill_tree(info["proc"])


def run_targets(root):
    return term.targets(root, proj.load_config(root))
