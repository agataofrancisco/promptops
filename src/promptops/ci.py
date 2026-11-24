"""Verificacao de PRs: compara prompts alterados entre duas arvores, offline e em mock.

Para cada `prompts/*.yaml` alterado: valida, cria versao base e candidata num registo
efemero (SQLite temporario), corre o mesmo `compare` + gates da promocao e decide.
Sai com codigo 1 se algum ficheiro estiver bloqueado ou invalido.
"""

from __future__ import annotations

import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy.orm import sessionmaker

from promptops.auth import Principal
from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.errors import DomainError
from promptops.experiments.offline import check_fair, compare_versions, load_dataset, run_version
from promptops.experiments.service import EvalEnv, version_spec
from promptops.prompt_files import PromptFile, parse_prompt_text
from promptops.registry.service import RegistryService

CI_ACTOR = Principal(user_id="ci", tenant_id="ci", role="maintainer")


@dataclass
class FileResult:
    file: str
    status: str  # unchanged | new | ok | blocked | invalid
    problems: list[str] = field(default_factory=list)
    gates: list[dict[str, Any]] = field(default_factory=list)
    regressions: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class CheckResult:
    files: list[FileResult]

    @property
    def exit_code(self) -> int:
        return 1 if any(item.status in {"blocked", "invalid"} for item in self.files) else 0


def check_prompt_changes(base_dir: Path, head_dir: Path, env: EvalEnv) -> CheckResult:
    results: list[FileResult] = []
    head_prompts = sorted((head_dir / "prompts").glob("*.yaml"))
    for head_path in head_prompts:
        base_path = base_dir / "prompts" / head_path.name
        head_text = head_path.read_text(encoding="utf-8")
        if base_path.exists() and base_path.read_text(encoding="utf-8") == head_text:
            results.append(FileResult(file=head_path.name, status="unchanged"))
            continue
        results.append(
            _check_file(head_path.name, base_path if base_path.exists() else None, head_text, env)
        )
    return CheckResult(files=results)


def _check_file(name: str, base_path: Path | None, head_text: str, env: EvalEnv) -> FileResult:
    result = FileResult(file=name, status="new" if base_path is None else "ok")
    try:
        head = parse_prompt_text(head_text)
    except ValueError as exc:
        result.status = "invalid"
        result.problems.append(f"ficheiro invalido: {exc}")
        return result
    if head.task != env.task.name:
        result.status = "invalid"
        result.problems.append(f"task '{head.task}' desconhecida (esperada: {env.task.name})")
        return result
    base = None
    if base_path is not None:
        try:
            base = parse_prompt_text(base_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            result.status = "invalid"
            result.problems.append(f"versao base invalida: {exc}")
            return result

    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(f"sqlite:///{Path(tmp, 'ci.sqlite3').as_posix()}")
        init_schema(engine)
        session_factory: sessionmaker = make_session_factory(engine)
        try:
            with session_factory() as session:
                _evaluate(session, env, result, head, base)
        finally:
            engine.dispose()
    return result


def _evaluate(
    session: Any, env: EvalEnv, result: FileResult, head: PromptFile, base: PromptFile | None
) -> None:
    registry = RegistryService(session)
    prompt = registry.create_prompt(CI_ACTOR, head.name, head.task)
    try:
        head_row = _create(registry, prompt, head)
        base_row = _create(registry, prompt, base) if base is not None else None
    except DomainError as exc:
        result.status = "blocked" if exc.code in {"pii_detected", "gate_failed"} else "invalid"
        result.problems.append(f"{exc.code}: {exc.message}")
        if exc.code == "pii_detected":
            result.problems.append("PII detetada no template; remova os dados pessoais")
        return
    if base_row is None:
        result.warnings.append("prompt novo: sem versao base, so validacao")
        return

    dataset = load_dataset(
        env.task.dataset_path.read_text(encoding="utf-8"),
        name=env.task.dataset_name,
        version=env.task.dataset_version,
    )
    specs = [version_spec(base_row), version_spec(head_row)]
    try:
        check_fair(specs, allow_settings_diff=False)
    except DomainError as exc:
        result.status = "invalid"
        result.problems.append(f"{exc.code}: {exc.message}")
        return
    baseline_run = run_version(env.task, dataset, specs[0], prompt_id=prompt.id, root=env.root)
    candidate_run = run_version(env.task, dataset, specs[1], prompt_id=prompt.id, root=env.root)
    report = compare_versions(baseline_run, candidate_run, env.gates)
    result.gates = [gate.model_dump(mode="json") for gate in report.gates]
    result.regressions = [
        {
            # CI output is visible in the GitHub summary; keep it to evaluator identifiers.
            # Case IDs, free-form reasons and model outputs may contain customer data.
            "failed": sorted(set(item.failed_evaluators)),
        }
        for item in report.regressions[:10]
    ]
    result.warnings = list(report.warnings)
    result.metrics = {
        "cases": report.n_cases,
        "pass_rate_baseline": report.pass_rate_baseline,
        "pass_rate_candidate": report.pass_rate_candidate,
        "latency_p95_baseline_ms": baseline_run.summary.latency_p95_ms,
        "latency_p95_candidate_ms": candidate_run.summary.latency_p95_ms,
        "cost_per_case_baseline_usd": baseline_run.summary.cost_per_case_usd,
        "cost_per_case_candidate_usd": candidate_run.summary.cost_per_case_usd,
        "baseline_run_id": baseline_run.run_id,
        "candidate_run_id": candidate_run.run_id,
    }
    result.status = "blocked" if report.critical_failed else "ok"


def _create(registry: RegistryService, prompt: Any, spec: PromptFile) -> Any:
    return registry.create_version(
        CI_ACTOR,
        prompt,
        template=spec.template,
        variables=spec.variables,
        model=spec.model,
        settings=spec.settings,
    )


def render_markdown(result: CheckResult) -> str:
    lines = ["## PromptOps: avaliacao de prompts", ""]
    if not result.files:
        lines.append("Nenhum ficheiro `prompts/*.yaml` alterado.")
        return "\n".join(lines) + "\n"
    lines.append(
        "Modo **mock** (sintetico): os numeros nao medem um modelo real. "
        "Estado do check: " + ("**aprovado**" if result.exit_code == 0 else "**bloqueado**")
    )
    for item in result.files:
        lines += ["", f"### `{item.file}`: {item.status}"]
        for problem in item.problems:
            lines.append(f"- problema: {problem}")
        if item.gates:
            lines += [
                "",
                "| Gate | Severidade | Valor | Limite | Estado |",
                "|---|---|---|---|---|",
            ]
            for gate in item.gates:
                state = {True: "ok", False: "FALHOU", None: "n/a"}[gate.get("passed")]
                lines.append(
                    f"| {gate['name']} | {gate['severity']} | {gate['value']} | "
                    f"{gate['threshold']} | {state} |"
                )
        if item.regressions:
            failed_counts = Counter(
                evaluator for regression in item.regressions for evaluator in regression["failed"]
            )
            lines += [
                "",
                f"{len(item.regressions)} exemplos de regressão; IDs, razões e saídas omitidos.",
            ]
            lines.extend(
                f"- avaliador `{name}`: {count} caso(s)"
                for name, count in sorted(failed_counts.items())
            )
        if item.metrics:
            m = item.metrics
            lines += [
                "",
                f"Taxa de aprovacao: {m['pass_rate_baseline']} -> {m['pass_rate_candidate']} "
                f"sobre {m['cases']} casos.",
            ]
        for warning in item.warnings:
            lines.append(f"- aviso: {warning}")
    return "\n".join(lines) + "\n"
