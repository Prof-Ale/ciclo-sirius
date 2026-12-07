# CICLO 3.0 — Contratos entre módulos (ICD)

Cada módulo conversa com os outros **só** por estes contratos (JSON Schema Draft 2020-12, pasta `schemas/`). O verificador `tools/check_specs.py` valida os schemas e testa cada um contra exemplos que devem ser aceitos e exemplos que devem ser **rejeitados**, portanto as regras abaixo são executáveis, não apenas escritas.

## 1. Matriz de interfaces

| De → Para | Contrato | Conteúdo | Regras-chave |
|---|---|---|---|
| Fontes/conectores → CORE | `schemas/evidencia.schema.json` | Uma fonte consultada | `grupo_origem` obrigatório; `capturado_em` em data-hora; fontes com o mesmo grupo contam como uma |
| Usuário → CORE | `schemas/cotacao_usuario.schema.json` | Cotação colada | Sem horário exige `confianca_leitura = rebaixada`; divergência exige os dois preços e a diferença |
| Motores → CORE | `schemas/resultado_motor.schema.json` | Resultado de cálculo | Metadados obrigatórios; amostra abaixo de 60 exige o aviso `amostra_pequena` |
| AUDITOR → CORE | `schemas/parecer_auditor.schema.json` | Parecer e ataques | A1 exige `buscas_realizadas` ≥ 1 e não admite `NA`; falha essencial ou A1 falho força REPROVADO |
| CORE → Memória/Usuário | `schemas/ficha_v3.schema.json` | Ficha completa | Regras de integridade da seção 2 |

## 2. Regras de integridade da ficha (executáveis)

| Regra | Contrato | Exemplo que deve ser rejeitado |
|---|---|---|
| CONCLUSIVO exige parecer APROVADO ou APROVADO_COM_RESSALVAS | ficha_v3 | `ficha_v3.invalido_conclusivo_auditor_reprovado.json` |
| CONCLUSIVO exige horário no preço de referência | ficha_v3 | `ficha_v3.invalido_conclusivo_sem_horario.json` |
| CONCLUSIVO exige lista de lacunas vazia | ficha_v3 | `ficha_v3.invalido_conclusivo_com_lacuna.json` |
| CONCLUSIVO exige cálculo verificado em afirmação essencial | ficha_v3 | `ficha_v3.invalido_conclusivo_calculo_nao_verificado.json` |
| Selo alta exige autoridade 3 e independência ≥ 2 | ficha_v3 | `ficha_v3.invalido_selo_alta_fonte_nao_independente.json` |
| Afirmação essencial não pode ser hipótese | ficha_v3 | `ficha_v3.invalido_essencial_como_hipotese.json` |
| Ticker no padrão B3 | ficha_v3 | `ficha_v3.invalido_ticker_formato.json` |

Exemplos válidos incluem `ficha_v3.valido_provisorio_sem_auditor.json`: uma ficha PROVISÓRIA com auditor ausente e lacuna declarada é **aceita**, porque o sistema precisa poder dizer que não concluiu.

## 3. Codificação dos valores

Os JSON usam **códigos sem acento** para facilitar comparação por máquina; o texto das skills usa a forma legível.

| Legível | Código |
|---|---|
| PROVISÓRIO | `PROVISORIO` |
| interpretação | `interpretacao` |
| sustentação | `sustentacao` |
| média | `media` |
| relevância | `relevancia` |
| APROVADO COM RESSALVAS | `APROVADO_COM_RESSALVAS` |
| sem dado confiável | `sem_dado_confiavel` |

## 4. Versionamento de contratos

- `versao_ciclo` da ficha segue `3.MAIOR.MENOR`. Mudança que quebra campo obrigatório incrementa o número maior e exige migração documentada.
- Todo resultado de motor traz a versão do motor.
- Contrato novo ou alterado exige: exemplo aceito, exemplo rejeitado, linha de requisito e rodada do verificador.

## 5. Erros e degradação

| Falha | Comportamento definido |
|---|---|
| Fonte inacessível | Duas tentativas; depois "sem dado confiável", entra no rastro e na lista de lacunas |
| Motor ausente | Cálculo marcado `[cálculo não verificado]`; não sustenta conclusão-chave |
| Resultado de motor sem metadados | Rejeitado; não entra em afirmação essencial |
| Ficha fora do contrato | Não é gravada pelo `memory_engine`; o erro é mostrado ao usuário |
