#!/usr/bin/env python3
"""Teste AO VIVO dos conectores (precisa de internet). Complementa IT-01/IT-02, que usam respostas simuladas.

Uso: python3 tools/validar_conectores.py [--saida relatorio.json]
Códigos de saída: 0 tudo passou | 1 alguma fonte falhou | 3 sem rede (nada foi testado)
Cada fonte é testada de forma independente. Resultado e data são gravados para registro de V&V.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engines.connectors import bcb_sgs, cvm_dados, ibge_sidra  # noqa: E402

try:
    from jsonschema import Draft202012Validator, FormatChecker
    SCHEMA = json.loads((ROOT / "schemas" / "evidencia.schema.json").read_text(encoding="utf-8"))
except Exception:  # sem jsonschema: o contrato não é conferido, e isso é dito
    Draft202012Validator = None
    SCHEMA = None


def contrato(ev: dict) -> list[str]:
    if Draft202012Validator is None:
        return ["contrato de evidência NÃO conferido (jsonschema ausente)"]
    v = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
    return [e.message for e in v.iter_errors(ev)]


def t_bcb(codigo: int) -> dict:
    r = bcb_sgs.ultimos(codigo, 3)
    obs = r["observacoes"]
    assert len(obs) >= 1, "sem observações"
    assert all(isinstance(o["valor"], float) for o in obs), "valor não numérico"
    return {"observacoes": len(obs), "ultima": obs[-1], "avisos": r["avisos"], "contrato": contrato(r["evidencia"])}


def t_cvm() -> dict:
    erros = []
    for ano in (datetime.now().year - 1, datetime.now().year - 2):
        try:
            z = cvm_dados.baixar_dfp(ano)
            r = cvm_dados.ler_demonstracao(z, ano, "DRE", True, cd_cvm="9512")  # Petrobras
            n = len(r.get("contas", r.get("linhas", [])))
            assert n > 0, "nenhuma conta lida"
            return {"ano": ano, "contas": n, "contrato": contrato(r["evidencia"]) if "evidencia" in r else ["sem evidencia"]}
        except Exception as e:  # tenta o ano anterior (o ZIP do ano corrente pode não existir ainda)
            erros.append(f"{ano}: {type(e).__name__}: {e}")
    raise RuntimeError("; ".join(erros))


def t_ibge() -> dict:
    r = ibge_sidra.consultar(1737, 63, "last 3")
    return {"avisos": r.get("avisos"), "contrato": contrato(r["evidencia"]) if "evidencia" in r else ["sem evidencia"]}


def main() -> int:
    for _s in (sys.stdout, sys.stderr):  # consoles Windows antigos não usam UTF-8 por padrão
        try:
            _s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida")
    a = ap.parse_args()
    testes = [("BCB SGS 432 (Meta Selic)", lambda: t_bcb(432)), ("BCB SGS 433 (IPCA)", lambda: t_bcb(433)),
              ("BCB SGS 1 (Dólar)", lambda: t_bcb(1)), ("CVM DFP (DRE, Petrobras)", t_cvm),
              ("IBGE SIDRA 1737/63 (IPCA)", t_ibge)]
    res = []
    for nome, f in testes:
        try:
            det = f()
            ok = not [c for c in det.get("contrato", []) if "NÃO conferido" not in c]
            res.append({"fonte": nome, "status": "OK" if ok else "CONTRATO_INVÁLIDO", "detalhe": det})
        except Exception as e:
            res.append({"fonte": nome, "status": "FALHOU", "detalhe": f"{type(e).__name__}: {e}"})
    for r in res:
        print(f"[{r['status']:>17}] {r['fonte']}")
        if r["status"] != "OK":
            print(f"                    {r['detalhe']}")
    saida = {"data": datetime.now(timezone.utc).isoformat(timespec="seconds"), "resultados": res}
    if a.saida:
        Path(a.saida).write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    ruins = [r for r in res if r["status"] != "OK"]
    if len(ruins) == len(res):
        print("\nNenhuma fonte respondeu: sem rede ou bloqueio. Nada foi validado.")
        return 3
    if ruins:
        print("\nAlgumas fontes falharam. Mande esta saída para correção.")
        return 1
    print("\nTodas as fontes responderam e respeitam o contrato de evidência.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
