import {
  Blocks, Code2, Cpu, FlaskConical, GraduationCap, Network, Route, ScanSearch, ShieldCheck, TestTubeDiagonal, Gauge,
} from "lucide-react";
import type { ReactNode } from "react";
import type { Model, Quota } from "../lib/api";
import { MODEL_COLOR, look } from "../lib/agents";

const ICONS: Record<string, typeof Code2> = {
  developer: Code2, architect: Blocks, "code-reviewer": ScanSearch, tester: FlaskConical, tutor: GraduationCap,
  "security-auditor": ShieldCheck, manager: Network, pruebas: TestTubeDiagonal, app: Cpu, enrutador: Route, cuota: Gauge,
};

export function AgentGlyph({ agent, size = 36, dim = false }: { agent: string; size?: number; dim?: boolean }) {
  const Icon = ICONS[agent] ?? Cpu;
  const c = look(agent).color;
  return (
    <span
      className="inline-grid shrink-0 place-items-center rounded-[10px]"
      style={{
        width: size, height: size,
        background: `color-mix(in oklab, ${c} ${dim ? 8 : 16}%, transparent)`,
        color: dim ? "var(--color-faint)" : c,
        boxShadow: `inset 0 0 0 1px color-mix(in oklab, ${c} ${dim ? 15 : 35}%, transparent)`,
      }}
      aria-hidden
    >
      <Icon size={Math.round(size * 0.5)} strokeWidth={1.8} />
    </span>
  );
}

export function ModelBadge({ model, small = false }: { model: Model | string | null | undefined; small?: boolean }) {
  if (!model) return null;
  const m = (["haiku", "sonnet", "opus"].includes(model) ? model : model.includes("sonnet") ? "sonnet" : model.includes("opus") ? "opus" : "haiku") as Model;
  const c = MODEL_COLOR[m];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full font-medium ${small ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-0.5 text-xs"}`}
      style={{ color: c, background: `color-mix(in oklab, ${c} 12%, transparent)` }}
    >
      <span className="size-1.5 rounded-full" style={{ background: c }} />
      {m === "haiku" ? "Haiku" : m === "sonnet" ? "Sonnet" : "Opus"}
    </span>
  );
}

export function Lamp({ color, on, title }: { color: string; on: boolean; title?: string }) {
  return (
    <span
      title={title}
      className={`inline-block size-2.5 shrink-0 rounded-full ${on ? "lamp-on" : ""}`}
      style={{ background: on ? color : "var(--color-line-2)", ["--lamp" as string]: color }}
    />
  );
}

export function Pill({ children, color = "var(--color-muted)" }: { children: ReactNode; color?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium"
      style={{ color, background: `color-mix(in oklab, ${color} 13%, transparent)` }}>
      {children}
    </span>
  );
}

export function Section({ title, aside, children, className = "" }: { title: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={className}>
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <h2 className="text-[15px] font-semibold tracking-tight text-fg">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-line-2 px-6 py-10 text-center">
      <p className="font-medium text-fg">{title}</p>
      {children && <div className="mt-1.5 text-sm text-muted">{children}</div>}
    </div>
  );
}

// Medidor semicircular de la cuota de 5 h, con las marcas de los frenos.
export function QuotaMeter({ quota, brakes = { haiku_only: 50, confirm: 75, stop: 90 }, size = 220 }: { quota: Quota | null | undefined; brakes?: { haiku_only: number; confirm: number; stop: number }; size?: number }) {
  const pct = quota?.pct ?? null;
  const known = pct !== null;
  const r = 80, cx = 100, cy = 96;
  const pt = (p: number, rr = r) => {
    const a = Math.PI * (1 - Math.min(100, Math.max(0, p)) / 100);
    return [cx + rr * Math.cos(a), cy - rr * Math.sin(a)];
  };
  const arc = (from: number, to: number) => {
    const [x1, y1] = pt(from); const [x2, y2] = pt(to);
    return `M ${x1} ${y1} A ${r} ${r} 0 0 1 ${x2} ${y2}`;
  };
  const color = !known ? "var(--color-ok)" : pct! >= brakes.stop ? "var(--color-bad)" : pct! >= brakes.haiku_only ? "var(--color-warn)" : "var(--color-ok)";
  const below = quota?.level === "libre" && !known;
  return (
    <figure className="flex flex-col items-center" style={{ width: size }}>
      <svg viewBox="0 0 200 112" width={size} role="img" aria-label={quota?.message ?? "Cuota sin datos"}>
        <path d={arc(0, 100)} fill="none" stroke="var(--color-line)" strokeWidth="14" strokeLinecap="round" />
        {known && <path d={arc(0, pct!)} fill="none" stroke={color} strokeWidth="14" strokeLinecap="round" />}
        {below && <path d={arc(0, brakes.haiku_only)} fill="none" stroke={color} strokeWidth="14" strokeLinecap="round" opacity="0.35" strokeDasharray="2 5" />}
        {[brakes.haiku_only, brakes.confirm, brakes.stop].map((b) => {
          const [x1, y1] = pt(b, r - 12); const [x2, y2] = pt(b, r + 12);
          return <line key={b} x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--color-slate-ink)" strokeWidth="3" />;
        })}
        <text x={cx} y={cy - 18} textAnchor="middle" fill="var(--color-fg)" style={{ font: "600 30px var(--font-sans)" }}>
          {known ? `${Math.round(pct!)} %` : below ? "< 50 %" : "—"}
        </text>
        <text x={cx} y={cy + 2} textAnchor="middle" fill="var(--color-muted)" style={{ font: "500 11px var(--font-sans)" }}>
          límite de 5 horas
        </text>
      </svg>
    </figure>
  );
}

export function Bar({ value, max, color, height = 8 }: { value: number; max: number; color: string; height?: number }) {
  return (
    <div className="w-full overflow-hidden rounded-full bg-line" style={{ height }}>
      <div className="h-full rounded-full" style={{ width: `${max ? Math.max(2, (value / max) * 100) : 0}%`, background: color }} />
    </div>
  );
}
