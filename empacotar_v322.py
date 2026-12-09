#!/usr/bin/env python3
"""Gera o pacote distribuível CICLO-3.2.2-Pacote-Completo.zip com validação obrigatória e manifesto SHA-256.

Preserva baselines anteriores (3.2 e 3.2.1) completamente intactas na raiz.
Falha imediatamente com código != 0 se qualquer diretório ou arquivo obrigatório estiver ausente
ou se a conferência pós-empacotamento (`testzip()` + SHA-256 do manifesto) detectar divergência.
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PASTAS_OBRIGATORIAS = ["skills", "engines", "schemas", "tests", "tools", "evals", "docs"]
ARQUIVOS_RAIZ_OBRIGATORIOS = [
    "versao.json",
    "empacotar_v322.py",
    "COMECE_AQUI.md",
    "GUIA_DE_INSTALACAO_E_USO.md",
    "INSTALAR.bat",
    "instalar.ps1",
    "ABRIR_PAINEL.bat",
    "ATUALIZAR.bat",
    "atualizar.ps1",
    "config_atualizacao.json",
    "LEIA-ME-INSTALACAO.txt",
    "README.md",
]
IGNORAR_PARTES = {"__pycache__", ".cache_cvm", ".pytest_cache"}


def _sha256_bytes(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def validar_entradas_obrigatorias(raiz: Path = ROOT) -> list[str]:
    """Retorna lista de falhas se qualquer diretório ou arquivo obrigatório estiver ausente."""
    faltas: list[str] = []
    for d in PASTAS_OBRIGATORIAS:
        p = raiz / d
        if not p.is_dir():
            faltas.append(f"diretório obrigatório ausente: {d}/")
            continue
        arquivos = [x for x in p.rglob("*") if x.is_file() and not (IGNORAR_PARTES & set(x.parts)) and x.suffix != ".pyc"]
        if not arquivos:
            faltas.append(f"diretório obrigatório vazio: {d}/")
    for arq in ARQUIVOS_RAIZ_OBRIGATORIOS:
        if not (raiz / arq).is_file():
            faltas.append(f"arquivo raiz obrigatório ausente: {arq}")
    return faltas


def empacotar(raiz: Path = ROOT, destino_zip: Path | None = None) -> tuple[Path, dict]:
    faltas = validar_entradas_obrigatorias(raiz)
    if faltas:
        raise RuntimeError("Empacotamento bloqueado:\n  - " + "\n  - ".join(faltas))

    meta_versao = json.loads((raiz / "versao.json").read_text(encoding="utf-8"))
    versao = str(meta_versao.get("versao") or "").strip()
    if not versao:
        raise RuntimeError("Campo 'versao' ausente ou vazio em versao.json")

    zip_path = destino_zip or (raiz / f"CICLO-{versao}-Pacote-Completo.zip")
    arquivos_coletados: list[tuple[Path, str]] = []
    for d in PASTAS_OBRIGATORIAS:
        for p in sorted((raiz / d).rglob("*")):
            if p.is_file() and not (IGNORAR_PARTES & set(p.parts)) and p.suffix != ".pyc":
                arquivos_coletados.append((p, p.relative_to(raiz).as_posix()))
    for arq in ARQUIVOS_RAIZ_OBRIGATORIOS:
        p = raiz / arq
        arquivos_coletados.append((p, p.relative_to(raiz).as_posix()))

    arquivos_manifesto: dict[str, dict[str, object]] = {}
    for p, rel in arquivos_coletados:
        raw = p.read_bytes()
        arquivos_manifesto[rel] = {
            "sha256": _sha256_bytes(raw),
            "tamanho_bytes": len(raw),
        }

    manifesto = {
        "versao": versao,
        "gerado_em_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total_arquivos": len(arquivos_manifesto),
        "pastas_obrigatorias": list(PASTAS_OBRIGATORIAS),
        "arquivos_raiz_obrigatorios": list(ARQUIVOS_RAIZ_OBRIGATORIOS),
        "arquivos": arquivos_manifesto,
    }
    manifesto_bytes = json.dumps(manifesto, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")

    # Grava manifesto_release.json também na raiz do repositório (sem auto-hash) para sincronismo com a branch main
    (raiz / "manifesto_release.json").write_bytes(manifesto_bytes)

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p, rel in arquivos_coletados:
            zf.write(p, rel)
        zf.writestr("manifesto_release.json", manifesto_bytes)

    # Validação pós-criação: integridade ZIP (testzip) + conferência cruzada do manifesto SHA-256
    with zipfile.ZipFile(zip_path, "r") as zf:
        corrompido = zf.testzip()
        if corrompido is not None:
            raise RuntimeError(f"ZIP corrompido detectado por testzip(): {corrompido}")
        if "manifesto_release.json" not in zf.namelist():
            raise RuntimeError("manifesto_release.json ausente no ZIP gerado")
        man_lido = json.loads(zf.read("manifesto_release.json").decode("utf-8"))
        if man_lido.get("versao") != versao or man_lido.get("total_arquivos") != len(arquivos_manifesto):
            raise RuntimeError("Metadados de manifesto_release.json divergentes após leitura do ZIP")
        for rel, info in man_lido["arquivos"].items():
            if rel not in zf.namelist():
                raise RuntimeError(f"Arquivo listado no manifesto ausente no ZIP: {rel}")
            hash_real = _sha256_bytes(zf.read(rel))
            if hash_real != info["sha256"]:
                raise RuntimeError(f"Divergência SHA-256 no ZIP para {rel}: esperado={info['sha256']} real={hash_real}")

    return zip_path, manifesto


def main() -> int:
    try:
        zip_path, manifesto = empacotar(ROOT)
    except Exception as exc:  # noqa: BLE001
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    print(
        f"ZIP_OK={zip_path.name} versao={manifesto['versao']} "
        f"arquivos={manifesto['total_arquivos']} manifesto_ok=True "
        f"tamanho_kb={zip_path.stat().st_size / 1024:.1f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
