"""El enrutador y la política de modelos: 20 peticiones de ejemplo (0 tokens)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from cmm import policy, router  # noqa: E402

# (petición, pasos esperados, nivel esperado, modo DAW, modelos en perfil ahorro)
CASES = [
    ("Explica qué es una cookie en PHP", ["tutor"], 1, None, {"tutor": "haiku"}),
    ("¿Qué diferencia hay entre GET y POST?", ["tutor"], 1, None, {"tutor": "haiku"}),
    ("Dame una pista para el apartado 2 de la práctica de sesiones", ["tutor"], 2, "aprendizaje", {"tutor": "haiku"}),
    ("Resuelve la práctica de login con sesiones", ["tutor"], 2, "practica", {"tutor": "haiku"}),
    ("Resuelve la práctica entera de la tienda online desde cero", ["tutor"], 2, "desarrollo", {"tutor": "haiku"}),
    ("Corrige el error de la línea 12 de login.php", ["developer", "pruebas"], 2, None, {"developer": "haiku"}),
    ("Crea un CRUD de usuarios con PDO y sus pruebas", ["developer", "pruebas", "tester", "pruebas"], 2, None,
     {"developer": "haiku", "tester": "haiku"}),
    ("Añade validación al formulario de registro y revísalo", ["developer", "pruebas", "code-reviewer"], 2, None,
     {"developer": "haiku", "code-reviewer": "haiku"}),
    ("Refactoriza todo el proyecto para usar POO", ["developer", "pruebas"], 3, None, {"developer": "sonnet"}),
    ("Renombra la variable $usr a $usuario en perfil.php", ["developer", "pruebas"], 1, None, {"developer": "haiku"}),
    ("Diseña la estructura de carpetas para una API REST", ["architect"], 2, None, {"architect": "haiku"}),
    ("Diseña el esquema de la base de datos de una biblioteca", ["architect"], 2, None, {"architect": "haiku"}),
    ("Audita la seguridad de login.php y registro.php", ["security-auditor"], 2, None, {"security-auditor": "sonnet"}),
    ("¿Es seguro este formulario contra inyección SQL?", ["security-auditor"], 2, None, {"security-auditor": "sonnet"}),
    ("Revisa los últimos cambios", ["code-reviewer"], 1, None, {"code-reviewer": "haiku"}),
    ("Escribe pruebas para calc.py", ["tester", "pruebas"], 1, None, {"tester": "haiku"}),
    ("Crea calc.py con suma y division y escribe pruebas unittest en tests/test_calc.py. Después revisa el código.",
     ["developer", "pruebas", "tester", "pruebas", "code-reviewer"], 2, None,
     {"developer": "haiku", "tester": "haiku", "code-reviewer": "haiku"}),
    ("Coordina a varios agentes para migrar la app a Laravel", ["manager"], 2, None, {"manager": "haiku"}),
    ("Hola, ¿puedes ayudarme con Java?", ["tutor"], 1, None, {"tutor": "haiku"}),
    ("Optimiza el rendimiento de las consultas SQL en productos.php y carrito.php", ["developer", "pruebas"], 3, None,
     {"developer": "sonnet"}),
]


class TestRouter(unittest.TestCase):
    def test_veinte_peticiones(self):
        for task, steps, level, daw, models in CASES:
            with self.subTest(task=task):
                d = router.classify(task)
                self.assertEqual(d.steps, steps)
                self.assertEqual(d.level, level)
                self.assertEqual(d.daw_mode, daw)
                for agent, model in models.items():
                    n = len(d.code_files) if agent == "developer" else 0
                    self.assertEqual(policy.choose(agent, d.level, "ahorro", files_n=n).model, model)

    def test_sin_pruebas_en_el_proyecto_anade_tester(self):
        d = router.classify("Corrige el error de login.php", has_tests=False)
        self.assertEqual(d.steps, ["developer", "pruebas", "tester", "pruebas"])

    def test_archivos_de_prueba_no_cuentan_como_codigo(self):
        d = router.classify("Crea calc.py y tests/test_calc.py")
        self.assertEqual(d.code_files, ["calc.py"])


class TestPolicy(unittest.TestCase):
    def test_opus_nunca_sin_permiso(self):
        for profile in ("ahorro", "automatico", "calidad"):
            with self.subTest(profile=profile):
                c = policy.choose("developer", 3, profile, allow_opus=False)
                self.assertNotEqual(c.model, "opus")
        self.assertEqual(policy.choose("developer", 3, "automatico", allow_opus=True).model, "opus")

    def test_limites_por_agente(self):
        self.assertEqual(policy.choose("security-auditor", 1, "ahorro").model, "sonnet")
        self.assertEqual(policy.choose("code-reviewer", 3, "calidad", allow_opus=True).model, "sonnet")
        self.assertEqual(policy.choose("developer", 1, "ahorro", files_n=2).model, "sonnet")

    def test_escalado(self):
        self.assertEqual(policy.escalate("haiku", "ahorro"), "sonnet")
        self.assertIsNone(policy.escalate("sonnet", "ahorro"))
        self.assertIsNone(policy.escalate("sonnet", "calidad", allow_opus=False))
        self.assertEqual(policy.escalate("sonnet", "calidad", allow_opus=True), "opus")


if __name__ == "__main__":
    unittest.main()
