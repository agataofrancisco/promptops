"""App de suporte de demonstracao (loja fictícia): estado de encomendas e FAQ.

Tudo aqui e SINTETICO. O modelo e uma simulacao determinista (mock_llm.py), nao um LLM.
Expõe `TASK` para o registo PromptOps (ver promptops/experiments/task.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from targets.support_app import evaluators as _evaluators  # noqa: F401  (regista avaliadores)
from targets.support_app.mock_llm import SyntheticMockProvider

from promptops.experiments.task import TaskDefinition

DATASET_PATH = Path(__file__).with_name("golden.jsonl")


def variables_for(case_input: dict[str, Any]) -> dict[str, Any]:
    """Mapeia a entrada de um caso para as variaveis declaradas nos prompts de suporte."""
    message = case_input.get("customer_message", "")
    status = case_input.get("order_status")
    return {
        "intent": case_input.get("intent", ""),
        "customer_message": message if isinstance(message, str) else "",
        "order_status": status if isinstance(status, str) else None,
    }


TASK = TaskDefinition(
    name="support_app",
    dataset_name="support_app_golden",
    dataset_version="1.0.0",
    dataset_path=DATASET_PATH,
    provider=SyntheticMockProvider(),
    variables_for=variables_for,
)

__all__ = ["DATASET_PATH", "TASK", "variables_for"]
