"""Servico de experiencias: offline (dataset congelado) e online (A/B com kill switch).

Tenant e papeis sao verificados pelas rotas e pelo `_own`; aqui so se aplicam regras de dominio.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import regressionguard as rg
from regressionguard.targets.base import TargetOutput
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from promptops.auth import Principal
from promptops.db.models import (
    AssignmentRow,
    ConsentRow,
    DatasetRow,
    ExperimentRow,
    ExposureRow,
    PromptRow,
    PromptVersionRow,
)
from promptops.errors import DomainError, not_found
from promptops.experiments.assignment import bucket_for, variant_index
from promptops.experiments.offline import (
    VersionSpec,
    check_fair,
    compare_versions,
    load_dataset,
    run_version,
)
from promptops.experiments.task import TaskDefinition
from promptops.registry.audit import record_event, utcnow
from promptops.stats.continuous import bootstrap_mean_difference
from promptops.stats.decision import BinaryArm, decide, required_n_per_arm
from promptops.stats.proportions import wilson

FEEDBACK_VALUES = {"positive", "negative"}


@dataclass(frozen=True)
class EvalEnv:
    """Dependencias de avaliacao injetadas (tarefa, gates, raiz do repositorio)."""

    task: TaskDefinition
    gates: rg.GatesConfig
    root: Path


def version_spec(row: PromptVersionRow) -> VersionSpec:
    return VersionSpec(
        version_id=row.id,
        number=row.number,
        template=row.template,
        variables=list(row.variables),
        model=row.model,
        settings=dict(row.settings),
        content_hash=row.content_hash,
    )


class ExperimentService:
    def __init__(self, session: Session, env: EvalEnv | None = None) -> None:
        self.session = session
        self.env = env

    def _require_env(self) -> EvalEnv:
        if self.env is None:
            raise DomainError(500, "env_missing", "ambiente de avaliacao nao configurado")
        return self.env

    # ----- criacao ---------------------------------------------------------------------
    def create_offline(
        self,
        actor: Principal,
        prompt: PromptRow,
        *,
        dataset: DatasetRow,
        versions: list[PromptVersionRow],
        allow_settings_diff: bool,
        name: str,
    ) -> ExperimentRow:
        if len(versions) < 2:
            raise DomainError(
                422, "too_few_versions", "uma experiencia offline precisa de 2 ou mais versoes"
            )
        if dataset.tenant_id != actor.tenant_id or any(v.prompt_id != prompt.id for v in versions):
            raise not_found("dataset ou versao")
        check_fair([version_spec(v) for v in versions], allow_settings_diff=allow_settings_diff)
        row = ExperimentRow(
            tenant_id=actor.tenant_id,
            prompt_id=prompt.id,
            kind="offline",
            name=name.strip() or f"offline-{prompt.name}",
            status="draft",
            dataset_id=dataset.id,
            variants=[{"version_id": v.id, "basis_points": 0} for v in versions],
            config={"allow_settings_diff": allow_settings_diff},
            results=None,
            created_by=actor.user_id,
            created_at=utcnow(),
        )
        self.session.add(row)
        self.session.commit()
        return row

    def create_online(
        self,
        actor: Principal,
        prompt: PromptRow,
        *,
        name: str,
        control: PromptVersionRow,
        treatment: PromptVersionRow,
        treatment_basis_points: int,
        baseline_rate: float,
        mde_abs: float,
    ) -> ExperimentRow:
        if not 0 < treatment_basis_points < 10_000:
            raise DomainError(
                422, "invalid_split", "a percentagem do tratamento deve estar entre 0 e 100"
            )
        if control.id == treatment.id:
            raise DomainError(
                422, "invalid_split", "controlo e tratamento tem de ser versoes diferentes"
            )
        if control.prompt_id != prompt.id or treatment.prompt_id != prompt.id:
            raise not_found("versao")
        try:
            min_n = required_n_per_arm(baseline_rate, mde_abs)
        except ValueError as exc:
            raise DomainError(422, "invalid_power_inputs", str(exc)) from exc
        row = ExperimentRow(
            tenant_id=actor.tenant_id,
            prompt_id=prompt.id,
            kind="online",
            name=name.strip() or f"ab-{prompt.name}",
            status="running",
            dataset_id=None,
            variants=[
                {"version_id": control.id, "basis_points": 10_000 - treatment_basis_points},
                {"version_id": treatment.id, "basis_points": treatment_basis_points},
            ],
            config={"baseline_rate": baseline_rate, "mde_abs": mde_abs, "min_n_per_arm": min_n},
            results=None,
            created_by=actor.user_id,
            created_at=utcnow(),
        )
        self.session.add(row)
        self.session.commit()
        return row

    # ----- offline ---------------------------------------------------------------------
    def run_offline(self, actor: Principal, experiment: ExperimentRow) -> dict[str, Any]:
        self._own(actor, experiment)
        if experiment.kind != "offline" or experiment.dataset_id is None:
            raise DomainError(422, "not_offline", "a experiencia nao e offline")
        dataset_row = self.session.get(DatasetRow, experiment.dataset_id)
        dataset = load_dataset(
            dataset_row.content, name=dataset_row.name, version=dataset_row.version
        )
        specs = []
        for variant in experiment.variants:
            row = self.session.get(PromptVersionRow, variant["version_id"])
            specs.append(version_spec(row))
        check_fair(specs, allow_settings_diff=bool(experiment.config.get("allow_settings_diff")))
        env = self._require_env()
        runs = [
            run_version(env.task, dataset, spec, prompt_id=experiment.prompt_id, root=env.root)
            for spec in specs
        ]
        comparisons = []
        for candidate_spec, candidate_run in zip(specs[1:], runs[1:], strict=True):
            report = compare_versions(runs[0], candidate_run, env.gates)
            comparisons.append(
                {
                    "baseline_version": specs[0].number,
                    "candidate_version": candidate_spec.number,
                    "report": report.model_dump(mode="json"),
                }
            )
        results = {
            "dataset": {
                "name": dataset.manifest.name,
                "version": dataset.manifest.version,
                "content_hash": dataset.content_hash,
                "cases": len(dataset.cases),
            },
            "runs": [
                {
                    "version": spec.number,
                    "run_id": run.run_id,
                    "summary": run.summary.model_dump(mode="json"),
                }
                for spec, run in zip(specs, runs, strict=True)
            ],
            "comparisons": comparisons,
        }
        experiment.results = results
        experiment.status = "completed"
        record_event(
            self.session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action="offline_run",
            entity_type="prompt",
            entity_id=experiment.prompt_id,
            detail={"experiment_id": experiment.id, "versions": [s.number for s in specs]},
        )
        self.session.commit()
        return results

    # ----- online ----------------------------------------------------------------------
    def assign(
        self, actor: Principal, experiment: ExperimentRow, user_id: str, *, commit: bool = True
    ) -> tuple[int, PromptVersionRow]:
        self._own(actor, experiment)
        if experiment.kind != "online":
            raise DomainError(422, "not_online", "a experiencia nao e online")
        if not isinstance(user_id, str) or not user_id.strip():
            raise DomainError(422, "invalid_user", "user_id em falta")
        user_id = user_id.strip()
        if experiment.status == "stopped":
            control = experiment.variants[0]
            return 0, self.session.get(PromptVersionRow, control["version_id"])  # kill switch
        existing = self.session.scalar(
            select(AssignmentRow).where(
                AssignmentRow.experiment_id == experiment.id, AssignmentRow.user_id == user_id
            )
        )
        if existing is not None:
            return existing.variant_index, self.session.get(PromptVersionRow, existing.version_id)
        index = variant_index(
            bucket_for(experiment.id, user_id),
            [variant["basis_points"] for variant in experiment.variants],
        )
        version_id = experiment.variants[index]["version_id"]
        self.session.add(
            AssignmentRow(
                experiment_id=experiment.id,
                user_id=user_id,
                variant_index=index,
                version_id=version_id,
                created_at=utcnow(),
            )
        )
        try:
            self._persist(commit)
        except IntegrityError:
            self.session.rollback()  # outra requisicao atribuiu primeiro: reler
            again = self.session.scalar(
                select(AssignmentRow).where(
                    AssignmentRow.experiment_id == experiment.id, AssignmentRow.user_id == user_id
                )
            )
            return again.variant_index, self.session.get(PromptVersionRow, again.version_id)
        return index, self.session.get(PromptVersionRow, version_id)

    def set_consent(self, actor: Principal, user_id: str, granted: bool) -> None:
        if not isinstance(user_id, str) or not user_id.strip() or not isinstance(granted, bool):
            raise DomainError(422, "invalid_consent", "user_id e granted sao obrigatorios")
        row = self.session.scalar(
            select(ConsentRow).where(
                ConsentRow.tenant_id == actor.tenant_id, ConsentRow.user_id == user_id.strip()
            )
        )
        if row is None:
            self.session.add(
                ConsentRow(
                    tenant_id=actor.tenant_id,
                    user_id=user_id.strip(),
                    granted=granted,
                    updated_at=utcnow(),
                )
            )
        else:
            row.granted = granted
            row.updated_at = utcnow()
        self.session.commit()

    def has_consent(self, tenant_id: str, user_id: str) -> bool:
        row = self.session.scalar(
            select(ConsentRow).where(
                ConsentRow.tenant_id == tenant_id, ConsentRow.user_id == user_id
            )
        )
        return bool(row and row.granted)

    def record_exposure(
        self,
        actor: Principal,
        experiment: ExperimentRow,
        *,
        user_id: str,
        request_id: str | None,
        idempotency_key: str | None,
        output: TargetOutput | None,
        error: bool,
        latency_ms: float,
        cost_usd: float,
        feedback: str | None,
        commit: bool = True,
    ) -> dict[str, Any]:
        self._own(actor, experiment)
        if feedback is not None and feedback not in FEEDBACK_VALUES:
            raise DomainError(422, "invalid_feedback", "feedback deve ser positive ou negative")
        for label, value in (("latency_ms", latency_ms), ("cost_usd", cost_usd)):
            if not isinstance(value, (int, float)) or value < 0:
                raise DomainError(422, "invalid_metric", f"{label} invalido")
        key = idempotency_key or self._derived_key(experiment.id, user_id, request_id)
        if self.session.scalar(select(ExposureRow.id).where(ExposureRow.idempotency_key == key)):
            return {"counted": False, "reason": "duplicate", "idempotency_key": key}
        index, _version = self.assign(actor, experiment, user_id, commit=commit)
        if feedback is None:
            feedback_status, stored = "none", None
        elif self.has_consent(actor.tenant_id, user_id.strip()):
            feedback_status, stored = "recorded", feedback
        else:
            feedback_status, stored = "not_consented", None
        self.session.add(
            ExposureRow(
                experiment_id=experiment.id,
                user_id=user_id.strip(),
                variant_index=index,
                idempotency_key=key,
                error=bool(error),
                latency_ms=float(latency_ms),
                cost_usd=float(cost_usd),
                feedback=stored,
                feedback_status=feedback_status,
                created_at=utcnow(),
            )
        )
        try:
            self._persist(commit)
        except IntegrityError:
            self.session.rollback()
            return {"counted": False, "reason": "duplicate", "idempotency_key": key}
        return {"counted": True, "variant_index": index, "feedback_status": feedback_status}

    def _persist(self, commit: bool) -> None:
        """Commit por pedido (API); flush em lote (simulacao). Violacoes de unicidade sobem."""
        if commit:
            self.session.commit()
        else:
            self.session.flush()

    def stop(self, actor: Principal, experiment: ExperimentRow) -> ExperimentRow:
        """Kill switch: as resolucoes seguintes devolvem so o controlo."""
        self._own(actor, experiment)
        if experiment.kind != "online":
            raise DomainError(422, "not_online", "so experiencias online tem kill switch")
        if experiment.status == "stopped":
            return experiment
        experiment.status = "stopped"
        experiment.stopped_at = utcnow()
        record_event(
            self.session,
            tenant_id=actor.tenant_id,
            actor=actor.user_id,
            action="experiment_stopped",
            entity_type="prompt",
            entity_id=experiment.prompt_id,
            detail={"experiment_id": experiment.id},
        )
        self.session.commit()
        return experiment

    def results(self, actor: Principal, experiment: ExperimentRow) -> dict[str, Any]:
        """Resultados honestos: taxas com IC de Wilson, diferenca de Newcombe e decisao."""
        self._own(actor, experiment)
        if experiment.kind != "online":
            raise DomainError(422, "not_online", "resultados online so para experiencias online")
        rows = list(
            self.session.scalars(
                select(ExposureRow).where(ExposureRow.experiment_id == experiment.id)
            )
        )
        arms: dict[int, list[ExposureRow]] = {0: [], 1: []}
        for row in rows:
            arms.setdefault(row.variant_index, []).append(row)
        binary: dict[int, BinaryArm] = {}
        variants_out = []
        for index in (0, 1):
            exposed = arms.get(index, [])
            consented = [r for r in exposed if r.feedback_status == "recorded"]
            positives = sum(1 for r in consented if r.feedback == "positive")
            binary[index] = BinaryArm(successes=positives, n=len(consented))
            interval = wilson(positives, len(consented))
            version_row = self.session.get(
                PromptVersionRow, experiment.variants[index]["version_id"]
            )
            variants_out.append(
                {
                    "index": index,
                    "role": "controlo" if index == 0 else "tratamento",
                    "version": version_row.number,
                    "exposures": len(exposed),
                    "errors": sum(1 for r in exposed if r.error),
                    "feedback_n": len(consented),
                    "positive": positives,
                    "rate": round(interval.estimate, 6),
                    "rate_ci": [round(interval.low, 6), round(interval.high, 6)],
                    "mean_latency_ms": _mean([r.latency_ms for r in exposed]),
                    "mean_cost_usd": _mean([r.cost_usd for r in exposed]),
                }
            )
        min_n = int(experiment.config["min_n_per_arm"])
        decision = decide(binary[0], binary[1], min_n_per_arm=min_n)
        winner_version = None
        if decision.winner is not None:
            winner_index = 1 if decision.winner == "treatment" else 0
            winner_version = variants_out[winner_index]["version"]
        latency = _continuous(arms, "latency_ms")
        cost = _continuous(arms, "cost_usd")
        return {
            "experiment_id": experiment.id,
            "status": experiment.status,
            "variants": variants_out,
            "difference": {
                "estimate": round(decision.difference.estimate, 6),
                "ci": [round(decision.difference.low, 6), round(decision.difference.high, 6)],
                "method": "Newcombe (Wilson em cada braco), feedback consentido apenas",
            },
            "latency_ms_difference": latency,
            "cost_usd_difference": cost,
            "decision": {
                "winner_version": winner_version,
                "insufficient_sample_size": decision.insufficient_sample_size,
                "reasons": decision.reasons,
                "min_n_per_arm": min_n,
                "mde_abs": experiment.config["mde_abs"],
                "baseline_rate": experiment.config["baseline_rate"],
            },
            "warning": "Espreitar os resultados antes do minimo invalida o IC; ver docs/learn/05.",
        }

    # ----- internos --------------------------------------------------------------------
    def _own(self, actor: Principal, experiment: ExperimentRow) -> None:
        if experiment.tenant_id != actor.tenant_id:
            raise not_found("experiencia")

    @staticmethod
    def _derived_key(experiment_id: int, user_id: str, request_id: str | None) -> str:
        if not isinstance(request_id, str) or not request_id.strip():
            raise DomainError(422, "idempotency_required", "envie idempotency_key ou request_id")
        raw = f"{experiment_id}:{user_id.strip()}:{request_id.strip()}"
        return hashlib.sha256(raw.encode()).hexdigest()


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 6) if values else 0.0


def _continuous(arms: dict[int, list[ExposureRow]], field: str) -> dict[str, Any] | None:
    control = [float(getattr(r, field)) for r in arms.get(0, [])]
    treatment = [float(getattr(r, field)) for r in arms.get(1, [])]
    if not control or not treatment:
        return None
    interval = bootstrap_mean_difference(control, treatment)
    return {
        "estimate": interval.estimate,
        "ci": [interval.low, interval.high],
        "method": "bootstrap percentilico",
    }
