// Cliente de la API local. El token llega una vez en la URL (?token=), se guarda en
// sessionStorage y se borra de la barra de direcciones.

const KEY = "cmm-token";

export function readToken(): string | null {
  const url = new URL(window.location.href);
  const fromUrl = url.searchParams.get("token");
  if (fromUrl) {
    sessionStorage.setItem(KEY, fromUrl);
    url.searchParams.delete("token");
    window.history.replaceState({}, "", url.pathname + url.search + url.hash);
    return fromUrl;
  }
  return sessionStorage.getItem(KEY);
}

/** Código de un solo uso de la URL de arranque: se quita de la barra de direcciones al leerlo. */
export function takeLoginCode(): string | null {
  const url = new URL(window.location.href);
  const code = url.searchParams.get("code");
  if (code) {
    url.searchParams.delete("code");
    window.history.replaceState({}, "", url.pathname + url.search + url.hash);
  }
  return code;
}

export async function redeemLoginCode(code: string): Promise<boolean> {
  const res = await fetch("/api/session", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) });
  if (!res.ok) return false;
  const { token } = await res.json();
  sessionStorage.setItem(KEY, token);
  return true;
}

export function saveToken(t: string) {
  sessionStorage.setItem(KEY, t.trim());
}

export function forgetToken() {
  sessionStorage.removeItem(KEY);
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public body: Record<string, unknown> = {}) {
    super(message);
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = sessionStorage.getItem(KEY) ?? "";
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(init.headers || {}) },
  });
  if (!res.ok) {
    let msg = res.statusText;
    let body: Record<string, unknown> = {};
    try {
      body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* respuesta sin JSON */
    }
    throw new ApiError(res.status, msg, body);
  }
  return res.json() as Promise<T>;
}

// --- Tipos que devuelve el backend
export type Model = "haiku" | "sonnet" | "opus";
export type Profile = "ahorro" | "automatico" | "calidad";

export interface Health {
  claude: { found: boolean; version: string | null; logged_in: boolean | null; plan: string | null; api_key_in_env: boolean; error?: string };
  quota: Quota;
  busy: boolean;
}
export interface Quota {
  level: "libre" | "sin_datos" | "solo_haiku" | "confirmar" | "detener";
  pct: number | null;
  message: string;
  resets_at: number | null;
}
export interface Agent { id: string; description: string; model: string; effort: string; tools: string[]; max_turns?: string }
export interface Project { id: number; name: string; path: string; created: number }
export interface Contract { status?: string; summary?: string; files_changed?: string[]; verified?: string; issues?: { file?: string; line?: number; severity?: string; msg?: string }[] }
export interface TaskResult {
  ok: boolean; stopped: string; notices: string[]; files: string[];
  tests: { ok: boolean; output: string }[];
  escalations: { agent: string; from: string; to: string; reason: string }[];
  agents_used: Record<string, number>; cached: unknown; contract: Contract | null; text: string;
  denials: { tool: string; input: string }[]; cost_estimate_usd: number;
  runs: { agent: string; ok: boolean; usage: Record<string, { context: number; output: number }>; error: string; duration_ms: number }[];
  error?: string;
  versions?: { before: string | null; after: string | null };
}
export interface Decision { mode: string; steps: string[]; level: number; daw_mode: string | null; files: string[]; reasons: string[] }
export interface Task {
  id: number; project_id: number; task: string; mode: string | null; status: string;
  options: Record<string, unknown>; decision: Decision | null; result: TaskResult | null;
  usage: Record<string, { context: number; output: number; calls: number }> | null; created: number; finished: number | null;
  events?: StepEvent[];
}
export interface StepEvent { t: number; agent: string; kind: string; detail: string; task_id?: number }
export interface Explain extends Decision {
  models: Record<string, { model: Model; effort: string; notes: string[] }>;
  preflight: { ok: boolean; messages: string[] };
}
export interface Usage {
  tasks: number; cached_tasks: number; escalations: number; cost_estimate_usd: number;
  by_model: Record<string, { calls: number; context: number; output: number }>;
  by_agent: Record<string, number>; by_day: Record<string, { context: number; output: number }>;
}
export interface FsEntry { name: string; path: string; type: "dir" | "file"; size: number | null; status: string | null; read_only: boolean }
export interface FsFile { path: string; size: number; too_big: boolean; binary: boolean; text: string | null; sha: string | null; eol?: string; ref?: string | null; read_only?: boolean }
export interface DiffLine { t: "+" | "-" | " "; text: string; o: number | null; n: number | null }
export interface DiffFile { path: string; old_path: string | null; status: string; added: number; removed: number; binary: boolean; hunks: { header: string; lines: DiffLine[] }[] }
export interface Diff { base: string; target: string; truncated: boolean; files: DiffFile[] }
export interface Commit { hash: string; short: string; author: string; time: number; message: string }
export interface GitInfo { repo: boolean; branch: string | null; changes: { path: string; status: string }[]; commits: Commit[] }

export type DawMode = "aprendizaje" | "practica" | "desarrollo";
export type PracticeAction = "analizar" | "pista" | "revisar" | "resolver" | "completa" | "explicar" | "probar";
export interface Section { id: string; title: string; description: string; kind: "codigo" | "sql" | "teoria" | "diseno"; status: string; agent?: string }
export interface Plan {
  title: string; language: string; requirements: string[];
  knowledge: { concept: string; module: string }[]; sections: Section[]; suggested_test_command: string | null;
}
export interface Practice {
  id: number; project_id: number; title: string; slug: string; mode: DawMode; status: string; source: string;
  plan: Plan | null; test_command: string | null; tests_allowed: number; created: number; updated: number;
}
export interface NewPractice { title?: string; mode: DawMode; text?: string; file_name?: string; file_b64?: string; profile?: Profile }

export type CmdCategory = "normal" | "dependencias" | "peligroso" | "bloqueado";
export interface CmdError { file: string; line: number; message: string; kind: string }
export interface CommandRun {
  id: number; project_id: number; command: string; cwd: string; category: CmdCategory; reasons: string[]; confirmed: number;
  background: number; status: string; exit_code: number | null; output: string | null; errors: CmdError[] | null;
  url: string | null; notes: string[] | null; started: number; finished: number | null;
}
export interface RunTarget { label: string; command: string; background: boolean; kind: string }
export interface DepTarget { label: string; command: string; file: string; installed: boolean | null }
export interface TerminalInfo { targets: { run: RunTarget[]; deps: DepTarget[]; venv: boolean }; running: CommandRun[]; history: CommandRun[] }
export interface Confirmation { needs_confirmation: true; category: CmdCategory; reasons: string[]; command: string; cwd: string; background: boolean; token: string; expires_in: number }
export interface NewCommand { command: string; cwd?: string; stdin?: string; background?: boolean; timeout?: number; confirm?: string }

export interface AuditEntry { id: number; t: number; kind: string; detail: string; project_id: number | null }

export interface NewTask {
  task: string; profile?: Profile; agent?: string; coordinated?: boolean; allow_opus?: boolean; confirm?: boolean; no_cache?: boolean;
}

export const api = {
  health: () => call<Health>("/api/health"),
  defaults: () => call<{ project_base: string; sep: string }>("/api/defaults"),
  agents: () => call<Agent[]>("/api/agents"),
  projects: () => call<Project[]>("/api/projects"),
  addProject: (b: { path: string; name?: string; create?: boolean; test_command?: string }) =>
    call<Project>("/api/projects", { method: "POST", body: JSON.stringify(b) }),
  removeProject: (id: number) => call<{ removed: number }>(`/api/projects/${id}`, { method: "DELETE" }),
  explain: (pid: number, b: { task: string; profile?: Profile; allow_opus?: boolean }) =>
    call<Explain>(`/api/projects/${pid}/explain`, { method: "POST", body: JSON.stringify(b) }),
  tasks: (pid: number) => call<Task[]>(`/api/projects/${pid}/tasks`),
  allTasks: () => call<Task[]>("/api/tasks"),
  task: (id: number) => call<Task>(`/api/tasks/${id}`),
  launch: (pid: number, b: NewTask) => call<Task>(`/api/projects/${pid}/tasks`, { method: "POST", body: JSON.stringify(b) }),
  cancel: (id: number) => call<{ cancelling: boolean }>(`/api/tasks/${id}/cancel`, { method: "POST" }),
  usage: () => call<Usage>("/api/usage"),
  // Archivos y versiones (fase 9)
  list: (pid: number, path = "") => call<{ path: string; entries: FsEntry[] }>(`/api/projects/${pid}/fs?path=${encodeURIComponent(path)}`),
  readFile: (pid: number, path: string, ref?: string) =>
    call<FsFile>(`/api/projects/${pid}/fs/file?path=${encodeURIComponent(path)}${ref ? `&ref=${ref}` : ""}`),
  saveFile: (pid: number, path: string, content: string, base_sha: string | null) =>
    call<{ path: string; sha: string }>(`/api/projects/${pid}/fs/file`, { method: "PUT", body: JSON.stringify({ path, content, base_sha }) }),
  createFile: (pid: number, path: string, content = "") =>
    call<{ path: string; sha: string }>(`/api/projects/${pid}/fs/file`, { method: "POST", body: JSON.stringify({ path, content }) }),
  createDir: (pid: number, path: string) => call<{ path: string }>(`/api/projects/${pid}/fs/dir`, { method: "POST", body: JSON.stringify({ path }) }),
  git: (pid: number) => call<GitInfo>(`/api/projects/${pid}/git`),
  diff: (pid: number, path?: string, base = "HEAD") =>
    call<Diff>(`/api/projects/${pid}/git/diff?base=${base}${path ? `&path=${encodeURIComponent(path)}` : ""}`),
  fileLog: (pid: number, path: string) => call<Commit[]>(`/api/projects/${pid}/git/log?path=${encodeURIComponent(path)}`),
  commit: (pid: number, message: string) => call<Commit>(`/api/projects/${pid}/git/commit`, { method: "POST", body: JSON.stringify({ message }) }),
  taskDiff: (tid: number) => call<Diff>(`/api/tasks/${tid}/diff`),
  // Prácticas DAW (fase 10)
  practices: (pid: number) => call<Practice[]>(`/api/projects/${pid}/practices`),
  createPractice: (pid: number, b: NewPractice) =>
    call<{ practice: Practice; task: Task }>(`/api/projects/${pid}/practices`, { method: "POST", body: JSON.stringify(b) }),
  patchPractice: (id: number, b: { mode?: DawMode; test_command?: string; tests_allowed?: boolean }) =>
    call<Practice>(`/api/practices/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  runPractice: (id: number, b: { action: PracticeAction; section?: string; profile?: Profile; allow_opus?: boolean }) =>
    call<Task>(`/api/practices/${id}/run`, { method: "POST", body: JSON.stringify(b) }),
  removePractice: (id: number) => call<{ removed: number }>(`/api/practices/${id}`, { method: "DELETE" }),
  audit: (project?: number) => call<AuditEntry[]>(`/api/audit?limit=100${project ? `&project=${project}` : ""}`),
  // Terminal (fase 11)
  terminal: (pid: number) => call<TerminalInfo>(`/api/projects/${pid}/terminal`),
  runCommand: (pid: number, b: NewCommand) => call<CommandRun>(`/api/projects/${pid}/terminal`, { method: "POST", body: JSON.stringify(b) }),
  getCommand: (id: number) => call<CommandRun>(`/api/terminal/${id}`),
  stopCommand: (id: number) => call<{ stopping: number }>(`/api/terminal/${id}/stop`, { method: "POST" }),
};

export function wsUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/ws?token=${encodeURIComponent(sessionStorage.getItem(KEY) ?? "")}`;
}
