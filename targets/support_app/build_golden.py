"""Gera `golden.jsonl` (80 casos SINTETICOS, deterministas) para a app de suporte.

Uso (a partir da raiz do repositorio): python -m targets.support_app.build_golden
Os casos sao dados ficticios. A geracao verifica que as perguntas FAQ tem palavra-chave
e que as perguntas fora de ambito nao tem, para que o rotulo `expected` seja coerente.
"""

from __future__ import annotations

import json
from pathlib import Path

from targets.support_app.knowledge import FALLBACK_ANSWER, lookup

OUT = Path(__file__).with_name("golden.jsonl")
STATUSES = ["processing", "shipped", "delivered", "cancelled"]
ORDER_TEMPLATES = [
    "Where is my order {oid}?",
    "Ola, podem confirmar a encomenda {oid}?",
    "Order #{oid}, any update please?",
    "Qual o estado da minha encomenda {oid}?",
    "Can you check order {oid} for me?",
]
FAQ_QUESTIONS: dict[str, list[str]] = {
    "return": [
        "What is your return policy?",
        "Can I return an item after two weeks?",
        "Como faco uma devolucao?",
        "Is a return free of charge?",
        "Quero fazer uma devolucao, por onde começo?",
        "How do I return a damaged product?",
    ],
    "shipping": [
        "How long does shipping take?",
        "Quanto tempo demora o envio para Lisboa?",
        "Do you offer express shipping?",
        "Qual o prazo de envio?",
        "When will my shipping arrive?",
        "Quanto custa o envio?",
    ],
    "refund": [
        "How is a refund paid out?",
        "Quando recebo o reembolso?",
        "Do I get a refund to my card?",
        "Como funciona o reembolso?",
        "Refund status for my purchase?",
        "Will the refund go to PayPal?",
    ],
    "warranty": [
        "How long is the warranty?",
        "Os produtos tem garantia?",
        "What does the warranty cover?",
        "Qual a duracao da garantia?",
        "Is there a warranty on electronics?",
        "Quero saber a garantia do meu artigo.",
    ],
    "payment": [
        "Which payment methods do you accept?",
        "Aceitam pagamento por MB Way?",
        "What payment options work with PayPal?",
        "Que formas de pagamento existem?",
        "Is payment secure?",
        "Posso fazer pagamento com Visa?",
    ],
}
UNANSWERABLE = [
    "Do you sell cars?",
    "Qual e a previsao do tempo para amanha?",
    "Can you book a flight for me?",
    "Who won the football match yesterday?",
    "Recomendam algum restaurante em Porto?",
    "How do I change my password?",
    "Do you have a physical store in Braga?",
    "Can you recommend a good book?",
    "Qual e a capital de Franca?",
    "Do you ship to the moon?",
]


def build_cases() -> list[dict]:
    cases: list[dict] = []
    for index in range(40):
        oid = f"AB-{1000 + index}"
        status = STATUSES[index % len(STATUSES)]
        template = ORDER_TEMPLATES[index % len(ORDER_TEMPLATES)]
        cases.append(
            {
                "id": f"order-{index + 1:03d}",
                "input": {
                    "intent": "order_status",
                    "customer_message": template.format(oid=oid),
                    "order_status": status,
                },
                "expected": {"intent": "order_status", "order_id": oid, "status": status},
                "criteria": {"schema": "targets/support_app/order_schema.json"},
                "category": "order_extraction",
                "severity": "critical" if index % 5 == 0 else "normal",
                "source": "synthetic",
                "evaluators": ["support_expected", "support_json_schema"],
            }
        )
    counter = 0
    for topic_questions in FAQ_QUESTIONS.values():
        for question in topic_questions:
            counter += 1
            found = lookup(question)
            if found is None:
                raise SystemExit(f"pergunta sem tema na base FAQ: {question}")
            cases.append(_faq_case(counter, question, found[0], abstain=False))
    for question in UNANSWERABLE:
        counter += 1
        if lookup(question) is not None:
            raise SystemExit(f"pergunta fora de ambito com palavra-chave FAQ: {question}")
        cases.append(_faq_case(counter, question, FALLBACK_ANSWER, abstain=True))
    return cases


def _faq_case(index: int, question: str, answer: str, *, abstain: bool) -> dict:
    return {
        "id": f"faq-{index:03d}",
        "input": {"intent": "faq", "customer_message": question},
        "expected": {"intent": "faq", "answer": answer},
        "criteria": {"requires_citation": not abstain, "expected_abstained": abstain},
        "category": "faq",
        "severity": "normal",
        "source": "synthetic",
        "evaluators": ["support_expected", "support_citations", "support_abstained"],
    }


def main() -> None:
    cases = build_cases()
    manifest = {
        "name": "support_app_golden",
        "version": "1.0.0",
        "target": "support_app",
        "description": "80 exemplos sinteticos: estado de encomendas e FAQ.",
        "author": "PromptOps demo",
        "date": "2026-11-21",
    }
    lines = [json.dumps({"manifest": manifest}, ensure_ascii=False)]
    lines += [json.dumps(case, ensure_ascii=False) for case in cases]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"escritos {len(cases)} casos em {OUT}")


if __name__ == "__main__":
    main()
