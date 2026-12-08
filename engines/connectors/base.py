"""Base dos conectores: busca HTTP injetável (testes usam respostas simuladas) e registro de evidência."""
from __future__ import annotations

import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

from ..common import CicloErro, obter_versao_produto

Fetcher = Callable[[str], bytes]
AGENTE = f"CICLO/{obter_versao_produto()} (+pesquisa; leitura de dados abertos)"


class ConectorErro(CicloErro):
    pass


def fetch_http(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise ConectorErro(f"HTTP {e.code} em {url}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ConectorErro(f"falha de rede em {url}: {e}") from e


def agora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def evidencia(id_: str, *, origem: str, grupo: str, titulo: str, publicado_em: str, capturado_em: datetime,
              periodo_referencia: str, unidade: str, metodologia: str, revisao: str) -> dict:
    """Registro compatível com schemas/evidencia.schema.json (fonte primária, grupo de origem do órgão)."""
    return {"id": id_, "tipo_fonte": "primaria", "origem": origem, "titulo": titulo, "publicado_em": publicado_em,
            "capturado_em": capturado_em.isoformat(), "periodo_referencia": periodo_referencia, "unidade": unidade,
            "metodologia": metodologia, "revisao": revisao, "grupo_origem": grupo, "encontrado": True}
