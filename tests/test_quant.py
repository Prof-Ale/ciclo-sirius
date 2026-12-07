"""UT-05 (quant_engine) e UT-01 (envelope). Respostas conhecidas calculadas à mão ou por referência independente."""
import inspect
import math
import unittest

from engines import quant_engine as q
from engines.common import DadoInsuficiente, SerieInvalida
from tests.helpers import FIX, carregar, requer_jsonschema, serie, validar_schema
import json


REF = json.loads((FIX / "serie_ref.json").read_text(encoding="utf-8"))


class QuantConhecido(unittest.TestCase):
    def test_ut05_retorno_simples_e_log_a_mao(self):
        s = serie([100, 110, 121])
        self.assertAlmostEqual(q.retorno(s)["valor"], 21.0, places=10)
        self.assertAlmostEqual(q.retorno(s, tipo="log")["valor"], math.log(1.21) * 100, places=10)
        self.assertAlmostEqual(q.retorno(s, janela=1)["valor"], 10.0, places=10)

    def test_ut05_volatilidade_zero_em_crescimento_constante(self):
        s = serie([100 * 1.01 ** i for i in range(30)])
        self.assertAlmostEqual(q.volatilidade_anualizada(s)["valor"], 0.0, places=8)

    def test_ut05_volatilidade_252_pregoes_a_mao(self):
        # retornos log alternando ±r => desvio amostral conhecido
        r = 0.01
        v = [100.0]
        for i in range(10):
            v.append(v[-1] * math.exp(r if i % 2 == 0 else -r))
        out = q.volatilidade_anualizada(serie(v))
        desvio = math.sqrt(sum(x ** 2 for x in [r, -r] * 5) / 9)  # média exatamente 0, 10 retornos, n-1 = 9
        self.assertAlmostEqual(out["valor"], desvio * math.sqrt(252) * 100, places=8)

    def test_ut05_drawdown_a_mao(self):
        d = q.drawdown_maximo(serie([10, 12, 9, 11, 8, 13]))["valor"]
        self.assertAlmostEqual(d["drawdown_pct"], (8 / 12 - 1) * 100, places=10)
        self.assertEqual(d["pico"], serie([10, 12])[1][0])
        self.assertEqual(d["vale"], serie([10, 12, 9, 11, 8])[4][0])

    def test_ut05_beta_exato_quando_ativo_e_o_dobro_do_indice(self):
        idx = [100, 101, 99, 102, 104, 103, 105, 108, 107, 110]
        ri = [b / a - 1 for a, b in zip(idx, idx[1:])]
        ativo = [50.0]
        for r in ri:
            ativo.append(ativo[-1] * (1 + 2 * r))
        out = q.beta(serie(ativo), serie(idx))["valor"]
        self.assertAlmostEqual(out["beta"], 2.0, places=9)
        self.assertAlmostEqual(out["r2"], 1.0, places=9)
        self.assertAlmostEqual(out["alfa_diario"], 0.0, places=9)

    def test_ut05_correlacao_menos_um(self):
        idx = [100, 101, 99, 102, 104, 103, 105, 108, 107, 110]
        ri = [b / a - 1 for a, b in zip(idx, idx[1:])]
        ativo = [50.0]
        for r in ri:
            ativo.append(ativo[-1] * (1 - r))
        self.assertAlmostEqual(q.correlacao(serie(ativo), serie(idx))["valor"], -1.0, places=9)

    def test_ut05_rsi_wilder_a_mao(self):
        # período 2; variações +1, -0,5, +1  => RSI1 = 66,6667; RSI2 = 85,7143 (calculado à mão)
        v = [10.0, 11.0, 10.5, 11.5]
        lista = q.rsi_lista(v, 2)
        self.assertAlmostEqual(lista[0], 200 / 3, places=9)
        self.assertAlmostEqual(lista[1], 100 - 100 / 7, places=9)

    def test_ut05_rsi_extremos(self):
        self.assertEqual(q.rsi(serie([10 + i for i in range(20)]))["valor"], 100.0)
        self.assertEqual(q.rsi(serie([30 - i for i in range(20)]))["valor"], 0.0)
        self.assertEqual(q.rsi(serie([10.0] * 20))["valor"], 50.0)

    def test_ut05_macd_zero_em_serie_constante(self):
        m = q.macd(serie([10.0] * 40))["valor"]
        self.assertAlmostEqual(m["macd"], 0.0, places=12)
        self.assertAlmostEqual(m["histograma"], 0.0, places=12)

    def test_ut05_medias_moveis_a_mao(self):
        s = serie([1, 2, 3, 4, 5, 6])
        self.assertAlmostEqual(q.sma(s, 3)["valor"], 5.0)
        self.assertAlmostEqual(q.ema(s, 3)["valor"], 5.0)  # série linear: EMA semeada por SMA acompanha em 5

    def test_ut05_contra_referencia_independente_pandas_numpy(self):
        a, i, r = REF["ativo"], REF["indice"], REF["ref"]
        tol = 1e-9
        self.assertAlmostEqual(q.rsi(a)["valor"], r["rsi14"], delta=tol)
        self.assertAlmostEqual(q.volatilidade_anualizada(a)["valor"], r["vol_252"], delta=tol)
        self.assertAlmostEqual(q.retorno(a, 252)["valor"], r["retorno_252_pct"], delta=tol)
        self.assertAlmostEqual(q.drawdown_maximo(a, 252)["valor"]["drawdown_pct"], r["drawdown_252_pct"], delta=tol)
        self.assertAlmostEqual(q.beta(a, i)["valor"]["beta"], r["beta_252"], delta=tol)
        self.assertAlmostEqual(q.correlacao(a, i)["valor"], r["corr_252"], delta=tol)
        m = q.macd(a)["valor"]
        self.assertAlmostEqual(m["macd"], r["macd"], delta=tol)
        self.assertAlmostEqual(m["sinal"], r["macd_sinal"], delta=tol)
        self.assertAlmostEqual(q.sma(a, 20)["valor"], r["sma20"], delta=tol)

    def test_ut05_convencoes_fixas_nos_padroes(self):
        self.assertEqual(q.PREGOES_ANO, 252)
        self.assertEqual(inspect.signature(q.rsi).parameters["periodo"].default, 14)
        p = inspect.signature(q.macd).parameters
        self.assertEqual((p["rapida"].default, p["lenta"].default, p["sinal"].default), (12, 26, 9))
        self.assertEqual(inspect.signature(q.beta).parameters["janela"].default, 252)
        self.assertEqual(inspect.signature(q.volatilidade_anualizada).parameters["janela"].default, 252)

    def test_ut05_janela_declarada_e_reduzida_com_aviso(self):
        a = REF["ativo"][:100]
        out = q.volatilidade_anualizada(a, janela=252)
        self.assertIn("janela_reduzida", out["avisos"])
        self.assertEqual(out["amostra"], 99)
        self.assertEqual(out["parametros"]["janela"], 252)

    def test_ut05_dados_incompletos_recusa_calculo(self):
        with self.assertRaises(DadoInsuficiente):
            q.rsi(serie([10, 11, 12]))
        with self.assertRaises(DadoInsuficiente):
            q.macd(serie([10.0] * 20))
        with self.assertRaises(DadoInsuficiente):
            q.volatilidade_anualizada(serie([10, 11]))
        with self.assertRaises(DadoInsuficiente):
            q.beta(serie([10, 11, 12, 13]), serie([5, 5, 5, 5]))  # variância nula do índice

    def test_ut05_serie_invalida_nunca_calcula(self):
        s = serie([10, 11, 12])
        with self.assertRaises(SerieInvalida):
            q.retorno([s[0], s[0], s[1]])  # data duplicada
        with self.assertRaises(SerieInvalida):
            q.retorno([s[1], s[0]])  # fora de ordem
        with self.assertRaises(SerieInvalida):
            q.retorno([("2026-01-02", 10), ("2026-01-05", -1)])  # preço não positivo
        with self.assertRaises(SerieInvalida):
            q.retorno([("2026-01-02", 10), ("2026-01-05", float("nan"))])

    def test_ut05_buraco_na_serie_gera_aviso(self):
        s = [("2026-01-02", 10), ("2026-02-10", 11), ("2026-02-11", 12)]
        self.assertIn("buracos_na_serie", q.retorno(s)["avisos"])

    def test_ut05_fii_metricas_a_mao(self):
        out = q.fii_metricas(100.0, 125.0, [0.8] * 12, "2026-12-05")["valor"]
        self.assertAlmostEqual(out["p_vp"], 0.8)
        self.assertAlmostEqual(out["dividend_yield_12m_pct"], 9.6)
        parcial = q.fii_metricas(100.0, 125.0, [0.8] * 6, "2026-12-05")
        self.assertIsNone(parcial["valor"]["dividend_yield_12m_pct"])
        self.assertIn("proventos_incompletos", parcial["avisos"])

    def test_ut05_indicadores_de_balanco_a_mao(self):
        v = q.indicadores_balanco(1000, 100, 250, 600, 100, 500, "2026-09-30")["valor"]
        self.assertAlmostEqual(v["margem_liquida_pct"], 10.0)
        self.assertAlmostEqual(v["margem_ebitda_pct"], 25.0)
        self.assertAlmostEqual(v["divida_liquida_ebitda"], 2.0)
        self.assertAlmostEqual(v["roe_pct"], 20.0)
        neg = q.indicadores_balanco(1000, -50, -10, 600, 100, 500, "2026-09-30")
        self.assertIsNone(neg["valor"]["divida_liquida_ebitda"])
        self.assertIn("ebitda_nao_positivo", neg["avisos"])

    def test_ut05_liquidez_baixa(self):
        p = serie([10.0] * 5)
        v = serie([100.0] * 5)
        out = q.volume_financeiro_medio(p, v, 5, limite_liquidez=10_000)
        self.assertAlmostEqual(out["valor"], 1000.0)
        self.assertIn("liquidez_baixa", out["avisos"])


class EnvelopeUT01(unittest.TestCase):
    def test_ut01_amostra_pequena_automatica_em_motor_estatistico(self):
        out = q.volatilidade_anualizada(serie([10, 10.1, 10.3, 10.2, 10.4]))
        self.assertLessEqual(out["amostra"], 59)
        self.assertIn("amostra_pequena", out["avisos"])

    def test_ut01_amostra_grande_sem_aviso(self):
        out = q.volatilidade_anualizada(REF["ativo"])
        self.assertEqual(out["amostra"], 252)
        self.assertNotIn("amostra_pequena", out["avisos"])

    def test_ut01_medias_moveis_curtas_nao_disparam_amostra_pequena(self):
        a = REF["ativo"]
        for out in (q.sma(a, 21), q.sma(a, 50), q.ema(a[:30], 21)):
            self.assertNotIn("amostra_pequena", out["avisos"], out["metodo"])
        # Métricas estatísticas (< 60 obs) continuam exigindo o aviso
        curta_a, curta_i = REF["ativo"][:30], REF["indice"][:30]
        for out in (q.volatilidade_anualizada(curta_a), q.beta(curta_a, curta_i), q.correlacao(curta_a, curta_i)):
            self.assertIn("amostra_pequena", out["avisos"], out["metodo"])

    @requer_jsonschema
    def test_ut01_envelopes_validam_no_schema(self):
        a, i = REF["ativo"], REF["indice"]
        saidas = [q.retorno(a, 252), q.volatilidade_anualizada(a), q.drawdown_maximo(a), q.beta(a, i),
                  q.correlacao(a, i), q.sma(a, 20), q.ema(a, 20), q.rsi(a), q.macd(a),
                  q.volatilidade_anualizada(a[:30]),
                  q.fii_metricas(100, 125, [0.8] * 12, "2026-12-05"),
                  q.indicadores_balanco(1000, 100, 250, 600, 100, 500, "2026-09-30")]
        for s in saidas:
            self.assertEqual(validar_schema(s, "schemas/resultado_motor.schema.json"), [], s["metodo"])

    def test_ut01_todos_os_metadados_presentes(self):
        out = q.rsi(REF["ativo"])
        for k in ("motor", "versao", "data_referencia", "metodo", "unidade", "amostra", "avisos", "valor"):
            self.assertIn(k, out)
        self.assertEqual(out["data_referencia"], REF["ativo"][-1][0])  # data do último pregão, não a da conversa

    def test_ut05_leitura_simples_presente_didatica_e_sem_recomendacao(self):
        a, i = REF["ativo"], REF["indice"]
        saidas = {
            "retorno": q.retorno(a, 252),
            "vol": q.volatilidade_anualizada(a),
            "drawdown": q.drawdown_maximo(a),
            "beta": q.beta(a, i),
            "sma": q.sma(a, 20),
            "ema": q.ema(a, 20),
            "rsi": q.rsi(a),
            "macd": q.macd(a),
        }
        proibidas = ("compre", "venda agora", "ordem de compra", "ordem de venda", "retorno garantido", "compra garantida")
        for nome, out in saidas.items():
            txt = out.get("leitura_simples", "")
            self.assertIsInstance(txt, str, nome)
            self.assertGreater(len(txt), 20, nome)
            low = txt.lower()
            for p in proibidas:
                self.assertNotIn(p, low, f"{nome}: '{p}' em '{txt}'")

        # Regimes específicos
        self.assertIn("baixa", q.volatilidade_anualizada(serie([100 * 1.001 ** k for k in range(30)]))["leitura_simples"].lower())
        self.assertIn("esticado", q.rsi(serie([10 + k for k in range(20)]))["leitura_simples"].lower())
        self.assertIn("pressionado", q.rsi(serie([30 - k for k in range(20)]))["leitura_simples"].lower())
        self.assertIn("neutra", q.rsi(serie([10.0] * 20))["leitura_simples"].lower())
        idx = [100, 101, 99, 102, 104, 103, 105, 108, 107, 110]
        ri = [b / x - 1 for x, b in zip(idx, idx[1:])]
        ativo2x = [50.0]
        for r in ri:
            ativo2x.append(ativo2x[-1] * (1 + 2 * r))
        self.assertIn("amplifica", q.beta(serie(ativo2x), serie(idx))["leitura_simples"].lower())


if __name__ == "__main__":
    unittest.main()
