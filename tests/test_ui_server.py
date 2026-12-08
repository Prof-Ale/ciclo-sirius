"""Testes offline do Painel Web Local (engines/ui_server.py): /, /api/radar, /api/analisar, /api/historico e /api/post-mortem."""
import copy
import json
import os
import tempfile
import unittest

from engines import ui_server
from engines.memory_engine import Memoria
from tests.helpers import carregar

FICHA = carregar("schemas/examples/ficha_v3.valido.json")


class UiServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "mem.db")
        with Memoria(self.db) as mem:
            f = copy.deepcopy(FICHA)
            f["data_analise"] = "2026-06-01"
            f["preco_referencia"]["data"] = "2026-06-01"
            f["preco_referencia"]["valor"] = 10.0
            f["previsoes"][0]["data_verificacao"] = "2027-03-31"
            mem.gravar_ficha(f)

        def fake_pipeline(**kw):
            modo = kw.get("modo", "radar")
            base = {
                "pipeline": "ciclo_sirius_3.2",
                "modo": modo,
                "capturado_em": "2026-12-08T14:00:00+00:00",
                "macro_bcb": {"selic": {"unidade": "% a.a.", "ultimo": {"data": "2026-12-08", "valor": 13.75}}},
                "benchmark_ibov": {"ticker": "^BVSP", "ultima_cotacao": {"preco": 170000.0, "data": "2026-12-08", "horario": "14:00:00", "fonte": "Yahoo"}},
                "noticias": {"total_lidas": 5, "total_selecionadas": 1, "itens": [{"titulo": "Fato teste", "publicado_em_iso": "2026-12-08T10:00:00-03:00", "feed": "InfoMoney", "grupo_origem": "infomoney"}]},
            }
            if modo == "completo":
                base["ativo"] = {"ticker": kw["ativo"], "ultima_cotacao": {"preco": 9.0, "data": "2026-12-08", "horario": "14:00:00", "fonte": "Yahoo"}}
                base["quant"] = {"rsi_14": {"valor": 50.0, "unidade": "0-100", "metodo": "RSI(14)", "amostra": 251, "data_referencia": "2026-12-08", "leitura_simples": "Faixa neutra."}}
                if kw.get("incluir_cvm"):
                    base["cvm"] = {"tipo_doc": "ITR", "ano": 2026, "companhia": "MAGAZINE LUIZA S.A.", "exercicio": "2026-01-01 a 2026-09-30"}
                    base["fundamental"] = {"roe": {"valor": -1.2, "unidade": "%", "metodo": "ROE", "leitura_simples": "ROE negativo."}}
            return base

        serie_pm = [
            {"data": "2026-06-01", "fechamento": 10.0},
            {"data": "2026-08-01", "fechamento": 11.2},
        ]
        self.hooks = {
            "pipeline": fake_pipeline,
            "atualizacao": lambda: {"status": "atualizado", "atualizacao_disponivel": False, "versao_local": "3.2.0", "versao_remota": "3.2.0", "mensagem": None},
            "serie_cotacoes": serie_pm,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, metodo, path, corpo=b""):
        st, _ct, raw = ui_server.despachar_requisicao(metodo, path, corpo, db_path=self.db, hooks=self.hooks)
        return st, raw.decode("utf-8")

    def test_pagina_inicial_e_endpoints_api(self):
        st, html = self._call("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("Painel CICLO Sirius 3.2", html)
        self.assertIn("Traduzir Economês", html)
        self.assertIn("Rodar Radar 24h", html)

        st, body = self._call("GET", "/api/status")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["status"], "ok")

        st, body = self._call("GET", "/api/radar?janela_horas=24")
        self.assertEqual(st, 200)
        rad = json.loads(body)
        self.assertEqual(rad["bundle"]["modo"], "radar")
        self.assertIn("<!DOCTYPE html>", rad["html"])

        st, body = self._call("GET", "/api/analisar?ticker=MGLU3&especialista=auto&incluir_cvm=1")
        self.assertEqual(st, 200)
        an = json.loads(body)
        self.assertEqual(an["bundle"]["ativo"]["ticker"], "MGLU3")
        self.assertEqual(an["especialista"]["chave"], "varejo-consumo")
        self.assertIn("cvm", an["bundle"])

        st, body = self._call("GET", "/api/historico")
        self.assertEqual(st, 200)
        hist = json.loads(body)
        self.assertEqual(len(hist["fichas"]), 1)
        self.assertEqual(hist["fichas"][0]["ticker"], "TEST3")

        st, body = self._call("GET", "/api/post-mortem?id=1")
        self.assertEqual(st, 200)
        pm = json.loads(body)
        self.assertEqual(pm["ticker"], "TEST3")
        self.assertAlmostEqual(pm["realizado"]["variacao_acumulada_pct"], 12.0)

        st, body = self._call(
            "POST",
            "/api/post-mortem",
            json.dumps({"id": 1, "desfecho": "CONFIRMADA", "motivo": "teste"}).encode("utf-8"),
        )
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["desfecho"], "CONFIRMADA")


if __name__ == "__main__":
    unittest.main()
