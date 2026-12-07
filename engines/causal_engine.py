"""Estudo de evento (modelo de mercado). Janelas fixadas ANTES do cálculo e registradas na saída.

- janela de estimação: `estimacao` retornos que terminam imediatamente antes da janela do evento;
- janela do evento: do pregão t0-pre ao pregão t0+pos (t0 = primeiro pregão em/após a data do evento);
- retorno anormal = retorno do ativo − (alfa + beta × retorno do índice), com alfa e beta estimados só na janela de estimação;
- o motor mede o componente anormal. Ele NÃO classifica causa: isso é feito com os testes T1–T7 (atribuicao-causal.md).
"""
from __future__ import annotations

import math
from typing import Any

from .common import (DadoInsuficiente, Serie, envelope, media, montar_serie, regressao, retornos_simples)

MOTOR = "causal_engine"


def estudo_evento(ativo: Any, indice: Any, data_evento: Any, *, estimacao: int, pre: int, pos: int,
                  pares: dict[str, Any] | None = None, volumes: Any = None, data_corte: Any = None) -> dict:
    if min(pre, pos) < 0 or estimacao < 5:
        raise ValueError("pre e pos devem ser >= 0 e estimacao >= 5")
    from .common import parse_data
    ev = parse_data(data_evento)
    a = montar_serie(ativo, data_corte=data_corte, nome="ativo")
    m = montar_serie(indice, data_corte=data_corte, nome="indice")
    comum = sorted(set(a.datas) & set(m.datas))
    ia, im = dict(zip(a.datas, a.valores)), dict(zip(m.datas, m.valores))
    datas = comum
    pa, pm = [ia[d] for d in datas], [im[d] for d in datas]
    av: list[str] = []
    if len(datas) < len(a) or len(datas) < len(m):
        av.append("datas_nao_alinhadas")
    t0 = next((i for i, d in enumerate(datas) if d >= ev), None)
    if t0 is None:
        raise DadoInsuficiente(f"não há pregão em ou após {ev} na série")
    if datas[t0] != ev:
        av.append("evento_em_nao_pregao")
    i_ini, i_fim = t0 - pre, t0 + pos
    if i_fim > len(datas) - 1:
        raise DadoInsuficiente("a janela pós-evento ainda não foi observada na série (dado futuro inexistente)")
    if i_ini - estimacao < 1:
        raise DadoInsuficiente(f"estimação de {estimacao} retornos não cabe antes da janela do evento")
    ra, rm = retornos_simples(pa), retornos_simples(pm)  # ra[k] termina em datas[k+1]
    est = range(i_ini - estimacao - 1, i_ini - 1)
    evt = range(i_ini - 1, i_fim)
    alfa, beta, r2, sigma = regressao([ra[k] for k in est], [rm[k] for k in est])
    ar = [ra[k] - (alfa + beta * rm[k]) for k in evt]
    car = math.fsum(ar)
    L = len(ar)
    t_car = car / (sigma * math.sqrt(L)) if sigma > 0 else None
    if t_car is None:
        av.append("residuo_nulo")
    k_dia = t0 - 1 - (i_ini - 1)
    ar_dia = ar[k_dia]
    t_dia = ar_dia / sigma if sigma > 0 else None
    cum_a = pa[i_fim] / pa[i_ini - 1] - 1.0
    cum_m = pm[i_fim] / pm[i_ini - 1] - 1.0
    if estimacao < 120:
        av.append("estimacao_curta")
    val: dict[str, Any] = {
        "janela_estimacao": [datas[i_ini - estimacao].isoformat(), datas[i_ini - 1].isoformat()],
        "janela_evento": [datas[i_ini].isoformat(), datas[i_fim].isoformat()],
        "data_evento_usada": datas[t0].isoformat(),
        "alfa_diario": alfa, "beta": beta, "r2_estimacao": r2, "sigma_residual": sigma,
        "retorno_ativo_pct": cum_a * 100.0, "retorno_mercado_pct": cum_m * 100.0,
        "retorno_anormal_dia_evento_pct": ar_dia * 100.0, "t_dia_evento": t_dia,
        "car_pct": car * 100.0, "t_car": t_car,
        "leitura": ("componente_anormal_distinguivel_do_ruido" if t_car is not None and abs(t_car) >= 2
                    else "componente_anormal_nao_distinguivel_do_ruido"),
    }
    if pares:
        cums = {}
        for nome, serie in pares.items():
            sp = montar_serie(serie, data_corte=data_corte, nome=f"par {nome}")
            ip = dict(zip(sp.datas, sp.valores))
            if not all(datas[i] in ip for i in (i_ini - 1, i_fim)):
                av.append(f"par_sem_dados:{nome}")
                continue
            cums[nome] = (ip[datas[i_fim]] / ip[datas[i_ini - 1]] - 1.0) * 100.0
        if cums:
            mp = media(list(cums.values()))
            val["pares"] = {"retorno_pct": cums, "media_pct": mp, "excesso_do_ativo_pct": cum_a * 100.0 - mp}
    if volumes is not None:
        vol = montar_serie(volumes, data_corte=data_corte, nome="volumes", positiva=False)
        iv = dict(zip(vol.datas, vol.valores))
        base = [iv[datas[k + 1]] for k in est if datas[k + 1] in iv]
        jan = [iv[datas[i]] for i in range(i_ini, i_fim + 1) if datas[i] in iv]
        if base and jan and media(base) > 0:
            val["volume_anormal_razao"] = media(jan) / media(base)
        else:
            av.append("volume_insuficiente")
    return envelope(MOTOR, datas[i_fim], "estudo de evento, modelo de mercado (MQO), retornos simples", "%",
                    estimacao, val, av,
                    {"estimacao": estimacao, "pre": pre, "pos": pos, "data_evento": ev,
                     "janelas_fixadas_antes": True})
