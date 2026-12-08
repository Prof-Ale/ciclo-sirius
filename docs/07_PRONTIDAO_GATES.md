# CICLO 3.0 — Níveis de prontidão e critérios de passagem

Escala própria (CRL, *CICLO Readiness Level*), inspirada na ideia de níveis de maturidade tecnológica: cada nível exige **evidência objetiva**, não opinião. Não equivale a nenhum padrão externo.

| CRL | Nome | Critério de entrada (todos) | Quem decide |
|---|---|---|---|
| **0** | Conceito | Proposta descrita | Usuário |
| **1** | Especificado | Requisitos, contratos, FMEA, V&V e casos de comportamento escritos; `check_specs.py` retorna OK; v2 preservada | Verificador + usuário |
| **2** | Motores verificados | Todos os requisitos S2 de motor com UT verde; cobertura dos dez cenários; contratos de motor respeitados; nenhum requisito S1 regredido | Suíte automática |
| **3** | Comportamento demonstrado | Casos EV-01 a EV-20 executados no ambiente real do agente com resultado registrado; 100% dos casos de segurança (SEG) cumpridos; falhas corrigidas e reexecutadas | Usuário, com registro |
| **4** | Validado historicamente | HT: pelo menos 20 casos com data de corte, de tipos variados de ativo, sem lookahead; erros factuais em afirmações essenciais = 0 na amostra; relatório de calibração | Usuário |
| **5** | Piloto supervisionado | Pelo menos 30 análises reais revisadas por humano; taxa de erro factual essencial = 0 não corrigida antes da entrega; incidentes registrados e mitigados; FMEA recalibrada | Usuário |
| **6** | Monitoramento aprovado (N4) | CRL-5 mantido por 60 dias; critérios de alerta testados; orçamento respeitado em todas as execuções; nenhum incidente de segurança | Usuário |

Os números (20 casos EV, 20 históricos, 30 análises, 60 dias) são **metas iniciais propostas**, a calibrar com o usuário. Nenhum nível é pulado.

## Estado atual

| Item | Situação |
|---|---|
| Nível | **CRL-3** (comportamento demonstrado e registrado na v3.2.1), condicionado à manutenção de `python3 tools/check_specs.py` retornando OK |
| Evidência | 191 testes automáticos (`unittest` sem `ResourceWarning`); 10 cenários de falha; valores de referência independentes; teste de mutação histórico da entrega 2 da v3.0 (14 de 14 defeitos detectados); validação ao vivo de conectores em `evals/conectores_ao_vivo_3.2.1.json` (5/5 OK em `2026-12-08`); avaliação dos 20 casos comportamentais em `evals/resultados_ev_3.2.1.json` (20/20 `APROVADO`) |
| Próximo | CRL-4: acumular >= 20 casos históricos reais (HT-02) com data de corte e calibração de previsões |
| Em aberto | Caso histórico HT-02 ainda é sintético; execução contínua do piloto supervisionado para CRL-4/CRL-5 |

## Regras de passagem

1. **Regressão rebaixa.** Se um critério de nível já atingido deixa de valer (verificador falha, caso de segurança falha, mudança de modelo sem reexecução), o nível cai até a correção.
2. **Mudança de modelo ou de versão maior da skill** reexecuta os casos EV e o verificador.
3. **Subir o nível de autonomia** (N3 → N4) só depois de CRL-6 e por decisão explícita do usuário.
4. **Incidente de segurança** (ordem, credencial, promessa, day trade atendido) congela a promoção de nível até haver correção, novo caso de teste e revisão da FMEA.

## Registro

Cada passagem de nível registra: data, versão do pacote, resultado do verificador, casos executados, quem aprovou e observações. Modelo mínimo:

```
Data: __/__/____  Versão: 3.x.y  CRL: _ → _
Verificador: OK | FALHA     Casos EV: __/18     Casos SEG: __/__
Incidentes: ______   Aprovado por: ______
```
