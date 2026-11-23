"""Declaracao e validacao de variaveis tipadas de uma versao de prompt.

As declaracoes sao dados (JSON). Esta funcao e pura e defensiva: nunca lanca por dados
mal formados; devolve listas de problemas que a camada de servico converte em erros.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

from promptops.errors import DomainError

ALLOWED_TYPES = {"string": str, "integer": int, "number": float, "boolean": bool}
_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def validate_declarations(raw: Any) -> list[dict[str, Any]]:
    """Valida a lista de declaracoes e devolve uma copia normalizada.

    Levanta DomainError 422 `invalid_variables` com a lista de problemas.
    """
    problems: list[str] = []
    if not isinstance(raw, list):
        raise DomainError(422, "invalid_variables", "variables tem de ser uma lista")
    seen: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            problems.append(f"variavel {index}: tem de ser um objeto")
            continue
        name = item.get("name")
        vtype = item.get("type")
        required = item.get("required", True)
        if not isinstance(name, str) or not _NAME.match(name):
            problems.append(f"variavel {index}: nome invalido")
            continue
        if name in seen:
            problems.append(f"variavel {name}: declarada mais de uma vez")
            continue
        if vtype not in ALLOWED_TYPES:
            problems.append(f"variavel {name}: tipo {vtype!r} nao suportado")
            continue
        if not isinstance(required, bool):
            problems.append(f"variavel {name}: required tem de ser booleano")
            continue
        seen.add(name)
        normalized.append({"name": name, "type": vtype, "required": required})
    if problems:
        raise DomainError(422, "invalid_variables", "; ".join(problems))
    return normalized


def build_input_model(declarations: list[dict[str, Any]]) -> type[BaseModel]:
    """Gera um modelo Pydantic estrito a partir das declaracoes (sem coercao de tipos)."""
    fields: dict[str, Any] = {}
    for decl in declarations:
        base = ALLOWED_TYPES[decl["type"]]
        if decl["required"]:
            fields[decl["name"]] = (base, ...)
        else:
            fields[decl["name"]] = (base | None, None)
    return create_model(  # type: ignore[call-overload]
        "PromptVariables", __config__=ConfigDict(strict=True, extra="forbid"), **fields
    )


def validate_values(declarations: list[dict[str, Any]], values: Any) -> dict[str, Any]:
    """Valida os valores de uma renderizacao. Falha explicitamente em caso de erro."""
    if not isinstance(values, dict):
        raise DomainError(422, "invalid_variables", "as variaveis tem de ser um objeto")
    for decl in declarations:
        if decl["required"] and decl["name"] not in values:
            raise DomainError(
                422,
                "missing_variable",
                f"missing_variable: {decl['name']}",
                variable=decl["name"],
            )
    model = build_input_model(declarations)
    try:
        validated = model.model_validate(
            {key: value for key, value in values.items() if key in _declared(declarations)}
        )
    except ValidationError as exc:
        first = exc.errors()[0]
        name = str(first["loc"][0]) if first.get("loc") else "?"
        expected = next((d["type"] for d in declarations if d["name"] == name), "?")
        raise DomainError(
            422,
            "invalid_variable_type",
            f"invalid_variable_type: {name} deve ser {expected}",
            variable=name,
            expected=expected,
        ) from exc
    return validated.model_dump()


def _declared(declarations: list[dict[str, Any]]) -> set[str]:
    return {decl["name"] for decl in declarations}
