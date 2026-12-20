"""Uso desde la terminal (antes de que exista la interfaz):

  python -m cmm init  <carpeta> [--test "comando de pruebas"] [--forzar]
  python -m cmm run   <carpeta> "tarea"                         (el enrutador decide, 0 tokens)
  python -m cmm run   <carpeta> "tarea" --explicar              (solo muestra la decisión, 0 tokens)
  python -m cmm run   <carpeta> --agente developer "tarea"      (fuerza un especialista)
  python -m cmm run   <carpeta> --coordinado "tarea"            (Manager + especialistas)
  python -m cmm cuota                                           (estado real de la cuota, 0 tokens)
  Opciones: --perfil ahorro|automatico|calidad  --permitir-opus  --confirmar  --sin-cache
"""
import argparse
import sys
import time

from . import budget, orchestrator, policy, project, router

ICON = {"start": "▶", "delegate": "→", "tool": "·", "done": "■", "tests": "✓", "route": "◆", "model": "◇",
        "escalate": "▲", "note": "i", "quota": "%"}


def _printer():
    t0 = time.time()

    def on_step(step):
        print(f"[{time.time() - t0:6.1f}s] {ICON.get(step.kind, ' ')} {step.agent:<16} {step.detail}", flush=True)
    return on_step


def _summary(report):
    print("\n=== Resumen ===")
    print(f"Modo: {report.mode} | Resultado: {'OK' if report.ok else 'REVISAR'}")
    for n in report.notices:
        print(f"Aviso: {n}")
    if report.cached:
        c = report.cached.get("contract") or {}
        print(f"(caché) {c.get('summary') or report.cached.get('text', '')[:1500]}")
        return
    if report.decision:
        print(f"Decisión del enrutador: {' → '.join(report.decision['steps'])} (nivel {report.decision['level']})")
    for e in report.escalations:
        print(f"Escalado: {e['agent']} {e['from']} → {e['to']} ({e['reason']})")
    if report.stopped:
        print(f"Detenido: {report.stopped}")
    used = report.agents_used()
    print("Agentes usados: " + ", ".join(f"{a}×{n}" for a, n in used.items()))
    for model, u in report.usage_total().items():
        print(f"  {model}: {u['calls']} ejecución(es), contexto {u['context']:,} tokens, salida {u['output']:,}"
              .replace(",", "."))
    if not report.runs:
        return
    last = report.runs[-1]
    if last.contract:
        print(f"Contrato: {last.contract.get('status')} — {last.contract.get('summary')}")
    elif last.text:
        print("Respuesta:\n" + last.text[:1500])
    if report.files:
        print("Archivos cambiados: " + ", ".join(report.files))
    for i, t in enumerate(report.tests, 1):
        print(f"Pruebas {i}: {'OK' if t['ok'] else 'FALLAN'} (ejecutadas por la app, 0 tokens)")
    denials = [d for r in report.runs for d in r.denials]
    if denials:
        print("Acciones denegadas (necesitan tu aprobación): " + "; ".join(f"{d['tool']} {d['input']}" for d in denials))
    for r in report.runs:
        if r.error:
            print(f"Error en {r.agent}: {r.error}")
    est = sum(r.cost_estimate_usd for r in report.runs)
    print(f"Equivalente a precio de API (estimación, con Pro no se cobra): {est:.4f} USD")


def _explain(args):
    cfg = project.load_config(args.carpeta) if args.carpeta else {}
    d = router.classify(args.tarea, has_tests=router.project_has_tests(args.carpeta) or not cfg.get("test_command"))
    perfil = args.perfil or policy.load()["default_profile"]
    print(f"Modo: {d.mode} | Nivel: {d.level} | Perfil: {perfil}" + (f" | DAW: {d.daw_mode}" if d.daw_mode else ""))
    print("Pasos: " + " → ".join(d.steps) + "   ('pruebas' = las ejecuta la app, 0 tokens)")
    for a in dict.fromkeys(x for x in d.steps if x != "pruebas"):
        c = policy.choose(a, d.level, args.perfil, args.permitir_opus, len(d.code_files) if a == "developer" else 0)
        print(f"  {a}: {c.model}, esfuerzo {c.effort}" + (f"  ({'; '.join(c.notes)})" if c.notes else ""))
    print("Motivos: " + "; ".join(d.reasons))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(prog="cmm", description="Claude Multiagent Manager (terminal)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init", help="Prepara una carpeta de proyecto")
    p_init.add_argument("carpeta")
    p_init.add_argument("--test", help="Comando de pruebas del proyecto")
    p_init.add_argument("--forzar", action="store_true")
    p_run = sub.add_parser("run", help="Lanza una tarea")
    p_run.add_argument("carpeta")
    p_run.add_argument("tarea")
    g = p_run.add_mutually_exclusive_group()
    g.add_argument("--agente", choices=[a for a in orchestrator.AGENTS if a != "manager"])
    g.add_argument("--coordinado", action="store_true")
    p_run.add_argument("--modelo", choices=["haiku", "sonnet", "opus"])
    p_run.add_argument("--perfil", choices=["ahorro", "automatico", "calidad"])
    p_run.add_argument("--permitir-opus", action="store_true", help="Permite Opus en esta tarea")
    p_run.add_argument("--explicar", action="store_true", help="Muestra la decisión sin llamar a Claude")
    p_run.add_argument("--confirmar", action="store_true", help="Lanza aunque haya aviso de cuota o tarea grande")
    p_run.add_argument("--sin-cache", action="store_true", help="Repite la tarea aunque ya esté hecha")
    sub.add_parser("cuota", help="Muestra la cuota real conocida y el freno activo")
    args = ap.parse_args(argv)

    if args.cmd == "cuota":
        b = budget.check(policy.load().get("brakes"))
        print(f"Freno: {b.level} | {b.message}")
        for kind, w in b.windows.items():
            print(f"  {kind}: {w.get('used_pct', '?')} % (fuente: {w.get('source')}, estado: {w.get('status')})")
        return 0
    if args.cmd == "init":
        root = project.init_project(args.carpeta, args.test, args.forzar)
        print(f"Proyecto listo en {root}")
        return 0
    if args.modelo == "opus" and not args.permitir_opus:
        print("Opus está desactivado salvo activación manual: añade --permitir-opus.")
        return 1
    if args.explicar:
        return _explain(args)
    on_step = _printer()
    if args.coordinado or args.agente:
        b = budget.check(policy.load().get("brakes"))
        print(b.message)
        if b.level == "detener" or (b.level == "confirmar" and not args.confirmar):
            return 2
    if args.coordinado:
        report = orchestrator.run_coordinated(args.carpeta, args.tarea, args.perfil, args.permitir_opus, on_step)
    elif args.agente:
        report = orchestrator.run_direct(args.carpeta, args.agente, args.tarea, model=args.modelo, on_step=on_step)
    else:
        report = orchestrator.run_auto(args.carpeta, args.tarea, args.perfil, args.permitir_opus, on_step,
                                       confirm=args.confirmar, use_cache=not args.sin_cache)
    _summary(report)
    if report.mode == "bloqueada":
        return 2
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
