"""Testes do loop de Pós-Mortem (memory_engine.avaliar_post_mortem + CLI) e clareza temporal DFP/ITR."""
import contextlib
import copy
import io
import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from engines import fundamental_engine as fe
from engines.cli import main
from engines.memory_engine import Memoria
from tests.helpers import carregar
from tests.test_conectores import yahoo_fixture

FICHA = carregar("schemas/examples/ficha_v3.valido.json")


class PostMortemTests(unittest.TestCase):
    def _ficha(self, data="2026-06-01", preco=10.0, data_verif="2026-09-30"):
        f = copy.deepcopy(FICHA)
        f["data_analise"] = data
        f["preco_referencia"]["data"] = data
        f["preco_referencia"]["valor"] = preco
        f["previsoes"][0]["data_verificacao"] = data_verif
        return f

    def test_post_mortem_sem_vies_retrospectivo_mesmo_dia_ignorado_e_idempotente(self):
        with Memoria(":memory:", agora=lambda: "2026-12-08T12:00:00+00:00") as mem:
            mem.gravar_ficha(self._ficha("2026-06-01", preco=10.0, data_verif="2027-03-31"))
            # Cotações anteriores (<) e do MESMO DIA (== 2026-06-01 com preço extremo 99.0) devem ser ignoradas!
            serie = [
                {"data": "2026-05-15", "fechamento": 50.0},  # antes da ficha -> ignorada
                {"data": "2026-06-01", "fechamento": 99.0},  # mesmo dia da ficha -> ignorada (sem contaminação intradiária)
                {"data": "2026-07-01", "fechamento": 12.0},
                {"data": "2026-08-01", "fechamento": 10.8},
                {"data": "2026-09-01", "fechamento": 11.5},
            ]
            pm = mem.avaliar_post_mortem(ticker="TEST3", serie_cotacoes=serie)
            self.assertEqual(pm["desfecho"], "EM_ANDAMENTO")
            self.assertFalse(pm["reutilizado"])
            self.assertEqual(pm["realizado"]["pregoes_posteriores"], 3)
            self.assertAlmostEqual(pm["realizado"]["variacao_acumulada_pct"], 15.0)
            self.assertAlmostEqual(pm["realizado"]["maxima_periodo"]["valor"], 12.0)  # não 50.0 nem 99.0!
            self.assertAlmostEqual(pm["realizado"]["drawdown_posterior"]["drawdown_pct"], -10.0)
            self.assertEqual(len(mem.listar_post_mortems("TEST3")), 1)

            # Idempotência: chamada repetida na mesma data_avaliacao retorna registro existente sem duplicar
            pm_rep = mem.avaliar_post_mortem(ticker="TEST3", serie_cotacoes=serie)
            self.assertTrue(pm_rep["reutilizado"])
            self.assertEqual(pm_rep["post_mortem_id"], pm["post_mortem_id"])
            self.assertEqual(len(mem.listar_post_mortems("TEST3")), 1)

            # Mesmo com forcar=True na mesma data_avaliacao, índice UNIQUE(ficha_id, data_avaliacao) impede duplicação
            pm_forc = mem.avaliar_post_mortem(ticker="TEST3", serie_cotacoes=serie, forcar=True)
            self.assertTrue(pm_forc["reutilizado"])
            self.assertEqual(pm_forc["post_mortem_id"], pm["post_mortem_id"])
            self.assertEqual(len(mem.listar_post_mortems("TEST3")), 1)

            # Tabela post_mortems é imutável no SQLite
            with self.assertRaises(sqlite3.IntegrityError):
                mem.con.execute("UPDATE post_mortems SET desfecho='CONFIRMADA'")
            with self.assertRaises(sqlite3.IntegrityError):
                mem.con.execute("DELETE FROM post_mortems")

    def test_post_mortem_ficha_sem_preco_referencia_retorna_insuficiente(self):
        with Memoria(":memory:") as mem:
            f_sem_preco = self._ficha("2026-06-01", preco=10.0, data_verif="2027-03-31")
            f_sem_preco["preco_referencia"]["valor"] = 0
            mem.gravar_ficha(f_sem_preco, exigir_consistencia=False)

            serie = [
                {"data": "2026-07-01", "fechamento": 15.0},
                {"data": "2026-08-01", "fechamento": 18.0},
            ]
            pm = mem.avaliar_post_mortem(ficha_id=1, serie_cotacoes=serie)
            self.assertEqual(pm["estado"], "INSUFICIENTE")
            self.assertEqual(pm["desfecho"], "INSUFICIENTE")
            self.assertIn("sem preço de referência", pm["motivo"].lower())
            self.assertIn("viés retrospectivo", pm["motivo"].lower())
            self.assertIsNone(pm["realizado"])
            self.assertIsNone(pm["post_mortem_id"])
            self.assertEqual(len(mem.listar_post_mortems()), 0)

    def test_post_mortem_idempotencia_concorrente_e_verificar_banco(self):
        import concurrent.futures
        from tools.verificar_banco import verificar_banco

        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "conc.db")
            with Memoria(db) as mem:
                mem.gravar_ficha(self._ficha("2026-06-01", preco=10.0, data_verif="2027-03-31"))

            serie = [
                {"data": "2026-07-01", "fechamento": 11.0},
                {"data": "2026-08-01", "fechamento": 12.0},
            ]

            def _rodar(_i):
                with Memoria(db) as m:
                    return m.avaliar_post_mortem(ficha_id=1, serie_cotacoes=serie, forcar=True)

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                resultados = list(pool.map(_rodar, range(4)))

            ids = {r["post_mortem_id"] for r in resultados}
            self.assertEqual(len(ids), 1)
            with Memoria(db) as mem:
                self.assertEqual(len(mem.listar_post_mortems()), 1)

            # Verificador somente leitura (tools/verificar_banco.py)
            info = verificar_banco(db)
            self.assertTrue(info["ok"])
            self.assertTrue(info["somente_leitura"])
            self.assertEqual(info["integrity_check"], ["ok"])
            self.assertIn("idx_post_mortems_ficha_data", info["indices"])
            self.assertEqual(info["itens_ausentes"], [])
            self.assertEqual(info["contagens"]["fichas"], 1)
            self.assertEqual(info["contagens"]["post_mortems"], 1)
            self.assertEqual(info["fichas_adulteradas"], [])

    def test_verificar_banco_falha_sem_trigger_e_memoria_falha_em_duplicatas_legadas(self):
        from engines.common import FichaInvalida
        from tools import verificar_banco as vb

        with tempfile.TemporaryDirectory() as tmp:
            # 1. Remover gatilho de imutabilidade faz verificar_banco retornar ok=False e código 1
            db1 = os.path.join(tmp, "sem_trigger.db")
            with Memoria(db1) as mem:
                mem.gravar_ficha(self._ficha("2026-06-01", preco=10.0, data_verif="2027-03-31"))
            with contextlib.closing(sqlite3.connect(db1)) as con:
                con.execute("DROP TRIGGER fichas_no_delete")
                con.commit()

            res1 = vb.verificar_banco(db1)
            self.assertFalse(res1["ok"])
            self.assertIn("trigger:fichas_no_delete", res1["itens_ausentes"])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cod = vb.main(["--db", db1])
            self.assertEqual(cod, 1)

            # 2. Banco legado com duplicatas (ficha_id, data_avaliacao) faz Memoria() falhar explicitamente
            db_leg = os.path.join(tmp, "legado_duplicado.db")
            with contextlib.closing(sqlite3.connect(db_leg)) as con:
                con.execute(
                    "CREATE TABLE post_mortems("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, ficha_id INTEGER NOT NULL, ticker TEXT NOT NULL, "
                    "versao_ficha INTEGER NOT NULL, data_ficha TEXT NOT NULL, data_avaliacao TEXT NOT NULL, "
                    "desfecho TEXT NOT NULL, preco_inicial REAL NOT NULL, preco_final REAL NOT NULL, "
                    "variacao_pct REAL NOT NULL, drawdown_pos_pct REAL NOT NULL, resumo_json TEXT NOT NULL, "
                    "registrado_em TEXT NOT NULL)"
                )
                row = (1, "TEST3", 1, "2026-06-01", "2026-08-01", "EM_ANDAMENTO", 10.0, 11.0, 10.0, 0.0, "{}", "2026-08-01T00:00:00Z")
                con.execute(
                    "INSERT INTO post_mortems(ficha_id,ticker,versao_ficha,data_ficha,data_avaliacao,desfecho,"
                    "preco_inicial,preco_final,variacao_pct,drawdown_pos_pct,resumo_json,registrado_em) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", row
                )
                con.execute(
                    "INSERT INTO post_mortems(ficha_id,ticker,versao_ficha,data_ficha,data_avaliacao,desfecho,"
                    "preco_inicial,preco_final,variacao_pct,drawdown_pos_pct,resumo_json,registrado_em) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", row
                )
                con.commit()

            with self.assertRaises(FichaInvalida) as ctx:
                Memoria(db_leg)
            self.assertIn("duplicados", str(ctx.exception).lower())
            self.assertIn("backup", str(ctx.exception).lower())

    def test_post_mortem_desfechos_invalidada_inconclusiva_e_confirmada(self):
        with Memoria(":memory:") as mem:
            mem.gravar_ficha(self._ficha("2026-06-01", preco=10.0, data_verif="2026-09-30"))
            # Queda severa -> INVALIDADA
            serie_queda = [
                {"data": "2026-06-01", "fechamento": 10.0},
                {"data": "2026-07-01", "fechamento": 6.5},
                {"data": "2026-08-01", "fechamento": 6.0},
            ]
            pm_inv = mem.avaliar_post_mortem(ficha_id=1, serie_cotacoes=serie_queda)
            self.assertEqual(pm_inv["desfecho"], "INVALIDADA")

            # Prazo vencido sem queda severa -> INCONCLUSIVA (preço sozinho não valida processo)
            serie_alta = [
                {"data": "2026-06-01", "fechamento": 10.0},
                {"data": "2026-10-05", "fechamento": 12.0},
            ]
            pm_inc = mem.avaliar_post_mortem(ficha_id=1, serie_cotacoes=serie_alta)
            self.assertEqual(pm_inc["desfecho"], "INCONCLUSIVA")

            # Registro explícito CONFIRMADA em data de avaliação distinta (respeitando UNIQUE(ficha_id, data_avaliacao))
            serie_conf = [
                {"data": "2026-06-01", "fechamento": 10.0},
                {"data": "2026-10-10", "fechamento": 12.5},
            ]
            pm_ok = mem.avaliar_post_mortem(
                ficha_id=1, serie_cotacoes=serie_conf, desfecho_forcado="CONFIRMADA", motivo_desfecho="release 3T confirmou"
            )
            self.assertEqual(pm_ok["desfecho"], "CONFIRMADA")

    def test_cli_post_mortem_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "mem.db")
            with Memoria(db) as mem:
                mem.gravar_ficha(self._ficha("2026-06-01", preco=10.0, data_verif="2027-03-31"))
            buf = io.StringIO()
            with mock.patch("engines.connectors.b3_cotacoes.fetch_http",
                            return_value=yahoo_fixture("TEST3.SA", n_pregoes=260, preco_base=10.0).encode("utf-8")):
                with contextlib.redirect_stdout(buf):
                    cod = main(["post-mortem", "--db", db, "--ticker", "TEST3"])
            self.assertEqual(cod, 0, buf.getvalue())
            res = json.loads(buf.getvalue())
            self.assertEqual(res["ticker"], "TEST3")
            self.assertIn(res["desfecho"], {"CONFIRMADA", "INVALIDADA", "EM_ANDAMENTO", "INCONCLUSIVA"})

    def test_clareza_temporal_alavancagem_itr_vs_dfp(self):
        r_itr = fe.alavancagem(5000.0, 2000.0, 10000.0, "2026-09-30", ebitda=2000.0, tipo_doc="ITR", exercicio="2026-01-01 a 2026-09-30")
        self.assertIn("acumulado parcial", r_itr["leitura_simples"].lower())
        self.assertIn("não anualizado", r_itr["leitura_simples"].lower())
        self.assertIn("ebitda_acumulado_parcial_itr", r_itr["avisos"])

        r_dfp = fe.alavancagem(5000.0, 2000.0, 10000.0, "2025-12-31", ebitda=2000.0, tipo_doc="DFP", exercicio="2025-01-01 a 2025-12-31")
        self.assertIn("anual do exercício", r_dfp["leitura_simples"].lower())
        self.assertNotIn("ebitda_acumulado_parcial_itr", r_dfp["avisos"])


if __name__ == "__main__":
    unittest.main()
