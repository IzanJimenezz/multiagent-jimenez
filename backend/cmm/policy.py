"""Política de modelos: perfil + nivel + agente -> (modelo, esfuerzo). 0 tokens.

Opus nunca se elige solo: hace falta permitirlo explícitamente en cada tarea.
Los alias (haiku, sonnet, opus) los resuelve Claude Code a la versión vigente.
"""
import json
from dataclasses import dataclass
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[2] / "config" / "profiles.json"
ORDER = ["haiku", "sonnet", "opus"]


def load(path=CONFIG):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@dataclass
class Choice:
    model: str
    effort: str
    notes: list


def _rank(model):
    return ORDER.index(model)


def choose(agent, level, profile=None, allow_opus=False, files_n=0, cfg=None, max_model=None):
    cfg = cfg or load()
    prof = cfg["profiles"][profile or cfg["default_profile"]]
    model, effort = prof["levels"][str(max(1, min(3, level)))]
    notes = []
    floor = cfg.get("agent_min", {}).get(agent)
    if files_n >= 2:
        floor = max([m for m in (floor, cfg.get("multi_file_min", {}).get(agent)) if m] or ["haiku"], key=_rank)
    if floor and _rank(model) < _rank(floor):
        notes.append(f"{agent} usa como mínimo {floor}")
        model = floor
    cap = cfg.get("agent_max", {}).get(agent)
    if cap and _rank(model) > _rank(cap):
        notes.append(f"{agent} no necesita más que {cap}")
        model = cap
    if max_model and _rank(model) > _rank(max_model):
        notes.append(f"freno de cuota: se usa {max_model} en lugar de {model}")
        model = max_model
    if model == "opus" and not allow_opus:
        notes.append("Opus requiere activación manual (--permitir-opus): se usa sonnet")
        model = "sonnet"
    return Choice(model, effort, notes)


def escalate(model, profile=None, allow_opus=False, cfg=None):
    """Siguiente modelo para reintentar, o None si no se puede subir más."""
    cfg = cfg or load()
    prof = cfg["profiles"][profile or cfg["default_profile"]]
    target = prof.get("escalate_to", "sonnet")
    if target == "opus" and not allow_opus:
        target = "sonnet"
    if _rank(target) <= _rank(model):
        return None
    return ORDER[_rank(model) + 1] if _rank(model) + 1 <= _rank(target) else None
