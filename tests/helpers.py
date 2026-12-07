import json
import random
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures"

try:
    from jsonschema import Draft202012Validator, FormatChecker
    TEM_JSONSCHEMA = True
except ImportError:  # pragma: no cover
    TEM_JSONSCHEMA = False


def carregar(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def validar_schema(instancia: dict, schema_rel: str) -> list[str]:
    """Erros do schema (lista vazia = válido). Exige jsonschema; os testes que chamam isto são pulados sem ele."""
    s = carregar(schema_rel)
    v = Draft202012Validator(s, format_checker=FormatChecker())
    return [e.message for e in v.iter_errors(instancia)]


requer_jsonschema = unittest.skipUnless(TEM_JSONSCHEMA, "jsonschema não instalado (pip install jsonschema)")


def dias_uteis(inicio: date, n: int) -> list[date]:
    out, d = [], inicio
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def serie(valores, inicio=date(2025, 1, 2)):
    return [(d.isoformat(), v) for d, v in zip(dias_uteis(inicio, len(valores)), valores)]


def passeio(n: int, seed: int, mu=0.0004, sigma=0.012, p0=20.0):
    r = random.Random(seed)
    p = [p0]
    for _ in range(n - 1):
        p.append(p[-1] * (1 + r.gauss(mu, sigma)))
    return p
