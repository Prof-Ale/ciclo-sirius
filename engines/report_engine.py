"""Renderiza o relatório em Markdown a partir da ficha. Nunca emite CONCLUSIVO inconsistente: rebaixa e explica."""
from __future__ import annotations

import copy
import html
import json
from typing import Any

from .audit_engine import auditar_ficha
from .common import obter_versao_produto

AVISO = ("Esta análise é informativa e educacional, baseada em dados públicos até a data indicada. Não é "
         "recomendação de compra ou venda, nem promessa de rentabilidade. Rentabilidade passada não garante "
         "resultado futuro. Investimentos em renda variável envolvem risco de perda. Avalie seu perfil, prazo e "
         "objetivos, e considere conversar com um profissional registrado.")
ESTADOS = {"CONCLUSIVO": "CONCLUSIVO", "PROVISORIO": "PROVISÓRIO", "INSUFICIENTE": "INSUFICIENTE"}


def _tab(cab: list[str], linhas: list[list[str]]) -> str:
    out = ["| " + " | ".join(cab) + " |", "|" + "|".join("---" for _ in cab) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in l) + " |" for l in linhas]
    return "\n".join(out)


def gerar_relatorio(ficha: dict, *, parecer: dict | None = None, cenarios: dict | None = None,
                    hipoteses: list[dict] | None = None, fontes: list[dict] | None = None) -> dict:
    f = copy.deepcopy(ficha)
    achados = auditar_ficha(f, evidencias=fontes)["valor"]["achados"]
    erros = [a for a in achados if a["gravidade"] == "erro"]
    rebaixado = False
    motivo_estado = ""
    if f["estado"] == "CONCLUSIVO" and erros:
        f["estado"] = "PROVISORIO"
        rebaixado = True
        motivo_estado = "rebaixado automaticamente: " + "; ".join(e["mensagem"] for e in erros)
    ativo = f["ativo"]
    L: list[str] = [f"# {ativo['nome']} ({ativo['ticker']}) — análise de {f['data_analise']}", ""]
    L += [f"**Estado de conclusão: {ESTADOS[f['estado']]}**" + (f" — {motivo_estado}" if motivo_estado else ""),
          f"Confiança geral: {f['confianca']} · Horizonte: {f['tese']['horizonte']} · Modo: {f['modo']} · Autonomia: {f['nivel_autonomia']}", ""]
    pr = f["preco_referencia"]
    L += [f"Preço de referência: R$ {pr['valor']:.2f} em {pr['data']}" + (f" às {pr['horario']}" if pr.get("horario") else " (sem horário)")
          + f" — fonte: {pr['fonte']}" + (" (fornecido pelo usuário)" if pr["fornecido_pelo_usuario"] else ""), ""]
    L += ["## Tese", f["tese"]["texto"], ""]
    if f["afirmacoes"]:
        L += ["## Suficiência de evidência", _tab(
            ["ID", "Tipo", "Afirmação", "Rótulo", "Selo", "Aut/Ind/Atu/Rel/Con/Ctr", "Fontes"],
            [[a["id"], a["tipo"], a["texto"], a["rotulo"], a["selo"],
              "/".join(str(a["notas"][k]) for k in ("autoridade", "independencia", "atualidade", "relevancia", "consistencia", "contraditorio")),
              ", ".join(a["fontes"])] for a in f["afirmacoes"]]), ""]
    if hipoteses:
        L += ["## Atribuição causal", _tab(["Hipótese", "A favor", "Contra", "Testes", "Classe"],
              [[h.get("hipotese", ""), h.get("a_favor", ""), h.get("contra", ""), h.get("testes", ""), h.get("classe", "")]
               for h in hipoteses]), ""]
    if cenarios:
        v = cenarios["valor"]
        L += ["## Cenários e sensibilidade", f"Fórmula: `{v['formula']}` (motor {cenarios['motor']} v{cenarios['versao']}, ref. {cenarios['data_referencia']})",
              _tab(["Cenário", "Resultado"], [[k, f"{d['resultado']:.4g}"] for k, d in v["cenarios"].items()]),
              "Premissas que mais pesam: " + ", ".join(v["duas_que_mais_pesam"]), ""]
        if cenarios["avisos"]:
            L += ["Avisos do motor: " + ", ".join(cenarios["avisos"]), ""]
    if f["catalisadores"]:
        L += ["## Catalisadores", *[f"- {c['descricao']} ({c.get('data_estimada', 'sem data')}; probabilidade {c['probabilidade']})" for c in f["catalisadores"]], ""]
    L += ["## Riscos", *[f"- {r}" for r in f["riscos"]], "", "## Gatilhos e invalidação", f"**Invalida a tese:** {f['invalidacao']}", ""]
    if f.get("contradicoes_abertas"):
        L += ["## Contradições abertas", *[f"- {c}" for c in f["contradicoes_abertas"]], ""]
    if f["lacunas"]:
        L += ["## Lacunas declaradas", *[f"- {c}" for c in f["lacunas"]], ""]
    if f["previsoes"]:
        L += ["## Previsões testáveis", _tab(["ID", "Afirmação", "Métrica", "Critério", "Verificar em", "Confiança"],
              [[p["id"], p["afirmacao"], p["metrica"], p["criterio"], p["data_verificacao"], p["confianca_prevista"]] for p in f["previsoes"]]), ""]
    pa = parecer or f["parecer_auditor"]
    L += ["## Parecer do auditor", f"Parecer: **{pa['parecer']}**"]
    if parecer:
        L += [f"Tese auditada: {parecer['tese_auditada']}",
              f"Contraevidência: {parecer['contraevidencia'] or 'nenhuma encontrada'}",
              f"Falhas em essenciais: {', '.join(parecer['afirmacoes_essenciais_falhas']) or 'nenhuma'}",
              f"O que falta: {', '.join(parecer['faltam']) or 'nada'}"]
    L += [""]
    if fontes:
        L += ["## Fontes consultadas", _tab(["ID", "Tipo", "Origem", "Publicado", "Encontrada"],
              [[s["id"], s["tipo_fonte"], s["origem"], s["publicado_em"], "sim" if s.get("encontrado", True) else "NÃO"] for s in fontes]), ""]
    r = f["rastro"]
    L += ["## Rastro de execução", f"Buscas: {r['buscas_usadas']}/{r['orcamento_buscas']} · Motores: " +
          (", ".join(f"{m['motor']} v{m['versao']}" for m in r["motores"]) or "nenhum (cálculos não verificados)"), ""]
    if achados:
        L += ["## Auditoria de consistência", *[f"- [{a['gravidade']}] {a['codigo']}: {a['mensagem']}" for a in achados], ""]
    L += ["## Aviso", AVISO, ""]
    return {"markdown": "\n".join(L), "estado_final": f["estado"], "rebaixado": rebaixado,
            "erros_de_consistencia": len(erros)}


ATAQUES_ROTULOS: list[tuple[str, str]] = [
    ("A1", "Contraevidência"),
    ("A2", "Ordem temporal"),
    ("A3", "Independência"),
    ("A4", "Atualidade"),
    ("A5", "Primária vs. secundária"),
    ("A6", "Explicação concorrente"),
    ("A7", "Cálculo"),
    ("A8", "Viés"),
    ("A9", "Precisão falsa"),
    ("A10", "Invalidação e cenário adverso"),
]

DICIONARIO_BASE: list[tuple[str, str]] = [
    ("Selic", "Taxa básica de juros definida pelo Banco Central; influencia o custo das dívidas das empresas e o rendimento da renda fixa."),
    ("IPCA", "Inflação oficial do país; mede a variação do custo de vida médio e serve de referência para o poder de compra."),
    ("Volatilidade", "Mede o tamanho dos solavancos do preço no tempo; quanto maior, mais bruscas tendem a ser as oscilações."),
    ("Beta", "Sensibilidade da ação frente ao Ibovespa; acima de 1 indica oscilações historicamente mais fortes que a média da bolsa."),
    ("Drawdown", "Maior queda registrada do ponto mais alto ao mais baixo na janela analisada, mostrando o risco de recuo temporário."),
    ("RSI / MACD", "Indicadores de ritmo e tendência dos preços recentes; ajudam a ler força ou desaceleração sem prever o futuro."),
]


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _fmt_quant_valor(val: Any, unidade: str) -> str:
    if isinstance(val, dict):
        partes = []
        for k, v in val.items():
            if isinstance(v, float):
                partes.append(f"{k}: {v:.4g}")
            else:
                partes.append(f"{k}: {v}")
        return " · ".join(partes)
    if isinstance(val, float):
        return f"{val:.2f} {unidade}".strip()
    return f"{val} {unidade}".strip()


def renderizar_html(dados_relatorio: dict[str, Any]) -> str:
    """Renderiza relatório visual HTML 100% autocontido (CSS/JS embutidos, sem dependências externas).

    Aceita tanto um bundle de `pipeline` quanto um pacote de `relatorio`/ficha v3.
    """
    is_pipeline = dados_relatorio.get("pipeline") is not None or "quant" in dados_relatorio and "ficha" not in dados_relatorio and "ativo" in dados_relatorio and "tese" not in dados_relatorio

    ficha = dados_relatorio.get("ficha") if isinstance(dados_relatorio.get("ficha"), dict) else (
        None if is_pipeline else dados_relatorio
    )
    parecer = dados_relatorio.get("parecer") or (ficha.get("parecer_auditor") if ficha else None) or {}
    quant = dados_relatorio.get("quant") or {}
    macro = dados_relatorio.get("macro_bcb") or {}
    noticias_bloco = dados_relatorio.get("noticias") or {}

    if ficha:
        ativo_obj = ficha.get("ativo") or {}
        titulo = f"{ativo_obj.get('nome', 'Ativo')} ({ativo_obj.get('ticker', '?')})"
        data_ref = str(ficha.get("data_analise", ""))
        estado_raw = str(dados_relatorio.get("estado_final") or ficha.get("estado") or "PROVISORIO").upper()
        pr = ficha.get("preco_referencia") or {}
        cot_preco = f"R$ {pr['valor']:.2f}" if isinstance(pr.get("valor"), (int, float)) else "sem dado confiável"
        cot_data = str(pr.get("data", ""))
        cot_hora = str(pr.get("horario") or "sem horário")
        cot_fonte = str(pr.get("fonte", "não informada"))
        tese_txt = (ficha.get("tese") or {}).get("texto", "")
        invalidacao = ficha.get("invalidacao", "")
        confianca = ficha.get("confianca", "não declarada")
    else:
        modo = str(dados_relatorio.get("modo", "radar")).upper()
        ativo_obj = dados_relatorio.get("ativo") or dados_relatorio.get("benchmark_ibov") or {}
        ticker = ativo_obj.get("ticker", "B3")
        titulo = f"CICLO Sirius — {ticker} ({modo})"
        data_ref = str(dados_relatorio.get("capturado_em", ""))[:10]
        estado_raw = str(dados_relatorio.get("estado_final") or "PROVISORIO").upper()
        uc = ativo_obj.get("ultima_cotacao") or {}
        if isinstance(uc.get("preco"), (int, float)):
            prefixo = "" if str(ticker).startswith("^") else "R$ "
            cot_preco = f"{prefixo}{uc['preco']:,.2f}"
        else:
            cot_preco = "sem dado confiável"
        cot_data = str(uc.get("data", data_ref))
        cot_hora = str(uc.get("horario") or "sem horário")
        cot_fonte = str(uc.get("fonte", "não informada"))
        tese_txt = f"Leitura quantitativa e de fontes capturada automaticamente no modo {modo} (aguarda síntese e parecer do auditor)."
        invalidacao = "Condição objetiva a definir na revisão da tese."
        confianca = "provisória (dados brutos)"

    estado_rotulo = ESTADOS.get(estado_raw, estado_raw)
    badge_cls = "badge-ok" if estado_raw == "CONCLUSIVO" else ("badge-err" if estado_raw == "INSUFICIENTE" else "badge-warn")

    # Cartões de indicadores quantitativos (com leitura_simples embutida)
    versao_prod = obter_versao_produto()
    cards_quant: list[str] = []
    resumo_linhas = [
        f"CICLO Sirius {versao_prod} — {titulo}",
        f"Estado: {estado_rotulo} | Confiança: {confianca} | Data: {data_ref}",
        f"Cotação: {cot_preco} ({cot_data} {cot_hora}) — Fonte: {cot_fonte}",
    ]
    if tese_txt:
        resumo_linhas.append(f"Síntese: {tese_txt}")

    for nome, item in quant.items():
        if not isinstance(item, dict) or "valor" not in item:
            continue
        val_fmt = _fmt_quant_valor(item["valor"], str(item.get("unidade", "")))
        simples = item.get("leitura_simples") or "Tradução cotidiana não informada pelo motor."
        tecnico = f"{item.get('metodo', '')} (amostra: {item.get('amostra', '?')}, ref.: {item.get('data_referencia', '')})"
        cards_quant.append(
            f"<div class='card-ind'>"
            f"<div class='ind-head'><span class='ind-nome'>{_esc(nome.upper())}</span>"
            f"<span class='ind-val'>{_esc(val_fmt)}</span></div>"
            f"<p class='simples-box'><strong>Em português simples:</strong> {_esc(simples)}</p>"
            f"<p class='tecnico-box'><strong>Detalhe técnico:</strong> {_esc(tecnico)}</p>"
            f"</div>"
        )
        resumo_linhas.append(f"- {nome.upper()}: {val_fmt} — {simples}")

    # Macro BCB
    macro_html = ""
    if macro:
        itens_m = []
        for k, v in macro.items():
            ult = (v or {}).get("ultimo") or {}
            itens_m.append(
                f"<li><strong>{_esc(k.upper())}:</strong> {_esc(ult.get('valor'))} {_esc(v.get('unidade', ''))} "
                f"<span class='muted'>(ref. {_esc(ult.get('data', ''))})</span></li>"
            )
            resumo_linhas.append(f"- Macro {k.upper()}: {ult.get('valor')} {v.get('unidade', '')} ({ult.get('data', '')})")
        macro_html = f"<section class='card'><h2>Indicadores Macro (BCB)</h2><ul class='macro-list'>{''.join(itens_m)}</ul></section>"

    # Notícias recentes (se houver)
    noticias_html = ""
    itens_not = noticias_bloco.get("itens") if isinstance(noticias_bloco, dict) else []
    if itens_not:
        lis = []
        for n in itens_not[:10]:
            lis.append(
                f"<li><strong>{_esc(n.get('titulo'))}</strong> "
                f"<span class='muted'>[{_esc(n.get('publicado_em_iso', n.get('publicado_em', '')))} · "
                f"{_esc(n.get('feed', ''))} / grupo: {_esc(n.get('grupo_origem', ''))}]</span></li>"
            )
        noticias_html = f"<section class='card'><h2>Notícias Filtradas na Janela</h2><ul class='news-list'>{''.join(lis)}</ul></section>"

    # Tabela visual dos 10 ataques do auditor (A1 a A10 sempre presentes)
    ataques_map = parecer.get("ataques") if isinstance(parecer.get("ataques"), dict) else {}
    parecer_status = str(parecer.get("parecer") or "AUSENTE")
    linhas_atq = []
    for cod, desc in ATAQUES_ROTULOS:
        reg = ataques_map.get(cod) if isinstance(ataques_map, dict) else None
        if isinstance(reg, dict):
            res_atq = str(reg.get("resultado") or "AUSENTE")
            nota = str(reg.get("nota") or "")
            if cod == "A1" and reg.get("buscas_realizadas") is not None:
                nota = f"{nota} (buscas: {reg['buscas_realizadas']})".strip()
        else:
            res_atq = "NÃO SE APLICA" if parecer_status != "AUSENTE" else "AUSENTE"
            nota = "Ataque não registrado neste pacote."
        cls_r = "st-ok" if res_atq == "PASSOU" else ("st-err" if res_atq == "FALHOU" else "st-na")
        linhas_atq.append(
            f"<tr><td><strong>{cod}</strong></td><td>{_esc(desc)}</td>"
            f"<td><span class='pill {cls_r}'>{_esc(res_atq)}</span></td><td>{_esc(nota)}</td></tr>"
        )

    # Dicionário Rápido do Relatório (4 a 6 termos)
    dic_itens = dados_relatorio.get("dicionario") or DICIONARIO_BASE[:6]
    dic_html = "".join(
        f"<li><strong>{_esc(t)}:</strong> {_esc(d)}</li>" for t, d in dic_itens
    )

    resumo_linhas.append(f"Parecer do Auditor: {parecer_status}")
    resumo_linhas.append(f"Aviso: {AVISO}")
    resumo_gemini_json = json.dumps("\n".join(resumo_linhas), ensure_ascii=False)

    quant_section = (
        f"<section class='card'><h2>Indicadores Quantitativos</h2><div class='grid-ind'>{''.join(cards_quant)}</div></section>"
        if cards_quant else ""
    )

    atu = dados_relatorio.get("atualizacao") or {}
    banner_atualizacao = ""
    if isinstance(atu, dict) and atu.get("atualizacao_disponivel") and atu.get("mensagem"):
        notas_txt = f" <span class='muted'>({_esc(atu['notas'])})</span>" if atu.get("notas") else ""
        banner_atualizacao = (
            f"<div class='update-banner'><strong>Nova atualização disponível:</strong> "
            f"{_esc(atu['mensagem'])}{notas_txt}</div>"
        )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_esc(titulo)} — CICLO Sirius {_esc(versao_prod)}</title>
<style>
  :root {{
    --bg: #f6f8fb; --card: #ffffff; --text: #1b2430; --muted: #5a6778; --border: #dce3ec;
    --accent: #1d4ed8; --ok: #15803d; --ok-bg: #dcfce7; --warn: #b45309; --warn-bg: #fef3c7;
    --err: #b91c1c; --err-bg: #fee2e2; --simples-bg: #eff6ff; --simples-border: #3b82f6;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          background: var(--bg); color: var(--text); line-height: 1.55; padding: 20px; }}
  .wrap {{ max-width: 980px; margin: 0 auto; }}
  header.hero {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px;
                 padding: 22px 24px; margin-bottom: 18px; box-shadow: 0 2px 10px rgba(0,0,0,0.03); }}
  .hero-top {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; }}
  h1 {{ margin: 0; font-size: 1.45rem; }}
  h2 {{ margin: 0 0 12px 0; font-size: 1.12rem; color: #0f172a; }}
  .badge {{ display: inline-block; padding: 6px 12px; border-radius: 999px; font-weight: 700; font-size: 0.85rem; }}
  .badge-ok {{ background: var(--ok-bg); color: var(--ok); }}
  .badge-warn {{ background: var(--warn-bg); color: var(--warn); }}
  .badge-err {{ background: var(--err-bg); color: var(--err); }}
  .meta {{ margin-top: 10px; color: var(--muted); font-size: 0.94rem; }}
  .cotacao {{ margin-top: 10px; padding: 10px 14px; background: #f8fafc; border: 1px solid var(--border);
              border-radius: 10px; font-size: 0.95rem; }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 10px; margin-top: 14px; }}
  button.btn {{ cursor: pointer; border: 1px solid var(--accent); background: var(--accent); color: #fff;
                padding: 9px 14px; border-radius: 8px; font-weight: 600; font-size: 0.9rem; }}
  button.btn-sec {{ background: #fff; color: var(--accent); }}
  button.btn:hover {{ opacity: 0.92; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px;
           padding: 18px 22px; margin-bottom: 16px; }}
  .grid-ind {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }}
  .card-ind {{ border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; background: #fcfdff; }}
  .ind-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 6px; }}
  .ind-nome {{ font-weight: 700; font-size: 0.88rem; color: var(--muted); }}
  .ind-val {{ font-weight: 700; font-size: 1.05rem; color: #0f172a; }}
  .simples-box {{ margin: 8px 0 4px; padding: 9px 11px; border-radius: 8px; background: var(--simples-bg);
                  border-left: 4px solid var(--simples-border); font-size: 0.92rem; }}
  .tecnico-box {{ margin: 6px 0 0; font-size: 0.84rem; color: var(--muted); }}
  body.modo-simples .simples-box {{ display: block; box-shadow: 0 0 0 2px rgba(59,130,246,0.18); }}
  body.modo-simples .tecnico-box {{ display: none; }}
  body.modo-tecnico .simples-box {{ opacity: 0.78; }}
  body.modo-tecnico .tecnico-box {{ display: block; color: var(--text); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
  th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }}
  th {{ background: #f8fafc; font-weight: 700; }}
  .pill {{ display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 0.78rem; font-weight: 700; }}
  .st-ok {{ background: var(--ok-bg); color: var(--ok); }}
  .st-err {{ background: var(--err-bg); color: var(--err); }}
  .st-na {{ background: #e2e8f0; color: #334155; }}
  .muted {{ color: var(--muted); font-size: 0.88rem; }}
  ul.dic-list, ul.macro-list, ul.news-list {{ margin: 0; padding-left: 18px; }}
  ul.dic-list li, ul.macro-list li, ul.news-list li {{ margin-bottom: 6px; }}
  footer.aviso {{ font-size: 0.84rem; color: var(--muted); padding: 14px 18px; border-radius: 10px;
                  background: #f1f5f9; border: 1px solid var(--border); }}
  .update-banner {{ background: #eff6ff; border: 1px solid #93c5fd; color: #1e3a8a; border-radius: 12px;
                    padding: 12px 16px; margin-bottom: 16px; font-size: 0.93rem; }}
  #copy-msg {{ font-size: 0.88rem; color: var(--ok); font-weight: 600; align-self: center; }}
</style>
</head>
<body class="modo-simples">
<div class="wrap">
  {banner_atualizacao}
  <header class="hero">
    <div class="hero-top">
      <h1>{_esc(titulo)}</h1>
      <span class="badge {badge_cls}">Estado: {_esc(estado_rotulo)}</span>
    </div>
    <div class="meta">Data de referência: <strong>{_esc(data_ref)}</strong> · Confiança: <strong>{_esc(confianca)}</strong> · Parecer do Auditor: <strong>{_esc(parecer_status)}</strong></div>
    <div class="cotacao">
      <strong>Cotação de referência:</strong> {_esc(cot_preco)} em {_esc(cot_data)} às {_esc(cot_hora)}
      <span class="muted">— Fonte: {_esc(cot_fonte)}</span>
    </div>
    <div class="toolbar">
      <button id="btn-modo" class="btn" type="button">Traduzir Economês (Modo Simples / Modo Técnico)</button>
      <button id="btn-copiar" class="btn btn-sec" type="button">Copiar resumo para o Gemini</button>
      <span id="copy-msg" aria-live="polite"></span>
    </div>
  </header>

  <section class="card">
    <h2>Síntese e Condição de Invalidação</h2>
    <p>{_esc(tese_txt)}</p>
    <p><strong>O que invalida a tese:</strong> {_esc(invalidacao)}</p>
  </section>

  {quant_section}
  {macro_html}
  {noticias_html}

  <section class="card">
    <h2>Auditoria Adversarial — 10 Ataques (A1 a A10)</h2>
    <p class="muted">Parecer atual: <strong>{_esc(parecer_status)}</strong></p>
    <table>
      <thead><tr><th>#</th><th>Ataque</th><th>Resultado</th><th>Observação</th></tr></thead>
      <tbody>{''.join(linhas_atq)}</tbody>
    </table>
  </section>

  <section class="card">
    <h2>Dicionário Rápido do Relatório</h2>
    <ul class="dic-list">{dic_html}</ul>
  </section>

  <footer class="aviso"><strong>Aviso obrigatório:</strong> {_esc(AVISO)}</footer>
</div>
<script>
(function() {{
  var btnModo = document.getElementById("btn-modo");
  btnModo.addEventListener("click", function() {{
    var b = document.body;
    if (b.classList.contains("modo-simples")) {{
      b.classList.remove("modo-simples");
      b.classList.add("modo-tecnico");
    }} else {{
      b.classList.remove("modo-tecnico");
      b.classList.add("modo-simples");
    }}
  }});
  var resumo = {resumo_gemini_json};
  var btnCopiar = document.getElementById("btn-copiar");
  var msg = document.getElementById("copy-msg");
  btnCopiar.addEventListener("click", function() {{
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(resumo).then(function() {{
        msg.textContent = "Resumo copiado!";
        setTimeout(function() {{ msg.textContent = ""; }}, 3000);
      }});
    }} else {{
      var ta = document.createElement("textarea");
      ta.value = resumo;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      msg.textContent = "Resumo copiado!";
      setTimeout(function() {{ msg.textContent = ""; }}, 3000);
    }}
  }});
}})();
</script>
</body>
</html>
"""
