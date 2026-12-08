"""Tipos, erros e envelope comum dos motores (contrato schemas/resultado_motor.schema.json)."""
from __future__ import annotations

import csv
import io
import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

VERSAO = "1.0.0"
VERSAO_MOTORES = VERSAO
_ROOT_PROJETO = Path(__file__).resolve().parent.parent
MOTORES_ESTATISTICOS = ("quant_engine", "causal_engine")
LIMITE_AMOSTRA_PEQUENA = 59  # amostra <= 59 (menos de 60) exige o aviso


def obter_versao_produto(raiz: str | Path | None = None) -> str:
    """Lê a versão canônica do produto diretamente de versao.json (fonte única de verdade)."""
    base = Path(raiz) if raiz is not None else _ROOT_PROJETO
    arq = base / "versao.json"
    if arq.is_file():
        try:
            with open(arq, encoding="utf-8-sig") as f:
                dados = json.load(f)
            if isinstance(dados, dict) and dados.get("versao"):
                return str(dados["versao"]).strip()
        except (OSError, ValueError):
            pass
    return "0.0.0"


class CicloErro(Exception):
    """Erro de domínio. O CLI converte em JSON {"erro": ...}."""


class DadoInsuficiente(CicloErro):
    """Não há dado suficiente para calcular. Nunca preencher a lacuna."""


class SerieInvalida(CicloErro):
    """Série fora de ordem, duplicada, com valor não positivo ou não numérico."""


class LookaheadErro(CicloErro):
    """Há dado posterior à data de corte numa análise retrospectiva."""


class FonteInvalida(CicloErro):
    pass


class FichaInvalida(CicloErro):
    pass


class ModeloInvalido(CicloErro):
    pass


def parse_data(valor: Any) -> date:
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        try:
            return date.fromisoformat(valor[:10])
        except ValueError:
            pass
    raise SerieInvalida(f"data inválida: {valor!r} (use AAAA-MM-DD)")


def parse_datetime(valor: Any) -> datetime:
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, str):
        try:
            return datetime.fromisoformat(valor.replace("Z", "+00:00"))
        except ValueError:
            pass
    raise SerieInvalida(f"data/hora inválida: {valor!r}")


def envelope(motor: str, data_referencia: date | str, metodo: str, unidade: str, amostra: int,
             valor: Any, avisos: Iterable[str] = (), parametros: dict | None = None,
             leitura_simples: str | None = None, verificar_amostra_pequena: bool = True) -> dict:
    """Monta o envelope do contrato. Aviso de amostra pequena é automático nos motores estatísticos."""
    av = list(dict.fromkeys(avisos))
    if (verificar_amostra_pequena and motor in MOTORES_ESTATISTICOS
            and amostra <= LIMITE_AMOSTRA_PEQUENA and "amostra_pequena" not in av):
        av.append("amostra_pequena")
    out = {
        "motor": motor,
        "versao": VERSAO,
        "data_referencia": parse_data(data_referencia).isoformat(),
        "metodo": metodo,
        "unidade": unidade,
        "amostra": int(amostra),
        "valor": valor,
        "avisos": av,
    }
    if leitura_simples:
        out["leitura_simples"] = leitura_simples
    if parametros:
        out["parametros"] = json_seguro(parametros)
    return out


def json_seguro(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): json_seguro(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [json_seguro(v) for v in o]
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    return o


@dataclass
class Serie:
    datas: list[date]
    valores: list[float]
    avisos: list[str] = field(default_factory=list)
    nome: str = "serie"

    def __len__(self) -> int:
        return len(self.datas)

    @property
    def ultima_data(self) -> date:
        return self.datas[-1]


def montar_serie(entrada: Any, *, data_corte: date | str | None = None, nome: str = "serie",
                 positiva: bool = True, minimo: int = 2) -> Serie:
    """Valida e normaliza uma série. Aceita [(data, valor)], [{"data","fechamento"}] ou Serie.

    - datas estritamente crescentes (sem duplicata);
    - valores finitos (e > 0 quando positiva);
    - com data_corte: qualquer observação posterior provoca LookaheadErro (nunca é descartada em silêncio).
    """
    if isinstance(entrada, Serie):
        pares = list(zip(entrada.datas, entrada.valores))
    else:
        pares = []
        for item in entrada:
            if isinstance(item, dict):
                d = item.get("data")
                v = item.get("fechamento", item.get("valor", item.get("preco")))
            else:
                d, v = item[0], item[1]
            pares.append((parse_data(d), v))
    datas: list[date] = []
    valores: list[float] = []
    for d, v in pares:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise SerieInvalida(f"{nome}: valor não numérico em {d}: {v!r}")
        v = float(v)
        if math.isnan(v) or math.isinf(v):
            raise SerieInvalida(f"{nome}: valor não finito em {d}")
        if positiva and v <= 0:
            raise SerieInvalida(f"{nome}: valor não positivo em {d}: {v}")
        if datas and d <= datas[-1]:
            raise SerieInvalida(f"{nome}: datas fora de ordem ou duplicadas em {d}")
        datas.append(d)
        valores.append(v)
    if data_corte is not None:
        corte = parse_data(data_corte)
        pos = [d for d in datas if d > corte]
        if pos:
            raise LookaheadErro(
                f"{nome}: {len(pos)} observação(ões) posterior(es) à data de corte {corte} "
                f"(primeira: {pos[0]}). Em análise retrospectiva, remova o dado futuro antes de calcular.")
    if len(datas) < minimo:
        raise DadoInsuficiente(f"{nome}: {len(datas)} observação(ões); mínimo {minimo}")
    avisos = []
    if any((b - a).days > 7 for a, b in zip(datas, datas[1:])):
        avisos.append("buracos_na_serie")
    return Serie(datas, valores, avisos, nome)


def ler_serie_arquivo(caminho: str, **kw: Any) -> Serie:
    """Lê JSON ([[data, valor],...] ou [{"data":..,"fechamento":..}]) ou CSV (data,fechamento[,volume])."""
    with open(caminho, encoding="utf-8-sig") as f:
        texto = f.read()
    if texto.lstrip().startswith(("[", "{")):
        dados = json.loads(texto)
        if isinstance(dados, dict):
            dados = dados.get("serie", dados.get("dados", []))
        return montar_serie(dados, **kw)
    leitor = csv.reader(io.StringIO(texto), delimiter=";" if ";" in texto.splitlines()[0] else ",")
    linhas = list(leitor)
    if linhas and not _eh_data(linhas[0][0]):
        linhas = linhas[1:]
    pares = [(l[0].strip(), float(l[1].strip().replace(",", ".") if ";" in texto.splitlines()[0] else l[1]))
             for l in linhas if l]
    return montar_serie(pares, **kw)


def _eh_data(s: str) -> bool:
    try:
        date.fromisoformat(s.strip()[:10])
        return True
    except ValueError:
        return False


def retornos_simples(v: list[float]) -> list[float]:
    return [b / a - 1.0 for a, b in zip(v, v[1:])]


def retornos_log(v: list[float]) -> list[float]:
    return [math.log(b / a) for a, b in zip(v, v[1:])]


def media(x: list[float]) -> float:
    return math.fsum(x) / len(x)


def desvio_amostral(x: list[float]) -> float:
    if len(x) < 2:
        raise DadoInsuficiente("desvio-padrão exige ao menos 2 observações")
    m = media(x)
    return math.sqrt(math.fsum((a - m) ** 2 for a in x) / (len(x) - 1))


def regressao(y: list[float], x: list[float]) -> tuple[float, float, float, float]:
    """MQO de y sobre x. Retorna (alfa, beta, r2, desvio_residual com n-2 g.l.)."""
    n = len(x)
    if n != len(y) or n < 3:
        raise DadoInsuficiente("regressão exige ao menos 3 pares de observações")
    mx, my = media(x), media(y)
    sxx = math.fsum((a - mx) ** 2 for a in x)
    if sxx == 0:
        raise DadoInsuficiente("variância nula do regressor: beta indefinido")
    sxy = math.fsum((a - mx) * (b - my) for a, b in zip(x, y))
    beta = sxy / sxx
    alfa = my - beta * mx
    sst = math.fsum((b - my) ** 2 for b in y)
    sse = math.fsum((b - (alfa + beta * a)) ** 2 for a, b in zip(x, y))
    r2 = 1.0 - sse / sst if sst > 0 else 1.0
    sigma = math.sqrt(sse / (n - 2))
    return alfa, beta, r2, sigma
