import { KeyRound } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Shell, type Page } from "./components/Shell";
import { forgetToken, readToken, redeemLoginCode, saveToken, takeLoginCode } from "./lib/api";
import { isDemo } from "./lib/demo";
import { StoreProvider } from "./lib/store";
import { Agentes } from "./pages/Agentes";
import { Archivos } from "./pages/Archivos";
import { Consumo } from "./pages/Consumo";
import { Monitor } from "./pages/Monitor";
import { Panel } from "./pages/Panel";
import { Practicas } from "./pages/Practicas";
import { Proyectos } from "./pages/Proyectos";
import { Tareas } from "./pages/Tareas";
import { Terminal } from "./pages/Terminal";

const PAGES: Page[] = ["panel", "tareas", "practicas", "archivos", "terminal", "agentes", "monitor", "consumo", "proyectos"];
const fromHash = (): Page => (PAGES.find((p) => window.location.hash.split("?")[0] === `#/${p}`) ?? "panel");

function TokenGate({ onToken, notice }: { onToken: () => void; notice?: string }) {
  const [value, setValue] = useState("");
  return (
    <div className="grid h-full place-items-center px-6">
      <form onSubmit={(e) => { e.preventDefault(); if (value.trim()) { saveToken(value); onToken(); } }}
        className="flex w-full max-w-[460px] flex-col gap-4 rounded-2xl bg-panel p-7">
        <KeyRound className="text-a-reviewer" />
        <h1 className="text-[22px] font-bold tracking-tight">Abre la app desde el enlace de inicio</h1>
        {notice && <p className="rounded-lg bg-slate-ink px-3 py-2 text-[13px] text-warn">{notice}</p>}
        <p className="text-[14px] leading-relaxed text-muted">
          Al arrancar, <span className="font-mono text-fg">scripts\iniciar.bat</span> abre un enlace que sirve una sola vez.
          Para otra pestaña o si ya lo usaste, pega aquí el token que está en <span className="font-mono text-fg">~/.cmm/token</span>.
        </p>
        <label className="sr-only" htmlFor="token">Token</label>
        <input id="token" value={value} onChange={(e) => setValue(e.target.value)} autoComplete="off"
          className="rounded-lg bg-slate-ink px-3 py-2.5 font-mono text-[13px]" placeholder="Token de acceso" />
        <button className="rounded-lg bg-a-developer px-4 py-2.5 text-sm font-semibold text-slate-ink">Entrar</button>
        <a href="?demo" className="text-center text-[13px] text-muted hover:text-fg">Ver la demostración con datos de ejemplo</a>
      </form>
    </div>
  );
}

export default function App() {
  const [code] = useState(() => (isDemo() ? null : takeLoginCode()));
  const [hasToken, setHasToken] = useState(() => isDemo() || (!code && !!readToken()));
  const [notice, setNotice] = useState<string | undefined>();
  const [page, setPage] = useState<Page>(fromHash);

  useEffect(() => {
    if (!code) return;
    redeemLoginCode(code).then((ok) => {
      if (ok) setHasToken(true);
      else if (readToken()) setHasToken(true);
      else setNotice("Ese enlace ya se usó o ha caducado (sirve una vez, 10 minutos).");
    }).catch(() => setNotice("No se pudo contactar con la app. ¿Está abierta la ventana de iniciar.bat?"));
  }, [code]);

  useEffect(() => {
    const onHash = () => setPage(fromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const go = (p: Page) => { window.location.hash = `/${p}`; };
  const unauthorized = useCallback(() => { forgetToken(); setHasToken(false); }, []);

  if (!hasToken && code && !notice) return <div className="grid h-full place-items-center text-[14px] text-muted">Entrando…</div>;
  if (!hasToken) return <TokenGate onToken={() => setHasToken(true)} notice={notice} />;
  return (
    <StoreProvider onUnauthorized={unauthorized}>
      <Shell page={page} go={go}>
        {page === "panel" && <Panel go={go} />}
        {page === "tareas" && <Tareas />}
        {page === "practicas" && <Practicas />}
        {page === "archivos" && <Archivos />}
        {page === "terminal" && <Terminal />}
        {page === "agentes" && <Agentes />}
        {page === "monitor" && <Monitor />}
        {page === "consumo" && <Consumo />}
        {page === "proyectos" && <Proyectos />}
      </Shell>
    </StoreProvider>
  );
}
