"""Status line: guarda los datos de sesión (incluido el % real de cuota) para la app.

Escribe .claude/logs/statusline.json y muestra una línea corta en la terminal.
"""
import json
import os
import sys


def main():
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except ValueError:
        print("CMM")
        return 0
    root = (data.get("workspace") or {}).get("project_dir") or data.get("cwd") or os.getcwd()
    try:
        logdir = os.path.join(root, ".claude", "logs")
        os.makedirs(logdir, exist_ok=True)
        with open(os.path.join(logdir, "statusline.json"), "w", encoding="utf-8") as f:
            f.write(raw)
    except OSError:
        pass
    try:  # copia por cuenta para los frenos de cuota de la app (~/.cmm)
        home = os.environ.get("CMM_HOME") or os.path.join(os.path.expanduser("~"), ".cmm")
        os.makedirs(home, exist_ok=True)
        with open(os.path.join(home, "statusline.json"), "w", encoding="utf-8") as f:
            f.write(raw)
    except OSError:
        pass
    model = (data.get("model") or {}).get("display_name", "?")
    rl = data.get("rate_limits") or {}
    five = (rl.get("five_hour") or {}).get("used_percentage")
    week = (rl.get("seven_day") or {}).get("used_percentage")
    parts = [model]
    if five is not None:
        parts.append(f"5h {five}%")
    if week is not None:
        parts.append(f"7d {week}%")
    print(" | ".join(parts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
