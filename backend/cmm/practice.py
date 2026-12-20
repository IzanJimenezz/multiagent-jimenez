"""Modo prácticas DAW.

Recorrido: analizar el enunciado -> requisitos -> conocimientos -> apartados -> asignar ->
desarrollar -> revisar -> pruebas -> explicar.

Para gastar poco:
- El análisis es una sola llamada barata (tutor, Haiku) que devuelve un plan en JSON.
- Los conocimientos se clasifican por módulo de DAW en la app (0 tokens).
- La asignación de agentes la hace la app según el tipo de apartado y la modalidad (0 tokens).
- Cada apartado recibe solo su texto, no el enunciado entero.
- Las pruebas las ejecuta la app, y solo con un comando que el usuario ha aprobado.
"""
import io
import json
import re
import unicodedata
import zipfile
from pathlib import Path

from . import context, policy
from . import project as proj, terminal as term
from .orchestrator import TaskReport, _Session, _record

MODES = ("aprendizaje", "practica", "desarrollo")
KINDS = ("codigo", "sql", "teoria", "diseno")
ACTIONS = ("analizar", "pista", "revisar", "resolver", "completa", "explicar", "probar")
UPLOAD_TYPES = (".txt", ".md", ".html", ".htm", ".docx", ".pdf")
MAX_UPLOAD = 2 * 1024 * 1024
MAX_STATEMENT = 12000
SKIP_FILES = {"plan.json", "README.md"}

# Módulos del ciclo DAW y palabras que los identifican (para agrupar conocimientos, 0 tokens)
DAW_MODULES = [
    ("Lenguajes de marcas", r"html|\bxml\b|\bxsd\b|\bdtd\b|xpath|xslt|xquery|marcado|\brss\b|\bsvg\b"),
    ("Desarrollo web en entorno servidor", r"php|sesion|cookie|formulario|pdo|mvc|laravel|symfony|servlet|jsp|spring|"
                                           r"api rest|\brest\b|endpoint|autenticacion|login|\$_(get|post|session)|composer"),
    ("Desarrollo web en entorno cliente", r"javascript|\bjs\b|\bdom\b|evento|fetch|ajax|promesa|async|react|vue|"
                                          r"angular|typescript|localstorage|json\.parse"),
    ("Bases de datos", r"\bsql\b|mysql|mariadb|postgres|consulta|tabla|join|normaliz|procedimiento almacenado|"
                       r"trigger|select|insert|clave (primaria|ajena|foranea)|entidad|relaciones entre tablas|oracle|"
                       r"base de datos"),
    ("Diseño de interfaces web", r"\bcss\b|accesib|responsive|flexbox|\bgrid\b|usabilidad|bootstrap|tailwind|"
                                 r"maquetacion|interfaz de usuario|wcag"),
    ("Despliegue de aplicaciones web", r"apache|nginx|docker|despliegue|servidor web|https|\bdns\b|\bftp\b|tomcat|"
                                       r"virtual host|certificado|\bssl\b|\btls\b"),
    ("Entornos de desarrollo", r"\bgit\b|github|prueba|\btest|junit|phpunit|pytest|unittest|\buml\b|depuracion|"
                               r"\bide\b|refactoriz|control de versiones"),
    ("Programación", r"python|\bjava\b|\bpoo\b|clase|objeto|herencia|bucle|funcion|metodo|excepcion|fichero|"
                     r"array|lista|colecci|recursiv|algoritmo|variable|tipos? (de datos|numerico)|isinstance|docstring|"
                     r"punto flotante|redondeo|\bfloat\b|\bint\b|eafp|lbyl|formula|operador"),
]

class PracticeError(Exception):
    pass


def _plain(text):
    text = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def slugify(title):
    s = re.sub(r"[^a-z0-9]+", "-", _plain(title)).strip("-")
    return (s or "practica")[:40].strip("-")


def module_of(concept):
    """El módulo con más coincidencias; en empate, el primero de la lista."""
    t = _plain(concept)
    best, score = "General", 0
    for name, pattern in DAW_MODULES:
        n = len(re.findall(pattern, t))
        if n > score:
            best, score = name, n
    return best


def default_test_command(root, slug, language=""):
    """Comando de pruebas que propone la app (0 tokens) si ve pruebas en la carpeta de la práctica."""
    folder = Path(root) / "practicas" / slug
    if any(folder.glob("test_*.py")) or any(folder.glob("tests/__init__.py")) \
            or (not any(folder.glob("tests/test_*.py")) and _plain(language) == "python"):
        return f"python -m unittest discover -s practicas/{slug}"
    php = sorted(folder.glob("*.php"))
    if php:
        return "php -l " + f"practicas/{slug}/{php[0].name}"
    return None


def check_test_command(cmd):
    try:
        return term.check_test_command(cmd)
    except term.TerminalError as exc:
        raise PracticeError(str(exc)) from None


# --- enunciado

def statement_text(name, data):
    """Texto del enunciado (0 tokens). None para PDF: lo leerá el agente."""
    ext = Path(name).suffix.lower()
    if ext not in UPLOAD_TYPES:
        raise PracticeError("Formato no admitido. Usa .txt, .md, .html, .docx o .pdf.")
    if len(data) > MAX_UPLOAD:
        raise PracticeError("El archivo pesa más de 2 MB.")
    if ext == ".pdf":
        return None
    if ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
        except (zipfile.BadZipFile, KeyError):
            raise PracticeError("No se puede leer el .docx.") from None
        paras = []
        for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.DOTALL):
            words = "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.DOTALL))
            paras.append(_unescape(words))
        return "\n".join(paras).strip()
    text = data.decode("utf-8", "replace")
    if ext in (".html", ".htm"):
        text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r"<br\s*/?>|</(p|div|li|h\d|tr)>", "\n", text, flags=re.IGNORECASE)
        text = _unescape(re.sub(r"<[^>]+>", "", text))
        text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _unescape(s):
    return (s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
             .replace("&#39;", "'").replace("&amp;", "&"))


def save_statement(root, slug, text=None, name=None, data=None):
    """Guarda el enunciado en practicas/<slug>/ y devuelve su ruta relativa."""
    folder = Path(root) / "practicas" / slug
    folder.mkdir(parents=True, exist_ok=True)
    if data is not None:
        ext = Path(name).suffix.lower()
        (folder / f"enunciado{ext}").write_bytes(data)
        extracted = statement_text(name, data)
        if extracted is None:
            return f"practicas/{slug}/enunciado{ext}"
        text = extracted
    if not (text or "").strip():
        raise PracticeError("El enunciado está vacío.")
    (folder / "enunciado.md").write_text(text.strip() + "\n", encoding="utf-8")
    return f"practicas/{slug}/enunciado.md"


def unique_slug(root, title, taken):
    base = slugify(title)
    slug, n = base, 2
    while slug in taken or (Path(root) / "practicas" / slug / "plan.json").exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


# --- plan

def normalize_plan(raw, slug):
    """Valida el plan que devuelve el tutor y le añade lo que calcula la app."""
    if not isinstance(raw, dict):
        raise PracticeError("El análisis no devolvió un plan.")
    sections = []
    for i, s in enumerate(raw.get("sections") or [], 1):
        if not isinstance(s, dict) or not s.get("title"):
            continue
        kind = _plain(str(s.get("kind", "codigo")))
        sections.append({"id": str(s.get("id") or i)[:10], "title": str(s["title"])[:160],
                         "description": str(s.get("description") or "")[:600],
                         "kind": kind if kind in KINDS else "codigo", "status": "pendiente"})
    if not sections:
        raise PracticeError("El análisis no encontró apartados.")
    knowledge = []
    for k in raw.get("knowledge") or []:
        concept = str(k.get("concept") if isinstance(k, dict) else k)[:100]
        if concept:
            knowledge.append({"concept": concept, "module": module_of(concept)})
    cmd = raw.get("test_command")
    try:
        cmd = check_test_command(cmd) if isinstance(cmd, str) else None
    except PracticeError:
        cmd = None
    return {"title": str(raw.get("title") or slug)[:120], "language": str(raw.get("language") or "")[:20],
            "requirements": [str(r)[:240] for r in (raw.get("requirements") or []) if r][:15],
            "knowledge": knowledge[:12], "sections": sections[:12], "suggested_test_command": cmd}


def assign(section, mode):
    """Agente para un apartado según su tipo y la modalidad (0 tokens)."""
    if mode == "aprendizaje":
        return "tutor"
    if mode == "desarrollo" and section["kind"] in ("codigo", "sql"):
        return "developer"
    return "tutor"


def level(plan):
    n = len(plan["sections"])
    code = sum(1 for s in plan["sections"] if s["kind"] in ("codigo", "sql"))
    return 1 if n <= 2 and code <= 1 else 3 if code >= 6 else 2


def view(p):
    """La práctica como la ve la interfaz: con el agente asignado a cada apartado."""
    plan = p.get("plan")
    if plan:
        for s in plan["sections"]:
            s["agent"] = assign(s, p["mode"])
    return p


def _section(plan, sid):
    for s in plan["sections"]:
        if s["id"] == sid:
            return s
    raise PracticeError("Ese apartado no existe.")


def _folder_files(root, slug):
    folder = Path(root) / "practicas" / slug
    out = []
    for f in sorted(folder.rglob("*")):
        if f.is_file() and not f.name.startswith("enunciado") and f.name not in SKIP_FILES \
                and "__pycache__" not in f.parts:
            out.append(f.relative_to(root).as_posix())
    return out


def _brief(plan):
    return "\n".join(f"{s['id']}. {s['title']}: {s['description']}" for s in plan["sections"])


# --- acciones (cada una es una tarea con su informe)

def run(root, practice, action, section_id=None, profile=None, allow_opus=False, on_step=None):
    """Ejecuta una acción de la práctica. Devuelve (TaskReport, cambios para guardar en la práctica)."""
    if action not in ACTIONS:
        raise PracticeError("Acción no válida.")
    cfg = policy.load()
    slug, mode, plan = practice["slug"], practice["mode"], practice.get("plan")
    report = TaskReport("práctica", f"{practice['title']}: {action}")
    s = _Session(root, report, profile, allow_opus, on_step, None, cfg)
    s.step("app", "route", f"práctica en modo {mode}: {action}" + (f", apartado {section_id}" if section_id else ""))
    updates = {}
    tests_cmd = practice.get("test_command") if practice.get("tests_allowed") else None

    if action == "analizar":
        source = practice["source"] or ""
        if source.endswith(".md"):
            text = (Path(root) / source).read_text(encoding="utf-8", errors="replace")
            if len(text) > MAX_STATEMENT:
                text = text[:MAX_STATEMENT] + "\n[... recortado]"
            where = f"Enunciado:\n{text}"
        else:
            where = f"El enunciado está en {source}: léelo con Read."
        prompt = (
            "Modo análisis. Analiza esta práctica de DAW. No escribas archivos ni la resuelvas.\n"
            "Responde SOLO con el bloque ```json del contrato (status, summary en 1 frase, files_changed: [], "
            "verified: \"none\") y además la clave plan con: title; language (php, python, java, javascript, sql, "
            "html u otro); requirements (lista de requisitos concretos, máx. 12); knowledge (conceptos concretos "
            "que hay que saber, máx. 10); sections (los apartados del enunciado en orden; si no los numera, divídelo "
            "en 2 a 8): [{id, title, description (máx. 2 frases), kind: codigo|sql|teoria|diseno}]; test_command "
            "(comando para comprobar la solución desde la raíz del proyecto; en Python usa exactamente "
            f"\"python -m unittest discover -s practicas/{slug}\"; en PHP, "
            f"\"php -l practicas/{slug}/<archivo principal>.php\"; si no hay forma de probarla, null). "
            "Requisitos: solo lo que pide el enunciado, sin añadir decisiones tuyas.\n\n" + where)
        choice = policy.choose("tutor", 1, profile, allow_opus, cfg=cfg)
        r = s.call("tutor", prompt, choice.model, choice.effort)
        raw = (r.contract or {}).get("plan")
        try:
            new_plan = normalize_plan(raw, slug)
        except PracticeError as exc:
            report.stopped = str(exc)
            updates["status"] = "sin_analizar"
        else:
            (Path(root) / "practicas" / slug).mkdir(parents=True, exist_ok=True)
            (Path(root) / "practicas" / slug / "plan.json").write_text(
                json.dumps(new_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            updates.update(plan=new_plan, status="lista", title=new_plan["title"])
            if not new_plan["suggested_test_command"] and _plain(new_plan["language"]) == "python":
                new_plan["suggested_test_command"] = default_test_command(root, slug, "python")
            if new_plan["suggested_test_command"] and not practice.get("test_command"):
                updates["test_command"] = new_plan["suggested_test_command"]
            s.step("app", "note", f"{len(new_plan['sections'])} apartados, {len(new_plan['requirements'])} requisitos")
        report.files = s.touched()
        _record(root, report)
        return report, updates

    if not plan:
        raise PracticeError("Primero hay que analizar el enunciado.")
    plan = json.loads(json.dumps(plan))  # copia: se guarda entera al final
    head = f"Práctica «{plan['title']}» ({plan.get('language') or 'lenguaje del enunciado'}). Carpeta: practicas/{slug}/."
    know = ", ".join(k["concept"] for k in plan["knowledge"])

    if action == "pista":
        sec = _section(plan, section_id)
        prompt = (f"Modo aprendizaje. {head}\nApartado {sec['id']}: {sec['title']}. {sec['description']}\n"
                  f"Conocimientos de la práctica: {know}.\nExplica el concepto clave y da una pista concreta para "
                  "este apartado. No escribas la solución ni crees archivos. Termina con una pregunta que le haga "
                  "dar el siguiente paso.")
        choice = policy.choose("tutor", 1, profile, allow_opus, cfg=cfg)
        r = s.call("tutor", prompt, choice.model, choice.effort)
        if r.ok and sec["status"] == "pendiente":
            sec["status"] = "con_pista"

    elif action == "revisar":
        sec = _section(plan, section_id) if section_id else None
        files = _folder_files(root, slug)
        if not files:
            raise PracticeError(f"No hay código tuyo en practicas/{slug}/ para revisar.")
        target = f"el apartado {sec['id']} ({sec['title']})" if sec else "la práctica"
        prompt = (f"Modo aprendizaje. {head}\nEl alumno ha escrito este código para {target}. Señala el primer "
                  "error importante y por qué ocurre, sin darle el código corregido. Si está bien, dilo y sugiere "
                  "una mejora.\n\n" + context.files_material(root, files))
        choice = policy.choose("code-reviewer", 1, profile, allow_opus, cfg=cfg)
        r = s.call("code-reviewer", prompt, choice.model, choice.effort)
        if sec and r.ok:
            sec["status"] = "revisado"

    elif action == "resolver":
        sec = _section(plan, section_id)
        done = _folder_files(root, slug)
        prompt = (f"Modo practica. {head}\nResuelve SOLO el apartado {sec['id']}: {sec['title']}. "
                  f"{sec['description']}\nGuarda el código en practicas/{slug}/. "
                  + (f"Archivos que ya existen: {', '.join(done)}. " if done else "")
                  + "Muestra el código, explica las líneas clave y cómo comprobarlo.")
        choice = policy.choose("tutor", 2 if sec["kind"] in ("codigo", "sql") else 1, profile, allow_opus, cfg=cfg)
        r = s.call("tutor", prompt, choice.model, choice.effort)
        ok = r.ok and (r.contract or {}).get("status") != "failed"
        if ok and tests_cmd and sec["kind"] in ("codigo", "sql"):
            ok = s.tests_with_fixes(tests_cmd)
        sec["status"] = "hecho" if ok else "revisar"

    elif action == "completa":
        lvl = level(plan)
        dev = policy.choose("developer", lvl, profile, allow_opus, len(plan["sections"]), cfg)
        for note in dev.notes:
            s.step("developer", "note", note)
        s.dev_model = dev.model
        reqs = "\n".join(f"- {x}" for x in plan["requirements"])
        prompt = (f"{head}\nResuelve la práctica completa. Crea todos los archivos dentro de practicas/{slug}/ y "
                  "nada fuera.\nRequisitos:\n" + reqs + "\nApartados:\n" + _brief(plan) +
                  f"\nAñade pruebas automáticas si el lenguaje lo permite: en Python, practicas/{slug}/test_*.py "
                  "con unittest, junto al código y sin subcarpeta (importa el módulo por su nombre). "
                  "Valida entradas y usa consultas preparadas si hay SQL. No escribas el README: lo hace el tutor.")
        r = s.call("developer", prompt, dev.model, dev.effort)
        c = r.contract or {}
        if not r.ok or c.get("status") == "failed" or c.get("needs_escalation"):
            new = s.escalate("developer", dev.model, c.get("escalation_reason") or r.error or "no completó la práctica")
            if new:
                s.dev_model = new
                r = s.call("developer", prompt, new, dev.effort)
        ok = r.ok and (r.contract or {}).get("status") != "failed"
        if ok and tests_cmd:
            ok = s.tests_with_fixes(tests_cmd)
        elif ok and not tests_cmd:
            proposed = practice.get("test_command") or default_test_command(root, slug, plan.get("language", ""))
            if proposed and not practice.get("test_command"):
                updates["test_command"] = proposed
            s.step("app", "note", "pruebas no ejecutadas: falta permitir el comando de pruebas"
                   + (f" ({proposed})" if proposed else "") + ". Permítelo y pulsa Ejecutar pruebas (0 tokens).")
        if ok and not report.stopped:
            tests = report.tests[-1] if report.tests else None
            tested = ("Pruebas ejecutadas por la app: " + ("PASAN" if tests["ok"] else "FALLAN") + ".\n") if tests else ""
            rev = policy.choose("code-reviewer", lvl, profile, allow_opus, cfg=cfg)
            s.call("code-reviewer", f"Revisa la solución de la práctica: {plan['title']}\n{tested}Todo el material "
                   "está aquí; no abras archivos salvo para resolver una referencia concreta.\n\n"
                   + context.review_material(root, only=s.touched()), rev.model, rev.effort)
            _explain(s, root, practice, plan, report, profile, allow_opus, cfg)
        for sec in plan["sections"]:
            sec["status"] = "hecho" if ok else "revisar"
        updates["status"] = "terminada" if ok else "en_curso"

    elif action == "probar":
        if not tests_cmd:
            raise PracticeError("Primero permite el comando de pruebas.")
        ok, output = proj.run_tests(root, tests_cmd)
        report.tests.append({"ok": ok, "output": output})
        s.step("app", "tests", "pruebas OK (EJECUTADO)" if ok else "pruebas FALLAN (EJECUTADO)")

    elif action == "explicar":
        _explain(s, root, practice, plan, report, profile, allow_opus, cfg)
        updates["status"] = "terminada"

    if action in ("pista", "revisar", "resolver") and practice["status"] == "lista":
        updates["status"] = "en_curso"
    updates["plan"] = plan
    report.files = s.touched()
    _record(root, report)
    return report, updates


def _explain(s, root, practice, plan, report, profile, allow_opus, cfg):
    """El tutor escribe practicas/<slug>/README.md con el resultado real (pruebas y revisión incluidas)."""
    slug = practice["slug"]
    files = _folder_files(root, slug)
    tests = report.tests[-1] if report.tests else None
    review = next((r for r in reversed(report.runs) if r.agent == "code-reviewer"), None)
    issues = (review.contract or {}).get("issues") if review else None
    facts = [f"Archivos de la solución: {', '.join(files) or 'ninguno'}."]
    if tests:
        facts.append(f"Pruebas ejecutadas por la app: {'pasan' if tests['ok'] else 'fallan'}. Salida final:\n"
                     f"{tests['output'][-800:]}")
    else:
        facts.append("Las pruebas no se han ejecutado en esta tarea: no lo afirmes.")
    if issues:
        facts.append("Hallazgos del revisor: " + "; ".join(f"{i.get('file')}: {i.get('msg')}" for i in issues[:6]))
    teoria = [x for x in plan["sections"] if x["kind"] in ("teoria", "diseno")]
    prompt = (f"Modo desarrollo. Práctica «{plan['title']}», carpeta practicas/{slug}/.\nEscribe practicas/{slug}/"
              "README.md con: requisitos del enunciado y si se cumplen; cómo ejecutarlo; qué se ha probado (solo lo "
              "que dicen estos datos reales); y una explicación de 5 a 8 frases de cómo funciona"
              + (", respondiendo también a los apartados teóricos o de diseño" if teoria else "") + ".\n"
              "Requisitos:\n" + "\n".join(f"- {x}" for x in plan["requirements"]) + "\nApartados:\n" + _brief(plan)
              + "\n\n" + "\n".join(facts) + "\n\nCódigo (ya lo tienes aquí, no lo leas de disco):\n\n"
              + context.files_material(root, files, max_chars=6000, per_file=2500))
    choice = policy.choose("tutor", 1, profile, allow_opus, cfg=cfg)
    s.call("tutor", prompt, choice.model, choice.effort)
