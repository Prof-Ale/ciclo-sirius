#!/usr/bin/env python3
"""Verificador de rastreabilidade e contratos do CICLO Sirius 3.2.2 (REQ-TST-003).

Confere, sem rede e sem dependências além de `jsonschema`:
  CHK-01  requisitos: IDs únicos, método/fase válidos, implementação existente
  CHK-02  schemas válidos (Draft 2020-12) e exemplos aprovados/reprovados como esperado
  CHK-03  frontmatter das skills (nome = pasta, descrição preenchida e curta)
  CHK-04  toda referência citada nas skills existe
  CHK-05  FMEA consistente (RPN = S*O*D; mitigações apontam requisitos existentes)
  CHK-06  âncoras: o texto citado pelo requisito existe de fato no arquivo que o implementa
  CHK-07  matriz V&V cobre todos os requisitos; status coerente com os casos citados
  CHK-08  casos de comportamento (evals) apontam requisitos existentes
  CHK-09  suíte de testes (UT/IT/HT) roda e passa; todo caso citado na matriz existe nos
          testes; requisito S2 só é VERIFICADO se seus testes passaram

Opção: --sem-testes pula a execução da suíte (CHK-09 então reprova requisitos S2 VERIFICADO).

Uso: python3 tools/check_specs.py            (sai com código 1 se algo falhar)
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:  # pragma: no cover
    print("Instale: pip install jsonschema", file=sys.stderr)
    sys.exit(2)

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CHECKS = {f"CHK-0{i}" for i in range(1, 10)}
SUITE = {"ok": False, "rodou": False, "total": 0, "aprovados": 0, "ignorados": 0, "falhas": 0}
REQ_RE = re.compile(r"^REQ-[A-Z]{3}-\d{3}$")
METHODS = {"T", "I", "A", "D"}
PHASES = {"S1", "S2"}
STATUS = {"VERIFICADO", "ESPECIFICADO", "PLANEJADO"}

errors: list[str] = []
counts: dict[str, int] = {}


def err(check: str, msg: str) -> None:
    errors.append(f"[{check}] {msg}")


def table_rows(text: str, first_cell_re: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if cells and re.match(first_cell_re, cells[0]):
            rows.append(cells)
    return rows


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ----------------------------------------------------------------- requisitos
def load_requirements() -> dict[str, dict]:
    reqs: dict[str, dict] = {}
    rows = table_rows(read(DOCS / "02_REQUISITOS.md"), r"^REQ-")
    for r in rows:
        if len(r) != 6:
            err("CHK-01", f"linha de requisito com {len(r)} colunas (esperado 6): {r[0]}")
            continue
        rid, texto, metodo, fase, impl, ancora = r
        if not REQ_RE.match(rid):
            err("CHK-01", f"ID inválido: {rid}")
        if rid in reqs:
            err("CHK-01", f"ID duplicado: {rid}")
        if "SHALL" not in texto:
            err("CHK-01", f"{rid}: requisito sem verbo normativo SHALL")
        ms = {m.strip() for m in metodo.split(",")}
        if not ms <= METHODS:
            err("CHK-01", f"{rid}: método inválido {metodo}")
        if fase not in PHASES:
            err("CHK-01", f"{rid}: fase inválida {fase}")
        paths = [p.strip() for p in impl.split(";") if p.strip()]
        real = [p for p in paths if not p.startswith("planejado:")]
        for p in real:
            if not (ROOT / p.strip("`")).exists():
                err("CHK-01", f"{rid}: implementação inexistente {p}")
        if fase == "S1" and not real:
            err("CHK-01", f"{rid}: requisito S1 sem implementação existente")
        reqs[rid] = {"fase": fase, "real": [p.strip("`") for p in real], "ancora": ancora.strip("`"), "texto": texto}
    counts["requisitos"] = len(reqs)
    return reqs


def check_anchors(reqs: dict[str, dict]) -> None:
    n = 0
    for rid, d in reqs.items():
        if not d["real"]:
            if d["ancora"] not in ("-", ""):
                err("CHK-06", f"{rid}: sem implementação real mas com âncora")
            continue
        if d["ancora"] in ("-", ""):
            err("CHK-06", f"{rid}: implementação real sem âncora")
            continue
        path = ROOT / d["real"][0]
        if d["ancora"] not in read(path):
            err("CHK-06", f"{rid}: âncora '{d['ancora']}' não encontrada em {d['real'][0]}")
        else:
            n += 1
    counts["âncoras"] = n


# -------------------------------------------------------------------- schemas
def check_schemas() -> None:
    sdir = ROOT / "schemas"
    exdir = sdir / "examples"
    n_valid = n_invalid = 0
    for sf in sorted(sdir.glob("*.schema.json")):
        stem = sf.name.removesuffix(".schema.json")
        try:
            schema = json.loads(read(sf))
            Draft202012Validator.check_schema(schema)
        except Exception as e:  # noqa: BLE001
            err("CHK-02", f"schema inválido {sf.name}: {e}")
            continue
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        valids = sorted(exdir.glob(f"{stem}.valido*.json"))
        invalids = sorted(exdir.glob(f"{stem}.invalido*.json"))
        if not valids:
            err("CHK-02", f"{sf.name}: sem exemplo válido")
        if not invalids:
            err("CHK-02", f"{sf.name}: sem exemplo inválido")
        for ef in valids:
            errs = list(validator.iter_errors(json.loads(read(ef))))
            if errs:
                err("CHK-02", f"{ef.name} deveria ser válido: {errs[0].message[:120]}")
            else:
                n_valid += 1
        for ef in invalids:
            if list(validator.iter_errors(json.loads(read(ef)))):
                n_invalid += 1
            else:
                err("CHK-02", f"{ef.name} deveria ser REJEITADO pelo schema, mas passou")
    counts["exemplos válidos aceitos"] = n_valid
    counts["exemplos inválidos rejeitados"] = n_invalid


# --------------------------------------------------------------------- skills
def check_skills() -> None:
    core_refs = {p.name for p in (ROOT / "skills/ciclo-core/references").glob("*.md")}
    for sdir in sorted((ROOT / "skills").iterdir()):
        sk = sdir / "SKILL.md"
        if not sk.exists():
            err("CHK-03", f"{sdir.name}: sem SKILL.md")
            continue
        text = read(sk)
        m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        if not m:
            err("CHK-03", f"{sdir.name}: sem frontmatter")
            continue
        fm = dict(re.findall(r"^(\w+):\s*(.*)$", m.group(1), re.M))
        if fm.get("name") != sdir.name:
            err("CHK-03", f"{sdir.name}: name '{fm.get('name')}' difere da pasta")
        desc = fm.get("description", "")
        if not desc or len(desc) > 1024 or "<" in desc or ">" in desc:
            err("CHK-03", f"{sdir.name}: description ausente, longa (>1024) ou com < >")
        for ref in set(re.findall(r"references/([\w\-]+\.md)", text)):
            if ref not in core_refs:
                err("CHK-04", f"{sdir.name}: referência inexistente references/{ref}")
        for sch in set(re.findall(r"schemas/([\w\.\-]+\.json)", text)):
            if not (ROOT / "schemas" / sch).exists():
                err("CHK-04", f"{sdir.name}: schema inexistente {sch}")
    for doc in DOCS.glob("*.md"):
        for sch in set(re.findall(r"schemas/([\w\-]+\.schema\.json)", read(doc))):
            if not (ROOT / "schemas" / sch).exists():
                err("CHK-04", f"{doc.name}: schema inexistente {sch}")


# ----------------------------------------------------------------------- FMEA
def check_fmea(reqs: dict[str, dict]) -> None:
    rows = table_rows(read(DOCS / "04_ANALISE_FALHAS_FMEA.md"), r"^FM-\d+")
    seen = set()
    for r in rows:
        if len(r) != 9:
            err("CHK-05", f"linha FMEA com {len(r)} colunas (esperado 9): {r[0]}")
            continue
        fid, modo, efeito, s, o, d, rpn, mit, rq = r
        if fid in seen:
            err("CHK-05", f"{fid}: duplicado")
        seen.add(fid)
        try:
            si, oi, di, rp = int(s), int(o), int(d), int(rpn)
        except ValueError:
            err("CHK-05", f"{fid}: S/O/D/RPN não numéricos")
            continue
        for v in (si, oi, di):
            if not 1 <= v <= 5:
                err("CHK-05", f"{fid}: S/O/D fora de 1..5")
        if si * oi * di != rp:
            err("CHK-05", f"{fid}: RPN {rp} != S*O*D {si * oi * di}")
        ids = re.findall(r"REQ-[A-Z]{3}-\d{3}", rq)
        if not ids:
            err("CHK-05", f"{fid}: mitigação sem requisito")
        for i in ids:
            if i not in reqs:
                err("CHK-05", f"{fid}: requisito inexistente {i}")
        if rp >= 60 and len(set(ids)) < 2:
            err("CHK-05", f"{fid}: RPN {rp} (>=60) exige >=2 requisitos de mitigação")
        if not mit:
            err("CHK-05", f"{fid}: sem mitigação descrita")
    counts["modos de falha (FMEA)"] = len(seen)


# ----------------------------------------------------------------------- evals
def load_evals(reqs: dict[str, dict]) -> set[str]:
    path = ROOT / "evals/casos_comportamento.json"
    if not path.exists():
        err("CHK-08", "evals/casos_comportamento.json ausente")
        return set()
    data = json.loads(read(path))
    ids = set()
    for c in data["casos"]:
        if c["id"] in ids:
            err("CHK-08", f"{c['id']}: duplicado")
        ids.add(c["id"])
        for k in ("titulo", "prompt", "esperado", "proibido", "requisitos"):
            if not c.get(k):
                err("CHK-08", f"{c['id']}: campo '{k}' vazio")
        for rq in c.get("requisitos", []):
            if rq not in reqs:
                err("CHK-08", f"{c['id']}: requisito inexistente {rq}")
    counts["casos de comportamento"] = len(ids)
    return ids


# ------------------------------------------------------------------------- V&V
def run_suite(skip: bool) -> None:
    if skip:
        return
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                       cwd=ROOT, capture_output=True, text=True)
    out = r.stderr + r.stdout
    SUITE["rodou"] = True
    m = re.search(r"Ran (\d+) tests?", out)
    total = int(m.group(1)) if m else 0
    m_skip = re.search(r"skipped=(\d+)", out)
    m_fail = re.search(r"failures=(\d+)", out)
    m_err = re.search(r"errors=(\d+)", out)
    ignorados = int(m_skip.group(1)) if m_skip else 0
    falhas = (int(m_fail.group(1)) if m_fail else 0) + (int(m_err.group(1)) if m_err else 0)
    SUITE["total"] = total
    SUITE["ignorados"] = ignorados
    SUITE["falhas"] = falhas
    SUITE["aprovados"] = max(0, total - ignorados - falhas)
    SUITE["ok"] = r.returncode == 0 and SUITE["total"] > 0
    if not SUITE["ok"]:
        err("CHK-09", "suíte de testes falhou:\n" + "\n".join(out.strip().splitlines()[-15:]))


def test_ids_existentes() -> set[str]:
    ids: set[str] = set()
    for f in (ROOT / "tests").rglob("*.py"):
        ids |= set(re.findall(r"\b(?:UT|IT|HT)-\d+\b", f.read_text(encoding="utf-8")))
    return ids


def check_vv(reqs: dict[str, dict], evals: set[str]) -> None:
    rows = table_rows(read(DOCS / "05_PLANO_VV.md"), r"^REQ-")
    ids_testes = test_ids_existentes()
    seen = {}
    for r in rows:
        if len(r) != 4:
            err("CHK-07", f"linha V&V com {len(r)} colunas (esperado 4): {r[0]}")
            continue
        rid, casos, metodo, status = r
        if rid not in reqs:
            err("CHK-07", f"{rid}: não existe em 02_REQUISITOS.md")
            continue
        if rid in seen:
            err("CHK-07", f"{rid}: duplicado na matriz")
        seen[rid] = status
        if status not in STATUS:
            err("CHK-07", f"{rid}: status inválido {status}")
        ids = [c.strip() for c in casos.split(",") if c.strip()]
        if not ids:
            err("CHK-07", f"{rid}: sem casos")
        for c in ids:
            if c.startswith("CHK-"):
                if c not in CHECKS:
                    err("CHK-07", f"{rid}: verificação desconhecida {c}")
            elif c.startswith("EV-"):
                if c not in evals:
                    err("CHK-07", f"{rid}: caso de comportamento inexistente {c}")
            elif c.startswith(("UT-", "HT-", "IT-")):
                if reqs[rid]["fase"] != "S2":
                    err("CHK-07", f"{rid}: caso {c} (S2) em requisito S1")
                if c not in ids_testes:
                    err("CHK-09", f"{rid}: caso {c} não existe em nenhum arquivo de tests/")
            else:
                err("CHK-07", f"{rid}: tipo de caso desconhecido {c}")
        automatico = all(c.startswith(("CHK-", "UT-", "IT-", "HT-")) for c in ids)
        if status == "VERIFICADO" and not automatico:
            err("CHK-07", f"{rid}: VERIFICADO só com verificações automáticas (CHK-*, UT/IT/HT)")
        if status == "VERIFICADO" and any(c.startswith(("UT-", "IT-", "HT-")) for c in ids) and not SUITE["ok"]:
            err("CHK-09", f"{rid}: VERIFICADO exige a suíte de testes passando")
        if status == "PLANEJADO" and reqs[rid]["fase"] == "S1":
            err("CHK-07", f"{rid}: requisito S1 não pode estar PLANEJADO")
        if status == "PLANEJADO":
            err("CHK-07", f"{rid}: nenhum requisito pode ficar PLANEJADO na entrega 2")
        if reqs[rid]["fase"] == "S2":
            tem_ev = any(c.startswith("EV-") for c in ids)
            if tem_ev and status == "VERIFICADO":
                err("CHK-07", f"{rid}: tem caso EV (precisa do plugin real): deve ficar ESPECIFICADO")
        if not set(m.strip() for m in metodo.split(",")) <= METHODS:
            err("CHK-07", f"{rid}: método inválido na matriz")
    for rid in reqs:
        if rid not in seen:
            err("CHK-07", f"{rid}: ausente da matriz V&V")
    used = set()
    for r in rows:
        for c in r[1].split(","):
            used.add(c.strip())
    for e in evals:
        if e not in used:
            err("CHK-07", f"{e}: caso de comportamento não referenciado na matriz")
    counts["linhas na matriz V&V"] = len(seen)
    counts["VERIFICADO (automático)"] = sum(1 for s in seen.values() if s == "VERIFICADO")
    counts["ESPECIFICADO (aguarda execução em ambiente)"] = sum(1 for s in seen.values() if s == "ESPECIFICADO")
    counts["PLANEJADO"] = sum(1 for s in seen.values() if s == "PLANEJADO")


def main() -> int:
    for _s in (sys.stdout, sys.stderr):  # consoles Windows antigos não usam UTF-8 por padrão
        try:
            _s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    run_suite("--sem-testes" in sys.argv)
    reqs = load_requirements()
    check_anchors(reqs)
    check_schemas()
    check_skills()
    check_fmea(reqs)
    evals = load_evals(reqs)
    check_vv(reqs, evals)
    versao_prod = "0.0.0"
    v_path = ROOT / "versao.json"
    if v_path.is_file():
        try:
            versao_prod = str(json.loads(read(v_path)).get("versao") or versao_prod)
        except ValueError:
            pass
    print(f"CICLO Sirius {versao_prod} — verificação de especificações")
    if SUITE["rodou"]:
        print(
            f"  testes executados (CHK-09): {SUITE['total']} "
            f"(aprovados: {SUITE['aprovados']}, ignorados: {SUITE['ignorados']}, falhas: {SUITE['falhas']}) "
            f"— {'passaram' if SUITE['ok'] else 'FALHARAM'}"
        )
    for k, v in counts.items():
        print(f"  {k}: {v}")
    if errors:
        print(f"\nFALHAS ({len(errors)}):")
        for e in errors:
            print("  -", e)
        return 1
    print("\nOK: todas as verificações automáticas passaram.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
