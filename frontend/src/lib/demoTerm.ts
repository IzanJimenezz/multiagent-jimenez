// Terminal de ejemplo para el modo demostración (?demo). No ejecuta nada.
import { ApiError, type CommandRun, type NewCommand, type TerminalInfo } from "./api";

const T = Date.now() / 1000;
type Emit = (m: Record<string, unknown>) => void;

const CALC_TB = `Introduce el primer número: Introduce el segundo número: Traceback (most recent call last):
  File "C:\\Users\\alumno\\practicas-daw\\calc.py", line 18, in <module>
    print(division(a, b))
          ~~~~~~~~^^^^^^
  File "C:\\Users\\alumno\\practicas-daw\\calc.py", line 11, in division
    return a / b
           ~~^~~
ZeroDivisionError: division by zero
`;

const HISTORY: CommandRun[] = [
  { id: 1, project_id: 1, command: "python --version", cwd: "", category: "normal", reasons: [], confirmed: 0, background: 0, status: "ok", exit_code: 0,
    output: "Python 3.13.1\n", errors: [], url: null, notes: [], started: T - 1900, finished: T - 1899.8 },
  { id: 2, project_id: 1, command: "python -m venv .venv", cwd: "", category: "normal", reasons: [], confirmed: 0, background: 0, status: "ok", exit_code: 0,
    output: "", errors: [], url: null, notes: ["añadido .venv/ a .gitignore"], started: T - 1800, finished: T - 1793 },
  { id: 3, project_id: 1, command: "python calc.py", cwd: "", category: "normal", reasons: [], confirmed: 0, background: 0, status: "error", exit_code: 1,
    output: CALC_TB, errors: [{ file: "calc.py", line: 11, message: "ZeroDivisionError: division by zero", kind: "python" }, { file: "calc.py", line: 18, message: "ZeroDivisionError: division by zero", kind: "python" }],
    url: null, notes: ["usa el Python del entorno .venv del proyecto"], started: T - 600, finished: T - 599.6 },
  { id: 4, project_id: 1, command: "php -S 127.0.0.1:8000 -t .", cwd: "", category: "normal", reasons: [], confirmed: 0, background: 1, status: "ejecutando", exit_code: null,
    output: "[Sun Dec 20 11:02:41 2026] PHP 8.3.14 Development Server (http://127.0.0.1:8000) started\n[Sun Dec 20 11:02:44 2026] 127.0.0.1:52144 [200]: GET /login.php\n",
    errors: [], url: "http://127.0.0.1:8000", notes: [], started: T - 300, finished: null },
];

function classify(c: string): { category: string; reasons: string[] } {
  if (/^(powershell|cmd|bash|claude|shutdown|reg)\b/i.test(c)) throw new ApiError(400, "Bloqueado: la terminal no abre otras consolas: escribe el comando directamente.");
  if (/[;&|<>]/.test(c)) throw new ApiError(400, "La terminal ejecuta un comando cada vez: sin ; & | < > ` ^ % ni $( ). Escribe los comandos de uno en uno.");
  if (/^(pip3? install|python -m pip install|npm (i|install|ci)\b|composer (install|require)|npx)/i.test(c)) return { category: "dependencias", reasons: ["instala o quita paquetes de Python"] };
  if (/^(rm|del|git push|git reset|curl|wget)\b|^(python|node) -(c|e)\b|0\.0\.0\.0/i.test(c)) return { category: "peligroso", reasons: [/^git push/.test(c) ? "publica tus cambios fuera de tu ordenador" : /0\.0\.0\.0/.test(c) ? "abre el servidor a otros equipos de la red (usa 127.0.0.1)" : "borra o mueve archivos"] };
  return { category: "normal", reasons: [] };
}

export function makeDemoTerminal(emit: Emit) {
  const runs = HISTORY.map((r) => ({ ...r }));
  const now = () => Date.now() / 1000;
  return {
    terminal: async (): Promise<TerminalInfo> => ({
      targets: {
        run: [
          { label: "Pruebas del proyecto", command: "python -m unittest", background: false, kind: "test" },
          { label: "Servidor PHP", command: "php -S 127.0.0.1:8000 -t .", background: true, kind: "run" },
          { label: "Ejecutar main.py", command: "python main.py", background: false, kind: "run" },
        ],
        deps: [{ label: "Instalar dependencias de Python", command: "python -m pip install -r requirements.txt", file: "requirements.txt", installed: null }],
        venv: true,
      },
      running: runs.filter((r) => r.status === "ejecutando"),
      history: [...runs].reverse(),
    }),
    runCommand: async (_pid: number, b: NewCommand): Promise<CommandRun> => {
      const { category, reasons } = classify(b.command.trim());
      if (category !== "normal" && !b.confirm) {
        throw new ApiError(428, "Este comando necesita tu permiso.", { needs_confirmation: true, category, reasons, command: b.command, cwd: b.cwd ?? "", background: !!b.background, token: "demo", expires_in: 120 });
      }
      const r: CommandRun = { id: Math.max(...runs.map((x) => x.id)) + 1, project_id: 1, command: b.command, cwd: b.cwd ?? "", category: category as CommandRun["category"], reasons,
        confirmed: b.confirm ? 1 : 0, background: b.background ? 1 : 0, status: "ejecutando", exit_code: null, output: "", errors: [], url: null,
        notes: category === "dependencias" ? ["usa el pip del entorno .venv del proyecto"] : [], started: now(), finished: null };
      runs.push(r);
      const lines = /unittest/.test(b.command) ? ["....\n", "----------------------------------------------------------------------\n", "Ran 4 tests in 0.002s\n", "\n", "OK\n"]
        : /pip install/.test(b.command) ? ["Collecting requests (from -r requirements.txt (line 1))\n", "  Downloading requests-2.32.5-py3-none-any.whl (64 kB)\n", "Installing collected packages: urllib3, idna, charset-normalizer, certifi, requests\n", "Successfully installed certifi-2026.11.3 charset-normalizer-3.4.4 idna-3.11 requests-2.32.5 urllib3-2.6.0\n"]
        : /^php -S/.test(b.command) ? ["[Sun Dec 20 11:05:02 2026] PHP 8.3.14 Development Server (http://127.0.0.1:8000) started\n"]
        : /main\.py/.test(b.command) ? ["Hola desde main.py\n"] : [`${b.command}: hecho\n`];
      emit({ type: "term_start", run: { ...r } });
      (async () => {
        for (const l of lines) {
          await new Promise((res) => setTimeout(res, 350));
          r.output += l;
          emit({ type: "term_out", id: r.id, text: l });
          if (r.background && /http:\/\//.test(l)) { r.url = "http://127.0.0.1:8000"; emit({ type: "term_url", id: r.id, url: r.url }); }
        }
        if (!r.background) { r.status = "ok"; r.exit_code = 0; r.finished = now(); emit({ type: "term_end", run: { ...r } }); }
      })();
      return { ...r };
    },
    getCommand: async (id: number) => ({ ...runs.find((r) => r.id === id)! }),
    stopCommand: async (id: number) => {
      const r = runs.find((x) => x.id === id);
      if (r) { r.status = "detenido"; r.finished = now(); emit({ type: "term_end", run: { ...r } }); }
      return { stopping: id };
    },
  };
}
