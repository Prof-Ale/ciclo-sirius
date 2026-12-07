"""Independência, autoridade e atualidade de fontes (suficiencia-evidencia.md).

Escolhas declaradas:
- fontes com o mesmo grupo_origem (normalizado) contam como UMA só;
- autoridade: primaria=3 (CVM, BCB, IBGE, B3, RI protocolado, Diário Oficial); empresa=2 (comunicação da
  companhia fora de documento primário); imprensa_especializada e analista=2; imprensa=1; usuario=1; opiniao=0;
- independência: 0 uma fonte; 1 duas ou mais fontes da mesma origem; 2 dois grupos independentes;
  3 três ou mais grupos, ou fonte primária + outro grupo independente;
- atualidade: idade da fonte mais recente vs. validade do tipo de dado (<=50% da validade: 3; <=100%: 2; <=200%: 1; senão 0).
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Any

from .common import FonteInvalida, envelope, parse_data, parse_datetime

MOTOR = "source_validator"
TIPOS = {"primaria": 3, "empresa": 2, "imprensa_especializada": 2, "analista": 2, "imprensa": 1,
         "usuario": 1, "opiniao": 0}
VALIDADE_DIAS = {"cotacao": 1, "noticia": 7, "macro": 35, "balanco": 100, "relatorio_banco": 30}
SELOS = ["sem_dado_confiavel", "baixa", "media", "alta"]


def _norm(s: str) -> str:
    """Normaliza o grupo de origem: sem acento, minúsculas, espaços únicos ('Agência  A' == 'agencia a')."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento.strip().lower())


def validar_fontes(fontes: list[dict], data_referencia: Any, tipo_dado: str = "noticia", *,
                   estrito: bool = False, janela_horas: float | None = None) -> dict:
    if tipo_dado not in VALIDADE_DIAS:
        raise ValueError(f"tipo_dado deve ser um de {sorted(VALIDADE_DIAS)}")
    if janela_horas is not None and janela_horas <= 0:
        raise ValueError("janela_horas deve ser positiva")
    ref = parse_data(data_referencia)
    ref_dt: datetime | None = None
    if isinstance(data_referencia, datetime):
        ref_dt = data_referencia
    elif isinstance(data_referencia, str) and ("T" in data_referencia or " " in data_referencia.strip()):
        try:
            ref_dt = parse_datetime(data_referencia)
        except Exception:
            ref_dt = None
    validade = VALIDADE_DIAS[tipo_dado]
    av: list[str] = []
    rejeitadas: list[dict] = []
    nao_encontradas: list[str] = []
    grupos: dict[str, list[str]] = {}
    melhor_aut: dict[str, int] = {}
    idades: list[int] = []
    fora_janela_horas: list[str] = []
    vistos: set[str] = set()
    for f in fontes:
        fid = str(f.get("id", "?"))
        motivo = None
        if not re.fullmatch(r"S[0-9]+", fid):
            motivo = "id_invalido"
        elif fid in vistos:
            motivo = "id_duplicado"
        elif f.get("tipo_fonte") not in TIPOS:
            motivo = "tipo_fonte_invalido"
        elif not str(f.get("origem", "")).strip():
            motivo = "sem_origem"
        elif not str(f.get("grupo_origem", "")).strip():
            motivo = "sem_grupo_origem"
        else:
            try:
                pub = parse_data(f.get("publicado_em"))
                cap = parse_datetime(f.get("capturado_em"))
            except Exception:
                motivo = "data_invalida"
            else:
                if pub > ref:
                    motivo = "publicada_apos_data_referencia"
                elif cap.date() < pub:
                    motivo = "captura_anterior_a_publicacao"
        if motivo:
            rejeitadas.append({"id": fid, "motivo": motivo})
            continue
        vistos.add(fid)
        if f.get("encontrado") is False:
            nao_encontradas.append(fid)
            continue
        g = _norm(f["grupo_origem"])
        grupos.setdefault(g, []).append(fid)
        melhor_aut[g] = max(melhor_aut.get(g, 0), TIPOS[f["tipo_fonte"]])
        idade_dias = (ref - pub).days
        idades.append(idade_dias)
        if idade_dias > validade:
            av.append(f"fonte_vencida:{fid}")
        if janela_horas is not None:
            excedeu = False
            per = f.get("periodo_referencia")
            if ref_dt is not None and isinstance(per, str) and ("T" in per or ":" in per):
                try:
                    pub_dt = parse_datetime(per)
                    if (pub_dt.tzinfo is None) == (ref_dt.tzinfo is None):
                        excedeu = (ref_dt - pub_dt).total_seconds() > janela_horas * 3600.0
                except Exception:
                    excedeu = idade_dias * 24.0 > janela_horas
            else:
                excedeu = idade_dias * 24.0 > janela_horas
            if excedeu:
                fora_janela_horas.append(fid)
                av.append(f"fora_da_janela_horas:{fid}")
    if rejeitadas:
        av.append("fonte_rejeitada")
        if estrito:
            raise FonteInvalida("; ".join(f"{r['id']}: {r['motivo']}" for r in rejeitadas))
    if fora_janela_horas and estrito:
        raise FonteInvalida("notícia(s) acima da janela configurada: " + ", ".join(fora_janela_horas))
    n_fontes = sum(len(v) for v in grupos.values())
    n_grupos = len(grupos)
    tem_primaria = any(a == 3 for a in melhor_aut.values())
    if n_grupos == 0:
        indep = 0
    elif n_grupos == 1:
        indep = 1 if n_fontes >= 2 else 0
    elif n_grupos >= 3 or tem_primaria:
        indep = 3
    else:
        indep = 2
    aut = max(melhor_aut.values(), default=0)
    if not idades:
        atu = 0
    elif janela_horas is not None and len(fora_janela_horas) == n_fontes:
        atu = 0
    else:
        idade = min(idades)
        atu = 3 if idade <= validade * 0.5 else 2 if idade <= validade else 1 if idade <= validade * 2 else 0
    valor = {"grupos": grupos, "fontes_validas": n_fontes, "grupos_independentes": n_grupos,
             "autoridade": aut, "independencia": indep, "atualidade": atu,
             "rejeitadas": rejeitadas, "nao_encontradas": nao_encontradas,
             "validade_dias": validade}
    if janela_horas is not None:
        valor["janela_horas"] = janela_horas
        valor["fora_da_janela_horas"] = fora_janela_horas
    params: dict[str, Any] = {"tipo_dado": tipo_dado}
    if janela_horas is not None:
        params["janela_horas"] = janela_horas
    return envelope(MOTOR, ref, "agrupamento por origem; autoridade, independência e atualidade (0-3)",
                    "pontos 0-3", n_fontes, valor, av, params)


def selo(notas: dict[str, int], tipo: str = "essencial", encontrado: bool = True) -> dict:
    """Selo derivado das seis notas e suficiência da afirmação (suficiencia-evidencia.md)."""
    if not encontrado:
        return {"selo": "sem_dado_confiavel", "suficiente": False, "motivos": ["nao_encontrado"]}
    dims = ["autoridade", "independencia", "atualidade", "relevancia", "consistencia", "contraditorio"]
    n = {d: int(notas[d]) for d in dims}
    sem_ctr = [n[d] for d in dims if d != "contraditorio"]
    todas = [n[d] for d in dims]
    m = sum(todas) / 6.0
    ctr_ok = n["contraditorio"] >= 1 or tipo == "sustentacao"
    base_ok = min(sem_ctr) >= 1
    if all(x >= 2 for x in todas) and n["autoridade"] == 3:
        s = "alta"
    elif min(todas if tipo != "sustentacao" else sem_ctr) >= 1 and m >= 2:
        s = "media"
    else:
        s = "baixa"
    motivos: list[str] = []  # regra 4 (uma fonte só nunca é "alta") já decorre de exigir todas as dimensões >= 2
    if tipo == "essencial":
        ok = (n["autoridade"] >= 2 and n["atualidade"] >= 2 and n["relevancia"] >= 2
              and (n["independencia"] >= 2 or n["autoridade"] == 3) and n["contraditorio"] >= 1)
        if not ok:
            motivos.append("essencial_abaixo_do_limiar")
    elif tipo == "sustentacao":
        ok = m >= 1.5 and min(sem_ctr) >= 1
        if not ok:
            motivos.append("sustentacao_abaixo_do_limiar")
    else:
        ok = True
    return {"selo": s, "suficiente": bool(ok), "motivos": motivos, "media": m}


def ordem_selo(s: str) -> int:
    return SELOS.index(s)
