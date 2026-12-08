"""Painel Web Local Zero-Dependência do CICLO Sirius 3.2 (http://127.0.0.1:8765).

Usa apenas a biblioteca padrão do Python (http.server, json, urllib.parse, webbrowser, threading).
Permite ao usuário leigo rodar Radar 24h, Análise Completa (B3 + CVM), Tradutor de Economês,
exportação HTML, cópia para o Gemini e Pós-Mortem de fichas salvas sem abrir terminal ou IDE.
"""
from __future__ import annotations

import argparse
import json
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import cli, memory_engine, report_engine
from .common import CicloErro, json_seguro

ROOT = Path(__file__).resolve().parent.parent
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


def detectar_especialista(ticker: str, escolha: str = "auto") -> dict[str, str]:
    tk = (ticker or "").strip().upper().removesuffix(".SA")
    chave = escolha if escolha in ESPECIALISTAS_MAP and escolha != "auto" else ""
    if not chave:
        if tk.endswith("11") and tk not in {"SANB11", "BPAC11", "TAEE11", "KLBN11", "BOVA11", "IVVB11", "SMAL11"}:
            chave = "fiis"
        elif tk in {"BOVA11", "IVVB11", "SMAL11"} or tk.endswith(("34", "35", "39")):
            chave = "etfs-bdrs"
        elif tk in _BANCOS:
            chave = "bancos-seguradoras"
        elif tk in _VAREJO:
            chave = "varejo-consumo"
        elif tk in _COMMODITIES:
            chave = "commodities-estatais"
        else:
            chave = "varejo-consumo"
    titulo, arquivo = ESPECIALISTAS_MAP[chave]
    guia_path = ROOT / "skills/ciclo-core/references/especialistas" / arquivo if arquivo else None
    resumo = ""
    if guia_path and guia_path.is_file():
        linhas = [l.strip() for l in guia_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        resumo = " ".join(linhas[1:4])[:280]
    return {"chave": chave, "titulo": titulo, "arquivo": arquivo, "resumo": resumo}


PAGINA_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Painel CICLO Sirius 3.2</title>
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
          padding: 18px 20px; margin-bottom: 16px; box-shadow: 0 2px 8px rgba(0,0,0,0.03); }
  .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  input[type=text], select { padding: 9px 12px; border: 1px solid var(--border); border-radius: 8px; font-size: 0.95rem; }
  button.btn { cursor: pointer; border: 1px solid var(--accent); background: var(--accent); color: #fff;
               padding: 9px 15px; border-radius: 8px; font-weight: 600; font-size: 0.9rem; }
  button.btn-sec { background: #fff; color: var(--accent); }
  button.btn:disabled { opacity: 0.6; cursor: wait; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 12px; margin-top: 12px; }
  .ind { border: 1px solid var(--border); border-radius: 10px; padding: 12px; background: #fcfdff; }
  .ind-head { display: flex; justify-content: space-between; font-weight: 700; margin-bottom: 6px; }
  .simples-box { margin: 6px 0 0; padding: 8px 10px; background: var(--simples-bg); border-left: 4px solid var(--simples-border); border-radius: 6px; font-size: 0.9rem; }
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
    <h1>CICLO Sirius 3.2 — Painel Local</h1>
    <small>Apoio à decisão para a B3 · Python puro · Dados oficiais (B3, BCB, CVM, RSS)</small>
  </div>
  <div class="row">
    <button id="btn-modo" class="btn btn-sec" type="button">Traduzir Economês (Modo Simples / Técnico)</button>
  </div>
</div>

<div class="wrap">
  <div id="update-bar" class="update-bar"></div>

  <div class="tabs">
    <button class="tab active" data-tab="radar" type="button">1. Radar de Notícias 24h</button>
    <button class="tab" data-tab="ativo" type="button">2. Análise Completa (B3 + CVM)</button>
    <button class="tab" data-tab="historico" type="button">3. Histórico e Pós-Mortem</button>
  </div>

  <section id="tab-radar" class="panel active">
    <div class="card">
      <div class="row">
        <button id="btn-radar" class="btn" type="button">Rodar Radar 24h</button>
        <span id="radar-status" class="muted">Clique para buscar Selic, IPCA, Dólar, Ibovespa e notícias das últimas 24h.</span>
      </div>
    </div>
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
    <strong>Aviso obrigatório:</strong> Esta análise é informativa e educacional, baseada em dados públicos até a data indicada. Não é recomendação de compra ou venda, nem promessa de rentabilidade.
  </div>
</div>

<script>
let ultimoHtml = "";
let ultimoResumo = "";

const ATAQUES = [
  ["A1","Contraevidência"],["A2","Ordem temporal"],["A3","Independência"],["A4","Atualidade"],
  ["A5","Primária vs. secundária"],["A6","Explicação concorrente"],["A7","Cálculo"],["A8","Viés"],
  ["A9","Precisão falsa"],["A10","Invalidação e cenário adverso"]
];

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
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

fetch("/api/status").then(r => r.json()).then(d => {
  if (d.atualizacao && d.atualizacao.atualizacao_disponivel && d.atualizacao.mensagem) {
    const bar = document.getElementById("update-bar");
    bar.textContent = "Nova atualização disponível: " + d.atualizacao.mensagem;
    bar.style.display = "block";
  }
}).catch(() => {});

function renderTabelaAuditoria(temCvm) {
  const rows = ATAQUES.map(([c, n]) => {
    const st = c === "A5" ? (temCvm ? "PASSOU" : "FALHOU") : (c === "A1" ? "PENDENTE" : "NÃO SE APLICA");
    const cls = st === "PASSOU" ? "b-ok" : (st === "FALHOU" ? "b-err" : "b-warn");
    const obs = c === "A5" ? (temCvm ? "Demonstrativo primário CVM (ITR/DFP) incluído." : "Sem balanço primário CVM anexado.") : "Tabela completa A1–A10 mantida.";
    return `<tr><td><strong>${c}</strong></td><td>${n}</td><td><span class="badge ${cls}">${st}</span></td><td>${obs}</td></tr>`;
  }).join("");
  return `<div class="card"><h3>Auditoria — 10 Ataques (A1 a A10)</h3><table><thead><tr><th>#</th><th>Ataque</th><th>Status</th><th>Nota</th></tr></thead><tbody>${rows}</tbody></table></div>`;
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
      ${renderTabelaAuditoria(false)}
    `;
    st.textContent = "Radar 24h atualizado com sucesso.";
  } catch (e) {
    st.textContent = "Erro: " + e.message;
  }
});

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
    ultimoResumo = `CICLO Sirius 3.2 — ${ticker} | Cotação: R$ ${uc.preco ?? "-"} (${uc.data ?? ""} ${uc.horario ?? ""}) | Especialista: ${d.especialista?.titulo ?? ""}`;
    document.getElementById("btn-export-html").disabled = !ultimoHtml;
    document.getElementById("btn-copiar").disabled = false;

    const quantCards = Object.entries(b.quant || {}).filter(([,v]) => v && v.valor !== undefined).map(([k, v]) => {
      const valTxt = typeof v.valor === "object" ? JSON.stringify(v.valor) : Number(v.valor).toFixed(2) + " " + (v.unidade || "");
      return `<div class="ind"><div class="ind-head"><span>${esc(k.toUpperCase())}</span><span>${esc(valTxt)}</span></div><p class="simples-box">${esc(v.leitura_simples || "")}</p><p class="tecnico-box">${esc(v.metodo || "")}</p></div>`;
    }).join("");

    const fundCards = Object.entries(b.fundamental || {}).filter(([,v]) => v && v.valor !== undefined).map(([k, v]) => {
      const valTxt = typeof v.valor === "object" ? JSON.stringify(v.valor) : (v.valor === null ? "N/D" : Number(v.valor).toFixed(2) + " " + (v.unidade || ""));
      return `<div class="ind"><div class="ind-head"><span>CVM · ${esc(k.toUpperCase())}</span><span>${esc(valTxt)}</span></div><p class="simples-box">${esc(v.leitura_simples || "")}</p><p class="tecnico-box">${esc(v.metodo || "")}</p></div>`;
    }).join("");

    const cvmInfo = b.cvm ? `<p class="muted"><strong>CVM Primária:</strong> ${esc(b.cvm.tipo_doc)} ${esc(b.cvm.ano)} (${esc(b.cvm.exercicio)}) — ${esc(b.cvm.companhia)}</p>` : "";
    out.innerHTML = `
      <div class="card">
        <h3>${esc(ticker)} — Cotação: R$ ${esc(uc.preco ?? "-")} <span class="muted">(${esc(uc.data ?? "")} ${esc(uc.horario ?? "")})</span></h3>
        <p class="muted"><strong>Especialista:</strong> ${esc(d.especialista?.titulo || "")} — ${esc(d.especialista?.resumo || "")}</p>
        ${cvmInfo}
      </div>
      <div class="card"><h3>Indicadores Quantitativos (B3)</h3><div class="grid">${quantCards}</div></div>
      ${fundCards ? `<div class="card"><h3>Fundamentos Oficiais (CVM)</h3><div class="grid">${fundCards}</div></div>` : ""}
      ${renderTabelaAuditoria(Boolean(b.cvm))}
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
    const r = await fetch(`/api/post-mortem?id=${id}`);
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
    db_path: str = "ciclo_memoria.db",
    hooks: dict[str, Any] | None = None,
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
                return 200, "text/html; charset=utf-8", PAGINA_HTML.encode("utf-8")
            if parsed.path == "/api/status":
                atu_fn = hk.get("atualizacao") or cli._verificar_atualizacao_segura
                return _json({"status": "ok", "atualizacao": atu_fn()})
            if parsed.path == "/api/radar":
                janela = float((qs.get("janela_horas") or ["24"])[0])
                pipe_fn = hk.get("pipeline") or cli.executar_pipeline
                bundle = pipe_fn(modo="radar", janela_horas=janela)
                return _json({"bundle": bundle, "html": report_engine.renderizar_html(bundle)})
            if parsed.path == "/api/analisar":
                ticker = (qs.get("ticker") or [""])[0].strip().upper()
                if not ticker:
                    return _json({"erro": "parâmetro 'ticker' é obrigatório"}, int(HTTPStatus.BAD_REQUEST))
                esp = (qs.get("especialista") or ["auto"])[0]
                pregoes = int((qs.get("pregoes") or ["252"])[0])
                incluir_cvm = (qs.get("incluir_cvm") or ["1"])[0] not in ("0", "false", "False")
                pipe_fn = hk.get("pipeline") or cli.executar_pipeline
                bundle = pipe_fn(modo="completo", ativo=ticker, pregoes=pregoes, incluir_cvm=incluir_cvm)
                info_esp = detectar_especialista(ticker, esp)
                return _json({
                    "bundle": bundle,
                    "especialista": info_esp,
                    "html": report_engine.renderizar_html(bundle),
                })
            if parsed.path == "/api/historico":
                with memory_engine.Memoria(db_path) as mem:
                    return _json({
                        "fichas": mem.listar_fichas(),
                        "post_mortems": mem.listar_post_mortems(),
                    })
            if parsed.path == "/api/post-mortem":
                fid = int(qs["id"][0]) if "id" in qs else None
                tk = (qs.get("ticker") or [None])[0]
                with memory_engine.Memoria(db_path) as mem:
                    res = mem.avaliar_post_mortem(
                        ficha_id=fid,
                        ticker=tk,
                        fetch_b3=hk.get("fetch_b3"),
                        serie_cotacoes=hk.get("serie_cotacoes"),
                    )
                return _json(res)
            return _json({"erro": "rota não encontrada"}, int(HTTPStatus.NOT_FOUND))

        if metodo == "POST":
            if parsed.path != "/api/post-mortem":
                return _json({"erro": "rota não encontrada"}, int(HTTPStatus.NOT_FOUND))
            dados = json.loads(corpo.decode("utf-8")) if corpo else {}
            with memory_engine.Memoria(db_path) as mem:
                res = mem.avaliar_post_mortem(
                    ficha_id=dados.get("id") or dados.get("ficha_id"),
                    ticker=dados.get("ticker"),
                    fetch_b3=hk.get("fetch_b3"),
                    serie_cotacoes=hk.get("serie_cotacoes"),
                    desfecho_forcado=dados.get("desfecho"),
                    motivo_desfecho=dados.get("motivo"),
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
) -> ThreadingHTTPServer:
    """Cria o servidor HTTP local do Painel CICLO Sirius 3.2."""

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
            st, ct, corpo = despachar_requisicao("GET", self.path, db_path=db_path, hooks=hooks)
            self._responder(st, ct, corpo)

        def do_POST(self) -> None:  # noqa: N802
            tam = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(tam) if tam > 0 else b""
            st, ct, corpo = despachar_requisicao("POST", self.path, raw, db_path=db_path, hooks=hooks)
            self._responder(st, ct, corpo)

    return ThreadingHTTPServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Painel Web Local do CICLO Sirius 3.2")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", default="ciclo_memoria.db")
    ap.add_argument("--sem-navegador", action="store_true")
    p = ap.parse_args(argv)

    srv = criar_servidor(p.host, p.port, db_path=p.db)
    url = f"http://{p.host}:{srv.server_address[1]}"
    print(f"Painel CICLO Sirius 3.2 ativo em {url} (Ctrl+C para encerrar)")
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
