"""Comandos que la app permite sin preguntar.

Se pasan con --allowedTools al lanzar cada agente. Claude Code no aplica las
reglas permissions.allow de un proyecto en el que no has confirmado confianza
(claude -p nunca muestra ese diálogo), y así debe ser: un repositorio ajeno no
puede darse permisos a sí mismo. Por eso la lista vive en la app.
El filtro guard.py sigue limitando qué puede ejecutar cada agente.
"""

ALLOWED_TOOLS = [
    "Bash(git status*)", "Bash(git diff*)", "Bash(git log*)", "Bash(git show*)",
    "Bash(php -l *)", "Bash(python -m py_compile *)",
    "Bash(python -m unittest*)", "Bash(python -m pytest*)", "Bash(pytest*)",
    "Bash(vendor/bin/phpunit*)", "Bash(npm test*)", "Bash(node --test*)",
]
