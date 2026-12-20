# Arquitectura y decisiones técnicas

Claude Multiagent Manager es una app local de tres piezas: una interfaz web, una API en Python y la plantilla de agentes que se copia a cada proyecto. El trabajo con IA lo hace siempre el programa oficial **Claude Code** con la sesión del usuario; la app decide qué pedirle, con qué modelo y con qué límites, y hace por su cuenta todo lo que no necesita un modelo.

## Piezas

```mermaid
flowchart LR
  UI["Interfaz<br/>React + TypeScript + Tailwind"] -- "HTTP + WebSocket<br/>token, 127.0.0.1" --> API["API local<br/>FastAPI"]
  API --> R["Enrutador y política de modelos<br/>reglas, 0 tokens"]
  R --> O["Orquestador<br/>cadena, pruebas, escalado, caché, frenos"]
  O -- "claude -p --agent X --model M" --> CC["Claude Code<br/>sesión Pro del usuario"]
  CC --> G["guard.py<br/>hook PreToolUse, 0 tokens"]
  G --> P[("Carpeta del proyecto<br/>.claude/, código, git")]
  O -- "pruebas, git, terminal<br/>sin modelo" --> P
  API --> DB[("SQLite<br/>~/.cmm/cmm.db")]
```

| Pieza | Carpeta | Qué hace |
| --- | --- | --- |
| Interfaz | `frontend/` | Nueve secciones, salida en directo por WebSocket, modo demostración (`?demo`) sin backend. |
| API | `backend/app/` | Rutas REST y WebSocket, seguridad, tareas en segundo plano, registro en SQLite, procesos de la terminal. |
| Núcleo | `backend/cmm/` | Enrutador, política de modelos, orquestador, contrato de respuesta, frenos de cuota, caché, prácticas DAW, terminal, git. También funciona como línea de comandos (`python -m cmm`). |
| Plantilla | `claude-template/` | Lo que recibe cada proyecto en `.claude/`: 7 agentes, 3 skills de DAW, `guard.py`, la línea de estado y los ajustes. |
| Configuración | `config/profiles.json` | Perfiles de modelos, límites por agente y frenos. |

## El camino de una tarea

1. **Enrutar (0 tokens).** `router.classify` lee la tarea con reglas (palabras clave, archivos mencionados, longitud) y devuelve el modo, los pasos, el nivel de dificultad (1 a 3) y los motivos. Ejemplos: «explica…» va al tutor; «añade… y revísalo» sigue la cadena developer, pruebas, code-reviewer; «audita la seguridad» va al security-auditor.
2. **Elegir modelo (0 tokens).** `policy.choose` cruza el nivel con el perfil (ahorro por defecto) y los límites de cada agente. El auditor usa Sonnet como mínimo. El developer sube a Sonnet si toca varios archivos de código. Opus solo con `allow_opus`.
3. **Comprobar antes (0 tokens).**
   - Caché: si la tarea y los archivos son los mismos que la última vez, devuelve el resultado guardado.
   - Frenos de cuota: solo Haiku al 50 %, confirmación al 75 % y parada al 90 %.
   - Tareas grandes: pide confirmación.
4. **Ejecutar.** `runner` lanza `claude -p --agent X --model M --effort E --output-format stream-json` con la lista de herramientas permitidas. Va leyendo los eventos en directo: herramientas, subagentes, uso de tokens y límites de cuota.
5. **Encadenar sin Manager.** En las tareas de varios pasos, la app pasa al tester el código nuevo y al code-reviewer el diff dentro del mensaje, así ninguno tiene que leer archivos. Entre pasos ejecuta ella misma las pruebas del proyecto.
6. **Corregir con límite.** Si las pruebas fallan, el developer tiene un intento por modelo y como mucho un salto de Haiku a Sonnet. Cada escalado queda registrado con su motivo; después la tarea se detiene.
7. **Registrar.** Antes y después de la tarea, la app guarda el estado de la carpeta con un índice temporal de git, para enseñar qué cambió cada tarea sin tocar las ramas del usuario. Además deja constancia en SQLite y en `.claude/logs/runs.jsonl`.

Cada agente termina con un **contrato JSON**: estado, resumen, archivos, si verificó algo y hallazgos con archivo y línea. La interfaz lo muestra sin tener que interpretar texto libre.

## Agentes

| Agente | Modelo base | Herramientas | Límites (guard.py) |
| --- | --- | --- | --- |
| developer | Haiku | Read, Glob, Grep, Edit, Write, Bash | Todo el proyecto salvo `.claude/`, `.env`, `cmm.json` y `CLAUDE.md`. Sin instalar ni borrar en masa. |
| architect | Haiku | Read, Glob, Grep, Write | Solo escribe en `docs/`. |
| code-reviewer | Haiku | Read, Glob, Grep, Bash | Solo lectura. Bash limitado a `git diff/status/log/show`. |
| tester | Haiku | Read, Glob, Grep, Write, Bash | Solo escribe en `tests/`. Bash limitado a comandos de pruebas. |
| tutor | Haiku | Read, Glob, Grep, Write | Solo escribe en `practicas/`. Modos de aprendizaje, práctica y desarrollo (skills). |
| security-auditor | Sonnet | Read, Glob, Grep, Bash | Solo lectura. |
| manager | Haiku | Agent (los otros seis), Read, Glob, Grep | Solo lectura. Solo coordina, en el modo «coordinado», cuando se pide. |

Todos tienen instrucciones de pocas líneas y un número máximo de turnos. Las exploraciones automáticas de Claude Code están desactivadas (`CLAUDE_CODE_DISABLE_EXPLORE_PLAN_AGENTS=1`) y `CLAUDE.md` tiene ocho reglas cortas.

## Dónde se guarda cada cosa

| Dato | Lugar |
| --- | --- |
| Token de acceso de la app | `~/.cmm/token` (fuera del repositorio) |
| Proyectos, tareas, eventos, prácticas, comandos y registro de actividad | `~/.cmm/cmm.db` (SQLite) |
| Último estado de la cuota informado por Claude Code | `~/.cmm/quota.json` |
| Configuración de agentes de un proyecto | `<proyecto>/.claude/` |
| Comando de pruebas del proyecto | `<proyecto>/cmm.json` |
| Historial de tareas del proyecto y caché | `<proyecto>/.claude/logs/` |
| Credenciales de Claude | Las gestiona Claude Code. La app nunca las lee. |

## Decisiones técnicas

**Claude Code en vez de la API de Anthropic.** El proyecto tenía que funcionar solo con una suscripción Pro, sin facturación aparte. Claude Code es la forma oficial de usar esa suscripción desde programas: `claude -p` acepta un agente, un modelo y un formato de salida en flujo. Descarté `--bare`, que exige una clave de API, y cualquier reutilización de la sesión por medios no oficiales.

**Subagentes nativos con instrucciones propias.** Cada uno de los siete agentes carga entre 4.300 y 6.600 tokens de contexto por llamada, frente a los ~27.000 del prompt estándar de Claude Code. Los agentes viven en `.claude/agents/*.md`, que es el formato de Claude Code, así que también funcionan si abres el proyecto con `claude` directamente.

**La app encadena los pasos, no un Manager con IA.** Medido en una tarea de 3 pasos: con un Manager, ~139.000 tokens, porque cada agente relee archivos y el Manager recarga su contexto en cada turno. Encadenada por la app y pasando el código y el diff en el mensaje, ~55.000 (−60 %) y en menos tiempo. El Manager queda como opción para tareas que de verdad necesitan coordinarse.

**Reglas en vez de IA para decidir.** Clasificar una tarea con un modelo cuesta una llamada entera antes de empezar. Las reglas del enrutador fallan alguna vez, pero no cuestan nada, se pueden explicar (`--explicar`) y tienen pruebas propias.

**Python y FastAPI en el backend.** El núcleo lanza procesos, lee su salida en flujo y habla con git, y eso en Python es directo. FastAPI añade validación de entradas con tipos y WebSockets sin dependencias extra. En total son tres dependencias: FastAPI, Uvicorn y websockets.

**SQLite.** Una sola persona, un solo ordenador y sin servidor que instalar. Va incluido en Python.

**React, TypeScript y Tailwind en la interfaz.** Es lo que pedía el enunciado, y además se compila a archivos estáticos que sirve la propia API: no hay que mantener un segundo servidor. Las fuentes van incluidas, sin CDN, para que la interfaz funcione sin internet y con una CSP estricta.

**WebSocket para el directo, con consulta periódica de respaldo.** Los eventos de los agentes llegan al instante. Si el WebSocket falla, la interfaz consulta cada pocos segundos, así que nunca hace falta recargar.

**Una tarea de agentes a la vez.** Con la cuota de Pro, el paralelismo no termina antes el trabajo: solo agota antes el límite de 5 horas. La terminal sí admite procesos en segundo plano, porque no gasta cuota.

**git para las versiones.** Ya está instalado en cualquier equipo de desarrollo y es lo que se usa en clase. Las versiones de antes y después de cada tarea se guardan con un índice temporal, sin crear ramas ni commits.

**La terminal sin shell.** Un comando cada vez, partido en argumentos y clasificado antes de ejecutarse. Una consola completa haría imposible saber qué se va a ejecutar realmente, y por tanto pedir permiso con sentido.

**Docker no.** El enunciado lo dejaba como opcional. Exige instalarlo y configurarlo en Windows, y para prácticas de DAW basta con aislar por carpeta, entorno limpio, límites de tiempo y permisos. Queda como mejora posible para ejecutar código de terceros.

**Windows primero.** Es el sistema del alumno que lo usa. Los scripts de instalación y arranque son de PowerShell; el backend y la interfaz no dependen del sistema y sus pruebas pasan también en Linux.

## Pruebas

`tests/` tiene 126 pruebas que no llaman a Claude. Hay un runner simulado que devuelve contratos y escribe archivos, y otras pruebas arrancan un servidor real con WebSocket y procesos de verdad. Las comprobaciones de cada fase con llamadas reales están en [COMPROBACIONES.md](COMPROBACIONES.md).
