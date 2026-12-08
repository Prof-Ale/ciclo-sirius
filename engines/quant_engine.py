"""Motor quantitativo. Convenções fixas (ver skills/ciclo-quant/SKILL.md):

- 252 pregões por ano; volatilidade anual = desvio amostral dos retornos log diários × √252;
- RSI 14 com suavização de Wilder; MACD 12/26/9 com EMA (semente = média simples inicial);
- beta por regressão (MQO) dos retornos simples do ativo sobre os do índice, janela declarada (padrão 252);
- janelas medidas em retornos; janela maior que o dado disponível é reduzida com aviso.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any

from .common import (DadoInsuficiente, Serie, desvio_amostral, envelope, media, montar_serie,
                     regressao, retornos_log, retornos_simples)

PREGOES_ANO = 252
MOTOR = "quant_engine"


def _s(serie: Any, data_corte: Any, nome: str = "serie", minimo: int = 2) -> Serie:
    return montar_serie(serie, data_corte=data_corte, nome=nome, minimo=minimo)


def _recorte(s: Serie, janela: int | None, nome_metrica: str) -> tuple[list[float], list[date], list[str]]:
    """Últimas `janela` variações (janela+1 preços)."""
    av: list[str] = list(s.avisos)
    n_ret = len(s) - 1
    if janela is None or janela >= n_ret:
        if janela is not None and janela > n_ret:
            av.append("janela_reduzida")
        return s.valores, s.datas, av
    return s.valores[-(janela + 1):], s.datas[-(janela + 1):], av


def _leitura_retorno(val: float, n_ret: int) -> str:
    final = 1000.0 * (1.0 + val / 100.0)
    if abs(val) < 0.05:
        return f"No período de {n_ret} pregões, o preço ficou praticamente estável ({val:+.2f}%): R$ 1.000 teriam permanecido perto de R$ {final:,.2f}."
    direcao = "subiu" if val > 0 else "caiu"
    return (f"No período de {n_ret} pregões, o ativo {direcao} {abs(val):.2f}%: "
            f"R$ 1.000 investidos no início teriam virado cerca de R$ {final:,.2f} (dado histórico, não garantia futura).")


def _leitura_vol(val: float) -> str:
    if val < 20.0:
        faixa = "baixa"
        efeito = "oscilações diárias tendem a ser mais contidas"
    elif val < 40.0:
        faixa = "moderada"
        efeito = "oscilações típicas de ações tradicionais da bolsa"
    elif val < 70.0:
        faixa = "alta"
        efeito = "sobe e desce com intensidade relevante, exigindo tolerância a variações fortes"
    else:
        faixa = "muito alta"
        efeito = "apresenta solavancos bruscos e frequentes; variações fortes em poucos dias são comuns"
    return f"Volatilidade anualizada de {val:.1f}% é considerada {faixa}: na prática, {efeito}."


def _leitura_drawdown(dd_pct: float, pico: str, vale: str) -> str:
    queda = abs(dd_pct)
    if queda < 0.05:
        return "Não houve queda relevante abaixo de um topo anterior na janela analisada."
    restante = 1000.0 * (1.0 - queda / 100.0)
    return (f"A maior queda do topo ({pico}) até o fundo ({vale}) foi de {queda:.1f}%: "
            f"quem entrou no ponto mais alto viu R$ 1.000 recuarem temporariamente para cerca de R$ {restante:,.2f}.")


def _leitura_beta(bet: float, r2: float) -> str:
    if bet < 0:
        rel = f"tende a se mover na direção oposta à do índice (cerca de {abs(bet):.2f}% em sentido contrário para cada 1% do mercado)"
    elif bet < 0.8:
        rel = f"costuma oscilar menos que a média da bolsa (cerca de {bet:.2f}% para cada 1% do índice)"
    elif bet <= 1.2:
        rel = f"acompanha de perto o ritmo da bolsa (cerca de {bet:.2f}% para cada 1% do índice)"
    else:
        rel = f"amplifica os movimentos da bolsa: historicamente varia cerca de {bet:.2f}% para cada 1% de alta ou queda do índice"
    aderencia = "alta" if r2 >= 0.5 else "moderada" if r2 >= 0.25 else "baixa"
    return f"Beta de {bet:.2f} indica que o ativo {rel} (aderência {aderencia} ao índice, R² de {r2:.2f})."


def _leitura_media_movel(nome: str, n: int, mm: float, ultimo_preco: float) -> str:
    dif_pct = (ultimo_preco / mm - 1.0) * 100.0
    if abs(dif_pct) < 1.0:
        pos = f"praticamente colado na {nome} de {n} pregões (diferença de {dif_pct:+.1f}%)"
    elif dif_pct > 0:
        pos = f"{dif_pct:.1f}% acima da {nome} de {n} pregões, mostrando preço atual acima da média recente"
    else:
        pos = f"{abs(dif_pct):.1f}% abaixo da {nome} de {n} pregões, mostrando preço atual abaixo da média recente"
    return f"Com fechamento em R$ {ultimo_preco:.2f} frente à média de R$ {mm:.2f}, o ativo está {pos}."


def _leitura_rsi(val: float, periodo: int) -> str:
    if val >= 70.0:
        estado = "esticado para cima (região estatística de sobrecompra, após sequência forte de altas)"
    elif val <= 30.0:
        estado = "pressionado para baixo (região estatística de sobrevenda, após sequência forte de quedas)"
    else:
        estado = "em faixa neutra, sem sinal extremo de excesso de alta ou de queda no curto prazo"
    return f"RSI({periodo}) em {val:.1f} (escala de 0 a 100) coloca o ritmo recente {estado}."


def _leitura_macd(m: float, sg: float, hist: float) -> str:
    if abs(hist) < 1e-6:
        status = "em equilíbrio exato com a linha de sinal, sem aceleração clara de tendência"
    elif hist > 0:
        status = "acima da linha de sinal (histograma positivo), indicando fôlego de alta mais forte que a média recente"
    else:
        status = "abaixo da linha de sinal (histograma negativo), indicando perda de fôlego ou pressão vendedora recente"
    return f"MACD em {m:.4f} vs. sinal em {sg:.4f}: a tendência de curto prazo está {status}."


def retorno(serie: Any, janela: int | None = None, tipo: str = "simples", data_corte: Any = None) -> dict:
    s = _s(serie, data_corte)
    v, d, av = _recorte(s, janela, "retorno")
    if tipo == "simples":
        val = (v[-1] / v[0] - 1.0) * 100.0
    elif tipo == "log":
        val = math.log(v[-1] / v[0]) * 100.0
    else:
        raise ValueError("tipo deve ser 'simples' ou 'log'")
    return envelope(MOTOR, d[-1], f"retorno {tipo} acumulado na janela", "%", len(v) - 1, val, av,
                    {"janela": janela, "tipo": tipo, "inicio": d[0], "fim": d[-1]},
                    leitura_simples=_leitura_retorno(val, len(v) - 1))


calcular_retorno = retorno


def volatilidade_anualizada(serie: Any, janela: int = PREGOES_ANO, data_corte: Any = None) -> dict:
    s = _s(serie, data_corte, minimo=3)
    v, d, av = _recorte(s, janela, "volatilidade")
    r = retornos_log(v)
    val = desvio_amostral(r) * math.sqrt(PREGOES_ANO) * 100.0
    return envelope(MOTOR, d[-1], "volatilidade anualizada, retornos log, desvio amostral, 252 pregões",
                    "% a.a.", len(r), val, av, {"janela": janela, "pregoes_ano": PREGOES_ANO},
                    leitura_simples=_leitura_vol(val))


def drawdown_maximo(serie: Any, janela: int | None = None, data_corte: Any = None) -> dict:
    s = _s(serie, data_corte)
    v, d, av = _recorte(s, janela, "drawdown")
    pico_i = 0
    pior = 0.0
    par = (d[0], d[0])
    for i, p in enumerate(v):
        if p > v[pico_i]:
            pico_i = i
        dd = p / v[pico_i] - 1.0
        if dd < pior:
            pior, par = dd, (d[pico_i], d[i])
    dd_pct = pior * 100.0
    pico_iso, vale_iso = par[0].isoformat(), par[1].isoformat()
    return envelope(MOTOR, d[-1], "maior queda do pico ao vale na janela", "%", len(v) - 1,
                    {"drawdown_pct": dd_pct, "pico": pico_iso, "vale": vale_iso},
                    av, {"janela": janela},
                    leitura_simples=_leitura_drawdown(dd_pct, pico_iso, vale_iso))


def _alinhar(a: Serie, b: Serie) -> tuple[list[date], list[float], list[float], list[str]]:
    comum = sorted(set(a.datas) & set(b.datas))
    av: list[str] = []
    if len(comum) < min(len(a), len(b)):
        av.append("datas_nao_alinhadas")
    ia = {d: x for d, x in zip(a.datas, a.valores)}
    ib = {d: x for d, x in zip(b.datas, b.valores)}
    return comum, [ia[d] for d in comum], [ib[d] for d in comum], av


def beta(ativo: Any, indice: Any, janela: int = PREGOES_ANO, data_corte: Any = None) -> dict:
    a = _s(ativo, data_corte, "ativo")
    b = _s(indice, data_corte, "indice")
    datas, pa, pb, av = _alinhar(a, b)
    if len(datas) < 4:
        raise DadoInsuficiente("beta exige ao menos 4 datas em comum entre ativo e índice")
    if janela is not None and janela + 1 < len(datas):
        datas, pa, pb = datas[-(janela + 1):], pa[-(janela + 1):], pb[-(janela + 1):]
    elif janela is not None and janela + 1 > len(datas):
        av.append("janela_reduzida")
    ra, rb = retornos_simples(pa), retornos_simples(pb)
    alfa, bet, r2, _ = regressao(ra, rb)
    return envelope(MOTOR, datas[-1], "beta por MQO: retornos simples do ativo sobre os do índice, datas alinhadas",
                    "adimensional", len(ra),
                    {"beta": bet, "alfa_diario": alfa, "r2": r2, "observacoes": len(ra)},
                    av + a.avisos + b.avisos, {"janela": janela},
                    leitura_simples=_leitura_beta(bet, r2))


def correlacao(a: Any, b: Any, janela: int = PREGOES_ANO, data_corte: Any = None) -> dict:
    sa, sb = _s(a, data_corte, "a"), _s(b, data_corte, "b")
    datas, pa, pb, av = _alinhar(sa, sb)
    if len(datas) < 4:
        raise DadoInsuficiente("correlação exige ao menos 4 datas em comum")
    if janela + 1 < len(datas):
        datas, pa, pb = datas[-(janela + 1):], pa[-(janela + 1):], pb[-(janela + 1):]
    ra, rb = retornos_simples(pa), retornos_simples(pb)
    ma, mb = media(ra), media(rb)
    sab = math.fsum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    saa = math.fsum((x - ma) ** 2 for x in ra)
    sbb = math.fsum((y - mb) ** 2 for y in rb)
    if saa == 0 or sbb == 0:
        raise DadoInsuficiente("variância nula: correlação indefinida")
    if len(ra) < 30:
        av.append("amostra_pequena_correlacao")
    return envelope(MOTOR, datas[-1], "correlação de Pearson dos retornos simples diários", "adimensional",
                    len(ra), sab / math.sqrt(saa * sbb), av, {"janela": janela})


def sma(serie: Any, n: int, data_corte: Any = None) -> dict:
    s = _s(serie, data_corte, minimo=n)
    val = media(s.valores[-n:])
    return envelope(MOTOR, s.ultima_data, f"média móvel simples de {n} fechamentos", "preço", n,
                    val, s.avisos, {"n": n},
                    leitura_simples=_leitura_media_movel("média móvel simples (SMA)", n, val, s.valores[-1]),
                    verificar_amostra_pequena=False)


def _ema_lista(v: list[float], n: int) -> list[float]:
    """EMA com semente = média simples das n primeiras observações. Retorna a partir do índice n-1."""
    k = 2.0 / (n + 1)
    e = media(v[:n])
    out = [e]
    for p in v[n:]:
        e = p * k + e * (1 - k)
        out.append(e)
    return out


def ema(serie: Any, n: int, data_corte: Any = None) -> dict:
    s = _s(serie, data_corte, minimo=n)
    val = _ema_lista(s.valores, n)[-1]
    return envelope(MOTOR, s.ultima_data, f"EMA de {n}, semente = média simples inicial", "preço",
                    len(s) - n + 1, val, s.avisos, {"n": n},
                    leitura_simples=_leitura_media_movel("média móvel exponencial (EMA)", n, val, s.valores[-1]),
                    verificar_amostra_pequena=False)


def rsi_lista(v: list[float], periodo: int = 14) -> list[float]:
    """RSI de Wilder. Primeiro valor no índice `periodo` (precisa de periodo+1 preços)."""
    if len(v) < periodo + 1:
        raise DadoInsuficiente(f"RSI({periodo}) exige ao menos {periodo + 1} preços; há {len(v)}")
    var = [b - a for a, b in zip(v, v[1:])]
    ganho = [max(x, 0.0) for x in var]
    perda = [max(-x, 0.0) for x in var]
    mg = media(ganho[:periodo])
    mp = media(perda[:periodo])
    out = [_rsi_de(mg, mp)]
    for g, p in zip(ganho[periodo:], perda[periodo:]):
        mg = (mg * (periodo - 1) + g) / periodo
        mp = (mp * (periodo - 1) + p) / periodo
        out.append(_rsi_de(mg, mp))
    return out


def _rsi_de(mg: float, mp: float) -> float:
    if mg == 0 and mp == 0:
        return 50.0
    if mp == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + mg / mp)


def rsi(serie: Any, periodo: int = 14, data_corte: Any = None) -> dict:
    s = _s(serie, data_corte, minimo=periodo + 1)
    lista = rsi_lista(s.valores, periodo)
    av = list(s.avisos)
    if lista[-1] == 50.0 and s.valores[-1] == s.valores[-periodo - 1] and len(set(s.valores[-periodo - 1:])) == 1:
        av.append("sem_variacao")
    return envelope(MOTOR, s.ultima_data, f"RSI({periodo}) com suavização de Wilder", "0-100", len(s) - 1,
                    lista[-1], av, {"periodo": periodo},
                    leitura_simples=_leitura_rsi(lista[-1], periodo))


def macd(serie: Any, rapida: int = 12, lenta: int = 26, sinal: int = 9, data_corte: Any = None) -> dict:
    minimo = lenta + sinal - 1
    s = _s(serie, data_corte, minimo=minimo)
    er, el = _ema_lista(s.valores, rapida), _ema_lista(s.valores, lenta)
    er = er[lenta - rapida:]  # alinha com o início da EMA lenta
    linha = [a - b for a, b in zip(er, el)]
    sig = _ema_lista(linha, sinal)
    m, sg = linha[-1], sig[-1]
    return envelope(MOTOR, s.ultima_data, f"MACD({rapida},{lenta},{sinal}) com EMA, semente = média simples",
                    "preço", len(s), {"macd": m, "sinal": sg, "histograma": m - sg}, s.avisos,
                    {"rapida": rapida, "lenta": lenta, "sinal": sinal},
                    leitura_simples=_leitura_macd(m, sg, m - sg))


def volume_financeiro_medio(precos: Any, volumes: Any, janela: int = 20, limite_liquidez: float | None = None,
                            data_corte: Any = None) -> dict:
    p = _s(precos, data_corte, "precos", minimo=1)
    q = montar_serie(volumes, data_corte=data_corte, nome="volumes", positiva=False, minimo=1)
    datas, pp, qq, av = _alinhar(p, q)
    if not datas:
        raise DadoInsuficiente("sem datas em comum entre preços e volumes")
    pp, qq = pp[-janela:], qq[-janela:]
    val = media([a * b for a, b in zip(pp, qq)])
    if limite_liquidez is not None and val < limite_liquidez:
        av.append("liquidez_baixa")
    return envelope(MOTOR, datas[-1], "média de preço × quantidade na janela", "R$/dia", len(pp), val, av,
                    {"janela": janela, "limite_liquidez": limite_liquidez})


def fii_metricas(preco: float, vp_cota: float, proventos_mensais: list[float], data_referencia: Any,
                 vacancia_pct: float | None = None) -> dict:
    if preco <= 0 or vp_cota <= 0:
        raise DadoInsuficiente("preço e valor patrimonial por cota devem ser positivos")
    av: list[str] = []
    if len(proventos_mensais) != 12:
        av.append("proventos_incompletos")
    soma = math.fsum(proventos_mensais)
    val = {"p_vp": preco / vp_cota, "dividend_yield_12m_pct": soma / preco * 100.0,
           "proventos_somados": soma, "vacancia_pct": vacancia_pct}
    if len(proventos_mensais) != 12:
        val["dividend_yield_12m_pct"] = None
    return envelope(MOTOR, data_referencia, "P/VP = preço ÷ VP por cota; DY 12m = soma dos proventos ÷ preço",
                    "misto", len(proventos_mensais), val, av)


def indicadores_balanco(receita: float, lucro_liquido: float, ebitda: float, divida_bruta: float, caixa: float,
                        patrimonio_liquido: float, data_referencia: Any) -> dict:
    """Indicadores de empresa não financeira. Bancos usam outros indicadores (Basileia, inadimplência)."""
    if receita <= 0:
        raise DadoInsuficiente("receita deve ser positiva")
    av = ["empresa_nao_financeira"]
    divida_liq = divida_bruta - caixa
    val = {"margem_liquida_pct": lucro_liquido / receita * 100.0,
           "margem_ebitda_pct": ebitda / receita * 100.0,
           "divida_liquida": divida_liq,
           "divida_liquida_ebitda": None,
           "roe_pct": None}
    if ebitda > 0:
        val["divida_liquida_ebitda"] = divida_liq / ebitda
    else:
        av.append("ebitda_nao_positivo")
    if patrimonio_liquido > 0:
        val["roe_pct"] = lucro_liquido / patrimonio_liquido * 100.0
    else:
        av.append("patrimonio_liquido_nao_positivo")
    return envelope(MOTOR, data_referencia, "indicadores simples de balanço (período único, sem média de PL)",
                    "misto", 1, val, av)
