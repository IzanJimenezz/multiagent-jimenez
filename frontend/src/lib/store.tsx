// Estado global: salud de Claude Code, proyectos, tareas y actividad en directo por WebSocket.
// Con ?demo en la URL usa datos de ejemplo (para capturas y para probar la interfaz sin gastar cuota).
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, wsUrl, type Agent, type Health, type NewTask, type Project, type StepEvent, type Task, type Usage } from "./api";
import { demoApi, isDemo } from "./demo";

interface Store {
  demo: boolean;
  health: Health | null;
  agents: Agent[];
  projects: Project[];
  project: Project | null;
  setProjectId: (id: number) => void;
  tasks: Task[];
  live: Record<number, StepEvent[]>;
  running: Task | null;
  usage: Usage | null;
  connected: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  reloadTasks: () => Promise<void>;
  listen: (fn: (msg: Record<string, unknown>) => void) => () => void;
  launch: (b: NewTask) => Promise<Task>;
  cancel: (id: number) => Promise<void>;
  addProject: (b: { path: string; name?: string; create?: boolean; test_command?: string }) => Promise<void>;
  removeProject: (id: number) => Promise<void>;
}

const Ctx = createContext<Store | null>(null);

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("useStore fuera de StoreProvider");
  return s;
}

export function StoreProvider({ children, onUnauthorized }: { children: ReactNode; onUnauthorized: () => void }) {
  const demo = isDemo();
  const A = demo ? demoApi : api;
  const [health, setHealth] = useState<Health | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectIdState] = useState<number | null>(() => Number(localStorage.getItem("cmm-project")) || null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [live, setLive] = useState<Record<number, StepEvent[]>>({});
  const [usage, setUsage] = useState<Usage | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const projectRef = useRef<number | null>(projectId);

  const project = useMemo(() => projects.find((p) => p.id === projectId) ?? projects[0] ?? null, [projects, projectId]);
  projectRef.current = project?.id ?? null;

  const guard = useCallback(
    async <T,>(p: Promise<T>): Promise<T | null> => {
      try {
        return await p;
      } catch (e: unknown) {
        const status = (e as { status?: number }).status;
        if (status === 401) onUnauthorized();
        else setError((e as Error).message);
        return null;
      }
    },
    [onUnauthorized],
  );

  const loadTasks = useCallback(async (pid: number | null) => {
    if (!pid) return setTasks([]);
    const t = await guard(A.tasks(pid));
    if (t) setTasks(t);
  }, [A, guard]);

  const refresh = useCallback(async () => {
    const [h, ag, pr, us] = await Promise.all([guard(A.health()), guard(A.agents()), guard(A.projects()), guard(A.usage())]);
    if (h) setHealth(h);
    if (ag) setAgents(ag);
    if (pr) setProjects(pr);
    if (us) setUsage(us);
  }, [A, guard]);

  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => { loadTasks(project?.id ?? null); }, [project?.id, loadTasks]);
  useEffect(() => {
    const id = window.setInterval(() => guard(A.health()).then((h) => h && setHealth(h)), 30000);
    return () => window.clearInterval(id);
  }, [A, guard]);

  // Mensajes en directo (WebSocket real o simulador de la demo)
  const listeners = useRef(new Set<(msg: Record<string, unknown>) => void>());
  const onMessage = useCallback((msg: { type: string; task?: Task; task_id?: number } & Partial<StepEvent>) => {
    listeners.current.forEach((fn) => fn(msg as Record<string, unknown>));
    if (msg.type === "step" && msg.task_id) {
      const ev: StepEvent = { t: msg.t ?? Date.now() / 1000, agent: msg.agent ?? "", kind: msg.kind ?? "", detail: msg.detail ?? "" };
      setLive((l) => ({ ...l, [msg.task_id!]: [...(l[msg.task_id!] ?? []), ev] }));
    }
    if (msg.type === "task" && msg.task) {
      const t = msg.task;
      if (t.project_id === projectRef.current) {
        setTasks((ts) => [t, ...ts.filter((x) => x.id !== t.id)].sort((a, b) => b.id - a.id));
      }
      if (!["en_cola", "ejecutando"].includes(t.status)) {
        guard(A.usage()).then((u) => u && setUsage(u));
        guard(A.health()).then((h) => h && setHealth(h));
      }
    }
  }, [A, guard]);

  useEffect(() => {
    if (demo) {
      setConnected(true);
      return demoApi.subscribe(onMessage);
    }
    let ws: WebSocket | null = null;
    let stop = false;
    let retry = 1000;
    const open = () => {
      ws = new WebSocket(wsUrl());
      ws.onopen = () => { setConnected(true); retry = 1000; };
      ws.onmessage = (e) => onMessage(JSON.parse(e.data));
      ws.onclose = (e) => {
        setConnected(false);
        if (e.code === 4401) return onUnauthorized();
        if (!stop) window.setTimeout(open, (retry = Math.min(retry * 2, 15000)));
      };
    };
    open();
    return () => { stop = true; ws?.close(); };
  }, [demo, onMessage, onUnauthorized]);

  const running = tasks.find((t) => t.status === "ejecutando" || t.status === "en_cola") ?? null;

  // Plan B: si el directo (WebSocket) no está conectado, consulta las tareas cada 2,5 s
  // mientras haya una en marcha, para no tener que recargar la página.
  useEffect(() => {
    if (connected || !running || !project) return;
    const pid = project.id;
    const id = window.setInterval(async () => {
      const t = await guard(A.tasks(pid));
      if (t) setTasks(t);
      if (t && !t.some((x) => x.status === "ejecutando" || x.status === "en_cola")) {
        guard(A.usage()).then((u) => u && setUsage(u));
        guard(A.health()).then((h) => h && setHealth(h));
      }
    }, 2500);
    return () => window.clearInterval(id);
  }, [connected, running?.id, project?.id, A, guard]);

  const store: Store = {
    demo, health, agents, projects, project, tasks, live, running, usage, connected, error,
    setProjectId: (id) => { localStorage.setItem("cmm-project", String(id)); setProjectIdState(id); },
    refresh,
    reloadTasks: () => loadTasks(project?.id ?? null),
    listen: (fn) => { listeners.current.add(fn); return () => { listeners.current.delete(fn); }; },
    launch: async (b) => {
      if (!project) throw new Error("Elige un proyecto primero.");
      setError(null);
      const t = await A.launch(project.id, b);
      setTasks((ts) => [t, ...ts.filter((x) => x.id !== t.id)]);
      return t;
    },
    cancel: async (id) => { await guard(A.cancel(id)); },
    addProject: async (b) => {
      const p = await A.addProject(b);
      setProjects((ps) => [p, ...ps]);
      localStorage.setItem("cmm-project", String(p.id));
      setProjectIdState(p.id);
    },
    removeProject: async (id) => {
      await A.removeProject(id);
      setProjects((ps) => ps.filter((p) => p.id !== id));
      if (projectRef.current === id) { localStorage.removeItem("cmm-project"); setProjectIdState(null); }
    },
  };
  return <Ctx.Provider value={store}>{children}</Ctx.Provider>;
}
