"""Banco Central do Brasil — SGS (dados abertos). Endpoint: api.bcb.gov.br/dados/serie/bcdata.sgs.{código}.

Limites do serviço (documentação do BCB): últimos N valores limitados a 20; consulta por período limitada a 10 anos.
Séries com data posterior à captura (ex.: Meta Selic já definida para reunião futura) geram aviso `data_futura`.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from ..common import DadoInsuficiente
from .base import ConectorErro, Fetcher, agora_utc, evidencia, fetch_http

BASE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
CICLO_COPOM_DIAS = 45  # intervalo típico entre reuniões ordinárias do Copom (vigência da Meta Selic 432)
CATALOGO = {
    432: {"nome": "Meta Selic definida pelo Copom", "unidade": "% a.a.", "periodicidade": "diária"},
    4389: {"nome": "Taxa de juros CDI anualizada base 252", "unidade": "% a.a.", "periodicidade": "diária"},
    11: {"nome": "Taxa de juros Selic diária", "unidade": "% a.d.", "periodicidade": "diária"},
    433: {"nome": "IPCA variação mensal", "unidade": "% a.m.", "periodicidade": "mensal"},
    1: {"nome": "Dólar americano (venda) — câmbio livre", "unidade": "R$/US$", "periodicidade": "diária"},
}


def _data_br(s: str) -> date:
    return datetime.strptime(s, "%d/%m/%Y").date()


def _parse(corpo: bytes, codigo: int) -> list[tuple[date, float]]:
    try:
        dados = json.loads(corpo.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ConectorErro(f"BCB SGS {codigo}: resposta não é JSON") from e
    if isinstance(dados, dict):  # o serviço devolve objeto com mensagem em caso de erro
        raise ConectorErro(f"BCB SGS {codigo}: {dados.get('error') or dados.get('erro') or dados}")
    out = []
    for item in dados:
        try:
            out.append((_data_br(item["data"]), float(str(item["valor"]).replace(",", "."))))
        except (KeyError, ValueError) as e:
            raise ConectorErro(f"BCB SGS {codigo}: item fora do formato esperado: {item!r}") from e
    return out


def _resultado(codigo: int, url: str, obs: list[tuple[date, float]], agora: datetime, id_: str) -> dict:
    if not obs:
        raise DadoInsuficiente(f"BCB SGS {codigo}: nenhuma observação no período pedido")
    meta = CATALOGO.get(codigo, {"nome": f"série SGS {codigo}", "unidade": "conforme a série", "periodicidade": "?"})
    av = []
    futuras = [d for d, _ in obs if d > agora.date()]
    if futuras:
        if codigo == 432 and max((d - agora.date()).days for d in futuras) <= CICLO_COPOM_DIAS:
            av.append("vigencia_copom")
        else:
            av.append("data_futura")
    if codigo not in CATALOGO:
        av.append("serie_fora_do_catalogo")
    ev = evidencia(id_, origem=url, grupo="bcb", titulo=f"BCB SGS {codigo} — {meta['nome']}",
                   publicado_em=obs[-1][0].isoformat() if obs[-1][0] <= agora.date() else agora.date().isoformat(),
                   capturado_em=agora, periodo_referencia=f"{obs[0][0].isoformat()} a {obs[-1][0].isoformat()}",
                   unidade=meta["unidade"], metodologia="BCB/SGS — valores como publicados na consulta",
                   revisao="o SGS pode revisar valores já publicados; reconsulte antes de decisões")
    return {"codigo": codigo, "nome": meta["nome"], "unidade": meta["unidade"],
            "observacoes": [{"data": d.isoformat(), "valor": v} for d, v in obs], "avisos": av, "evidencia": ev}


def ultimos(codigo: int, n: int = 5, *, fetch: Fetcher = fetch_http, agora: datetime | None = None,
            id_evidencia: str = "S1") -> dict:
    if not 1 <= n <= 20:
        raise ValueError("o BCB limita 'ultimos' a 20 valores")
    url = BASE.format(codigo=codigo) + f"/ultimos/{n}?formato=json"
    return _resultado(codigo, url, _parse(fetch(url), codigo), agora or agora_utc(), id_evidencia)


def periodo(codigo: int, inicio: date, fim: date, *, fetch: Fetcher = fetch_http, agora: datetime | None = None,
            id_evidencia: str = "S1") -> dict:
    if (fim - inicio).days > 3650:
        raise ValueError("o BCB limita consultas por período a 10 anos")
    if fim < inicio:
        raise ValueError("fim anterior ao início")
    url = BASE.format(codigo=codigo) + f"?formato=json&dataInicial={inicio:%d/%m/%Y}&dataFinal={fim:%d/%m/%Y}"
    return _resultado(codigo, url, _parse(fetch(url), codigo), agora or agora_utc(), id_evidencia)
