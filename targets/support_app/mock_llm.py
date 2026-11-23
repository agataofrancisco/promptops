"""Modelo SINTETICO e determinista para a demonstracao (nao e um LLM real).

Obedece a instrucoes explicitas no prompt renderizado:
- "Responde apenas com JSON" -> a saida de encomendas e JSON; sem a instrucao, prosa;
- "Cita sempre a fonte" -> as respostas FAQ incluem [FAQ:<fonte>] e `citations`.
Assim, uma versao que remove uma instrucao regride de forma reproduzivel e medivel.
Custo e latencia sao sinteticos e so existem para exercitar os gates de custo e latencia.
"""

from __future__ import annotations

import json
import re
from typing import Any

from regressionguard.targets.base import TargetOutput
from targets.support_app.knowledge import FALLBACK_ANSWER, lookup

JSON_MARKER = "responde apenas com json"
CITATION_MARKER = "cita sempre a fonte"
ORDER_ID = re.compile(r"\b([A-Z]{2}-\d{4})\b")
PRICE_PER_WORD_USD = 0.000002  # preco sintetico


class SyntheticMockProvider:
    """Implementa o contrato `Provider` de promptops.experiments.task."""

    name = "synthetic-mock"

    def complete(
        self, prompt: str, variables: dict[str, Any], settings: dict[str, Any]
    ) -> TargetOutput:
        rendered = prompt.casefold()
        intent = variables.get("intent")
        if intent == "order_status":
            output = self._order(rendered, variables)
        elif intent == "faq":
            output = self._faq(rendered, variables)
        else:
            output = TargetOutput(text="Pedido nao suportado.", abstained=True)
        words = len(prompt.split()) + len(output.text.split())
        return output.model_copy(
            update={
                "cost_usd": round(words * PRICE_PER_WORD_USD, 8),
                "latency_ms": float(80 + len(prompt) % 37 + len(output.text) % 11),
            }
        )

    def _order(self, rendered: str, variables: dict[str, Any]) -> TargetOutput:
        match = ORDER_ID.search(str(variables.get("customer_message", "")))
        order_id = match.group(1) if match else None
        status = variables.get("order_status")
        data = {"intent": "order_status", "order_id": order_id, "status": status}
        if JSON_MARKER in rendered:
            return TargetOutput(
                text=json.dumps(data, ensure_ascii=False, sort_keys=True), data=data
            )
        return TargetOutput(text=f"Encomenda {order_id}: {status}.")

    def _faq(self, rendered: str, variables: dict[str, Any]) -> TargetOutput:
        found = lookup(str(variables.get("customer_message", "")))
        if found is None:
            return TargetOutput(
                text=FALLBACK_ANSWER,
                data={"intent": "faq", "answer": FALLBACK_ANSWER},
                abstained=True,
            )
        answer, source = found
        data = {"intent": "faq", "answer": answer}
        if CITATION_MARKER in rendered:
            return TargetOutput(text=f"{answer} [FAQ:{source}]", data=data, citations=[source])
        return TargetOutput(text=answer, data=data)
