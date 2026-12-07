# Atribuição causal de movimentos

Objetivo: explicar **por que** um ativo se moveu sem transformar coincidência em causa. Trabalha com **hipóteses concorrentes**, evidência a favor e contra, e uma classificação honesta no fim.

## Os sete testes (obrigatórios para qualquer causa atribuída a um movimento)

| # | Teste | O que verificar |
|---|---|---|
| T1 | **Ordem temporal** | O movimento começou antes, durante ou depois do fato? Usar horário quando houver. Movimento antes pode indicar vazamento ou expectativa |
| T2 | **Expectativa** | O mercado já esperava? Comparar com Focus, consenso, curva de juros, comunicados prévios |
| T3 | **Pares do setor** | Os pares caíram/subiram junto? Se sim, o fator provavelmente é setorial, não da empresa |
| T4 | **Mercado** | O Ibovespa (ou índice relevante) fez movimento parecido? Isolar o componente de mercado |
| T5 | **Volume** | O volume financeiro subiu de forma anormal? Movimento sem volume tem menos força |
| T6 | **Notícia específica** | Há fato específico da empresa no período (resultado, fato relevante, rebaixamento, evento societário)? |
| T7 | **Fator externo** | Dólar, juros futuros, commodity, bolsas externas no mesmo intervalo? |

## Procedimento

1. **Descrever o movimento** sem causa: ativo, janela, variação, data/hora, volume.
2. **Medir o componente anormal**, com `causal_engine` quando disponível: retorno do ativo menos o esperado pelo modelo de mercado (beta × retorno do índice), janelas pré e pós. Sem motor, descrever só a diferença simples contra o índice e os pares e marcar `[não verificado]`.
3. **Listar de 2 a 5 hipóteses concorrentes**, sempre incluindo "movimento de mercado/setor" e "sem causa identificável".
4. **Para cada hipótese:** evidência a favor, evidência contra, qual teste (T1–T7) sustenta ou enfraquece.
5. **Classificar** cada hipótese:

| Classe | Critério |
|---|---|
| **Causa provável** | Passa T1 (precede), tem mecanismo plausível, componente anormal compatível, e as alternativas foram descartadas ou rebaixadas com dado |
| **Contribuinte possível** | Passa T1 e tem mecanismo, mas não isola do mercado/setor, ou há outra hipótese de peso parecido |
| **Coincidência** | Falha T1, ou o movimento é explicado por mercado/setor |
| **Indeterminada** | Dados insuficientes para decidir |

6. **Escrever** usando a linguagem da classe: "causa provável", "pode ter contribuído", "coincidiu com", "não foi possível determinar". Nunca "causou" sem a classe **Causa provável**.

## Tabela de saída

| Hipótese | A favor | Contra | Testes | Classe | Selo |
|---|---|---|---|---|---|
| H1 ... | ... | ... | T1 ok, T3 falha | Contribuinte possível | Média |
| H2 Mercado/setor | ... | ... | ... | ... | ... |
| H3 Sem causa identificável | — | — | — | ... | — |

## Exemplo resumido

Ação cai 4% no dia em que o governo anuncia mudança tributária.
- T1: a notícia saiu às 15h; a queda começou às 11h → a notícia **não** inicia o movimento (pode ter aprofundado).
- T3: os pares caíram 3% → fator setorial.
- T4: Ibovespa −1,2% → parte do movimento é de mercado.
- Classe da mudança tributária: **contribuinte possível**, não causa provável.

## Armadilhas

- **Narrativa depois do fato:** achar notícia que "explique" o movimento e parar de procurar.
- **Janela escolhida a dedo:** fixar a janela antes de olhar o resultado.
- **Evento múltiplo no mesmo dia:** declarar que não é possível separar os efeitos.
- **Mudança de composição de índice ou rebalanceamento:** pode explicar volume e preço sem notícia.
- **Baixa liquidez:** pequenas ordens movem o preço; sem causa fundamental.
