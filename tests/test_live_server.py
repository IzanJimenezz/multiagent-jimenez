"""Prueba con el servidor real (Uvicorn) y un cliente WebSocket real (0 tokens).

Detecta lo que el cliente de pruebas de FastAPI no ve: que Uvicorn tenga soporte de
WebSocket instalado y que los avisos en directo lleguen al navegador.
"""
import asyncio
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

try:
    import uvicorn
    import websockets
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from cmm import budget, runner  # noqa: E402


def fake_run(root, agent, prompt, model=None, effort=None, on_step=None, events_url=None):
    if on_step:
        on_step(runner.Step(time.time(), agent, "start", "claude-haiku"))
    time.sleep(0.2)
    r = runner.RunResult(agent=agent, ok=True, usage={"claude-haiku": {"context": 100, "output": 10}})
    r.text, r.contract = "Respuesta en directo", {"status": "ok", "summary": "ok"}
    return r


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(HAVE, "uvicorn o websockets no instalados")
class TestServidorReal(unittest.TestCase):
    def test_websocket_en_directo_con_uvicorn(self):
        from app.main import create_app
        old_home, old_run = budget.HOME, runner.run
        budget.HOME = Path(tempfile.mkdtemp(prefix="cmm-live-"))
        runner.run = fake_run
        port = free_port()
        app = create_app(port=port, db_path=budget.HOME / "t.db")
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
        th = threading.Thread(target=server.run, daemon=True)
        th.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            base, tok = f"http://127.0.0.1:{port}", app.state.token
            hdr = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}

            def post(path, body):
                req = urllib.request.Request(base + path, json.dumps(body).encode(), hdr, method="POST")
                return json.loads(urllib.request.urlopen(req).read())

            proj_dir = tempfile.mkdtemp(prefix="cmm-live-proj-")
            pid = post("/api/projects", {"path": proj_dir})["id"]

            async def flow():
                url = f"ws://127.0.0.1:{port}/ws?token={tok}"
                async with websockets.connect(url, origin=base) as ws:
                    self.assertEqual(json.loads(await ws.recv())["type"], "hello")
                    await asyncio.to_thread(post, f"/api/projects/{pid}/tasks", {"task": "Explica qué es PDO"})
                    seen = []
                    while True:
                        msg = json.loads(await asyncio.wait_for(ws.recv(), 10))
                        seen.append(msg["type"])
                        if msg["type"] == "task" and msg["task"]["status"] == "ok":
                            return seen, msg["task"]["result"]["text"]

            seen, text = asyncio.run(flow())
            self.assertIn("step", seen)
            self.assertEqual(text, "Respuesta en directo")
        finally:
            server.should_exit = True
            th.join(5)
            app.state.db.close()
            budget.HOME, runner.run = old_home, old_run


if __name__ == "__main__":
    unittest.main()
