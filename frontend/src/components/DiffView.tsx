// Diferencias entre dos versiones: un bloque por archivo, con números de línea antiguos y nuevos.
import { ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import type { Diff, DiffFile } from "../lib/api";
import { Pill } from "./ui";

export const STATUS_COLOR: Record<string, string> = {
  nuevo: "var(--color-ok)", modificado: "var(--color-warn)", borrado: "var(--color-bad)",
  renombrado: "var(--color-a-architect)", conflicto: "var(--color-bad)", cambios: "var(--color-warn)",
};

function Counts({ f }: { f: DiffFile }) {
  return (
    <span className="font-mono text-[12px]">
      {f.added > 0 && <span className="text-ok">+{f.added}</span>}
      {f.added > 0 && f.removed > 0 && " "}
      {f.removed > 0 && <span className="text-bad">−{f.removed}</span>}
    </span>
  );
}

function FileDiff({ f, open: startOpen, onOpenFile }: { f: DiffFile; open: boolean; onOpenFile?: (p: string) => void }) {
  const [open, setOpen] = useState(startOpen);
  return (
    <section className="overflow-hidden rounded-xl border border-line">
      <header className="flex flex-wrap items-center gap-3 bg-panel-2/60 px-3 py-2">
        <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex min-w-0 items-center gap-2 text-left">
          {open ? <ChevronDown size={15} className="shrink-0 text-muted" /> : <ChevronRight size={15} className="shrink-0 text-muted" />}
          <span className="truncate font-mono text-[13px]">
            {f.status === "renombrado" && f.old_path ? <><span className="text-muted">{f.old_path} → </span>{f.path}</> : f.path}
          </span>
        </button>
        <Pill color={STATUS_COLOR[f.status]}>{f.status}</Pill>
        <Counts f={f} />
        {onOpenFile && f.status !== "borrado" && (
          <button onClick={() => onOpenFile(f.path)} className="ml-auto text-[12px] text-muted hover:text-fg">Abrir archivo</button>
        )}
      </header>
      {open && (f.binary ? (
        <p className="px-4 py-3 text-[13px] text-muted">Archivo binario: no se muestran sus líneas.</p>
      ) : f.hunks.length === 0 ? (
        <p className="px-4 py-3 text-[13px] text-muted">Sin cambios de contenido.</p>
      ) : (
        <div className="scroll-thin overflow-x-auto">
          <table className="w-full border-collapse font-mono text-[12.5px] leading-[1.6]">
            {f.hunks.map((h, k) => (
              <tbody key={k}>
                {k > 0 && <tr><td colSpan={3} className="h-2 bg-slate-ink" /></tr>}
                {h.lines.map((l, i) => {
                  const bg = l.t === "+" ? "color-mix(in oklab, var(--color-ok) 13%, transparent)"
                    : l.t === "-" ? "color-mix(in oklab, var(--color-bad) 13%, transparent)" : undefined;
                  return (
                    <tr key={i} style={{ background: bg }}>
                      <td className="w-[1%] select-none px-2 text-right text-faint">{l.o ?? ""}</td>
                      <td className="w-[1%] select-none px-2 text-right text-faint">{l.n ?? ""}</td>
                      <td className="whitespace-pre pr-4">
                        <span className="inline-block w-4 select-none" style={{ color: l.t === "+" ? "var(--color-ok)" : l.t === "-" ? "var(--color-bad)" : "transparent" }}>
                          {l.t === " " ? "" : l.t === "-" ? "−" : "+"}
                        </span>
                        {l.text}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            ))}
          </table>
        </div>
      ))}
    </section>
  );
}

export function DiffView({ diff, onOpenFile, empty = "No hay diferencias." }: { diff: Diff; onOpenFile?: (p: string) => void; empty?: string }) {
  if (diff.files.length === 0) return <p className="text-[14px] text-muted">{empty}</p>;
  const added = diff.files.reduce((a, f) => a + f.added, 0);
  const removed = diff.files.reduce((a, f) => a + f.removed, 0);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-[13px] text-muted">
        {diff.files.length} {diff.files.length === 1 ? "archivo" : "archivos"}
        {added > 0 && <>, <span className="text-ok">+{added}</span></>}{removed > 0 && <> <span className="text-bad">−{removed}</span></>} líneas
        {diff.truncated && ", diferencias recortadas por tamaño"}
      </p>
      {diff.files.map((f) => <FileDiff key={f.path} f={f} open={diff.files.length <= 6} onOpenFile={onOpenFile} />)}
    </div>
  );
}
