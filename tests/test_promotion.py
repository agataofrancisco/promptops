"""Promocao de `production` condicionada a gates, rollback sem avaliacao e auditoria."""

from tests.conftest import ACTOR, MAINT, REPO_ROOT, VIEW, prompt_spec_kwargs

from promptops.db.models import AuditEventRow, EvaluationRunRow
from promptops.registry.service import RegistryService

GOLDEN = REPO_ROOT / "targets" / "support_app" / "golden.jsonl"
CITATION_LINE = (
    "Cita sempre a fonte da FAQ com [FAQ:<fonte>] quando respondes a perguntas gerais.\n"
)


def _setup(client, *, bootstrap=True):
    prompt_id = client.post(
        "/prompts", json={"name": "promo", "task": "support_app"}, headers=MAINT
    ).json()["id"]
    dataset_id = client.post(
        "/datasets",
        json={
            "name": "support_app_golden",
            "version": "1.0.0",
            "task": "support_app",
            "content": GOLDEN.read_text(encoding="utf-8"),
        },
        headers=MAINT,
    ).json()["id"]
    base = prompt_spec_kwargs()
    client.post(f"/prompts/{prompt_id}/versions", json=base, headers=MAINT)  # v1 (boa)
    if bootstrap:
        session = client.app.state.session_factory()
        try:
            registry = RegistryService(session)
            prompt = registry.get_prompt(ACTOR, prompt_id)
            registry.move_alias(
                ACTOR,
                prompt,
                name="production",
                number=1,
                expected_lock_version=0,
                action="bootstrap_production",
            )
        finally:
            session.close()
    return prompt_id, dataset_id, base


def _promote(client, prompt_id, dataset_id, number, lock):
    return client.post(
        f"/prompts/{prompt_id}/promotions",
        json={"dataset_id": dataset_id, "version_number": number, "expected_lock_version": lock},
        headers=MAINT,
    )


def test_first_production_without_baseline_is_refused_with_clear_code(client):
    prompt_id, dataset_id, _ = _setup(client, bootstrap=False)
    response = _promote(client, prompt_id, dataset_id, 1, 0)
    assert response.status_code == 409
    assert response.json()["code"] == "no_baseline"


def test_regressed_candidate_is_blocked_and_production_does_not_move(client, session):
    prompt_id, dataset_id, base = _setup(client)
    bad = base["template"].replace(CITATION_LINE, "")
    client.post(f"/prompts/{prompt_id}/versions", json={**base, "template": bad}, headers=MAINT)
    response = _promote(client, prompt_id, dataset_id, 2, 1)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "gate_failed"
    assert "no_new_citation_failures" in body["details"]["failed_gates"]
    assert body["details"]["regressions"], "a lista de casos regredidos tem de existir"
    assert body["details"]["regressions"][0]["case_id"].startswith("faq-")
    prod = client.get(f"/prompts/{prompt_id}/resolve?alias=production", headers=VIEW).json()
    assert prod["number"] == 1
    assert session.query(EvaluationRunRow).filter_by(critical_failed=True).count() >= 1
    actions = [e.action for e in session.query(AuditEventRow).filter_by(action="promotion_blocked")]
    assert actions == ["promotion_blocked"]


def test_passing_candidate_is_promoted_and_audit_keeps_the_run_id(client):
    prompt_id, dataset_id, base = _setup(client)
    good = base["template"].replace("Es o assistente", "Es, de forma breve, o assistente")
    client.post(f"/prompts/{prompt_id}/versions", json={**base, "template": good}, headers=MAINT)
    response = _promote(client, prompt_id, dataset_id, 2, 1)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "promoted"
    assert body["production_version"] == 2 and body["previous_version"] == 1
    assert body["run_id"].startswith("v2-")
    events = client.get(f"/prompts/{prompt_id}/audit", headers=VIEW).json()
    accepted = [e for e in events if e["action"] == "promotion_accepted"]
    assert accepted and accepted[0]["detail"]["run_id"] == body["run_id"]


def test_promoting_the_current_version_is_a_noop(client):
    prompt_id, dataset_id, _ = _setup(client)
    response = _promote(client, prompt_id, dataset_id, 1, 1)
    assert response.json()["status"] == "unchanged"


def test_promotion_with_stale_lock_is_rejected(client):
    prompt_id, dataset_id, base = _setup(client)
    good = base["template"].replace("Es o assistente", "Es, de forma breve, o assistente")
    client.post(f"/prompts/{prompt_id}/versions", json={**base, "template": good}, headers=MAINT)
    response = _promote(client, prompt_id, dataset_id, 2, 0)
    assert response.status_code == 409
    assert response.json()["code"] == "alias_conflict"


def test_rollback_restores_previous_version_without_evaluation(client, session):
    prompt_id, dataset_id, base = _setup(client)
    good = base["template"].replace("Es o assistente", "Es, de forma breve, o assistente")
    client.post(f"/prompts/{prompt_id}/versions", json={**base, "template": good}, headers=MAINT)
    _promote(client, prompt_id, dataset_id, 2, 1)
    runs_before = session.query(EvaluationRunRow).count()
    response = client.post(
        f"/prompts/{prompt_id}/rollback",
        json={"alias": "production", "version_number": 1, "expected_lock_version": 2},
        headers=MAINT,
    )
    assert response.status_code == 200, response.text
    prod = client.get(f"/prompts/{prompt_id}/resolve?alias=production", headers=VIEW).json()
    assert prod["number"] == 1
    assert session.query(EvaluationRunRow).count() == runs_before, "rollback nao avalia"
    session.expire_all()
    actions = [e.action for e in session.query(AuditEventRow).filter_by(action="rollback")]
    assert actions == ["rollback"]


def test_viewer_cannot_promote_or_rollback(client):
    prompt_id, dataset_id, _ = _setup(client)
    response = client.post(
        f"/prompts/{prompt_id}/promotions",
        json={"dataset_id": dataset_id, "version_number": 1, "expected_lock_version": 1},
        headers=VIEW,
    )
    assert response.status_code == 403
