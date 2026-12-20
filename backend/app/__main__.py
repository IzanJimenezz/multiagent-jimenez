"""Arranca la API solo en 127.0.0.1 (nunca expuesta a la red).

  python -m app [--port 8000]
"""
import argparse
import sys
import threading
import webbrowser

import uvicorn

from .main import create_app


def main():
    ap = argparse.ArgumentParser(prog="app")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-abrir", action="store_true", help="No abre el navegador")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    app = create_app(port=args.port)
    print("Claude Multiagent Manager")
    url = f"http://127.0.0.1:{args.port}/?code={app.state.login.value}"
    print(f"  Interfaz:  {url}")
    print("  El enlace sirve una vez durante 10 minutos. Para otra pestaña, usa el token de ~/.cmm/token.")
    if not args.no_abrir:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
