"""Testes do relatório visual HTML autocontido, CLI --html, COMECE_AQUI.md e preservação do atualizador."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from engines import quant_engine, report_engine
from engines.cli import main
from tests.helpers import ROOT, carregar
from tests.test_conectores import BCB_OK, RSS_FIXTURE_A, yahoo_fixture

FICHA = carregar("schemas/examples/ficha_v3.valido.json")
PARECER = carregar("schemas/examples/parecer_auditor.valido.json")


class RelatorioHtml(unittest.TestCase):
    def test_renderizar_html_de_ficha_com_parecer_e_autocontido(self):
        doc = report_engine.renderizar_html({"ficha": FICHA, "parecer": PARECER, "estado_final": "CONCLUSIVO"})
        self.assertIn("<!DOCTYPE html>", doc)
        self.assertNotIn("<script src=", doc)
        self.assertNotIn("<link rel=\"stylesheet\" href=", doc)
        self.assertIn("Estado: CONCLUSIVO", doc)
        self.assertIn("Traduzir Economês (Modo Simples / Modo Técnico)", doc)
        self.assertIn("Copiar resumo para o Gemini", doc)
        self.assertIn("navigator.clipboard.writeText", doc)
        self.assertIn("Dicionário Rápido do Relatório", doc)
        for i in range(1, 11):
            self.assertIn(f"<strong>A{i}</strong>", doc)

    def test_renderizar_html_de_pipeline_exibe_leitura_simples(self):
        serie = [(f"2026-01-{d:02d}", 10.0 + d * 0.2) for d in range(2, 28)]
        bundle = {
            "pipeline": "ciclo_sirius_3.1",
            "modo": "completo",
            "capturado_em": "2026-12-07T14:00:00+00:00",
            "ativo": {
                "ticker": "MGLU3",
                "ultima_cotacao": {"preco": 9.09, "data": "2026-12-07", "horario": "13:18:01", "fonte": "Yahoo Finance"},
            },
            "quant": {
                "volatilidade_anualizada": quant_engine.volatilidade_anualizada(serie),
                "rsi_14": quant_engine.rsi(serie, 14),
            },
            "macro_bcb": {"selic": {"unidade": "% a.a.", "ultimo": {"data": "2026-12-07", "valor": 13.75}}},
            "noticias": {"itens": []},
        }
        doc = report_engine.renderizar_html(bundle)
        self.assertIn("MGLU3", doc)
        self.assertIn("R$ 9.09", doc)
        self.assertIn("Em português simples:", doc)
        self.assertIn("Volatilidade anualizada de", doc)
        self.assertIn("RSI(14) em", doc)

    def test_renderizar_html_formata_compostos_em_portugues_sem_json_bruto(self):
        bundle = {
            "pipeline": "ciclo_sirius_3.2.1",
            "modo": "completo",
            "capturado_em": "2026-12-08T14:00:00+00:00",
            "ativo": {
                "ticker": "MGLU3",
                "ultima_cotacao": {"preco": 9.09, "data": "2026-12-08", "horario": "13:18:01", "fonte": "Yahoo Finance"},
            },
            "quant": {
                "drawdown_maximo": {"valor": {"drawdown_pct": -64.72, "pico": "2026-02-11", "vale": "2026-08-20"}, "unidade": "%", "metodo": "drawdown", "amostra": 251, "data_referencia": "2026-12-08", "leitura_simples": "Queda máxima."},
                "macd": {"valor": {"macd": 0.52, "sinal": 0.59, "histograma": -0.07}, "unidade": "preço", "metodo": "MACD", "amostra": 252, "data_referencia": "2026-12-08", "leitura_simples": "Pressão recente."},
                "beta": {"valor": {"beta": 2.82, "r2": 0.51, "alfa_diario": 0.0008}, "unidade": "adimensional", "metodo": "beta", "amostra": 251, "data_referencia": "2026-12-08", "leitura_simples": "Amplifica o índice."},
                "sma_21": {"valor": 8.74, "unidade": "preço", "metodo": "SMA 21", "amostra": 21, "data_referencia": "2026-12-08", "leitura_simples": "Acima da média."},
                "rsi_14": {"valor": 49.8, "unidade": "0-100", "metodo": "RSI 14", "amostra": 251, "data_referencia": "2026-12-08", "leitura_simples": "Faixa neutra."},
            },
            "fundamental": {
                "margens": {"valor": {"margem_bruta_pct": 30.97, "margem_ebit_pct": 3.87, "margem_liquida_pct": -0.51}, "unidade": "%", "metodo": "margens", "amostra": 1, "data_referencia": "2026-09-30", "leitura_simples": "Margens CVM."},
                "alavancagem": {"valor": {"divida_bruta": 5_160_000_000.0, "caixa_equivalentes": 2_050_000_000.0, "divida_liquida": 3_110_000_000.0, "divida_liquida_ebitda": 1.52, "divida_liquida_pl": 0.2786}, "unidade": "misto", "metodo": "alavancagem", "amostra": 1, "data_referencia": "2026-09-30", "leitura_simples": "Dívida líquida."},
                "roe": {"valor": -1.24, "unidade": "%", "metodo": "ROE", "amostra": 1, "data_referencia": "2026-09-30", "leitura_simples": "ROE negativo."},
            },
            "macro_bcb": {},
            "noticias": {"itens": []},
        }
        doc = report_engine.renderizar_html(bundle)
        for proibido in ('"drawdown_pct":', '"divida_bruta":', '"alfa_diario":', "JSON.stringify"):
            self.assertNotIn(proibido, doc)
        for esperado in (
            "-64,72%", "Pico: 2026-02-11 · Vale: 2026-08-20",
            "0,52", "Sinal: 0,59 · Hist.: -0,07",
            "2,82", "R²: 0,51 · Alfa diário: +0,08%",
            "Bruta: 30,97% · EBIT: 3,87% · Líquida: -0,51%",
            "Dív. Bruta: R$ 5,16 bi", "Caixa: R$ 2,05 bi", "Dív. Líquida: R$ 3,11 bi",
            "Dív. Líq./EBITDA: 1,52x", "Dív. Líq./PL: 27,86%",
            "RSI (14)", "Média Móvel 21d (SMA)", "Margens Operacionais (CVM)",
            "Endividamento e Liquidez (CVM)", "Retorno sobre Património — ROE (CVM)",
            "min-width: 0; overflow: hidden; box-sizing: border-box;",
            "white-space: nowrap;",
        ):
            self.assertIn(esperado, doc)

    def test_cli_flag_html_em_relatorio_e_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            ficha_path = str(ROOT / "schemas/examples/ficha_v3.valido.json")
            parecer_path = str(ROOT / "schemas/examples/parecer_auditor.valido.json")
            html_rel = os.path.join(tmp, "relatorio.html")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                cod = main(["relatorio", ficha_path, "--parecer", parecer_path, "--html", html_rel])
            self.assertEqual(cod, 0, buf.getvalue())
            self.assertEqual(json.loads(buf.getvalue())["html"], html_rel)
            with open(html_rel, encoding="utf-8") as f:
                conteudo = f.read()
            self.assertIn("Estado: CONCLUSIVO", conteudo)
            self.assertIn("<strong>A10</strong>", conteudo)

            # Pipeline com --html offline
            agora = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
            feeds_arq = os.path.join(tmp, "feeds.json")
            with open(feeds_arq, "w", encoding="utf-8") as f:
                json.dump([{"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"}], f)
            html_pipe = os.path.join(tmp, "pipeline.html")

            def fake_b3(url):
                if "%5EBVSP" in url:
                    return yahoo_fixture("^BVSP", n_pregoes=260, preco_base=125000.0).encode("utf-8")
                return yahoo_fixture("MGLU3.SA", n_pregoes=260, preco_base=10.0).encode("utf-8")

            buf2 = io.StringIO()
            with mock.patch("engines.connectors.b3_cotacoes.fetch_http", side_effect=fake_b3), \
                 mock.patch("engines.connectors.bcb_sgs.fetch_http", return_value=BCB_OK.encode("utf-8")), \
                 mock.patch("engines.connectors.noticias_feed.fetch_http", return_value=RSS_FIXTURE_A.encode("utf-8")), \
                 mock.patch("engines.cli.datetime") as mock_dt:
                mock_dt.now.return_value = agora
                with contextlib.redirect_stdout(buf2):
                    cod2 = main(["pipeline", "--modo", "completo", "--ativo", "MGLU3", "--pregoes", "252",
                                 "--corte", "2026-12-06T15:00:00+00:00", "--feeds", feeds_arq, "--html", html_pipe])
            self.assertEqual(cod2, 0, buf2.getvalue())
            self.assertEqual(json.loads(buf2.getvalue())["html"], html_pipe)
            with open(html_pipe, encoding="utf-8") as f:
                conteudo_p = f.read()
            self.assertIn("MGLU3", conteudo_p)
            self.assertIn("Traduzir Economês (Modo Simples / Modo Técnico)", conteudo_p)


class AtualizadorEGuia(unittest.TestCase):
    def test_comece_aqui_e_config_atualizacao_existem_e_sao_validos(self):
        guia = (ROOT / "COMECE_AQUI.md").read_text(encoding="utf-8")
        for trecho in ("Passo 1", "Passo 2", "Passo 3", "Passo 4", "CONCLUSIVO", "PROVISÓRIO", "INSUFICIENTE", "ATUALIZAR.bat"):
            self.assertIn(trecho, guia)
        cfg = json.loads((ROOT / "config_atualizacao.json").read_text(encoding="utf-8"))
        self.assertIn("url_zip", cfg)
        self.assertEqual(set(cfg["pastas_atualizadas"]), {"skills", "engines", "schemas", "tools", "evals", "docs"})
        self.assertTrue((ROOT / "ATUALIZAR.bat").exists())
        self.assertTrue((ROOT / "atualizar.ps1").exists())

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell"), "Teste específico de PowerShell no Windows")
    def test_atualizar_ps1_substitui_pastas_e_preserva_db_memoria_e_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "instalacao"
            destino.mkdir()
            # Estado anterior do usuário
            (destino / "engines").mkdir()
            (destino / "engines" / "versao.txt").write_text("antiga", encoding="utf-8")
            (destino / "ciclo_memoria.db").write_bytes(b"SQLITE_DADOS_USUARIO")
            (destino / "memoria").mkdir()
            (destino / "memoria" / "minha_ficha.json").write_text('{"ticker": "PETR4"}', encoding="utf-8")
            (destino / "config_atualizacao.json").write_text('{"url_zip": "https://exemplo/meu.zip"}', encoding="utf-8")

            # ZIP simulando download do GitHub (com subpasta raiz ciclo-main/ + versao.json + python válido)
            zip_path = Path(tmp) / "release.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("ciclo-main/versao.json", '{"versao": "3.2.1"}')
                zf.writestr("ciclo-main/engines/versao.txt", "nova-3.2.1")
                zf.writestr("ciclo-main/engines/ok.py", "X = 1\n")
                zf.writestr("ciclo-main/skills/skill_nova.md", "ok")
                zf.writestr("ciclo-main/docs/doc_novo.md", "ok")

            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_path), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            # Pastas do sistema atualizadas
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-3.2.1")
            self.assertEqual((destino / "skills" / "skill_nova.md").read_text(encoding="utf-8"), "ok")
            # Dados locais do usuário preservados intactos
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"SQLITE_DADOS_USUARIO")
            self.assertEqual((destino / "memoria" / "minha_ficha.json").read_text(encoding="utf-8"), '{"ticker": "PETR4"}')
            self.assertIn("https://exemplo/meu.zip", (destino / "config_atualizacao.json").read_text(encoding="utf-8"))

            # Rollback 1: ZIP com erro de sintaxe Python reprova no smoke test antes de tocar na instalação
            zip_ruim = Path(tmp) / "quebrado.zip"
            with zipfile.ZipFile(zip_ruim, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("ciclo-main/versao.json", '{"versao": "9.0.0"}')
                zf.writestr("ciclo-main/engines/quebrado.py", "def sintaxe_invalida(:\n")
                zf.writestr("ciclo-main/engines/versao.txt", "corrompida")
            p_smoke = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_ruim), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_smoke.returncode, 0)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-3.2.1")
            self.assertFalse((destino / "_staging_update").exists())

            # Rollback 2: falha simulada durante a promoção restaura _backup_update automaticamente
            p_rb = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_path), "-PastaDestino", str(destino), "-SimularFalhaPromocao"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_rb.returncode, 0)
            self.assertIn("ROLLBACK", p_rb.stdout)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-3.2.1")
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"SQLITE_DADOS_USUARIO")
            self.assertFalse((destino / "_backup_update").exists())

    def test_aviso_automatico_de_atualizacao_e_banner_html(self):
        from engines.connectors import atualizacao
        from engines.connectors.base import ConectorErro

        # 1. Nova versão disponível no GitHub -> avisa e aparece no HTML
        versao_atual = json.loads((ROOT / "versao.json").read_text(encoding="utf-8"))["versao"]
        remoto_novo = json.dumps({"versao": "9.9.0", "notas": "Novos indicadores de FIIs"}).encode("utf-8")
        r_novo = atualizacao.verificar_atualizacao(raiz=ROOT, fetch=lambda _u: remoto_novo)
        self.assertTrue(r_novo["atualizacao_disponivel"])
        self.assertEqual(r_novo["status"], "atualizacao_disponivel")
        self.assertIn("ATUALIZAR.bat", r_novo["mensagem"])

        html_doc = report_engine.renderizar_html({"ficha": FICHA, "parecer": PARECER, "atualizacao": r_novo})
        self.assertIn("update-banner", html_doc)
        self.assertIn("v9.9.0", html_doc)
        self.assertIn("ATUALIZAR.bat", html_doc)

        # 2. Mesma versão -> atualizado, sem banner
        remoto_igual = json.dumps({"versao": versao_atual}).encode("utf-8")
        r_igual = atualizacao.verificar_atualizacao(raiz=ROOT, fetch=lambda _u: remoto_igual)
        self.assertFalse(r_igual["atualizacao_disponivel"])
        self.assertEqual(r_igual["status"], "atualizado")

        # 3. Sem internet -> degradação graciosa sem erro
        def cai(_u):
            raise ConectorErro("sem rede")
        r_off = atualizacao.verificar_atualizacao(raiz=ROOT, fetch=cai)
        self.assertFalse(r_off["atualizacao_disponivel"])
        self.assertEqual(r_off["status"], "indisponivel")

        # 4. Subcomando CLI checar-atualizacao
        buf = io.StringIO()
        with mock.patch("engines.connectors.atualizacao.fetch_http", return_value=remoto_novo):
            with contextlib.redirect_stdout(buf):
                cod = main(["checar-atualizacao"])
        self.assertEqual(cod, 0)
        self.assertTrue(json.loads(buf.getvalue())["atualizacao_disponivel"])


if __name__ == "__main__":
    unittest.main()
