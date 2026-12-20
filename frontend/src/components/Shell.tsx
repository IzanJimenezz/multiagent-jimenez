import { Activity, BarChart3, FileCode2, FolderGit2, GraduationCap, SquareTerminal, LayoutGrid, MessageSquareCode, Users } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { useStore } from "../lib/store";
import { Lamp, Pill } from "./ui";

export type Page = "panel" | "tareas" | "practicas" | "archivos" | "terminal" | "agentes" | "monitor" | "consumo" | "proyectos";

const NAV: { id: Page; label: string; icon: typeof LayoutGrid }[] = [
  { id: "panel", label: "Panel", icon: LayoutGrid },
  { id: "tareas", label: "Tareas", icon: MessageSquareCode },
  { id: "practicas", label: "Prácticas", icon: GraduationCap },
  { id: "archivos", label: "Archivos", icon: FileCode2 },
  { id: "terminal", label: "Terminal", icon: SquareTerminal },
  { id: "monitor", label: "Monitor", icon: Activity },
  { id: "agentes", label: "Agentes", icon: Users },
  { id: "consumo", label: "Consumo", icon: BarChart3 },
  { id: "proyectos", label: "Proyectos", icon: FolderGit2 },
];

function Logo() {
  return (
    <div className="flex items-center gap-2.5 px-2">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden>
        <rect width="32" height="32" rx="8" fill="var(--color-panel-2)" />
        <path d="M5 21h6l3-9 3 9h10" fill="none" stroke="var(--color-a-developer)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="14" cy="12" r="2.6" fill="var(--color-a-tester)" />
      </svg>
      <div className="leading-tight">
        <p className="text-[15px] font-bold tracking-tight">Multiagent</p>
        <p className="text-[11px] text-muted">con Claude Code</p>
      </div>
    </div>
  );
}

export function Shell({ page, go, children }: { page: Page; go: (p: Page) => void; children: ReactNode }) {
  const { health, projects, project, setProjectId, running, connected, demo } = useStore();
  const c = health?.claude;
  const main = useRef<HTMLElement>(null);
  useEffect(() => { main.current?.scrollTo({ top: 0 }); }, [page]);
  return (
    <div className="flex h-full">
      <nav aria-label="Secciones" className="flex w-[212px] shrink-0 flex-col gap-6 border-r border-line bg-[color-mix(in_oklab,var(--color-panel)_55%,var(--color-slate-ink))] px-3 py-5 max-md:hidden">
        <Logo />
        <ul className="flex flex-col gap-0.5">
          {NAV.map(({ id, label, icon: Icon }) => (
            <li key={id}>
              <button
                onClick={() => go(id)}
                aria-current={page === id ? "page" : undefined}
                className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-[14px] transition-colors ${
                  page === id ? "bg-panel-2 font-semibold text-fg" : "text-muted hover:bg-panel hover:text-fg"}`}
              >
                <Icon size={17} strokeWidth={1.9} />
                {label}
                {id === "monitor" && running && <span className="ml-auto"><Lamp color="var(--color-a-developer)" on /></span>}
              </button>
            </li>
          ))}
        </ul>
        <div className="mt-auto space-y-2 px-2 text-[12px] text-muted">
          <p className="flex items-center gap-2" title={connected ? "Los cambios llegan al instante" : "Sin conexión en directo: la app consulta cada pocos segundos"}>
            <span className="size-2 rounded-full" style={{ background: connected ? "var(--color-ok)" : "var(--color-warn)" }} />
            <span>{connected ? "En directo" : "Actualizando cada pocos segundos"}</span></p>
          {demo && <p className="text-a-reviewer">Modo demostración: datos de ejemplo</p>}
        </div>
      </nav>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-line px-6 py-3">
          <label className="flex items-center gap-2 text-sm">
            <span className="text-muted">Proyecto</span>
            <select
              value={project?.id ?? ""}
              onChange={(e) => setProjectId(Number(e.target.value))}
              className="rounded-lg border border-line bg-panel px-2.5 py-1.5 text-sm text-fg"
            >
              {projects.length === 0 && <option value="">Sin proyectos</option>}
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {c && (c.found
              ? <Pill color={c.logged_in ? "var(--color-ok)" : "var(--color-bad)"}>
                  Claude Code {c.version?.split(" ")[0]}, {c.logged_in ? `plan ${c.plan ?? "?"}` : "sin sesión"}
                </Pill>
              : <Pill color="var(--color-bad)">Claude Code no encontrado</Pill>)}
            {c?.api_key_in_env && <Pill color="var(--color-bad)">Hay una ANTHROPIC_API_KEY en el entorno</Pill>}
            {health?.quota && (
              <Pill color={health.quota.level === "libre" || health.quota.level === "sin_datos" ? "var(--color-muted)" : "var(--color-warn)"}>
                Cuota 5 h: {health.quota.pct !== null ? `${Math.round(health.quota.pct)} %` : health.quota.level === "libre" ? "por debajo del aviso" : "sin datos"}
              </Pill>
            )}
          </div>
        </header>
        <main ref={main} className="scroll-thin min-h-0 flex-1 overflow-y-auto px-6 py-6 md:px-8">{children}</main>
        <nav aria-label="Secciones" className="scroll-thin flex overflow-x-auto border-t border-line md:hidden">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button key={id} onClick={() => go(id)} aria-current={page === id ? "page" : undefined}
              className={`flex min-w-[68px] flex-1 shrink-0 flex-col items-center gap-0.5 py-2 text-[11px] ${page === id ? "text-fg" : "text-muted"}`}>
              <Icon size={18} />{label}
            </button>
          ))}
        </nav>
      </div>
    </div>
  );
}
