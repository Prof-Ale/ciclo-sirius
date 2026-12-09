---
name: ciclo-quant
description: Camada quantitativa do CICLO Sirius 3.2.2. Define como calcular e ler retorno, volatilidade, drawdown, beta, médias móveis, RSI, MACD, correlação, estudo de evento e cenários, sempre por motor de código e com método e data de referência. Use quando uma análise do CICLO precisar de qualquer número calculado.
---

# CICLO Sirius 3.2.2 — Quant

Regra central: **número calculado vem de motor, nunca de cabeça.** Um modelo de linguagem calculando RSI ou beta mentalmente erra. Quando não houver execução de código, o resultado leva o rótulo `[cálculo não verificado]` e não pode sustentar conclusão-chave.

## Motores (pasta `engines/` do pacote)

| Motor | Função | Entrada mínima |
|---|---|---|
| `quant_engine` | Retorno, volatilidade, drawdown, beta, correlação, médias móveis, RSI, MACD, volume | Série de preços (data, fechamento; volume opcional) |
| `causal_engine` | Estudo de evento: retorno anormal vs. mercado e pares, janelas pré e pós | Série do ativo, série do índice, data do evento |
| `scenario_engine` | Cenários base/otimista/pessimista/estresse e sensibilidade | Premissas explícitas e faixas |
| `source_validator` | Independência, autoridade, atualidade de fontes | Lista de fontes com data e origem |
| `audit_engine` | Consistência interna do relatório e da cotação do usuário | Relatório estruturado |

Os motores falam o contrato `schemas/resultado_motor.schema.json`: todo resultado traz `motor`, `versao`, `data_referencia`, `metodo`, `unidade`, `amostra`, `avisos`.

### Como chamar (Python 3.10+, sem dependências)

Na raiz do pacote (onde está a pasta `engines/`; se a skill foi instalada avulsa, `engines/` vem dentro da pasta da skill e é de lá que se roda):

```
python3 -m engines quant {retorno|vol|drawdown|beta|corr|sma|ema|rsi|macd} --serie ativo.json [--indice ibov.json] [--janela N] [--n N] [--corte AAAA-MM-DD]
python3 -m engines evento --ativo a.json --indice i.json --data AAAA-MM-DD --estimacao 120 --pre 5 --pos 5 [--par p.json] [--corte AAAA-MM-DD]
python3 -m engines cenarios premissas.json
python3 -m engines fontes evidencias.json --ref AAAA-MM-DD [--tipo-dado cotacao|noticia|macro|balanco|relatorio_banco]
python3 -m engines auditar-ficha ficha.json [--fontes evidencias.json]
python3 -m engines auditar-cotacao cotacao.json [--ref AAAA-MM-DD] [--preco-publico X --fonte-publica "..."]
python3 -m engines bcb --serie 432 --ultimos 12
python3 -m engines cvm --ano 2024 --cd-cvm 9512 --demonstracao DRE
```

A saída é sempre JSON no contrato `resultado_motor`; erro sai como `{"erro","tipo"}` com código 2. Série: JSON ou CSV `data,fechamento`. Use `--corte` em análise retrospectiva: qualquer dado posterior à data de corte **derruba o cálculo** (não é descartado em silêncio).

Se os motores não puderem ser executados no ambiente (sem shell ou sem Python), o núcleo segue o fallback `[cálculo não verificado]` e declara a limitação no relatório. Nunca apresente como calculado um número que o motor não devolveu.

**Sem série de preços:** não pule o cálculo em silêncio. Peça ao usuário o CSV (`data,fechamento`) do ativo e do índice (exportável do Yahoo Finance ou da B3, preço ajustado, 252 pregões ou mais) e diga que, com ele, os motores rodam no PC dele (`python3 -m engines quant ...`). Enquanto isso, RSI, beta, volatilidade e MACD ficam `[cálculo não verificado]` e não sustentam conclusão-chave.

## Convenções (fixas, para resultados comparáveis)

- **Retorno:** simples para períodos curtos reportados ao usuário; log para agregação e volatilidade. Dizer qual.
- **Anualização:** 252 pregões. Volatilidade anual = desvio dos retornos diários × √252.
- **Drawdown máximo:** maior queda do pico ao vale na janela, em %.
- **Beta:** regressão dos retornos do ativo sobre o Ibovespa (ou índice declarado), mesma periodicidade, janela declarada (padrão 252 pregões diários). Reportar também o R² e o número de observações.
- **Taxa livre de risco:** CDI/Selic da data, com fonte; sem ela, não reportar índice de Sharpe.
- **RSI:** período 14, suavização de Wilder. **MACD:** 12, 26, 9, EMA.
- **Preços ajustados:** usar preço ajustado por proventos e desdobramentos; se o dado não for ajustado, declarar e evitar comparações de longo prazo.
- **Data de referência:** sempre a data do último pregão usado, não a data da conversa.

## Guardas de interpretação

1. **Amostra mínima.** Menos de 60 observações para volatilidade ou beta, ou menos de 30 para correlação: reportar com aviso `amostra pequena` e rebaixar o selo.
2. **Sem lookahead.** Em retrospectiva, usar só dados disponíveis até a data de corte.
3. **Correlação não é causa.** Correlação alta entre dois ativos é descrição, não explicação.
4. **Indicador técnico não é previsão.** RSI "sobrecomprado" é leitura de estado, não sinal de venda.
5. **Liquidez.** Volume financeiro médio baixo invalida leitura técnica fina; declarar.
6. **Eventos corporativos.** Desdobramentos, grupamentos e dividendos extraordinários distorcem séries; checar antes de calcular.
7. **Precisão falsa.** Reportar números com casas decimais coerentes com a qualidade do dado.

## Como relatar um resultado

```
Métrica: volatilidade anualizada (log, 252 pregões)
Valor: 28,4 %   Janela: 252 pregões até 2026-12-05   Amostra: 252
Fonte do preço: <origem>, ajustado: sim/não   Motor: quant_engine v<versão>
Leitura: <1 linha, sem prever>   Avisos: <nenhum | lista>
```

## Quando não calcular

Dado essencial ausente, série com buracos grandes, preço sem data, ou ativo sem liquidez: escrever `sem dado confiável` e indicar onde obter. Nunca preencher lacuna com interpolação silenciosa.
