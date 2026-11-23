"""Erros de dominio com codigo estavel, mapeados para HTTP pela API."""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Erro previsivel de dominio. `code` e estavel; `status` e o HTTP correspondente."""

    def __init__(self, status: int, code: str, message: str, **details: Any) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        super().__init__(f"[{code}] {message}")


def not_found(what: str = "recurso") -> DomainError:
    # 404 tambem para recursos de outro tenant: nao revelar existencia.
    return DomainError(404, "not_found", f"{what} nao encontrado")


def conflict(code: str, message: str, **details: Any) -> DomainError:
    return DomainError(409, code, message, **details)


def unprocessable(code: str, message: str, **details: Any) -> DomainError:
    return DomainError(422, code, message, **details)
