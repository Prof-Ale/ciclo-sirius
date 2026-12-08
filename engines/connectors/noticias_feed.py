"""Coletor de notícias financeiras (RSS/Atom) com sanitização rigorosa e trava temporal.

Usa apenas a biblioteca padrão do Python (urllib.request, xml.etree.ElementTree, html, re, datetime, email.utils).
Descarta automaticamente itens sem data/hora válida, fora da janela temporal configurada ou patrocinados/anúncios,
e mapeia `grupo_origem` pela agência/fonte original para detecção de republicações pelo `source_validator`.
"""
from __future__ import annotations

import email.utils
import gzip
import html
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..common import json_seguro, obter_versao_produto, parse_datetime
from .base import ConectorErro, Fetcher, agora_utc, evidencia, fetch_http as _base_fetch_http

fetch_http = _base_fetch_http

FUSO_BRT = timezone(timedelta(hours=-3))

HEADERS_RSS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        f"(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 CICLO/{obter_versao_produto()}"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
    "Accept-Encoding": "gzip, identity",
}

FEEDS_PADRAO: list[dict[str, str]] = [
    {"nome": "InfoMoney", "url": "https://www.infomoney.com.br/feed/", "tipo_fonte": "imprensa_especializada"},
    {"nome": "Agência Brasil Economia", "url": "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml", "tipo_fonte": "imprensa_especializada"},
    {"nome": "G1 Economia", "url": "https://g1.globo.com/rss/g1/economia/", "tipo_fonte": "imprensa"},
    {"nome": "Valor Investe", "url": "https://valorinveste.globo.com/rss/valorinveste/", "tipo_fonte": "imprensa_especializada"},
    {"nome": "Estadão E-Investidor", "url": "https://einvestidor.estadao.com.br/feed/", "tipo_fonte": "imprensa_especializada"},
    {"nome": "Investing.com Brasil (Macro)", "url": "https://br.investing.com/rss/news.rss", "tipo_fonte": "imprensa_especializada"},
    {"nome": "Investing.com Brasil (Ações)", "url": "https://br.investing.com/rss/news_25.rss", "tipo_fonte": "imprensa_especializada"},
    {"nome": "Money Times", "url": "https://www.moneytimes.com.br/feed/", "tipo_fonte": "imprensa_especializada"},
]


def fetch_rss(url: str, timeout: int = 20) -> bytes:
    """Busca feed RSS/Atom com cabeçalhos compatíveis com portais e descompressão gzip automática."""
    req = urllib.request.Request(url, headers=HEADERS_RSS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            enc = (r.headers.get("Content-Encoding") or "").lower()
            if enc == "gzip" or raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return raw
    except urllib.error.HTTPError as e:
        raise ConectorErro(f"HTTP {e.code} em {url}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ConectorErro(f"falha de rede em {url}: {e}") from e

# Termos que indicam item puramente publicitário/patrocinado (descartado na coleta)
PADROES_ANUNCIO = re.compile(
    r"(?:\bconteudo\s+patrocinado\b|\bpublicidade\b|\badvertorial\b|\bbranded\s+content\b"
    r"|\bpublipost\b|\binforme\s+publicitario\b|\bespaco\s+patrocinado\b|\boferecimento\s*:)",
    re.IGNORECASE,
)

# Blocos promocionais/banners inline removidos do resumo
PADROES_BANNER_INLINE = re.compile(
    r"(?:clique\s+aqui\s+para\s+[^.!?\n]+[.!?]?|cadastre-se\s+[^.!?\n]+[.!?]?"
    r"|assine\s+ja\s*[^.!?\n]*[.!?]?|baixe\s+(?:gratis|gratuitamente)\s+[^.!?\n]+[.!?]?"
    r"|leia\s+tambem\s*:.*$|saiba\s+mais\s*:.*$|the\s+post\s+.+?\s+appeared\s+first\s+on\s+.+$)",
    re.IGNORECASE,
)

SCRIPT_STYLE_RE = re.compile(r"<(?:script|style|iframe|noscript)\b[^>]*>.*?</(?:script|style|iframe|noscript)>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")

# Mapeamento de agências/origens no texto ou domínio para `grupo_origem` canônico
AGENCIAS_TEXTO: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\breuters\b", re.I), "reuters"),
    (re.compile(r"\bbloomberg\b", re.I), "bloomberg"),
    (re.compile(r"\b(?:estadao\s+conteudo|estadao|broadcast|agencia\s+estado)\b", re.I), "estadao_broadcast"),
    (re.compile(r"\b(?:agencia\s+brasil|ebc)\b", re.I), "agencia_brasil"),
    (re.compile(r"\b(?:valor\s+economico|valor\s+investe|valor\s+pro)\b", re.I), "valor_economico"),
    (re.compile(r"\b(?:folhapress|folha\s+de\s+s\.?\s*paulo)\b", re.I), "folha"),
    (re.compile(r"\b(?:dow\s+jones|wall\s+street\s+journal|wsj)\b", re.I), "dow_jones"),
    (re.compile(r"\b(?:financial\s+times)\b", re.I), "financial_times"),
    (re.compile(r"\b(?:associated\s+press)\b", re.I), "associated_press"),
    (re.compile(r"\b(?:comissao\s+de\s+valores\s+mobiliarios|cvm)\b", re.I), "cvm"),
    (re.compile(r"\b(?:banco\s+central\s+do\s+brasil)\b", re.I), "bcb"),
    (re.compile(r"\binfomoney\b", re.I), "infomoney"),
]

DOMINIOS_GRUPO: dict[str, str] = {
    "infomoney.com.br": "infomoney",
    "agenciabrasil.ebc.com.br": "agencia_brasil",
    "ebc.com.br": "agencia_brasil",
    "valor.globo.com": "valor_economico",
    "valorinveste.globo.com": "valor_economico",
    "g1.globo.com": "globo",
    "oglobo.globo.com": "globo",
    "estadao.com.br": "estadao_broadcast",
    "einvestidor.estadao.com.br": "estadao_broadcast",
    "br.investing.com": "investing_com",
    "investing.com": "investing_com",
    "moneytimes.com.br": "money_times",
    "cnnbrasil.com.br": "cnn_brasil",
    "reuters.com": "reuters",
    "bloomberg.com": "bloomberg",
    "b3.com.br": "b3",
    "gov.br": "governo_br",
}

ALIASES_TICKER: dict[str, tuple[str, ...]] = {
    "MGLU3": ("mglu3", "magazine luiza", "magalu"),
    "PETR4": ("petr4", "petr3", "petrobras"),
    "PETR3": ("petr3", "petr4", "petrobras"),
    "VALE3": ("vale3", "vale s.a", "mineradora vale"),
    "ITUB4": ("itub4", "itau unibanco", "itaú"),
    "BBDC4": ("bbdc4", "bradesco"),
    "BBAS3": ("bbas3", "banco do brasil"),
    "WEGE3": ("wege3", "weg"),
    "ABEV3": ("abev3", "ambev"),
    "B3SA3": ("b3sa3", "bolsa brasileira"),
}


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def sanitizar_texto(bruto: str | None) -> str:
    """Remove scripts, estilos, tags HTML, entidades e blocos promocionais inline."""
    if not bruto:
        return ""
    limpo = SCRIPT_STYLE_RE.sub(" ", bruto)
    limpo = TAG_RE.sub(" ", limpo)
    limpo = html.unescape(limpo)
    limpo = PADROES_BANNER_INLINE.sub(" ", limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    return limpo


def _eh_anuncio(titulo: str, resumo: str, categorias: list[str]) -> bool:
    combinado = _sem_acento(" ".join([titulo, resumo, *categorias]))
    return bool(PADROES_ANUNCIO.search(combinado))


def parse_data_noticia(bruto: str | None) -> datetime | None:
    """Converte data RSS (RFC-2822) ou Atom (ISO-8601) para datetime aware em UTC. Retorna None se inválida."""
    if not bruto or not bruto.strip():
        return None
    s = bruto.strip()
    # 1. RFC-2822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    # 2. ISO-8601 (Atom published/updated)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def detectar_grupo_origem(titulo: str, resumo: str, autor: str, link: str, feed_url: str) -> str:
    """Identifica a agência/fonte original para evitar contagem duplicada de republicações."""
    amostra = _sem_acento(f"{autor} {titulo} {resumo}")
    for padrao, grupo in AGENCIAS_TEXTO:
        if padrao.search(amostra):
            return grupo
    for u in (link, feed_url):
        host = (urllib.parse.urlparse(u).hostname or "").lower().removeprefix("www.")
        if not host:
            continue
        for dom, grupo in DOMINIOS_GRUPO.items():
            if host == dom or host.endswith("." + dom):
                return grupo
        return re.sub(r"[^a-z0-9_]+", "_", host).strip("_") or "desconhecido"
    return "desconhecido"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _filho_texto(el: ET.Element, nomes: tuple[str, ...]) -> str:
    for child in el:
        if _local(child.tag) in nomes:
            txt = "".join(child.itertext()).strip()
            if txt:
                return txt
    return ""


def _link_item(el: ET.Element) -> str:
    for child in el:
        if _local(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            if href:
                return href
            txt = (child.text or "").strip()
            if txt:
                return txt
    return ""


def parse_feed_xml(corpo: bytes, feed_url: str, feed_nome: str = "", tipo_fonte: str = "imprensa_especializada") -> list[dict[str, Any]]:
    """Extrai itens brutos de um documento RSS 2.0 ou Atom (aceita payload comprimido em gzip)."""
    try:
        if corpo[:2] == b"\x1f\x8b":
            corpo = gzip.decompress(corpo)
        texto = corpo.decode("utf-8-sig", errors="replace").strip()
        root = ET.fromstring(texto)
    except (ET.ParseError, OSError) as e:
        raise ConectorErro(f"Feed XML inválido em {feed_url}: {e}") from e

    itens: list[dict[str, Any]] = []
    elementos = [el for el in root.iter() if _local(el.tag) in ("item", "entry")]
    for el in elementos:
        titulo_bruto = _filho_texto(el, ("title",))
        resumo_bruto = _filho_texto(el, ("description", "summary", "content", "encoded"))
        data_bruta = _filho_texto(el, ("pubdate", "published", "updated", "date"))
        autor_bruto = _filho_texto(el, ("creator", "author", "source"))
        cats = ["".join(c.itertext()).strip() for c in el if _local(c.tag) == "category"]
        link = _link_item(el)
        itens.append({
            "titulo_bruto": titulo_bruto,
            "resumo_bruto": resumo_bruto,
            "data_bruta": data_bruta,
            "autor": sanitizar_texto(autor_bruto),
            "categorias": [sanitizar_texto(c) for c in cats if c],
            "link": link or feed_url,
            "feed_url": feed_url,
            "feed_nome": feed_nome or feed_url,
            "tipo_fonte": tipo_fonte,
        })
    return itens


def _casa_ticker(titulo: str, resumo: str, ticker: str) -> bool:
    tk = ticker.strip().upper().removesuffix(".SA")
    alvo = _sem_acento(f"{titulo} {resumo}").lower()
    termos = ALIASES_TICKER.get(tk, (tk.lower(),))
    return any(re.search(rf"\b{re.escape(t)}\b", alvo) for t in termos)


def coletar_noticias(
    *,
    feeds: list[dict[str, str]] | None = None,
    janela_horas: float = 24.0,
    corte: str | datetime | None = None,
    ticker: str | None = None,
    limite: int = 30,
    fetch: Fetcher | None = None,
    agora: datetime | None = None,
    salvar_em: str | Path | None = None,
) -> dict[str, Any]:
    """Coleta, sanitiza e filtra notícias RSS/Atom com trava temporal obrigatória."""
    if janela_horas <= 0:
        raise ValueError("janela_horas deve ser positiva")

    cap = agora or agora_utc()
    if cap.tzinfo is None:
        cap = cap.replace(tzinfo=timezone.utc)
    cap_utc = cap.astimezone(timezone.utc)

    if corte is not None:
        ref_dt = parse_datetime(corte)
        if ref_dt.tzinfo is None:
            ref_dt = ref_dt.replace(tzinfo=FUSO_BRT)
        ref_utc = ref_dt.astimezone(timezone.utc)
    else:
        ref_utc = cap_utc

    inicio_utc = ref_utc - timedelta(hours=janela_horas)
    limite_futuro_utc = ref_utc + timedelta(minutes=5)

    lista_feeds = feeds if feeds is not None else FEEDS_PADRAO
    if fetch is not None:
        fn = fetch
    elif fetch_http is not _base_fetch_http:
        fn = fetch_http
    else:
        fn = fetch_rss

    descartados = {
        "sem_data": 0,
        "fora_da_janela": 0,
        "anuncio_patrocinado": 0,
        "sem_titulo": 0,
        "duplicado": 0,
        "fora_do_ticker": 0,
    }
    feeds_com_erro: list[dict[str, str]] = []
    coletadas: list[dict[str, Any]] = []
    vistos: set[str] = set()
    total_lidas = 0

    for fd in lista_feeds:
        url = fd["url"]
        nome = fd.get("nome", url)
        tipo_fonte = fd.get("tipo_fonte", "imprensa_especializada")
        try:
            brutos = parse_feed_xml(fn(url), url, nome, tipo_fonte)
        except ConectorErro as e:
            feeds_com_erro.append({"feed": nome, "url": url, "erro": str(e)})
            continue

        for item in brutos:
            total_lidas += 1
            titulo = sanitizar_texto(item["titulo_bruto"])
            resumo = sanitizar_texto(item["resumo_bruto"])
            if not titulo:
                descartados["sem_titulo"] += 1
                continue
            if _eh_anuncio(titulo, resumo, item["categorias"]):
                descartados["anuncio_patrocinado"] += 1
                continue
            dt_pub = parse_data_noticia(item["data_bruta"])
            if dt_pub is None:
                descartados["sem_data"] += 1
                continue
            if dt_pub < inicio_utc or dt_pub > limite_futuro_utc:
                descartados["fora_da_janela"] += 1
                continue
            if ticker and not _casa_ticker(titulo, resumo, ticker):
                descartados["fora_do_ticker"] += 1
                continue

            chave_dedup = _sem_acento(titulo).lower()
            if chave_dedup in vistos:
                descartados["duplicado"] += 1
                continue
            vistos.add(chave_dedup)

            grupo = detectar_grupo_origem(titulo, resumo, item["autor"], item["link"], url)
            dt_brt = dt_pub.astimezone(FUSO_BRT)
            coletadas.append({
                "titulo": titulo,
                "resumo": resumo[:400],
                "link": item["link"],
                "feed": nome,
                "tipo_fonte": tipo_fonte,
                "grupo_origem": grupo,
                "publicado_em": dt_brt.date().isoformat(),
                "publicado_em_iso": dt_brt.isoformat(timespec="seconds"),
                "_dt_utc": dt_pub,
            })

    coletadas.sort(key=lambda x: x["_dt_utc"], reverse=True)
    coletadas = coletadas[:limite]

    noticias: list[dict[str, Any]] = []
    evidencias: list[dict[str, Any]] = []
    for idx, n in enumerate(coletadas, start=1):
        sid = f"S{idx}"
        pub_data = min(n["publicado_em"], cap_utc.astimezone(FUSO_BRT).date().isoformat())
        ev = evidencia(
            sid,
            origem=n["link"],
            grupo=n["grupo_origem"],
            titulo=n["titulo"],
            publicado_em=pub_data,
            capturado_em=cap_utc,
            periodo_referencia=n["publicado_em_iso"],
            unidade="noticia",
            metodologia=f"RSS/Atom sanitizado ({n['feed']}); trava temporal de {janela_horas:g}h",
            revisao="manchete e resumo sujeitos a atualização pelo veículo; verificar fonte primária",
        )
        ev["tipo_fonte"] = n["tipo_fonte"]
        evidencias.append(ev)

        item_limpo = {k: v for k, v in n.items() if k != "_dt_utc"}
        item_limpo["id_evidencia"] = sid
        noticias.append(item_limpo)

    avisos: list[str] = []
    if feeds_com_erro:
        avisos.append("alguns_feeds_indisponiveis")
    if not noticias:
        avisos.append("nenhuma_noticia_na_janela")

    saida: dict[str, Any] = {
        "janela_horas": janela_horas,
        "referencia_utc": ref_utc.isoformat(timespec="seconds"),
        "inicio_janela_utc": inicio_utc.isoformat(timespec="seconds"),
        "ticker_filtro": ticker.upper() if ticker else None,
        "total_lidas": total_lidas,
        "total_selecionadas": len(noticias),
        "descartados": descartados,
        "feeds_consultados": len(lista_feeds),
        "feeds_com_erro": feeds_com_erro,
        "noticias": noticias,
        "evidencias": evidencias,
        "avisos": avisos,
    }
    if salvar_em is not None:
        destino = Path(salvar_em)
        destino.parent.mkdir(parents=True, exist_ok=True)
        with open(destino, "w", encoding="utf-8") as f:
            json.dump(json_seguro(saida), f, ensure_ascii=False, indent=2)
        saida["arquivo"] = str(destino)
    return saida
