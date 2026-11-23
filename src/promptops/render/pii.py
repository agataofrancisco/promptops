"""Deteccao de PII obvia em templates (emails, telefones, NIF com palavra-chave).

Devolve apenas o tipo e a posicao do achado, nunca o valor, para nao propagar PII
para logs, respostas de erro ou auditoria. Heuristica deliberadamente conservadora.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    (
        "telefone",
        re.compile(r"(?<!\d)(?:\+\d{2,3}[ -]?)?9\d{2}[ -]?\d{3}[ -]?\d{3}(?!\d)"),
    ),
    ("nif", re.compile(r"(?i)\bNIF\b[^\n\d]{0,12}\d{9}(?!\d)")),
]


@dataclass(frozen=True)
class PiiFinding:
    kind: str
    position: int

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "position": self.position}


def detect_pii(template: Any) -> list[PiiFinding]:
    """Funcao pura e defensiva: nao-string devolve lista vazia (a validacao de tipo e outra)."""
    if not isinstance(template, str):
        return []
    findings: list[PiiFinding] = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(template):
            findings.append(PiiFinding(kind=kind, position=match.start()))
    return sorted(findings, key=lambda item: item.position)
