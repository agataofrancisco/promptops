"""Experiencia offline: mesmas versoes, mesmo dataset congelado, mesmo modelo e settings.

Cada versao e renderizada e executada caso a caso; os resultados viram `RunRecord` da
biblioteca RegressionGuard, que faz a comparacao emparelhada e os gates (`rg.compare`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import regressionguard as rg
from regressionguard.comparison.engine import ComparisonError, ComparisonReport
from regressionguard.datasets.loader import parse_dataset
from regressionguard.datasets.models import Case, Dataset
from regressionguard.evaluators.registry import EvalContext
from regressionguard.runner.records import (
    CaseRecord,
    DatasetRef,
    EvalRecord,
    RunRecord,
    RunSummary,
    TargetRef,
    evaluator_rates,
)
from regressionguard.targets.base import TargetOutput

from promptops.errors import DomainError
from promptops.experiments.task import TaskDefinition
from promptops.render.renderer import render_template
from promptops.render.variables import validate_values

MIN_OFFLINE_CASES = 80
LATENCY_SOURCE = "synthetic-mock"


@dataclass(frozen=True)
class VersionSpec:
    """Campos de uma versao necessarios a execucao (independente do ORM)."""

    version_id: int
    number: int
    template: str
    variables: list[dict[str, Any]]
    model: str
    settings: dict[str, Any]
    content_hash: str


def check_fair(versions: list[VersionSpec], *, allow_settings_diff: bool) -> None:
    """Recusa comparacoes com modelo ou settings diferentes (salvo permissao explicita)."""
    if len(versions) < 2:
        return
    reference = versions[0]
    for other in versions[1:]:
        if other.model != reference.model or other.settings != reference.settings:
            if not allow_settings_diff:
                raise DomainError(
                    422,
                    "unfair_comparison",
                    "unfair_comparison: versoes com modelo ou settings diferentes",
                    versions=[reference.number, other.number],
                )


def load_dataset(content: str, *, name: str, version: str) -> Dataset:
    """Valida o JSONL com a biblioteca RegressionGuard. Erros viram DomainError 422."""
    dataset, issues = parse_dataset(content, f"{name}@{version}")
    if dataset is None:
        raise DomainError(
            422,
            "invalid_dataset",
            "dataset invalido: " + "; ".join(str(issue) for issue in issues),
        )
    if len(dataset.cases) < MIN_OFFLINE_CASES:
        raise DomainError(
            422,
            "dataset_too_small",
            f"dataset_too_small: {len(dataset.cases)} casos < {MIN_OFFLINE_CASES}",
        )
    return dataset


def run_version(
    task: TaskDefinition,
    dataset: Dataset,
    version: VersionSpec,
    *,
    prompt_id: int,
    root: Path,
) -> RunRecord:
    records = [_run_case(task, case, version, root) for case in dataset.cases]
    run_id = f"v{version.number}-{uuid.uuid4().hex[:12]}"
    return RunRecord(
        run_id=run_id,
        created_at=datetime.now(UTC).isoformat(),
        commit="promptops",
        suite=task.name,
        config_set=f"prompt-{prompt_id}-v{version.number}",
        mode="mock",
        status="complete",
        repeats=1,
        seed=0,
        latency_source=LATENCY_SOURCE,
        datasets=[
            DatasetRef(
                path=f"{dataset.manifest.name}@{dataset.manifest.version}",
                name=dataset.manifest.name,
                version=dataset.manifest.version,
                target=task.name,
                content_hash=dataset.content_hash,
            )
        ],
        targets=[
            TargetRef(
                target=task.name,
                version=f"v{version.number}",
                config_hash=version.content_hash,
                provider=task.provider.name,
                config_path=f"registry://prompts/{prompt_id}/versions/{version.number}",
            )
        ],
        summary=_summarize(records),
        cases=records,
    )


def compare_versions(
    baseline: RunRecord, candidate: RunRecord, gates: rg.GatesConfig
) -> ComparisonReport:
    try:
        return rg.compare(baseline, candidate, gates)
    except ComparisonError as exc:
        raise DomainError(422, exc.code, str(exc)) from exc


def _run_case(task: TaskDefinition, case: Case, version: VersionSpec, root: Path) -> CaseRecord:
    values = validate_values(version.variables, task.variables_for(dict(case.input)))
    rendered = render_template(version.template, values)
    output: TargetOutput = task.provider.complete(rendered, values, version.settings)
    evaluations: list[EvalRecord] = []
    for name in case.evaluators:
        spec = rg.get_evaluator(name)
        result = spec.fn(EvalContext(case=case, output=output, root=root))
        evaluations.append(
            EvalRecord(
                case_id=case.id,
                repeat=0,
                evaluator=name,
                passed=result.passed,
                score=result.score,
                reason=result.reason,
                details=result.details,
                secondary=spec.secondary,
                security=spec.security,
            )
        )
    primary = [item for item in evaluations if not item.secondary]
    passed = output.error is None and all(item.passed for item in primary)
    return CaseRecord(
        case_id=case.id,
        target=task.name,
        category=case.category,
        severity=case.severity,
        input=case.input,
        expected=case.expected,
        pass_rate=1.0 if passed else 0.0,
        passed=passed,
        flaky=False,
        repeats=1,
        latencies_ms=[float(output.latency_ms)],
        cost_usd=float(output.cost_usd),
        abstained_rate=1.0 if output.abstained else 0.0,
        error_rate=1.0 if output.error else 0.0,
        outputs=[output],
        evaluators=evaluator_rates(evaluations),
        evaluations=evaluations,
    )


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 6) if values else 0.0


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1))))
    return ordered[rank]


def _summarize(records: list[CaseRecord]) -> RunSummary:
    categories: dict[str, list[float]] = {}
    severities: dict[str, list[float]] = {}
    for record in records:
        categories.setdefault(record.category, []).append(record.pass_rate)
        severities.setdefault(record.severity, []).append(record.pass_rate)
    latencies = [value for record in records for value in record.latencies_ms]
    cost = sum(record.cost_usd for record in records)
    critical = severities.get("critical")
    return RunSummary(
        total_cases=len(records),
        pass_rate=_mean([record.pass_rate for record in records]),
        critical_pass_rate=_mean(critical) if critical else None,
        pass_rate_by_category={k: _mean(v) for k, v in sorted(categories.items())},
        pass_rate_by_severity={k: _mean(v) for k, v in sorted(severities.items())},
        latency_p50_ms=_percentile(latencies, 50),
        latency_p95_ms=_percentile(latencies, 95),
        cost_usd=round(cost, 8),
        cost_per_case_usd=round(cost / len(records), 8) if records else None,
        abstention_rate=_mean([record.abstained_rate for record in records]),
        error_rate=_mean([record.error_rate for record in records]),
        security_failures=0,
        flaky_cases=0,
    )
