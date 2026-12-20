// Prácticas de ejemplo para el modo demostración (?demo).
import type { Practice, Task } from "./api";

const T = Date.now() / 1000;

export const DEMO_PRACTICES: Practice[] = [
  {
    id: 2, project_id: 1, title: "Login con sesiones en PHP", slug: "login-sesiones", mode: "practica", status: "en_curso",
    source: "practicas/login-sesiones/enunciado.docx", test_command: "php -l practicas/login-sesiones/login.php", tests_allowed: 1,
    created: T - 3600 * 3, updated: T - 900,
    plan: {
      title: "Login con sesiones en PHP", language: "php",
      requirements: [
        "Tabla usuarios con nombre único y contraseña cifrada",
        "Formulario de acceso que envía usuario y contraseña por POST",
        "Comprobar la contraseña con password_verify",
        "Guardar el usuario en la sesión y regenerar el identificador",
        "Página privada que redirige al login si no hay sesión",
        "Cerrar sesión destruyendo la sesión y la cookie",
        "Todas las consultas con PDO y consultas preparadas",
      ],
      knowledge: [
        { concept: "Sesiones en PHP", module: "Desarrollo web en entorno servidor" },
        { concept: "Formularios con POST", module: "Desarrollo web en entorno servidor" },
        { concept: "PDO y consultas preparadas", module: "Desarrollo web en entorno servidor" },
        { concept: "password_hash y password_verify", module: "Desarrollo web en entorno servidor" },
        { concept: "Tabla de usuarios en MySQL", module: "Bases de datos" },
        { concept: "Clave primaria y restricción UNIQUE", module: "Bases de datos" },
        { concept: "Formularios en HTML", module: "Lenguajes de marcas" },
        { concept: "Validación de entradas", module: "General" },
      ],
      sections: [
        { id: "1", title: "Tabla de usuarios", description: "Crea la tabla usuarios con id, nombre único y hash de la contraseña, e inserta un usuario de prueba.", kind: "sql", status: "hecho" },
        { id: "2", title: "Formulario de acceso", description: "login.php muestra el formulario y comprueba usuario y contraseña con PDO y password_verify.", kind: "codigo", status: "hecho" },
        { id: "3", title: "Página privada", description: "panel.php solo se ve con sesión iniciada; si no, redirige a login.php.", kind: "codigo", status: "con_pista" },
        { id: "4", title: "Cerrar sesión", description: "logout.php vacía la sesión, borra la cookie y vuelve al login.", kind: "codigo", status: "pendiente" },
        { id: "5", title: "Pregunta", description: "¿Por qué hay que regenerar el identificador de sesión tras el login?", kind: "teoria", status: "pendiente" },
      ],
      suggested_test_command: "php -l practicas/login-sesiones/login.php",
    },
  },
  {
    id: 1, project_id: 1, title: "Calculadora en Python", slug: "calculadora", mode: "desarrollo", status: "terminada",
    source: "practicas/calculadora/enunciado.md", test_command: "python -m unittest discover -s practicas/calculadora", tests_allowed: 1,
    created: T - 86400 * 2, updated: T - 86400 * 2 + 300,
    plan: {
      title: "Calculadora en Python", language: "python",
      requirements: ["Funciones suma, resta, multiplicación y división", "La división entre cero lanza ValueError", "Pruebas automáticas de cada operación"],
      knowledge: [
        { concept: "Funciones en Python", module: "Programación" },
        { concept: "Excepciones", module: "Programación" },
        { concept: "Pruebas con unittest", module: "Entornos de desarrollo" },
      ],
      sections: [
        { id: "1", title: "Operaciones básicas", description: "suma, resta y multiplicación.", kind: "codigo", status: "hecho" },
        { id: "2", title: "División segura", description: "division(a, b) con ValueError si b es 0.", kind: "codigo", status: "hecho" },
        { id: "3", title: "Pruebas", description: "Una prueba por operación y otra para el cero.", kind: "codigo", status: "hecho" },
      ],
      suggested_test_command: "python -m unittest discover -s practicas/calculadora",
    },
  },
];

const ANSWER_2 = `He creado practicas/login-sesiones/login.php con el formulario y la comprobación.

\`\`\`php
$consulta = $pdo->prepare("SELECT id, hash FROM usuarios WHERE nombre = ?");
$consulta->execute([$_POST["usuario"] ?? ""]);
$fila = $consulta->fetch();

if ($fila && password_verify($_POST["clave"] ?? "", $fila["hash"])) {
    session_regenerate_id(true);
    $_SESSION["usuario"] = $fila["id"];
    header("Location: panel.php");
    exit;
}
\`\`\`

Las líneas clave: prepare() separa la consulta de los datos, así que lo que escriba el usuario nunca se ejecuta como SQL. password_verify() compara con el hash sin guardar la contraseña en claro. session_regenerate_id(true) cambia el identificador de sesión al entrar.

Para comprobarlo: php -S localhost:8000 -t practicas/login-sesiones, abre http://localhost:8000/login.php y entra con alumno / daw2026.`;

const ANSWER_3 = `Concepto clave: una sesión guarda datos en el servidor y el navegador solo lleva su identificador en una cookie. Por eso, para saber si alguien ha iniciado sesión, basta con mirar si existe $_SESSION["usuario"].

Pista: al principio de panel.php necesitas dos cosas antes de escribir nada de HTML. La primera ya la usaste en login.php. La segunda es comprobar esa clave de la sesión y, si no está, mandar al usuario a otra página con una cabecera.

Pregunta: ¿qué pasaría si haces esa comprobación después de haber mostrado parte de la página?`;

export function demoPracticeTasks(base: number): Task[] {
  const mk = (id: number, section: string, action: string, title: string, text: string, created: number, tests = false): Task => ({
    id, project_id: 1, task: `[Práctica: Login con sesiones en PHP] ${title}`, mode: "práctica", status: "ok",
    options: { practice: 2, action, section }, created, finished: created + 20,
    decision: null, usage: { "claude-haiku-5-5": { context: action === "pista" ? 4310 : 6980, output: 640, calls: 1 } },
    result: {
      ok: true, stopped: "", notices: [], files: action === "resolver" ? ["practicas/login-sesiones/login.php"] : [],
      tests: tests ? [{ ok: true, output: "No syntax errors detected in practicas/login-sesiones/login.php" }] : [],
      escalations: [], agents_used: { tutor: 1 }, cached: null, text,
      contract: { status: "ok", summary: action === "pista" ? "Pista del apartado 3 sin dar la solución." : "Apartado 2 resuelto y explicado.", files_changed: [], verified: tests ? "executed" : "none", issues: [] },
      denials: [], cost_estimate_usd: 0.002,
      runs: [{ agent: "tutor", ok: true, usage: { "claude-haiku-5-5": { context: 6980, output: 640 } }, error: "", duration_ms: 14000 }],
    },
  });
  return [
    mk(base + 1, "3", "pista", "Pista del apartado 3", ANSWER_3, T - 900),
    mk(base, "2", "resolver", "Resolver el apartado 2", ANSWER_2, T - 2400, true),
  ];
}

export const DEMO_SOLVE: Record<string, string> = {
  pista: `Concepto clave: destruir una sesión tiene dos partes, porque los datos están en el servidor y el identificador en una cookie del navegador.

Pista: vacía el array de la sesión, borra la cookie poniendo su fecha de caducidad en el pasado y, al final, destruye la sesión. Después, redirige.

Pregunta: ¿qué función te da el nombre de la cookie de sesión para poder borrarla?`,
  resolver: `He creado practicas/login-sesiones/logout.php.

\`\`\`php
session_start();
$_SESSION = [];
setcookie(session_name(), "", time() - 3600, "/");
session_destroy();
header("Location: login.php");
exit;
\`\`\`

$_SESSION = [] vacía los datos; setcookie con una fecha pasada hace que el navegador olvide el identificador; session_destroy() borra la sesión en el servidor.

Para comprobarlo: entra, abre logout.php y vuelve a panel.php: debe llevarte al login.`,
};
