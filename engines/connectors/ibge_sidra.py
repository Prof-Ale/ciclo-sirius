"""IBGE — API SIDRA (apisidra.ibge.gov.br). NÃO VALIDADO AO VIVO no ambiente de desenvolvimento (acesso bloqueado).
Rode `python3 tools/validar_conectores.py` no seu computador para validar. O formato esperado é a lista JSON da
SIDRA: primeiro item = cabeçalho (chave → rótulo), demais = linhas com V (valor) e as dimensões (D1C, D2C ...)."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from urllib.parse import quote

from ..common import DadoInsuficiente
from .base import ConectorErro, Fetcher, agora_utc, evidencia, fetch_http

BASE = "https://apisidra.ibge.gov.br/values"
FALTANTES = {"-", "..", "...", "X", ""}


def consultar(tabela: int, variavel: int, periodo: str = "last 12", territorio: str = "n1/all", *,
              fetch: Fetcher = fetch_http, agora: datetime | None = None, id_evidencia: str = "S1",
              unidade: str | None = None) -> dict:
    url = f"{BASE}/t/{tabela}/{territorio}/v/{variavel}/p/{quote(periodo)}?formato=json"
    try:
        dados = json.loads(fetch(url).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ConectorErro("IBGE SIDRA: resposta não é JSON") from e
    if not isinstance(dados, list) or len(dados) < 2 or not isinstance(dados[0], dict):
        raise ConectorErro("IBGE SIDRA: formato inesperado (esperava cabeçalho + linhas)")
    cab, linhas = dados[0], dados[1:]
    if "V" not in cab:
        raise ConectorErro("IBGE SIDRA: cabeçalho sem a coluna de valor 'V'")
    chave_periodo = next((k for k, rotulo in cab.items() if k.endswith("C") and re.search(r"m[eê]s|trimestre|ano", str(rotulo), re.I)), None)
    if not chave_periodo:
        raise ConectorErro("IBGE SIDRA: não achei a coluna de período no cabeçalho")
    obs, av = [], []
    for l in linhas:
        bruto = str(l.get("V", "")).strip()
        if bruto in FALTANTES:
            av.append(f"valor_ausente:{l.get(chave_periodo)}")
            valor = None
        else:
            try:
                valor = float(bruto.replace(",", "."))
            except ValueError as e:
                raise ConectorErro(f"IBGE SIDRA: valor não numérico {bruto!r}") from e
        obs.append({"periodo": str(l.get(chave_periodo)), "valor": valor, "unidade_ibge": l.get("MN")})
    if not obs or all(o["valor"] is None for o in obs):
        raise DadoInsuficiente("IBGE SIDRA: sem valores no período pedido")
    agora = agora or agora_utc()
    un = unidade or next((o["unidade_ibge"] for o in obs if o["unidade_ibge"]), "conforme a tabela")
    ev = evidencia(id_evidencia, origem=url, grupo="ibge", titulo=f"IBGE SIDRA tabela {tabela}, variável {variavel}",
                   publicado_em=agora.date().isoformat(), capturado_em=agora,
                   periodo_referencia=f"{obs[0]['periodo']} a {obs[-1]['periodo']}", unidade=un,
                   metodologia="IBGE/SIDRA", revisao="o IBGE pode revisar valores; confira a data de divulgação")
    return {"tabela": tabela, "variavel": variavel, "observacoes": obs, "avisos": av + ["conector_nao_validado_ao_vivo"],
            "evidencia": ev}
