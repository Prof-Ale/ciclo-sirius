"""Testes unitários do motor fundamentalista (engines/fundamental_engine.py) e integração CLI/pipeline."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

from engines import fundamental_engine as fe
from engines.cli import main
from engines.common import DadoInsuficiente
from tests.helpers import requer_jsonschema, validar_schema
from tests.test_conectores import BCB_OK, RSS_FIXTURE_A, yahoo_fixture

CONTAS_BASE = {
    "receita_liquida": 10_000_000_000.0,
    "lucro_bruto": 3_000_000_000.0,
    "ebit": 800_000_000.0,
    "ebitda": 1_200_000_000.0,
    "lucro_liquido": 500_000_000.0,
    "caixa_equivalentes": 1_600_000_000.0,
    "divida_bruta": 4_000_000_000.0,
    "patrimonio_liquido": 5_000_000_000.0,
    "fluxo_caixa_operacional": 900_000_000.0,
}


class FundamentalEngineTests(unittest.TestCase):
    def test_margens_alavancagem_roe_e_pvp_a_mao(self):
        m = fe.margens(1000.0, 300.0, 120.0, 80.0, "2026-09-30")
        self.assertAlmostEqual(m["valor"]["margem_bruta_pct"], 30.0)
        self.assertAlmostEqual(m["valor"]["margem_ebit_pct"], 12.0)
        self.assertAlmostEqual(m["valor"]["margem_liquida_pct"], 8.0)
        self.assertIn("30.0%", m["leitura_simples"])

        al = fe.alavancagem(4000.0, 1600.0, 5000.0, "2026-09-30", ebitda=1200.0)
        self.assertAlmostEqual(al["valor"]["divida_liquida"], 2400.0)
        self.assertAlmostEqual(al["valor"]["divida_liquida_pl"], 0.48)
        self.assertAlmostEqual(al["valor"]["divida_liquida_ebitda"], 2.0)
        self.assertIn("2.00x", al["leitura_simples"])

        r = fe.roe(500.0, 5000.0, "2026-09-30")
        self.assertAlmostEqual(r["valor"], 10.0)
        self.assertIn("10.0%", r["leitura_simples"])

        p = fe.p_vp(9.0, "2026-09-30", patrimonio_liquido=10_000_000.0, numero_acoes=1_000_000.0)
        self.assertAlmostEqual(p["valor"]["vpa"], 10.0)
        self.assertAlmostEqual(p["valor"]["p_vp"], 0.9)
        self.assertIn("desconto", p["leitura_simples"])

    def test_tratamento_denominadores_negativos_ou_zero(self):
        with self.assertRaises(DadoInsuficiente):
            fe.margens(0.0, 10.0, 5.0, 1.0, "2026-09-30")

        al = fe.alavancagem(1000.0, 200.0, -500.0, "2026-09-30", ebitda=0.0)
        self.assertIsNone(al["valor"]["divida_liquida_pl"])
        self.assertIsNone(al["valor"]["divida_liquida_ebitda"])
        self.assertIn("patrimonio_liquido_nao_positivo", al["avisos"])
        self.assertIn("ebitda_nao_positivo", al["avisos"])

        r_neg_pl = fe.roe(-100.0, -200.0, "2026-09-30")
        self.assertIsNone(r_neg_pl["valor"])
        self.assertIn("patrimonio_liquido_nao_positivo", r_neg_pl["avisos"])

        p_neg = fe.p_vp(9.0, "2026-09-30", vpa=-2.0)
        self.assertIsNone(p_neg["valor"]["p_vp"])
        self.assertIn("vpa_nao_positivo", p_neg["avisos"])

    @requer_jsonschema
    def test_envelopes_validam_no_schema_resultado_motor(self):
        res = fe.analisar_fundamentos(CONTAS_BASE, "2026-09-30", cotacao=9.0, vpa=10.0)
        self.assertEqual(set(res.keys()), {"margens", "alavancagem", "roe", "p_vp"})
        proibidas = ("compre", "venda agora", "ordem de compra", "ordem de venda", "retorno garantido")
        for nome, env in res.items():
            self.assertEqual(env["motor"], "fundamental_engine", nome)
            self.assertEqual(validar_schema(env, "schemas/resultado_motor.schema.json"), [], nome)
            txt = env.get("leitura_simples", "").lower()
            self.assertTrue(txt, nome)
            for p in proibidas:
                self.assertNotIn(p, txt, f"{nome}: {p}")

    def test_cli_fundamental_e_pipeline_incluir_cvm_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = os.path.join(tmp, "contas.json")
            with open(arq, "w", encoding="utf-8") as f:
                json.dump({"data_referencia": "2026-09-30", "contas_reais": CONTAS_BASE}, f)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cod = main(["fundamental", "--arquivo", arq, "--cotacao", "9.0", "--vpa", "10.0"])
            self.assertEqual(cod, 0, buf.getvalue())
            out = json.loads(buf.getvalue())
            self.assertAlmostEqual(out["roe"]["valor"], 10.0)
            self.assertAlmostEqual(out["p_vp"]["valor"]["p_vp"], 0.9)

            # Pipeline --incluir-cvm offline
            agora = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
            feeds_arq = os.path.join(tmp, "feeds.json")
            with open(feeds_arq, "w", encoding="utf-8") as f:
                json.dump([{"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"}], f)

            fake_cvm = {
                "tipo_doc": "ITR",
                "ano": 2026,
                "companhia": "MAGAZINE LUIZA S.A.",
                "cnpj": "47.960.950/0001-21",
                "cd_cvm": "22470",
                "data_referencia": "2026-09-30",
                "exercicio": "2026-01-01 a 2026-09-30",
                "origem_primaria": "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_2026.zip",
                "contas_reais": CONTAS_BASE,
                "avisos": [],
                "evidencia": {
                    "id": "S1",
                    "tipo_fonte": "primaria",
                    "origem": "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/ITR/DADOS/itr_cia_aberta_2026.zip",
                    "titulo": "CVM ITR 2026 — MAGAZINE LUIZA S.A.",
                    "publicado_em": "2026-09-30",
                    "capturado_em": agora.isoformat(),
                    "periodo_referencia": "2026-01-01 a 2026-09-30",
                    "unidade": "R$ (reais)",
                    "metodologia": "CVM/Dados Abertos",
                    "revisao": "nenhuma",
                    "grupo_origem": "cvm",
                    "encontrado": True,
                },
            }

            def fake_b3(url):
                if "%5EBVSP" in url:
                    return yahoo_fixture("^BVSP", n_pregoes=260, preco_base=125000.0).encode("utf-8")
                return yahoo_fixture("MGLU3.SA", n_pregoes=260, preco_base=10.0).encode("utf-8")

            buf2 = io.StringIO()
            with mock.patch("engines.connectors.b3_cotacoes.fetch_http", side_effect=fake_b3), \
                 mock.patch("engines.connectors.bcb_sgs.fetch_http", return_value=BCB_OK.encode("utf-8")), \
                 mock.patch("engines.connectors.noticias_feed.fetch_http", return_value=RSS_FIXTURE_A.encode("utf-8")), \
                 mock.patch("engines.connectors.cvm_dados.extrair_empresa_cvm", return_value=fake_cvm), \
                 mock.patch("engines.cli.datetime") as mock_dt:
                mock_dt.now.return_value = agora
                with contextlib.redirect_stdout(buf2):
                    cod2 = main(["pipeline", "--modo", "completo", "--ativo", "MGLU3", "--incluir-cvm",
                                 "--corte", "2026-12-06T15:00:00+00:00", "--feeds", feeds_arq])
            self.assertEqual(cod2, 0, buf2.getvalue())
            bundle = json.loads(buf2.getvalue())
            self.assertIn("cvm", bundle)
            self.assertIn("fundamental", bundle)
            self.assertEqual(bundle["cvm"]["tipo_doc"], "ITR")
            self.assertIn("cvm", bundle["validacao_fontes_geral"]["valor"]["grupos"])


if __name__ == "__main__":
    unittest.main()
