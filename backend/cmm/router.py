"""Enrutador: decide agente(s), cadena de pasos y nivel de dificultad sin llamar al modelo.

Reglas deterministas sobre el texto de la tarea. Cada decisión lleva sus motivos
para que la interfaz pueda mostrar por qué se eligió un agente y un modelo.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


def _plain(text):
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _has(pattern, text):
    return re.search(pattern, text) is not None


EXPLAIN = r"\b(explica\w*|que es|que son|que hace|que significa|como funciona\w*|por que|para que sirve|ensena\w*|diferencia\w* entre|sintaxis|dame una pista|ayudame a entender)\b"
DAW = r"\b(practica|ejercicio|enunciado|examen|daw|apartado|actividad)\b"
SOLVE = r"\b(resuelve\w*|resolver|haz la|hazme la|completa\w*)\b"
WHOLE = r"\b(entera|completa|toda|todos los apartados|desde cero)\b"
AUDIT = r"\b(audita\w*|auditoria|vulnerab\w*|es segur[oa]|riesgos? de seguridad|revisa\w* (la )?seguridad|analiza\w* (la )?seguridad|busca\w* (fallos|agujeros|problemas) de seguridad)\b"
ARCH = r"\b(arquitectura|disena\w*|diseno|estructura de (carpetas|directorios|proyecto)|esquema de (la )?base de datos|modelo de datos|que tecnologia|elige\w* (entre|la tecnologia)|escalab\w*|adr)\b"
CODE = r"\b(crea\w*|implementa\w*|anade\w*|agrega\w*|programa\w*|desarrolla\w*|corrige\w*|arregla\w*|soluciona\w*|refactoriza\w*|modifica\w*|cambia\w*|elimina\w*|renombra\w*|optimiza\w*|mejora\w*|escribe (el|la|un|una) (codigo|funcion|clase|script|pagina)|haz (que|un|una))\b"
TESTS = r"\b(pruebas?|tests?|unittest|phpunit|pytest)\b"
REVIEW = r"\b(revisa\w*|revision|review)\b"
COORD = r"\b(coordina\w*|varios agentes|todos los agentes)\b"

COMPLEX = r"\b(todo el proyecto|aplicacion completa|api completa|desde cero|migra\w*|concurren\w*|rendimiento|optimiza\w*|varios archivos|multiples archivos|autenticacion completa|arquitectura completa|escalab\w*)\b"
MEDIUM = r"\b(crud|login|sesion\w*|cookies?|formulario\w*|base de datos|sql|api|endpoint|clase\w*|refactoriza\w*|poo|herencia|validacion\w*)\b"
SIMPLE = r"\b(que es|sintaxis|renombra\w*|errata|typo|pequen\w*|breve|una linea|comentario\w*|en \d frases)\b"
FILE_RE = re.compile(r"[\w./\\-]+\.(php|py|js|ts|tsx|jsx|html|css|sql|java|json|md)\b", re.IGNORECASE)


@dataclass
class Decision:
    mode: str                 # directo | cadena | coordinado
    steps: list               # agentes en orden; "pruebas" = las ejecuta la app (0 tokens)
    level: int
    daw_mode: str = None      # aprendizaje | practica | desarrollo (solo tutor)
    files: list = field(default_factory=list)
    reasons: list = field(default_factory=list)

    @property
    def code_files(self):
        """Archivos de código citados, sin contar los de pruebas."""
        return [f for f in self.files if not re.search(r"(^|[/\\])tests?[/\\]|test_|_test\.|\.test\.", f)]

    @property
    def agent(self):
        return next(s for s in self.steps if s != "pruebas")


def _level(t, files, words):
    score = 0
    if words > 60:
        score += 1
    if len(files) >= 2:
        score += 1
    if _has(COMPLEX, t):
        score += 2
    if _has(MEDIUM, t):
        score += 1
    if _has(SIMPLE, t):
        score -= 1
    return 1 if score <= 0 else 2 if score <= 2 else 3


def classify(task, has_tests=True):
    t = _plain(task)
    files = sorted(set(m.group(0) for m in FILE_RE.finditer(task)))
    level = _level(t, files, len(t.split()))
    code, tests, review = _has(CODE, t), _has(TESTS, t), _has(REVIEW, t)
    d = None

    if _has(COORD, t):
        d = Decision("coordinado", ["manager"], max(level, 2), reasons=["la tarea pide coordinar varios agentes"])
    elif _has(AUDIT, t) and not code:
        d = Decision("directo", ["security-auditor"], max(level, 2), reasons=["intención de auditar seguridad"])
    elif _has(DAW, t) and _has(SOLVE, t):
        mode = "desarrollo" if _has(WHOLE, t) else "practica"
        d = Decision("directo", ["tutor"], level, daw_mode=mode, reasons=[f"resolver práctica DAW (modo {mode})"])
    elif _has(EXPLAIN, t) and not code:
        mode = "aprendizaje" if _has(r"\b(pista|aprendizaje|sin la solucion|guiame)\b", t) or _has(DAW, t) else None
        d = Decision("directo", ["tutor"], min(level, 2), daw_mode=mode, reasons=["pregunta de explicación"])
    elif _has(ARCH, t) and not code:
        d = Decision("directo", ["architect"], max(level, 2), reasons=["decisión de arquitectura o diseño"])
    elif code:
        steps = ["developer", "pruebas"]
        reasons = ["la tarea pide escribir o cambiar código"]
        if tests or not has_tests:
            steps += ["tester", "pruebas"]
            reasons.append("pide pruebas" if tests else "el proyecto no tiene pruebas: se crean unas mínimas")
        if review:
            steps.append("code-reviewer")
            reasons.append("pide revisión (se le pasa el diff)")
        d = Decision("cadena", steps, level, reasons=reasons)
    elif review:
        d = Decision("directo", ["code-reviewer"], level, reasons=["revisión de cambios"])
    elif tests:
        d = Decision("cadena", ["tester", "pruebas"], level, reasons=["escribir pruebas"])
    else:
        d = Decision("directo", ["tutor"], min(level, 2), reasons=["consulta general: respuesta barata"])
    d.files = files
    d.reasons.append(f"nivel {d.level}")
    return d


def project_has_tests(root):
    tests = Path(root) / "tests"
    return tests.is_dir() and any(p.suffix in (".py", ".php", ".js", ".ts") for p in tests.rglob("*"))
