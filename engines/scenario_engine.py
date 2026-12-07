"""Cenários e sensibilidade com fórmula declarada. Sem eval: só aritmética (+ − × ÷ **), min, max, abs."""
from __future__ import annotations

import ast
import math
import operator
from typing import Any

from .common import DadoInsuficiente, ModeloInvalido, envelope

MOTOR = "scenario_engine"
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"min": min, "max": max, "abs": abs}
PASSOS = (-0.20, -0.10, 0.0, 0.10, 0.20)


def avaliar(formula: str, valores: dict[str, float]) -> float:
    try:
        arvore = ast.parse(formula, mode="eval")
    except SyntaxError as e:
        raise ModeloInvalido(f"fórmula inválida: {e}") from e

    def ev(no: ast.AST) -> float:
        if isinstance(no, ast.Expression):
            return ev(no.body)
        if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
            return float(no.value)
        if isinstance(no, ast.Name):
            if no.id not in valores:
                raise ModeloInvalido(f"premissa desconhecida na fórmula: {no.id}")
            return float(valores[no.id])
        if isinstance(no, ast.BinOp) and type(no.op) in _OPS:
            a, b = ev(no.left), ev(no.right)
            if isinstance(no.op, ast.Pow) and abs(b) > 10:
                raise ModeloInvalido("expoente fora do limite (|e| <= 10)")
            try:
                r = _OPS[type(no.op)](a, b)
            except ZeroDivisionError:
                raise DadoInsuficiente("divisão por zero no cenário: revise as premissas") from None
            if isinstance(r, complex) or math.isnan(r) or math.isinf(r):
                raise ModeloInvalido("resultado não real ou não finito")
            return r
        if isinstance(no, ast.UnaryOp) and type(no.op) in _OPS:
            return _OPS[type(no.op)](ev(no.operand))
        if (isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id in _FUNCS
                and not no.keywords):
            return float(_FUNCS[no.func.id](*[ev(x) for x in no.args]))
        raise ModeloInvalido(f"operação não permitida na fórmula: {type(no).__name__}")

    return ev(arvore)


def cenarios(premissas: dict[str, dict], formula: str, data_referencia: Any, *,
             estresse: dict[str, float], maior_e_melhor: bool = True) -> dict:
    """premissas[nome] = {base, adverso, favoravel, unidade?, justificativa?, fonte?}. `estresse` é obrigatório:
    valores extremos explícitos (sobrepõem os adversos). Retorna cenários + sensibilidade."""
    if not premissas:
        raise DadoInsuficiente("sem premissas")
    if not estresse:
        raise ModeloInvalido("o cenário de estresse exige valores explícitos (evento raro, severo e plausível)")
    av: list[str] = []
    for nome, p in premissas.items():
        for k in ("base", "adverso", "favoravel"):
            if k not in p:
                raise ModeloInvalido(f"premissa {nome}: falta '{k}'")
        lo, hi = sorted((p["adverso"], p["favoravel"]))
        if not (lo <= p["base"] <= hi):
            av.append(f"base_fora_da_faixa:{nome}")
        if not p.get("justificativa") and not p.get("fonte"):
            av.append(f"premissa_sem_justificativa:{nome}")
    for nome in estresse:
        if nome not in premissas:
            raise ModeloInvalido(f"estresse cita premissa desconhecida: {nome}")
    if not 3 <= len(premissas) <= 5:
        av.append("numero_de_premissas_fora_de_3_a_5")
    base = {n: p["base"] for n, p in premissas.items()}
    adv = {n: p["adverso"] for n, p in premissas.items()}
    fav = {n: p["favoravel"] for n, p in premissas.items()}
    est = {**adv, **estresse}
    resultados = {k: avaliar(formula, v) for k, v in
                  (("base", base), ("otimista", fav), ("pessimista", adv), ("estresse", est))}
    sinal = 1.0 if maior_e_melhor else -1.0
    if sinal * resultados["otimista"] <= sinal * resultados["base"]:
        av.append("otimista_nao_melhor_que_base")
    if sinal * resultados["pessimista"] >= sinal * resultados["base"]:
        av.append("pessimista_nao_pior_que_base")
    if sinal * resultados["estresse"] >= sinal * resultados["pessimista"]:
        av.append("estresse_nao_pior_que_pessimista")
    sens: dict[str, dict] = {}
    for nome in premissas:
        linhas = []
        for passo in PASSOS:
            v = dict(base)
            v[nome] = base[nome] * (1 + passo)
            linhas.append({"variacao_pct": passo * 100.0, "premissa": v[nome],
                           "resultado": avaliar(formula, v)})
        res = [l["resultado"] for l in linhas]
        sens[nome] = {"passos": linhas, "amplitude": max(res) - min(res)}
    ordem = sorted(sens, key=lambda n: sens[n]["amplitude"], reverse=True)
    valor = {"formula": formula, "cenarios": {k: {"premissas": {"base": base, "otimista": fav,
                                                                  "pessimista": adv, "estresse": est}[k],
                                                  "resultado": r} for k, r in resultados.items()},
             "sensibilidade": sens, "duas_que_mais_pesam": ordem[:2]}
    return envelope(MOTOR, data_referencia, "cenários base/otimista/pessimista/estresse + sensibilidade de uma variável",
                    "conforme a fórmula", 4 + len(PASSOS) * len(premissas), valor, av,
                    {"passos_pct": [p * 100 for p in PASSOS], "maior_e_melhor": maior_e_melhor})


def cruzamento(formula: str, premissas: dict[str, dict], a: str, b: str, data_referencia: Any,
               passos: tuple[float, ...] = PASSOS) -> dict:
    """Sensibilidade conjunta de duas premissas acopladas."""
    base = {n: p["base"] for n, p in premissas.items()}
    if a not in base or b not in base:
        raise ModeloInvalido("premissa desconhecida no cruzamento")
    grade = []
    for pa in passos:
        linha = []
        for pb in passos:
            v = dict(base)
            v[a], v[b] = base[a] * (1 + pa), base[b] * (1 + pb)
            linha.append(avaliar(formula, v))
        grade.append(linha)
    return envelope(MOTOR, data_referencia, "sensibilidade conjunta (grade de duas premissas)",
                    "conforme a fórmula", len(passos) ** 2,
                    {"linhas": a, "colunas": b, "passos_pct": [p * 100 for p in passos], "grade": grade}, [])
