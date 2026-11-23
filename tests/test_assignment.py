"""Atribuicao por hash, persistencia, exposicoes idempotentes, consentimento e kill switch."""

from collections import Counter

import pytest
from tests.conftest import ACTOR, prompt_spec_kwargs

from promptops.auth import Principal
from promptops.db.models import AssignmentRow, ExperimentRow, ExposureRow
from promptops.errors import DomainError
from promptops.experiments.assignment import BUCKETS, bucket_for, variant_index
from promptops.experiments.service import ExperimentService
from promptops.registry.service import RegistryService


def _online(session, name="ab"):
    registry = RegistryService(session)
    prompt = registry.create_prompt(ACTOR, name, "support_app")
    v1 = registry.create_version(ACTOR, prompt, **prompt_spec_kwargs())
    v2 = registry.create_version(
        ACTOR,
        prompt,
        **(prompt_spec_kwargs() | {"template": prompt_spec_kwargs()["template"] + "\nv2"}),
    )
    service = ExperimentService(session)
    experiment = service.create_online(
        ACTOR,
        prompt,
        name=name,
        control=v1,
        treatment=v2,
        treatment_basis_points=1000,
        baseline_rate=0.6,
        mde_abs=0.05,
    )
    return service, experiment


def test_bucket_is_stable_and_in_range():
    first = bucket_for(3, "utilizador-1")
    assert first == bucket_for(3, "utilizador-1")
    assert 0 <= first < BUCKETS


def test_ten_thousand_users_split_ten_ninety_within_tolerance():
    treatment = sum(
        variant_index(bucket_for(42, f"user-{i}"), [9000, 1000]) == 1 for i in range(10_000)
    )
    share = treatment / 10_000
    # tolerancia: 3 erros-padrao de uma proporcao de 10 % com n = 10 000 (~0,9 pontos)
    assert abs(share - 0.10) <= 3 * (0.10 * 0.90 / 10_000) ** 0.5


def test_split_must_sum_to_ten_thousand_points():
    with pytest.raises(ValueError):
        variant_index(5, [9000, 500])


def test_same_user_gets_the_same_variant_every_time(session):
    service, experiment = _online(session, "estavel")
    first = service.assign(ACTOR, experiment, "ana")
    second = service.assign(ACTOR, experiment, "ana")
    assert first[0] == second[0]
    assert session.query(AssignmentRow).filter_by(user_id="ana").count() == 1


def test_changing_the_split_does_not_move_an_already_assigned_user(session):
    service, experiment = _online(session, "persistido")
    index, _ = service.assign(ACTOR, experiment, "bruno")
    # forca 100 % para o tratamento; quem ja foi atribuido mantem a variante
    experiment.variants = [
        {"version_id": experiment.variants[0]["version_id"], "basis_points": 0},
        {"version_id": experiment.variants[1]["version_id"], "basis_points": 10_000},
    ]
    session.commit()
    again, _ = service.assign(ACTOR, experiment, "bruno")
    assert again == index
    fresh, _ = service.assign(ACTOR, experiment, "carla")
    assert fresh == 1


def test_stopped_experiment_serves_only_control_and_persists_nothing(session):
    service, experiment = _online(session, "kill")
    service.stop(ACTOR, experiment)
    for user in ("d1", "d2", "d3"):
        index, _ = service.assign(ACTOR, experiment, user)
        assert index == 0
    assert session.query(AssignmentRow).filter_by(experiment_id=experiment.id).count() == 0


def test_stop_is_audited_and_idempotent(session):
    from promptops.db.models import AuditEventRow

    service, experiment = _online(session, "parar")
    service.stop(ACTOR, experiment)
    service.stop(ACTOR, experiment)
    actions = [
        e.action for e in session.query(AuditEventRow).filter_by(action="experiment_stopped")
    ]
    assert actions == ["experiment_stopped"]


def test_repeated_exposure_with_same_key_counts_once(session):
    service, experiment = _online(session, "dup")
    first = service.record_exposure(
        ACTOR,
        experiment,
        user_id="eva",
        request_id="req-1",
        idempotency_key="k-1",
        output=None,
        error=False,
        latency_ms=250,
        cost_usd=0.001,
        feedback=None,
    )
    second = service.record_exposure(
        ACTOR,
        experiment,
        user_id="eva",
        request_id="req-1",
        idempotency_key="k-1",
        output=None,
        error=False,
        latency_ms=250,
        cost_usd=0.001,
        feedback=None,
    )
    assert first["counted"] is True
    assert second == {"counted": False, "reason": "duplicate", "idempotency_key": "k-1"}
    assert session.query(ExposureRow).filter_by(experiment_id=experiment.id).count() == 1


def test_exposure_without_key_or_request_id_is_rejected(session):
    service, experiment = _online(session, "semchave")
    with pytest.raises(DomainError) as info:
        service.record_exposure(
            ACTOR,
            experiment,
            user_id="fim",
            request_id=None,
            idempotency_key=None,
            output=None,
            error=False,
            latency_ms=1,
            cost_usd=0,
            feedback=None,
        )
    assert info.value.code == "idempotency_required"


def test_feedback_without_consent_is_not_stored(session):
    service, experiment = _online(session, "consent")
    result = service.record_exposure(
        ACTOR,
        experiment,
        user_id="gui",
        request_id="r",
        idempotency_key="g-1",
        output=None,
        error=False,
        latency_ms=1,
        cost_usd=0,
        feedback="positive",
    )
    assert result["feedback_status"] == "not_consented"
    row = session.query(ExposureRow).filter_by(idempotency_key="g-1").one()
    assert row.feedback is None


def test_feedback_with_consent_is_recorded(session):
    service, experiment = _online(session, "consent-ok")
    service.set_consent(ACTOR, "hugo", True)
    result = service.record_exposure(
        ACTOR,
        experiment,
        user_id="hugo",
        request_id="r",
        idempotency_key="h-1",
        output=None,
        error=False,
        latency_ms=1,
        cost_usd=0,
        feedback="negative",
    )
    assert result["feedback_status"] == "recorded"


def test_small_sample_results_report_insufficient_sample_without_winner(session):
    service, experiment = _online(session, "poucos")
    service.set_consent(ACTOR, "ines", True)
    for i in range(40):
        user = f"ines-{i}"
        service.set_consent(ACTOR, user, True)
        service.record_exposure(
            ACTOR,
            experiment,
            user_id=user,
            request_id="r",
            idempotency_key=f"p-{i}",
            output=None,
            error=False,
            latency_ms=300,
            cost_usd=0.001,
            feedback="positive",
        )
    results = service.results(ACTOR, experiment)
    assert results["decision"]["winner_version"] is None
    assert results["decision"]["insufficient_sample_size"] is True


def test_other_tenant_cannot_assign_or_read_results(session):
    from tests.conftest import OTHER_TENANT

    service, experiment = _online(session, "isolado")
    with pytest.raises(DomainError) as info:
        service.assign(OTHER_TENANT, experiment, "x")
    assert info.value.status == 404
    with pytest.raises(DomainError):
        service.results(Principal(user_id="x", tenant_id="outro", role="viewer"), experiment)


def test_assignment_distribution_in_the_database_matches_the_split(session):
    service, experiment = _online(session, "distribuicao")
    counts = Counter(service.assign(ACTOR, experiment, f"cliente-{i}")[0] for i in range(600))
    assert counts[1] > 0 and counts[0] > counts[1]
    assert isinstance(experiment, ExperimentRow)
