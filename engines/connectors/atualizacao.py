"""Verificador leve de atualização do CICLO Sirius (consulta versao.json no GitHub sem bloquear offline)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..common import obter_versao_produto
from .base import ConectorErro, Fetcher, fetch_http as _base_fetch_http

fetch_http = _base_fetch_http
ROOT_PADRAO = Path(__file__).resolve().parent.parent.parent


def _parse_versao(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(v or ""))]
    return tuple(nums) if nums else (0,)


def _ler_json_seguro(caminho: Path) -> dict[str, Any]:
    if not caminho.is_file():
        return {}
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def verificar_atualizacao(
    *,
    raiz: str | Path | None = None,
    fetch: Fetcher | None = None,
    timeout: int = 4,
) -> dict[str, Any]:
    """Compara versao.json local com url_versao remota. Nunca falha em modo offline."""
    base = Path(raiz) if raiz is not None else ROOT_PADRAO
    local = _ler_json_seguro(base / "versao.json")
    cfg = _ler_json_seguro(base / "config_atualizacao.json")
    versao_local = str(local.get("versao") or obter_versao_produto(base))
    url_versao = str(cfg.get("url_versao") or "").strip()

    if not url_versao or "SEU-USUARIO" in url_versao or "SEU-REPOSITORIO" in url_versao:
        return {
            "status": "nao_configurado",
            "atualizacao_disponivel": False,
            "versao_local": versao_local,
            "versao_remota": None,
            "mensagem": None,
        }

    try:
        if fetch is not None:
            raw = fetch(url_versao)
        elif fetch_http is not _base_fetch_http:
            raw = fetch_http(url_versao)
        else:
            raw = _base_fetch_http(url_versao, timeout=timeout)
        remoto = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(remoto, dict) or not remoto.get("versao"):
            raise ValueError("versao.json remoto sem campo 'versao'")
    except (ConectorErro, ValueError, UnicodeDecodeError, OSError):
        return {
            "status": "indisponivel",
            "atualizacao_disponivel": False,
            "versao_local": versao_local,
            "versao_remota": None,
            "mensagem": None,
        }

    versao_remota = str(remoto["versao"])
    notas = str(remoto.get("notas") or "").strip()
    nova = _parse_versao(versao_remota) > _parse_versao(versao_local)
    msg = (
        f"Nova versão do CICLO Sirius disponível: v{versao_remota} (você está na v{versao_local}). "
        f"Dê duplo clique em ATUALIZAR.bat para atualizar sem perder suas fichas."
        if nova else None
    )
    return {
        "status": "atualizacao_disponivel" if nova else "atualizado",
        "atualizacao_disponivel": nova,
        "versao_local": versao_local,
        "versao_remota": versao_remota,
        "notas": notas or None,
        "mensagem": msg,
    }
