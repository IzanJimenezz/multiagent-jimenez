"""SQLite local (~/.cmm/cmm.db). Nunca guarda credenciales de Claude."""
import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL UNIQUE, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
  task TEXT NOT NULL, mode TEXT, status TEXT NOT NULL, options TEXT, decision TEXT, result TEXT,
  usage TEXT, created REAL NOT NULL, finished REAL
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id),
  t REAL NOT NULL, agent TEXT, kind TEXT, detail TEXT
);
CREATE TABLE IF NOT EXISTS practices (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
  title TEXT NOT NULL, slug TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
  source TEXT, plan TEXT, test_command TEXT, tests_allowed INTEGER NOT NULL DEFAULT 0,
  created REAL NOT NULL, updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS commands (
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id),
  command TEXT NOT NULL, cwd TEXT NOT NULL, category TEXT NOT NULL, reasons TEXT, confirmed INTEGER NOT NULL,
  background INTEGER NOT NULL, status TEXT NOT NULL, exit_code INTEGER, output TEXT, errors TEXT, url TEXT,
  notes TEXT, started REAL NOT NULL, finished REAL
);
CREATE INDEX IF NOT EXISTS commands_project ON commands(project_id);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY, t REAL NOT NULL, kind TEXT NOT NULL, detail TEXT, project_id INTEGER
);
CREATE INDEX IF NOT EXISTS events_task ON events(task_id);
CREATE INDEX IF NOT EXISTS tasks_project ON tasks(project_id);
"""
JSON_COLS = ("options", "decision", "result", "usage", "plan", "reasons", "errors", "notes")


class DB:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.executescript(SCHEMA)
            # Tareas que quedaron a medias si la app se cerró
            self.conn.execute("UPDATE tasks SET status='interrumpida' WHERE status IN ('en_cola','ejecutando')")
            self.conn.execute("UPDATE practices SET status='sin_analizar' WHERE status='analizando'")
            self.conn.execute("UPDATE commands SET status='interrumpido' WHERE status='ejecutando'")
            self.conn.commit()

    def close(self):
        with self.lock:
            self.conn.close()

    def _row(self, row):
        if row is None:
            return None
        d = dict(row)
        for c in JSON_COLS:
            if c in d and d[c]:
                d[c] = json.loads(d[c])
        return d

    def q(self, sql, args=(), one=False):
        with self.lock:
            rows = self.conn.execute(sql, args).fetchall()
        rows = [self._row(r) for r in rows]
        return (rows[0] if rows else None) if one else rows

    def x(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    # --- proyectos
    def add_project(self, name, path):
        return self.x("INSERT INTO projects(name, path, created) VALUES (?,?,?)", (name, path, time.time()))

    def projects(self):
        return self.q("SELECT * FROM projects ORDER BY created DESC")

    def project(self, pid):
        return self.q("SELECT * FROM projects WHERE id=?", (pid,), one=True)

    def remove_project(self, pid):
        with self.lock:
            self.conn.execute("DELETE FROM events WHERE task_id IN (SELECT id FROM tasks WHERE project_id=?)", (pid,))
            self.conn.execute("DELETE FROM tasks WHERE project_id=?", (pid,))
            self.conn.execute("DELETE FROM practices WHERE project_id=?", (pid,))
            self.conn.execute("DELETE FROM commands WHERE project_id=?", (pid,))
            self.conn.execute("DELETE FROM projects WHERE id=?", (pid,))
            self.conn.commit()

    # --- tareas
    def add_task(self, pid, task, options):
        return self.x("INSERT INTO tasks(project_id, task, status, options, created) VALUES (?,?,?,?,?)",
                      (pid, task, "en_cola", json.dumps(options), time.time()))

    def update_task(self, tid, **fields):
        cols, vals = [], []
        for k, v in fields.items():
            cols.append(f"{k}=?")
            vals.append(json.dumps(v, ensure_ascii=False) if k in JSON_COLS else v)
        self.x(f"UPDATE tasks SET {', '.join(cols)} WHERE id=?", (*vals, tid))

    def task(self, tid):
        return self.q("SELECT * FROM tasks WHERE id=?", (tid,), one=True)

    def tasks(self, pid=None, limit=50):
        if pid is None:
            return self.q("SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,))
        return self.q("SELECT * FROM tasks WHERE project_id=? ORDER BY id DESC LIMIT ?", (pid, limit))

    # --- eventos
    def add_event(self, tid, agent, kind, detail):
        self.x("INSERT INTO events(task_id, t, agent, kind, detail) VALUES (?,?,?,?,?)",
               (tid, time.time(), agent, kind, detail))

    def events(self, tid):
        return self.q("SELECT t, agent, kind, detail FROM events WHERE task_id=? ORDER BY id", (tid,))

    # --- prácticas DAW
    def add_practice(self, pid, title, slug, mode, source):
        now = time.time()
        return self.x("INSERT INTO practices(project_id, title, slug, mode, status, source, created, updated) "
                      "VALUES (?,?,?,?,?,?,?,?)", (pid, title, slug, mode, "sin_analizar", source, now, now))

    def practice(self, prid):
        return self.q("SELECT * FROM practices WHERE id=?", (prid,), one=True)

    def practices(self, pid):
        return self.q("SELECT * FROM practices WHERE project_id=? ORDER BY id DESC", (pid,))

    def update_practice(self, prid, **fields):
        fields["updated"] = time.time()
        cols, vals = [], []
        for k, v in fields.items():
            cols.append(f"{k}=?")
            vals.append(json.dumps(v, ensure_ascii=False) if k in JSON_COLS else v)
        self.x(f"UPDATE practices SET {', '.join(cols)} WHERE id=?", (*vals, prid))

    def remove_practice(self, prid):
        self.x("DELETE FROM practices WHERE id=?", (prid,))

    # --- terminal: registro de actividad
    def add_command(self, pid, command, cwd, category, reasons, confirmed, background, notes):
        return self.x("INSERT INTO commands(project_id, command, cwd, category, reasons, confirmed, background, status, "
                      "notes, started) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (pid, command, cwd, category, json.dumps(reasons, ensure_ascii=False), int(confirmed),
                       int(background), "ejecutando", json.dumps(notes, ensure_ascii=False), time.time()))

    def finish_command(self, rid, status, code, output, errors, url):
        self.x("UPDATE commands SET status=?, exit_code=?, output=?, errors=?, url=COALESCE(?, url), finished=? "
               "WHERE id=?", (status, code, output, json.dumps(errors, ensure_ascii=False), url, time.time(), rid))

    def set_command_url(self, rid, url):
        self.x("UPDATE commands SET url=? WHERE id=?", (url, rid))

    def command(self, rid):
        return self.q("SELECT * FROM commands WHERE id=?", (rid,), one=True)

    def commands(self, pid, limit=30):
        rows = self.q("SELECT * FROM commands WHERE project_id=? ORDER BY id DESC LIMIT ?", (pid, limit))
        for r in rows:
            if r.get("output") and len(r["output"]) > 6000:
                r["output"] = "[...]\n" + r["output"][-6000:]
        return rows

    # --- registro de actividad (seguridad): qué se hizo, cuándo y en qué proyecto. Sin secretos.
    def add_audit(self, kind, detail="", project_id=None):
        self.x("INSERT INTO audit(t, kind, detail, project_id) VALUES (?,?,?,?)",
               (time.time(), kind, str(detail)[:500], project_id))
        self.x("DELETE FROM audit WHERE id <= (SELECT MAX(id) FROM audit) - 5000")

    def audit(self, limit=200, project_id=None):
        if project_id:
            return self.q("SELECT * FROM audit WHERE project_id=? OR project_id IS NULL ORDER BY id DESC LIMIT ?",
                          (project_id, limit))
        return self.q("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
