"""Promocao do alias `production` condicionada a gates; rollback sem avaliacao.

Fluxo de promocao:
1. a versao candidata e comparada com a versao atual de `production` (mesmo dataset);
2. `rg.compare` aplica `config/gates.yaml`;
3. se um gate critico falhar: 422 `gate_failed` com os casos regredidos, sem mover o alias;
4. senao: o alias move-se com lock otimista e a auditoria guarda o `run_id`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from promptops.auth import Principal
from promptops.db.models import DatasetRow, EvaluationRunRow, PromptRow, PromptVersionRow
from promptops.errors import DomainError, conflict
from promptops.experiments.offline import (
    check_fair,
    compare_versions,
    load_dataset,
    run_version,
)
from promptops.experiments.service import EvalEnv, version_spec
from promptops.registry.audit import record_event, utcnow
from promptops.registry.service import PROTECTED_ALIAS, RegistryService

MAX_REGRESSIONS_IN_ERROR = 20


def promote_production(
    session: Session,
    env: EvalEnv,
    actor: Principal,
    prompt: PromptRow,
    *,
    dataset: DatasetRow,
    number: int,
    expected_lock_version: int,
) -> dict[str, Any]:
    registry = RegistryService(session)
    target = registry.get_version(actor, prompt, number)
    current = registry.aliases(prompt).get(PROTECTED_ALIAS)
    if current is None:
        raise conflict(
            "no_baseline",
            "ainda nao existe versao em production; o primeiro arranque e feito com o rollback "
            "auditado (POST /prompts/{id}/rollback)",
        )
    if current[1] == number:
        return {"status": "unchanged", "production_version": number}

    baseline_row: PromptVersionRow | None = session.get(PromptVersionRow, current[0].version_id)
    if baseline_row is None:
        raise DomainError(500, "baseline_missing", "versao atual de production nao encontrada")
    specs = [version_spec(baseline_row), version_spec(target)]
    check_fair(specs, allow_settings_diff=False)

    loaded = load_dataset(dataset.content, name=dataset.name, version=dataset.version)
    baseline_run = run_version(env.task, loaded, specs[0], prompt_id=prompt.id, root=env.root)
    candidate_run = run_version(env.task, loaded, specs[1], prompt_id=prompt.id, root=env.root)
    report = compare_versions(baseline_run, candidate_run, env.gates)
    report_json = report.model_dump(mode="json")
    evaluation = EvaluationRunRow(
        tenant_id=actor.tenant_id,
        prompt_id=prompt.id,
        purpose="promotion",
        candidate_version_id=target.id,
        baseline_version_id=baseline_row.id,
        dataset_id=dataset.id,
        run_id=candidate_run.run_id,
        critical_failed=report.critical_failed,
        report=report_json,
        created_by=actor.user_id,
        created_at=utcnow(),
    )
    session.add(evaluation)
    session.flush()

    if report.critical_failed:
        failed = [gate.name for gate in report.gates if gate.passed is not True]
        regressions = [
            {
                "case_id": item.case_id,
                "failed_evaluators": item.failed_evaluators,
                "reasons": item.reasons,
            }
            for item in report.regressions[:MAX_REGRESSIONS_IN_ERROR]
        ]
        record_event(
            session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action="promotion_blocked",
            entity_type="prompt",
            entity_id=prompt.id,
            detail={
                "to_version": number,
                "from_version": baseline_row.number,
                "run_id": candidate_run.run_id,
                "evaluation_id": evaluation.id,
                "failed_gates": failed,
            },
        )
        session.commit()
        raise DomainError(
            422,
            "gate_failed",
            f"gate_failed: {', '.join(failed)}",
            failed_gates=failed,
            regressions=regressions,
            regressions_total=len(report.regressions),
            evaluation_id=evaluation.id,
            run_id=candidate_run.run_id,
        )

    alias = registry.move_alias(
        actor,
        prompt,
        name=PROTECTED_ALIAS,
        number=number,
        expected_lock_version=expected_lock_version,
        action="promotion_accepted",
        extra={"run_id": candidate_run.run_id, "evaluation_id": evaluation.id},
    )
    return {
        "status": "promoted",
        "production_version": number,
        "previous_version": baseline_row.number,
        "lock_version": alias.lock_version,
        "run_id": candidate_run.run_id,
        "evaluation_id": evaluation.id,
        "gates": [gate.model_dump(mode="json") for gate in report.gates],
        "warnings": report.warnings,
    }
