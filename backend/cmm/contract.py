"""Contrato de salida común de los agentes: bloque ```json al final de la respuesta."""
import json
import re

FENCE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
STATUS = {"ok", "partial", "failed"}
VERIFIED = {"executed", "inspected", "none"}


def extract(text):
    """Devuelve el último bloque JSON válido de la respuesta, o None."""
    for raw in reversed(FENCE.findall(text or "")):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def problems(contract):
    """Lista de incumplimientos del contrato (vacía si es correcto)."""
    if contract is None:
        return ["sin bloque JSON de salida"]
    out = []
    if contract.get("status") not in STATUS:
        out.append("status no válido")
    if not isinstance(contract.get("summary"), str) or not contract.get("summary"):
        out.append("falta summary")
    if "verified" in contract and contract["verified"] not in VERIFIED:
        out.append("verified no válido")
    if "files_changed" in contract and not isinstance(contract["files_changed"], list):
        out.append("files_changed debe ser una lista")
    return out


def strip(text):
    """La respuesta para mostrar al usuario, sin el bloque JSON del contrato."""
    return FENCE.sub("", text or "").strip()
