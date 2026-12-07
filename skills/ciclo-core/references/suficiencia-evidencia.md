# Suficiência de evidência

Substitui a contagem de buscas como critério de término. Os mínimos da v2 continuam como **piso de esforço**: não parar antes deles sem declarar. Mas só se encerra uma investigação quando as afirmações-chave têm evidência suficiente.

## Quatro níveis de afirmação

- **Essencial:** se estiver errada, a tese cai (ex.: lucro recorrente, exposição cambial, evento regulatório).
- **Sustentação:** reforça a tese, mas ela sobrevive sem ela.
- **Contexto:** informação de fundo.
- **Hipótese:** causa ou evento ainda não confirmado.

Pontuar a evidência de **cada afirmação essencial e de sustentação**. Contexto pode ficar sem pontuação.

## Seis dimensões (0 a 3 cada)

| Dimensão | 0 | 1 | 2 | 3 |
|---|---|---|---|---|
| **Autoridade** | Anônima/opinião | Imprensa não especializada | Imprensa especializada, analista | Fonte primária (CVM, BCB, IBGE, B3, RI, Diário Oficial) |
| **Independência** | Uma fonte ou cópias | Duas fontes ligadas (mesma agência) | Duas fontes independentes | Três ou mais independentes, ou primária + independente |
| **Atualidade** | Vencida | Vencida em parte | Dentro da validade | Atual e com data/hora |
| **Relevância** | Tangencial | Indireta | Direta | Direta e específica do ativo/evento |
| **Consistência** | Contradiz outras | Conflito não resolvido | Sem conflito conhecido | Confirmada por fontes que poderiam discordar |
| **Contraditório** | Não procurou | Procurou, superficial | Procurou e registrou | Procurou, registrou e refutou/incorporou |

**Validade por tipo de dado** (referência): cotação — o dia/horário; notícia de mercado — dias; indicador macro — até a próxima divulgação; balanço — um trimestre; relatório de banco — semanas, salvo mudança de fato.

## Regras de suficiência

1. **Essencial:** nota mínima 2 em Autoridade, Atualidade e Relevância, **e** 2 em Independência (ou 3 em Autoridade com documento primário), **e** pelo menos 1 em Contraditório.
2. **Sustentação:** nota média ≥ 1,5 e nenhuma dimensão em 0, exceto Contraditório.
3. **Hipótese:** pode ficar abaixo, mas **só entra na conclusão rotulada como hipótese**, nunca como base de uma afirmação essencial.
4. **Uma fonte só nunca é "Alta".** Selo Alta exige Autoridade ≥ 3 e Independência ≥ 2 ou duas fontes independentes.

## Selo derivado

| Condição | Selo |
|---|---|
| Todas as dimensões ≥ 2 e Autoridade 3 | Alta |
| Todas ≥ 1, média ≥ 2 | Média |
| Média < 2 ou alguma dimensão em 0 (exceto Contraditório em sustentação) | Baixa |
| Não encontrado | Sem dado confiável |

## Critério de parada

Encerrar a investigação quando **todas** forem verdadeiras:
- Todas as afirmações essenciais atendem à regra 1.
- O piso de esforço foi cumprido ou a falha está declarada.
- O auditor realizou A1 (contraevidência) com busca real.

Continuar (dentro do orçamento) quando uma essencial não atende. **Ganho marginal baixo** (duas buscas seguidas sem fonte nova ou independente) encerra o laço daquele ponto: marcar a lacuna e seguir.

## Esgotado o orçamento sem suficiência

Estado do relatório: `PROVISÓRIO` ou `INSUFICIENTE`. Listar cada afirmação essencial que não atingiu o limiar, a nota por dimensão e onde o usuário pode conferir.

## Registro (por afirmação-chave)

```
ID: C3 | Tipo: essencial | Afirmação: ...
Rótulo: fato | interpretação | hipótese
Fontes: [S1 primária 2026-11-12], [S4 imprensa especializada 2026-11-13]
Notas: Aut 3 | Ind 2 | Atu 3 | Rel 3 | Con 2 | Ctr 2
Selo: Alta
```
