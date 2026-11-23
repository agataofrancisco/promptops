"""Rotas do registo: prompts, versoes, diff, aliases, rollback, promocao, render e auditoria."""

from __future__ import annotations

import difflib
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from promptops.api.app import get_env, get_session
from promptops.api.schemas import (
    AliasMove,
    PromotionRequest,
    PromptCreate,
    RenderRequest,
    RollbackRequest,
    VersionCreate,
)
from promptops.auth import Principal, require_roles
from promptops.db.models import AliasRow, DatasetRow, PromptRow, PromptVersionRow
from promptops.errors import DomainError, not_found
from promptops.experiments.service import EvalEnv
from promptops.gates.promotion import promote_production
from promptops.registry.service import RegistryService
from promptops.render.renderer import render_template
from promptops.render.variables import validate_values

router = APIRouter(prefix="/prompts", tags=["prompts"])
Viewer = Annotated[Principal, Depends(require_roles("viewer", "maintainer"))]
Maintainer = Annotated[Principal, Depends(require_roles("maintainer"))]
DbSession = Annotated[Session, Depends(get_session)]
Env = Annotated[EvalEnv, Depends(get_env)]


def version_json(row: PromptVersionRow) -> dict[str, Any]:
    return {
        "number": row.number,
        "model": row.model,
        "settings": row.settings,
        "variables": row.variables,
        "content_hash": row.content_hash,
        "pii_override": row.pii_override_reason is not None,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat(),
    }


def _aliases_json(registry: RegistryService, prompt: PromptRow) -> dict[str, Any]:
    return {
        name: {"version_number": number, "lock_version": alias.lock_version}
        for name, (alias, number) in sorted(registry.aliases(prompt).items())
    }


def _prompt_json(registry: RegistryService, actor: Principal, prompt: PromptRow) -> dict[str, Any]:
    versions = registry.list_versions(actor, prompt)
    return {
        "id": prompt.id,
        "name": prompt.name,
        "task": prompt.task,
        "versions": [version_json(v) for v in versions],
        "aliases": _aliases_json(registry, prompt),
    }


@router.post("", status_code=201)
def create_prompt(body: PromptCreate, actor: Maintainer, session: DbSession) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.create_prompt(actor, body.name, body.task)
    return {"id": prompt.id, "name": prompt.name, "task": prompt.task}


@router.get("")
def list_prompts(actor: Viewer, session: DbSession) -> list[dict[str, Any]]:
    registry = RegistryService(session)
    return [{"id": p.id, "name": p.name, "task": p.task} for p in registry.list_prompts(actor)]


@router.get("/{prompt_id}")
def get_prompt(prompt_id: int, actor: Viewer, session: DbSession) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    return _prompt_json(registry, actor, prompt)


@router.post("/{prompt_id}/versions", status_code=201)
def create_version(
    prompt_id: int, body: VersionCreate, actor: Maintainer, session: DbSession
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    row = registry.create_version(
        actor,
        prompt,
        template=body.template,
        variables=body.variables,
        model=body.model,
        settings=body.settings,
        pii_override_reason=body.pii_override_reason,
    )
    return version_json(row) | {"template": row.template}


@router.get("/{prompt_id}/versions/{number}")
def get_version(prompt_id: int, number: int, actor: Viewer, session: DbSession) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    return version_json(registry.get_version(actor, prompt, number)) | {
        "template": registry.get_version(actor, prompt, number).template
    }


@router.get("/{prompt_id}/versions/{number}/diff")
def diff_versions(
    prompt_id: int,
    number: int,
    actor: Viewer,
    session: DbSession,
    against: Annotated[int, Query(ge=1)],
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    old = registry.get_version(actor, prompt, against)
    new = registry.get_version(actor, prompt, number)
    template_diff = list(
        difflib.unified_diff(
            old.template.splitlines(),
            new.template.splitlines(),
            fromfile=f"v{old.number}",
            tofile=f"v{new.number}",
            lineterm="",
        )
    )
    old_vars = {v["name"]: v for v in old.variables}
    new_vars = {v["name"]: v for v in new.variables}
    return {
        "from": old.number,
        "to": new.number,
        "template_diff": template_diff,
        "variables": {
            "added": sorted(set(new_vars) - set(old_vars)),
            "removed": sorted(set(old_vars) - set(new_vars)),
            "changed": sorted(
                k for k in set(old_vars) & set(new_vars) if old_vars[k] != new_vars[k]
            ),
        },
        "model_changed": old.model != new.model,
        "settings_changed": old.settings != new.settings,
    }


@router.put("/{prompt_id}/aliases/{name}")
def move_alias(
    prompt_id: int, name: str, body: AliasMove, actor: Maintainer, session: DbSession
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    alias: AliasRow = registry.set_alias(
        actor,
        prompt,
        name=name,
        number=body.version_number,
        expected_lock_version=body.expected_lock_version,
    )
    return {"name": name, "version_number": body.version_number, "lock_version": alias.lock_version}


@router.post("/{prompt_id}/rollback")
def rollback(
    prompt_id: int, body: RollbackRequest, actor: Maintainer, session: DbSession
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    alias = registry.rollback(
        actor,
        prompt,
        name=body.alias,
        number=body.version_number,
        expected_lock_version=body.expected_lock_version,
    )
    return {
        "status": "rolled_back",
        "alias": body.alias,
        "version_number": body.version_number,
        "lock_version": alias.lock_version,
    }


@router.post("/{prompt_id}/promotions")
def promote(
    prompt_id: int, body: PromotionRequest, actor: Maintainer, session: DbSession, env: Env
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    dataset = session.get(DatasetRow, body.dataset_id)
    if dataset is None or dataset.tenant_id != actor.tenant_id:
        raise not_found("dataset")
    if dataset.task != prompt.task:
        raise DomainError(422, "task_mismatch", "dataset e prompt usam tarefas diferentes")
    return promote_production(
        session,
        env,
        actor,
        prompt,
        dataset=dataset,
        number=body.version_number,
        expected_lock_version=body.expected_lock_version,
    )


@router.get("/{prompt_id}/resolve")
def resolve(
    prompt_id: int,
    actor: Viewer,
    session: DbSession,
    alias: Annotated[str, Query(min_length=1, max_length=64)],
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    row = registry.resolve(actor, prompt, alias)
    return version_json(row) | {"alias": alias, "template": row.template}


@router.post("/{prompt_id}/render")
def render(
    prompt_id: int, body: RenderRequest, actor: Viewer, session: DbSession
) -> dict[str, Any]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    if body.version_number is not None:
        row = registry.get_version(actor, prompt, body.version_number)
    elif body.alias:
        row = registry.resolve(actor, prompt, body.alias)
    else:
        raise DomainError(422, "version_required", "indique alias ou version_number")
    values = validate_values(row.variables, body.variables)
    return {"version_number": row.number, "text": render_template(row.template, values)}


@router.get("/{prompt_id}/export")
def export(
    prompt_id: int,
    actor: Viewer,
    session: DbSession,
    fmt: Annotated[Literal["yaml", "json"], Query(alias="format")] = "yaml",
) -> PlainTextResponse:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    text = registry.export(actor, prompt, fmt)
    media = "application/json" if fmt == "json" else "application/yaml"
    return PlainTextResponse(text, media_type=media)


@router.get("/{prompt_id}/audit")
def audit(prompt_id: int, actor: Viewer, session: DbSession) -> list[dict[str, Any]]:
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    return [
        {
            "id": e.id,
            "actor": e.actor,
            "action": e.action,
            "detail": e.detail,
            "created_at": e.created_at.isoformat(),
        }
        for e in registry.audit_events(actor, prompt)
    ]


@router.put("/{prompt_id}/versions/{number}")
def modify_version(prompt_id: int, number: int, actor: Maintainer, session: DbSession) -> None:
    """Versoes sao imutaveis: qualquer tentativa de alteracao responde 409 (crie nova versao)."""
    registry = RegistryService(session)
    prompt = registry.get_prompt(actor, prompt_id)
    registry.get_version(actor, prompt, number)
    raise DomainError(
        409,
        "version_immutable",
        f"a versao {number} e imutavel; crie uma nova versao com POST /prompts/{{id}}/versions",
    )
