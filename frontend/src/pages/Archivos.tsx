// Explorador del proyecto: árbol de archivos, visor y editor, cambios y versiones con git.
// Todo lo de esta página es local: no gasta tokens.
import {
  ChevronDown, ChevronRight, FilePlus2, FileText, Folder, FolderOpen, FolderPlus, GitBranch, GitCommitHorizontal,
  History, Lock, Pencil, RotateCcw, Save, X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DiffView, STATUS_COLOR } from "../components/DiffView";
import { Empty, Pill, Section } from "../components/ui";
import { api, type Commit, type Diff, type FsEntry, type FsFile, type GitInfo } from "../lib/api";
import { demoApi } from "../lib/demo";
import { fmtAgo } from "../lib/agents";
import { useStore } from "../lib/store";

type Client = typeof api;
const STATUS_LETTER: Record<string, string> = { nuevo: "N", modificado: "M", borrado: "B", renombrado: "R", conflicto: "!", cambios: "•" };

export function openFileHash(path: string, line?: number) {
  window.location.hash = `/archivos?f=${encodeURIComponent(path)}${line ? `&l=${line}` : ""}`;
}
const hashParams = () => new URLSearchParams(window.location.hash.split("?")[1] ?? "");
const fileFromHash = () => hashParams().get("f");
const lineFromHash = () => Number(hashParams().get("l")) || null;

// --- árbol

function Node({ e, depth, client, pid, selected, onPick, version }: {
  e: FsEntry; depth: number; client: Client; pid: number; selected: string | null; onPick: (p: string) => void; version: number;
}) {
  const [open, setOpen] = useState(() => !!selected?.startsWith(e.path + "/"));
  const [kids, setKids] = useState<FsEntry[] | null>(null);
  useEffect(() => {
    if (e.type === "dir" && open) client.list(pid, e.path).then((r) => setKids(r.entries)).catch(() => setKids([]));
  }, [open, e.path, e.type, pid, client, version]);
  const pad = { paddingLeft: 10 + depth * 14 };
  const color = e.status ? STATUS_COLOR[e.status] : undefined;
  if (e.type === "dir") {
    return (
      <li>
        <button onClick={() => setOpen(!open)} aria-expanded={open} style={pad}
          className="flex w-full items-center gap-1.5 rounded-md py-1 pr-2 text-left text-[13.5px] text-fg/90 hover:bg-panel-2">
          {open ? <ChevronDown size={14} className="text-faint" /> : <ChevronRight size={14} className="text-faint" />}
          {open ? <FolderOpen size={15} className="text-a-reviewer" /> : <Folder size={15} className="text-a-reviewer" />}
          <span className="truncate">{e.name}</span>
          {e.read_only && <Lock size={11} className="text-faint" aria-label="solo lectura" />}
          {color && <span className="ml-auto size-1.5 rounded-full" style={{ background: color }} />}
        </button>
        {open && kids && (
          <ul>{kids.map((k) => <Node key={k.path} e={k} depth={depth + 1} client={client} pid={pid} selected={selected} onPick={onPick} version={version} />)}</ul>
        )}
      </li>
    );
  }
  const active = selected === e.path;
  return (
    <li>
      <button onClick={() => onPick(e.path)} aria-current={active ? "true" : undefined} style={{ paddingLeft: 10 + depth * 14 + 20 }}
        className={`flex w-full items-center gap-1.5 rounded-md py-1 pr-2 text-left text-[13.5px] ${active ? "bg-panel-2 text-fg" : "text-fg/80 hover:bg-panel-2"}`}>
        <FileText size={14} className="shrink-0 text-faint" />
        <span className="truncate" style={{ color }}>{e.name}</span>
        {e.read_only && <Lock size={11} className="shrink-0 text-faint" aria-label="solo lectura" />}
        {e.status && <span className="ml-auto font-mono text-[11px] font-semibold" style={{ color }}>{STATUS_LETTER[e.status]}</span>}
      </button>
    </li>
  );
}

// --- código con números de línea (lectura) y editor

function CodeView({ text, line }: { text: string; line?: number | null }) {
  const lines = text.replace(/\n$/, "").split("\n");
  const mark = useRef<HTMLTableRowElement>(null);
  useEffect(() => { mark.current?.scrollIntoView({ block: "center" }); }, [line, text]);
  return (
    <div className="scroll-thin max-h-[75vh] overflow-auto rounded-xl bg-slate-ink">
      <table className="w-full border-collapse font-mono text-[13px] leading-[1.65]">
        <tbody>
          {lines.map((l, i) => (
            <tr key={i} ref={line === i + 1 ? mark : undefined}
              style={line === i + 1 ? { background: "color-mix(in oklab, var(--color-bad) 18%, transparent)" } : undefined}>
              <td className={`w-[1%] select-none border-r border-line px-3 text-right ${line === i + 1 ? "font-semibold text-bad" : "text-faint"}`}>{i + 1}</td>
              <td className="whitespace-pre px-4 text-fg/90">{l || " "}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Editor({ value, onChange, onSave }: { value: string; onChange: (v: string) => void; onSave: () => void }) {
  const gutter = useRef<HTMLDivElement>(null);
  const n = value.split("\n").length;
  return (
    <div className="flex h-[min(70vh,720px)] overflow-hidden rounded-xl bg-slate-ink ring-1 ring-a-developer/40">
      <div ref={gutter} aria-hidden className="select-none overflow-hidden border-r border-line py-3 font-mono text-[13px] leading-[1.65] text-faint">
        {Array.from({ length: n }, (_, i) => <div key={i} className="px-3 text-right">{i + 1}</div>)}
      </div>
      <textarea value={value} onChange={(e) => onChange(e.target.value)} spellCheck={false} wrap="off" autoFocus
        aria-label="Contenido del archivo"
        onScroll={(e) => { if (gutter.current) gutter.current.scrollTop = e.currentTarget.scrollTop; }}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); onSave(); }
          if (e.key === "Tab") {
            e.preventDefault();
            const t = e.currentTarget, s = t.selectionStart;
            onChange(value.slice(0, s) + "    " + value.slice(t.selectionEnd));
            requestAnimationFrame(() => { t.selectionStart = t.selectionEnd = s + 4; });
          }
        }}
        className="scroll-thin flex-1 resize-none bg-transparent px-4 py-3 font-mono text-[13px] leading-[1.65] text-fg outline-none" />
    </div>
  );
}

// --- archivo abierto

type Tab = "codigo" | "cambios" | "historial";

function FilePanel({ client, pid, path, status, onChanged, onClose, busy, line }: {
  client: Client; pid: number; path: string; status: string | null; onChanged: () => void; onClose: () => void; busy: boolean; line: number | null;
}) {
  const [file, setFile] = useState<FsFile | null>(null);
  const [tab, setTab] = useState<Tab>("codigo");
  const [draft, setDraft] = useState<string | null>(null);
  const [diff, setDiff] = useState<Diff | null>(null);
  const [log, setLog] = useState<Commit[] | null>(null);
  const [base, setBase] = useState("HEAD");
  const [version, setVersion] = useState<FsFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    setErr(null);
    try { setFile(await client.readFile(pid, path)); } catch (e) { setErr((e as Error).message); setFile(null); }
  }, [client, pid, path]);
  useEffect(() => { setDraft(null); setTab("codigo"); setVersion(null); setBase("HEAD"); setNote(null); load(); }, [load]);
  useEffect(() => {
    if (tab === "cambios") client.diff(pid, path, base).then(setDiff).catch((e) => setErr((e as Error).message));
    if (tab === "historial" || tab === "cambios") client.fileLog(pid, path).then(setLog).catch(() => setLog([]));
  }, [tab, base, client, pid, path, file?.sha]);

  const dirty = draft !== null && draft !== file?.text;
  const save = async () => {
    if (!file || draft === null) return;
    setErr(null);
    try {
      await client.saveFile(pid, path, draft, file.sha);
      setDraft(null); setNote("Guardado"); await load(); onChanged();
    } catch (e) { setErr((e as Error).message); }
  };
  const readOnly = file?.read_only || file?.binary || file?.too_big;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="min-w-0 truncate font-mono text-[15px] font-semibold">{path}</h2>
        {status && <Pill color={STATUS_COLOR[status]}>{status}</Pill>}
        {file?.read_only && <Pill><Lock size={11} />solo lectura</Pill>}
        {dirty && <Pill color="var(--color-a-developer)">sin guardar</Pill>}
        {note && !dirty && <span className="text-[13px] text-ok">{note}</span>}
        <button onClick={onClose} className="ml-auto rounded-md p-1 text-muted hover:text-fg" aria-label="Cerrar archivo"><X size={17} /></button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div role="tablist" aria-label="Vista" className="flex rounded-lg bg-slate-ink p-0.5">
          {([["codigo", "Código"], ["cambios", "Cambios"], ["historial", "Historial"]] as [Tab, string][]).map(([id, label]) => (
            <button key={id} role="tab" aria-selected={tab === id} onClick={() => { setTab(id); setVersion(null); }} disabled={dirty && id !== "codigo"}
              className={`rounded-md px-3 py-1.5 text-[13px] disabled:opacity-40 ${tab === id ? "bg-panel-2 font-semibold text-fg" : "text-muted hover:text-fg"}`}>
              {label}
            </button>
          ))}
        </div>
        {tab === "codigo" && !readOnly && (draft === null ? (
          <button onClick={() => { setDraft(file?.text ?? ""); setNote(null); }} disabled={busy}
            title={busy ? "Hay una tarea en marcha" : undefined}
            className="ml-auto flex items-center gap-1.5 rounded-lg border border-line-2 px-3 py-1.5 text-[13px] hover:bg-panel-2 disabled:opacity-40">
            <Pencil size={14} /> Editar
          </button>
        ) : (
          <div className="ml-auto flex gap-2">
            <button onClick={() => setDraft(null)} className="flex items-center gap-1.5 rounded-lg border border-line-2 px-3 py-1.5 text-[13px] text-muted hover:text-fg">
              <RotateCcw size={14} /> Descartar
            </button>
            <button onClick={save} disabled={!dirty || busy}
              className="flex items-center gap-1.5 rounded-lg bg-a-developer px-3.5 py-1.5 text-[13px] font-semibold text-slate-ink disabled:opacity-40">
              <Save size={14} /> Guardar <span className="font-normal opacity-70">Ctrl+S</span>
            </button>
          </div>
        ))}
        {tab === "cambios" && (
          <label className="ml-auto flex items-center gap-2 text-[13px] text-muted">
            Comparar con
            <select value={base} onChange={(e) => setBase(e.target.value)} className="rounded-lg border border-line bg-slate-ink px-2 py-1.5 text-[13px] text-fg">
              <option value="HEAD">la última versión guardada</option>
              {(log ?? []).map((c) => <option key={c.hash} value={c.hash}>{c.short}: {c.message}</option>)}
            </select>
          </label>
        )}
      </div>

      {err && <p className="text-[13px] text-bad">{err}</p>}

      {tab === "codigo" && file && (
        file.binary ? <Empty title="Archivo binario">No se puede mostrar como texto.</Empty>
          : file.too_big ? <Empty title="Archivo demasiado grande">Ábrelo con tu editor: pesa {(file.size / 1024).toFixed(0)} KB.</Empty>
          : draft !== null ? <Editor value={draft} onChange={setDraft} onSave={save} />
          : <CodeView text={file.text ?? ""} line={line} />
      )}
      {tab === "cambios" && diff && <DiffView diff={diff} empty={base === "HEAD" ? "Igual que en la última versión guardada." : "Sin diferencias con esa versión."} />}
      {tab === "historial" && (version ? (
        <div className="flex flex-col gap-3">
          <button onClick={() => setVersion(null)} className="self-start text-[13px] text-muted hover:text-fg">← Volver al historial</button>
          <p className="text-[13px] text-muted">Así estaba en esa versión (solo lectura).</p>
          <CodeView text={version.text ?? ""} />
        </div>
      ) : log && log.length === 0 ? (
        <Empty title="Sin versiones guardadas">Este archivo aún no está en ninguna versión. Guárdala desde la vista general.</Empty>
      ) : (
        <ol className="flex flex-col">
          {(log ?? []).map((c) => (
            <li key={c.hash} className="flex flex-wrap items-center gap-3 border-b border-line py-2.5 text-[14px]">
              <span className="font-mono text-[12px] text-a-architect">{c.short}</span>
              <span className="min-w-0 flex-1 truncate">{c.message}</span>
              <span className="text-[12px] text-faint">{c.author}, {fmtAgo(c.time)}</span>
              <button onClick={async () => setVersion(await client.readFile(pid, path, c.hash))} className="text-[13px] text-muted hover:text-fg">Ver</button>
              <button onClick={() => { setBase(c.hash); setTab("cambios"); }} className="text-[13px] text-muted hover:text-fg">Comparar con ahora</button>
            </li>
          ))}
        </ol>
      ))}
    </div>
  );
}

// --- vista general: cambios sin guardar y versiones

function Overview({ client, pid, git, onOpen, reload, busy }: {
  client: Client; pid: number; git: GitInfo | null; onOpen: (p: string) => void; reload: () => void; busy: boolean;
}) {
  const [diff, setDiff] = useState<Diff | null>(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const changes = git?.changes.length ?? 0;
  useEffect(() => {
    if (git?.repo) client.diff(pid).then(setDiff).catch((e) => setErr((e as Error).message));
  }, [git, client, pid]);

  if (git && !git.repo) return <Empty title="Este proyecto no usa git">Sin git se pueden ver y editar archivos, pero no comparar versiones.</Empty>;
  const commit = async () => {
    setErr(null); setOk(null);
    try { const c = await client.commit(pid, msg); setMsg(""); setOk(`Versión ${c.short} guardada.`); reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="flex flex-col gap-8">
      <Section title="Cambios sin guardar en una versión" aside={git?.branch && <span className="flex items-center gap-1.5 text-[13px] text-muted"><GitBranch size={14} />{git.branch}</span>}>
        {changes > 0 && (
          <form onSubmit={(e) => { e.preventDefault(); if (msg.trim()) commit(); }} className="mb-4 flex flex-wrap gap-2">
            <label className="sr-only" htmlFor="msg">Descripción de la versión</label>
            <input id="msg" value={msg} onChange={(e) => setMsg(e.target.value)} maxLength={200}
              placeholder="Describe la versión, por ejemplo: Login con consultas preparadas"
              className="min-w-[260px] flex-1 rounded-lg bg-slate-ink px-3 py-2 text-[14px] placeholder:text-faint" />
            <button disabled={!msg.trim() || busy} title={busy ? "Hay una tarea en marcha" : "Hace un commit de git con todos los cambios, menos .claude/"}
              className="flex items-center gap-1.5 rounded-lg bg-a-architect px-4 py-2 text-[13px] font-semibold text-slate-ink disabled:opacity-40">
              <GitCommitHorizontal size={15} /> Guardar versión ({changes} {changes === 1 ? "archivo" : "archivos"})
            </button>
          </form>
        )}
        {err && <p className="mb-3 text-[13px] text-bad">{err}</p>}
        {ok && <p className="mb-3 text-[13px] text-ok">{ok}</p>}
        {diff ? <DiffView diff={diff} onOpenFile={onOpen} empty="Todo está guardado: no hay cambios desde la última versión." /> : <p className="text-[13px] text-muted">Cargando…</p>}
      </Section>
      <Section title="Versiones guardadas">
        {git?.commits.length ? (
          <ol className="relative ml-1.5 border-l border-line-2">
            {git.commits.map((c) => (
              <li key={c.hash} className="relative pb-4 pl-5">
                <span className="absolute -left-[5px] top-1.5 size-2.5 rounded-full bg-a-architect" />
                <p className="text-[14px]">{c.message}</p>
                <p className="text-[12px] text-faint"><span className="font-mono">{c.short}</span>, {c.author}, {fmtAgo(c.time)}</p>
              </li>
            ))}
          </ol>
        ) : <p className="text-[14px] text-muted">Aún no hay ninguna. Guarda la primera cuando el proyecto funcione.</p>}
      </Section>
    </div>
  );
}

// --- página

export function Archivos() {
  const { project, demo, running } = useStore();
  const client = (demo ? demoApi : api) as Client;
  const [root, setRoot] = useState<FsEntry[] | null>(null);
  const [git, setGit] = useState<GitInfo | null>(null);
  const [selected, setSelected] = useState<string | null>(fileFromHash);
  const [line, setLine] = useState<number | null>(lineFromHash);
  const [version, setVersion] = useState(0);
  const [creating, setCreating] = useState<null | "file" | "dir">(null);
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const pid = project?.id;

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  useEffect(() => {
    if (!pid) return;
    client.list(pid).then((r) => setRoot(r.entries)).catch((e) => setErr((e as Error).message));
    client.git(pid).then(setGit).catch(() => setGit(null));
  }, [pid, client, version]);
  // Al terminar una tarea, los agentes pueden haber cambiado archivos
  useEffect(() => { if (!running) reload(); }, [running, reload]);
  useEffect(() => {
    const onHash = () => { setSelected(fileFromHash()); setLine(lineFromHash()); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const statusOf = useMemo(() => Object.fromEntries((git?.changes ?? []).map((c) => [c.path, c.status])), [git]);
  const pick = (p: string) => openFileHash(p);
  const close = () => { window.location.hash = "/archivos"; };

  const create = async () => {
    if (!pid || !name.trim()) return;
    setErr(null);
    const path = name.trim().replace(/\\/g, "/");
    try {
      if (creating === "dir") await client.createDir(pid, path);
      else { await client.createFile(pid, path); pick(path); }
      setCreating(null); setName(""); reload();
    } catch (e) { setErr((e as Error).message); }
  };

  if (!project) return <Empty title="Primero añade un proyecto">Ve a Proyectos y elige su carpeta.</Empty>;
  return (
    <div className="mx-auto grid max-w-[1400px] gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
      <aside className="flex flex-col gap-3 self-start rounded-2xl bg-panel p-3 lg:sticky lg:top-0">
        <div className="flex items-center gap-2 px-1">
          <button onClick={close} className="min-w-0 flex-1 truncate text-left text-[14px] font-semibold hover:text-a-developer" title={project.path}>
            {project.name}
          </button>
          <button onClick={() => { setCreating("file"); setName(""); }} disabled={!!running} aria-label="Nuevo archivo" title="Nuevo archivo"
            className="rounded-md p-1.5 text-muted hover:bg-panel-2 hover:text-fg disabled:opacity-40"><FilePlus2 size={16} /></button>
          <button onClick={() => { setCreating("dir"); setName(""); }} disabled={!!running} aria-label="Nueva carpeta" title="Nueva carpeta"
            className="rounded-md p-1.5 text-muted hover:bg-panel-2 hover:text-fg disabled:opacity-40"><FolderPlus size={16} /></button>
        </div>
        {creating && (
          <form onSubmit={(e) => { e.preventDefault(); create(); }} className="flex flex-col gap-1.5 px-1">
            <label className="text-[12px] text-muted" htmlFor="nuevo">{creating === "dir" ? "Carpeta nueva" : "Archivo nuevo"}, ruta dentro del proyecto</label>
            <input id="nuevo" value={name} onChange={(e) => setName(e.target.value)} autoFocus
              onKeyDown={(e) => { if (e.key === "Escape") setCreating(null); }}
              placeholder={creating === "dir" ? "docs" : "src/index.php"}
              className="rounded-md bg-slate-ink px-2.5 py-1.5 font-mono text-[13px]" />
          </form>
        )}
        {err && <p className="px-1 text-[12px] text-bad">{err}</p>}
        <nav aria-label="Archivos del proyecto" className="scroll-thin max-h-[calc(100vh-220px)] overflow-y-auto">
          {root ? (
            <ul>{root.map((e) => <Node key={e.path} e={e} depth={0} client={client} pid={project.id} selected={selected} onPick={pick} version={version} />)}</ul>
          ) : <p className="px-2 text-[13px] text-muted">Cargando…</p>}
        </nav>
        <p className="flex flex-wrap gap-x-3 gap-y-1 border-t border-line px-1 pt-3 text-[11.5px] text-muted">
          {["nuevo", "modificado", "borrado"].map((s) => (
            <span key={s} className="flex items-center gap-1"><span className="font-mono font-semibold" style={{ color: STATUS_COLOR[s] }}>{STATUS_LETTER[s]}</span>{s}</span>
          ))}
          <span className="flex items-center gap-1"><Lock size={10} />solo lectura</span>
        </p>
      </aside>

      <div className="min-w-0">
        {running && <p className="mb-4 flex items-center gap-2 rounded-lg bg-panel px-3 py-2 text-[13px] text-warn"><History size={14} />Hay una tarea en marcha: puedes mirar, pero no editar hasta que termine.</p>}
        {selected
          ? <FilePanel client={client} pid={project.id} path={selected} status={statusOf[selected] ?? null} onChanged={reload} onClose={close} busy={!!running} line={line} />
          : <Overview client={client} pid={project.id} git={git} onOpen={pick} reload={reload} busy={!!running} />}
      </div>
    </div>
  );
}
