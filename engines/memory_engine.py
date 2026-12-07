"""Memória local em SQLite. Fichas são IMUTÁVEIS: cada gravação cria uma nova versão e o histórico é preservado
(gatilhos do banco bloqueiam UPDATE e DELETE). Aprendizado é só PROPOSTA; aplicar exige decisão humana registrada."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from .audit_engine import auditar_ficha
from .common import FichaInvalida, envelope, json_seguro, parse_data

MOTOR = "memory_engine"
PROIBIDAS = {"senha", "password", "token", "api_key", "apikey", "secret", "chave_api", "cpf"}
RESULTADOS = {"confirmada", "refutada", "parcial", "inconclusiva"}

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
"""
for _t in ("fichas", "resultados_previsao", "propostas", "decisoes"):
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

    def _linha(self, r) -> dict:
        return {"ticker": r[0], "versao": r[1], "data_analise": r[2], "estado": r[3], "confianca": r[4],
                "ficha": json.loads(r[5]), "sha256": r[6], "gravado_em": r[7]}

    _COLS = "ticker,versao,data_analise,estado,confianca,json,sha256,gravado_em"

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
