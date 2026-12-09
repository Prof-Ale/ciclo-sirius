# CICLO Sirius 3.2.2 — pacote completo

Evolução do CICLO v2 (agente investidor para a B3) organizada em **3 pilares**:
1. **Motores Determinísticos e Dados Oficiais (`engines/`):** Python 3.10+ puro (biblioteca padrão) — cotações de ativos listados na B3 (via Yahoo Finance — fonte secundária de mercado), balanços oficiais CVM DFP/ITR com cache (`cvm_dados`), motor fundamentalista (`fundamental_engine`), quantitativo (`quant_engine`), macro oficial BCB/IBGE, coletor RSS com trava temporal (`noticias_feed`), auditoria (`audit_engine`), memória imutável SQLite + **Pós-Mortem** idempotente (`memory_engine`), relatório HTML autocontido (`report_engine`) e CLI unificada (`engines/cli.py`, incluindo o subcomando `pipeline`).
2. **Camada Didática e Especialistas Setoriais (`skills/`):** `ciclo-core`, `ciclo-auditor`, `ciclo-quant`, **Tradutor de Economês** (`tradutor-economes.md`) e 5 guias especialistas por classe de ativo (`bancos-seguradoras`, `varejo-consumo`, `commodities-estatais`, `fiis`, `etfs-bdrs`).
3. **Experiência Zero-Atrito para Usuário Final:** **Painel Web Local** (`ABRIR_PAINEL.bat` → `http://127.0.0.1:8765`, com proteção CSRF por token aleatório gerado por instância do servidor `X-CICLO-Token` para proteger o loopback contra requisições cross-origin, Termômetro Semanal B3, botão Salvar no Histórico e glossário interativo), instalador automático com limpeza controlada (`INSTALAR.bat`), atualizador transacional com staging e rollback (`ATUALIZAR.bat` + aviso automático via `versao.json`) e guia leigo (`COMECE_AQUI.md`).

> **Baselines históricas:** as baselines `v2` (`baseline-v2/`), `3.2.0` e `3.2.1` são preservadas como snapshots/tags fora do ZIP de distribuição runtime.

**Estado:** **CRL-2 verificado / CRL-3 com evidência interna registrada em `evals/resultados_ev_3.2.2.json` (aguardando verificação independente externa)** — suíte automática verificada dinamicamente por `python3 tools/check_specs.py` com zero `ResourceWarning`.

## O que tem aqui

| Pasta | Conteúdo |
|---|---|
| `skills/` | `ciclo-core` (orquestrador + referências + 5 especialistas setoriais), `ciclo-auditor`, `ciclo-quant` |
| `engines/` | Motores em Python puro (3.10+, sem dependências): quant, fundamental, evento (causal), cenários, validador de fontes, auditoria, memória (SQLite + Pós-Mortem), relatório HTML/MD, painel web local, conectores B3 / BCB / CVM / IBGE / RSS, CLI |
| `tests/` | Suíte automatizada (contagem dinâmica via `tools/check_specs.py`): unitários, integração, 10 cenários de falha, históricos, segurança CSRF e UI |
| `schemas/` | 5 contratos JSON + exemplos aceitos e rejeitados |
| `docs/` | Arquitetura, ConOps, 61 requisitos, contratos, FMEA, plano de V&V, ADR, níveis de prontidão |
| `evals/` | 20 casos de comportamento (`EV-01` a `EV-20`) e relatórios de evidência |
| `tools/check_specs.py` | Verificador: rastreabilidade + roda a suíte de testes (contabilizando aprovados, ignorados e falhas) |
| `tools/verificar_banco.py` | Verificador somente leitura (`mode=ro`) da integridade, triggers, índices e hashes do `ciclo_memoria.db` |
| `tools/validar_conectores.py` | Teste ao vivo dos conectores oficiais (precisa de internet) |

## Instalar no Windows (automático)

Extraia o ZIP e dê duplo clique em `INSTALAR.bat`: ele instala o Python se faltar, instala o `jsonschema`, copia o CICLO para a pasta `CICLO` do usuário e roda a verificação, os testes e o teste das fontes de dados. Detalhes em `LEIA-ME-INSTALACAO.txt`. Ele só prepara a máquina; as skills no Claude, ChatGPT ou Gemini se configuram à parte.

## Instalar (manual)

1. Skills: suba as três pastas de `skills/` como skills do plugin (ou o pacote inteiro, se o seu criador de plugins aceitar).
2. Motores: precisam rodar onde o agente tem shell com Python 3.10+. Mantenha a pasta `engines/` na raiz do pacote. Sem shell, o agente usa o fallback `[cálculo não verificado]`.
3. Mantenha a v2 instalada até validar a v3, ou desative uma das duas.

## Verificar

```
pip install jsonschema
python3 tools/check_specs.py                         # especificações + suíte (deve terminar em OK)
python3 -m unittest discover -s tests -t .           # só os testes
python3 tools/validar_conectores.py                  # BCB e CVM ao vivo (internet)
```

## Usar os motores

```
python3 -m engines pipeline --modo completo --ativo MGLU3 --incluir-cvm
python3 -m engines quant rsi --serie ativo.json
python3 -m engines quant beta --serie ativo.json --indice ibov.json --janela 252
python3 -m engines evento --ativo a.json --indice i.json --data 2025-05-20 --estimacao 120 --pre 5 --pos 5
python3 -m engines bcb --serie 432 --ultimos 12
```
Entrada principal: `engines/cli.py` (`python3 -m engines <subcomando>`). Saída em JSON; erro sai como `{"erro","tipo"}` com código 2.

## Limites (leia)

- Os motores estão provados pelos testes; o **comportamento do agente** só os casos EV mostram.
- Conectores: BCB, CVM e IBGE responderam ao vivo em 06/12/2026 no meu ambiente (IPCA do IBGE bate com o do BCB). O IBGE oscilou (antes deu bloqueio), por isso o aviso `conector_nao_validado_ao_vivo` permanece até você rodar `tools/validar_conectores.py` no seu ambiente.
- O caso histórico HT-02 é sintético. Com séries reais suas, o plano V&V explica como acrescentar casos.
- Pesos do FMEA e metas do V&V são julgamento, para calibrar com você.
- Não testei a instalação no seu criador de plugins.
- Não executa ordens e não é recomendação de investimento.
