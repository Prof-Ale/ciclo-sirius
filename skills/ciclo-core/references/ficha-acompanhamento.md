# Ficha de acompanhamento (memória do CICLO)

Como os GPTs viram plugins e as conversas não migram, **a memória fica com o usuário**: no fim de cada análise o agente entrega esta ficha, e o usuário salva (nota, documento, projeto do ChatGPT). Na próxima vez, ele cola a ficha e pede revisão.

## Modelo para o agente preencher

```
FICHA CICLO
Empresa: ______  Ticker: ______  Tipo: ação / FII / ETF / BDR
Data da análise: __/__/____

Preço de referência: R$ ____ em __/__/____ às __:__ (fonte: ______ / fornecido pelo usuário: sim ou não)
Preço de compra do usuário (se informado): R$ ____ em __/__/____

Tese (1 a 2 frases): ______
Prazo da tese: curto / médio / longo

Fatos-chave (com data): 
- __/__/____ ______ (fonte)
- __/__/____ ______ (fonte)

Catalisadores previstos (data estimada):
- __/__/____ ______

Riscos principais:
- ______

Oportunidades identificadas:
- ______

O que confirma a tese: ______
O que invalida a tese: ______

Confiança geral: alta / média / baixa
Próxima revisão sugerida: __/__/____
Dados que faltaram ("sem dado confiável"): ______
```

## Regras para uso
1. **Modo Revisão:** ao receber uma ficha, tratar preço, múltiplos e notícias como **defasados**. Buscar de novo antes de qualquer conclusão.
2. Comparar o que aconteceu desde a data da ficha com os catalisadores e riscos previstos: o que se confirmou, o que falhou, o que surgiu.
3. Atualizar a tese de forma explícita ("mantida", "reforçada", "enfraquecida", "invalidada") e dizer por quê.
4. Gerar a ficha nova, com a data de hoje, mantendo o histórico resumido em uma linha por revisão.
5. Nunca copiar preço antigo como se fosse atual. Se não houver dado novo, registrar "sem dado confiável".
6. Se o usuário informar o preço de compra, usar apenas como referência de acompanhamento, sem induzir a decisões baseadas em ganho ou perda (evitar viés de ancoragem).
7. Com mais de uma empresa, manter uma ficha por ativo e, se pedido, um resumo comparativo.

## Lista de acompanhamento (resumo)
Quando o usuário tiver várias fichas, montar uma tabela:

| Ticker | Tese | Última revisão | Status (mantida, reforçada, enfraquecida, invalidada) | Próximo catalisador |
|---|---|---|---|---|
