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
        import hashlib

        def _criar_zip_com_manifesto(
            zip_path: Path,
            versao: str,
            arquivos: dict[str, bytes],
            corromper_hash: str | None = None,
            extras_nao_declarados: dict[str, bytes] | None = None,
            total_forcado: int | None = None,
        ):
            man_arqs = {}
            for rel, raw in arquivos.items():
                h = hashlib.sha256(raw).hexdigest()
                if corromper_hash == rel:
                    h = "0" * 64
                man_arqs[rel] = {"sha256": h, "tamanho_bytes": len(raw)}
            man = {
                "versao": versao,
                "total_arquivos": len(man_arqs) if total_forcado is None else total_forcado,
                "arquivos": man_arqs,
            }
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for rel, raw in arquivos.items():
                    zf.writestr(f"ciclo-main/{rel}", raw)
                for rel, raw in (extras_nao_declarados or {}).items():
                    zf.writestr(f"ciclo-main/{rel}", raw)
                zf.writestr("ciclo-main/manifesto_release.json", json.dumps(man, ensure_ascii=False))

        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "instalacao"
            destino.mkdir()
            (destino / "engines").mkdir()
            (destino / "engines" / "versao.txt").write_text("antiga", encoding="utf-8")
            (destino / "engines" / "obsoleto.txt").write_text("remover", encoding="utf-8")
            (destino / "ciclo_memoria.db").write_bytes(b"SQLITE_DADOS_USUARIO")
            (destino / "memoria").mkdir()
            (destino / "memoria" / "minha_ficha.json").write_text('{"ticker": "PETR4"}', encoding="utf-8")
            (destino / "config_atualizacao.json").write_text('{"url_zip": "https://site-nao-autorizado.exemplo/meu.zip"}', encoding="utf-8")

            # 0. URL fora da allowlist HTTPS (github.com/Prof-Ale/ciclo-sirius/) é bloqueada
            p_url = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_url.returncode, 0)
            self.assertIn("allowlist", (p_url.stdout + p_url.stderr).lower())

            # 1. Falha de hash SHA-256 ou arquivo extra não declarado bloqueia antes de tocar na instalação
            zip_hash_ruim = Path(tmp) / "hash_invalido.zip"
            _criar_zip_com_manifesto(
                zip_hash_ruim, "3.2.2",
                {
                    "versao.json": b'{"versao": "3.2.2"}',
                    "engines/versao.txt": b"adulterada",
                    "engines/ok.py": b"X = 1\n",
                    "tools/check_specs.py": b"print('OK')\n",
                },
                corromper_hash="engines/versao.txt",
            )
            p_hash = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_hash_ruim), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_hash.returncode, 0)
            self.assertIn("SHA-256", p_hash.stdout + p_hash.stderr)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "antiga")

            zip_extra = Path(tmp) / "com_extra.zip"
            _criar_zip_com_manifesto(
                zip_extra, "3.2.2",
                {
                    "versao.json": b'{"versao": "3.2.2"}',
                    "engines/ok.py": b"X = 1\n",
                    "tools/check_specs.py": b"print('OK')\n",
                },
                extras_nao_declarados={"engines/intruso.py": b"X = 999\n"},
            )
            p_extra = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_extra), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_extra.returncode, 0)
            self.assertIn("extra", (p_extra.stdout + p_extra.stderr).lower())

            # 2. Atualização válida com manifesto SHA-256 + check_specs.py promove (inclusive ATUALIZAR.bat), remove obsoleto e preserva dados locais
            zip_path = Path(tmp) / "release.zip"
            _criar_zip_com_manifesto(
                zip_path, "3.2.2",
                {
                    "versao.json": b'{"versao": "3.2.2"}',
                    "ATUALIZAR.bat": b"@echo off\r\ntitle Atualizador CICLO Sirius 3.2.2\r\n",
                    "engines/versao.txt": b"nova-3.2.2",
                    "engines/ok.py": b"X = 1\n",
                    "skills/skill_nova.md": b"ok",
                    "docs/doc_novo.md": b"ok",
                    "tools/check_specs.py": b"print('OK')\n",
                },
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_path), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-3.2.2")
            self.assertIn("3.2.2", (destino / "ATUALIZAR.bat").read_text(encoding="utf-8"))
            self.assertFalse((destino / "engines" / "obsoleto.txt").exists())
            self.assertEqual((destino / "skills" / "skill_nova.md").read_text(encoding="utf-8"), "ok")
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"SQLITE_DADOS_USUARIO")
            self.assertEqual((destino / "memoria" / "minha_ficha.json").read_text(encoding="utf-8"), '{"ticker": "PETR4"}')
            self.assertFalse((destino / "journal_transacao.json").exists())
            self.assertFalse((destino / "_backup_update_3.2.2").exists())

            # 3. Rollback 1: check_specs.py pós-promoção falhando aciona rollback e restaura versão anterior
            zip_check_fail = Path(tmp) / "check_fail.zip"
            _criar_zip_com_manifesto(
                zip_check_fail, "3.2.3",
                {
                    "versao.json": b'{"versao": "3.2.3"}',
                    "engines/versao.txt": b"quebrada-pos-promocao",
                    "engines/ok.py": b"X = 1\n",
                    "tools/check_specs.py": b"raise SystemExit(1)\n",
                },
            )
            p_cf = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_check_fail), "-PastaDestino", str(destino)],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_cf.returncode, 0)
            self.assertIn("ROLLBACK", p_cf.stdout)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-3.2.2")

            # 4. Rollback 2: falha simulada durante a promoção restaura _backup_update_3.2.2 item a item
            p_rb = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "atualizar.ps1"),
                 "-OrigemZip", str(zip_path), "-PastaDestino", str(destino), "-SimularFalhaPromocao"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_rb.returncode, 0)
            self.assertIn("ROLLBACK", p_rb.stdout)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-3.2.2")
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"SQLITE_DADOS_USUARIO")
            self.assertFalse((destino / "_backup_update_3.2.2").exists())

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell"), "Teste específico de PowerShell no Windows")
    def test_instalar_ps1_transacional_e_rollback_em_falha_de_copia(self):
        import hashlib

        def _gravar_manifesto(pasta: Path, versao: str = "3.2.2"):
            arqs = {}
            for p in sorted(pasta.rglob("*")):
                if p.is_file() and p.name != "manifesto_release.json":
                    rel = p.relative_to(pasta).as_posix()
                    raw = p.read_bytes()
                    arqs[rel] = {"sha256": hashlib.sha256(raw).hexdigest(), "tamanho_bytes": len(raw)}
            man = {"versao": versao, "total_arquivos": len(arqs), "arquivos": arqs}
            (pasta / "manifesto_release.json").write_text(json.dumps(man, ensure_ascii=False), encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            origem = Path(tmp) / "pacote_novo"
            destino = Path(tmp) / "ciclo_existente"
            (origem / "engines").mkdir(parents=True)
            (origem / "tools").mkdir(parents=True)
            (origem / "engines" / "versao.txt").write_text("nova-instalacao", encoding="utf-8")
            (origem / "engines" / "ok.py").write_text("A = 2\n", encoding="utf-8")
            (origem / "tools" / "check_specs.py").write_text("print('OK')\n", encoding="utf-8")
            (origem / "versao.json").write_text('{"versao": "3.2.2"}', encoding="utf-8")

            (destino / "engines").mkdir(parents=True)
            (destino / "engines" / "versao.txt").write_text("instalacao-previa", encoding="utf-8")
            (destino / "ciclo_memoria.db").write_bytes(b"DB_PREVIA_INTACTA")

            # 1. Sem manifesto_release.json, instalar.ps1 DEVE falhar antes de tocar no destino
            p_sem_man = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "instalar.ps1"),
                 "-OrigemPasta", str(origem), "-PastaDestino", str(destino),
                 "-NaoInterativo", "-PularPip", "-PularConectores"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_sem_man.returncode, 0)
            self.assertIn("manifesto_release.json", p_sem_man.stdout + p_sem_man.stderr)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "instalacao-previa")

            # Gera manifesto válido na origem
            _gravar_manifesto(origem, "3.2.2")

            # 2. Falha simulada durante promoção da cópia aciona ROLLBACK e restaura instalação prévia
            p_fail = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "instalar.ps1"),
                 "-OrigemPasta", str(origem), "-PastaDestino", str(destino),
                 "-NaoInterativo", "-PularPip", "-PularConectores", "-SimularFalhaCopia"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_fail.returncode, 0)
            self.assertIn("ROLLBACK", p_fail.stdout)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "instalacao-previa")
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"DB_PREVIA_INTACTA")
            self.assertFalse((destino / "_backup_install").exists())
            self.assertFalse((destino / "journal_transacao.json").exists())

            # 3. Se o próprio ROLLBACK falhar, _backup_install e journal_transacao.json são PRESERVADOS
            p_rb_fail = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "instalar.ps1"),
                 "-OrigemPasta", str(origem), "-PastaDestino", str(destino),
                 "-NaoInterativo", "-PularPip", "-PularConectores", "-SimularFalhaCopia", "-SimularFalhaRollback"],
                capture_output=True, text=True,
            )
            self.assertNotEqual(p_rb_fail.returncode, 0)
            self.assertIn("ROLLBACK INCOMPLETO", p_rb_fail.stdout)
            self.assertTrue((destino / "_backup_install").is_dir())
            self.assertTrue((destino / "journal_transacao.json").is_file())
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"DB_PREVIA_INTACTA")

            # Restaura manualmente o backup preservado para testar a instalação limpa
            shutil.rmtree(destino / "_backup_install")
            (destino / "journal_transacao.json").unlink()
            (destino / "engines").mkdir(exist_ok=True)
            (destino / "engines" / "versao.txt").write_text("instalacao-previa", encoding="utf-8")

            # 4. Instalação limpa com manifesto + check_specs.py promove, limpa backup/journal e preserva banco local
            p_ok = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(ROOT / "instalar.ps1"),
                 "-OrigemPasta", str(origem), "-PastaDestino", str(destino),
                 "-NaoInterativo", "-PularPip", "-PularConectores"],
                capture_output=True, text=True,
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
            self.assertEqual((destino / "engines" / "versao.txt").read_text(encoding="utf-8"), "nova-instalacao")
            self.assertEqual((destino / "ciclo_memoria.db").read_bytes(), b"DB_PREVIA_INTACTA")
            self.assertFalse((destino / "_backup_install").exists())
            self.assertFalse((destino / "journal_transacao.json").exists())

    def test_empacotar_v322_falha_se_faltar_obrigatorio_e_ev_322_tem_hashes(self):
        import hashlib
        import empacotar_v322

        self.assertIn("empacotar_v322.py", empacotar_v322.ARQUIVOS_RAIZ_OBRIGATORIOS)
        with tempfile.TemporaryDirectory() as tmp:
            faltas = empacotar_v322.validar_entradas_obrigatorias(Path(tmp))
            self.assertGreater(len(faltas), 0)

        ev_path = ROOT / "evals/resultados_ev_3.2.2.json"
        self.assertTrue(ev_path.is_file())
        ev_doc = json.loads(ev_path.read_text(encoding="utf-8"))
        self.assertEqual(ev_doc["versao_produto"], "3.2.2")
        self.assertEqual(len(ev_doc["resultados"]), 20)
        for item in ev_doc["resultados"]:
            self.assertEqual(item["versao_produto"], "3.2.2")
            self.assertEqual(item["sha256_entrada"], hashlib.sha256(item["prompt_integral"].encode("utf-8")).hexdigest())
            self.assertEqual(item["sha256_saida"], hashlib.sha256(item["resposta_integral"].encode("utf-8")).hexdigest())
            self.assertEqual(item["status"], "APROVADO")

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
