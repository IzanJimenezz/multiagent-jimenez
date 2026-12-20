"""Registra eventos de agentes para el monitor de la app (0 tokens).

Escribe una línea JSON en .claude/logs/events.jsonl. Si CMM_EVENTS_URL está
definida (lo hará el backend), además la envía por HTTP a localhost.
Nunca bloquea: siempre sale con código 0.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    event = {
        "t": datetime.now().isoformat(timespec="seconds"),
        "event": data.get("hook_event_name"),
        "agent_type": data.get("agent_type") or "main",
        "agent_id": data.get("agent_id"),
        "session_id": data.get("session_id"),
        "tool": data.get("tool_name"),
    }
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    try:
        logdir = os.path.join(root, ".claude", "logs")
        os.makedirs(logdir, exist_ok=True)
        with open(os.path.join(logdir, "events.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    except OSError:
        pass
    url = os.environ.get("CMM_EVENTS_URL", "")
    if url.startswith("http://127.0.0.1") or url.startswith("http://localhost"):
        try:
            req = urllib.request.Request(url, json.dumps(event).encode(), {"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=1)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
