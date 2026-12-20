// "La ruta": cada paso de una tarea como una estación de un raíl. Las pruebas que ejecuta la
// app son rombos (0 tokens); el agente que trabaja se enciende y la corriente recorre su tramo.
import type { StepEvent } from "../lib/api";
import { look } from "../lib/agents";
import { AgentGlyph, ModelBadge } from "./ui";

export type StationState = "pending" | "active" | "done" | "failed";

export function railStates(steps: string[], events: StepEvent[] = [], status?: string): StationState[] {
  const states: StationState[] = steps.map(() => "pending");
  let i = 0;
  for (const ev of events) {
    if (i >= steps.length) break;
    if (steps[i] === "pruebas") {
      if (ev.agent === "app" && (ev.kind === "tests" || ev.kind === "note")) {
        const failed = ev.detail.includes("FALLAN");
        states[i] = failed ? "failed" : "done";
        if (!failed) i++;
        continue;
      }
      if (ev.agent === "developer") { states[i] = "active"; continue; } // corrección tras un fallo
      if (ev.agent === steps[i + 1]) { states[i] = "done"; i++; }
      else continue;
    }
    if (ev.agent === steps[i]) {
      if (ev.kind === "done") { states[i] = ev.detail === "ok" ? "done" : "failed"; i++; }
      else states[i] = "active";
    }
  }
  if (status && !["en_cola", "ejecutando"].includes(status)) {
    for (let k = 0; k < states.length; k++) {
      if (states[k] === "active") states[k] = status === "ok" ? "done" : "failed";
      if (states[k] === "pending" && status === "ok") states[k] = "done";
    }
  }
  return states;
}

function Station({ step, model, state, compact }: { step: string; model?: string; state: StationState; compact: boolean }) {
  const l = look(step);
  const test = step === "pruebas";
  const dim = state === "pending";
  const ring = state === "failed" ? "var(--color-bad)" : l.color;
  return (
    <li className="flex min-w-0 flex-col items-center gap-1.5 text-center">
      {test ? (
        <span className="grid size-9 place-items-center" aria-hidden>
          <span
            className={`size-6 rotate-45 rounded-[5px] ${state === "active" ? "lamp-on" : ""}`}
            style={{
              ["--lamp" as string]: l.color,
              background: state === "done" ? "color-mix(in oklab, var(--color-ok) 30%, transparent)" : state === "failed" ? "color-mix(in oklab, var(--color-bad) 30%, transparent)" : "transparent",
              boxShadow: `inset 0 0 0 1.5px ${state === "done" ? "var(--color-ok)" : state === "failed" ? "var(--color-bad)" : "var(--color-line-2)"}`,
            }}
          />
        </span>
      ) : (
        <span className={`rounded-[12px] p-[3px] ${state === "active" ? "lamp-on" : ""}`}
          style={{ ["--lamp" as string]: ring, boxShadow: state === "done" || state === "active" || state === "failed" ? `0 0 0 1.5px ${ring}` : "none" }}>
          <AgentGlyph agent={step} size={compact ? 30 : 38} dim={dim} />
        </span>
      )}
      <span className={`text-[12px] font-medium leading-tight ${dim ? "text-faint" : "text-fg"}`}>{l.label}</span>
      {!compact && (test ? <span className="text-[11px] text-muted">0 tokens</span> : <ModelBadge model={model} small />)}
    </li>
  );
}

function Link({ state }: { state: "idle" | "flow" | "done" }) {
  return (
    <li aria-hidden className="mt-[18px] h-px min-w-6 flex-1">
      <svg width="100%" height="4" preserveAspectRatio="none" className="block overflow-visible">
        <line x1="0" y1="2" x2="100%" y2="2" stroke={state === "idle" ? "var(--color-line-2)" : "var(--color-ok)"}
          strokeWidth="2" className={state === "flow" ? "current" : ""} />
      </svg>
    </li>
  );
}

export function RouteRail({ steps, models = {}, events, status, compact = false }: {
  steps: string[]; models?: Record<string, string>; events?: StepEvent[]; status?: string; compact?: boolean;
}) {
  const states = railStates(steps, events, status);
  return (
    <ol className="flex items-start gap-1.5" aria-label={`Ruta: ${steps.map((s) => look(s).label).join(", ")}`}>
      {steps.map((s, i) => {
        const next = states[i + 1];
        const link = states[i] === "done" ? (next === "active" ? "flow" : next === "pending" ? "idle" : "done") : "idle";
        return [
          <Station key={`s${i}`} step={s} model={models[s]} state={states[i]} compact={compact} />,
          i < steps.length - 1 ? <Link key={`l${i}`} state={link} /> : null,
        ];
      })}
    </ol>
  );
}
