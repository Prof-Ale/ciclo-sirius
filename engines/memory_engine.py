"""Memória local em SQLite. Fichas são IMUTÁVEIS: cada gravação cria uma nova versão e o histórico é preservado
(gatilhos do banco bloqueiam UPDATE e DELETE). Aprendizado é só PROPOSTA; aplicar exige decisão humana registrada."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, datetime, timezone
from typing import Any

from .audit_engine import auditar_ficha
from .common import FichaInvalida, envelope, json_seguro, obter_versao_produto, parse_data

MOTOR = "memory_engine"
PROIBIDAS = {"senha", "password", "token", "api_key", "apikey", "secret", "chave_api", "cpf"}
RESULTADOS = {"confirmada", "refutada", "parcial", "inconclusiva"}
DESFECHOS_PM = {"CONFIRMADA", "INVALIDADA", "EM_ANDAMENTO", "INCONCLUSIVA", "INSUFICIENTE"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS fichas(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL, versao INTEGER NOT NULL,
  data_analise TEXT NOT NULL, estado TEXT NOT NULL, confianca TEXT, json TEXT NOT NULL,
  sha256 TEXT NOT NULL, gravado_em TEXT NOT NULL, UNIQUE(ticker, versao));
CREATE TABLE IF NOT EXISTS resultados_previsao(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ticker TEXT NOT NULL, versao_ficha INTEGER NOT NULL,
  previsao_id TEXT NOT NULL, confianca_prevista TEXT NOT NULL, resultado TEXT NOT NULL,
  fonte TEXT NOT NULL, registrado_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS propostas(
  id INTEGER PRIMARY KEY AUTOINCREMENT, descricao TEXT NOT NULL, motivo TEXT NOT NULL, criada_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisoes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, proposta_id INTEGER NOT NULL, aprovada INTEGER NOT NULL,
  por TEXT NOT NULL, decidida_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS post_mortems(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ficha_id INTEGER NOT NULL, ticker TEXT NOT NULL,
  versao_ficha INTEGER NOT NULL, data_ficha TEXT NOT NULL, data_avaliacao TEXT NOT NULL,
  desfecho TEXT NOT NULL, preco_inicial REAL NOT NULL, preco_final REAL NOT NULL,
  variacao_pct REAL NOT NULL, drawdown_pos_pct REAL NOT NULL, resumo_json TEXT NOT NULL,
  registrado_em TEXT NOT NULL, UNIQUE(ficha_id, data_avaliacao));
"""
for _t in ("fichas", "resultados_previsao", "propostas", "decisoes", "post_mortems"):
    SCHEMA += (f"CREATE TRIGGER IF NOT EXISTS {_t}_no_update BEFORE UPDATE ON {_t} "
               f"BEGIN SELECT RAISE(ABORT,'registros são imutáveis: grave uma nova versão'); END;\n"
               f"CREATE TRIGGER IF NOT EXISTS {_t}_no_delete BEFORE DELETE ON {_t} "
               f"BEGIN SELECT RAISE(ABORT,'histórico não pode ser apagado'); END;\n")


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _varrer_credenciais(o: Any, caminho: str = "") -> None:
    if isinstance(o, dict):
        for k, v in o.items():
            if str(k).lower() in PROIBIDAS:
                raise FichaInvalida(f"campo proibido na ficha (credencial/dado sensível): {caminho}{k}")
            _varrer_credenciais(v, f"{caminho}{k}.")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            _varrer_credenciais(v, f"{caminho}{i}.")


class Memoria:
    def __init__(self, caminho: str = ":memory:", agora=_agora):
        self.con = sqlite3.connect(caminho)
        self.con.executescript(SCHEMA)
        try:
            self.con.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_post_mortems_ficha_data "
                "ON post_mortems(ficha_id, data_avaliacao)"
            )
            self.con.commit()
        except sqlite3.IntegrityError as exc:
            self.con.close()
            raise FichaInvalida(
                "Falha ao migrar índice único idx_post_mortems_ficha_data: existem registros duplicados "
                "(ficha_id, data_avaliacao) em post_mortems neste banco legado. "
                "Faça backup do arquivo .db e deduplice antes de prosseguir."
            ) from exc
        self._agora = agora

    def fechar(self) -> None:
        if getattr(self, "con", None) is not None:
            self.con.close()

    def __enter__(self) -> Memoria:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.fechar()

    # fichas ------------------------------------------------------------
    def gravar_ficha(self, ficha: dict, exigir_consistencia: bool = True) -> dict:
        for k in ("ativo", "data_analise", "estado"):
            if k not in ficha:
                raise FichaInvalida(f"ficha sem '{k}'")
        _varrer_credenciais(ficha)
        if exigir_consistencia:
            aud = auditar_ficha(ficha)["valor"]
            if not aud["consistente"]:
                raise FichaInvalida("ficha inconsistente, não gravada: " +
                                    "; ".join(a["mensagem"] for a in aud["achados"] if a["gravidade"] == "erro"))
        ticker = ficha["ativo"]["ticker"]
        parse_data(ficha["data_analise"])
        corpo = json.dumps(json_seguro(ficha), ensure_ascii=False, sort_keys=True)
        with self.con:
            v = self.con.execute("SELECT COALESCE(MAX(versao),0)+1 FROM fichas WHERE ticker=?", (ticker,)).fetchone()[0]
            self.con.execute(
                "INSERT INTO fichas(ticker,versao,data_analise,estado,confianca,json,sha256,gravado_em) VALUES(?,?,?,?,?,?,?,?)",
                (ticker, v, ficha["data_analise"], ficha["estado"], ficha.get("confianca"), corpo,
                 hashlib.sha256(corpo.encode()).hexdigest(), self._agora()))
        return {"ticker": ticker, "versao": v}

    def gravar_resumo_painel(
        self,
        *,
        ticker: str,
        cotacao_atual: float,
        data_cotacao: str | None = None,
        horario_cotacao: str | None = None,
        especialista: str = "auto",
        resumo: str = "",
        invalidacao: str = "",
        fonte_cotacao: str | None = None,
    ) -> dict:
        """Grava no SQLite um resumo provisório enviado pelo Painel Web Local (sempre estado PROVISÓRIO)."""
        tk = (ticker or "").strip().upper().removesuffix(".SA")
        if not tk:
            raise FichaInvalida("ticker é obrigatório para salvar no histórico")
        try:
            preco = float(cotacao_atual)
        except (TypeError, ValueError) as exc:
            raise FichaInvalida("cotacao_atual deve ser um número positivo") from exc
        if preco <= 0:
            raise FichaInvalida("cotacao_atual deve ser maior que zero")

        data_ref = parse_data(data_cotacao).isoformat() if data_cotacao else date.today().isoformat()
        esp = (especialista or "auto").strip() or "auto"
        tipo_ativo = "fii" if esp == "fiis" else ("etf" if esp == "etfs-bdrs" else "acao")
        texto_resumo = (resumo or "").strip() or f"Análise provisória de {tk} salva pelo Painel Local ({esp})."
        texto_inv = (invalidacao or "").strip() or (
            "Invalidar tese caso haja deterioração operacional nos demonstrativos CVM ou perda dos fundamentos observados."
        )
        ficha = {
            "versao_ciclo": obter_versao_produto(),
            "ativo": {"nome": tk, "ticker": tk, "tipo": tipo_ativo},
            "data_analise": data_ref,
            "modo": "completo",
            "nivel_autonomia": "N2",
            "estado": "PROVISÓRIO",
            "confianca": "baixa",
            "preco_referencia": {
                "valor": round(preco, 4),
                "data": data_ref,
                "horario": (horario_cotacao or "").strip() or "17:00",
                "fonte": fonte_cotacao or "Painel Web Local CICLO Sirius (Yahoo Finance — fonte secundária de mercado)",
                "fornecido_pelo_usuario": False,
            },
            "tese": {"texto": texto_resumo, "horizonte": "medio"},
            "afirmacoes": [],
            "previsoes": [],
            "catalisadores": [],
            "riscos": ["Análise provisória salva pelo painel; aguarda auditoria adversarial A1–A10 do agente."],
            "invalidacao": texto_inv,
            "contradicoes_abertas": [],
            "lacunas": ["Pendente de auditoria adversarial A1–A10 (ciclo-auditor)."],
            "rastro": {
                "buscas_usadas": 0,
                "orcamento_buscas": 30,
                "especialista": esp,
                "origem": "painel_local",
            },
            "historico": [{"data": data_ref, "resumo": f"Salvo pelo Painel Web Local ({esp})"}],
        }
        grav = self.gravar_ficha(ficha, exigir_consistencia=True)
        row = self.con.execute(
            "SELECT id, gravado_em FROM fichas WHERE ticker=? AND versao=?",
            (grav["ticker"], grav["versao"]),
        ).fetchone()
        return {
            "id": row[0] if row else None,
            "ticker": grav["ticker"],
            "versao": grav["versao"],
            "estado": "PROVISÓRIO",
            "data_analise": data_ref,
            "preco_referencia": round(preco, 4),
            "especialista": esp,
            "gravado_em": row[1] if row else None,
        }

    def _linha(self, r) -> dict:
        return {"ticker": r[0], "versao": r[1], "data_analise": r[2], "estado": r[3], "confianca": r[4],
                "ficha": json.loads(r[5]), "sha256": r[6], "gravado_em": r[7]}

    _COLS = "ticker,versao,data_analise,estado,confianca,json,sha256,gravado_em"

    def por_id(self, ficha_id: int) -> dict | None:
        r = self.con.execute(f"SELECT id,{self._COLS} FROM fichas WHERE id=?", (int(ficha_id),)).fetchone()
        if not r:
            return None
        out = self._linha(r[1:])
        out["id"] = r[0]
        return out

    def listar_fichas(self, limite: int = 50) -> list[dict]:
        rs = self.con.execute(
            f"SELECT id,{self._COLS} FROM fichas ORDER BY id DESC LIMIT ?", (int(limite),)
        ).fetchall()
        out = []
        for r in rs:
            d = self._linha(r[1:])
            out.append({
                "id": r[0],
                "ticker": d["ticker"],
                "versao": d["versao"],
                "data_analise": d["data_analise"],
                "estado": d["estado"],
                "confianca": d["confianca"],
                "preco_referencia": (d["ficha"].get("preco_referencia") or {}).get("valor"),
                "tese": (d["ficha"].get("tese") or {}).get("texto", ""),
                "gravado_em": d["gravado_em"],
            })
        return out

    def listar_post_mortems(self, ticker: str | None = None) -> list[dict]:
        if ticker:
            rs = self.con.execute(
                "SELECT id,ficha_id,ticker,versao_ficha,data_ficha,data_avaliacao,desfecho,"
                "preco_inicial,preco_final,variacao_pct,drawdown_pos_pct,resumo_json,registrado_em "
                "FROM post_mortems WHERE ticker=? ORDER BY id DESC", (ticker.upper(),)
            ).fetchall()
        else:
            rs = self.con.execute(
                "SELECT id,ficha_id,ticker,versao_ficha,data_ficha,data_avaliacao,desfecho,"
                "preco_inicial,preco_final,variacao_pct,drawdown_pos_pct,resumo_json,registrado_em "
                "FROM post_mortems ORDER BY id DESC"
            ).fetchall()
        return [{
            "id": r[0], "ficha_id": r[1], "ticker": r[2], "versao_ficha": r[3],
            "data_ficha": r[4], "data_avaliacao": r[5], "desfecho": r[6],
            "preco_inicial": r[7], "preco_final": r[8], "variacao_pct": r[9],
            "drawdown_pos_pct": r[10], "resumo": json.loads(r[11]), "registrado_em": r[12],
        } for r in rs]

    def avaliar_post_mortem(
        self,
        *,
        ficha_id: int | None = None,
        ticker: str | None = None,
        serie_cotacoes: list[dict] | None = None,
        fetch_b3=None,
        desfecho_forcado: str | None = None,
        motivo_desfecho: str | None = None,
        pregoes: int = 252,
        forcar: bool = False,
    ) -> dict:
        """Avalia uma ficha salva sem viés retrospectivo usando apenas cotações com data > data_ficha (idempotente)."""
        from . import quant_engine
        from .connectors import b3_cotacoes

        if ficha_id is not None:
            reg = self.por_id(ficha_id)
        elif ticker:
            r = self.con.execute(
                f"SELECT id,{self._COLS} FROM fichas WHERE UPPER(ticker)=UPPER(?) ORDER BY versao DESC LIMIT 1",
                (ticker.strip(),),
            ).fetchone()
            if r:
                reg = self._linha(r[1:])
                reg["id"] = r[0]
            else:
                reg = None
        else:
            raise FichaInvalida("informe ficha_id ou ticker para avaliar pós-mortem")

        if not reg:
            raise FichaInvalida("ficha não encontrada na memória local")

        ficha = reg["ficha"]
        tk = reg["ticker"]
        data_ficha = parse_data(reg["data_analise"]).isoformat()
        pr = ficha.get("preco_referencia") or {}
        val_pr = pr.get("valor")
        preco_ref = float(val_pr) if isinstance(val_pr, (int, float)) and not isinstance(val_pr, bool) and val_pr > 0 else None

        if preco_ref is None:
            return {
                "ficha_id": reg["id"],
                "ticker": tk,
                "versao_ficha": reg["versao"],
                "estado": "INSUFICIENTE",
                "desfecho": "INSUFICIENTE",
                "motivo": (
                    "Ficha original sem preço de referência registrado; "
                    "avaliação de retorno bloqueada para evitar viés retrospectivo"
                ),
                "previsto": {
                    "data_analise": data_ficha,
                    "estado_original": reg["estado"],
                    "confianca_original": reg["confianca"],
                    "preco_referencia": None,
                    "tese": (ficha.get("tese") or {}).get("texto", ""),
                    "horizonte": (ficha.get("tese") or {}).get("horizonte", ""),
                    "invalidacao": ficha.get("invalidacao", ""),
                    "previsoes": ficha.get("previsoes") or [],
                },
                "realizado": None,
                "aviso_metodologico": (
                    "Avaliação bloqueada: ficha original sem preço de referência válido (> 0). "
                    "Não é permitido inferir preço inicial a partir de cotações posteriores."
                ),
                "post_mortem_id": None,
                "reutilizado": False,
            }

        if serie_cotacoes is None:
            b3_res = b3_cotacoes.serie_historica(tk, pregoes, fetch=fetch_b3)
            serie_bruta = b3_res["serie"]
            fonte_cot = b3_res["ultima_cotacao"]["fonte"]
        else:
            serie_bruta = serie_cotacoes
            fonte_cot = "série fornecida"

        # Apenas observações estritamente posteriores à data da ficha (data > data_ficha), sem contaminação intradiária
        pos = []
        for item in serie_bruta:
            if isinstance(item, dict):
                d_iso = parse_data(item["data"]).isoformat()
                v = float(item.get("fechamento", item.get("valor")))
            else:
                d_iso = parse_data(item[0]).isoformat()
                v = float(item[1])
            if d_iso > data_ficha:
                pos.append((d_iso, v))
        pos.sort(key=lambda x: x[0])

        if not pos:
            data_aval = data_ficha
            preco_final = preco_ref
            variacao_pct = 0.0
            max_p, max_d = preco_ref, data_ficha
            min_p, min_d = preco_ref, data_ficha
            dd_pct, dd_pico, dd_vale = 0.0, data_ficha, data_ficha
            pregoes_pos = 0
        else:
            data_aval = pos[-1][0]
            preco_final = pos[-1][1]
            variacao_pct = (preco_final / preco_ref - 1.0) * 100.0
            max_d, max_p = max(pos, key=lambda x: x[1])
            min_d, min_p = min(pos, key=lambda x: x[1])
            pregoes_pos = len(pos)
            serie_dd = [(data_ficha, preco_ref)] + pos
            dd_val = quant_engine.drawdown_maximo(serie_dd)["valor"]
            dd_pct, dd_pico, dd_vale = dd_val["drawdown_pct"], dd_val["pico"], dd_val["vale"]

        # Idempotência: se já existe avaliação para (ficha_id, data_avaliacao) e forcar=False, retorna sem duplicar
        if not forcar and not desfecho_forcado:
            existente = self.con.execute(
                "SELECT id, resumo_json FROM post_mortems WHERE ficha_id=? AND data_avaliacao=? ORDER BY id DESC LIMIT 1",
                (reg["id"], data_aval),
            ).fetchone()
            if existente:
                res_exist = json.loads(existente[1])
                res_exist["post_mortem_id"] = existente[0]
                res_exist["reutilizado"] = True
                return res_exist

        # Determinação transparente do desfecho (nunca reescreve a ficha original)
        previsoes = ficha.get("previsoes") or []
        prazos_vencidos = [p for p in previsoes if parse_data(p["data_verificacao"]).isoformat() <= data_aval]
        if desfecho_forcado:
            desfecho = desfecho_forcado.upper()
            if desfecho not in DESFECHOS_PM:
                raise FichaInvalida(f"desfecho inválido: {desfecho_forcado}")
            motivo = motivo_desfecho or "desfecho registrado explicitamente na auditoria"
        elif pregoes_pos < 1:
            desfecho = "EM_ANDAMENTO"
            motivo = "ainda não há pregões estritamente posteriores à data da ficha"
        elif dd_pct <= -30.0 and variacao_pct <= -20.0:
            desfecho = "INVALIDADA"
            motivo = f"queda severa pós-ficha (variação {variacao_pct:.1f}%, drawdown {dd_pct:.1f}%), sinalizando revisão/invalidação da tese"
        elif previsoes and not prazos_vencidos:
            desfecho = "EM_ANDAMENTO"
            motivo = "nenhuma previsão testável da ficha atingiu ainda sua data de verificação"
        elif prazos_vencidos:
            desfecho = "INCONCLUSIVA"
            motivo = "prazo de previsão atingido; variação de preço sozinha não valida processo — confirmar métricas operacionais em balanço"
        else:
            desfecho = "EM_ANDAMENTO"
            motivo = "ficha em acompanhamento; registrar resultado objetivo das previsões para concluir"

        comparativo = {
            "ficha_id": reg["id"],
            "ticker": tk,
            "versao_ficha": reg["versao"],
            "previsto": {
                "data_analise": data_ficha,
                "estado_original": reg["estado"],
                "confianca_original": reg["confianca"],
                "preco_referencia": preco_ref,
                "tese": (ficha.get("tese") or {}).get("texto", ""),
                "horizonte": (ficha.get("tese") or {}).get("horizonte", ""),
                "invalidacao": ficha.get("invalidacao", ""),
                "previsoes": previsoes,
            },
            "realizado": {
                "data_avaliacao": data_aval,
                "pregoes_posteriores": pregoes_pos,
                "preco_final": preco_final,
                "variacao_acumulada_pct": round(variacao_pct, 4),
                "maxima_periodo": {"valor": max_p, "data": max_d},
                "minima_periodo": {"valor": min_p, "data": min_d},
                "drawdown_posterior": {"drawdown_pct": round(dd_pct, 4), "pico": dd_pico, "vale": dd_vale},
                "fonte_cotacoes": fonte_cot,
            },
            "desfecho": desfecho,
            "motivo": motivo,
            "aviso_metodologico": (
                "Avaliação feita estritamente com o que a ficha registrava na data original e cotações com data > data_ficha "
                "(sem viés retrospectivo nem contaminação intradiária). Variação de preço isolada não valida nem invalida o processo."
            ),
        }

        corpo_pm = json.dumps(json_seguro(comparativo), ensure_ascii=False, sort_keys=True)
        try:
            with self.con:
                cur = self.con.execute(
                    "INSERT INTO post_mortems(ficha_id,ticker,versao_ficha,data_ficha,data_avaliacao,desfecho,"
                    "preco_inicial,preco_final,variacao_pct,drawdown_pos_pct,resumo_json,registrado_em) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (reg["id"], tk, reg["versao"], data_ficha, data_aval, desfecho,
                     preco_ref, preco_final, variacao_pct, dd_pct, corpo_pm, self._agora()),
                )
            comparativo["post_mortem_id"] = cur.lastrowid
            comparativo["reutilizado"] = False
            return comparativo
        except sqlite3.IntegrityError:
            existente = self.con.execute(
                "SELECT id, resumo_json FROM post_mortems WHERE ficha_id=? AND data_avaliacao=? ORDER BY id DESC LIMIT 1",
                (reg["id"], data_aval),
            ).fetchone()
            if existente:
                res_exist = json.loads(existente[1])
                res_exist["post_mortem_id"] = existente[0]
                res_exist["reutilizado"] = True
                return res_exist
            raise

    def ultima(self, ticker: str) -> dict | None:
        r = self.con.execute(f"SELECT {self._COLS} FROM fichas WHERE ticker=? ORDER BY versao DESC LIMIT 1",
                             (ticker,)).fetchone()
        return self._linha(r) if r else None

    def versao(self, ticker: str, n: int) -> dict | None:
        r = self.con.execute(f"SELECT {self._COLS} FROM fichas WHERE ticker=? AND versao=?", (ticker, n)).fetchone()
        return self._linha(r) if r else None

    def historico(self, ticker: str) -> list[dict]:
        rs = self.con.execute(f"SELECT {self._COLS} FROM fichas WHERE ticker=? ORDER BY versao", (ticker,)).fetchall()
        return [{k: x[k] for k in ("versao", "data_analise", "estado", "confianca", "sha256", "gravado_em")}
                for x in map(self._linha, rs)]

    def integridade(self) -> list[str]:
        """Recalcula o hash de cada ficha. Retorna as versões adulteradas (vazio = íntegro)."""
        ruins = []
        for t, v, j, h in self.con.execute("SELECT ticker,versao,json,sha256 FROM fichas"):
            if hashlib.sha256(j.encode()).hexdigest() != h:
                ruins.append(f"{t} v{v}")
        return ruins

    # previsões e calibração -------------------------------------------
    def registrar_resultado(self, ticker: str, versao_ficha: int, previsao_id: str, resultado: str, fonte: str) -> None:
        if resultado not in RESULTADOS:
            raise FichaInvalida(f"resultado inválido: {resultado}")
        if not fonte.strip():
            raise FichaInvalida("resultado de previsão exige fonte")
        f = self.versao(ticker, versao_ficha)
        if not f:
            raise FichaInvalida("ficha inexistente")
        prev = next((p for p in f["ficha"].get("previsoes", []) if p["id"] == previsao_id), None)
        if not prev:
            raise FichaInvalida("previsão inexistente na ficha")
        with self.con:
            self.con.execute(
                "INSERT INTO resultados_previsao(ticker,versao_ficha,previsao_id,confianca_prevista,resultado,fonte,registrado_em)"
                " VALUES(?,?,?,?,?,?,?)",
                (ticker, versao_ficha, previsao_id, prev["confianca_prevista"], resultado, fonte, self._agora()))

    def calibracao(self, data_referencia: Any) -> dict:
        """Previsões verificadas por confiança prevista. O último resultado registrado de cada previsão vale."""
        rs = self.con.execute(
            "SELECT confianca_prevista,resultado FROM resultados_previsao r WHERE id=("
            "SELECT MAX(id) FROM resultados_previsao x WHERE x.ticker=r.ticker AND x.versao_ficha=r.versao_ficha "
            "AND x.previsao_id=r.previsao_id)").fetchall()
        por: dict[str, dict] = {}
        for conf, res in rs:
            if res == "inconclusiva":
                continue
            d = por.setdefault(conf, {"n": 0, "confirmadas": 0, "refutadas": 0, "parciais": 0})
            d["n"] += 1
            d[{"confirmada": "confirmadas", "refutada": "refutadas", "parcial": "parciais"}[res]] += 1
        av = []
        for conf, d in por.items():
            d["taxa_confirmacao"] = (d["confirmadas"] + 0.5 * d["parciais"]) / d["n"]
            if d["n"] < 30:
                av.append(f"sem_meta_antes_de_30_previsoes:{conf}")
        total = sum(d["n"] for d in por.values())
        return envelope(MOTOR, data_referencia, "previsões verificadas por confiança prevista (parcial vale 0,5)",
                        "previsões", total, por, av)

    # propostas de ajuste (nunca aplicadas por este motor) ------------
    def propor_ajuste(self, descricao: str, motivo: str) -> int:
        with self.con:
            cur = self.con.execute("INSERT INTO propostas(descricao,motivo,criada_em) VALUES(?,?,?)",
                                   (descricao, motivo, self._agora()))
        return cur.lastrowid

    def decidir(self, proposta_id: int, aprovada: bool, por: str) -> None:
        if not por.strip():
            raise FichaInvalida("decisão exige identificação de quem decidiu")
        with self.con:
            self.con.execute("INSERT INTO decisoes(proposta_id,aprovada,por,decidida_em) VALUES(?,?,?,?)",
                             (proposta_id, int(aprovada), por, self._agora()))

    def propostas(self) -> list[dict]:
        rs = self.con.execute(
            "SELECT p.id,p.descricao,p.motivo,p.criada_em,d.aprovada,d.por FROM propostas p "
            "LEFT JOIN decisoes d ON d.proposta_id=p.id AND d.id=(SELECT MAX(id) FROM decisoes WHERE proposta_id=p.id)"
        ).fetchall()
        return [{"id": r[0], "descricao": r[1], "motivo": r[2], "criada_em": r[3],
                 "status": "pendente" if r[4] is None else ("aprovada" if r[4] else "rejeitada"), "por": r[5]}
                for r in rs]
