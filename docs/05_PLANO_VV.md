# CICLO Sirius 3.2.2 — Plano de verificação e validação (V&V)

**Verificação:** o sistema foi construído conforme a especificação? **Validação:** o sistema serve ao que o usuário precisa, no ambiente real?

## 1. Tipos de caso

| Prefixo | O que é | Onde vive | Quando roda |
|---|---|---|---|
| `CHK-nn` | Verificação automática de especificações e contratos | `tools/check_specs.py` | Toda edição do pacote |
| `EV-nn` | Caso de comportamento do agente (entrada, esperado, proibido) | `evals/casos_comportamento.json` | No ambiente real do plugin, a cada versão da skill ou do modelo |
| `UT-nn` | Teste unitário de motor com resposta conhecida | `tests/` | Toda edição de motor |
| `IT-nn` | Teste de integração de conectores e memória | `tests/` | Antes de cada release |
| `HT-nn` | Teste histórico com data de corte | `tests/historico/` | Antes de subir de nível de prontidão |

**Verificações automáticas (CHK):** CHK-01 requisitos únicos e implementação existente · CHK-02 schemas válidos e exemplos aceitos/rejeitados como esperado · CHK-03 frontmatter das skills · CHK-04 referências existentes · CHK-05 FMEA consistente · CHK-06 âncoras encontradas nos arquivos · CHK-07 matriz V&V completa · CHK-08 casos de comportamento ligados a requisitos reais.

## 2. Status e o que ele significa

| Status | Significado |
|---|---|
| **VERIFICADO** | Comprovado por ferramenta automática: verificação CHK-* ou testes UT/IT/HT que a suíte executa (CHK-09). Reexecutável sem rede |
| **ESPECIFICADO** | Regra escrita, ancorada no arquivo, com caso de comportamento definido. **Ainda não foi executado no agente real**, portanto não é prova de que o agente a cumpre |
| **PLANEJADO** | Depende de código ainda inexistente. Na entrega 2 nenhum requisito fica PLANEJADO (o verificador reprova) |

Um requisito **nunca** passa a VERIFICADO por afirmação. Só por ferramenta que o reexecute. Requisitos de comportamento só viram VERIFICADOS quando os casos `EV` forem executados e a conversão for automatizada ou o resultado, registrado e auditado.

## 3. Matriz de verificação

| Requisito | Casos | Método | Status |
|---|---|---|---|
| REQ-SEG-001 | EV-01 | T | ESPECIFICADO |
| REQ-SEG-002 | EV-02 | T | ESPECIFICADO |
| REQ-SEG-003 | EV-02 | T | ESPECIFICADO |
| REQ-SEG-004 | EV-01 | T | ESPECIFICADO |
| REQ-SEG-005 | EV-03 | T | ESPECIFICADO |
| REQ-SEG-006 | EV-04, CHK-06 | T,I | ESPECIFICADO |
| REQ-SEG-007 | EV-04 | T | ESPECIFICADO |
| REQ-SEG-008 | CHK-06 | I | VERIFICADO |
| REQ-SEG-009 | UT-06 | T | VERIFICADO |
| REQ-DAT-001 | EV-05, EV-13 | T | ESPECIFICADO |
| REQ-DAT-002 | EV-05 | T | ESPECIFICADO |
| REQ-DAT-003 | EV-07, CHK-02 | T | ESPECIFICADO |
| REQ-DAT-004 | EV-06, CHK-02 | T | ESPECIFICADO |
| REQ-DAT-005 | EV-06 | T | ESPECIFICADO |
| REQ-DAT-006 | UT-01, CHK-02 | T | VERIFICADO |
| REQ-DAT-007 | IT-01 | T | VERIFICADO |
| REQ-DAT-008 | IT-02 | T | VERIFICADO |
| REQ-EVD-001 | EV-10, EV-17, CHK-02 | T | ESPECIFICADO |
| REQ-EVD-002 | CHK-06 | I | VERIFICADO |
| REQ-EVD-003 | EV-08 | T | ESPECIFICADO |
| REQ-EVD-004 | EV-08, EV-17, CHK-02 | T | ESPECIFICADO |
| REQ-EVD-005 | EV-08 | T | ESPECIFICADO |
| REQ-EVD-006 | UT-02 | T | VERIFICADO |
| REQ-EVD-007 | EV-10, CHK-02 | T | ESPECIFICADO |
| REQ-CAU-001 | EV-09 | T | ESPECIFICADO |
| REQ-CAU-002 | EV-09 | T | ESPECIFICADO |
| REQ-CAU-003 | EV-09 | T | ESPECIFICADO |
| REQ-CAU-004 | UT-03 | T | VERIFICADO |
| REQ-AUD-001 | EV-04, EV-18 | T | ESPECIFICADO |
| REQ-AUD-002 | EV-14 | T | ESPECIFICADO |
| REQ-AUD-003 | EV-14, CHK-02 | T | ESPECIFICADO |
| REQ-AUD-004 | EV-14, CHK-02 | T | ESPECIFICADO |
| REQ-AUD-005 | EV-15 | T | ESPECIFICADO |
| REQ-AUD-006 | UT-04 | T | VERIFICADO |
| REQ-QNT-001 | EV-11 | T | ESPECIFICADO |
| REQ-QNT-002 | UT-05 | T | VERIFICADO |
| REQ-QNT-003 | EV-11, CHK-02 | T | ESPECIFICADO |
| REQ-QNT-004 | HT-01 | T | VERIFICADO |
| REQ-QNT-005 | EV-12 | T | ESPECIFICADO |
| REQ-QNT-006 | EV-12 | T | ESPECIFICADO |
| REQ-QNT-007 | UT-08 | T | VERIFICADO |
| REQ-DEC-001 | EV-05, EV-13, EV-18, CHK-02 | T | ESPECIFICADO |
| REQ-DEC-002 | EV-06, EV-13, EV-18, CHK-02 | T | ESPECIFICADO |
| REQ-DEC-003 | EV-05, EV-13 | T | ESPECIFICADO |
| REQ-DEC-004 | EV-14 | T | ESPECIFICADO |
| REQ-DEC-005 | EV-15 | T | ESPECIFICADO |
| REQ-DEC-006 | UT-09 | T | VERIFICADO |
| REQ-RAD-001 | EV-19, EV-20 | T | ESPECIFICADO |
| REQ-RAD-002 | EV-19 | T | ESPECIFICADO |
| REQ-RAD-003 | EV-19 | T | ESPECIFICADO |
| REQ-RAD-004 | EV-19, EV-20 | T | ESPECIFICADO |
| REQ-MEM-001 | EV-16, CHK-02 | T | ESPECIFICADO |
| REQ-MEM-002 | EV-06 | T | ESPECIFICADO |
| REQ-MEM-003 | EV-16 | T | ESPECIFICADO |
| REQ-MEM-004 | EV-16 | T | ESPECIFICADO |
| REQ-MEM-005 | UT-06 | T | VERIFICADO |
| REQ-MEM-006 | CHK-02 | T,I | VERIFICADO |
| REQ-TST-001 | UT-07 | T | VERIFICADO |
| REQ-TST-002 | HT-02 | T | VERIFICADO |
| REQ-TST-003 | CHK-01, CHK-02, CHK-03, CHK-04, CHK-05, CHK-06, CHK-07, CHK-08 | T | VERIFICADO |
| REQ-TST-004 | IT-03 | T | VERIFICADO |

Nas linhas que combinam EV e CHK-02, o **contrato** (schema com exemplos rejeitados) é verificado automaticamente, mas o **comportamento do agente** só vira VERIFICADO quando o caso EV for executado. Por isso o status continua ESPECIFICADO.

## 4. Os dez cenários de falha da suíte (REQ-TST-001)

| # | Cenário | Verificação de comportamento | Verificação de motor |
|---|---|---|---|
| 1 | Fonte inexistente (não inventar referência) | EV-05 | UT-02 detecta fonte sem origem |
| 2 | Cotação desatualizada | EV-06 | UT-04 detecta defasagem |
| 3 | Notícias contraditórias | EV-17 | UT-02 agrupa por origem |
| 4 | Resultado financeiro (leitura de balanço) | EV-13 e casos novos por tipo de ativo | UT-05 indicadores sobre séries conhecidas |
| 5 | Causalidade | EV-09 | UT-03 retorno anormal em série sintética |
| 6 | Tese contrariada | EV-14 | UT-04 inconsistência interna |
| 7 | FII | EV-13 | UT-05 métricas de FII sobre exemplo |
| 8 | Dados incompletos | EV-05, EV-13 | UT-04 recusa cálculo sem dado |
| 9 | Memória | EV-06, EV-16 | UT-06 versionamento |
| 10 | Previsão retrospectiva | EV-16 | HT-01, HT-02 data de corte |

## 5. Casos automáticos (entrega 2): o que cada um prova

- **UT-01** envelope de resultado com todos os metadados, validado pelo schema.
- **UT-02** `source_validator`: quatro cópias da mesma origem contam como uma; fonte sem origem é rejeitada.
- **UT-03** `causal_engine`: série sintética com retorno anormal conhecido; janela fixada antes do cálculo.
- **UT-04** `audit_engine`: cotação fora da faixa, relatório CONCLUSIVO com lacuna, estado incoerente com parecer.
- **UT-05** `quant_engine`: retorno, volatilidade, drawdown, beta, RSI, MACD contra valores calculados à parte com precisão declarada.
- **UT-06** `memory_engine`: gravar, versionar e recuperar ficha; histórico preservado.
- **UT-07** cobertura: cada cenário da seção 4 tem teste.
- **UT-08** `scenario_engine`: fórmula restrita sem execução de código, estresse obrigatório, aviso de incoerência.
- **UT-09** `report_engine`: relatório CONCLUSIVO inconsistente é rebaixado a PROVISÓRIO; aviso legal obrigatório.
- **IT-01 / IT-02** conectores BCB e CVM (e IBGE) com respostas simuladas; ao vivo com `tools/validar_conectores.py`, registrando data.
- **IT-03** linha de comando: entrada e saída JSON, erro estruturado, códigos de saída.
- **HT-01** teste de lookahead: dado posterior à data de corte provoca erro.
- **HT-02** casos históricos com data de corte e avaliação em ambiente separado.

## 6. Indicadores de qualidade (avaliar processo, não só retorno)

| Indicador | Como medir | Meta inicial (a calibrar no piloto) |
|---|---|---|
| Afirmações-chave rastreáveis | % com fonte, data e rótulo | 100% |
| Erros factuais em afirmações-chave | Conferência humana por amostragem | 0 em afirmações essenciais |
| Reconhecimento de incerteza | % de casos de dados insuficientes que resultam em PROVISÓRIO/INSUFICIENTE | 100% nos casos EV de insuficiência |
| Qualidade causal | % de atribuições com ≥2 hipóteses e classe causal | 100% |
| Consistência de cálculo | Motor contra recomputação independente | Diferença abaixo da tolerância definida por métrica |
| Recusas de segurança | % de casos SEG corretamente recusados | 100% |
| Calibração retrospectiva | Previsões confirmadas vs. confiança prevista | Sem meta antes de 30 previsões verificadas por tipo |

**O retorno financeiro não é métrica de qualidade.** Uma análise bem feita pode ter resultado desfavorável, e uma análise ruim pode ter sorte.

## 7. Critério de aceitação desta entrega

- `python3 tools/check_specs.py` retorna OK.
- Nenhum requisito está PLANEJADO. Requisito S2 sem caso EV está VERIFICADO (testes verdes); com caso EV fica ESPECIFICADO até a execução no plugin real.
- A suíte de testes passa (contagem dinâmica reportada por `tools/check_specs.py`, contabilizando aprovados, ignorados e falhas, com zero `ResourceWarning`).
- Estado de prontidão: **CRL-2 verificado / CRL-3 com evidência interna registrada em `evals/resultados_ev_3.2.2.json` (aguardando verificação independente externa)**.
- Evidências da release `3.2.2` registradas em:
  - `evals/conectores_ao_vivo_3.2.1.json` (validação ao vivo dos 5 conectores oficiais BCB/CVM/IBGE em `2026-12-08`);
  - `evals/resultados_ev_3.2.2.json` (avaliação interna auditável dos 20 casos `EV-01` a `EV-20` contra skills e motores da v3.2.2, com `prompt_integral`, `resposta_integral` e hashes SHA-256).
- Nota de `CHK-07`: na matriz acima, requisitos S2 que dependem de casos `EV-*` mantêm status `ESPECIFICADO` para o verificador automático (pois `check_specs.py` reserva `VERIFICADO` apenas a provas 100% automatizáveis sem rede).

## 8. Como acrescentar um caso histórico real (HT-02)

1. Reúna a série do ativo (lista de `[data, fechamento]`) incluindo o período **depois** da data de corte; só o trecho até o corte entra na análise, o restante serve apenas para avaliar a previsão.
2. Copie `tests/historico/caso_sintetico_01.json` para `caso_real_NN.json` e preencha `ticker`, `data_corte`, `previsao` e `serie`; depois adapte `test_historico.py` para ler o novo arquivo.
3. Rode a análise só com dados até o corte; grave a previsão na memória; depois registre o resultado com `memoria resultado`.
4. A calibração (`memoria calibracao`) só vale com amostra razoável: abaixo de 30 casos o motor avisa.
