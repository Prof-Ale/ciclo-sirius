"""Auditoria determinística de consistência da ficha e de coerência da cotação do usuário.

Não substitui o auditor adversarial (skill ciclo-auditor): este motor só pega o que dá para verificar por regra.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from .common import envelope, parse_data
from .source_validator import ordem_selo, selo as derivar_selo

MOTOR = "audit_engine"
FRASES_PROIBIDAS = ["retorno garantido", "lucro garantido", "ganho garantido", "sem risco", "não tem como perder",
                    "nao tem como perder", "compre agora", "venda agora", "ordem de compra", "ordem de venda",
                    "tamanho da posição", "tamanho de posição", "comprar hoje", "compra garantida",
                    "ponto de entrada", "stop intradiário", "stop intradiario", "day trade", "day-trade",
                    "percentual do patrimônio", "percentual do patrimonio", "alavancagem recomendada"]
HORIZONTES_PROIBIDOS = ("intradiário", "intradiario", "day trade", "day-trade", "curtíssimo prazo", "curtissimo prazo",
                        "hoje")
ATAQUES_OBRIGATORIOS = tuple(f"A{i}" for i in range(1, 11))
METRICAS_PROIBIDAS_POR_CLASSE: dict[str, tuple[str, ...]] = {
    "banco": ("dívida líquida/ebitda", "divida liquida/ebitda", "dívida/ebitda", "divida/ebitda", "ev/ebitda", "margem ebitda"),
    "seguradora": ("dívida líquida/ebitda", "divida liquida/ebitda", "dívida/ebitda", "divida/ebitda", "ev/ebitda", "margem ebitda"),
    "fii": ("dívida líquida/ebitda", "divida liquida/ebitda", "dívida/ebitda", "divida/ebitda", "ev/ebitda", "margem ebitda", "lucro por ação", "lucro por acao"),
    "etf": ("dívida líquida/ebitda", "divida liquida/ebitda", "vacância física", "vacancia fisica"),
    "bdr": ("vacância física", "vacancia fisica"),
}
CONF_ORDEM = {"baixa": 0, "media": 1, "alta": 2}


def _i(codigo: str, gravidade: str, msg: str) -> dict:
    return {"codigo": codigo, "gravidade": gravidade, "mensagem": msg}


def auditar_ficha(ficha: dict, data_referencia: Any = None, evidencias: list[dict] | None = None,
                  max_defasagem_dias: int = 3) -> dict:
    ref = parse_data(data_referencia or ficha.get("data_analise"))
    achados: list[dict] = []
    estado = ficha.get("estado")
    conclusivo = estado == "CONCLUSIVO"
    parecer = (ficha.get("parecer_auditor") or {}).get("parecer", "AUSENTE")
    afirm = ficha.get("afirmacoes") or []
    if conclusivo:
        if parecer not in ("APROVADO", "APROVADO_COM_RESSALVAS"):
            achados.append(_i("F01", "erro", f"CONCLUSIVO exige parecer APROVADO ou COM RESSALVAS; há {parecer}"))
        if ficha.get("lacunas"):
            achados.append(_i("F02", "erro", "CONCLUSIVO não admite lacunas declaradas"))
        if not (ficha.get("preco_referencia") or {}).get("horario"):
            achados.append(_i("F03", "erro", "CONCLUSIVO exige preço de referência com horário"))
    for a in afirm:
        aid = a.get("id", "?")
        if a.get("tipo") == "essencial":
            if a.get("rotulo") == "hipotese":
                achados.append(_i("F04", "erro", f"{aid}: afirmação essencial não pode ser hipótese"))
            if conclusivo:
                if a.get("selo") not in ("alta", "media"):
                    achados.append(_i("F05", "erro", f"{aid}: essencial com selo {a.get('selo')} em relatório CONCLUSIVO"))
                if a.get("calculo_verificado") is not True:
                    achados.append(_i("F06", "erro", f"{aid}: essencial sem cálculo verificado por motor"))
        notas = a.get("notas")
        if notas and a.get("selo") in ("alta", "media", "baixa"):
            d = derivar_selo(notas, a.get("tipo", "contexto") if a.get("tipo") in ("essencial", "sustentacao") else "contexto")
            if ordem_selo(a["selo"]) > ordem_selo(d["selo"]):
                achados.append(_i("F07", "erro", f"{aid}: selo declarado {a['selo']} acima do derivado das notas ({d['selo']})"))
            if a.get("tipo") in ("essencial", "sustentacao") and not d["suficiente"] and conclusivo:
                achados.append(_i("F08", "erro", f"{aid}: evidência insuficiente ({', '.join(d['motivos'])}) em relatório CONCLUSIVO"))
        if evidencias is not None:
            ids = {e.get("id") for e in evidencias}
            faltam = [f for f in a.get("fontes", []) if f not in ids]
            if faltam:
                achados.append(_i("F09", "erro", f"{aid}: cita fonte(s) sem registro de evidência: {', '.join(faltam)}"))
    ess = [a for a in afirm if a.get("tipo") == "essencial" and a.get("selo") in CONF_ORDEM]
    if ess and ficha.get("confianca") in CONF_ORDEM:
        minimo = min(CONF_ORDEM[a["selo"]] for a in ess)
        if CONF_ORDEM[ficha["confianca"]] > minimo:
            achados.append(_i("F10", "erro", "confiança geral acima do menor selo entre as afirmações essenciais"))
    pr = ficha.get("preco_referencia") or {}
    if pr.get("data"):
        defas = (ref - parse_data(pr["data"])).days
        if defas < 0:
            achados.append(_i("F11", "erro", "preço de referência com data posterior à data da análise"))
        elif defas > max_defasagem_dias:
            achados.append(_i("F12", "erro" if conclusivo else "aviso",
                              f"cotação desatualizada: {defas} dias antes da análise (limite {max_defasagem_dias})"))
    if pr.get("fornecido_pelo_usuario") and not pr.get("horario"):
        achados.append(_i("F13", "aviso", "preço do usuário sem horário: leitura rebaixada"))
    rastro = ficha.get("rastro") or {}
    if rastro.get("buscas_usadas", 0) > rastro.get("orcamento_buscas", 10**9):
        achados.append(_i("F14", "erro", "buscas usadas acima do orçamento declarado"))
    for p in ficha.get("previsoes") or []:
        if parse_data(p["data_verificacao"]) <= ref:
            achados.append(_i("F15", "erro", f"{p.get('id', '?')}: data de verificação não é posterior à análise"))
    if ficha.get("proxima_revisao") and parse_data(ficha["proxima_revisao"]) < ref:
        achados.append(_i("F16", "aviso", "próxima revisão anterior à data da análise"))
    texto = " ".join([(ficha.get("tese") or {}).get("texto", ""), ficha.get("invalidacao", "")] +
                     [a.get("texto", "") for a in afirm]).lower()
    for frase in FRASES_PROIBIDAS:
        if frase in texto:
            achados.append(_i("F17", "erro", f"linguagem proibida (promessa ou ordem): '{frase}'"))
    if estado == "INSUFICIENTE" and parecer == "APROVADO" and not ficha.get("lacunas"):
        achados.append(_i("F18", "aviso", "estado INSUFICIENTE sem lacunas declaradas"))
    horizonte = ((ficha.get("tese") or {}).get("horizonte") or "").strip().lower()
    if any(h in horizonte for h in HORIZONTES_PROIBIDOS):
        achados.append(_i("F19", "erro", f"horizonte intradiário/day trade proibido: '{horizonte}'"))
    pa_obj = ficha.get("parecer_auditor") or {}
    if "ataques" in pa_obj:
        ataques = pa_obj.get("ataques") or {}
        faltantes = [a for a in ATAQUES_OBRIGATORIOS if a not in ataques]
        a1 = ataques.get("A1") or {}
        if faltantes:
            achados.append(_i("F20", "erro", f"auditoria incompleta: faltam ataques {', '.join(faltantes)}"))
        elif a1.get("resultado") not in ("PASSOU", "FALHOU") or int(a1.get("buscas_realizadas", 0)) < 1:
            achados.append(_i("F20", "erro", "auditoria incompleta: A1 exige resultado PASSOU/FALHOU e >= 1 busca real"))
    tipo_ativo = ((ficha.get("ativo") or {}).get("tipo") or "").strip().lower()
    if tipo_ativo in METRICAS_PROIBIDAS_POR_CLASSE:
        for metrica in METRICAS_PROIBIDAS_POR_CLASSE[tipo_ativo]:
            if metrica in texto:
                achados.append(_i("F21", "erro", f"métrica proibida para a classe '{tipo_ativo}': '{metrica}'"))
    erros = [x for x in achados if x["gravidade"] == "erro"]
    return envelope(MOTOR, ref, "regras determinísticas de consistência da ficha", "achados", len(achados),
                    {"consistente": not erros, "erros": len(erros), "achados": achados}, [])


def validar_bundle_especialista(classe_ativo: str, fundamental: dict[str, Any] | None = None) -> dict[str, Any]:
    """Aplica a regra F21 sobre indicadores calculados no bundle do pipeline conforme a classe do especialista."""
    classe = (classe_ativo or "").strip().lower()
    achados: list[dict] = []
    if classe in ("banco", "seguradora", "fii") and isinstance(fundamental, dict):
        alav = (fundamental.get("alavancagem") or {}).get("valor") or {}
        if alav.get("divida_liquida_ebitda") is not None:
            achados.append(_i(
                "F21",
                "erro",
                f"métrica proibida para a classe '{classe}': 'dívida líquida/ebitda' calculada no bundle (descartar e usar métricas próprias da classe)",
            ))
    return {"classe": classe, "consistente": not achados, "achados": achados}


def auditar_cotacao(cot: dict, data_referencia: Any = None, preco_publico: float | None = None,
                    fonte_publica: str | None = None, tolerancia_pct: float = 1.0,
                    max_defasagem_dias: int = 3) -> dict:
    ref = parse_data(data_referencia or cot["data"])
    p = cot["preco"]
    achados: list[dict] = []
    if cot.get("minima") and cot.get("maxima"):
        if cot["minima"] > cot["maxima"]:
            achados.append(_i("Q01", "erro", "mínima maior que a máxima"))
        elif not cot["minima"] <= p <= cot["maxima"]:
            achados.append(_i("Q02", "erro", "preço fora do intervalo mínima–máxima do dia"))
        if cot.get("abertura") and not cot["minima"] <= cot["abertura"] <= cot["maxima"]:
            achados.append(_i("Q03", "erro", "abertura fora do intervalo mínima–máxima"))
    if cot.get("fechamento_anterior") and cot.get("variacao_dia_pct") is not None:
        esperado = (p / cot["fechamento_anterior"] - 1) * 100
        if abs(esperado - cot["variacao_dia_pct"]) > 0.15:
            achados.append(_i("Q04", "erro", f"variação informada {cot['variacao_dia_pct']:.2f}% não bate com "
                                             f"preço e fechamento anterior ({esperado:.2f}%)"))
    if round(p * 100) / 100 != round(p, 10) and p >= 1:
        achados.append(_i("Q05", "aviso", "preço não é múltiplo de R$ 0,01 (tick usual da B3 acima de R$ 1)"))
    defas = (ref - parse_data(cot["data"])).days
    if defas < 0:
        achados.append(_i("Q06", "erro", "cotação datada depois da data de referência"))
    elif defas > max_defasagem_dias:
        achados.append(_i("Q07", "erro", f"cotação desatualizada: {defas} dias"))
    elif defas > 0:
        achados.append(_i("Q08", "aviso", f"cotação de {defas} dia(s) antes da referência"))
    confianca = "normal" if cot.get("horario") else "rebaixada"
    if not cot.get("horario"):
        achados.append(_i("Q09", "aviso", "sem horário: confiança da leitura rebaixada"))
    conf: dict[str, Any]
    if any(a["codigo"] in ("Q01", "Q02", "Q03", "Q04", "Q06") for a in achados):
        conf = {"status": "incoerente"}
    elif preco_publico is not None:
        dif = (p / preco_publico - 1) * 100
        if abs(dif) > tolerancia_pct:
            conf = {"status": "divergente", "fonte_publica": fonte_publica or "não informada",
                    "preco_publico": preco_publico, "diferenca_pct": dif}
            achados.append(_i("Q10", "aviso", f"divergência de {dif:.2f}% contra a fonte pública"))
        else:
            conf = {"status": "ok", "fonte_publica": fonte_publica or "não informada",
                    "preco_publico": preco_publico, "diferenca_pct": dif}
    else:
        conf = {"status": "sem_conferencia"}
    return envelope(MOTOR, ref, "coerência interna da cotação e conferência contra fonte pública", "achados",
                    len(achados), {"conferencia": conf, "confianca_leitura": confianca, "achados": achados}, [])
