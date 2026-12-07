"""UT-08 (scenario_engine) e UT-09 (report_engine)."""
import copy
import unittest

from engines import report_engine as rep
from engines import scenario_engine as se
from engines.common import DadoInsuficiente, ModeloInvalido
from tests.helpers import carregar, requer_jsonschema, validar_schema

PREM = {
    "preco": {"base": 100.0, "adverso": 80.0, "favoravel": 120.0, "justificativa": "faixa histórica (exemplo)"},
    "volume": {"base": 10.0, "adverso": 8.0, "favoravel": 12.0, "justificativa": "contrato (exemplo)"},
    "custo": {"base": 600.0, "adverso": 700.0, "favoravel": 550.0, "fonte": "exemplo"},
}
F = "preco * volume - custo"
EST = {"preco": 60.0}


class Cenarios(unittest.TestCase):
    def run_(self, **k):
        return se.cenarios(k.pop("premissas", PREM), F, "2026-12-06", estresse=k.pop("estresse", EST), **k)

    def test_ut08_resultados_a_mao(self):
        v = self.run_()["valor"]["cenarios"]
        self.assertAlmostEqual(v["base"]["resultado"], 100 * 10 - 600)
        self.assertAlmostEqual(v["otimista"]["resultado"], 120 * 12 - 550)
        self.assertAlmostEqual(v["pessimista"]["resultado"], 80 * 8 - 700)
        self.assertAlmostEqual(v["estresse"]["resultado"], 60 * 8 - 700)  # estresse sobrepõe o adverso

    def test_ut08_ordem_dos_cenarios_sem_avisos_quando_coerente(self):
        r = self.run_()
        self.assertEqual([a for a in r["avisos"] if "nao" in a], [])

    def test_ut08_sensibilidade_e_as_duas_que_mais_pesam(self):
        v = self.run_()["valor"]
        # variando só o preço ±20%: amplitude = 0,4*100*10 = 400; só o custo: 0,4*600 = 240; só o volume: 0,4*100*10 = 400
        self.assertAlmostEqual(v["sensibilidade"]["preco"]["amplitude"], 400)
        self.assertAlmostEqual(v["sensibilidade"]["custo"]["amplitude"], 240)
        self.assertEqual(set(v["duas_que_mais_pesam"]), {"preco", "volume"})
        self.assertEqual(len(v["sensibilidade"]["preco"]["passos"]), 5)

    def test_ut08_pessimista_que_nao_dói_gera_aviso(self):
        prem = copy.deepcopy(PREM)
        prem["preco"]["adverso"] = 99.0; prem["volume"]["adverso"] = 9.9; prem["custo"]["adverso"] = 599.0
        prem["custo"]["adverso"] = 400.0  # "adverso" que melhora o resultado
        r = self.run_(premissas=prem)
        self.assertIn("pessimista_nao_pior_que_base", r["avisos"])

    def test_ut08_estresse_obrigatorio_e_coerente(self):
        with self.assertRaises(ModeloInvalido):
            se.cenarios(PREM, F, "2026-12-06", estresse={})
        with self.assertRaises(ModeloInvalido):
            se.cenarios(PREM, F, "2026-12-06", estresse={"inexistente": 1})
        r = self.run_(estresse={"preco": 95.0})  # estresse mais brando que o pessimista
        self.assertIn("estresse_nao_pior_que_pessimista", r["avisos"])

    def test_ut08_premissa_sem_fonte_e_base_fora_da_faixa(self):
        prem = copy.deepcopy(PREM); del prem["preco"]["justificativa"]; prem["volume"]["base"] = 20.0
        r = self.run_(premissas=prem)
        self.assertIn("premissa_sem_justificativa:preco", r["avisos"])
        self.assertIn("base_fora_da_faixa:volume", r["avisos"])

    def test_ut08_numero_de_premissas_fora_de_3_a_5(self):
        prem = {"preco": PREM["preco"], "volume": PREM["volume"]}
        r = se.cenarios(prem, "preco*volume", "2026-12-06", estresse={"preco": 60})
        self.assertIn("numero_de_premissas_fora_de_3_a_5", r["avisos"])

    def test_ut08_formula_so_aceita_aritmetica(self):
        for ruim in ("__import__('os').system('echo x')", "preco.__class__", "open('/etc/passwd')", "[x for x in range(3)]",
                     "preco if volume else custo", "lambda: 1", "preco ** 99"):
            with self.assertRaises(ModeloInvalido, msg=ruim):
                se.avaliar(ruim, {"preco": 1.0, "volume": 1.0, "custo": 1.0})
        self.assertAlmostEqual(se.avaliar("max(preco, 5) - abs(-2) / 4 + 2 ** 3", {"preco": 1.0}), 5 - 0.5 + 8)

    def test_ut08_divisao_por_zero_nao_vira_numero(self):
        with self.assertRaises(DadoInsuficiente):
            se.avaliar("a / b", {"a": 1.0, "b": 0.0})

    def test_ut08_cruzamento_de_duas_premissas(self):
        r = se.cruzamento(F, PREM, "preco", "custo", "2026-12-06")["valor"]
        self.assertEqual((len(r["grade"]), len(r["grade"][0])), (5, 5))
        self.assertAlmostEqual(r["grade"][2][2], 400.0)  # centro = base
        self.assertAlmostEqual(r["grade"][4][0], 120 * 10 - 600 * 0.8)

    def test_ut08_menor_e_melhor(self):
        prem = {"custo": {"base": 100.0, "adverso": 120.0, "favoravel": 90.0, "justificativa": "x"},
                "juros": {"base": 10.0, "adverso": 14.0, "favoravel": 8.0, "justificativa": "x"},
                "prazo": {"base": 12.0, "adverso": 18.0, "favoravel": 10.0, "justificativa": "x"}}
        r = se.cenarios(prem, "custo + juros + prazo", "2026-12-06", estresse={"juros": 25.0}, maior_e_melhor=False)
        self.assertNotIn("pessimista_nao_pior_que_base", r["avisos"])

    @requer_jsonschema
    def test_ut08_envelope_valida_no_schema(self):
        self.assertEqual(validar_schema(self.run_(), "schemas/resultado_motor.schema.json"), [])


FICHA = carregar("schemas/examples/ficha_v3.valido.json")


class Relatorio(unittest.TestCase):
    def test_ut09_estado_no_topo_e_aviso_no_final(self):
        r = rep.gerar_relatorio(FICHA)
        linhas = [l for l in r["markdown"].splitlines() if l.strip()]
        self.assertTrue(linhas[1].startswith("**Estado de conclusão: CONCLUSIVO**"))
        self.assertTrue(linhas[-1].startswith("Esta análise é informativa e educacional"))
        self.assertEqual(linhas[-1], rep.AVISO)
        self.assertFalse(r["rebaixado"])

    def test_ut09_conclusivo_inconsistente_e_rebaixado_a_provisorio(self):
        f = copy.deepcopy(FICHA); f["parecer_auditor"] = {"parecer": "REPROVADO"}
        r = rep.gerar_relatorio(f)
        self.assertTrue(r["rebaixado"])
        self.assertEqual(r["estado_final"], "PROVISORIO")
        self.assertIn("**Estado de conclusão: PROVISÓRIO**", r["markdown"])
        self.assertNotIn("Estado de conclusão: CONCLUSIVO", r["markdown"])
        self.assertIn("rebaixado automaticamente", r["markdown"])

    def test_ut09_nao_altera_a_ficha_original(self):
        f = copy.deepcopy(FICHA); f["lacunas"] = ["x"]
        antes = copy.deepcopy(f)
        rep.gerar_relatorio(f)
        self.assertEqual(f, antes)

    def test_ut09_inclui_secoes_obrigatorias_da_v3(self):
        md = rep.gerar_relatorio(FICHA)["markdown"]
        for secao in ("## Suficiência de evidência", "## Previsões testáveis", "## Parecer do auditor",
                      "## Rastro de execução", "## Gatilhos e invalidação", "## Riscos", "## Aviso"):
            self.assertIn(secao, md)

    def test_ut09_cenarios_aparecem_com_motor_e_versao(self):
        prem = PREM
        c = se.cenarios(prem, F, "2026-12-06", estresse=EST)
        md = rep.gerar_relatorio(FICHA, cenarios=c)["markdown"]
        self.assertIn("scenario_engine v1.0.0", md)
        self.assertIn("estresse", md)


if __name__ == "__main__":
    unittest.main()
