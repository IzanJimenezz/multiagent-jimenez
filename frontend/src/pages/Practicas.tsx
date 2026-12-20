// Modo prácticas DAW: enunciado -> requisitos -> conocimientos -> apartados -> agentes -> solución -> revisión -> pruebas -> explicación.
import {
  BookOpenCheck, Check, FileUp, Hammer, Lightbulb, ListChecks, Play, Plus, ScanSearch, ShieldCheck, Trash2, X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AgentGlyph, Empty, Lamp, Pill, Section } from "../components/ui";
import { api, type DawMode, type Practice, type PracticeAction, type Section as Apartado, type Task } from "../lib/api";
import { demoApi } from "../lib/demo";
import { fmtAgo, look } from "../lib/agents";
import { useStore } from "../lib/store";
import { openFileHash } from "./Archivos";
import { Answer } from "./Tareas";

type Client = typeof api;

const MODES: { id: DawMode; label: string; icon: typeof Lightbulb; text: string; agents: string }[] = [
  { id: "aprendizaje", label: "Aprendizaje", icon: Lightbulb, text: "Pistas y conceptos por apartado. No te da la solución: la escribes tú y te la revisa.", agents: "Tutor y Reviewer" },
  { id: "practica", label: "Práctica", icon: ListChecks, text: "Resuelve apartado a apartado, con el código y la explicación de cada uno.", agents: "Tutor; las pruebas las ejecuta la app" },
  { id: "desarrollo", label: "Desarrollo", icon: Hammer, text: "La práctica completa: archivos, pruebas, revisión y un README con el resultado.", agents: "Developer, Reviewer y Tutor" },
];

const KIND: Record<string, string> = { codigo: "Código", sql: "SQL", teoria: "Teoría", diseno: "Diseño" };
const SECTION_STATUS: Record<string, { text: string; color: string }> = {
  pendiente: { text: "Pendiente", color: "var(--color-muted)" },
  con_pista: { text: "Con pista", color: "var(--color-a-tutor)" },
  revisado: { text: "Revisado", color: "var(--color-a-reviewer)" },
  hecho: { text: "Hecho", color: "var(--color-ok)" },
  revisar: { text: "Revisar", color: "var(--color-warn)" },
};
const PRACTICE_STATUS: Record<string, { text: string; color: string }> = {
  sin_analizar: { text: "Sin analizar", color: "var(--color-warn)" },
  analizando: { text: "Analizando", color: "var(--color-a-developer)" },
  lista: { text: "Lista para empezar", color: "var(--color-a-architect)" },
  en_curso: { text: "En curso", color: "var(--color-a-developer)" },
  terminada: { text: "Terminada", color: "var(--color-ok)" },
};
const MODULE_COLOR: Record<string, string> = {
  "Desarrollo web en entorno servidor": "var(--color-a-developer)",
  "Desarrollo web en entorno cliente": "var(--color-a-reviewer)",
  "Bases de datos": "var(--color-a-architect)",
  "Diseño de interfaces web": "var(--color-a-security)",
  "Lenguajes de marcas": "var(--color-a-tester)",
  "Despliegue de aplicaciones web": "var(--color-m-sonnet)",
  "Entornos de desarrollo": "var(--color-m-haiku)",
  "Programación": "var(--color-a-tutor)",
  General: "var(--color-muted)",
};

const isRunning = (t: Task) => t.status === "en_cola" || t.status === "ejecutando";
const practiceOf = (t: Task) => Number(t.options?.practice ?? 0);

// --- recorrido de los 9 pasos del enunciado a la explicación

const STEPS = ["Analizar", "Requisitos", "Conocimientos", "Apartados", "Asignar", "Desarrollar", "Revisar", "Pruebas", "Explicar"];

function stepStates(p: Practice, tasks: Task[]): ("hecho" | "activo" | "pendiente" | "alumno")[] {
  const running = tasks.find(isRunning);
  const doneTasks = tasks.filter((t) => t.status === "ok");
  const analysed = !!p.plan;
  const code = p.plan?.sections.filter((s) => s.kind === "codigo" || s.kind === "sql") ?? [];
  const developed = code.length > 0 && code.every((s) => s.status === "hecho");
  const reviewed = doneTasks.some((t) => t.options?.action === "completa" || t.options?.action === "revisar");
  const tested = doneTasks.some((t) => t.result?.tests?.some((x) => x.ok));
  const explained = p.status === "terminada";
  const st: ("hecho" | "activo" | "pendiente" | "alumno")[] = [
    analysed, analysed, analysed, analysed, analysed, developed, reviewed, tested, explained,
  ].map((d) => (d ? "hecho" : "pendiente"));
  if (p.mode === "aprendizaje") st[5] = developed ? "hecho" : "alumno";
  const action = running?.options?.action;
  const active = action === "analizar" ? 0 : action === "resolver" || action === "completa" ? 5 : action === "revisar" ? 6 : action === "probar" ? 7 : action === "explicar" ? 8 : action === "pista" ? 5 : -1;
  if (active >= 0) st[active] = "activo";
  return st;
}

function Recorrido({ p, tasks }: { p: Practice; tasks: Task[] }) {
  const st = stepStates(p, tasks);
  return (
    <ol aria-label="Recorrido de la práctica" className="grid grid-cols-9 gap-0 max-lg:grid-cols-3 max-lg:gap-y-4">
      {STEPS.map((label, i) => {
        const s = st[i];
        const color = s === "hecho" ? "var(--color-ok)" : s === "activo" ? "var(--color-a-developer)" : s === "alumno" ? "var(--color-a-tutor)" : "var(--color-line-2)";
        return (
          <li key={label} className="relative flex flex-col items-center gap-2 text-center">
            {i > 0 && <span aria-hidden className="absolute right-1/2 top-[15px] h-[2px] w-full max-lg:hidden"
              style={{ background: st[i - 1] === "hecho" && s !== "pendiente" ? "var(--color-ok)" : "var(--color-line)" }} />}
            <span className={`relative z-10 grid size-8 place-items-center rounded-full text-[13px] font-semibold ${s === "activo" ? "lamp-on" : ""}`}
              style={{ background: s === "pendiente" ? "var(--color-slate-ink)" : `color-mix(in oklab, ${color} 22%, var(--color-slate-ink))`,
                boxShadow: `inset 0 0 0 1.5px ${color}`, color: s === "pendiente" ? "var(--color-faint)" : color, ["--lamp" as string]: color }}>
              {s === "hecho" ? <Check size={15} strokeWidth={2.6} /> : i + 1}
            </span>
            <span className={`text-[12px] leading-tight ${s === "pendiente" ? "text-faint" : "text-fg"}`}>{label}</span>
            {s === "alumno" && <span className="text-[11px] leading-tight text-a-tutor">lo haces tú</span>}
          </li>
        );
      })}
    </ol>
  );
}

// --- nueva práctica

function NewPractice({ client, pid, onCreated, onCancel, busy }: {
  client: Client; pid: number; onCreated: (p: Practice) => void; onCancel?: () => void; busy: boolean;
}) {
  const [title, setTitle] = useState("");
  const [mode, setMode] = useState<DawMode>("practica");
  const [text, setText] = useState("");
  const [file, setFile] = useState<{ name: string; b64: string; size: number } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const pick = (f: File | undefined) => {
    if (!f) return;
    if (f.size > 2 * 1024 * 1024) return setErr("El archivo pesa más de 2 MB.");
    const reader = new FileReader();
    reader.onload = () => { setFile({ name: f.name, b64: String(reader.result).split(",")[1] ?? "", size: f.size }); setErr(null); };
    reader.readAsDataURL(f);
  };
  const submit = async () => {
    setErr(null); setSending(true);
    try {
      const r = await client.createPractice(pid, { title: title.trim() || undefined, mode, ...(file ? { file_name: file.name, file_b64: file.b64 } : { text }) });
      onCreated(r.practice);
    } catch (e) { setErr((e as Error).message); }
    finally { setSending(false); }
  };
  const ready = !!file || text.trim().length > 10;

  return (
    <form onSubmit={(e) => { e.preventDefault(); if (ready) submit(); }} className="flex flex-col gap-6 rounded-2xl bg-panel p-6">
      <div className="flex items-start gap-3">
        <div>
          <h2 className="text-[20px] font-bold tracking-tight">Nueva práctica</h2>
          <p className="mt-1 max-w-[62ch] text-[14px] text-muted">Pega el enunciado o súbelo. El tutor lo analiza en una llamada barata (Haiku): requisitos, conocimientos y apartados. Después eliges cómo trabajarla.</p>
        </div>
        {onCancel && <button type="button" onClick={onCancel} aria-label="Cerrar" className="ml-auto rounded-md p-1 text-muted hover:text-fg"><X size={18} /></button>}
      </div>

      <fieldset>
        <legend className="mb-2 text-[13px] font-medium text-muted">Cómo quieres trabajarla</legend>
        <div role="radiogroup" className="grid gap-3 md:grid-cols-3">
          {MODES.map((m) => (
            <button type="button" key={m.id} role="radio" aria-checked={mode === m.id} onClick={() => setMode(m.id)}
              className={`flex flex-col gap-2 rounded-xl p-4 text-left transition-colors ${mode === m.id ? "bg-panel-2 ring-2 ring-a-tutor" : "bg-slate-ink ring-1 ring-line hover:ring-line-2"}`}>
              <span className="flex items-center gap-2 font-semibold"><m.icon size={17} className="text-a-tutor" />{m.label}</span>
              <span className="text-[13px] leading-snug text-muted">{m.text}</span>
              <span className="mt-auto text-[12px] text-faint">{m.agents}</span>
            </button>
          ))}
        </div>
      </fieldset>

      <label className="flex flex-col gap-1.5 text-[13px] font-medium text-muted">
        Título (opcional)
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} placeholder="Por ejemplo: Login con sesiones"
          className="rounded-lg bg-slate-ink px-3 py-2 text-[14px] font-normal text-fg placeholder:text-faint" />
      </label>

      {file ? (
        <div className="flex items-center gap-3 rounded-xl bg-slate-ink px-4 py-3">
          <FileUp size={18} className="text-a-tutor" />
          <span className="font-mono text-[13px]">{file.name}</span>
          <span className="text-[12px] text-faint">{(file.size / 1024).toFixed(0)} KB</span>
          {file.name.toLowerCase().endsWith(".pdf") && <span className="text-[12px] text-muted">El tutor leerá el PDF: gasta algo más que el texto.</span>}
          <button type="button" onClick={() => setFile(null)} className="ml-auto text-[13px] text-muted hover:text-fg">Quitar</button>
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <label className="sr-only" htmlFor="enunciado">Enunciado</label>
          <textarea id="enunciado" value={text} onChange={(e) => setText(e.target.value)} rows={8}
            placeholder="Pega aquí el enunciado completo, con sus apartados"
            onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files[0]); }}
            className="w-full resize-y rounded-xl bg-slate-ink px-4 py-3 text-[14.5px] leading-relaxed placeholder:text-faint" />
          <p className="text-[13px] text-muted">
            O <button type="button" onClick={() => input.current?.click()} className="font-medium text-a-tutor underline-offset-2 hover:underline">sube un archivo</button>{" "}
            (.txt, .md, .html, .docx o .pdf; también puedes arrastrarlo al recuadro).
          </p>
          <input ref={input} type="file" accept=".txt,.md,.html,.htm,.docx,.pdf" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        {err && <p className="text-[13px] text-bad">{err}</p>}
        <button disabled={!ready || sending || busy} title={busy ? "Hay una tarea en marcha" : undefined}
          className="ml-auto flex items-center gap-2 rounded-lg bg-a-tutor px-5 py-2.5 text-sm font-semibold text-slate-ink hover:brightness-110 disabled:opacity-40">
          <BookOpenCheck size={16} /> Analizar enunciado
        </button>
      </div>
    </form>
  );
}

// --- detalle

function Btn({ children, onClick, disabled, primary, title }: { children: ReactNode; onClick: () => void; disabled?: boolean; primary?: boolean; title?: string }) {
  return (
    <button onClick={onClick} disabled={disabled} title={title}
      className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium disabled:opacity-40 ${primary ? "bg-a-tutor text-slate-ink hover:brightness-110" : "border border-line-2 text-fg hover:bg-panel-2"}`}>
      {children}
    </button>
  );
}

function SectionCard({ s, p, tasks, run, busy }: { s: Apartado; p: Practice; tasks: Task[]; run: (a: PracticeAction, sec?: string) => void; busy: boolean }) {
  const mine = tasks.filter((t) => t.options?.section === s.id);
  const last = mine.find((t) => t.result?.text) ?? null;
  const working = mine.find(isRunning);
  const [open, setOpen] = useState(false);
  const st = SECTION_STATUS[s.status] ?? SECTION_STATUS.pendiente;
  const agent = s.agent ?? "tutor";
  return (
    <li className="rounded-xl bg-slate-ink/70 ring-1 ring-line">
      <div className="flex flex-wrap items-start gap-4 p-4">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-panel-2 font-mono text-[14px] font-semibold">{s.id}</span>
        <div className="min-w-[220px] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[15px] font-semibold">{s.title}</h3>
            <Pill>{KIND[s.kind]}</Pill>
            <Pill color={st.color}>{st.text}</Pill>
          </div>
          <p className="mt-1 max-w-[70ch] text-[14px] leading-relaxed text-muted">{s.description}</p>
        </div>
        <div className="flex items-center gap-2" title={`Asignado a ${look(agent).label}`}>
          <AgentGlyph agent={agent} size={30} />
          <span className="text-[13px]">{look(agent).label}</span>
          {working && <Lamp color={look(agent).color} on />}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-3">
        {p.mode !== "desarrollo" && <Btn onClick={() => run("pista", s.id)} disabled={busy}><Lightbulb size={14} />Pedir pista</Btn>}
        {p.mode === "practica" && <Btn primary onClick={() => run("resolver", s.id)} disabled={busy}><Play size={14} />{s.status === "hecho" ? "Resolver de nuevo" : "Resolver este apartado"}</Btn>}
        {p.mode === "aprendizaje" && (s.kind === "codigo" || s.kind === "sql") &&
          <Btn onClick={() => run("revisar", s.id)} disabled={busy} title={`Revisa tu código de practicas/${p.slug}/`}><ScanSearch size={14} />Revisar mi código</Btn>}
        {last && (
          <button onClick={() => setOpen(!open)} aria-expanded={open} className="ml-auto text-[13px] text-muted hover:text-fg">
            {open ? "Ocultar respuesta" : `Ver la última respuesta (${fmtAgo(last.created)})`}
          </button>
        )}
      </div>
      {open && last?.result && (
        <div className="border-t border-line px-5 py-4">
          <Answer text={last.result.text} />
          {last.result.files.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {last.result.files.map((f) => <button key={f} onClick={() => openFileHash(f)} className="rounded-md bg-panel-2 px-2 py-1 font-mono text-[12px] hover:text-a-developer">{f}</button>)}
            </div>
          )}
        </div>
      )}
    </li>
  );
}

function Tests({ p, client, onSaved, busy, run }: { p: Practice; client: Client; onSaved: (p: Practice) => void; busy: boolean; run: (a: PracticeAction) => void }) {
  const [cmd, setCmd] = useState(p.test_command ?? "");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => setCmd(p.test_command ?? ""), [p.test_command]);
  const save = async (b: { test_command?: string; tests_allowed?: boolean }) => {
    setErr(null);
    try { onSaved(await client.patchPractice(p.id, b)); } catch (e) { setErr((e as Error).message); }
  };
  const changed = cmd.trim() !== (p.test_command ?? "");
  return (
    <div className="flex flex-col gap-3 rounded-xl bg-slate-ink/70 p-4 ring-1 ring-line">
      <div className="flex flex-wrap gap-2">
        <label className="sr-only" htmlFor="cmd">Comando de pruebas</label>
        <input id="cmd" value={cmd} onChange={(e) => setCmd(e.target.value)} placeholder="python -m unittest discover -s practicas/…"
          className="min-w-[260px] flex-1 rounded-lg bg-slate-ink px-3 py-2 font-mono text-[13px] ring-1 ring-line placeholder:text-faint" />
        {changed && <Btn onClick={() => save({ test_command: cmd })} disabled={busy}>Guardar comando</Btn>}
        {!changed && !!p.tests_allowed && <Btn primary onClick={() => run("probar")} disabled={busy}><Play size={14} />Ejecutar pruebas (0 tokens)</Btn>}
      </div>
      {!changed && p.test_command && !p.tests_allowed && (
        <p className="text-[13px] text-warn">Comando propuesto, aún sin permiso: la app no lo ejecutará hasta que lo marques.</p>
      )}
      <label className="flex items-start gap-2.5 text-[13.5px]">
        <input type="checkbox" checked={!!p.tests_allowed} disabled={!p.test_command || changed || busy}
          onChange={(e) => save({ tests_allowed: e.target.checked })} className="mt-0.5 size-4 accent-[var(--color-ok)]" />
        <span>
          <span className="flex items-center gap-1.5 font-medium"><ShieldCheck size={14} className="text-ok" />Permito que la app ejecute este comando</span>
          <span className="text-muted">Solo se aceptan comandos de pruebas conocidos, sin encadenar órdenes. Se ejecuta en tu proyecto y no gasta tokens. Si cambias el comando, hay que volver a permitirlo.</span>
        </span>
      </label>
      {err && <p className="text-[13px] text-bad">{err}</p>}
    </div>
  );
}

function Detail({ p, tasks, client, onChanged, onRemove, busy }: {
  p: Practice; tasks: Task[]; client: Client; onChanged: (p: Practice) => void; onRemove: () => void; busy: boolean;
}) {
  const { reloadTasks } = useStore();
  const [err, setErr] = useState<string | null>(null);
  const run = async (action: PracticeAction, section?: string) => {
    setErr(null);
    try { await client.runPractice(p.id, { action, section }); await reloadTasks(); } catch (e) { setErr((e as Error).message); }
  };
  const setMode = async (mode: DawMode) => {
    try { onChanged(await client.patchPractice(p.id, { mode })); } catch (e) { setErr((e as Error).message); }
  };
  const plan = p.plan;
  const byModule = useMemo(() => {
    const m: Record<string, string[]> = {};
    plan?.knowledge.forEach((k) => (m[k.module] ??= []).push(k.concept));
    return Object.entries(m);
  }, [plan]);
  const done = plan?.sections.filter((s) => s.status === "hecho").length ?? 0;
  const analysis = tasks.find((t) => t.options?.action === "analizar");
  const st = PRACTICE_STATUS[p.status] ?? { text: p.status, color: "var(--color-muted)" };
  const lastTests = tasks.find((t) => t.result?.tests?.length)?.result?.tests?.at(-1);

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-5 rounded-2xl bg-panel p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-[22px] font-bold tracking-tight">{p.title}</h2>
          <Pill color={st.color}>{st.text}</Pill>
          {plan?.language && <Pill>{plan.language}</Pill>}
          <button onClick={onRemove} disabled={busy} title="Quitar de la lista (no borra sus archivos)" aria-label="Quitar de la lista"
            className="ml-auto rounded-md p-1.5 text-muted hover:bg-panel-2 hover:text-fg disabled:opacity-40"><Trash2 size={16} /></button>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-[13px] text-muted">
          <div role="radiogroup" aria-label="Modalidad" className="flex rounded-lg bg-slate-ink p-0.5">
            {MODES.map((m) => (
              <button key={m.id} role="radio" aria-checked={p.mode === m.id} onClick={() => setMode(m.id)} disabled={busy}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[13px] ${p.mode === m.id ? "bg-panel-2 font-semibold text-fg" : "text-muted hover:text-fg"}`}>
                <m.icon size={14} />{m.label}
              </button>
            ))}
          </div>
          <span>{MODES.find((m) => m.id === p.mode)?.text}</span>
        </div>
        <Recorrido p={p} tasks={tasks} />
      </header>

      {err && <p className="text-[13px] text-bad">{err}</p>}

      {!plan ? (
        p.status === "analizando" || (analysis && isRunning(analysis)) ? (
          <div className="flex items-center gap-3 rounded-xl bg-panel px-5 py-4 text-[14px]">
            <Lamp color="var(--color-a-tutor)" on />El tutor está leyendo el enunciado y sacando requisitos, conocimientos y apartados.
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3 rounded-xl bg-panel px-5 py-4 text-[14px]">
            <span className="text-warn">El análisis no terminó.</span>
            {analysis?.result?.stopped && <span className="text-muted">{analysis.result.stopped}</span>}
            <span className="ml-auto"><Btn primary onClick={() => run("analizar")} disabled={busy}>Analizar de nuevo</Btn></span>
          </div>
        )
      ) : (
        <>
          <div className="grid gap-8 lg:grid-cols-2">
            <Section title={`Requisitos (${plan.requirements.length})`}>
              <ul className="flex flex-col gap-2">
                {plan.requirements.map((r, i) => (
                  <li key={i} className="flex gap-2.5 text-[14px] leading-relaxed">
                    <span className={`mt-[7px] size-1.5 shrink-0 rounded-full ${p.status === "terminada" ? "bg-ok" : "bg-line-2"}`} />{r}
                  </li>
                ))}
              </ul>
            </Section>
            <Section title="Conocimientos necesarios" aside={<span className="text-[12px] text-faint">por módulo del ciclo</span>}>
              <div className="flex flex-col gap-3">
                {byModule.map(([mod, list]) => (
                  <div key={mod}>
                    <p className="mb-1.5 text-[12px] font-medium" style={{ color: MODULE_COLOR[mod] ?? "var(--color-muted)" }}>{mod}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {list.map((c) => (
                        <span key={c} className="rounded-md px-2 py-1 text-[13px]"
                          style={{ background: `color-mix(in oklab, ${MODULE_COLOR[mod] ?? "var(--color-muted)"} 12%, transparent)` }}>{c}</span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </Section>
          </div>

          <Section title={`Apartados (${done} de ${plan.sections.length} hechos)`}
            aside={p.mode === "desarrollo"
              ? <Btn primary onClick={() => run("completa")} disabled={busy}><Hammer size={14} />Resolver la práctica completa</Btn>
              : p.mode === "practica" && done > 0
                ? <Btn onClick={() => run("explicar")} disabled={busy}><BookOpenCheck size={14} />Explicar el resultado</Btn>
                : undefined}>
            {p.mode === "desarrollo" && (
              <p className="mb-3 text-[13px] text-muted">Ruta: Developer escribe la solución y sus pruebas, la app las ejecuta, Reviewer revisa el diff y Tutor escribe el README con el resultado real.</p>
            )}
            <ol className="flex flex-col gap-3">
              {plan.sections.map((s) => <SectionCard key={s.id} s={s} p={p} tasks={tasks} run={run} busy={busy} />)}
            </ol>
          </Section>

          <Section title="Pruebas" aside={lastTests && <Pill color={lastTests.ok ? "var(--color-ok)" : "var(--color-bad)"}>Última ejecución: {lastTests.ok ? "en verde" : "fallan"}</Pill>}>
            <Tests p={p} client={client} onSaved={onChanged} busy={busy} run={run} />
            {lastTests && <pre className="scroll-thin mt-3 max-h-48 overflow-auto rounded-lg bg-slate-ink px-4 py-3 font-mono text-[12px] text-fg/80">{lastTests.output}</pre>}
          </Section>

          <Section title="Archivos">
            <div className="flex flex-wrap gap-2">
              <Btn onClick={() => openFileHash(`practicas/${p.slug}/${p.source?.split("/").pop() || "enunciado.md"}`)}>Enunciado</Btn>
              {p.status === "terminada" && <Btn primary onClick={() => openFileHash(`practicas/${p.slug}/README.md`)}><BookOpenCheck size={14} />README con el resultado</Btn>}
              <span className="self-center font-mono text-[12px] text-faint">practicas/{p.slug}/</span>
            </div>
          </Section>
        </>
      )}
    </div>
  );
}

// --- página

export function Practicas() {
  const { project, demo, tasks, running, reloadTasks } = useStore();
  const client = (demo ? demoApi : api) as Client;
  const [list, setList] = useState<Practice[] | null>(null);
  const [sel, setSel] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const pid = project?.id;

  const load = useCallback(async () => {
    if (!pid) return;
    try { setList(await client.practices(pid)); } catch { setList([]); }
  }, [pid, client]);
  // Se recarga cuando cambia el estado de alguna tarea de prácticas (en directo o por consulta)
  const signature = tasks.filter((t) => practiceOf(t)).map((t) => `${t.id}:${t.status}`).join(",");
  useEffect(() => { load(); }, [load, signature]);
  useEffect(() => { setSel(null); setCreating(false); }, [pid]);

  const current = list?.find((p) => p.id === sel) ?? (creating ? null : list?.[0] ?? null);
  const mine = current ? tasks.filter((t) => practiceOf(t) === current.id) : [];
  const upsert = (p: Practice) => setList((l) => (l ?? []).map((x) => (x.id === p.id ? p : x)));

  if (!project) return <Empty title="Primero añade un proyecto">Las prácticas se guardan en la carpeta practicas/ del proyecto.</Empty>;
  if (list === null) return <p className="text-[14px] text-muted">Cargando…</p>;

  return (
    <div className="mx-auto grid max-w-[1400px] gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
      <aside className="flex flex-col gap-2 self-start lg:sticky lg:top-0">
        <button onClick={() => { setCreating(true); setSel(null); }}
          className="flex items-center justify-center gap-2 rounded-xl border border-dashed border-line-2 px-4 py-3 text-[14px] font-medium text-muted hover:border-a-tutor hover:text-fg">
          <Plus size={16} /> Nueva práctica
        </button>
        <ul className="flex flex-col gap-2">
          {list.map((p) => {
            const total = p.plan?.sections.length ?? 0;
            const done = p.plan?.sections.filter((s) => s.status === "hecho").length ?? 0;
            const st = PRACTICE_STATUS[p.status] ?? { text: p.status, color: "var(--color-muted)" };
            const active = current?.id === p.id;
            const m = MODES.find((x) => x.id === p.mode)!;
            const work = tasks.some((t) => practiceOf(t) === p.id && isRunning(t));
            return (
              <li key={p.id}>
                <button onClick={() => { setSel(p.id); setCreating(false); }} aria-current={active ? "true" : undefined}
                  className={`flex w-full flex-col gap-2 rounded-xl p-3.5 text-left ${active ? "bg-panel-2 ring-1 ring-a-tutor/50" : "bg-panel hover:bg-panel-2"}`}>
                  <span className="flex items-center gap-2">
                    <span className="min-w-0 flex-1 truncate text-[14px] font-semibold">{p.title}</span>
                    {work && <Lamp color="var(--color-a-tutor)" on />}
                  </span>
                  <span className="flex items-center gap-2 text-[12px] text-muted"><m.icon size={13} />{m.label}<span style={{ color: st.color }} className="ml-auto">{st.text}</span></span>
                  {total > 0 && (
                    <span className="flex gap-1" aria-label={`${done} de ${total} apartados hechos`}>
                      {p.plan!.sections.map((s) => (
                        <span key={s.id} className="h-1.5 flex-1 rounded-full" style={{ background: (SECTION_STATUS[s.status] ?? SECTION_STATUS.pendiente).color, opacity: s.status === "pendiente" ? 0.35 : 1 }} />
                      ))}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </aside>

      <div className="min-w-0">
        {running && !mine.some(isRunning) && current && (
          <p className="mb-4 rounded-lg bg-panel px-3 py-2 text-[13px] text-warn">Hay otra tarea en marcha: espera a que termine para lanzar una nueva.</p>
        )}
        {creating || !current ? (
          <NewPractice client={client} pid={project.id} busy={!!running} onCancel={list.length ? () => setCreating(false) : undefined}
            onCreated={(p) => { setList((l) => [p, ...(l ?? []).filter((x) => x.id !== p.id)]); setSel(p.id); setCreating(false); reloadTasks(); }} />
        ) : (
          <Detail key={current.id} p={current} tasks={mine} client={client} onChanged={upsert} busy={!!running}
            onRemove={async () => { await client.removePractice(current.id); setSel(null); load(); }} />
        )}
      </div>
    </div>
  );
}
