import { AgentGlyph, ModelBadge } from "../components/ui";
import { AGENT_ORDER, look } from "../lib/agents";
import { useStore } from "../lib/store";

// Límites que impone el filtro de seguridad (guard.py) a cada agente.
const LIMITS: Record<string, string> = {
  developer: "Escribe en todo el proyecto salvo .claude/ y .env. Sin instalar dependencias ni comandos destructivos.",
  architect: "Solo escribe en docs/.",
  "code-reviewer": "Solo lectura. En la terminal, únicamente git diff, status, log y show.",
  tester: "Solo escribe en tests/ y solo ejecuta comandos de pruebas.",
  tutor: "Solo escribe en practicas/.",
  "security-auditor": "Solo lectura. En la terminal, únicamente git diff, status, log y show.",
  manager: "No edita ni ejecuta. Solo puede delegar en los otros seis.",
};

export function Agentes() {
  const { agents, usage } = useStore();
  const byId = Object.fromEntries(agents.map((a) => [a.id, a]));
  return (
    <div className="mx-auto max-w-[1240px]">
      <h1 className="text-[clamp(26px,3vw,34px)] font-bold tracking-[-0.02em]">Agentes</h1>
      <p className="mt-2 max-w-[66ch] text-[15px] text-muted">
        Cada uno es un subagente nativo de Claude Code con instrucciones cortas, sus propias herramientas y un modelo base.
        La app puede subirlo de Haiku a Sonnet una sola vez si una tarea lo necesita.
      </p>
      <ul className="mt-8 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {AGENT_ORDER.filter((id) => byId[id]).map((id) => {
          const a = byId[id];
          const l = look(id);
          return (
            <li key={id} className="flex flex-col gap-4 rounded-xl bg-panel p-5" style={{ boxShadow: `inset 3px 0 0 ${l.color}` }}>
              <div className="flex items-center gap-3">
                <AgentGlyph agent={id} size={44} />
                <div className="min-w-0">
                  <p className="text-[17px] font-semibold leading-tight">{l.label}</p>
                  <p className="font-mono text-[12px] text-faint">{id}</p>
                </div>
                <div className="ml-auto"><ModelBadge model={a.model} /></div>
              </div>
              <p className="text-[14px] leading-relaxed text-fg/90">{a.description}</p>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-[13px]">
                <dt className="text-muted">Herramientas</dt>
                <dd className="flex flex-wrap gap-1.5">{a.tools.map((t) => <span key={t} className="rounded bg-panel-2 px-1.5 py-0.5 font-mono text-[11.5px]">{t}</span>)}</dd>
                <dt className="text-muted">Límites</dt>
                <dd className="text-fg/85">{LIMITS[id]}</dd>
                <dt className="text-muted">Pasos máx.</dt>
                <dd>{a.max_turns ?? "—"}, esfuerzo {a.effort === "low" ? "bajo" : a.effort}</dd>
                <dt className="text-muted">Usos</dt>
                <dd>{usage?.by_agent[id] ?? 0}</dd>
              </dl>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
