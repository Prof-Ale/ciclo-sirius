"""Verificador somente leitura de integridade e inventário do banco SQLite (ciclo_memoria.db).

Abre o banco estritamente em modo read-only (`file:...?mode=ro`, `uri=True`), executa
`PRAGMA integrity_check`, valida tabelas obrigatórias, índice único de pós-mortem,
gatilhos de imutabilidade e hashes SHA-256 das fichas sem expor dados sensíveis.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sqlite3
import sys
import urllib.parse
from pathlib import Path
from typing import Any

TABELAS_OBRIGATORIAS = ("fichas", "post_mortems")
INDICES_OBRIGATORIOS = ("idx_post_mortems_ficha_data",)
TRIGGERS_OBRIGATORIOS = (
    "fichas_no_update",
    "fichas_no_delete",
    "post_mortems_no_update",
    "post_mortems_no_delete",
)


def verificar_banco(caminho_db: str | Path) -> dict[str, Any]:
    """Inspeciona o banco SQLite em modo estritamente somente leitura."""
    p = Path(caminho_db).resolve()
    if not p.is_file():
        return {
            "ok": False,
            "erro": f"arquivo de banco não encontrado: {p.name}",
            "somente_leitura": True,
        }

    uri = f"file:{urllib.parse.quote(p.as_posix(), safe='/:')}?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as con:
        integridade_rows = [r[0] for r in con.execute("PRAGMA integrity_check").fetchall()]
        integridade_ok = integridade_rows == ["ok"]

        tabelas = sorted(
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        )
        indices = sorted(
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_autoindex_%'"
            ).fetchall()
        )
        triggers = sorted(
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        )

        contagens: dict[str, int] = {}
        for tab in tabelas:
            contagens[tab] = int(con.execute(f'SELECT COUNT(*) FROM "{tab}"').fetchone()[0])

        fichas_total = 0
        fichas_adulteradas: list[str] = []
        if "fichas" in tabelas:
            for tk, ver, corpo, sha in con.execute("SELECT ticker, versao, json, sha256 FROM fichas"):
                fichas_total += 1
                calculado = hashlib.sha256(str(corpo).encode("utf-8")).hexdigest()
                if calculado != sha:
                    fichas_adulteradas.append(f"{tk} v{ver}")

    itens_ausentes: list[str] = []
    for t in TABELAS_OBRIGATORIAS:
        if t not in tabelas:
            itens_ausentes.append(f"tabela:{t}")
    for idx in INDICES_OBRIGATORIOS:
        if idx not in indices:
            itens_ausentes.append(f"indice:{idx}")
    for trg in TRIGGERS_OBRIGATORIOS:
        if trg not in triggers:
            itens_ausentes.append(f"trigger:{trg}")

    ok = integridade_ok and len(fichas_adulteradas) == 0 and len(itens_ausentes) == 0
    return {
        "ok": ok,
        "somente_leitura": True,
        "arquivo": p.name,
        "integrity_check": integridade_rows,
        "tabelas": tabelas,
        "indices": indices,
        "triggers": triggers,
        "itens_ausentes": itens_ausentes,
        "contagens": contagens,
        "fichas_verificadas": fichas_total,
        "fichas_adulteradas": fichas_adulteradas,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verifica integridade do ciclo_memoria.db em modo somente leitura.")
    ap.add_argument("--db", default="ciclo_memoria.db", help="Caminho para o arquivo SQLite.")
    args = ap.parse_args(argv)

    p = Path(args.db)
    if not p.is_file():
        print(json.dumps({"ok": False, "erro": f"arquivo não encontrado: {args.db}"}, ensure_ascii=False, indent=2))
        return 2

    res = verificar_banco(p)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
