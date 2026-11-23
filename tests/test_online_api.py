"""A/B online pela API: criacao, atribuicao, exposicao, consentimento, kill switch e resultados."""

from tests.conftest import MAINT, VIEW, prompt_spec_kwargs


def _ab(client):
    prompt_id = client.post(
        "/prompts", json={"name": "ab", "task": "support_app"}, headers=MAINT
    ).json()["id"]
    base = prompt_spec_kwargs()
    client.post(f"/prompts/{prompt_id}/versions", json=base, headers=MAINT)
    client.post(
        f"/prompts/{prompt_id}/versions",
        json={**base, "template": base["template"] + "\nv2"},
        headers=MAINT,
    )
    response = client.post(
        "/experiments",
        json={
            "kind": "online",
            "prompt_id": prompt_id,
            "name": "teste",
            "version_control": 1,
            "version_treatment": 2,
            "treatment_percent": 50,
            "baseline_rate": 0.6,
            "mde_abs": 0.05,
        },
        headers=MAINT,
    )
    assert response.status_code == 201, response.text
    return prompt_id, response.json()["id"]


def test_assignment_endpoint_is_stable_per_user(client):
    _, experiment_id = _ab(client)
    first = client.post(
        f"/experiments/{experiment_id}/assign", json={"user_id": "rui"}, headers=MAINT
    ).json()
    second = client.post(
        f"/experiments/{experiment_id}/assign", json={"user_id": "rui"}, headers=MAINT
    ).json()
    assert first == second
    assert first["version_number"] in (1, 2)


def test_exposure_with_request_id_is_idempotent_over_http(client):
    _, experiment_id = _ab(client)
    body = {"user_id": "sofia", "request_id": "req-9", "latency_ms": 280, "cost_usd": 0.001}
    first = client.post(f"/experiments/{experiment_id}/exposures", json=body, headers=MAINT)
    again = client.post(f"/experiments/{experiment_id}/exposures", json=body, headers=MAINT)
    assert first.status_code == 201 and first.json()["counted"] is True
    assert again.json()["counted"] is False and again.json()["reason"] == "duplicate"


def test_feedback_requires_consent_and_results_are_honest(client):
    _, experiment_id = _ab(client)
    client.post("/consents", json={"user_id": "tomas", "granted": True}, headers=MAINT)
    body = {
        "user_id": "tomas",
        "request_id": "r1",
        "latency_ms": 300,
        "cost_usd": 0.001,
        "feedback": "positive",
    }
    assert (
        client.post(f"/experiments/{experiment_id}/exposures", json=body, headers=MAINT).json()[
            "feedback_status"
        ]
        == "recorded"
    )
    other = {
        "user_id": "ze",
        "request_id": "r2",
        "latency_ms": 300,
        "cost_usd": 0.001,
        "feedback": "positive",
    }
    assert (
        client.post(f"/experiments/{experiment_id}/exposures", json=other, headers=MAINT).json()[
            "feedback_status"
        ]
        == "not_consented"
    )
    results = client.get(f"/experiments/{experiment_id}/results", headers=VIEW).json()
    assert results["decision"]["insufficient_sample_size"] is True
    assert results["decision"]["winner_version"] is None


def test_kill_switch_over_http_returns_control_only(client):
    _, experiment_id = _ab(client)
    stopped = client.post(f"/experiments/{experiment_id}/stop", headers=MAINT)
    assert stopped.status_code == 200 and stopped.json()["status"] == "stopped"
    for user in ("a1", "a2", "a3", "a4"):
        body = client.post(
            f"/experiments/{experiment_id}/assign", json={"user_id": user}, headers=MAINT
        ).json()
        assert body["variant_index"] == 0 and body["version_number"] == 1


def test_online_experiment_rejects_identical_versions(client):
    prompt_id, _ = _ab(client)
    response = client.post(
        "/experiments",
        json={
            "kind": "online",
            "prompt_id": prompt_id,
            "version_control": 1,
            "version_treatment": 1,
        },
        headers=MAINT,
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_split"
