# CICLO 3.0 — Arquitetura Mestra

**Versão do documento:** 1.0 (entrega 1 de 2) · **Estado do sistema:** nível de prontidão CRL-1 (ver `07_PRONTIDAO_GATES.md`)
**Linhagem:** CICLO v2 → CICLO 3.0 → CICLO Sirius 3.2.1 *(baselines históricas `v2` e `3.2.0` preservadas como snapshots/tags fora do ZIP de distribuição runtime)*

> Ferramenta de pesquisa e apoio à decisão. Não é consultoria nem recomendação de investimento, não executa ordens, e não substitui a avaliação individual do investidor.

## 1. Propósito e escopo

O CICLO 3.0 investiga o ambiente econômico e político, explica movimentos de ativos da B3 (ações, FIIs, ETFs, BDRs), formula e testa hipóteses, contesta as próprias conclusões, guarda um histórico verificável de teses e aprende, de forma auditável, com a diferença entre o que previu e o que aconteceu.

**Dentro do escopo:** análise de ativo e de cenário, radar de oportunidades e riscos, revisão de fichas, acompanhamento de cotações fornecidas pelo usuário, monitoramento configurado, pós-mortem de teses.
**Fora do escopo (nunca):** execução ou preparação de ordens, recomendação de tamanho de posição ou alavancagem, day trade, promessa de retorno, tratamento de credenciais de corretora.

## 2. Princípios de projeto

1. **Autonomia intelectual, não autonomia financeira.** O sistema decide como investigar; o humano decide o que fazer com o dinheiro.
2. **Evidência antes de narrativa.** Conclusão só com evidência suficiente; "ainda não sei o bastante" é um resultado válido.
3. **Contradizer antes de concluir.** Toda tese passa por um auditor que tenta derrubá-la.
4. **Número vem de motor.** Cálculo é determinístico, versionado e testado; o modelo de linguagem interpreta, não calcula.
5. **Rastreabilidade ponta a ponta.** Todo requisito liga a uma implementação, a um modo de falha mitigado e a um caso de teste.
6. **Aprendizagem proposta, não aplicada.** O sistema sugere ajustes de método; o humano aprova.
7. **Custo zero de dados.** Só fontes abertas e gratuitas; cotações vêm do usuário ou de arquivo.
8. **Degradação segura.** Sem busca, sem código, sem memória: o sistema reduz o nível de autonomia e declara a limitação.
9. **Compatibilidade.** As 10 etapas e a metodologia fato/interpretação/hipótese da v2 permanecem.
10. **Honestidade sobre o estado.** Cada requisito declara se está verificado, especificado ou planejado.

## 3. Visão de sistema

```
                          ┌────────────────────────────────────────────┐
   Usuário  ───────────▶  │                CICLO CORE                  │
 (pedido, cotações,       │  interpreta · planeja · conduz · decide    │
  ficha, configuração)    │  estado: CONCLUSIVO | PROVISÓRIO | INSUF.  │
                          └───────┬──────────────┬───────────┬─────────┘
                                  │              │           │
                  papéis analíticos (lógicos)    │           │
          ┌───────────────────────▼──┐   ┌───────▼───────┐ ┌─▼────────────┐
          │ macro · fundamentos ·    │   │ CICLO QUANT   │ │ CICLO AUDITOR│
          │ mercado · política ·     │   │ (motores)     │ │ (adversarial)│
          │ investigação             │   └───────┬───────┘ └──────────────┘
          └───────────┬──────────────┘           │
                      │                          │
        ┌─────────────▼───────────┐   ┌──────────▼───────────┐
        │ Fontes: web, oficiais,  │   │ Motores (Python):    │
        │ dados abertos, usuário  │   │ quant · causal ·     │
        └─────────────────────────┘   │ scenario · validator │
                                      │ audit · memory       │
                                      └──────────┬───────────┘
                                                 │
                                      ┌──────────▼───────────┐
                                      │ Memória (SQLite) +   │
                                      │ ficha v3 (JSON)      │
                                      └──────────────────────┘
```

### 3.1 Camadas

| Camada | Conteúdo | Estado nesta entrega |
|---|---|---|
| **1. Inteligência** | Skills `ciclo-core`, `ciclo-auditor`, `ciclo-quant`; referências; protocolos | Entregue (S1) |
| **2. Engenharia** | Motores Python determinísticos e testados | Planejada (S2) |
| **3. Memória e integração** | Banco local, conectores de dados abertos, contratos | Contratos entregues (S1); código (S2) |

### 3.2 Papéis

- **CICLO CORE** conduz a investigação, mantém o estado e o orçamento, decide quando parar e qual estado de conclusão se aplica.
- **Papéis analíticos** (macro, fundamentos, mercado, política, investigação) são **perfis de trabalho do núcleo**, não modelos separados (ADR-003). Quando o ambiente permitir subagentes, podem ser delegados, desde que respeitem os mesmos contratos.
- **CICLO QUANT** é a camada de cálculo e leitura de métricas (skill + motores).
- **CICLO AUDITOR** é independente do raciocínio que produziu a tese e é obrigatório antes do relatório final.

## 4. Máquina de estados da investigação

```
INTERPRETAR → CLASSIFICAR → PLANEJAR → INVESTIGAR ⇄ VERIFICAR → CALCULAR
                                             ▲                      │
                                             │                      ▼
                                       (lacuna essencial)    EXPLICAR (causal)
                                             │                      │
                                             │                      ▼
                          CONTRADIZER (auditor) ◀──────────── MODELAR (cenários)
                                  │
                       ┌──────────┴──────────┐
                       ▼                     ▼
              parecer favorável        REPROVADO ──▶ reinvestigar (máx. 2)
                       │                     │
                       ▼                     ▼
                   DECIDIR ◀─────── orçamento esgotado ou 2 reenvios
                       │
                       ▼
                  REGISTRAR (ficha v3 + rastro) ──▶ [MONITORAR] ──▶ APRENDER (pós-mortem)
```

**Guardas de transição**

| Transição | Guarda |
|---|---|
| INVESTIGAR → VERIFICAR | Dossiê mínimo montado (piso de esforço ou justificativa) |
| VERIFICAR → INVESTIGAR | Afirmação essencial abaixo do limiar de suficiência e orçamento disponível |
| CALCULAR → EXPLICAR | Resultados com metadados completos, ou marcados `[cálculo não verificado]` |
| MODELAR → CONTRADIZER | Cenários base, otimista, pessimista, estresse e sensibilidade registrados |
| CONTRADIZER → DECIDIR | Parecer emitido, ou estado forçado a PROVISÓRIO |
| DECIDIR → REGISTRAR | Estado coerente com lacunas, parecer e preço de referência (ver REQ-DEC-002) |

**Estado de conclusão (resultado da decisão)**

| Estado | Condição resumida |
|---|---|
| CONCLUSIVO | Afirmações essenciais suficientes, auditor favorável, preço com horário, cálculo-chave verificado, sem lacuna essencial |
| PROVISÓRIO | Tese possível, mas falta dado, parecer ou verificação |
| INSUFICIENTE | Evidência não sustenta nem tese preliminar |

## 5. Autonomia e orçamento

Quatro níveis (N1 assistido, N2 operacional, N3 investigativo, N4 monitoramento) e orçamento de execução por modo estão em `skills/ciclo-core/references/autonomia-orcamento.md`. Regras de arquitetura:

- O nível padrão é decidido pelas ferramentas disponíveis; **subir de nível só o usuário decide**.
- O orçamento é parte do estado da execução e aparece no rastro da ficha.
- A aprendizagem produz **propostas**, nunca altera regras (REQ-SEG-006, REQ-MEM-004).

## 6. Modelo de dados

| Entidade | Campos principais | Contrato |
|---|---|---|
| **Ativo** | nome, ticker, tipo | `ficha_v3.schema.json` |
| **Evidência** | id, tipo de fonte, origem, publicado em, capturado em, período de referência, grupo de origem | `evidencia.schema.json` |
| **Afirmação** | id, tipo (essencial/sustentação/contexto/hipótese), rótulo, selo, fontes, seis notas | `ficha_v3.schema.json` |
| **Resultado de motor** | motor, versão, data de referência, método, unidade, amostra, valor, avisos | `resultado_motor.schema.json` |
| **Cotação do usuário** | ticker, preço, data, horário, faixa do dia, conferência | `cotacao_usuario.schema.json` |
| **Parecer do auditor** | parecer, dez ataques, falhas essenciais, o que falta | `parecer_auditor.schema.json` |
| **Previsão** | id, métrica, critério objetivo, data de verificação, resultado | `ficha_v3.schema.json` |
| **Ficha** | tese, afirmações, previsões, catalisadores, riscos, invalidação, parecer, rastro, histórico | `ficha_v3.schema.json` |

Regras de integridade que **moram nos contratos** (e são testadas por exemplos aceitos e rejeitados): CONCLUSIVO exige parecer favorável, horário no preço, nenhuma lacuna e afirmações essenciais com selo alta/média e cálculo verificado; selo alta exige autoridade 3 e independência de pelo menos 2; afirmação essencial não pode ser rotulada como hipótese; cotação sem horário exige confiança rebaixada; parecer APROVADO é incompatível com falha essencial.

## 7. Motores (implementados na entrega 2)

| Motor | Responsabilidade | Entrada | Saída |
|---|---|---|---|
| `quant_engine` | Retorno, volatilidade, drawdown, beta, correlação, médias, RSI, MACD, volume | Série de preços | `resultado_motor` |
| `causal_engine` | Estudo de evento: retorno anormal vs. índice e pares, janelas fixadas antes | Séries, data do evento | `resultado_motor` |
| `scenario_engine` | Cenários e sensibilidade a partir de premissas explícitas | Premissas e faixas | `resultado_motor` |
| `source_validator` | Independência, autoridade, atualidade; agrupa por origem | Lista de evidências | `resultado_motor` |
| `audit_engine` | Consistência interna do relatório e da cotação do usuário | Ficha, cotações | `resultado_motor` |
| `memory_engine` | Persistência versionada, consulta, comparação previsão vs. resultado | Ficha | `resultado_motor` |
| `report_engine` | Relatório e ficha a partir de dados estruturados | Ficha | Texto + JSON |

Decisões de engenharia: Python 3.10+, **apenas biblioteca padrão** nos motores; sem dependência de rede nos cálculos; toda função pura recebe e devolve dados com metadados; toda mudança de método incrementa a versão do motor (ADR-004).

## 8. Conectores de dados (implementados na entrega 2)

Só fontes abertas e gratuitas, respeitando termos de uso e limites de acesso de cada uma.

| Fonte | Dado | Observação |
|---|---|---|
| Banco Central (SGS) | Selic, CDI, IPCA, câmbio e outras séries | Séries 432, 4389, 11, 433, 1; validado ao vivo em 06/12/2026 (limites: 20 últimos valores, 10 anos por consulta) |
| CVM (dados abertos) | Demonstrações, fatos relevantes, cadastro | DFP em ZIP; validado ao vivo em 06/12/2026 (DRE, Petrobras) |
| IBGE (SIDRA) | Inflação, atividade, emprego | Tabela 1737/variável 63 respondeu em 06/12/2026; aviso de não validado permanece até você testar |
| Tesouro Nacional | Fiscal e títulos | A avaliar |
| Cotações | **Usuário (colagem ou CSV)** | Sem fonte paga; sem tempo real |

Todo registro de conector guarda: origem, horário de captura, período de referência, unidade, metodologia e revisões (REQ-DAT-007). Falha de conector não derruba a análise: o dado vira "sem dado confiável" e o fato entra no rastro.

## 9. Segurança, privacidade e governança

- **Segurança financeira:** nenhuma ação sobre dinheiro; nenhuma credencial (REQ-SEG-001, 004).
- **Privacidade:** patrimônio, quantidade de cotas e preço de compra só se o usuário informar, só para contextualizar risco; a ficha não leva dados de conta.
- **Governança de mudança:** regras, pesos, limiares e níveis de autonomia mudam só com aprovação humana; toda mudança de versão reexecuta `tools/check_specs.py` e, quando houver, a suíte.
- **Integridade da especificação:** `tools/check_specs.py` falha se um requisito perde implementação ou âncora, se a matriz V&V fica incompleta, se um contrato deixa de rejeitar exemplo inválido ou se uma mitigação aponta requisito inexistente.
- **Supply chain dos motores:** biblioteca padrão apenas, sem instalação de pacotes em tempo de execução.

## 10. Observabilidade

Cada execução produz um **rastro** (`rastro` na ficha): data e hora, modo, nível de autonomia, buscas usadas e orçamento, motores e versões, estado final e parecer do auditor. Sem rastro, a ficha não valida.

## 11. Compatibilidade e migração da v2

- `baseline-v2/` é imutável e serve de referência e de plano de retorno.
- As 7 referências da v2 foram **mantidas** em `skills/ciclo-core/references/` com um acréscimo no modelo de relatório; nada foi removido.
- Ficha v2 colada pelo usuário: tratada como defasada; o CICLO a reabre, rebusca e gera ficha v3 (regra do modo Revisão).
- Os mínimos de busca da v2 permanecem como **piso de esforço**, não como critério de término.

## 12. Roteiro de entrega

| Entrega | Conteúdo | Prontidão ao final |
|---|---|---|
| **1** (esta) | Skills, referências, especificações, contratos, FMEA, plano de V&V, casos de comportamento, verificador | CRL-1 |
| **2** | Motores, conectores, memória, suíte de testes, relatório estruturado | CRL-2 (motores verificados) |
| **3** (usuário + eu) | Execução dos casos EV no ambiente real e ajuste | CRL-3 |

Critérios de cada nível: `07_PRONTIDAO_GATES.md`.

## 13. Limitações conhecidas

1. A skill orienta o comportamento do modelo; **não garante** o cumprimento. A confiança vem dos casos de comportamento executados, da auditoria e do uso supervisionado.
2. Sem dados em tempo real nem terminal pago. Cotações dependem do usuário.
3. Os motores existem e passam nos testes, mas só rodam onde o agente tiver shell com Python; sem isso vale o fallback "cálculo não verificado".
4. Não foi possível testar a instalação no ambiente do plugin do usuário.
5. Os conectores foram validados ao vivo só no meu ambiente em 06/12/2026; rode `tools/validar_conectores.py` no seu antes de confiar.
6. Notas de FMEA e metas de V&V são julgamento de engenharia, a calibrar.

## 14. Mapa dos documentos

| Arquivo | Conteúdo |
|---|---|
| `01_CONOPS.md` | Conceito de operações: atores, cenários, o que faz e nunca faz |
| `02_REQUISITOS.md` | 52 requisitos normativos rastreáveis |
| `03_ICD_CONTRATOS.md` | Contratos entre módulos e regras de integridade |
| `04_ANALISE_FALHAS_FMEA.md` | 20 modos de falha, riscos e mitigações |
| `05_PLANO_VV.md` | Matriz de verificação, cenários, indicadores |
| `06_ADR.md` | Decisões de arquitetura e alternativas rejeitadas |
| `07_PRONTIDAO_GATES.md` | Níveis de prontidão e critérios de passagem |
