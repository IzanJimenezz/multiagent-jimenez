# Seguridad

Claude Multiagent Manager es una app **local**: un servidor en tu ordenador que lanza Claude Code y ejecuta comandos en tus proyectos. Este documento explica de qué se protege, cómo lo hace y qué no cubre. Cada medida tiene pruebas automáticas en `tests/` (todas se ejecutan con `scripts\pruebas.bat`, sin gastar tokens).

## De qué se protege

| Riesgo | Ejemplo | Medida |
| --- | --- | --- |
| Otra persona en tu red | Alguien en el wifi de clase abre tu puerto | El servidor solo escucha en `127.0.0.1`; no hay opción para cambiarlo. |
| Una web que visitas | Una página manda peticiones a `127.0.0.1:8000` desde tu navegador | Token en cada petición, comprobación de `Origin` y `Host` en todas las rutas (también la interfaz y el WebSocket). |
| DNS rebinding | Un dominio que apunta a `127.0.0.1` para saltarse el navegador | Solo se aceptan `Host: 127.0.0.1:<puerto>` o `localhost:<puerto>`. |
| Token filtrado | La URL de arranque queda en el historial del navegador o en la consola | La URL lleva un código de un solo uso (10 minutos, 10 intentos) que se canjea por el token. `Referrer-Policy: no-referrer`. |
| Un agente que se desmanda | Borra archivos, instala paquetes, lee `.env`, cambia sus propias reglas | Hook `guard.py` antes de cada herramienta (ver abajo). |
| Prompt injection que escala | Un agente reescribe `cmm.json` para que la app ejecute `del /s` como "pruebas" | El agente no puede escribir `cmm.json` ni `CLAUDE.md`, y además la app revalida el comando antes de ejecutarlo: solo comandos de pruebas conocidos, sin shell. |
| Repositorio descargado hostil | `.git/hooks/pre-commit` o `core.fsmonitor` con un comando | La app llama a git con los hooks y fsmonitor desactivados y diff sin filtros externos. |
| Comandos peligrosos en la terminal | `rm -rf`, `git push`, `curl`, `python -c ...`, servidor en `0.0.0.0` | Clasificación previa: piden tu permiso, válido para ese comando exacto y una vez. |
| Fuga de secretos a procesos | Un script de la práctica lee `ANTHROPIC_API_KEY` o `GITHUB_TOKEN` | Los procesos de la terminal y de las pruebas reciben un entorno limpio. |
| Credenciales de Claude | Guardarlas o reutilizar la sesión por medios no oficiales | La app nunca lee ni guarda credenciales. Usa `claude` con su inicio de sesión oficial y nunca `--bare` ni `ANTHROPIC_API_KEY`. |

## Medidas, una por una

### Autenticación local
- Token aleatorio de 256 bits en `~/.cmm/token` (permisos `600` en Linux/macOS; en Windows lo protege tu perfil de usuario). Se compara en tiempo constante.
- Enlace de arranque con código de un solo uso. Si abres otra pestaña, pega el token.
- El WebSocket recibe el token en la URL (los navegadores no permiten cabeceras) y comprueba el `Origin`.

### Protección de endpoints
- Todas las rutas `/api` exigen token salvo `/api/session`, que solo canjea el código de arranque. Una prueba recorre todas las rutas de la app y comprueba que sin token devuelven 401.
- Cabeceras en todas las respuestas: `Content-Security-Policy` (solo scripts propios, sin marcos), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- No hay CORS: un navegador no deja a otras webs leer las respuestas.

### Validación de entradas
- Cada cuerpo tiene un modelo con tipos y longitudes máximas; las peticiones de más de 8 MB se rechazan antes de leerlas.
- Rutas de archivos: se resuelven y se comprueba que quedan dentro del proyecto, también con enlaces simbólicos.
- Versiones de git: solo `HEAD` o identificadores hexadecimales.
- Enunciados subidos: solo `.txt`, `.md`, `.html`, `.docx` y `.pdf`, hasta 2 MB.

### Control de permisos
- Cada agente tiene límites propios en `guard.py`: el revisor y el auditor son de solo lectura; el arquitecto escribe en `docs/`, el tester en `tests/`, el tutor en `practicas/`.
- Para todos: nada fuera del proyecto, nada en `.claude/`, `.env`, `cmm.json` ni `CLAUDE.md`; sin borrados recursivos, `git push`, instalaciones, descargas ejecutadas ni acceso a credenciales.
- La app actualiza `guard.py` en cada proyecto antes de cada tarea, para que una versión antigua no se quede sin protecciones nuevas.
- En la interfaz, pedir permiso es explícito: diálogo con el comando exacto y los motivos.

### Aislamiento de ejecución
- Sin shell: un comando cada vez, sin `; && | > <`.
- Siempre dentro de la carpeta del proyecto; las rutas que salen piden permiso.
- Entorno limpio: solo las variables necesarias (PATH, carpetas del sistema), nunca las que contienen KEY, TOKEN, SECRET, PASSWORD, etc.
- Tiempo máximo (2 minutos; 10 para instalar) y cierre de todo el árbol de procesos al parar o al cerrar la app.
- Dependencias dentro del proyecto (`.venv`, `node_modules`, `vendor`); `pip` no instala en el Python del sistema.
- Servidores solo en `127.0.0.1`.

### Registro de actividad
- Tabla `audit` en `~/.cmm/cmm.db`, visible en **Proyectos → Registro de actividad**: accesos rechazados, sesiones, proyectos añadidos o quitados, archivos creados o modificados, versiones guardadas, permisos pedidos y concedidos, comandos bloqueados y actualizaciones del guardián.
- Las tareas y los comandos tienen además su propio historial con la salida.
- No se guardan tokens ni contenidos de archivos en el registro (una prueba busca el token y una clave de ejemplo en la base de datos).

### Protección de archivos
- No se puede registrar como proyecto la raíz del disco, tu carpeta personal, el Escritorio o Documentos enteros, carpetas del sistema, la propia app, `~/.cmm` ni `~/.claude`.
- Quitar un proyecto de la lista no borra nada. La app solo borra archivos si tú apruebas un comando de borrado en la terminal.
- Al editar, si el archivo cambió desde que lo abriste (por ejemplo, lo tocó un agente), no se sobrescribe.

### Dependencias de la app
- Backend: FastAPI, Uvicorn y websockets. Frontend: React, Tailwind, Lucide y fuentes locales, sin CDN.
- Comprobadas el 20 de diciembre de 2026 con `pip-audit` y `npm audit`: 0 vulnerabilidades conocidas.

## Qué no cubre

- **No es una máquina virtual.** El código de tus prácticas se ejecuta con tus permisos de usuario de Windows. Un programa malicioso que ejecutes a propósito puede hacer lo mismo que tú. Para código de terceros que no conoces, usa una máquina virtual o Docker.
- **Otros programas de tu propio usuario** pueden leer `~/.cmm/token`, igual que pueden leer tus documentos.
- **`guard.py` filtra por patrones.** Un comando muy rebuscado podría pasar el filtro de Bash del developer; por eso las acciones con más riesgo (pruebas, git, terminal) las ejecuta la app con sus propias comprobaciones y no el agente.
- **Al guardar versiones desde la app no se ejecutan tus hooks de git** (por ejemplo, un `pre-commit` de formato). Si los usas, haz ese commit desde tu terminal.

## Cómo comprobarlo

- `scripts\pruebas.bat`: todas las pruebas, 0 tokens.
- `scripts\probar_fase12.bat`: ataques reales contra el servidor arrancado en tu ordenador (sin token, otra web, otro Host, enlace reutilizado, petición enorme, repositorio hostil, comando de pruebas manipulado).
