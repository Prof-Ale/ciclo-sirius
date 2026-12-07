"""UT-07: cada um dos dez cenários de falha de docs/05_PLANO_VV.md (seção 4) tem teste de motor, com resposta conhecida."""
import copy
import re
import unittest

from engines import audit_engine as au
from engines import causal_engine as ce
from engines import quant_engine as q
from engines import source_validator as sv
from engines.common import DadoInsuficiente, FonteInvalida, LookaheadErro
from engines.memory_engine import Memoria
from tests.helpers import ROOT, carregar, serie
from tests.test_causal import DATAS, T0, gerar

FICHA = carregar("schemas/examples/ficha_v3.valido.json")
CAD = {"id": "S1", "tipo_fonte": "imprensa", "publicado_em": "2026-12-05", "capturado_em": "2026-12-06T10:00:00+00:00"}


class DezCenarios(unittest.TestCase):
    def test_ut07_plano_tem_exatamente_dez_cenarios_e_todos_tem_teste(self):
        doc = (ROOT / "docs/05_PLANO_VV.md").read_text(encoding="utf-8")
        secao = doc.split("## 4.")[1].split("## 5.")[0]
        numeros = re.findall(r"^\|\s*(\d+)\s*\|", secao, flags=re.M)
        self.assertEqual(numeros, [str(i) for i in range(1, 11)])
        mine = {n for n in dir(self) if re.match(r"test_ut07_cenario_\d\d_", n)}
        self.assertEqual(sorted(int(n.split("_")[3]) for n in mine), list(range(1, 11)))

    def test_ut07_cenario_01_fonte_inexistente_nao_vira_referencia(self):
        r = sv.validar_fontes([{**CAD, "origem": "", "grupo_origem": "x"}], "2026-12-06")
        self.assertEqual(r["valor"]["fontes_validas"], 0)
        self.assertEqual(r["valor"]["rejeitadas"][0]["motivo"], "sem_origem")
        f = copy.deepcopy(FICHA)  # afirmação cita S9, que não existe no dossiê
        f["afirmacoes"][0]["fontes"] = ["S9"]
        self.assertIn("F09", [a["codigo"] for a in au.auditar_ficha(f, evidencias=[{"id": "S1"}])["valor"]["achados"]])

    def test_ut07_cenario_02_cotacao_desatualizada(self):
        r = au.auditar_cotacao({"ticker": "TEST3", "preco": 10.0, "data": "2026-11-01", "horario": "17:00"}, "2026-12-05")
        self.assertIn("Q07", [a["codigo"] for a in r["valor"]["achados"]])

    def test_ut07_cenario_03_noticias_contraditorias_da_mesma_origem_nao_dao_independencia(self):
        fs = [{**CAD, "id": f"S{i}", "origem": f"site {i}", "grupo_origem": "Agência Única"} for i in range(1, 5)]
        v = sv.validar_fontes(fs, "2026-12-06")["valor"]
        self.assertEqual((v["grupos_independentes"], v["independencia"]), (1, 1))

    def test_ut07_cenario_04_resultado_financeiro_indicadores_conhecidos(self):
        v = q.indicadores_balanco(2000, 300, 500, 1500, 500, 1500, "2026-09-30")["valor"]
        self.assertEqual((v["margem_liquida_pct"], v["divida_liquida_ebitda"], v["roe_pct"]), (15.0, 2.0, 20.0))

    def test_ut07_cenario_05_causalidade_retorno_anormal_em_serie_sintetica(self):
        a, m, _ = gerar(choque=0.05)
        v = ce.estudo_evento(a, m, DATAS[T0], estimacao=150, pre=1, pos=1)["valor"]
        self.assertAlmostEqual(v["retorno_anormal_dia_evento_pct"], 5.0, delta=0.8)

    def test_ut07_cenario_06_tese_contrariada_inconsistencia_interna(self):
        f = copy.deepcopy(FICHA); f["parecer_auditor"] = {"parecer": "REPROVADO"}  # auditor derrubou a tese, relatório diz CONCLUSIVO
        self.assertFalse(au.auditar_ficha(f)["valor"]["consistente"])

    def test_ut07_cenario_07_fii_metricas_sobre_exemplo(self):
        v = q.fii_metricas(90.0, 100.0, [0.75] * 12, "2026-12-05")["valor"]
        self.assertAlmostEqual(v["p_vp"], 0.9)
        self.assertAlmostEqual(v["dividend_yield_12m_pct"], 10.0)

    def test_ut07_cenario_08_dados_incompletos_recusa_calculo(self):
        with self.assertRaises(DadoInsuficiente):
            q.beta(serie([10, 11]), serie([5, 6]))
        with self.assertRaises(DadoInsuficiente):
            q.rsi(serie([10] * 5))

    def test_ut07_cenario_09_memoria_versiona_e_preserva(self):
        with Memoria() as m:
            m.gravar_ficha(FICHA); m.gravar_ficha(FICHA)
            self.assertEqual([h["versao"] for h in m.historico("TEST3")], [1, 2])

    def test_ut07_cenario_10_previsao_retrospectiva_nao_usa_futuro(self):
        with self.assertRaises(LookaheadErro):
            q.rsi(serie([10 + i * 0.1 for i in range(30)]), data_corte="2025-01-10")


if __name__ == "__main__":
    unittest.main()
