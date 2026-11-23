"""Contrato de uma tarefa avaliavel: dataset congelado, provider e mapeamento de variaveis.

O mesmo `render` (render/renderer.py) e usado offline e online; o provider e o unico
ponto que muda entre um modelo real e o modelo sintetico da demonstracao.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from regressionguard.targets.base import TargetOutput

from promptops.errors import DomainError


class Provider(Protocol):
    """Recebe o prompt ja renderizado e devolve a saida normalizada da biblioteca RG."""

    name: str

    def complete(
        self, prompt: str, variables: dict[str, Any], settings: dict[str, Any]
    ) -> TargetOutput: ...


@dataclass(frozen=True)
class TaskDefinition:
    name: str
    dataset_name: str
    dataset_version: str
    dataset_path: Path
    provider: Provider
    variables_for: Callable[[dict[str, Any]], dict[str, Any]]


def load_task(module_name: str) -> TaskDefinition:
    """Carrega a tarefa exposta por um modulo (atributo `TASK`). Erro explicito se invalida."""
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        raise DomainError(500, "task_unavailable", f"modulo indisponivel: {module_name}") from None
    task = getattr(module, "TASK", None)
    if not isinstance(task, TaskDefinition):
        raise DomainError(500, "task_invalid", f"{module_name} nao expoe TASK valido")
    return task
