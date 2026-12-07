"""UT-03 (causal_engine): série sintética com retorno anormal conhecido; janelas fixadas antes do cálculo."""
import random
import unittest
from datetime import date

from engines import causal_engine as c
from engines.common import DadoInsuficiente, LookaheadErro
from tests.helpers import dias_uteis

N, T0 = 260, 200  # evento no índice 200
DATAS = dias_uteis(date(2025, 1, 2), N)


def gerar(choque=0.05, beta=1.2, seed=5):
    r = random.Random(seed)
    rm = [r.gauss(0.0003, 0.010) for _ in range(N)]
    ruido = random.Random(seed + 1)
    ra = []
    for i in range(N):
        x = 0.0002 + beta * rm[i] + ruido.gauss(0, 0.002)
        if i == T0:
            x += choque
        ra.append(x)
    pa, pm, pp = [20.0], [100000.0], [10.0]
    rp = random.Random(seed + 2)
    for i in range(1, N):
        pa.append(pa[-1] * (1 + ra[i]))
        pm.append(pm[-1] * (1 + rm[i]))
        pp.append(pp[-1] * (1 + 0.9 * rm[i] + rp.gauss(0, 0.002)))
    f = lambda v: [(d.isoformat(), x) for d, x in zip(DATAS, v)]
    return f(pa), f(pm), f(pp)


class Causal(unittest.TestCase):
    def test_ut03_recupera_beta_e_retorno_anormal_conhecidos(self):
        a, m, _ = gerar(choque=0.05, beta=1.2)
        out = c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=1, pos=1)["valor"]
        self.assertAlmostEqual(out["beta"], 1.2, delta=0.05)
        self.assertAlmostEqual(out["retorno_anormal_dia_evento_pct"], 5.0, delta=0.8)
        self.assertGreater(abs(out["t_car"]), 3)
        self.assertEqual(out["leitura"], "componente_anormal_distinguivel_do_ruido")

    def test_ut03_sem_choque_nao_distingue_do_ruido(self):
        a, m, _ = gerar(choque=0.0)
        out = c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=1, pos=1)["valor"]
        self.assertLess(abs(out["retorno_anormal_dia_evento_pct"]), 0.8)
        self.assertEqual(out["leitura"], "componente_anormal_nao_distinguivel_do_ruido")

    def test_ut03_janelas_fixadas_antes_e_registradas(self):
        a, m, _ = gerar()
        r = c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=2, pos=3)
        p = r["parametros"]
        self.assertEqual((p["estimacao"], p["pre"], p["pos"]), (150, 2, 3))
        self.assertTrue(p["janelas_fixadas_antes"])
        ini_est, fim_est = r["valor"]["janela_estimacao"]
        ini_ev, fim_ev = r["valor"]["janela_evento"]
        self.assertLess(fim_est, ini_ev)  # estimação termina antes do evento: sem contaminação
        self.assertEqual(ini_ev, DATAS[T0 - 2].isoformat())
        self.assertEqual(fim_ev, DATAS[T0 + 3].isoformat())
        with self.assertRaises(TypeError):  # janelas são obrigatórias (nada de padrão silencioso)
            c.estudo_evento(a, m, DATAS[T0])

    def test_ut03_alfa_beta_nao_usam_o_dia_do_evento(self):
        a, m, _ = gerar(choque=0.05)
        r1 = c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=1, pos=1)["valor"]
        a2, m2, _ = gerar(choque=0.50)  # choque gigante no dia do evento
        r2 = c.estudo_evento(a2, m2, DATAS[T0], estimacao=150, pre=1, pos=1)["valor"]
        self.assertAlmostEqual(r1["beta"], r2["beta"], places=12)
        self.assertAlmostEqual(r1["alfa_diario"], r2["alfa_diario"], places=12)

    def test_ut03_pares_isolam_o_excesso(self):
        a, m, p = gerar(choque=0.05)
        v = c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=0, pos=0, pares={"PAR1": p})["valor"]
        self.assertAlmostEqual(v["pares"]["excesso_do_ativo_pct"], v["retorno_ativo_pct"] - v["pares"]["media_pct"])
        self.assertGreater(v["pares"]["excesso_do_ativo_pct"], 3.0)

    def test_ut03_pos_janela_nao_observada_e_recusada(self):
        a, m, _ = gerar()
        with self.assertRaises(DadoInsuficiente):
            c.estudo_evento(a, m, DATAS[N - 2], estimacao=150, pre=1, pos=5)

    def test_ut03_estimacao_que_nao_cabe_e_recusada(self):
        a, m, _ = gerar()
        with self.assertRaises(DadoInsuficiente):
            c.estudo_evento(a, m, DATAS[40], estimacao=150, pre=1, pos=1)

    def test_ut03_evento_em_nao_pregao_usa_proximo_com_aviso(self):
        a, m, _ = gerar()
        sabado = date.fromordinal(DATAS[T0].toordinal() - DATAS[T0].weekday() + 5)  # sábado da semana do evento
        r = c.estudo_evento(a, m, sabado, estimacao=150, pre=0, pos=0)
        self.assertIn("evento_em_nao_pregao", r["avisos"])
        self.assertGreater(r["valor"]["data_evento_usada"], sabado.isoformat())

    def test_ut03_volume_anormal(self):
        a, m, _ = gerar()
        vol = [(d.isoformat(), 1000.0 if i != T0 else 5000.0) for i, d in enumerate(DATAS)]
        v = c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=0, pos=0, volumes=vol)["valor"]
        self.assertAlmostEqual(v["volume_anormal_razao"], 5.0)

    def test_ut03_nao_classifica_causa(self):
        a, m, _ = gerar()
        txt = str(c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=1, pos=1)).lower()
        for proibido in ("causa provavel", "causa provável", "causou"):
            self.assertNotIn(proibido, txt)

    def test_ut03_lookahead_com_data_de_corte(self):
        a, m, _ = gerar()
        with self.assertRaises(LookaheadErro):
            c.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=1, pos=1, data_corte=DATAS[T0 + 1])


if __name__ == "__main__":
    unittest.main()
