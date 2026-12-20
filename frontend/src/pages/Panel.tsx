import { useMemo } from "react";
import { RouteRail } from "../components/RouteRail";
import { AgentGlyph, Empty, Lamp, ModelBadge, QuotaMeter, Section } from "../components/ui";
import type { Page } from "../components/Shell";
import { AGENT_ORDER, STATUS_TEXT, fmtAgo, fmtTime, fmtTokens, look } from "../lib/agents";
import { useStore } from "../lib/store";

// Qué agente está trabajando ahora mismo, según los eventos en directo de la tarea en marcha.
export function useActiveAgent(): string | null {
  const { running, live } = useStore();
  return useMemo(() => {
    if (!running) return null;
    const evs = live[running.id] ?? [];
    for (let i = evs.length - 1; i >= 0; i--) {
      const e = evs[i];
      if (["app", "enrutador", "cuota"].includes(e.agent)) continue;
      return e.kind === "done" ? null : e.agent;
    }
    return null;
  }, [running, live]);
}

function Channel({ id, model, uses, max, active }: { id: string; model?: string; uses: number; max: number; active: boolean }) {
  const l = look(id);
  const lit = Math.min(8, Math.round((uses / Math.max(max, 8)) * 8));
  return (
    <li className="relative flex min-w-[132px] flex-1 flex-col gap-3 overflow-hidden rounded-xl bg-panel px-4 pb-4 pt-5"
      style={{ boxShadow: active ? `inset 0 0 0 1.5px ${l.color}` : "inset 0 0 0 1px var(--color-line)" }}>
      <span className="absolute inset-x-0 top-0 h-[3px]" style={{ background: l.color, opacity: active ? 1 : 0.55 }} />
      <div className="flex items-start justify-between">
        <AgentGlyph agent={id} size={40} />
        <Lamp color={l.color} on={active} title={active ? "Trabajando" : "En espera"} />
      </div>
      <div>
        <p className="font-semibold leading-tight">{l.label}</p>
        <p className="mt-0.5 text-[12px] leading-snug text-muted">{l.role}</p>
      </div>
      <div className="mt-auto flex items-end justify-between gap-2">
        <ModelBadge model={model} small />
        <div className="flex h-10 items-end gap-[3px]" aria-label={`${uses} usos`} title={`${uses} usos`}>
          {Array.from({ length: 8 }, (_, k) => (
            <span key={k} className="w-[4px] rounded-[2px]"
              style={{ height: 6 + k * 4, background: k < lit ? l.color : "var(--color-line)", opacity: k < lit ? 0.5 + k * 0.07 : 1 }} />
          ))}
        </div>
      </div>
      <p className="text-[12px] text-muted">{active ? <span style={{ color: l.color }}>Trabajando ahora</span> : `${uses} ${uses === 1 ? "uso" : "usos"}`}</p>
    </li>
  );
}

export function Panel({ go }: { go: (p: Page) => void }) {
  const { agents, usage, health, tasks, project, running, live } = useStore();
  const active = useActiveAgent();
  const byAgent = usage?.by_agent ?? {};
  const max = Math.max(...Object.values(byAgent), 0);
  const model = Object.fromEntries(agents.map((a) => [a.id, a.model]));
  const totalCtx = Object.values(usage?.by_model ?? {}).reduce((a, m) => a + m.context, 0);
  const reset = health?.quota.resets_at;

  return (
    <div className="mx-auto flex max-w-[1240px] flex-col gap-9">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[clamp(28px,3.4vw,40px)] font-bold leading-[1.05] tracking-[-0.02em]">
            {running ? "Tus agentes están trabajando" : "Tus agentes, en espera"}
          </h1>
          <p className="mt-2 max-w-[62ch] text-[15px] text-muted">
            {running
              ? `«${running.task.slice(0, 90)}${running.task.length > 90 ? "…" : ""}»`
              : "Siete especialistas de Claude Code. Solo se activan los que una tarea necesita, con el modelo más barato que la resuelve."}
          </p>
        </div>
        <button onClick={() => go("tareas")}
          className="rounded-lg bg-a-developer px-4 py-2.5 text-sm font-semibold text-slate-ink hover:brightness-110">
          Nueva tarea
        </button>
      </header>

      <ul className="flex flex-wrap gap-3" aria-label="Agentes">
        {AGENT_ORDER.map((id) => (
          <Channel key={id} id={id} model={model[id]} uses={byAgent[id] ?? 0} max={max} active={active === id} />
        ))}
      </ul>

      {running && running.decision && (
        <Section title="Ruta de la tarea en marcha" aside={<button onClick={() => go("monitor")} className="text-sm text-a-developer hover:underline">Ver actividad</button>}>
          <div className="overflow-x-auto rounded-xl bg-panel p-5">
            <RouteRail steps={running.decision.steps} events={live[running.id]} status={running.status} />
          </div>
        </Section>
      )}

      <div className="grid gap-8 lg:grid-cols-[300px_1fr]">
        <Section title="Cuota de tu plan Pro">
          <div className="flex flex-col items-center gap-3 rounded-xl bg-panel px-5 py-6">
            <QuotaMeter quota={health?.quota} />
            <p className="text-center text-[13px] leading-snug text-muted">{health?.quota.message ?? "Cargando…"}</p>
            {reset && <p className="text-[12px] text-faint">Se reinicia a las {fmtTime(reset)}</p>}
            <dl className="mt-2 grid w-full grid-cols-2 gap-3 border-t border-line pt-4 text-center">
              <div><dt className="text-[12px] text-muted">Tokens de contexto</dt><dd className="text-lg font-semibold">{fmtTokens(totalCtx)}</dd></div>
              <div><dt className="text-[12px] text-muted">Desde caché</dt><dd className="text-lg font-semibold">{usage?.cached_tasks ?? 0}</dd></div>
            </dl>
          </div>
        </Section>

        <Section title={project ? `Últimas tareas en ${project.name}` : "Últimas tareas"}
          aside={<button onClick={() => go("tareas")} className="text-sm text-a-developer hover:underline">Ver todas</button>}>
          {tasks.length === 0 ? (
            <Empty title="Aún no hay tareas">Escribe la primera en Tareas: la app elige el agente y el modelo.</Empty>
          ) : (
            <ul className="divide-y divide-line overflow-hidden rounded-xl bg-panel">
              {tasks.slice(0, 5).map((t) => {
                const st = STATUS_TEXT[t.status] ?? { text: t.status, color: "var(--color-muted)" };
                const ctx = Object.values(t.usage ?? {}).reduce((a, u) => a + u.context, 0);
                return (
                  <li key={t.id} className="flex flex-wrap items-center gap-x-5 gap-y-3 px-5 py-4">
                    <div className="min-w-0 flex-1 basis-[260px]">
                      <p className="truncate text-[14px] font-medium">{t.task}</p>
                      <p className="mt-0.5 text-[12px] text-muted">
                        <span style={{ color: st.color }}>{st.text}</span>, {fmtAgo(t.created)}
                        {t.mode === "caché" ? ", 0 tokens" : ctx ? `, ${fmtTokens(ctx)} tokens` : ""}
                      </p>
                    </div>
                    {t.decision && <RouteRail steps={t.decision.steps} events={live[t.id]} status={t.status} compact />}
                  </li>
                );
              })}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}
