"""Testes offline P1 do Painel Web Local (engines/ui_server.py): CSRF 403, GET somente leitura, idempotência e pré-checagem honesta."""
import copy
import json
import os
import tempfile
import unittest

from engines import ui_server
from engines.memory_engine import Memoria
from tests.helpers import carregar

FICHA = carregar("schemas/examples/ficha_v3.valido.json")
TOKEN_TESTE = "tok_sessao_teste_322_abcdef0123456789"
HEADERS_OK = {"Origin": "http://127.0.0.1:8765", "X-CICLO-Token": TOKEN_TESTE}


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
                "validacao_fontes_geral": {"valor": {"fontes_validas": 3, "grupos_independentes": 2, "autoridade": 3}},
            }
            if modo == "completo":
                base["ativo"] = {"ticker": kw["ativo"], "ultima_cotacao": {"preco": 9.0, "data": "2026-12-08", "horario": "14:00:00", "fonte": "Yahoo"}}
                base["quant"] = {"rsi_14": {"motor": "quant_engine", "valor": 50.0, "unidade": "0-100", "metodo": "RSI(14)", "amostra": 251, "data_referencia": "2026-12-08", "leitura_simples": "Faixa neutra."}}
                if kw.get("incluir_cvm"):
                    base["cvm"] = {"tipo_doc": "ITR", "ano": 2026, "companhia": "MAGAZINE LUIZA S.A.", "exercicio": "2026-01-01 a 2026-09-30", "origem_primaria": "https://dados.cvm.gov.br/..."}
                    base["fundamental"] = {"roe": {"motor": "fundamental_engine", "valor": -1.2, "unidade": "%", "metodo": "ROE", "leitura_simples": "ROE negativo."}}
            return base

        serie_pm = [
            {"data": "2026-06-01", "fechamento": 99.0},  # mesmo dia: deve ser ignorado!
            {"data": "2026-08-01", "fechamento": 11.2},
        ]
        self.hooks = {
            "pipeline": fake_pipeline,
            "atualizacao": lambda: {"status": "atualizado", "atualizacao_disponivel": False, "versao_local": "3.2.0", "versao_remota": "3.2.0", "mensagem": None},
            "serie_cotacoes": serie_pm,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, metodo, path, corpo=b"", headers=None):
        st, _ct, raw = ui_server.despachar_requisicao(
            metodo, path, corpo, headers=headers, db_path=self.db, hooks=self.hooks, csrf_token=TOKEN_TESTE
        )
        return st, raw.decode("utf-8")

    def test_get_post_mortem_somente_leitura_e_csrf_em_post(self):
        # 1. GET /api/post-mortem é estritamente somente leitura e NÃO insere linhas
        st, body = self._call("GET", "/api/post-mortem?id=1")
        self.assertEqual(st, 200)
        res_get = json.loads(body)
        self.assertTrue(res_get["somente_leitura"])
        self.assertEqual(res_get["post_mortems"], [])
        with Memoria(self.db) as mem:
            self.assertEqual(len(mem.listar_post_mortems()), 0)

        # 2. Matriz CSRF em POST /api/post-mortem: ausente, Origin null, porta errada, token inválido/legado -> 403
        payload = json.dumps({"id": 1}).encode("utf-8")
        for hdrs in (
            None,
            {"Origin": "http://127.0.0.1:8765"},  # falta X-CICLO-Token
            {"X-CICLO-Token": TOKEN_TESTE},  # falta Origin/Referer
            {"Origin": "null", "X-CICLO-Token": TOKEN_TESTE},  # Origin null
            {"Origin": "http://127.0.0.1:9999", "X-CICLO-Token": TOKEN_TESTE},  # porta errada
            {"Origin": "http://127.0.0.1:8765", "X-CICLO-Token": "token-errado"},  # token inválido
            {"Origin": "http://127.0.0.1:8765", "X-CICLO-Origem": "painel-local"},  # cabeçalho fixo legado rejeitado
            {"Origin": "https://site-externo.exemplo", "X-CICLO-Token": TOKEN_TESTE},  # cross-site
        ):
            st_403, body_403 = self._call("POST", "/api/post-mortem", payload, headers=hdrs)
            self.assertEqual(st_403, 403, f"Esperado 403 para {hdrs}, obteve {st_403}: {body_403}")
            self.assertEqual(json.loads(body_403)["tipo"], "CsrfBloqueado")

        with Memoria(self.db) as mem:
            self.assertEqual(len(mem.listar_post_mortems()), 0)

        # 3. POST com Origin local + X-CICLO-Origem cria exatamente 1 registro (e repetição é idempotente)
        st1, body1 = self._call("POST", "/api/post-mortem", payload, headers=HEADERS_OK)
        self.assertEqual(st1, 200, body1)
        pm1 = json.loads(body1)
        self.assertFalse(pm1["reutilizado"])
        self.assertAlmostEqual(pm1["realizado"]["variacao_acumulada_pct"], 12.0)

        st2, body2 = self._call("POST", "/api/post-mortem", payload, headers=HEADERS_OK)
        self.assertEqual(st2, 200, body2)
        pm2 = json.loads(body2)
        self.assertTrue(pm2["reutilizado"])
        self.assertEqual(pm2["post_mortem_id"], pm1["post_mortem_id"])
        with Memoria(self.db) as mem:
            self.assertEqual(len(mem.listar_post_mortems()), 1)

        # 4. Agora GET /api/post-mortem retorna o registro gravado sem criar outro
        st3, body3 = self._call("GET", "/api/post-mortem?id=1")
        self.assertEqual(st3, 200)
        self.assertEqual(len(json.loads(body3)["post_mortems"]), 1)

    def test_pre_checagem_honesta_nunca_exibe_aprovado_sem_parecer_auditor(self):
        st, html = self._call("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("Pré-checagem Automatizada dos Motores", html)
        self.assertNotIn("Auditoria — 10 Ataques", html)

        for rota in ("/api/radar?janela_horas=24", "/api/analisar?ticker=MGLU3&especialista=auto&incluir_cvm=1"):
            st, body = self._call("GET", rota)
            self.assertEqual(st, 200, body)
            data = json.loads(body)
            pre = data["pre_checagem"]
            self.assertEqual(pre["titulo"], ui_server.TITULO_PRE_CHECAGEM)
            self.assertFalse(pre["parecer_auditor_valido"])
            self.assertNotEqual(pre["estado_exibido"], "APROVADO")
            for item in pre["itens"]:
                self.assertIn(item["status"], ui_server.ESTADOS_PRE_CHECAGEM)
                self.assertNotIn("APROVADO", item["status"])
            self.assertTrue(any(i["status"] == "PENDENTE DE AGENTE" for i in pre["itens"]))

    def test_especialista_altera_contrato_do_pipeline_e_dispara_f21(self):
        from datetime import datetime, timezone
        from unittest import mock
        from engines import cli
        from tests.test_conectores import BCB_OK, RSS_FIXTURE_A, yahoo_fixture
        from tests.test_fundamental import CONTAS_BASE

        agora = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
        feeds = [{"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"}]
        fake_cvm = {
            "tipo_doc": "DFP", "ano": 2025, "companhia": "EMPRESA TESTE S.A.", "cnpj": "11.111.111/0001-11",
            "cd_cvm": "9999", "data_referencia": "2025-12-31", "exercicio": "2025-01-01 a 2025-12-31",
            "origem_primaria": "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/dfp_cia_aberta_2025.zip",
            "contas_reais": CONTAS_BASE, "avisos": [],
            "evidencia": {
                "id": "S1", "tipo_fonte": "primaria", "origem": "https://dados.cvm.gov.br/dfp.zip",
                "titulo": "CVM DFP 2025", "publicado_em": "2025-12-31", "capturado_em": agora.isoformat(),
                "periodo_referencia": "2025-01-01 a 2025-12-31", "unidade": "R$",
                "metodologia": "CVM", "revisao": "nenhuma", "grupo_origem": "cvm", "encontrado": True,
            },
        }

        def fake_b3(url):
            if "%5EBVSP" in url:
                return yahoo_fixture("^BVSP", n_pregoes=260, preco_base=125000.0).encode("utf-8")
            return yahoo_fixture("ITUB4.SA", n_pregoes=260, preco_base=30.0).encode("utf-8")

        with mock.patch("engines.connectors.cvm_dados.extrair_empresa_cvm", return_value=fake_cvm):
            b_varejo = cli.executar_pipeline(
                modo="completo", ativo="ITUB4", pregoes=252, incluir_cvm=True, especialista="varejo-consumo",
                feeds=feeds, fetch_b3=fake_b3, fetch_bcb=lambda _u: BCB_OK.encode("utf-8"),
                fetch_noticias=lambda _u: RSS_FIXTURE_A.encode("utf-8"), agora=agora,
            )
            b_banco = cli.executar_pipeline(
                modo="completo", ativo="ITUB4", pregoes=252, incluir_cvm=True, especialista="bancos-seguradoras",
                feeds=feeds, fetch_b3=fake_b3, fetch_bcb=lambda _u: BCB_OK.encode("utf-8"),
                fetch_noticias=lambda _u: RSS_FIXTURE_A.encode("utf-8"), agora=agora,
            )

        self.assertEqual(b_varejo["especialista_aplicado"]["slug"], "varejo-consumo")
        self.assertTrue(b_varejo["especialista_aplicado"]["sha256"])
        self.assertTrue(b_varejo["especialista_aplicado"]["validacao_f21"]["consistente"])

        # Com especialista bancos-seguradoras, divida_liquida_ebitda no bundle dispara F21!
        self.assertEqual(b_banco["especialista_aplicado"]["slug"], "bancos-seguradoras")
        self.assertFalse(b_banco["especialista_aplicado"]["validacao_f21"]["consistente"])
        self.assertEqual(b_banco["especialista_aplicado"]["validacao_f21"]["achados"][0]["codigo"], "F21")
        # E a pré-checagem do painel reflete a falha F21!
        pre_banco = ui_server.pre_checagem_motores(b_banco)
        m5 = next(i for i in pre_banco["itens"] if i["codigo"] == "M5")
        self.assertEqual(m5["status"], "FALHOU")

        # Glossário interativo, formatador humano (zero JSON.stringify na UI), token CSRF e proveniência
        st, html = self._call("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("Modo Simples / Modo Técnico", html)
        self.assertIn("Dicionário Rápido de Termos", html)
        self.assertIn("busca-dic", html)
        self.assertIn("Cotações via Yahoo Finance — fonte secundária; dados oficiais BCB/CVM/IBGE", html)
        self.assertIn(f'const CSRF_TOKEN = "{TOKEN_TESTE}";', html)
        self.assertIn("X-CICLO-Token", html)
        self.assertNotIn("painel-local", html)
        self.assertNotIn("JSON.stringify", html)
        self.assertIn("formatarValorIndicador", html)
        self.assertIn("minmax(min(100%, 280px), 1fr)", html)
        self.assertIn("min-width: 0; max-width: 100%; overflow: hidden; overflow-wrap: anywhere; box-sizing: border-box;", html)
        self.assertIn("ind-titulo", html)
        self.assertIn("ind-valor-bloco", html)
        self.assertIn("sub-badge", html)
        self.assertIn("Drawdown Máximo", html)
        self.assertIn("SMA 21", html)
        self.assertIn("Margens Operacionais (CVM)", html)
        self.assertIn("Alavancagem e Caixa (CVM)", html)
        self.assertIn("ROE (CVM)", html)

        # HTML exportado por /api/analisar não contém chaves JSON brutas e inclui proveniência
        st_an, body_an = self._call("GET", "/api/analisar?ticker=MGLU3&especialista=auto&incluir_cvm=1")
        self.assertEqual(st_an, 200)
        html_an = json.loads(body_an)["html"]
        self.assertIn("Cotações via Yahoo Finance — fonte secundária; dados oficiais BCB/CVM/IBGE", html_an)
        for proibido in ('"drawdown_pct":', '"divida_bruta":', '"alfa_diario":'):
            self.assertNotIn(proibido, html_an)

        # Novos botões de usabilidade presentes na UI sem reintroduzir JSON.stringify
        self.assertIn("Salvar no Histórico", html)
        self.assertIn("Ver 10 Maiores Altas e 10 Maiores Quedas da Semana", html)
        self.assertIn("/api/ranking-semanal", html)
        self.assertIn("analisarDaTabela", html)
        self.assertNotIn("JSON.stringify", html)

    def test_post_historico_com_csrf_e_listagem_imediata(self):
        payload = json.dumps({
            "ticker": "WEGE3",
            "cotacao_atual": 52.40,
            "data_cotacao": "2026-12-08",
            "horario_cotacao": "16:30",
            "especialista": "varejo-consumo",
            "estado": "CONCLUSIVO",  # deve ser ignorado; painel só grava PROVISÓRIO
            "resumo": "Resumo de teste WEGE3 via painel local.",
            "invalidacao": "Margem operacional abaixo de 15% por dois trimestres.",
        }).encode("utf-8")

        # 1. Matriz CSRF bloqueia requisições sem Origin/token válidos em POST /api/historico
        for hdrs in (
            None,
            {"Origin": "http://127.0.0.1:8765"},
            {"X-CICLO-Token": TOKEN_TESTE},
            {"Origin": "null", "X-CICLO-Token": TOKEN_TESTE},
            {"Origin": "http://127.0.0.1:9999", "X-CICLO-Token": TOKEN_TESTE},
            {"Origin": "http://127.0.0.1:8765", "X-CICLO-Token": "invalido"},
            {"Origin": "https://malicioso.exemplo", "X-CICLO-Token": TOKEN_TESTE},
        ):
            st_403, body_403 = self._call("POST", "/api/historico", payload, headers=hdrs)
            self.assertEqual(st_403, 403, body_403)
            self.assertEqual(json.loads(body_403)["tipo"], "CsrfBloqueado")

        # 2. POST válido grava ficha PROVISÓRIO e aparece imediatamente em GET /api/historico
        st_ok, body_ok = self._call("POST", "/api/historico", payload, headers=HEADERS_OK)
        self.assertEqual(st_ok, 200, body_ok)
        res = json.loads(body_ok)
        self.assertTrue(res["salvo"])
        self.assertEqual(res["ficha"]["ticker"], "WEGE3")
        self.assertEqual(res["ficha"]["estado"], "PROVISÓRIO")
        self.assertEqual(res["ficha"]["versao"], 1)

        st_get, body_get = self._call("GET", "/api/historico")
        self.assertEqual(st_get, 200)
        fichas = json.loads(body_get)["fichas"]
        wege = [f for f in fichas if f["ticker"] == "WEGE3"]
        self.assertEqual(len(wege), 1)
        self.assertEqual(wege[0]["estado"], "PROVISÓRIO")
        self.assertAlmostEqual(wege[0]["preco_referencia"], 52.40)

        # 3. Linguagem proibida (F17) é rejeitada com 400
        bad = json.dumps({
            "ticker": "WEGE3",
            "cotacao_atual": 52.40,
            "resumo": "Retorno garantido de 50% ao mês!",
        }).encode("utf-8")
        st_bad, _ = self._call("POST", "/api/historico", bad, headers=HEADERS_OK)
        self.assertEqual(st_bad, 400)

    def test_get_ranking_semanal_30_ativos_e_cache_15min(self):
        from unittest import mock

        # Monta 30 séries sintéticas (6 pregões cada -> 5 retornos) com variações de -15% a +14%
        datas = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"]
        series_mock = {}
        for idx, tk in enumerate(ui_server.CESTA_B3_30):
            var_pct = idx - 15  # -15%, -14%, ..., 0%, ..., +14%
            p0 = 100.0
            p5 = round(p0 * (1.0 + var_pct / 100.0), 4)
            series_mock[tk] = [
                {"data": datas[0], "fechamento": p0},
                {"data": datas[1], "fechamento": p0},
                {"data": datas[2], "fechamento": p0},
                {"data": datas[3], "fechamento": p0},
                {"data": datas[4], "fechamento": p0},
                {"data": datas[5], "fechamento": p5},
            ]

        hooks_rank = dict(self.hooks, ranking_series=series_mock)
        st, _ct, raw = ui_server.despachar_requisicao("GET", "/api/ranking-semanal", db_path=self.db, hooks=hooks_rank)
        self.assertEqual(st, 200)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data["cesta_total"], 30)
        self.assertEqual(data["ativos_consultados"], 30)
        self.assertEqual(data["janela_pregoes"], 5)
        self.assertEqual(len(data["maiores_altas"]), 10)
        self.assertEqual(len(data["maiores_quedas"]), 10)
        self.assertEqual(data["maiores_altas"][0]["ticker"], ui_server.CESTA_B3_30[-1])
        self.assertAlmostEqual(data["maiores_altas"][0]["variacao_5p_pct"], 14.0)
        self.assertEqual(data["maiores_quedas"][0]["ticker"], ui_server.CESTA_B3_30[0])
        self.assertAlmostEqual(data["maiores_quedas"][0]["variacao_5p_pct"], -15.0)
        self.assertIn("30 ações líquidas", data["aviso_regulatorio"])
        self.assertIn("não constitui recomendação", data["aviso_regulatorio"])

        # Testa cache em memória de 15 minutos (900s)
        ui_server._RANKING_CACHE["ts"] = 0.0
        ui_server._RANKING_CACHE["payload"] = None
        tempo = [1000.0]

        def fake_buscar(tk, pregoes=15, fetch=None):
            s = series_mock[tk]
            return {"ticker": tk, "serie": s, "ultima_cotacao": {"preco": s[-1]["fechamento"], "data": s[-1]["data"]}}

        with mock.patch("engines.ui_server.b3_cotacoes.serie_historica", side_effect=fake_buscar) as m_b3:
            r1 = ui_server.calcular_ranking_semanal(agora_mono=lambda: tempo[0])
            self.assertFalse(r1["cache_hit"])
            self.assertEqual(m_b3.call_count, 30)

            # Dentro dos 15 min: serve do cache sem novas chamadas
            tempo[0] += 300.0
            r2 = ui_server.calcular_ranking_semanal(agora_mono=lambda: tempo[0])
            self.assertTrue(r2["cache_hit"])
            self.assertEqual(m_b3.call_count, 30)

            # Após 15 min: recalcula
            tempo[0] += 700.0
            r3 = ui_server.calcular_ranking_semanal(agora_mono=lambda: tempo[0])
            self.assertFalse(r3["cache_hit"])
            self.assertEqual(m_b3.call_count, 60)

        ui_server._RANKING_CACHE["ts"] = 0.0
        ui_server._RANKING_CACHE["payload"] = None

    def test_classificacao_especialistas_sem_vies_varejo_nem_falso_fii(self):
        from engines import cli

        # Units conhecidas NÃO podem ser classificadas como FIIs
        for unit_banco in ("SANB11", "BPAC11"):
            self.assertEqual(ui_server.detectar_especialista(unit_banco)["chave"], "bancos-seguradoras")
            self.assertEqual(cli.carregar_especialista(unit_banco)["slug"], "bancos-seguradoras")
        for unit_nao_fii in ("TAEE11", "KLBN11", "ALUP11", "ENGI11", "SAPR11"):
            self.assertNotEqual(ui_server.detectar_especialista(unit_nao_fii)["chave"], "fiis")
            self.assertEqual(cli.carregar_especialista(unit_nao_fii)["slug"], "especialista-nao-identificado")

        # ETFs com final 11 são etfs-bdrs (nunca FIIs)
        for etf in ("BOVA11", "IVBB11", "SMAL11", "HASH11", "XFIX11"):
            self.assertEqual(ui_server.detectar_especialista(etf)["chave"], "etfs-bdrs")
            self.assertEqual(cli.carregar_especialista(etf)["slug"], "etfs-bdrs")

        # FII conhecido é detectado como fiis; ticker desconhecido terminado em 11 NÃO é presumido como FII
        for fii in ("HGLG11", "MXRF11", "XPML11"):
            self.assertEqual(ui_server.detectar_especialista(fii)["chave"], "fiis")
        for desc11 in ("NOVO11", "UNIT11", "ABCD11"):
            self.assertEqual(ui_server.detectar_especialista(desc11)["chave"], "especialista-nao-identificado")
            self.assertEqual(cli.carregar_especialista(desc11)["slug"], "especialista-nao-identificado")

        # Ticker desconhecido/não mapeado NÃO cai em varejo-consumo
        for desc in ("WEGE3", "TOTVS3", "XYZ3"):
            esp_ui = ui_server.detectar_especialista(desc)
            esp_cli = cli.carregar_especialista(desc)
            self.assertEqual(esp_ui["chave"], "especialista-nao-identificado")
            self.assertEqual(esp_cli["slug"], "especialista-nao-identificado")
            self.assertEqual(esp_cli["classe_auditoria"], "neutro")


if __name__ == "__main__":
    unittest.main()
