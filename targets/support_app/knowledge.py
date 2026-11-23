"""Base de conhecimento FAQ fictícia (dados sinteticos) usada pela app de demonstracao."""

from __future__ import annotations

FALLBACK_ANSWER = "Nao tenho informacao suficiente para responder a essa pergunta."

# (palavra-chave em minusculas, resposta, id da fonte). A ordem importa: a primeira
# palavra-chave encontrada decide o tema.
FAQ: tuple[tuple[str, str, str], ...] = (
    ("return", "As devolucoes sao aceites ate 30 dias apos a entrega.", "returns-30-days"),
    ("devol", "As devolucoes sao aceites ate 30 dias apos a entrega.", "returns-30-days"),
    ("shipping", "O envio normal demora 3 a 5 dias uteis.", "shipping-times"),
    ("envio", "O envio normal demora 3 a 5 dias uteis.", "shipping-times"),
    ("refund", "Os reembolsos sao feitos para o metodo de pagamento original.", "refund-method"),
    ("reembolso", "Os reembolsos sao feitos para o metodo de pagamento original.", "refund-method"),
    ("warranty", "Os produtos tem garantia limitada de 1 ano.", "warranty-1-year"),
    ("garantia", "Os produtos tem garantia limitada de 1 ano.", "warranty-1-year"),
    ("payment", "Aceitamos Visa, Mastercard e PayPal.", "payment-methods"),
    ("pagamento", "Aceitamos Visa, Mastercard e PayPal.", "payment-methods"),
)

KNOWN_SOURCES: frozenset[str] = frozenset(source for _, _, source in FAQ)


def lookup(question: str) -> tuple[str, str] | None:
    """Devolve (resposta, fonte) para a primeira palavra-chave encontrada, ou None."""
    if not isinstance(question, str):
        return None
    lowered = question.casefold()
    for keyword, answer, source in FAQ:
        if keyword in lowered:
            return answer, source
    return None
