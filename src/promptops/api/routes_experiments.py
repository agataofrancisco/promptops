"""Rotas de experiencias: criar, executar offline, atribuir, expor, parar e ler resultados."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from promptops.api.app import get_env, get_session
from promptops.api.schemas import AssignRequest, ExperimentCreate, ExposureRequest
from promptops.auth import Principal, require_roles
from promptops.db.models import DatasetRow, ExperimentRow, PromptRow, PromptVersionRow
from promptops.errors import DomainError, not_found
from promptops.experiments.service import EvalEnv, ExperimentService
from promptops.registry.service import RegistryService

router = APIRouter(prefix="/experiments", tags=["experiments"])
Viewer = Annotated[Principal, Depends(require_roles("viewer", "maintainer"))]
Maintainer = Annotated[Principal, Depends(require_roles("maintainer"))]
DbSession = Annotated[Session, Depends(get_session)]
Env = Annotated[EvalEnv, Depends(get_env)]


def _experiment_json(row: ExperimentRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "kind": row.kind,
        "name": row.name,
        "status": row.status,
        "prompt_id": row.prompt_id,
        "variants": row.variants,
        "config": row.config,
        "stopped_at": row.stopped_at.isoformat() if row.stopped_at else None,
    }


def _load(session: Session, actor: Principal, experiment_id: int) -> ExperimentRow:
    row = session.get(ExperimentRow, experiment_id)
    if row is None or row.tenant_id != actor.tenant_id:
        raise not_found("experiencia")
    return row


@router.get("")
def list_experiments(
    actor: Viewer,
    session: DbSession,
    prompt_id: Annotated[int | None, Query(ge=1)] = None,
) -> list[dict[str, Any]]:
    stmt = select(ExperimentRow).where(ExperimentRow.tenant_id == actor.tenant_id)
    if prompt_id is not None:
        stmt = stmt.where(ExperimentRow.prompt_id == prompt_id)
    return [_experiment_json(row) for row in session.scalars(stmt.order_by(ExperimentRow.id))]


@router.post("", status_code=201)
def create_experiment(
    body: ExperimentCreate, actor: Maintainer, session: DbSession, env: Env
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt: PromptRow = registry.get_prompt(actor, body.prompt_id)
    service = ExperimentService(session, env)
    if body.kind == "offline":
        if body.dataset_id is None or len(body.version_numbers) < 2:
            raise DomainError(422, "invalid_offline", "dataset_id e pelo menos 2 version_numbers")
        dataset = session.get(DatasetRow, body.dataset_id)
        if dataset is None or dataset.tenant_id != actor.tenant_id:
            raise not_found("dataset")
        versions = [registry.get_version(actor, prompt, n) for n in body.version_numbers]
        row = service.create_offline(
            actor,
            prompt,
            dataset=dataset,
            versions=versions,
            allow_settings_diff=body.allow_settings_diff,
            name=body.name,
        )
        return _experiment_json(row)
    if body.version_control is None or body.version_treatment is None:
        raise DomainError(422, "invalid_online", "online exige version_control e version_treatment")
    control: PromptVersionRow = registry.get_version(actor, prompt, body.version_control)
    treatment: PromptVersionRow = registry.get_version(actor, prompt, body.version_treatment)
    row = service.create_online(
        actor,
        prompt,
        name=body.name,
        control=control,
        treatment=treatment,
        treatment_basis_points=round(body.treatment_percent * 100),
        baseline_rate=body.baseline_rate,
        mde_abs=body.mde_abs,
    )
    return _experiment_json(row)


@router.get("/{experiment_id}")
def get_experiment(experiment_id: int, actor: Viewer, session: DbSession) -> dict[str, Any]:
    return _experiment_json(_load(session, actor, experiment_id))


@router.post("/{experiment_id}/run")
def run_experiment(
    experiment_id: int, actor: Maintainer, session: DbSession, env: Env
) -> dict[str, Any]:
    row = _load(session, actor, experiment_id)
    return ExperimentService(session, env).run_offline(actor, row)


@router.post("/{experiment_id}/assign")
def assign(
    experiment_id: int, body: AssignRequest, actor: Maintainer, session: DbSession, env: Env
) -> dict[str, Any]:
    row = _load(session, actor, experiment_id)
    service = ExperimentService(session, env)
    index, version = service.assign(actor, row, body.user_id)
    return {"variant_index": index, "version_number": version.number, "status": row.status}


@router.post("/{experiment_id}/exposures", status_code=201)
def record_exposure(
    experiment_id: int, body: ExposureRequest, actor: Maintainer, session: DbSession, env: Env
) -> dict[str, Any]:
    row = _load(session, actor, experiment_id)
    return ExperimentService(session, env).record_exposure(
        actor,
        row,
        user_id=body.user_id,
        request_id=body.request_id,
        idempotency_key=body.idempotency_key,
        output=None,
        error=body.error,
        latency_ms=body.latency_ms,
        cost_usd=body.cost_usd,
        feedback=body.feedback,
    )


@router.post("/{experiment_id}/stop")
def stop_experiment(
    experiment_id: int, actor: Maintainer, session: DbSession, env: Env
) -> dict[str, Any]:
    row = _load(session, actor, experiment_id)
    stopped = ExperimentService(session, env).stop(actor, row)
    return _experiment_json(stopped)


@router.get("/{experiment_id}/results")
def results(experiment_id: int, actor: Viewer, session: DbSession, env: Env) -> dict[str, Any]:
    row = _load(session, actor, experiment_id)
    if row.kind == "offline":
        return {"experiment_id": row.id, "kind": "offline", "results": row.results}
    return ExperimentService(session, env).results(actor, row)
