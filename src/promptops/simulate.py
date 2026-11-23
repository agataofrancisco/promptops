"""Simulacao A/B com utilizadores SINTETICOS e efeito conhecido (demonstracao, nao e medicao real).

O efeito e injetado de proposito (taxa de feedback positivo do tratamento = controlo + delta)
para verificar se o pipeline o deteta e para mostrar o que acontece com pouca amostra.
Nenhum numero daqui deve ser apresentado como medicao de um modelo real.
"""

from __future__ import annotations

import random
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from promptops.auth import Principal
from promptops.db.models import ConsentRow
from promptops.db.session import init_schema, make_engine, make_session_factory
from promptops.experiments.service import ExperimentService
from promptops.prompt_files import parse_prompt_text
from promptops.registry.audit import utcnow
from promptops.registry.service import RegistryService

SIM_ACTOR = Principal(user_id="simulador", tenant_id="sim", role="maintainer")
TREATMENT_HINT = (
    "Sê breve e cordial."  # variante sintetica: nao altera o mock, so existe como versao
)


@dataclass(frozen=True)
class SimulationParams:
    users: int = 10_000
    treatment_percent: float = 10.0
    control_rate: float = 0.60  # taxa sintetica de feedback positivo no controlo
    effect: float = 0.00  # delta sintetico no tratamento (0.00 = sem efeito)
    consent_rate: float = 0.85
    response_rate: float = 0.50  # fracao de utilizadores que dao feedback
    baseline_rate: float = 0.60
    mde_abs: float = 0.05
    seed: int = 7


def run_simulation(params: SimulationParams, db_path: Path | None = None) -> dict[str, Any]:
    tmp: tempfile.TemporaryDirectory | None = None
    if db_path is None:
        tmp = tempfile.TemporaryDirectory()
        db_path = Path(tmp.name) / "sim.sqlite3"
    engine = make_engine(f"sqlite:///{db_path.as_posix()}")
    init_schema(engine)
    factory = make_session_factory(engine)
    try:
        return _simulate(factory, params)
    finally:
        engine.dispose()
        if tmp is not None:
            tmp.cleanup()


def _simulate(factory: Any, params: SimulationParams) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[2]
    base = parse_prompt_text(
        (root / "prompts" / "support_assistant.yaml").read_text(encoding="utf-8")
    )
    rng = random.Random(params.seed)
    with factory() as session:
        registry = RegistryService(session)
        prompt = registry.create_prompt(SIM_ACTOR, "simulacao-suporte", "support_app")
        control = registry.create_version(
            SIM_ACTOR,
            prompt,
            template=base.template,
            variables=base.variables,
            model=base.model,
            settings=base.settings,
        )
        treatment = registry.create_version(
            SIM_ACTOR,
            prompt,
            template=base.template.replace("Es o assistente", TREATMENT_HINT + " Es o assistente"),
            variables=base.variables,
            model=base.model,
            settings=base.settings,
        )
        service = ExperimentService(session)
        experiment = service.create_online(
            SIM_ACTOR,
            prompt,
            name="simulacao",
            control=control,
            treatment=treatment,
            treatment_basis_points=round(params.treatment_percent * 100),
            baseline_rate=params.baseline_rate,
            mde_abs=params.mde_abs,
        )
        for i in range(params.users):
            user = f"sim-{i:06d}"
            if rng.random() < params.consent_rate:
                session.add(
                    ConsentRow(
                        tenant_id=SIM_ACTOR.tenant_id,
                        user_id=user,
                        granted=True,
                        updated_at=utcnow(),
                    )
                )
                session.flush()  # autoflush esta desligado: o consentimento tem de ser visivel
            variant_index, _ = service.assign(SIM_ACTOR, experiment, user, commit=False)
            rate = params.control_rate + (params.effect if variant_index == 1 else 0.0)
            feedback = None
            if rng.random() < params.response_rate:
                feedback = "positive" if rng.random() < rate else "negative"
            latency = max(50.0, rng.gauss(300.0, 40.0))
            service.record_exposure(
                SIM_ACTOR,
                experiment,
                user_id=user,
                request_id=f"req-{i}",
                idempotency_key=f"sim-{experiment.id}-{i}",
                output=None,
                error=False,
                latency_ms=latency,
                cost_usd=0.0012,
                feedback=feedback,
                commit=False,
            )
            if i % 500 == 499:
                session.commit()
        session.commit()
        results = service.results(SIM_ACTOR, experiment)
    return {"params": params.__dict__, "results": results}
