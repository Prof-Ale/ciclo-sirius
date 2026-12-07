"""UT-06 (memory_engine): gravar, versionar, recuperar; histórico preservado; aprendizado só como proposta."""
import copy
import os
import sqlite3
import tempfile
import unittest

from engines.common import FichaInvalida
from engines.memory_engine import Memoria
from tests.helpers import carregar

FICHA = carregar("schemas/examples/ficha_v3.valido.json")


def com_data(data, **k):
    f = copy.deepcopy(FICHA); f["data_analise"] = data
    f["preco_referencia"]["data"] = data
    f["previsoes"][0]["data_verificacao"] = "2027-03-31"
    f.update(k)
    return f


class Memoria_(unittest.TestCase):
    def setUp(self):
        self.m = Memoria(":memory:", agora=lambda: "2026-12-06T12:00:00+00:00")

    def tearDown(self):
        self.m.fechar()

    def test_ut06_grava_versiona_e_recupera(self):
        self.assertEqual(self.m.gravar_ficha(com_data("2026-12-06")), {"ticker": "TEST3", "versao": 1})
        self.assertEqual(self.m.gravar_ficha(com_data("2026-12-07")), {"ticker": "TEST3", "versao": 2})
        u = self.m.ultima("TEST3")
        self.assertEqual((u["versao"], u["data_analise"]), (2, "2026-12-07"))
        self.assertEqual(self.m.versao("TEST3", 1)["data_analise"], "2026-12-06")
        self.assertEqual(u["ficha"]["ativo"]["ticker"], "TEST3")

    def test_ut06_historico_preservado(self):
        for d in ("2026-12-06", "2026-12-07", "2026-12-08"):
            self.m.gravar_ficha(com_data(d))
        h = self.m.historico("TEST3")
        self.assertEqual([x["versao"] for x in h], [1, 2, 3])
        self.assertEqual([x["data_analise"] for x in h], ["2026-12-06", "2026-12-07", "2026-12-08"])

    def test_ut06_fichas_sao_imutaveis_no_banco(self):
        self.m.gravar_ficha(com_data("2026-12-06"))
        with self.assertRaises(sqlite3.IntegrityError):
            self.m.con.execute("UPDATE fichas SET estado='INSUFICIENTE'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.m.con.execute("DELETE FROM fichas")
        self.assertEqual(len(self.m.historico("TEST3")), 1)

    def test_ut06_tickers_independentes(self):
        self.m.gravar_ficha(com_data("2026-12-06"))
        outra = com_data("2026-12-06"); outra["ativo"] = {"nome": "OUTRA (fictícia)", "ticker": "TEST4", "tipo": "acao"}
        self.assertEqual(self.m.gravar_ficha(outra)["versao"], 1)
        self.assertIsNone(self.m.ultima("NAOEXIS3"))

    def test_ut06_ficha_inconsistente_nao_e_gravada(self):
        f = com_data("2026-12-06"); f["lacunas"] = ["falta balanço"]
        with self.assertRaises(FichaInvalida):
            self.m.gravar_ficha(f)
        self.assertEqual(self.m.historico("TEST3"), [])
        self.m.gravar_ficha(f, exigir_consistencia=False)  # opt-out explícito, para ficha PROVISÓRIA/legada
        self.assertEqual(len(self.m.historico("TEST3")), 1)

    def test_ut06_recusa_credenciais_na_ficha(self):
        for campo in ("senha", "token", "api_key", "cpf"):
            f = com_data("2026-12-06"); f["tese"][campo] = "x"
            with self.assertRaises(FichaInvalida, msg=campo):
                self.m.gravar_ficha(f)

    def test_ut06_integridade_detecta_adulteracao_fora_do_motor(self):
        d = tempfile.mkdtemp(); caminho = os.path.join(d, "m.db")
        with Memoria(caminho) as m:
            m.gravar_ficha(com_data("2026-12-06")); self.assertEqual(m.integridade(), [])
            m.con.execute("DROP TRIGGER fichas_no_update")  # alguém desativa a proteção e altera o JSON
            m.con.execute("UPDATE fichas SET json=replace(json,'TEST3','XXXX3')"); m.con.commit()
            self.assertEqual(m.integridade(), ["TEST3 v1"])

    def test_ut06_persiste_entre_sessoes(self):
        d = tempfile.mkdtemp(); caminho = os.path.join(d, "m.db")
        with Memoria(caminho) as a:
            a.gravar_ficha(com_data("2026-12-06"))
        with Memoria(caminho) as b:
            self.assertEqual(b.ultima("TEST3")["versao"], 1)
            self.assertEqual(b.gravar_ficha(com_data("2026-12-07"))["versao"], 2)

    def test_ut06_calibracao_so_com_previsoes_verificadas(self):
        self.m.gravar_ficha(com_data("2026-12-06"))
        self.assertEqual(self.m.calibracao("2026-12-06")["valor"], {})
        self.m.registrar_resultado("TEST3", 1, "P1", "confirmada", "release 1T27")
        cal = self.m.calibracao("2027-04-01")
        self.assertEqual(cal["valor"]["media"]["n"], 1)
        self.assertEqual(cal["valor"]["media"]["taxa_confirmacao"], 1.0)
        self.assertIn("sem_meta_antes_de_30_previsoes:media", cal["avisos"])

    def test_ut06_ultimo_resultado_da_previsao_vale_sem_apagar_o_anterior(self):
        self.m.gravar_ficha(com_data("2026-12-06"))
        self.m.registrar_resultado("TEST3", 1, "P1", "parcial", "release preliminar")
        self.m.registrar_resultado("TEST3", 1, "P1", "refutada", "release final")
        cal = self.m.calibracao("2027-04-01")["valor"]["media"]
        self.assertEqual((cal["n"], cal["refutadas"], cal["parciais"]), (1, 1, 0))
        self.assertEqual(self.m.con.execute("SELECT COUNT(*) FROM resultados_previsao").fetchone()[0], 2)

    def test_ut06_resultado_exige_fonte_e_previsao_existente(self):
        self.m.gravar_ficha(com_data("2026-12-06"))
        with self.assertRaises(FichaInvalida):
            self.m.registrar_resultado("TEST3", 1, "P1", "confirmada", "  ")
        with self.assertRaises(FichaInvalida):
            self.m.registrar_resultado("TEST3", 1, "P9", "confirmada", "x")
        with self.assertRaises(FichaInvalida):
            self.m.registrar_resultado("TEST3", 1, "P1", "talvez", "x")

    def test_ut06_aprendizado_so_gera_proposta_nunca_aplica(self):
        pid = self.m.propor_ajuste("subir exigência de independência de 2 para 3", "3 erros em essenciais com 1 grupo")
        self.assertEqual(self.m.propostas()[0]["status"], "pendente")
        with self.assertRaises(FichaInvalida):
            self.m.decidir(pid, True, "  ")  # decisão exige quem decidiu
        self.m.decidir(pid, True, "Thiago")
        self.assertEqual(self.m.propostas()[0]["status"], "aprovada")
        self.assertFalse(hasattr(self.m, "aplicar"))  # o motor não tem como aplicar regra sozinho


if __name__ == "__main__":
    unittest.main()
