# Comprobaciones reales

Cada fase del proyecto terminó con una comprobación en un PC con Windows, Claude Code 2.1.348 y una suscripción Claude Pro. Las cifras de esta página salen de esas ejecuciones, no son estimaciones. «Contexto» son los tokens de entrada que carga el modelo, incluida la parte en caché.

Los scripts de `scripts/` repiten cada comprobación y guardan el resultado en `scripts\resultado_*.txt`, que no se sube al repositorio.

| Script | Qué comprueba | Llamadas a Claude |
| --- | --- | --- |
| `pruebas.bat` | Las 126 pruebas automáticas | 0 |
| `verificar_agentes.bat` | Una llamada mínima a cada agente | 7 |
| `probar_fase4.bat` | Modo directo frente a modo coordinado | 5 |
| `probar_fase5.bat` | Cadena encadenada por la app | 3 |
| `probar_fase6.bat` | Cuota, frenos y caché | 1 |
| `probar_fase7.bat` | API local | 1 |
| `probar_fase9.bat` | Archivos, versiones y cambios de una tarea | 1 |
| `probar_fase10.bat` | Una práctica DAW completa | 4 |
| `probar_fase11.bat` | Terminal y aislamiento | 0 |
| `probar_fase12.bat` | Ataques contra la app arrancada | 0 |

## Agentes (fases 1 a 3)

Una llamada mínima por agente, cada una con su contrato JSON correcto:

| Agente | Modelo | Contexto |
| --- | --- | --- |
| architect | Haiku | 4.290 |
| tutor | Haiku | 4.297 |
| manager | Haiku | 5.940 |
| security-auditor | Sonnet | 5.979 |
| code-reviewer | Haiku | 6.010 |
| tester | Haiku | 6.308 |
| developer | Haiku | 6.642 |

Para comparar: `claude -p` con el prompt estándar carga unos 27.000 tokens en una tarea mínima.

## Directo, coordinado y encadenado (fases 4 y 5)

Tarea: crear `calc.py` con suma y división (con error si se divide entre cero), escribir sus pruebas y revisarlo.

| Modo | Agentes | Contexto total | Tiempo |
| --- | --- | --- | --- |
| Directo, una pregunta al tutor | tutor | 4.268 | 4 s |
| Coordinado por un Manager con IA | manager, developer, tester, code-reviewer | 139.084 | 40 s |
| Encadenado por la app | developer, tester, code-reviewer | 54.937 | 32 s |

En la cadena, la app ejecutó las pruebas dos veces sin llamar al modelo y le pasó el diff al revisor. Las dos ejecuciones pasaron.

## Cuota, frenos y caché (fase 6)

- Una pregunta al tutor: 4.251 tokens de contexto con Haiku.
- La misma pregunta otra vez, sin cambios en el proyecto: resultado reutilizado, 0 tokens.
- En modo `-p`, Claude Code no informa del porcentaje exacto de la cuota hasta acercarse al límite. La app muestra «por debajo del umbral de aviso» y la hora de reinicio, sin inventar un porcentaje.

## API local (fase 7)

- Sin token: 401.
- `/api/health` detecta Claude Code 2.1.348, la sesión iniciada con el plan Pro y que no hay `ANTHROPIC_API_KEY`.
- Una tarea lanzada por la API terminó bien (tutor, Haiku, 4.250 tokens) y el consumo quedó registrado.

## Interfaz (fase 8)

La interfaz se probó con tareas reales en la app. Así salieron dos fallos, ya corregidos:

- **Había que recargar para ver la respuesta.** Uvicorn no traía soporte de WebSocket. Se añadió la dependencia, una consulta periódica de respaldo y una prueba con un servidor real.
- **Se podía registrar el Escritorio entero como proyecto.** Ahora la app lo impide y propone una subcarpeta.

## Archivos y versiones (fase 9)

- Se conservan los finales de línea de Windows.
- Si un archivo cambió desde que se abrió, no se sobrescribe (409).
- Una ruta fuera del proyecto se rechaza (400) y `.claude/` está protegido (403).
- Guardar una versión hace un commit.
- En una tarea real, el developer creó `saludo.py` con Haiku y la app enseñó exactamente sus 2 líneas nuevas.

## Prácticas DAW (fase 10)

Práctica: conversor de temperaturas en Python, en modalidad desarrollo.

- Análisis: 4 requisitos, 9 conocimientos clasificados por módulo y 3 apartados. Los de código fueron al developer y el teórico al tutor.
- Solución, revisión y README: 4 llamadas a Haiku, unos 56.000 tokens de contexto en total.
- Pruebas: la app ejecutó las 4 y pasaron.

El primer intento sacó a la luz dos fallos, ya corregidos: la app no proponía el comando de pruebas, y un concepto se clasificaba en el módulo equivocado.

## Terminal (fase 11)

Sin gastar tokens:

- **Entrada y errores:** un programa recibió su entrada por teclado y la app localizó su error en `hola.py:3`.
- **Bloqueos:** PowerShell, encadenar órdenes y trabajar fuera del proyecto se rechazaron.
- **Permisos:** `python -c` pidió permiso, y ese permiso no sirvió una segunda vez.
- **Entorno limpio:** dentro del proceso no había ninguna variable con KEY o TOKEN.
- **Dependencias:** `pip` se negó a instalar sin `.venv`. Al crearlo, la app lo añadió a `.gitignore`.
- **Tiempo máximo:** un programa lento se paró a los 5 segundos.
- **Servidores:** uno abierto a la red pidió permiso. Otro, en 127.0.0.1, respondió y dejó de responder al pararlo.

## Seguridad (fase 12)

Sin gastar tokens, contra la app arrancada:

| Ataque | Resultado |
| --- | --- |
| Conectarse desde la red local | No responde |
| Sin token o con token falso | 401 |
| Desde otra web (`Origin`) o con otro dominio (`Host`), también en la interfaz | 403 |
| Reutilizar el enlace de arranque | Primer uso 200, segundo 401 |
| Anunciar una petición de 50 MB | 413, sin leerla |
| Registrar la propia app como proyecto | 400 |
| Comando de pruebas con `& del /s /q` | 400 |
| Repositorio con un `pre-commit` y un `core.fsmonitor` trampa | La app hizo el commit y no ejecutó ninguno de los dos. Un `git status` normal sobre ese repositorio sí ejecutó el fsmonitor. |
| Buscar el token en la base de datos | No aparece |

La revisión de esta fase cerró tres agujeros que había antes: el comando de pruebas se podía manipular desde `cmm.json`, git ejecutaba el código del repositorio y el token viajaba en la URL. Detalle en [SEGURIDAD.md](SEGURIDAD.md).
