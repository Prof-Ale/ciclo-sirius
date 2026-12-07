# Ficha de acompanhamento v3 e aprendizagem retrospectiva

A v2 entregava uma ficha em texto. A v3 entrega **a ficha em texto (para ler) e em JSON (para guardar e para o `memory_engine`)**, seguindo `schemas/ficha_v3.schema.json`. O usuário continua guardando a ficha; no ambiente com memória persistente, o `memory_engine` a grava em banco local.

**Códigos no JSON:** os valores no JSON usam códigos sem acento (por exemplo `PROVISORIO`, `interpretacao`, `APROVADO_COM_RESSALVAS`, `sem_dado_confiavel`); a tabela de correspondência está em `docs/03_ICD_CONTRATOS.md`. O texto legível da ficha usa a forma com acento.

## Campos

- **Identificação:** ativo, ticker, tipo, data da análise, modo, nível de autonomia, versão do CICLO.
- **Preço de referência:** valor, data, horário, fonte, `fornecido_pelo_usuario` (sim/não).
- **Tese** em 1–2 frases, horizonte, estado de conclusão e confiança.
- **Afirmações-chave:** ID, tipo, rótulo, selo, fontes, notas por dimensão.
- **Previsões testáveis:** cada uma com **métrica, direção/faixa, data de verificação e critério objetivo** (ver abaixo).
- **Catalisadores** com data estimada e probabilidade qualitativa.
- **Riscos, oportunidades, invalidação, confirmação.**
- **Lacunas** ("sem dado confiável") e onde conferir.
- **Parecer do auditor** e contradições abertas.
- **Rastro de execução** (buscas, motores, orçamento).
- **Histórico:** uma linha por revisão.

## Previsão testável (para poder aprender com o resultado)

Só entra como previsão o que pode ser verificado depois sem interpretação. Exemplos válidos:

| Bom | Ruim |
|---|---|
| "Receita líquida do 4T26 maior que a do 4T25, segundo o release" | "A empresa vai bem" |
| "Vacância física abaixo de 8% no próximo relatório mensal" | "O FII vai melhorar" |
| "Dívida líquida/EBITDA menor que 2,5 no próximo balanço" | "Dívida sob controle" |

Cada previsão: `id`, `afirmacao`, `metrica`, `criterio`, `data_verificacao`, `confianca_prevista`.

## Modo Revisão

1. Tratar preço, múltiplos e notícias da ficha como **defasados**; rebuscar tudo.
2. Para cada previsão cuja data chegou: registrar o **resultado observado** com fonte.
3. Marcar cada previsão: `confirmada`, `refutada`, `parcial`, `inconclusiva`.
4. Atualizar a tese: **mantida, reforçada, enfraquecida, invalidada**, com a razão.
5. Gerar a ficha nova, mantendo uma linha de histórico por revisão.

## Modo Pós-mortem (aprendizagem retrospectiva)

Compara previsões e resultados **sem viés retrospectivo**:

1. Usar **apenas o que a ficha registrava** na data. Não reescrever a tese à luz do que aconteceu.
2. Tabela: previsão | resultado | classe | houve fator imprevisível? | a falha foi de dado, de método ou de acaso?
3. Resumo por **tipo de previsão** (receita, margem, dívida, catalisador, preço, política): quantas confirmadas/refutadas. Com amostra pequena (menos de 10 por tipo) declarar `amostra pequena`: sem conclusão estatística.
4. **Propostas de ajuste de método** (lista, não aplicação): "previsões de margem erraram 4 de 5; revisar premissa de repasse de custos". Vão para aprovação do usuário.

Resultado financeiro favorável **não** valida a análise, e desfavorável **não** a invalida. Avaliar o processo, a coerência das previsões e a calibração.

## Privacidade

Nenhuma senha, token ou dado de conta. Quantidade de cotas, patrimônio e preço de compra só se o usuário informar, usados apenas para contextualizar risco, nunca para sugerir tamanho de posição.

## Modelo de texto (resumo; o JSON é a versão canônica)

```
FICHA CICLO 3.0
Ativo: ______  Ticker: ______  Tipo: ______   Análise: __/__/____  Modo: ______
Estado: CONCLUSIVO | PROVISÓRIO | INSUFICIENTE    Confiança: alta | média | baixa
Preço de referência: R$ ____ em __/__/____ às __:__ (fonte: ______ / usuário: sim/não)
Tese: ______        Horizonte: curto | médio | longo
Afirmações-chave: C1 (essencial, fato, Alta) ...
Previsões testáveis: P1 ... verificar em __/__/____
Catalisadores: ...   Riscos: ...   Oportunidades: ...
Confirma a tese: ...  Invalida a tese: ...
Contradições abertas: ...   Lacunas: ...
Parecer do auditor: ______
Próxima revisão: __/__/____
Histórico: __/__/____ ______
```
