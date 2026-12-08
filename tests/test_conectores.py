"""IT-01 (conectores com respostas simuladas) e IT-02 (dado futuro, ausente ou fora do formato)."""
import csv
import io
import json
import os
import tempfile
import unittest
import zipfile
from datetime import date, datetime, timedelta, timezone
from unittest import mock

from engines import quant_engine, source_validator
from engines.common import DadoInsuficiente, FonteInvalida, ler_serie_arquivo
from engines.connectors import b3_cotacoes, bcb_sgs, cvm_dados, ibge_sidra, noticias_feed
from engines.connectors.base import ConectorErro
from tests.helpers import requer_jsonschema, validar_schema

AGORA = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)


def fake(corpo):
    chamadas = []
    def f(url):
        chamadas.append(url)
        return corpo if isinstance(corpo, bytes) else corpo.encode("utf-8")
    f.chamadas = chamadas
    return f


BCB_OK = json.dumps([{"data": "04/12/2026", "valor": "5.6934"}, {"data": "05/12/2026", "valor": "5,7010"}])


class Bcb(unittest.TestCase):
    def test_it01_ultimos_monta_url_do_servico_e_parseia(self):
        f = fake(BCB_OK)
        r = bcb_sgs.ultimos(1, 2, fetch=f, agora=AGORA)
        self.assertEqual(f.chamadas, ["https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados/ultimos/2?formato=json"])
        self.assertEqual(r["observacoes"], [{"data": "2026-12-04", "valor": 5.6934}, {"data": "2026-12-05", "valor": 5.701}])
        self.assertEqual(r["unidade"], "R$/US$")

    def test_it01_registra_origem_captura_periodo_unidade_e_revisao(self):
        ev = bcb_sgs.ultimos(1, 2, fetch=fake(BCB_OK), agora=AGORA)["evidencia"]
        self.assertEqual(ev["tipo_fonte"], "primaria")
        self.assertEqual(ev["grupo_origem"], "bcb")
        self.assertIn("api.bcb.gov.br", ev["origem"])
        self.assertEqual(ev["capturado_em"], "2026-12-06T15:00:00+00:00")
        self.assertEqual(ev["periodo_referencia"], "2026-12-04 a 2026-12-05")
        self.assertEqual(ev["unidade"], "R$/US$")
        self.assertTrue(ev["revisao"])

    @requer_jsonschema
    def test_it01_evidencia_do_conector_valida_no_schema(self):
        self.assertEqual(validar_schema(bcb_sgs.ultimos(1, 2, fetch=fake(BCB_OK), agora=AGORA)["evidencia"],
                                        "schemas/evidencia.schema.json"), [])

    def test_it02_data_futura_e_sinalizada(self):
        corpo = json.dumps([{"data": "05/12/2026", "valor": "5.70"}, {"data": "08/12/2026", "valor": "5.72"}])
        r = bcb_sgs.ultimos(1, 2, fetch=fake(corpo), agora=AGORA)
        self.assertIn("data_futura", r["avisos"])
        self.assertLessEqual(r["evidencia"]["publicado_em"], "2026-12-06")  # nunca publica no futuro

        # Mesmo na série 432, data além do ciclo do Copom (> 45 dias) segue gerando data_futura
        corpo_longe = json.dumps([{"data": "05/12/2026", "valor": "13.75"}, {"data": "15/02/2027", "valor": "13.75"}])
        r2 = bcb_sgs.ultimos(432, 2, fetch=fake(corpo_longe), agora=AGORA)
        self.assertIn("data_futura", r2["avisos"])

    def test_it02_selic_432_dentro_ciclo_copom_eh_vigencia_corrente(self):
        corpo = json.dumps([{"data": "05/12/2026", "valor": "13.75"}, {"data": "09/12/2026", "valor": "13.75"}])
        r = bcb_sgs.ultimos(432, 2, fetch=fake(corpo), agora=AGORA)
        self.assertNotIn("data_futura", r["avisos"])
        self.assertIn("vigencia_copom", r["avisos"])
        self.assertLessEqual(r["evidencia"]["publicado_em"], "2026-12-06")

    def test_it02_limites_do_servico(self):
        with self.assertRaises(ValueError):
            bcb_sgs.ultimos(432, 21, fetch=fake(BCB_OK))
        with self.assertRaises(ValueError):
            bcb_sgs.periodo(432, date(2010, 1, 1), date(2026, 1, 1), fetch=fake(BCB_OK))

    def test_it02_resposta_de_erro_ou_fora_do_formato_nao_vira_dado(self):
        for corpo in ('{"error": "limite"}', "<html>manutenção</html>", '[{"data": "x", "valor": "1"}]',
                      '[{"data": "05/12/2026"}]'):
            with self.assertRaises(ConectorErro, msg=corpo):
                bcb_sgs.ultimos(432, 2, fetch=fake(corpo), agora=AGORA)

    def test_it02_periodo_vazio_nao_inventa_valor(self):
        with self.assertRaises(DadoInsuficiente):
            bcb_sgs.ultimos(432, 2, fetch=fake("[]"), agora=AGORA)

    def test_it02_serie_fora_do_catalogo_avisa(self):
        r = bcb_sgs.ultimos(99999, 2, fetch=fake(BCB_OK), agora=AGORA)
        self.assertIn("serie_fora_do_catalogo", r["avisos"])

    def test_it01_periodo_monta_datas_no_formato_do_bcb(self):
        f = fake(BCB_OK)
        bcb_sgs.periodo(1, date(2026, 12, 1), date(2026, 12, 5), fetch=f, agora=AGORA)
        self.assertIn("dataInicial=01/12/2026&dataFinal=05/12/2026", f.chamadas[0])

    def test_it02_falha_de_rede_vira_erro_de_conector(self):
        def cai(url):
            raise ConectorErro("falha de rede")
        with self.assertRaises(ConectorErro):
            bcb_sgs.ultimos(432, 2, fetch=cai)


COLS = ["CNPJ_CIA", "DT_REFER", "VERSAO", "DENOM_CIA", "CD_CVM", "GRUPO_DFP", "MOEDA", "ESCALA_MOEDA", "ORDEM_EXERC",
        "DT_INI_EXERC", "DT_FIM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ST_CONTA_FIXA"]


def zip_cvm(linhas, nome="dfp_cia_aberta_DRE_con_2025.csv", colunas=COLS):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";"); w.writerow(colunas)
    for l in linhas:
        w.writerow(l)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(nome, buf.getvalue().encode("latin-1"))
    return out.getvalue()


def lin(cnpj="11.111.111/0001-11", cd="009999", versao=1, ordem="ÚLTIMO", conta="3.01", desc="Receita de Venda",
        valor="1000.0000000000", escala="MIL", dt="2025-12-31", nome="EMPRESA TESTE S.A."):
    return [cnpj, dt, versao, nome, cd, "DF Consolidado - DRE", "REAL", escala, ordem, "2025-01-01", "2025-12-31",
            conta, desc, valor, "S"]


class Cvm(unittest.TestCase):
    def test_it01_le_conta_filtra_companhia_e_converte_escala(self):
        z = zip_cvm([lin(), lin(cnpj="22.222.222/0001-22", cd="000001", valor="9"), lin(conta="3.11", desc="Lucro", valor="50")])
        r = cvm_dados.ler_demonstracao(z, 2025, "DRE", True, cd_cvm="9999", agora=AGORA)
        self.assertEqual({l["conta"] for l in r["linhas"]}, {"3.01", "3.11"})
        rec = cvm_dados.conta(r, "3.01")
        self.assertEqual((rec["valor_publicado"], rec["escala"], rec["valor_reais"]), (1000.0, "MIL", 1_000_000.0))

    def test_it01_reapresentacao_vale_a_maior_versao_e_e_registrada(self):
        z = zip_cvm([lin(versao=1, valor="100"), lin(versao=2, valor="120")])
        r = cvm_dados.ler_demonstracao(z, 2025, cd_cvm="009999", agora=AGORA)
        c = cvm_dados.conta(r, "3.01")
        self.assertEqual((c["versao"], c["valor_publicado"], c["versoes_vistas"]), (2, 120.0, [1, 2]))
        self.assertIn("reapresentacao_detectada", r["avisos"])
        self.assertIn("sim", r["evidencia"]["revisao"])

    def test_it01_ignora_exercicio_penultimo(self):
        z = zip_cvm([lin(ordem="PENÚLTIMO", valor="1"), lin(valor="2")])
        c = cvm_dados.conta(cvm_dados.ler_demonstracao(z, 2025, cd_cvm="009999", agora=AGORA), "3.01")
        self.assertEqual(c["valor_publicado"], 2.0)

    def test_it01_evidencia_com_origem_captura_periodo_unidade_revisao(self):
        r = cvm_dados.ler_demonstracao(zip_cvm([lin()]), 2025, cd_cvm="009999", agora=AGORA)
        ev = r["evidencia"]
        self.assertEqual((ev["tipo_fonte"], ev["grupo_origem"]), ("primaria", "cvm"))
        self.assertIn("dfp_cia_aberta_2025.zip", ev["origem"])
        self.assertEqual(ev["capturado_em"], "2026-12-06T15:00:00+00:00")
        self.assertIn("2025-12-31", ev["periodo_referencia"])
        self.assertIn("mil", ev["unidade"])
        self.assertTrue(ev["revisao"])

    @requer_jsonschema
    def test_it01_evidencia_cvm_valida_no_schema(self):
        r = cvm_dados.ler_demonstracao(zip_cvm([lin()]), 2025, cd_cvm="009999", agora=AGORA)
        self.assertEqual(validar_schema(r["evidencia"], "schemas/evidencia.schema.json"), [])

    def test_it02_formato_mudou_colunas_ou_arquivo_ausente(self):
        with self.assertRaises(ConectorErro):
            cvm_dados.ler_demonstracao(zip_cvm([lin()], colunas=[c for c in COLS if c != "VL_CONTA"]), 2025, cd_cvm="9999")
        with self.assertRaises(ConectorErro):
            cvm_dados.ler_demonstracao(zip_cvm([lin()], nome="outro.csv"), 2025, cd_cvm="9999")
        with self.assertRaises(ConectorErro):
            cvm_dados.ler_demonstracao(b"nao e zip", 2025, cd_cvm="9999")

    def test_it02_companhia_sem_dados_e_filtro_obrigatorio(self):
        with self.assertRaises(DadoInsuficiente):
            cvm_dados.ler_demonstracao(zip_cvm([lin()]), 2025, cd_cvm="777777")
        with self.assertRaises(ValueError):
            cvm_dados.ler_demonstracao(zip_cvm([lin()]), 2025)

    def test_it02_escala_desconhecida_nao_converte(self):
        r = cvm_dados.ler_demonstracao(zip_cvm([lin(escala="BILHAO")]), 2025, cd_cvm="9999", agora=AGORA)
        self.assertIsNone(r["linhas"][0]["valor_reais"])
        self.assertIn("escala_desconhecida", r["avisos"])

    def test_it01_cadastro_e_extracao_padronizada_itr_com_cache(self):
        cad_csv = (
            "CNPJ_CIA;DENOM_SOCIAL;DENOM_COMERC;SIT;CD_CVM;SETOR_ATIV\n"
            "47.960.950/0001-21;MAGAZINE LUIZA S.A.;MAGAZINE LUIZA;ATIVO;22470;Comércio (Atacado e Varejo)\n"
        ).encode("latin-1")
        comp = cvm_dados.resolver_companhia("MGLU3", cadastro_bytes=cad_csv)
        self.assertEqual((comp["cd_cvm"], comp["cnpj"]), ("22470", "47.960.950/0001-21"))
        self.assertEqual(cvm_dados.resolver_companhia("47.960.950/0001-21", cadastro_bytes=cad_csv)["cd_cvm"], "22470")

        # Monta ZIP ITR 2026 com DRE, BPA, BPP e DFC_MI
        def csv_bytes(linhas_csv):
            buf = io.StringIO()
            w = csv.writer(buf, delimiter=";")
            w.writerow(COLS)
            for l in linhas_csv:
                w.writerow(l)
            return buf.getvalue().encode("latin-1")

        def lin_mglu(conta, desc, val, dt_ini="2026-01-01", dt_fim="2026-09-30"):
            return ["47.960.950/0001-21", dt_fim, 1, "MAGAZINE LUIZA S.A.", "22470",
                    "ITR Consolidado", "REAL", "MIL", "ÚLTIMO", dt_ini, dt_fim, conta, desc, str(val), "S"]

        out_zip = io.BytesIO()
        with zipfile.ZipFile(out_zip, "w") as z:
            z.writestr("itr_cia_aberta_DRE_con_2026.csv", csv_bytes([
                lin_mglu("3.01", "Receita de Venda", 27000000),
                lin_mglu("3.01", "Receita de Venda", 9000000, dt_ini="2026-07-01"),  # trimestre isolado (deve preferir acumulado)
                lin_mglu("3.03", "Resultado Bruto", 8100000),
                lin_mglu("3.05", "Resultado Antes do Resultado Financeiro e dos Tributos", 1350000),
                lin_mglu("3.06", "Resultado Financeiro", -950000),
                lin_mglu("3.11", "Lucro/Prejuízo Consolidado do Período", 270000),
            ]))
            z.writestr("itr_cia_aberta_BPA_con_2026.csv", csv_bytes([
                lin_mglu("1", "Ativo Total", 35000000),
                lin_mglu("1.01.01", "Caixa e Equivalentes de Caixa", 2000000),
                lin_mglu("1.01.02", "Aplicações Financeiras", 1000000),
            ]))
            z.writestr("itr_cia_aberta_BPP_con_2026.csv", csv_bytes([
                lin_mglu("2.01.04", "Empréstimos e Financiamentos", 1500000),
                lin_mglu("2.02.01", "Empréstimos e Financiamentos", 3500000),
                lin_mglu("2.03", "Patrimônio Líquido Consolidado", 10000000),
            ]))
            z.writestr("itr_cia_aberta_DFC_MI_con_2026.csv", csv_bytes([
                lin_mglu("6.01", "Caixa Líquido Atividades Operacionais", 1800000),
                lin_mglu("6.01.01.02", "Depreciação e Amortização", 650000),
            ]))
        zip_itr = out_zip.getvalue()

        ext = cvm_dados.extrair_demonstrativos_padronizados(
            zip_itr, 2026, tipo_doc="ITR", cd_cvm="22470", agora=AGORA
        )
        c = ext["contas_reais"]
        self.assertEqual(ext["tipo_doc"], "ITR")
        self.assertEqual(ext["data_referencia"], "2026-09-30")
        self.assertEqual(c["receita_liquida"], 27_000_000_000.0)
        self.assertEqual(c["ebitda"], 2_000_000_000.0)
        self.assertEqual(c["caixa_equivalentes"], 3_000_000_000.0)
        self.assertEqual(c["divida_bruta"], 5_000_000_000.0)
        self.assertEqual(c["patrimonio_liquido"], 10_000_000_000.0)
        self.assertEqual(c["fluxo_caixa_operacional"], 1_800_000_000.0)
        self.assertEqual(ext["evidencia"]["tipo_fonte"], "primaria")
        self.assertEqual(ext["evidencia"]["grupo_origem"], "cvm")
        if validar_schema:
            self.assertEqual(validar_schema(ext["evidencia"], "schemas/evidencia.schema.json"), [])

        # Testa cache local em diretório temporário
        with tempfile.TemporaryDirectory() as tmp:
            chamadas = []
            def fake_http(url):
                chamadas.append(url)
                return zip_itr
            cvm_dados.baixar_itr(2026, fetch=fake_http, cache_dir=tmp)
            cvm_dados.baixar_itr(2026, fetch=fake_http, cache_dir=tmp)
            self.assertEqual(len(chamadas), 1)  # segunda chamada veio do cache em disco


CAB = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)",
       "MN": "Unidade de Medida", "V": "Valor", "D1C": "Brasil (Código)", "D1N": "Brasil",
       "D2C": "Mês (Código)", "D2N": "Mês", "D3C": "Variável (Código)", "D3N": "Variável"}


def sidra(*valores):
    linhas = [{"NC": "1", "NN": "Brasil", "MC": "2", "MN": "%", "V": v, "D1C": "1", "D1N": "Brasil",
               "D2C": f"2026{m:02d}", "D2N": f"mês {m}", "D3C": "63", "D3N": "IPCA"} for m, v in valores]
    return json.dumps([CAB] + linhas)


class Ibge(unittest.TestCase):
    """Formato SIDRA SIMULADO (o IBGE foi bloqueado no ambiente de desenvolvimento): valida o parser, não a API."""

    def test_it01_parseia_periodo_valor_e_unidade(self):
        r = ibge_sidra.consultar(1737, 63, "last 2", fetch=fake(sidra((9, "0,48"), (10, "0.14"))), agora=AGORA)
        self.assertEqual([(o["periodo"], o["valor"]) for o in r["observacoes"]], [("202609", 0.48), ("202610", 0.14)])
        self.assertEqual(r["evidencia"]["unidade"], "%")
        self.assertEqual(r["evidencia"]["grupo_origem"], "ibge")
        self.assertIn("conector_nao_validado_ao_vivo", r["avisos"])

    def test_it02_valor_ausente_nao_vira_zero(self):
        r = ibge_sidra.consultar(1737, 63, fetch=fake(sidra((9, "..."), (10, "0.14"))), agora=AGORA)
        self.assertIsNone(r["observacoes"][0]["valor"])
        self.assertIn("valor_ausente:202609", r["avisos"])

    def test_it02_formato_inesperado(self):
        for corpo in ("[]", '{"x": 1}', "texto", json.dumps([{"V": "Valor"}, {"V": "1"}])):
            with self.assertRaises(ConectorErro, msg=corpo):
                ibge_sidra.consultar(1737, 63, fetch=fake(corpo), agora=AGORA)

    def test_it02_tudo_ausente_e_insuficiente(self):
        with self.assertRaises(DadoInsuficiente):
            ibge_sidra.consultar(1737, 63, fetch=fake(sidra((9, "-"))), agora=AGORA)


def yahoo_fixture(
    simbolo="MGLU3.SA",
    n_pregoes=260,
    preco_base=10.0,
    preco_atual=None,
    market_time="auto",
    incluir_adj=True,
    moeda="BRL",
):
    fuso = timezone(timedelta(hours=-3))
    d = date(2025, 10, 1)
    ts_list, closes, adjcloses, volumes = [], [], [], []
    p = preco_base
    while len(ts_list) < n_pregoes:
        if d.weekday() < 5:
            dt = datetime(d.year, d.month, d.day, 17, 0, tzinfo=fuso)
            ts_list.append(int(dt.timestamp()))
            p = round(p * (1.0 + (0.004 if len(ts_list) % 2 == 0 else -0.002)), 4)
            closes.append(round(p * 1.02, 4))  # bruto diferente do ajustado
            adjcloses.append(p)
            volumes.append(1_000_000 + len(ts_list) * 1000)
        d += timedelta(days=1)

    ultimo_ts = ts_list[-1]
    ultimo_p = adjcloses[-1]
    meta = {
        "symbol": simbolo,
        "currency": moeda,
        "exchangeName": "SAO",
        "gmtoffset": -10800,
        "regularMarketPrice": ultimo_p if preco_atual is None else preco_atual,
    }
    if market_time == "auto":
        meta["regularMarketTime"] = ultimo_ts
    elif market_time is not None:
        meta["regularMarketTime"] = market_time

    indicators = {"quote": [{"close": closes, "volume": volumes}]}
    if incluir_adj:
        indicators["adjclose"] = [{"adjclose": adjcloses}]

    return json.dumps({
        "chart": {
            "result": [{"meta": meta, "timestamp": ts_list, "indicators": indicators}],
            "error": None,
        }
    })


class B3Cotacoes(unittest.TestCase):
    def test_it01_normalizacao_de_tickers_b3_e_ibov(self):
        self.assertEqual(b3_cotacoes.normalizar_ticker("mglu3"), ("MGLU3", "MGLU3.SA"))
        self.assertEqual(b3_cotacoes.normalizar_ticker("PETR4.SA"), ("PETR4", "PETR4.SA"))
        self.assertEqual(b3_cotacoes.normalizar_ticker("^BVSP"), ("^BVSP", "^BVSP"))
        with self.assertRaises(ValueError):
            b3_cotacoes.normalizar_ticker("")

    def test_it01_serie_252_pregoes_ajustada_e_compativel_com_quant_engine(self):
        f_ativo = fake(yahoo_fixture("MGLU3.SA", n_pregoes=260, preco_base=10.0))
        f_ibov = fake(yahoo_fixture("^BVSP", n_pregoes=260, preco_base=125000.0))

        with tempfile.TemporaryDirectory() as tmp:
            arq_ativo = os.path.join(tmp, "mglu3.json")
            arq_ibov = os.path.join(tmp, "bvsp.json")
            r_ativo = b3_cotacoes.serie_historica("MGLU3", 252, fetch=f_ativo, agora=AGORA, salvar_em=arq_ativo)
            r_ibov = b3_cotacoes.serie_historica("^BVSP", 252, fetch=f_ibov, agora=AGORA, salvar_em=arq_ibov)

            self.assertIn("MGLU3.SA", f_ativo.chamadas[0])
            self.assertIn("%5EBVSP", f_ibov.chamadas[0])
            self.assertEqual(r_ativo["pregoes_obtidos"], 252)
            self.assertEqual(len(r_ativo["serie"]), 252)
            self.assertEqual(set(r_ativo["serie"][0].keys()), {"data", "fechamento", "volume"})
            self.assertEqual(r_ativo["ultima_cotacao"]["horario"], "17:00:00")
            self.assertIn("Yahoo Finance", r_ativo["ultima_cotacao"]["fonte"])

            # Compatibilidade direta com ler_serie_arquivo e quant_engine
            s_ativo = ler_serie_arquivo(arq_ativo)
            s_ibov = ler_serie_arquivo(arq_ibov)
            self.assertEqual(len(s_ativo), 252)
            rsi = quant_engine.rsi(s_ativo)
            beta = quant_engine.beta(s_ativo, s_ibov, janela=251)
            self.assertEqual(rsi["motor"], "quant_engine")
            self.assertEqual(beta["motor"], "quant_engine")

    @requer_jsonschema
    def test_it01_evidencia_b3_valida_no_schema(self):
        r = b3_cotacoes.serie_historica("PETR4", 252, fetch=fake(yahoo_fixture("PETR4.SA")), agora=AGORA)
        self.assertEqual(validar_schema(r["evidencia"], "schemas/evidencia.schema.json"), [])
        u = b3_cotacoes.ultima_cotacao("VALE3", fetch=fake(yahoo_fixture("VALE3.SA", n_pregoes=5)), agora=AGORA)
        self.assertEqual(validar_schema(u["evidencia"], "schemas/evidencia.schema.json"), [])

    def test_it02_rejeita_cotacao_sem_timestamp_e_divergente_sem_timestamp(self):
        sem_ts = yahoo_fixture("MGLU3.SA", n_pregoes=10, preco_atual=10.0, market_time=None)
        with self.assertRaises(ConectorErro) as ctx:
            b3_cotacoes.ultima_cotacao("MGLU3", fetch=fake(sem_ts), agora=AGORA)
        self.assertIn("timestamp", str(ctx.exception).lower())

        divergente_sem_ts = yahoo_fixture("MGLU3.SA", n_pregoes=10, preco_atual=50.0, market_time=None)
        with self.assertRaises(ConectorErro) as ctx2:
            b3_cotacoes.ultima_cotacao("MGLU3", fetch=fake(divergente_sem_ts), agora=AGORA)
        self.assertIn("divergente", str(ctx2.exception).lower())

    def test_it02_menos_pregoes_avisa_e_payload_invalido_falha(self):
        r = b3_cotacoes.serie_historica("MGLU3", 252, fetch=fake(yahoo_fixture("MGLU3.SA", n_pregoes=30)), agora=AGORA)
        self.assertIn("menos_pregoes_que_solicitado", r["avisos"])
        for corpo in ("texto", "{}", '{"chart": {"error": {"description": "Not Found"}}}'):
            with self.assertRaises(ConectorErro, msg=corpo):
                b3_cotacoes.serie_historica("MGLU3", 252, fetch=fake(corpo), agora=AGORA)
        with self.assertRaises(DadoInsuficiente):
            b3_cotacoes.serie_historica("MGLU3", 252, fetch=fake('{"chart": {"result": [], "error": null}}'), agora=AGORA)

    def test_it01_cli_b3_executa_offline(self):
        import contextlib
        from engines.cli import main

        buf = io.StringIO()
        with mock.patch("engines.connectors.b3_cotacoes.fetch_http", side_effect=fake(yahoo_fixture("MGLU3.SA"))):
            with contextlib.redirect_stdout(buf):
                cod = main(["b3", "--ticker", "MGLU3", "--pregoes", "252"])
        self.assertEqual(cod, 0)
        res = json.loads(buf.getvalue())
        self.assertEqual(res["ticker"], "MGLU3")
        self.assertEqual(res["pregoes_obtidos"], 252)
        self.assertIn("ultima_cotacao", res)


RSS_FIXTURE_A = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Portal A</title>
  <item>
    <title><![CDATA[<b>Copom</b> mantém Selic e cita cenário fiscal (Reuters)]]></title>
    <link>https://portala.com.br/copom-selic</link>
    <pubDate>Sun, 06 Dec 2026 12:00:00 +0000</pubDate>
    <description><![CDATA[<script>alert(1)</script><p>Decisão unânime segundo a Reuters. Clique aqui para assinar o relatório gratuito.</p>]]></description>
  </item>
  <item>
    <title>Magazine Luiza (MGLU3) divulga expansão logística</title>
    <link>https://portala.com.br/mglu3-logistica</link>
    <pubDate>Sun, 06 Dec 2026 10:00:00 +0000</pubDate>
    <description>Nova malha de entregas da Magalu reduz prazo no Sudeste. Por Agência Brasil.</description>
  </item>
  <item>
    <title>Balanço antigo de 2024 da empresa X</title>
    <link>https://portala.com.br/balanco-2024</link>
    <pubDate>Fri, 15 Nov 2024 12:00:00 +0000</pubDate>
    <description>Fato antigo que não pode entrar no radar de hoje.</description>
  </item>
  <item>
    <title>Notícia sem data de publicação</title>
    <link>https://portala.com.br/sem-data</link>
    <description>Item sem pubDate deve ser descartado.</description>
  </item>
  <item>
    <title>Conteúdo Patrocinado: ganhe renda extra na bolsa</title>
    <link>https://portala.com.br/publi</link>
    <pubDate>Sun, 06 Dec 2026 13:00:00 +0000</pubDate>
    <description>Publicidade de curso gratuito.</description>
  </item>
</channel></rss>"""

RSS_FIXTURE_B = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>Portal B</title>
  <item>
    <title>Banco Central mantém juros básicos — Reuters</title>
    <link>https://portalb.com.br/bc-juros</link>
    <pubDate>Sun, 06 Dec 2026 12:30:00 +0000</pubDate>
    <description>Mesma nota da agência Reuters republicada em outro portal.</description>
  </item>
</channel></rss>"""


class NoticiasFeed(unittest.TestCase):
    def test_it01_coleta_sanitiza_descarta_antigas_sem_data_e_anuncios(self):
        mapa = {
            "https://portala.com.br/feed": RSS_FIXTURE_A.encode("utf-8"),
            "https://portalb.com.br/feed": RSS_FIXTURE_B.encode("utf-8"),
        }
        feeds = [
            {"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"},
            {"nome": "Portal B", "url": "https://portalb.com.br/feed", "tipo_fonte": "imprensa"},
        ]
        res = noticias_feed.coletar_noticias(feeds=feeds, janela_horas=24, fetch=lambda u: mapa[u], agora=AGORA)
        self.assertEqual(res["total_lidas"], 6)
        self.assertEqual(res["total_selecionadas"], 3)
        self.assertEqual(res["descartados"]["fora_da_janela"], 1)
        self.assertEqual(res["descartados"]["sem_data"], 1)
        self.assertEqual(res["descartados"]["anuncio_patrocinado"], 1)

        # Sanitização removeu <script>, <b> e banner promocional
        titulos = [n["titulo"] for n in res["noticias"]]
        resumos = " ".join(n["resumo"] for n in res["noticias"])
        self.assertFalse(any("<" in t for t in titulos))
        self.assertNotIn("alert(1)", resumos)
        self.assertNotIn("Clique aqui", resumos)

        # Republicações da Reuters caem no mesmo grupo_origem -> source_validator detecta 2 grupos (reuters + agencia_brasil)
        val = source_validator.validar_fontes(res["evidencias"], AGORA, "noticia", janela_horas=24)["valor"]
        self.assertEqual(val["fontes_validas"], 3)
        self.assertEqual(val["grupos_independentes"], 2)
        self.assertIn("reuters", val["grupos"])
        self.assertEqual(len(val["grupos"]["reuters"]), 2)
        self.assertEqual(val["atualidade"], 3)

    def test_it01_filtro_por_ticker(self):
        feeds = [{"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"}]
        res = noticias_feed.coletar_noticias(
            feeds=feeds, janela_horas=24, ticker="MGLU3", fetch=fake(RSS_FIXTURE_A), agora=AGORA
        )
        self.assertEqual(res["total_selecionadas"], 1)
        self.assertIn("MGLU3", res["noticias"][0]["titulo"])

    @requer_jsonschema
    def test_it01_evidencias_noticias_validam_no_schema(self):
        feeds = [{"nome": "Portal A", "url": "https://portala.com.br/feed", "tipo_fonte": "imprensa_especializada"}]
        res = noticias_feed.coletar_noticias(feeds=feeds, janela_horas=24, fetch=fake(RSS_FIXTURE_A), agora=AGORA)
        for ev in res["evidencias"]:
            self.assertEqual(validar_schema(ev, "schemas/evidencia.schema.json"), [])

    def test_it02_source_validator_falha_atualidade_acima_da_janela_horas(self):
        ev_antiga = [{
            "id": "S1",
            "tipo_fonte": "imprensa_especializada",
            "origem": "https://exemplo.com/noticia-velha",
            "publicado_em": "2026-12-03",
            "capturado_em": "2026-12-06T15:00:00+00:00",
            "periodo_referencia": "2026-12-03T10:00:00+00:00",
            "grupo_origem": "reuters",
        }]
        r = source_validator.validar_fontes(ev_antiga, AGORA, "noticia", janela_horas=24)
        self.assertEqual(r["valor"]["atualidade"], 0)
        self.assertIn("fora_da_janela_horas:S1", r["avisos"])
        with self.assertRaises(FonteInvalida):
            source_validator.validar_fontes(ev_antiga, AGORA, "noticia", estrito=True, janela_horas=24)

    def test_it01_feed_gzip_cabecalhos_rss_e_lista_ampliada(self):
        import gzip

        self.assertIn("application/rss+xml", noticias_feed.HEADERS_RSS["Accept"])
        self.assertTrue(noticias_feed.HEADERS_RSS["User-Agent"])
        nomes = {f["nome"] for f in noticias_feed.FEEDS_PADRAO}
        self.assertGreaterEqual(len(noticias_feed.FEEDS_PADRAO), 6)
        self.assertTrue({"InfoMoney", "Agência Brasil Economia", "G1 Economia", "Valor Investe"} <= nomes)

        comprimido = gzip.compress(RSS_FIXTURE_A.encode("utf-8"))
        feeds = [{"nome": "G1 Economia", "url": "https://g1.globo.com/rss/g1/economia/", "tipo_fonte": "imprensa"}]
        res = noticias_feed.coletar_noticias(feeds=feeds, janela_horas=24, fetch=lambda _u: comprimido, agora=AGORA)
        self.assertEqual(res["total_selecionadas"], 2)
        self.assertEqual(res["feeds_com_erro"], [])


if __name__ == "__main__":
    unittest.main()
