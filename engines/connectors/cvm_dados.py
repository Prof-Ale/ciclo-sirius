"""CVM — dados abertos de companhias abertas (DFP anual). Arquivo: dfp_cia_aberta_{ano}.zip, CSV em latin-1 e ';'.

Colunas lidas: CNPJ_CIA, DT_REFER, VERSAO, DENOM_CIA, CD_CVM, ESCALA_MOEDA, ORDEM_EXERC, CD_CONTA, DS_CONTA, VL_CONTA.
Reapresentações: para cada (companhia, data, conta) vale a MAIOR VERSAO; todas as versões vistas são registradas.
Plano de contas de bancos e seguradoras difere; este conector devolve as linhas, não interpreta.
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime
from typing import Any

from ..common import DadoInsuficiente
from .base import ConectorErro, Fetcher, agora_utc, evidencia, fetch_http

URL_DFP = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_{ano}.zip"
DEMONSTRACOES = {"DRE", "BPA", "BPP", "DFC_MD", "DFC_MI", "DVA", "DMPL"}
ESCALA = {"UNIDADE": 1, "MIL": 1000, "MILHAO": 1_000_000}
COLUNAS = ("CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "ESCALA_MOEDA", "ORDEM_EXERC", "CD_CONTA",
           "DS_CONTA", "VL_CONTA")


def baixar_dfp(ano: int, fetch: Fetcher = fetch_http) -> bytes:
    return fetch(URL_DFP.format(ano=ano))


def ler_demonstracao(zip_bytes: bytes, ano: int, demonstracao: str = "DRE", consolidado: bool = True, *,
                     cd_cvm: str | None = None, cnpj: str | None = None, agora: datetime | None = None,
                     id_evidencia: str = "S1") -> dict:
    if demonstracao not in DEMONSTRACOES:
        raise ValueError(f"demonstração deve ser uma de {sorted(DEMONSTRACOES)}")
    if not (cd_cvm or cnpj):
        raise ValueError("informe cd_cvm ou cnpj para filtrar a companhia (o arquivo tem todas)")
    nome = f"dfp_cia_aberta_{demonstracao}_{'con' if consolidado else 'ind'}_{ano}.csv"
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise ConectorErro("CVM: o arquivo baixado não é um ZIP válido") from e
    if nome not in z.namelist():
        raise ConectorErro(f"CVM: {nome} não está no ZIP (formato mudou?). Arquivos: {z.namelist()[:6]}")
    leitor = csv.DictReader(io.StringIO(z.read(nome).decode("latin-1")), delimiter=";")
    faltam = [c for c in COLUNAS if c not in (leitor.fieldnames or [])]
    if faltam:
        raise ConectorErro(f"CVM: colunas ausentes no CSV (formato mudou?): {faltam}")
    melhor: dict[tuple, dict] = {}
    versoes: dict[tuple, set] = {}
    for r in leitor:
        if (cd_cvm and r["CD_CVM"].lstrip("0") != str(cd_cvm).lstrip("0")) or (cnpj and r["CNPJ_CIA"] != cnpj):
            continue
        if r["ORDEM_EXERC"] != "ÚLTIMO":
            continue
        chave = (r["CNPJ_CIA"], r["DT_REFER"], r["CD_CONTA"])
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
        linhas.append({"cnpj": r["CNPJ_CIA"], "companhia": r["DENOM_CIA"], "data_ref": r["DT_REFER"],
                       "conta": r["CD_CONTA"], "descricao": r["DS_CONTA"], "valor_publicado": bruto,
                       "escala": r["ESCALA_MOEDA"], "valor_reais": bruto * fator if fator else None,
                       "versao": int(r["VERSAO"]), "versoes_vistas": sorted(versoes[chave])})
    av = []
    if any(len(l["versoes_vistas"]) > 1 for l in linhas):
        av.append("reapresentacao_detectada")
    if any(l["valor_reais"] is None for l in linhas):
        av.append("escala_desconhecida")
    datas = sorted({l["data_ref"] for l in linhas})
    agora = agora or agora_utc()
    ev = evidencia(id_evidencia, origem=URL_DFP.format(ano=ano), grupo="cvm",
                   titulo=f"CVM DFP {ano} — {demonstracao} {'consolidada' if consolidado else 'individual'} — {linhas[0]['companhia']}",
                   publicado_em=datas[-1], capturado_em=agora, periodo_referencia=f"exercício {datas[0]} a {datas[-1]}",
                   unidade=f"R$ ({linhas[0]['escala'].lower()})", metodologia="CVM/Dados Abertos, DFP; maior VERSAO por conta",
                   revisao="reapresentações: " + ("sim, ver versoes_vistas" if av else "nenhuma nas linhas lidas"))
    return {"demonstracao": demonstracao, "linhas": linhas, "avisos": av, "evidencia": ev}


def conta(resultado: dict, cd_conta: str, data_ref: str | None = None) -> dict | None:
    """Linha de uma conta (ex.: '3.01'). Sem data_ref, devolve a mais recente."""
    cand = [l for l in resultado["linhas"] if l["conta"] == cd_conta and (data_ref is None or l["data_ref"] == data_ref)]
    return max(cand, key=lambda l: l["data_ref"]) if cand else None
