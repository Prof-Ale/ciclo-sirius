"""CVM — dados abertos de companhias abertas (DFP anual, ITR trimestral e cadastro cad_cia_aberta.csv).

Arquivos:
  - DFP: dfp_cia_aberta_{ano}.zip
  - ITR: itr_cia_aberta_{ano}.zip
  - Cadastro: cad_cia_aberta.csv
Todos em CSV latin-1 separado por ';'. Cache local opcional em `.cache_cvm/`.

Colunas lidas: CNPJ_CIA, DT_REFER, VERSAO, DENOM_CIA, CD_CVM, ESCALA_MOEDA, ORDEM_EXERC, CD_CONTA, DS_CONTA, VL_CONTA.
Reapresentações: para cada (companhia, data, conta) vale a MAIOR VERSAO; todas as versões vistas são registradas.
Plano de contas de bancos e seguradoras difere; consulte os guias setoriais antes de interpretar.
"""
from __future__ import annotations

import csv
import io
import re
import time
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from ..common import DadoInsuficiente
from .base import ConectorErro, Fetcher, agora_utc, evidencia, fetch_http as _base_fetch_http

fetch_http = _base_fetch_http

URL_DFP = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip"
URL_ITR = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_{ano}.zip"
URL_CAD = "https://dados.cvm.gov.br/dados/CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv"

CACHE_DIR_PADRAO = Path(__file__).resolve().parent.parent.parent / ".cache_cvm"
DEMONSTRACOES = {"DRE", "BPA", "BPP", "DFC_MD", "DFC_MI", "DVA", "DMPL"}
TIPOS_DOC = {"DFP", "ITR"}
ESCALA = {"UNIDADE": 1, "MIL": 1000, "MILHAO": 1_000_000}
COLUNAS = ("CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "ESCALA_MOEDA", "ORDEM_EXERC", "CD_CONTA",
           "DS_CONTA", "VL_CONTA")

# Mapa rápido de tickers B3 comuns para CD_CVM (usado junto com cad_cia_aberta.csv)
TICKER_PARA_CD_CVM: dict[str, str] = {
    "MGLU3": "22470",
    "PETR4": "9512", "PETR3": "9512",
    "VALE3": "4170",
    "ITUB4": "19348", "ITUB3": "19348",
    "BBDC4": "906", "BBDC3": "906",
    "BBAS3": "1023",
    "WEGE3": "5410",
    "ABEV3": "23264",
    "B3SA3": "21610",
    "RENT3": "19739",
    "LREN3": "8133",
    "SUZB3": "13986",
    "ELET3": "2437", "ELET6": "2437",
    "RADL3": "20877",
    "PRIO3": "22187",
    "VIVT3": "17671",
    "EQTL3": "20010",
    "CPLE6": "14311", "CPLE3": "14311",
    "CMIG4": "2453", "CMIG3": "2453",
    "GGBR4": "3980",
    "CSNA3": "4030",
    "USIM5": "14320",
    "EMBR3": "20087",
    "RAIL3": "23574",
    "SBSP3": "14443",
    "SANB11": "20532",
    "BPAC11": "22616",
    "RDOR3": "24821",
    "HAPV3": "24392",
    "BHIA3": "6505",
    "CYRE3": "14460",
    "MRVE3": "20915",
    "MULT3": "20982",
    "TOTS3": "19992",
}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _apenas_digitos(s: str) -> str:
    return re.sub(r"\D+", "", s or "")


def _url_doc(tipo_doc: str, ano: int) -> str:
    t = tipo_doc.upper()
    if t == "DFP":
        return URL_DFP.format(ano=ano)
    if t == "ITR":
        return URL_ITR.format(ano=ano)
    raise ValueError(f"tipo_doc deve ser um de {sorted(TIPOS_DOC)}")


def _baixar_com_cache(
    url: str,
    nome_cache: str,
    *,
    fetch: Fetcher | None = None,
    cache_dir: str | Path | None = None,
    usar_cache: bool = True,
    ttl_horas: float = 24.0,
) -> bytes:
    fn = fetch or fetch_http
    # Se fetch foi injetado sem cache_dir explícito (testes offline), não lê/escreve disco.
    ativo = usar_cache and (fetch is None or cache_dir is not None)
    pasta = Path(cache_dir) if cache_dir is not None else CACHE_DIR_PADRAO
    arq = pasta / nome_cache
    if ativo and arq.is_file():
        idade_h = (time.time() - arq.stat().st_mtime) / 3600.0
        if idade_h <= ttl_horas and arq.stat().st_size > 0:
            return arq.read_bytes()

    dados = fn(url)
    if ativo:
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            arq.write_bytes(dados)
        except OSError:
            pass
    return dados


def baixar_dfp(
    ano: int,
    fetch: Fetcher | None = None,
    *,
    cache_dir: str | Path | None = None,
    usar_cache: bool = True,
) -> bytes:
    return _baixar_com_cache(
        URL_DFP.format(ano=ano),
        f"dfp_cia_aberta_{ano}.zip",
        fetch=fetch,
        cache_dir=cache_dir,
        usar_cache=usar_cache,
        ttl_horas=168.0,
    )


def baixar_itr(
    ano: int,
    fetch: Fetcher | None = None,
    *,
    cache_dir: str | Path | None = None,
    usar_cache: bool = True,
) -> bytes:
    return _baixar_com_cache(
        URL_ITR.format(ano=ano),
        f"itr_cia_aberta_{ano}.zip",
        fetch=fetch,
        cache_dir=cache_dir,
        usar_cache=usar_cache,
        ttl_horas=24.0,
    )


def baixar_cadastro(
    fetch: Fetcher | None = None,
    *,
    cache_dir: str | Path | None = None,
    usar_cache: bool = True,
) -> bytes:
    return _baixar_com_cache(
        URL_CAD,
        "cad_cia_aberta.csv",
        fetch=fetch,
        cache_dir=cache_dir,
        usar_cache=usar_cache,
        ttl_horas=24.0,
    )


def resolver_companhia(
    identificador: str,
    *,
    cadastro_bytes: bytes | None = None,
    fetch: Fetcher | None = None,
    cache_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Resolve ticker B3, CNPJ ou CD_CVM usando cad_cia_aberta.csv da CVM."""
    bruto = (identificador or "").strip()
    if not bruto:
        raise ValueError("identificador da companhia (ticker, CNPJ ou CD_CVM) não pode ser vazio")

    ticker_norm = bruto.upper().removesuffix(".SA")
    cd_alvo = TICKER_PARA_CD_CVM.get(ticker_norm)
    digitos = _apenas_digitos(bruto)
    cnpj_alvo = digitos if len(digitos) == 14 else None
    if not cd_alvo and digitos and len(digitos) <= 7 and bruto.isdigit():
        cd_alvo = digitos.lstrip("0") or "0"

    raw = cadastro_bytes if cadastro_bytes is not None else baixar_cadastro(fetch=fetch, cache_dir=cache_dir)
    leitor = csv.DictReader(io.StringIO(raw.decode("latin-1", errors="replace")), delimiter=";")
    candidatos: list[dict[str, str]] = []
    termo_norm = _sem_acento(bruto).lower()

    for r in leitor:
        r_cd = (r.get("CD_CVM") or "").strip().lstrip("0")
        r_cnpj = _apenas_digitos(r.get("CNPJ_CIA") or "")
        if cd_alvo and r_cd == cd_alvo.lstrip("0"):
            candidatos.append(r)
        elif cnpj_alvo and r_cnpj == cnpj_alvo:
            candidatos.append(r)
        elif not cd_alvo and not cnpj_alvo:
            nome_soc = _sem_acento(r.get("DENOM_SOCIAL") or "").lower()
            nome_com = _sem_acento(r.get("DENOM_COMERC") or "").lower()
            if termo_norm in nome_com or termo_norm in nome_soc:
                candidatos.append(r)

    if not candidatos:
        if cd_alvo:
            return {
                "ticker": ticker_norm if ticker_norm in TICKER_PARA_CD_CVM else None,
                "cd_cvm": cd_alvo.lstrip("0"),
                "cnpj": None,
                "denominacao": ticker_norm,
                "setor": None,
                "situacao": "DESCONHECIDA",
            }
        raise DadoInsuficiente(f"CVM cadastro: companhia não encontrada para '{identificador}'")

    ativos = [c for c in candidatos if (c.get("SIT") or "").upper() == "ATIVO"]
    escolhido = ativos[0] if ativos else candidatos[0]
    return {
        "ticker": ticker_norm if re.fullmatch(r"[A-Z]{4}\d{1,2}", ticker_norm) else None,
        "cd_cvm": (escolhido.get("CD_CVM") or "").strip().lstrip("0"),
        "cnpj": (escolhido.get("CNPJ_CIA") or "").strip(),
        "denominacao": (escolhido.get("DENOM_SOCIAL") or escolhido.get("DENOM_COMERC") or "").strip(),
        "setor": (escolhido.get("SETOR_ATIV") or "").strip() or None,
        "situacao": (escolhido.get("SIT") or "").strip() or None,
    }


def ler_demonstracao(
    zip_bytes: bytes,
    ano: int,
    demonstracao: str = "DRE",
    consolidado: bool = True,
    *,
    cd_cvm: str | None = None,
    cnpj: str | None = None,
    tipo_doc: str = "DFP",
    agora: datetime | None = None,
    id_evidencia: str = "S1",
) -> dict:
    doc = tipo_doc.upper()
    if doc not in TIPOS_DOC:
        raise ValueError(f"tipo_doc deve ser um de {sorted(TIPOS_DOC)}")
    if demonstracao not in DEMONSTRACOES:
        raise ValueError(f"demonstração deve ser uma de {sorted(DEMONSTRACOES)}")
    if not (cd_cvm or cnpj):
        raise ValueError("informe cd_cvm ou cnpj para filtrar a companhia (o arquivo tem todas)")

    prefixo = doc.lower()
    nome = f"{prefixo}_cia_aberta_{demonstracao}_{'con' if consolidado else 'ind'}_{ano}.csv"
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            if nome not in z.namelist():
                raise ConectorErro(f"CVM: {nome} não está no ZIP (formato mudou?). Arquivos: {z.namelist()[:6]}")
            conteudo_csv = z.read(nome).decode("latin-1")
    except zipfile.BadZipFile as e:
        raise ConectorErro("CVM: o arquivo baixado não é um ZIP válido") from e

    leitor = csv.DictReader(io.StringIO(conteudo_csv), delimiter=";")
    faltam = [c for c in COLUNAS if c not in (leitor.fieldnames or [])]
    if faltam:
        raise ConectorErro(f"CVM: colunas ausentes no CSV (formato mudou?): {faltam}")

    cnpj_dig = _apenas_digitos(cnpj) if cnpj else None
    melhor: dict[tuple, dict] = {}
    versoes: dict[tuple, set] = {}
    for r in leitor:
        if cd_cvm and r["CD_CVM"].lstrip("0") != str(cd_cvm).lstrip("0"):
            continue
        if cnpj_dig and _apenas_digitos(r["CNPJ_CIA"]) != cnpj_dig:
            continue
        if r["ORDEM_EXERC"] != "ÚLTIMO":
            continue
        dt_ini = r.get("DT_INI_EXERC", "")
        dt_fim = r.get("DT_FIM_EXERC", "")
        # Para ITR com múltiplos períodos na mesma DT_REFER (trimestre vs acumulado no ano),
        # inclui dt_ini/dt_fim na chave para não sobrescrever o acumulado pelo trimestre isolado.
        chave = (r["CNPJ_CIA"], r["DT_REFER"], r["CD_CONTA"], dt_ini, dt_fim) if doc == "ITR" else (
            r["CNPJ_CIA"], r["DT_REFER"], r["CD_CONTA"]
        )
        v = int(r["VERSAO"])
        versoes.setdefault(chave, set()).add(v)
        if chave not in melhor or v > int(melhor[chave]["VERSAO"]):
            melhor[chave] = r

    if not melhor:
        raise DadoInsuficiente("CVM: nenhuma linha para a companhia pedida neste arquivo")

    linhas = []
    for chave, r in sorted(melhor.items()):
        fator = ESCALA.get(r["ESCALA_MOEDA"].upper().replace("Ã", "A"), None)
        bruto = float(r["VL_CONTA"])
        item = {
            "cnpj": r["CNPJ_CIA"],
            "companhia": r["DENOM_CIA"],
            "data_ref": r["DT_REFER"],
            "conta": r["CD_CONTA"],
            "descricao": r["DS_CONTA"],
            "valor_publicado": bruto,
            "escala": r["ESCALA_MOEDA"],
            "valor_reais": bruto * fator if fator else None,
            "versao": int(r["VERSAO"]),
            "versoes_vistas": sorted(versoes[chave]),
        }
        if r.get("DT_INI_EXERC"):
            item["dt_ini_exerc"] = r["DT_INI_EXERC"]
        if r.get("DT_FIM_EXERC"):
            item["dt_fim_exerc"] = r["DT_FIM_EXERC"]
        linhas.append(item)

    av = []
    if any(len(l["versoes_vistas"]) > 1 for l in linhas):
        av.append("reapresentacao_detectada")
    if any(l["valor_reais"] is None for l in linhas):
        av.append("escala_desconhecida")
    datas = sorted({l["data_ref"] for l in linhas})
    cap = agora or agora_utc()
    url_origem = _url_doc(doc, ano)
    pub = min(datas[-1], cap.date().isoformat())
    ev = evidencia(
        id_evidencia,
        origem=url_origem,
        grupo="cvm",
        titulo=f"CVM {doc} {ano} — {demonstracao} {'consolidada' if consolidado else 'individual'} — {linhas[0]['companhia']}",
        publicado_em=pub,
        capturado_em=cap,
        periodo_referencia=f"exercício {datas[0]} a {datas[-1]}",
        unidade=f"R$ ({linhas[0]['escala'].lower()})",
        metodologia=f"CVM/Dados Abertos, {doc}; maior VERSAO por conta",
        revisao="reapresentações: " + ("sim, ver versoes_vistas" if av else "nenhuma nas linhas lidas"),
    )
    return {"tipo_doc": doc, "demonstracao": demonstracao, "linhas": linhas, "avisos": av, "evidencia": ev}


def conta(resultado: dict, cd_conta: str, data_ref: str | None = None) -> dict | None:
    """Linha de uma conta (ex.: '3.01'). Sem data_ref, devolve a mais recente (preferindo acumulado no ano em ITR)."""
    cand = [l for l in resultado["linhas"] if l["conta"] == cd_conta and (data_ref is None or l["data_ref"] == data_ref)]
    if not cand:
        return None
    max_dt = max(l["data_ref"] for l in cand)
    na_data = [l for l in cand if l["data_ref"] == max_dt]
    # Se houver período acumulado (dt_ini_exerc menor, ex.: YYYY-01-01) e trimestre isolado, prefere o acumulado
    return min(na_data, key=lambda l: l.get("dt_ini_exerc", "9999-99-99"))


def _valor_conta(res: dict | None, cd: str, data_ref: str | None = None) -> float | None:
    if not res:
        return None
    c = conta(res, cd, data_ref=data_ref)
    if not c:
        return None
    return c["valor_reais"] if c["valor_reais"] is not None else c["valor_publicado"]


def _buscar_da_dfc(dfc_res: dict | None, data_ref: str | None) -> float | None:
    if not dfc_res:
        return None
    alvo = [
        l for l in dfc_res["linhas"]
        if l["conta"].startswith("6.01.") and (data_ref is None or l["data_ref"] == data_ref)
    ]
    if not alvo:
        return None
    for l in alvo:
        desc = _sem_acento(l["descricao"]).lower()
        if "deprecia" in desc and ("amortiza" in desc or "exaust" in desc or "ativo" in desc or "imobilizado" in desc):
            v = l["valor_reais"] if l["valor_reais"] is not None else l["valor_publicado"]
            if v is not None:
                return abs(float(v))
    return None


def extrair_demonstrativos_padronizados(
    zip_bytes: bytes,
    ano: int,
    *,
    tipo_doc: str = "DFP",
    cd_cvm: str | None = None,
    cnpj: str | None = None,
    consolidado: bool = True,
    agora: datetime | None = None,
    id_evidencia: str = "S1",
) -> dict[str, Any]:
    """Extrai contas padronizadas (DRE, BPA, BPP e DFC) de um ZIP DFP ou ITR da CVM."""
    dre = ler_demonstracao(zip_bytes, ano, "DRE", consolidado, cd_cvm=cd_cvm, cnpj=cnpj,
                           tipo_doc=tipo_doc, agora=agora, id_evidencia=id_evidencia)
    bpa = ler_demonstracao(zip_bytes, ano, "BPA", consolidado, cd_cvm=cd_cvm, cnpj=cnpj,
                           tipo_doc=tipo_doc, agora=agora, id_evidencia=id_evidencia)
    bpp = ler_demonstracao(zip_bytes, ano, "BPP", consolidado, cd_cvm=cd_cvm, cnpj=cnpj,
                           tipo_doc=tipo_doc, agora=agora, id_evidencia=id_evidencia)

    dfc = None
    for nome_dfc in ("DFC_MI", "DFC_MD"):
        try:
            dfc = ler_demonstracao(zip_bytes, ano, nome_dfc, consolidado, cd_cvm=cd_cvm, cnpj=cnpj,
                                   tipo_doc=tipo_doc, agora=agora, id_evidencia=id_evidencia)
            break
        except (ConectorErro, DadoInsuficiente):
            continue

    rec_linha = conta(dre, "3.01") or dre["linhas"][-1]
    data_ref = rec_linha["data_ref"]
    dt_ini = rec_linha.get("dt_ini_exerc", f"{ano}-01-01")
    dt_fim = rec_linha.get("dt_fim_exerc", data_ref)

    receita = _valor_conta(dre, "3.01", data_ref)
    lucro_bruto = _valor_conta(dre, "3.03", data_ref)
    ebit = _valor_conta(dre, "3.05", data_ref)
    res_fin = _valor_conta(dre, "3.06", data_ref)
    lucro_liq = _valor_conta(dre, "3.11", data_ref)
    if lucro_liq is None:
        lucro_liq = _valor_conta(dre, "3.09", data_ref)

    caixa = _valor_conta(bpa, "1.01.01", data_ref) or 0.0
    aplic_fin = _valor_conta(bpa, "1.01.02", data_ref) or 0.0
    caixa_total = caixa + aplic_fin
    ativo_total = _valor_conta(bpa, "1", data_ref)

    div_cp = _valor_conta(bpp, "2.01.04", data_ref) or 0.0
    div_lp = _valor_conta(bpp, "2.02.01", data_ref) or 0.0
    div_bruta = div_cp + div_lp
    pl = _valor_conta(bpp, "2.03", data_ref)

    fco = _valor_conta(dfc, "6.01", data_ref)
    da = _buscar_da_dfc(dfc, data_ref)
    ebitda = (ebit + da) if (ebit is not None and da is not None) else None

    avisos = list(dict.fromkeys(dre["avisos"] + bpa["avisos"] + bpp["avisos"] + (dfc["avisos"] if dfc else ["sem_dfc"])))
    if ebitda is None:
        avisos.append("ebitda_nao_explicitado_na_dfc")

    cap = agora or agora_utc()
    url_origem = _url_doc(tipo_doc, ano)
    companhia = dre["linhas"][0]["companhia"]
    cnpj_real = dre["linhas"][0]["cnpj"]

    ev = evidencia(
        id_evidencia,
        origem=url_origem,
        grupo="cvm",
        titulo=f"CVM {tipo_doc.upper()} {ano} (DRE/BPA/BPP/DFC) — {companhia} (ref. {data_ref})",
        publicado_em=min(data_ref, cap.date().isoformat()),
        capturado_em=cap,
        periodo_referencia=f"{dt_ini} a {dt_fim}",
        unidade="R$ (reais)",
        metodologia=f"CVM/Dados Abertos ({tipo_doc.upper()} {'consolidado' if consolidado else 'individual'}); contas padronizadas DRE/BPA/BPP/DFC",
        revisao="reapresentações: " + ("sim" if "reapresentacao_detectada" in avisos else "nenhuma detectada"),
    )

    return {
        "tipo_doc": tipo_doc.upper(),
        "ano": ano,
        "consolidado": consolidado,
        "companhia": companhia,
        "cnpj": cnpj_real,
        "cd_cvm": str(cd_cvm).lstrip("0") if cd_cvm else None,
        "data_referencia": data_ref,
        "exercicio": f"{dt_ini} a {dt_fim}",
        "origem_primaria": url_origem,
        "contas_reais": {
            "receita_liquida": receita,
            "lucro_bruto": lucro_bruto,
            "ebit": ebit,
            "ebitda": ebitda,
            "depreciacao_amortizacao": da,
            "resultado_financeiro": res_fin,
            "lucro_liquido": lucro_liq,
            "caixa_equivalentes": caixa_total,
            "caixa_puro": caixa,
            "aplicacoes_financeiras": aplic_fin,
            "divida_curto_prazo": div_cp,
            "divida_longo_prazo": div_lp,
            "divida_bruta": div_bruta,
            "patrimonio_liquido": pl,
            "ativo_total": ativo_total,
            "fluxo_caixa_operacional": fco,
        },
        "avisos": avisos,
        "evidencia": ev,
    }


def extrair_empresa_cvm(
    identificador: str,
    *,
    ano: int | None = None,
    tipo_doc: str = "AUTO",
    consolidado: bool = True,
    fetch: Fetcher | None = None,
    cache_dir: str | Path | None = None,
    agora: datetime | None = None,
    id_evidencia: str = "S1",
) -> dict[str, Any]:
    """Resolve ticker/CNPJ/CD_CVM e extrai o demonstrativo oficial mais recente (ITR ou DFP) da CVM."""
    cap = agora or agora_utc()
    comp = resolver_companhia(identificador, fetch=fetch, cache_dir=cache_dir)
    cd = comp["cd_cvm"]
    cnpj = comp["cnpj"]

    ano_ref = ano or cap.year
    tentativas: list[tuple[str, int]] = []
    if tipo_doc.upper() == "AUTO":
        tentativas = [("ITR", ano_ref), ("DFP", ano_ref - 1), ("ITR", ano_ref - 1), ("DFP", ano_ref - 2)]
    else:
        tentativas = [(tipo_doc.upper(), ano_ref), (tipo_doc.upper(), ano_ref - 1)]

    erros: list[str] = []
    melhor: dict[str, Any] | None = None
    for tdoc, a in tentativas:
        try:
            z = baixar_itr(a, fetch=fetch, cache_dir=cache_dir) if tdoc == "ITR" else baixar_dfp(a, fetch=fetch, cache_dir=cache_dir)
            ext = extrair_demonstrativos_padronizados(
                z, a, tipo_doc=tdoc, cd_cvm=cd, cnpj=cnpj, consolidado=consolidado, agora=cap, id_evidencia=id_evidencia
            )
            ext["ticker"] = comp.get("ticker")
            ext["setor_cvm"] = comp.get("setor")
            if melhor is None or ext["data_referencia"] > melhor["data_referencia"]:
                melhor = ext
            if tipo_doc.upper() != "AUTO":
                break
            # Se já obtivemos ITR do ano corrente ou DFP do ano anterior mais recente, podemos parar após comparar os 2 primeiros
            if len(erros) == 0 and tdoc == "DFP" and melhor is not None:
                break
        except (ConectorErro, DadoInsuficiente) as ex:
            erros.append(f"{tdoc} {a}: {ex}")

    if melhor is None:
        raise DadoInsuficiente(f"CVM: não foi possível extrair demonstrativos para '{identificador}' ({'; '.join(erros)})")
    return melhor
