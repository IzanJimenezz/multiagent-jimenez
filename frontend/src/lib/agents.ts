// Identidad visual de cada agente: su color de señal y cómo se nombra en la interfaz.
import type { Model, StepEvent, Task } from "./api";

export interface AgentLook { label: string; color: string; role: string }

export const AGENT_LOOK: Record<string, AgentLook> = {
  developer: { label: "Developer", color: "var(--color-a-developer)", role: "Programa y corrige" },
  architect: { label: "Architect", color: "var(--color-a-architect)", role: "Diseña la estructura" },
  "code-reviewer": { label: "Reviewer", color: "var(--color-a-reviewer)", role: "Revisa los cambios" },
  tester: { label: "Tester", color: "var(--color-a-tester)", role: "Escribe pruebas" },
  tutor: { label: "Tutor", color: "var(--color-a-tutor)", role: "Explica y resuelve prácticas" },
  "security-auditor": { label: "Seguridad", color: "var(--color-a-security)", role: "Audita vulnerabilidades" },
  manager: { label: "Manager", color: "var(--color-a-manager)", role: "Coordina si se lo pides" },
  pruebas: { label: "Pruebas", color: "var(--color-a-app)", role: "Las ejecuta la app" },
  app: { label: "App", color: "var(--color-a-app)", role: "" },
  enrutador: { label: "Enrutador", color: "var(--color-a-app)", role: "" },
  cuota: { label: "Cuota", color: "var(--color-a-app)", role: "" },
};

export const AGENT_ORDER = ["developer", "tester", "code-reviewer", "tutor", "architect", "security-auditor", "manager"];

export function look(agent: string): AgentLook {
  return AGENT_LOOK[agent] ?? { label: agent, color: "var(--color-muted)", role: "" };
}

export const MODEL_COLOR: Record<Model, string> = {
  haiku: "var(--color-m-haiku)",
  sonnet: "var(--color-m-sonnet)",
  opus: "var(--color-m-opus)",
};

export function modelFromId(id: string): Model | null {
  if (id.includes("haiku")) return "haiku";
  if (id.includes("sonnet")) return "sonnet";
  if (id.includes("opus")) return "opus";
  return null;
}

export function fmtTokens(n: number): string {
  if (n >= 1000) return `${(n / 1000).toLocaleString("es-ES", { maximumFractionDigits: n >= 100000 ? 0 : 1 })} k`;
  return n.toLocaleString("es-ES");
}

export function fmtTime(ts: number): string {
  return new Date(ts * 1000).toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
}

export function fmtAgo(ts: number): string {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return "ahora";
  if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
  if (s < 86400) return `hace ${Math.floor(s / 3600)} h`;
  return new Date(ts * 1000).toLocaleDateString("es-ES", { day: "numeric", month: "short" });
}

export const STATUS_TEXT: Record<string, { text: string; color: string }> = {
  en_cola: { text: "En cola", color: "var(--color-muted)" },
  ejecutando: { text: "En marcha", color: "var(--color-a-developer)" },
  ok: { text: "Hecha", color: "var(--color-ok)" },
  revisar: { text: "Revisar", color: "var(--color-warn)" },
  bloqueada: { text: "Frenada", color: "var(--color-warn)" },
  cancelada: { text: "Cancelada", color: "var(--color-muted)" },
  error: { text: "Error", color: "var(--color-bad)" },
  interrumpida: { text: "Interrumpida", color: "var(--color-muted)" },
};

// Modelo que usó cada agente en una tarea (de los datos reales de cada ejecución).
export function modelsOf(t: Task, events: StepEvent[] = []): Record<string, string> {
  const m: Record<string, string> = {};
  for (const e of events) if (e.kind === "model") m[e.agent] = modelFromId(e.detail) ?? m[e.agent] ?? "";
  for (const r of t.result?.runs ?? []) {
    const id = Object.keys(r.usage)[0];
    if (id && !m[r.agent]) m[r.agent] = modelFromId(id) ?? "";
  }
  return m;
}
