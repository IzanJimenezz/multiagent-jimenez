import { Bar, Empty, ModelBadge, Section } from "../components/ui";
import { MODEL_COLOR, fmtTokens, look, modelFromId } from "../lib/agents";
import { useStore } from "../lib/store";

function Days({ data }: { data: Record<string, { context: number; output: number }> }) {
  const days = Object.keys(data).sort().slice(-14);
  const max = Math.max(1, ...days.map((d) => data[d].context));
  const W = 1100, H = 220, pad = 56, bw = Math.min(56, (W - pad) / Math.max(1, days.length) - 18);
  return (
    <svg viewBox={`0 0 ${W} ${H + 40}`} className="w-full max-h-[300px]" role="img" aria-label="Tokens de contexto por día">
      {[0.25, 0.5, 0.75, 1].map((f) => (
        <g key={f}>
          <line x1={pad} x2={W} y1={H - f * (H - 20)} y2={H - f * (H - 20)} stroke="var(--color-line)" />
          <text x={pad - 6} y={H - f * (H - 20) + 4} textAnchor="end" fill="var(--color-faint)" style={{ font: "13px var(--font-sans)" }}>{fmtTokens(max * f)}</text>
        </g>
      ))}
      {days.map((d, i) => {
        const x = pad + 12 + i * ((W - pad - 12) / days.length);
        const h = (data[d].context / max) * (H - 20);
        return (
          <g key={d}>
            <rect x={x} y={H - h} width={bw} height={Math.max(h, 1.5)} rx="5" fill="var(--color-a-developer)" opacity={i === days.length - 1 ? 1 : 0.6}>
              <title>{`${d}: ${fmtTokens(data[d].context)} tokens de contexto`}</title>
            </rect>
            <text x={x + bw / 2} y={H + 22} textAnchor="middle" fill="var(--color-muted)" style={{ font: "13px var(--font-sans)" }}>
              {new Date(d).toLocaleDateString("es-ES", { day: "numeric", month: "short" })}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function Consumo() {
  const { usage } = useStore();
  if (!usage) return <p className="text-muted">Cargando…</p>;
  const models = Object.entries(usage.by_model).sort((a, b) => b[1].context - a[1].context);
  const agents = Object.entries(usage.by_agent).sort((a, b) => b[1] - a[1]);
  const maxM = Math.max(1, ...models.map(([, m]) => m.context));
  const maxA = Math.max(1, ...agents.map(([, n]) => n));
  const total = models.reduce((a, [, m]) => a + m.context, 0);

  return (
    <div className="mx-auto flex max-w-[1240px] flex-col gap-10">
      <header>
        <h1 className="text-[clamp(26px,3vw,34px)] font-bold tracking-[-0.02em]">Consumo</h1>
        <p className="mt-2 max-w-[70ch] text-[15px] text-muted">
          Los tokens son reales: los informa Claude Code en cada ejecución. El coste en dólares es solo una estimación a precio de API;
          con tu plan Pro no se cobra, lo que gastas es cuota.
        </p>
      </header>

      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl bg-line md:grid-cols-4">
        {[
          ["Tareas", String(usage.tasks)],
          ["Tokens de contexto", fmtTokens(total)],
          ["Resueltas desde caché", String(usage.cached_tasks)],
          ["Equivalente API (no se cobra)", `${usage.cost_estimate_usd.toLocaleString("es-ES", { minimumFractionDigits: 3, maximumFractionDigits: 3 })} $`],
        ].map(([k, v]) => (
          <div key={k} className="bg-panel px-5 py-4">
            <dt className="text-[12.5px] text-muted">{k}</dt>
            <dd className="mt-1 text-[26px] font-semibold tracking-tight">{v}</dd>
          </div>
        ))}
      </dl>

      {usage.tasks === 0 ? <Empty title="Sin datos todavía">Lanza una tarea y aquí verás cuánto contexto carga cada modelo y cada agente.</Empty> : (
        <>
          <Section title="Contexto cargado por día">
            <div className="rounded-xl bg-panel p-5"><Days data={usage.by_day} /></div>
          </Section>
          <div className="grid gap-8 lg:grid-cols-2">
            <Section title="Por modelo">
              <ul className="space-y-4 rounded-xl bg-panel p-5">
                {models.map(([id, m]) => {
                  const mm = modelFromId(id) ?? "haiku";
                  return (
                    <li key={id}>
                      <div className="mb-1.5 flex items-center justify-between gap-3 text-[13px]">
                        <ModelBadge model={mm} />
                        <span className="text-muted">{m.calls} {m.calls === 1 ? "ejecución" : "ejecuciones"}, {fmtTokens(m.context)} de contexto, {fmtTokens(m.output)} generados</span>
                      </div>
                      <Bar value={m.context} max={maxM} color={MODEL_COLOR[mm]} height={10} />
                    </li>
                  );
                })}
                <li className="border-t border-line pt-3 text-[12.5px] text-faint">Escalados de modelo registrados: {usage.escalations}</li>
              </ul>
            </Section>
            <Section title="Por agente">
              <ul className="space-y-4 rounded-xl bg-panel p-5">
                {agents.map(([id, n]) => (
                  <li key={id}>
                    <div className="mb-1.5 flex justify-between text-[13px]"><span className="font-medium" style={{ color: look(id).color }}>{look(id).label}</span><span className="text-muted">{n} {n === 1 ? "uso" : "usos"}</span></div>
                    <Bar value={n} max={maxA} color={look(id).color} height={10} />
                  </li>
                ))}
              </ul>
            </Section>
          </div>
        </>
      )}
    </div>
  );
}
