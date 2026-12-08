#!/usr/bin/env python3
"""Gera o pacote distribuível CICLO-3.2.1-Pacote-Completo.zip preservando baselines anteriores intactas."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PASTAS = ["skills", "engines", "schemas", "tests", "tools", "evals", "docs"]
ARQUIVOS_RAIZ = [
    "versao.json",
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


def main() -> int:
    versao = json.loads((ROOT / "versao.json").read_text(encoding="utf-8"))["versao"]
    zip_path = ROOT / f"CICLO-{versao}-Pacote-Completo.zip"
    n = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for d in PASTAS:
            for p in sorted((ROOT / d).rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts and ".cache_cvm" not in p.parts and p.suffix != ".pyc":
                    zf.write(p, p.relative_to(ROOT).as_posix())
                    n += 1
        for f in ARQUIVOS_RAIZ:
            p = ROOT / f
            if p.is_file():
                zf.write(p, p.relative_to(ROOT).as_posix())
                n += 1
    print(f"ZIP_OK={zip_path.name} versao={versao} arquivos={n} tamanho_kb={zip_path.stat().st_size / 1024:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
