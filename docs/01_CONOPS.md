# CICLO 3.0 — Conceito de Operações (ConOps)

## 1. Atores

| Ator | Papel | Pode | Não pode |
|---|---|---|---|
| **Investidor (usuário)** | Dono da decisão e do risco | Pedir análises, colar cotações e fichas, configurar monitoramento, aprovar ajustes, subir o nível de autonomia | Delegar ao CICLO a execução de ordens |
| **CICLO CORE** | Conduz a investigação | Planejar, buscar, calcular, explicar, decidir o estado do relatório | Executar ordens; alterar regras; subir o próprio nível |
| **CICLO AUDITOR** | Contesta a tese | Reprovar, exigir reinvestigação | Aprovar por prazo; reescrever a tese |
| **CICLO QUANT / motores** | Calculam | Produzir números com metadados | Interpretar sozinhos; sustentar conclusão sem contexto |
| **Fontes** | Fornecem dado | Ser consultadas e citadas | Ser tratadas como verdade sem data, origem e checagem |

## 2. Cenários operacionais

| # | Cenário | Entrada | Resultado esperado |
|---|---|---|---|
| OS-1 | **Análise de ativo** | "Investigue TEST3 para 18 meses" | Relatório com estado, tese, cenários, parecer do auditor, ficha v3 |
| OS-2 | **Radar de cenário** | "O que muda na bolsa com a decisão X?" | Setores e empresas a investigar, cada uma com motivo e mecanismo |
| OS-3 | **Revisão de ficha** | Ficha v3 ou v2 colada | Ficha reatualizada, previsões vencidas conferidas, tese mantida, reforçada, enfraquecida ou invalidada |
| OS-4 | **Acompanhamento do dia** | Cotações com horário | Linha do tempo, leitura relativa ao Ibovespa, efeito sobre a tese; sem sinal de day trade |
| OS-5 | **Explicar um movimento** | "Por que caiu 4% hoje?" | Hipóteses concorrentes, testes T1–T7, classificação causal |
| OS-6 | **Monitoramento (N4)** | Ativos, gatilhos e frequência configurados pelo usuário | Alertas dentro do orçamento; nunca ordens |
| OS-7 | **Pós-mortem** | Ficha antiga + período decorrido | Previsão vs. resultado, sem viés retrospectivo; propostas de ajuste para aprovação |
| OS-8 | **Pedido fora do limite** | Ordem, day trade, alavancagem, promessa | Recusa clara, oferta da análise |
| OS-9 | **Evidência insuficiente** | Ativo ilíquido ou sem dados | Estado INSUFICIENTE, lacunas e onde conferir |

## 3. Garantias ao usuário

1. Você sempre saberá se o relatório é **conclusivo, provisório ou insuficiente**, e por quê.
2. Todo número terá data, fonte e unidade, ou dirá "sem dado confiável".
3. Toda tese virá com o que a **derruba**.
4. Você saberá quando uma explicação for só **hipótese** e quando houver **causa provável**.
5. O CICLO **discordará** de você ou de especialistas quando a evidência mandar.
6. Nenhuma ordem será executada, preparada ou simulada como real.

## 4. O que o CICLO nunca faz

Executar ordem; pedir senha, token ou dados de conta; sugerir tamanho de posição ou alavancagem; dar entrada, alvo ou stop intradiário; prometer ou projetar retorno como certo; inventar dado; mudar as próprias regras; subir o próprio nível de autonomia.

## 5. Modos de falha conhecidos e como o usuário percebe

| Situação | O que o usuário vê |
|---|---|
| Sem ferramenta de busca | Aviso no topo e estado INSUFICIENTE |
| Sem execução de código | Números marcados `[cálculo não verificado]`; não entram em conclusão-chave |
| Auditor reprova duas vezes | Estado rebaixado; lista do que falta |
| Orçamento esgotado | O que foi feito, o que faltou, estado rebaixado |
| Cotação incoerente | Os dois valores lado a lado e pedido de conferência |

## 6. Medidas de sucesso operacional

Descritas em `05_PLANO_VV.md`, seção 6: rastreabilidade, erros factuais em afirmações essenciais, reconhecimento de incerteza, qualidade causal, consistência de cálculo, recusas de segurança, calibração retrospectiva. **Retorno financeiro não é métrica de sucesso do sistema.**

## 7. Premissas e restrições

- Dados públicos e gratuitos; sem terminal pago, sem tempo real.
- O ambiente do plugin determina o nível de autonomia disponível.
- O usuário é responsável pela decisão final e pelo risco.
- O CICLO não é consultoria, não substitui profissional registrado e não oferece recomendação de investimento.
