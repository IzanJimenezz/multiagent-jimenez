import { AlertTriangle, CircleCheck, CircleX, FileCode2, GitCompareArrows, Sparkles, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { DiffView } from "../components/DiffView";
import { RouteRail } from "../components/RouteRail";
import { openFileHash } from "./Archivos";
import { Empty, ModelBadge, Pill } from "../components/ui";
import { api, type Diff, type Explain, type Profile, type Task } from "../lib/api";
import { demoApi } from "../lib/demo";
import { STATUS_TEXT, fmtAgo, fmtTokens, look, modelsOf } from "../lib/agents";
import { useStore } from "../lib/store";

const PROFILES: { id: Profile; label: string; hint: string }[] = [
  { id: "ahorro", label: "Ahorro máximo", hint: "Haiku casi siempre" },
  { id: "automatico", label: "Automático", hint: "Sonnet para lo intermedio" },
  { id: "calidad", label: "Calidad", hint: "Sonnet por defecto" },
];
const FORCE = ["", "developer", "tester", "code-reviewer", "tutor", "architect", "security-auditor"];

function Toggle({ label, checked, onChange, hint }: { label: string; checked: boolean; onChange: (v: boolean) => void; hint: string }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-[13px] text-muted" title={hint}>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="size-4 accent-[var(--color-a-developer)]" />
      {label}
    </label>
  );
}

// Texto de una respuesta con sus bloques de código separados.
export function Answer({ text }: { text: string }) {
  const parts = text.split(/```(\w*)\n?([\s\S]*?)```/g);
  const out = [];
  for (let i = 0; i < parts.length; i += 3) {
    if (parts[i]?.trim()) out.push(<div key={i} className="whitespace-pre-wrap">{parts[i].trim()}</div>);
    if (parts[i + 2] !== undefined) out.push(
      <pre key={i + 1} className="scroll-thin overflow-x-auto rounded-lg bg-slate-ink px-4 py-3 font-mono text-[13px] leading-relaxed text-fg/90">
        {parts[i + 2].replace(/\n$/, "")}
      </pre>);
  }
  return <div className="flex max-w-[80ch] flex-col gap-3 text-[15px] leading-relaxed">{out}</div>;
}

// Lo que cambió esta tarea en los archivos (versiones de antes y después, guardadas por la app)
function TaskChanges({ t }: { t: Task }) {
  const { demo } = useStore();
  const [diff, setDiff] = useState<Diff | null>(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const toggle = async () => {
    setOpen(!open);
    if (!diff && !open) {
      try { setDiff(await (demo ? demoApi : api).taskDiff(t.id)); } catch (e) { setErr((e as Error).message); }
    }
  };
  return (
    <div className="mt-3">
      <button onClick={toggle} aria-expanded={open}
        className="flex items-center gap-1.5 rounded-lg border border-line-2 px-3 py-1.5 text-[13px] text-muted hover:text-fg">
        <GitCompareArrows size={14} /> {open ? "Ocultar cambios" : "Ver los cambios de esta tarea"}
      </button>
      {open && <div className="mt-3">{err ? <p className="text-[13px] text-muted">{err}</p> : diff
        ? <DiffView diff={diff} onOpenFile={openFileHash} empty="Esta tarea no cambió ningún archivo." /> : <p className="text-[13px] text-muted">Cargando…</p>}</div>}
    </div>
  );
}

function TaskCard({ t }: { t: Task }) {
  const { live, cancel } = useStore();
  const st = STATUS_TEXT[t.status] ?? { text: t.status, color: "var(--color-muted)" };
  const r = t.result;
  const c = r?.contract;
  const ctx = Object.values(t.usage ?? {}).reduce((a, u) => a + u.context, 0);
  const runningNow = t.status === "ejecutando" || t.status === "en_cola";
  const sev = (s?: string) => (s === "alta" || s === "high" ? "var(--color-bad)" : s === "media" || s === "medium" ? "var(--color-warn)" : "var(--color-muted)");

  return (
    <li className="flex flex-col gap-3">
      <div className="ml-auto max-w-[78ch] rounded-2xl rounded-br-md bg-panel-2 px-4 py-3 text-[14.5px] leading-relaxed">{t.task}</div>

      <article className="rounded-2xl rounded-bl-md bg-panel p-5" aria-label={`Resultado de la tarea ${t.id}`}>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Pill color={st.color}>{st.text}</Pill>
          {t.mode && t.mode !== "bloqueada" && <span className="text-[13px] text-muted">Modo {t.mode}</span>}
          {t.decision && <span className="text-[13px] text-muted">nivel {t.decision.level}</span>}
          <span className="ml-auto text-[12px] text-faint">
            {fmtAgo(t.created)}{t.mode === "caché" ? ", 0 tokens" : ctx ? `, ${fmtTokens(ctx)} tokens` : ""}
          </span>
          {runningNow && (
            <button onClick={() => cancel(t.id)} className="flex items-center gap-1.5 rounded-lg border border-line-2 px-2.5 py-1 text-[13px] text-muted hover:text-fg">
              <Square size={12} /> Cancelar
            </button>
          )}
        </div>

        {t.decision && (
          <div className="mb-4 overflow-x-auto pb-1">
            <RouteRail steps={t.decision.steps} models={modelsOf(t, live[t.id])} events={live[t.id]} status={t.status} />
          </div>
        )}

        {r?.text ? (
          <>
            <Answer text={r.text} />
            {c?.summary && <p className="mt-3 max-w-[80ch] text-[13px] text-muted">Resumen: {c.summary}</p>}
          </>
        ) : c?.summary && <p className="max-w-[78ch] text-[15px] leading-relaxed">{c.summary}</p>}
        {r?.error && <p className="text-[14px] text-bad">{r.error}</p>}

        {(r?.stopped || (r?.notices?.length ?? 0) > 0) && (
          <ul className="mt-3 space-y-1.5">
            {r?.stopped && <li className="flex gap-2 text-[13px] text-warn"><AlertTriangle size={15} className="mt-0.5 shrink-0" />{r.stopped}</li>}
            {r?.notices.filter((n) => !r.stopped.includes(n.split(".")[0])).map((n, i) => <li key={i} className="text-[13px] text-muted">{n}</li>)}
          </ul>
        )}

        {c?.issues && c.issues.length > 0 && (
          <ul className="mt-4 space-y-2 border-l-2 border-line-2 pl-4">
            {c.issues.map((i, k) => (
              <li key={k} className="text-[13.5px]">
                <span className="font-mono text-[12px]" style={{ color: sev(i.severity) }}>{i.file}{i.line ? `:${i.line}` : ""}</span>
                <span className="ml-2 text-fg/90">{i.msg}</span>
              </li>
            ))}
          </ul>
        )}

        {r && (r.files.length > 0 || r.tests.length > 0 || r.escalations.length > 0 || r.denials.length > 0) && (
          <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
            {r.files.map((f) => <button key={f} onClick={() => openFileHash(f)} title="Abrir en Archivos" className="inline-flex items-center gap-1.5 rounded-md bg-panel-2 px-2 py-1 font-mono text-[12px] hover:text-a-developer"><FileCode2 size={13} className="text-a-developer" />{f}</button>)}
            {r.tests.map((x, k) => (
              <span key={k} title={x.output} className="inline-flex items-center gap-1.5 rounded-md bg-panel-2 px-2 py-1 text-[12px]">
                {x.ok ? <CircleCheck size={13} className="text-ok" /> : <CircleX size={13} className="text-bad" />}
                Pruebas {x.ok ? "en verde" : "fallan"}, ejecutadas por la app
              </span>
            ))}
            {r.escalations.map((e, k) => <Pill key={k} color="var(--color-warn)">{look(e.agent).label}: {e.from} a {e.to}</Pill>)}
            {r.denials.map((d, k) => <Pill key={k} color="var(--color-warn)">Bloqueado: {d.tool} {d.input}</Pill>)}
          </div>
        )}
        {r?.versions?.before && r.versions.after && r.versions.before !== r.versions.after && <TaskChanges t={t} />}
      </article>
    </li>
  );
}

function Preview({ e }: { e: Explain }) {
  const models = Object.fromEntries(Object.entries(e.models).map(([a, m]) => [a, m.model]));
  return (
    <div className="rounded-xl border border-line-2 bg-slate-ink/60 p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2 text-[13px]">
        <Sparkles size={15} className="text-a-architect" />
        <span className="font-medium">Así la resolvería</span>
        <span className="text-muted">(sin gastar tokens)</span>
        <span className="ml-auto text-muted">Modo {e.mode}, nivel {e.level}{e.daw_mode ? `, práctica en modo ${e.daw_mode}` : ""}</span>
      </div>
      <div className="overflow-x-auto pb-1"><RouteRail steps={e.steps} models={models} /></div>
      <p className="mt-3 text-[13px] text-muted">{e.reasons.join("; ")}.</p>
      {Object.entries(e.models).flatMap(([a, m]) => m.notes.map((n) => <p key={a + n} className="text-[12px] text-faint">{look(a).label}: {n}</p>))}
      {!e.preflight.ok && <p className="mt-2 flex gap-2 text-[13px] text-warn"><AlertTriangle size={15} className="mt-0.5" />{e.preflight.messages.at(-1)}</p>}
    </div>
  );
}

export function Tareas() {
  const { tasks, project, launch, running, error } = useStore();
  const A = useStore();
  const [text, setText] = useState("");
  const [profile, setProfile] = useState<Profile>("ahorro");
  const [agent, setAgent] = useState("");
  const [coord, setCoord] = useState(false);
  const [opus, setOpus] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [noCache, setNoCache] = useState(false);
  const [preview, setPreview] = useState<Explain | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const newest = tasks[0]?.id;
  useEffect(() => {
    if (!end.current) return;
    end.current.style.scrollMarginBottom = `${(form.current?.offsetHeight ?? 0) + 24}px`;
    end.current.scrollIntoView({ block: "end" });
  }, [newest, tasks[0]?.status, project?.id]);

  const explain = async () => {
    if (!project || text.trim().length < 2) return;
    setMsg(null);
    try {
      const client = A.demo ? demoApi : api;
      setPreview(await client.explain(project.id, { task: text, profile, allow_opus: opus }));
    } catch (e) { setMsg((e as Error).message); }
  };
  const submit = async () => {
    if (text.trim().length < 2) return;
    setBusy(true); setMsg(null);
    try {
      await launch({ task: text, profile, agent: agent || undefined, coordinated: coord, allow_opus: opus, confirm, no_cache: noCache });
      setText(""); setPreview(null);
    } catch (e) { setMsg((e as Error).message); }
    finally { setBusy(false); }
  };

  return (
    <div className="mx-auto flex h-full max-w-[1000px] flex-col">
      <div className="flex-1">
        {!project ? (
          <Empty title="Primero añade un proyecto">Ve a Proyectos y elige la carpeta donde trabajarán los agentes.</Empty>
        ) : tasks.length === 0 ? (
          <Empty title="Escribe tu primera tarea">Por ejemplo: «Explica qué es una sesión en PHP» o «Añade validación al formulario de registro y revísalo».</Empty>
        ) : (
          <ol className="flex flex-col-reverse gap-8 pb-6">{tasks.map((t) => <TaskCard key={t.id} t={t} />)}</ol>
        )}
        <div ref={end} />
      </div>

      <form ref={form} onSubmit={(e) => { e.preventDefault(); submit(); }}
        className="sticky bottom-0 mt-2 flex flex-col gap-3 rounded-2xl border border-line-2 bg-panel p-4 shadow-[0_-12px_32px_-12px_rgba(0,0,0,0.45)]">
        {preview && <Preview e={preview} />}
        <label className="sr-only" htmlFor="tarea">Tarea</label>
        <textarea id="tarea" value={text} onChange={(e) => { setText(e.target.value); setPreview(null); }} rows={3}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(); }}
          placeholder="Qué necesitas: explicar, programar, probar, revisar, diseñar, auditar o resolver una práctica"
          className="w-full resize-none rounded-xl bg-slate-ink px-4 py-3 text-[15px] leading-relaxed text-fg placeholder:text-faint" />
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <div role="radiogroup" aria-label="Perfil" className="flex rounded-lg bg-slate-ink p-0.5">
            {PROFILES.map((p) => (
              <button type="button" key={p.id} role="radio" aria-checked={profile === p.id} title={p.hint} onClick={() => setProfile(p.id)}
                className={`rounded-md px-3 py-1.5 text-[13px] ${profile === p.id ? "bg-panel-2 font-semibold text-fg" : "text-muted hover:text-fg"}`}>
                {p.label}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-[13px] text-muted">
            Agente
            <select value={agent} onChange={(e) => setAgent(e.target.value)} disabled={coord}
              className="rounded-lg border border-line bg-slate-ink px-2 py-1.5 text-[13px] text-fg">
              {FORCE.map((a) => <option key={a} value={a}>{a ? look(a).label : "Que decida la app"}</option>)}
            </select>
          </label>
          <Toggle label="Coordinar con Manager" checked={coord} onChange={setCoord} hint="Más caro: el Manager reparte la tarea" />
          <Toggle label="Permitir Opus" checked={opus} onChange={setOpus} hint="Opus nunca se usa sin permiso" />
          <Toggle label="Confirmar" checked={confirm} onChange={setConfirm} hint="Lanza aunque haya aviso de cuota o tarea grande" />
          <Toggle label="Sin caché" checked={noCache} onChange={setNoCache} hint="Repite aunque ya esté hecha" />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {opus && <ModelBadge model="opus" small />}
          {(msg || error) && <p className="text-[13px] text-bad">{msg || error}</p>}
          <button type="button" onClick={explain} disabled={!project || text.trim().length < 2}
            className="ml-auto rounded-lg border border-line-2 px-4 py-2 text-sm font-medium text-fg hover:bg-panel-2 disabled:opacity-40">
            Ver ruta
          </button>
          <button type="submit" disabled={!project || busy || !!running || text.trim().length < 2}
            className="rounded-lg bg-a-developer px-5 py-2 text-sm font-semibold text-slate-ink hover:brightness-110 disabled:opacity-40">
            {running ? "Hay una tarea en marcha" : "Lanzar tarea"}
          </button>
        </div>
      </form>
    </div>
  );
}
