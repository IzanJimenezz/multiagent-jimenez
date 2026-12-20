# Claude Multiagent Manager

**Siete agentes de IA especializados en programación y prácticas de DAW, coordinados desde una interfaz local y funcionando solo con una suscripción Claude Pro.** Sin claves de API, sin servicios de pago y con el consumo de cuota como prioridad.

[English version](README.en.md) · Licencia MIT · Autor: [Izan Jiménez Ruiz](https://github.com/IzanJimenezz)

![Panel: los siete agentes con su modelo y su estado, la cuota de 5 horas y las últimas tareas](docs/capturas/panel.png)

## Qué hace

Escribes lo que necesitas («añade validación al login y revísalo») y la app decide **antes de gastar un token** qué agente lo hace, con qué modelo y en qué orden. Luego lanza Claude Code con tu sesión, ejecuta las pruebas ella misma, te enseña qué cambió cada agente y deja todo registrado.

- **7 agentes** con instrucciones cortas y límites propios: developer, architect, code-reviewer, tester, tutor, security-auditor y manager.
- **Modelo según la tarea**: Haiku por defecto, Sonnet solo si hace falta, Opus nunca sin activarlo a mano.
- **Modo prácticas DAW**: pegas o subes el enunciado y lo convierte en requisitos, conocimientos y apartados, en tres modalidades (aprendizaje, práctica y desarrollo).
- **Herramientas de proyecto**: explorador y editor de archivos, cambios y versiones con git, y una terminal con permisos.
- **Seguridad local**: solo escucha en `127.0.0.1`, pide permiso antes de lo peligroso y lleva un registro de actividad.

## Por qué gasta poco

Un sistema multiagente normal multiplica las llamadas al modelo: cada agente relee archivos y cada paso recarga contexto. Estas son las medidas con Claude Code 2.1.348:

| Forma de hacerlo | Contexto |
| --- | --- |
| `claude -p` con el prompt estándar, tarea mínima | ~27.000 tokens por llamada |
| Agente propio con instrucciones cortas (los 7 de la app) | ~4.300 a 6.600 por llamada |
| Subagente con prompt corto | ~2.100 |
| Tarea de 3 pasos coordinada por un Manager con IA | ~139.000 en total |
| **La misma tarea encadenada por la app** | **~55.000 en total (−60 %)** |

Por eso la app:

- decide la ruta con reglas, sin IA;
- pasa el código y el diff en el mensaje para que nadie tenga que leer archivos;
- ejecuta las pruebas sin el modelo;
- reutiliza el resultado si repites una tarea sin cambios;
- frena según tu cuota real: solo Haiku al 50 %, pide confirmación al 75 % y se para al 90 %.

## Capturas

| | |
| --- | --- |
| ![Tareas: la ruta y los modelos antes de lanzar, sin gastar tokens](docs/capturas/tareas_ruta.png) | ![Tarea en marcha con la ruta en directo](docs/capturas/tareas_en_marcha.png) |
| ![Prácticas: recorrido de nueve pasos, requisitos, conocimientos por módulo y apartados](docs/capturas/practicas.png) | ![Terminal: error enlazado a su línea y servidor en segundo plano](docs/capturas/terminal.png) |
| ![Archivos: cambios y versiones con git](docs/capturas/archivos.png) | ![Consumo por día, modelo y agente](docs/capturas/consumo.png) |

Las capturas son del modo demostración (`?demo`), con datos de ejemplo basados en las pruebas reales del proyecto.

## Puesta en marcha

**Necesitas** Windows 10 u 11 y una suscripción Claude Pro (o superior). Lo demás lo instala el primer paso.

1. **Descarga el proyecto**: `git clone https://github.com/IzanJimenezz/claude-multiagent-manager.git` o descarga el ZIP.
2. **Instala las herramientas**: ejecuta `scripts\instalar_windows.bat`. Con winget instala lo que falte (Git, Python 3.12, Node.js LTS y PHP 8.3), instala Claude Code con el instalador oficial y lo abre para que inicies sesión con tu cuenta. Si ya tienes todo, sáltate este paso. Léelo antes de ejecutarlo: instala programas.
3. **Arranca la app**: ejecuta `scripts\iniciar.bat`. La primera vez te pide permiso para crear `backend\.venv` (FastAPI, Uvicorn y websockets) y para compilar la interfaz (React, Vite y Tailwind en `frontend\node_modules`). Después se abre el navegador en `http://127.0.0.1:8000` con un enlace de un solo uso.
4. **Añade un proyecto** en *Proyectos*: una carpeta dentro de tu Escritorio, por ejemplo `practica-login`. La app copia allí los agentes (`.claude/`), `CLAUDE.md` y `cmm.json`, e inicia git.

Para comprobar que todo funciona sin gastar cuota, ejecuta `scripts\pruebas.bat` (126 pruebas automáticas). Para ver la interfaz sin backend: `cd frontend`, `npm install`, `npm run dev` y abre `http://127.0.0.1:5173/?demo`.

## Cómo se usa

| Sección | Para qué |
| --- | --- |
| **Panel** | Los agentes como canales, con su modelo y un piloto que se enciende cuando trabajan; tu cuota de 5 horas con las marcas de los frenos. |
| **Tareas** | Escribes la tarea, ves la ruta y los modelos antes de lanzarla y sigues el resultado: resumen, hallazgos con archivo y línea, pruebas, escalados y qué cambió en cada archivo. |
| **Prácticas** | El enunciado (texto, .docx, .pdf…) se convierte en requisitos, conocimientos agrupados por módulo del ciclo y apartados. *Aprendizaje*: pistas y revisión de tu código sin darte la solución. *Práctica*: apartado a apartado con explicación. *Desarrollo*: solución completa con pruebas, revisión y README. |
| **Archivos** | Árbol del proyecto con el estado de cada archivo, editor, comparación con cualquier versión y botón para guardar una versión (commit). |
| **Terminal** | Un comando cada vez dentro del proyecto. Detecta cómo arrancarlo, deja servidores en segundo plano, instala dependencias dentro del proyecto y enlaza cada error a su línea. Lo peligroso pide permiso. |
| **Monitor** | Lo que hace cada agente en directo: herramientas, archivos y tiempos. |
| **Agentes** y **Consumo** | Configuración de cada agente; tokens por día, modelo y agente. |
| **Proyectos** | Alta de proyectos y registro de actividad (accesos rechazados, permisos, archivos cambiados…). |

También hay una línea de comandos para usarla sin interfaz:

```bat
set PYTHONPATH=backend
python -m cmm run C:\ruta\mi-proyecto "Añade validación al formulario de login y revísalo" --explicar
python -m cmm run C:\ruta\mi-proyecto "Añade validación al formulario de login y revísalo"
python -m cmm cuota
```

`--explicar` muestra la decisión sin llamar a Claude. Otras opciones: `--perfil ahorro|automatico|calidad`, `--agente developer`, `--coordinado`, `--permitir-opus`, `--confirmar` y `--sin-cache`.

## Cómo funciona por dentro

La app no habla con el modelo directamente: lanza el programa oficial `claude` (Claude Code) con tu sesión iniciada y usa sus **subagentes nativos**. No usa `ANTHROPIC_API_KEY`, no lee credenciales y no usa `--bare`, que exigiría una clave de API.

```
Interfaz (React)  ──HTTP/WebSocket──▶  API local (FastAPI, 127.0.0.1)
                                          │
                       enrutador y política de modelos (reglas, 0 tokens)
                                          │
                     claude -p --agent X --model haiku|sonnet  ──▶  tu cuenta Pro
                                          │
                 hook guard.py: qué puede hacer cada agente (0 tokens)
```

Detalle de la arquitectura y de cada decisión técnica: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## Seguridad

- Solo escucha en `127.0.0.1`.
- Pide un token en cada petición y comprueba `Origin` y `Host` en todas las rutas.
- El enlace de arranque sirve una sola vez.
- Usa cabeceras de seguridad con CSP.
- Los procesos se ejecutan con un entorno sin tus claves.
- Llama a git sin ejecutar los hooks del repositorio.
- Pide permiso para lo que instala, borra, usa la red o sale del proyecto.
- Un hook limita lo que puede hacer cada agente.

Amenazas cubiertas, medidas y límites: [docs/SEGURIDAD.md](docs/SEGURIDAD.md).

## Pruebas

126 pruebas automáticas, que no gastan cuota, cubren el enrutador, el guardián de cada agente, la cadena de agentes, la caché, los frenos, la API, las prácticas, la terminal, los archivos y git, y ataques contra la propia app. Cada fase se comprobó además en Windows con llamadas reales a Claude; los resultados están en [docs/COMPROBACIONES.md](docs/COMPROBACIONES.md).

## Límites

- Solo Windows de momento: los scripts de instalación y arranque son de PowerShell. El backend y la interfaz son multiplataforma.
- Una tarea de agentes a la vez: con la cuota de Pro, ejecutar varias en paralelo solo la agota antes.
- La terminal no es una máquina virtual: el código de tus prácticas se ejecuta con tus permisos de usuario.
- El porcentaje de cuota solo aparece cuando Claude Code lo informa; si no hay dato, la app lo dice y no lo inventa.

## Estructura

```
backend/cmm/       Núcleo: enrutador, política de modelos, cadena de agentes, frenos, caché, prácticas, terminal, git
backend/app/       API local: FastAPI, WebSocket, SQLite (~/.cmm/cmm.db), seguridad
frontend/          Interfaz: React 19, TypeScript, Tailwind CSS 4, Vite
claude-template/   Lo que se copia a cada proyecto: 7 agentes, 3 skills de DAW, hooks y ajustes
config/            Perfiles de modelos y frenos de cuota
scripts/           Instalación, arranque y comprobaciones en Windows
tests/             Pruebas automáticas
docs/              Arquitectura, seguridad, comprobaciones y capturas
```

## Licencia

[MIT](LICENSE) © 2026 Izan Jiménez Ruiz. Proyecto personal, sin relación con Anthropic. Claude y Claude Code son marcas de Anthropic.
