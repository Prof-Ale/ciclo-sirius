"""Conector de cotações e séries históricas da B3 (e benchmark ^BVSP) usando apenas biblioteca padrão.

Fonte padrão: Yahoo Finance Chart API v8 (query1.finance.yahoo.com/v8/finance/chart/{simbolo}),
com fechamento ajustado (adjclose), volume diário e metadados de última cotação com timestamp.
"""
from __future__ import annotations

import json
import math
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..common import DadoInsuficiente, json_seguro
from .base import ConectorErro, Fetcher, agora_utc, evidencia, fetch_http

BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{simbolo}?range={faixa}&interval=1d&events=div,splits"
PROVENIENCIA_B3 = "Cotações de ativos listados na B3 (via Yahoo Finance — fonte secundária de mercado)"
FUSO_BRT = timezone(timedelta(hours=-3))
TICKER_RE = re.compile(r"^[A-Z0-9\^][A-Z0-9.\-]{1,15}$")


def normalizar_ticker(ticker: str) -> tuple[str, str]:
    """Normaliza ticker B3 para (ticker_exibicao, simbolo_api).

    Exemplos:
      'mglu3' -> ('MGLU3', 'MGLU3.SA')
      'PETR4.SA' -> ('PETR4', 'PETR4.SA')
      '^BVSP' -> ('^BVSP', '^BVSP')
    """
    limpo = (ticker or "").strip().upper()
    if not limpo or not TICKER_RE.match(limpo):
        raise ValueError(f"ticker inválido: {ticker!r}")
    if limpo.startswith("^"):
        return limpo, limpo
    if limpo.endswith(".SA"):
        return limpo[:-3], limpo
    return limpo, f"{limpo}.SA"


def _faixa_para_pregoes(pregoes: int) -> str:
    if pregoes <= 0:
        raise ValueError("pregoes deve ser positivo")
    if pregoes <= 252:
        return "2y"
    if pregoes <= 504:
        return "3y"
    if pregoes <= 1260:
        return "5y"
    return "max"


def _montar_url(simbolo: str, faixa: str) -> str:
    return BASE_URL.format(simbolo=urllib.parse.quote(simbolo, safe=""), faixa=faixa)


def _fuso_de_meta(meta: dict[str, Any]) -> timezone:
    offset = meta.get("gmtoffset")
    if isinstance(offset, (int, float)) and not isinstance(offset, bool) and -43200 <= offset <= 50400:
        return timezone(timedelta(seconds=int(offset)))
    return FUSO_BRT


def _numero_positivo(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        x = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(x) or math.isinf(x) or x <= 0:
        return None
    return x


def _volume_inteiro(val: Any) -> int:
    if val is None or isinstance(val, bool):
        return 0
    try:
        x = float(val)
    except (TypeError, ValueError):
        return 0
    if math.isnan(x) or math.isinf(x) or x < 0:
        return 0
    return int(round(x))


def _parse_payload(corpo: bytes, simbolo: str) -> dict[str, Any]:
    try:
        dados = json.loads(corpo.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ConectorErro(f"B3 ({simbolo}): resposta não é JSON válido") from e
    if not isinstance(dados, dict) or "chart" not in dados:
        raise ConectorErro(f"B3 ({simbolo}): resposta fora do formato esperado (sem 'chart')")
    chart = dados["chart"]
    if not isinstance(chart, dict):
        raise ConectorErro(f"B3 ({simbolo}): campo 'chart' inválido")
    if chart.get("error"):
        err = chart["error"]
        msg = err.get("description") if isinstance(err, dict) else str(err)
        raise ConectorErro(f"B3 ({simbolo}): erro da API: {msg}")
    results = chart.get("result")
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        raise DadoInsuficiente(f"B3 ({simbolo}): nenhum resultado retornado pela fonte")
    return results[0]


def _extrair_ultima_cotacao(
    meta: dict[str, Any],
    simbolo: str,
    url: str,
    ultimo_fechamento: float | None = None,
    ultima_data_serie: str | None = None,
    tolerancia_divergencia_pct: float = 1.0,
) -> dict[str, Any]:
    preco = _numero_positivo(meta.get("regularMarketPrice"))
    if preco is None:
        raise ConectorErro(f"B3 ({simbolo}): última cotação ausente ou inválida em meta.regularMarketPrice")

    ts = meta.get("regularMarketTime")
    if ts is None or isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0:
        if ultimo_fechamento is not None:
            dif_pct = abs(preco / ultimo_fechamento - 1.0) * 100.0
            if dif_pct > tolerancia_divergencia_pct:
                raise ConectorErro(
                    f"B3 ({simbolo}): cotação divergente ({preco:.2f} vs série {ultimo_fechamento:.2f}, "
                    f"{dif_pct:.2f}%) rejeitada por ausência de timestamp"
                )
        raise ConectorErro(f"B3 ({simbolo}): cotação rejeitada por ausência de timestamp (regularMarketTime)")

    fuso = _fuso_de_meta(meta)
    dt = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(fuso)

    # Verifica divergência grosseira na mesma data quando não há horário intradiário válido (00:00:00)
    if (
        ultimo_fechamento is not None
        and ultima_data_serie == dt.date().isoformat()
        and dt.hour == 0
        and dt.minute == 0
        and dt.second == 0
    ):
        dif_pct = abs(preco / ultimo_fechamento - 1.0) * 100.0
        if dif_pct > tolerancia_divergencia_pct:
            raise ConectorErro(
                f"B3 ({simbolo}): cotação divergente ({preco:.2f} vs fechamento {ultimo_fechamento:.2f}, "
                f"{dif_pct:.2f}%) sem horário intradiário confiável"
            )

    bolsa = meta.get("exchangeName") or "SAO"
    moeda = meta.get("currency") or "BRL"
    return {
        "preco": round(preco, 6),
        "moeda": moeda,
        "data": dt.date().isoformat(),
        "horario": dt.strftime("%H:%M:%S"),
        "timestamp_iso": dt.isoformat(),
        "fonte": f"{PROVENIENCIA_B3} [{bolsa}] — {url}",
    }


def _extrair_serie(res: dict[str, Any], simbolo: str) -> tuple[list[dict[str, Any]], list[str]]:
    meta = res.get("meta") or {}
    fuso = _fuso_de_meta(meta)
    timestamps = res.get("timestamp") or []
    indicators = res.get("indicators") or {}
    quotes = (indicators.get("quote") or [{}])[0] or {}
    adj_list = (indicators.get("adjclose") or [{}])[0] or {}

    closes = quotes.get("close") or []
    volumes = quotes.get("volume") or []
    adjcloses = adj_list.get("adjclose") or []

    avisos: list[str] = []
    usar_adj = bool(adjcloses)
    if not usar_adj:
        avisos.append("sem_fechamento_ajustado")

    por_data: dict[str, dict[str, Any]] = {}
    for idx, ts in enumerate(timestamps):
        if ts is None or isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0:
            continue
        bruto = adjcloses[idx] if (usar_adj and idx < len(adjcloses)) else (closes[idx] if idx < len(closes) else None)
        if bruto is None and usar_adj and idx < len(closes):
            bruto = closes[idx]
        preco = _numero_positivo(bruto)
        if preco is None:
            continue
        vol = _volume_inteiro(volumes[idx]) if idx < len(volumes) else 0
        d_iso = datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone(fuso).date().isoformat()
        por_data[d_iso] = {"data": d_iso, "fechamento": round(preco, 6), "volume": vol}

    serie = [por_data[d] for d in sorted(por_data)]
    if not serie:
        raise DadoInsuficiente(f"B3 ({simbolo}): série histórica vazia após limpeza de nulos")
    return serie, avisos


def salvar_serie_json(resultado: dict[str, Any], caminho: str | Path) -> str:
    """Salva o resultado em JSON compatível diretamente com engines.common.ler_serie_arquivo e quant_engine."""
    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(json_seguro(resultado), f, ensure_ascii=False, indent=2)
    return str(destino)


def serie_historica(
    ticker: str,
    pregoes: int = 252,
    *,
    fetch: Fetcher | None = None,
    agora: datetime | None = None,
    id_evidencia: str = "S1",
    salvar_em: str | Path | None = None,
) -> dict[str, Any]:
    """Busca série histórica ajustada (data, fechamento, volume) e última cotação para ticker B3 ou ^BVSP."""
    ticker_norm, simbolo = normalizar_ticker(ticker)
    faixa = _faixa_para_pregoes(pregoes)
    url = _montar_url(simbolo, faixa)
    fn = fetch or fetch_http
    res = _parse_payload(fn(url), simbolo)
    meta = res.get("meta") or {}

    serie_completa, avisos = _extrair_serie(res, simbolo)
    if len(serie_completa) < pregoes:
        avisos.append("menos_pregoes_que_solicitado")
        serie = serie_completa
    else:
        serie = serie_completa[-pregoes:]

    cot = _extrair_ultima_cotacao(
        meta,
        simbolo,
        url,
        ultimo_fechamento=serie[-1]["fechamento"],
        ultima_data_serie=serie[-1]["data"],
    )

    cap = agora or agora_utc()
    pub = min(serie[-1]["data"], cap.date().isoformat())
    if serie[-1]["data"] > cap.date().isoformat():
        avisos.append("data_futura")

    ev = evidencia(
        id_evidencia,
        origem=url,
        grupo="yahoo_finance_b3",
        titulo=f"B3 {ticker_norm} ({simbolo}) — série histórica ajustada ({len(serie)} pregões)",
        publicado_em=pub,
        capturado_em=cap,
        periodo_referencia=f"{serie[0]['data']} a {serie[-1]['data']}",
        unidade="pontos" if ticker_norm.startswith("^") else (meta.get("currency") or "BRL"),
        metodologia="fechamento diário ajustado (adjclose) e volume via Yahoo Finance Chart API v8",
        revisao="ajustes retroativos ocorrem em proventos, desdobramentos e grupamentos; reconsulte antes de decisões",
    )
    ev["tipo_fonte"] = "imprensa_especializada"

    saida: dict[str, Any] = {
        "ticker": ticker_norm,
        "simbolo": simbolo,
        "pregoes_solicitados": pregoes,
        "pregoes_obtidos": len(serie),
        "ultima_cotacao": cot,
        "serie": serie,
        "avisos": list(dict.fromkeys(avisos)),
        "evidencia": ev,
    }
    if salvar_em is not None:
        saida["arquivo"] = salvar_serie_json(saida, salvar_em)
    return saida


def ultima_cotacao(
    ticker: str,
    *,
    fetch: Fetcher | None = None,
    agora: datetime | None = None,
    id_evidencia: str = "S1",
    tolerancia_divergencia_pct: float = 1.0,
) -> dict[str, Any]:
    """Busca apenas a última cotação disponível com data, horário e fonte explícita, rejeitando ausência de timestamp."""
    ticker_norm, simbolo = normalizar_ticker(ticker)
    url = _montar_url(simbolo, "5d")
    fn = fetch or fetch_http
    res = _parse_payload(fn(url), simbolo)
    meta = res.get("meta") or {}

    ultimo_fech: float | None = None
    ultima_data: str | None = None
    try:
        s, _ = _extrair_serie(res, simbolo)
        ultimo_fech = s[-1]["fechamento"]
        ultima_data = s[-1]["data"]
    except DadoInsuficiente:
        pass

    cot = _extrair_ultima_cotacao(
        meta,
        simbolo,
        url,
        ultimo_fechamento=ultimo_fech,
        ultima_data_serie=ultima_data,
        tolerancia_divergencia_pct=tolerancia_divergencia_pct,
    )

    cap = agora or agora_utc()
    pub = min(cot["data"], cap.date().isoformat())
    avisos = ["data_futura"] if cot["data"] > cap.date().isoformat() else []

    ev = evidencia(
        id_evidencia,
        origem=url,
        grupo="yahoo_finance_b3",
        titulo=f"B3 {ticker_norm} ({simbolo}) — última cotação ({cot['data']} {cot['horario']})",
        publicado_em=pub,
        capturado_em=cap,
        periodo_referencia=f"{cot['data']} {cot['horario']}",
        unidade="pontos" if ticker_norm.startswith("^") else cot["moeda"],
        metodologia="regularMarketPrice e regularMarketTime via Yahoo Finance Chart API v8",
        revisao="cotação de mercado pode apresentar atraso conforme a bolsa; confirmar antes de decisões",
    )
    ev["tipo_fonte"] = "imprensa_especializada"

    return {
        "ticker": ticker_norm,
        "simbolo": simbolo,
        "ultima_cotacao": cot,
        "avisos": avisos,
        "evidencia": ev,
    }
