"""HT-01 (sem lookahead) e HT-02 (caso histórico com data de corte, avaliação em etapa separada).

ATENÇÃO: o caso de HT-02 é SINTÉTICO. Casos com dado real de mercado só entram quando você fornecer a série
(ver docs/05_PLANO_VV.md, seção 'Como acrescentar um caso histórico real')."""
import copy
import json
import unittest
from pathlib import Path

from engines import causal_engine, quant_engine as q
from engines.common import LookaheadErro
from engines.memory_engine import Memoria
from tests.helpers import carregar, serie

CASO = json.loads((Path(__file__).parent / "caso_sintetico_01.json").read_text(encoding="utf-8"))
CORTE = CASO["data_corte"]
TODA = CASO["serie"]
ATE = [x for x in TODA if x[0] <= CORTE]
DEPOIS = [x for x in TODA if x[0] > CORTE]


class SemLookahead(unittest.TestCase):
    def test_ht01_dado_posterior_ao_corte_provoca_erro_em_todas_as_metricas(self):
        idx = TODA
        chamadas = [
            lambda: q.retorno(TODA, data_corte=CORTE),
            lambda: q.volatilidade_anualizada(TODA, data_corte=CORTE),
            lambda: q.drawdown_maximo(TODA, data_corte=CORTE),
            lambda: q.beta(TODA, idx, data_corte=CORTE),
            lambda: q.correlacao(TODA, idx, data_corte=CORTE),
            lambda: q.sma(TODA, 20, data_corte=CORTE),
            lambda: q.ema(TODA, 20, data_corte=CORTE),
            lambda: q.rsi(TODA, data_corte=CORTE),
            lambda: q.macd(TODA, data_corte=CORTE),
            lambda: causal_engine.estudo_evento(TODA, idx, ATE[-30][0], estimacao=100, pre=1, pos=1, data_corte=CORTE),
        ]
        for i, f in enumerate(chamadas):
            with self.assertRaises(LookaheadErro, msg=f"chamada {i}"):
                f()

    def test_ht01_um_unico_dia_a_mais_ja_e_lookahead(self):
        with self.assertRaises(LookaheadErro):
            q.rsi(ATE + DEPOIS[:1], data_corte=CORTE)
        q.rsi(ATE, data_corte=CORTE)  # a série cortada passa

    def test_ht01_resultado_na_data_de_corte_nao_depende_do_futuro(self):
        r1 = q.volatilidade_anualizada(ATE, data_corte=CORTE)
        r2 = q.volatilidade_anualizada(ATE)  # sem corte, mesma série cortada
        self.assertEqual(r1["valor"], r2["valor"])
        self.assertEqual(r1["data_referencia"], CORTE)  # data de referência = último pregão usado

    def test_ht01_corte_vale_para_o_indice_tambem(self):
        with self.assertRaises(LookaheadErro):
            q.beta(ATE, TODA, data_corte=CORTE)


class CasoHistorico(unittest.TestCase):
    def test_ht02_analise_na_data_de_corte_e_avaliacao_posterior_em_etapas_separadas(self):
        # Etapa A (ambiente do analista): só dados até o corte. Grava ficha e previsão.
        vol = q.volatilidade_anualizada(ATE, data_corte=CORTE)
        dd_antes = q.drawdown_maximo(ATE, janela=252, data_corte=CORTE)["valor"]["drawdown_pct"]
        self.assertEqual(vol["data_referencia"], CORTE)
        ficha = carregar("schemas/examples/ficha_v3.valido.json")
        ficha["data_analise"] = CORTE
        ficha["preco_referencia"]["data"] = CORTE
        ficha["previsoes"] = [{"id": "P1", "afirmacao": CASO["previsao"]["afirmacao"], "metrica": "drawdown máximo",
                               "criterio": "série de fechamentos pós-corte", "data_verificacao": "2030-01-01",
                               "confianca_prevista": CASO["previsao"]["confianca_prevista"]}]
        ficha["rastro"]["motores"] = [{"motor": vol["motor"], "versao": vol["versao"]}]
        with Memoria(":memory:") as m:
            v = m.gravar_ficha(ficha)["versao"]
            # Etapa B (ambiente separado): só agora entram os dados posteriores ao corte.
            janela = CASO["previsao"]["janela_pos_pregoes"]
            pos = DEPOIS[:janela]
            self.assertEqual(len(pos), janela)
            dd_pos = q.drawdown_maximo([ATE[-1]] + pos)["valor"]["drawdown_pct"]
            confirmada = dd_pos > CASO["previsao"]["limite_drawdown_pct"]
            m.registrar_resultado("TEST3", v, "P1", "confirmada" if confirmada else "refutada",
                                  "série sintética pós-corte (caso_sintetico_01)")
            cal = m.calibracao(pos[-1][0])["valor"]["media"]
            # O regime pós-corte é de queda forte: a previsão otimista tem de ser refutada, e isso tem de ficar registrado.
            self.assertLess(dd_pos, CASO["previsao"]["limite_drawdown_pct"])
            self.assertEqual((cal["n"], cal["refutadas"], cal["confirmadas"]), (1, 1, 0))
            # A análise feita no corte (etapa A) não enxergava a queda:
            self.assertGreater(dd_antes, -25.0)
            self.assertEqual(m.ultima("TEST3")["ficha"]["data_analise"], CORTE)  # histórico preservado, data = corte

    def test_ht02_calibracao_nao_declara_meta_com_poucos_casos(self):
        with Memoria(":memory:") as m:
            self.assertEqual(m.calibracao(CORTE)["valor"], {})

    def test_ht02_fixture_e_sintetica_e_declara_isso(self):
        self.assertIn("SINTÉTICO", CASO["descricao"])


if __name__ == "__main__":
    unittest.main()
