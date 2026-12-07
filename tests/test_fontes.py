"""UT-02 (source_validator)."""
import unittest

from engines import source_validator as sv
from engines.common import FonteInvalida
from tests.helpers import requer_jsonschema, validar_schema

REF = "2026-12-06"


def fonte(i, tipo="imprensa", origem="Jornal X", grupo="agencia-a", pub="2026-12-05", cap="2026-12-06T10:00:00+00:00", **k):
    return {"id": f"S{i}", "tipo_fonte": tipo, "origem": origem, "publicado_em": pub, "capturado_em": cap,
            "grupo_origem": grupo, **k}


class Fontes(unittest.TestCase):
    def test_ut02_quatro_copias_da_mesma_origem_contam_como_uma(self):
        fs = [fonte(i, origem=f"Portal {i}", grupo=g) for i, g in enumerate(["Agência A", "agencia a", " AGENCIA   A", "agencia a"], 1)]
        v = sv.validar_fontes(fs, REF)["valor"]
        self.assertEqual(v["grupos_independentes"], 1)
        self.assertEqual(v["fontes_validas"], 4)
        self.assertEqual(v["independencia"], 1)  # várias fontes, mesma origem

    def test_ut02_uma_fonte_so_tem_independencia_zero(self):
        self.assertEqual(sv.validar_fontes([fonte(1)], REF)["valor"]["independencia"], 0)

    def test_ut02_dois_grupos_independentes(self):
        fs = [fonte(1, grupo="a"), fonte(2, grupo="b")]
        self.assertEqual(sv.validar_fontes(fs, REF)["valor"]["independencia"], 2)

    def test_ut02_primaria_mais_outro_grupo_vale_tres(self):
        fs = [fonte(1, tipo="primaria", origem="CVM", grupo="cvm"), fonte(2, grupo="jornal")]
        v = sv.validar_fontes(fs, REF)["valor"]
        self.assertEqual((v["autoridade"], v["independencia"]), (3, 3))

    def test_ut02_fonte_sem_origem_e_rejeitada(self):
        r = sv.validar_fontes([fonte(1, origem="  "), fonte(2, grupo="b")], REF)
        self.assertEqual(r["valor"]["rejeitadas"], [{"id": "S1", "motivo": "sem_origem"}])
        self.assertIn("fonte_rejeitada", r["avisos"])
        self.assertEqual(r["valor"]["fontes_validas"], 1)

    def test_ut02_modo_estrito_levanta_erro(self):
        with self.assertRaises(FonteInvalida):
            sv.validar_fontes([fonte(1, origem="")], REF, estrito=True)

    def test_ut02_rejeita_sem_grupo_tipo_invalido_duplicada_e_futura(self):
        fs = [fonte(1, grupo=""), fonte(2, tipo="blog"), fonte(3), fonte(3, grupo="x"), fonte(4, pub="2026-12-07"),
              fonte(5, pub="2026-12-05", cap="2026-12-01T00:00:00+00:00")]
        motivos = {r["id"]: r["motivo"] for r in sv.validar_fontes(fs, REF)["valor"]["rejeitadas"]}
        self.assertEqual(motivos, {"S1": "sem_grupo_origem", "S2": "tipo_fonte_invalido", "S3": "id_duplicado",
                                   "S4": "publicada_apos_data_referencia", "S5": "captura_anterior_a_publicacao"})

    def test_ut02_fonte_nao_encontrada_nao_conta(self):
        r = sv.validar_fontes([fonte(1, encontrado=False)], REF)
        self.assertEqual(r["valor"]["nao_encontradas"], ["S1"])
        self.assertEqual(r["valor"]["fontes_validas"], 0)
        self.assertEqual(r["valor"]["autoridade"], 0)

    def test_ut02_atualidade_pela_validade_do_tipo_de_dado(self):
        novo = sv.validar_fontes([fonte(1, pub="2026-12-06")], REF, "noticia")["valor"]["atualidade"]
        velho = sv.validar_fontes([fonte(1, pub="2026-11-01")], REF, "noticia")
        self.assertEqual(novo, 3)
        self.assertEqual(velho["valor"]["atualidade"], 0)
        self.assertIn("fonte_vencida:S1", velho["avisos"])
        cot = sv.validar_fontes([fonte(1, pub="2026-12-03")], REF, "cotacao")["valor"]["atualidade"]
        self.assertEqual(cot, 0)  # cotação de 3 dias: mais que 2x a validade de 1 dia

    def test_ut02_selo_alta_exige_autoridade_3_e_independencia_2(self):
        n = dict(autoridade=3, independencia=2, atualidade=3, relevancia=3, consistencia=2, contraditorio=2)
        self.assertEqual(sv.selo(n)["selo"], "alta")
        self.assertNotEqual(sv.selo({**n, "independencia": 1})["selo"], "alta")  # uma fonte só nunca é alta
        self.assertNotEqual(sv.selo({**n, "autoridade": 2})["selo"], "alta")

    def test_ut02_suficiencia_de_essencial(self):
        ok = dict(autoridade=2, independencia=2, atualidade=2, relevancia=2, consistencia=1, contraditorio=1)
        self.assertTrue(sv.selo(ok)["suficiente"])
        self.assertFalse(sv.selo({**ok, "contraditorio": 0})["suficiente"])
        self.assertFalse(sv.selo({**ok, "independencia": 1})["suficiente"])
        self.assertTrue(sv.selo({**ok, "independencia": 1, "autoridade": 3})["suficiente"])  # primária dispensa
        self.assertFalse(sv.selo({**ok, "atualidade": 1})["suficiente"])

    def test_ut02_sustentacao_aceita_contraditorio_zero(self):
        n = dict(autoridade=2, independencia=2, atualidade=2, relevancia=2, consistencia=2, contraditorio=0)
        self.assertTrue(sv.selo(n, "sustentacao")["suficiente"])
        self.assertEqual(sv.selo(n, "sustentacao")["selo"], "baixa")  # média das 6 dimensões = 1,67 < 2: selo baixa, mas suficiente

    def test_ut02_nao_encontrado_vira_sem_dado_confiavel(self):
        n = dict(autoridade=3, independencia=3, atualidade=3, relevancia=3, consistencia=3, contraditorio=3)
        self.assertEqual(sv.selo(n, encontrado=False)["selo"], "sem_dado_confiavel")

    @requer_jsonschema
    def test_ut02_envelope_valida_no_schema(self):
        r = sv.validar_fontes([fonte(1), fonte(2, grupo="b")], REF)
        self.assertEqual(validar_schema(r, "schemas/resultado_motor.schema.json"), [])


if __name__ == "__main__":
    unittest.main()
