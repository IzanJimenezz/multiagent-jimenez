import { useEffect, useMemo, useState } from "react";
import { RouteRail } from "../components/RouteRail";
import { AgentGlyph, Empty, Pill } from "../components/ui";
import type { StepEvent, Task } from "../lib/api";
import { api } from "../lib/api";
import { demoApi } from "../lib/demo";
import { STATUS_TEXT, fmtAgo, look, modelsOf } from "../lib/agents";
import { useStore } from "../lib/store";

const KIND: Record<string, string> = {
  route: "Ruta decidida", model: "Modelo", start: "Empieza", delegate: "Delega en", tool: "Usa", done: "Termina",
  tests: "Pruebas", escalate: "Escala", note: "Nota", quota: "Estado", error: "Error",
};

const EFFORT: Record<string, string> = { low: "bajo", medium: "medio", high: "alto", xhigh: "muy alto", max: "máximo" };
const QUOTA: Record<string, string> = { allowed: "por debajo del umbral de aviso", allowed_warning: "cerca del límite", rejected: "límite alcanzado" };

function human(e: StepEvent): string {
  if (e.kind === "quota") return e.detail.replace(/^(\w+)/, (m) => QUOTA[m] ?? m);
  if (e.kind === "done") return e.detail === "ok" ? "Terminado bien" : "Terminado con error";
  return e.detail.replace(/esfuerzo (\w+)/, (_, x) => `esfuerzo ${EFFORT[x] ?? x}`);
}

function Row({ e, t0 }: { e: StepEvent; t0: number }) {
  const l = look(e.agent);
  const emphasis = ["route", "escalate", "tests", "error"].includes(e.kind);
  return (
    <li className="grid grid-cols-[56px_28px_1fr] items-start gap-3 py-2">
      <span className="pt-1 text-right font-mono text-[11.5px] tabular-nums text-faint">+{Math.max(0, e.t - t0).toFixed(1)} s</span>
      <span className="relative flex justify-center pt-0.5">
        <AgentGlyph agent={e.agent} size={24} />
      </span>
      <div className="min-w-0 border-l-2 pl-3" style={{ borderColor: `color-mix(in oklab, ${l.color} 45%, transparent)` }}>
        <p className="text-[13px]">
          <span className="font-semibold" style={{ color: l.color }}>{l.label}</span>
          <span className="ml-2 text-muted">{KIND[e.kind] ?? e.kind}</span>
        </p>
        <p className={`mt-0.5 break-words text-[13px] ${e.kind === "tool" ? "font-mono text-[12px] text-fg/85" : emphasis ? "text-fg" : "text-fg/80"}`}>
          {human(e)}
        </p>
      </div>
    </li>
  );
}

export function Monitor() {
  const { tasks, live, running, demo } = useStore();
  const [sel, setSel] = useState<number | null>(null);
  const [saved, setSaved] = useState<Task | null>(null);
  const id = sel ?? running?.id ?? tasks[0]?.id ?? null;
  const task = tasks.find((t) => t.id === id) ?? null;

  useEffect(() => {
    if (!id) return;
    (demo ? demoApi : api).task(id).then((t) => setSaved(t)).catch(() => setSaved(null));
  }, [id, demo, task?.status]);

  const events = useMemo(() => {
    const l = id ? live[id] ?? [] : [];
    return l.length ? l : saved?.id === id ? saved.events ?? [] : [];
  }, [id, live, saved]);

  return (
    <div className="mx-auto grid max-w-[1240px] gap-8 lg:grid-cols-[280px_1fr]">
      <aside aria-label="Tareas">
        <h2 className="mb-3 text-[15px] font-semibold">Tareas</h2>
        {tasks.length === 0 ? <p className="text-sm text-muted">Sin tareas todavía.</p> : (
          <ul className="flex flex-col gap-1">
            {tasks.map((t) => {
              const st = STATUS_TEXT[t.status] ?? { text: t.status, color: "var(--color-muted)" };
              return (
                <li key={t.id}>
                  <button onClick={() => setSel(t.id)} aria-current={t.id === id ? "true" : undefined}
                    className={`w-full rounded-lg px-3 py-2.5 text-left ${t.id === id ? "bg-panel-2" : "hover:bg-panel"}`}>
                    <p className="truncate text-[13.5px] font-medium">{t.task}</p>
                    <p className="mt-0.5 text-[12px]"><span style={{ color: st.color }}>{st.text}</span><span className="text-faint">, {fmtAgo(t.created)}</span></p>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </aside>

      <section aria-label="Actividad" className="min-w-0">
        {!task ? <Empty title="Nada que mostrar">Cuando lances una tarea verás aquí cada paso en directo.</Empty> : (
          <>
            <div className="mb-6 flex flex-wrap items-start gap-3">
              <h1 className="max-w-[70ch] flex-1 text-[22px] font-bold leading-snug tracking-tight">{task.task}</h1>
              <Pill color={(STATUS_TEXT[task.status] ?? { color: "var(--color-muted)" }).color}>{(STATUS_TEXT[task.status] ?? { text: task.status }).text}</Pill>
            </div>
            {task.decision && (
              <div className="mb-6 overflow-x-auto rounded-xl bg-panel p-5">
                <RouteRail steps={task.decision.steps} models={modelsOf(saved?.id === task.id ? saved : task, events)} events={events} status={task.status} />
              </div>
            )}
            {events.length === 0 ? (
              <p className="text-sm text-muted">{task.mode === "caché" ? "Salió de la caché: no hubo actividad ni gasto." : "Sin eventos registrados."}</p>
            ) : (
              <ol className="rounded-xl bg-panel px-4 py-2" aria-live="polite">
                {events.map((e, k) => <Row key={k} e={e} t0={events[0].t} />)}
              </ol>
            )}
          </>
        )}
      </section>
    </div>
  );
}
