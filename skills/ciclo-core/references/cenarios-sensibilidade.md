# Cenários e sensibilidade

Cenário é uma **história com premissas explícitas e números rastreáveis**, não um chute de preço. Sem metodologia explícita, nada de preço-alvo: usar faixas e termos qualitativos.

## Passo a passo

1. **Escolher 3 a 5 premissas que movem a tese** (ex.: Selic, dólar, preço da commodity, vacância, volume vendido, margem). Declarar a fonte de cada valor base.
2. **Definir faixa plausível por premissa:** valor base, limite adverso e limite favorável, com justificativa de uma linha (histórico, Focus, consenso, contrato).
3. **Montar os cenários:**

| Cenário | Como se define |
|---|---|
| **Base** | Valores base de todas as premissas |
| **Otimista** | Premissas favoráveis **coerentes entre si** (não combinar o melhor de tudo se elas se excluem) |
| **Pessimista** | Premissas adversas coerentes, com pelo menos uma de risco da própria empresa (não só macro) |
| **Estresse** | Evento raro, severo e plausível (choque cambial, rebaixamento, perda de contrato). Serve para medir fragilidade, não para prever |

4. **Calcular o efeito** com `scenario_engine` (fluxo, múltiplo, resultado ou distribuição por cota), com fórmula declarada. Sem motor: marcar `[cálculo não verificado]`.
5. **Sensibilidade (uma variável por vez):** variar cada premissa em passos (ex.: −20%, −10%, base, +10%, +20%) e registrar o efeito. Identificar as **duas premissas que mais pesam** e dizer qual dado observável as confirma.
6. **Sensibilidade conjunta (cruzamento de duas):** quando duas premissas se acoplam (ex.: juros e inadimplência).
7. **Gatilhos:** para cada cenário, o sinal observável e a data provável de verificação.

## Tabela de saída

| Cenário | Premissas | O que o investidor observaria | Efeito provável (faixa) | Probabilidade qualitativa |
|---|---|---|---|---|
| Base | | | | média |
| Otimista | | | | baixa/média |
| Pessimista | | | | baixa/média |
| Estresse | | | | baixa |

## Regras

- **Probabilidade numérica só com metodologia.** Caso contrário: baixa, média, alta.
- **O pessimista precisa doer.** Se o pior cenário ainda é bom, revisar as premissas.
- **Premissa vinda do usuário** é rotulada "fornecido pelo usuário".
- **Reversão à média não é garantia.** Múltiplo baixo não prova oportunidade.
- **Mostrar o que mudaria o cenário base**, não só o efeito.
- **Horizonte coerente:** premissa macro de 12 meses não sustenta tese de 5 anos sem justificativa.

## Resultado do motor

Cada saída traz: premissas e faixas usadas, fórmula, data de referência, versão do motor. Sem esses campos o resultado não entra em afirmação essencial.
