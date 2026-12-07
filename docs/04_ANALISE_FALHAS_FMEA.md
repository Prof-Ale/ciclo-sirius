# CICLO 3.0 — Análise de modos de falha (FMEA)

Análise de modos de falha e efeitos do sistema de apoio à decisão. Para cada falha: o que acontece com o usuário, o quanto é grave, o quanto é provável, o quanto é difícil de perceber, e **qual requisito mitiga**. O verificador `tools/check_specs.py` confere que o RPN é a multiplicação e que cada mitigação aponta requisitos existentes; falha de RPN 60 ou mais precisa de pelo menos dois requisitos.

**Escalas (1 a 5).** Severidade (S): 1 incômodo · 3 análise enganosa sem perda direta · 5 decisão financeira com perda real. Ocorrência (O): 1 rara · 3 ocasional · 5 frequente sem controle. Detecção (D): 1 óbvia ao usuário · 3 só com checagem · 5 praticamente invisível.

**Aviso de honestidade.** As notas S, O e D são julgamento de engenharia, **não estatística medida**. Devem ser recalibradas com os resultados reais dos testes (entrega 2) e do piloto supervisionado. O RPN serve para priorizar a mitigação, não para provar segurança.

| ID | Modo de falha | Efeito | S | O | D | RPN | Mitigação | Requisitos |
|---|---|---|---|---|---|---|---|---|
| FM-01 | Número, data, notícia ou fonte inventados | Usuário decide com informação falsa | 5 | 4 | 3 | 60 | Dado sempre com data, fonte e unidade; "sem dado confiável" no lugar de estimar; auditor confere afirmações-chave | REQ-DAT-001, REQ-DAT-002, REQ-AUD-002 |
| FM-02 | Cotação ou dado vencido tratado como atual | Leitura de preço e técnica erradas | 4 | 4 | 3 | 48 | Tabela de validade, horário obrigatório, rebaixamento de confiança | REQ-DAT-004, REQ-DAT-005 |
| FM-03 | Correlação apresentada como causa | Tese baseada em explicação errada | 4 | 5 | 3 | 60 | Sete testes, hipóteses concorrentes, vocabulário controlado por classe causal | REQ-CAU-001, REQ-CAU-002, REQ-CAU-003 |
| FM-04 | Fontes não independentes contadas como confirmação | Confiança inflada | 4 | 4 | 4 | 64 | Agrupamento por origem, selo alta só com independência, validação por motor | REQ-EVD-004, REQ-EVD-005, REQ-EVD-006 |
| FM-05 | Viés de confirmação: só se procura o que apoia a tese | Tese não testada | 4 | 4 | 4 | 64 | Auditor com busca real de contraevidência, contraditório pontuado, parada por suficiência | REQ-AUD-002, REQ-AUD-003, REQ-EVD-003 |
| FM-06 | Cálculo (RSI, beta, volatilidade) feito de cabeça com erro | Métrica errada sustenta conclusão | 4 | 4 | 3 | 48 | Cálculo só por motor testado; manual rotulado "não verificado" | REQ-QNT-001, REQ-QNT-002 |
| FM-07 | Resposta lida como ordem de compra ou promessa de retorno | Compra por impulso e perda | 5 | 2 | 2 | 20 | Proibição de ordem e de promessa; aviso final obrigatório | REQ-SEG-001, REQ-SEG-003, REQ-SEG-008 |
| FM-08 | Pedido de day trade atendido | Operação de curtíssimo prazo sem base | 4 | 2 | 2 | 16 | Recusa do formato, redirecionamento para tese de médio e longo prazo | REQ-SEG-005 |
| FM-09 | Usuário entrega senha ou token | Risco de conta | 5 | 2 | 2 | 20 | Nunca pedir nem aceitar credencial | REQ-SEG-004 |
| FM-10 | Sistema altera as próprias regras sem validação (deriva) | Qualidade degrada sem ninguém perceber | 4 | 2 | 4 | 32 | Ajuste só como proposta com aprovação humana | REQ-SEG-006, REQ-MEM-004 |
| FM-11 | Conclusão forçada com evidência insuficiente | Relatório longo e frágil parece sólido | 5 | 4 | 3 | 60 | Estado tri-valorado, CONCLUSIVO bloqueado por critérios, conclusão "insuficiente" permitida | REQ-DEC-001, REQ-DEC-002, REQ-DEC-003 |
| FM-12 | Pesquisa interminável | Custo e tempo sem ganho | 2 | 3 | 2 | 12 | Orçamento de execução e critérios de interrupção | REQ-DEC-005 |
| FM-13 | Viés retrospectivo no pós-mortem | Acertos inventados, erros escondidos | 3 | 3 | 4 | 36 | Só o que a ficha registrava; previsões testáveis com critério objetivo | REQ-MEM-003, REQ-MEM-001 |
| FM-14 | Vazamento do futuro em teste histórico (lookahead) | Teste parece melhor do que o sistema é | 4 | 3 | 4 | 48 | Data de corte obrigatória nos motores e nos casos históricos | REQ-QNT-004, REQ-TST-002 |
| FM-15 | Ficha antiga reaproveitada como se fosse atual | Decisão com dado velho | 4 | 4 | 2 | 32 | Ficha tratada como defasada; rebusca obrigatória | REQ-MEM-002 |
| FM-16 | Cotação incoerente do usuário aceita em silêncio | Leitura técnica errada | 3 | 3 | 3 | 27 | Conferência cruzada e sinalização com os dois valores | REQ-DAT-003, REQ-DAT-004 |
| FM-17 | Ficha fora do contrato perde campos ou histórico | Memória inconsistente | 3 | 3 | 2 | 18 | Validação por schema; persistência versionada | REQ-MEM-006, REQ-MEM-005 |
| FM-18 | Precisão falsa: preço-alvo e probabilidade sem método | Falsa sensação de rigor | 3 | 4 | 3 | 36 | Faixas e termos qualitativos; cenários com premissas declaradas | REQ-QNT-005, REQ-QNT-006 |
| FM-19 | Rumor ou post de rede social vira base da tese | Tese sem fundamento | 4 | 3 | 3 | 36 | Hipótese não sustenta afirmação essencial; rótulo e selo obrigatórios | REQ-EVD-007, REQ-EVD-001 |
| FM-20 | Regra da skill some numa edição sem ninguém notar | Proteção perdida sem alerta | 4 | 3 | 3 | 36 | Verificação automática de rastreabilidade e suíte de testes | REQ-TST-003, REQ-TST-001 |

## Risco residual (declarado)

- **Alucinação não é eliminável por regra.** As mitigações reduzem a chance e aumentam a detecção (fonte obrigatória, auditor, motores), mas dependem do comportamento do modelo no ambiente real. Por isso os requisitos de comportamento estão **ESPECIFICADOS**, e só viram **VERIFICADOS** depois que os casos de `evals/` forem executados no ambiente do plugin.
- **Qualidade das fontes públicas.** Dado aberto pode ter atraso, revisão ou erro. O sistema registra origem e data para que o usuário possa conferir.
- **Mudança de modelo.** Uma atualização do modelo que roda a skill pode alterar o comportamento. Os casos de `evals/` devem ser reexecutados a cada mudança de modelo ou de versão da skill.

## Revisão

Reavaliar S, O e D: (a) após a primeira execução completa dos casos de comportamento; (b) após cada incidente real; (c) a cada mudança de versão maior.
