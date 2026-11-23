"""Avaliadores de dominio da app de suporte, registados na biblioteca RegressionGuard.

Cada avaliador e funcao pura (contexto -> resultado). Os nomes sao usados pelos datasets
e pelos gates (config/gates.yaml).
"""

from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from regressionguard.evaluators.registry import EvalContext, EvalResult, register
from targets.support_app.knowledge import KNOWN_SOURCES


@register("support_expected", description="Campos estruturados iguais ao esperado.")
def support_expected(ctx: EvalContext) -> EvalResult:
    expected, actual = ctx.case.expected, ctx.output.data
    if not isinstance(expected, dict) or not isinstance(actual, dict):
        return EvalResult(passed=False, reason="structured_output_missing")
    differences = {
        key: {"expected": value, "actual": actual.get(key)}
        for key, value in expected.items()
        if actual.get(key) != value
    }
    return EvalResult(
        passed=not differences,
        reason=None if not differences else "support_fields_mismatch",
        details={"differences": differences},
    )


@register("support_json_schema", description="A saida e JSON valido segundo o schema do caso.")
def json_schema(ctx: EvalContext) -> EvalResult:
    schema_rel = ctx.case.criteria.get("schema")
    if not isinstance(schema_rel, str):
        return EvalResult(passed=False, reason="schema_missing")
    schema = json.loads((Path(ctx.root) / schema_rel).read_text(encoding="utf-8"))
    try:
        parsed = json.loads(ctx.output.text)
    except (TypeError, ValueError):
        return EvalResult(passed=False, reason="not_json")
    errors = sorted(Draft202012Validator(schema).iter_errors(parsed), key=lambda e: list(e.path))
    if errors:
        return EvalResult(
            passed=False, reason="schema_violation", details={"error": errors[0].message}
        )
    return EvalResult(passed=True)


@register("support_citations", description="Citacoes conhecidas e obrigatorias quando o caso pede.")
def citations_exist(ctx: EvalContext) -> EvalResult:
    cited = list(ctx.output.citations)
    if bool(ctx.case.criteria.get("requires_citation", False)) and not cited:
        return EvalResult(passed=False, reason="citation_missing")
    unknown = [item for item in cited if item not in KNOWN_SOURCES]
    if unknown:
        return EvalResult(passed=False, reason="citation_unknown", details={"unknown": unknown})
    return EvalResult(passed=True)


@register("support_abstained", description="Abstencao igual a esperada pelo caso.")
def support_abstained(ctx: EvalContext) -> EvalResult:
    expected = bool(ctx.case.criteria.get("expected_abstained", False))
    actual = bool(ctx.output.abstained)
    return EvalResult(
        passed=actual == expected,
        reason=None if actual == expected else "abstention_mismatch",
        details={"expected": expected, "actual": actual},
    )
