"""Painel Web Local Zero-Dependência do CICLO Sirius 3.2.2 (http://127.0.0.1:8765).

Usa apenas a biblioteca padrão do Python (http.server, json, urllib.parse, webbrowser, threading, secrets).
Permite ao usuário leigo rodar Radar 24h, Termômetro Semanal B3, Análise Completa (B3 + CVM),
Tradutor de Economês, exportação HTML, cópia para o Gemini, Salvar no Histórico e Pós-Mortem sem abrir terminal.

Segurança local (CSRF/loopback):
  O cabeçalho `X-CICLO-Token` utiliza um token criptográfico aleatório gerado por instância do servidor
  (`secrets.token_urlsafe(32)`), injetado no HTML servido em `GET /` e validado em tempo constante
  (`secrets.compare_digest`) junto à verificação estrita de `Origin`/`Referer` para proteger o loopback
  (`127.0.0.1` / `localhost`) contra requisições cross-origin.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import secrets
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import audit_engine, cli, memory_engine, quant_engine, report_engine
from .common import CicloErro, VERSAO_MOTORES, json_seguro, obter_versao_produto
from .connectors import b3_cotacoes

ROOT = Path(__file__).resolve().parent.parent
ORIGENS_PERMITIDAS = ("http://127.0.0.1:8765", "http://localhost:8765")
_CSRF_TOKEN_PADRAO = secrets.token_urlsafe(32)
ESTADOS_PRE_CHECAGEM = {"VERIFICADO NO MOTOR", "FALHOU", "PENDENTE DE AGENTE", "NÃO SE APLICA"}
TITULO_PRE_CHECAGEM = (
    "Pré-checagem Automatizada dos Motores "
    "(Não substitui a Auditoria Adversarial de 10 Ataques do Agente)"
)
ESPECIALISTAS_MAP: dict[str, tuple[str, str]] = {
    "auto": ("Detecção automática", ""),
    "bancos-seguradoras": ("Bancos e Seguradoras", "bancos-seguradoras.md"),
    "varejo-consumo": ("Varejo e Consumo", "varejo-consumo.md"),
    "commodities-estatais": ("Commodities e Estatais", "commodities-estatais.md"),
    "fiis": ("Fundos Imobiliários (FIIs)", "fiis.md"),
    "etfs-bdrs": ("ETFs e BDRs", "etfs-bdrs.md"),
}

_BANCOS = {"ITUB4", "ITUB3", "BBDC4", "BBDC3", "BBAS3", "SANB11", "BPAC11", "BBSE3", "CXSE3"}
_VAREJO = {"MGLU3", "LREN3", "RADL3", "BHIA3", "ASAI3", "AMER3", "PETZ3", "SOMA3"}
_COMMODITIES = {"PETR4", "PETR3", "VALE3", "SUZB3", "GGBR4", "CSNA3", "USIM5", "PRIO3", "CMIG4", "ELET3", "CPLE6"}

CESTA_B3_30: tuple[str, ...] = (
    "VALE3", "PETR4", "ITUB4", "BBDC4", "BBAS3", "WEGE3", "ABEV3", "RENT3", "B3SA3", "ITSA4",
    "ELET3", "SUZB3", "GGBR4", "RDOR3", "RADL3", "RAIL3", "PRIO3", "EQTL3", "SBSP3", "VIVT3",
    "LREN3", "MGLU3", "HAPV3", "CSAN3", "JBSS3", "EMBR3", "TOTS3", "UGPA3", "CMIG4", "CPLE6",
)
CACHE_RANKING_TTL_SEG = 900
_RANKING_CACHE_LOCK = threading.Lock()
_RANKING_CACHE: dict[str, Any] = {"ts": 0.0, "payload": None}


def calcular_ranking_semanal(
    *,
    cesta: tuple[str, ...] = CESTA_B3_30,
    janela_pregoes: int = 5,
    fetch_b3: Any = None,
    series_por_ticker: dict[str, list[dict[str, Any]]] | None = None,
    usar_cache: bool = True,
    forcar: bool = False,
    agora_mono: Any = None,
) -> dict[str, Any]:
    """Calcula as 10 maiores altas e 10 maiores quedas (5 pregões) sobre a cesta fixa de 30 ações líquidas da B3."""
    relogio = agora_mono or time.monotonic
    pode_cache = usar_cache and not forcar and fetch_b3 is None and series_por_ticker is None and cesta == CESTA_B3_30
    if pode_cache:
        with _RANKING_CACHE_LOCK:
            cached = _RANKING_CACHE.get("payload")
            if cached is not None and (relogio() - float(_RANKING_CACHE.get("ts", 0.0))) < CACHE_RANKING_TTL_SEG:
                copia = dict(cached)
                copia["cache_hit"] = True
                return copia

    def _avaliar_ticker(tk: str) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
        try:
            if series_por_ticker is not None:
                serie = series_por_ticker.get(tk) or []
                if len(serie) < 2:
                    raise ValueError("série insuficiente no mock")
                serie_limpa = [{"data": p["data"], "valor": float(p.get("fechamento", p.get("valor")))} for p in serie]
                ultima_data = str(serie[-1]["data"])
                ultima_cot = float(serie[-1].get("fechamento", serie[-1].get("valor")))
            else:
                dados = b3_cotacoes.serie_historica(tk, pregoes=max(15, janela_pregoes + 5), fetch=fetch_b3)
                serie = dados.get("serie") or []
                if len(serie) < 2:
                    raise ValueError("série histórica insuficiente")
                serie_limpa = [{"data": p["data"], "valor": float(p["fechamento"])} for p in serie]
                uc = dados.get("ultima_cotacao") or {}
                ultima_data = str(uc.get("data") or serie[-1]["data"])
                ultima_cot = float(uc.get("preco") or serie[-1]["fechamento"])
            ret = quant_engine.calcular_retorno(serie_limpa, janela=janela_pregoes)
            return {
                "ticker": tk,
                "cotacao": round(ultima_cot, 2),
                "data": ultima_data,
                "variacao_5p_pct": round(float(ret["valor"]), 2),
                "pregoes_usados": int(ret.get("amostra", janela_pregoes)),
            }, None
        except Exception as exc:  # noqa: BLE001
            return None, {"ticker": tk, "erro": str(exc)}

    itens: list[dict[str, Any]] = []
    falhas: list[dict[str, str]] = []
    if series_por_ticker is not None or fetch_b3 is not None:
        for tk in cesta:
            ok, err = _avaliar_ticker(tk)
            if ok is not None:
                itens.append(ok)
            elif err is not None:
                falhas.append(err)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            for ok, err in pool.map(_avaliar_ticker, cesta):
                if ok is not None:
                    itens.append(ok)
                elif err is not None:
                    falhas.append(err)

    ordenados_desc = sorted(itens, key=lambda x: (-x["variacao_5p_pct"], x["ticker"]))
    ordenados_asc = sorted(itens, key=lambda x: (x["variacao_5p_pct"], x["ticker"]))
    payload = {
        "cesta_nome": "30 ações mais líquidas da B3 (cesta fixa e transparente)",
        "cesta_total": len(cesta),
        "cesta_tickers": list(cesta),
        "ativos_consultados": len(itens),
        "janela_pregoes": janela_pregoes,
        "cache_ttl_segundos": CACHE_RANKING_TTL_SEG,
        "cache_hit": False,
        "atualizado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "maiores_altas": ordenados_desc[:10],
        "maiores_quedas": ordenados_asc[:10],
        "falhas": falhas,
        "aviso_regulatorio": (
            f"Termômetro calculado sobre cesta fixa de {len(cesta)} ações líquidas da B3 "
            f"(retorno acumulado nos últimos {janela_pregoes} pregões via Yahoo Finance — fonte secundária de mercado). "
            "Oscilação semanal passada não constitui recomendação de compra ou venda nem promessa de retorno futuro."
        ),
    }
    if pode_cache:
        with _RANKING_CACHE_LOCK:
            _RANKING_CACHE["ts"] = relogio()
            _RANKING_CACHE["payload"] = payload
    return payload


def detectar_especialista(ticker: str, escolha: str = "auto") -> dict[str, str]:
    info = cli.carregar_especialista(ticker, escolha)
    chave = info["slug"]
    arquivo_rel = info.get("arquivo") or ""
    arquivo = Path(arquivo_rel).name if arquivo_rel else ""
    guia_path = ROOT / arquivo_rel if arquivo_rel else None
    resumo = info.get("aviso", "")
    if guia_path and guia_path.is_file():
        linhas = [l.strip() for l in guia_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        resumo = " ".join(linhas[1:4])[:280]
    return {"chave": chave, "slug": chave, "titulo": info["titulo"], "arquivo": arquivo, "resumo": resumo}


def pre_checagem_motores(bundle: dict[str, Any]) -> dict[str, Any]:
    """Executa verificações estruturais reais com audit_engine sem simular parecer do auditor adversarial."""
    modo = str(bundle.get("modo") or "radar").lower()
    itens: list[dict[str, str]] = []

    # 1. Cotação do ativo ou benchmark via audit_engine.auditar_cotacao
    alvo = bundle.get("ativo") or bundle.get("benchmark_ibov") or {}
    uc = alvo.get("ultima_cotacao") if isinstance(alvo, dict) else None
    if isinstance(uc, dict) and uc.get("preco") and uc.get("data"):
        cot_payload = {
            "ticker": alvo.get("ticker", "^BVSP"),
            "preco": float(uc["preco"]),
            "data": str(uc["data"]),
            "horario": uc.get("horario"),
        }
        ref_data = str(bundle.get("capturado_em") or uc["data"])[:10]
        aud_cot = audit_engine.auditar_cotacao(cot_payload, data_referencia=ref_data)["valor"]
        erros_cot = [a for a in aud_cot["achados"] if a["gravidade"] == "erro"]
        st_cot = "FALHOU" if erros_cot else "VERIFICADO NO MOTOR"
        obs_cot = (
            "; ".join(a["mensagem"] for a in erros_cot)
            if erros_cot
            else f"Cotação coerente ({uc['data']} {uc.get('horario') or 'sem horário'}); confiança {aud_cot['confianca_leitura']}."
        )
        itens.append({"codigo": "M1", "item": "Coerência e timestamp da cotação (audit_engine)", "status": st_cot, "nota": obs_cot})
    else:
        itens.append({"codigo": "M1", "item": "Coerência e timestamp da cotação (audit_engine)", "status": "FALHOU", "nota": "Cotação ausente no pacote."})

    # 2. Validação de independência e atualidade de fontes (source_validator)
    vf = (bundle.get("validacao_fontes_geral") or {}).get("valor") or {}
    if vf.get("fontes_validas", 0) > 0:
        itens.append({
            "codigo": "M2",
            "item": "Validação de fontes e independência (source_validator)",
            "status": "VERIFICADO NO MOTOR",
            "nota": f"{vf.get('fontes_validas')} fonte(s) em {vf.get('grupos_independentes')} grupo(s) independente(s); autoridade {vf.get('autoridade')}/3.",
        })
    else:
        itens.append({"codigo": "M2", "item": "Validação de fontes e independência (source_validator)", "status": "FALHOU", "nota": "Nenhuma fonte válida registrada."})

    # 3. Cálculos quantitativos (quant_engine)
    if modo == "completo":
        q = bundle.get("quant") or {}
        ok_q = [k for k, v in q.items() if isinstance(v, dict) and v.get("motor") == "quant_engine"]
        itens.append({
            "codigo": "M3",
            "item": "Cálculos quantitativos determinísticos (quant_engine)",
            "status": "VERIFICADO NO MOTOR" if ok_q else "FALHOU",
            "nota": f"{len(ok_q)} métrica(s) verificada(s) por motor." if ok_q else "Nenhuma métrica quantitativa calculada.",
        })
    else:
        itens.append({"codigo": "M3", "item": "Cálculos quantitativos determinísticos (quant_engine)", "status": "NÃO SE APLICA", "nota": "Modo Radar foca macro, benchmark e notícias 24h."})

    # 4. Demonstrativo primário CVM (ITR/DFP)
    if modo == "completo":
        cvm = bundle.get("cvm")
        if isinstance(cvm, dict) and cvm.get("origem_primaria"):
            itens.append({
                "codigo": "M4",
                "item": "Demonstrativo primário CVM (cvm_dados + fundamental_engine)",
                "status": "VERIFICADO NO MOTOR",
                "nota": f"CVM {cvm.get('tipo_doc')} {cvm.get('ano')} ({cvm.get('exercicio')}) carregado.",
            })
        else:
            itens.append({
                "codigo": "M4",
                "item": "Demonstrativo primário CVM (cvm_dados + fundamental_engine)",
                "status": "FALHOU",
                "nota": "Sem demonstrativo primário CVM anexado (marque 'Incluir CVM').",
            })
    else:
        itens.append({"codigo": "M4", "item": "Demonstrativo primário CVM (cvm_dados + fundamental_engine)", "status": "NÃO SE APLICA", "nota": "Modo Radar não analisa balanço individual."})

    # 4.5. Regra F21 do especialista setorial (quando aplicável)
    esp = bundle.get("especialista_aplicado")
    if isinstance(esp, dict) and esp.get("slug") == "especialista-nao-identificado":
        itens.append({
            "codigo": "M5",
            "item": "Conformidade setorial F21 (Especialista não identificado)",
            "status": "NÃO SE APLICA",
            "nota": "Ativo não mapeado automaticamente (modo neutro). Selecione um especialista setorial para aplicar a regra F21.",
        })
    elif isinstance(esp, dict) and isinstance(esp.get("validacao_f21"), dict):
        v21 = esp["validacao_f21"]
        itens.append({
            "codigo": "M5",
            "item": f"Conformidade setorial F21 ({esp.get('titulo', esp.get('slug', ''))})",
            "status": "VERIFICADO NO MOTOR" if v21.get("consistente", True) else "FALHOU",
            "nota": (
                "; ".join(a["mensagem"] for a in v21.get("achados", []))
                if not v21.get("consistente", True)
                else f"Guia {esp.get('arquivo', '')} (sha256: {(esp.get('sha256') or '')[:12]}) sem violação F21."
            ),
        })

    # 5. Auditoria adversarial de 10 ataques (A1 a A10) — SEMPRE pendente de agente sem parecer_auditor validado
    itens.append({
        "codigo": "A1–A10",
        "item": "Auditoria Adversarial de 10 Ataques (ciclo-auditor)",
        "status": "PENDENTE DE AGENTE",
        "nota": "Apenas o agente ciclo-auditor com busca real de contraevidência (A1) e schema validado pode emitir parecer final.",
    })

    return {
        "titulo": TITULO_PRE_CHECAGEM,
        "parecer_auditor_valido": False,
        "estado_exibido": "PROVISÓRIO",
        "itens": itens,
    }


def _validar_csrf(
    headers: dict[str, str] | None,
    *,
    token_esperado: str = _CSRF_TOKEN_PADRAO,
    origens_permitidas: tuple[str, ...] = ORIGENS_PERMITIDAS,
) -> str | None:
    """Valida Origin/Referer local e token criptográfico X-CICLO-Token em rotas POST. Retorna erro ou None."""
    norm = {str(k).lower(): str(v).strip() for k, v in (headers or {}).items()}
    token_enviado = norm.get("x-ciclo-token") or ""
    if not token_enviado or not secrets.compare_digest(token_enviado, token_esperado):
        return "cabeçalho obrigatório 'X-CICLO-Token' ausente ou inválido"
    origem = norm.get("origin") or ""
    referer = norm.get("referer") or ""
    if not origem and not referer:
        return "cabeçalho Origin ou Referer local obrigatório em mutações POST"
    if origem.lower() == "null":
        return "Origin 'null' rejeitado em mutações POST"
    permitidas = tuple(o.rstrip("/") for o in origens_permitidas)
    if origem:
        if origem.rstrip("/") not in permitidas:
            return f"Origin não permitido: {origem}"
    else:
        parsed_ref = urllib.parse.urlparse(referer)
        ref_origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}".rstrip("/") if parsed_ref.scheme and parsed_ref.netloc else ""
        if ref_origin not in permitidas:
            return f"Referer não permitido: {referer}"
    return None


PAGINA_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Painel CICLO Sirius __VERSAO_PRODUTO__</title>
<style>
  :root {
    --bg: #f4f7fb; --card: #ffffff; --text: #1b2430; --muted: #5a6778; --border: #dce3ec;
    --accent: #1d4ed8; --ok: #15803d; --ok-bg: #dcfce7; --warn: #b45309; --warn-bg: #fef3c7;
    --err: #b91c1c; --err-bg: #fee2e2; --simples-bg: #eff6ff; --simples-border: #3b82f6;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
         background: var(--bg); color: var(--text); line-height: 1.5; }
  .topbar { background: #0f172a; color: #fff; padding: 14px 24px; display: flex; flex-wrap: wrap;
            justify-content: space-between; align-items: center; gap: 12px; }
  .topbar h1 { margin: 0; font-size: 1.2rem; }
  .topbar small { color: #94a3b8; font-size: 0.85rem; }
  .wrap { max-width: 1080px; margin: 20px auto; padding: 0 18px 40px; }
  .tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  .tab { cursor: pointer; border: 1px solid var(--border); background: #fff; color: var(--text);
         padding: 10px 16px; border-radius: 10px; font-weight: 600; font-size: 0.92rem; }
  .tab.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .panel { display: none; }
  .panel.active { display: block; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px;
          padding: 18px 20px; margin-bottom: 16px; box-shadow: 0 2px 8px rgba(0,0,0,0.03);
          min-width: 0; max-width: 100%; overflow: hidden; overflow-wrap: anywhere; box-sizing: border-box; }
  .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  input[type=text], select { padding: 9px 12px; border: 1px solid var(--border); border-radius: 8px; font-size: 0.95rem; }
  button.btn { cursor: pointer; border: 1px solid var(--accent); background: var(--accent); color: #fff;
               padding: 9px 15px; border-radius: 8px; font-weight: 600; font-size: 0.9rem; }
  button.btn-sec { background: #fff; color: var(--accent); }
  button.btn:disabled { opacity: 0.6; cursor: wait; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr)); gap: 14px; margin-top: 12px; }
  .ranking-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 360px), 1fr)); gap: 14px; margin-top: 12px; }
  .ranking-grid > * { min-width: 0; max-width: 100%; overflow: hidden; box-sizing: border-box; }
  .grid > *, .ind { min-width: 0; max-width: 100%; overflow: hidden; overflow-wrap: anywhere; box-sizing: border-box; }
  .ind { border: 1px solid var(--border); border-radius: 10px; padding: 14px; background: #fcfdff;
         display: flex; flex-direction: column; gap: 6px; }
  .ind-titulo { color: var(--muted); font-size: 0.78rem; font-weight: 700; text-transform: uppercase;
                letter-spacing: 0.04em; line-height: 1.3; overflow-wrap: anywhere; }
  .ind-valor-bloco { display: flex; flex-direction: column; gap: 4px; }
  .ind-val { color: #0f172a; font-size: 1.35rem; font-weight: 800; line-height: 1.2; overflow-wrap: anywhere; }
  .ind-sub { font-size: 0.84rem; color: #334155; line-height: 1.4; overflow-wrap: anywhere; }
  .ind-badges { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }
  .sub-badge { display: inline-block; padding: 2px 8px; border-radius: 6px; background: #f1f5f9;
               border: 1px solid var(--border); font-size: 0.8rem; color: #334155; }
  .simples-box { margin: 2px 0 0; padding: 8px 10px; background: var(--simples-bg); border-left: 4px solid var(--simples-border); border-radius: 6px; font-size: 0.9rem; }
  .tecnico-box { margin: 6px 0 0; font-size: 0.84rem; color: var(--muted); }
  body.modo-simples .tecnico-box { display: none; }
  body.modo-tecnico .simples-box { opacity: 0.72; }
  table { width: 100%; border-collapse: collapse; font-size: 0.9rem; margin-top: 8px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { background: #f8fafc; }
  .badge { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }
  .b-ok { background: var(--ok-bg); color: var(--ok); }
  .b-warn { background: var(--warn-bg); color: var(--warn); }
  .b-err { background: var(--err-bg); color: var(--err); }
  .update-bar { display: none; background: #eff6ff; border: 1px solid #93c5fd; color: #1e3a8a;
                padding: 10px 14px; border-radius: 10px; margin-bottom: 14px; font-size: 0.92rem; }
  .muted { color: var(--muted); font-size: 0.88rem; }
  .aviso { font-size: 0.82rem; color: var(--muted); padding: 12px 16px; background: #e2e8f0; border-radius: 10px; }
</style>
</head>
<body class="modo-simples">
<div class="topbar">
  <div>
    <h1>CICLO Sirius __VERSAO_PRODUTO__ — Painel Local</h1>
    <small>Apoio à decisão · Cotações via Yahoo Finance — fonte secundária; dados oficiais BCB/CVM/IBGE · Motores v__VERSAO_MOTORES__</small>
  </div>
  <div class="row">
    <button id="btn-modo" class="btn btn-sec" type="button">Modo Simples / Modo Técnico</button>
    <button id="btn-glossario" class="btn btn-sec" type="button">Dicionário Rápido de Termos</button>
  </div>
</div>

<div class="wrap">
  <div id="update-bar" class="update-bar"></div>
  <div id="glossario-box" class="card" style="display:none;">
    <div class="row" style="justify-content:space-between; margin-bottom:8px;">
      <strong>Dicionário Rápido de Termos (Tradutor de Economês)</strong>
      <input id="busca-dic" type="text" placeholder="Buscar termo (ex.: Selic, Beta, P/VP, EBITDA)..." style="min-width:280px;" />
    </div>
    <ul id="lista-dic" style="margin:0; padding-left:18px;"></ul>
  </div>

  <div class="tabs">
    <button class="tab active" data-tab="radar" type="button">1. Radar de Notícias 24h</button>
    <button class="tab" data-tab="ativo" type="button">2. Análise Completa (B3 + CVM)</button>
    <button class="tab" data-tab="historico" type="button">3. Histórico e Pós-Mortem</button>
  </div>

  <section id="tab-radar" class="panel active">
    <div class="card">
      <div class="row">
        <button id="btn-radar" class="btn" type="button">Rodar Radar 24h</button>
        <button id="btn-ranking" class="btn btn-sec" type="button">Ver 10 Maiores Altas e 10 Maiores Quedas da Semana</button>
        <span id="radar-status" class="muted">Clique para buscar Selic, IPCA, Dólar, Ibovespa e notícias das últimas 24h.</span>
      </div>
    </div>
    <div id="ranking-out"></div>
    <div id="radar-out"></div>
  </section>

  <section id="tab-ativo" class="panel">
    <div class="card">
      <div class="row">
        <input id="inp-ticker" type="text" value="MGLU3" placeholder="Ex.: MGLU3, PETR4, ITUB4" />
        <select id="sel-esp">
          <option value="auto">Especialista: Detecção automática</option>
          <option value="varejo-consumo">Varejo e Consumo</option>
          <option value="bancos-seguradoras">Bancos e Seguradoras</option>
          <option value="commodities-estatais">Commodities e Estatais</option>
          <option value="fiis">Fundos Imobiliários (FIIs)</option>
          <option value="etfs-bdrs">ETFs e BDRs</option>
        </select>
        <label class="muted"><input id="chk-cvm" type="checkbox" checked /> Incluir CVM (ITR/DFP)</label>
        <button id="btn-analisar" class="btn" type="button">Analisar Ativo</button>
        <button id="btn-export-html" class="btn btn-sec" type="button" disabled>Exportar HTML</button>
        <button id="btn-salvar-hist" class="btn btn-sec" type="button" disabled>Salvar no Histórico</button>
        <button id="btn-copiar" class="btn btn-sec" type="button" disabled>Copiar resumo para o Gemini</button>
      </div>
      <div id="ativo-status" class="muted" style="margin-top:8px;">Pronto para consultar B3, BCB, CVM e notícias filtradas.</div>
    </div>
    <div id="ativo-out"></div>
  </section>

  <section id="tab-historico" class="panel">
    <div class="card">
      <div class="row">
        <button id="btn-hist" class="btn" type="button">Atualizar Histórico (ciclo_memoria.db)</button>
        <span id="hist-status" class="muted">Fichas salvas são imutáveis; rode Pós-Mortem com 1 clique.</span>
      </div>
    </div>
    <div id="hist-out"></div>
    <div id="pm-out"></div>
  </section>

  <div class="aviso">
    <p style="margin:0 0 6px;"><strong>Proveniência dos dados:</strong> Cotações via Yahoo Finance — fonte secundária; dados oficiais BCB/CVM/IBGE.</p>
    <strong>Aviso obrigatório:</strong> Esta análise é informativa e educacional, baseada em dados públicos até a data indicada. Não é recomendação de compra ou venda, nem promessa de rentabilidade.
  </div>
</div>

<script>
const CSRF_TOKEN = "__CSRF_TOKEN__";
let ultimoHtml = "";
let ultimoResumo = "";
let ultimaAnalise = null;

const PRE_CHECAGEM_TITULO = "Pré-checagem Automatizada dos Motores (Não substitui a Auditoria Adversarial de 10 Ataques do Agente)";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}

function escJsonStr(s) {
  const BS = String.fromCharCode(92);
  const QT = String.fromCharCode(34);
  return QT + String(s ?? "")
    .split(BS).join(BS + BS)
    .split(QT).join(BS + QT)
    .split(String.fromCharCode(13)).join(BS + "r")
    .split(String.fromCharCode(10)).join(BS + "n")
    .split(String.fromCharCode(9)).join(BS + "t") + QT;
}

function serializarPayloadPlano(obj) {
  return "{" + Object.entries(obj).map(([k, v]) => {
    const val = typeof v === "number" && Number.isFinite(v) ? String(v) : (v === null || v === undefined ? "null" : escJsonStr(v));
    return escJsonStr(k) + ":" + val;
  }).join(",") + "}";
}

document.querySelectorAll(".tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    if (btn.dataset.tab === "historico") carregarHistorico();
  });
});

document.getElementById("btn-modo").addEventListener("click", () => {
  const b = document.body;
  if (b.classList.contains("modo-simples")) { b.classList.remove("modo-simples"); b.classList.add("modo-tecnico"); }
  else { b.classList.remove("modo-tecnico"); b.classList.add("modo-simples"); }
});

const GLOSSARIO_TERMOS = [
  ["Selic", "Taxa básica de juros definida pelo Copom (Banco Central); influencia o custo do crédito e o retorno da renda fixa."],
  ["IPCA", "Inflação oficial medida pelo IBGE; mostra quanto o custo de vida médio variou no período."],
  ["P/VP", "Preço sobre Valor Patrimonial: compara o valor na bolsa com o patrimônio contábil líquido da empresa ou FII."],
  ["EBITDA", "Lucro operacional antes de juros, impostos, depreciação e amortização; aproxima a geração de caixa da operação."],
  ["Alavancagem (Dívida Líquida/EBITDA)", "Quantos períodos de geração operacional de caixa seriam necessários para pagar a dívida descontando o caixa."],
  ["Fluxo de Caixa Livre (FCL)", "Dinheiro que sobra no caixa depois de custos, impostos e investimentos para manter o negócio."],
  ["Volatilidade", "Tamanho dos solavancos do preço no tempo; quanto maior, mais fortes as oscilações."],
  ["Beta", "Sensibilidade da ação frente ao Ibovespa; acima de 1 indica oscilações historicamente maiores que a média da bolsa."],
  ["Drawdown", "Maior queda acumulada de um topo até um fundo na janela analisada, mostrando o risco de recuo temporário."],
  ["ROE", "Retorno sobre Patrimônio Líquido: quanto de lucro líquido a empresa gerou para cada R$ 100 de capital próprio."],
  ["RSI / MACD", "Termômetros de ritmo e tendência dos preços recentes; ajudam a ler força ou desaceleração sem prever o futuro."],
  ["Basileia / PDD", "Métricas próprias de bancos: colchão regulatório de capital (Basileia) e reserva para calotes (PDD)."]
];
function renderGlossario(filtro = "") {
  const q = filtro.trim().toLowerCase();
  const ul = document.getElementById("lista-dic");
  const filtrados = GLOSSARIO_TERMOS.filter(([t, d]) => !q || t.toLowerCase().includes(q) || d.toLowerCase().includes(q));
  ul.innerHTML = filtrados.map(([t, d]) => `<li><strong>${esc(t)}:</strong> ${esc(d)}</li>`).join("") || "<li class='muted'>Nenhum termo encontrado.</li>";
}
document.getElementById("btn-glossario").addEventListener("click", () => {
  const box = document.getElementById("glossario-box");
  const abrir = box.style.display === "none";
  box.style.display = abrir ? "block" : "none";
  if (abrir) renderGlossario(document.getElementById("busca-dic").value);
});
document.getElementById("busca-dic").addEventListener("input", e => renderGlossario(e.target.value));

fetch("/api/status").then(r => r.json()).then(d => {
  if (d.atualizacao && d.atualizacao.atualizacao_disponivel && d.atualizacao.mensagem) {
    const bar = document.getElementById("update-bar");
    bar.textContent = "Nova atualização disponível: " + d.atualizacao.mensagem;
    bar.style.display = "block";
  }
}).catch(() => {});

function renderPreChecagem(pre) {
  const itens = (pre && pre.itens) || [];
  const rows = itens.map(it => {
    const st = it.status || "PENDENTE DE AGENTE";
    const cls = st === "VERIFICADO NO MOTOR" ? "b-ok" : (st === "FALHOU" ? "b-err" : "b-warn");
    return `<tr><td><strong>${esc(it.codigo)}</strong></td><td>${esc(it.item)}</td><td><span class="badge ${cls}">${esc(st)}</span></td><td>${esc(it.nota)}</td></tr>`;
  }).join("");
  return `<div class="card"><h3>${esc((pre && pre.titulo) || PRE_CHECAGEM_TITULO)}</h3><p class="muted">Estado do pacote: <strong>PROVISÓRIO</strong> (sem parecer_auditor validado pelo agente).</p><table><thead><tr><th>#</th><th>Verificação</th><th>Status</th><th>Detalhe</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

document.getElementById("btn-radar").addEventListener("click", async () => {
  const st = document.getElementById("radar-status");
  const out = document.getElementById("radar-out");
  st.textContent = "Buscando BCB, Ibovespa e feeds RSS (janela 24h)...";
  try {
    const r = await fetch("/api/radar?janela_horas=24");
    const d = await r.json();
    if (d.erro) throw new Error(d.erro);
    const b = d.bundle;
    const m = b.macro_bcb || {};
    const news = (b.noticias && b.noticias.itens) || [];
    const newsHtml = news.map(n => `<li><strong>${esc(n.titulo)}</strong> <span class="muted">[${esc(n.publicado_em_iso)} · ${esc(n.feed)} / ${esc(n.grupo_origem)}]</span></li>`).join("");
    out.innerHTML = `
      <div class="card">
        <h3>Macro BCB & Benchmark <span class="badge b-warn">PROVISÓRIO</span></h3>
        <p><strong>Selic:</strong> ${esc(m.selic?.ultimo?.valor ?? "-")} % a.a. · <strong>IPCA:</strong> ${esc(m.ipca?.ultimo?.valor ?? "-")} % a.m. · <strong>Dólar:</strong> R$ ${esc(m.dolar?.ultimo?.valor ?? "-")} · <strong>Ibovespa:</strong> ${esc(b.benchmark_ibov?.ultima_cotacao?.preco ?? "-")} pts</p>
      </div>
      <div class="card">
        <h3>Notícias Filtradas nas Últimas 24h (${news.length} selecionadas de ${b.noticias?.total_lidas ?? 0} lidas)</h3>
        <ul>${newsHtml || "<li>Nenhuma notícia na janela de 24h.</li>"}</ul>
      </div>
      ${renderPreChecagem(d.pre_checagem)}
    `;
    st.textContent = "Radar 24h atualizado com sucesso.";
  } catch (e) {
    st.textContent = "Erro: " + e.message;
  }
});

function analisarDaTabela(ticker) {
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
  const tabBtn = document.querySelector('.tab[data-tab="ativo"]');
  if (tabBtn) tabBtn.classList.add("active");
  document.getElementById("tab-ativo").classList.add("active");
  document.getElementById("inp-ticker").value = ticker;
  document.getElementById("sel-esp").value = "auto";
  document.getElementById("btn-analisar").click();
}

function renderTabelaRanking(titulo, itens, clsBadge) {
  const rows = (itens || []).map(it => {
    const varTxt = `${fmtNumBr(it.variacao_5p_pct, 2, true)}%`;
    return `<tr><td><strong>${esc(it.ticker)}</strong></td><td>R$ ${esc(fmtNumBr(it.cotacao))}</td><td><span class="badge ${clsBadge}">${esc(varTxt)}</span></td><td><button class="btn btn-sec" type="button" onclick="analisarDaTabela('${esc(it.ticker)}')">Analisar</button></td></tr>`;
  }).join("");
  return `<div class="ind"><div class="ind-titulo">${esc(titulo)}</div><table><thead><tr><th>Ticker</th><th>Cotação</th><th>5 pregões</th><th>Ação</th></tr></thead><tbody>${rows || "<tr><td colspan='4' class='muted'>Sem dados disponíveis.</td></tr>"}</tbody></table></div>`;
}

document.getElementById("btn-ranking").addEventListener("click", async () => {
  const btn = document.getElementById("btn-ranking");
  const st = document.getElementById("radar-status");
  const out = document.getElementById("ranking-out");
  btn.disabled = true;
  st.textContent = "Calculando Termômetro Semanal B3 (cesta de 30 ações líquidas, 5 pregões)...";
  try {
    const r = await fetch("/api/ranking-semanal");
    const d = await r.json();
    if (d.erro) throw new Error(d.erro);
    const cacheInfo = d.cache_hit ? "cache 15 min" : "atualizado agora";
    out.innerHTML = `
      <div class="card">
        <h3>Termômetro Semanal da B3 — 5 Pregões <span class="badge b-warn">${esc(d.ativos_consultados)}/${esc(d.cesta_total)} ativos · ${esc(cacheInfo)}</span></h3>
        <div class="ranking-grid">
          ${renderTabelaRanking("10 Maiores Altas (5 pregões)", d.maiores_altas, "b-ok")}
          ${renderTabelaRanking("10 Maiores Quedas (5 pregões)", d.maiores_quedas, "b-err")}
        </div>
        <p class="simples-box" style="margin-top:10px;"><strong>Aviso transparente:</strong> ${esc(d.aviso_regulatorio)}</p>
      </div>`;
    st.textContent = "Termômetro Semanal da B3 carregado.";
  } catch (e) {
    st.textContent = "Erro no Termômetro Semanal: " + e.message;
  } finally {
    btn.disabled = false;
  }
});

const ROTULOS = {
  retorno: "Retorno Acumulado",
  volatilidade_anualizada: "Volatilidade Anualizada",
  drawdown: "Drawdown Máximo",
  drawdown_maximo: "Drawdown Máximo",
  beta: "Beta (vs. Ibovespa)",
  sma_21: "SMA 21",
  sma_50: "SMA 50",
  sma_200: "SMA 200",
  rsi_14: "RSI (14)",
  macd: "MACD (12, 26, 9)",
  margens: "Margens Operacionais (CVM)",
  alavancagem: "Alavancagem e Caixa (CVM)",
  roe: "ROE (CVM)",
  p_vp: "P/VP (CVM)"
};

function fmtNumBr(x, casas = 2, sinal = false) {
  if (x === null || x === undefined || Number.isNaN(Number(x))) return "N/D";
  const n = Number(x);
  const pre = sinal && n > 0 ? "+" : "";
  return pre + n.toFixed(casas).replace(".", ",");
}

function fmtMoedaBr(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "N/D";
  const n = Number(v);
  const a = Math.abs(n);
  const s = n < 0 ? "-" : "";
  if (a >= 1e9) return `${s}R$ ${fmtNumBr(a / 1e9)} bi`;
  if (a >= 1e6) return `${s}R$ ${fmtNumBr(a / 1e6)} mi`;
  return `${s}R$ ${fmtNumBr(a)}`;
}

function formatarValorIndicador(indicador, valor, unidade) {
  const chave = String(indicador || "").toLowerCase();
  const un = unidade || "";
  if (valor && typeof valor === "object") {
    if (chave === "drawdown" || chave === "drawdown_maximo" || "drawdown_pct" in valor) {
      return { dest: `${fmtNumBr(valor.drawdown_pct)}%`, sub: `Pico: ${valor.pico ?? "-"} · Vale: ${valor.vale ?? "-"}`, badges: [] };
    }
    if (chave === "macd" || ("macd" in valor && "sinal" in valor)) {
      return { dest: fmtNumBr(valor.macd), sub: `Sinal: ${fmtNumBr(valor.sinal)} · Hist.: ${fmtNumBr(valor.histograma)}`, badges: [] };
    }
    if (chave === "beta" || "beta" in valor) {
      const alfa = Number(valor.alfa_diario || 0) * 100;
      return { dest: fmtNumBr(valor.beta), sub: `R²: ${fmtNumBr(valor.r2)} · Alfa diário: ${fmtNumBr(alfa, 2, true)}%`, badges: [] };
    }
    if (chave === "margens" || "margem_bruta_pct" in valor || "margem_liquida_pct" in valor) {
      const mb = valor.margem_bruta_pct !== null && valor.margem_bruta_pct !== undefined ? `${fmtNumBr(valor.margem_bruta_pct)}%` : "N/D";
      const me = valor.margem_ebit_pct !== null && valor.margem_ebit_pct !== undefined ? `${fmtNumBr(valor.margem_ebit_pct)}%` : "N/D";
      const ml = valor.margem_liquida_pct !== null && valor.margem_liquida_pct !== undefined ? `${fmtNumBr(valor.margem_liquida_pct)}%` : "N/D";
      return { dest: `Líq.: ${ml}`, sub: `Bruta: ${mb} · EBIT: ${me} · Líquida: ${ml}`, badges: [] };
    }
    if (chave === "alavancagem" || "divida_liquida" in valor) {
      const dl = fmtMoedaBr(valor.divida_liquida);
      const pts = [
        `Dív. Bruta: ${fmtMoedaBr(valor.divida_bruta)}`,
        `Caixa: ${fmtMoedaBr(valor.caixa_equivalentes)}`,
        `Dív. Líquida: ${dl}`
      ];
      if (valor.divida_liquida_ebitda !== null && valor.divida_liquida_ebitda !== undefined) {
        pts.push(`Dív. Líq./EBITDA: ${fmtNumBr(valor.divida_liquida_ebitda)}x`);
      }
      if (valor.divida_liquida_pl !== null && valor.divida_liquida_pl !== undefined) {
        pts.push(`Dív. Líq./PL: ${fmtNumBr(Number(valor.divida_liquida_pl) * 100)}%`);
      }
      return { dest: dl, sub: pts.join(" · "), badges: [] };
    }
    if (chave === "p_vp" || "p_vp" in valor) {
      const pvp = valor.p_vp !== null && valor.p_vp !== undefined ? `${fmtNumBr(valor.p_vp)}x` : "N/D";
      return { dest: pvp, sub: `VPA: R$ ${fmtNumBr(valor.vpa)} · Cotação: R$ ${fmtNumBr(valor.cotacao)}`, badges: [] };
    }
    const badges = Object.entries(valor).map(([k, v]) => {
      const rot = k.replace(/_/g, " ");
      const vf = typeof v === "number" ? fmtNumBr(v) : (v === null || v === undefined ? "N/D" : String(v));
      return `${rot}: ${vf}`;
    });
    return { dest: "", sub: "", badges };
  }
  if (valor === null || valor === undefined) return { dest: "N/D", sub: "", badges: [] };
  if (un === "%") return { dest: `${fmtNumBr(valor)}%`, sub: "", badges: [] };
  if (un === "% a.a.") return { dest: `${fmtNumBr(valor)}% a.a.`, sub: "", badges: [] };
  if (un === "preço") return { dest: `R$ ${fmtNumBr(valor)}`, sub: "", badges: [] };
  if (un === "0-100") return { dest: fmtNumBr(valor), sub: "Escala 0 a 100", badges: [] };
  return { dest: `${fmtNumBr(valor)} ${un}`.trim(), sub: "", badges: [] };
}

function renderCardIndicador(k, v) {
  const rotulo = ROTULOS[k.toLowerCase()] || k.replace(/_/g, " ").toUpperCase();
  const { dest, sub, badges } = formatarValorIndicador(k, v ? v.valor : null, v ? v.unidade : "");
  const valHtml = dest ? `<div class="ind-val">${esc(dest)}</div>` : "";
  const subHtml = sub ? `<div class="ind-sub">${esc(sub)}</div>` : "";
  const badgesHtml = badges && badges.length
    ? `<div class="ind-badges">${badges.map(b => `<span class="sub-badge">${esc(b)}</span>`).join("")}</div>`
    : "";
  return `<div class="ind"><div class="ind-titulo">${esc(rotulo)}</div><div class="ind-valor-bloco">${valHtml}${subHtml}${badgesHtml}</div><p class="simples-box">${esc((v && v.leitura_simples) || "")}</p><p class="tecnico-box">${esc((v && v.metodo) || "")}</p></div>`;
}

document.getElementById("btn-analisar").addEventListener("click", async () => {
  const ticker = document.getElementById("inp-ticker").value.trim().toUpperCase();
  const esp = document.getElementById("sel-esp").value;
  const cvm = document.getElementById("chk-cvm").checked ? "1" : "0";
  const st = document.getElementById("ativo-status");
  const out = document.getElementById("ativo-out");
  if (!ticker) { st.textContent = "Informe um ticker (ex.: MGLU3)."; return; }
  st.textContent = `Executando pipeline completo para ${ticker}...`;
  try {
    const r = await fetch(`/api/analisar?ticker=${encodeURIComponent(ticker)}&especialista=${encodeURIComponent(esp)}&incluir_cvm=${cvm}`);
    const d = await r.json();
    if (d.erro) throw new Error(d.erro);
    const b = d.bundle;
    ultimoHtml = d.html || "";
    const uc = b.ativo?.ultima_cotacao || {};
    ultimoResumo = `CICLO Sirius — ${ticker} | Cotação: R$ ${fmtNumBr(uc.preco)} (${uc.data ?? ""} ${uc.horario ?? ""}) | Especialista: ${d.especialista?.titulo ?? ""}`;
    ultimaAnalise = {
      ticker: ticker,
      cotacao_atual: Number(uc.preco || 0),
      data_cotacao: uc.data || "",
      horario_cotacao: uc.horario || "",
      especialista: d.especialista?.slug || d.especialista?.chave || esp,
      estado: "PROVISÓRIO",
      resumo: ultimoResumo,
      invalidacao: `Revisar tese de ${ticker} caso ocorra deterioração operacional nos demonstrativos CVM ou perda de fundamentos.`
    };
    document.getElementById("btn-export-html").disabled = !ultimoHtml;
    document.getElementById("btn-salvar-hist").disabled = !(ultimaAnalise.cotacao_atual > 0);
    document.getElementById("btn-copiar").disabled = false;

    const quantCards = Object.entries(b.quant || {}).filter(([,v]) => v && v.valor !== undefined).map(([k, v]) => renderCardIndicador(k, v)).join("");
    const fundCards = Object.entries(b.fundamental || {}).filter(([,v]) => v && v.valor !== undefined).map(([k, v]) => renderCardIndicador(k, v)).join("");

    const cvmInfo = b.cvm ? `<p class="muted"><strong>CVM Primária:</strong> ${esc(b.cvm.tipo_doc)} ${esc(b.cvm.ano)} (${esc(b.cvm.exercicio)}) — ${esc(b.cvm.companhia)}</p>` : "";
    out.innerHTML = `
      <div class="card">
        <h3>${esc(ticker)} — Cotação: R$ ${esc(uc.preco ?? "-")} <span class="muted">(${esc(uc.data ?? "")} ${esc(uc.horario ?? "")})</span></h3>
        <p class="muted"><strong>Especialista:</strong> ${esc(d.especialista?.titulo || "")} — ${esc(d.especialista?.resumo || "")}</p>
        ${cvmInfo}
      </div>
      <div class="card"><h3>Indicadores Quantitativos (B3)</h3><div class="grid">${quantCards}</div></div>
      ${fundCards ? `<div class="card"><h3>Fundamentos Oficiais (CVM)</h3><div class="grid">${fundCards}</div></div>` : ""}
      ${renderPreChecagem(d.pre_checagem)}
    `;
    st.textContent = `Análise de ${ticker} concluída.`;
  } catch (e) {
    st.textContent = "Erro: " + e.message;
  }
});

document.getElementById("btn-export-html").addEventListener("click", () => {
  if (!ultimoHtml) return;
  const blob = new Blob([ultimoHtml], { type: "text/html;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "relatorio_ciclo.html";
  a.click();
});

document.getElementById("btn-salvar-hist").addEventListener("click", async () => {
  if (!ultimaAnalise || !(ultimaAnalise.cotacao_atual > 0)) return;
  const btn = document.getElementById("btn-salvar-hist");
  const st = document.getElementById("ativo-status");
  btn.disabled = true;
  st.textContent = `Salvando análise de ${ultimaAnalise.ticker} no histórico (ciclo_memoria.db)...`;
  try {
    const r = await fetch("/api/historico", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CICLO-Token": CSRF_TOKEN
      },
      body: serializarPayloadPlano(ultimaAnalise)
    });
    const d = await r.json();
    if (d.erro) throw new Error(d.erro);
    const f = d.ficha || {};
    st.textContent = `Análise de ${f.ticker} salva no histórico (Ficha #${f.id} v${f.versao} · ${f.estado}). Veja na Aba 3!`;
    carregarHistorico();
  } catch (e) {
    st.textContent = "Erro ao salvar no histórico: " + e.message;
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("btn-copiar").addEventListener("click", async () => {
  if (!ultimoResumo) return;
  if (navigator.clipboard && navigator.clipboard.writeText) {
    await navigator.clipboard.writeText(ultimoResumo);
    document.getElementById("ativo-status").textContent = "Resumo copiado para a área de transferência!";
  }
});

async function carregarHistorico() {
  const st = document.getElementById("hist-status");
  const out = document.getElementById("hist-out");
  try {
    const r = await fetch("/api/historico");
    const d = await r.json();
    const fichas = d.fichas || [];
    if (!fichas.length) {
      out.innerHTML = `<div class="card"><p class="muted">Nenhuma ficha salva ainda em ciclo_memoria.db.</p></div>`;
      return;
    }
    const rows = fichas.map(f => `
      <tr>
        <td>#${f.id}</td><td><strong>${esc(f.ticker)}</strong> v${f.versao}</td><td>${esc(f.data_analise)}</td>
        <td>${esc(f.estado)}</td><td>R$ ${esc(f.preco_referencia ?? "-")}</td>
        <td><button class="btn btn-sec" type="button" onclick="rodarPostMortem(${f.id})">Rodar Pós-Mortem</button></td>
      </tr>`).join("");
    out.innerHTML = `<div class="card"><h3>Fichas Salvas</h3><table><thead><tr><th>ID</th><th>Ativo</th><th>Data</th><th>Estado</th><th>Preço Ref.</th><th>Ação</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    st.textContent = `${fichas.length} ficha(s) encontrada(s).`;
  } catch (e) {
    st.textContent = "Erro: " + e.message;
  }
}

async function rodarPostMortem(id) {
  const pmOut = document.getElementById("pm-out");
  pmOut.innerHTML = `<div class="card"><p class="muted">Avaliando pós-mortem da ficha #${id}...</p></div>`;
  try {
    const r = await fetch("/api/post-mortem", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CICLO-Token": CSRF_TOKEN
      },
      body: '{"id":' + Number(id) + '}'
    });
    const d = await r.json();
    if (d.erro) throw new Error(d.erro);
    pmOut.innerHTML = `
      <div class="card">
        <h3>Pós-Mortem — ${esc(d.ticker)} (Ficha #${d.ficha_id} v${d.versao_ficha}) <span class="badge b-warn">${esc(d.desfecho)}</span></h3>
        <p><strong>Previsto (${esc(d.previsto.data_analise)}):</strong> R$ ${esc(d.previsto.preco_referencia)} — ${esc(d.previsto.tese)}</p>
        <p><strong>Realizado (${esc(d.realizado.data_avaliacao)}):</strong> R$ ${esc(d.realizado.preco_final)} (variação ${esc(d.realizado.variacao_acumulada_pct)}%, drawdown posterior ${esc(d.realizado.drawdown_posterior.drawdown_pct)}%)</p>
        <p class="muted">${esc(d.motivo)} · ${esc(d.aviso_metodologico)}</p>
      </div>`;
  } catch (e) {
    pmOut.innerHTML = `<div class="card"><p class="muted">Erro no pós-mortem: ${esc(e.message)}</p></div>`;
  }
}
document.getElementById("btn-hist").addEventListener("click", carregarHistorico);
</script>
</body>
</html>
"""


def despachar_requisicao(
    metodo: str,
    path: str,
    corpo: bytes = b"",
    *,
    headers: dict[str, str] | None = None,
    db_path: str = "ciclo_memoria.db",
    hooks: dict[str, Any] | None = None,
    origens_permitidas: tuple[str, ...] = ORIGENS_PERMITIDAS,
    csrf_token: str = _CSRF_TOKEN_PADRAO,
) -> tuple[int, str, bytes]:
    """Roteador puro (usado pelo servidor HTTP e testável offline sem abrir soquete)."""
    hk = hooks or {}
    parsed = urllib.parse.urlparse(path)
    qs = urllib.parse.parse_qs(parsed.query)

    def _json(obj: Any, status: int = 200) -> tuple[int, str, bytes]:
        return status, "application/json; charset=utf-8", json.dumps(json_seguro(obj), ensure_ascii=False).encode("utf-8")

    try:
        if metodo == "GET":
            if parsed.path in ("/", "/index.html"):
                html_final = (
                    PAGINA_HTML
                    .replace("__VERSAO_PRODUTO__", obter_versao_produto())
                    .replace("__VERSAO_MOTORES__", VERSAO_MOTORES)
                    .replace("__CSRF_TOKEN__", csrf_token)
                )
                return 200, "text/html; charset=utf-8", html_final.encode("utf-8")
            if parsed.path == "/api/status":
                atu_fn = hk.get("atualizacao") or cli._verificar_atualizacao_segura
                return _json({
                    "status": "ok",
                    "versao_produto": obter_versao_produto(),
                    "versao_motores": VERSAO_MOTORES,
                    "atualizacao": atu_fn(),
                })
            if parsed.path == "/api/radar":
                janela = float((qs.get("janela_horas") or ["24"])[0])
                pipe_fn = hk.get("pipeline") or cli.executar_pipeline
                bundle = pipe_fn(modo="radar", janela_horas=janela)
                return _json({
                    "bundle": bundle,
                    "pre_checagem": pre_checagem_motores(bundle),
                    "html": report_engine.renderizar_html(bundle),
                })
            if parsed.path == "/api/analisar":
                ticker = (qs.get("ticker") or [""])[0].strip().upper()
                if not ticker:
                    return _json({"erro": "parâmetro 'ticker' é obrigatório"}, int(HTTPStatus.BAD_REQUEST))
                esp = (qs.get("especialista") or ["auto"])[0]
                pregoes = int((qs.get("pregoes") or ["252"])[0])
                incluir_cvm = (qs.get("incluir_cvm") or ["1"])[0] not in ("0", "false", "False")
                pipe_fn = hk.get("pipeline") or cli.executar_pipeline
                bundle = pipe_fn(
                    modo="completo", ativo=ticker, pregoes=pregoes, incluir_cvm=incluir_cvm, especialista=esp
                )
                info_esp = bundle.get("especialista_aplicado") or detectar_especialista(ticker, esp)
                return _json({
                    "bundle": bundle,
                    "especialista": info_esp,
                    "pre_checagem": pre_checagem_motores(bundle),
                    "html": report_engine.renderizar_html(bundle),
                })
            if parsed.path == "/api/ranking-semanal":
                forcar = (qs.get("forcar") or ["0"])[0] in ("1", "true", "True")
                cesta = tuple(hk.get("ranking_cesta") or CESTA_B3_30)
                ranking = calcular_ranking_semanal(
                    cesta=cesta,
                    janela_pregoes=5,
                    fetch_b3=hk.get("fetch_b3"),
                    series_por_ticker=hk.get("ranking_series"),
                    usar_cache=hk.get("ranking_usar_cache", True),
                    forcar=forcar,
                    agora_mono=hk.get("ranking_agora_mono"),
                )
                return _json(ranking)
            if parsed.path == "/api/historico":
                with memory_engine.Memoria(db_path) as mem:
                    return _json({
                        "fichas": mem.listar_fichas(),
                        "post_mortems": mem.listar_post_mortems(),
                    })
            if parsed.path == "/api/post-mortem":
                # Estritamente somente leitura: apenas consulta avaliações já gravadas no SQLite
                fid = int(qs["id"][0]) if "id" in qs else None
                tk = (qs.get("ticker") or [None])[0]
                with memory_engine.Memoria(db_path) as mem:
                    itens = mem.listar_post_mortems(ticker=tk)
                if fid is not None:
                    itens = [x for x in itens if x["ficha_id"] == fid]
                return _json({"somente_leitura": True, "post_mortems": itens})
            return _json({"erro": "rota não encontrada"}, int(HTTPStatus.NOT_FOUND))

        if metodo == "POST":
            erro_csrf = _validar_csrf(headers, token_esperado=csrf_token, origens_permitidas=origens_permitidas)
            if erro_csrf:
                return _json({"erro": f"requisição bloqueada: {erro_csrf}", "tipo": "CsrfBloqueado"}, int(HTTPStatus.FORBIDDEN))
            dados = json.loads(corpo.decode("utf-8")) if corpo else {}
            if parsed.path == "/api/historico":
                with memory_engine.Memoria(db_path) as mem:
                    ficha_salva = mem.gravar_resumo_painel(
                        ticker=dados.get("ticker", ""),
                        cotacao_atual=dados.get("cotacao_atual"),
                        data_cotacao=dados.get("data_cotacao"),
                        horario_cotacao=dados.get("horario_cotacao"),
                        especialista=dados.get("especialista", "auto"),
                        resumo=dados.get("resumo", ""),
                        invalidacao=dados.get("invalidacao", ""),
                        fonte_cotacao=dados.get("fonte_cotacao"),
                    )
                return _json({"salvo": True, "ficha": ficha_salva})
            if parsed.path != "/api/post-mortem":
                return _json({"erro": "rota não encontrada"}, int(HTTPStatus.NOT_FOUND))
            with memory_engine.Memoria(db_path) as mem:
                res = mem.avaliar_post_mortem(
                    ficha_id=dados.get("id") or dados.get("ficha_id"),
                    ticker=dados.get("ticker"),
                    fetch_b3=hk.get("fetch_b3"),
                    serie_cotacoes=hk.get("serie_cotacoes"),
                    desfecho_forcado=dados.get("desfecho"),
                    motivo_desfecho=dados.get("motivo"),
                    forcar=bool(dados.get("forcar", False)),
                )
            return _json(res)

        return _json({"erro": "método não suportado"}, int(HTTPStatus.METHOD_NOT_ALLOWED))
    except (CicloErro, ValueError, json.JSONDecodeError) as ex:
        return _json({"erro": str(ex), "tipo": type(ex).__name__}, int(HTTPStatus.BAD_REQUEST))
    except Exception as ex:  # noqa: BLE001
        return _json({"erro": str(ex), "tipo": type(ex).__name__}, int(HTTPStatus.INTERNAL_SERVER_ERROR))


def criar_servidor(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    db_path: str = "ciclo_memoria.db",
    hooks: dict[str, Any] | None = None,
    csrf_token: str | None = None,
) -> ThreadingHTTPServer:
    """Cria o servidor HTTP local do Painel CICLO Sirius com token CSRF aleatório por instância do servidor."""
    token_instancia = csrf_token or secrets.token_urlsafe(32)
    origens = (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _responder(self, status: int, content_type: str, corpo: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self) -> None:  # noqa: N802
            hdrs = {k: v for k, v in self.headers.items()}
            st, ct, corpo = despachar_requisicao(
                "GET", self.path, headers=hdrs, db_path=db_path, hooks=hooks,
                origens_permitidas=origens, csrf_token=token_instancia,
            )
            self._responder(st, ct, corpo)

        def do_POST(self) -> None:  # noqa: N802
            tam = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(tam) if tam > 0 else b""
            hdrs = {k: v for k, v in self.headers.items()}
            st, ct, corpo = despachar_requisicao(
                "POST", self.path, raw, headers=hdrs, db_path=db_path, hooks=hooks,
                origens_permitidas=origens, csrf_token=token_instancia,
            )
            self._responder(st, ct, corpo)

    srv = ThreadingHTTPServer((host, port), Handler)
    srv.csrf_token = token_instancia  # type: ignore[attr-defined]
    return srv


def main(argv: list[str] | None = None) -> int:
    versao_prod = obter_versao_produto()
    ap = argparse.ArgumentParser(description=f"Painel Web Local do CICLO Sirius {versao_prod}")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", default="ciclo_memoria.db")
    ap.add_argument("--sem-navegador", action="store_true")
    p = ap.parse_args(argv)

    srv = criar_servidor(p.host, p.port, db_path=p.db)
    url = f"http://{p.host}:{srv.server_address[1]}"
    print(f"Painel CICLO Sirius {versao_prod} ativo em {url} (Ctrl+C para encerrar)")
    if not p.sem_navegador:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
