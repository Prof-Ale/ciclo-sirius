"""Interface de linha de comando: `python3 -m engines <comando> ...`. Entrada e saída em JSON.

Códigos de saída: 0 ok · 2 erro de domínio (dado insuficiente, lookahead, ficha inválida...) · 64 uso incorreto.
A saída de erro é sempre um JSON {"erro": "...", "tipo": "..."} no stdout, para o agente ler.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import (audit_engine, causal_engine, fundamental_engine, memory_engine, quant_engine, report_engine,
               scenario_engine, source_validator)
from .common import CicloErro, VERSAO, VERSAO_MOTORES, json_seguro, ler_serie_arquivo, obter_versao_produto, parse_data

_ROOT = Path(__file__).resolve().parent.parent
ESPECIALISTAS_CATALOGO: dict[str, tuple[str, str, str]] = {
    "bancos-seguradoras": ("Bancos e Seguradoras", "bancos-seguradoras.md", "banco"),
    "varejo-consumo": ("Varejo e Consumo", "varejo-consumo.md", "varejo"),
    "commodities-estatais": ("Commodities e Estatais", "commodities-estatais.md", "commodity"),
    "fiis": ("Fundos Imobiliários (FIIs)", "fiis.md", "fii"),
    "etfs-bdrs": ("ETFs e BDRs", "etfs-bdrs.md", "etf"),
}
_BANCOS_TK = {"ITUB4", "ITUB3", "BBDC4", "BBDC3", "BBAS3", "SANB11", "BPAC11", "BBSE3", "CXSE3"}
_VAREJO_TK = {"MGLU3", "LREN3", "RADL3", "BHIA3", "ASAI3", "AMER3", "PETZ3", "SOMA3"}
_COMMODITIES_TK = {"PETR4", "PETR3", "VALE3", "SUZB3", "GGBR4", "CSNA3", "USIM5", "PRIO3", "CMIG4", "ELET3", "CPLE6"}
_FIIS_CONHECIDOS = {
    "HGLG11", "XPML11", "KNRI11", "MXRF11", "VISC11", "BTLG11", "XPLG11", "BCFF11",
    "IRDM11", "CPTS11", "HGRU11", "KNCR11", "VILG11", "MALL11", "RBRR11", "TGAR11",
    "DEVA11", "HCTR11", "RECR11", "JSRE11",
}
_ETFS_11 = {
    "BOVA11", "IVBB11", "SMAL11", "HASH11", "XFIX11", "BOVV11", "DIVO11",
    "FIND11", "GOLD11", "IFIX11", "NASD11", "QBTC11", "SPXI11", "UTEC11",
}


def carregar_especialista(ticker: str | None, escolha: str = "auto") -> dict[str, Any]:
    """Resolve e carrega o guia especialista setorial em skills/ciclo-core/references/especialistas/ com SHA-256."""
    tk = (ticker or "").strip().upper().removesuffix(".SA")
    slug = escolha.strip().lower() if escolha else "auto"
    if slug == "auto":
        if tk in _ETFS_11 or tk.endswith(("34", "35", "39")):
            slug = "etfs-bdrs"
        elif tk in _BANCOS_TK:
            slug = "bancos-seguradoras"
        elif tk in _VAREJO_TK:
            slug = "varejo-consumo"
        elif tk in _COMMODITIES_TK:
            slug = "commodities-estatais"
        elif tk in _FIIS_CONHECIDOS:
            slug = "fiis"
        else:
            slug = "especialista-nao-identificado"
    if slug == "especialista-nao-identificado":
        return {
            "slug": "especialista-nao-identificado",
            "titulo": "Especialista não identificado (modo neutro — escolha manualmente)",
            "classe_auditoria": "neutro",
            "arquivo": "",
            "sha256": None,
            "metricas_obrigatorias": [],
            "metricas_proibidas": [],
            "aviso": (
                "Ativo não mapeado automaticamente; selecione o especialista setorial manualmente "
                "ou prossiga em modo neutro sem viés setorial."
            ),
        }
    if slug not in ESPECIALISTAS_CATALOGO:
        raise CicloErro(f"especialista inválido: {escolha!r} (use auto ou {sorted(ESPECIALISTAS_CATALOGO)})")

    titulo, arquivo, classe = ESPECIALISTAS_CATALOGO[slug]
    caminho = _ROOT / "skills/ciclo-core/references/especialistas" / arquivo
    texto = caminho.read_text(encoding="utf-8") if caminho.is_file() else ""
    digest = hashlib.sha256(texto.encode("utf-8")).hexdigest() if texto else None

    obrigatorias: list[str] = []
    if "## Métricas obrigatórias" in texto:
        bloco = texto.split("## Métricas obrigatórias", 1)[1].split("\n## ", 1)[0]
        obrigatorias = [re.sub(r"^-\s*\*\*|\*\*:.*$", "", l.strip()).strip("- ") for l in bloco.splitlines() if l.strip().startswith("-")]
    proibidas = list(audit_engine.METRICAS_PROIBIDAS_POR_CLASSE.get(classe, ()))

    return {
        "slug": slug,
        "titulo": titulo,
        "classe_auditoria": classe,
        "arquivo": f"skills/ciclo-core/references/especialistas/{arquivo}",
        "sha256": digest,
        "metricas_obrigatorias": obrigatorias,
        "metricas_proibidas": proibidas,
    }


def _json(caminho: str) -> Any:
    with open(caminho, encoding="utf-8-sig") as f:
        return json.load(f)


def _out(o: Any) -> None:
    print(json.dumps(json_seguro(o), ensure_ascii=False, indent=2))


def _verificar_atualizacao_segura() -> dict[str, Any]:
    from .connectors import atualizacao

    return atualizacao.verificar_atualizacao()


def _coletar_macro_bcb(fetch_bcb=None, agora: datetime | None = None) -> tuple[dict[str, Any], list[dict], list[dict]]:
    from .connectors import bcb_sgs

    series_cfg = (("selic", 432, 3), ("ipca", 433, 3), ("dolar", 1, 3))
    macro: dict[str, Any] = {}
    evidencias: list[dict] = []
    erros: list[dict] = []
    kw: dict[str, Any] = {"fetch": fetch_bcb or bcb_sgs.fetch_http}
    if agora is not None:
        kw["agora"] = agora
    for nome, cod, n in series_cfg:
        try:
            res = bcb_sgs.ultimos(cod, n, **kw)
            macro[nome] = {
                "codigo": cod,
                "unidade": res["unidade"],
                "ultimo": res["observacoes"][-1],
                "observacoes": res["observacoes"],
                "avisos": res["avisos"],
            }
            evidencias.append(res["evidencia"])
        except Exception as ex:
            erros.append({"fonte": f"bcb_sgs:{cod}", "erro": str(ex)})
    return macro, evidencias, erros


def _calcular_quant_ativo(serie_ativo: list[dict], serie_ibov: list[dict] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    metricas = [
        ("retorno", lambda: quant_engine.retorno(serie_ativo)),
        ("volatilidade_anualizada", lambda: quant_engine.volatilidade_anualizada(serie_ativo)),
        ("drawdown_maximo", lambda: quant_engine.drawdown_maximo(serie_ativo)),
        ("sma_21", lambda: quant_engine.sma(serie_ativo, 21)),
        ("sma_50", lambda: quant_engine.sma(serie_ativo, 50)),
        ("sma_200", lambda: quant_engine.sma(serie_ativo, 200)),
        ("rsi_14", lambda: quant_engine.rsi(serie_ativo, 14)),
        ("macd", lambda: quant_engine.macd(serie_ativo)),
    ]
    if serie_ibov:
        metricas.append(("beta", lambda: quant_engine.beta(serie_ativo, serie_ibov)))
    for nome, fn in metricas:
        try:
            out[nome] = fn()
        except CicloErro as ex:
            out[nome] = {"erro": str(ex), "tipo": type(ex).__name__}
    return out


def executar_pipeline(
    *,
    modo: str,
    ativo: str | None = None,
    pregoes: int = 252,
    janela_horas: float = 24.0,
    corte: str | None = None,
    feeds: list[dict[str, str]] | None = None,
    saida: str | None = None,
    incluir_cvm: bool = False,
    especialista: str = "auto",
    fetch_b3=None,
    fetch_bcb=None,
    fetch_noticias=None,
    fetch_cvm=None,
    agora: datetime | None = None,
) -> dict[str, Any]:
    """Orquestra conectores, quant_engine, fundamental_engine (CVM) e source_validator em bundle JSON auditável."""
    from .connectors import b3_cotacoes, cvm_dados, noticias_feed

    if modo == "completo" and not (ativo and ativo.strip()):
        raise CicloErro("--ativo é obrigatório no modo completo")

    cap = agora or datetime.now(timezone.utc).replace(microsecond=0)
    ref_iso = corte or cap.isoformat()
    erros_etapas: list[dict[str, str]] = []
    evidencias_brutas: list[dict[str, Any]] = []

    # 1. Macro BCB (Selic, IPCA, Dólar)
    macro, evs_bcb, erros_bcb = _coletar_macro_bcb(fetch_bcb=fetch_bcb, agora=cap)
    evidencias_brutas.extend(evs_bcb)
    erros_etapas.extend(erros_bcb)

    # 2. B3 (^BVSP sempre; ativo no modo completo)
    kw_b3: dict[str, Any] = {"agora": cap}
    if fetch_b3 is not None:
        kw_b3["fetch"] = fetch_b3

    benchmark_res: dict[str, Any] | None = None
    try:
        pregoes_bench = pregoes if modo == "completo" else min(pregoes, 30)
        benchmark_res = b3_cotacoes.serie_historica("^BVSP", pregoes_bench, **kw_b3)
        evidencias_brutas.append(benchmark_res["evidencia"])
    except Exception as ex:
        erros_etapas.append({"fonte": "b3_cotacoes:^BVSP", "erro": str(ex)})

    ativo_res: dict[str, Any] | None = None
    quant_res: dict[str, Any] | None = None
    cvm_res: dict[str, Any] | None = None
    fundamental_res: dict[str, Any] | None = None
    if modo == "completo" and ativo:
        ativo_res = b3_cotacoes.serie_historica(ativo, pregoes, **kw_b3)
        evidencias_brutas.append(ativo_res["evidencia"])
        quant_res = _calcular_quant_ativo(
            ativo_res["serie"],
            benchmark_res["serie"] if benchmark_res else None,
        )
        if incluir_cvm:
            try:
                kw_cvm: dict[str, Any] = {"agora": cap}
                if fetch_cvm is not None:
                    kw_cvm["fetch"] = fetch_cvm
                cvm_res = cvm_dados.extrair_empresa_cvm(ativo, **kw_cvm)
                evidencias_brutas.append(cvm_res["evidencia"])
                fundamental_res = fundamental_engine.analisar_fundamentos(
                    cvm_res["contas_reais"],
                    cvm_res["data_referencia"],
                    cotacao=ativo_res["ultima_cotacao"]["preco"],
                    tipo_doc=cvm_res["tipo_doc"],
                    exercicio=cvm_res["exercicio"],
                )
            except Exception as ex:
                erros_etapas.append({"fonte": f"cvm_dados:{ativo}", "erro": str(ex)})

    # 3. Notícias RSS/Atom com trava temporal
    kw_nt: dict[str, Any] = {
        "feeds": feeds,
        "janela_horas": janela_horas,
        "corte": corte,
        "ticker": ativo if modo == "completo" else None,
        "agora": cap,
    }
    if fetch_noticias is not None:
        kw_nt["fetch"] = fetch_noticias
    noticias_res = noticias_feed.coletar_noticias(**kw_nt)

    # 4. Consolidação de evidências com IDs únicos S1..Sn + source_validator
    evidencias_noticias = [dict(e) for e in noticias_res["evidencias"]]
    validacao_noticias = source_validator.validar_fontes(
        evidencias_noticias, ref_iso, "noticia", janela_horas=janela_horas
    )

    evidencias_todas: list[dict[str, Any]] = []
    for idx, ev in enumerate(evidencias_brutas + evidencias_noticias, start=1):
        copia = dict(ev)
        copia["id"] = f"S{idx}"
        evidencias_todas.append(copia)
    validacao_geral = source_validator.validar_fontes(evidencias_todas, cap.date().isoformat(), "noticia")

    versao_prod = obter_versao_produto()
    bundle: dict[str, Any] = {
        "pipeline": f"ciclo_sirius_{versao_prod}",
        "versao_produto": versao_prod,
        "versao_motores": VERSAO_MOTORES,
        "modo": modo,
        "capturado_em": cap.isoformat(),
        "janela_horas_noticias": janela_horas,
        "atualizacao": _verificar_atualizacao_segura(),
        "macro_bcb": macro,
        "benchmark_ibov": {
            "ticker": benchmark_res["ticker"],
            "ultima_cotacao": benchmark_res["ultima_cotacao"],
            "pregoes_obtidos": benchmark_res["pregoes_obtidos"],
        } if benchmark_res else None,
        "noticias": {
            "total_lidas": noticias_res["total_lidas"],
            "total_selecionadas": noticias_res["total_selecionadas"],
            "descartados": noticias_res["descartados"],
            "feeds_com_erro": noticias_res["feeds_com_erro"],
            "itens": noticias_res["noticias"],
        },
        "validacao_fontes_noticias": validacao_noticias,
        "validacao_fontes_geral": validacao_geral,
        "evidencias": evidencias_todas,
        "erros_etapas": erros_etapas,
    }
    if modo == "completo" and ativo_res is not None:
        bundle["ativo"] = {
            "ticker": ativo_res["ticker"],
            "simbolo": ativo_res["simbolo"],
            "pregoes_obtidos": ativo_res["pregoes_obtidos"],
            "ultima_cotacao": ativo_res["ultima_cotacao"],
            "avisos": ativo_res["avisos"],
        }
        bundle["quant"] = quant_res
        esp_info = carregar_especialista(ativo_res["ticker"], especialista)
        esp_info["validacao_f21"] = audit_engine.validar_bundle_especialista(
            esp_info["classe_auditoria"], fundamental_res
        )
        bundle["especialista_aplicado"] = esp_info
        if cvm_res is not None:
            bundle["cvm"] = {
                "tipo_doc": cvm_res["tipo_doc"],
                "ano": cvm_res["ano"],
                "companhia": cvm_res["companhia"],
                "cnpj": cvm_res["cnpj"],
                "cd_cvm": cvm_res["cd_cvm"],
                "data_referencia": cvm_res["data_referencia"],
                "exercicio": cvm_res["exercicio"],
                "origem_primaria": cvm_res["origem_primaria"],
                "contas_reais": cvm_res["contas_reais"],
                "avisos": cvm_res["avisos"],
            }
            bundle["fundamental"] = fundamental_res

    if saida:
        destino = Path(saida)
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            json.dump(json_seguro(bundle), f, ensure_ascii=False, indent=2)
        bundle["arquivo"] = str(destino)
    return bundle


def main(argv: list[str] | None = None) -> int:
    for _s in (sys.stdout, sys.stderr):  # consoles Windows antigos não usam UTF-8 por padrão
        try:
            _s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(
        prog="python3 -m engines",
        description=f"CICLO Sirius {obter_versao_produto()} (motores v{VERSAO_MOTORES})",
    )
    sp = ap.add_subparsers(dest="cmd", required=True)

    q = sp.add_parser("quant", help="métricas quantitativas")
    q.add_argument("metrica", choices=["retorno", "vol", "drawdown", "beta", "corr", "sma", "ema", "rsi", "macd"])
    q.add_argument("--serie", required=True, help="JSON ou CSV (data,fechamento)")
    q.add_argument("--indice", help="série do índice (beta/corr)")
    q.add_argument("--janela", type=int)
    q.add_argument("--n", type=int, default=20, help="período de sma/ema")
    q.add_argument("--corte", help="data de corte AAAA-MM-DD (análise retrospectiva)")

    e = sp.add_parser("evento", help="estudo de evento")
    e.add_argument("--ativo", required=True); e.add_argument("--indice", required=True)
    e.add_argument("--data", required=True); e.add_argument("--estimacao", type=int, required=True)
    e.add_argument("--pre", type=int, required=True); e.add_argument("--pos", type=int, required=True)
    e.add_argument("--par", action="append", default=[], help="NOME=arquivo (repetível)")
    e.add_argument("--volumes"); e.add_argument("--corte")

    c = sp.add_parser("cenarios", help="cenários e sensibilidade (JSON com premissas, formula, estresse, data_referencia)")
    c.add_argument("arquivo")

    f = sp.add_parser("fontes", help="validar fontes (JSON: lista de evidências)")
    f.add_argument("arquivo"); f.add_argument("--ref", required=True)
    f.add_argument("--tipo-dado", default="noticia"); f.add_argument("--estrito", action="store_true")
    f.add_argument("--janela-horas", type=float, help="limite máximo de idade em horas para notícias")

    a = sp.add_parser("auditar-ficha"); a.add_argument("arquivo"); a.add_argument("--fontes")
    k = sp.add_parser("auditar-cotacao"); k.add_argument("arquivo"); k.add_argument("--ref")
    k.add_argument("--preco-publico", type=float); k.add_argument("--fonte-publica")

    m = sp.add_parser("memoria", help="memória local (SQLite)")
    m.add_argument("--db", default="ciclo_memoria.db")
    ms = m.add_subparsers(dest="op", required=True)
    g = ms.add_parser("gravar"); g.add_argument("arquivo")
    for nome in ("ultima", "historico"):
        x = ms.add_parser(nome); x.add_argument("ticker")
    r_ = ms.add_parser("resultado")
    for arg in ("ticker", "versao", "previsao", "resultado", "fonte"):
        r_.add_argument(arg)
    cal = ms.add_parser("calibracao"); cal.add_argument("--ref", default=date.today().isoformat())
    ms.add_parser("integridade")

    r = sp.add_parser("relatorio"); r.add_argument("arquivo")
    r.add_argument("--parecer"); r.add_argument("--cenarios"); r.add_argument("--fontes"); r.add_argument("--saida")
    r.add_argument("--html", help="caminho para salvar relatório visual HTML autocontido")

    b = sp.add_parser("bcb"); b.add_argument("--serie", type=int, required=True)
    b.add_argument("--ultimos", type=int, default=5)
    cv = sp.add_parser("cvm"); cv.add_argument("--ano", type=int, required=True)
    cv.add_argument("--demonstracao", default="DRE"); cv.add_argument("--cd-cvm"); cv.add_argument("--cnpj")
    cv.add_argument("--individual", action="store_true"); cv.add_argument("--zip", help="ZIP já baixado")
    ib = sp.add_parser("ibge"); ib.add_argument("--tabela", type=int, required=True)
    ib.add_argument("--variavel", type=int, required=True); ib.add_argument("--periodo", default="last 12")
    b3 = sp.add_parser("b3", help="cotações e série histórica ajustada B3 (e ^BVSP)")
    b3.add_argument("--ticker", required=True, help="ticker B3 (ex.: MGLU3, PETR4, ^BVSP)")
    b3.add_argument("--pregoes", type=int, default=252, help="quantidade de pregões (padrão 252)")
    b3.add_argument("--saida", help="caminho JSON para salvar série compatível com quant_engine")
    b3.add_argument("--somente-cotacao", action="store_true", help="retorna apenas a última cotação com timestamp")

    nt = sp.add_parser("noticias", help="coletor RSS/Atom com sanitização e trava temporal")
    nt.add_argument("--janela-horas", type=float, default=24.0, help="janela máxima em horas (padrão 24)")
    nt.add_argument("--corte", help="data/hora de referência AAAA-MM-DDTHH:MM:SS")
    nt.add_argument("--ticker", help="filtrar notícias por ticker/empresa (ex.: MGLU3)")
    nt.add_argument("--feeds", help="arquivo JSON com lista de feeds [{nome, url, tipo_fonte}]")
    nt.add_argument("--limite", type=int, default=30, help="máximo de notícias retornadas")
    nt.add_argument("--saida", help="caminho JSON para salvar o resultado")

    pl = sp.add_parser("pipeline", help="orquestrador completo ou radar em pacote JSON único e auditável")
    pl.add_argument("--modo", choices=["completo", "radar"], required=True)
    pl.add_argument("--ativo", help="ticker B3 obrigatório no modo completo (ex.: MGLU3)")
    pl.add_argument("--pregoes", type=int, default=252, help="quantidade de pregões históricos (padrão 252)")
    pl.add_argument("--janela-horas", type=float, default=24.0, help="janela de notícias em horas (padrão 24)")
    pl.add_argument("--corte", help="data/hora de corte AAAA-MM-DDTHH:MM:SS para notícias")
    pl.add_argument("--feeds", help="arquivo JSON opcional de feeds RSS/Atom")
    pl.add_argument("--especialista", default="auto",
                    choices=["auto", "bancos-seguradoras", "varejo-consumo", "commodities-estatais", "fiis", "etfs-bdrs"],
                    help="guia especialista setorial (padrão auto)")
    pl.add_argument("--incluir-cvm", action="store_true", help="extrai DFP/ITR oficial da CVM e calcula indicadores fundamentalistas")
    pl.add_argument("--saida", help="caminho JSON para salvar o bundle consolidado")
    pl.add_argument("--html", help="caminho para salvar relatório visual HTML autocontido")

    fn_cmd = sp.add_parser("fundamental", help="motor fundamentalista determinístico (CVM ou JSON local)")
    fn_cmd.add_argument("--arquivo", help="JSON com contas_reais e data_referencia")
    fn_cmd.add_argument("--ticker", help="ticker B3, CNPJ ou CD_CVM para extrair direto da CVM (DFP/ITR)")
    fn_cmd.add_argument("--ano", type=int, help="ano de referência da CVM")
    fn_cmd.add_argument("--tipo-doc", choices=["AUTO", "ITR", "DFP"], default="AUTO")
    fn_cmd.add_argument("--cotacao", type=float, help="cotação atual para cálculo de P/VP")
    fn_cmd.add_argument("--vpa", type=float, help="valor patrimonial por ação para P/VP")
    fn_cmd.add_argument("--acoes", type=float, help="número total de ações para derivar VPA")

    pm = sp.add_parser("post-mortem", help="avalia pós-mortem de uma ficha salva sem viés retrospectivo")
    pm.add_argument("--db", default="ciclo_memoria.db", help="banco SQLite da memória local")
    pm.add_argument("--id", type=int, dest="ficha_id", help="ID da ficha no banco")
    pm.add_argument("--ticker", help="ticker da última ficha salva")
    pm.add_argument("--pregoes", type=int, default=252, help="janela de busca de cotações B3")
    pm.add_argument("--desfecho", choices=["CONFIRMADA", "INVALIDADA", "EM_ANDAMENTO", "INCONCLUSIVA"])
    pm.add_argument("--motivo", help="justificativa explícita quando --desfecho for informado")
    pm.add_argument("--forcar", action="store_true", help="grava nova avaliação mesmo que já exista uma na mesma data")

    sp.add_parser("checar-atualizacao", help="verifica se há nova versão disponível no GitHub")

    try:
        p = ap.parse_args(argv)
    except SystemExit as ex:
        return 64 if ex.code else 0
    try:
        if p.cmd == "quant":
            s = ler_serie_arquivo(p.serie, data_corte=p.corte)
            kw = {"data_corte": p.corte}
            if p.metrica in ("beta", "corr"):
                if not p.indice:
                    raise CicloErro("--indice é obrigatório para beta/corr")
                i = ler_serie_arquivo(p.indice, data_corte=p.corte)
                fn = quant_engine.beta if p.metrica == "beta" else quant_engine.correlacao
                _out(fn(s, i, **({"janela": p.janela} if p.janela else {}), **kw))
            else:
                fn = {"retorno": quant_engine.retorno, "vol": quant_engine.volatilidade_anualizada,
                      "drawdown": quant_engine.drawdown_maximo, "sma": quant_engine.sma, "ema": quant_engine.ema,
                      "rsi": quant_engine.rsi, "macd": quant_engine.macd}[p.metrica]
                extra: dict = {}
                if p.metrica in ("retorno", "vol", "drawdown") and p.janela:
                    extra["janela"] = p.janela
                if p.metrica in ("sma", "ema"):
                    extra["n"] = p.n
                _out(fn(s, **extra, **kw))
        elif p.cmd == "evento":
            pares = {}
            for item in p.par:
                nome, _, arq = item.partition("=")
                pares[nome] = ler_serie_arquivo(arq)
            vol = ler_serie_arquivo(p.volumes, positiva=False) if p.volumes else None
            _out(causal_engine.estudo_evento(ler_serie_arquivo(p.ativo), ler_serie_arquivo(p.indice), p.data,
                                             estimacao=p.estimacao, pre=p.pre, pos=p.pos, pares=pares or None,
                                             volumes=vol, data_corte=p.corte))
        elif p.cmd == "cenarios":
            d = _json(p.arquivo)
            _out(scenario_engine.cenarios(d["premissas"], d["formula"], d["data_referencia"], estresse=d["estresse"],
                                          maior_e_melhor=d.get("maior_e_melhor", True)))
        elif p.cmd == "fontes":
            _out(source_validator.validar_fontes(_json(p.arquivo), p.ref, p.tipo_dado,
                                                 estrito=p.estrito, janela_horas=p.janela_horas))
        elif p.cmd == "auditar-ficha":
            _out(audit_engine.auditar_ficha(_json(p.arquivo), evidencias=_json(p.fontes) if p.fontes else None))
        elif p.cmd == "auditar-cotacao":
            _out(audit_engine.auditar_cotacao(_json(p.arquivo), p.ref, p.preco_publico, p.fonte_publica))
        elif p.cmd == "memoria":
            with memory_engine.Memoria(p.db) as mem:
                if p.op == "gravar":
                    _out(mem.gravar_ficha(_json(p.arquivo)))
                elif p.op == "ultima":
                    _out(mem.ultima(p.ticker))
                elif p.op == "historico":
                    _out(mem.historico(p.ticker))
                elif p.op == "resultado":
                    mem.registrar_resultado(p.ticker, int(p.versao), p.previsao, p.resultado, p.fonte)
                    _out({"ok": True})
                elif p.op == "calibracao":
                    _out(mem.calibracao(p.ref))
                else:
                    _out({"adulteradas": mem.integridade()})
        elif p.cmd == "relatorio":
            ficha_obj = _json(p.arquivo)
            parecer_obj = _json(p.parecer) if p.parecer else None
            cenarios_obj = _json(p.cenarios) if p.cenarios else None
            fontes_obj = _json(p.fontes) if p.fontes else None
            res = report_engine.gerar_relatorio(
                ficha_obj, parecer=parecer_obj, cenarios=cenarios_obj, fontes=fontes_obj)
            if p.html:
                html_doc = report_engine.renderizar_html({
                    "ficha": ficha_obj, "parecer": parecer_obj, "cenarios": cenarios_obj,
                    "fontes": fontes_obj, "estado_final": res["estado_final"],
                })
                destino_html = Path(p.html)
                destino_html.parent.mkdir(parents=True, exist_ok=True)
                with open(destino_html, "w", encoding="utf-8") as f:
                    f.write(html_doc)
                res["html"] = str(destino_html)
            if p.saida:
                with open(p.saida, "w", encoding="utf-8") as f:
                    f.write(res["markdown"])
                res = {k: v for k, v in res.items() if k != "markdown"} | {"arquivo": p.saida}
                _out(res)
            elif p.html:
                res = {k: v for k, v in res.items() if k != "markdown"}
                _out(res)
            else:
                print(res["markdown"])
        elif p.cmd == "bcb":
            from .connectors import bcb_sgs
            _out(bcb_sgs.ultimos(p.serie, p.ultimos))
        elif p.cmd == "cvm":
            from .connectors import cvm_dados
            if p.zip:
                with open(p.zip, "rb") as f:
                    z = f.read()
            else:
                z = cvm_dados.baixar_dfp(p.ano)
            _out(cvm_dados.ler_demonstracao(z, p.ano, p.demonstracao, not p.individual, cd_cvm=p.cd_cvm, cnpj=p.cnpj))
        elif p.cmd == "ibge":
            from .connectors import ibge_sidra
            _out(ibge_sidra.consultar(p.tabela, p.variavel, p.periodo))
        elif p.cmd == "b3":
            from .connectors import b3_cotacoes
            if p.somente_cotacao:
                _out(b3_cotacoes.ultima_cotacao(p.ticker))
            else:
                _out(b3_cotacoes.serie_historica(p.ticker, p.pregoes, salvar_em=p.saida))
        elif p.cmd == "noticias":
            from .connectors import noticias_feed
            feeds_cfg = _json(p.feeds) if p.feeds else None
            _out(noticias_feed.coletar_noticias(
                feeds=feeds_cfg,
                janela_horas=p.janela_horas,
                corte=p.corte,
                ticker=p.ticker,
                limite=p.limite,
                salvar_em=p.saida,
            ))
        elif p.cmd == "pipeline":
            feeds_cfg = _json(p.feeds) if p.feeds else None
            bundle = executar_pipeline(
                modo=p.modo,
                ativo=p.ativo,
                pregoes=p.pregoes,
                janela_horas=p.janela_horas,
                corte=p.corte,
                feeds=feeds_cfg,
                saida=p.saida,
                incluir_cvm=p.incluir_cvm,
                especialista=p.especialista,
            )
            if p.html:
                html_doc = report_engine.renderizar_html(bundle)
                destino_html = Path(p.html)
                destino_html.parent.mkdir(parents=True, exist_ok=True)
                with open(destino_html, "w", encoding="utf-8") as f:
                    f.write(html_doc)
                bundle["html"] = str(destino_html)
            _out(bundle)
        elif p.cmd == "fundamental":
            if p.arquivo:
                d = _json(p.arquivo)
                contas = d.get("contas_reais", d)
                ref_f = d.get("data_referencia", date.today().isoformat())
                _out(fundamental_engine.analisar_fundamentos(
                    contas, ref_f, cotacao=p.cotacao, numero_acoes=p.acoes, vpa=p.vpa
                ))
            elif p.ticker:
                from .connectors import cvm_dados
                ext = cvm_dados.extrair_empresa_cvm(p.ticker, ano=p.ano, tipo_doc=p.tipo_doc)
                fund = fundamental_engine.analisar_fundamentos(
                    ext["contas_reais"], ext["data_referencia"], cotacao=p.cotacao, numero_acoes=p.acoes, vpa=p.vpa,
                    tipo_doc=ext["tipo_doc"], exercicio=ext["exercicio"],
                )
                _out({"cvm": ext, "fundamental": fund})
            else:
                raise CicloErro("informe --arquivo ou --ticker no comando fundamental")
        elif p.cmd == "post-mortem":
            with memory_engine.Memoria(p.db) as mem:
                _out(mem.avaliar_post_mortem(
                    ficha_id=p.ficha_id,
                    ticker=p.ticker,
                    pregoes=p.pregoes,
                    desfecho_forcado=p.desfecho,
                    motivo_desfecho=p.motivo,
                    forcar=p.forcar,
                ))
        elif p.cmd == "checar-atualizacao":
            _out(_verificar_atualizacao_segura())
        return 0
    except CicloErro as ex:
        _out({"erro": str(ex), "tipo": type(ex).__name__})
        return 2
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError) as ex:
        _out({"erro": f"entrada inválida: {ex}", "tipo": type(ex).__name__})
        return 2


if __name__ == "__main__":
    sys.exit(main())
