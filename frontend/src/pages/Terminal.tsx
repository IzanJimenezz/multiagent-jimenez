// Terminal del proyecto: un comando cada vez, sin shell, con permiso para lo que instala o puede hacer daño.
import {
  Ban, CircleCheck, CircleX, CornerDownLeft, ExternalLink, FileWarning, Hourglass, Keyboard, Loader2, Package,
  Play, Server, ShieldAlert, Sparkles, Square, TerminalSquare,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Empty, Pill, Section } from "../components/ui";
import { api, ApiError, type CommandRun, type Confirmation, type NewCommand, type TerminalInfo } from "../lib/api";
import { demoApi } from "../lib/demo";
import { useStore } from "../lib/store";
import { openFileHash } from "./Archivos";

type Client = typeof api;

const STATUS: Record<string, { icon: typeof CircleCheck; color: string; text: string }> = {
  ejecutando: { icon: Loader2, color: "var(--color-a-developer)", text: "en marcha" },
  ok: { icon: CircleCheck, color: "var(--color-ok)", text: "terminado" },
  error: { icon: CircleX, color: "var(--color-bad)", text: "con errores" },
  tiempo_agotado: { icon: Hourglass, color: "var(--color-warn)", text: "tiempo agotado" },
  detenido: { icon: Square, color: "var(--color-muted)", text: "detenido" },
  interrumpido: { icon: Ban, color: "var(--color-muted)", text: "interrumpido" },
};
const CATEGORY: Record<string, { text: string; color: string }> = {
  dependencias: { text: "Instala dependencias", color: "var(--color-a-architect)" },
  peligroso: { text: "Puede ser peligroso", color: "var(--color-warn)" },
};

const dur = (r: CommandRun) => {
  const s = Math.max(0, (r.finished ?? Date.now() / 1000) - r.started);
  return s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
};

// --- un comando en la historia

function Run({ r, client, onExplain }: { r: CommandRun; client: Client; onExplain: (r: CommandRun) => void }) {
  const st = STATUS[r.status] ?? STATUS.detenido;
  const out = useRef<HTMLPreElement>(null);
  const live = r.status === "ejecutando";
  useEffect(() => { if (live && out.current) out.current.scrollTop = out.current.scrollHeight; }, [r.output, live]);
  const Icon = st.icon;
  return (
    <li className="border-b border-line/70 py-3 last:border-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-mono text-[13.5px]">
          <span className="select-none text-a-developer">{r.cwd ? `${r.cwd} ` : ""}›</span> {r.command}
        </span>
        {CATEGORY[r.category] && <Pill color={CATEGORY[r.category].color}>{r.confirmed ? "con tu permiso" : CATEGORY[r.category].text}</Pill>}
        {!!r.background && <Pill color="var(--color-a-reviewer)"><Server size={11} />segundo plano</Pill>}
        <span className="ml-auto flex items-center gap-1.5 text-[12px]" style={{ color: st.color }}>
          <Icon size={13} className={live ? "animate-spin" : ""} />{st.text}
          {r.exit_code !== null && r.status !== "ok" && <span className="text-faint">(código {r.exit_code})</span>}
          <span className="text-faint">{dur(r)}</span>
        </span>
      </div>
      {(r.notes ?? []).map((n) => <p key={n} className="mt-1 font-mono text-[12px] text-faint"># {n}</p>)}
      {r.output ? (
        <pre ref={out} className="scroll-thin mt-2 max-h-[340px] overflow-auto whitespace-pre-wrap break-words font-mono text-[12.5px] leading-[1.55] text-fg/85">{r.output}</pre>
      ) : live ? <p className="mt-2 font-mono text-[12px] text-faint">Esperando salida…</p> : null}
      {r.url && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-1.5 rounded-md bg-panel-2 px-2.5 py-1 font-mono text-[12.5px] text-a-reviewer hover:underline">
            <ExternalLink size={13} />{r.url}
          </a>
          {live && <button onClick={() => client.stopCommand(r.id)} className="flex items-center gap-1 rounded-md border border-line-2 px-2.5 py-1 text-[12.5px] hover:bg-panel-2"><Square size={12} />Parar</button>}
        </div>
      )}
      {live && !r.url && <button onClick={() => client.stopCommand(r.id)} className="mt-2 flex items-center gap-1 rounded-md border border-line-2 px-2.5 py-1 text-[12.5px] hover:bg-panel-2"><Square size={12} />Parar</button>}
      {!!r.errors?.length && (
        <div className="mt-3 rounded-lg p-3" style={{ background: "color-mix(in oklab, var(--color-bad) 9%, transparent)" }}>
          <p className="mb-2 flex items-center gap-1.5 text-[13px] font-semibold text-bad"><FileWarning size={14} />Dónde está el error</p>
          <ul className="flex flex-col gap-1.5">
            {r.errors.map((e) => (
              <li key={`${e.file}:${e.line}`}>
                <button onClick={() => openFileHash(e.file, e.line)} className="text-left text-[13px] hover:underline">
                  <span className="font-mono text-fg">{e.file}:{e.line}</span>
                  {e.message && <span className="text-muted"> {e.message}</span>}
                </button>
              </li>
            ))}
          </ul>
          <button onClick={() => onExplain(r)} className="mt-3 flex items-center gap-1.5 rounded-md bg-a-tutor px-3 py-1.5 text-[12.5px] font-semibold text-slate-ink hover:brightness-110">
            <Sparkles size={13} />Que el tutor explique el error (1 llamada a Haiku)
          </button>
        </div>
      )}
    </li>
  );
}

// --- permiso

function Confirm({ c, onYes, onNo }: { c: Confirmation; onYes: () => void; onNo: () => void }) {
  const yes = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    yes.current?.focus();
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onNo(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onNo]);
  const cat = CATEGORY[c.category] ?? CATEGORY.peligroso;
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="perm-title" className="fixed inset-0 z-50 grid place-items-center bg-black/55 p-4">
      <div className="w-full max-w-[560px] rounded-2xl bg-panel p-6 shadow-2xl ring-1 ring-line-2">
        <p className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: cat.color }}><ShieldAlert size={16} />{cat.text}</p>
        <h2 id="perm-title" className="mt-2 text-[19px] font-bold">¿Ejecuto este comando?</h2>
        <pre className="mt-4 whitespace-pre-wrap break-all rounded-lg bg-slate-ink px-4 py-3 font-mono text-[13.5px]">
          <span className="text-a-developer">{c.cwd ? `${c.cwd} ` : ""}›</span> {c.command}
        </pre>
        <p className="mt-4 text-[13px] font-medium text-muted">Por qué te lo pregunto</p>
        <ul className="mt-1.5 flex flex-col gap-1">
          {c.reasons.map((r) => <li key={r} className="flex gap-2 text-[14px]"><span className="mt-[8px] size-1.5 shrink-0 rounded-full" style={{ background: cat.color }} />{r}</li>)}
        </ul>
        <p className="mt-4 text-[12.5px] text-faint">El permiso vale solo para este comando exacto, una vez y durante {Math.round(c.expires_in / 60)} minutos.</p>
        <div className="mt-5 flex justify-end gap-2">
          <button onClick={onNo} className="rounded-lg border border-line-2 px-4 py-2 text-[14px] hover:bg-panel-2">Cancelar</button>
          <button ref={yes} onClick={onYes} className="rounded-lg px-4 py-2 text-[14px] font-semibold text-slate-ink hover:brightness-110" style={{ background: cat.color }}>Sí, ejecutar</button>
        </div>
      </div>
    </div>
  );
}

// --- página

export function Terminal() {
  const { project, demo, connected, listen, launch, running: agentRunning } = useStore();
  const client = (demo ? demoApi : api) as Client;
  const [info, setInfo] = useState<TerminalInfo | null>(null);
  const [runs, setRuns] = useState<CommandRun[]>([]);
  const [cmd, setCmd] = useState("");
  const [cwd, setCwd] = useState("");
  const [stdin, setStdin] = useState("");
  const [showStdin, setShowStdin] = useState(false);
  const [bg, setBg] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [ask, setAsk] = useState<{ c: Confirmation; body: NewCommand } | null>(null);
  const [past, setPast] = useState<string[]>([]);
  const [pos, setPos] = useState(-1);
  const [note, setNote] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const pid = project?.id;

  const load = useCallback(async () => {
    if (!pid) return;
    try {
      const t = await client.terminal(pid);
      setInfo(t);
      setRuns([...t.history].reverse());
      setPast([...new Set(t.history.map((h) => h.command))]);
    } catch (e) { setErr((e as Error).message); }
  }, [pid, client]);
  useEffect(() => { load(); }, [load]);

  const upsert = useCallback((r: CommandRun) => setRuns((rs) => (rs.some((x) => x.id === r.id) ? rs.map((x) => (x.id === r.id ? { ...x, ...r } : x)) : [...rs, r])), []);
  // Salida en directo
  useEffect(() => listen((m) => {
    if (m.type === "term_start" || m.type === "term_end") {
      const r = m.run as CommandRun;
      if (r.project_id !== pid) return;
      upsert(r);
      if (m.type === "term_end") client.terminal(r.project_id).then(setInfo).catch(() => {});
    } else if (m.type === "term_out") {
      setRuns((rs) => rs.map((x) => (x.id === m.id ? { ...x, output: (x.output ?? "") + String(m.text) } : x)));
    } else if (m.type === "term_url") {
      setRuns((rs) => rs.map((x) => (x.id === m.id ? { ...x, url: String(m.url) } : x)));
    }
  }), [listen, pid, upsert, client]);
  // Sin directo: consulta cada segundo lo que esté en marcha
  const liveIds = runs.filter((r) => r.status === "ejecutando").map((r) => r.id).join(",");
  useEffect(() => {
    if (connected || !liveIds) return;
    const id = window.setInterval(() => liveIds.split(",").forEach((x) => client.getCommand(Number(x)).then(upsert).catch(() => {})), 1000);
    return () => window.clearInterval(id);
  }, [connected, liveIds, client, upsert]);
  const lastLen = runs.length ? (runs[runs.length - 1].output ?? "").length : 0;
  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [runs.length, lastLen]);

  const send = async (body: NewCommand) => {
    if (!pid) return;
    setErr(null); setNote(null);
    try {
      const r = await client.runCommand(pid, body);
      upsert(r);
      setPast((p) => [body.command, ...p.filter((x) => x !== body.command)]);
      setPos(-1);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 428) { setAsk({ c: e.body as unknown as Confirmation, body }); return false; }
      setErr((e as Error).message);
      return false;
    }
  };
  const submit = async () => {
    const c = cmd.trim();
    if (!c) return;
    if (await send({ command: c, cwd, background: bg, ...(showStdin && stdin ? { stdin } : {}) })) setCmd("");
  };
  const explain = async (r: CommandRun) => {
    const where = (r.errors ?? []).map((e) => `${e.file}:${e.line} ${e.message}`).join("\n");
    const tail = (r.output ?? "").split("\n").slice(-60).join("\n");
    try {
      await launch({ agent: "tutor", task: `Explica este error y cómo arreglarlo, sin cambiar archivos.\nComando: ${r.command}\nDónde:\n${where}\nSalida (final):\n${tail}` });
      setNote("El tutor lo está mirando: la respuesta sale en Tareas.");
    } catch (e) { setErr((e as Error).message); }
  };

  if (!project) return <Empty title="Primero añade un proyecto">La terminal trabaja dentro de la carpeta del proyecto.</Empty>;
  const background = runs.filter((r) => r.background && r.status === "ejecutando");
  const fgBusy = runs.some((r) => !r.background && r.status === "ejecutando");

  return (
    <div className="mx-auto grid max-w-[1400px] gap-6 xl:grid-cols-[minmax(0,1fr)_330px]">
      <section aria-label="Terminal" className="flex h-[calc(100vh-130px)] min-h-[520px] flex-col overflow-hidden rounded-2xl bg-slate-ink ring-1 ring-line xl:sticky xl:top-0">
        <header className="flex flex-wrap items-center gap-3 border-b border-line bg-panel/60 px-4 py-2.5">
          <TerminalSquare size={16} className="text-a-developer" />
          <span className="text-[13.5px] font-semibold">{project.name}</span>
          <span className="truncate font-mono text-[12px] text-faint" title={project.path}>{project.path}</span>
          <span className="ml-auto text-[12px] text-muted">{info?.targets.venv ? "python y pip usan el .venv del proyecto" : "sin .venv"}</span>
        </header>
        <div className="scroll-thin flex-1 overflow-y-auto px-4">
          {runs.length === 0 && (
            <p className="py-6 text-[14px] text-muted">Aquí verás cada comando con su salida. Prueba con uno de «Ejecutar el proyecto» o escribe abajo, por ejemplo <span className="font-mono text-fg">python --version</span>.</p>
          )}
          <ol>{runs.map((r) => <Run key={r.id} r={r} client={client} onExplain={explain} />)}</ol>
          <div ref={bottom} />
        </div>
        <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="border-t border-line bg-panel/60 px-4 py-3">
          {showStdin && (
            <div className="mb-2">
              <label htmlFor="stdin" className="text-[12px] text-muted">Entrada del programa: lo que escribirías por teclado, una respuesta por línea</label>
              <textarea id="stdin" value={stdin} onChange={(e) => setStdin(e.target.value)} rows={3}
                className="mt-1 w-full resize-y rounded-lg bg-slate-ink px-3 py-2 font-mono text-[13px] ring-1 ring-line" />
            </div>
          )}
          <div className="flex items-center gap-2">
            <label className="sr-only" htmlFor="cwd">Carpeta</label>
            <input id="cwd" value={cwd} onChange={(e) => setCwd(e.target.value)} placeholder="raíz" title="Carpeta de trabajo dentro del proyecto"
              className="w-[110px] rounded-md bg-slate-ink px-2 py-2 font-mono text-[12.5px] text-a-developer ring-1 ring-line placeholder:text-faint" />
            <span className="select-none font-mono text-a-developer">›</span>
            <label className="sr-only" htmlFor="cmd">Comando</label>
            <input id="cmd" value={cmd} autoFocus autoComplete="off" spellCheck={false}
              onChange={(e) => { setCmd(e.target.value); setPos(-1); }}
              onKeyDown={(e) => {
                if (e.key === "ArrowUp" && past.length) { e.preventDefault(); const n = Math.min(pos + 1, past.length - 1); setPos(n); setCmd(past[n]); }
                if (e.key === "ArrowDown") { e.preventDefault(); const n = pos - 1; setPos(n); setCmd(n >= 0 ? past[n] : ""); }
              }}
              placeholder="python main.py" className="min-w-0 flex-1 bg-transparent py-2 font-mono text-[14px] outline-none placeholder:text-faint" />
            <button type="button" onClick={() => setShowStdin(!showStdin)} aria-pressed={showStdin} title="Dar entrada por teclado al programa"
              className={`rounded-md p-2 ${showStdin ? "bg-panel-2 text-fg" : "text-muted hover:text-fg"}`}><Keyboard size={16} /></button>
            <label className="flex items-center gap-1.5 text-[12.5px] text-muted" title="Para servidores: sigue en marcha hasta que lo pares">
              <input type="checkbox" checked={bg} onChange={(e) => setBg(e.target.checked)} className="accent-[var(--color-a-reviewer)]" />2.º plano
            </label>
            <button disabled={!cmd.trim() || (fgBusy && !bg)} className="flex items-center gap-1.5 rounded-lg bg-a-developer px-3.5 py-2 text-[13px] font-semibold text-slate-ink disabled:opacity-40">
              <CornerDownLeft size={14} />Ejecutar
            </button>
          </div>
          {err && <p className="mt-2 text-[13px] text-bad">{err}</p>}
          {note && <p className="mt-2 text-[13px] text-ok">{note}</p>}
          <p className="mt-2 text-[12px] text-faint">Un comando cada vez, sin ; && | &gt;. Lo que instala, borra, usa la red, sale del proyecto o no es una herramienta conocida te pide permiso antes. 0 tokens.</p>
        </form>
      </section>

      <aside className="flex flex-col gap-7">
        <Section title="Ejecutar el proyecto">
          {info?.targets.run.length ? (
            <ul className="flex flex-col gap-2">
              {info.targets.run.map((t) => (
                <li key={t.command}>
                  <button onClick={() => send({ command: t.command, background: t.background })} disabled={!t.background && fgBusy}
                    className="flex w-full flex-col gap-1 rounded-xl bg-panel px-3.5 py-2.5 text-left hover:bg-panel-2 disabled:opacity-40">
                    <span className="flex items-center gap-2 text-[14px] font-medium">
                      {t.background ? <Server size={14} className="text-a-reviewer" /> : <Play size={14} className="text-a-developer" />}{t.label}
                    </span>
                    <span className="truncate font-mono text-[12px] text-muted">{t.command}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : <p className="text-[13px] text-muted">No veo cómo arrancar este proyecto (index.php, main.py, package.json…). Escribe el comando en la terminal.</p>}
        </Section>

        <Section title="Dependencias">
          {info?.targets.deps.length ? (
            <ul className="flex flex-col gap-2">
              {info.targets.deps.map((d) => (
                <li key={d.command} className="flex flex-col gap-2 rounded-xl bg-panel px-3.5 py-2.5">
                  <span className="flex items-center gap-2 text-[14px] font-medium"><Package size={14} className="text-a-architect" />{d.label}</span>
                  <span className="flex items-center gap-2 text-[12px] text-muted">
                    <span className="font-mono">{d.file}</span>
                    {d.installed === true && <span className="text-ok">instaladas</span>}
                    {d.installed === false && <span className="text-warn">sin instalar</span>}
                  </span>
                  <button onClick={() => send({ command: d.command, timeout: 600 })} disabled={fgBusy || !!agentRunning}
                    className="self-start rounded-md border border-line-2 px-2.5 py-1 font-mono text-[12px] hover:bg-panel-2 disabled:opacity-40">{d.command}</button>
                </li>
              ))}
            </ul>
          ) : <p className="text-[13px] text-muted">Sin requirements.txt, package.json ni composer.json.</p>}
          <p className="mt-2 text-[12px] text-faint">Se instalan dentro del proyecto (.venv, node_modules, vendor) y la app las añade a .gitignore. Siempre con tu permiso.</p>
        </Section>

        <Section title={`En segundo plano (${background.length} de 3)`}>
          {background.length ? (
            <ul className="flex flex-col gap-2">
              {background.map((r) => (
                <li key={r.id} className="flex flex-col gap-1.5 rounded-xl bg-panel px-3.5 py-2.5">
                  <span className="truncate font-mono text-[12.5px]">{r.command}</span>
                  <span className="flex items-center gap-2">
                    {r.url ? <a href={r.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-[13px] text-a-reviewer hover:underline"><ExternalLink size={13} />Abrir</a>
                      : <span className="text-[12px] text-faint">arrancando…</span>}
                    <button onClick={() => client.stopCommand(r.id)} className="ml-auto flex items-center gap-1 rounded-md border border-line-2 px-2 py-0.5 text-[12px] hover:bg-panel-2"><Square size={11} />Parar</button>
                  </span>
                </li>
              ))}
            </ul>
          ) : <p className="text-[13px] text-muted">Nada en marcha. Los servidores se paran solos al cerrar la app.</p>}
        </Section>

        <Section title="Aislamiento">
          <ul className="flex flex-col gap-1.5 text-[12.5px] leading-relaxed text-muted">
            <li>Sin shell: no se pueden encadenar ni redirigir órdenes.</li>
            <li>Siempre dentro de la carpeta del proyecto.</li>
            <li>Entorno limpio: sin tus claves, tokens ni contraseñas.</li>
            <li>2 minutos por comando (10 para instalar). Al parar se cierra todo lo que abrió.</li>
            <li>Los servidores solo escuchan en 127.0.0.1, este ordenador.</li>
            <li>No es una máquina virtual: el código que ejecutas tiene tus permisos de usuario.</li>
          </ul>
        </Section>
      </aside>

      {ask && <Confirm c={ask.c} onNo={() => setAsk(null)}
        onYes={async () => { const a = ask; setAsk(null); if (await send({ ...a.body, confirm: a.c.token })) setCmd(""); }} />}
    </div>
  );
}
