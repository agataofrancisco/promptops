"""Rotas de datasets congelados e de consentimento para feedback."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from promptops.api.app import get_session
from promptops.api.schemas import ConsentRequest, DatasetCreate
from promptops.auth import Principal, require_roles
from promptops.db.models import DatasetRow
from promptops.errors import conflict
from promptops.experiments.offline import load_dataset
from promptops.experiments.service import ExperimentService
from promptops.registry.audit import record_event, utcnow

router = APIRouter(tags=["datasets"])
Viewer = Annotated[Principal, Depends(require_roles("viewer", "maintainer"))]
Maintainer = Annotated[Principal, Depends(require_roles("maintainer"))]
DbSession = Annotated[Session, Depends(get_session)]


@router.post("/datasets", status_code=201)
def create_dataset(body: DatasetCreate, actor: Maintainer, session: DbSession) -> dict[str, Any]:
    dataset = load_dataset(body.content, name=body.name, version=body.version)
    row = DatasetRow(
        tenant_id=actor.tenant_id,
        name=body.name,
        version=body.version,
        task=body.task,
        content_hash=dataset.content_hash,
        case_count=len(dataset.cases),
        content=body.content,
        created_by=actor.user_id,
        created_at=utcnow(),
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise conflict("dataset_exists", "dataset com este nome e versao ja existe") from exc
    record_event(
        session,
        tenant_id=actor.tenant_id,
        actor=actor.user_id,
        action="dataset_created",
        entity_type="dataset",
        entity_id=row.id,
        detail={"name": row.name, "version": row.version, "content_hash": row.content_hash},
    )
    session.commit()
    return {
        "id": row.id,
        "name": row.name,
        "version": row.version,
        "task": row.task,
        "content_hash": row.content_hash,
        "case_count": row.case_count,
    }


@router.get("/datasets")
def list_datasets(actor: Viewer, session: DbSession) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(DatasetRow).where(DatasetRow.tenant_id == actor.tenant_id).order_by(DatasetRow.id)
    )
    return [
        {
            "id": r.id,
            "name": r.name,
            "version": r.version,
            "task": r.task,
            "content_hash": r.content_hash,
            "case_count": r.case_count,
        }
        for r in rows
    ]


@router.post("/consents", status_code=201)
def set_consent(body: ConsentRequest, actor: Maintainer, session: DbSession) -> dict[str, Any]:
    ExperimentService(session).set_consent(actor, body.user_id, body.granted)
    return {"user_id": body.user_id, "granted": body.granted}
