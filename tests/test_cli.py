"""IT-03: interface de linha de comando (entrada/saída JSON, erro estruturado, memória em arquivo)."""
import contextlib
import io
import json
import os
import tempfile
import unittest

from engines.cli import main
from tests.helpers import FIX, ROOT

TMP = tempfile.mkdtemp()
SERIE = str(FIX / "serie_ref.json")


def escrever(nome, obj):
    c = os.path.join(TMP, nome)
    with open(c, "w", encoding="utf-8") as f:
        json.dump(obj, f)
    return c


def rodar(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        codigo = main(list(args))
    return codigo, buf.getvalue()


def serie_json():
    with open(SERIE, encoding="utf-8") as f:
        d = json.load(f)
    return escrever("ativo.json", d["ativo"]), escrever("indice.json", d["indice"]), d


class Cli(unittest.TestCase):
    def test_it03_quant_devolve_envelope_json(self):
        a, i, d = serie_json()
        cod, out = rodar("quant", "rsi", "--serie", a)
        self.assertEqual(cod, 0)
        r = json.loads(out)
        self.assertEqual((r["motor"], r["unidade"]), ("quant_engine", "0-100"))
        self.assertAlmostEqual(r["valor"], d["ref"]["rsi14"], places=9)

    def test_it03_beta_com_indice_e_janela(self):
        a, i, d = serie_json()
        cod, out = rodar("quant", "beta", "--serie", a, "--indice", i, "--janela", "252")
        self.assertEqual(cod, 0)
        self.assertAlmostEqual(json.loads(out)["valor"]["beta"], d["ref"]["beta_252"], places=9)
        cod, out = rodar("quant", "beta", "--serie", a)
        self.assertEqual(cod, 2)
        self.assertIn("--indice", json.loads(out)["erro"])

    def test_it03_lookahead_vira_erro_estruturado_com_codigo_2(self):
        a, i, d = serie_json()
        cod, out = rodar("quant", "vol", "--serie", a, "--corte", "2025-06-30")
        self.assertEqual(cod, 2)
        r = json.loads(out)
        self.assertEqual(r["tipo"], "LookaheadErro")
        self.assertIn("data de corte", r["erro"])

    def test_it03_dado_insuficiente_e_arquivo_inexistente(self):
        curta = escrever("curta.json", [["2026-01-02", 10.0], ["2026-01-05", 11.0]])
        cod, out = rodar("quant", "rsi", "--serie", curta)
        self.assertEqual((cod, json.loads(out)["tipo"]), (2, "DadoInsuficiente"))
        cod, out = rodar("quant", "rsi", "--serie", os.path.join(TMP, "nao_existe.json"))
        self.assertEqual(cod, 2)

    def test_it03_csv_com_virgula_decimal_e_ponto_e_virgula(self):
        c = os.path.join(TMP, "s.csv")
        linhas = [f"2026-01-{d:02d};{(10 + d * 0.1):.2f}".replace(".", ",") for d in range(2, 25)]  # 10,20 (vírgula decimal)
        with open(c, "w", encoding="utf-8") as f:
            f.write("data;fechamento\n" + "\n".join(linhas))
        cod, out = rodar("quant", "retorno", "--serie", c)
        self.assertEqual(cod, 0, out)

    def test_it03_auditar_ficha_e_cotacao(self):
        ficha = ROOT / "schemas/examples/ficha_v3.valido.json"
        cod, out = rodar("auditar-ficha", str(ficha))
        self.assertEqual(cod, 0)
        self.assertTrue(json.loads(out)["valor"]["consistente"])
        cot = ROOT / "schemas/examples/cotacao_usuario.valido.json"
        cod, out = rodar("auditar-cotacao", str(cot), "--preco-publico", "1.0", "--fonte-publica", "B3 (teste)")
        self.assertEqual(json.loads(out)["valor"]["conferencia"]["status"], "divergente")

    def test_it03_cenarios_e_fontes(self):
        arq = escrever("cen.json", {"data_referencia": "2026-12-06", "formula": "a*b - c", "estresse": {"a": 5},
                                    "premissas": {"a": {"base": 10, "adverso": 8, "favoravel": 12, "fonte": "x"},
                                                  "b": {"base": 2, "adverso": 1.5, "favoravel": 2.5, "fonte": "x"},
                                                  "c": {"base": 5, "adverso": 6, "favoravel": 4, "fonte": "x"}}})
        cod, out = rodar("cenarios", arq)
        self.assertEqual(cod, 0)
        self.assertAlmostEqual(json.loads(out)["valor"]["cenarios"]["base"]["resultado"], 15.0)
        fs = escrever("fs.json", [{"id": "S1", "tipo_fonte": "primaria", "origem": "CVM", "publicado_em": "2026-12-05",
                                   "capturado_em": "2026-12-06T10:00:00+00:00", "grupo_origem": "cvm"}])
        cod, out = rodar("fontes", fs, "--ref", "2026-12-06")
        self.assertEqual(json.loads(out)["valor"]["autoridade"], 3)
        cod, out = rodar("fontes", escrever("fs2.json", [{"id": "S1", "tipo_fonte": "primaria", "origem": ""}]),
                         "--ref", "2026-12-06", "--estrito")
        self.assertEqual((cod, json.loads(out)["tipo"]), (2, "FonteInvalida"))

    def test_it03_memoria_ciclo_completo_em_arquivo(self):
        db = os.path.join(TMP, "mem.db")
        ficha = str(ROOT / "schemas/examples/ficha_v3.valido.json")
        self.assertEqual(json.loads(rodar("memoria", "--db", db, "gravar", ficha)[1])["versao"], 1)
        self.assertEqual(json.loads(rodar("memoria", "--db", db, "gravar", ficha)[1])["versao"], 2)
        h = json.loads(rodar("memoria", "--db", db, "historico", "TEST3")[1])
        self.assertEqual([x["versao"] for x in h], [1, 2])
        self.assertEqual(json.loads(rodar("memoria", "--db", db, "ultima", "TEST3")[1])["versao"], 2)
        self.assertEqual(json.loads(rodar("memoria", "--db", db, "integridade")[1])["adulteradas"], [])
        cod, _ = rodar("memoria", "--db", db, "resultado", "TEST3", "1", "P1", "confirmada", "release")
        self.assertEqual(cod, 0)

    def test_it03_relatorio_em_markdown_e_arquivo(self):
        ficha = str(ROOT / "schemas/examples/ficha_v3.valido.json")
        cod, out = rodar("relatorio", ficha)
        self.assertEqual(cod, 0)
        self.assertIn("Estado de conclusão: CONCLUSIVO", out)
        saida = os.path.join(TMP, "r.md")
        cod, out = rodar("relatorio", ficha, "--saida", saida)
        self.assertEqual(json.loads(out)["arquivo"], saida)
        with open(saida, encoding="utf-8") as f:
            self.assertTrue(f.read().rstrip().endswith("profissional registrado."))

    def test_it03_uso_incorreto_devolve_64(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(rodar("quant", "inexistente")[0], 64)

    def test_it03_modulo_executavel_com_python_dash_m(self):
        import subprocess, sys
        a, _, _ = serie_json()
        p = subprocess.run([sys.executable, "-m", "engines", "quant", "retorno", "--serie", a],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["motor"], "quant_engine")

    def test_it03_noticias_e_pipeline_completo_e_radar_offline(self):
        from datetime import datetime, timezone
        from unittest import mock
        from tests.test_conectores import BCB_OK, RSS_FIXTURE_A, yahoo_fixture

        agora = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
        feeds_arq = escrever("feeds.json", [
            {"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"}
        ])

        # 1. Subcomando noticias
        saida_nt = os.path.join(TMP, "noticias.json")
        with mock.patch("engines.connectors.noticias_feed.fetch_http", return_value=RSS_FIXTURE_A.encode("utf-8")), \
             mock.patch("engines.connectors.noticias_feed.agora_utc", return_value=agora):
            cod, out = rodar("noticias", "--janela-horas", "24", "--corte", "2026-12-06T15:00:00+00:00",
                             "--feeds", feeds_arq, "--ticker", "MGLU3", "--saida", saida_nt)
        self.assertEqual(cod, 0, out)
        res_nt = json.loads(out)
        self.assertEqual(res_nt["total_selecionadas"], 1)
        self.assertTrue(os.path.exists(saida_nt))

        # 2. Pipeline completo (ativo MGLU3 + ^BVSP + quant + BCB + noticias + source_validator)
        def fake_b3(url):
            if "%5EBVSP" in url:
                return yahoo_fixture("^BVSP", n_pregoes=260, preco_base=125000.0).encode("utf-8")
            return yahoo_fixture("MGLU3.SA", n_pregoes=260, preco_base=10.0).encode("utf-8")

        saida_comp = os.path.join(TMP, "bundle_mglu3.json")
        with mock.patch("engines.connectors.b3_cotacoes.fetch_http", side_effect=fake_b3), \
             mock.patch("engines.connectors.bcb_sgs.fetch_http", return_value=BCB_OK.encode("utf-8")), \
             mock.patch("engines.connectors.noticias_feed.fetch_http", return_value=RSS_FIXTURE_A.encode("utf-8")), \
             mock.patch("engines.cli.datetime") as mock_dt:
            mock_dt.now.return_value = agora
            cod, out = rodar("pipeline", "--modo", "completo", "--ativo", "MGLU3", "--pregoes", "252",
                             "--janela-horas", "24", "--corte", "2026-12-06T15:00:00+00:00",
                             "--feeds", feeds_arq, "--saida", saida_comp)
        self.assertEqual(cod, 0, out)
        b_comp = json.loads(out)
        self.assertEqual(b_comp["modo"], "completo")
        self.assertEqual(b_comp["ativo"]["ticker"], "MGLU3")
        for metrica in ("retorno", "volatilidade_anualizada", "drawdown_maximo", "beta",
                        "sma_21", "sma_50", "sma_200", "rsi_14", "macd"):
            self.assertIn(metrica, b_comp["quant"])
            self.assertEqual(b_comp["quant"][metrica]["motor"], "quant_engine")
        self.assertIn("selic", b_comp["macro_bcb"])
        self.assertEqual(b_comp["noticias"]["total_selecionadas"], 1)
        self.assertTrue(os.path.exists(saida_comp))

        # 3. Pipeline radar
        saida_rad = os.path.join(TMP, "bundle_radar.json")
        with mock.patch("engines.connectors.b3_cotacoes.fetch_http", side_effect=fake_b3), \
             mock.patch("engines.connectors.bcb_sgs.fetch_http", return_value=BCB_OK.encode("utf-8")), \
             mock.patch("engines.connectors.noticias_feed.fetch_http", return_value=RSS_FIXTURE_A.encode("utf-8")), \
             mock.patch("engines.cli.datetime") as mock_dt:
            mock_dt.now.return_value = agora
            cod, out = rodar("pipeline", "--modo", "radar", "--janela-horas", "24",
                             "--corte", "2026-12-06T15:00:00+00:00", "--feeds", feeds_arq, "--saida", saida_rad)
        self.assertEqual(cod, 0, out)
        b_rad = json.loads(out)
        self.assertEqual(b_rad["modo"], "radar")
        self.assertEqual(b_rad["benchmark_ibov"]["ticker"], "^BVSP")
        self.assertEqual(b_rad["noticias"]["total_selecionadas"], 2)
        self.assertTrue(os.path.exists(saida_rad))

        # 4. Pipeline completo sem --ativo devolve erro estruturado código 2
        cod, out = rodar("pipeline", "--modo", "completo")
        self.assertEqual(cod, 2)
        self.assertIn("--ativo", json.loads(out)["erro"])


if __name__ == "__main__":
    unittest.main()
