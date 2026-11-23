"""Escrita de eventos de auditoria (append-only)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from promptops.db.models import AuditEventRow


def utcnow() -> datetime:
    """Hora UTC sem tzinfo (compativel com DateTime sem fuso em SQLite e PostgreSQL)."""
    from datetime import UTC

    return datetime.now(UTC).replace(tzinfo=None)


def record_event(
    session: Session,
    *,
    tenant_id: str,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str | int,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditEventRow(
            tenant_id=tenant_id,
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            detail=detail or {},
            created_at=utcnow(),
        )
    )
