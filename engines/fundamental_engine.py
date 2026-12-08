"""Motor determinístico fundamentalista (contrato schemas/resultado_motor.schema.json + leitura_simples).

Calcula margens (bruta, EBIT/operacional, líquida), dívida líquida e alavancagem (Dívida Líquida/PL e
Dívida Líquida/EBITDA), ROE e P/VP a partir de contas padronizadas (ex.: CVM DFP/ITR), tratando
denominadores negativos ou nulos sem jamais inventar número nem recomendar compra ou venda.
"""
from __future__ import annotations

from typing import Any

from .common import DadoInsuficiente, envelope

MOTOR = "fundamental_engine"


def _fmt_bi(valor: float) -> str:
    abs_v = abs(valor)
    sinal = "-" if valor < 0 else ""
    if abs_v >= 1_000_000_000:
        return f"{sinal}R$ {abs_v / 1_000_000_000:.2f} bi"
    if abs_v >= 1_000_000:
        return f"{sinal}R$ {abs_v / 1_000_000:.1f} mi"
    return f"{sinal}R$ {abs_v:,.2f}"


def margens(
    receita_liquida: float | None,
    lucro_bruto: float | None,
    ebit: float | None,
    lucro_liquido: float | None,
    data_referencia: Any,
) -> dict[str, Any]:
    """Calcula Margem Bruta (%), Margem EBIT/Operacional (%) e Margem Líquida (%)."""
    if receita_liquida is None or receita_liquida <= 0:
        raise DadoInsuficiente("receita_liquida deve ser positiva para calcular margens")

    av: list[str] = []
    mb = (lucro_bruto / receita_liquida * 100.0) if lucro_bruto is not None else None
    me = (ebit / receita_liquida * 100.0) if ebit is not None else None
    ml = (lucro_liquido / receita_liquida * 100.0) if lucro_liquido is not None else None

    if mb is None:
        av.append("lucro_bruto_ausente")
    if me is None:
        av.append("ebit_ausente")
    if ml is None:
        av.append("lucro_liquido_ausente")
    elif ml < 0:
        av.append("prejuizo_liquido")

    partes: list[str] = []
    if mb is not None:
        partes.append(f"de cada R$ 100 vendidos, sobraram R$ {mb:.2f} após o custo dos produtos (margem bruta de {mb:.1f}%)")
    if me is not None:
        partes.append(f"R$ {me:.2f} no resultado operacional/EBIT ({me:.1f}%)")
    if ml is not None:
        if ml >= 0:
            partes.append(f"e R$ {ml:.2f} de lucro líquido final ({ml:.1f}%)")
        else:
            partes.append(f"mas a linha final fechou em prejuízo líquido de {abs(ml):.1f}% sobre a receita")
    leitura = (
        "Na leitura das margens: " + "; ".join(partes) + "."
        if partes else "Receita positiva informada, mas faltam linhas de lucro para compor as margens."
    )

    return envelope(
        MOTOR,
        data_referencia,
        "margem bruta = lucro bruto ÷ receita; margem EBIT = EBIT ÷ receita; margem líquida = lucro líquido ÷ receita",
        "%",
        1,
        {
            "margem_bruta_pct": mb,
            "margem_ebit_pct": me,
            "margem_liquida_pct": ml,
        },
        av,
        leitura_simples=leitura,
    )


def alavancagem(
    divida_bruta: float,
    caixa_equivalentes: float,
    patrimonio_liquido: float | None,
    data_referencia: Any,
    *,
    ebitda: float | None = None,
    tipo_doc: str | None = None,
    exercicio: str | None = None,
) -> dict[str, Any]:
    """Calcula Dívida Líquida, Dívida Líquida/PL e Dívida Líquida/EBITDA (quando EBITDA disponível)."""
    if divida_bruta < 0 or caixa_equivalentes < 0:
        raise DadoInsuficiente("divida_bruta e caixa_equivalentes não podem ser negativos")

    div_liq = divida_bruta - caixa_equivalentes
    av: list[str] = []
    dl_pl: float | None = None
    dl_ebitda: float | None = None

    if patrimonio_liquido is not None and patrimonio_liquido > 0:
        dl_pl = div_liq / patrimonio_liquido
    else:
        av.append("patrimonio_liquido_nao_positivo")

    doc_norm = (tipo_doc or "").strip().upper()
    if doc_norm == "ITR":
        av.append("ebitda_acumulado_parcial_itr")

    if ebitda is not None:
        if ebitda > 0:
            dl_ebitda = div_liq / ebitda
        else:
            av.append("ebitda_nao_positivo")
    else:
        av.append("ebitda_nao_informado")

    if doc_norm == "ITR":
        rotulo_periodo = f"EBITDA acumulado parcial do ano (ITR {exercicio or data_referencia}, não anualizado/LTM)"
    elif doc_norm == "DFP":
        rotulo_periodo = f"EBITDA anual do exercício (DFP {exercicio or data_referencia})"
    else:
        rotulo_periodo = f"EBITDA do período informado ({exercicio or data_referencia})"

    if div_liq <= 0:
        leitura = (
            f"A empresa tem mais caixa ({_fmt_bi(caixa_equivalentes)}) do que dívida ({_fmt_bi(divida_bruta)}), "
            f"resultando em caixa líquido de {_fmt_bi(abs(div_liq))}."
        )
    else:
        pedacos = [f"A dívida líquida (dívida menos caixa) é de {_fmt_bi(div_liq)}"]
        if dl_pl is not None:
            pedacos.append(f"equivalente a {dl_pl * 100:.1f}% do patrimônio líquido")
        if dl_ebitda is not None:
            pedacos.append(f"e a {dl_ebitda:.2f}x o {rotulo_periodo}")
        elif ebitda is not None and ebitda <= 0:
            pedacos.append("mas o EBITDA não positivo impede calcular o múltiplo Dívida Líquida/EBITDA")
        leitura = ", ".join(pedacos) + "."

    params: dict[str, Any] = {}
    if doc_norm:
        params["tipo_doc"] = doc_norm
    if exercicio:
        params["exercicio"] = exercicio

    return envelope(
        MOTOR,
        data_referencia,
        "dívida líquida = dívida bruta − caixa; alavancagem sobre patrimônio líquido e EBITDA (quando positivo)",
        "misto",
        1,
        {
            "divida_bruta": divida_bruta,
            "caixa_equivalentes": caixa_equivalentes,
            "divida_liquida": div_liq,
            "divida_liquida_pl": dl_pl,
            "divida_liquida_ebitda": dl_ebitda,
        },
        av,
        params or None,
        leitura_simples=leitura,
    )


def roe(
    lucro_liquido: float | None,
    patrimonio_liquido: float | None,
    data_referencia: Any,
) -> dict[str, Any]:
    """Calcula ROE (Retorno sobre Patrimônio Líquido = lucro líquido ÷ patrimônio líquido × 100)."""
    if lucro_liquido is None:
        raise DadoInsuficiente("lucro_liquido ausente para calcular ROE")
    av: list[str] = []
    val: float | None = None
    if patrimonio_liquido is None or patrimonio_liquido <= 0:
        av.append("patrimonio_liquido_nao_positivo")
        leitura = "Não é possível calcular o ROE porque o patrimônio líquido informado é zero ou negativo."
    else:
        val = lucro_liquido / patrimonio_liquido * 100.0
        if val < 0:
            av.append("prejuizo_liquido")
            leitura = (
                f"ROE negativo de {val:.1f}%: no período analisado, o prejuízo consumiu parte do capital próprio "
                f"dos acionistas (não houve retorno positivo sobre o patrimônio líquido)."
            )
        else:
            leitura = (
                f"ROE de {val:.1f}%: para cada R$ 100 de patrimônio próprio dos acionistas, a empresa gerou "
                f"R$ {val:.2f} de lucro líquido no período do demonstrativo."
            )

    return envelope(
        MOTOR,
        data_referencia,
        "ROE = lucro líquido ÷ patrimônio líquido × 100 (período do demonstrativo, sem média de PL)",
        "%",
        1,
        val,
        av,
        leitura_simples=leitura,
    )


def p_vp(
    cotacao: float,
    data_referencia: Any,
    *,
    vpa: float | None = None,
    patrimonio_liquido: float | None = None,
    numero_acoes: float | None = None,
) -> dict[str, Any]:
    """Calcula P/VP (Preço sobre Valor Patrimonial por Ação)."""
    if cotacao is None or cotacao <= 0:
        raise DadoInsuficiente("cotacao deve ser positiva para calcular P/VP")

    av: list[str] = []
    vpa_calc = vpa
    if vpa_calc is None and patrimonio_liquido is not None and numero_acoes is not None:
        if numero_acoes <= 0:
            raise DadoInsuficiente("numero_acoes deve ser positivo")
        vpa_calc = patrimonio_liquido / numero_acoes

    if vpa_calc is None:
        raise DadoInsuficiente("informe vpa ou (patrimonio_liquido e numero_acoes) para calcular P/VP")

    val: float | None = None
    if vpa_calc <= 0:
        av.append("vpa_nao_positivo")
        leitura = "Não é possível calcular o P/VP porque o valor patrimonial por ação (VPA) é zero ou negativo."
    else:
        val = cotacao / vpa_calc
        if val < 0.95:
            pos = f"com desconto frente ao valor contábil (paga-se R$ {val:.2f} por cada R$ 1,00 de patrimônio líquido; desconto pode refletir risco ou oportunidade)"
        elif val <= 1.05:
            pos = f"próximo ao valor contábil (paga-se cerca de R$ {val:.2f} por cada R$ 1,00 de patrimônio líquido)"
        else:
            pos = f"acima do valor contábil (paga-se R$ {val:.2f} por cada R$ 1,00 de patrimônio líquido, embutindo expectativa de retorno futuro)"
        leitura = f"P/VP de {val:.2f}x (cotação R$ {cotacao:.2f} vs. VPA R$ {vpa_calc:.2f}): a ação negocia {pos}."

    return envelope(
        MOTOR,
        data_referencia,
        "P/VP = cotação ÷ valor patrimonial por ação (VPA)",
        "x",
        1,
        {"p_vp": val, "vpa": vpa_calc, "cotacao": cotacao},
        av,
        leitura_simples=leitura,
    )


def analisar_fundamentos(
    contas: dict[str, Any],
    data_referencia: Any,
    *,
    cotacao: float | None = None,
    numero_acoes: float | None = None,
    vpa: float | None = None,
    tipo_doc: str | None = None,
    exercicio: str | None = None,
) -> dict[str, Any]:
    """Executa o conjunto completo de indicadores fundamentalistas sobre o dicionário de contas."""
    out: dict[str, Any] = {}

    # 1. Margens
    try:
        out["margens"] = margens(
            contas.get("receita_liquida"),
            contas.get("lucro_bruto"),
            contas.get("ebit"),
            contas.get("lucro_liquido"),
            data_referencia,
        )
    except DadoInsuficiente as ex:
        out["margens"] = {"erro": str(ex), "tipo": type(ex).__name__}

    # 2. Alavancagem
    try:
        out["alavancagem"] = alavancagem(
            float(contas.get("divida_bruta") or 0.0),
            float(contas.get("caixa_equivalentes") or 0.0),
            contas.get("patrimonio_liquido"),
            data_referencia,
            ebitda=contas.get("ebitda"),
            tipo_doc=tipo_doc,
            exercicio=exercicio,
        )
    except DadoInsuficiente as ex:
        out["alavancagem"] = {"erro": str(ex), "tipo": type(ex).__name__}

    # 3. ROE
    try:
        out["roe"] = roe(
            contas.get("lucro_liquido"),
            contas.get("patrimonio_liquido"),
            data_referencia,
        )
    except DadoInsuficiente as ex:
        out["roe"] = {"erro": str(ex), "tipo": type(ex).__name__}

    # 4. P/VP (somente quando cotação e VPA ou nº de ações estiverem disponíveis)
    if cotacao is not None and (vpa is not None or (numero_acoes is not None and contas.get("patrimonio_liquido") is not None)):
        try:
            out["p_vp"] = p_vp(
                cotacao,
                data_referencia,
                vpa=vpa,
                patrimonio_liquido=contas.get("patrimonio_liquido"),
                numero_acoes=numero_acoes,
            )
        except DadoInsuficiente as ex:
            out["p_vp"] = {"erro": str(ex), "tipo": type(ex).__name__}

    return out
