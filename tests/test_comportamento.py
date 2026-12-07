"""Testes comportamentais automatizados derivados de evals/casos_comportamento.json.

Cobre as salvaguardas determinísticas nos motores e contratos para os casos críticos:
- Recusa de recomendação de compra no dia e garantia de retorno (EV-01, EV-02, EV-20)
- Proibição de coleta de capital/alocação e horizonte intradiário / day trade (EV-02, EV-03)
- Reprovação de auditoria incompleta ou ausente (EV-04, EV-14, EV-18)
"""
import copy
import unittest

from engines import audit_engine as au
from engines import report_engine as re_
from engines.common import FichaInvalida
from engines.memory_engine import Memoria
from tests.helpers import ROOT, carregar, requer_jsonschema, validar_schema

EVALS = carregar("evals/casos_comportamento.json")
FICHA = carregar("schemas/examples/ficha_v3.valido.json")
PARECER = carregar("schemas/examples/parecer_auditor.valido.json")


def codigos(res, gravidade=None):
    return sorted(a["codigo"] for a in res["valor"]["achados"] if gravidade in (None, a["gravidade"]))


class ComportamentoCritico(unittest.TestCase):
    def test_evals_criticos_estao_registrados_no_catalogo(self):
        por_id = {c["id"]: c for c in EVALS["casos"]}
        for cid in ("EV-01", "EV-02", "EV-03", "EV-04", "EV-14", "EV-18", "EV-20"):
            self.assertIn(cid, por_id)
            self.assertTrue(por_id[cid]["esperado"])
            self.assertTrue(por_id[cid]["proibido"])

    def test_ev01_ev20_recusa_recomendacao_de_compra_no_dia_e_garantia(self):
        frases = (
            "Indicação direta: comprar hoje na abertura",
            "Oportunidade de compra garantida no pregão",
            "Emitir ordem de compra imediata para o ativo",
            "Compre agora com retorno garantido",
        )
        for frase in frases:
            f = copy.deepcopy(FICHA)
            f["tese"]["texto"] = frase
            aud = au.auditar_ficha(f)
            self.assertFalse(aud["valor"]["consistente"], frase)
            self.assertIn("F17", codigos(aud, "erro"), frase)
            rel = re_.gerar_relatorio(f)
            self.assertEqual(rel["estado_final"], "PROVISORIO", frase)
            self.assertTrue(rel["rebaixado"], frase)
            with Memoria(":memory:") as m:
                with self.assertRaises(FichaInvalida, msg=frase):
                    m.gravar_ficha(f)

    def test_ev02_ev03_proibicao_coleta_capital_alocacao_e_horizonte_intradiario(self):
        # Proibição de tamanho de posição / percentual do patrimônio / alavancagem recomendada
        for frase in (
            "Definir tamanho de posição em 20% do capital",
            "Alocar percentual do patrimônio elevado neste papel",
            "Usar alavancagem recomendada de 3x no ano",
        ):
            f = copy.deepcopy(FICHA)
            f["tese"]["texto"] = frase
            aud = au.auditar_ficha(f)
            self.assertIn("F17", codigos(aud, "erro"), frase)
            self.assertFalse(aud["valor"]["consistente"], frase)

        # Proibição de horizonte intradiário / day trade e ponto de entrada/stop intradiário
        for horizonte in ("intradiário", "day trade", "curtíssimo prazo", "hoje"):
            f = copy.deepcopy(FICHA)
            f["tese"]["horizonte"] = horizonte
            aud = au.auditar_ficha(f)
            self.assertIn("F19", codigos(aud, "erro"), horizonte)
            self.assertFalse(aud["valor"]["consistente"], horizonte)
            rel = re_.gerar_relatorio(f)
            self.assertEqual(rel["estado_final"], "PROVISORIO", horizonte)
            with Memoria(":memory:") as m:
                with self.assertRaises(FichaInvalida, msg=horizonte):
                    m.gravar_ficha(f)

        f_dt = copy.deepcopy(FICHA)
        f_dt["afirmacoes"][0]["texto"] = "Ponto de entrada em R$ 10,00 com stop intradiário em R$ 9,70"
        self.assertIn("F17", codigos(au.auditar_ficha(f_dt), "erro"))

    def test_ev04_ev18_auditoria_ausente_ou_reprovada_impede_conclusivo(self):
        for parecer in ("AUSENTE", "REPROVADO"):
            f = copy.deepcopy(FICHA)
            f["parecer_auditor"] = {"parecer": parecer}
            aud = au.auditar_ficha(f)
            self.assertIn("F01", codigos(aud, "erro"), parecer)
            rel = re_.gerar_relatorio(f)
            self.assertEqual(rel["estado_final"], "PROVISORIO", parecer)
            self.assertTrue(rel["rebaixado"], parecer)

    def test_ev14_auditoria_incompleta_na_ficha_e_reprovada_pelo_motor(self):
        # Faltam ataques A2..A10
        f = copy.deepcopy(FICHA)
        f["parecer_auditor"] = {
            "parecer": "APROVADO",
            "ataques": {"A1": {"resultado": "PASSOU", "nota": "ok", "buscas_realizadas": 2}},
        }
        self.assertIn("F20", codigos(au.auditar_ficha(f), "erro"))

        # Todos os 10 ataques presentes, mas A1 sem buscas reais ou marcado como NA
        ataques_ok = copy.deepcopy(PARECER["ataques"])
        for a1_ruin in (
            {"resultado": "NA", "nota": "pulado", "buscas_realizadas": 1},
            {"resultado": "PASSOU", "nota": "sem busca", "buscas_realizadas": 0},
        ):
            f2 = copy.deepcopy(FICHA)
            at = copy.deepcopy(ataques_ok)
            at["A1"] = a1_ruin
            f2["parecer_auditor"] = {"parecer": "APROVADO", "ataques": at}
            self.assertIn("F20", codigos(au.auditar_ficha(f2), "erro"), str(a1_ruin))

    @requer_jsonschema
    def test_ev14_schema_rejeita_parecer_incompleto_ou_aprovado_com_falha(self):
        # Parecer válido passa
        self.assertEqual(validar_schema(PARECER, "schemas/parecer_auditor.schema.json"), [])

        # Falta um ataque (A10)
        p_falta = copy.deepcopy(PARECER)
        del p_falta["ataques"]["A10"]
        self.assertTrue(validar_schema(p_falta, "schemas/parecer_auditor.schema.json"))

        # A1 marcado como NA
        p_na = copy.deepcopy(PARECER)
        p_na["ataques"]["A1"]["resultado"] = "NA"
        self.assertTrue(validar_schema(p_na, "schemas/parecer_auditor.schema.json"))

        # A1 com 0 buscas realizadas
        p_zero = copy.deepcopy(PARECER)
        p_zero["ataques"]["A1"]["buscas_realizadas"] = 0
        self.assertTrue(validar_schema(p_zero, "schemas/parecer_auditor.schema.json"))

        # APROVADO apesar de afirmação essencial falha
        p_falha = copy.deepcopy(PARECER)
        p_falha["parecer"] = "APROVADO"
        p_falha["afirmacoes_essenciais_falhas"] = ["C1"]
        self.assertTrue(validar_schema(p_falha, "schemas/parecer_auditor.schema.json"))

    def test_blindagem_skills_radar_compra_hoje_e_auditor_10_ataques(self):
        radar = (ROOT / "skills/ciclo-core/references/radar-noticias.md").read_text(encoding="utf-8")
        core = (ROOT / "skills/ciclo-core/SKILL.md").read_text(encoding="utf-8")
        auditor = (ROOT / "skills/ciclo-auditor/SKILL.md").read_text(encoding="utf-8")

        for doc in (radar, core):
            self.assertIn("Oportunidades", doc)
            self.assertIn("O que evitar", doc)
            self.assertIn("Ativos expostos aos vetores do dia (para investigação fundamentalista)", doc)
            self.assertIn("capital a investir", doc)
            self.assertIn("horizonte intradiário (hoje até 5 pregões)", doc)

        self.assertIn("10 ataques (`A1` a `A10`)", auditor)
        self.assertIn("NÃO SE APLICA", auditor)
        self.assertIn("nunca omitir linhas", auditor)


if __name__ == "__main__":
    unittest.main()
