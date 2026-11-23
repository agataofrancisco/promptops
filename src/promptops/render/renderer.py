"""Render Jinja2 em modo sandboxed com StrictUndefined (o mesmo usado offline e online)."""

from __future__ import annotations

from typing import Any

from jinja2 import StrictUndefined, meta
from jinja2.exceptions import TemplateError
from jinja2.sandbox import SandboxedEnvironment

from promptops.errors import DomainError

_ENV = SandboxedEnvironment(undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True)


def check_template(template: Any, declared: set[str]) -> None:
    """Valida sintaxe e que so se usam variaveis declaradas. Levanta DomainError 422."""
    if not isinstance(template, str) or not template.strip():
        raise DomainError(422, "invalid_template", "o template tem de ser texto nao vazio")
    try:
        parsed = _ENV.parse(template)
    except TemplateError as exc:
        raise DomainError(422, "invalid_template", f"template invalido: {exc.message}") from exc
    undeclared = sorted(meta.find_undeclared_variables(parsed) - declared)
    if undeclared:
        raise DomainError(
            422,
            "undeclared_variable",
            f"undeclared_variable: {undeclared[0]}",
            variables=undeclared,
        )


def render_template(template: str, values: dict[str, Any]) -> str:
    """Renderiza com valores ja validados. Erros de Jinja viram DomainError."""
    try:
        return _ENV.from_string(template).render(**values)
    except TemplateError as exc:
        raise DomainError(422, "render_failed", f"render falhou: {exc.message}") from exc
