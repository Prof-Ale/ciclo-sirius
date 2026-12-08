# CICLO 3.0 — Registro de decisões de arquitetura (ADR)

Cada decisão: contexto, decisão, alternativas rejeitadas e consequências. Status: **Aceita** (vale), **Proposta** (aguarda você).

## ADR-001 Preservar o nome CICLO e as 10 etapas
**Contexto:** a v2 tem metodologia reconhecida pelo usuário. **Decisão:** manter nome, 10 etapas e a distinção fato/interpretação/hipótese; permitir adaptar sequência e profundidade por tipo de ativo. **Rejeitado:** recomeçar do zero. **Consequência:** continuidade e migração simples. **Status:** Aceita.

## ADR-002 v2 e 3.2.0 como baselines imutáveis
**Decisão:** `baseline-v2/` (v2 original) e o pacote `3.2.0` não são editados; são preservados como snapshots/tags fora do ZIP de distribuição runtime. **Consequência:** plano de retorno e base de comparação sem inflar o pacote entregue ao usuário final. **Status:** Aceita.

## ADR-003 Papéis analíticos lógicos, não oito modelos
**Contexto:** a proposta externa sugeria macro, fundamentos, mercado, política, investigação e quant como agentes independentes. **Decisão:** CORE, AUDITOR e QUANT são skills; os demais são **perfis de trabalho** do núcleo, delegáveis a subagentes quando o ambiente permitir. **Rejeitado:** multiagente completo agora. **Motivo:** agentes do mesmo modelo compartilham viés; custo e latência multiplicam; o ganho de qualidade vem do auditor adversarial, dos motores e da memória. **Revisão:** reavaliar quando os casos de comportamento mostrarem que um papel específico é o gargalo. **Status:** Aceita.

## ADR-004 Motores em Python com biblioteca padrão
**Decisão:** Python 3.10+, só biblioteca padrão, funções puras, versão por motor. **Rejeitado:** pandas/numpy como dependência obrigatória. **Motivo:** portabilidade, auditabilidade, zero instalação. **Consequência:** cálculos mais verbosos; desempenho adequado a séries de milhares de pontos. **Status:** Aceita.

## ADR-005 Memória em SQLite local mais ficha JSON portátil
**Decisão:** `memory_engine` grava em SQLite local; a ficha JSON continua sendo a unidade portátil que o usuário pode guardar. **Rejeitado:** banco hospedado (custo, dependência). **Consequência:** funciona offline e sem custo; o usuário controla os dados. **Status:** Aceita.

## ADR-006 Nenhuma execução de ordens
**Decisão:** o CICLO nunca executa, prepara ou simula como real uma ordem. **Rejeitado:** integração com corretoras. **Motivo:** risco financeiro e jurídico; contraria o princípio de autonomia intelectual sem autonomia financeira. **Status:** Aceita; reversível só por decisão explícita do usuário e nova análise de risco.

## ADR-007 Somente dados abertos e gratuitos
**Decisão:** BCB, CVM, IBGE e Tesouro como conectores; cotações vêm do usuário. **Rejeitado:** provedores pagos. **Motivo:** custo zero e licenciamento claro. **Consequência:** sem tempo real. **Status:** Aceita.

## ADR-008 Aprendizagem como proposta
**Decisão:** o sistema mede previsão vs. resultado e **sugere** ajustes; nenhum parâmetro muda sem aprovação. **Rejeitado:** autoajuste. **Motivo:** deriva silenciosa e perda de auditabilidade. **Status:** Aceita.

## ADR-009 Estado de conclusão tri-valorado
**Decisão:** CONCLUSIVO, PROVISÓRIO, INSUFICIENTE no topo de todo relatório, com regras de bloqueio executáveis no contrato. **Rejeitado:** relatório sempre "completo". **Motivo:** evitar conclusão frágil com aparência de rigor. **Status:** Aceita.

## ADR-010 Suficiência de evidência substitui contagem de buscas
**Decisão:** seis dimensões pontuadas por afirmação; mínimos da v2 viram piso de esforço. **Rejeitado:** manter só contagem. **Motivo:** quatro buscas podem ser quatro cópias da mesma notícia. **Consequência:** mais julgamento do modelo, compensado pelo auditor e pelo validador. **Status:** Aceita.

## ADR-011 Rastreabilidade verificada por ferramenta
**Decisão:** `tools/check_specs.py` falha a verificação quando requisito, âncora, FMEA, V&V ou contrato quebra. **Motivo:** especificação que ninguém confere apodrece. **Status:** Aceita; testada com seis defeitos provocados de propósito, todos detectados.

## ADR-012 Estado "verificado" só por ferramenta
**Decisão:** comportamento do agente é ESPECIFICADO até os casos `EV` serem executados no ambiente real. **Motivo:** honestidade sobre o que foi provado. **Status:** Aceita.

## ADR-013 Padrões de engenharia: práticas emprestadas, sem certificação
**Contexto:** o pedido citava padrões de agências e empresas espaciais e de IA. **Decisão:** adotar práticas reconhecidas (ConOps, requisitos com verbo normativo e ID, matriz de rastreabilidade, ICD, FMEA, V&V por método, gates de prontidão, ADR) **sem alegar conformidade ou certificação com qualquer padrão específico**. **Status:** Aceita.

## ADR-014 Distribuição como plugin com três skills
**Decisão:** pacote com `ciclo-core`, `ciclo-auditor`, `ciclo-quant` e manifesto de plugin. **Pendente:** instalar no ambiente do usuário e confirmar o formato aceito pelo criador de plugins. **Status:** Proposta; depende de teste do usuário.
