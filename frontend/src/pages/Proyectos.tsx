import { FolderPlus, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type AuditEntry } from "../lib/api";
import { demoApi } from "../lib/demo";
import { Empty } from "../components/ui";
import { fmtAgo } from "../lib/agents";
import { useStore } from "../lib/store";

// Registro de actividad: lo que cambia archivos, pide permiso o se rechaza queda apuntado (sin secretos).
const KIND: Record<string, { text: string; color: string }> = {
  acceso_rechazado: { text: "Acceso rechazado", color: "var(--color-bad)" },
  comando_bloqueado: { text: "Comando bloqueado", color: "var(--color-bad)" },
  permiso_pedido: { text: "Permiso pedido", color: "var(--color-warn)" },
  permiso_concedido: { text: "Permiso concedido", color: "var(--color-warn)" },
  pruebas_permitidas: { text: "Pruebas permitidas", color: "var(--color-warn)" },
  pruebas_sin_permiso: { text: "Permiso de pruebas retirado", color: "var(--color-muted)" },
  sesion_iniciada: { text: "Sesión iniciada", color: "var(--color-ok)" },
  proyecto_añadido: { text: "Proyecto añadido", color: "var(--color-a-architect)" },
  proyecto_quitado: { text: "Proyecto quitado", color: "var(--color-muted)" },
  archivo_creado: { text: "Archivo creado", color: "var(--color-a-developer)" },
  archivo_modificado: { text: "Archivo modificado", color: "var(--color-a-developer)" },
  carpeta_creada: { text: "Carpeta creada", color: "var(--color-a-developer)" },
  version_guardada: { text: "Versión guardada", color: "var(--color-a-architect)" },
  hooks_actualizados: { text: "Guardián actualizado", color: "var(--color-ok)" },
};

function Activity() {
  const { demo, project } = useStore();
  const [rows, setRows] = useState<AuditEntry[] | null>(null);
  const [onlyAlerts, setOnlyAlerts] = useState(false);
  useEffect(() => {
    (demo ? demoApi : api).audit(project?.id).then(setRows).catch(() => setRows([]));
  }, [demo, project?.id]);
  const alerts = new Set(["acceso_rechazado", "comando_bloqueado", "permiso_pedido", "permiso_concedido", "pruebas_permitidas"]);
  const shown = (rows ?? []).filter((r) => !onlyAlerts || alerts.has(r.kind));
  return (
    <section className="lg:col-span-2">
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-[18px] font-semibold"><ShieldCheck size={18} className="text-ok" />Registro de actividad</h2>
          <p className="mt-1 max-w-[70ch] text-[14px] text-muted">Lo que cambia archivos, pide tu permiso o la app rechaza. Las tareas y los comandos tienen además su propio historial.</p>
        </div>
        <label className="ml-auto flex items-center gap-2 text-[13px] text-muted">
          <input type="checkbox" checked={onlyAlerts} onChange={(e) => setOnlyAlerts(e.target.checked)} className="accent-[var(--color-warn)]" />
          Solo permisos y rechazos
        </label>
      </div>
      {rows === null ? <p className="mt-4 text-[13px] text-muted">Cargando…</p> : shown.length === 0 ? (
        <p className="mt-4 text-[14px] text-muted">Nada que mostrar todavía.</p>
      ) : (
        <div className="scroll-thin mt-4 max-h-[420px] overflow-auto rounded-xl bg-panel">
          <table className="w-full border-collapse text-[13.5px]">
            <thead className="sticky top-0 bg-panel text-left text-[12px] text-muted">
              <tr><th className="px-4 py-2.5 font-medium">Cuándo</th><th className="px-4 py-2.5 font-medium">Qué</th><th className="px-4 py-2.5 font-medium">Detalle</th></tr>
            </thead>
            <tbody>
              {shown.map((r) => {
                const k = KIND[r.kind] ?? { text: r.kind, color: "var(--color-muted)" };
                return (
                  <tr key={r.id} className="border-t border-line">
                    <td className="whitespace-nowrap px-4 py-2 text-muted">{fmtAgo(r.t)}</td>
                    <td className="whitespace-nowrap px-4 py-2"><span className="flex items-center gap-2"><span className="size-1.5 rounded-full" style={{ background: k.color }} />{k.text}</span></td>
                    <td className="px-4 py-2 font-mono text-[12.5px] text-fg/85 [overflow-wrap:anywhere]">{r.detail}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function Proyectos() {
  const { projects, project, setProjectId, addProject, removeProject, demo } = useStore();
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const [path, setPath] = useState("");
  const [base, setBase] = useState("");

  // Por defecto, la ruta empieza en tu Escritorio: solo falta escribir el nombre de la carpeta.
  useEffect(() => {
    (demo ? demoApi : api).defaults().then((d) => {
      const b = d.project_base.endsWith(d.sep) ? d.project_base : d.project_base + d.sep;
      setBase(b);
      setPath((p) => p || b);
    }).catch(() => {});
  }, [demo]);
  const [name, setName] = useState("");
  const [test, setTest] = useState("");
  const [create, setCreate] = useState(true);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const trimmed = path.trim().replace(/[\\/]+$/, "");
  const isBase = !!base && trimmed.toLowerCase() === base.replace(/[\\/]+$/, "").toLowerCase();
  const submit = async () => {
    setMsg(null);
    if (isBase) { setMsg({ ok: false, text: "Escribe al final el nombre de la carpeta del proyecto." }); return; }
    try {
      await addProject({ path: path.trim(), name: name.trim() || undefined, create, test_command: test.trim() || undefined });
      setMsg({ ok: true, text: "Proyecto añadido. Se ha copiado la plantilla de agentes a su carpeta .claude." });
      setPath(base); setName(""); setTest("");
    } catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
  };

  return (
    <div className="mx-auto grid max-w-[1240px] gap-10 lg:grid-cols-[1fr_400px]">
      <section>
        <h1 className="text-[clamp(26px,3vw,34px)] font-bold tracking-[-0.02em]">Proyectos</h1>
        <p className="mt-2 max-w-[62ch] text-[15px] text-muted">Cada proyecto tiene su propia carpeta, su contexto y su historial. Nada se mezcla entre ellos.</p>
        <div className="mt-6">
          {projects.length === 0 ? <Empty title="Aún no hay proyectos">Añade la carpeta de una práctica o de un proyecto con el formulario.</Empty> : (
            <ul className="divide-y divide-line overflow-hidden rounded-xl bg-panel">
              {projects.map((p) => (
                <li key={p.id}>
                  <button onClick={() => setProjectId(p.id)} aria-current={p.id === project?.id ? "true" : undefined}
                    className={`flex w-full items-center gap-4 px-5 py-4 text-left ${p.id === project?.id ? "bg-panel-2" : "hover:bg-panel-2/60"}`}>
                    <span className={`size-2 rounded-full ${p.id === project?.id ? "bg-a-developer" : "bg-line-2"}`} />
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{p.name}</span>
                      <span className="block truncate font-mono text-[12px] text-muted">{p.path}</span>
                    </span>
                    <span className="text-[12px] text-faint">{fmtAgo(p.created)}</span>
                  </button>
                  <div className="flex items-center justify-end gap-3 px-5 pb-3 text-[12.5px]">
                    {confirmId === p.id ? (
                      <>
                        <span className="text-muted">Se quita de la lista; no se borra ningún archivo.</span>
                        <button onClick={() => { removeProject(p.id); setConfirmId(null); }} className="font-medium text-warn hover:underline">Quitar</button>
                        <button onClick={() => setConfirmId(null)} className="text-muted hover:text-fg">Cancelar</button>
                      </>
                    ) : (
                      <button onClick={() => setConfirmId(p.id)} className="text-muted hover:text-fg">Quitar de la lista</button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="flex h-fit flex-col gap-4 rounded-xl bg-panel p-5">
        <h2 className="flex items-center gap-2 text-[15px] font-semibold"><FolderPlus size={18} className="text-a-developer" />Añadir proyecto</h2>
        <label className="flex flex-col gap-1.5 text-[13px] text-muted">Carpeta del proyecto (empieza en tu Escritorio)
          <input required value={path} onChange={(e) => setPath(e.target.value)} placeholder={base ? `${base}practica-login` : "C:\\Users\\tu-usuario\\Desktop\\practica-login"}
            className="rounded-lg bg-slate-ink px-3 py-2 font-mono text-[13px] text-fg placeholder:text-faint" />
        </label>
        <label className="flex flex-col gap-1.5 text-[13px] text-muted">Nombre (opcional)
          <input value={name} onChange={(e) => setName(e.target.value)} className="rounded-lg bg-slate-ink px-3 py-2 text-[14px] text-fg" />
        </label>
        <label className="flex flex-col gap-1.5 text-[13px] text-muted">Comando de pruebas (opcional)
          <input value={test} onChange={(e) => setTest(e.target.value)} placeholder="python -m unittest discover -s tests -q"
            className="rounded-lg bg-slate-ink px-3 py-2 font-mono text-[13px] text-fg placeholder:text-faint" />
          <span className="text-[12px] text-faint">La app lo ejecuta tras cada cambio, sin gastar tokens.</span>
        </label>
        <label className="flex items-center gap-2 text-[13px] text-muted">
          <input type="checkbox" checked={create} onChange={(e) => setCreate(e.target.checked)} className="size-4 accent-[var(--color-a-developer)]" />
          Crear la carpeta si no existe
        </label>
        {isBase && <p className="text-[13px] text-muted">Añade al final el nombre de la carpeta, por ejemplo <span className="font-mono text-fg">practica-login</span>.</p>}
        {msg && <p className={`text-[13px] ${msg.ok ? "text-ok" : "text-bad"}`}>{msg.text}</p>}
        <button type="submit" disabled={isBase || !trimmed}
          className="rounded-lg bg-a-developer px-4 py-2 text-sm font-semibold text-slate-ink hover:brightness-110 disabled:opacity-40">Añadir proyecto</button>
      </form>
      <Activity />
    </div>
  );
}
