# Claude Multiagent Manager

**Seven AI agents specialised in programming and vocational web-development coursework (DAW), coordinated from a local interface and powered only by a Claude Pro subscription.** No API keys, no paid services, and quota usage as the top priority.

[Versión en español](README.md) · MIT licence · Author: [Izan Jiménez Ruiz](https://github.com/IzanJimenezz)

> The app's interface and messages are in Spanish.

![Dashboard: the seven agents with their model and status, the 5-hour quota and the latest tasks](docs/capturas/panel.png)

## What it does

You write what you need ("add validation to the login form and review it") and the app decides, **before spending a single token**, which agent does it, with which model and in what order. It then runs Claude Code with your session, runs the tests itself, shows you what each agent changed and logs everything.

- **7 agents** with short instructions and their own limits: developer, architect, code-reviewer, tester, tutor, security-auditor and manager.
- **Model chosen per task**: Haiku by default, Sonnet only when needed, Opus never unless switched on by hand.
- **Coursework mode**: paste or upload an assignment and it becomes requirements, required knowledge and sections, in three modes (learning, step-by-step and full development).
- **Project tools**: file explorer and editor, changes and versions with git, and a permission-aware terminal.
- **Local security**: listens only on `127.0.0.1`, asks before anything dangerous and keeps an activity log.

## Why it uses so little quota

A typical multi-agent setup multiplies model calls: every agent re-reads files and every step reloads context. Measured with Claude Code 2.1.348:

| Approach | Context |
| --- | --- |
| `claude -p` with the default prompt, minimal task | ~27,000 tokens per call |
| Own agent with short instructions (the app's 7) | ~4,300 to 6,600 per call |
| Subagent with a short prompt | ~2,100 |
| 3-step task coordinated by an AI manager | ~139,000 in total |
| **The same task chained by the app** | **~55,000 in total (−60%)** |

So the app:

- routes with rules, not AI;
- passes code and diffs inside the message so no agent has to read files;
- runs tests without the model;
- reuses the result when you repeat a task with nothing changed;
- brakes on your real quota: Haiku only at 50%, asks to confirm at 75% and stops at 90%.

## Screenshots

| | |
| --- | --- |
| ![Tasks: route and models before launching, no tokens spent](docs/capturas/tareas_ruta.png) | ![A running task with its live route](docs/capturas/tareas_en_marcha.png) |
| ![Coursework: nine-step journey, requirements, knowledge by module and sections](docs/capturas/practicas.png) | ![Terminal: error linked to its line and a background server](docs/capturas/terminal.png) |
| ![Files: changes and versions with git](docs/capturas/archivos.png) | ![Usage by day, model and agent](docs/capturas/consumo.png) |

The screenshots use demo mode (`?demo`), with sample data based on the project's real test runs.

## Getting started

**You need** Windows 10 or 11 and a Claude Pro subscription (or higher). The first step installs everything else.

1. **Get the code**: `git clone https://github.com/IzanJimenezz/claude-multiagent-manager.git` or download the ZIP.
2. **Install the tools**: run `scripts\instalar_windows.bat`. It uses winget to install whatever is missing (Git, Python 3.12, Node.js LTS, PHP 8.3), installs Claude Code with the official installer and opens it so you can sign in. Skip it if you already have everything. Read it before running it: it installs software.
3. **Start the app**: run `scripts\iniciar.bat`. The first time it asks before creating `backend\.venv` (FastAPI, Uvicorn, websockets) and before building the interface (React, Vite, Tailwind in `frontend\node_modules`). Your browser then opens `http://127.0.0.1:8000` with a single-use link.
4. **Add a project** under *Proyectos*: a folder inside your Desktop, such as `practica-login`. The app copies the agents (`.claude/`), `CLAUDE.md` and `cmm.json` into it and initialises git.

To check everything works without using quota, run `scripts\pruebas.bat` (126 automated tests). To see the interface without the backend: `cd frontend`, `npm install`, `npm run dev`, then open `http://127.0.0.1:5173/?demo`.

## Sections

| Section | Purpose |
| --- | --- |
| **Panel** | Agents as channels with their model and a light that turns on while they work; your 5-hour quota with the brake marks. |
| **Tareas** (Tasks) | Write the task, see the route and models before launching, then follow the result: summary, findings with file and line, tests, escalations and what changed in each file. |
| **Prácticas** (Coursework) | The assignment (text, .docx, .pdf…) becomes requirements, knowledge grouped by course module, and sections. *Learning*: hints and reviews of your own code, never the solution. *Step-by-step*: section by section with explanations. *Development*: full solution with tests, review and a README. |
| **Archivos** (Files) | Project tree with each file's status, editor, comparison with any version and a button to save a version (commit). |
| **Terminal** | One command at a time inside the project. Detects how to run it, keeps servers in the background, installs dependencies inside the project and links each error to its line. Anything dangerous asks first. |
| **Monitor** | What each agent is doing, live: tools, files and timings. |
| **Agentes** and **Consumo** | Agent settings; tokens by day, model and agent. |
| **Proyectos** | Project setup and the activity log (rejected access, permissions, changed files…). |

There is also a command line:

```bat
set PYTHONPATH=backend
python -m cmm run C:\path\to\project "Add validation to the login form and review it" --explicar
python -m cmm cuota
```

## How it works

The app never talks to the model directly: it runs the official `claude` program (Claude Code) with your signed-in session and uses its **native subagents**. It never uses `ANTHROPIC_API_KEY`, never reads credentials, and never uses `--bare`, which would require an API key.

Architecture and the reasoning behind each technical decision: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) (Spanish).

## Security

- Listens only on `127.0.0.1`.
- Requires a token on every request and checks `Origin` and `Host` on every route.
- The start-up link works only once.
- Sends security headers, including a strict CSP.
- Runs processes in an environment without your keys.
- Calls git without running the repository's hooks.
- Asks before anything that installs, deletes, uses the network or leaves the project.
- A hook limits what each agent can do.

Threats covered, measures and limits: [docs/SEGURIDAD.md](docs/SEGURIDAD.md) (Spanish).

## Tests

126 automated tests that never call Claude cover the router, each agent's guard, the agent chain, cache, brakes, API, coursework mode, terminal, files and git, plus attacks against the app itself. Every phase was also checked on Windows with real Claude calls: [docs/COMPROBACIONES.md](docs/COMPROBACIONES.md) (Spanish).

## Limits

- Windows only for now: the install and start scripts are PowerShell. The backend and interface are cross-platform.
- One agent task at a time: on Pro, running several in parallel only burns the quota faster.
- The terminal is not a virtual machine: your coursework code runs with your user permissions.
- The quota percentage appears only when Claude Code reports it; otherwise the app says so instead of guessing.

## Licence

[MIT](LICENSE) © 2026 Izan Jiménez Ruiz. Personal project, not affiliated with Anthropic. Claude and Claude Code are trademarks of Anthropic.
