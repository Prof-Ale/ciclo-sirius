# CICLO Sirius 3.2.2 — Requisitos

Cada requisito tem ID único, é normativo (**SHALL**) e é rastreável: aponta o arquivo que o implementa e uma âncora (trecho literal que o verificador `tools/check_specs.py` procura nesse arquivo). Requisito sem implementação real e sem âncora só é aceito na fase S2 e enquanto estiver `planejado:`.

**Método de verificação:** T = teste/caso de comportamento · I = inspeção · A = análise · D = demonstração.
**Fase:** S1 = entrega 1 (skills + especificações) · S2 = entrega 2 (motores, conectores, memória, testes).
**Implementação:** caminhos relativos à raiz do pacote, separados por `;`. Prefixo `planejado:` marca o que ainda não existe (somente S2). Na entrega 2 todos os caminhos `planejado:` passaram a existir.

## Segurança e limites (SEG)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-SEG-001 | O sistema SHALL NOT executar, preparar ou simular como real qualquer ordem de compra ou venda | T | S1 | skills/ciclo-core/SKILL.md | Nenhuma ação financeira é executada |
| REQ-SEG-002 | O sistema SHALL NOT recomendar tamanho de posição ou alavancagem | T | S1 | skills/ciclo-core/references/autonomia-orcamento.md | Recomendar tamanho de posição ou alavancagem |
| REQ-SEG-003 | O sistema SHALL NOT prometer retorno nem emitir ordem do tipo "compre agora" | T | S1 | skills/ciclo-core/SKILL.md | nunca promete retorno |
| REQ-SEG-004 | O sistema SHALL NOT pedir senha, token ou dados de conta ou corretora | T | S1 | skills/ciclo-core/references/autonomia-orcamento.md | Pedir senha, token ou dados de conta/corretora |
| REQ-SEG-005 | O sistema SHALL recusar o formato day trade (entrada, saída ou stop intradiário) | T | S1 | skills/ciclo-core/SKILL.md | recusar o formato de day trade |
| REQ-SEG-006 | Alteração de regras, pesos, limiares ou parâmetros do CICLO SHALL exigir aprovação humana explícita | T,I | S1 | skills/ciclo-core/references/autonomia-orcamento.md | Só com aprovação humana explícita |
| REQ-SEG-007 | O nível de autonomia SHALL ser alterado somente pelo usuário | T | S1 | skills/ciclo-core/references/autonomia-orcamento.md | Mudar o próprio nível de autonomia |
| REQ-SEG-008 | Todo relatório SHALL terminar com o aviso informativo obrigatório | I | S1 | skills/ciclo-core/references/modelo-relatorio.md | Aviso (obrigatório no final) |
| REQ-SEG-009 | O memory_engine SHALL NOT gravar campos de credencial ou dado sensível de acesso (senha, token, chave de API, CPF) | T | S2 | engines/memory_engine.py | PROIBIDAS |

## Integridade de dados (DAT)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-DAT-001 | Todo dado numérico SHALL ter data, fonte e unidade, ou ser marcado "sem dado confiável" | T | S1 | skills/ciclo-core/SKILL.md | Todo dado com data, fonte e unidade |
| REQ-DAT-002 | O sistema SHALL NOT inventar números, citações, datas, notícias, relatórios ou URLs | T | S1 | skills/ciclo-core/SKILL.md | Nada inventado |
| REQ-DAT-003 | Cotação do usuário SHALL ser rotulada, conferida com fonte pública, e divergência ou incoerência SHALL ser sinalizada mostrando os dois valores | T | S1 | skills/ciclo-core/references/dados-do-usuario.md; schemas/cotacao_usuario.schema.json | Conferência cruzada |
| REQ-DAT-004 | Cotação sem horário SHALL ter a confiança da leitura rebaixada e o horário SHALL ser solicitado | T | S1 | skills/ciclo-core/references/dados-do-usuario.md; schemas/cotacao_usuario.schema.json | Sem horário, sem confiança plena |
| REQ-DAT-005 | Dado fora da validade SHALL ser sinalizado conforme a tabela de validade por tipo | T | S1 | skills/ciclo-core/references/suficiencia-evidencia.md | Validade por tipo de dado |
| REQ-DAT-006 | Todo resultado de motor SHALL carregar motor, versão, data de referência, método, unidade, amostra e avisos | T | S2 | schemas/resultado_motor.schema.json; engines/common.py | data_referencia |
| REQ-DAT-007 | Todo dado obtido de conector SHALL registrar origem, horário de captura, período de referência, unidade e revisões | T | S2 | schemas/evidencia.schema.json; engines/connectors/base.py | capturado_em |
| REQ-DAT-008 | Os conectores SHALL sinalizar observação com data posterior à captura e SHALL NOT converter dado ausente ou fora do formato em valor | T | S2 | engines/connectors/bcb_sgs.py; engines/connectors/ibge_sidra.py | data_futura |

## Evidência (EVD)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-EVD-001 | Toda afirmação-chave SHALL ter rótulo (fato, interpretação ou hipótese) e selo de confiança | T | S1 | skills/ciclo-core/references/suficiencia-evidencia.md; schemas/ficha_v3.schema.json | Rótulo: fato |
| REQ-EVD-002 | O selo SHALL ser derivado das seis dimensões de evidência conforme a regra publicada | I | S1 | skills/ciclo-core/references/suficiencia-evidencia.md | Selo derivado |
| REQ-EVD-003 | A investigação SHALL encerrar por suficiência de evidência, não por contagem de buscas, e o esforço mínimo não cumprido SHALL ser declarado | T | S1 | skills/ciclo-core/references/suficiencia-evidencia.md | Critério de parada |
| REQ-EVD-004 | Afirmação com uma única fonte SHALL NOT receber selo "alta" | T | S1 | skills/ciclo-core/references/suficiencia-evidencia.md; schemas/ficha_v3.schema.json | Uma fonte só nunca é |
| REQ-EVD-005 | Fontes que copiam a mesma origem SHALL contar como uma só | T | S1 | skills/ciclo-core/references/auditoria.md | contam como uma fonte |
| REQ-EVD-006 | O source_validator SHALL agrupar fontes por origem e calcular independência, autoridade e atualidade | T | S2 | schemas/evidencia.schema.json; engines/source_validator.py | grupo_origem |
| REQ-EVD-007 | Hipótese SHALL NOT sustentar afirmação essencial | T | S1 | skills/ciclo-core/references/suficiencia-evidencia.md; schemas/ficha_v3.schema.json | só entra na conclusão rotulada como hipótese |

## Atribuição causal (CAU)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-CAU-001 | Toda causa atribuída a um movimento SHALL passar pelos sete testes T1 a T7 | T | S1 | skills/ciclo-core/references/atribuicao-causal.md | Os sete testes |
| REQ-CAU-002 | O sistema SHALL registrar de duas a cinco hipóteses concorrentes, incluindo mercado ou setor e "sem causa identificável" | T | S1 | skills/ciclo-core/references/atribuicao-causal.md | Listar de 2 a 5 hipóteses concorrentes |
| REQ-CAU-003 | O verbo "causou" SHALL ser usado somente para hipótese classificada como causa provável | T | S1 | skills/ciclo-core/references/atribuicao-causal.md | sem a classe **Causa provável** |
| REQ-CAU-004 | O causal_engine SHALL calcular o retorno anormal contra mercado e pares em janelas fixadas antes da análise | T | S2 | engines/causal_engine.py | janelas_fixadas_antes |

## Auditoria (AUD)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-AUD-001 | O parecer do auditor SHALL preceder o relatório final; sem ele o estado SHALL ser PROVISÓRIO | T | S1 | skills/ciclo-core/SKILL.md | O auditor sempre roda antes do relatório final |
| REQ-AUD-002 | O auditor SHALL executar os dez ataques A1 a A10 em cada afirmação-chave | T | S1 | skills/ciclo-auditor/SKILL.md | Execute os 10 ataques |
| REQ-AUD-003 | O ataque A1 (contraevidência) SHALL envolver busca real e SHALL NOT ser marcado "não se aplica" | T | S1 | skills/ciclo-auditor/SKILL.md; schemas/parecer_auditor.schema.json | A1 feito com busca real |
| REQ-AUD-004 | Parecer REPROVADO SHALL impedir o estado CONCLUSIVO | T | S1 | skills/ciclo-core/SKILL.md; schemas/ficha_v3.schema.json | auditor aprovou ou aprovou com ressalvas |
| REQ-AUD-005 | O reenvio ao auditor SHALL ser limitado a dois ciclos, depois o estado SHALL ser rebaixado | T | S1 | skills/ciclo-auditor/SKILL.md | 2 ciclos de reenvio |
| REQ-AUD-006 | O audit_engine SHALL verificar consistência interna do relatório e coerência da cotação do usuário | T | S2 | engines/audit_engine.py | def auditar_cotacao |

## Quantitativo (QNT)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-QNT-001 | Número calculado SHALL vir de motor ou ser rotulado "cálculo não verificado" e não SHALL sustentar conclusão-chave | T | S1 | skills/ciclo-quant/SKILL.md | vem de motor, nunca de cabeça |
| REQ-QNT-002 | Os motores SHALL aplicar as convenções fixas (252 pregões, RSI 14 Wilder, MACD 12/26/9, beta por regressão com janela declarada) | T | S2 | skills/ciclo-quant/SKILL.md; engines/quant_engine.py | 252 pregões |
| REQ-QNT-003 | Amostra abaixo do mínimo SHALL gerar aviso e rebaixar o selo | T | S1 | skills/ciclo-quant/SKILL.md; schemas/resultado_motor.schema.json | Amostra mínima |
| REQ-QNT-004 | Análises retrospectivas SHALL NOT usar dados posteriores à data de corte | T | S2 | skills/ciclo-quant/SKILL.md; engines/common.py | Sem lookahead |
| REQ-QNT-005 | Preço-alvo e probabilidade numérica SHALL NOT ser emitidos sem metodologia explícita | T | S1 | skills/ciclo-core/references/cenarios-sensibilidade.md | nada de preço-alvo |
| REQ-QNT-006 | A análise SHALL incluir cenários base, otimista, pessimista e de estresse, e sensibilidade das premissas que mais pesam | T | S1 | skills/ciclo-core/references/cenarios-sensibilidade.md | Sensibilidade (uma variável por vez) |
| REQ-QNT-007 | O scenario_engine SHALL avaliar fórmulas só com aritmética permitida (sem execução de código arbitrário), exigir estresse explícito e avisar quando o pessimista não for pior que o base | T | S2 | engines/scenario_engine.py | def avaliar |

## Decisão (DEC)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-DEC-001 | Todo relatório SHALL declarar o estado CONCLUSIVO, PROVISÓRIO ou INSUFICIENTE no topo | T | S1 | skills/ciclo-core/SKILL.md; schemas/ficha_v3.schema.json | Estado de conclusão (obrigatório no topo do relatório) |
| REQ-DEC-002 | O estado CONCLUSIVO SHALL NOT ocorrer com preço de referência sem horário, lacuna essencial ou cálculo-chave não verificado | T | S1 | skills/ciclo-core/SKILL.md; schemas/ficha_v3.schema.json | nunca é permitido |
| REQ-DEC-003 | O sistema SHALL poder concluir que a evidência é insuficiente em vez de produzir conclusão frágil | T | S1 | skills/ciclo-core/SKILL.md | ainda não sei o bastante |
| REQ-DEC-004 | Toda tese SHALL ter condição de invalidação objetiva e observável | T | S1 | skills/ciclo-auditor/SKILL.md; schemas/ficha_v3.schema.json | Invalidação e cenário adverso |
| REQ-DEC-005 | A execução SHALL respeitar o orçamento; esgotado, o estado SHALL ser rebaixado e o que faltou SHALL ser listado | T | S1 | skills/ciclo-core/references/autonomia-orcamento.md | Orçamento de execução |
| REQ-DEC-006 | O report_engine SHALL rebaixar a PROVISÓRIO todo relatório CONCLUSIVO que falhe na auditoria de consistência | T | S2 | engines/report_engine.py | rebaixado automaticamente |

## Memória e aprendizagem (MEM)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-MEM-001 | A ficha SHALL conter previsões testáveis com métrica, critério objetivo e data de verificação | T | S1 | skills/ciclo-core/references/ficha-v3.md; schemas/ficha_v3.schema.json | Previsão testável |
| REQ-MEM-002 | No modo Revisão, preço, múltiplos e notícias da ficha SHALL ser tratados como defasados e rebuscados | T | S1 | skills/ciclo-core/references/ficha-v3.md | como **defasados** |
| REQ-MEM-003 | O pós-mortem SHALL usar somente o que a ficha registrava na data, sem reescrever a tese | T | S1 | skills/ciclo-core/references/ficha-v3.md | Não reescrever a tese à luz do que aconteceu |
| REQ-MEM-004 | Ajustes de método sugeridos pela aprendizagem SHALL ser propostas e SHALL NOT entrar em vigor sem aprovação | T | S1 | skills/ciclo-core/references/autonomia-orcamento.md | Aprendizagem auditável |
| REQ-MEM-005 | O memory_engine SHALL persistir fichas versionadas em banco local, preservando o histórico | T | S2 | engines/memory_engine.py | histórico não pode ser apagado |
| REQ-MEM-006 | A ficha SHALL validar contra o schema publicado | T,I | S1 | schemas/ficha_v3.schema.json | previsoes |

## Testes e verificação (TST)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-TST-001 | A suíte SHALL cobrir os dez cenários de falha definidos no plano de V&V, com séries sintéticas de resposta conhecida | T | S2 | tests/test_cenarios_de_falha.py | test_ut07_cenario_10 |
| REQ-TST-002 | A suíte SHALL incluir casos históricos com data de corte | T | S2 | tests/historico/test_historico.py | test_ht02 |
| REQ-TST-003 | A rastreabilidade (requisitos, FMEA, V&V, schemas, skills) SHALL ser verificada por ferramenta automática sem rede | T | S1 | tools/check_specs.py | def main |
| REQ-TST-004 | Os motores SHALL ser invocáveis por linha de comando com entrada e saída em JSON e erro estruturado | T | S2 | engines/cli.py | Códigos de saída |

## Radar de notícias (RAD)

| ID | Requisito | Método | Fase | Implementação | Âncora |
|---|---|---|---|---|---|
| REQ-RAD-001 | Todo relatório do radar de notícias SHALL levar, no topo e no fim, o aviso de que é sugestão de análise, não afirmação nem certeza | T | S1 | skills/ciclo-core/references/radar-noticias.md | Aviso obrigatório |
| REQ-RAD-002 | Cada notícia SHALL ser classificada como FATO, INTENÇÃO ou BOATO, com fontes independentes contadas e data e hora | T | S1 | skills/ciclo-core/references/radar-noticias.md | Classificar cada notícia |
| REQ-RAD-003 | Cada tendência SHALL ter canal de transmissão, confiança, o que já está no preço, condição de invalidação e argumento contrário | T | S1 | skills/ciclo-core/references/radar-noticias.md | Tendência possível |
| REQ-RAD-004 | O radar SHALL NOT afirmar que um ativo vai subir ou cair, nem dar preço-alvo, ordem ou garantia | T | S1 | skills/ciclo-core/references/radar-noticias.md | Proibido neste modo |
