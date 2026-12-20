// Modo demostración (?demo): datos de ejemplo con las cifras medidas en las pruebas reales
// del proyecto. No llama al backend ni a Claude.
import { DEMO_PRACTICES, DEMO_SOLVE, demoPracticeTasks } from "./demoDaw";
import { demoFs } from "./demoFs";
import { makeDemoTerminal } from "./demoTerm";
import type { Agent, DawMode, Explain, Health, NewPractice, NewTask, Practice, PracticeAction, Project, StepEvent, Task, TaskResult, Usage } from "./api";

export const isDemo = () => new URLSearchParams(window.location.search).has("demo");

const now = () => Date.now() / 1000;
const T0 = now();

const AGENTS: Agent[] = [
  { id: "manager", description: "Coordina tareas complejas de varios pasos entre especialistas. Solo cuando el usuario lo pida.", model: "haiku", effort: "low", tools: ["Agent(…)", "Read", "Glob", "Grep"], max_turns: "8" },
  { id: "developer", description: "Implementa, corrige y refactoriza código dentro del proyecto.", model: "haiku", effort: "low", tools: ["Read", "Glob", "Grep", "Edit", "Write", "Bash"], max_turns: "15" },
  { id: "architect", description: "Diseña arquitectura, estructura de carpetas, base de datos y decisiones técnicas. No escribe código.", model: "haiku", effort: "low", tools: ["Read", "Glob", "Grep", "Write"], max_turns: "8" },
  { id: "code-reviewer", description: "Revisa solo el diff de los archivos modificados. Usar al cerrar una tarea.", model: "haiku", effort: "low", tools: ["Read", "Grep", "Glob", "Bash"], max_turns: "5" },
  { id: "tester", description: "Escribe pruebas nuevas o diagnostica fallos de pruebas.", model: "haiku", effort: "low", tools: ["Read", "Glob", "Grep", "Write", "Bash"], max_turns: "8" },
  { id: "tutor", description: "Explica y resuelve prácticas de DAW (PHP, sesiones, cookies, formularios, SQL, POO…).", model: "haiku", effort: "low", tools: ["Read", "Glob", "Grep", "Write"], max_turns: "8" },
  { id: "security-auditor", description: "Audita seguridad: autenticación, sesiones, inyección SQL, XSS, CSRF, secretos expuestos.", model: "sonnet", effort: "low", tools: ["Read", "Grep", "Glob", "Bash"], max_turns: "8" },
];

const PROJECTS: Project[] = [
  { id: 1, name: "practicas-daw", path: "C:\\Users\\alumno\\proyectos\\practicas-daw", created: T0 - 86400 * 3 },
  { id: 2, name: "tienda-php", path: "C:\\Users\\alumno\\proyectos\\tienda-php", created: T0 - 86400 * 9 },
];

const contract = (summary: string, files: string[] = [], verified = "none") => ({ status: "ok", summary, files_changed: files, verified, issues: [] });

let TASKS: Task[] = [
  {
    id: 5, project_id: 1, task: "Crea calc.py con suma y division (division entre cero lanza ValueError), escribe pruebas y revisa el código.",
    mode: "cadena", status: "ok", options: {}, created: T0 - 1500, finished: T0 - 1468,
    decision: { mode: "cadena", steps: ["developer", "pruebas", "tester", "pruebas", "code-reviewer"], level: 2, daw_mode: null, files: ["calc.py"], reasons: ["la tarea pide escribir o cambiar código", "pide pruebas", "pide revisión (se le pasa el diff)", "nivel 2"] },
    usage: { "claude-haiku-5-5": { context: 54937, output: 6079, calls: 3 } },
    result: {
      ok: true, stopped: "", notices: [], files: ["calc.py", "tests/test_calc.py"],
      tests: [{ ok: true, output: "Ran 7 tests in 0.002s\n\nOK" }, { ok: true, output: "Ran 7 tests in 0.002s\n\nOK" }],
      escalations: [], agents_used: { developer: 1, tester: 1, "code-reviewer": 1 }, cached: null,
      contract: { status: "ok", summary: "calc.py implementa suma y division con ValueError para divisor cero; las pruebas cubren los casos pedidos y pasan.", files_changed: ["calc.py", "tests/test_calc.py"], verified: "executed", issues: [{ file: "calc.py", line: 9, severity: "baja", msg: "Falta docstring en division()" }] },
      text: "", denials: [], cost_estimate_usd: 0.0056, versions: { before: "demo-antes", after: "demo-despues" },
      runs: [
        { agent: "developer", ok: true, usage: { "claude-haiku-5-5": { context: 32410, output: 1459 } }, error: "", duration_ms: 8263 },
        { agent: "tester", ok: true, usage: { "claude-haiku-5-5": { context: 15680, output: 2059 } }, error: "", duration_ms: 9968 },
        { agent: "code-reviewer", ok: true, usage: { "claude-haiku-5-5": { context: 6847, output: 2561 } }, error: "", duration_ms: 11578 },
      ],
    },
  },
  {
    id: 4, project_id: 1, task: "Audita la seguridad de login.php", mode: "directo", status: "ok", options: {}, created: T0 - 5200, finished: T0 - 5180,
    decision: { mode: "directo", steps: ["security-auditor"], level: 2, daw_mode: null, files: ["login.php"], reasons: ["intención de auditar seguridad", "nivel 2"] },
    usage: { "claude-sonnet-5-5": { context: 9120, output: 1830, calls: 1 } },
    result: {
      ok: true, stopped: "", notices: [], files: [], tests: [], escalations: [], agents_used: { "security-auditor": 1 }, cached: null,
      contract: { status: "ok", summary: "2 hallazgos: consulta SQL concatenada y sesión sin regenerar tras el login.", files_changed: [], verified: "inspected", issues: [
        { file: "login.php", line: 14, severity: "alta", msg: "Consulta SQL con $_POST concatenado: usa una consulta preparada." },
        { file: "login.php", line: 22, severity: "media", msg: "Falta session_regenerate_id(true) tras autenticar." },
      ] }, text: "", denials: [], cost_estimate_usd: 0.004, runs: [{ agent: "security-auditor", ok: true, usage: { "claude-sonnet-5-5": { context: 9120, output: 1830 } }, error: "", duration_ms: 14200 }],
    },
  },
  {
    id: 3, project_id: 1, task: "Explica en 3 frases qué es una cookie en PHP", mode: "caché", status: "ok", options: {}, created: T0 - 7300, finished: T0 - 7300,
    decision: { mode: "directo", steps: ["tutor"], level: 1, daw_mode: null, files: [], reasons: ["pregunta de explicación", "nivel 1"] },
    usage: {}, result: { ok: true, stopped: "", notices: ["Resultado reutilizado: nada ha cambiado desde entonces (0 tokens)."], files: [], tests: [], escalations: [], agents_used: {}, cached: {}, contract: contract("Una cookie es un dato que el servidor envía con Set-Cookie, el navegador reenvía en cada petición y PHP lee desde $_COOKIE."), text: "", denials: [], cost_estimate_usd: 0, runs: [] },
  },
  {
    id: 2, project_id: 1, task: "Refactoriza todo el proyecto para usar POO", mode: "bloqueada", status: "bloqueada", options: {}, created: T0 - 9000, finished: T0 - 9000,
    decision: { mode: "cadena", steps: ["developer", "pruebas"], level: 3, daw_mode: null, files: [], reasons: ["la tarea pide escribir o cambiar código", "nivel 3"] },
    usage: {}, result: { ok: false, stopped: "No se ha lanzado: tarea grande (nivel 3, 46 archivos de código en el proyecto).", notices: ["Tarea grande (nivel 3, 46 archivos de código en el proyecto). Considera dividirla, o repite con --confirmar."], files: [], tests: [], escalations: [], agents_used: {}, cached: null, contract: null, text: "", denials: [], cost_estimate_usd: 0, runs: [] },
  },
];

// Actividad registrada en la prueba real de la fase 5 (tiempos y pasos reales).
const ev = (dt: number, agent: string, kind: string, detail: string): StepEvent => ({ t: T0 - 1500 + dt, agent, kind, detail });
const CALC_EVENTS: StepEvent[] = [
  ev(0, "enrutador", "route", "cadena: developer → pruebas → tester → pruebas → code-reviewer | pide pruebas; pide revisión; nivel 2"),
  ev(0, "developer", "model", "haiku, esfuerzo medium"),
  ev(0.4, "developer", "start", "claude-haiku-5-5"),
  ev(1.7, "developer", "tool", "Glob **/{calc.py,test_calc.py}"),
  ev(3.2, "developer", "tool", "Write calc.py"),
  ev(4.8, "developer", "tool", "Write tests/test_calc.py"),
  ev(6.1, "developer", "tool", "Bash python -m py_compile calc.py tests/test_calc.py"),
  ev(6.3, "cuota", "quota", "allowed"),
  ev(8.6, "developer", "done", "ok"),
  ev(9.3, "app", "tests", "pruebas OK (EJECUTADO)"),
  ev(9.3, "tester", "model", "haiku, esfuerzo medium"),
  ev(9.7, "tester", "start", "claude-haiku-5-5"),
  ev(14.7, "tester", "tool", "Write tests/test_calc.py"),
  ev(19.6, "tester", "done", "ok"),
  ev(20.3, "app", "tests", "pruebas OK (EJECUTADO)"),
  ev(20.4, "code-reviewer", "model", "haiku, esfuerzo medium"),
  ev(20.7, "code-reviewer", "start", "claude-haiku-5-5"),
  ev(32.2, "code-reviewer", "done", "ok"),
];

const DEMO_ANSWER = "Para usar sesiones en PHP llama a session_start() al principio del script, antes de imprimir nada.\n\nDespués guardas y lees datos en el array $_SESSION:\n\n```php\n<?php\nsession_start();\n$_SESSION[\"usuario\"] = \"ana\";\necho $_SESSION[\"usuario\"];\n```\n\nPara cerrarla: session_unset() y session_destroy().";

const HEALTH: Health = {
  claude: { found: true, version: "2.1.348 (Claude Code)", logged_in: true, plan: "pro", api_key_in_env: false },
  quota: { level: "libre", pct: 23, message: "Cuota de 5 h al 23 %.", resets_at: Math.round(T0 + 3 * 3600) },
  busy: false,
};

function usage(): Usage {
  const u: Usage = { tasks: TASKS.length, cached_tasks: 0, escalations: 0, cost_estimate_usd: 0, by_model: {}, by_agent: {}, by_day: {} };
  const days = ["2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15", "2026-12-16"];
  [18200, 61300, 9400, 132800, 0].forEach((c, i) => (u.by_day[days[i]] = { context: c, output: Math.round(c * 0.09) }));
  for (const t of TASKS) {
    if (t.result?.cached) u.cached_tasks++;
    u.cost_estimate_usd += t.result?.cost_estimate_usd ?? 0;
    for (const [m, v] of Object.entries(t.usage ?? {})) {
      const x = (u.by_model[m] ??= { calls: 0, context: 0, output: 0 });
      x.calls += v.calls; x.context += v.context; x.output += v.output;
      u.by_day["2026-12-16"].context += v.context; u.by_day["2026-12-16"].output += v.output;
    }
    for (const [a, n] of Object.entries(t.result?.agents_used ?? {})) u.by_agent[a] = (u.by_agent[a] ?? 0) + n;
  }
  return u;
}

type Listener = (m: { type: string; task?: Task; task_id?: number; practice?: Practice } & Partial<StepEvent>) => void;
const listeners = new Set<Listener>();
const emit: Listener = (m) => listeners.forEach((l) => l(m));
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

function decide(task: string): Explain {
  const t = task.toLowerCase();
  const code = /(crea|añade|corrige|arregla|implementa|refactoriza|optimiza)/.test(t);
  const steps = /audita|segur/.test(t) ? ["security-auditor"]
    : code ? ["developer", "pruebas", ...(/prueba|test/.test(t) ? ["tester", "pruebas"] : []), ...(/rev[ií]s/.test(t) ? ["code-reviewer"] : [])]
    : /diseñ|arquitect/.test(t) ? ["architect"] : ["tutor"];
  const models: Explain["models"] = {};
  steps.filter((s) => s !== "pruebas").forEach((s) => (models[s] = { model: s === "security-auditor" ? "sonnet" : "haiku", effort: "low", notes: [] }));
  return { mode: steps.length > 1 ? "cadena" : "directo", steps, level: code ? 2 : 1, daw_mode: /práctica|practica/.test(t) ? "practica" : null, files: [], reasons: [code ? "la tarea pide escribir o cambiar código" : "pregunta o consulta", `nivel ${code ? 2 : 1}`], models, preflight: { ok: true, messages: [HEALTH.quota.message] } };
}

async function simulate(task: Task, d: Explain) {
  const step = (agent: string, kind: string, detail: string) => emit({ type: "step", task_id: task.id, t: now(), agent, kind, detail });
  task.status = "ejecutando"; emit({ type: "task", task: { ...task } });
  step("enrutador", "route", `${d.mode}: ${d.steps.join(" → ")} | ${d.reasons.join("; ")}`);
  const runs: TaskResult["runs"] = [];
  let ctx = 0;
  for (const s of d.steps) {
    await wait(700);
    if (s === "pruebas") { step("app", "tests", "pruebas OK (EJECUTADO)"); continue; }
    const m = d.models[s]?.model ?? "haiku";
    step(s, "model", `${m}, esfuerzo low`);
    step(s, "start", `claude-${m}-5-5`);
    await wait(600);
    if (s === "developer") { step(s, "tool", "Write src/validacion.php"); await wait(500); step(s, "tool", "Bash php -l src/validacion.php"); }
    if (s === "tester") step(s, "tool", "Write tests/ValidacionTest.php");
    if (s === "tutor") step("cuota", "quota", "allowed");
    await wait(700);
    step(s, "done", "ok");
    const c = s === "developer" ? 18400 : s === "tester" ? 12100 : s === "code-reviewer" ? 6300 : 4250;
    ctx += c;
    runs.push({ agent: s, ok: true, usage: { [`claude-${m}-5-5`]: { context: c, output: Math.round(c * 0.1) } }, error: "", duration_ms: 2000 });
  }
  task.status = "ok"; task.mode = d.mode; task.finished = now();
  task.usage = { "claude-haiku-5-5": { context: ctx, output: Math.round(ctx * 0.1), calls: runs.length } };
  task.result = { ok: true, stopped: "", notices: [], files: d.steps.includes("developer") ? ["src/validacion.php"] : [], tests: d.steps.includes("pruebas") ? [{ ok: true, output: "OK (4 tests)" }] : [], escalations: [], agents_used: Object.fromEntries(runs.map((r) => [r.agent, 1])), cached: null, contract: contract(d.steps.includes("tutor") ? "Explicado cómo abrir una sesión, sin crear archivos." : "Cambios hechos y pruebas en verde.", [], d.steps.includes("pruebas") ? "executed" : "none"), text: d.steps.includes("tutor") ? DEMO_ANSWER : "", denials: [], cost_estimate_usd: 0.002, runs,
    versions: d.steps.includes("developer") ? { before: "demo-antes", after: "demo-despues" } : undefined };
  TASKS = [task, ...TASKS.filter((x) => x.id !== task.id)];
  emit({ type: "task", task: { ...task } });
}

// --- prácticas
TASKS = [...demoPracticeTasks(6), ...TASKS];
const PRACTICES = DEMO_PRACTICES;
const withAgents = (p: Practice): Practice => (p.plan ? { ...p, plan: { ...p.plan, sections: p.plan.sections.map((s) => ({
  ...s, agent: p.mode === "desarrollo" && (s.kind === "codigo" || s.kind === "sql") ? "developer" : "tutor" })) } } : p);
const NAMES: Record<PracticeAction, string> = { analizar: "Analizar el enunciado", pista: "Pista del apartado", revisar: "Revisar mi código", resolver: "Resolver el apartado", completa: "Resolver la práctica completa", explicar: "Explicar el resultado", probar: "Ejecutar las pruebas (0 tokens)" };

async function practiceTask(p: Practice, action: PracticeAction, section?: string) {
  const t: Task = { id: Math.max(...TASKS.map((x) => x.id)) + 1, project_id: p.project_id, task: `[Práctica: ${p.title}] ${NAMES[action]}${section ? ` ${section}` : ""}`,
    mode: "práctica", status: "ejecutando", options: { practice: p.id, action, section }, decision: null, result: null, usage: null, created: now(), finished: null };
  TASKS = [t, ...TASKS];
  emit({ type: "task", task: { ...t } });
  const step = (agent: string, kind: string, detail: string) => emit({ type: "step", task_id: t.id, t: now(), agent, kind, detail });
  const agents: string[] = action === "completa" ? ["developer", "code-reviewer", "tutor"] : action === "revisar" ? ["code-reviewer"] : action === "probar" ? [] : ["tutor"];
  step("app", "route", `práctica en modo ${p.mode}: ${action}${section ? `, apartado ${section}` : ""}`);
  for (const a of agents) {
    await wait(500); step(a, "model", "haiku, esfuerzo low"); step(a, "start", "claude-haiku-5-5");
    await wait(900);
    if (action === "resolver") step(a, "tool", `Write practicas/${p.slug}/logout.php`);
    step(a, "done", "ok");
  }
  if (action === "resolver" || action === "probar") { await wait(400); step("app", "tests", "pruebas OK (EJECUTADO)"); }
  if (action === "analizar") {
    const base = PRACTICES.find((x) => x.id === 2)!.plan!;
    p.plan = { ...base, title: p.title, sections: base.sections.map((s) => ({ ...s, status: "pendiente" })) };
    p.status = "lista"; p.test_command = base.suggested_test_command;
  } else if (p.plan && section) {
    const s = p.plan.sections.find((x) => x.id === section);
    if (s) s.status = action === "resolver" ? "hecho" : action === "pista" ? (s.status === "pendiente" ? "con_pista" : s.status) : "revisado";
    if (p.status === "lista") p.status = "en_curso";
  } else if (action === "completa" || action === "explicar") {
    p.plan?.sections.forEach((s) => (s.status = "hecho")); p.status = "terminada";
  }
  t.status = "ok"; t.finished = now();
  t.usage = agents.length ? { "claude-haiku-5-5": { context: 4300 * agents.length, output: 500, calls: agents.length } } : {};
  t.result = { ok: true, stopped: "", notices: [], files: action === "resolver" ? [`practicas/${p.slug}/logout.php`] : [],
    tests: action === "resolver" || action === "probar" ? [{ ok: true, output: `No syntax errors detected in ${p.test_command?.split(" ").pop()}` }] : [], escalations: [],
    agents_used: Object.fromEntries(agents.map((a) => [a, 1])), cached: null,
    contract: { status: "ok", summary: action === "analizar" ? `${p.plan?.sections.length} apartados y ${p.plan?.requirements.length} requisitos.` : "Hecho.", files_changed: [], verified: "none", issues: [] },
    text: DEMO_SOLVE[action] ?? "", denials: [], cost_estimate_usd: 0.002, runs: [] };
  TASKS = [t, ...TASKS.filter((x) => x.id !== t.id)];
  emit({ type: "task", task: { ...t } });
  emit({ type: "practice", practice: withAgents(p) });
  return t;
}

const AUDIT = [
  { id: 9, t: now() - 120, kind: "permiso_concedido", detail: "[dependencias] python -m pip install -r requirements.txt", project_id: 1 },
  { id: 8, t: now() - 130, kind: "permiso_pedido", detail: "[dependencias] python -m pip install -r requirements.txt", project_id: 1 },
  { id: 7, t: now() - 600, kind: "comando_bloqueado", detail: "powershell -c Get-ChildItem (la terminal no abre otras consolas)", project_id: 1 },
  { id: 6, t: now() - 900, kind: "version_guardada", detail: "c3a1f0e Login con sesiones", project_id: 1 },
  { id: 5, t: now() - 1500, kind: "archivo_modificado", detail: "login.php", project_id: 1 },
  { id: 4, t: now() - 2400, kind: "pruebas_permitidas", detail: "Login con sesiones en PHP: php -l practicas/login-sesiones/login.php", project_id: 1 },
  { id: 3, t: now() - 3600, kind: "acceso_rechazado", detail: "403 en /api/projects", project_id: null },
  { id: 2, t: now() - 7200, kind: "sesion_iniciada", detail: "con el enlace de arranque", project_id: null },
  { id: 1, t: now() - 86400, kind: "proyecto_añadido", detail: "C:\\Users\\alumno\\proyectos\\practicas-daw", project_id: 1 },
];

export const demoApi = {
  ...demoFs,
  audit: async () => AUDIT,
  ...makeDemoTerminal((m) => emit(m as Parameters<Listener>[0])),
  practices: async (pid: number) => PRACTICES.filter((p) => p.project_id === pid).map(withAgents),
  createPractice: async (pid: number, b: NewPractice) => {
    const title = b.title || b.file_name?.replace(/\.[^.]+$/, "") || "Práctica";
    const p: Practice = { id: Math.max(...PRACTICES.map((x) => x.id)) + 1, project_id: pid, title, slug: title.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
      mode: b.mode, status: "analizando", source: "", plan: null, test_command: null, tests_allowed: 0, created: now(), updated: now() };
    PRACTICES.unshift(p);
    const task = practiceTask(p, "analizar");
    return { practice: p, task: await Promise.race([task, wait(30).then(() => TASKS[0])]) };
  },
  patchPractice: async (id: number, b: { mode?: DawMode; test_command?: string; tests_allowed?: boolean }) => {
    const p = PRACTICES.find((x) => x.id === id)!;
    if (b.mode) p.mode = b.mode;
    if (b.test_command !== undefined) { p.test_command = b.test_command; p.tests_allowed = 0; }
    if (b.tests_allowed !== undefined) p.tests_allowed = b.tests_allowed ? 1 : 0;
    return withAgents(p);
  },
  runPractice: async (id: number, b: { action: PracticeAction; section?: string }) => {
    const p = PRACTICES.find((x) => x.id === id)!;
    practiceTask(p, b.action, b.section);
    await wait(30);
    return TASKS[0];
  },
  removePractice: async (id: number) => { const i = PRACTICES.findIndex((p) => p.id === id); if (i >= 0) PRACTICES.splice(i, 1); return { removed: id }; },
  health: async () => HEALTH,
  defaults: async () => ({ project_base: "C:\\Users\\alumno\\Desktop", sep: "\\" }),
  agents: async () => AGENTS,
  projects: async () => PROJECTS,
  addProject: async (b: { path: string; name?: string }) => {
    const p = { id: PROJECTS.length + 1, name: b.name || b.path.split(/[\\/]/).pop() || "proyecto", path: b.path, created: now() };
    PROJECTS.unshift(p);
    return p;
  },
  removeProject: async (id: number) => { const i = PROJECTS.findIndex((p) => p.id === id); if (i >= 0) PROJECTS.splice(i, 1); return { removed: id }; },
  explain: async (_pid: number, b: { task: string }) => decide(b.task),
  tasks: async (pid: number) => TASKS.filter((t) => t.project_id === pid),
  allTasks: async () => TASKS,
  task: async (id: number) => {
    const t = TASKS.find((x) => x.id === id)!;
    return { ...t, events: t.id === 5 ? CALC_EVENTS : t.events ?? [] };
  },
  launch: async (pid: number, b: NewTask) => {
    const t: Task = { id: Math.max(...TASKS.map((x) => x.id)) + 1, project_id: pid, task: b.task, mode: null, status: "en_cola", options: {}, decision: null, result: null, usage: null, created: now(), finished: null };
    const d = decide(b.task);
    t.decision = { mode: d.mode, steps: d.steps, level: d.level, daw_mode: d.daw_mode, files: [], reasons: d.reasons };
    TASKS = [t, ...TASKS];
    simulate(t, d);
    return t;
  },
  cancel: async () => ({ cancelling: true }),
  usage: async () => usage(),
  subscribe: (l: Listener) => { listeners.add(l); return () => { listeners.delete(l); }; },
};
