"""UT-04 (audit_engine): consistência interna da ficha e coerência da cotação do usuário."""
import copy
import unittest

from engines import audit_engine as au
from tests.helpers import ROOT, TEM_JSONSCHEMA, carregar, requer_jsonschema, validar_schema

FICHA = carregar("schemas/examples/ficha_v3.valido.json")
COT = carregar("schemas/examples/cotacao_usuario.valido.json")


def codigos(r, gravidade=None):
    return sorted(a["codigo"] for a in r["valor"]["achados"] if gravidade in (None, a["gravidade"]))


class AuditoriaFicha(unittest.TestCase):
    def test_ut04_ficha_valida_e_consistente(self):
        r = au.auditar_ficha(FICHA)
        self.assertTrue(r["valor"]["consistente"], r["valor"]["achados"])

    def test_ut04_conclusivo_com_lacuna(self):
        f = copy.deepcopy(FICHA); f["lacunas"] = ["balanço do 3T ainda não divulgado"]
        self.assertIn("F02", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_conclusivo_com_auditor_reprovado_ou_ausente(self):
        for parecer in ("REPROVADO", "AUSENTE"):
            f = copy.deepcopy(FICHA); f["parecer_auditor"] = {"parecer": parecer}
            self.assertIn("F01", codigos(au.auditar_ficha(f), "erro"), parecer)

    def test_ut04_conclusivo_sem_horario_no_preco(self):
        f = copy.deepcopy(FICHA); del f["preco_referencia"]["horario"]
        self.assertIn("F03", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_essencial_hipotese_ou_calculo_nao_verificado(self):
        f = copy.deepcopy(FICHA); f["afirmacoes"][0]["rotulo"] = "hipotese"
        self.assertIn("F04", codigos(au.auditar_ficha(f), "erro"))
        f = copy.deepcopy(FICHA); f["afirmacoes"][0]["calculo_verificado"] = False
        self.assertIn("F06", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_selo_declarado_acima_do_derivado(self):
        f = copy.deepcopy(FICHA)
        f["afirmacoes"][0]["notas"].update(independencia=1)  # derivado cai para media/baixa; declarado segue "alta"
        self.assertIn("F07", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_essencial_insuficiente_em_relatorio_conclusivo(self):
        f = copy.deepcopy(FICHA)
        f["afirmacoes"][0]["notas"].update(contraditorio=0, autoridade=2)
        f["afirmacoes"][0]["selo"] = "media"
        self.assertIn("F08", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_fonte_citada_sem_registro_de_evidencia(self):
        r = au.auditar_ficha(FICHA, evidencias=[{"id": "S1"}])
        self.assertIn("F09", codigos(r, "erro"))  # S2 não está registrada

    def test_ut04_confianca_acima_do_menor_selo_essencial(self):
        f = copy.deepcopy(FICHA); f["confianca"] = "alta"; f["afirmacoes"][0]["selo"] = "media"
        self.assertIn("F10", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_cotacao_desatualizada_na_ficha(self):
        f = copy.deepcopy(FICHA); f["preco_referencia"]["data"] = "2026-11-20"
        r = au.auditar_ficha(f)
        self.assertIn("F12", codigos(r, "erro"))
        f["estado"] = "PROVISORIO"
        self.assertEqual([a["gravidade"] for a in au.auditar_ficha(f)["valor"]["achados"] if a["codigo"] == "F12"], ["aviso"])

    def test_ut04_preco_do_futuro_e_orcamento_estourado(self):
        f = copy.deepcopy(FICHA); f["preco_referencia"]["data"] = "2026-12-20"
        self.assertIn("F11", codigos(au.auditar_ficha(f), "erro"))
        f = copy.deepcopy(FICHA); f["rastro"]["buscas_usadas"] = 99
        self.assertIn("F14", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_previsao_com_data_de_verificacao_ja_passada(self):
        f = copy.deepcopy(FICHA); f["previsoes"][0]["data_verificacao"] = "2026-12-01"
        self.assertIn("F15", codigos(au.auditar_ficha(f), "erro"))

    def test_ut04_linguagem_proibida_promessa_e_ordem(self):
        for frase in ("retorno garantido de 20%", "Compre agora antes que suba", "sem risco algum"):
            f = copy.deepcopy(FICHA); f["tese"]["texto"] = frase
            self.assertIn("F17", codigos(au.auditar_ficha(f), "erro"), frase)

    @requer_jsonschema
    def test_ut04_envelope_valida_no_schema(self):
        self.assertEqual(validar_schema(au.auditar_ficha(FICHA), "schemas/resultado_motor.schema.json"), [])

    def test_ut04_metrica_proibida_por_classe_de_ativo_gera_f21(self):
        casos = [
            ("banco", "O banco apresenta Dívida Líquida/EBITDA de 2,1x."),
            ("fii", "O fundo imobiliário negocia a EV/EBITDA de 8x."),
            ("etf", "O ETF de índice tem vacância física de 4%."),
        ]
        for tipo, texto in casos:
            f = copy.deepcopy(FICHA)
            f["ativo"]["tipo"] = tipo
            f["tese"]["texto"] = texto
            r = au.auditar_ficha(f)
            self.assertIn("F21", codigos(r, "erro"), f"{tipo}: {texto}")
            self.assertFalse(r["valor"]["consistente"], tipo)

        # Os 5 guias especialistas existem em skills/ciclo-core/references/especialistas/
        esp_dir = ROOT / "skills/ciclo-core/references/especialistas"
        for nome in ("bancos-seguradoras.md", "varejo-consumo.md", "commodities-estatais.md", "fiis.md", "etfs-bdrs.md"):
            self.assertTrue((esp_dir / nome).is_file(), nome)


class AuditoriaCotacao(unittest.TestCase):
    def base(self, **k):
        c = copy.deepcopy(COT); c.update(k); return c

    def test_ut04_cotacao_valida_sem_conferencia(self):
        r = au.auditar_cotacao(self.base(), "2026-12-05")
        self.assertEqual(r["valor"]["conferencia"]["status"], "sem_conferencia")
        self.assertEqual(r["valor"]["confianca_leitura"], "normal")

    def test_ut04_preco_fora_da_faixa_do_dia_e_incoerente(self):
        c = self.base(preco=50.0, minima=9.0, maxima=11.0)
        r = au.auditar_cotacao(c, c["data"])
        self.assertEqual(r["valor"]["conferencia"]["status"], "incoerente")
        self.assertIn("Q02", codigos(r))

    def test_ut04_minima_maior_que_maxima(self):
        c = self.base(minima=12.0, maxima=11.0)
        self.assertIn("Q01", codigos(au.auditar_cotacao(c, c["data"])))

    def test_ut04_variacao_nao_bate_com_fechamento_anterior(self):
        c = self.base(preco=10.50, fechamento_anterior=10.00, variacao_dia_pct=9.0)
        self.assertIn("Q04", codigos(au.auditar_cotacao(c, c["data"])))
        ok = self.base(preco=10.50, fechamento_anterior=10.00, variacao_dia_pct=5.0)
        self.assertNotIn("Q04", codigos(au.auditar_cotacao(ok, ok["data"])))

    def test_ut04_cotacao_defasada(self):
        r = au.auditar_cotacao(self.base(data="2026-11-20"), "2026-12-05")
        self.assertIn("Q07", codigos(r))

    def test_ut04_sem_horario_rebaixa_confianca(self):
        c = self.base(); c.pop("horario", None)
        self.assertEqual(au.auditar_cotacao(c, c["data"])["valor"]["confianca_leitura"], "rebaixada")

    def test_ut04_divergencia_contra_fonte_publica_preenche_os_campos_do_contrato(self):
        c = self.base(preco=10.00)
        r = au.auditar_cotacao(c, c["data"], preco_publico=9.50, fonte_publica="B3 (exemplo)")
        conf = r["valor"]["conferencia"]
        self.assertEqual(conf["status"], "divergente")
        self.assertAlmostEqual(conf["diferenca_pct"], (10 / 9.5 - 1) * 100)
        if TEM_JSONSCHEMA:
            cot = {**c, "conferencia": conf, "confianca_leitura": r["valor"]["confianca_leitura"]}
            self.assertEqual(validar_schema(cot, "schemas/cotacao_usuario.schema.json"), [])

    def test_ut04_dentro_da_tolerancia_e_ok(self):
        c = self.base(preco=10.00)
        r = au.auditar_cotacao(c, c["data"], preco_publico=9.96, fonte_publica="B3 (exemplo)")
        self.assertEqual(r["valor"]["conferencia"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
